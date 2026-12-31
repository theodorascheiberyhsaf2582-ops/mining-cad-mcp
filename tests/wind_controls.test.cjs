'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const window={};
for(const file of ['desk_view.js','wind_controls.js']){
  const filename=path.join(__dirname,'../skills/mining-cad/scripts',file);
  vm.runInNewContext(fs.readFileSync(filename,'utf8'),{window},{filename});
}
const facility=(kind,state)=>({kind,state,position:.25,resistance_ns2_m8:3,basis:'教学条件',point_m:[0,0,0]});
const segment=(airway_id,control)=>({
  airway_id,start_node:'A'+airway_id,end_node:'B'+airway_id,shape:'rectangle',control,independent_m3s:2
});
function network(){
  return {kind:'network',segments:[
    segment(1),segment(2,facility('door','closed')),segment(3,facility('regulator','throttled')),
    segment(4,{...facility('stopping','sealed'),blocked:true,resistance_ns2_m8:0}),
    segment(5,facility('curtain','lowered')),segment(6,facility('door','open')),
    {...segment(7),fixed_flow_m3s:0}
  ]};
}
// Simulate the host replacing its panel synchronously inside selectSegment.
function setup(extra={}){
  const panel=window.MineWindControls.create(),warnings=[],picks=[],focus=[];
  const host={set innerHTML(html){
    this.html=html;
    this.firstElementChild={querySelector:key=>({focus:()=>focus.push(key)})};
  }};
  const model=network(),view={draws:0,draw(){this.draws++;}};
  const opts={model,view,canEdit:true,row:model.segments[0],
    pick(id){picks.push(id);choose(id);},warn:e=>warnings.push(e.message),...extra};
  const render=()=>panel.mount(host,opts);
  function choose(id){opts.row=opts.model.segments.find(s=>s.airway_id===id);render();}
  function click(action,target,root=host.firstElementChild){
    const button={dataset:{wc:action,wcId:String(target)},lastChild:{},setAttribute(k,v){this[k]=v;}};
    root.onclick({target:{closest:()=>button}});return button;
  }
  render();return {panel,opts,host,warnings,picks,focus,click,choose,render};
}
test('symbols, per-state counts, no-control selection and original editor button',()=>{
  const {host,choose}=setup();
  assert.match(host.html,/全网设施 · 5 处/);
  assert.match(host.html,/当前风路未设置设施/);
  for(const key of ['door','regulator','stopping','curtain'])assert.ok(host.html.includes('wc-icon wc-'+key));
  assert.match(host.html,/关闭有漏风 1 · 开启 1/);
  assert.match(host.html,/data-do="facilities"[^>]*>设置通风设施/);
  choose(2);
  assert.match(host.html,/data-do="facilities"[^>]*>修改风门/);
  assert.match(host.html,/25%/);assert.match(host.html,/3 N·s²\/m⁸/);
  choose(4);assert.match(host.html,/完全密闭 · 零通流/);
  assert.doesNotMatch(host.html,/0 N·s²\/m⁸/);
});
test('the selected summary and filtered list use door annotations without inferring from state',()=>{
  const {opts,host,choose,click}=setup();
  choose(2);assert.match(host.html,/wc-current[^]*?门型待核<\/b><span>关闭有漏风/);
  assert.match(host.html,/V006<\/b>[^<]*门型待核 · 开启/);
  opts.model.segments[1].control.door_type='automatic';
  opts.model.segments[5].control.door_type='regulating';
  click('door');assert.match(host.html,/自动风门<\/b><span>关闭有漏风/);
  assert.match(host.html,/V006<\/b>　调节风门 · 开启/);
  assert.doesNotMatch(host.html,/V003<\/b>　调节风窗/);
  assert.match(host.html,/关闭有漏风 1 · 开启 1/);
  opts.model.segments[1].control.door_type='ordinary';choose(2);
  assert.match(host.html,/普通风门<\/b><span>关闭有漏风/);
  opts.model.segments[1].control.door_type='<img src=x>';choose(2);
  assert.doesNotMatch(host.html,/<img/);assert.match(host.html,/门型待核/);
});
test('design axis remains fixed when a saved value reverses the arrow or is exactly zero',()=>{
  const {host,opts,render}=setup();
  assert.match(host.html,/工作台独立试算/);assert.match(host.html,/aria-label="风向 A1 → B1"/);
  opts.row.saved_m3s=-4;render();
  assert.match(host.html,/VSM 存档读数/);assert.match(host.html,/aria-label="风向 B1 → A1"/);
  assert.match(host.html,/设计起终点　A1 → B1/);assert.match(host.html,/>←<\/span>/);
  opts.row.saved_m3s=0;render();
  assert.match(host.html,/零风量/);assert.doesNotMatch(host.html,/class="wc-direction"/);
  opts.row.saved_m3s=1e-8;render();
  assert.match(host.html,/接近零/);assert.doesNotMatch(host.html,/class="wc-direction"/);
  opts.row.saved_m3s=null;opts.row.independent_m3s=null;render();
  assert.match(host.html,/暂无风量结果/);assert.doesNotMatch(host.html,/class="wc-direction"/);
});
test('filtering never selects, and a series of actual jumps has one stable return destination',()=>{
  const {host,click,picks,focus}=setup();
  click('door');assert.deepEqual(picks,[]);
  assert.match(host.html,/风门 · 2 处/);
  assert.deepEqual([...host.html.matchAll(/data-wc-id="(\d+)"/g)].map(x=>x[1]),['2','6']);
  assert.match(focus.at(-1),/door/);
  click('locate',2);click('locate',6);
  assert.match(host.html,/回到 V001/);assert.match(host.html,/风门 · 2 处/);
  click('back');assert.deepEqual(picks,[2,6,1]);assert.doesNotMatch(host.html,/回到/);
  click('all');assert.match(host.html,/全部设施 · 5 处/);
});
test('label switch changes only the view and optional open receives the current row',()=>{
  let opened;
  const {opts,click,choose}=setup({open:row=>{opened=row;}});
  const previous=JSON.stringify(opts.model);
  assert.equal(click('labels')['aria-pressed'],'false');
  assert.equal(opts.view.facilityLabels,false);
  choose(3);assert.equal(click('labels')['aria-pressed'],'true');
  assert.equal(opts.view.draws,2);assert.equal(JSON.stringify(opts.model),previous);
  click('edit');assert.equal(opened,opts.model.segments[2]);
});
test('read-only, empty, external and fixed flow branches do not propose editing',()=>{
  const {opts,host,choose,render}=setup({canEdit:false,reason:'只读教学'});
  opts.model.segments.forEach(s=>delete s.control);render();
  assert.match(host.html,/本版风网未设置通风设施/);assert.match(host.html,/只读教学/);
  assert.doesNotMatch(host.html,/data-do="facilities"/);
  opts.canEdit=true;choose(7);
  assert.match(host.html,/定风量边界/);assert.doesNotMatch(host.html,/data-do="facilities"/);
  choose(1);opts.row.role='external';render();
  assert.match(host.html,/外部计算边界/);assert.doesNotMatch(host.html,/data-do="facilities"/);
  opts.row.role='physical';opts.model.segments[1].equivalent=true;render();
  assert.match(host.html,/矩形风网方案/);assert.doesNotMatch(host.html,/data-do="facilities"/);
});
test('failed navigation, detached panels and switching projects cannot carry a stale selection',()=>{
  const {opts,host,click,choose,picks,warnings,render}=setup();
  const pick=opts.pick;opts.pick=()=>{throw Error('隐藏');};render();click('locate',2);
  assert.deepEqual(warnings,['隐藏']);opts.pick=pick;choose(3);assert.doesNotMatch(host.html,/回到/);
  click('door');click('locate',2);const old=host.firstElementChild;
  opts.model=network();choose(6);
  assert.match(host.html,/全部设施 · 5 处/);assert.doesNotMatch(host.html,/回到/);
  click('back',undefined,old);assert.deepEqual(picks,[2]);
});
test('untrusted names, nodes and basis remain plain text',()=>{
  const {opts,host,choose,render}=setup();
  choose(2);opts.row.display_route='<img src=x>';opts.row.start_node='" onclick="x';
  opts.row.control.basis='<script>x()</script>';render();
  assert.match(host.html,/&lt;script&gt;/);
  assert.doesNotMatch(host.html,/<img|<script| onclick="/);
});
test('filter and clear update the active map without selecting, hiding layers or recolouring flows',()=>{
  const {opts,click,picks,choose,host}=setup(),v=opts.view;
  v.layers={flow:true,axis:true};v.facilityHits=[{}];
  const before=JSON.stringify(opts.model);
  for(const key of ['door','regulator','curtain','stopping']){
    click(key);assert.equal(v.facilityFilter.kind,key);assert.equal(v.facilityFilter.model,opts.model);
    assert.match(host.html,/data-filtered="true"/);assert.equal(v.facilityHits.length,0);
  }
  choose(5);assert.equal(v.facilityFilter.kind,'stopping');
  click('all');assert.equal(v.facilityFilter,null);assert.equal(v.draws,5);
  assert.deepEqual(v.layers,{flow:true,axis:true});assert.equal(JSON.stringify(opts.model),before);
  assert.deepEqual(picks,[]);
});
test('changing workspace mode, project or view releases the old map emphasis',()=>{
  const {host,opts,click,render,choose,panel}=setup();
  const app={dataset:{section:'mine',module:'network'}};
  host.closest=()=>app;render();click('regulator');
  app.dataset.module='mine';render();
  assert.equal(opts.view.facilityFilter,null);assert.match(host.html,/全部设施 · 5 处/);
  click('door');opts.model=network();choose(2);
  assert.equal(opts.view.facilityFilter,null);assert.doesNotMatch(host.html,/data-filtered="true"/);
  click('curtain');const old=opts.view;opts.view={draw(){}};render();
  assert.equal(old.facilityFilter,null);assert.ok(!opts.view.facilityFilter);
  click('door');panel.reset();assert.equal(opts.view.facilityFilter,null);
});
test('leaving the wind page clears map emphasis even before another inspector mounts',()=>{
  let update;
  window.MutationObserver=class{
    constructor(fn){update=fn;}
    observe(){}
    disconnect(){update=null;}
  };
  try{
    const {host,opts,click,render}=setup();
    const app={dataset:{section:'mine',module:'network'}};
    host.closest=()=>app;render();click('door');
    assert.equal(opts.view.facilityFilter.kind,'door');
    app.dataset.section='full';update();
    assert.equal(opts.view.facilityFilter,null);assert.equal(update,null);
  }finally{delete window.MutationObserver;}
});
