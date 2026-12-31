'use strict';
const assert=require('node:assert/strict');
const {test}=require('node:test');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const root=path.join(__dirname,'..','skills','mining-cad','scripts');
const read=name=>fs.readFileSync(path.join(root,name),'utf8');
const desk=read('desk.js'),controls=desk.slice(desk.indexOf('const roadLookup='),desk.indexOf('function updateDialogProgress()'));
function route(...values){return {sections:values.map(m=>[m])};}
function exercise(data=route(0,10.0001,10.0004,30,100),index=0){
  const window={};vm.runInNewContext(read('desk_view.js'),{window});
  const $=id=>nodes[id]??(nodes[id]={
    id,events:{},attrs:{},value:'',options:[],hidden:true,
    addEventListener(name,f){this.events[name]=f;},classList:{add(){},remove(){},toggle(){}},
    focus(){env.focus=id;},select(){},getBoundingClientRect(){return {top:10,bottom:100};},
    setAttribute(k,v){this.attrs[k]=v;},removeAttribute(k){delete this.attrs[k];},replaceChildren(){this.options=[];},
    set innerHTML(s){this.options=s?['choice']:[];}
  });
  const nodes={},env={$,window,currentRoad:data,index,kind:'road',slideFrame:0,upcomingStation:0,busy:false,
    close(){nodes.dialog.open=false;},innerHeight:600,station:window.MineView.station,option:i=>String(i),toast:s=>env.latest=s,cancelAnimationFrame(){},
    setStation(i){env.index=i;env.slideFrame=0;env.finishStationEdit();$('chainage').value=env.station(env.currentRoad.sections[i][0]);}
  };
  vm.runInNewContext(controls,env);env.setStation(index);
  env.type=t=>{$('chainage').value=t;$('chainage').events.input({isComposing:false});};
  return env;
}
test('an unconfirmed edit blocks CAD, Esc keeps the old section, Enter applies the new one',()=>{
  const s=exercise();
  s.$('dialog').open=true;s.type('K0+030.000');
  assert.equal(s.stationReadyForCAD(),false);assert.equal(s.index,0);
  assert.match(s.$('stationState').textContent,/出图前/);assert.equal(s.$('dialog').open,false);
  s.cancelStationInput();
  assert.equal(s.stationReadyForCAD(),true);assert.equal(s.index,0);
  s.type('３０');s.showStation();
  assert.equal(s.index,3);assert.equal(s.stationReadyForCAD(),true);
  assert.equal(s.$('stationDock').hidden,true);
});
test('a displayed millimetre never silently replaces the current index',()=>{
  const s=exercise(undefined,2);
  assert.equal(s.$('chainage').value,'K0+010.000');s.showStation();assert.equal(s.index,2);
  assert.equal(s.stationCoincides(s.currentRoad,1),true);assert.match(s.stationCaption(s.currentRoad,2),/10\.0004 m/);
  s.type('K0+010.000');s.showStation();assert.equal(s.index,2);assert.equal(s.focus,'stationChoices');
  assert.equal(s.stationReadyForCAD(),false);
  s.$('stationChoices').value='1';s.$('stationChoices').onchange();s.showStation();
  assert.equal(s.index,1);assert.equal(s.stationReadyForCAD(),true);
  s.type('10.0004');s.showStation();assert.equal(s.index,2);
});
test('equidistant neighbours need a decision, including across negative chainages',()=>{
  const s=exercise();s.type('65');s.showStation();assert.equal(s.index,0);
  assert.match(s.$('stationNote').textContent,/相同/);assert.equal(s.$('stationApply').disabled,true);
  s.$('stationChoices').value='3';s.$('stationChoices').onchange();
  assert.match(s.$('stationNote').textContent,/−35 m/);
  s.showStation();assert.equal(s.index,3);assert.match(s.latest,/−35 m/);
  const t=exercise(route(10,-10,-5,5),1);
  t.type('0');t.showStation();assert.equal(t.index,1);assert.equal(t.stationReadyForCAD(),false);
  t.$('stationChoices').value='3';t.showStation();assert.equal(t.index,3);
});
test('empty, invalid, and out of range input never produces a new preview',()=>{
  const s=exercise(undefined,4);
  for(const t of ['','　','--20','K0+111.000','-1','1e2','<svg>','K0+1000']){
    s.type(t);s.showStation();assert.equal(s.index,4);
    assert.equal(s.$('chainage').attrs['aria-invalid'],'true');assert.equal(s.stationReadyForCAD(),false);
    assert.equal(s.$('stationApply').disabled,true);
  }
  s.type('99');s.showStation();assert.equal(s.index,4);assert.match(s.latest,/\+1 m/);
});
test('original indices survive unsorted data, duplicate samples, raw negative metres and rounding',()=>{
  const data=route(4,4,-10.0005,0,9.9,null,7,15);
  const s=exercise(data,1),before=JSON.stringify(data);
  const lookup=text=>s.stationOptions(data,text);
  assert.equal(lookup('4').chosen,null);assert.deepEqual(Array.from(lookup('4').items,p=>p.i),[0,1]);
  assert.equal(lookup('5').chosen,null);
  assert.equal(lookup('−K0+010.001').chosen,2);assert.equal(lookup('K-0+010.0005').chosen,2);
  assert.equal(lookup('７．０').chosen,6);assert.equal(lookup('12.45').chosen,null);
  assert.equal(lookup('9.9').chosen,4);assert.equal(lookup('14.999').chosen,7);
  assert.equal(lookup('0').chosen,3);assert.equal(JSON.stringify(data),before);
});
test('a pending drag resolves before CAD captures the reference',()=>{
  const s=exercise();s.slideFrame=14;s.upcomingStation=3;
  assert.equal(s.stationReadyForCAD(),true);assert.equal(s.index,3);
  s.slideFrame=15;s.upcomingStation=4;s.type('5');assert.equal(s.slideFrame,0);
  assert.equal(s.stationReadyForCAD(),false);assert.equal(s.index,3);
});
test('nearest section uses actual neighbours, zero metres and full-precision labels',()=>{
  const s=exercise(route(-50.5,0,20,100));
  s.type('−Ｋ０＋０５０．５００');s.showStation();assert.equal(s.index,0);
  s.type('-9');s.showStation();assert.equal(s.index,1);
  s.type('42');s.showStation();assert.equal(s.index,2);assert.match(s.latest,/−22 m/);
  assert.match(s.stationOffset(.0000004),/0\.000001/);
  assert.match(s.stationOffset(-.0001),/0\.0001/);
});
test('the newest edit wins when an input event is missing',()=>{
  const s=exercise();s.type('30');s.$('chainage').value='100';
  assert.equal(s.stationReadyForCAD(),false);s.showStation();assert.equal(s.index,4);
  s.$('chainage').value='0';assert.equal(s.stationReadyForCAD(),false);
  s.showStation();assert.equal(s.index,0);
});
const shelf=read('project_shelf.js'),cad=read('cad_sheet.js');
function part(code,from,to){
  const i=code.indexOf(from),j=code.indexOf(to,i);
  assert.ok(i>=0&&j>i,from);
  return code.slice(i,j);
}
function workspace(){
  return {workspace:'W',workspace_id:'A',cad_sheets:true,sessions:[],
    roads:[{name:'R',sha256:'a'.repeat(64)}],projects:[{name:'P',roads:['R']}]};
}
function refreshFixture(){
  const s=exercise(undefined,2),empty=()=>'';
  s.window.MineCAD={road:empty};
  const home=workspace(),fresh=workspace();
  Object.assign(s,{home,fresh,roadItem:home.roads[0],roadCache:null,track:false,model:null,session:null,
    hub:{observe:empty,mode:()=> 'road',current:()=> 'P',filter:(k,rows)=>rows},
    view:{road:(data,i)=>s.drawn=i},paint:empty,requests:[],
    call:async k=>{s.requests.push(k);return k==='home'?s.fresh:{info:{folder:'X'},bytes:0};},
    next:{...route(0,10.0001,10.0004,30,100),groups:[],check:{plan_m:100,station_count:5}},
    unpack:async()=>s.next,heading:empty,block:empty,check:empty,number:empty,count:empty,tag:empty,row:empty,
    note:empty,legend:empty,titleText:empty,btn:empty,bar:empty,statusNote:empty,footer:empty,shortcuts:empty,longitudinal:false});
  vm.runInNewContext(part(desk,'async function loadRoad(','let longitudinal=')+
    part(desk,'async function refresh()','function dualTeaching()')+
    part(cad,'const valid=','const button='),s);
  return s;
}
test('refresh preserves the real section and CAD reference despite identical formatted chainages',async()=>{
  const s=refreshFixture();
  await s.refresh();
  assert.deepEqual(s.requests,['home','open_road']);
  assert.equal(s.currentRoad,s.next);assert.equal(s.home,s.fresh);
  assert.equal(s.drawn,2);assert.equal(s.index,2);assert.equal(s.stationEditing(),false);
  assert.equal(s.sources(s.home.projects[0])[0].source.index,2);
});
test('refresh does not carry a station to another pin, workspace, owner, road or raw chainage',async()=>{
  for(const change of [s=>s.fresh.roads[0].sha256='b'.repeat(64),s=>s.fresh.workspace_id='B',
    s=>s.fresh.workspace='other',s=>s.fresh.projects[0].name='Q',
    s=>{s.fresh.roads[0].name='S';s.fresh.projects[0].roads=['S'];},s=>s.next.sections[2][0]=10.0003]){
    const s=refreshFixture();change(s);await s.refresh();
    assert.equal(s.currentRoad,s.next);assert.equal(s.index,0);assert.equal(s.drawn,0);
  }
});
test('refresh leaves pending choices intact before reading, after home and after model transfer',async()=>{
  for(const phase of ['before','home','unpack']){
    const s=refreshFixture(),prior=s.home,model=s.currentRoad;
    const input=()=>{s.type('K0+010.000');s.$('stationChoices').value='1';s.updateStationChoice();};
    if(phase==='before'){s.$('dialog').open=true;input();}
    if(phase==='home'){const call=s.call;s.call=async k=>{const r=await call(k);input();return r;};}
    if(phase==='unpack')s.unpack=async()=>{input();return s.next;};
    await s.refresh();
    assert.equal(s.requests.length,{before:0,home:1,unpack:2}[phase]);
    assert.equal(s.home,prior);assert.equal(s.currentRoad,model);assert.equal(s.index,2);
    assert.match(s.$('stationState').textContent,/刷新前/);assert.equal(s.focus,'chainage');
    assert.equal(s.$('stationChoices').value,'1');assert.equal(s.stationEditing(),true);
    s.showStation();assert.equal(s.index,1);
  }
});
test('background scan checks for pending input both before the request and after it returns',async()=>{
  const s=exercise(undefined,2),fresh=workspace();fresh.projects[0].tabs={hide:['road']};
  let requests=0,reconciled=0;
  Object.assign(s,{home:workspace(),mode:'road',current:'P',appReady:true,draft:false,polling:false,
    document:{hidden:false},hasModal:()=>false,refreshing:false,themeChange:0,syncTheme(){},syncError:false,
    call:async()=>{requests++;return fresh;},run:async(_,fn)=>fn(),reconcile:()=>reconciled++});
  vm.runInNewContext(part(shelf,'function fingerprint(data)','function modelKey(')+
    part(shelf,'const idle=','// Share the current page')+part(shelf,'async function scan(){','setInterval(scan,'),s);
  s.type('K0+010.000');await s.scan();assert.equal(requests,0);
  s.cancelStationInput();
  const scan=s.scan();assert.equal(requests,1);
  s.$('chainage').value='30';await scan;
  assert.equal(reconciled,0);assert.equal(s.index,2);assert.equal(s.$('chainage').value,'30');
  s.showStation();assert.equal(s.index,3);
  await s.scan();assert.equal(requests,2);assert.equal(reconciled,1);assert.equal(s.syncError,false);
});
function positionFixture(){
  const s=exercise(),view={project:'P',page:'road',item:'R'},set=s.setStation;
  const record={view,position:{stamp:'next',page_stamp:'page',value:{pin:'B',index:2,profile:'route',frame:'station'}}};
  Object.assign(s,{record,mode:'road',roadItem:{name:'R',sha256:'A'},stamp:'page',longitudinal:false,
    remoteSpot:false,independent:false,localSpot:null,spotStamp:'last',draft:false,mover:{current:()=>false},
    selectedView:()=>view,selections:[],fits:0,view:{fit(){s.fits++;}},
    setStation(i,focus,share){s.selections.push([i,focus,share]);set(i);},
    switchProfile(route){s.longitudinal=route;}});
  vm.runInNewContext(part(shelf,'function applySpot(record)','function navigationChanged()'),s);
  return s;
}
test('a newer position on the same road remains retryable until the matching model is loaded',()=>{
  const s=positionFixture();
  s.applySpot(s.record);assert.equal(s.spotStamp,'last');assert.equal(s.index,0);
  s.roadItem.sha256='B';s.type('30');s.applySpot(s.record);
  assert.equal(s.spotStamp,'last');assert.equal(s.longitudinal,false);assert.equal(s.$('chainage').value,'30');
  s.cancelStationInput();s.applySpot(s.record);s.applySpot(s.record);
  assert.equal(s.spotStamp,'next');assert.equal(s.longitudinal,true);assert.equal(s.index,2);
  assert.deepEqual(s.selections,[[2,true,false]]);
});
test('malformed or failed positions are never acknowledged and successful fit is applied once',()=>{
  const s=positionFixture(),p=s.record.position;s.roadItem.sha256='B';
  for(const change of [{index:5},{index:1.2},{profile:'bogus'}]){
    s.applySpot({view:s.record.view,position:{...p,value:{...p.value,...change}}});
    assert.equal(s.spotStamp,'last');assert.equal(s.index,0);
  }
  p.value.frame='all';const fit=s.view.fit;
  s.view.fit=()=>{throw Error('not ready');};
  assert.throws(()=>s.applySpot(s.record),/not ready/);
  assert.equal(s.remoteSpot,false);assert.equal(s.spotStamp,'last');
  s.view.fit=fit;s.applySpot(s.record);s.applySpot(s.record);
  assert.equal(s.spotStamp,'next');assert.equal(s.fits,1);
});
test('a blocked mine selection can retry without bypassing layer controls',()=>{
  const s=positionFixture();s.record.view.page='mine';s.record.position.value={pin:'B',airway:2};
  Object.assign(s,{mode:'mine',session:{revision:'B'},selected:1,model:{segments:[{airway_id:2}]},
    selectSegment:id=>s.selected=id});
  s.view.cad={hidden:()=>false,locked:()=>true,excluded:()=>false};
  s.applySpot(s.record);assert.equal(s.spotStamp,'last');assert.equal(s.selected,1);
  s.view.cad.locked=()=>false;s.applySpot(s.record);assert.equal(s.spotStamp,'next');assert.equal(s.selected,2);
});

