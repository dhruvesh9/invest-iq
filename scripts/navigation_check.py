"""Real-browser regression: route/language/auth changes stay in one document."""
import os,subprocess,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as directory:
 env={**os.environ,'AGENT_MODE':'offline','DATABASE_BACKEND':'sqlite','NEWS_ENABLED':'false','DATABASE_PATH':str(Path(directory)/'spa.sqlite3'),'ADMIN_DEMO_PASSWORD':'NavigationTestAdminOnly'}
 server=subprocess.Popen([str(root/'.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8878'],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  for _ in range(100):
   try:urllib.request.urlopen('http://127.0.0.1:8878/login',timeout=1);break
   except Exception:time.sleep(.1)
  with sync_playwright() as p:
   browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1440,'height':1000})
   errors=[];documents=[]
   page.on('pageerror',lambda error:errors.append(str(error)))
   page.on('request',lambda request:documents.append(request.url) if request.is_navigation_request() and request.resource_type=='document' else None)
   page.goto('http://127.0.0.1:8878/login')
   page.evaluate('() => {window.documentMarker="same-document";}')
   initial_documents=len(documents)
   page.locator('#auth-email').fill('demo1@example.com');page.locator('#auth-password').fill('demo@123');page.locator('#auth-submit').click()
   page.wait_for_url('**/dashboard');page.locator('#assistant-launcher').wait_for()
   assert page.evaluate('() => window.documentMarker')=='same-document','Login reloaded document'
   page.evaluate('() => {window.sharedHeader=document.querySelector(".header-wrap");window.sharedCompanion=document.querySelector("[id^=companion-]");}')
   header=page.locator('.header-wrap').bounding_box()
   page.locator('#assistant-launcher').click();expect(page.locator('#send')).to_be_enabled()
   page.locator('#question').fill('Keep my unsent question across tabs and language changes');page.locator('#close-assistant').click()
   for path in ['/sips','/invest-iq','/dashboard','/invest-iq','/sips','/dashboard']:
    page.locator('.primary-nav a[href="'+path+'"]').click();page.wait_for_url('**'+path)
    if path=='/invest-iq':page.locator('#invest-iq-chat').wait_for()
    assert page.evaluate('() => window.documentMarker')=='same-document',path+' reloaded document'
    assert page.evaluate('() => window.sharedHeader===document.querySelector(".header-wrap")'),'Shared header replaced'
    assert page.evaluate('() => window.sharedCompanion===document.querySelector("[id^=companion-]")'),'Companion replaced'
    box=page.locator('.header-wrap').bounding_box();assert abs(box['height']-header['height'])<1 and abs(box['width']-header['width'])<1,(path,box,header)
   page.go_back();page.wait_for_url('**/sips');page.go_forward();page.wait_for_url('**/dashboard')
   assert page.locator('#question').input_value()=='Keep my unsent question across tabs and language changes'
   page.locator('.primary-nav a[href="/invest-iq"]').click();page.wait_for_url('**/invest-iq')
   page.locator('[data-iq-prompt]').filter(has_text='My budget has changed').click();page.locator('.iq-turn-ai').wait_for()
   page.locator('.primary-nav a[href="/sips"]').click();page.wait_for_url('**/sips')
   page.locator('.primary-nav a[href="/invest-iq"]').click();page.wait_for_url('**/invest-iq');page.locator('.iq-turn-ai').wait_for()
   page.get_by_role('button',name='हिन्दी',exact=True).click();expect(page.locator('html')).to_have_attribute('lang','hi')
   page.get_by_role('heading',name='आपका सफ़र.').count() # Text assertion below handles punctuation.
   expect(page.locator('.iq-hero h1')).to_contain_text('आपका सफ़र')
   response=page.request.get('http://127.0.0.1:8878/invest-iq');assert 'आपका सफ़र' in response.text(),'Hindi only translated after paint'
   page.get_by_role('button',name='English',exact=True).click();expect(page.locator('html')).to_have_attribute('lang','en');expect(page.locator('.iq-hero h1')).to_contain_text('Your journey.')
   assert page.evaluate('() => window.documentMarker')=='same-document','Language change reloaded document'
   assert page.locator('#question').input_value()=='Keep my unsent question across tabs and language changes'
   page.evaluate('() => window.InvestIQNavigation.visit("/dashboard")');page.wait_for_url('**/dashboard')
   page.locator('.account-menu summary').click();page.locator('#logout').click();page.wait_for_url('http://127.0.0.1:8878/')
   page.locator('#auth-email').fill('admin@example.com');page.locator('#auth-password').fill('NavigationTestAdminOnly');page.locator('#auth-submit').click();page.wait_for_url('**/admin')
   for path in ['/admin/profiles','/admin/news','/admin/chats','/admin/continuity-evaluation','/admin']:
    page.locator('.admin-nav a[href="'+path+'"]').click();page.wait_for_url('**'+path)
    assert page.evaluate('() => window.documentMarker')=='same-document','Admin route reloaded document'
   assert len(documents)==initial_documents,documents
   assert not errors,errors
   print('PASS: investor/admin routes, login/logout and English/Hindi stay in the same document. Header/companion identity and header dimensions remain stable. Dedicated chat restores after repeated visits. Hindi is present in the server HTML. No page JS errors.')
   browser.close()
 finally:server.terminate();server.wait(timeout=10)
