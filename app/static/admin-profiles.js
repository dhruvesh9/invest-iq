window.InvestIQPages.register(()=>document.querySelector('#admin-profiles'),()=>{
const controller=new AbortController();const fetch=(url,options={})=>window.fetch(url,{...options,signal:controller.signal});const root=document.querySelector('#admin-profiles');if(!root)return;
const status=document.querySelector('#profile-admin-status');
function node(tag,text,parent){const n=document.createElement(tag);n.textContent=text;parent.append(n);return n;}
function label(key){return key.replaceAll('_',' ').replace(/^./,s=>s.toUpperCase());}
function fields(value,parent,depth=0){
  if(value===null||value===undefined){node('p','Not supplied',parent);return;}
  if(typeof value!=='object'){node('p',String(value),parent);return;}
  if(Array.isArray(value)){for(const item of value){if(item&&typeof item==='object'&&'text' in item)node('p',String(item.text),parent);else if(typeof item!=='object')node('p',String(item),parent);else if(depth<3)fields(item,parent,depth+1);}return;}
  const list=node('dl','',parent);list.className='profile-fields';
  for(const [key,item] of Object.entries(value)){
    const group=node('div','',list);node('dt',label(key),group);const description=node('dd','',group);
    if(typeof item==='object'&&item!==null&&depth<3)fields(item,description,depth+1);
    else node('span',item===null?'Not supplied':typeof item==='object'?JSON.stringify(item):String(item),description);
  }
}
async function load(){const r=await fetch('/api/admin/profiles');if(!r.ok)throw Error('Cannot load profiles');const rows=await r.json();root.replaceChildren();if(!rows.length)node('p','No saved profiles.',root);for(const row of rows){const card=node('section','',root);card.className='card';node('h2',row.name+' · '+row.email,card);const details=node('details','',card);node('summary','View saved answers and AI profile',details);fields(row.profile,details);const raw=node('details','',details);raw.className='profile-raw';node('summary','View raw record',raw);node('pre',JSON.stringify(row.profile,null,2),raw);const button=node('button','Reset saved profile and context',card);button.type='button';button.onclick=async()=>{if(!confirm('Clear this saved profile, interview answers and generated summary? Chats, plans and reminders will remain.'))return;button.disabled=true;try{const response=await fetch('/api/admin/profiles/'+row.id+'/reset',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({confirm:true})});if(!response.ok)throw Error('Reset failed');status.textContent=(await response.json()).scope;await load();}catch(e){status.textContent=e.message;button.disabled=false;}};}}
load().catch(e=>{if(!controller.signal.aborted)status.textContent=e.message;});
return ()=>controller.abort();});
