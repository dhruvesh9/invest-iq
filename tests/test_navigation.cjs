const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../app/static/navigation.js'),'utf8')
  .replace(/^import .*;$/m,'');
const handlers={};
function node(dataset={}) {
  return {dataset,attrs:{},focused:0,hidden:false,textContent:'',
    setAttribute(k,v){this.attrs[k]=v;},removeAttribute(k){delete this.attrs[k];},
    getAttribute(k){return this.attrs[k];},focus(){this.focused++;},
    classList:{values:{},toggle(k,v){this.values[k]=v;}}};
}
const invest=node(),dashboard=node(),sips=node(),menu=node(),drawer=node(),context=node(),label=node(),status=node();
invest.attrs.href='/invest-iq';dashboard.attrs.href='/dashboard';sips.attrs.href='/sips';menu.attrs.open='';
context.querySelector=()=>label;
const composer={value:'Keep my unfinished question'};
drawer.querySelector=()=>context;drawer.contains=target=>target===composer;
const heading=node();heading.textContent='Your investments';
function page(data={}) {const item=node({tab:'dashboard',sipId:'',fundCode:'',contextLabel:'',...data});item.querySelector=()=>heading;return item;}
let current=page(),mobile=false,closed=0,visits=0,pickerClosed=0,cleared=0,replaced=null;
const body=()=>({...node({viewerId:'demo-01',language:'en',theme:'light',textSize:'standard'}),querySelector:()=>current});
let mounts=0,teardowns=0;
const document={body:body(),documentElement:{dataset:{},lang:'en'},activeElement:null,
  addEventListener(type,fn){assert(!handlers[type],`Duplicate ${type}`);handlers[type]=fn;},
  querySelectorAll:selector=>selector==='.primary-nav a'?[dashboard,sips,invest]:[],
  querySelector:selector=>({'#page-content':current,'#assistant':drawer,'.account-menu':menu,'#navigation-status':status}[selector])};
const Turbo={config:{forms:{},drive:{}},visit(){},cache:{clear(){cleared++;}},setProgressBarDelay(value){assert.equal(value,180);}};
const location={pathname:'/dashboard',href:'http://localhost/dashboard',hash:'',replace(url){replaced=url;}};
const window={InvestIQPages:{beforeRender(){teardowns++;},mount(){mounts++;}},InvestIQLocale:{translate(){}},SIPConversationPicker:{close(){pickerClosed++;}},SIPApp:{closeForNavigation(){closed++;},pageLoaded(){visits++;}}};
vm.runInNewContext(source,{document,window,Turbo,location,matchMedia:()=>({matches:mobile})});
assert.equal(Turbo.config.forms.mode,'off');
function visit(data,action='advance',url='http://localhost/sips') {
  handlers['turbo:visit']({detail:{url,action}});
  const next=page(data),nextBody=body();nextBody.querySelector=()=>next;
  handlers['turbo:before-render']({detail:{newBody:nextBody}});
  current=next;document.body=nextBody;handlers['turbo:load']();
  return next;
}
let next=visit({tab:'sips',contextLabel:'Your SIPs'});
assert.equal(sips.attrs['aria-current'],'page');assert(!dashboard.attrs['aria-current']);
assert.equal(label.textContent,'Your SIPs');assert.equal(context.hidden,false);
assert.equal(Turbo.config.drive.progressBarDelay,180);
assert.equal(next.focused,1);assert.equal(status.textContent,'Your investments');
assert(!('open' in menu.attrs));assert.equal(pickerClosed,1);
visit({fundCode:'118989',contextLabel:'Fund A'});
assert.equal(drawer.dataset.fundCode,'118989');assert.equal(drawer.dataset.sipId,'');
visit({tab:'sips',sipId:'demo-01-sip-2',contextLabel:'SIP A'});
assert.equal(drawer.dataset.fundCode,'');assert.equal(drawer.dataset.sipId,'demo-01-sip-2');
next=visit({},'restore','http://localhost/dashboard');
assert.equal(next.focused,0);assert.equal(drawer.dataset.sipId,'');assert.equal(drawer.dataset.fundCode,'');
assert.equal(context.hidden,true);assert.equal(label.textContent,'');
assert.equal(dashboard.attrs['aria-current'],'page');
document.activeElement=composer;
next=visit({fundCode:'118989'});assert.equal(next.focused,0);
document.activeElement=null;location.hash='#assistant';
next=visit({});assert.equal(next.focused,0);location.hash='';
mobile=true;visit({tab:'sips'});assert.equal(closed,7);
let prevented=false;
const other=body();other.dataset.viewerId='demo-02';
handlers['turbo:before-render']({detail:{newBody:other},preventDefault(){prevented=true;}});
assert(!prevented);assert.equal(cleared,1);assert.equal(replaced,null);assert.equal(teardowns,8);assert.equal(mounts,7);
assert.equal(visits,7);
next=visit({tab:'invest-iq'});assert.equal(invest.attrs['aria-current'],'page');
console.log('PASS: client navigation updates all tabs and context, preserves focus/history, manages controllers and clears account cache without a document reload.');
