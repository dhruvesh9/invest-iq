window.InvestIQPages.register(()=>document.querySelector('.iq-workspace'),(root)=>{
  const initial=JSON.parse(root.querySelector('#iq-page-data')?.textContent||'{}');
  const controller=new AbortController();
  const fetch=(url,options={})=>window.fetch(url,{...options,signal:controller.signal});
  const iqPicker=window.createConversationPicker('iq-');
  const chat = document.querySelector('#invest-iq-chat');
  const status = document.querySelector('#invest-iq-answer');
  const transcript = document.querySelector('#iq-transcript');
  const picker = document.querySelector('#iq-conversation-picker');
  const storageKey = `invest-iq-conversation-${root.dataset.user}`;
  let cid = null, busy = false, profile = null, answers = {}, currentQuestion = null;
  function remember(value) { try { if(value) localStorage.setItem(storageKey,value); else localStorage.removeItem(storageKey); } catch {} }
  function recalled() { try { return localStorage.getItem(storageKey); } catch { return null; } }
  async function api(url, body) {
    const r = await fetch(url, body !== undefined ? {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)} : {});
    if (!r.ok) {
      if(r.status===401)window.InvestIQNavigation?.visit('/demo');
      let detail; try { detail = (await r.json()).detail; } catch {}
      throw Error(typeof detail === 'string' ? detail : `Request failed (${r.status}). Please try again.`);
    }
    return r.json();
  }
  function node(tag, text, parent, cls) {
    const el = document.createElement(tag); el.textContent = text;
    if (cls) el.className = cls; if (parent) parent.append(el); return el;
  }
  function icon(name) { return document.querySelector(`#iq-icon-${name}`)?.content.cloneNode(true) || document.createTextNode(''); }
  function button(text, name, parent, action, cls = 'iq-button') {
    const b = node('button',text,parent,cls); b.type = 'button'; b.prepend(icon(name)); b.onclick = action; return b;
  }
  function setBusy(value) {
    busy = value; status.dataset.busy = String(value);
    for (const b of root.querySelectorAll('[data-iq-prompt], #invest-iq-chat button, #invest-iq-new, #iq-conversation-picker')) b.disabled = value;
    transcript.setAttribute('aria-busy',String(value));
    iqPicker?.sync();
  }
  function drawReply(r,parent,question='') {
    const label = node('div','Invest IQ',parent,'iq-turn-label'); label.prepend(icon('brief'));
    for (const p of r.message.split(/\n\s*\n/)) node('p',p,parent);
    if (r.explanation) { const why = node('div','',parent,'iq-rationale'); node('strong','WHY THIS FITS',why); node('span',r.explanation,why); }
    if (r.steps?.length) { const list = node('ol','',parent,'iq-ai-steps'); for(const step of r.steps) node('li',step,list); }
    if(r.route){const a=node('a',r.route.label,parent,'reply-route');if(window.InvestIQActions)window.InvestIQActions.bindLink(a,r.route,{kind:'workspace'});else a.href=r.route.url;}
    for(const choice of r.choices||[]){const b=button(choice.label,'brief',parent,()=>{},'iq-button reply-choice');b.onclick=null;if(!window.InvestIQActions?.bindChoice(b,choice,{kind:'workspace'}))b.addEventListener('click',()=>send(question,choice.sip_id));}
    const footer = node('div','',parent,'iq-response-footer');
    const checked = r.evaluation?.passed || r.quality === 'checked_template';
    const badge = node('span',checked ? (r.intent==='app_navigation'?'Navigation checks passed':r.quality === 'reviewed_ai' ? 'AI response checks passed' : 'Reviewed content checks passed') : 'Safe fallback / needs detail',footer,'iq-check-badge'+(checked?'':' iq-fallback'));
    badge.prepend(icon('shield'));
    if(r.sources?.length || r.evaluation) {
      const details = node('details','',footer); node('summary',`Sources & response checks${r.sources?.length ? ` (${r.sources.length})` : ''}`,details);
      if(r.evaluation) node('p',r.evaluation.method,details);
      for(const s of r.sources || []) { const a = node('a',s.title,details); a.href = s.url; a.target = '_blank'; a.rel = 'noopener noreferrer'; node('small',`Source checked ${s.checked_on}`,details); }
    }
  }
  function turn(user,reply) {
    document.querySelector('#iq-welcome')?.remove();
    const u=node('article','',transcript,'iq-turn iq-turn-user'); node('p',user,u);
    drawReply(reply,node('article','',transcript,'iq-turn iq-turn-ai'),user);
  }
  async function refreshPicker(prefetched=null) {
    const data = prefetched || await api('/api/conversations'); picker.replaceChildren();
    node('option','Start a new conversation',picker).value='';
    for(const c of data.conversations) { const o=node('option',c.title,picker); o.value=c.id; }
    picker.value=cid || '';
    iqPicker?.sync();
  }
  async function openConversation(id) {
    const data=await api('/api/conversations/'+id); cid=id; remember(cid);
    transcript.replaceChildren(); for(const t of data.messages) turn(t.user_text,t.reply);
    if(!data.messages.length) node('p','A fresh conversation. What would you like to understand?',transcript,'muted');
    picker.value=cid; iqPicker?.sync(); transcript.scrollTop=transcript.scrollHeight;
  }
  async function send(text,selectedSip=null) {
    if(busy || !text.trim()) return;
    setBusy(true); status.textContent='Understanding your situation, then checking the answer…';
    try {
      if(!cid) { cid=(await api('/api/conversations',{})).id; remember(cid); }
      const reply=await api('/api/invest-iq/chat',{message:text,conversation_id:cid,selected_sip:selectedSip});
      turn(text,reply); chat.reset(); status.textContent=reply.technical_failure?'The answer could not pass all required checks. You can try again.':'';
      await Promise.all([loadItems(),refreshPicker()]); transcript.scrollTop=transcript.scrollHeight;
    } catch(e) { status.textContent=e.message; } finally { setBusy(false); chat.elements.message.focus(); }
  }
  chat.onsubmit=e=>{e.preventDefault();send(chat.elements.message.value);};
  chat.elements.message.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();chat.requestSubmit();}});
  document.querySelector('#invest-iq-new').onclick=async()=>{
    if(busy)return;setBusy(true);
    try{const fresh=await api('/api/conversations',{});cid=fresh.id;remember(cid);await refreshPicker();await openConversation(cid);status.textContent='';chat.elements.message.focus();}
    catch(e){status.textContent=e.message;}finally{setBusy(false);}
  };
  picker.onchange=async()=>{if(!picker.value){document.querySelector('#invest-iq-new').click();return;}try{await openConversation(picker.value);}catch(e){status.textContent=e.message;}};
  for(const b of root.querySelectorAll('[data-iq-prompt]')) b.onclick=()=>send(b.dataset.iqPrompt);
  async function update(id,body) { try { await api('/api/invest-iq/items/'+id,body); await loadItems(); } catch(e) { status.textContent=e.message; } }
  async function loadItems(prefetched=null) {
    const items=prefetched || await api('/api/invest-iq/items'); const plans=document.querySelector('#invest-iq-items'); plans.replaceChildren();
    profile=items.find(i=>i.kind==='profile')?.payload || null;
    if(!document.querySelector('#iq-interview-stage').dataset.editing) showSavedProfile();
    const visible=items.filter(i=>i.kind==='reminder'||(i.kind==='response'&&i.payload.steps?.length&&i.payload.plan_status!=='dismissed')).slice(0,8);
    if(!visible.length) node('p','Your optional plans and check-ins will appear here after a conversation.',plans,'iq-empty');
    for(const item of visible) {
      const p=item.payload, card=node('article','',plans,'iq-plan');
      if(item.kind==='reminder') {
        node('span',p.status,card,'iq-plan-status'); node('h3',`A moment to review · ${p.date}`,card);
        node('p',p.status==='scheduled'&&p.date<=new Date().toLocaleDateString('en-CA')?'Your check-in is due. Were you able to resolve the issue?':'An optional check-in, visible here when you return.',card);
        if(p.consent) button('Cancel check-in','close',card,()=>update(item.id,{cancel:true}));
      } else {
        node('span',p.plan_status || 'Awaiting your choice',card,'iq-plan-status');
        node('h3',p.diagnosis?.category?.replaceAll('_',' ').toLowerCase() || 'Your action plan',card);
        if(p.explanation) node('p',p.explanation,card);
        const checks=[];
        p.steps.forEach((step,i)=>{const label=node('label','',card,'iq-step'),c=document.createElement('input');c.type='checkbox';c.checked=(p.completed_steps||[]).includes(i);c.setAttribute('aria-label',step);label.append(c,document.createTextNode(step));checks.push(c);});
        const actions=node('div','',card,'iq-plan-actions');
        for(const [value,label,name] of [['accepted','Save progress','shield'],['resolved','Issue resolved','brief'],['needs_help','Need more help','plus'],['dismissed','Dismiss plan','close']])button(label,name,actions,()=>update(item.id,{status:value,completed_steps:checks.flatMap((c,i)=>c.checked?[i]:[])}));
      }
    }
  }
  const reminder=document.querySelector('#invest-iq-reminder');
  reminder.elements.date.min=new Date().toLocaleDateString('en-CA');
  reminder.onsubmit=async e=>{e.preventDefault();try{await api('/api/invest-iq/items',{kind:'reminder',date:reminder.elements.date.value,consent:reminder.elements.consent.checked});reminder.reset();status.textContent='Your optional check-in is saved.';await loadItems();}catch(err){status.textContent=err.message;}};
  // Interview: saved once, reviewed by the user, updated only when requested.
  const stage=document.querySelector('#iq-interview-stage'), interviewStatus=document.querySelector('#iq-interview-status'), start=document.querySelector('#iq-interview-start');
  const contextPanel=root.querySelector('#iq-context-panel');
  const contextDialog=root.querySelector('#iq-context-dialog');
  const contextHome=document.createComment('Saved context panel');
  contextPanel.before(contextHome);
  function placeContext(editing) {
    contextPanel.classList.toggle('is-editing',editing);
    if(editing) {
      contextDialog.querySelector('#iq-context-dialog-content').append(contextPanel);
      if(!contextDialog.open) contextDialog.showModal();
    } else {
      contextHome.after(contextPanel);
      if(contextDialog.open) contextDialog.close();
    }
  }
  function showSavedProfile() {
    placeContext(false);
    if(!profile) { stage.replaceChildren();stage.hidden=true;start.hidden=false;start.lastChild && (start.lastChild.textContent='Build my context');return; }
    start.hidden=true;stage.hidden=false;stage.replaceChildren();
    node('span','Saved context · used in future conversations',stage,'iq-plan-status');
    const generated=profile.generated_profile;
    if(generated?.summary) {
      for(const [key,title] of [['stable_preferences','How you like to learn'],['goals','Your goals'],['current_situation','Current situation']]) {
        const claims=generated.summary[key]||[];if(!claims.length)continue;const heading=node('h3',title,stage);if(key==='goals')heading.id='iq-saved-goals';for(const claim of claims)node('p',claim.text,stage,'iq-profile-claim');
      }
      node('p','AI summary based on your answers. Please correct anything that does not fit.',stage,'iq-footnote');
    } else node('p','Your answers are saved. AI summary: '+(generated?.status==='answers_only'?'unavailable; your explicit answers remain usable.':'not yet generated.'),stage,'iq-footnote');
    const details=node('details','',stage);node('summary','Review your saved answers',details);
    for(const [key,value]of Object.entries(profile.answers||{})){const row=node('p',`${key.replaceAll('_',' ')}: ${Array.isArray(value)?value.join(', '):value||'Skipped'}`,details,'iq-profile-claim');row.dataset.contextField=key;}
    button('Update my situation','edit',stage,()=>editProfile(false));
    button('Review all context','brief',stage,()=>reviewAnswers());
    if(profile.updated_at)node('small','Updated '+window.InvestIQDate.format(profile.updated_at),stage);
  }
  async function editProfile(fresh) {
    placeContext(true);

    answers=fresh?{}:{...(profile?.answers||{})};
    // Keep stable preferences. Ask about the situation again only on explicit update.
    if(!fresh)for(const key of ['concern','details','duration','payment','goal','goal_details','horizon'])delete answers[key];
    stage.dataset.editing='true';start.hidden=true;stage.hidden=false;await nextQuestion();
  }
  let thinkingTimer=null, interviewRun=0;
  function stopThinking(){if(thinkingTimer!==null){clearInterval(thinkingTimer);thinkingTimer=null;}}
  function showThinking(){
    stopThinking();stage.replaceChildren();interviewStatus.textContent='';
    const panel=node('div','',stage,'iq-thinking');panel.setAttribute('role','status');
    const mark=node('div','',panel,'iq-thinking-mark');mark.prepend(icon('brief'));
    const messages=['Thinking it through…','Finding the next useful question…','A moment to connect the dots…','Reviewing what you shared…'];
    let current=Math.floor(Math.random()*messages.length);
    const title=node('h3',messages[current],panel);title.setAttribute('aria-hidden','true');
    node('p','Your interview is still in progress. The next question will appear here.',panel,'iq-thinking-caption');
    const dots=node('div','',panel,'iq-thinking-dots');dots.setAttribute('aria-hidden','true');for(let i=0;i<3;i++)node('span','',dots);
    thinkingTimer=setInterval(()=>{current=(current+1+Math.floor(Math.random()*(messages.length-1)))%messages.length;title.textContent=messages[current];},3000);
    contextDialog.querySelector('.account-dialog-body').scrollTop=0;
  }
  start.onclick=()=>editProfile(true);
  function focusQuestion() {
    const scroller=contextDialog.querySelector('.account-dialog-body');
    scroller.scrollTop=0;
    const heading=stage.querySelector('h3');
    if(heading){heading.tabIndex=-1;heading.focus({preventScroll:true});}
  }
  contextDialog.addEventListener('close',()=>{
    interviewRun++;stopThinking();
    if(stage.dataset.editing){answers={...(profile?.answers||{})};delete stage.dataset.editing;showSavedProfile();}
  },{signal:controller.signal});
  async function nextQuestion() {
    const run=++interviewRun;showThinking();
    try {
      const data=await api('/api/invest-iq/interview',{answers});
      if(run!==interviewRun||!contextDialog.open)return;
      stopThinking();
      interviewStatus.textContent='';
      if(data.complete){reviewAnswers();return;}currentQuestion=data.question;renderQuestion();focusQuestion();
    } catch(e) { if(run!==interviewRun||controller.signal.aborted)return;stopThinking();stage.replaceChildren();interviewStatus.textContent=e.message;button('Try again','plus',stage,nextQuestion);button('Review what I shared','brief',stage,reviewAnswers); }
  }
  function renderQuestion() {
    const q=currentQuestion;stage.replaceChildren();
    node('span',q.section || 'Your situation',stage,'iq-plan-status');node('h3',q.title,stage);node('p',q.hint,stage,'iq-footnote');
    const form=node('form','',stage,'iq-interview-form');
    if(q.type==='text') { const area=node('textarea','',form);area.name='answer';area.maxLength=1200;area.rows=4;area.placeholder='In your own words…';area.setAttribute('aria-label',q.title); }
    else for(const [i,option]of q.options.entries()) {
      const label=node('label','',form,'iq-option');const input=document.createElement('input');input.type=q.type==='multi'?'checkbox':'radio';input.name='answer';input.value=option;input.id=`iq-answer-${i}`;label.append(input,document.createTextNode(option));
    }
    const actions=node('div','',form,'iq-plan-actions');
    const next=button('Continue','send',actions,()=>{},'iq-button iq-primary');next.type='submit';next.onclick=null;
    button('Skip','close',actions,()=>{answers[q.id]=null;nextQuestion();});
    button('Review now','brief',actions,reviewAnswers);
    form.onsubmit=e=>{e.preventDefault();const values=new FormData(form).getAll('answer');if(!values.length||(q.type==='text'&&!values[0].trim())){interviewStatus.textContent='Choose an answer, add your words, or skip.';return;}answers[q.id]=q.type==='multi'?values:values[0];nextQuestion();};
  }
  function reviewAnswers() {
    placeContext(true);
    stage.dataset.editing='true';stage.hidden=false;start.hidden=true;stage.replaceChildren();
    if(!Object.keys(answers).length)answers={...(profile?.answers||{})};
    node('h3','Does this sound like you?',stage);node('p','Review what you shared. Save once and reuse it in future conversations.',stage,'iq-footnote');
    for(const [key,value]of Object.entries(answers)) { const row=node('div','',stage,'iq-answer-review');node('p',`${key.replaceAll('_',' ')}: ${Array.isArray(value)?value.join(', '):value||'Skipped'}`,row);button('Change','edit',row,async()=>{delete answers[key];currentQuestion=null;await nextQuestion();}); }
    button('Save my context','shield',stage,async()=>{
      interviewStatus.textContent='Saving your preferences…';for(const b of stage.querySelectorAll('button'))b.disabled=true;
      try {const data=await api('/api/invest-iq/items',{kind:'profile',answers});profile=data.profile;delete stage.dataset.editing;interviewStatus.textContent='Saved. We will use this context until you choose to update it.';showSavedProfile();}
      catch(e){interviewStatus.textContent=e.message;for(const b of stage.querySelectorAll('button'))b.disabled=false;}
    },'iq-button iq-primary');
    button('Add more context','plus',stage,nextQuestion);
    button('Cancel edits','close',stage,()=>{answers={...(profile?.answers||{})};delete stage.dataset.editing;stage.replaceChildren();stage.hidden=true;showSavedProfile();});
    focusQuestion();
  }
  root.addEventListener('investiq:open-interview',()=>{if(profile){answers={...(profile.answers||{})};reviewAnswers();}else editProfile(true);},{signal:controller.signal});
  root.addEventListener('investiq:ask',event=>{
    const message=event.detail?.message;
    if(typeof message!=='string'||!message.trim())return;
    root.querySelector('[data-iq-view="conversation"]')?.click();
    send(message.slice(0,2000));
    document.querySelector('#iq-message')?.focus({preventScroll:true});
    document.querySelector('#iq-view-conversation')?.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
  },{signal:controller.signal});
  (async()=>{
    try {
      await loadItems(initial.items);await refreshPicker(initial.conversations);
      const stored=recalled();if(stored&&[...picker.options].some(o=>o.value===stored))await openConversation(stored);
      root.dataset.navigationReady='true';
      const info=await api('/api/invest-iq/status');document.querySelector('#iq-model-status').textContent=info.mode==='openai'?`${info.configured?'Live AI':'AI not configured'} · ${info.model} · ${info.reasoning} reasoning`:'Offline rules · not live AI';
    } catch(e) {status.textContent=e.message;}finally{root.dataset.navigationReady='true';}
  })();
return ()=>{stopThinking();interviewRun++;controller.abort();iqPicker?.destroy();};
});