function navigationFixture(){
  const s=exercise(undefined,2),home=workspace(),noop=()=>{};
  home.projects[0].sessions=[];
  home.projects.push({name:'Q',sessions:[],roads:[]});
  Object.assign(s,{home,mode:'road',subpage:'',current:'P',draft:false,mover:{current:()=>false},
    roadItem:home.roads[0],remembered:new Map(),session:null,model:null,calls:[],opened:[],draw:noop,
    pick:()=>s.home.projects.find(g=>g.name===s.current),lines:()=>s.home.projects,
    activeTab:()=>s.subpage||s.mode,run:(_,fn)=>s.pending=fn(),
    call:async(kind,args)=>{s.calls.push([kind,args]);return s.home;},
    actions:Object.fromEntries(['pc-pick','pc-new','pc-reload','pc-switch'].map(k=>[k,()=>s.opened.push(k)])),
    modal:()=>s.$('dialog').open=true,tools:{querySelector:()=>null},icon:noop,btn:noop,esc:String,
    showMeasurements:(_,label,body,csv)=>s.readings=[body,csv()],on:(node,type,fn)=>s.change=fn,
    document:{},bar:noop,loadRoad:async r=>s.opened.push(r.name)});
  s.currentRoad.schema='mining-road-view/1';
  s.window.MineRoadQuantities={panel:(data,i)=>data.sections[i][0],csv:(data,i)=>i};
  vm.runInNewContext(read('workbench_nav.js'),s);
  vm.runInNewContext(part(desk,'function draftGuard(){','async function loadSession')+
    part(shelf,'const catalogGroups=','let subpage=')+part(shelf,'function summaryOf(','function bodyHead(')+
    part(shelf,'function stageOf(','async function openStage(')+part(shelf,'function modelKey(','async function reconcile(')+
    part(shelf,'function addModule()','function fitToolbar(')+part(shelf,'async function measureSection(','async function initial()')+
    part(desk,"on(document,'change',e=>{","on($('dialog'),'close'"),s);
  s.click=k=>s.actLocal({dataset:{index:'1'}},'pc-'+k);
  s.add=async()=>{
    s.click('add-module');
    const b={dataset:{add:'0'},isConnected:true,setAttribute:noop,removeAttribute:noop};
    return s.$('wnMore').onclick({target:{closest:()=>b}});
  };
  return s;
}

