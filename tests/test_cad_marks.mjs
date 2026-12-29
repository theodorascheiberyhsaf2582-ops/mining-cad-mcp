import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
const window={};
vm.runInNewContext(readFileSync(new URL('../skills/mining-cad/scripts/desk_marks.js',import.meta.url),'utf8'),{window});
const {keyIndex,camera,restore,storage,describe}=window.MineMarks;

test('three keys are scoped to the model, not composing text, sliders or shortcuts',()=>{
  const key={key:'1',code:'Digit1',composedPath:()=>[{}]};
  assert.equal(keyIndex(key),0);
  assert.equal(keyIndex({...key,key:'@',code:'Digit2',shiftKey:true}),1);
  assert.equal(keyIndex({...key,key:'3',code:'Numpad3'}),2);
  assert.equal(keyIndex({...key,key:'4',code:'Digit4'}),-1);
  for(const opt of ['isComposing','defaultPrevented','repeat','ctrlKey','altKey','metaKey'])
    assert.equal(keyIndex({...key,[opt]:true}),-1);
  for(const elem of ['input','select','textarea','[role="slider"]','[data-cad]','dialog[open]']){
    assert.equal(keyIndex({...key,composedPath:()=>[{},{matches:s=>s.split(',').includes(elem)}]}),-1);
  }
  assert.equal(keyIndex({...key,composedPath:()=>[{isContentEditable:true}]}),-1);
  assert.equal(keyIndex({...key,keyCode:229}),-1);
});

function scene(){
  return {yaw:-2,pitch:.98,roll:-27.5,s:6.4,mode:'free',centre:[1.2,-4.9,38],fitted:false,w:1060,h:660,
    draw(){this.drawn=true;},fit(){this.frame=true;},axes(){this.reoriented=true;}};
}
test('camera snapshots hold independent values and adapt to canvas size without moving geometry',()=>{
  const a=scene(),pos=camera(a);a.centre[0]=99;
  assert.equal(pos.centre[0],1.2);
  const b={...scene(),w:900,h:330,mode:'side',yaw:1};
  assert.ok(restore(b,pos));assert.equal(b.mode,'free');assert.equal(b.yaw,-2);
  assert.equal(b.s,3.2);assert.equal(b.drawn,true);assert.equal(b.reoriented,true);
  b.centre[0]=-4;assert.equal(pos.centre[0],1.2);
  assert.ok(restore(b,{...pos,fitted:true,mode:'section'}));assert.ok(b.frame);
});
test('malformed and nonfinite viewpoints are rejected before changing the current view',()=>{
  for(const bad of [{mode:'bogus'},{centre:[0,0]},{centre:[4,NaN,5]},{s:0},{w:0},{h:1/0},{roll:NaN}]){
    const view=scene(),snapshot=JSON.stringify(view),invalid={...camera(view),...bad};
    assert.equal(restore(view,invalid),false);
    assert.equal(JSON.stringify(view),snapshot);
  }
});
function bundle(rev='v2'){
  return {model:{sessionRevision:rev,version:'two',lines:24,points:11,meshes:5,
    layers:[{originalLayer:'V008',airwayIds:[8],solids:[],paths:[1]}]},origin:[44,22,0],bounds:{lo:[-6,0,2],hi:[8,5,7]}};
}
test('viewpoints stay separate by workspace, project, stage, geometry and exact model revision',()=>{
  const bank=new Map(),scope=['A','矿山甲','S3',null],a=storage(bank,scope,bundle());
  a[1]={cut:{axis:2,world:150}};
  assert.equal(storage(bank,scope,bundle()),a);
  for(const s of [['B','矿山甲','S3',null],['A','矿山乙','S3',null],['A','矿山甲','S4',null],['A','矿山甲','S3','ore']])
    assert.equal(storage(bank,s,bundle())[1],null);
  assert.equal(storage(bank,scope,bundle('v3'))[1],null);
  const b=bundle();b.bounds.hi[2]=8;assert.equal(storage(bank,scope,b)[1],null);
  const c=bundle();c.model.layers[0].airwayIds[0]=7;assert.equal(storage(bank,scope,c)[1],null);
  assert.equal(storage(bank,scope,bundle()),a);
  for(let i=0;i<20;i++)storage(bank,[i],bundle());
  assert.equal(bank.size,16);
});
test('slot captions reflect signed side, metre precision, selected name and X-ray state',()=>{
  const mark={camera:{mode:'section'},xray:true,cut:{world:36542955.001,axis:0,high:false},pick:{name:'V099'}};
  assert.equal(describe(mark)[0],'E 36542955.001 m · 西侧');assert.match(describe(mark)[1],/V099.*正看切面.*穿透地质/);
  mark.cut.axis=2;mark.cut.high=true;
  assert.match(describe(mark)[0],/上侧/);
});
