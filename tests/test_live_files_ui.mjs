/* Event-level checks for the exact workbench code. No network, WebView or npm. */
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const load=name=>readFileSync(new URL('../skills/mining-cad/scripts/'+name,import.meta.url),'utf8');
const html=load('realtime.html'),script=new vm.Script(load('desk_controls.js')+'\n'+load('desk_saved_flows.js')+'\n'+load('desk_realtime.js'));
const ref={session:'教学',revision:'a'.repeat(64)};
function harness(native=true,overlay=false,trial=null){
  const elements=new Map(),requests=[],buttons=new Map(),window={};
  let timer,updates=0,hold,baseline;
  const $=id=>{assert.ok(elements.has(id),id);return elements.get(id);};
  class Element{
    dataset={};style={setProperty(k,v){this[k]=v;}};children=[];events={};open=false;disabled=false;hidden=false;
    offsetWidth=100;offsetHeight=20;
    matches(){return false;}
    dispatchEvent(e){this.events[e.type]?.(e);}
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
  if(trial){
    window.addEventListener=()=>{};
    for(const name of ['desk_station.js','desk_facility_map.js','desk_view.js'])
      new vm.Script(load(name)).runInNewContext({window,Event});
  }
  if(overlay)new vm.Script(load('desk_live.js')).runInNewContext({window});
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
    if(method==='live_preview'){
      if(hold)await hold;
      const model=structuredClone(state.model);
      for(const c of args.changes){
        const s=model.segments.find(v=>v.airway_id===c.airway_id);
        s[c.field]=structuredClone(c.value);
        s.vent_area_m2=s.width_m*s.height_m;
      }
      model.flow_source='independent';
      return {...ref,ok:true,preview:true,live_revision:state.live_revision,affected:[64],count:args.changes.length,model};
    }
    if(method==='live_edit'){
      for(const c of args.changes)state.model.segments.find(s=>s.airway_id===c.airway_id)[c.field]=structuredClone(c.value);
      state.seq++;state.live_revision='e'.repeat(64);
      return structuredClone({...state,same:false});
    }
    if(method==='live_guide'){
      const r=state.model.segments.find(s=>s.airway_id===args.airway_id);
      return {...args,live_revision:state.live_revision,
        mine:{available:true,node:r[args.endpoint+'_node'],count:1,same_plan:[],instruction:'核对共点',
          axes:[{airway_id:r.airway_id,end:args.endpoint}]},
        ventsim:{available:true,airway_id:r.airway_id,name:'教学',start:r.start_node,end:r.end_node,
          width_m:r.width_m,height_m:r.height_m,area_m2:r.vent_area_m2,instruction:'核对断面'}};
    }
    if(method==='live_controls'){
      if(trial){
        if(hold)await hold;
        return structuredClone(trial.exchange(args,state));
      }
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
    if(args.mode==='flow_map'&&overlay){
      const files=structuredClone(state.files);
      const m={...ref,version:1,schema:'mine-saved-flow-map/1',flow_axis:'design',live_revision:state.live_revision,
        head:latest.token,token:latest.token,received:files.received,flow_sha256:args.ticket,
        sha256:(files.received===1?'a':'b').repeat(64),reference:baseline||null,threshold_m3s:.0001,
        native_solver_verified:false,native_window_write:false,production_approval:false,
        values:state.model.segments.map(r=>[r.airway_id,r.start_node,r.end_node,
           r.airway_id===64?(files.received===1?2.836303:2.465397):r.airway_id===74?0:-.478588,baseline?2.836303:null])};
      if(overlay.delay)await overlay.delay;
      if(overlay.fault)overlay.fault(m);
      return {files,map:m};
    }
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
      if(overlay)Object.assign(flows,{token:latest.token,flow_sha256:(files.received===1?'c':'d').repeat(64)});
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
    if(args.mode==='start_sites'){
      Object.assign(latest,{sites:true,controls:[{...state.model.segments[0].control,layer:'POS_D_V64_TOKEN1'}]});
    }
    state.files={active,sites:!!latest.sites,can_resume:!active,phase:active?'following':'stopped',latest,
      last:{reads:0,sources:['draft'],changed:[]}};
    return {files:structuredClone(state.files)};
  }
  class View{
    focus(){}clear(){}fit(){}select(){}
    mine(model){
      if(!trial)return;
      trial.view=this;
      Object.assign(this,{kind:'mine',origin:[-300,250,970],w:640,h:400,model,
        pieces:model.segments.map(row=>({row}))});
    }
    at(p){return p;}
    draw(){this.station?.reserve([]);}
    followMine(model,id){
      updates++;
      if(trial)return window.MineView.View.prototype.followMine.call(this,model,id);
      return overlay?[]:[64];
    }
  }
  const flow=window.MineView?.flow||(r=>overlay?r.saved_m3s??r.independent_m3s:0);
  const ui=window.MineRealtime({$,call,View,flow,child:false,native,onBranch(){}});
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

function doorForRuler(h){
  h.state.model.controls_available=true;
  h.state.model.segments[0].control={kind:'door',state:'closed',position:.37,resistance_ns2_m8:.08,
    basis:'教学',point_m:[-175.8,350,970],label:'风门',airway_id:64};
}
test('choose an explicit positioning pair and calculate the 3D tip without writing either file',async()=>{
  const h=harness(),{open,$,click,requests,state,poll}=h;
  doorForRuler(h);
  state.files.can_review=true;
  await open();
  assert.equal($('rtSites').hidden,false);
  await click('files_start_sites');
  assert.match($('rtQuestion').textContent,/替换上组接续记录/);
  assert.equal(requests.filter(x=>x.method==='live_files').length,0);
  await click('yes');
  assert.deepEqual(requests.at(-1),{method:'live_files',...ref,live_revision:state.live_revision,
    mode:'start_sites',airway_id:64,endpoint:'start'});
  assert.ok($('rtSites').hidden&&!$('rtSiteCard').hidden);
  assert.equal($('rtSiteLabel').textContent,'POS_D_V64_TOKEN1');
  assert.equal($('rtSitePct').value,'37');
  const count=requests.length;
  $('rtSiteSlide').value='60';$('rtSiteSlide').events.input();
  const desc=$('rtSitePoint').textContent;
  assert.match(desc,/东 -139.00000.*北 350.00000.*高 970.00000/);
  assert.match(desc,/H11 量 60%，从 H12 量 40%/);
  assert.equal(requests.length,count);
  assert.equal(state.model.segments[0].control.position,.37);
  await poll();
  assert.equal($('rtSitePct').value,'60');
  $('rtSitePct').value='100';$('rtSitePct').events.input();
  assert.equal($('rtSitePoint').dataset.error,'true');
  assert.doesNotMatch($('rtSitePoint').textContent,/东/);
  $('rtSiteBack').events.click();assert.equal($('rtSitePct').value,'37');
  state.files.phase='blocked';
  await poll();assert.ok($('rtSiteCard').hidden);
  state.files.phase='following';await poll();
  assert.ok(!$('rtSiteCard').hidden);
  await click('files_toggle');assert.ok($('rtSiteCard').hidden);
});
test('the ruler flags coincident XY by level and tag and clears when the new group separates',async()=>{
  const h=harness(),{open,$,click,poll,latest}=h;
  doorForRuler(h);
  await open();await click('files_start_sites');await click('yes');
  assert.ok($('rtSiteCoincide').hidden);
  latest.token='TWO';
  latest.controls.push({...latest.controls[0],airway_id:132,point_m:[-175.8,350,810]});
  await poll();
  assert.ok(!$('rtSiteCoincide').hidden);
  assert.match($('rtSiteCoincide').textContent,/V064.*970.*V132.*810.*俯视图重叠.*POS/);
  $('rtSiteFocus').events.click();
  latest.token='THREE';latest.controls[1].point_m[0]=165;
  await poll();
  assert.ok($('rtSiteCoincide').hidden);
  assert.equal($('rtSiteCoincide').textContent,'');
});
test('the ruler and its confirmation cannot outlive the reviewed version or delegate control to another owner',async()=>{
  const h=harness(),{open,$,click,requests,state,poll}=h;
  doorForRuler(h);
  await open();await click('files_start_sites');
  state.live_revision='c'.repeat(64);state.seq++;
  await poll();assert.ok($('rtConfirm').hidden);
  await click('files_start_sites');
  state.files={elsewhere:true,observer:true,active:false,phase:'following'};
  await poll();assert.ok($('rtSites').hidden);
  if(!$('rtConfirm').hidden)await click('yes');
  assert.equal(requests.filter(x=>x.method==='live_files').length,0);
  const a=harness(false);doorForRuler(a);await a.open();assert.ok(a.$('rtSites').hidden);
  const b=harness();await b.open();assert.ok(b.$('rtSites').hidden);
});
test('a fresh positioning token resets preview, handles a sloping shaft and hides on a stale pin',async()=>{
  const h=harness(),{open,$,click,state,poll,latest}=h;
  doorForRuler(h);
  state.model.segments[0].end_m=[-235,350,870];
  await open();await click('files_start_sites');await click('yes');
  $('rtSitePct').value='44.25';$('rtSitePct').events.input();
  assert.match($('rtSitePoint').textContent,/高 925.75000/);
  latest.token='TOKEN2';latest.controls[0].position=.65;
  latest.controls[0].layer='POS_D_V64_TOKEN2';
  await poll();assert.equal($('rtSitePct').value,'65');
  assert.match($('rtSitePoint').textContent,/高 905.00000/);
  latest.live_revision='e'.repeat(64);
  await poll();assert.ok($('rtSiteCard').hidden);
  assert.equal($('rtSitePoint').textContent,'');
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

// Two parallel airways with opposite design axes and a fixed return. The view
// order differs from the API's sorted rates, so a positional join is observable.
async function facilityTrial(fault){
  const trial={exchange({mode,changes:[change]},state){
    const after={...change,label:'风门（关闭有漏风）',blocked:false,
      point_m:[-235+160*change.position,350,970],flow_m3s:2.96};
    const rates=[[64,2.96],[74,10],[88,-7.04]];
    const preview={airways:3,flow_source:'independent',control_count:1,affected_elsewhere:1,
      rows:[{airway_id:64,before:null,after,before_m3s:7.89,after_m3s:2.96,delta_m3s:-4.93}],
      largest:[{airway_id:88,before_m3s:-2.11,after_m3s:-7.04,delta_m3s:-4.93}],
      after_check:{sweeps:4,max_flow_residual_m3s:0,max_passive_cycle_residual_pa:1e-8}};
    const common={...ref,ok:true,preview,preview_sha256:'8'.repeat(64),
      native_solver_verified:false,production_approval:false};
    if(mode==='preview'){
      const packet={...common,seq:state.seq,live_revision:state.live_revision,applied:false,
        trial_map:{rates,controls:[structuredClone(after)]}};
      fault?.(packet);
      return packet;
    }
    assert.equal(mode,'apply');
    Object.assign(state,{seq:1,dirty:true,fields:1,can_undo:true,invalidates_saved:true,
      affected:[64],live_revision:'d'.repeat(64)});
    state.model.flow_source='independent';
    state.model.segments[0].control=after;
    const flows=new Map(rates);
    for(const r of state.model.segments){
      r.saved_m3s=null;
      r.independent_m3s=flows.get(r.airway_id);
    }
    return {...common,...state,same:false,applied:true};
  }};
  const h=harness(false,false,trial),{state,$,open,click}=h;
  Object.assign(state,{dirty:false,airways:3,nodes:2,fields:0});
  Object.assign(state.model,{flow_source:'saved',controls_available:true});
  const r=state.model.segments[0];
  Object.assign(r,{saved_m3s:7.89,shape:'rectangle',u_axis:[0,1,0],v_axis:[0,0,1],
    section_xy_mm:[[-2600,0],[2600,0],[2600,4700],[-2600,4700]]});
  const other={...r,airway_id:88,start_node:r.end_node,end_node:r.start_node,
    start_m:r.end_m,end_m:r.start_m,saved_m3s:-2.11};
  state.model.segments.push(other,{...other,airway_id:74,role:'external',fixed_flow_m3s:10,saved_m3s:10});
  await open();await click('vent_toggle');
  $('vcLoss').value='0.08';$('vcLoss').events.input();
  $('vcBasis').value='教学';$('vcBasis').events.input();
  return {...h,view:trial.view};
}

test('a full facility preview repaints signed flows and the station without changing the published model',async()=>{
  const {click,$,view,poll,requests,state}=await facilityTrial();
  const original=view.model,before=structuredClone(original);
  await click('vent_preview');await poll();
  assert.equal($('rtFlow').textContent,'2.960000 m³/s');
  assert.match($('rtSource').textContent,/试算.*待应用.*风门/);
  assert.match($('rtImpact').textContent,/尚未应用/);
  assert.equal($('rtView').dataset.preview,'true');
  assert.ok($('rtBranch').disabled&&!$('vcApply').disabled&&!$('vcApply').hidden);
  assert.equal($('vcPin').hidden,false);
  assert.match($('vcPinText').textContent,/试算风门.*50%/);
  assert.deepEqual([...view.trialControls],[64]);
  assert.deepEqual(view.pieces.map(p=>p.row.independent_m3s),[2.96,-7.04,10]);
  assert.ok(view.pieces.every(p=>p.row.saved_m3s===null));
  assert.deepEqual(view.pieces[0].row.control.point_m,[-155,350,970]);
  assert.deepEqual(original,before);
  assert.deepEqual(state.model,before);
  assert.ok(requests.every(r=>r.method==='live_state'||r.mode==='preview'));
});

test('moving the station retracts the entire trial and cancelling restores the published readout',async()=>{
  const {click,$,view,requests}=await facilityTrial();
  const original=view.model;
  await click('vent_preview');
  $('vcTrack').value='37';$('vcTrack').events.input();
  assert.equal($('vcPosition').value,'37');
  assert.match($('vcPoint').textContent,/-175\.8/);
  assert.match($('vcPinText').textContent,/拟设.*37%/);
  assert.ok($('vcApply').hidden&&$('vcResult').hidden);
  assert.equal(view.trialControls,null);
  assert.equal(view.model,original);
  assert.equal($('rtFlow').textContent,'7.890000 m³/s');
  assert.doesNotMatch($('rtSource').textContent,/试算/);
  await click('vent_preview');
  assert.deepEqual(view.pieces[0].row.control.point_m,[-175.8,350,970]);
  await click('vent_cancel');
  assert.equal(view.model,original);
  assert.deepEqual(view.pieces.map(p=>p.row.saved_m3s),[7.89,-2.11,10]);
  assert.ok(view.pieces.every(p=>!p.row.control));
  assert.equal($('rtSource').textContent,'发布版存档');
  assert.equal($('rtStrip').dataset.preview,'false');
  assert.equal($('rtView').dataset.preview,'false');
  assert.ok(!requests.some(r=>r.mode==='apply'));
});

test('applying a facility replaces the trial with the independent draft and unlocks branching',async()=>{
  const {click,$,view,requests,poll}=await facilityTrial();
  await click('vent_preview');
  const preview=requests.at(-1),temporary=view.model;
  await click('vent_apply');
  assert.deepEqual(requests.at(-1),{...preview,mode:'apply',preview_sha256:'8'.repeat(64)});
  await poll();
  assert.notEqual(view.model,temporary);
  assert.equal(view.trialControls,null);
  assert.equal($('rtView').dataset.preview,'false');
  assert.equal($('rtFlow').textContent,'2.960000 m³/s');
  assert.match($('rtSource').textContent,/工作台独立计算.*风门/);
  assert.match($('rtHint').textContent,/存档风量暂不适用/);
  assert.match($('vcPinText').textContent,/现有风门/);
  assert.ok($('vcApply').hidden&&!$('rtBranch').disabled&&!$('rtUndo').disabled);
  assert.ok(!requests.some(r=>r.method==='live_publish'));
});

test('a partial network or preview for a different scheme or request cannot paint or enable apply',async()=>{
  // Keep the summary and trial map mutually consistent. Only the request can
  // distinguish a different simulation made against the same revision.
  function replaceControl(p,values){
    Object.assign(p.preview.rows[0].after,values);
    Object.assign(p.trial_map.controls[0],values);
  }
  const faults={
    partial:p=>p.trial_map.rates.pop(),
    revision:p=>{p.revision='c'.repeat(64);},
    airway:p=>{
      replaceControl(p,{airway_id:88,flow_m3s:-1});
      Object.assign(p.preview.rows[0],{airway_id:88,before_m3s:-2.11,after_m3s:-1,delta_m3s:1.11});
      p.preview.largest=[{airway_id:64,before_m3s:7.89,after_m3s:9,delta_m3s:1.11}];
      p.trial_map.rates=[[64,9],[74,10],[88,-1]];
    },
    kind:p=>replaceControl(p,{kind:'regulator',state:'throttled',label:'调节风窗（调节中）'}),
    station:p=>replaceControl(p,{position:.37,point_m:[-175.8,350,970]}),
    resistance:p=>replaceControl(p,{resistance_ns2_m8:.12}),
    basis:p=>replaceControl(p,{basis:'另一工况'})
  };
  for(const [name,fault] of Object.entries(faults)){
    const {click,$,view,updates}=await facilityTrial(fault);
    await click('vent_preview');
    assert.equal($('rtFlash').dataset.error,'true',name);
    assert.match($('rtFlash').textContent,/不匹配|不符/);
    assert.equal(updates(),0);
    assert.equal(view.model.flow_source,'saved');
    assert.equal($('rtFlow').textContent,'7.890000 m³/s');
    assert.ok($('vcApply').hidden&&$('vcApply').disabled&&$('vcResult').hidden,name);
  }
});

test('a delayed facility reply for a newer draft cannot repaint the old network',async()=>{
  const {click,$,view,state,delay,poll,updates}=await facilityTrial();
  let release;
  delay(new Promise(resolve=>{release=resolve;}));
  await click('vent_preview');
  assert.ok($('vcPreview').disabled&&$('vcApply').hidden);
  Object.assign(state,{seq:1,live_revision:'f'.repeat(64),dirty:true,fields:1,invalidates_saved:true});
  state.model.flow_source='independent';
  for(const [i,r] of state.model.segments.entries()){
    r.saved_m3s=null;
    r.independent_m3s=[6.25,-3.75,10][i];
  }
  release();await new Promise(setImmediate);
  assert.match($('rtFlash').textContent,/重新预览/);
  assert.equal(updates(),0);
  await poll();
  assert.ok($('vcApply').hidden&&$('vcPreview').disabled);
  assert.equal($('rtFlow').textContent,'6.250000 m³/s');
  assert.match($('rtSource').textContent,/已过期/);
  assert.equal(view.trialControls,null);
  assert.ok(!view.pieces[0].row.control);
  await click('vent_cancel');
  assert.equal($('rtFlow').textContent,'6.250000 m³/s');
  assert.match($('rtSource').textContent,/工作台独立计算/);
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

test('cancelling a facility edit keeps the remote easting when changing only elevation',async()=>{
  const {open,click,state,$,poll,requests}=harness();
  state.model.controls_available=true;
  await open();await click('vent_toggle');
  $('vcPosition').value='35';$('vcPosition').events.input();
  const latest='c'.repeat(64);
  state.seq++;state.live_revision=latest;
  state.model.segments[0].start_m[0]=-233;
  await poll();
  assert.equal($('vcPosition').value,'35');
  await click('vent_cancel');await click('vent_toggle');await poll();
  assert.equal($('rtForm').hidden,false);
  assert.equal($('rtSE').valueAsNumber,-233);
  $('rtSZ').value='974';$('rtForm').events.input();
  await click('edit');
  assert.deepEqual(structuredClone(requests.filter(r=>r.method==='live_edit')),[
    {method:'live_edit',...ref,live_revision:latest,changes:[{airway_id:64,field:'start_m',value:[-233,350,974]}]}
  ]);
});

test('cancelling a facility edit refreshes the open native checklist without a revision change',async()=>{
  const {open,click,state,$,requests}=harness();
  state.model.controls_available=true;
  await open();await click('vent_toggle');
  $('vcPosition').value='35';$('vcPosition').events.input();
  $('rtEndpoint').value='end';$('rtGuide').open=true;await $('rtGuide').events.toggle();
  assert.equal(requests.some(r=>r.method==='live_guide'),false);
  await click('vent_cancel');
  assert.deepEqual(requests.filter(r=>r.method==='live_guide'),[
    {method:'live_guide',...ref,live_revision:state.live_revision,airway_id:64,endpoint:'end'}
  ]);
  assert.equal($('rtGuideBody').dataset.ready,'64');
  assert.match($('rtGuideBody').children[0].textContent,/H12/);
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
  assert.match($('rtFlowNote').textContent,/文件首尾调换 10.*收敛/);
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

function mapHarness(){
  const gate={},t=harness(true,gate);
  beginFlows(t);
  t.latest.token='0123456789AB';
  t.state.model.live_revision=t.state.live_revision;
  t.state.model.flow_source='independent';
  for(const s of t.state.model.segments)s.independent_m3s=s.airway_id===64?2.836299:0;
  return {...t,gate};
}

test('one overlay per saving event and no writes or redraws on idle polls',async()=>{
  const {open,$,state,requests,poll,updates}=mapHarness();
  await open();await settleFlow();
  assert.equal($('rtView').dataset.received,'1');
  assert.match($('rtFlow').textContent,/2\.836303/);
  const count=updates();
  await poll();await poll();await $('rtFlowNext').events.click();await settleFlow();
  assert.equal(updates(),count);
  state.files.received=2;
  await poll();await settleFlow();
  assert.equal($('rtView').dataset.received,'2');
  assert.match($('rtFlow').textContent,/2\.465397/);
  assert.equal(requests.filter(r=>r.mode==='flow_map').length,2);
  assert.equal(state.model.segments[0].saved_m3s,undefined);
  assert.ok(requests.every(r=>r.method==='live_state'||['flows','flow_map'].includes(r.mode)));
});

test('late flow overlay cannot repaint after disable, lock or a new save',async()=>{
  for(const why of ['disable','lock','new']){
    const {open,$,gate,state,poll}=mapHarness();
    let finish;
    gate.delay=new Promise(r=>{finish=r;});
    await open();await settleFlow();
    assert.doesNotMatch($('rtSource').textContent,/VSM/);
    gate.delay=null;
    if(why==='disable')$('rtMapEnabled').events.click();
    else{
      if(why==='lock')state.files.phase='waiting';
      else state.files.received=2;
      await poll();await settleFlow();
    }
    finish();await settleFlow();
    if(why==='new'){
      assert.equal($('rtView').dataset.received,'2');
      assert.match($('rtFlow').textContent,/2\.465397/);
    }else{
      assert.equal($('rtView').dataset.received,'');
      assert.match($('rtFlow').textContent,/2\.836299/);
    }
  }
});
test('reject wrong map pins, stale reference and failed solver before drawing',async()=>{
  for(const fault of [m=>{m.version++;},m=>{m.reference={sha256:'x'};},m=>{m.head=m.token='ABCDEF123456';},
     m=>{m.values[0][2]='NEW';},m=>{m.native_solver_verified=true;},m=>{m.received++;}]){
    const {open,$,gate}=mapHarness();
    gate.fault=fault;
    await open();await settleFlow();
    assert.equal($('rtView').dataset.received,'');
    assert.equal($('rtMapState').dataset.alert,'true');
    assert.match($('rtFlow').textContent,/2\.836299/);
  }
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

// These are replayed with no commercial software, I/O, or solver mock on the view path.
function demoOverlay(){
  const scope={window:{}};
  new vm.Script(load('desk_live.js')).runInNewContext(scope);
  const api=scope.window.MineLive;
  const ids=Array.from({length:196},(_,i)=>i+1).concat([239,240,241]);
  const h=c=>c.repeat(64),group='398A2F1D00B5';
  const publisher={session:'西翼',example:'yunxiu_air',kind:'network',teaching:true,revision:h('a'),
    no:2,source_sha256:h('3'),state:'clean',pending:[],components:{ventsim:true}};
  const model={kind:'network',teaching:true,live_revision:h('b'),flow_source:'independent',
    segments:ids.map(i=>({airway_id:i,start_node:'A'+i,end_node:'B'+i,start_m:[0,i,100],end_m:[50,i,100],
      width_m:5,height_m:4,length_m:50,k_kg_m3:.018,independent_m3s:i===74?0:i===88?-.478589:2.465397,saved_m3s:null,
      control:i===74?{kind:'stopping',state:'sealed',position:.45,resistance_ns2_m8:0,basis:'测试'}:null}))};
  const live={...publisher,seq:1,dirty:true,live_revision:model.live_revision,files:{active:true,phase:'following',
    latest:{token:'112233445566',version:2,live_revision:model.live_revision},received:2,vent_editions:[1]}};
  const map={schema:'mine-saved-flow-map/1',flow_axis:'design',live_revision:live.live_revision,
    session:live.session,revision:live.revision,head:live.files.latest.token,token:group,received:2,
    version:1,flow_sha256:h('c'),sha256:h('d'),reference:{version:1,token:group,received:1,sha256:h('e')},
    values:ids.map(i=>[i,'A'+i,'B'+i,i===74?0:i===88?-.478588:2.465396,i===74?0:i===88?-.481793:2.836303]),
    threshold_m3s:.0001,native_window_write:false,native_solver_verified:false,production_approval:false};
  const show=(overlay=map)=>api.draft(publisher,88,live,model,overlay);
  return {api,map,live,model,publisher,show};
}
test('saved flow drawn on 196 physical entries preserves all 199 inputs and draft isolation',()=>{
  const {api,map,model,show}=demoOverlay();
  const old=JSON.stringify(model),base=show(null),a=show();
  assert.equal(base.flow,-.478589);
  assert.equal(a.flow,-.478588);
  assert.equal(a.rows[87].reference,-.481793);
  assert.equal(a.rows[73].saved,0);
  assert.equal(a.rows.length,196);
  assert.equal(a.canTest,false);
  assert.equal(a.editor.reference,1);
  assert.equal(a.editor.referenceHash,map.reference.sha256);
  assert.equal(JSON.stringify(model),old);
  assert.equal(api.inspectDraft(base,a).readings,true);
  assert.equal(api.inspectDraft(a,show()).same,true);
  assert.equal(api.inspectDraft(a,show(null)).advanced,true);
  assert.equal(api.delta(base,a).geometry.length,0);
  assert.equal(api.delta(base,a).accepted,196);
  assert.equal(api.delta(a,base).reset,196);
  assert.equal(map.values.length,199);
});
test('same draft and same wind values refresh when a different save or reference arrives',()=>{
  const {api,map,live,show}=demoOverlay();
  const one=show();
  map.received=live.files.received=3;
  map.flow_sha256='8'.repeat(64);
  const two=show();
  assert.equal(api.inspectDraft(one,two).advanced,true);
  assert.equal(api.inspectDraft(two,one).issue!=null,true);
  map.reference=null;
  for(const v of map.values)v[4]=null;
  map.flow_sha256='7'.repeat(64);
  const clear=show();
  assert.equal(clear.editor.reference,null);
  assert.equal(clear.editor.referenceHash,'');
  assert.equal(api.inspectDraft(two,clear).readings,true);
  assert.equal(clear.rows[87].reference,null);
});
test('malformed edition lists or inconsistent reference tokens cannot colour a view',()=>{
  for(const edit of [f=>{f.vent_editions='1';}, f=>{delete f.latest.version;},f=>{f.latest.version=2.5;},
    f=>{f.latest.version='2';},f=>{f.vent_editions=[2];},f=>{f.latest.version=1;}]){
    const {live,show}=demoOverlay();
    edit(live.files);
    assert.throws(()=>show(),/版本/);
  }
  for(const edit of [m=>{m.native_window_write=true;},m=>{m.reference.token='AACCDD112233';},
    m=>{delete m.native_window_write;},m=>{m.reference.version=3;},m=>{m.reference.version=2;}]){
    const {map,live,show}=demoOverlay();
    live.files.vent_editions=[1,2,3];
    edit(map);
    assert.throws(()=>show(),/版本/);
  }
});
test('rejected map cannot cross a project, edition, group or solver boundary',()=>{
  const {map,show}=demoOverlay();
  for(const edit of [{version:2},{token:'not a token'},{head:'FE6543210BA0'},{received:0},{received:1},{session:'其他'},
      {revision:'0'.repeat(64)},{live_revision:'0'.repeat(64)},{native_solver_verified:true},
      {production_approval:true},{threshold_m3s:1e-9},{flow_sha256:'missing'},{schema:'other'},{flow_axis:'file'},
      {reference:null},{reference:{...map.reference,received:3}},{reference:{...map.reference,sha256:''}}]){
    assert.throws(()=>show({...map,...edit}),/存档|风量/);
  }
  for(const state of [{active:false},{phase:'blocked'},{phase:'conflict'},{phase:'saving'},{observer:true},
                      {vent_editions:[]},{latest:null}]){
    const other=demoOverlay();
    Object.assign(other.live.files,state);
    assert.throws(()=>other.show(),/存档/);
  }
});
test('one bad direction, seal, duplicate, partial or non-finite record blocks the entire saved layer',()=>{
  for(const corrupt of [x=>x.pop(),x=>x[82]=x[58],x=>x[73][3]=.01,
      x=>x[87][1]='T21',x=>x[197][4]=NaN,x=>x[11][3]='1.2',x=>x[23][0]=240,
      x=>x[0][3]=Infinity,x=>x[10].pop(),x=>x[18]=null]){
    const {map,model,show}=demoOverlay();
    corrupt(map.values);
    assert.throws(()=>show(),/存档|风量|密闭/);
    assert.ok(model.segments.every(r=>r.saved_m3s===null));
  }
});
test('adding live readings cannot make an old accepted save valid on a dirty draft',()=>{
  const {model,show}=demoOverlay();
  model.flow_source='saved';
  for(const row of model.segments)row.saved_m3s=row.independent_m3s;
  assert.throws(()=>show(),/草稿来源/);
  assert.throws(()=>show(null),/草稿来源/);
});

test('the four live panes share one selection, and conflicts stay visible outside the connection pane',async()=>{
  const {open,click,$,state,poll}=harness();
  state.model.controls_available=true;
  await open();
  assert.equal($('rtModeAxis')['aria-pressed'],'true');
  assert.ok($('rtSolidPanel').hidden&&$('rtFilePanel').hidden);
  await click('pane_status');
  assert.ok(!$('rtSolidPanel').hidden&&!$('rtFilePanel').hidden&&$('rtEditPanel').hidden);
  await click('pane_guide');
  assert.ok(!$('rtCheckPanel').hidden&&$('rtGuide').open);
  await click('vent_toggle');
  assert.ok(!$('rtVent').hidden&&$('rtForm').hidden&&$('rtCheckPanel').hidden);
  await click('pane_geometry');
  assert.ok(!$('rtForm').hidden&&!$('rtEditPanel').hidden);
  state.solidcraft={phase:'paused',note:'朝向已变化'};
  await poll();
  assert.equal($('rtModeLink').dataset.alert,'true');
  assert.equal($('rtParamLabel').textContent,'已暂停');
  assert.equal($('rtPick').value,'64');
  await click('pane_link');
  assert.match($('rtInfo').textContent,/朝向/);
});

test('a shared draft preview compares without writes, and typing another digit cancels it',async()=>{
  const {open,click,$,state,requests,poll}=harness();
  await open();
  const before=structuredClone(state);
  $('rtH').value='5';$('rtForm').events.input();
  assert.ok($('rtModeLink').disabled);
  await click('preview_geometry');
  assert.equal($('rtView').dataset.preview,'true');
  assert.match($('rtAttr').textContent,/26\.00 m²/);
  assert.match($('rtSource').textContent,/预览/);
  assert.match($('rtPreviewSummary').textContent,/V064/);
  await poll();
  assert.equal($('rtView').dataset.preview,'true');
  await click('preview_geometry');
  assert.equal($('rtView').dataset.preview,'false');
  assert.match($('rtAttr').textContent,/24\.44 m²/);
  assert.equal($('rtH').value,'5');
  await click('preview_geometry');
  assert.equal(requests.filter(r=>r.method==='live_preview').length,1);
  $('rtH').value='5.1';$('rtForm').events.input();
  assert.equal($('rtView').dataset.preview,'false');
  assert.ok($('rtPreviewSummary').hidden);
  await click('revert');
  assert.equal($('rtH').valueAsNumber,4.7);
  assert.deepEqual(state,before);
  assert.ok(!requests.some(r=>r.method==='live_edit'));
});

test('a changed remote draft invalidates a preview without submitting the local inputs',async()=>{
  const {open,click,$,state,requests,poll}=harness();
  await open();
  $('rtH').value='5';$('rtForm').events.input();await click('preview_geometry');
  state.live_revision='d'.repeat(64);state.seq++;
  state.model.segments[0].height_m=5.5;
  await poll();
  assert.equal($('rtView').dataset.preview,'false');
  assert.equal($('rtH').value,'5');
  assert.ok($('rtPreview').disabled&&$('rtApply').disabled);
  await click('revert');
  assert.equal($('rtH').valueAsNumber,5.5);
  assert.ok(!requests.some(r=>r.method==='live_edit'));
});

test('a delayed preview rejects a reply carrying a different draft revision',async()=>{
  const {open,click,$,state,delay}=harness();
  await open();
  let release;
  delay(new Promise(r=>release=r));
  $('rtW').value='6';$('rtForm').events.input();
  await click('preview_geometry');
  state.live_revision='9'.repeat(64);
  release();await new Promise(setImmediate);
  assert.equal($('rtView').dataset.preview,'false');
  assert.match($('rtFlash').textContent,/重新预览/);
});

test('network impact can locate a different airway while keeping the edit target, then restore the camera',async()=>{
  const {click,$,view,poll,requests}=await facilityTrial(p=>{
    p.trial_map.baseline=[[74,10],[88,-2.11],[64,7.89]];
  });
  let focused=null,location=null;
  view.bookmark=()=>({mode:'east',s:3});
  view.recall=pos=>{location=pos;};
  view.focus=(follow,airway)=>{focused=airway;};
  await click('vent_preview');
  assert.ok(!$('riToggle').hidden&&$('riPanel').hidden);
  await click('impact');
  assert.equal($('riPick').children.length,3);
  assert.equal($('riNear').textContent,'近似不变 1');
  assert.equal($('riGain').textContent,'增风 1');
  assert.equal($('riLoss').textContent,'减风 1');
  assert.ok($('riReverse').disabled);
  await click('impact_gain');await click('impact_locate');
  assert.equal(focused,88);
  assert.equal(view.shade.muted.size,2);
  assert.equal($('riPick').value,'88');
  assert.match($('riLabel').textContent,/V088 增风/);
  assert.equal($('riPair').textContent,'-2.11 → -7.04 m³/s');
  assert.equal($('riDelta').textContent,'大小变化 +4.93 m³/s');
  assert.equal($('riDirection').textContent,'风向 H11 → H12');
  await poll();
  assert.equal($('rtBadge').textContent,'V064');
  assert.equal(view.impactId,88);
  assert.equal($('rtPick').value,'64');
  await click('impact');
  assert.deepEqual(location,{mode:'east',s:3});
  assert.equal(view.shade,null);assert.equal(view.impactId,null);
  await click('impact');await click('impact_next');
  $('vcTrack').value='39';$('vcTrack').events.input();
  assert.ok($('riPanel').hidden&&$('riToggle').hidden);
  assert.equal(view.impactId,null);assert.equal(view.shade,null);
  assert.ok(!requests.some(r=>r.mode==='apply'));
});
test('a partial or stale baseline never supplies a comparison, and a successful edit clears it',async()=>{
  for(const fault of [
    p=>p.trial_map.baseline=[[64,7.89],[88,-2.11]],
    p=>p.trial_map.baseline=[[64,5],[88,-2.11],[74,10]],
    p=>p.trial_map.baseline=[[64,7.89],[88,2.11],[74,10]]]){
    const {click,$}=await facilityTrial(fault);
    await click('vent_preview');
    assert.ok($('riToggle').hidden&&$('vcApply').hidden);
    assert.match($('rtFlash').textContent,/不匹配/);
  }
  const h=await facilityTrial();
  await h.click('vent_preview');
  assert.ok(h.$('riToggle').hidden&&!h.$('vcApply').hidden);
  const {click,$,view,requests}=await facilityTrial(p=>{p.trial_map.baseline=[[64,7.89],[88,-2.11],[74,10]];});
  await click('vent_preview');await click('impact');await click('impact_gain');
  await click('vent_apply');
  assert.equal(view.shade,null);assert.equal(view.impactId,null);
  assert.ok($('riToggle').hidden&&$('riPanel').hidden);
  assert.equal(requests.at(-1).changes[0].airway_id,64);
  assert.equal($('rtPick').value,'64');
});
