// node --test tests/workbench_nav.test.cjs
// Pure window and control stubs. No project, host application, DOM package or network.
'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../skills/mining-cad/scripts/workbench_nav.js'),'utf8');
const window={};
vm.runInNewContext(source,{window,document:{},ResizeObserver:class {observe(){}}});
const nav=window.MineWorkbenchNav;
const data=overrides=>({active:'about',show:[],hidden:[],ready:[],...overrides});
const layout=overrides=>structuredClone(nav.layout(data(overrides)));
const roots=['about','report','m-geology','m-pit','mine','road','m-road','m-industrial','m-dump','m-drainage','m-reclamation','network'];
const subtools=['route','quantities','plans','history','facilities','ventsim','profile','cross','long',
  'vent-sheet','networks','q-road','q-m-road','q-m-pit','q-m-industrial','cad-sheet'];

test('empty projects start at overview and adding one module exposes only that new entry',()=>{
  assert.deepEqual(layout().main,['about']);
  assert.deepEqual(layout().actions,[]);
  assert.deepEqual([...nav.modules].sort(),[...roots].sort());
  for(const key of roots.slice(1)){
    const p=layout({show:[key,key]});
    assert.deepEqual(p.main,['about',key]);
    assert.deepEqual(p.actions,[]);
    assert.deepEqual(layout({show:[key,'report'],hidden:[key]}).main,key==='report'?['about']:['about','report']);
  }
});

test('multiple design modules stay distinct, even when all tools are configured',()=>{
  const show=[...roots,...subtools,'full','unknown','mine','road'];
  for(const active of [...roots,'full']){
    const p=layout({active,show,ready:roots,loaded:true,cad:true,vent:true});
    assert.deepEqual([...p.main].sort(),[...roots].sort());
    assert.equal(new Set(p.actions).size,p.actions.length);
    assert.equal(p.id,active);
    assert.ok(!p.actions.some(k=>roots.includes(k)));
    assert.equal(p.cad,true);
  }
});

test('each design owns exactly its own saved-model quantities, with no cross-module fallback',()=>{
  const qty={mine:'quantities',road:'q-road','m-road':'q-m-road','m-pit':'q-m-pit','m-industrial':'q-m-industrial'};
  const amounts=p=>p.actions.filter(k=>k==='quantities'||k.startsWith('q-'));
  for(const active of roots){
    const input={active,show:roots,ready:roots};
    const key=qty[active];
    assert.deepEqual(amounts(layout(input)),key?[key]:[],active);
    assert.deepEqual(amounts(layout({...input,ready:roots.filter(k=>k!==active),loaded:true})),[]);
    if(key)assert.deepEqual(amounts(layout({...input,hidden:[key]})),[]);
  }
  const q=layout({active:'quantities',show:['mine'],ready:['mine'],loaded:true});
  assert.equal(q.id,'mine');
  assert.deepEqual(q.actions,['quantities','profile']);
  assert.deepEqual(layout({active:'road',loaded:true}).actions,['cross','long']);
  assert.deepEqual(layout({active:'m-road',loaded:true}).actions,[]);
});

test('comparison and version history remain independently selectable and hideable',()=>{
  for(const key of ['plans','history']){
    const other=key==='plans'?'history':'plans';
    for(const active of ['about','full']){
      assert.deepEqual(layout({active,show:[key]}).actions,[key]);
      assert.deepEqual(layout({active,show:[key,'mine']}).actions,[]);
    }
    assert.deepEqual(layout({active:'mine',show:['mine',key,other],hidden:[other]}).actions,[key]);
    assert.deepEqual(layout({active:key,show:['mine',key]}).main,['about','mine']);
    assert.deepEqual(layout({active:key,show:['mine',key]}).actions,[key]);
  }
  assert.deepEqual(layout({active:'mine',show:['plans','history','route']}).actions,['route','plans','history']);
  assert.deepEqual(layout({active:'mine',loaded:true,hidden:['profile','route'],show:['route']}).actions,[]);
});

test('context tools cannot restore a hidden parent to the module bar',()=>{
  for(const [active,owner] of Object.entries({route:'mine',quantities:'mine',plans:'mine',history:'mine',
    facilities:'network',ventsim:'network'})){
    assert.equal(nav.parent(active),owner);
    const p=layout({active,show:[active,'road'],hidden:[owner]});
    assert.deepEqual(p.main,['about','road'],active);
    assert.ok(p.actions.includes(active),active);
    assert.equal(p.actions.filter(k=>k===active).length,1);
  }
});

