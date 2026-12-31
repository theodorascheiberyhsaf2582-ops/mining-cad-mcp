'use strict';
// The application owns navigation, model version checks and the quantities renderer.
// Only the WebView, the GPU viewer and RPC boundary are simulated.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const read=file=>fs.readFileSync(path.join(__dirname,'../skills/mining-cad/scripts',file),'utf8');
const source=read('project_shelf.js');
function part(first,after){
  const i=source.indexOf(first),j=source.indexOf(after,i+1);
  assert.ok(i>=0&&j>i,first);
  return source.slice(i,j);
}
const controls=[
  part('function clearModel()','const catalogGroups='),
  part('const catalogGroups=','let subpage='),
  part('async function applyTabs()','function bodyHead('),
  part('function stageOf(','const activeCase='),
  part('function addModule()','function fitToolbar('),
  part('async function whole(','async function choose('),
  part('function catalog(data)','async function reload()'),
  part('async function measureSection(','function contextAction('),
  part('function fingerprint(data)','const idle='),
  part('async function scan(){','setInterval(scan,')
].join('\n');
function modelDirectory(key){
  return {workspace_id:'W',projects:[{name:'P',view:'bundle',modelStamp:'A',
    modules:[{id:key,count:1}],sessions:[],roads:[],tabs:{show:[],hide:[]}}],
    sessions:[],roads:[]};
}
function delayed(){
  let resolve;
  const promise=new Promise(ready=>{resolve=ready;});
  return {promise,resolve};
}
async function fixture(key='pit'){
  const noop=()=>'',nodes={},$=id=>nodes[id]??(nodes[id]={});
  const remote=modelDirectory(key),events=[],outputs=[];
  const window={MineSurface:{geometry:input=>({layers:input.layers,styles:{}}),shade:noop},
    MineCAD:{layers:noop},MineCut:{controls:noop},MineMarks:{mount:noop},
    MineCover:{layerTarget:noop,geologyMask:noop}};
  const s={$,window,home:structuredClone(remote),remote,current:'P',mode:'about',subpage:'',calls:[],outputs,events,
    generic:null,canvasSource:null,modelViews:new Map(),remembered:new Map(),session:null,
    busy:false,draft:false,mover:{current:()=>null},stationEditing:()=>false,roadItem:null,currentRoad:null,index:0,
    syncing:false,refreshing:false,themeChange:0,syncError:false,syncTheme:noop,
    pick:()=>s.home.projects.find(p=>p.name===s.current),activeTab:()=>s.subpage||s.mode,
    idle:()=>!s.busy&&!$('dialog').open&&!s.draft&&!s.stationEditing(),
    overview(){s.clearModel();s.mode='about';s.subpage='';events.push('overview');},
    enter(mode,sub){s.mode=mode;s.subpage=sub;},
    activeCase:()=>null,leave:()=>s.clearModel(),
    updatePicker:()=>events.push('picker'),draw:()=>events.push('draw'),
    modal:()=>$('dialog').open=true,close:()=>$('dialog').open=false,run:(_,fn)=>fn(),
    panel:{replaceChildren:noop,querySelector:()=>({}),querySelectorAll:()=>[]},tools:{querySelector:()=>null},
    modulePanel:noop,bundleGroups:()=>[],bindModules:noop,btn:noop,icon:noop,esc:String,option:noop,toast:noop,
    MineReportView:class {
      constructor(node,data){this.version=data.version;this.groups=new Map();events.push('draw '+data.version);}
      dispose(){events.push('dispose '+this.version);}
    },
    showMeasurements(label,origin,panel,csv){outputs.push({label,origin,panel,csv:csv?.()});},
    async call(action,args){
      s.calls.push([action,args]);
      const project=remote.projects[0];
      if(action==='home')return structuredClone(remote);
      if(action==='desk_nav'){
        assert.equal(args.project,'P');
        project.tabs=structuredClone(args.tabs);
        return;
      }
      assert.equal(action,'project_model');
      const version=project.modelStamp,length=version==='A'?10:25;
      return {version,modules:project.modules,lines:1,meshes:0,
        layers:[{layer:'line',module:key,label:'line',solids:[],paths:[[false,[[0,0,0],[length,0,0]]]]}]};
    }};
  vm.runInNewContext(read('workbench_nav.js')+read('surface_quantities.js')+controls,s);
  s.measure=()=>s.measureSection('m-'+key);
  s.add=()=>{
    s.addModule();
    const button={dataset:{add:'0'},isConnected:true,setAttribute:noop,removeAttribute:noop};
    return $('wnMore').onclick({target:{closest:()=>button}});
  };
  s.apply=(show='report',hide='')=>{
    s.manager={project:'P',scope:'W',active:new Set(hide?[hide]:[])};
    $('dialog').open=true;
    $('pcChooser').querySelectorAll=()=>[{dataset:{tabChoice:show},checked:true},
      ...(hide?[{dataset:{tabChoice:hide},checked:false}]:[])];
    return s.applyTabs();
  };
  await s.section('m-'+key);
  assert.equal(s.generic.version,'A');s.calls.length=0;
  return s;
}

