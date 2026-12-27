/* Event-level checks for the exact workbench code. No network, WebView or npm. */
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const load=name=>readFileSync(new URL('../skills/mining-cad/scripts/'+name,import.meta.url),'utf8');
const html=load('realtime.html'),script=new vm.Script(load('desk_controls.js')+'\n'+load('desk_saved_flows.js')+'\n'+load('desk_realtime.js'));
const ref={session:'教学',revision:'a'.repeat(64)};
function harness(native=true){
  const elements=new Map(),requests=[],buttons=new Map(),window={};
  let timer,updates=0,hold,baseline;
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
    if(args.mode==='grade_flow')return {files:structuredClone(state.files),lesson:{flow_sha256:args.ticket,
      passed:true,correct:6,total:6,rows:[{label:'保存件一致',passed:true}],note:'只核对存档'}};
    if(args.mode==='export_flows')return {exported:{flow_sha256:args.ticket,airways:199,folder:'工作台导出/编号'}};
    if(['flows','mark_flow','clear_flow'].includes(args.mode)){
      const files=structuredClone(state.files);
      if(args.mode==='mark_flow')baseline={version:1,received:files.received,sha256:args.ticket};
      if(args.mode==='clear_flow')baseline=null;
      const rows=[{id:64,kind:'door',state:'closed',start:'H11',end:'H12',saved_m3s:files.received===1?2.836303:2.465397},
        {id:74,kind:'stopping',state:'sealed',start:'H13',end:'H14',saved_m3s:0},
        {id:88,kind:'regulator',state:'throttled',start:'T21',end:'J2',saved_m3s:-.478588,
         file_axis_reversed:true,file_quantity_m3s:.478588}].map(x=>({...x,trial_m3s:x.saved_m3s,delta_m3s:0}));
      const flows={head:latest.token,version:args.edition,live_revision:state.live_revision,received:files.received,
        offset:args.offset||0,next_offset:args.offset?null:12,total:199,selected:rows.find(r=>r.id===args.airway_id),
        rows,worst_id:88,control_ids:[64,74,88],reversed_count:10,sealed_count:1,max_abs_delta_m3s:6e-6,
        max_node_residual_m3s:3e-9,max_loop_residual_pa:1e-6,flow_axis:'design',file_checks_passed:true,
        status:'compared',message:'无法据此确认 F5 运行或收敛。'};
      Object.assign(flows,{reference:baseline,west_practice:true,flow_sha256:'f'.repeat(64),sha256:(files.received===1?'a':'b').repeat(64)});
      if(baseline){
        for(const r of rows)Object.assign(r,{reference_kind:r.kind,reference_state:r.state,
          reference_resistance_ns2_m8:.08,resistance_ns2_m8:files.received===1?.08:.12,
          reference_m3s:2.836303,change_m3s:r.saved_m3s-2.836303,magnitude_change_m3s:Math.abs(r.saved_m3s)-2.836303});
        flows.change={input_changes:1,fields:['风门'],threshold_m3s:1e-4,larger:161,smaller:34,
          count:195,reversals:0,max_id:64,max_abs_m3s:.370906};
      }
      if(args.edition===2)Object.assign(flows,{message:'输入不同，已隐藏。',file_checks_passed:false,status:'inputs_changed',rows:[]});
      if(hold)await hold;
      return {files,flows};
    }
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
  return {$,state,latest,requests,click,document,delay:p=>{hold=p;}, open:()=>ui.open(ref,64),poll:()=>timer(),updates:()=>updates};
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

test('F5 panel shows both axis-normalized saves, lifecycle and evidence limits',async()=>{
  const window={};new vm.Script(load('desk_f5.js')).runInNewContext({window});
  const controls={f5Task:'0',f5Observation:'unknown',f5Reason:'测试'};
  const actions=[],requests=[];
  let result,title,html,buttons,pending;
  const task={run_id:'20261228-112200-aabbccdd0000',task_sha256:'f'.repeat(64),created_utc:'2026-12-28T11:22:00Z',exists:true,
    has_reopen:true,folder:'run',reopen_as:'run/Reopen.vsm'};
  const ui=window.MineF5({$:k=>({classList:{add(){}},value:controls[k]}),btn:(k,t)=>k+' '+t,note:s=>s,field:(a,b)=>a+b,esc:String,
    txt:()=>'',tag:s=>s,option:(k,t)=>t,modal:(t,h,b)=>{title=t;html=h;buttons=b;},close:()=>{},run:(what,f)=>{pending=f();actions.push(what);},
    call:async(method,args)=>{
      requests.push({method,...args});
      if(method==='f5_recent')return {tasks:[task],steps:[],summary:{title:'风网',airways:199,cycles:20,stored_surface_m:1100,fixed:[],warnings:[]}};
      if(method==='f5_check')return result;
      if(method==='f5_accept')return {session:ref.session,no:2};
      throw Error(method);
    },state:()=>({session:{session:ref.session,revision:ref.revision,state:'clean'}}),guard(){},native:true,
    number:(n,d)=>n.toFixed(d),pathRow:n=>n,open(){},toast(){}});
  const step=async action=>{assert.ok(ui.handle(null,'f5-'+action));await pending;};
  await step('start');
  assert.match(html,/两份待核/);
  await step('recent');assert.match(html,/Reopen\.vsm/);
  result={ok:true,flows:[{id:88,file_axis_reversed:true,saved_m3s:-.4,independent_m3s:-.400001,delta_m3s:1e-6,reopened_m3s:-.4,reopen_delta_m3s:0}],
    reversed_airways:[88],save_as:'run/F5.vsm',review_sha256:'9'.repeat(64),max_delta_m3s:1e-6,observation:'unknown',
    reopen_as:task.reopen_as,reopen:{same_bytes:false,note:'两次结果一致，原生动作仍需观察。',max_delta_m3s:1e-11,tolerance_m3s:1e-5,sha256:'1'.repeat(64)}};
  await step('check');
  assert.match(html,/两份存档最大绝对差/);assert.match(html,/重开减首次/);assert.match(html,/Reopen\.vsm/);
  assert.match(buttons,/f5-accept/);
  await step('accept');
  assert.equal(requests.at(-1).review_sha256,'9'.repeat(64));
  result.reopen=null;
  await step('check');
  assert.match(html,/未提供 Reopen/);assert.ok(!html.includes('重开减首次'));
  result={ok:false,note:'两次存档差值过大'};
  await step('check');assert.ok(!buttons.includes('f5-accept'));assert.match(title,/待核对/);
});

test('the selected label and arrow clear the actual projected facility at multiple zoom levels',()=>{
  const window={};
  new vm.Script(load('desk_view.js')).runInNewContext({window});
  const View=window.MineView.View;
  const cases=[['door',.37,2.47],['regulator',.31,-.48],['stopping',.27,0],['curtain',.5,3.0]];
  for(const [kind,position,flow] of cases){
    for(const width of [345,780]){
      for(const angle of [0,.52,1.571,2.62,3.142,4.71,5.76]){
        const dx=Math.cos(angle)*.65*width,dy=Math.sin(angle)*.65*width;
        const point=t=>[width/2+(t-.5)*dx,width/2+(t-.5)*dy,0];
        const c={kind,position,point_m:point(position)};
        const r={control:c,route:'V064',airway_id:64,start_node:'A',end_node:'B',length_m:160,height_m:4.7,independent_m3s:flow};
        const obj=Object.assign(Object.create(View.prototype),{layers:{flow:true,nodes:true},pieces:[{row:r,a:point(0),b:point(1)}],
          at:p=>p,origin:[0,0,0],s:1.8,w:width,h:width,id:64});
        const rects=[],tips=[],noop=()=>{};
        const ctx={roundRect:(...box)=>rects.push(box),moveTo:(...p)=>tips.push(p),measureText:s=>({width:6*s.length}),
          beginPath:noop,fill:noop,stroke:noop,lineTo:noop,save:noop,restore:noop,arc:noop,closePath:noop,strokeText:noop,fillText:noop};
        obj.drawMine(ctx);
        assert.equal(rects.length,2);
        const [[a,b],[x,y,w,h]]=rects;
        assert.equal(a+10,c.point_m[0]);assert.equal(b+10,c.point_m[1]);
        assert.ok(x+w<a||x>a+20||y+h<b||y>b+20);
        assert.equal(tips.length,flow?1:0);
        if(flow)assert.ok(Math.hypot(tips[0][0]-a-10,tips[0][1]-b-10)>=17.9);
      }
    }
  }
});

function beginFlows(t){
  const {state,latest}=t;
  const base=state.model.segments[0];
  state.model.segments.push({...base,airway_id:74},{...base,airway_id:88});
  state.files={phase:'following',active:true,editions:2,vent_editions:[1],received:1,
    latest,last:{reads:1,sources:['ventsim'],changed:[],vent_saves:[1]}};
}
const settleFlow=()=>new Promise(setImmediate);
const flowCard=$=>$('rtFlowCard').children.map(n=>n.textContent).join(' ');

test('a saved VSM updates without a draft change, no repeated checks on idle polling',async()=>{
  const t=harness(),{open,$,state,requests,poll}=t;
  beginFlows(t);
  await open();await settleFlow();
  const reads=()=>requests.filter(r=>r.mode==='flows');
  assert.equal(reads().length,1);
  assert.deepEqual(reads()[0],{method:'live_files',...ref,live_revision:state.live_revision,edition:1,mode:'flows',airway_id:64});
  assert.match(flowCard($),/V064.*风门.*2\.836303/);
  assert.match($('rtFlowNote').textContent,/换向 10.*收敛/);
  assert.equal($('rtFlow').textContent,'0.000000 m³/s');
  await poll();await poll();
  assert.equal(reads().length,1);
  state.files.received=2;
  await poll();await settleFlow();
  assert.equal(reads().length,2);
  assert.match(flowCard($),/2\.465397/);
  await $('rtFlowNext').events.click();
  assert.equal(reads().at(-1).offset,12);
  await $('rtFlowPrev').events.click();
  assert.equal(reads().at(-1).offset,0);
  $('rtFlowFacility').events.click();await settleFlow();
  assert.match(flowCard($),/V074.*完全密闭.*0\.000000/);
  $('rtFlowWorst').events.click();await settleFlow();
  assert.match(flowCard($),/V088.*-0\.478588.*文件反向记录.*原值 0\.478588.*J2 → T21/);
  assert.equal($('rtPick').value,'88');
  $('rtFlowRows').children[1].events.click();await settleFlow();
  assert.equal($('rtPick').value,'64');
});

test('V04 ties temporary reference, grade and export to the displayed SHA',async()=>{
  const t=harness(),{open,$,state,requests,poll}=t;
  beginFlows(t);
  await open();await settleFlow();
  assert.ok($('rtGradeFlow').disabled);
  assert.ok(!$('rtSaveLesson').hidden);
  assert.ok(!$('rtMarkFlow').hidden);
  await $('rtMarkFlow').events.click();
  assert.equal(requests.at(-1).mode,'mark_flow');
  assert.equal(requests.at(-1).ticket,'a'.repeat(64));
  assert.ok(!$('rtFlowRef').hidden&&!$('rtGradeFlow').disabled);
  state.files.received=2;
  await poll();await settleFlow();
  await $('rtGradeFlow').events.click();
  assert.equal(requests.at(-1).ticket,'f'.repeat(64));
  assert.equal(requests.at(-1).mode,'grade_flow');
  assert.match($('rtSaveGrade').children[0].textContent,/6 \/ 6.*通过/);
  assert.match($('rtFlowRef').children.map(n=>n.textContent).join(' '),/0\.08 → 0\.12.*-0\.370906.*161 条.*34 条/);
  assert.match($('rtFlowRows').children[0].children[2].textContent,/较参照/);
  await $('rtExportFlow').events.click();
  assert.deepEqual(requests.at(-1),{method:'live_files',...ref,live_revision:state.live_revision,mode:'export_flows',
    edition:1,ticket:'f'.repeat(64)});
  assert.match($('rtExportNote').textContent,/199 条风路/);
  assert.equal($('rtExportBox').hidden,false);
  await $('rtClearFlow').events.click();
  assert.equal(requests.at(-1).mode,'clear_flow');
  assert.equal(requests.at(-1).ticket,'a'.repeat(64));
  assert.ok($('rtFlowRef').hidden&&$('rtGradeFlow').disabled);
  assert.match($('rtFlowRows').children[0].children[2].textContent,/试算/);
  assert.ok(!$('rtSaveGrade').children.some(n=>n.textContent?.includes('6 / 6')));
});

test('a previous request cannot paint over a later save or the newly selected airway',async()=>{
  const t=harness(),{open,$,state,poll}=t;
  beginFlows(t);
  let unhold;
  state.files.received=2;
  t.delay(new Promise(resolve=>{unhold=resolve;}));
  await open();
  assert.match(flowCard($),/正在核对/);
  t.delay(null);
  $('rtPick').events.change({target:{value:'88'}});await settleFlow();
  assert.match(flowCard($),/V088/);
  unhold();await settleFlow();
  assert.match(flowCard($),/V088/);
  for(const phase of ['saving','conflict','blocked','stopped']){
    Object.assign(state.files,{phase,active:phase!=='stopped',conflicts:[],choices:[],message:'测试'});
    await poll();
    assert.equal($('rtFlowRows').children.length,0);
    assert.ok(!/0\.47858/.test(flowCard($)));
    assert.ok(!/V088/.test($('rtStoredTitle').textContent));
  }
  assert.ok($('rtStored').hidden);
});

test('ambiguous changed groups require selection and stale inputs display no stored quantity',async()=>{
  const t=harness(),{open,$,state,requests,poll}=t;
  beginFlows(t);
  Object.assign(state.files,{received:4,vent_editions:[1,2]});
  state.files.last.vent_saves=[1,2];
  await open();
  assert.match(flowCard($),/多组/);
  assert.ok(!requests.some(x=>x.mode==='flows'));
  $('rtFlowGroup').value='2';await $('rtFlowGroup').events.change();
  assert.equal(requests.at(-1).edition,2);
  assert.match(flowCard($),/输入不同/);
  assert.ok(!/m³/.test(flowCard($)));
  assert.equal($('rtFlowRows').children.length,0);
  $('rtFlowGroup').value='';await $('rtFlowGroup').events.change();
  state.files.last.vent_saves=[1];state.files.received=5;
  await poll();await settleFlow();
  assert.equal(requests.at(-1).edition,1);
  assert.match(flowCard($),/存档 2\.465397/);
  state.files.elsewhere=true;state.files.active=false;state.files.observer=true;
  await poll();
  assert.ok($('rtStored').hidden);
  assert.ok(!flowCard($));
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
