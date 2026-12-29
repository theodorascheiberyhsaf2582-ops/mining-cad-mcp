import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {types} from 'node:util';
import vm from 'node:vm';

const source=readFileSync(new URL('../skills/mining-cad/scripts/cad_move.js',import.meta.url),'utf8');
const window={};
vm.runInNewContext(source,{window});
const {translationGroup,translateRows}=window.MineMove;

function segment(id,from,to,a,b){
  return {airway_id:id,start_node:from,end_node:to,start_m:[a,0,0],end_m:[b,0,0],
    length_m:b-a,u_axis:[0,1,0],v_axis:[0,0,1],
    section_xy_mm:[[-500,0],[500,0],[500,900],[-500,900]]};
}

function network(){
  const ab=segment(11,'A','B',0,8),cd=segment(40,'C','D',12,20);
  ab.control={position:.75,point_m:[6,0,0],flow_m3s:-2};
  cd.control={position:.25,point_m:[14,0,0],flow_m3s:3};
  return {segments:[segment(7,'P','A',-4,0),ab,segment(23,'B','C',8,12),cd,
    segment(51,'D','F',20,24),segment(60,'X','Y',8,12)]};
}

// A shared node may be reported via either incident endpoint. Resolve each
// change back to its node so that duplicate reports cannot mask omissions.
function checkChanges(model,changes,expected){
  assert.ok(Array.isArray(changes));
  const remaining=new Map(Object.entries(expected));
  for(const {airway_id,field,value} of changes){
    const row=model.segments.find(s=>s.airway_id===airway_id);
    assert.ok(row);
    assert.ok(field==='start_m'||field==='end_m');
    const node=field==='start_m'?row.start_node:row.end_node;
    assert.ok(remaining.has(node),'unexpected or repeated node '+node);
    assert.deepEqual([...value],remaining.get(node));
    remaining.delete(node);
  }
  assert.equal(remaining.size,0);
}

test('a shared node moves once, updating both neighbours and control positions',()=>{
  const model=network(),before=structuredClone(model),selection=[23,11],offset=[2,-3,4];
  const group=translationGroup(model,selection);
  const {rows,ids,changes}=translateRows(model,group,offset);
  const A=[2,-3,4],B=[10,-3,4],C=[14,-3,4];
  assert.deepEqual([...ids].sort((a,b)=>a-b),[7,11,23,40]);
  checkChanges(model,changes,{A,B,C});
  assert.deepEqual(Array.from(rows,s=>[s.airway_id,[...s.start_m],[...s.end_m]]),[
    [7,[-4,0,0],A],[11,A,B],[23,B,C],[40,C,[20,0,0]],
    [51,[20,0,0],[24,0,0]],[60,[8,0,0],[12,0,0]]
  ]);
  assert.equal(rows[4],model.segments[4]); // No propagation past D.
  assert.equal(rows[5],model.segments[5]); // Same coordinates as B-C, distinct nodes.
  for(const i of [1,2]){
    const old=model.segments[i];
    assert.equal(rows[i].length_m,old.length_m);
    assert.deepEqual([...rows[i].u_axis],old.u_axis);
    assert.deepEqual([...rows[i].v_axis],old.v_axis);
  }
  for(const i of [0,3])assert.ok(Math.abs(rows[i].length_m-Math.sqrt(61))<1e-10);
  assert.deepEqual(structuredClone(rows[1].control),{position:.75,point_m:[8,-3,4],flow_m3s:-2});
  assert.deepEqual(structuredClone(rows[3].control),{position:.25,point_m:[15.5,-2.25,3],flow_m3s:3});
  assert.deepEqual(model,before);
  assert.deepEqual(selection,[23,11]);
  assert.deepEqual(offset,[2,-3,4]);
});