test('project actions and the native road picker cannot abandon a pending station',async()=>{
  const s=navigationFixture();s.type('30');
  for(const action of ['new','pick','reload','about','mine']){
    s.click(action);
    assert.deepEqual(s.opened,[]);assert.deepEqual(s.calls,[]);
    assert.equal(s.index,2);assert.equal(s.$('chainage').value,'30');assert.equal(s.stationEditing(),true);
    assert.equal(s.focus,'chainage');
  }
  const target={id:'project',value:'Other',dataset:{}};
  s.change({target});assert.equal(target.value,'R');assert.equal(s.pending,undefined);
  s.cancelStationInput();s.click('new');s.click('pick');
  assert.deepEqual(s.opened,['pc-new','pc-pick']);assert.equal(s.index,2);
  s.home.roads.push({name:'Other'});target.value='Other';s.change({target});await s.pending;
  assert.equal(s.opened.at(-1),'Other');
});

test('the compact project list and tool settings cannot discard a pending station',async()=>{
  const s=navigationFixture(),list={},target={closest:()=>({dataset:{item:'0'}})};
  Object.assign(s,{list,matches:[{type:'project',project:'Q'}],openFound:item=>s.opened.push(item.project),
    manager:{project:'P',active:new Set(['road'])}});
  s.$('pcChooser').querySelectorAll=()=>[{dataset:{tabChoice:'road'},checked:false}];
  vm.runInNewContext(part(shelf.slice(shelf.indexOf('function projectList()')),'list.onclick=e=>{','q.onkeydown=e=>{')+
    part(shelf,'async function applyTabs()','function summaryOf('),s);
  s.type('30');s.$('dialog').open=true;list.onclick({target});
  assert.equal(s.$('dialog').open,false);assert.deepEqual(s.opened,[]);
  s.$('dialog').open=true;
  await assert.rejects(s.applyTabs(),/桩号/);
  assert.deepEqual(s.calls,[]);assert.equal(s.$('dialog').open,true);
  s.close();assert.equal(s.$('chainage').value,'30');assert.equal(s.stationEditing(),true);
  s.cancelStationInput();list.onclick({target});assert.deepEqual(s.opened,['Q']);
});

