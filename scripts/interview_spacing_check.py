import json,os,subprocess,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[2];mvp=root/'mvp';out=root/'design-plans/mentor-refresh-2026-11-07/evidence'
with tempfile.TemporaryDirectory() as tmp:
 env={**os.environ,'DATABASE_BACKEND':'sqlite','DATABASE_PATH':str(Path(tmp)/'db'),'DATABASE_AUTO_INIT':'true','AGENT_MODE':'offline','NEWS_ENABLED':'false','NEWS_BACKGROUND_ENABLED':'false','GNEWS_ENABLED':'false','COOKIE_SECURE':'false'}
 with open('/tmp/mentor-spacing-server.log','w') as log:
  proc=subprocess.Popen([str(mvp/'.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8888'],cwd=mvp,env=env,stdout=log,stderr=log)
  try:
   for _ in range(100):
    try:urllib.request.urlopen('http://127.0.0.1:8888/health',timeout=1);break
    except Exception:time.sleep(.1)
   with sync_playwright() as p:
    b=p.chromium.launch(headless=True,args=['--no-sandbox']);page=b.new_page(viewport={'width':1440,'height':1000});base='http://127.0.0.1:8888';page.request.post(base+'/api/login',data={'email':'demo1@example.com','password':'demo@123'});page.goto(base+'/dashboard');metrics=[]
    for dialog in ['profile','password']:
     page.locator('.account-menu summary').click();page.locator('[data-account-dialog="'+dialog+'-dialog"]').click();sizes=page.locator('#'+dialog+'-dialog input').evaluate_all('nodes=>nodes.map(n=>n.getBoundingClientRect().height)');assert all(n>=44 for n in sizes);metrics.append({'component':dialog,'text_field_heights':sizes});page.locator('#'+dialog+'-dialog [data-close-dialog]').first.click()
    page.goto(base+'/invest-iq?view=context');page.locator('#iq-interview-start').click();page.locator('.iq-option input').first.wait_for()
    for theme in ['light','dark']:
     page.evaluate('(t)=>{document.documentElement.dataset.theme=t;document.body.dataset.theme=t}',theme);sizes=page.locator('.iq-option input').evaluate_all('nodes=>nodes.map(n=>({width:n.getBoundingClientRect().width,height:n.getBoundingClientRect().height}))');cards=page.locator('.iq-option').evaluate_all('nodes=>nodes.map(n=>n.getBoundingClientRect().height)');assert all(s['width']==17 and s['height']==17 for s in sizes);metrics.append({'component':'radio','viewport':1440,'theme':theme,'controls':sizes,'card_heights':cards});page.screenshot(path=str(out/f'interview-after-1440-{theme}.png'))
    page.locator('#iq-context-dialog [data-close-dialog]').first.click();page.request.post(base+'/api/preferences',data={'language':'hi','theme':'dark','text_size':'larger'});page.set_viewport_size({'width':390,'height':900});page.goto(base+'/invest-iq?view=context');page.locator('#iq-interview-start').click();page.locator('.iq-option input').first.wait_for();page.screenshot(path=str(out/'interview-after-390-hindi-dark-large.png'))
    page.locator('.iq-option input[value="Understanding returns"]').check();page.locator('.iq-interview-form button[type=submit]').click();page.locator('.iq-interview-form textarea').fill('Help me understand current value');page.locator('.iq-interview-form button[type=submit]').click();page.locator('.iq-option input[type=checkbox]').first.wait_for();sizes=page.locator('.iq-option input').evaluate_all('nodes=>nodes.map(n=>({width:n.getBoundingClientRect().width,height:n.getBoundingClientRect().height}))');assert all(s['width']==17 and s['height']==17 for s in sizes);assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.screenshot(path=str(out/'interview-after-multi-390-hindi-dark-large.png'));metrics.append({'component':'checkbox','viewport':390,'theme':'dark','language':'hi','text_size':'larger','controls':sizes,'no_overflow':True})
    result={'passed':True,'measurements':metrics};(out/'spacing-variants.json').write_text(json.dumps(result,indent=2));print(json.dumps(result));b.close()
  finally:proc.terminate();proc.wait(timeout=10)