test('separate selections move both ends of the intervening unselected segment',()=>{
  const model=network(),group=translationGroup(model,[11,40]);
  const {rows,ids,changes}=translateRows(model,group,[-.25,0,1]);
  assert.deepEqual([...ids].sort((a,b)=>a-b),[7,11,23,40,51]);
  checkChanges(model,changes,{A:[-.25,0,1],B:[7.75,0,1],C:[11.75,0,1],D:[19.75,0,1]});
  assert.deepEqual([...rows[2].start_m],[7.75,0,1]);
  assert.deepEqual([...rows[2].end_m],[11.75,0,1]);
  assert.equal(rows[2].length_m,4);
});

test('successive previews use the original coordinates and zero offset restores every row',()=>{
  const model=network(),before=structuredClone(model),group=translationGroup(model,[11,23]);
  const first=translateRows(model,group,[1,2,3]);
  const second=translateRows(model,group,[0,-1,0]);
  const reset=translateRows(model,group,[0,0,0]);
  assert.deepEqual([...first.rows[1].end_m],[9,2,3]);
  assert.deepEqual([...second.rows[1].end_m],[8,-1,0]);
  assert.deepEqual([...reset.ids],[]);
  assert.deepEqual([...reset.changes],[]);
  assert.equal(reset.rows.length,model.segments.length);
  reset.rows.forEach((row,i)=>assert.equal(row,model.segments[i]));
  assert.deepEqual(model,before);
});

test('selection requires distinct existing positive integer IDs and excludes external rows',()=>{
  const model=network();
  model.segments[0].role='external';
  const before=structuredClone(model);
  for(const ids of [null,'11,23',[],[11],[11,11],[11,23,11],[11,,23],[11,'23'],
    [11,0],[11,-23],[11,23.5],[11,NaN],[11,999],[11,7]])
    assert.throws(()=>translationGroup(model,ids),types.isNativeError,String(ids));
  assert.deepEqual(model,before);
});

test('inconsistent coordinates at a shared node prevent a group from being built',()=>{
  for(const index of [2,3]){
    const model=network();
    model.segments[index].start_m[2]=1;
    const before=structuredClone(model);
    assert.throws(()=>translationGroup(model,[11,23]),types.isNativeError);
    assert.deepEqual(model,before);
  }
});

test('ambiguous airway IDs, missing node IDs and invalid endpoint coordinates are rejected',()=>{
  for(const patch of [{airway_id:11},{start_node:null},{end_node:''},
    {start_m:[8,0,NaN]},{end_m:[12,,0]}]){
    const model=network();
    Object.assign(model.segments[2],patch);
    if(patch.airway_id)model.segments.push(segment(23,'H','J',30,40));
    assert.throws(()=>translationGroup(model,[11,23]),types.isNativeError);
  }
});

test('the 250-node limit counts unique nodes, including the final endpoint',()=>{
  const segments=Array.from({length:250},(_,i)=>segment(i+1,'n'+i,'n'+(i+1),i,i+1));
  const model={segments},ids=segments.map(s=>s.airway_id);
  const group=translationGroup(model,ids.slice(0,-1));
  const result=translateRows(model,group,[0,1,0]);
  assert.equal(result.changes.length,250);
  assert.equal(result.ids.length,250); // The last row shares n249.
  assert.throws(()=>translationGroup(model,ids),types.isNativeError);
});

test('invalid offsets and collapsed or oversized neighbours leave the whole model reusable',()=>{
  const model=network(),before=structuredClone(model),group=translationGroup(model,[11,23]);
  for(const offset of [null,[],[1,2],[1,2,3,4],[1,,3],['1',0,0],[0,NaN,0],[0,0,Infinity],
    [-4,0,0],[8,0,0],[99999,0,0]])
    assert.throws(()=>translateRows(model,group,offset),types.isNativeError,String(offset));
  const {rows}=translateRows(model,group,[0,0,2]);
  assert.deepEqual([...rows[1].start_m],[0,0,2]);
  assert.deepEqual(model,before);
});