test('adding a module remains available while a road station is unconfirmed',async()=>{
  const s=navigationFixture();s.type('30');
  s.call=async(kind,args)=>{
    if(kind==='desk_nav')s.home.projects[0].tabs=args.tabs;
    return s.home;
  };
  await s.add();
  assert.equal(s.home.projects[0].tabs.show.length,1);
  assert.equal(s.index,2);assert.equal(s.$('chainage').value,'30');assert.equal(s.stationEditing(),true);
});

test('quantities bind the latest drag but never auto-apply text, including a missed input event',async()=>{
  const s=navigationFixture();
  s.slideFrame=10;s.upcomingStation=4;s.click('q-road');await s.pending;
  assert.deepEqual(s.readings,[100,4]);
  s.readings=null;s.slideFrame=11;s.upcomingStation=2;s.$('chainage').value='30';
  s.click('q-road');assert.equal(s.slideFrame,0);assert.equal(s.index,4);
  assert.match(s.$('stationState').textContent,/工程量/);assert.equal(s.readings,null);
  assert.equal(s.$('chainage').value,'30');assert.equal(s.calls.length,1);
  s.showStation();s.click('q-road');await s.pending;assert.deepEqual(s.readings,[30,3]);
  s.readings=null;s.click('q-road');s.type('100');await s.pending;
  assert.equal(s.readings,null);assert.equal(s.index,3);assert.equal(s.stationEditing(),true);
});

