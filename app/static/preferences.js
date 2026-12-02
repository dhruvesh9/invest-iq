(() => {
  async function save(body) {
    const response=await fetch('/api/preferences',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const data=await response.json();if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'Could not save preferences');return data;
  }
  function apply(key,value) {
    document.documentElement.setAttribute({theme:'data-theme',language:'lang',text_size:'data-text-size'}[key],value);
    document.body.dataset[{theme:'theme',language:'language',text_size:'textSize'}[key]]=value;
    for(const button of document.querySelectorAll(`[data-pref="${key}"]`)){
      if(key==='theme'){
        button.dataset.value=value==='dark'?'light':'dark';button.removeAttribute('aria-pressed');button.setAttribute('aria-checked',String(value==='dark'));
        button.querySelector('span:last-child').textContent=window.InvestIQLocale.tr(value==='dark'?'Dark':'Light');
        button.setAttribute('aria-label',value==='dark'?'Switch to light theme':'Switch to dark theme');
      }else button.setAttribute('aria-pressed',String(button.dataset.value===value));
    }
  }
  const refresh=()=>window.InvestIQNavigation.visit(location.href,{action:'replace'});
  document.addEventListener('click',async event=>{
    if(event.target.closest('#account-context-reset')){
      if(!confirm(window.InvestIQLocale.tr('Clear saved interview answers and the generated profile? Chats and reminders will remain.')))return;
      try{const r=await fetch('/api/invest-iq/profile/reset',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({confirm:true})});if(!r.ok)throw Error('Could not reset context');document.querySelector('#profile-dialog').close();refresh();}catch(error){document.querySelector('#account-profile-status').textContent=error.message;}return;
    }
    const pref=event.target.closest('[data-pref]');
    if(pref){
      const key=pref.dataset.pref,value=pref.dataset.value;pref.disabled=true;
      try{
        if(document.body.dataset.viewerId)await save({[key]:value});
        else document.cookie=`ui_${key}=${encodeURIComponent(value)}; Path=/; Max-Age=31536000; SameSite=Lax`;
        if(key==='language'){await Promise.all([document.fonts.load('400 15px "Noto Sans Devanagari"'),document.fonts.load('600 18px "Noto Sans Devanagari"'),document.fonts.load('600 18px "Plus Jakarta Sans"')]);refresh();}else{apply(key,value);document.querySelector('#preference-status').textContent='Display preference saved.';}
      }catch(error){document.querySelector('#preference-status').textContent=error.message;}finally{pref.disabled=false;}
      return;
    }
    const open=event.target.closest('[data-account-dialog]');
    if(open){document.querySelector('.account-menu')?.removeAttribute('open');document.getElementById(open.dataset.accountDialog).showModal();}
    event.target.closest('[data-close-dialog]')?.closest('dialog').close();
  });
  document.addEventListener('submit',async event=>{
    const form=event.target;if(!['account-profile-form','account-password-form'].includes(form.id))return;
    event.preventDefault();const status=form.querySelector('[role=status]'),button=form.querySelector('button[type=submit]');button.disabled=true;
    try{
      const body=Object.fromEntries(new FormData(form));
      if(form.id==='account-profile-form'){
        const result=await save(body);document.querySelector('.account-menu .menu-panel>strong').textContent=result.display_name;document.querySelector('.account-menu .avatar').textContent=result.display_name[0];document.querySelector('#profile-dialog').close();refresh();
      }else{
        const r=await fetch('/api/account/password',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const data=await r.json();if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Could not change password');status.textContent=data.message;form.reset();
      }
    }catch(error){status.textContent=error.message;}finally{button.disabled=false;}
  });
})();
