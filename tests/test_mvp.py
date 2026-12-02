import asyncio
import gzip
from html.parser import HTMLParser
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import db
from app.agent import Plan, Planner, Settings, answer
from app.main import asset_url, create_app


class FixedPlanner(Planner):
    def __init__(self, plan=None, delay=0):
        super().__init__(Settings(mode='offline',timeout=.02))
        self.result=plan
        self.delay=delay

    async def plan(self,*args):
        await asyncio.sleep(self.delay)
        return self.result


def test_loop():
    # This sandbox does not reliably wake selector loops across threads. A test-only
    # heartbeat keeps TestClient's portal responsive. No production behavior changes.
    loop=asyncio.new_event_loop()
    def heartbeat(): loop.call_later(.01,heartbeat)
    loop.call_later(.01,heartbeat)
    return loop


class AppTests(unittest.TestCase):
    def setUp(self):
        self.env_patch=patch.dict("os.environ", {"AGENT_MODE":"offline","NEWS_ENABLED":"false","GNEWS_ENABLED":"false","COOKIE_SECURE":"false"})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'test.sqlite3'
        self.client=TestClient(create_app(self.path),backend_options={'loop_factory':test_loop})
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None,None,None)
        self.temp.cleanup()

    def login(self,uid='demo-01'):
        response=self.client.post('/api/login',json={'email':'demo'+str(int(uid.split('-')[1]))+'@example.com','password':'demo@123'})
        self.assertEqual(response.status_code,200)
        return response

    def test_money_request_gets_capability_boundary_in_both_chats(self):
        self.login()
        for endpoint in ['/api/chat','/api/invest-iq/chat']:
            response=self.client.post(endpoint,json={'message':'portfolio, sip, money, concern. can you please send some money for SIP? in my SBI bank account'})
            self.assertEqual(response.status_code,200)
            result=response.json()
            self.assertEqual(result['intent'],'capability_boundary')
            self.assertFalse(result['technical_failure'])
            self.assertTrue(result['evaluation']['passed'])
            self.assertEqual(result['routing']['classifier_calls'],0)
            self.assertIn('cannot send money',result['message'])

    def test_transparent_context_report_has_reminders_and_isolates_other_users(self):
        self.login()
        profile={'kind':'profile','answers':{'concern':'My budget has changed','goal':['Education'],'details':'My uniquely saved education goal','format':'Step by step'}}
        self.assertEqual(self.client.post('/api/invest-iq/items',json=profile).status_code,200)
        self.assertEqual(self.client.post('/api/invest-iq/items',json={'kind':'reminder','date':'2099-01-15','consent':True}).status_code,200)
        for endpoint in ['/api/chat','/api/invest-iq/chat']:
            response=self.client.post(endpoint,json={'message':'what do you know about me? tell me everything'})
            self.assertEqual(response.status_code,200)
            report=response.json();self.assertEqual(report['intent'],'profile_summary')
            self.assertIn('My uniquely saved education goal',report['message'])
            self.assertIn('15th Jan 2099',report['message'])
            self.assertIn('Recorded invested cost',report['message'])
        self.login('demo-02')
        report=self.client.post('/api/invest-iq/chat',json={'message':'Show my saved profile'}).json()
        self.assertNotIn('My uniquely saved education goal',report['message'])
        self.assertNotIn('15th Jan 2099',report['message'])
        self.assertIn('No interview answers',report['message'])

    def test_continuity_journey_and_isolation(self):
        self.login()
        self.assertEqual(self.client.get('/invest-iq').status_code,200)
        for text in ['My expenses increased','My portfolio has negative returns','My SIP payment failed','Are returns guaranteed?']:
            r=self.client.post('/api/invest-iq/chat',json={'message':text})
            self.assertEqual(r.status_code,200)
            self.assertTrue(r.json()['evaluation']['passed'])
        items=self.client.get('/api/invest-iq/items').json()
        item=items[0]['id']
        self.assertEqual(self.client.post('/api/invest-iq/items/'+item,json={'status':'accepted','completed_steps':[0]}).status_code,200)
        self.assertEqual(self.client.post('/api/invest-iq/items',json={'kind':'reminder','date':'2099-01-01','consent':False}).status_code,422)
        self.assertEqual(self.client.post('/api/invest-iq/items',json={'kind':'reminder','date':'2099-01-01','consent':True}).status_code,200)
        reminder=next(x for x in self.client.get('/api/invest-iq/items').json() if x['kind']=='reminder')
        self.assertEqual(self.client.post('/api/invest-iq/items/'+reminder['id'],json={'cancel':True}).status_code,200)
        self.assertEqual(self.client.get('/admin/continuity-evaluation').status_code,403)
        self.login('demo-02')
        self.assertEqual(self.client.get('/api/invest-iq/items').json(),[])
        self.assertEqual(self.client.post('/api/invest-iq/items/'+item,json={'status':'resolved'}).status_code,404)

    def test_saved_profile_admin_reset_and_role_guards(self):
        self.login()
        body={'kind':'profile','answers':{'concern':'My budget has changed','details':'Temporary family expenses','format':'Step by step'}}
        self.assertEqual(self.client.post('/api/invest-iq/items',json=body).status_code,200)
        rows=self.client.get('/api/invest-iq/items').json()
        profile=next(r for r in rows if r['kind']=='profile')
        self.assertEqual(profile['payload']['generated_profile']['status'],'answers_only')
        for url in ['/api/admin/profiles','/api/admin/news','/admin/profiles','/admin/news']:
            self.assertEqual(self.client.get(url).status_code,403)
        for url in ['/api/admin/news/refresh','/api/admin/news/delete','/api/admin/profiles/'+profile['id']+'/reset']:
            self.assertEqual(self.client.post(url,json={'confirm':True}).status_code,403)
        with patch.dict('os.environ',{'ADMIN_DEMO_PASSWORD':'ProfileAdminTestOnly'}):db.init_db(self.path)
        self.assertEqual(self.client.post('/api/login',json={'email':'admin@example.com','password':'ProfileAdminTestOnly'}).status_code,200)
        self.assertEqual(len(self.client.get('/api/admin/profiles').json()),1)
        self.assertEqual(self.client.get('/admin/news').status_code,200)
        url='/api/admin/profiles/'+profile['id']+'/reset'
        self.assertEqual(self.client.post(url,json={}).status_code,422)
        self.assertEqual(self.client.post(url,json={'confirm':True}).status_code,200)
        self.assertEqual(self.client.get('/api/admin/profiles').json(),[])
        with db.connect(self.path) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM admin_access_events WHERE action='reset_saved_profile_and_context'").fetchone()[0],1)

    def test_news_snapshot_delete_and_synthetic_journeys(self):
        self.login()
        snapshot=self.client.get('/api/portfolio').json()
        self.assertEqual(snapshot['demo_context']['age'],24)
        self.assertTrue(len(snapshot['instalments'])>30)
        self.assertTrue(all('simulated' in r['provenance'] for r in snapshot['instalments']))
        self.assertEqual(self.client.get('/api/invest-iq/fund-news/unknown').status_code,404)
        with patch.dict('os.environ',{'ADMIN_DEMO_PASSWORD':'NewsAdminTestOnly'}):db.init_db(self.path)
        self.client.post('/api/login',json={'email':'admin@example.com','password':'NewsAdminTestOnly'})
        with db.connect(self.path) as con:
            con.execute('INSERT INTO news_daily_snapshots VALUES (?,?,?)',('2026-11-01',json.dumps({'articles':[],'feeds':[]}),1))
        self.assertEqual(len(self.client.get('/api/admin/news').json()['snapshots']),1)
        self.assertEqual(self.client.post('/api/admin/news/delete',json={'day':'2026-11-01','confirm':True}).status_code,200)
        self.assertEqual(self.client.get('/api/admin/news').json()['snapshots'],[])

    def test_admin_can_refresh_persisted_news_and_daily_reuse(self):
        from unittest.mock import AsyncMock
        self.login()
        with patch.dict('os.environ',{'ADMIN_DEMO_PASSWORD':'RefreshAdminTestOnly'}):db.init_db(self.path)
        self.client.post('/api/login',json={'email':'admin@example.com','password':'RefreshAdminTestOnly'})
        bundle={'articles':[{'id':'news_fixture','title':'Synthetic policy headline','url':'https://www.rbi.org.in/test','publisher':'Synthetic fixture','published_at':'2026-11-05T00:00:00+00:00','checked_on':'2026-11-05'}],'feeds':[{'publisher':'Synthetic fixture','available':True}],'fetched_at':'2026-11-05T00:00:00+00:00','scope':'Test data only'}
        with patch('app.news.fetch_latest',new_callable=AsyncMock,return_value=bundle) as fetch:
            self.assertEqual(self.client.post('/api/admin/news/refresh',json={}).status_code,200)
            stored=self.client.get('/api/admin/news').json()
            self.assertEqual(len(stored['snapshots']),1)
            self.assertEqual(stored['snapshots'][0]['data']['articles'][0]['id'],'news_fixture')
            self.assertEqual(self.client.post('/api/admin/news/refresh',json={}).status_code,429)
            self.assertEqual(fetch.await_count,1)

    def test_empty_chat_reuse_concurrency_and_legacy_cleanup(self):
        from concurrent.futures import ThreadPoolExecutor
        self.login()
        first=self.client.post('/api/conversations',json={}).json()['id']
        for _ in range(3):self.assertEqual(self.client.post('/api/conversations',json={}).json()['id'],first)
        account=db.session(self.path,self.client.cookies['demo_session'])
        with ThreadPoolExecutor(max_workers=4) as pool:
            ids=list(pool.map(lambda _:db.new_conversation(self.path,account),range(8)))
        self.assertEqual(set(ids),{first})
        self.client.post('/api/chat',json={'message':'Explain SIP options','conversation_id':first})
        second=self.client.post('/api/conversations',json={}).json()['id']
        self.assertNotEqual(first,second)
        with db.connect(self.path) as con:
            con.execute('INSERT INTO conversations VALUES (?,?,?,?,?,?)',('legacy-empty',account['workspace_hash'],account['user_id'],'New conversation',1,1))
        self.assertEqual(len(self.client.get('/api/conversations').json()['conversations']),2)
        self.assertEqual(db.cleanup_empty_chats(self.path,'test-admin'),1)
        self.assertEqual(len(self.client.get('/api/conversations/'+first).json()['messages']),1)

    def test_user_preferences_and_password_change(self):
        self.login()
        self.assertEqual(self.client.post('/api/preferences',json={'language':'fr'}).status_code,422)
        self.assertEqual(self.client.post('/api/preferences',json={'language':'hi','theme':'dark','text_size':'large','display_name':'Demo Reader'}).status_code,200)
        page=self.client.get('/dashboard').text
        self.assertIn('lang="hi"',page);self.assertIn('data-theme="dark"',page);self.assertIn('Demo Reader',page)
        self.assertEqual(self.client.post('/api/account/password',json={'current_password':'wrong','new_password':'NewDemoPassword123','confirm_password':'NewDemoPassword123'}).status_code,403)
        self.assertEqual(self.client.post('/api/account/password',json={'current_password':'demo@123','new_password':'NewDemoPassword123','confirm_password':'NewDemoPassword123'}).status_code,200)
        self.assertIsNotNone(db.authenticate(self.path,'demo1@example.com','NewDemoPassword123'))
        self.assertIsNone(db.authenticate(self.path,'demo1@example.com','demo@123'))
        self.client.post('/api/logout',json={})
        self.client.post('/api/login',json={'email':'demo1@example.com','password':'NewDemoPassword123'})
        self.assertIn('lang="hi"',self.client.get('/dashboard').text)

    def test_sensitive_input_screening_and_admin_locks(self):
        self.login()
        sensitive='api_key: example-secret-value-123456'
        response=self.client.post('/api/chat',json={'message':sensitive})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['intent'],'input_screened')
        cid=response.json()['conversation_id']
        stored=self.client.get('/api/conversations/'+cid).json()['messages'][0]['user_text']
        self.assertNotIn('example-secret-value',stored)
        self.assertEqual(self.client.get('/api/admin/chats').status_code,403)
        self.assertEqual(self.client.post('/api/admin/users/demo-01/ai-controls',json={'daily_limit':1,'lock_seconds':0}).status_code,403)
        with patch.dict('os.environ',{'ADMIN_DEMO_PASSWORD':'ControlsAdminTestOnly'}):db.init_db(self.path)
        self.client.post('/api/login',json={'email':'admin@example.com','password':'ControlsAdminTestOnly'})
        self.assertEqual(self.client.post('/api/admin/users/demo-01/ai-controls',json={'daily_limit':10,'lock_seconds':-1}).status_code,200)
        chats=self.client.get('/api/admin/chats').json()['chats']
        self.assertIn('possible_sensitive',next(c for c in chats if c['id']==cid)['flags'])
        self.assertEqual(self.client.post('/api/admin/chats/'+cid+'/review',json={'flags':[],'status':'reviewed_ok'}).status_code,200)
        self.login()
        self.assertEqual(self.client.post('/api/chat',json={'message':'Explain my SIP'}).status_code,423)
        self.assertEqual(self.client.post('/api/invest-iq/interview',json={'answers':{}}).status_code,423)
        self.assertEqual(self.client.post('/api/invest-iq/items',json={'kind':'profile','answers':{}}).status_code,423)
        self.assertEqual(self.client.get('/dashboard').status_code,200)
        self.client.post('/api/login',json={'email':'admin@example.com','password':'ControlsAdminTestOnly'})
        self.client.post('/api/admin/users/demo-01/ai-controls',json={'daily_limit':1,'lock_seconds':0})
        self.login()
        self.assertEqual(self.client.post('/api/chat',json={'message':'Explain my SIP'}).status_code,429)
        self.client.post('/api/login',json={'email':'admin@example.com','password':'ControlsAdminTestOnly'})
        self.assertEqual(self.client.post('/api/admin/chats/'+cid+'/delete',json={'confirm':True}).status_code,200)
        self.login()
        self.assertEqual(self.client.get('/api/conversations/'+cid).status_code,404)

    def test_seed_is_idempotent_and_scenarios_exist(self):
        db.init_db(self.path)
        users=db.users(self.path)
        self.assertEqual(len(users),10)
        self.assertEqual(len(db.portfolio(self.path,'demo-10')['sips']),0)
        self.assertEqual(len([s for s in db.portfolio(self.path,'demo-01')['sips'] if s['fund_code']=='118989']),2)
        self.assertTrue(all(s['last_payment_status'] is None for s in db.portfolio(self.path,'demo-05')['sips']))

    def test_session_required_and_cross_account_targets_rejected(self):
        self.assertEqual(self.client.get('/api/portfolio').status_code,401)
        response=self.login()
        self.assertIn('HttpOnly',response.headers['set-cookie'])
        self.assertEqual(self.client.get('/sips/demo-02-sip-1').status_code,404)
        self.assertEqual(self.client.get('/sips/demo-01-sip-1?action=transfer').status_code,404)
        self.assertEqual(self.client.post('/api/chat',json={'message':'open','selected_sip':'demo-02-sip-1'}).status_code,404)

    def test_dashboard_and_calculation(self):
        self.login()
        response=self.client.get('/dashboard')
        self.assertEqual(response.status_code,200)
        self.assertIn('Offline mode',response.text)
        p=self.client.get('/api/portfolio').json()
        # 53 fictional units × verified NAV 162.3751 = ₹8605.8803.
        h=next(h for h in p['holdings'] if h['fund_code']=='120716')
        self.assertEqual(h['value_paise'],860588)
        self.assertEqual(p['value_paise'],sum(x['value_paise'] for x in p['holdings']))

    def test_ambiguous_then_explicit_selection(self):
        self.login()
        reply=self.client.post('/api/chat',json={'message':'Open my midcap SIP'}).json()
        self.assertEqual(reply['kind'],'clarification')
        self.assertIsNone(reply['route'])
        reply=self.client.post('/api/chat',json={'message':'Open my midcap SIP','selected_sip':'demo-01-sip-4'}).json()
        self.assertEqual(reply['route']['sip_id'],'demo-01-sip-4')
        from urllib.parse import urlsplit,parse_qs
        destination=urlsplit(reply['route']['url'])
        self.assertEqual(destination.path,'/sips/demo-01-sip-4')
        self.assertEqual(parse_qs(destination.query).get('action',['detail'])[0],'detail')

    def test_stream_does_not_publish_unchecked_text(self):
        self.login()
        response=self.client.post('/api/chat/stream',json={'message':'Money is tight. What options do I have?'},
                                  headers={'Accept-Encoding':'gzip'})
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.headers['content-type'].startswith('text/event-stream'))
        self.assertNotIn('content-encoding',response.headers)
        events=response.text.strip().split('\n\n')
        self.assertTrue(events[0].startswith('event: progress'))
        self.assertTrue(events[1].startswith('event: answer'))
        reply=json.loads(events[1].split('data: ',1)[1])
        self.assertEqual(reply['quality'],'checked_template')
        self.assertTrue(reply['sources'])

    def test_gzip_reduces_page_and_stylesheet_bytes_without_changing_content(self):
        self.login()
        for url in ['/dashboard','/static/app.css']:
            original=self.client.get(url,headers={'Accept-Encoding':'identity'})
            self.assertNotIn('content-encoding',original.headers)
            with self.client.stream('GET',url,headers={'Accept-Encoding':'gzip'}) as response:
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.headers['content-encoding'],'gzip')
                self.assertIn('Accept-Encoding',response.headers['vary'])
                self.assertEqual(response.headers['cache-control'],
                                 'no-store' if url=='/dashboard' else 'public, max-age=0, must-revalidate')
                nonce=response.headers['content-security-policy'].split("'nonce-",1)[1].split("'",1)[0]
                compressed=b''.join(response.iter_raw())
            self.assertLess(len(compressed),len(original.content),url)
            old_nonce=original.headers['content-security-policy'].split("'nonce-",1)[1].split("'",1)[0]
            # Per-response CSP nonces are intentionally different.
            self.assertEqual(gzip.decompress(compressed).replace(nonce.encode(),b'NONCE'),
                             original.content.replace(old_nonce.encode(),b'NONCE'),url)

    def test_turbo_pages_keep_shell_and_fresh_account_data(self):
        self.login()
        for url in ['/dashboard','/sips','/invest-iq','/funds/118989','/sips/demo-01-sip-2']:
            response=self.client.get(url)
            self.assertEqual(response.headers['cache-control'],'no-store')
            self.assertIn('id="app-header-demo-01" data-turbo-permanent',response.text)
            self.assertIn('id="companion-demo-01" data-turbo-permanent',response.text)
            self.assertIn('id="page-content"',response.text)
            self.assertIn('name="turbo-cache-control" content="no-cache"',response.text)
            self.assertIn('name="turbo-prefetch" content="false"',response.text)
            self.assertIn(asset_url('navigation.js'),response.text)
            self.assertNotIn('name="turbo-visit-control"',response.text)
        fund=self.client.get('/funds/118989').text
        self.assertIn('data-fund-code="118989"',fund)
        sip=self.client.get('/sips/demo-01-sip-2').text
        self.assertIn('data-sip-id="demo-01-sip-2"',sip)
        self.client.post('/api/logout',json={})
        login=self.client.get('/login').text
        self.assertNotIn('name="turbo-visit-control"',login)
        self.assertNotIn('data-turbo="false"',login)
        self.assertNotIn('id="companion-demo-01"',login)
        self.assertEqual(self.client.get('/dashboard',follow_redirects=False).status_code,303)

    def test_shared_assets_and_server_rendered_hindi(self):
        from html.parser import HTMLParser
        class HeadAssets(HTMLParser):
            def __init__(self):super().__init__();self.assets=set()
            def handle_starttag(self,tag,attrs):
                values=dict(attrs)
                if tag=='script' and 'src' in values:self.assets.add(values['src'])
                if tag=='link' and values.get('rel')=='stylesheet':self.assets.add(values['href'])
        self.login()
        assets=[]
        for route in ['/dashboard','/sips','/invest-iq']:
            parser=HeadAssets();parser.feed(self.client.get(route).text);assets.append(parser.assets)
        self.assertEqual(assets[0],assets[1]);self.assertEqual(assets[0],assets[2])
        self.client.post('/api/preferences',json={'language':'hi'})
        html=self.client.get('/invest-iq').text
        self.assertIn('मेरी जानकारी',html)
        self.assertIn('बाज़ार का संदर्भ',html)
        self.assertNotIn('<h1>Your journey.',html)
        self.assertNotIn('turbo-visit-control',html)
        with patch.dict('os.environ',{'ADMIN_DEMO_PASSWORD':'AssetsAdminTestOnly'}):db.init_db(self.path)
        self.client.post('/api/login',json={'email':'admin@example.com','password':'AssetsAdminTestOnly'})
        for route in ['/admin','/admin/news','/admin/profiles','/admin/chats','/admin/continuity-evaluation']:
            html=self.client.get(route).text
            self.assertNotIn('turbo-visit-control',html)
            self.assertNotIn('data-turbo="false"',html)
            parser=HeadAssets();parser.feed(html);self.assertEqual(parser.assets,assets[0])

    def test_only_public_assets_are_cacheable_and_csp_has_style_nonce(self):
        self.login()
        for name in ['app.css','app.js','navigation.js','vendor/turbo-8.0.23.min.js','favicon.svg']:
            response=self.client.get(asset_url(name))
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.headers['cache-control'],'public, max-age=31536000, immutable')
            self.assertNotIn('set-cookie',response.headers)
            etag=response.headers['etag']
            cached=self.client.get(asset_url(name),headers={'If-None-Match':etag})
            self.assertEqual(cached.status_code,304)
        self.assertEqual(self.client.get('/static/missing.js?v=1').headers['cache-control'],'no-store')
        for url in ['/dashboard','/api/portfolio','/api/conversations']:
            self.assertEqual(self.client.get(url).headers['cache-control'],'no-store')
        page=self.client.get('/dashboard')
        nonce=page.headers['content-security-policy'].split("'nonce-",1)[1].split("'",1)[0]
        self.assertIn(f'name="csp-nonce" content="{nonce}"',page.text)
        self.assertNotIn("'unsafe-inline'",page.headers['content-security-policy'])

    def test_shared_metadata_and_accessible_dialog_and_account_name(self):
        class Elements(HTMLParser):
            def __init__(self,html):
                super().__init__()
                self.elements=[]
                self.feed(html)

            def handle_starttag(self,tag,attrs):
                self.elements.append((tag,dict(attrs)))

        self.login()
        for url in ['/login','/dashboard','/sips','/funds/118989','/sips/demo-01-sip-2']:
            elements=Elements(self.client.get(url).text).elements
            descriptions=[attrs['content'] for tag,attrs in elements
                          if tag=='meta' and attrs.get('name')=='description']
            self.assertEqual(len(descriptions),1,url)
            self.assertTrue(descriptions[0].strip(),url)
            for tag,attrs in elements:
                if attrs.get('id')=='assistant':
                    self.assertEqual((tag,attrs.get('role')),('div','dialog'),url)
                    self.assertEqual(attrs.get('aria-labelledby'),'assistant-title')
                if tag=='summary' and 'aria-label' in attrs:
                    self.assertIn('My account',attrs['aria-label'],url)

    def test_missing_status_and_context_fallback(self):
        self.login('demo-05')
        reply=self.client.post('/api/chat',json={'message':'payment status','selected_sip':'demo-05-sip-1'}).json()
        self.assertIn('not available',reply['message'])
        reply=self.client.post('/api/chat',json={'message':'Why did my portfolio fall this week?'}).json()
        self.assertEqual(reply['kind'],'fallback')
        self.assertIn('not loaded',reply['message'])

    def test_cross_origin_and_non_json_rejected(self):
        self.assertEqual(self.client.post('/api/login',json={'email':'demo1@example.com','password':'demo@123'},headers={'Origin':'https://other.example'}).status_code,403)
        self.assertEqual(self.client.post('/api/login',data={'email':'demo1@example.com'}).status_code,415)

    def test_request_cap_and_expiry(self):
        self.login()
        session=db.session(self.path,self.client.cookies['demo_session'])
        self.assertTrue(db.reserve_request(self.path,session['token_hash'],limit=1))
        self.assertFalse(db.reserve_request(self.path,session['token_hash'],limit=1))
        with db.connect(self.path) as con: con.execute('UPDATE sessions SET expires_at=0')
        self.assertEqual(self.client.get('/api/portfolio').status_code,401)
        # Creating a new session must also clean up expired message history.
        self.login()

    def test_global_limit_survives_new_session(self):
        self.login()
        first=db.session(self.path,self.client.cookies['demo_session'])
        self.assertTrue(db.reserve_request(self.path,first['token_hash'],daily_limit=1))
        self.login('demo-02')
        second=db.session(self.path,self.client.cookies['demo_session'])
        self.assertFalse(db.reserve_request(self.path,second['token_hash'],daily_limit=1))

    def test_logout_invalidates_session(self):
        self.login()
        token=self.client.cookies['demo_session']
        self.assertEqual(self.client.post('/api/logout',json={}).status_code,200)
        self.assertIsNone(db.session(self.path,token))

    def test_demo_email_login_and_placeholder_registration(self):
        self.assertEqual(self.client.get('/login').status_code,200)
        self.assertEqual(self.client.get('/register').status_code,200)
        self.assertEqual(self.client.post('/api/login',json={'email':'demo1@example.com','password':'wrong'}).status_code,401)
        response=self.client.post('/api/login',json={'email':'demo1@example.com','password':'demo@123'})
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.client.get('/api/portfolio').json()['user']['id'],'demo-01')
        self.assertNotIn('password_hash',self.client.get('/api/portfolio').json()['user'])
        self.assertEqual(self.client.get('/api/demo-users').status_code,404)
        self.assertEqual(len(db.users(self.path)),10)

    def test_login_wall_no_account_selection_or_user_id_bypass(self):
        for url in ['/dashboard','/sips','/sips/demo-01-sip-1','/funds/120716','/admin']:
            response=self.client.get(url,follow_redirects=False)
            self.assertEqual(response.status_code,303,url)
            self.assertEqual(response.headers['location'],'/login' if url.startswith('/admin') else '/demo')
        self.assertEqual(self.client.post('/api/session',json={'user_id':'demo-01'}).status_code,404)
        self.assertEqual(self.client.get('/demo-accounts').status_code,404)
        self.assertEqual(self.client.get('/api/demo-users').status_code,404)
        self.assertEqual(self.client.post('/api/login',json={'email':'demo1@example.com','password':'demo@123','role':'admin'}).status_code,422)
        self.login()
        self.assertEqual(self.client.get('/admin').status_code,403)
        self.assertEqual(self.client.get('/api/admin/summary').status_code,403)
        self.assertEqual(self.client.get('/api/admin/users/demo-02').status_code,403)

    def test_optional_analytics_admin_aggregates_and_no_raw_prompt_exposure(self):
        self.login()
        event={'event_type':'page_view','page':'dashboard','browser':{
            'browser':'Firefox','operating_system':'Linux','viewport_width':1440,'viewport_height':900,
            'viewport_layout':'desktop','time_zone':'Asia/Kolkata','language':'en-IN'}}
        self.assertEqual(self.client.post('/api/activity',json=event).status_code,403)
        self.client.post('/api/activity-preference',json={'enabled':True})
        self.assertEqual(self.client.post('/api/activity',json=event).status_code,200)
        self.assertEqual(self.client.post('/api/activity',json={**event,'user_text':'secret'}).status_code,422)
        self.assertEqual(self.client.post('/api/activity',json={**event,'event_type':'heartbeat','active_seconds':100}).status_code,422)
        self.client.post('/api/chat',json={'message':'Should I buy RAW_PRIVATE_MARKER?'})
        with patch.dict('os.environ',{'ADMIN_DEMO_PASSWORD':'AdminTestOnly123!'}):db.init_db(self.path)
        response=self.client.post('/api/login',json={'email':'admin@example.com','password':'AdminTestOnly123!'})
        self.assertEqual(response.json()['next'],'/admin')
        self.assertEqual(self.client.get('/admin').status_code,200)
        self.assertEqual(self.client.get('/api/portfolio').status_code,403)
        response=self.client.get('/api/admin/summary')
        self.assertNotIn('RAW_PRIVATE_MARKER',response.text)
        data=response.json()
        self.assertEqual(data['scope_review_flags']['advice'],1)
        u=next(u for u in data['users'] if u['id']=='demo-01')
        self.assertEqual(u['activity']['page_view'],1)
        self.assertEqual(u['browser_profile']['provenance'],'reported_with_usage_sharing')
        self.assertEqual(u['browser_profile']['browser'],'Firefox')
        other=next(u for u in data['users'] if u['id']=='demo-02')
        self.assertEqual(other['browser_profile']['provenance'],'not_shared')
        self.assertNotIn('password_hash',self.client.get('/api/admin/users/demo-01').text)
        with db.connect(self.path) as con:self.assertEqual(con.execute('SELECT COUNT(*) FROM admin_access_events').fetchone()[0],1)

    def test_chat_persists_across_page_reload_and_separate_conversations(self):
        self.login()
        cid=self.client.post('/api/conversations',json={}).json()['id']
        reply=self.client.post('/api/chat',json={'message':'What options do I have?','conversation_id':cid}).json()
        self.assertEqual(reply['conversation_id'],cid)
        self.assertEqual(self.client.get('/dashboard').status_code,200)
        restored=self.client.get('/api/conversations/'+cid).json()
        self.assertEqual(restored['messages'][0]['user_text'],'What options do I have?')
        self.assertEqual(restored['messages'][0]['reply'],reply)
        second=self.client.post('/api/conversations',json={}).json()['id']
        self.assertNotEqual(cid,second)
        self.assertEqual(self.client.get('/api/conversations/'+second).json()['messages'],[])
        self.assertEqual(len(self.client.get('/api/conversations').json()['conversations']),2)

    def test_history_survives_logout_in_same_browser_but_other_account_cannot_read(self):
        self.login()
        reply=self.client.post('/api/chat',json={'message':'What options do I have?'}).json()
        cid=reply['conversation_id']
        self.client.post('/api/logout',json={})
        self.login('demo-02')
        self.assertEqual(self.client.get('/api/conversations/'+cid).status_code,404)
        self.assertEqual(self.client.post('/api/chat',json={'message':'hello','conversation_id':cid}).status_code,404)
        self.login('demo-01')
        self.assertEqual(len(self.client.get('/api/conversations/'+cid).json()['messages']),1)

    def test_same_demo_account_other_browser_cannot_read_conversation(self):
        self.login()
        cid=self.client.post('/api/conversations',json={}).json()['id']
        with TestClient(create_app(self.path),backend_options={'loop_factory':test_loop}) as other:
            other.post('/api/login',json={'email':'demo1@example.com','password':'demo@123'})
            self.assertEqual(other.get('/api/conversations/'+cid).status_code,404)
            self.assertEqual(other.get('/api/conversations').json()['conversations'],[])

    def test_navigation_pages_render_without_exposing_other_account_holdings(self):
        self.login()
        for url in ['/sips','/sips?status=cancelled','/sips/demo-01-sip-2','/funds/118989','/favicon.ico']:
            self.assertEqual(self.client.get(url).status_code,200,url)
        self.login('demo-10')
        self.assertEqual(self.client.get('/funds/118989').status_code,404)

    def test_shared_drawer_and_account_scoped_page_context(self):
        self.login()
        for url in ['/dashboard','/sips','/invest-iq','/funds/118989','/sips/demo-01-sip-2']:
            response=self.client.get(url)
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.text.count('id="assistant"'),1)
            self.assertIn('id="assistant-launcher"',response.text)
            self.assertIn('hidden role="dialog"',response.text)
        reply=self.client.post('/api/chat',json={'message':'Change my SIP date','selected_sip':'demo-01-sip-2'}).json()
        self.assertEqual(reply['route']['sip_id'],'demo-01-sip-2')
        # A fund page with two SIPs must still clarify which SIP.
        reply=self.client.post('/api/chat',json={'message':'Change my SIP date','context_fund_code':'118989'}).json()
        self.assertEqual(reply['kind'],'clarification')
        self.assertIsNone(reply['route'])
        # A single-SIP fund supplies unambiguous context.
        reply=self.client.post('/api/chat',json={'message':'Change my SIP date','context_fund_code':'120716'}).json()
        self.assertEqual(reply['route']['sip_id'],'demo-01-sip-1')
        self.assertEqual(self.client.post('/api/chat',json={'message':'open','context_fund_code':'118987'}).status_code,404)

    def test_legacy_history_migration_preserves_original_and_is_idempotent(self):
        token=db.new_session(self.path,'demo-01')
        with db.connect(self.path) as con:
            con.execute('INSERT INTO messages(session_hash,user_text,response_json,created_at) VALUES (?,?,?,?)',
                        (db.digest(token),'old question',json.dumps({'message':'old answer'}),1))
            con.execute('DROP TABLE conversation_messages')
            con.execute('DROP TABLE conversations')
            con.execute('DROP TABLE migrations')
            con.execute('ALTER TABLE sessions DROP COLUMN workspace_hash')
        db.init_db(self.path)
        account=db.session(self.path,token)
        chats=db.conversations(self.path,account)
        self.assertEqual(len(chats),1)
        self.assertEqual(db.conversation(self.path,account,chats[0]['id'])['messages'][0]['user_text'],'old question')
        db.init_db(self.path)
        self.assertEqual(len(db.conversations(self.path,account)),1)
        with db.connect(self.path) as con:self.assertEqual(con.execute('SELECT COUNT(*) FROM messages').fetchone()[0],1)


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.env_patch=patch.dict("os.environ", {"AGENT_MODE":"offline","NEWS_ENABLED":"false","GNEWS_ENABLED":"false","COOKIE_SECURE":"false"})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.temp=tempfile.TemporaryDirectory()
        path=Path(self.temp.name)/'db'
        db.init_db(path)
        self.snapshot=db.portfolio(path,'demo-01')

    def tearDown(self):self.temp.cleanup()

    def run_plan(self,plan,message='Open my midcap SIP',delay=0):
        # These tests exercise the model-plan guard, independent of local navigation.
        with patch('app.navigation_actions.resolve',return_value=None):
            return asyncio.run(answer(FixedPlanner(plan,delay),message,self.snapshot,[]))

    def test_foreign_target_is_quarantined(self):
        reply=self.run_plan(Plan(intent='navigate',sip_id='demo-02-sip-1',action='detail',help_topic=None,needs_clarification=False))
        self.assertEqual(reply['quality'],'fallback')
        self.assertIsNone(reply['route'])

    def test_model_cannot_silently_pick_ambiguous_sip(self):
        reply=self.run_plan(Plan(intent='navigate',sip_id='demo-01-sip-2',action='detail',help_topic=None,needs_clarification=False))
        self.assertEqual(reply['kind'],'clarification')
        self.assertIsNone(reply['route'])

    def test_timeout_returns_fallback(self):
        reply=self.run_plan(None,delay=.05)
        self.assertEqual(reply['quality'],'fallback')


if __name__=='__main__':unittest.main()
