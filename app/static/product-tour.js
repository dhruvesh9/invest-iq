/* Optional, action-free product tour. Only explicit example clicks submit a question. */
window.InvestIQPages.register(()=>document.querySelector('#product-tour'),root=>{
  const controller=new AbortController(),signal=controller.signal,card=root.querySelector('.product-tour-card'),highlight=root.querySelector('.product-tour-highlight');
  const key='invest-iq-product-tour',viewer=document.body.dataset.viewerId;
  let state=null,observer=null,raf=0,target=null,routePending=false,scrollStep=-1,returnFocus=null;
  const hi=()=>document.documentElement.lang==='hi';const text=(en,hindi)=>hi()?hindi:en;
  const steps=[
    {route:'/dashboard',selector:'.portfolio-summary',title:['Your portfolio, with a date','आपका पोर्टफ़ोलियो और उसकी तारीख़'],body:['Review the current value, recorded cost and holdings. The date shows which NAV snapshot is being used.','मौजूदा मूल्य, दर्ज लागत और होल्डिंग देखें। तारीख़ बताती है कि NAV का कौन-सा डेटा इस्तेमाल हुआ है।']},
    {route:'/sips',allowDetail:true,selector:'.control-row, .sip-card',title:['Find the SIP controls','SIP के कंट्रोल खोजें'],body:['Review an SIP’s amount, date and status. Open its controls to inspect the available screens. These previews do not execute a financial transaction.','SIP की राशि, तारीख़ और स्थिति देखें। उपलब्ध स्क्रीन समझने के लिए कंट्रोल खोलें। इन प्रीव्यू से कोई वित्तीय लेन-देन नहीं होता।']},
    {route:'/sips',selector:'.page-heading [data-open-assistant]',title:['Find any control in one ask','एक सवाल में कोई भी कंट्रोल खोजें'],body:['Not sure where a setting lives? Use “Find a control with companion ↗” and say what you want, like “change my midcap SIP date”. The companion explains what that control does and gives you a checked link to it. It never changes your SIP on its own; you decide whether to open the link.','कोई सेटिंग कहाँ है, पता नहीं? “साथी की मदद से कंट्रोल खोजें ↗” चुनें और अपनी ज़रूरत लिखें, जैसे “मेरे मिडकैप SIP की तारीख़ बदलनी है”। साथी बताता है कि वह कंट्रोल क्या करता है और उसका जाँचा हुआ लिंक देता है। वह आपके SIP में खुद कोई बदलाव नहीं करता; लिंक खोलना आपका फ़ैसला है।']},
    {route:'/invest-iq?view=conversation',selector:'#invest-iq-prompts, #iq-message',title:['Ask in your own words','अपने शब्दों में पूछें'],body:['Choose a suggested question or type your concern. The companion uses the account and relevant saved context, then checks the answer before showing it.','सुझाया गया सवाल चुनें या अपनी चिंता लिखें। साथी खाते और प्रासंगिक सेव की गई जानकारी का उपयोग करता है और दिखाने से पहले जवाब जाँचता है।']},
    {route:'/invest-iq?view=context',selector:'#iq-context-panel h2',title:['Your context stays yours','आपकी जानकारी अलग रहती है'],body:['Build or review the saved profile here. The interview asks one question at a time. You can skip, edit or clear your answers; reminders are optional.','सेव की गई जानकारी यहाँ बनाएँ या देखें। इंटरव्यू में एक समय पर एक सवाल आता है। जवाब छोड़ें, बदलें या मिटाएँ; रिमाइंडर वैकल्पिक हैं।']},
    {route:'/invest-iq?view=news',selector:'#iq-news .iq-news-card, #iq-news-freshness',title:['Keep news in context','खबरों को संदर्भ में देखें'],body:['Inspect publication dates, publisher links and headline-tone checks. News is separate from your saved profile. A headline does not prove an impact on your fund; GNews Free has a 12-hour delay.','प्रकाशन की तारीख़, मूल स्रोत और खबर के स्वर की जाँच देखें। खबरें आपकी सेव की गई जानकारी से अलग हैं। केवल शीर्षक से फ़ंड पर असर साबित नहीं होता; GNews Free में 12 घंटे की देरी है।']},
    {route:'/invest-iq?view=conversation',selector:'.iq-turn-ai:last-child .iq-response-footer, #invest-iq-prompts, #iq-message',title:['Inspect a real response check','जवाब की वास्तविक जाँच देखें'],body:['Ask the portfolio-summary example below, then open “Sources & response checks” under the answer. You can also try a fund-pick request to see the advice boundary. Questions run only when you choose to send them.','नीचे पोर्टफ़ोलियो सारांश का उदाहरण पूछें, फिर जवाब के नीचे स्रोत और जाँच खोलें। सलाह की सीमा देखने के लिए फ़ंड चुनने का सवाल भी पूछ सकते हैं। आपकी कार्रवाई के बिना कोई सवाल नहीं भेजा जाता।']}
  ];
  function read(){try{const s=JSON.parse(sessionStorage.getItem(key));return s?.viewer===viewer&&Number.isInteger(s.step)&&s.step>=0&&s.step<steps.length?s:null;}catch{return null;}}
  function save(){try{if(state)sessionStorage.setItem(key,JSON.stringify(state));else sessionStorage.removeItem(key);}catch{}}
  function stop(){document.body.classList.remove('product-tour-active');state=null;save();root.hidden=true;target=null;highlight.hidden=true;observer?.disconnect();observer=null;cancelAnimationFrame(raf);const focus=returnFocus?.isConnected&&returnFocus.offsetParent?returnFocus:document.querySelector('#page-content');focus?.focus({preventScroll:true});}
  function navigate(url){if(!window.InvestIQNavigation?.visit){routePending=false;return;}routePending=true;window.InvestIQNavigation.visit(url);}
  function stepRoute(step){
    // Each step opens its page once. Pages the visitor opens afterwards (e.g. a control the companion linked to) are left alone.
    if(state.routed===step)return false;
    state.routed=step;save();
    const url=new URL(location.href);
    if(steps[step].allowDetail&&url.pathname.startsWith('/sips/'))return false;
    const desired=new URL(steps[step].route,location.origin);
    if(url.pathname===desired.pathname){
      if(desired.pathname==='/invest-iq')document.querySelector('[data-iq-view="'+desired.searchParams.get('view')+'"]')?.click();
      return false;
    }
    navigate(desired.pathname+desired.search);return true;
  }
  function position(){
    raf=0;if(!state||root.hidden)return;
    const candidates=[...document.querySelectorAll(steps[state.step].selector)];target=candidates.find(n=>n.getClientRects().length&&n.offsetWidth&&n.offsetHeight)||null;
    if(!target){highlight.hidden=true;unplace();return;}
    if(scrollStep!==state.step){scrollStep=state.step;target.scrollIntoView({block:'center',behavior:'instant'});makeRoom(target);}
    const rect=target.getBoundingClientRect(),pad=6,vw=document.documentElement.clientWidth;
    highlight.hidden=false;highlight.style.left=Math.max(4,rect.left-pad)+'px';highlight.style.top=Math.max(4,rect.top-pad)+'px';highlight.style.width=Math.min(vw-8,rect.width+pad*2)+'px';highlight.style.height=Math.min(innerHeight-8,rect.height+pad*2)+'px';
    place(rect,pad);
  }
  // Put the guide in the screen corner that covers the least of the highlighted target (none, whenever there is room).
  function place(rect,pad){
    const vw=document.documentElement.clientWidth,vh=innerHeight,m=vw<=540?12:24;
    const box=card.getBoundingClientRect(),w=box.width,h=box.height;
    const t={l:rect.left-pad-8,t:rect.top-pad-8,r:rect.right+pad+8,b:rect.bottom+pad+8};
    const xs=[vw-m-w,m,vw-8-w,8],ys=[vh-m-h,m,vh-8-h,8]; // Tighter 8px edges are a fallback for crowded screens.
    let best=null;
    for(const y of ys)for(const x of xs){
      const ox=Math.max(0,Math.min(x+w,t.r)-Math.max(x,t.l)),oy=Math.max(0,Math.min(y+h,t.b)-Math.max(y,t.t)),overlap=ox*oy;
      if(!best||overlap<best.overlap)best={x,y,overlap};
      if(overlap===0)break;
    }
    if(best.overlap>0){ // No free corner: use the side of the screen away from the target.
      const above=rect.top+rect.height/2>vh/2;best.y=above?m:vh-m-h;
    }
    card.style.left=Math.max(8,best.x)+'px';card.style.top=Math.max(8,best.y)+'px';card.style.right='auto';card.style.bottom='auto';
  }
  // If no corner is free with the target centred, scroll the target to the top (or bottom) so the guide fits beside it.
  function makeRoom(node){
    const r=node.getBoundingClientRect(),vh=innerHeight,m=document.documentElement.clientWidth<=540?12:24,h=card.getBoundingClientRect().height,gap=20;
    if(cornerOverlap(r)===0||r.height+h+2*m+gap>vh)return;
    window.scrollBy({top:r.top-m-gap,behavior:'instant'});
    const after=node.getBoundingClientRect();
    if(after.bottom+gap>vh-m-h)window.scrollBy({top:after.bottom-(vh-m),behavior:'instant'});
  }
  function cornerOverlap(r){
    const vw=document.documentElement.clientWidth,vh=innerHeight,m=vw<=540?12:24,box=card.getBoundingClientRect(),w=box.width,h=box.height;
    let least=Infinity;
    for(const y of [vh-m-h,m])for(const x of [vw-m-w,m]){const ox=Math.max(0,Math.min(x+w,r.right+14)-Math.max(x,r.left-14)),oy=Math.max(0,Math.min(y+h,r.bottom+14)-Math.max(y,r.top-14));least=Math.min(least,ox*oy);}
    return least;
  }
  function unplace(){card.style.left=card.style.top=card.style.right=card.style.bottom='';}
  function schedule(){if(!raf)raf=requestAnimationFrame(position);}
  function watch(){observer?.disconnect();const page=document.querySelector('#page-content');if(page){observer=new MutationObserver(schedule);observer.observe(page,{childList:true,subtree:true});}}
  function render(){
    if(!state)return;document.body.classList.add('product-tour-active');root.hidden=false;const s=steps[state.step],lang=hi()?1:0;
    root.querySelector('#product-tour-progress').textContent=text('Step ','चरण ')+(state.step+1)+text(' of ',' / ')+steps.length;
    root.querySelector('#product-tour-title').textContent=s.title[lang];root.querySelector('#product-tour-copy').textContent=s.body[lang];
    const disclosure=root.querySelector('#product-tour-disclosure');disclosure.hidden=state.step!==0;disclosure.textContent=text('You are exploring a demo account. The investor details and investments are fictional.','आप एक डेमो खाता देख रहे हैं। निवेशक की जानकारी और निवेश काल्पनिक हैं।');
    root.querySelector('#product-tour-back').disabled=state.step===0;root.querySelector('#product-tour-back').textContent=text('Back','पीछे');
    root.querySelector('#product-tour-next').textContent=state.step===steps.length-1?text('Finish tour','टूर पूरा करें'):text('Next','आगे');
    root.querySelector('#product-tour-skip').textContent=text('Skip tour','टूर छोड़ें');
    const example=root.querySelector('#product-tour-example');example.hidden=state.step!==steps.length-1;example.textContent=text('Try portfolio summary','पोर्टफ़ोलियो सारांश पूछें');
    root.querySelector('#product-tour-hint').textContent=text('You can explore the highlighted area or continue.','हाइलाइट किया गया भाग देखें या आगे बढ़ें।');
    if(!routePending&&!stepRoute(state.step)){watch();schedule();}
  }
  function start(){returnFocus=document.activeElement;state={viewer,step:0};scrollStep=-1;save();render();card.querySelector('#product-tour-title')?.focus({preventScroll:true});}
  root.querySelector('#product-tour-back').addEventListener('click',()=>{if(state&&state.step>0){state.step--;scrollStep=-1;save();render();}},{signal});
  root.querySelector('#product-tour-next').addEventListener('click',()=>{if(!state)return;if(state.step===steps.length-1){stop();return;}state.step++;scrollStep=-1;save();render();},{signal});
  root.querySelector('#product-tour-skip').addEventListener('click',stop,{signal});
  root.querySelector('#product-tour-example').addEventListener('click',()=>{
    document.querySelector('[data-iq-view="conversation"]')?.click();const workspace=document.querySelector('.iq-workspace');
    workspace?.dispatchEvent(new CustomEvent('investiq:ask',{detail:{message:'Summarise my portfolio snapshot'}}));
    scrollStep=-1;schedule();
  },{signal});
  document.addEventListener('click',event=>{if(event.target.closest('[data-start-product-tour]')){event.preventDefault();document.querySelector('.account-menu')?.removeAttribute('open');start();}},{signal});
  document.addEventListener('keydown',event=>{if(state&&event.key==='Escape'&&!event.defaultPrevented&&!document.body.classList.contains('chat-is-open')&&!document.querySelector('dialog[open]')){event.preventDefault();stop();}},{signal});
  function loaded(){
    routePending=false;
    const url=new URL(location.href);
    if(url.searchParams.get('tour')==='1'){url.searchParams.delete('tour');history.replaceState(history.state,'',url);state={viewer,step:0};scrollStep=-1;save();}
    else state=read();
    if(state){watch();render();}
  }
  // Lock page scrolling while the tour runs so the highlight stays on its target; the guide card itself can still scroll.
  const scrollAllowed=()=>!state||document.body.classList.contains('chat-is-open')||document.querySelector('dialog[open]');
  const blockScroll=event=>{if(!scrollAllowed()&&!highlight.hidden&&!card.contains(event.target))event.preventDefault();};
  document.addEventListener('wheel',blockScroll,{signal,passive:false});document.addEventListener('touchmove',blockScroll,{signal,passive:false});
  document.addEventListener('keydown',event=>{if(scrollAllowed()||highlight.hidden||card.contains(event.target)||event.target.closest?.('input,textarea,select,[contenteditable]'))return;if(['ArrowUp','ArrowDown','PageUp','PageDown','Home','End',' '].includes(event.key)&&!event.target.closest?.('button,a,summary'))event.preventDefault();},{signal});
  document.addEventListener('turbo:load',loaded,{signal});window.addEventListener('resize',schedule,{signal,passive:true});window.addEventListener('scroll',schedule,{signal,passive:true,capture:true});
  window.InvestIQTour={start,stop};loaded();
  return ()=>{controller.abort();observer?.disconnect();cancelAnimationFrame(raf);if(window.InvestIQTour?.start===start)delete window.InvestIQTour;};
});
