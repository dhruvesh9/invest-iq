"""Mentor entry/tour browser checks. Temporary SQLite, offline AI, no paid calls."""
import json,os,subprocess,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[2];mvp=root/'mvp';out=root/'design-plans/evidence/mentor-demo-2026-11-07';out.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
 env={**os.environ,'DATABASE_BACKEND':'sqlite','DATABASE_PATH':str(Path(tmp)/'test.sqlite3'),'AGENT_MODE':'offline','NEWS_ENABLED':'false','NEWS_BACKGROUND_ENABLED':'false','GNEWS_ENABLED':'false','COOKIE_SECURE':'false'}
 with open('/tmp/mentor-demo-server.log','w') as log:
  server=subprocess.Popen([str(mvp/'.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8885'],cwd=mvp,env=env,stdout=log,stderr=log)
  try:
   for _ in range(100):
    try:urllib.request.urlopen('http://127.0.0.1:8885/health',timeout=1);break
    except Exception:time.sleep(.1)
   with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox']);context=browser.new_context(viewport={'width':1440,'height':1000});page=context.new_page();errors=[];chat_requests=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:chat_requests.append(r.url) if '/api/invest-iq/chat' in r.url else None)
    page.goto('http://127.0.0.1:8885/dashboard');expect(page.locator('#demo-entry')).to_be_visible();assert page.url.endswith('/demo')
    checks=[]
    for width in [1440,1024,768,390]:
     page.set_viewport_size({'width':width,'height':1000})
     for theme in ['light','dark']:
      page.evaluate('(t)=>{document.documentElement.dataset.theme=t;document.body.dataset.theme=t}',theme)
      assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),('intro',width,theme)
      page.screenshot(path=str(out/f'intro-{width}-{theme}.png'),full_page=True);checks.append({'surface':'intro','width':width,'theme':theme,'no_overflow':True})
    assert not page.locator('#demo-entry').inner_text().lower().count('fictional')
    page.set_viewport_size({'width':1440,'height':1000});page.evaluate('window.mentorDocumentIdentity="retained"')
    page.locator('#demo-guided-start').click();expect(page.locator('#product-tour')).to_be_visible();expect(page.locator('#product-tour-progress')).to_have_text('Step 1 of 6')
    expect(page.locator('#product-tour-disclosure')).to_be_visible()
    assert page.evaluate('window.mentorDocumentIdentity')=='retained','Entry must use Turbo, not a full reload'
    for step in range(6):
     expect(page.locator('#product-tour-progress')).to_have_text(f'Step {step+1} of 6')
     page.wait_for_timeout(150)
     for width in [1440,1024,768,390]:
      page.set_viewport_size({'width':width,'height':1000})
      for theme in ['light','dark']:
       page.evaluate('(t)=>{document.documentElement.dataset.theme=t;document.body.dataset.theme=t}',theme);page.wait_for_timeout(50)
       assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),('tour',step,width,theme)
       bounds=page.locator('.product-tour-card').bounding_box();assert bounds and bounds['x']>=0 and bounds['x']+bounds['width']<=width+1 and bounds['y']>=0 and bounds['y']+bounds['height']<=1001,(step,width,theme,bounds)
       page.screenshot(path=str(out/f'tour-{step+1}-{width}-{theme}.png'));checks.append({'surface':f'tour-{step+1}','width':width,'theme':theme,'no_overflow':True})
     if step<5:
      assert not chat_requests,'Tour must never submit automatically'
      page.locator('#product-tour-next').click()
    assert 'fictional' not in page.locator('#page-content').inner_text().lower()
    page.locator('#product-tour-example').click();page.locator('.iq-turn-ai').wait_for();assert len(chat_requests)==1
    page.locator('#product-tour-next').click();expect(page.locator('#product-tour')).to_be_hidden()
    page.locator('.account-menu summary').click();page.locator('[data-start-product-tour]').click();expect(page.locator('#product-tour-progress')).to_have_text('Step 1 of 6')
    page.locator('#product-tour-next').click();expect(page.locator('#product-tour-progress')).to_have_text('Step 2 of 6')
    page.locator('#product-tour-back').click();expect(page.locator('#product-tour-progress')).to_have_text('Step 1 of 6')
    page.keyboard.press('Escape');expect(page.locator('#product-tour')).to_be_hidden()
    page.locator('.account-menu summary').click();page.locator('[data-start-product-tour]').click();page.locator('#product-tour-skip').click();expect(page.locator('#product-tour')).to_be_hidden()
    portfolio=page.request.get('http://127.0.0.1:8885/api/portfolio').json()
    assert portfolio['background']['country']=='India'
    for route in ['/dashboard','/sips','/invest-iq?view=conversation','/invest-iq?view=context','/invest-iq?view=news','/funds/'+portfolio['holdings'][0]['fund_code'],'/sips/'+portfolio['sips'][0]['id'],'/sips/'+portfolio['sips'][0]['id']+'?action=skip']:
     page.goto('http://127.0.0.1:8885'+route)
     visible=page.locator('body').evaluate("el=>{const c=el.cloneNode(true);c.querySelectorAll('.notice,#product-tour,script,style').forEach(n=>n.remove());return c.textContent}")
     import re
     assert not re.search(r'\b(demo|dummy|fictional|sample|simulated|synthetic)\b',visible,re.I),(route,visible)
    page.goto('http://127.0.0.1:8885/dashboard')
    # Regular theme, Hindi, larger text, replay on mobile; preference navigation preserves document.
    page.set_viewport_size({'width':390,'height':900});page.request.post('http://127.0.0.1:8885/api/preferences',data={'theme':'dark','text_size':'larger'})
    page.get_by_role('button',name='हिन्दी',exact=True).click();expect(page.locator('html')).to_have_attribute('lang','hi')
    page.locator('.account-menu summary').click();page.locator('[data-start-product-tour]').click();expect(page.locator('#product-tour-progress')).to_have_text('चरण 1 / 6');page.wait_for_timeout(100)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.screenshot(path=str(out/'tour-hindi-dark-large-390.png'))
    page.locator('#product-tour-skip').click()
    assert page.request.get('http://127.0.0.1:8885/api/admin/summary').status==403
    visitor1=page.locator('body').get_attribute('data-viewer-id')
    other=browser.new_context();second=other.new_page();second.goto('http://127.0.0.1:8885/demo');second.locator('#demo-free-start').click();second.wait_for_url('**/dashboard');expect(second.locator('#product-tour')).to_be_hidden()
    assert second.locator('body').get_attribute('data-viewer-id')!=visitor1
    assert second.request.get('http://127.0.0.1:8885/api/conversations').json()['conversations']==[]
    second.locator('.account-menu summary').click();second.locator('#logout').click();second.wait_for_url('**/demo');assert second.request.get('http://127.0.0.1:8885/api/portfolio').status==401
    second.locator('#demo-guided-start').click();second.wait_for_url('**/dashboard');expect(second.locator('#product-tour')).to_be_visible();assert second.locator('body').get_attribute('data-viewer-id')!=visitor1
    assert second.evaluate('document.querySelectorAll("#product-tour").length')==1
    assert not errors,errors
    result={'passed':True,'layout_checks':checks,'tour_all_steps':True,'optional_example_only':True,'turbo_document_retained':True,'back_skip_escape_replay':True,'isolated_visitors':True,'logout_revocation':True,'admin_forbidden':True,'hindi_large_mobile':True,'page_errors':errors,'mode':'Offline, synthetic portfolio. No model or provider calls.'}
    (out/'checks.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='layout_checks'}));browser.close()
  finally:server.terminate();server.wait(timeout=10)
