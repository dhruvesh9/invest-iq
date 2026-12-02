const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const code=fs.readFileSync(require('node:path').join(__dirname,'../app/static/tooltips.js'),'utf8');
function run(native) {
 let task=null;
 class Node {
  constructor(){this.handlers={};this.attrs={};this.style={};this.hidden=true;this.open=false;this.hover=false;}
  addEventListener(type,fn){this.handlers[type]=fn;this.bindings??={};this.bindings[type]=(this.bindings[type]||0)+1;}
  emit(type,event={}){this.handlers[type]?.(event);}
  setAttribute(k,v){this.attrs[k]=v;}
  removeAttribute(k){delete this.attrs[k];}
  contains(node){return node===this;}
  matches(selector){if(selector===':popover-open'){assert(native);return this.open;}return this.hover;}
  getBoundingClientRect(){return this.dataset?{left:280,top:160,bottom:204,width:120,height:44}:{width:300,height:80};}
 }
 const first=new Node();first.dataset={help:'Short demo explanation.'};
 const second=new Node();second.dataset={help:'Second explanation.'};
 let bubble;
 const doc=new Node();doc.documentElement={clientWidth:390};doc.activeElement=null;
 doc.querySelectorAll=()=>[first,second];
 doc.querySelector=()=>null;
 doc.createElement=()=>{bubble=new Node();if(native){bubble.showPopover=()=>bubble.open=true;bubble.hidePopover=()=>bubble.open=false;}return bubble;};
 doc.body={append:()=>{}};
 const win=new Node();win.innerHeight=700;
 vm.runInNewContext(code,{document:doc,window:win,setTimeout:fn=>task=fn,clearTimeout:()=>task=null});
 first.hover=true;first.emit('pointerenter',{pointerType:'mouse'});
 assert.equal(bubble.hidden,false);assert.equal(bubble.textContent,first.dataset.help);
 assert.equal(first.attrs['aria-describedby'],'context-tooltip');
 assert.equal(bubble.style.left,'78px'); // Clamped inside narrow viewport.
 first.hover=false;first.emit('pointerleave');task();assert.equal(bubble.hidden,true);
 doc.activeElement=first;first.emit('focus');assert.equal(bubble.hidden,false);
 let stopped=false;doc.emit('keydown',{key:'Escape',stopPropagation:()=>stopped=true});
 assert(stopped);assert.equal(bubble.hidden,true);assert(!first.attrs['aria-describedby']);
 first.emit('click');assert.equal(bubble.hidden,false);
 first.emit('click');assert.equal(bubble.hidden,true);
 first.emit('focus');first.emit('click'); // Focus followed by tap must stay open.
 first.emit('pointerleave');task();assert.equal(bubble.hidden,false);
 doc.emit('pointerdown',{target:new Node()});assert.equal(bubble.hidden,true);
 doc.activeElement=second;second.emit('focus');assert.equal(bubble.textContent,second.dataset.help);
 assert(!first.attrs['aria-describedby']);
 win.emit('resize');assert.equal(bubble.hidden,true);
 const third=new Node();third.dataset={help:'Help on the next page.'};
 doc.querySelectorAll=()=>[first,second,third];
 doc.emit('turbo:load');doc.emit('turbo:load');
 assert.equal(first.bindings.pointerenter,1);assert.equal(third.bindings.pointerenter,1);
 third.emit('focus');assert.equal(bubble.textContent,third.dataset.help);
 doc.emit('turbo:before-render');assert.equal(bubble.hidden,true);
 console.log(`PASS: ${native?'native popover':'fixed-position fallback'}: hover, focus, tap, Escape, outside click, resize, text switching and viewport clamp.`);
}
run(true);run(false);
