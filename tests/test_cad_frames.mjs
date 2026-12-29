import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const source=readFileSync(new URL('../skills/mining-cad/scripts/cad_move.js',import.meta.url),'utf8');
const window={};
vm.runInNewContext(source,{window});
const {sectionFrames,changedRows,translationGroup,translateRows}=window.MineMove;
const east=[1,0,0],north=[0,1,0],up=[0,0,1];
const plan=[[0,0,0],[20,0,0],[20,20,0],[40,20,0],[40,40,0]];
const outline=[[-2000,0],[2000,0],[2000,3000],[-2000,3000]];
const dot=(p,q)=>p.reduce((a,x,i)=>a+x*q[i],0);
const sub=(p,q)=>p.map((x,i)=>x-q[i]);
const unit=p=>p.map(x=>x/Math.hypot(...p));
const axis=s=>unit(sub(s.end_m,s.start_m));
function close(p,q,tol=1e-12){
  assert.equal(p.length,3);
  assert.ok(Math.hypot(...sub(p,q))<tol,p+' != '+q);
}
function route(points=plan,name='R',first=1){
  return points.slice(1).map((p,j)=>({
    airway_id:first+j,route:name,segment:j+1,start_node:name+j,end_node:name+(j+1),
    start_m:points[j],end_m:p,length_m:Math.hypot(...sub(p,points[j])),
    section_xy_mm:outline,u_axis:north,v_axis:up
  }));
}
function report(segments=route()){
  return {kind:'report',segments,section_up:Object.fromEntries(segments.map(s=>[s.airway_id,up]))};
}
function cut(s,side,[x,y]){
  const p=s[side+'_m'],n=s['cut_'+side],t=axis(s);
  const d=s.u_axis.map((u,i)=>(u*x+s.v_axis[i]*y)/1000);
  return p.map((a,i)=>a+d[i]-t[i]*dot(d,n)/dot(t,n));
}
function joints(rows){
  close(rows[0].cut_start,axis(rows[0]));
  close(rows.at(-1).cut_end,axis(rows.at(-1)));
  for(const [j,a] of rows.slice(0,-1).entries()){
    const b=rows[j+1];
    close(a.cut_end,b.cut_start);
    close(a.cut_end,unit(axis(a).map((v,i)=>v+axis(b)[i])));
    for(const p of outline)close(cut(a,'end',p),cut(b,'start',p));
  }
}

test('reversing and inclining a network edge keeps the floor under its crown',()=>{
  const [s]=route(plan.slice(0,2));
  s.control={position:.25,point_m:[5,0,0]};
  const model={kind:'network',segments:[s],section_up:{1:[0,0,7]}},before=structuredClone(model);
  for(const end of [[-20,0,0],[-20,0,15],[-20,0,-15],[-20,1e-9,0]]){
    const {rows:[row],ids,frameIds}=changedRows(model,s,[s.start_m,end]);
    assert.deepEqual([...ids],[1]);
    assert.deepEqual([...frameIds],[]);
    close(row.u_axis,unit([-end[1],end[0],0]));
    close(row.v_axis,unit(up.map((v,i)=>v-axis(row)[2]*axis(row)[i])));
    close(row.control.point_m,end.map(x=>x*.25));
    assert.ok(cut(row,'end',outline[2])[2]>cut(row,'end',outline[1])[2]);
    joints([row]);
  }
  assert.deepEqual(model,before);
});

test('a vertical shaft uses its own up even at a shared network node',()=>{
  const [a,b]=route([[0,0,0],[20,0,0],[20,0,20]]);
  b.segment=1;b.route='shaft';
  const model={kind:'network',segments:[a,b],section_up:{1:up,2:[0,2,0]}};
  const [first,shaft]=sectionFrames(model,model.segments);
  close(first.cut_end,east);close(shaft.cut_start,up);
  close(shaft.u_axis,east);close(shaft.v_axis,north);
  const {rows,frameIds}=changedRows(model,b,[b.start_m,[20,0,-15]]);
  close(rows[1].u_axis,[-1,0,0]);close(rows[1].v_axis,north);
  assert.deepEqual([...frameIds],[]);
  for(const end of [[0,0,10],[.000009,0,10]])
    assert.throws(()=>changedRows(model,a,[a.start_m,end]),/V001.*平行/);
  for(const direction of [undefined,[0,0,0],[NaN,1,2],up])
    assert.throws(()=>sectionFrames({...model,section_up:{1:up,2:direction}},model.segments),/V002/);
});

test('3D miter rings match design_drifts.stations in route order without reordering rows',()=>{
  const [a,b,c,d]=route([plan[0],plan[1],[20,20,5],...plan.slice(3)]);
  const [other]=route([plan[1],[20,0,20]],'shaft',50);
  other.start_node=a.end_node;
  const model=report([d,other,b,a,c]);
  model.section_up[50]=north;
  const before=structuredClone(model),rows=sectionFrames(model,model.segments);
  assert.deepEqual(Array.from(rows,s=>s.airway_id),[4,50,2,1,3]);
  const [last,shaft,second,first,third]=rows;
  joints([first,second,third,last]);joints([shaft]);
  close(shaft.v_axis,north);
  // Reference frame and upper right corner from Python stations(path, xy, up, "R").
  close(second.u_axis,[-.9701425001453319,.05882352941176472,-.23529411764705882]);
  close(second.v_axis,[-.24253562503633297,-.23529411764705882,.9411764705882353]);
  close(cut(second,'end',outline[2]),[17.33210812460034,22.66789187539966,8.166972968849915]);
  sectionFrames(model,rows).forEach((s,i)=>assert.equal(s,rows[i]));
  assert.deepEqual(model,before);
});

