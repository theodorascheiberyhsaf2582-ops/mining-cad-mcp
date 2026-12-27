/* Event-level checks for the exact workbench code. No network, WebView or npm. */
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const load=name=>readFileSync(new URL('../skills/mining-cad/scripts/'+name,import.meta.url),'utf8');
const html=load('realtime.html'),script=new vm.Script(load('desk_controls.js')+'\n'+load('desk_realtime.js'));
const ref={session:'教学',revision:'a'.repeat(64)};
function harness(native=true){
  const elements=new Map(),requests=[],buttons=new Map(),window={};
  let timer,updates=0;
  const $=id=>{assert.ok(elements.has(id),id);return elements.get(id);};
  class Element{
    dataset={};style={};children=[];events={};open=false;disabled=false;hidden=false;
    set id(k){elements.set(k,this);}
    setAttribute(k,v){this[k]=v;}
    append(...nodes){this.children.push(...nodes);}
    replaceChildren(...nodes){this.children=nodes;}
    addEventListener(k,fn){this.events[k]=fn;}
    showModal(){this.open=true;}
    close(){this.open=false;}
    get valueAsNumber(){return +this.value;}
    querySelector(k){return k.startsWith('.')?{dataset:{}}:buttons.get(k.slice(9,-1));}
    querySelectorAll(k){return k==='#rtFileChoices button'?$('rtFileChoices').children:[];}
    closest(){return this;}
  }
  for(const [raw] of html.matchAll(/<[a-z][a-z0-9]*\b[^>]*>/gi)){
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
    if(method==='live_controls'){
      if(args.mode==='lesson'){
        assert.deepEqual(Object.keys(args).sort(),['lesson','live_revision','mode','revision','session']);
        const target={airway_id:64,kind:'door',state:'closed',position:.37,resistance_ns2_m8:args.lesson==='V03'?0.12:0.08,basis:'教学'};
        const issues=state.model.segments[0].control?[]:['未布置'];
        return {applied:false,live_revision:state.live_revision,lesson:{
          id:args.lesson,title:'教学核对',passed:!issues.length,correct:+!issues.length,total:1,
          compare:args.lesson==='V03'?{initial:[{...target,resistance_ns2_m8:.08}],before_m3s:2.83630287,reference_m3s:2.46539681,current_m3s:2.836303}:null,
          extra:[],airways:199,max_delta_m3s:issues.length?2.5:6e-6,
          rows:[{airway_id:64,label:'风门',target,issues}]}};
      }
      const preview={airways:199,rows:args.changes.map(c=>({airway_id:c.airway_id,
         before:state.model.segments[0].control||null,
         after:c.kind==='remove'?null:{...c,flow_m3s:2.96,label:c.kind==='door'?'风门':'设施'},
         before_m3s:7.89,after_m3s:2.96})),largest:[]};
      const preview_sha256='9'.repeat(64);
      if(args.mode==='preview')return {preview,applied:false,live_revision:args.live_revision,preview_sha256};
      assert.equal(args.preview_sha256,preview_sha256);
      state.seq++;state.live_revision='d'.repeat(64);
      state.model.segments[0].control=preview.rows[0].after;
      return structuredClone({...state,applied:true,preview_sha256,preview});
    }
    if(method==='live_files_folder')return {ok:true};
    if(method==='live_solidcraft'){
      assert.equal(args.mode,'stop');
      return {solidcraft:state.solidcraft={phase:'stopped'}};
    }
    assert.equal(method,'live_files');
    if(args.mode==='compare')return {files:structuredClone(state.files),comparison:{
      token:'OLD01',head:latest.token,version:args.edition,live_revision:state.live_revision,received:state.files.received,
      counts:{'3dmine':0,ventsim:13},total:13,offset:args.offset,next_offset:args.offset===0?12:null,rows:[
      {app:'ventsim',kind:'node',field:'节点 H11 的坐标',unit:'m',saved:[-235,350,970],draft:[-235,350,976],airways:[58,64]}]}};
    if(args.mode==='review')return {files:structuredClone(state.files),review:{
      ticket:'4'.repeat(64),group:'0123456789ab',editions:3,received:2,pending:2,fields:1,conflict_count:1,
      draft_changed:true,saves:[{version:1,token:'12345',app:'3dmine',changed:[58,64],fields:1},
        {version:2,token:'22345',app:'ventsim',changed:[64],fields:1}],
      values:[{field:'风路 64 的宽度',before:5.2,after:5.4}],conflicts:[{field:'节点 H11 的坐标'}]}};
    const active=args.mode!=='stop';
    state.files={active,can_resume:!active,phase:active?'following':'stopped',latest,
      last:{reads:0,sources:['draft'],changed:[]}};
    return {files:structuredClone(state.files)};
  }
  class View{mine(){}focus(){}clear(){}fit(){}select(){}followMine(){updates++;return [64];}}
  const ui=window.MineRealtime({$,call,View,flow:()=>0,child:false,native,onBranch(){}});
  const click=async k=>{
    const e=buttons.get(k)||$('rtFileChoices').children.find(x=>x.dataset.rt===k);
    assert.ok(e&&!e.hidden&&!e.disabled,'action '+k);
    $('rt').events.click({target:e});
    await new Promise(setImmediate);
  };
  return {$,state,latest,requests,click,document,open:()=>ui.open(ref,64),poll:()=>timer(),updates:()=>updates};
}

