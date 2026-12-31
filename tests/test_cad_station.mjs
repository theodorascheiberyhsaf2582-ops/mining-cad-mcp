import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const window={};
const source=new URL('../skills/mining-cad/scripts/desk_station.js',import.meta.url);
vm.runInNewContext(readFileSync(source,'utf8'),{window});
const {point,project}=window.MineStation;
const row=Object.freeze({
  start_m:Object.freeze([36800000,2900000,1250]),
  end_m:Object.freeze([36800040,2899920,1210])
});
const a=[0,0],b=[100,0];
const close=(v,w)=>assert.ok(Math.abs(v-w)<1e-10,v+' != '+w);

test('interpolation follows ordered ENZ endpoints, including vertical shafts',()=>{
  const p=point(row,25);
  assert.deepEqual([...p],[36800010,2899980,1240]);
  assert.deepEqual([...point({start_m:row.end_m,end_m:row.start_m},75)],[...p]);
  assert.deepEqual([...point({start_m:[1,2,-20],end_m:[1,2,20]},50)],[1,2,0]);
  close(point(row,.01)[2],1249.996);
});

test('manual entries are neither coerced, snapped nor clamped',()=>{
  for(const v of [0,-1,100,101,null,undefined,'25',true,NaN,Infinity])
    assert.equal(point(row,v),null);
  assert.equal(point(null,50),null);
  for(const p of [null,a,[1,,3],[1,'2',3],[1,2,NaN],row.end_m])
    assert.equal(point({...row,start_m:p},50),null);
});

test('orthogonal projection ignores depth, reverses and translates without mutating inputs',()=>{
  const u=Object.freeze([10,20,500]),v=Object.freeze([70,100,-12]),p=Object.freeze([17,46,2]);
  const hit=project(u,v,p);
  assert.equal(hit.percent,25);
  assert.deepEqual([...hit.xy],[25,40]);
  close(hit.distance,10);
  assert.equal(project(v,u,p).percent,75);
  const shift=([x,y])=>[x+9000,y-1234];
  const moved=project(shift(u),shift(v),shift(p));
  assert.equal(moved.percent,hit.percent);
  assert.deepEqual([...moved.xy],shift(hit.xy));
});

test('hit radius includes the endpoints but excludes the extension of the line',()=>{
  assert.equal(project(a,b,[-22,0]).percent,.1);
  assert.equal(project(a,b,[122,0]).percent,99.9);
  assert.equal(project(a,b,[50,22]).distance,22);
  for(const p of [[-23,0],[120,10],[50,22.01]])assert.equal(project(a,b,p),null);
  const hit=project(a,b,[130,40],{maxDistance:Infinity});
  assert.equal(hit.percent,99.9);
  close(hit.xy[0],99.9);
  close(hit.distance,50);
});

test('snapping returns an interior multiple and the corresponding marker',()=>{
  assert.equal(project(a,b,[.15,0]).percent,.2);
  const hit=project(a,b,[23,2],{step:5});
  assert.deepEqual([...hit.xy],[25,0]);
  assert.equal(hit.distance,2);
  assert.equal(project(a,b,a,{step:5}).percent,5);
  assert.equal(project(a,b,b,{step:5}).percent,95);
  assert.equal(project(a,b,b,{step:3}).percent,99);
  close(project(a,b,b,{step:100/29}).percent,2800/29);
});

test('short, collapsed and malformed projections are rejected',()=>{
  assert.equal(project(a,[36,0],a).percent,.1);
  assert.equal(project(a,[35,0],a),null);
  assert.equal(project(a,[0,35],[0,7],{minPx:20}).percent,20);
  assert.equal(project(a,[0,0,500],a,{minPx:0}),null);
  for(const p of [null,[],[1,,3],[0,'1'],[NaN,0],[0,Infinity],[0,0,NaN]]){
    assert.equal(project(p,b,a),null);
    assert.equal(project(a,p,a),null);
    assert.equal(project(a,b,p),null);
  }
  for(const opts of [null,{minPx:-1},{maxDistance:-1},{maxDistance:NaN},{step:'1'},{step:0},{step:100}])
    assert.equal(project(a,b,a,opts),null);
});

