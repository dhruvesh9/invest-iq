"""Local UI smoke checks with synthetic data, no paid AI requests."""
import os,subprocess,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as temp:
    env={**os.environ,'AGENT_MODE':'offline','DATABASE_BACKEND':'sqlite','NEWS_ENABLED':'false','GNEWS_ENABLED':'false','NEWS_BACKGROUND_ENABLED':'false','DATABASE_PATH':str(Path(temp)/'ui.sqlite3'),'ADMIN_DEMO_PASSWORD':'BrowserTestAdminOnly'}
    server=subprocess.Popen([str(root/'.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8877'],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for i in range(100):
            try:urllib.request.urlopen('http://127.0.0.1:8877/login',timeout=1);break
            except Exception:time.sleep(.1)
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1440,'height':1000},device_scale_factor=1)
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto('http://127.0.0.1:8877/login')
            page.request.post('http://127.0.0.1:8877/api/login',data={'email':'demo1@example.com','password':'demo@123'})
            page.goto('http://127.0.0.1:8877/invest-iq');page.wait_for_selector('#iq-interview-start',state='attached');page.wait_for_timeout(800)
            page.locator('#iq-conversation-trigger').click()
            page.get_by_role('listbox',name='Saved conversations',exact=True).wait_for(state='visible')
            page.keyboard.press('End');page.keyboard.press('Home');page.keyboard.press('Escape')
            expect(page.locator('#iq-conversation-trigger')).to_have_attribute('aria-expanded','false')
            page.screenshot(path='/tmp/invest-iq-desktop.png',full_page=True)
            assert 'Invest IQ' in page.locator('h1').inner_text()
            page.locator('[data-iq-view=context]').click()
            page.locator('#iq-interview-start').click()
            expect(page.locator('#iq-context-dialog')).to_be_visible()
            assert page.locator('#iq-context-dialog #iq-context-panel').count()==1
            page.get_by_label('My budget has changed',exact=True).check()
            page.locator('#iq-interview-stage').get_by_role('button',name='Continue',exact=True).click()
            assert page.locator('#iq-context-dialog .account-dialog-body').evaluate('(e)=>e.scrollTop')==0
            page.locator('#iq-interview-stage textarea').fill('Family expenses increased temporarily. I prefer clear steps.')
            page.locator('#iq-interview-stage').get_by_role('button',name='Continue',exact=True).click()
            page.locator('#iq-interview-stage').get_by_role('button',name='Review now',exact=True).click()
            page.locator('#iq-interview-stage').get_by_role('button',name='Save my context',exact=True).click()
            page.get_by_text('Saved context · used in future conversations',exact=True).wait_for()
            page.reload();page.get_by_text('Saved context · used in future conversations',exact=True).wait_for()
            assert page.locator('#iq-view-context #iq-context-panel').count()==1
            assert page.locator('#iq-interview-start').is_hidden()
            page.locator('[data-iq-view=conversation]').click()
            page.locator('[data-iq-prompt]').filter(has_text='My budget has changed').click()
            page.locator('.iq-turn-ai').wait_for();assert page.locator('.iq-turn-user').count()==1
            page.locator('#iq-message').fill('It is temporary for three months');page.locator('#invest-iq-chat button[type=submit]').click()
            expect(page.locator('.iq-turn-ai')).to_have_count(2)
            page.reload();expect(page.locator('.iq-turn-ai')).to_have_count(2)
            page.locator('[data-iq-view=context]').click()
            page.locator('#invest-iq-reminder input[type=date]').fill('2099-01-01')
            page.locator('#invest-iq-reminder input[type=checkbox]').check()
            page.locator('#invest-iq-reminder button').click();page.get_by_role('button',name='Cancel check-in',exact=True,include_hidden=True).wait_for(state='attached')
            page.locator('[data-iq-view=conversation]').click()
            page.locator('.iq-plans-disclosure').evaluate('(e)=>e.open=true')
            page.get_by_role('button',name='Cancel check-in',exact=True).click()
            for width in [320,390,768,1024,1440]:
                page.set_viewport_size({'width':width,'height':950});page.wait_for_timeout(150)
                if not page.evaluate('() => document.documentElement.scrollWidth<=window.innerWidth'):
                    print('OVERFLOW',width,page.evaluate('() => [...document.querySelectorAll("body *")].filter(e=>e.getBoundingClientRect().right>innerWidth+1).map(e=>({tag:e.tagName,id:e.id,cls:e.className,right:e.getBoundingClientRect().right})).slice(0,15)'))
                    page.screenshot(path='/tmp/invest-iq-overflow.png',full_page=True)
                    raise AssertionError(f'Overflow at {width}')
                trigger=page.locator('#iq-conversation-trigger')
                trigger.click();page.wait_for_timeout(150)
                expect(trigger).to_have_attribute('aria-expanded','true')
                menu=page.locator('#iq-conversation-menu')
                box=menu.bounding_box()
                assert box and box['x']>=0 and box['x']+box['width']<=width, f'IQ picker outside viewport at {width}'
                assert page.locator('#iq-conversation-options').evaluate('(e)=>e.scrollWidth<=e.clientWidth'), f'IQ history overflow at {width}'
                page.keyboard.press('End');page.keyboard.press('Escape')
                if width==390:page.screenshot(path='/tmp/invest-iq-mobile.png',full_page=True)
            page.set_viewport_size({'width':1440,'height':1000})
            page.goto('http://127.0.0.1:8877/dashboard')
            page.locator('#assistant-launcher').click()
            expect(page.locator('#assistant')).to_have_attribute('aria-modal','true')
            expect(page.locator('#send')).to_be_enabled()
            assert page.locator('#assistant').bounding_box()['width']>800
            # Seed a long saved title through the normal conversation API.
            longcid=page.request.post('http://127.0.0.1:8877/api/conversations',data={}).json()['id']
            page.request.post('http://127.0.0.1:8877/api/chat',data={'message':'My family expenses changed and I need to understand SIP controls before choosing an action','conversation_id':longcid})
            page.locator('#close-assistant').click();page.reload()
            page.locator('#assistant-launcher').click();expect(page.locator('#send')).to_be_enabled()
            page.locator('#conversation-trigger').click()
            page.get_by_role('listbox',name='Saved chats',exact=True).wait_for(state='visible')
            assert page.locator('#conversation-options').evaluate('(e) => e.scrollWidth<=e.clientWidth'), 'History list scrolls horizontally'
            page.screenshot(path='/tmp/invest-iq-desktop-chat.png')
            if page.locator('#conversation-trigger').get_attribute('aria-expanded')!='true':page.locator('#conversation-trigger').click()
            page.keyboard.press('Escape')
            expect(page.locator('#assistant')).to_be_visible()
            for width in [320,390,768,1440]:
                page.set_viewport_size({'width':width,'height':900});page.wait_for_timeout(100)
                page.locator('#conversation-trigger').click()
                assert page.locator('#conversation-options').evaluate('(e) => e.scrollWidth<=e.clientWidth'),f'Chat history overflow at {width}'
                page.keyboard.press('Escape')
                assert page.locator('#chat-log').evaluate('(e) => e.scrollWidth<=e.clientWidth'),f'Chat log overflow at {width}'
                if width<1100:assert page.locator('#assistant').evaluate('(e) => e.scrollWidth<=e.clientWidth'),f'Overlay overflow at {width}'
                else:assert page.locator('#close-assistant').evaluate('(e) => e.getBoundingClientRect().right<=innerWidth'), 'Outside close button exceeds viewport'
                if width==390:page.screenshot(path='/tmp/invest-iq-mobile-chat.png')
            page.locator('#close-assistant').click()
            assert page.locator('#page-content').evaluate('(e) => !e.inert')
            page.set_viewport_size({'width':1440,'height':1000})
            page.request.post('http://127.0.0.1:8877/api/login',data={'email':'admin@example.com','password':'BrowserTestAdminOnly'})
            page.goto('http://127.0.0.1:8877/admin/profiles');page.get_by_role('button',name='Reset saved profile and context').wait_for()
            page.screenshot(path='/tmp/invest-iq-admin-profiles.png',full_page=True)
            page.on('dialog',lambda dialog:dialog.accept())
            page.get_by_role('button',name='Reset saved profile and context').click();page.get_by_text('No saved profiles.',exact=True).wait_for()
            page.goto('http://127.0.0.1:8877/admin/news');page.locator('#admin-news-refresh').wait_for()
            page.screenshot(path='/tmp/invest-iq-admin-news.png',full_page=True)
            page.goto('http://127.0.0.1:8877/admin/chats')
            page.get_by_role('heading',name='Chat safety & usage',exact=True).wait_for()
            usercard=page.locator('.admin-user-card').filter(has=page.get_by_role('heading',name='Abhinav',exact=True))
            usercard.get_by_text('Manage access',exact=True).click()
            usercard.get_by_label('Lock for one hour',exact=True).check()
            usercard.get_by_role('button',name='Apply access controls',exact=True).click()
            expect(page.locator('#chat-admin-status')).to_contain_text('Access controls saved')
            page.request.post('http://127.0.0.1:8877/api/login',data={'email':'demo2@example.com','password':'demo@123'})
            assert page.request.post('http://127.0.0.1:8877/api/chat',data={'message':'Explain my SIP'}).status==423
            page.request.post('http://127.0.0.1:8877/api/login',data={'email':'admin@example.com','password':'BrowserTestAdminOnly'})
            page.goto('http://127.0.0.1:8877/admin/chats')
            usercard=page.locator('.admin-user-card').filter(has=page.get_by_role('heading',name='Abhinav',exact=True))
            usercard.get_by_text('Manage access',exact=True).click()
            usercard.get_by_label('Unlocked',exact=True).check();usercard.get_by_role('button',name='Apply access controls',exact=True).click()
            expect(page.locator('#chat-admin-status')).to_contain_text('Access controls saved')
            page.locator('#header-theme-toggle').evaluate('(e)=>{if(document.documentElement.dataset.theme!=="dark")e.click()}');expect(page.locator('html')).to_have_attribute('data-theme','dark')
            page.get_by_role('button',name='Large text',exact=True).click();expect(page.locator('html')).to_have_attribute('data-text-size','large')
            page.reload();expect(page.locator('html')).to_have_attribute('data-theme','dark');expect(page.locator('html')).to_have_attribute('data-text-size','large')
            page.get_by_role('button',name='हिन्दी',exact=True).click();expect(page.locator('html')).to_have_attribute('lang','hi')
            page.get_by_role('heading',name='चैट सुरक्षा और उपयोग',exact=True).wait_for()
            page.screenshot(path='/tmp/invest-iq-admin-dark-hi.png')
            page.get_by_role('button',name='English',exact=True).click();expect(page.locator('html')).to_have_attribute('lang','en')
            page.request.post('http://127.0.0.1:8877/api/login',data={'email':'demo1@example.com','password':'demo@123'})
            page.goto('http://127.0.0.1:8877/invest-iq')
            page.locator('#invest-iq-new').click();expect(page.locator('#invest-iq-new')).to_be_enabled()
            count=len(page.request.get('http://127.0.0.1:8877/api/conversations').json()['conversations'])
            page.locator('#invest-iq-new').click();expect(page.locator('#invest-iq-new')).to_be_enabled()
            assert len(page.request.get('http://127.0.0.1:8877/api/conversations').json()['conversations'])==count
            page.locator('#header-theme-toggle').evaluate('(e)=>{if(document.documentElement.dataset.theme!=="dark")e.click()}');expect(page.locator('html')).to_have_attribute('data-theme','dark')
            page.get_by_role('button',name='Extra large text',exact=True).click()
            page.get_by_role('button',name='हिन्दी',exact=True).click();expect(page.locator('html')).to_have_attribute('lang','hi')
            for width in [320,390,768,1440]:
                page.set_viewport_size({'width':width,'height':950});page.wait_for_timeout(150)
                assert page.evaluate('() => document.documentElement.scrollWidth<=innerWidth'),f'Hindi large-text overflow at {width}'
            page.screenshot(path='/tmp/invest-iq-dark-hi.png')
            assert not errors,errors
            print('PASS: desktop/mobile (320,390,768,1440), adaptive interview, saved profile, multi-turn chat restore, reminder cancel, wide chat overlay, no horizontal history scroll, keyboard picker, admin profile reset and news controls. Admin locks, compact preferences, dark mode, Hindi, large text and empty-chat reuse also passed. No browser JS errors.')
            browser.close()
    finally:
        server.terminate();server.wait(timeout=10)
