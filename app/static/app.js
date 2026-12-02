window.InvestIQPages.register(
  ()=>document.querySelector('#assistant') || document.querySelector('#login-form') || document.querySelector('#register-form') || document.querySelector('#admin-account-detail') || document.body,
  () => {
const controller=new AbortController(),timers=[];
const on=(target,type,handler,options={})=>target?.addEventListener(type,handler,{...options,signal:controller.signal});
const later=(handler,delay)=>{const id=window.setTimeout(handler,delay);timers.push([id,false]);return id;};
const every=(handler,delay)=>{const id=window.setInterval(handler,delay);timers.push([id,true]);return id;};
const fetch=(url,options={})=>window.fetch(url,{...options,signal:controller.signal});
async function api(url, body) {
  const response = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  if (!response.ok) {if(response.status===401&&drawer)window.InvestIQNavigation.visit('/demo');const data=await response.json(); throw new Error(typeof data.detail==='string'?data.detail:'Request could not be completed.');}
  return response;
}
async function readJSON(url) {
  const response=await fetch(url);
  if(!response.ok){if(response.status===401&&drawer)window.InvestIQNavigation.visit('/demo');throw new Error(response.status===401?'Log in to continue.':'Could not load chat history.');}
  return response.json();
}
on(document.querySelector('#logout'),'click',async()=>{
  try{await api('/api/logout',{});window.InvestIQNavigation.visit('/');}catch(error){window.alert(error.message);}
});
const form=document.querySelector('#chat-form');
let conversationId=null, busy=false;
const accountId=document.querySelector('#assistant')?.dataset.userId;
const storageKey=`sip-companion:conversation:${accountId}`;
const drawer=document.querySelector('#assistant');
const launcher=document.querySelector('#assistant-launcher');
let chatInitialized=false,lastDrawerTrigger=null;
const drawerKey=`sip-companion:drawer:${accountId}`;
let usageEnabled=false,lastInteraction=Date.now(),lastHeartbeat=Date.now();
const currentPage=()=>location.pathname.startsWith('/funds/')?'fund':location.pathname.startsWith('/sips/')?'sip':location.pathname==='/sips'?'sips':'dashboard';
function stored(key){try{return localStorage.getItem(key);}catch{return null;}}
function store(key,value){try{localStorage.setItem(key,value);}catch{/* Storage is optional. */}}
function closeDrawer(){
  window.SIPConversationPicker?.close();
  track('chat_close');
  drawer.hidden=true;
  const backdrop=document.querySelector('#assistant-backdrop');if(backdrop)backdrop.hidden=true;
  for(const el of document.querySelectorAll('#page-content,.header-wrap'))el.inert=false;
  launcher.setAttribute('aria-expanded','false');
  document.body.classList.remove('chat-is-open');store(drawerKey,'closed');
  (lastDrawerTrigger?.isConnected?lastDrawerTrigger:launcher).focus();
}
async function openDrawer(trigger=null){
  const wasClosed=drawer.hidden;
  lastDrawerTrigger=trigger||launcher;
  drawer.hidden=false;launcher.setAttribute('aria-expanded','true');
  drawer.setAttribute('aria-modal','true');
  const backdrop=document.querySelector('#assistant-backdrop');if(backdrop)backdrop.hidden=false;
  for(const el of document.querySelectorAll('#page-content,.header-wrap'))el.inert=true;
  document.body.classList.add('chat-is-open');store(drawerKey,'open');
  document.querySelector('#close-assistant').focus();
  if(wasClosed)track('chat_open');
  if(!chatInitialized){chatInitialized=true;await initializeChat();}
  else if(!busy){try{await refreshPicker();if(conversationId)await openConversation(conversationId);}catch(error){chatStatus(error.message,true);}}
}
function remember(id){try{localStorage.setItem(storageKey,id);}catch{/* History still works without browser storage. */}}
function remembered(){try{return localStorage.getItem(storageKey);}catch{return null;}}
function append(text, className='chat-item', container=null) {
  const node=document.createElement('div');node.className=className;node.textContent=text;
  drawer?.classList.add('has-messages');
  const log=container||document.querySelector('#chat-log');log.append(node);log.scrollTop=log.scrollHeight;return node;
}
function display(reply, node, question) {
  window.SIPChatView.renderInto(reply,node,{
    onChoice:choice=>send(question,choice.sip_id,choice.label),
    onRoute:sipId=>{track('ai_route_open',sipId);closeDrawer();}
  });
  const log=document.querySelector('#chat-log');log.scrollTop=log.scrollHeight;
}
function chatStatus(text, error=false) {
  if(controller.signal.aborted)return;
  const status=document.querySelector('#chat-status');
  if(!status)return;
  status.textContent=text;
  status.className=error?'chat-status-error':'sr-only';
}
function setBusy(value){
  if(controller.signal.aborted)return;
  busy=value;
  for(const id of ['send','new-chat','conversation-picker'])document.getElementById(id).disabled=value;
  document.getElementById('send').setAttribute('aria-busy',String(value));
  window.SIPConversationPicker?.sync();
  document.querySelectorAll('[data-prompt]').forEach(button=>button.disabled=value);
}
async function refreshPicker() {
  const data=await readJSON('/api/conversations');
  const picker=document.querySelector('#conversation-picker');picker.replaceChildren();
  for(const item of data.conversations){const option=document.createElement('option');option.value=item.id;option.textContent=item.title;picker.append(option);}
  picker.value=conversationId;
  window.SIPConversationPicker?.sync();
  return data.conversations;
}
async function openConversation(id) {
  const data=await readJSON(`/api/conversations/${encodeURIComponent(id)}`);
  conversationId=data.id;remember(data.id);
  document.querySelector('#conversation-picker').value=data.id;
  window.SIPConversationPicker?.sync();
  document.querySelector('#chat-log').replaceChildren();
  drawer.classList.remove('has-messages');
  const log=document.querySelector('#chat-log');
  const olderCount=Math.max(0,data.messages.length-4);
  let earlier=null;
  if(olderCount){
    earlier=document.createElement('details');earlier.className='earlier-messages';
    const summary=document.createElement('summary');summary.textContent=`Earlier messages (${olderCount*2})`;
    earlier.append(summary);log.append(earlier);
  }
  data.messages.forEach((turn,index)=>{
    const container=index<olderCount?earlier:log;
    append(window.SIPChatView.turnLabel(turn,data.messages[index-1]),'chat-item user-message',container);
    display(turn.reply,append('','chat-item',container),turn.user_text);
  });
  log.scrollTop=log.scrollHeight;
  chatStatus(data.messages.length?'Chat restored.':'New chat.');
}
async function newConversation() {
  const response=await api('/api/conversations',{});
  conversationId=(await response.json()).id;remember(conversationId);
  await refreshPicker();await openConversation(conversationId);
}
async function initializeChat() {
  setBusy(true);
  try{
    const items=await refreshPicker(),saved=remembered();
    if(items.length)await openConversation(items.some(item=>item.id===saved)?saved:items[0].id);
    else await newConversation();
  }catch(error){chatStatus(error.message,true);}
  finally{
    drawer.dataset.chatState='ready';
    document.querySelector('#chat-log').setAttribute('aria-busy','false');
    setBusy(false);
  }
}
async function send(message, selected=null, selectionLabel=null) {
  if(busy)return;
  if(!conversationId){chatStatus('Start a new chat before sending.',true);return;}
  setBusy(true);chatStatus('Checking…');append(selectionLabel||message,'chat-item user-message');const node=append('Checking…');
  try {
    const response=await api('/api/chat/stream',{message,selected_sip:selected||drawer.dataset.sipId||null,
      context_fund_code:drawer.dataset.fundCode||null,conversation_id:conversationId});
    const reader=response.body.getReader(), decoder=new TextDecoder();let buffer='',answered=false;
    while(true){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});let end;
      while((end=buffer.indexOf('\n\n'))>=0){const event=buffer.slice(0,end);buffer=buffer.slice(end+2);const line=event.split('\n').find(x=>x.startsWith('data: '));if(!line)continue;
        const data=JSON.parse(line.slice(6));if(event.startsWith('event: answer')){conversationId=data.conversation_id;remember(conversationId);display(data,node,message);answered=true;}else node.textContent=data.message;
      }
    }
    if(!answered)throw new Error('The response ended before checks finished. Nothing was changed.');
    chatStatus('Saved.');
    await refreshPicker();
  }catch(error){node.textContent=error.message;chatStatus('This turn may not be saved. Reopen the chat to check.',true);}
  finally{setBusy(false);}
}
if(form){
  on(form,'submit',event=>{event.preventDefault();if(busy)return;const input=document.querySelector('#question');const message=input.value.trim();if(message){send(message);input.value='';}});
  document.querySelectorAll('[data-prompt]').forEach(button=>on(button,'click',()=>send(button.dataset.prompt)));
  on(document.querySelector('#new-chat'),'click',async()=>{if(busy)return;setBusy(true);try{await newConversation();}catch(error){chatStatus(error.message,true);}finally{setBusy(false);}});
  on(document.querySelector('#conversation-picker'),'change',async event=>{setBusy(true);try{await openConversation(event.target.value);}catch(error){chatStatus(error.message,true);}finally{document.querySelector('#conversation-picker').value=conversationId;setBusy(false);}});
  on(launcher,'click',()=>openDrawer(launcher));
  on(document.querySelector('#close-assistant'),'click',closeDrawer);
  on(document.querySelector('#assistant-backdrop'),'click',closeDrawer);
  on(document,'click',event=>{
    const trigger=event.target.closest('[data-open-assistant], a[href="#assistant"]');
    if(trigger){event.preventDefault();openDrawer(trigger);}
    const control=event.target.closest('a.control');
    if(control)track('sip_control_open',drawer.dataset.sipId||null);
  });
  on(document,'keydown',event=>{
    if(drawer.hidden)return;
    if(event.key==='Escape'){event.preventDefault();closeDrawer();}
    if(event.key==='Tab'){
      const nodes=[...drawer.querySelectorAll('a,button,select,textarea,[tabindex="0"]')].filter(node=>!node.disabled&&node.getClientRects().length);
      const first=nodes[0],last=nodes.at(-1);
      if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}
      else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
    }
  });
  if(location.hash==='#assistant'||(stored(drawerKey)==='open'&&location.pathname!=='/invest-iq'))openDrawer();
}
const authStatus=document.querySelector('#auth-status');
document.querySelectorAll('[data-demo-auth]').forEach(button=>on(button,'click',()=>{
  authStatus.textContent=`${button.dataset.demoAuth} sign-in is unavailable. Use your email and password to log in.`;
}));
on(document.querySelector('#login-form'),'submit',async event=>{
  event.preventDefault();const button=document.querySelector('#auth-submit');button.disabled=true;
  button.setAttribute('aria-busy','true');button.textContent='Logging in…';authStatus.textContent='Opening your account…';
  try{const response=await api('/api/login',{email:document.querySelector('#auth-email').value,password:document.querySelector('#auth-password').value});window.InvestIQNavigation.visit((await response.json()).next);}
  catch(error){authStatus.textContent=error.message;button.disabled=false;button.setAttribute('aria-busy','false');button.textContent='Log in';}
});
on(document.querySelector('#register-form'),'submit',event=>{
  event.preventDefault();authStatus.textContent='Registration preview complete. Nothing was saved and no account was created. Use the Explore link to open a workspace.';
  event.target.reset();
});

