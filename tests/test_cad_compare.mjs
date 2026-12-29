import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const window={};
for(const file of ['compare.js','desk_view.js','cad_move.js']){
  vm.runInNewContext(readFileSync(new URL('../skills/mining-cad/scripts/'+file,import.meta.url),'utf8'),{window},{filename:file});
}
const {compareScene,inspectPoints,projectionInfo,clipAxis,nearby,controlNote,rows}=window.MineCompare;
const copy=x=>JSON.parse(JSON.stringify(x));
const base=[36542935,2896000,100];
const pt=(x,y=0,z=0)=>base.map((v,i)=>v+[x,y,z][i]);
function change(airway_id,before_axis,after_axis){
  return {airway_id,before_axis,after_axis,groups:['geometry'],fields:{},route:'R',segment:1,nodes:['A','B']};
}
const report=changes=>({changes,axes:changes.map(row=>[row.airway_id,...row.before_axis])});

test('filtering linked changes still uses one connected B topology as the context',()=>{
  const p=pt(0),joint=pt(100),next=pt(100,10,-4);
  const direct=change(1,[p,joint],[p,next]);
  const linked=change(2,[joint,pt(140)],[next,pt(140)]);
  const third=change(3,[joint,pt(100,80)],[next,pt(100,80)]);
  const r=report([direct,linked,third]);
  r.axes.push([8,pt(-10),p]);
  const before=copy(r);
  for(const plane of ['iso','xy','xz','yz']){
    const s=compareScene(r,plane,direct,false,null,720,248);
    assert.deepEqual(copy(s.axes[0][2]),next);
    assert.deepEqual(copy(s.axes[1][1]),next);
    assert.deepEqual(copy(s.axes[2][1]),next);
    assert.deepEqual(copy(s.axes[3]),before.axes[3]);
  }
  assert.deepEqual(r,before);
});

test('a real one centimetre offset has an independent, true-scale close-up',()=>{
  const x=change(2,[pt(0),pt(100)],[pt(0,-.01),pt(100,-.01)]);
  const r=report([x]);
  const far=compareScene(r,'xy',x,true,null,720,248);
  const near=compareScene(r,'xy',x,true,'end',720,248);
  const info=projectionInfo(far.points[0],'xy',far.scale);
  assert.equal(info.hidden,false);assert.equal(info.small,true);
  assert.ok(info.pixels>.064&&info.pixels<.065);
  const [a,b]=[near.pin.a,near.pin.b].map(near.xy);
  assert.ok(Math.abs(near.pin.distance-.01)<1e-8);
  assert.ok(b[1]-a[1]>140);
  assert.ok(Math.abs(b[1]-a[1]-near.pin.distance*near.scale)<1e-8);
  assert.equal(a[0],b[0]);
});

test('a vertical shift in plan remains coincident, with an alternative plane',()=>{
  const x=change(3,[pt(0),pt(20)],[pt(0),pt(20,0,-1)]);
  const r=report([x]),s=compareScene(r,'xy',x,false,'end',320,150);
  assert.equal(s.points.length,1);
  assert.deepEqual(s.xy(s.pin.a),s.xy(s.pin.b));
  const info=projectionInfo(s.pin,'xy',s.scale);
  assert.equal(info.hidden,true);assert.equal(info.gap,0);
  assert.ok(['xz','yz'].includes(info.best));
  const alt=compareScene(r,info.best,x,true,'end',320,150);
  assert.ok(alt.xy(alt.pin.a)[1]<alt.xy(alt.pin.b)[1]);
});

test('millimetre local inspection clips remote axes and handles point projections',()=>{
  assert.deepEqual(copy(clipAxis([[-1e9,30],[1e9,30]],300,260,0)).map(p=>p.map(Math.round)),[[0,30],[300,30]]);
  assert.equal(clipAxis([[5,-8],[7,-10]],300,260,0),null);
  assert.deepEqual(copy(clipAxis([[10,30],[10,30]],300,260,0)),[[10,30],[10,30]]);
  const p={id:3,xy:[[10,20],[70,20]]},hidden={id:5,xy:[[40,21],[40,21]]};
  assert.deepEqual([...nearby([hidden,p,p],40,20)],[3,5]);
  assert.deepEqual([...nearby([hidden,p,p],90,34)],[]);
});

test('facility-only movement shows location, delta and the correct removal text',()=>{
  const a=change(2,[pt(1),pt(11)],[pt(1),pt(11)]);
  a.groups=['controls'];
  a.fields.control_position={before:.6,after:.2,delta:-.4};
  a.fields.control_point_m={before:pt(7),after:pt(3),delta:[-4,0,0]};
  const point=inspectPoints(a)[0];
  assert.equal(point.key,'facility');assert.equal(point.distance,4);
  assert.match(controlNote(a),/60% → 20%/);
  const labels={control_position:['位置','比例'],control_point_m:['坐标','m'],control_kind:['设施类型','']};
  assert.match(rows(a,{labels}),/东 \/ 北 \/ 高/);
  a.fields={control_kind:{before:'风门<test>',after:null,delta:null}};
  assert.match(rows(a,{labels}),/拆除设施/);
  assert.doesNotMatch(controlNote(a),/<test>/);
  a.fields={control_kind:{before:null,after:'密闭',delta:null}};
  assert.match(rows(a,{labels}),/新增设施/);
  assert.doesNotMatch(rows(a,{labels}),/新增读数/);
  a.fields={control_resistance_ns2_m8:{before:2.5,after:null,delta:null}};
  assert.match(rows(a,{labels:{control_resistance_ns2_m8:['附加风阻','']}}),/完全密闭/);
});

