/* Fixed investor destinations. Responses propose links; only a user click opens UI. */
window.InvestIQPages.register(()=>document.querySelector('[id^="agent-navigation-"]'),root=>{
 const controller=new AbortController(),signal=controller.signal,key='invest-iq-navigation-return';
 const viewer=document.body.dataset.viewerId,back=root.querySelector('#agent-back-to-chat');let timer=0,highlight=null,pending=false;
 const pages={creator:'/dashboard?panel=creator',dashboard:'/dashboard',holdings:'/dashboard#holdings',holding_units:'/dashboard?panel=units#holdings',scheduled_sips:'/dashboard?panel=scheduled_sips#scheduled-sips',payment_history:'/invest-iq?view=context&panel=payment_history',sips:'/sips',context:'/invest-iq?view=context',interview:'/invest-iq?view=context&panel=interview',goals:'/invest-iq?view=context&panel=goals',news:'/invest-iq?view=news',companion:'/invest-iq?view=conversation',background:'/invest-iq?view=context&panel=background',privacy:'/dashboard?panel=privacy',logout:'/dashboard?panel=logout',conversations:'/invest-iq?view=conversation&panel=conversations',reminders:'/invest-iq?view=conversation&panel=reminders',reminder_setup:'/invest-iq?view=context&panel=reminder_setup',profile:'/dashboard?panel=profile',clear_context:'/dashboard?panel=clear_context',settings:'/dashboard?panel=display',theme:'/dashboard?panel=theme',language:'/dashboard?panel=language',text_size:'/dashboard?panel=text_size',password:'/dashboard?panel=password',tour:'/dashboard?tour=1'};
 const sipActions={sip_detail:'detail',sip_status:'status',sip_edit_amount:'edit_amount',sip_edit_date:'edit_date',sip_skip:'skip',sip_cancel:'cancel',sip_history:'history'};
 const tr=s=>window.InvestIQLocale?.tr(s)||s;
 function read(){try{const item=JSON.parse(sessionStorage.getItem(key));return item?.viewer===viewer?item:null;}catch{return null;}}
 function save(item){try{if(item)sessionStorage.setItem(key,JSON.stringify(item));else sessionStorage.removeItem(key);}catch{}}
 function safePath(value){try{const u=new URL(value,location.origin);return u.origin===location.origin&&(/^\/(?:dashboard|sips(?:\/[a-zA-Z0-9_-]+)?|funds\/\d{6}|invest-iq)$/.test(u.pathname))?u.pathname+u.search+u.hash:null;}catch{return null;}}
 function canonical(route){
  if(!route||typeof route.url!=='string')return null;const t=route.navigation_target;
  if(pages[t])return pages[t];
  const id=route.sip_id;
  if(sipActions[t]&&typeof id==='string'&&/^[a-zA-Z0-9_-]{1,80}$/.test(id))return '/sips/'+id+(sipActions[t]==='history'?'?panel=payment_history#payment-history':sipActions[t]==='detail'?'':'?action='+sipActions[t]);
  if(['fund','fund_row','fund_units'].includes(t)&&/^\d{6}$/.test(route.fund_code||''))return t==='fund_row'?'/dashboard?panel=holding&fund='+route.fund_code+'#holding-'+route.fund_code:'/funds/'+route.fund_code+(t==='fund_units'?'?panel=units#fund-units':'');
  // Older checked SIP responses use the original read-only route shape.
  if(!t&&typeof id==='string'&&/^[a-zA-Z0-9_-]{1,80}$/.test(id)&&['detail','status','edit_date','edit_amount','skip','cancel'].includes(route.action))return '/sips/'+id+'?action='+route.action;
  return null;
 }
 function valid(route){const path=canonical(route);return path&&safePath(route.url)===path?path:null;}
 function remember(kind){
  let conversation=null;try{conversation=localStorage.getItem(kind==='workspace'?'invest-iq-conversation-'+viewer:'sip-companion:conversation:'+viewer);}catch{}
  const path=safePath(location.pathname+location.search+(kind==='overlay'?'#assistant':location.hash));
  const draft=document.querySelector(kind==='workspace'?'#iq-message':'#question')?.value||'';
  if(path)save({viewer,kind,path,conversation,draft});back.hidden=false;
 }
 function clearHighlight(){clearTimeout(timer);if(highlight)highlight.classList.remove('agent-target-highlight');highlight=null;}
 function focusTarget(target){
  if(!target)return false;
  if(target.matches('details'))target.open=true;
  for(let p=target.parentElement;p;p=p.parentElement)if(p.matches('details'))p.open=true;
  if(!target.getClientRects().length)return false;
  const focus=target.matches('input,textarea,select,button,a,summary,[tabindex]')?target:target.querySelector('h1,h2,h3,summary,button,input,textarea,select')||target;
  if(!focus.hasAttribute('tabindex')&&!focus.matches('input,textarea,select,button,a,summary'))focus.tabIndex=-1;
  const dialog=target.closest('dialog');
  if(dialog){target.scrollIntoView({block:'nearest',behavior:'instant'});focus.focus({preventScroll:true});}
  else{
   const header=document.querySelector('.header-wrap')?.getBoundingClientRect().height||0;
   const top=window.scrollY+target.getBoundingClientRect().top-header-20;
   window.scrollTo({top:Math.max(0,top),behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});focus.focus({preventScroll:true});
  }
  clearHighlight();highlight=target;target.classList.add('agent-target-highlight');timer=setTimeout(clearHighlight,3200);
  root.querySelector('#agent-location-status').textContent=tr('The requested section is highlighted. Your settings and investments have not changed.');return true;
 }
 async function readyWorkspace(){
  for(let i=0;i<60&&!signal.aborted;i++){const workspace=document.querySelector('.iq-workspace');if(!workspace||(workspace.dataset.navigationReady==='true'&&document.querySelector('#invest-iq-answer')?.dataset.busy!=='true'))return workspace;await new Promise(resolve=>setTimeout(resolve,50));}
  return document.querySelector('.iq-workspace');
 }
 async function applyPanel(){
  if(pending||signal.aborted)return;const url=new URL(location.href),panel=url.searchParams.get('panel');if(!panel)return;
  const allowed=['creator','background','privacy','logout','profile','clear_context','password','display','theme','language','text_size','interview','goals','conversations','reminders','reminder_setup','payment_history','units','holding','scheduled_sips'];if(!allowed.includes(panel))return;
  pending=true;
  try{
   if(url.pathname==='/invest-iq')await readyWorkspace();if(signal.aborted)return;
   let target=null;
   if(panel==='creator'){document.querySelector('[data-account-dialog=creator-dialog]')?.click();target=document.querySelector('#creator-dialog');}
   else if(panel==='profile'||panel==='password'){
    const button=document.querySelector('[data-account-dialog="'+panel+'-dialog"]');
    if(button){button.click();target=document.getElementById(panel+'-dialog');}
   }else if(panel==='clear_context'){
    document.querySelector('[data-account-dialog="profile-dialog"]')?.click();target=document.querySelector('#profile-dialog[open] #account-context-reset')||document.getElementById('profile-dialog');
   }else if(['display','theme','language','text_size'].includes(panel)){
    target=panel==='display'?document.querySelector('.header-preferences'):document.querySelector('[data-pref="'+panel+'"]')?.closest('.header-pref-group');
   }else if(panel==='interview'){
    document.querySelector('.iq-workspace')?.dispatchEvent(new CustomEvent('investiq:open-interview'));
    await new Promise(resolve=>setTimeout(resolve,80));target=document.querySelector('#iq-context-dialog[open] #iq-context-panel')||document.querySelector('#iq-context-panel');
   }else if(panel==='background')target=document.querySelector('.account-background')||document.querySelector('#iq-context-panel');
   else if(panel==='privacy'){target=document.querySelector('.privacy-note');if(target)target.open=true;}
   else if(panel==='logout'){document.querySelector('.account-menu')?.setAttribute('open','');target=document.querySelector('#logout');}
   else if(panel==='goals')target=document.querySelector('#iq-saved-goals')||document.querySelector('[data-context-field="goal"]')||document.querySelector('#account-goal')||document.querySelector('#iq-context-panel');
   else if(panel==='reminder_setup')target=document.querySelector('#invest-iq-reminder');
   else if(panel==='reminders'){target=document.querySelector('.iq-plans-disclosure');if(target)target.open=true;}
   else if(panel==='conversations'){target=document.querySelector('#iq-conversation-trigger');if(target)target.scrollIntoView({block:'center',behavior:'instant'});}
   else if(panel==='payment_history'){target=document.querySelector('#payment-history');if(target)target.open=true;}
   else if(panel==='scheduled_sips')target=document.querySelector('#scheduled-sips');
   else if(panel==='holding'&&/^\d{6}$/.test(url.searchParams.get('fund')||''))target=document.getElementById('holding-'+url.searchParams.get('fund'));
   else if(panel==='units')target=document.querySelector('#fund-units')||document.querySelector('[data-holding-units]');
   if(target){focusTarget(target);if(panel==='conversations'&&!target.disabled)target.click();}
   url.searchParams.delete('panel');history.replaceState(history.state,'',url.pathname+url.search+url.hash);
  }finally{pending=false;}
 }
 function navigate(route,{kind='workspace',before}={}){
  const path=valid(route);if(!path||!window.InvestIQNavigation)return false;
  remember(kind);before?.(route.sip_id);window.SIPApp?.closeForNavigation();
  const destination=new URL(path,location.origin);
  if(['creator','profile','clear_context','password','settings','theme','language','text_size','privacy','logout'].includes(route.navigation_target)){
   const current=new URL(location.href);current.searchParams.set('panel',destination.searchParams.get('panel'));history.replaceState(history.state,'',current);applyPanel();return true;
  }
  if(destination.pathname==='/invest-iq'&&location.pathname==='/invest-iq'&&document.querySelector('.iq-workspace')){
   document.querySelector('[data-iq-view="'+(destination.searchParams.get('view')||'conversation')+'"]')?.click();history.replaceState(history.state,'',destination);
   if(destination.searchParams.has('panel'))applyPanel();else focusTarget(document.querySelector(destination.searchParams.get('view')==='news'?'#iq-news-freshness':destination.searchParams.get('view')==='context'?'#iq-context-panel':'#invest-iq-chat'));return true;
  }
  window.InvestIQNavigation.visit(path);return true;
 }
 function bindLink(link,route,options={}){
  const path=valid(route);if(!path){link.removeAttribute('href');link.setAttribute('aria-disabled','true');return;}
  link.href=path;link.addEventListener('click',event=>{if(event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;event.preventDefault();navigate(route,options);});
 }
 function bindChoice(button,choice,options={}){
  if(!['fund','fund_row','fund_units'].includes(choice?.navigation_target)||!/^\d{6}$/.test(choice.fund_code||''))return false;
  const t=choice.navigation_target,code=choice.fund_code,url=t==='fund_row'?'/dashboard?panel=holding&fund='+code+'#holding-'+code:'/funds/'+code+(t==='fund_units'?'?panel=units#fund-units':'');
  button.addEventListener('click',()=>navigate({navigation_target:t,fund_code:code,url},options));return true;
 }
 back.addEventListener('click',async()=>{
  const item=read(),path=item&&safePath(item.path);if(!path)return;
  if(item.conversation)try{localStorage.setItem(item.kind==='workspace'?'invest-iq-conversation-'+viewer:'sip-companion:conversation:'+viewer,item.conversation);}catch{}
  save(null);back.hidden=true;window.SIPApp?.closeForNavigation();for(const dialog of document.querySelectorAll('dialog[open]'))dialog.close();
  const source=new URL(path,location.origin);
  const restore=async()=>{
   if(signal.aborted||document.body.dataset.viewerId!==viewer)return;
   if(item.kind==='overlay'){document.querySelector('#assistant-launcher')?.click();const area=document.querySelector('#question');if(area&&item.draft&&!area.value)area.value=item.draft;}
   else{await readyWorkspace();document.querySelector('[data-iq-view="conversation"]')?.click();const area=document.querySelector('#iq-message');if(area){if(item.draft&&!area.value)area.value=item.draft;area.focus({preventScroll:true});}focusTarget(document.querySelector('#invest-iq-chat'));}
  };
  if(source.pathname===location.pathname){await restore();return;}
  document.addEventListener('turbo:load',restore,{once:true,signal});window.InvestIQNavigation.visit(path);
 },{signal});
 function loaded(){back.hidden=!read();applyPanel();}
 document.addEventListener('turbo:load',loaded,{signal});window.InvestIQActions={bindLink,bindChoice,navigate,valid};loaded();
 return ()=>{controller.abort();clearHighlight();save(null);if(window.InvestIQActions?.navigate===navigate)delete window.InvestIQActions;};
});