for(const operation of ['add','apply']){
  test(operation+' reconciles the visible canvas before exposing new surface measurements',async()=>{
    for(const key of ['pit','road','industrial']){
      const s=await fixture(key);
      s.remote.projects[0].modelStamp='B';
      await s[operation]();
      assert.equal(s.pick().modelStamp,'B');assert.equal(s.generic.version,'B');
      assert.deepEqual(s.events,['draw A','dispose A','draw B']);
      await s.measure();
      assert.equal(s.outputs.length,1);
      assert.match(s.outputs[0].panel,/25\.000/);assert.match(s.outputs[0].csv,/25/);
      assert.equal(s.calls.at(-2)[1].module,key);
    }
  });

  test(operation+' keeps the camera on unchanged sources, including tab-only edits',async()=>{
    const s=await fixture(),old=s.generic;
    await s[operation]();
    assert.equal(s.generic,old);assert.deepEqual(s.events,['draw A','picker']);
    assert.equal(s.calls.some(([action])=>action==='project_model'),false);
    assert.deepEqual(s.pick().tabs.show,['report']);
  });

  test(operation+' preserves local inputs and leaves external model changes pending for scan',async()=>{
    for(const pending of ['draft','move','station']){
      const s=await fixture(),old=s.generic,original=s.home;
      const input={text:'unsubmitted'};
      if(pending==='draft')s.draft=true;
      if(pending==='move')s.mover.current=()=>input;
      if(pending==='station'){s.mode='road';s.subpage='';s.stationEditing=()=>true;}
      s.remote.projects[0].modelStamp='B';
      await s[operation]();
      assert.equal(s.generic,old);assert.equal(s.home,original);assert.equal(s.pick().modelStamp,'A');
      assert.deepEqual(Array.from(s.pick().tabs.show),['report']);
      assert.notEqual(s.fingerprint(s.home),s.fingerprint(s.remote));
      await s.scan();assert.equal(s.generic,old);
      s.mode='full';s.subpage='m-pit';s.draft=false;s.mover.current=()=>null;s.stationEditing=()=>false;
      await s.scan();assert.equal(s.generic.version,'B');assert.equal(s.syncError,false);
    }
  });
}

test('a concurrent hide leaves the old canvas and a failed reload cannot expose quantities',async()=>{
  const s=await fixture();await s.apply('report','m-pit');
  assert.equal(s.mode,'about');assert.equal(s.generic,null);assert.equal(s.canvasSource,null);
  const t=await fixture();t.remote.projects[0].modelStamp='B';
  const original=t.call;
  t.call=(kind,args)=>{if(kind==='project_model')throw Error('model unavailable');return original(kind,args);};
  await assert.rejects(t.add(),/model unavailable/);
  assert.equal(t.generic,null);assert.equal(t.canvasSource,null);
  await assert.rejects(t.measure(),/模型或项目/);assert.equal(t.outputs.length,0);
});

test('a catalog already replaced by another command cannot authorize a measurement from another model',async()=>{
  for(const change of [s=>s.remote.projects[0].modelStamp='B',s=>s.remote.workspace_id='other',
    s=>s.remote.projects[0].modelStages=['second'],s=>s.clearModel()]){
    const s=await fixture();change(s);s.home=structuredClone(s.remote);
    await assert.rejects(s.measure(),/模型或项目/);
    assert.equal(s.outputs.length,0);
    assert.equal(s.calls.some(([action])=>action==='project_model'),false);
  }
});