test('rendered section rings join exactly on a mitred change of direction in ENZ',()=>{
  const xy=[[-2000,0],[2000,0],[2000,3000],[-2000,3000]];
  const make=(i,p,q)=>({route:'L',airway_id:i,segment:i,start_node:String(i),end_node:String(i+1),start_m:p,end_m:q,section_xy_mm:xy});
  const model={kind:'report',section_up:{1:[0,0,1],2:[0,0,1]}};
  const [a,b]=window.MineMove.sectionFrames(model,[make(1,pt(0),pt(35)),make(2,pt(35),pt(35,20,5))]);
  const end=window.MineView.sectionRing(a,a.end_m,base,a.cut_end);
  const start=window.MineView.sectionRing(b,b.start_m,base,b.cut_start);
  assert.ok(end.some(p=>Math.abs(p[0]-35)>1));
  end.forEach((p,i)=>assert.ok(Math.hypot(...p.map((x,k)=>x-start[i][k]))<1e-10));
});

test('an unchanged neighbouring axis can have a tilted end cut',()=>{
  const axis=change(3,[pt(0),pt(10)],[pt(0),pt(10)]);
  axis.groups=['joints'];axis.moved_m=0;
  axis.fields.end_cut_normal={before:[1,0,0],after:[0,1,0],delta:[-1,1,0]};
  const {jointNote,movementGroups}=window.MineCompare;
  assert.match(jointNote(axis),/端点未移动，断面联动/);
  assert.match(jointNote(axis),/终点接头转动 90°/);
  assert.equal(movementGroups([axis],[1]).get(3),'section');
  assert.equal(movementGroups([axis],[3]).get(3),'direct');
  assert.equal(inspectPoints(axis).length,0);
});

test('displacement arrows follow the projected A to B vector without exaggerating small gaps',()=>{
  const {motionArrow,scaleLabel}=window.MineCompare;
  assert.equal(motionArrow(null,[1,2]),'');
  assert.equal(motionArrow([0,0],[.1,1]),'');
  assert.equal(motionArrow([0,0],[0,0]),'');
  assert.match(motionArrow([200,50],[100,50]),/M190 50 L109 50/);
  assert.match(motionArrow([120,70],[120,130]),/M120 80 L120 121/);
  assert.equal(scaleLabel(13000).label,'5 mm');
  assert.equal(scaleLabel(13).label,'5 m');
  assert.equal(scaleLabel(.01).label,'5 km');
});

test('comparison labels share editor V numbers while click targets retain numeric keys',()=>{
  for(const id of [3,27,104,1006]){
    const row=change(id,[pt(0),pt(10)],[pt(0),pt(12)]),code='V'+String(id).padStart(3,'0');
    row.route='V'+id;
    const text=rows(row,{});
    assert.ok(text.includes('data-which="'+id+'" title="在轴线图定位">'+code+'</button>'));
    assert.ok(text.includes('data-row="'+id+'"'));
  }
});

test('selected airway shows changed inputs, not a resistance or simulation value',()=>{
  const note=fields=>window.MineCompare.parameterNote({fields}).replaceAll('\u00a0',' ');
  const k={before:.012,after:.009};
  assert.equal(note({k_kg_m3:k,resistance:k,saved_m3s:k}),' · 摩擦系数 0.012 → 0.009 kg/m³');
  assert.equal(note({width_m:{before:4,after:4.5},height_m:{before:3,after:2.9}}),
    ' · 通风宽度 4 → 4.5 m · 通风高度 3 → 2.9 m');
  assert.equal(note({fixed_flow_m3s:{before:null,after:0}}),' · 固定风量 未设 → 0 m³/s');
  assert.equal(note({vent_area_m2:{before:12,after:18}}),' · 通风断面积 12 → 18 m²');
  assert.match(note({k_kg_m3:k,width_m:k,height_m:k,vent_area_m2:k}),/另 2 项见明细$/);
  assert.equal(note({independent_m3s:k,resistance:k,k_kg_m3:{before:.01,after:.01}}),'');
  assert.equal(note({width_m:{before:'untrusted',after:3},k_kg_m3:{before:null,after:0}}),'');
  assert.equal(note({k_kg_m3:{before:.01000012,after:.01000013}}),' · 摩擦系数 0.01000012 → 0.01000013 kg/m³');
  assert.equal(window.MineCompare.parameterNote(null),'');
});

test('no comparable independent flow is distinct from a computed zero or nonzero difference',()=>{
  const row={before:10,after:11,delta:1};
  const render=value=>window.MineCompare.metrics({summary:{airways:3,changed:0,geometry:0,parameters:0,
    length_m:row,prism_m3:row,max_independent_delta_m3s:value,independent:0}});
  for(const a of [null,undefined,NaN,Infinity]){
    assert.match(render(a),/暂无对比.*需两版同段的试算风量/);
    assert.doesNotMatch(render(a),/m³\/s/);
  }
  assert.match(render(0),/最大试算风量差<\/span><b>0<i>m³\/s/);
  assert.match(render(.05),/最大试算风量差<\/span><b>0.05<i>m³\/s/);
  assert.doesNotMatch(render(0),/暂无对比/);
});
