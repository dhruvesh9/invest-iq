/* SSR handles first paint. This controller translates only retained/dynamic UI. */
(() => {
  const dictionary=window.InvestIQHindi || {}, reverse=new Map(Object.entries(dictionary).map(([en,hi])=>[hi,en]));
  const originals=new WeakMap();
  const ignored='script,style,pre,[data-no-translate],.user-message,.iq-turn-user';
  function tr(value,language=document.documentElement.lang){return language==='hi'?(dictionary[value]||value):value;}
  // Display dates as "7th Nov 2026" in every language, matching the server's i18n.format_date.
  const months=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  function formatDate(value,withTime=false){
    if(value===null||value===undefined||value==='')return '';
    const iso=typeof value==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(value);
    const d=iso?new Date(value+'T00:00:00'):new Date(value);if(Number.isNaN(d.getTime()))return String(value);
    const day=d.getDate(),pad=n=>String(n).padStart(2,'0');
    const suffix=day%100>=10&&day%100<=20?'th':({1:'st',2:'nd',3:'rd'})[day%10]||'th';
    const text=day+suffix+' '+months[d.getMonth()]+' '+d.getFullYear();
    return withTime?text+', '+pad(d.getHours())+':'+pad(d.getMinutes()):text;
  }
  window.InvestIQDate={format:formatDate};
  function translate(root,language=document.documentElement.lang){
    if(!root)return;
    if(root.nodeType===Node.TEXT_NODE){
      if(root.parentElement?.closest(ignored))return;
      const current=root.nodeValue,trimmed=current.trim();if(!trimmed)return;
      const english=originals.get(root)||reverse.get(trimmed)||trimmed;
      originals.set(root,english);
      const next=tr(english,language);if(next!==trimmed)root.nodeValue=current.replace(trimmed,next);
      return;
    }
    if(root.nodeType!==Node.ELEMENT_NODE&&root.nodeType!==Node.DOCUMENT_NODE)return;
    if(root.nodeType===Node.ELEMENT_NODE&&root.closest(ignored))return;
    for(const element of root.querySelectorAll?.('[placeholder],[aria-label]')||[]){
      if(element.closest(ignored))continue;
      for(const attribute of ['placeholder','aria-label']){
        const value=element.getAttribute(attribute);if(!value)continue;
        const original=reverse.get(value)||value,next=tr(original,language);if(next!==value)element.setAttribute(attribute,next);
      }
    }
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),nodes=[];while(walker.nextNode())nodes.push(walker.currentNode);for(const node of nodes)translate(node,language);
  }
  window.InvestIQLocale={tr,translate};
  // MutationObserver callbacks run before the browser's next paint. Dictionary is
  // already loaded from the shared head, so no fetch/English intermediate state.
  new MutationObserver(records=>{for(const record of records){if(record.type==='characterData')translate(record.target);else for(const node of record.addedNodes)translate(node);}}).observe(document.body,{subtree:true,childList:true,characterData:true});
  translate(document.body);
})();
