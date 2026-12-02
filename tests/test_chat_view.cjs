const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class Node {
  constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.handlers={};this.open=false;this.value='';}
  set textContent(value){this.value=value;this.children=[];}
  get textContent(){return this.value+this.children.map(child=>child.textContent).join('');}
  append(...children){this.children.push(...children);}
  prepend(child){this.children.unshift(child);}
  replaceChildren(...children){this.children=children;this.value='';}
  setAttribute(key,value){this.attrs[key]=value;}
  addEventListener(type,fn){this.handlers[type]=fn;}
}
const context={window:{},document:{createElement:tag=>new Node(tag),createElementNS:(_,tag)=>new Node(tag)}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../app/static/chat-view.js'),'utf8'),context);
const {renderInto,turnLabel}=context.window.SIPChatView;
let selected=null,opened=null;
const callbacks={onChoice:choice=>selected=choice,onRoute:id=>opened=id};
const reply={message:'Review this SIP. Nothing changed.\n\nFull verified rules remain available.',quality:'checked_template',as_of:'2026-10-31',sources:[{title:'<img src=x onerror=alert(1)>',url:'https://example.com/rules',checked_on:'2026-10-30'}],route:{label:'Open selected SIP',url:'/sips/demo-01-sip-2?action=edit_date',sip_id:'demo-01-sip-2'},choices:[]};
const node=new Node('div');renderInto(reply,node,callbacks);
assert.equal(node.children[0].textContent,'Review this SIP. Nothing changed.');
const route=node.children.find(child=>child.tag==='a');
assert.equal(route.href,reply.route.url);route.handlers.click();assert.equal(opened,reply.route.sip_id);
const footer=node.children.at(-1),details=footer.children.find(child=>child.tag==='details');
assert.equal(details.open,false);
assert.equal(footer.children[0].textContent,'Checked');
assert(details.textContent.includes('Full verified rules remain available.'));
assert(details.textContent.includes('2026-10-31'));
assert(details.textContent.includes('2026-10-30'));
assert(details.textContent.includes(reply.sources[0].title)); // Literal text, not interpreted markup.
const choice={label:'HDFC Mid Cap · ₹1,500 · day 10',sip_id:'demo-01-sip-2'};
const clarification={...reply,message:'Which SIP?',quality:'clarification',route:null,sources:[],choices:[choice]};
renderInto(clarification,node,callbacks);
node.children.find(child=>child.tag==='button').handlers.click();assert.equal(selected,choice);
assert.equal(node.children.at(-1).children[0].textContent,'Needs detail');
renderInto({...reply,message:'I cannot verify this.',quality:'fallback',route:null,sources:[]},node,callbacks);
assert.equal(node.children.at(-1).children[0].textContent,'Not verified');
assert(node.textContent.includes('I cannot verify this.'));
const previous={user_text:'Change my SIP date',reply:clarification};
assert.equal(turnLabel({user_text:previous.user_text,reply},previous),choice.label);
assert.equal(turnLabel({user_text:'A new question',reply},previous),'A new question');
assert.equal(turnLabel({user_text:previous.user_text,reply:{route:null}},previous),previous.user_text);
assert.equal(turnLabel({user_text:'First question',reply},null),'First question');
console.log('PASS: compact answers retain all rules, dates and sources; quality stays visible; route/choice callbacks work; restored selections use SIP labels.');