// Optional, first-party usage events. Never record input values or key contents.

function browserDetails(){
  const ua=navigator.userAgent;
  const browser=/Edg\//.test(ua)?'Edge':/Firefox\//.test(ua)?'Firefox':/Chrome\//.test(ua)?'Chrome':/Safari\//.test(ua)?'Safari':'Other';
  const os=/Android/.test(ua)?'Android':/iPhone|iPad|iPod/.test(ua)?'iOS':/Windows/.test(ua)?'Windows':/Mac/.test(ua)?'macOS':/Linux/.test(ua)?'Linux':'Other';
  return {browser,operating_system:os,viewport_width:innerWidth,viewport_height:innerHeight,
    viewport_layout:innerWidth<=760?'mobile':innerWidth<=1100?'tablet':'desktop',
    time_zone:Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC',language:navigator.language||'en'};
}
function track(eventType,sipId=null,seconds=0){
  if(!usageEnabled)return;
  fetch('/api/activity',{method:'POST',headers:{'Content-Type':'application/json'},keepalive:true,
    body:JSON.stringify({event_type:eventType,page:currentPage(),target_sip_id:sipId,active_seconds:seconds,browser:browserDetails()})}).catch(()=>{});
}
if(form){
  const preference=document.querySelector('#usage-sharing');
  readJSON('/api/activity-preference').then(data=>{usageEnabled=data.enabled;preference.checked=data.enabled;if(usageEnabled)track('page_view');}).catch(()=>{});
  on(preference,'change',async()=>{
    try{const response=await api('/api/activity-preference',{enabled:preference.checked});usageEnabled=(await response.json()).enabled;if(usageEnabled)track('page_view');}
    catch{preference.checked=usageEnabled;}
  });
  for(const name of ['pointerdown','keydown','scroll'])on(document,name,()=>{lastInteraction=Date.now();},{passive:true});
  on(document,'visibilitychange',()=>{lastHeartbeat=Date.now();});
  every(()=>{const now=Date.now();if(document.visibilityState==='visible'&&now-lastInteraction<60000){track('heartbeat',null,Math.min(15,Math.floor((now-lastHeartbeat)/1000)));}lastHeartbeat=now;},15000);
}
// Called after Turbo visits. The chat, draft, stream and usage timer stay mounted.
let lastPage=null;
window.SIPApp={
  closeForNavigation(){if(drawer&&!drawer.hidden)closeDrawer();},
  pageLoaded(){
    if(!form)return;
    const page=location.pathname+location.search;
    if(lastPage!==null&&lastPage!==page){lastHeartbeat=Date.now();lastInteraction=Date.now();track('page_view');}
    lastPage=page;
  }
};
window.SIPApp.pageLoaded();
document.querySelectorAll('[data-admin-user]').forEach(button=>on(button,'click',async()=>{
  const panel=document.querySelector('#admin-account-detail');panel.hidden=false;panel.textContent='Loading your account…';
  try{const data=await readJSON(`/api/admin/users/${encodeURIComponent(button.dataset.adminUser)}`);panel.replaceChildren();
    const heading=document.createElement('h2');heading.textContent=data.user.name;panel.append(heading);
    const info=document.createElement('p');info.textContent=`${data.user.email} · ${data.holdings.length} holdings · ${data.sips.length} SIPs`;panel.append(info);
    const profile=document.createElement('p');const b=data.browser_profile;
    profile.textContent=b.provenance==='not_shared'?'No optional activity shared':`${b.provenance==='reported_with_usage_sharing'?'Browser-reported, opt-in':'Not shared'}: ${b.browser} · ${b.operating_system} · ${b.viewport_width} × ${b.viewport_height} (${b.viewport_layout} layout) · ${b.time_zone} · ${b.language}`;panel.append(profile);
    for(const holding of data.holdings){const row=document.createElement('p');row.textContent=`${holding.name} · ${holding.units} units`;panel.append(row);}
  }catch(error){panel.textContent=error.message;}
}));

return ()=>{usageEnabled=false;controller.abort();for(const [id,interval]of timers)(interval?clearInterval:clearTimeout)(id);};
});