test('ventilation requires its own context, with independent drawing and network-selection flags',()=>{
  const active='network',show=[active,'facilities','ventsim'];
  assert.deepEqual(layout({active,show:[active]}).actions,[]);
  assert.deepEqual(layout({active,show,vent:false,loaded:false}).actions,['facilities','ventsim']);
  assert.deepEqual(layout({active,show,vent:true,loaded:false}).actions,['facilities','vent-sheet','ventsim']);
  assert.deepEqual(layout({active,show,loaded:true,vent:false}).actions,['facilities','ventsim','networks']);
  assert.deepEqual(layout({active,show,loaded:true,vent:true,hidden:['facilities','ventsim']}).actions,['vent-sheet','networks']);
  assert.deepEqual(layout({active:'mine',show,vent:true,loaded:false}).actions,[]);
  assert.deepEqual(layout({active:'facilities',show,vent:true,loaded:true}).actions,
    ['facilities','vent-sheet','ventsim','networks']);
});

function controls(){
  const picker={},pressed={},calls=[],buttons=[];
  const host={clientWidth:0,querySelector:s=>s==='.wn-picker'?picker:null,
    querySelectorAll:()=>buttons.filter(b=>['pc-cross','pc-long'].includes(b.dataset.do))};
  const esc=s=>s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  const view=nav.create(host,{esc,icon:()=>'',invoke:key=>calls.push(key),more:()=>{},
    btn:(id,title,icon,cls,hint,attrs)=>{
      buttons.push({dataset:{do:id},setAttribute:(k,v)=>{if(k==='aria-pressed')pressed[id]=v;},
        classList:{toggle(){}},cls,title,attrs});
      return '<button data-do="'+id+'" '+attrs+'>'+title+'</button>';
    }});
  const catalog=new Map([['plans',['plans','方案对比']],['history',['history','历史版本']],
    ['mine',['mine','巷道编辑']],['road',['road','纬地道路建模']],['m-road',['m-road','已有道路图层']]]);
  function render(overrides){
    buttons.length=0;
    view.render({...data(overrides),catalog});
    return host.innerHTML;
  }
  return {render,buttons,calls,pressed,view,pick:key=>picker.onchange({currentTarget:{value:key}})};
}

test('module plus is separate from settings and project creation, picker dispatches one valid module',()=>{
  const ui=controls(),html=ui.render({show:['road','m-road','mine','plans','history'],cad:true});
  const ids=ui.buttons.map(b=>b.dataset.do);
  assert.deepEqual(ids.filter(k=>k.includes('add')),['pc-add-module']);
  assert.equal(ids.filter(k=>k==='pc-manage').length,1);
  assert.equal(ids.filter(k=>k==='pc-cad-sheet').length,1);
  assert.match(html,/aria-label="添加模块"/);
  assert.doesNotMatch(html,/新建项目|工程量|方案对比|历史版本/);
  for(const k of ['plans','history','full','q-road','network','unknown','m-road'])ui.pick(k);
  assert.deepEqual(ui.calls,['m-road']);
  assert.doesNotMatch(ui.render({}),/CAD 出图|选择风网|巷道断面|工程量/);
  ui.pick('road');
  assert.deepEqual(ui.calls,['m-road']);
});

test('hidden parent retains the chosen subtool label in the compact picker',()=>{
  const ui=controls();
  const html=ui.render({active:'plans',hidden:['mine'],show:['plans','history','road']});
  const picker=html.match(/<select\b[^>]*>([\s\S]*?)<\/select>/)?.[1];
  assert.ok(picker,'close the compact module selector before rendering any other controls');
  assert.match(picker,/<option\b[^>]*\bselected[^>]*>方案对比<\/option>/);
  assert.doesNotMatch(picker,/巷道编辑|历史版本/);
  assert.deepEqual(ui.calls,[]);
});

test('comparison and history render as separate controls and retain their own selection',()=>{
  const ui=controls();
  for(const active of ['plans','history']){
    ui.render({active,show:['mine','plans','history']});
    const picked=ui.buttons.filter(b=>b.attrs.includes('aria-pressed="true"'));
    assert.deepEqual(picked.map(b=>b.dataset.do),['pc-mine','pc-'+active]);
    assert.deepEqual(ui.buttons.filter(b=>b.cls.includes('wn-tool')).map(b=>b.dataset.do),['pc-plans','pc-history']);
  }
});

test('road section toggles affect only their context and model quantities appear exactly once',()=>{
  const ui=controls();
  const html=ui.render({active:'road',show:['road','m-road'],ready:['road','m-road'],loaded:true,long:false});
  assert.equal((html.match(/data-do="pc-q-road"/g)||[]).length,1);
  assert.doesNotMatch(html,/data-do="pc-q-m-road"/);
  assert.deepEqual(ui.pressed,{'pc-cross':'true','pc-long':'false'});
  ui.view.profile(true);
  assert.deepEqual(ui.pressed,{'pc-cross':'false','pc-long':'true'});
});
