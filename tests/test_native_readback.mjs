// Run with node --test tests/test_native_readback.mjs. All observations are synthetic.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readVent, readMineCell, mineNode } from '../skills/mining-cad/scripts/native_readback.mjs';

const values=[
  ['唯一编号','64'],['编号索引','63'],['名称','YX064 +970 回风巷 1'],['入口名称','H11'],
  ['出口名称','H12'],['宽度 (m)','5.40'],['高度 (m)','4.80'],['面积 (m²)','25.9'],
  ['风路断面形状','方形'],['巷道类型','自定义'],['阻塞','0.0'],['旋转','0'],['充填','0'],
  ['并联风路','1']
];
function vent(){
  return {window:{id:42,app:'C:\\Program Files\\中文\\VVentsim.exe',
    title:'Ventsim DESIGN 6 - West test.vsm (测试副本)'},
    accessibility:{focused_element:'grid',
    tree:['1 编辑 — 1 风路, 160.0 m ID: EditToolWindow',
      '2 ID: PropertyGridControl_Airway',
      ...values.map(([k,v],i)=>(i+8)+' data item (项) '+(i%2?'(settable, string) ':'')+k+' Value: '+v)].join('\n')}};
}
function grid(x){
  return {window:{id:73,app:'VisualMine.exe',title:'3DMine [West test.3dp]'},
    accessibility:{tree:['17 window (对话框) 编辑线对象 Secondary Actions: Raise',
      '     18 坐标 ID: 15045',
      '     19 text field (编辑) (settable, string) Value: '+x+' ID: 1',
      '20 title bar (标题栏) 编辑线对象'].join('\n')}};
}
test('applied V064 distinguishes index from unique identifier and preserves units',()=>{
  assert.deepEqual(readVent(vent()),{id:42,leaf:'West test.vsm',count:1,length:160,airway_id:64,
    index:63,name:'YX064 +970 回风巷 1',start:'H11',end:'H12',width:5.4,height:4.8,area:25.9,
    section:'方形',type:'自定义',blockage:0,rotation:0,fill:0,parallel:1,editing:false});
  const state=vent();state.accessibility.tree=state.accessibility.tree.replace('160.0 m','1,600.0 m');
  assert.equal(readVent(state).length,1600);
});
test('observation must identify exactly the intended application and document',()=>{
  for(const fn of [readVent,readMineCell]){
    const fresh=()=>fn===readVent?vent():grid('0.00000');
    for(const bad of [{id:-2},{id:1.1},{id:0},{app:'FakeVisualMine.exe'},{app:'notVVentsim.exe'},
      {title:'Other [unnamed]'},{title:'A [a.3dp] [b.3dp] - x.vsm - y.vsm'},{title:'-'}]){
      const s=fresh();Object.assign(s.window,bad);assert.throws(()=>fn(s));
    }
    const s=fresh();s.accessibility.tree+='\n'+s.accessibility.tree;assert.throws(()=>fn(s));
  }
});
test('Ventsim rejects ambiguous items, multi-select, invalid values and active editors',()=>{
  for(const [from,to] of [['1 风路','2 风路'],['唯一编号','其他'],['5.40','5,40'],['5.40','5.40 ft'],
    ['5.40','1e3'],['4.80','-'],['Value: 64','Value: 6.4'],['Value: 63','Value: -1'],
    ['5.40','5.40\n99 data item (项) 高度 Value: 4.00']]){
    const s=vent();s.accessibility.tree=s.accessibility.tree.replace(from,to);assert.throws(()=>readVent(s),from);
  }
  const s=vent();s.accessibility.focused_element='Editing control (settable, string)';
  assert.throws(()=>readVent(s));
});
const axis=(airway_id,values)=>({airway_id,cells:values.map(v=>readMineCell(grid(v.toFixed(5))))});
const lines=()=>[axis(87,[-235,213.10695,890,-235,350,890.125]),axis(93,[-235,350,890.125,-75,350,890])];
test('assemble the coordinates as observed, with no direction inference',()=>{
  const node=mineNode('H21',lines());
  assert.deepEqual(node,{id:73,leaf:'West test.3dp',node:'H21',axes:[
    {airway_id:87,start_m:[-235,213.10695,890],end_m:[-235,350,890.125]},
    {airway_id:93,start_m:[-235,350,890.125],end_m:[-75,350,890]}]});
});
test('3DMine rejects approximate cells, partial rows, duplicate lines or changed documents',()=>{
  for(const bad of ['890.12','890.125000','890,12500','1e-5','NaN','-0.1','5.00000 mm']){
    assert.throws(()=>readMineCell(grid(bad)),bad);
  }
  for(const mutate of [a=>a[0].cells.pop(),a=>delete a[0].cells[2],a=>a[1].cells[0].id++,
      a=>a[1].cells[5].leaf='Other.3dp',a=>a[1].airway_id=87,a=>a[0].cells[3].value=Infinity,
      a=>a[0].cells[3].value=.000001,a=>a[0].airway_id=1.1]){
    const l=lines();mutate(l);assert.throws(()=>mineNode('H21',l));
  }
  assert.throws(()=>mineNode(' H21',lines()));assert.throws(()=>mineNode('H21',[]));
});