test('review offline saves without starting and accept only the preview ticket',async()=>{
  const {open,$,state,requests,click,poll}=harness();
  state.files={observer:true,phase:'disconnected',active:false,elsewhere:false,can_review:true};
  await open();
  assert.equal($('rtFilesReview').hidden,false);
  assert.equal($('rtFiles').textContent,'新建一组');
  await click('files_toggle');
  assert.match($('rtQuestion').textContent,/替换上组接续记录/);
  await click('cancel');
  await click('files_review');
  const request={method:'live_files',...ref,live_revision:state.live_revision,mode:'review'};
  assert.deepEqual(requests.at(-1),request);
  assert.ok(!state.files.active);
  assert.equal($('rtYes').textContent,'接回原组');
  assert.match($('rtQuestion').textContent,/待接收 2 个副本/);
  assert.match($('rtQuestion').textContent,/1 项冲突/);
  const detail=$('rtReviewed').children.map(x=>x.textContent).join(' ');
  assert.match(detail,/3DMine.*V058.*Ventsim.*V064/);
  assert.match(detail,/5.2 → 5.4/);
  assert.match(detail,/取值冲突.*H11/);
  await poll();await click('yes');
  assert.deepEqual(requests.at(-1),{...request,mode:'reconnect',ticket:'4'.repeat(64)});
  assert.equal($('rtFilesReview').hidden,true);
});

test('another owner or draft change invalidates a reconnect prompt',async()=>{
  for(const moved of [true,false]){
    const {open,$,state,requests,click,poll}=harness();
    state.files={observer:true,phase:'stopped',active:false,can_review:true};
    await open();await click('files_review');
    if(moved){state.live_revision='5'.repeat(64);state.seq++;}
    else state.files={observer:true,phase:'following',elsewhere:true,active:false};
    await poll();
    assert.ok($('rtConfirm').hidden);
    assert.match($('rtFlash').textContent,/已变化/);
    assert.ok(!requests.some(r=>r.mode==='reconnect'));
  }
});

