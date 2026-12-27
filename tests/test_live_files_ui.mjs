/* Event-level checks for the exact workbench code. No network, WebView or npm. */
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const load=name=>readFileSync(new URL('../skills/mining-cad/scripts/'+name,import.meta.url),'utf8');
const html=load('realtime.html'),script=new vm.Script(load('desk_realtime.js'));
const ref={session:'教学',revision:'a'.repeat(64)};
function harness(native=true){
  const elements=new Map(),requests=[],buttons=new Map(),window={};
  let timer,updates=0;
  const $=id=>{assert.ok(elements.has(id),id);return elements.get(id);};
  class Element{
    dataset={};children=[];events={};open=false;disabled=false;hidden=false;
    set id(k){elements.set(k,this);}
    append(...nodes){this.children.push(...nodes);}
    replaceChildren(...nodes){this.children=nodes;}
    addEventListener(k,fn){this.events[k]=fn;}
    showModal(){this.open=true;}
    close(){this.open=false;}
    get valueAsNumber(){return +this.value;}
    querySelector(k){return k.startsWith('.')?{}:buttons.get(k.slice(9,-1));}
    querySelectorAll(k){return k==='#rtFileChoices button'?$('rtFileChoices').children:[];}
    closest(){return this;}
  }
  for(const [raw] of html.matchAll(/<[a-z]+\b[^>]*>/gi)){
    const n=new Element(),id=raw.match(/\bid="(\w+)"/)?.[1],act=raw.match(/data-rt="(\w+)"/)?.[1];
    if(id)n.id=id;
    if(act){n.dataset.rt=act;buttons.set(act,n);}
    n.hidden=/\bhidden\b/.test(raw);
  }
  elements.set('yxCase',new Element());
  const document={hidden:false,createElement:()=>new Element()};
  script.runInNewContext({window,document,Option:Element,clearTimeout:()=>{timer=null;},setTimeout:f=>timer=f});
  const live='b'.repeat(64);
  const latest={token:'TOKEN1',files:{'3dmine':'set/Axis.3ds',ventsim:'set/Net.vsm',view:'set/View.3dp'},
   version:1,solids:196,airways:199,focus:[58,64],live_revision:live};
  const state={...ref,live_revision:live,seq:0,no:1,can_connect:native,solidcraft:{phase:'off'},dirty:true,
    files:{phase:'off',active:false},joint:{phase:'off'},affected:[],events:[],model:{segments:[
      {airway_id:64,start_node:'H11',end_node:'H12',start_m:[-235,350,970],end_m:[-75,350,970],
       width_m:5.2,height_m:4.7,length_m:160,k_kg_m3:.014,vent_area_m2:24.44}]}};
  async function call(method,args){
    requests.push({method,...args});
    if(method==='live_state')return structuredClone({...state,same:args.since===state.live_revision});
    if(method==='live_files_folder')return {ok:true};
    if(method==='live_solidcraft'){
      assert.equal(args.mode,'stop');
      return {solidcraft:state.solidcraft={phase:'stopped'}};
    }
    assert.equal(method,'live_files');
    const active=args.mode!=='stop';
    state.files={active,can_resume:!active,phase:active?'following':'stopped',latest,
      last:{reads:0,sources:['draft'],changed:[]}};
    return {files:structuredClone(state.files)};
  }
  class View{mine(){}focus(){}clear(){}followMine(){updates++;return [64];}}
  const ui=window.MineRealtime({$,call,View,flow:()=>0,child:false,native,onBranch(){}});
  const click=async k=>{
    const e=buttons.get(k)||$('rtFileChoices').children.find(x=>x.dataset.rt===k);
    assert.ok(e&&!e.hidden&&!e.disabled,'action '+k);
    $('rt').events.click({target:e});
    await new Promise(setImmediate);
  };
  return {$,state,latest,requests,click,document,open:()=>ui.open(ref,64),poll:()=>timer(),updates:()=>updates};
}

