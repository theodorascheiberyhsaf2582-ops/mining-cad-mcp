import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=file=>fs.readFileSync(new URL('../skills/mining-cad/scripts/'+file,import.meta.url),'utf8');
const window={};
vm.runInNewContext(source('project_cover.js'),{window});
const cover=window.MineCover;
const make=(layer,airwayIds,visible=true)=>({layer,airwayIds,visible,paths:[],solids:[],displayName:layer});
const layers=cover.layerNames([
  make('南井',[1,2,3]),make('北井',[10]),make('通道',[100],false),make('V1-图签',[])
],true);
const find=q=>layers.filter(row=>cover.layerSearch(q)('井下','巷道',row)).map(row=>row.layer);
for(const q of ['V1','v01','Ｖ００１','巷道 V1 南'])assert.deepEqual([...find(q)].filter(x=>x!=='V1-图签'),['南井']);
assert.deepEqual([...find('V10')],['北井']);
assert.deepEqual([...find('v0100')],['通道']);
assert.deepEqual([...find('V1-图签')],['V1-图签']);
assert.deepEqual([...find('井下 井')],layers.map(l=>l.layer));
assert.equal(cover.segmentHint([10],'V1'),null);
assert.equal(cover.segmentHint([1,2,3],'Ｖ０２'),2);
assert.equal(cover.segmentHint([1,2,3],'V1 V2'),null);
assert.equal(cover.segmentHint([10],'北井'),10);

// Exercise the original closures with small synthetic controls. No WebGL or host bridge.
const js=source('project_shelf.js');
function block(a,b){
  const first=js.indexOf(a),last=js.indexOf(b,first);
  assert.ok(first>=0&&last>first,a);return js.slice(first,last);
}
const element=()=>({
  hidden:false,value:'',title:'',classList:{add(){},remove(){},toggle(){}},
  setAttribute(k,v){this[k]=String(v);},getAttribute(k){return this[k];},removeAttribute(k){delete this[k];},insertAdjacentHTML(){},
  querySelector(){return null;},querySelectorAll(){return [];}
});
const ids={},$=id=>ids[id]??=element();
const list=$('bundleList'),search=$('bundleSearch'),choice=element(),info=$('bundleDetails');
Object.defineProperty(choice,'innerHTML',{set(html){
  this.value=[...html.matchAll(/<option value="([^"]*)"[^>]*selected/g)][0]?.[1]??'';
}});
info.querySelector=q=>q==='select'&&info.innerHTML.includes('南井')?choice:null;
const group={rows:layers,name:'井下',parts:[{rows:layers,name:'巷道'}]};
function branch(type){
  const fold=element(),counter=element(),toggle=element(),only=element(),body=element();
  fold.querySelector=()=>counter;
  return {...element(),lastElementChild:body,toggle,only,counter,querySelector(q){
    return ({['[data-'+type+'-fold]']:fold,['[data-'+type+'-toggle]']:toggle,['[data-'+type+'-only]']:only})[q];
  }};
}
const moduleRoot=branch('module'),part=branch('category');
moduleRoot.querySelectorAll=()=>[part];
const controls=layers.map(row=>{
  const node=element(),pick=element();
  node.querySelector=()=>pick;
  node.closest=q=>q==='.bm-group'?moduleRoot:part;
  pick.closest=()=>node;
  return {dataset:{layerId:row.layer},closest:()=>node,pick,node};
});
list.querySelectorAll=q=>q==='.bm-group'?[moduleRoot]:controls;
list.querySelector=q=>controls.find(c=>q==='[data-layer-pick="'+c.dataset.layerId+'"]')?.pick;
const generic={layers:{},fit(){},select(){this.chosen=null;},cad:{layers(pairs){
  for(const [id,on] of pairs)generic.layers[id]=on;
}}};
let visits=0;
const env={window,$,generic,grid:list,info,groups:[group],layers,byLayer:new Map(layers.map(l=>[l.layer,l])),
  labelFor:()=>'',icon:()=>'',esc:String,target:{label:'模拟方案'},busy:false,run:()=>visits++,
  option:(n,t,sel)=>'<option value="'+n+'" '+(sel?'selected':'')+'>'+t+'</option>'};
vm.runInNewContext(block(' function bindModules(',' function stageOf(')+'\n'+
  block('   let refreshStack=','   generic=new MineReportView(')+
  '\nbindModules(groups,layers,false,()=>refreshTarget?.());',env);
function searchFor(q){search.value=q;search.oninput();}
function pick(key){env.putInfo({key,world:{lo:[0,0,0],hi:[1,1,1]}});}
function toggle(root,on){root.toggle.checked=on;root.toggle.onchange();}
pick('南井');
assert.ok($('bundleJump').disabled);
searchFor('V01');assert.equal(choice.value,'1');assert.ok(!$('bundleMove').disabled);
searchFor('V2');assert.equal(choice.value,'2');assert.match($('bundleJump').title,/V002/);
choice.value='1';choice.onchange();$('bundleMove').onclick();assert.equal(visits,0);
searchFor('北井');assert.ok($('bundleJump').disabled);$('bundleJump').onclick();assert.equal(visits,0);
pick('北井');assert.match($('bundleJump').title,/V010/);
searchFor('南井');assert.ok($('bundleMove').disabled);$('bundleMove').onclick();assert.equal(visits,0);
searchFor('V1 V2');pick('南井');assert.ok($('bundleMove').disabled);assert.ok(!choice.disabled);
choice.value='2';choice.onchange();$('bundleMove').onclick();assert.equal(visits,1);
searchFor('');assert.equal(choice.value,'');assert.ok($('bundleMove').disabled);
searchFor('北井');assert.equal(part.counter.textContent,'1/1');
toggle(part,false);assert.equal(generic.layers['北井'],false);assert.equal(generic.layers['南井'],true);
assert.equal(part.counter.textContent,'0/1');assert.match($('bundleFilterNote').textContent,/匹配 1 层，已显示 0 层/);
searchFor('通道');toggle(moduleRoot,true);
assert.equal(generic.layers['通道'],true);assert.equal(generic.layers['北井'],false);
searchFor('不存在');assert.equal($('bundleNoMatch').hidden,false);assert.ok(part.toggle.disabled);
searchFor('');assert.equal(part.counter.textContent,'3/4');assert.ok($('bundleFilterNote').hidden);
toggle(part,false);assert.ok(layers.every(l=>!generic.layers[l.layer]));
toggle(moduleRoot,true);assert.ok(generic.layers['北井']);assert.equal(generic.layers['通道'],false);
console.log('PASS: exact V searches, plain labels, stale targets, filtered visibility, counts and clearing');