function demoTrial(){
  const a={airway_id:1,start_m:[40,0,10],end_m:[20,-10,15],saved_m3s:7.5},
        b={airway_id:2,start_m:[0,0,1],end_m:[3,0,1],saved_m3s:1.2},
        c={airway_id:3,start_m:[3,0,1],end_m:[3,0,5],saved_m3s:7.1};
  const gate={airway_id:1,kind:'door',state:'closed',position:.35,resistance_ns2_m8:.08,
      point_m:[33,-3.5,11.75],flow_m3s:4.18};
  const model={flow_source:'saved',segments:[a,b,c]};
  const p={trial_map:{rates:[[3,0],[2,-.47],[1,4.18]],controls:[gate]},
     preview:{rows:[{airway_id:1,after_m3s:4.18,after:structuredClone(gate)}],
              airways:3,control_count:1,flow_source:'independent',after_check:{sweeps:16}}};
  return {model,p};
}
test('a trial uses the complete signed solution, including zero, without changing the saved model',()=>{
  const {model,p}=demoTrial(),old=structuredClone(model);
  const rendered=window.MineStation.trialModel(model,p);
  assert.equal(rendered.flow_source,'independent');
  assert.deepEqual(rendered.independent_check,{sweeps:16});
  assert.deepEqual(rendered.segments.map(x=>x.independent_m3s),[4.18,-.47,0]);
  assert.ok(rendered.segments.every(s=>s.saved_m3s===null));
  assert.equal(rendered.segments[0].control.kind,'door');
  assert.deepEqual(model,old);
  p.trial_map.controls=[];
  p.preview.control_count=0;
  p.preview.rows[0].after=null;
  assert.ok(!window.MineStation.trialModel(rendered,p).segments[0].control);
  assert.ok(rendered.segments[0].control);
});
test('never merge partial rankings, repeated IDs, wrong rates or misplaced markers into the trial',()=>{
  assert.equal(window.MineStation.trialModel({},{}),null);
  for(const mutate of [
    ({trial_map:m})=>m.rates.splice(1,1),
    ({trial_map:m})=>m.rates[0][0]=1,
    ({trial_map:m})=>m.rates[0][0]=4,
    ({trial_map:m})=>m.rates[1][1]=NaN,
    ({trial_map:m})=>m.rates[2][1]=8,
    ({trial_map:m})=>m.controls[0].point_m[0]+=.05,
    ({trial_map:m})=>m.controls[0].airway_id=12,
    ({trial_map:m})=>m.controls[0].kind='stopping',
    ({preview:s})=>s.flow_source='saved',
    ({preview:s})=>s.airways=250,
    ({preview:s})=>s.rows[0].after_m3s=7,
    ({preview:s})=>s.rows[0].after.position=.75]){
    const {model,p}=demoTrial();
    mutate(p);
    assert.throws(()=>window.MineStation.trialModel(model,p),/不匹配/);
  }
});

test('trial door types are bound to the request, saved baseline and summary, independent of flow',()=>{
  const {model,p}=demoTrial();
  const gate=p.trial_map.controls[0],detail=p.preview.rows[0];
  detail.before_m3s=7.5;
  const run=input=>window.MineStation.trialModel(model,p,[input]);
  const omitted={...gate};
  model.segments[0].control=detail.before={...gate,door_type:'automatic'};
  assert.throws(()=>run(omitted),/不匹配/);
  gate.door_type=detail.after.door_type='automatic';
  assert.equal(run(omitted).segments[0].control.door_type,'automatic');
  const clear={...omitted,door_type:'unknown'};
  assert.throws(()=>run(clear),/不匹配/);
  const replacement={...omitted,door_type:'regulating'};
  assert.throws(()=>run(replacement),/不匹配/);
  gate.door_type='regulating';assert.throws(()=>run(replacement),/不匹配/);
  detail.after.door_type='regulating';
  assert.equal(run(replacement).segments[0].control.door_type,'regulating');
  delete gate.door_type;delete detail.after.door_type;
  assert.ok(!('door_type' in run(clear).segments[0].control));
  assert.equal(model.segments[0].control.door_type,'automatic');
  detail.before={...detail.before,door_type:'ordinary'};
  assert.throws(()=>run(clear),/不匹配/);
});
test('a new door cannot acquire a type from its state, and no clear token can enter the model',()=>{
  for(const [kind,type] of [['door','automatic'],['door','unknown'],['door','other'],['regulator','ordinary']]){
    const {model,p}=demoTrial();
    const gate=p.trial_map.controls[0],detail=p.preview.rows[0];
    const request={...gate,kind};detail.before_m3s=7.5;
    Object.assign(gate,{kind,door_type:type});detail.after={...gate};
    assert.throws(()=>window.MineStation.trialModel(model,p,[request]),/不匹配/);
    if(type!=='automatic')assert.throws(()=>window.MineStation.trialModel(model,p),/不匹配/);
  }
});
test('an unrelated removal cannot change the annotation of an untouched door',()=>{
  const {model,p}=demoTrial();
  model.segments[0].control={...p.trial_map.controls[0],door_type:'ordinary'};
  p.preview.rows=[{airway_id:3,before_m3s:0,after:null,after_m3s:0}];
  const run=()=>window.MineStation.trialModel(model,p,[{airway_id:3,kind:'remove'}]);
  assert.throws(run,/不匹配/);
  p.trial_map.controls[0].door_type='ordinary';
  assert.equal(run().segments[0].control.door_type,'ordinary');
});
test('reordered facility batches are bound to the request, including removals and untouched controls',()=>{
  const {model,p}=demoTrial();
  const door=p.trial_map.controls[0];
  const old={airway_id:3,kind:'stopping',state:'sealed',position:.5,resistance_ns2_m8:0,basis:'示例'};
  const remove={airway_id:3,kind:'remove'};
  model.segments[2].control=old;
  const detail=p.preview.rows[0];
  detail.before_m3s=7.51;
  p.preview.rows.push({airway_id:3,before:old,before_m3s:0,after:null,after_m3s:0});
  const run=batch=>window.MineStation.trialModel(model,p,batch);
  const trial=run([remove,door]);
  assert.equal(trial.segments[0].control.kind,'door');
  assert.equal(trial.segments[2].control,undefined);
  for(const wrong of [[door],[door,old],[door,door],[remove,{...door,state:'open'}]])
    assert.throws(()=>run(wrong),/不匹配/);
  p.preview.rows.pop();
  assert.throws(()=>run([door]),/不匹配/);
});