test('a version or canvas change between calls aborts the operation before the panel or CSV',async()=>{
  for(const change of [s=>s.remote.projects[0].modelStamp='B',s=>s.generic={},s=>s.clearModel(),
    s=>s.remote.projects[0].tabs.hide=['m-pit'],s=>s.remote.projects.splice(0)]){
    const s=await fixture(),started=delayed(),resume=delayed(),original=s.call;
    s.call=async(kind,args)=>{
      const result=await original(kind,args);
      if(kind==='project_model'){started.resolve();await resume.promise;}
      return result;
    };
    const pending=s.measure();await started.promise;change(s);resume.resolve();
    await assert.rejects(pending,/模型或项目/);assert.deepEqual(s.outputs,[]);
  }
});

test('an update during model transfer does not mark that scene as current',async()=>{
  const s=await fixture(),original=s.call;
  s.remote.projects[0].modelStamp='B';
  s.call=async(kind,args)=>{
    const reply=await original(kind,args);
    if(kind==='project_model')s.remote.projects[0].modelStamp='C';
    return reply;
  };
  await assert.rejects(s.apply(),/模型或项目/);
  assert.equal(s.generic,null);assert.equal(s.canvasSource,null);assert.equal(s.outputs.length,0);
});


test('a pending station survives a tab write and the new road loads only after editing ends',async()=>{
  const s=await fixture();
  s.clearModel();s.mode='road';s.subpage='';s.kind='road';s.roadItem={name:'R',sha256:'A'};
  const draft={text:'K0+075',index:1};s.currentRoad=draft;
  s.home.projects[0].roads=['R'];s.home.roads=[s.roadItem];
  s.remote.projects[0].roads=['R'];s.remote.roads=[{name:'R',sha256:'B'}];
  let pending=true;s.stationEditing=()=>pending;
  s.filter=(kind,items)=>items;
  s.reset=()=>{s.currentRoad=s.roadItem=null;};
  s.visitRoad=async(project,item)=>{s.roadItem=item;s.currentRoad={...item};};
  await s.add();await s.scan();
  assert.equal(s.currentRoad,draft);assert.equal(s.home.roads[0].sha256,'A');
  assert.deepEqual(Array.from(s.pick().tabs.show),['report']);
  pending=false;await s.scan();
  assert.equal(s.syncError,false);assert.equal(s.roadItem.sha256,'B');
});

test('owner or workspace changes while saving leave the current catalog untouched',async()=>{
  for(const operation of ['apply','add'])for(const change of [
    s=>s.remote.workspace_id='moved',s=>s.current='Q',s=>s.remote.projects.splice(0)]){
    const s=await fixture(),prior=s.home,canvas=s.generic,original=s.call;
    s.call=async(kind,args)=>{
      const result=await original(kind,args);
      if(kind==='desk_nav')change(s);
      return result;
    };
    await assert.rejects(s[operation](),/当前项目已变化/);
    assert.equal(s.home,prior);assert.equal(s.generic,canvas);
  }
});

test('a project switch before saving does not write preferences to the wrong workspace',async()=>{
  for(const operation of ['apply','add']){
    const s=await fixture();
    s.remote.workspace_id='other';
    await assert.rejects(s[operation](),/当前项目已变化/);
    assert.equal(s.calls.some(([kind])=>kind==='desk_nav'),false);
  }
});

test('settings cannot hide the module that owns the unfinished edit',async()=>{
  for(const pending of ['draft','move']){
    const s=await fixture();
    s.clearModel();s.mode='mine';s.subpage='';
    const input={text:'未保存的巷道'};
    if(pending==='draft')s.draft=input;
    else s.mover.current=()=>input;
    await assert.rejects(s.apply('report','mine'),/尚未完成的编辑/);
    assert.equal(s.draft||s.mover.current(),input);assert.equal(s.$('dialog').open,true);
    assert.equal(s.calls.length,0);
  }
});