test('compare an older editor pair and discard stale rows after a new save',async()=>{
  const {open,click,state,$,poll,latest,requests}=harness();
  state.files={phase:'following',active:true,editions:3,received:2,latest};
  await open();
  assert.ok(!$('rtVersions').hidden);
  await click('version_read');
  const first={method:'live_files',...ref,live_revision:state.live_revision,mode:'compare',edition:1,offset:0};
  assert.deepEqual(requests.at(-1),first);
  const row=$('rtVersionRows').children[2].children.map(n=>n.textContent).join(' ');
  assert.match(row,/Ventsim.*H11.*970.*976.*V058、V064/);
  await click('version_show');
  assert.deepEqual(requests.at(-1),{method:'live_files_folder',...ref,edition:1,token:'OLD01',head:latest.token});
  await click('version_next');
  assert.deepEqual(requests.at(-1),{...first,offset:12});
  await click('version_prev');
  assert.deepEqual(requests.at(-1),first);
  $('rtEdition').value='2';$('rtEdition').events.change();
  assert.equal($('rtVersionRows').children.length,0);
  assert.ok($('rtShowVersion').disabled);
  await click('version_read');
  assert.deepEqual(requests.at(-1),{...first,edition:2});
  state.files.received++;
  await poll();
  assert.equal($('rtVersionRows').children.length,0);
  assert.ok($('rtShowVersion').disabled);
  state.files.phase='saving';
  await poll();
  assert.ok($('rtReadVersion').disabled);
  state.files={phase:'following',active:false,elsewhere:true,observer:true,editions:3};
  await poll();assert.ok($('rtVersions').hidden);
});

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
  for(const k of ['rtFiles','rtFilesResume','rtFilesReview','rtFilesFolder'])assert.ok($(k).hidden);
});


test('door preview is local to the inspected version and apply uses the same evidence',async()=>{
  const {open,click,state,$,requests,updates}=harness();
  state.model.controls_available=true;
  await open();
  await click('vent_toggle');
  assert.ok(!$('rtVent').hidden&&$('rtForm').hidden);
  assert.ok($('vcDemo').hidden);
  await click('vent_preview');
  assert.equal(requests.length,1);
  $('vcLoss').value='0.08';$('vcLoss').events.input();
  $('vcPosition').value='37.5';$('vcPosition').events.input();
  $('vcBasis').value='西翼教学假设';$('vcBasis').events.input();
  assert.ok($('rtPick').disabled&&$('rtBranch').disabled);
  await click('vent_preview');
  const preview=requests.at(-1);
  assert.equal(preview.method,'live_controls');
  assert.equal(preview.mode,'preview');
  assert.deepEqual(JSON.parse(JSON.stringify(preview.changes)),[{airway_id:64,kind:'door',state:'closed',
    position:.375,resistance_ns2_m8:.08,basis:'西翼教学假设'}]);
  assert.equal(updates(),0);
  assert.equal($('vcApply').hidden,false);
  await click('vent_apply');
  assert.equal(requests.at(-1).preview_sha256,'9'.repeat(64));
  assert.equal(requests.at(-1).changes,preview.changes);
  assert.equal(updates(),1);
  assert.ok(!$('rtPick').disabled&&$('vcApply').hidden&&!$('vcRemove').hidden);
  assert.equal($('vcList').children.length,2);
  await click('vent_remove');
  assert.equal(requests.at(-1).changes[0].kind,'remove');
  await click('vent_cancel');
  assert.ok($('vcApply').hidden&&!$('vcRemove').hidden);
  await click('vent_toggle');
  assert.equal($('rtForm').hidden,false);
});

test('a changed version or edited basis invalidates a facility preview',async()=>{
  const {open,click,state,$,poll,requests}=harness(false);
  state.model.controls_available=true;
  await open();await click('vent_toggle');
  $('vcKind').value='stopping';$('vcKind').events.change();
  assert.equal($('vcState').value,'sealed');
  assert.ok($('vcLoss').disabled);
  $('vcBasis').value='初步位置';$('vcBasis').events.input();
  await click('vent_preview');
  assert.equal(requests.at(-1).changes[0].resistance_ns2_m8,0);
  $('vcBasis').value='新位置';$('vcBasis').events.input();
  assert.ok($('vcApply').hidden);
  await click('vent_preview');
  state.live_revision='4'.repeat(64);state.seq=1;
  await poll();
  assert.ok($('vcApply').hidden&&$('vcPreview').disabled);
  assert.equal($('vcBasis').value,'新位置');
  assert.match($('vcResult').textContent,/草稿已更新/);
  await click('vent_cancel');
  assert.ok(!$('rtPick').disabled);
  assert.equal(requests.filter(r=>r.mode==='apply').length,0);
});

