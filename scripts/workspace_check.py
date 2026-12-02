"""Isolated workspace browser regression. Uses synthetic news, no paid model/provider calls."""
import json,os,subprocess,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[2];mvp=root/'mvp';out=root/'design-plans/evidence/invest-iq-workspace-2026-11-06';out.mkdir(parents=True,exist_ok=True)
fixture={'articles':[{'id':'synthetic_'+str(i),'title':('A synthetic long headline about economic conditions and the reported policy setting '*3 if i==0 else 'Synthetic source-linked report '+str(i)),'description':'Software fixture for layout verification. This is not a real news report.','url':'https://example.com/report/'+str(i),'publisher':'Synthetic publisher','published_at':'2026-11-06T01:00:00+00:00','provider':'gnews','topic_label':'India economy' if i%2==0 else 'World · rates','region':'india' if i%2==0 else 'world','analysis':{'tone':'mixed' if i%2 else 'not_assessed','evidence_quote':'economic conditions','method':'Synthetic UI fixture only.'},'relevance_label':'Budget background','mentioned_schemes':['Synthetic scheme'] if i==5 else [],'context_explanation':'This provides wider economic background. It does not establish a fund impact.'} for i in range(7)],'fetched_at':'2026-11-06T13:00:00+00:00','snapshot_day':'2026-11-06','delay_hours':12,'collection_status':'collected','tone_counts':{'mixed':3,'not_assessed':4},'article_count':7}
with tempfile.TemporaryDirectory() as tmp:
 env={**os.environ,'DATABASE_BACKEND':'sqlite','DATABASE_PATH':str(Path(tmp)/'test.sqlite3'),'AGENT_MODE':'offline','NEWS_ENABLED':'true','NEWS_BACKGROUND_ENABLED':'false','GNEWS_ENABLED':'false','COOKIE_SECURE':'false'}
 log=open('/tmp/iq-workspace-ui-server.log','w');server=subprocess.Popen([str(mvp/'.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8884'],cwd=mvp,env=env,stdout=log,stderr=log)
 try:
  for _ in range(100):
   try:urllib.request.urlopen('http://127.0.0.1:8884/health',timeout=1);break
   except Exception:time.sleep(.1)
  with sync_playwright() as p:
   browser=p.chromium.launch(headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));requests=[]
   page.route('**/api/invest-iq/news',lambda route:(requests.append('news'),route.fulfill(json=fixture))[-1])
   login=page.request.post('http://127.0.0.1:8884/api/login',data={'email':'demo1@example.com','password':'demo@123'});assert login.ok
   page.goto('http://127.0.0.1:8884/invest-iq');expect(page.locator('#iq-view-conversation')).to_be_visible();assert page.locator('[role=tabpanel]:visible').count()==1
   assert not requests,'News should load only when needed'
   page.locator('#iq-tab-news').click();page.locator('.iq-news-card').first.wait_for();assert len(requests)==1
   assert page.locator('.iq-news-card').count()==3
   page.locator('#iq-news-more').click();assert page.locator('.iq-news-card').count()==6
   page.locator('[data-news-filter=scheme]').click();assert page.locator('.iq-news-card').count()==1
   page.locator('#iq-tab-conversation').click();page.locator('#iq-tab-news').click();assert len(requests)==1
   page.locator('[data-news-filter=all]').click();page.locator('.iq-news-card').first.get_by_role('button',name='Ask Invest IQ').click();expect(page.locator('#iq-view-conversation')).to_be_visible();page.locator('.iq-turn-user').wait_for();assert page.locator('.iq-turn-user').count()==1
   page.locator('#iq-tab-context').click();page.locator('#iq-interview-start').click();expect(page.locator('#iq-context-dialog')).to_be_visible();assert page.locator('#iq-context-dialog #iq-context-panel').count()==1
   page.get_by_label('My budget has changed',exact=True).check();page.locator('#iq-interview-stage').get_by_role('button',name='Continue',exact=True).click();assert page.locator('#iq-context-dialog .account-dialog-body').evaluate('(e)=>e.scrollTop')==0
   page.locator('#iq-context-dialog .account-dialog-close').click() if page.locator('#iq-context-dialog .account-dialog-close').count() else page.get_by_role('button',name='Close context interview',exact=True).click()
   expect(page.locator('#iq-view-context #iq-context-panel')).to_be_visible()
   page.locator('#iq-tab-news').click();page.reload();expect(page.locator('#iq-view-news')).to_be_visible();assert page.locator('#iq-tab-news').get_attribute('aria-selected')=='true'
   page.locator('#iq-tab-news').focus();page.keyboard.press('Home');expect(page.locator('#iq-tab-conversation')).to_be_focused();page.keyboard.press('ArrowRight');expect(page.locator('#iq-tab-context')).to_be_focused()
   checks=[]
   for width in [1440,1024,768,390]:
    page.set_viewport_size({'width':width,'height':1000})
    for theme in ['light','dark']:
     page.evaluate('(t)=>{document.documentElement.dataset.theme=t;document.body.dataset.theme=t}',theme)
     for view in ['conversation','context','news']:
      page.locator('#iq-tab-'+view).click();page.wait_for_timeout(70)
      assert page.locator('[role=tabpanel]:visible').count()==1
      assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,theme,view)
      page.screenshot(path=str(out/f'{view}-{width}-{theme}.png'),full_page=True);checks.append({'width':width,'theme':theme,'view':view,'no_overflow':True})
   page.set_viewport_size({'width':390,'height':1000});page.evaluate('document.documentElement.dataset.textSize="larger"')
   for view in ['conversation','context','news']:
    page.locator('#iq-tab-'+view).click();assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),('large text',view)
   # A language switch keeps the selected pane and uses the Hindi labels.
   page.request.post('http://127.0.0.1:8884/api/preferences',data={'theme':'dark','text_size':'larger'});page.locator('#iq-tab-news').click();page.get_by_role('button',name='हिन्दी',exact=True).click();expect(page.locator('html')).to_have_attribute('lang','hi');expect(page.locator('#iq-view-news')).to_be_visible();assert 'बाज़ार' in page.locator('#iq-tab-news').inner_text()
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),'Hindi overflow'
   page.screenshot(path=str(out/'news-390-dark-hindi-large.png'),full_page=True)
   assert not errors,errors
   report={'passed':True,'checks':checks,'large_text_mobile':True,'hindi_view_retention':True,'news_lazy_loading_and_reuse':True,'filters_and_show_more':True,'news_to_chat':True,'interview_dialog_restore':True,'keyboard_tabs':True,'page_errors':errors,'fixture':'Synthetic news only; no provider or paid AI calls.'}
   (out/'checks.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='checks'}));browser.close()
 finally:server.terminate();server.wait(timeout=10);log.close()
