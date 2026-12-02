"""Public demo isolation and server-enforced session lifecycle. No paid API calls."""
import time
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import db, demo_access
from app.main import create_app
from tests import test_mvp
test_loop=test_mvp.test_loop

class PublicDemoTests(unittest.TestCase):
    setUp=test_mvp.AppTests.setUp
    tearDown=test_mvp.AppTests.tearDown
    def test_public_entry_and_private_routes(self):
        self.assertEqual(self.client.get('/demo').status_code,200)
        self.assertEqual(self.client.get('/dashboard',follow_redirects=False).headers['location'],'/demo')
        self.assertEqual(self.client.get('/admin',follow_redirects=False).headers['location'],'/login')
        self.assertEqual(self.client.get('/api/portfolio').status_code,401)
        response=self.client.post('/api/demo/start',json={'guided':True,'role':'admin','user_id':'admin'})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['next'],'/dashboard?tour=1')
        account=db.session(self.path,self.client.cookies['demo_session'])
        self.assertEqual(account['role'],'investor')
        self.assertTrue(account['is_public_demo'])
        self.assertEqual(self.client.get('/api/admin/summary').status_code,403)
        self.assertEqual(self.client.get('/admin').status_code,403)
        self.assertNotIn('data-account-dialog="password-dialog"',self.client.get('/dashboard').text)
        self.assertEqual(self.client.post('/api/account/password',json={}).status_code,422)
        self.assertIn('product-tour',self.client.get('/dashboard').text)

    def test_new_visitors_get_copies_without_shared_edits(self):
        first=self.client.post('/api/demo/start',json={}).json()['user_id']
        source=db.portfolio(self.path,'demo-01')
        portfolio=self.client.get('/api/portfolio').json()
        self.assertTrue(portfolio['holdings'])
        self.assertEqual(portfolio['background']['country'],'India')
        self.assertEqual(sum(s['amount_paise'] for s in portfolio['sips']),portfolio['background']['sip_rupees']*100)
        self.assertEqual(sum(t['amount_paise'] for t in portfolio['instalments'] if t['status']=='successful'),portfolio['invested_paise'])
        with db.connect(self.path) as con:
            self.assertIsNone(con.execute('SELECT password_hash FROM users WHERE id=?',(first,)).fetchone()[0])
            self.assertEqual(con.execute('SELECT COUNT(*) FROM sip_instalments t JOIN sips s ON s.id=t.sip_id WHERE s.user_id=?',(first,)).fetchone()[0],len(portfolio['instalments']))
        self.assertEqual(self.client.post('/api/invest-iq/items',json={'kind':'profile','answers':{'details':'Visitor one private goal'}}).status_code,200)
        convo=self.client.post('/api/conversations',json={}).json()['id']
        self.client.post('/api/preferences',json={'display_name':'Visitor One'})
        with TestClient(create_app(self.path),backend_options={'loop_factory':test_loop}) as other:
            second=other.post('/api/demo/start',json={}).json()['user_id']
            self.assertNotEqual(first,second)
            self.assertNotIn('Visitor one private goal',other.get('/api/invest-iq/items').text)
            self.assertEqual(other.get('/api/conversations/'+convo).status_code,404)
            self.assertNotIn('Visitor One',other.get('/dashboard').text)
            self.assertEqual(other.get('/sips/'+source['sips'][0]['id']).status_code,404)
        self.assertEqual(db.portfolio(self.path,'demo-01')['user']['name'],source['user']['name'])

    def test_resume_is_idempotent_and_keeps_ai_allowance(self):
        first=self.client.post('/api/demo/start',json={}).json()
        token=self.client.cookies['demo_session']
        account=db.session(self.path,token)
        with db.connect(self.path) as con:
            con.execute('UPDATE sessions SET request_count=7 WHERE token_hash=?',(account['token_hash'],))
        second=self.client.post('/api/demo/start',json={}).json()
        self.assertTrue(second['resumed']);self.assertEqual(first['user_id'],second['user_id'])
        self.assertEqual(self.client.cookies['demo_session'],token)
        self.assertEqual(db.session(self.path,token)['request_count'],7)
        with db.connect(self.path) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM public_demo_workspaces').fetchone()[0],1)
            self.assertEqual(con.execute('SELECT daily_limit FROM user_ai_controls WHERE user_id=?',(first['user_id'],)).fetchone()[0],40)

    def test_idle_expiry_cannot_be_bypassed_by_workspace_cookie(self):
        uid=self.client.post('/api/demo/start',json={}).json()['user_id']
        token=self.client.cookies['demo_session'];workspace=db.digest(self.client.cookies['public_demo_workspace'])
        with db.connect(self.path) as con:con.execute('UPDATE public_demo_workspaces SET last_seen_at=? WHERE user_id=?',(int(time.time())-1801,uid))
        self.assertEqual(self.client.get('/api/portfolio').status_code,401)
        with self.assertRaises(demo_access.DemoError):demo_access.start(self.path,workspace,token)
        self.assertNotEqual(self.client.post('/api/demo/start',json={}).json()['user_id'],uid)
        self.assertIsNone(db.session(self.path,token))

    def test_logout_revokes_old_token_and_stale_workspace_cannot_restore(self):
        uid=self.client.post('/api/demo/start',json={}).json()['user_id']
        token=self.client.cookies['demo_session'];visitor=self.client.cookies['public_demo_workspace']
        self.assertEqual(self.client.post('/api/logout',json={}).status_code,200)
        self.assertNotIn('demo_session',self.client.cookies)
        self.assertNotIn('public_demo_workspace',self.client.cookies)
        self.assertIsNone(db.session(self.path,token))
        self.client.cookies.set('public_demo_workspace',visitor)
        self.assertNotEqual(self.client.post('/api/demo/start',json={}).json()['user_id'],uid)
        with self.assertRaises(demo_access.DemoError):demo_access.start(self.path,db.digest(visitor),token)

    def test_absolute_expiry_and_background_activity_do_not_extend_session(self):
        uid=self.client.post('/api/demo/start',json={}).json()['user_id']
        token=self.client.cookies['demo_session'];before=int(time.time())-120
        with db.connect(self.path) as con:con.execute('UPDATE public_demo_workspaces SET last_seen_at=? WHERE user_id=?',(before,uid))
        self.client.get('/api/activity-preference')
        self.client.post('/api/activity',json={'event_type':'heartbeat','page':'/dashboard'})
        with db.connect(self.path) as con:self.assertEqual(con.execute('SELECT last_seen_at FROM public_demo_workspaces WHERE user_id=?',(uid,)).fetchone()[0],before)
        self.assertEqual(self.client.get('/api/portfolio').status_code,200)
        with db.connect(self.path) as con:
            self.assertGreater(con.execute('SELECT last_seen_at FROM public_demo_workspaces WHERE user_id=?',(uid,)).fetchone()[0],before)
            con.execute('UPDATE sessions SET expires_at=? WHERE token_hash=?',(int(time.time())-1,db.digest(token)))
        self.assertEqual(self.client.get('/api/portfolio').status_code,401)
        self.assertNotEqual(self.client.post('/api/demo/start',json={}).json()['user_id'],uid)

    def test_public_start_cap_and_csrf_and_cookie_flags(self):
        self.assertEqual(self.client.post('/api/demo/start',json={},headers={'Origin':'https://evil.example'}).status_code,403)
        self.assertEqual(self.client.post('/api/demo/start',data='anything').status_code,415)
        with patch.dict('os.environ',{'PUBLIC_DEMO_DAILY_START_LIMIT':'1'}):
            response=self.client.post('/api/demo/start',json={})
            cookies=response.headers.get_list('set-cookie')
            self.assertTrue(all('HttpOnly' in c and 'SameSite=lax' in c for c in cookies))
            self.client.cookies.clear()
            self.assertEqual(self.client.post('/api/demo/start',json={}).status_code,429)

    def test_anonymous_preferences_cannot_edit_account(self):
        self.assertEqual(self.client.post('/api/preferences',json={'theme':'dark'}).status_code,200)
        self.assertIn('data-theme="dark"',self.client.get('/demo').text)
        self.assertEqual(self.client.post('/api/preferences',json={'theme':'invalid'}).status_code,422)
        self.assertEqual(self.client.post('/api/preferences',json={'display_name':'Admin'}).status_code,422)


    def test_vercel_always_sets_secure_http_only_cookies(self):
        with patch.dict('os.environ',{'VERCEL':'1','COOKIE_SECURE':'false'}):
            with TestClient(create_app(self.path),base_url='https://testserver',backend_options={'loop_factory':test_loop}) as secure_client:
                response=secure_client.post('/api/demo/start',json={})
                self.assertEqual(response.status_code,200)
                self.assertTrue(all('Secure' in c and 'HttpOnly' in c for c in response.headers.get_list('set-cookie')))

    def test_admin_can_inspect_runtime_users_without_fabricated_browser_data(self):
        uid=self.client.post('/api/demo/start',json={}).json()['user_id']
        admin_token=db.new_session(self.path,'admin')
        self.client.cookies.clear()
        self.client.cookies.set('demo_session',admin_token)
        self.assertEqual(self.client.get('/admin').status_code,200)
        detail=self.client.get('/api/admin/users/'+uid)
        self.assertEqual(detail.status_code,200)
        self.assertEqual(detail.json()['browser_profile']['provenance'],'not_shared')
        self.assertIsNone(detail.json()['browser_profile']['viewport_width'])

    def test_identity_upgrade_cleans_only_old_placeholder_preferences(self):
        uid=self.client.post('/api/demo/start',json={}).json()['user_id']
        account=db.session(self.path,self.client.cookies['demo_session'])
        with db.connect(self.path) as con:
            con.execute("UPDATE users SET name='Demo investor' WHERE id=?",(uid,))
            con.execute('INSERT INTO user_preferences VALUES (?,?,?,?,?,?)',(uid,account['workspace_hash'],'Demo investor','en','light','standard'))
            con.execute('INSERT INTO user_preferences VALUES (?,?,?,?,?,?)',(uid,'other-workspace','Personal Name','en','light','standard'))
            con.execute("DELETE FROM migrations WHERE name='investor-identities-v1'")
        db.init_db(self.path)
        with db.connect(self.path) as con:
            self.assertEqual(con.execute('SELECT name FROM users WHERE id=?',(uid,)).fetchone()[0],'Investor')
            values={r['workspace_hash']:r['display_name'] for r in con.execute('SELECT workspace_hash,display_name FROM user_preferences WHERE user_id=?',(uid,)).fetchall()}
            self.assertEqual(values[account['workspace_hash']],'Investor')
            self.assertEqual(values['other-workspace'],'Personal Name')