function chooserFixture(){
  const s=navigationFixture(),original=s.$,noop=()=>{},runButton={querySelector:()=>({})},editButton={};
  let select;
  const page={querySelector:q=>q==='[data-do=pc-run]'?runButton:editButton,
    set innerHTML(html){
      const chosen=html.match(/<option value="([AB])" selected>/);
      select={value:chosen?.[1]||'',dataset:{},insertAdjacentHTML:noop};
    }};
  s.home.projects[0].sessions=['A','B'];
  s.home.sessions=['A','B'].map(id=>({session:id,kind:'report',no:1,revision:id.toLowerCase()}));
  Object.assign(s,{kind:'mine',mode:'about',currentRoad:null,roadItem:null,page,runButton,editButton,
    $:id=>id==='pcSession'?select:original(id),bodyHead:noop,featureText:{},
    option:(v,t,on)=>'<option value="'+v+'"'+(on?' selected':'')+'>'+t+'</option>',
    enter:(mode,key)=>{s.mode=mode;s.subpage=key;},act:noop,showState:noop,
    call:async(kind,args)=>{
      if(kind==='desk_nav')s.pick().tabs=args.tabs;
      if(kind==='state'){
        s.requested=args.session;
        return {...s.home.sessions.find(r=>r.session===args.session),state:'clean',model:{kind:'report'}};
      }
      return s.home;
    }});
  vm.runInNewContext(part(shelf,'const needsNetwork=','const strata=')+
    part(shelf,'function catalog(data)','async function reload()')+
    part(shelf,'function navItems(','function warnNavigation(')+
    part(shelf,'function destination(','async function follow('),s);
  const dest=s.destination(s.home,{view:{project:'P',page:'quantities',item:''}});
  s.featurePage(dest.v.page);
  s.select=id=>{select.value=id;select.onchange();};
  s.select('B');
  return s;
}
test('an old quantities chooser keeps the explicit scheme through module addition and submits it',async()=>{
  const s=chooserFixture();await s.add();
  assert.equal(s.$('pcSession').value,'B');assert.equal(s.$('pcSession').dataset.revision,'b');
  await s.runFeature({dataset:{feature:'quantities'}});
  assert.equal(s.requested,'B');assert.equal(s.remembered.size,0);
});
test('a changed or removed scheme requires an explicit choice before either action can run',async()=>{
  for(const change of [s=>s.home.sessions[1].revision='next',s=>s.pick().sessions=['A']]){
    const s=chooserFixture();change(s);s.catalog(s.home);s.catalog(s.home);
    assert.equal(s.$('pcSession').value,'');
    assert.equal(s.runButton.disabled,true);assert.equal(s.editButton.disabled,true);
    assert.match(s.$('pcRunDetail').textContent,/重新选择/);
    await assert.rejects(s.runFeature({dataset:{feature:'quantities'}}),/归属已变化/);
    assert.equal(s.requested,undefined);
    s.select('A');assert.equal(s.runButton.disabled,false);assert.equal(s.editButton.disabled,false);
    await s.runFeature({dataset:{feature:'quantities'}});assert.equal(s.requested,'A');
  }
});
test('an unsubmitted scheme is local to this workspace, project and feature page',()=>{
  for(const change of [s=>s.home.workspace_id='other',s=>{s.home.projects[1].sessions=['A','B'];s.current='Q';},
    s=>s.featurePage('history')]){
    const s=chooserFixture();change(s);s.catalog(s.home);
    assert.equal(s.$('pcSession').value,'A');assert.equal(s.$('pcSession').dataset.revision,'a');
  }
});
