import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const window={};
const file=new URL('../skills/mining-cad/scripts/desk_view.js',import.meta.url);
vm.runInNewContext(readFileSync(file,'utf8'),{window},{filename:'desk_view.js'});
const {View}=window.MineView;

// Pieces are local to the model origin. Station points are world coordinates.
function line(airway_id,y,stationX){
  const row={airway_id,width_m:4,role:'retained'};
  if(stationX!==undefined)row.control={point_m:[1000+stationX,2000+y,300]};
  return {row,a:[0,y,0],b:[100,y,0]};
}
function mine(...pieces){
  return Object.assign(Object.create(View.prototype),{
    kind:'mine',pieces,id:99,s:1,origin:[1000,2000,300],at:p=>p,
    layers:{axis:true,solid:true},cad:{locked:()=>false,hidden:()=>false}
  });
}
function hits(view,x,y,choose){
  const ids=view.targets(x,y,choose);
  assert.ok(Array.isArray(ids));
  return [...ids];
}

test('plain click favours a station up to 12 px away even over an exact axis hit',()=>{
  const v=mine(line(9,50),line(4,62,50));
  assert.deepEqual(hits(v,50,50),[4]);
  assert.deepEqual(hits(v,50,50,true),[9,4]);
  assert.deepEqual(hits(v,50,49.99),[9]);
  assert.deepEqual(hits(v,50,49.99,true),[9]);
  for(const choose of [false,true])assert.deepEqual(hits(v,150,50,choose),[]);
});

test('Alt ranks each ID by its closest hit, keeping station then piece order on ties',()=>{
  const v=mine(line(9,50),line(21,48),line(3,52),line(17,52,50),line(6,50,58));
  // V6 has a distant marker but its axis ties V9. V17 has the nearest marker.
  assert.deepEqual(hits(v,50,50),[17]);
  assert.deepEqual(hits(v,50,50,true),[9,6,17,21,3]);
  assert.deepEqual(hits(v,95,50,false),[9]);
  assert.deepEqual(hits(v,95,50,true),[9,6,21,3,17]);
});

test('a projected shaft remains a point and a wide branch stops at its endpoints',()=>{
  const shaft=line(2,50);
  shaft.a=[50,50,-80];shaft.b=[50,50,100];
  const wide=line(5,100);
  wide.row.width_m=10;
  const v=mine(shaft,wide);
  for(const choose of [false,true]){
    assert.deepEqual(hits(v,62,50,choose),[2]);
    assert.deepEqual(hits(v,62.01,50,choose),[]);
    assert.deepEqual(hits(v,120,100,choose),[]);
  }
  v.s=4;
  assert.deepEqual(hits(v,126,100),[5]);
  assert.deepEqual(hits(v,126.01,100,true),[]);
});

test('both modes apply movement, guard, locks and visibility to stations and axes',()=>{
  const boundary=line(4,51,50);
  boundary.row.role='external';
  const v=mine(line(1,50,50),line(2,50,50),line(3,52,50),boundary);
  v.cad.hidden=k=>k==='v1';
  v.cad.locked=k=>k==='v2';
  const check=ids=>{
    assert.deepEqual(hits(v,50,50),ids.slice(0,1));
    assert.deepEqual(hits(v,50,50,true),ids);
  };
  check([4,3]);
  v.cadMoving=true;check([]);
  v.cadMoving=false;v.cad.guard=()=>'busy';check([]);
  v.cad.guard=()=>false;v.layers.external=false;check([3]);
  v.layers.axis=false;check([3]);
  v.layers.solid=false;check([]);
  v.layers.external=true;check([4]);
  v.layers.axis=true;check([4,3]);
});

test('queries never pick, consume a measurement, redraw or change selection and history',()=>{
  const v=mine(line(7,55,50),line(8,50));
  const unexpected=()=>assert.fail('read-only query invoked an action');
  Object.assign(v,{onPick:unexpected,onCandidates:unexpected,onContext:unexpected,
    draw:unexpected,meter:{pick:unexpected,stop:unexpected},history:Object.freeze([99])});
  Object.assign(v.cad,{selected:unexpected,refresh:unexpected});
  const before=structuredClone(v.pieces);
  Object.freeze(v);
  assert.deepEqual(hits(v,50,50),[7]);
  assert.deepEqual(hits(v,50,50,true),[8,7]);
  assert.deepEqual(hits(v,300,300),[]);
  assert.deepEqual(v.pieces,before);
  assert.equal(v.id,99);
  assert.deepEqual(v.history,[99]);
});

test('pick dispatches the queried IDs once, including a single station plus its own axis',()=>{
  const v=mine(line(8,50),line(7,55,50)),events=[];
  v.onPick=(id,extend)=>events.push(['pick',id,extend]);
  v.onCandidates=ids=>events.push(['choose',...ids]);
  const menu=ids=>events.push(['menu',...ids]);
  const plain=hits(v,50,50),all=hits(v,50,50,true);
  v.pick(50,50,true);
  v.pick(50,50,false,true);
  v.pick(50,50,false,true,menu);
  assert.deepEqual(events,[['pick',...plain,true],['choose',...all],['menu',...all]]);
  events.length=0;
  const single=hits(v,50,63,true);
  assert.deepEqual(single,[7]);
  v.pick(50,63,false,true);
  v.pick(300,300);
  v.pick(300,300,false,true);
  v.pick(300,300,false,true,menu);
  assert.deepEqual(events,[['pick',...single,false]]);
});

test('trace is clipped to the actual visible projection before placing its caption',()=>{
  const {visibleSection}=window.MineView;
  const clip=(a,b)=>JSON.parse(JSON.stringify(visibleSection(a,b,300,150)));
  assert.deepEqual(clip([-500,50],[500,50]),[[0,50],[300,50]]);
  assert.deepEqual(clip([50,300],[50,-100]),[[50,150],[50,0]]);
  assert.deepEqual(clip([15,45],[15,45]),[[15,45],[15,45]]);
  assert.equal(clip([-5,50],[-15,130]),null);
  assert.equal(clip([305,125],[302,65]),null);
  assert.equal(clip([0,NaN],[130,30]),null);
  assert.equal(clip([-50,130],[10,180]),null);
  assert.deepEqual(clip([-20,20],[20,-20]),[[0,0],[0,0]]);
});
