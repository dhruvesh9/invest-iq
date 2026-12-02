const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../app/static/conversation-picker.js'),'utf8');
function test(native) {
 let doc;
 class Node {
  constructor(tag='div'){this.tag=tag;this.children=[];this.attrs={};this.handlers={};this.style={};this.hidden=true;this.disabled=false;this.textContent='';this.open=false;this.classes={};this.classList={toggle:(key,value)=>this.classes[key]=value};}
  append(child){this.children.push(child);}
  replaceChildren(){this.children=[];}
  setAttribute(k,v){this.attrs[k]=v;}
  getAttribute(k){return this.attrs[k];}
  addEventListener(k,fn){this.handlers[k]=fn;}
  emit(k,event={}){this.handlers[k]?.({preventDefault(){},stopPropagation(){},...event});}
  dispatchEvent(event){this.emitted=event;this.emit(event.type,event);}
  focus(){doc.activeElement=this;}
  contains(target){return target===this||this.children.some(child=>child.contains(target));}
  querySelectorAll(){return this.children.filter(node=>node.attrs.role==='option');}
  querySelector(){return new Node('svg');}
  cloneNode(){return new Node(this.tag);}
  matches(){assert(native);return this.open;}
  getBoundingClientRect(){return this.tag==='trigger'?{left:300,bottom:220,width:180}:{width:280,height:190};}
 }
 const select=new Node('select');select.value='a';select.hidden=true;
 select.options=[{value:'a',textContent:'New conversation'},{value:'b',textContent:'Change SIP date'},{value:'c',textContent:'Portfolio question'}];
 const trigger=new Node('trigger'),panel=new Node(),list=new Node(),title=new Node();
 panel.append(list);
 if(native){panel.showPopover=()=>panel.open=true;panel.hidePopover=()=>panel.open=false;}
 const nodes={'#conversation-picker':select,'#conversation-trigger':trigger,'#conversation-menu':panel,'#conversation-options':list,'#conversation-title':title};
 doc=new Node('document');doc.documentElement={clientWidth:390};doc.querySelector=selector=>nodes[selector];doc.createElement=tag=>new Node(tag);
 const win=new Node('window');win.innerHeight=700;
 class Event {constructor(type,options){this.type=type;Object.assign(this,options);}}
 win.InvestIQPages={register(key,mount){if(key())mount();}};
 vm.runInNewContext(source,{document:doc,window:win,Event,AbortController});
 assert.equal(title.textContent,'Current chat');assert.equal(list.children.length,3);
 assert.equal(list.children[0].attrs['aria-selected'],'true');
 trigger.emit('keydown',{key:'ArrowDown'});
 assert.equal(panel.hidden,false);assert.equal(trigger.attrs['aria-expanded'],'true');assert.equal(doc.activeElement,list.children[0]);
 if(native){assert.equal(panel.style.left,'98px');assert.equal(panel.style.width,'280px');}
 list.emit('keydown',{key:'ArrowDown'});assert.equal(doc.activeElement,list.children[1]);
 list.emit('keydown',{key:'End'});assert.equal(doc.activeElement,list.children[2]);
 list.emit('keydown',{key:'Home'});assert.equal(doc.activeElement,list.children[0]);
 list.children[1].emit('click');
 assert.equal(select.value,'b');assert.equal(select.emitted.type,'change');assert.equal(select.emitted.bubbles,true);
 assert.equal(title.textContent,'Change SIP date');assert.equal(panel.hidden,true);
 assert.equal(list.children[1].attrs['aria-selected'],'true');
 trigger.emit('keydown',{key:'ArrowUp'});assert.equal(doc.activeElement,list.children[2]);
 let stopped=false;doc.emit('keydown',{key:'Escape',stopPropagation(){stopped=true;}});
 assert(stopped);assert.equal(panel.hidden,true);assert.equal(doc.activeElement,trigger);
 trigger.emit('click');doc.emit('keydown',{key:'Tab'});assert.equal(panel.hidden,true);assert.equal(doc.activeElement,trigger);
 trigger.emit('click');doc.emit('pointerdown',{target:new Node()});assert.equal(panel.hidden,true);
 trigger.emit('click');win.emit('resize');assert.equal(panel.hidden,true);
 trigger.emit('click');select.disabled=true;win.SIPConversationPicker.sync();assert.equal(trigger.disabled,true);assert.equal(panel.hidden,true);
 trigger.emit('click');assert.equal(panel.hidden,true);
 select.disabled=false;select.value='a';win.SIPConversationPicker.sync();assert.equal(title.textContent,'Current chat');
 select.options=[];win.SIPConversationPicker.sync();assert.equal(trigger.disabled,true);
 console.log(`PASS: ${native?'native popover':'fallback'} picker selection, selected state, busy state, empty state, arrow/Home/End keys, Escape, Tab, outside click and resize.`);
}
test(true);test(false);
