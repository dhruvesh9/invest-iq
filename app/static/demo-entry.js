window.InvestIQPages.register(()=>document.querySelector('#demo-entry'),root=>{
  const controller=new AbortController(),status=root.querySelector('#demo-entry-status');
  const buttons=[root.querySelector('#demo-guided-start'),root.querySelector('#demo-free-start')];
  const tr=s=>window.InvestIQLocale?.tr(s)||s;
  async function start(guided){
    for(const button of buttons){button.disabled=true;button.setAttribute('aria-busy','true');}
    status.textContent=tr('Opening your workspace…');
    try{
      const r=await fetch('/api/demo/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({guided}),signal:controller.signal});
      const data=await r.json();if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Your workspace could not open. Please try again.');
      try{sessionStorage.removeItem('invest-iq-product-tour');}catch{}
      if(!window.InvestIQNavigation?.visit)throw Error('Navigation is still loading. Please press the button again.');
      window.InvestIQNavigation.visit(data.next);
    }catch(e){if(controller.signal.aborted)return;status.textContent=tr(e.message);for(const button of buttons){button.disabled=false;button.removeAttribute('aria-busy');}}
  }
  buttons[0].addEventListener('click',()=>start(true),{signal:controller.signal});buttons[1].addEventListener('click',()=>start(false),{signal:controller.signal});
  return ()=>controller.abort();
});