test('inspection joins both independent runs by complete ID, never by saved flow or row order',()=>{
  const {model,p}=demoTrial(),inspect=window.MineStation.flowImpact;
  p.trial_map.baseline=[[1,6],[2,-3.1],[3,0]];
  p.preview.rows[0].before_m3s=6;
  p.preview.largest=[{airway_id:2,before_m3s:-3.1,after_m3s:-.47}];
  const trial=window.MineStation.trialModel(model,p);
  trial.segments.reverse();
  const result=inspect(model,trial);
  assert.deepEqual([...result.rows].map(r=>[r.id,r.kind,r.a,r.b]),[[2,'loss',-3.1,-.47],[1,'loss',6,4.18],[3,'near',0,0]]);
  close(result.rows[0].change,-2.63);
  assert.equal(result.colors.size,3);
  assert.equal(result.counts.loss,2);
  assert.equal(model.segments[0].saved_m3s,7.5);
  assert.ok(model.segments.every(r=>!Object.hasOwn(r,'trial_before_m3s')));
  delete trial.segments[0].trial_before_m3s;
  assert.equal(inspect(model,trial),null);
  for(const corrupt of [s=>s.pop(),s=>s[0][1]=NaN,s=>s[1][0]=3,s=>s[1][1]*=-1,
    s=>s[0][1]=7.5,s=>s[2][0]=99,s=>s[2][1]=null]){
    const wrong=structuredClone(p);corrupt(wrong.trial_map.baseline);
    assert.throws(()=>window.MineStation.trialModel(model,wrong),/不匹配/);
  }
});
test('changes by magnitude distinguish reversal, a sealed airway, near zero and a fixed external return',()=>{
  const pair=(i,q)=>({airway_id:i+1,independent_m3s:q,start_node:'A',end_node:'B',role:i===6?'external':'physical'});
  const old={segments:[-7,8,5,0,.00000001,1,-2].map((q,i)=>({...pair(i,q),saved_m3s:43}))};
  const candidate={flow_source:'independent',segments:[-9,-8,0,3,-.00000001,1.000099,-2].map((q,i)=>pair(i,q))};
  const before=structuredClone(old),after=structuredClone(candidate);
  const inspect=window.MineStation.flowImpact,frame=inspect(old,candidate);
  assert.deepEqual({...frame.counts},{gain:2,loss:1,near:3,reverse:1});
  assert.deepEqual([...frame.rows].slice(0,4).map(r=>[r.id,r.kind,r.change]),[
    [2,'reverse',0],[3,'loss',-5],[4,'gain',3],[1,'gain',2]]);
  assert.equal(frame.rows.find(r=>r.id===7).external,true);
  assert.equal(new Set(frame.colors.values()).size,4);
  assert.deepEqual(old,before);assert.deepEqual(candidate,after);
  for(const mutate of [(x,y)=>x.segments[0].independent_m3s=null,(x,y)=>y.segments[0].independent_m3s=Infinity,
    (x,y)=>x.segments.pop(),(x,y)=>y.segments[0].start_node='X',(x,y)=>x.segments[0].role='external',
    (x,y)=>y.flow_source='saved',(x,y)=>y.segments[0].saved_m3s=0,(x,y)=>y.segments[0].airway_id=2,
    (x,y)=>y.segments[0].end_node='C',(x,y)=>x.segments[0].airway_id=2]){
    const x=structuredClone(old),y=structuredClone(candidate);mutate(x,y);
    assert.equal(inspect(x,y),null);
  }
});