test('start, route only by token, stop, resume and disconnect both adapters',async()=>{
  const {open,$,click,requests,state,poll,document}=harness();
  await open();
  await click('files_toggle');
  assert.deepEqual(requests.at(-1),{method:'live_files',...ref,live_revision:state.live_revision,
    mode:'start',airway_id:64,endpoint:'start'});
  assert.equal($('rtFilePhase').textContent,'保存后同步');
  assert.match($('rtFileCount').textContent,/199 条风路 · 196 个实体/);
  await click('files_folder');
  assert.deepEqual(requests.at(-1),{method:'live_files_folder',...ref,token:'TOKEN1'});
  document.hidden=true;
  await poll();
  assert.equal(requests.at(-1).method,'live_state');
  await click('files_toggle');
  assert.equal(requests.at(-1).mode,'stop');
  await click('files_toggle');
  assert.ok(!$('rtConfirm').hidden);
  await click('cancel');
  await click('files_resume');
  assert.equal(requests.at(-1).mode,'resume');
  state.solidcraft={phase:'following',live_revision:state.live_revision};
  await poll();
  await click('close');
  assert.match($('rtQuestion').textContent,/停止后台同步/);
  await click('yes');
  assert.equal($('rt').open,false);
  assert.deepEqual(requests.slice(-2).map(x=>[x.method,x.mode]),[['live_files','stop'],['live_solidcraft','stop']]);
});

test('a stale ticket cannot authorize the next conflict',async()=>{
  const {open,$,click,requests,state,poll}=harness();
  await open();await click('files_toggle');
  Object.assign(state.files,{phase:'conflict',choices:['draft','3dmine','ventsim'],conflict_count:1,
    conflicts:[{field:'H11',draft:[-235,350,970],proposals:[{app:'ventsim',token:'ABCDEF',value:[-235,350,979]}]}],
    ticket:'1'.repeat(64)});
  await poll();
  assert.equal($('rtBranch').disabled,true);
  await click('files_keep_ventsim');
  assert.match($('rtQuestion').textContent,/Ventsim/);
  state.files.ticket='2'.repeat(64);
  await poll();await click('yes');
  assert.match($('rtFlash').textContent,/变化/);
  assert.equal(requests.filter(x=>x.mode?.startsWith('keep')).length,0);
  await click('files_keep_3dmine');await click('yes');
  assert.equal(requests.at(-1).mode,'keep_3dmine');
  assert.equal(requests.at(-1).ticket,'2'.repeat(64));
});

test('the same view follows a received save and distinguishes stale editions',async()=>{
  const {open,$,click,state,latest,poll,updates}=harness();
  await open();await click('files_toggle');
  state.live_revision='c'.repeat(64);state.seq=1;
  state.model.segments[0].width_m=5.4;
  await poll();
  assert.equal(updates(),1);
  assert.equal($('rtW').value,'5.4');
  assert.equal($('rtFilePhase').textContent,'正在传递');
  assert.ok($('rtBranch').disabled);
  Object.assign(latest,{live_revision:state.live_revision,token:'TOKEN2',version:2});
  Object.assign(state.files,{received:1,last:{reads:1,sources:['ventsim'],changed:[64]}});
  await poll();
  assert.equal(updates(),1);
  assert.match($('rtFileNote').textContent,/Ventsim，更新 V064/);
  assert.equal($('rtFileList').dataset.token,'TOKEN2');
  assert.equal($('rtBranch').disabled,false);
});

test('no desktop actions in an embedded viewer',async()=>{
  const {open,$}=harness(false);
  await open();
  for(const k of ['rtFiles','rtFilesResume','rtFilesFolder'])assert.ok($(k).hidden);
});

test('peer state is visible but cannot be mistaken for a local control panel',async()=>{
  const {open,$,state,poll}=harness();
  state.files={observer:true,elsewhere:true,active:false,editions:2,received:1,phase:'conflict'};
  await open();
  assert.match($('rtFileNote').textContent,/原连接核对/);
  assert.ok($('rtFiles').hidden&&$('rtFileProblem').hidden&&$('rtBranch').disabled);
  Object.assign(state.files,{phase:'following',live_revision:state.live_revision});
  await poll();
  assert.match($('rtFileNote').textContent,/第 2 组/);
  assert.equal($('rtBranch').disabled,false);
  Object.assign(state.files,{phase:'stopped',elsewhere:false});
  await poll();
  assert.equal($('rtFiles').hidden,false);
});
