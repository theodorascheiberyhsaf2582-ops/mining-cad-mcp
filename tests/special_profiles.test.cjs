'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const scripts='../skills/mining-cad/scripts/';
function load(...names){
  const window={};
  for(const name of names){
    const filename=path.resolve(__dirname,scripts+name+'.js');
    vm.runInNewContext(fs.readFileSync(filename,'utf8'),{window,AbortController},{filename});
  }
  return window;
}
function controls(){
  const nodes=new Map(),doc={createElement:()=>new Element()};
  class Element{
    raw='';dataset={};events={};children=[];validity={};ownerDocument=doc;
    set value(v){this.raw=String(v);}
    get value(){return this.raw;}
    classList={add(){},remove(){},toggle(){}};
    get valueAsNumber(){return this.value===''?NaN:Number(this.value);}
    setAttribute(k,v){this[k]=v;}
    hasAttribute(k){return k==='data-number-entry';}
    addEventListener(name,fn){this.events[name]=fn;}
    focus(){this.focused=true;}
    select(){this.selected=true;}
    append(...items){this.children.push(...items);}
    querySelector(){return new Element();}
    querySelectorAll(){return [];}
  }
  return id=>{if(!nodes.has(id))nodes.set(id,Object.assign(new Element(),{id}));return nodes.get(id);};
}
function route({missing,external}={}){
  const window=load('route_graph','desk_route',...missing?[]:['mine_profile']);
  window.MineRouteCanvas=()=>({dispose(){}});
  const $=controls(),session={session:'test',revision:'1',state:'clean'};
  const segments=[4,6].map((w,i)=>({
    airway_id:i+1,start_node:'ABC'[i],end_node:'ABC'[i+1],
    start_m:[10*i,0,0],end_m:[10*(i+1),0,0],
    width_m:w,height_m:3,shape:'rectangle',role:external&&i?'external':'physical',
    section_xy_mm:[[-500*w,0],[500*w,0],[500*w,3000],[-500*w,3000]]
  }));
  const saved={...session,active:'A',route:['A','B','C'],tab:1,method:'section',back:[],next:[],
    edits:[{airway_id:1,field:'width_m',value:5}]};
  const editor=window.MineRoute({$,esc:String,btn:()=>'',modal(){},model:{kind:'network',segments},session,selected:1,saved});
  return {$,editor,segments};
}
test('route keeps draft dimensions per leg and switching reference never changes the application scope',()=>{
  const {$,editor,segments}=route();
  assert.match($('arSide').innerHTML,/arProfileLeg/);
  assert.match($('arProfile').innerHTML,/15\.000 m²/);
  const height=$('arHeight'),root=$('arWrap').events;
  height.value='4';$('arSide').events.input({target:height});
  assert.match($('arProfile').innerHTML,/20\.000 m²/);
  $('arProfileLeg').value='2';root.change({target:$('arProfileLeg')});
  assert.equal(height.value,'4');
  assert.match($('arProfile').innerHTML,/24\.000 m²/);
  assert.throws(()=>editor.preview(),/应用输入/);
  root.click({target:{closest:()=>({dataset:{profileField:'height_m'}})}});
  assert.ok(height.focused&&height.selected);
  height.validity.badInput=true;$('arSide').events.input({target:height});
  assert.match($('arProfile').innerHTML,/请核对宽高输入/);
  assert.match($('arProfile').innerHTML,/18\.000 m²/);
  assert.deepEqual(segments.map(s=>s.width_m),[4,6]);
  editor.dispose();
});
test('route excludes boundaries and still works without the optional profile renderer',()=>{
  for(const options of [{external:true},{missing:true}]){
    const {$,editor}=route(options);
    assert.doesNotMatch($('arSide').innerHTML,/arProfileLeg/);
    if(options.external)assert.doesNotMatch($('arSide').innerHTML,/arWidth/);
    else assert.match($('arSide').innerHTML,/arWidth/);
    editor.dispose();
  }
});
test('live held draft restores area, grade, outline and dimension controls together',()=>{
  const {MineLiveProfile}=load('desk_live_profile'),$=controls(),section=$('rtCross');
  let group;
  section.querySelector=()=>group;
  $('rtCrossTitle').after=node=>{assert.ok(!group);group=node;};
  const now=[5,4,.01,0,0,0,10,0,1],base=[4,3,.01,0,0,0,10,0,0];
  const draw=o=>MineLiveProfile.paint($,base,now,'floor_centre',{editing:true,...o});
  draw({previewing:true});
  assert.match($('rtCrossTitle').textContent,/三维预览 · 20 m²/);
  assert.match($('rtCrossSlope').textContent,/\+10%/);
  assert.equal($('rtBaseRect').visibility,'visible');
  draw({held:true});
  assert.match($('rtCrossTitle').textContent,/草稿原值 · 12 m²/);
  assert.match($('rtCrossSlope').textContent,/ 0%/);
  assert.equal($('rtBaseRect').visibility,'hidden');
  assert.equal(group.children[0].textContent,'宽 4 m');
  group.children[0].events.click();assert.ok($('rtW').focused&&$('rtW').selected);
  for(const bad of [{stale:true},{row:{role:'external'}},{row:{equivalent:true}},{row:{shape:'arch'}}]){
    draw(bad);assert.equal(section.dataset.chart,'false');assert.equal(group.hidden,true);
  }
  draw({});assert.equal(group.hidden,false);assert.equal(group.children.length,2);
});
async function attachment(missing=false,old=false){
  const {MineSections}=load('desk_sections',...missing?[]:['mine_profile']),$=controls();
  const base={existing_drifts:old,reference_width_m:4,reference_height_m:3,
    routes:[{id:'A',start_m:[0,0,0],second_m:[10,0,0],length_m:10,width_m:4,height_m:3}]};
  const blank=()=>'',slot=$('sec-profile'),buttons=[];
  slot.querySelectorAll=()=>[0,1].map(i=>({childNodes:[],replaceWith(b){buttons[i]=b;}}));
  let html;
  const {handle}=MineSections({$,esc:String,option:blank,field:blank,button:blank,action:blank,info:blank,line:blank,
    show:(_,value)=>{html=value;},invoke:async()=>base,run:(_,fn)=>fn()});
  await handle({dataset:{}},'sec-load');
  return {$,handle,slot,buttons,html};
}
test('attachment preview uses the entered floor-relative anchor and only explicit valid rectangles',async()=>{
  const {$,handle,slot,buttons}=await attachment();
  handle(null,'sec-ref');
  assert.match(slot.textContent,/选择轴线位置/);
  const anchor=$('sec-anchor');anchor.value='floor';anchor.onchange();
  assert.match(slot.innerHTML,/class="mp-origin" cx="111" cy="106"/);
  assert.match(slot.innerHTML,/12\.000 m²/);
  anchor.value='own';$('sec-u').value='1';$('sec-v').value='1.5';anchor.onchange();
  // The route anchor is one metre to the right of centre at 92 / 3 px per metre.
  assert.match(slot.innerHTML,/class="mp-origin" cx="141\.6667" cy="60"/);
  buttons[1].events.click();assert.ok($('sec-height').focused&&$('sec-height').selected);
  $('sec-u').value='3';$('sec-u').oninput();assert.match(slot.textContent,/边上/);
  $('sec-height').value='';$('sec-height').oninput();assert.match(slot.textContent,/有效/);
  $('sec-shape').value='three_center';$('sec-shape').onchange();assert.equal(slot.textContent,'');
});
test('sealed attachment and renderer-free editor do not advertise a preview',async()=>{
  for(const [missing,old] of [[true,false],[false,true]]){
    const {html,$}=await attachment(missing,old);
    assert.doesNotMatch(html,/sec-profile/);
    assert.equal($('sec-width').oninput,undefined);
  }
});
