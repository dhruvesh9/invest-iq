/* Same-document navigation across investor, admin and authentication routes. */
import {Turbo} from './vendor/turbo-8.0.23.min.js';
Turbo.config.forms.mode = 'off';
Turbo.config.drive.progressBarDelay = 180;
let restore = false;
window.InvestIQNavigation = {visit(url, options={}) { Turbo.visit(url,options); }};
function updateShell(root=document) {
  const page=root.querySelector('#page-content');if(!page)return;
  for(const link of document.querySelectorAll('.primary-nav a')){
    if(link.getAttribute('href')===`/${page.dataset.tab}`)link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  }
  for(const link of document.querySelectorAll('.admin-nav a')){
    if(link.getAttribute('href')===location.pathname)link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  }
  const drawer=document.querySelector('#assistant');
  if(drawer){drawer.dataset.sipId=page.dataset.sipId||'';drawer.dataset.fundCode=page.dataset.fundCode||'';const context=drawer.querySelector('.chat-context');context.hidden=!page.dataset.contextLabel;context.querySelector('span').textContent=page.dataset.contextLabel||'';}
}
document.addEventListener('turbo:visit',event=>{
  restore=event.detail.action==='restore';
  window.SIPConversationPicker?.close();
  window.SIPApp?.closeForNavigation();
  document.querySelector('.account-menu')?.removeAttribute('open');
  for(const dialog of document.querySelectorAll('dialog[open]'))dialog.close();
});
document.addEventListener('turbo:before-render',event=>{
  const next=event.detail.newBody;
  const accountChanged=next.dataset.viewerId!==document.body.dataset.viewerId;
  if(accountChanged)Turbo.cache.clear();
  window.InvestIQPages.beforeRender(next);
  // Change locale and content in the same render task, with no partly translated frame.
  const header=document.querySelector('.header-wrap'),companion=document.querySelector('[id^="companion-"]');
  const apply=()=>{
    const language=next.dataset.language||'en';
    document.documentElement.lang=language;
    for(const button of document.querySelectorAll('[data-pref=language]'))button.setAttribute('aria-pressed',String(button.dataset.value===language));
    document.documentElement.dataset.theme=next.dataset.theme||'light';
    document.documentElement.dataset.textSize=next.dataset.textSize||'standard';
    window.InvestIQLocale?.translate(header,language);
    window.InvestIQLocale?.translate(companion,language);
    updateShell(next);
  };
  const render=event.detail.render;
  if(render)event.detail.render=(current,incoming)=>{apply();return render(current,incoming);};
  else apply();
});
document.addEventListener('turbo:load',()=>{
  updateShell();window.InvestIQPages.mount();window.SIPApp?.pageLoaded();
  const page=document.querySelector('#page-content'),heading=page?.querySelector('h1,h2'),status=document.querySelector('#navigation-status');
  if(status)status.textContent=heading?.textContent||'Page loaded.';
  page?.classList.toggle('page-enter',true);
  if(!restore&&!location.hash&&!document.querySelector('#assistant')?.contains(document.activeElement))page?.focus({preventScroll:true});
});
