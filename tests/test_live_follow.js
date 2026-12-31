/* Exercise the same read-only handoff used by WebView2 and the Codex panel.
   Run from a checkout with node tests/test_live_follow.js. No npm dependencies. */
'use strict';
const assert=require('node:assert/strict');
global.window={};
require('../skills/mining-cad/scripts/desk_live.js');
const {inspect,entry,delta,anchors,single,watcher,capable}=window.MineLive;
const hash=n=>n.toString(16).padStart(64,'0');
const history=no=>Array.from({length:no},(_,i)=>({no:i+1,sha256:hash(i+1)}));
function sample(no,air=true){
  const ids=Array.from({length:air?196:238},(_,i)=>i+1);
  if(air)ids.push(239,240,241);
  return {example:air?'yunxiu_air':'yunxiu_physical',kind:'network',teaching:true,
    session:'联合练习',state:'clean',no,revision:hash(no),source_sha256:hash(900),history:history(no),
    monitor:{enabled:false},pending:[],components:{ventsim:air},flow_source:air?'independent':'none',
    model:{segments:ids.map(n=>({airway_id:n,start_node:'L'+n,end_node:'R'+n,
      start_m:[n,0,10],end_m:[n,1,10],width_m:5,height_m:4,length_m:1,k_kg_m3:.01,
      independent_m3s:air?-2:null,saved_m3s:null}))}};
}
const first=sample(2),prev=entry(first,88,true),later=sample(5);
assert.equal(prev.id,'V088');
assert.equal(prev.rows.length,196);
assert.equal(prev.canTest,true);
assert.equal(prev.flow,-2);
assert.deepEqual(inspect(prev,first),{same:true});
assert.deepEqual(inspect(prev,later),{advanced:true});
assert.ok(inspect(prev,null).issue);
for(const bad of [
  {session:'另一个模型'},{source_sha256:hash(901)},{revision:hash(2)},{teaching:false},
  {no:1},{history:[]},{history:[null,...history(5)]},{history:history(5).slice(2)},
  {history:[...history(2),...history(5).slice(3)]},
  {history:[...history(2),...history(5).slice(1)]},
  {history:[...history(2),{no:3,sha256:hash(2)},...history(5).slice(3)]},
  {history:[...history(4),{no:5,sha256:hash(9)}]},{pending:['3dmine']},
  {monitor:{enabled:true,phase:'writing'}},{monitor:{enabled:true,phase:'settling'}},
  {monitor:{error:'锁定'}},...['interrupted','blocked','review','conflict','no_change'].map(state=>({state}))
])assert.ok(inspect(prev,{...later,...bad}).issue,JSON.stringify(bad));
assert.ok(!capable({...first,example:'toString'}));
assert.throws(()=>entry({...first,state:'conflict'},88,true));
assert.throws(()=>entry(first,239,true));
assert.throws(()=>entry(first,238,true));
for(const id of [1,'196',0,196.5,241]){
  const bad=sample(2);
  bad.model.segments[195].airway_id=id;
  assert.throws(()=>entry(bad,88,true));
}
const physical=entry(sample(2,false),238,true);
assert.equal(physical.rows.length,238);
assert.ok(!physical.canTest&&physical.flow===null);
assert.equal(watcher({monitor:{elsewhere:true}}),'elsewhere');
assert.equal(watcher({monitor:{enabled:true}}),'here');
assert.equal(single(prev,null).follow,false);
first.flow_source='saved';
assert.throws(()=>entry(first,88,true));
for(const row of first.model.segments)row.saved_m3s=-3;
const saved=entry(first,88,true);
assert.ok(saved.saved&&saved.flow===-3);
later.model.segments[87].width_m=5.6;
later.model.segments[87].start_m=[88,0,11.5];
later.model.segments[87].independent_m3s=-1;
const next=entry(later,88,true);
assert.deepEqual(delta(saved,next),{from:2,to:5,geometry:['V088'],nodes:1,peak:1.5,materials:0,q:1,reset:196,accepted:0});
assert.equal(delta(next,saved).accepted,196);
next.rows[87].from='F0';
assert.throws(()=>delta(saved,next));
const entries=new Map([['V088',next.rows[87]]]);
const marks=anchors({air:true,entries},{F0:[88,0,10]},[{id:'V042',nodes:['F0','B']},{id:'V088',nodes:['F0','R88']}]);
assert.deepEqual(marks,{warnings:[{name:'回风井口',id:'V088',d:1.5}],gap:['V042']});
const equipped=sample(3),leg=equipped.model.segments[87];
const gate={kind:'door',state:'closed',position:.31,resistance_ns2_m8:.08,basis:'<QA>教学',label:'untrusted'};
leg.control={...gate,point_m:[0,0,0]};
const withDoor=entry(equipped,88,true);
assert.equal(withDoor.rows[87].control.label,'风门 · 门型待核 · 关闭有漏风');
assert.ok(!Object.hasOwn(withDoor.rows[87].control,'door_type'));
let last=withDoor;
for(const [door_type,title] of [['ordinary','普通风门'],['automatic','自动风门'],['regulating','调节风门']]){
  leg.control={...gate,door_type};
  const projected=entry(equipped,88,true),c=projected.rows[87].control;
  assert.equal(c.label,title+' · 关闭有漏风');
  assert.equal(c.door_type,door_type);
  assert.deepEqual(delta(last,projected),{from:3,to:3,controls:1,nodes:0,geometry:[],materials:0,q:0,reset:0,accepted:0,peak:0});
  assert.equal(delta(projected,entry(equipped,88,true)).controls,undefined);
  last=projected;
}
for(const door_type of [undefined,null,false,{},['ordinary'],'unknown','toString','__proto__','automatic ']){
  leg.control={...gate,door_type};
  assert.throws(()=>entry(equipped,88,true),/设施/);
}
for(const [kind,state] of [['regulator','throttled'],['stopping','leaky'],['curtain','lowered']]){
  leg.control={...gate,kind,state,door_type:'ordinary'};
  assert.throws(()=>entry(equipped,88,true),/设施/);
}
leg.control={...gate};
assert.equal(delta(prev,withDoor).controls,1);
assert.equal(delta(withDoor,prev).controls,1);
leg.start_m=[88,0,11.5];
leg.control.point_m=[88,.31,10];
assert.equal(delta(withDoor,entry(equipped,88,true)).controls,undefined);
leg.control.basis='新的取值';
assert.equal(delta(withDoor,entry(equipped,88,true)).controls,1);
for(const bad of [{kind:'constructor'},{state:'__proto__'},{position:0},{position:'0.31'},{basis:''},
                  {resistance_ns2_m8:0},{kind:'stopping',state:'sealed',resistance_ns2_m8:0}]){
  leg.control={...gate,...bad};
  assert.throws(()=>entry(equipped,88,true),/设施/);
}
leg.independent_m3s=0;
assert.equal(entry(equipped,88,true).rows[87].control.state,'sealed');
equipped.model.segments.at(-1).control=gate;
assert.throws(()=>entry(equipped,88,true),/边界/);
console.log('Verified full-mine follow handoff, revisions, save states, flow provenance and collar gaps.');
