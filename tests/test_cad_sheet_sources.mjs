import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const body=fs.readFileSync(new URL('../skills/mining-cad/scripts/cad_sheet.js',import.meta.url),'utf8');
function setup(state={}){
  const pin='a'.repeat(64),workspace='a1';
  const g={name:'教学校核',view:'yunxiu',quick:{session:'初始',airway:8},sessions:['另案','初始'],roads:['路线']};
  const home={cad_sheets:true,cad_profiles:state.profiles!==false,workspace_id:workspace,sessions:['无关','初始','另案'].map(session=>({session,no:4,revision:pin})),
    roads:[{name:'路线',sha256:pin},{name:'另一条',sha256:pin}]};
  const ids={};
  const env={home,hub:{mode:()=>state.mode||'about'},snapshot:false,cadSheets:null,window:{MineReportHome:{records:g=>g.records||[]}},
    btn:()=>'', $:key=>ids[key], ...state};
  const instrumented=body.replace('return {available:g=>','return {sources,available:g=>');
  assert.notEqual(instrumented,body);
  vm.runInNewContext(instrumented,env);
  const result=(group=g,view={})=>JSON.parse(JSON.stringify(env.cadSheets.sources(group,view)));
  return {g,home,env,result,pin,ids,workspace};
}
test('explicit membership and revision tokens are required on both hosts',()=>{
  const {env,g,result,home}=setup();
  assert.deepEqual(result().map(t=>t.source.name),['初始','另案','路线']);
  assert.equal(result()[0].source.airway,8);
  assert.equal(env.cadSheets.available(null),false);
  home.roads[0].sha256='';
  assert.ok(!result().some(x=>x.source.type==='road'));
  assert.ok(!env.cadSheets.available({...g,roads:[],sessions:[]}));
  home.cad_sheets=false;
  assert.equal(result().length,0);
  assert.equal(setup({snapshot:true}).env.cadSheets,null);
});
test('overview preview beats the default, and highlighted airway beats its overview',()=>{
  const {result,ids,pin,workspace}=setup();
  ids.hpOpen={dataset:{id:'另案',revision:pin,workspace,airway:''}};
  assert.equal(result()[0].source.name,'另案');
  assert.equal(result()[0].page,1);
  ids.hpOpen.dataset.airway='12';
  assert.equal(result()[0].page,0);
  assert.equal(result()[0].source.airway,12);
  ids.hpOpen.dataset.revision='b'.repeat(64);
  assert.equal(result()[0].source.pin,'b'.repeat(64));
  ids.hpOpen.dataset.workspace='wrong';
  assert.equal(result()[0].source.name,'初始');
});
test('clearing the quick airway opens the overview, and stale maps require refresh',()=>{
  const {result,ids,pin,workspace,env,g}=setup();
  ids.hpOpen={dataset:{id:'初始',revision:pin,workspace,airway:''}};
  assert.equal(result()[0].source.airway,null);
  assert.equal(result()[0].page,1);
  ids.hpPreview={dataset:{routeName:'路线',routePin:'d'.repeat(64),stationIndex:'26'}};
  const single={...g,sessions:[]};
  assert.deepEqual(result(single),[]);
  assert.equal(env.cadSheets.available(single),true);
  assert.throws(()=>env.cadSheets.open(single),/刷新项目/);
  ids.hpPreview.dataset.routePin=pin;
  assert.equal(result(single)[0].source.index,26);
});
test('editor preserves the open version, even when a new catalog arrives',()=>{
  const prior='c'.repeat(64);
  const {result}=setup({mode:'mine',selected:87,session:{session:'另案',revision:prior,no:3}});
  assert.deepEqual(result()[0].source,{type:'mine',name:'另案',pin:prior,airway:87});
  assert.match(result()[0].label,/第 3 版.*V087/);
});
test('map, station and longitudinal view choose their own route, index and page',()=>{
  const {ids,pin,result}=setup();
  ids.hpPreview={dataset:{routeName:'路线',routePin:pin,stationIndex:'26'}};
  assert.deepEqual(result()[0].source,{type:'road',name:'路线',pin,index:26});
  ids.hpPreview.dataset.routePin='d'.repeat(64);
  assert.deepEqual(result(),[]);
  for(const longitudinal of [true,false]){
    const {result}=setup({mode:'road',longitudinal,roadItem:{name:'路线',sha256:pin},index:13});
    assert.equal(result()[0].source.index,13);
    assert.equal(result()[0].page,longitudinal?2:1);
  }
});
test('only identified teaching pits are listed and review drawings require an explicit selection',()=>{
  const {g,pin,result}=setup();
  const pit={view:'bundle',name:g.name,modelStamp:pin};
  assert.equal(result(pit).length,0);
  assert.equal(result({...pit,lesson:'pit'})[0].source.type,'pit');
  assert.equal(result({...pit,lesson:'pit',modelStamp:'invalid'}).length,0);
  const records=['needs_inputs','native_pending','native_ready'].map((stage,i)=>({name:'阶段'+i,stamp:pin,key:'k'+i,stage}));
  const rows=result({...g,records},{item:'阶段2'});
  assert.ok(!rows.some(s=>s.source.type==='report'));
  assert.equal(body.includes("call('study'"),false);
  const {env}=setup();
  assert.throws(()=>env.cadSheets.openReport({name:'示例',pin:'invalid'}),/报告成果页/);
  assert.throws(()=>env.cadSheets.openReport({name:'',pin}),/报告成果页/);
  assert.throws(()=>env.cadSheets.openReport(),/报告成果页/);
});

test('An older backend still opens the plan when no longitudinal sheet is advertised',()=>{
  const {result}=setup({mode:'road',profiles:false,longitudinal:true,roadItem:{name:'路线',sha256:'a'.repeat(64)},index:13});
  assert.equal(result()[0].page,0);
});
