/* One visible task at a time. News is a saved shared snapshot, never a provider call. */
window.InvestIQPages.register(()=>document.querySelector('.iq-workspace'),root=>{
  const controller=new AbortController(),signal=controller.signal;
  const tabs=[...root.querySelectorAll('[data-iq-view]')];
  const tr=value=>window.InvestIQLocale?.tr(value)||value;
  let news=null,newsPromise=null,filter='all',limit=3;
  function node(tag,text,parent,cls){const el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(cls)el.className=cls;if(parent)parent.append(el);return el;}
  function date(value,withTime=false){const d=new Date(value);return value&&!Number.isNaN(d.getTime())?window.InvestIQDate.format(value,withTime):tr('Date unavailable');}
  function sourceURL(value){try{const u=new URL(value);return ['https:','http:'].includes(u.protocol)&&!u.username&&!u.password?u.href:null;}catch{return null;}}
  function selectView(view,{focus=false,write=true}={}){
    if(!['conversation','context','news'].includes(view))view='conversation';
    for(const tab of tabs){const active=tab.dataset.iqView===view;tab.setAttribute('aria-selected',String(active));tab.tabIndex=active?0:-1;root.querySelector('#iq-view-'+tab.dataset.iqView).hidden=!active;if(active&&focus)tab.focus();}
    root.dataset.activeView=view;
    if(write){const url=new URL(location.href);if(view==='conversation')url.searchParams.delete('view');else url.searchParams.set('view',view);history.replaceState(history.state,'',url);}
    if(view==='news')loadNews();
  }
  tabs.forEach((tab,index)=>{
    tab.addEventListener('click',()=>selectView(tab.dataset.iqView),{signal});
    tab.addEventListener('keydown',event=>{
      let next=null;if(event.key==='ArrowRight')next=(index+1)%tabs.length;if(event.key==='ArrowLeft')next=(index+tabs.length-1)%tabs.length;if(event.key==='Home')next=0;if(event.key==='End')next=tabs.length-1;
      if(next!==null){event.preventDefault();selectView(tabs[next].dataset.iqView,{focus:true});}
    },{signal});
  });
  root.querySelectorAll('[data-iq-open]').forEach(button=>button.addEventListener('click',()=>selectView(button.dataset.iqOpen,{focus:true}),{signal}));
  const ask=message=>{selectView('conversation');root.dispatchEvent(new CustomEvent('investiq:ask',{detail:{message}}));};
  root.querySelector('#iq-news-explain')?.addEventListener('click',()=>ask('Explain the latest available market news in relation to my portfolio and saved context.'),{signal});
  function addIcon(button,name){const template=root.querySelector('#iq-icon-'+name);if(template)button.append(template.content.cloneNode(true));}
  function newsCard(article){
    const card=node('article',undefined,null,'iq-glass iq-news-card');
    const labels=node('div',undefined,card,'iq-news-labels');node('span',article.topic_label||tr('Market report'),labels,'iq-badge');
    node('p',(article.publisher||tr('Publisher unavailable'))+' · '+date(article.published_at),card,'iq-news-source');
    const title=node('h3',undefined,card),url=sourceURL(article.url);
    if(url){const a=node('a',article.title,title);a.href=url;a.target='_blank';a.rel='noopener noreferrer';a.dataset.noTranslate='';}else node('span',article.title,title).dataset.noTranslate='';
    if(article.description)node('p',article.description,card,'iq-news-description').dataset.noTranslate='';
    const relevance=node('div',undefined,card,'iq-news-relevance');node('span',tr('Why it may be relevant'),relevance,'iq-news-caption');node('p',article.relevance_label||article.topic_label||tr('General market background'),relevance);
    if(article.context_explanation)node('p',article.context_explanation,relevance,'iq-footnote');
    const analysis=article.analysis||{},tone=analysis.tone||'not_assessed';
    const toneLabels={positive:'Positive',negative:'Negative',mixed:'Mixed',neutral:'Neutral',unclear:'Unclear',not_assessed:'Not assessed'};
    const evidence=node('details',undefined,card,'iq-news-evidence');node('summary',tr('Source & tone checks'),evidence);
    if(article.description){node('p',tr('Source excerpt'),evidence,'iq-news-caption');node('p',article.description,evidence,'iq-footnote').dataset.noTranslate='';}
    node('p',tr('Reported tone')+': '+tr(toneLabels[tone]||'Not assessed'),evidence,'iq-footnote');
    if(analysis.evidence_quote)node('blockquote',analysis.evidence_quote,evidence).dataset.noTranslate='';
    node('p',analysis.method||tr('The report has not received an AI tone assessment.'),evidence,'iq-footnote');
    const actions=node('div',undefined,card,'iq-news-actions');
    if(url){const a=node('a',undefined,actions,'iq-button');addIcon(a,'brief');node('span',tr('Read source'),a);a.href=url;a.target='_blank';a.rel='noopener noreferrer';}
    const button=node('button',undefined,actions,'iq-button');button.type='button';addIcon(button,'send');node('span',tr('Ask Invest IQ'),button);
    button.addEventListener('click',()=>ask('Explain this news report using my portfolio and saved context: “'+article.title+'” ('+(article.publisher||'source')+', '+date(article.published_at)+').'),{signal});
    return card;
  }
  function renderNews(){
    if(!news)return;const target=root.querySelector('#iq-news');target.replaceChildren();
    const articles=(news.articles||[]).filter(a=>filter==='all'||(filter==='scheme'?(a.mentioned_schemes||[]).length>0:a.region===filter));
    if(!articles.length){const empty=node('div',undefined,target,'iq-glass iq-news-empty');node('h3',tr(filter==='scheme'?'No scheme mentions collected':'No saved reports available'),empty);node('p',tr(filter==='scheme'?'No exact scheme-name mentions were collected for your holdings. Broader economic reports remain available under All reports.':'The shared feed has no reports for this view. A scheduled or admin refresh can collect the next snapshot.'),empty,'muted');}
    articles.slice(0,limit).forEach(a=>target.append(newsCard(a)));
    root.querySelector('#iq-news-more').hidden=articles.length<=limit;
    const status=root.querySelector('#iq-news-freshness');const messages=[];
    if(news.fetched_at)messages.push(tr('Snapshot saved')+' '+date(news.fetched_at,true));
    if(news.delay_hours)messages.push(tr('GNews Free: 12-hour delay'));
    if(news.stale||news.collection_status==='previous_saved')messages.push(tr('Showing previously saved reports; a new collection is unavailable.'));
    if(news.refresh_in_progress)messages.push(tr('A shared refresh is in progress.'));
    if(!messages.length)messages.push(tr('No shared news snapshot has been collected yet.'));
    status.textContent=messages.join(' · ');
    if(news.tone_note)root.querySelector('#iq-news-tone-note').textContent=news.tone_note;
  }
  root.querySelectorAll('[data-news-filter]').forEach(button=>button.addEventListener('click',()=>{filter=button.dataset.newsFilter;limit=3;root.querySelectorAll('[data-news-filter]').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));renderNews();},{signal}));
  root.querySelector('#iq-news-more')?.addEventListener('click',()=>{limit+=3;renderNews();},{signal});
  async function loadNews(){
    if(news){renderNews();return;}if(newsPromise)return newsPromise;
    newsPromise=(async()=>{try{const response=await fetch('/api/invest-iq/news',{signal});if(!response.ok)throw Error('News unavailable');const data=await response.json();if(signal.aborted)return;news=data;renderNews();}catch(error){if(signal.aborted)return;const target=root.querySelector('#iq-news');target.replaceChildren();const empty=node('div',undefined,target,'iq-glass iq-news-empty');node('h3',tr('News is unavailable'),empty);node('p',tr('You can still use your conversation and saved context. Please try this view again later.'),empty,'muted');root.querySelector('#iq-news-freshness').textContent=tr('The saved news snapshot could not be loaded.');}finally{newsPromise=null;}})();return newsPromise;
  }
  selectView(new URL(location.href).searchParams.get('view')||'conversation',{write:false});
  return ()=>controller.abort();
});
