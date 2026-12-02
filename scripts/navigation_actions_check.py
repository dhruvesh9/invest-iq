import json,os,subprocess,tempfile,time,urllib.request,sqlite3
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[2];mvp=root/'mvp';out=root/'design-plans/mentor-refresh-2026-11-07/evidence';out.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
 path=Path(tmp)/'test.sqlite3';env={**os.environ,'DATABASE_BACKEND':'sqlite','DATABASE_PATH':str(path),'DATABASE_AUTO_INIT':'true','AGENT_MODE':'offline','NEWS_ENABLED':'false','NEWS_BACKGROUND_ENABLED':'false','GNEWS_ENABLED':'false','COOKIE_SECURE':'false'}
 with open('/tmp/mentor-navigation-server.log','w') as log:
  proc=subprocess.Popen([str(mvp/'.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8887'],cwd=mvp,env=env,stdout=log,stderr=log)
  try:
   for _ in range(100):
    try:urllib.request.urlopen('http://127.0.0.1:8887/health',timeout=1);break
    except Exception:time.sleep(.1)
   with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox']);context=browser.new_context(viewport={'width':1440,'height':1000});page=context.new_page();page.set_default_timeout(12000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)));base='http://127.0.0.1:8887'
    assert page.request.post(base+'/api/login',data={'email':'demo1@example.com','password':'demo@123'}).ok
    page.goto(base+'/invest-iq');expect(page.locator('.iq-workspace')).to_have_attribute('data-navigation-ready','true');page.evaluate('window.navDocument="retained"')
    def ask(text,selector='.reply-route'):
     page.locator('#iq-tab-conversation').click();before_count=page.locator('.iq-turn-ai').count();page.locator('#iq-message').fill(text);page.locator('#invest-iq-chat button[type=submit]').click();expect(page.locator('.iq-turn-ai')).to_have_count(before_count+1);page.locator('.iq-turn-ai').last.locator(selector).first.wait_for(timeout=12000);return page.locator('.iq-turn-ai').last
    def back():
     page.locator('#agent-back-to-chat').click();page.wait_for_url('**/invest-iq**');expect(page.locator('.iq-workspace')).to_have_attribute('data-navigation-ready','true');expect(page.locator('#iq-view-conversation')).to_be_visible()
    # Same-page preferences and account dialogs never mutate the preference.
    for text,target in [('Open my profile','#profile-dialog'),('Change my password','#password-dialog')]:
     response=ask(text);page.locator('#iq-message').fill('Keep this draft');response.locator('.reply-route').click();expect(page.locator(target)).to_be_visible();assert page.url.split('?')[0].endswith('/invest-iq');page.locator(target+' [data-close-dialog]').first.click();back();expect(page.locator('#iq-message')).to_have_value('Keep this draft')
    for text in ['Switch to dark theme','Change language to Hindi','Change font size']:
     ask(text).locator('.reply-route').click();page.wait_for_timeout(60);assert page.url.split('?')[0].endswith('/invest-iq');assert page.locator('.agent-target-highlight').count()==1;back()
    assert page.locator('html').get_attribute('data-theme')=='light';assert page.locator('html').get_attribute('lang')=='en'
    # Precise units and owned fund destinations, then conversation restoration.
    units=ask('Where can I see my units?');print('units_href',units.locator('.reply-route').get_attribute('href'),flush=True);units.locator('.reply-route').click();page.wait_for_url('**/dashboard**');page.wait_for_selector('[data-holding-units].agent-target-highlight');back()
    ask('Open my UTI fund').locator('.reply-route').click();page.wait_for_url('**/funds/120716');back()
    ask('Open my SIP details','.reply-choice').locator('.reply-choice').first.click();page.locator('.iq-turn-ai').last.locator('.reply-route').wait_for();page.locator('.iq-turn-ai').last.locator('.reply-route').click();page.wait_for_url('**/sips/**');back()
    ask('Open my SIP payment history','.reply-choice').locator('.reply-choice').first.click();page.locator('.iq-turn-ai').last.locator('.reply-route').wait_for();page.locator('.iq-turn-ai').last.locator('.reply-route').click();page.wait_for_url('**/sips/**');expect(page.locator('#payment-history')).to_have_attribute('open','');back()
    ask('Open reminders').locator('.reply-route').click();expect(page.locator('.iq-plans-disclosure')).to_have_attribute('open','');back()
    ask('Set a reminder').locator('.reply-route').click();expect(page.locator('#invest-iq-reminder')).to_be_visible();assert not page.locator('#invest-iq-reminder input[name=consent]').is_checked();back()
    ask('Open my saved conversations').locator('.reply-route').click();expect(page.locator('#iq-conversation-menu')).to_be_visible();page.locator('#iq-conversation-trigger').click();back()
    ask('Open market news').locator('.reply-route').click();expect(page.locator('#iq-view-news')).to_be_visible();back()
    ask('Start my context interview').locator('.reply-route').click();expect(page.locator('#iq-context-dialog')).to_be_visible();page.locator('.iq-option input').first.wait_for();measurements=[]
    for theme in ['light','dark']:
     page.evaluate('(t)=>{document.documentElement.dataset.theme=t;document.body.dataset.theme=t}',theme);page.set_viewport_size({'width':390,'height':900});page.wait_for_timeout(80)
     sizes=page.locator('.iq-option input').evaluate_all('nodes=>nodes.map(n=>({width:n.getBoundingClientRect().width,height:n.getBoundingClientRect().height}))');assert all(s['width']==17 and s['height']==17 for s in sizes),sizes
     assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.screenshot(path=str(out/f'interview-after-390-{theme}.png'));measurements.append({'theme':theme,'viewport':390,'variant':'radio','control_sizes':sizes})
    page.locator('.iq-option').first.click();page.locator('.iq-interview-form button[type=submit]').click();page.locator('.iq-interview-form textarea').wait_for();page.locator('.iq-interview-form textarea').fill('Temporary expenses for three months');page.locator('.iq-interview-form button[type=submit]').click();page.locator('.iq-option').first.wait_for();page.locator('.iq-option').first.click();page.locator('.iq-interview-form button[type=submit]').click();page.locator('.iq-option input[type=checkbox]').first.wait_for();sizes=page.locator('.iq-option input').evaluate_all('nodes=>nodes.map(n=>({width:n.getBoundingClientRect().width,height:n.getBoundingClientRect().height}))');assert all(s['width']==17 and s['height']==17 for s in sizes);page.screenshot(path=str(out/'interview-after-multi-390-dark.png'));measurements.append({'theme':'dark','viewport':390,'variant':'checkbox','control_sizes':sizes})
    page.locator('#iq-context-dialog [data-close-dialog]').first.click();back()
    # Overlay uses the same route and provides a return to the same saved conversation.
    page.goto(base+'/dashboard');page.locator('#assistant-launcher').click();page.locator('#question').fill('Open my goals');page.locator('#chat-form button[type=submit]').click();page.locator('#chat-log .reply-route').last.wait_for();page.locator('#chat-log .reply-route').last.click();page.wait_for_url('**/invest-iq**');expect(page.locator('#iq-view-context')).to_be_visible();page.locator('#agent-back-to-chat').click();page.wait_for_url('**/dashboard**');expect(page.locator('#assistant')).to_be_visible()
    assert not errors,errors
    result={'passed':True,'precise_units_and_fund':True,'sip_ambiguity_and_payment_history':True,'same_page_preferences_no_mutation':True,'saved_chat_picker_only':True,'reminders_list_and_form_separate':True,'workspace_conversation_and_draft_preserved':True,'overlay_return_preserved':True,'interview_spacing':measurements,'page_errors':errors,'model_calls':0,'provider_calls':0}
    (out/'navigation-spacing-checks.json').write_text(json.dumps(result,indent=2));print(json.dumps(result));browser.close()
  finally:proc.terminate();proc.wait(timeout=10)