test('west scenario is opt-in, and a fixed driver cannot receive an individual control',async()=>{
  const {open,click,state,$,requests}=harness();
  Object.assign(state.model,{controls_available:true,control_lesson:true});
  state.model.segments[0].fixed_flow_m3s=25;
  await open();await click('vent_toggle');
  assert.ok($('vcPreview').disabled&&$('vcForm').hidden);
  assert.equal(requests.length,1);
  await click('vent_demo');
  assert.deepEqual(Array.from(requests.at(-1).changes,x=>x.airway_id),[64,74,88,120]);
  assert.deepEqual(Array.from(requests.at(-1).changes,x=>x.kind),['door','stopping','regulator','curtain']);
  assert.equal(requests.at(-1).mode,'preview');
  await click('vent_cancel');
  assert.equal(requests.length,2);
});

test('lesson selection reads only, example needs a preview and check becomes stale after applying',async()=>{
  const {open,click,state,$,requests}=harness();
  Object.assign(state.model,{controls_available:true,control_lesson:true});
  await open();await click('vent_toggle');
  assert.ok(!$('vcLessons').hidden);
  await click('vent_v02');
  assert.equal(requests.at(-1).mode,'lesson');
  assert.equal(requests.at(-1).lesson,'V02');
  assert.equal($('vcScore').dataset.grade,'review');
  assert.equal($('vcGoals').children.length,1);
  assert.equal(requests.filter(x=>x.mode==='apply').length,0);
  await click('vent_example');
  assert.equal(requests.at(-1).mode,'preview');
  assert.equal(requests.at(-1).changes[0].position,.37);
  assert.ok($('vcGrade').disabled&&$('vcV01').disabled);
  await click('vent_apply');
  assert.equal($('vcScore').dataset.grade,'');
  assert.match($('vcScore').textContent,/更新/);
  assert.ok($('vcExample').hidden);
  await click('vent_grade');
  assert.equal($('vcScore').dataset.grade,'passed');
  assert.equal(requests.filter(x=>x.mode==='apply').length,1);
  assert.equal(requests.at(-1).lesson,'V02');
  await click('vent_v01');
  assert.equal(requests.at(-1).lesson,'V01');
});

test('V03 shows the native comparison and keeps a separate preview',async()=>{
  const {open,click,state,$,requests}=harness();
  Object.assign(state.model,{controls_available:true,control_lesson:true});
  await open();await click('vent_toggle');await click('vent_v03');
  assert.equal(requests.at(-1).lesson,'V03');
  assert.equal($('vcV03')['aria-pressed'],'true');
  assert.equal($('vcV02')['aria-pressed'],'false');
  assert.match($('vcGuide').textContent,/0\.08.*0\.12/);
  assert.match($('vcScore').textContent,/2\.8363 → 2\.4654/);
  assert.match($('vcScore').textContent,/当前试算/);
  await click('vent_example');
  assert.equal(requests.at(-1).mode,'preview');
  assert.match($('vcExample').textContent,/V02/);
  assert.equal(requests.at(-1).changes[0].resistance_ns2_m8,.08);
  assert.ok($('vcV03').disabled);
  await click('vent_cancel');await click('vent_v02');
  assert.ok(!/V064 存档/.test($('vcScore').textContent));
  assert.equal(requests.filter(x=>x.mode==='apply').length,0);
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