import {readVentMove,readVentLeg,ventNode,checkVentMove} from '../skills/mining-cad/scripts/native_readback.mjs';

function move(p=970,q=p,delta=q-p){
  const s=vent();
  const f={X0:-235,Y0:350,Z0:p,X1:-235,Y1:350,Z1:q,dX:0,dY:0,dZ:delta};
  s.accessibility.tree=['1 编辑 — 0 风路 ID: EditToolWindow',
    '2 text (文本) 风路 199',
    '3 window (窗口) 输入移动目标位置或坐标偏移量 Secondary Actions: Raise ID: dlgCoodinates',
    '4 text (文本) 原始坐标 ID: LblFrom','5 text (文本) 新坐标 ID: lblTo',
    ...Object.entries(f).flatMap(([key,v],i)=>[
      (50+i)+' spinner (旋转图标) NumericUpDown ID: txt'+key,
      (80+i)+' text field (编辑) (settable, string) NumericUpDown Value: '+v.toFixed(1)+' ID: '+(2340+i)]),
    '92 title bar (标题栏) 输入移动目标位置或坐标偏移量'].join('\n');
  return s;
}
function leg(){
  let s=vent();
  s.accessibility.tree+='\n80 data item (项) 固定长度 Value: Unchecked\n'+
    '81 data item (项) 长度 ( m ) Value: 160.0\n82 data item (项) 坡度 ( % ) Value: 0.0';
  return s;
}

test('a repeated H dialog must have the same identity, cell and one active drawing',()=>{
  const s=grid('970.00000'),x=s.accessibility.tree;
  const child='55 window (窗口) West test.3dp Secondary Actions: Raise ID: 65282';
  s.accessibility.tree=[x,child,x].join('\n');
  assert.equal(readMineCell(s).value,970);
  for(const bad of [x.replace('970.','976.'),x.replace('17 window','18 window'),x+'\n'+child,x+'\n'+x]){
    s.accessibility.tree=[x,child,bad].join('\n');
    assert.throws(()=>readMineCell(s));
  }
});
test('a pending move, even with correct destination, is never accepted as a measured point',()=>{
  const a=readVentMove(move()),b=readVentMove(move(970,976)),c=readVentMove(move(976));
  const plan={app:'ventsim',from_m:[-235,350,970],target_m:[-235,350,976],delta_m:[0,0,6]};
  assert.equal(checkVentMove(a,b,plan).committed,false);
  assert.throws(()=>ventNode('H11',b,[readVentLeg(leg())]));
  assert.deepEqual(c.point_m,plan.target_m);
  for(const incoherent of [a,c,readVentMove(move(970,1030)),readVentMove(move(970,976,60)),
       {...b,count:198},{...b,id:31},{...b,leaf:'Another model.vsm'}]){
    assert.throws(()=>checkVentMove(a,incoherent,plan));
  }
  assert.throws(()=>checkVentMove(a,b,{...plan,app:'3dmine'}));
  assert.throws(()=>checkVentMove(a,b,{...plan,from_m:[-235,350,969]}));
});

test('a single node requires a clear selection and all zero-offset fields',()=>{
  for(const [k,v] of [['编辑 — 0','编辑 — 1'],['txtX0','txtX1'],['txtdY','other'],['970.0','970.00'],
    ['350.0','350'],['-235.0','−235.0'],['风路 199','风路 0'],['风路 199','风路 199\n8 text (文本) 风路 46']]){
    const s=move();s.accessibility.tree=s.accessibility.tree.replace(k,v);
    assert.throws(()=>readVentMove(s),k);
  }
});
test('a live branch requires automatic length, unique numbers and matching endpoints',()=>{
  const m=readVentMove(move()),v=readVentLeg(leg());
  assert.equal(ventNode('H11',m,[v]).branches[0].length,160);
  for(const a of [[],[v,v],[{...v,start:'Other'}],[{...v,id:123}],[{...v,fixed:true}],
    [{...v,airway_id:87},v],[{...v,leaf:'Other.vsm'}]]){
    assert.throws(()=>ventNode('H11',m,a));
  }
  for(const [k,x] of [['Unchecked','Checked'],['长度 ( m ) Value: 160.0','长度 ( m ) Value: 160.1'],
      ['坡度 ( % )','坡度 ( ° )']]){
    const s=leg();s.accessibility.tree=s.accessibility.tree.replace(k,x);
    assert.throws(()=>readVentLeg(s));
  }
});