test('an upstream change rolls downstream sections even when both cuts and endpoints stay put',()=>{
  const model=report(),before=structuredClone(model),s=model.segments[0];
  const {rows,ids,frameIds}=changedRows(model,s,[[0,0,5],s.end_m]);
  assert.deepEqual([...ids],[1]);
  assert.deepEqual([...frameIds],[2,3,4]);
  close(rows[3].v_axis,[.24253562503633297,0,.9701425001453319]);
  close(cut(rows[3],'start',outline[2]),[38.78732187481833,21.212678125181665,3.3954987505086613]);
  joints(rows);
  for(const z of [0,1e-12]){
    const reset=changedRows(model,s,[[0,0,z],s.end_m]);
    assert.deepEqual([...reset.ids],z?[1]:[]);
    assert.deepEqual([...reset.frameIds],[]);
  }
  assert.deepEqual(model,before);
});

test('cut-only neighbours are counted separately, with no false propagation beyond them',()=>{
  const model=report(route([...plan,[40,40,20]]));
  model.segments=structuredClone(sectionFrames(model,model.segments));
  const before=structuredClone(model),s=model.segments[1];
  const {rows,ids,frameIds}=changedRows(model,s,[s.start_m,[20,20,5]]);
  assert.deepEqual([...ids],[2,3]);
  assert.deepEqual([...frameIds],[1,4]);
  for(const i of [0,3]){
    close(rows[i].u_axis,before.segments[i].u_axis);
    close(rows[i].v_axis,before.segments[i].v_axis);
  }
  joints(rows);
  const group=translationGroup(model,[1,2]);
  const moved=translateRows(model,group,[0,0,5]);
  assert.deepEqual([...moved.ids],[1,2,3]);
  // Turns from N into a descending edge and back to N cancel the roll.
  assert.deepEqual([...moved.frameIds],[4]);
  close(moved.rows[4].v_axis,[0,-1,0]);
  assert.equal(moved.changes.length,3);
  joints(moved.rows);
  assert.deepEqual(model,before);
});

test('near reversals, intersecting cuts and broken routes stop a preview before mutation',()=>{
  const model=report(),before=structuredClone(model),[s]=model.segments;
  for(const p of [[20,10,0],[20.00009,10,0]])
    assert.throws(()=>changedRows(model,s,[p,s.end_m]),/V002.*折返/);
  assert.throws(()=>changedRows(model,s,[[19,0,0],s.end_m]),/V001.*重叠/);
  for(const patch of [{segment:4},{start_node:'other'},{start_m:[19,0,0]}]){
    const bad=model.segments.map((r,i)=>i===1?{...r,...patch}:r);
    assert.throws(()=>sectionFrames(model,bad),/不连续/);
  }
  assert.throws(()=>sectionFrames(model,[{...s,end_m:[Infinity,0,0]}]),/V001.*坐标/);
  assert.deepEqual(model,before);
});

test('frame-only locks block both interactive edits and a later preview, without adding node edits',async()=>{
  const model=report(),session={session:'test',state:'clean',revision:1,teaching:true};
  model.source_kind='report_drifts';
  let locked='v4',draws=0,planned;
  // Drive the public movement panel callbacks with minimal DOM substitutes.
  const elements=new Map(),noop=()=>{};
  const $=id=>{
    if(!elements.has(id))elements.set(id,{
      id,value:'',dataset:{},classList:{add:noop,toggle:noop},setAttribute:noop,
      addEventListener(type,fn){this[type]=fn;},querySelector:$,replaceChildren:noop,append:noop,
      get valueAsNumber(){return Number(this.value);}
    });
    return elements.get(id);
  };
  let serial=0;
  const win={addEventListener:noop,MineClearance:{monitor:()=>({update:noop,draw:noop,dispose:noop})}},document={addEventListener:noop,createElement:()=>$('el'+ ++serial)};
  vm.runInNewContext(source,{window:win,document,requestAnimationFrame:noop});
  const view={canvas:$('canvas'),cad:{explicit:()=>['v1'],locked:k=>k===locked,hidden:()=>false,close:noop},
    origin:[0,0,0],at:p=>p,focus:noop,layers:{solid:true},draw:noop,previewAxes:()=>draws++};
  const state=()=>({model,session,selected:1,kind:'mine'});
  const panel=win.MineMove.attach({view,$,state,esc:String,guard:noop,mark:noop,run:(_,fn)=>fn(),plan:c=>planned=c});
  panel.start();
  const input=$('mvA2'),edit=z=>{input.value=String(z);input.oninput();};
  const preview=()=>$('el1').click({target:{closest:()=>({dataset:{move:'preview'}})}});
  edit(5);
  assert.match($('mvAlert').textContent,/已锁定.*V004/);
  assert.equal(draws,0);
  locked=null;edit(5);
  assert.match($('mvRows').textContent,/另有 3 段断面联动/);
  locked='v3';
  await assert.rejects(preview(),/已锁定.*V003/);
  assert.equal(planned,undefined);
  locked=null;await preview();
  assert.deepEqual(structuredClone(planned),[{airway_id:1,field:'start_m',value:[0,0,5]}]);
  edit(0);
  assert.doesNotMatch($('mvRows').textContent,/断面联动/);
});
