'use strict';
// Passive controls use the same revision, stale-write guard and undo stack as geometry.
window.MineFacilities=function({$,box,call,el,tag,select,focus,onChange}){
  const panel=box.querySelector('.rt-panel');
  const door=el('select',''),doorLabel=el('label','门型（仅标注，不改变风阻）');
  const types={unknown:'门型待核',ordinary:'普通风门',automatic:'自动风门',regulating:'调节风门'};
  door.id='vcDoorType';
  for(const [k,t] of Object.entries(types))door.append(new Option(t,k));
  doorLabel.style.gridColumn='1 / -1';doorLabel.append(door);
  const anchor=$('vcState').parentElement;
  if(anchor)anchor.after(doorLabel);else $('vcForm').append(doorLabel);
  const paintControls=window.MineWindControls?.editor?.($);
  const names={door:'风门',stopping:'密闭',regulator:'调节风窗',curtain:'风帘'};
  const name=c=>c.kind!=='door'?names[c.kind]:window.MineView?.doorName?.(c.door_type)||
    (Object.hasOwn(types,c.door_type)?types[c.door_type]:'风门 · 门型待核');
  const state={door:{closed:'关闭有漏风',open:'开启'},stopping:{sealed:'完全密闭',leaky:'有漏风'},
    regulator:{throttled:'调节中',open:'全开'},curtain:{lowered:'放下',raised:'掀起'}};
  const mark={door:['门','#fbb13f'],stopping:['密','#f35e5c'],regulator:['窗','#35b5fc'],curtain:['帘','#b595ff']};
  const enabled=s=>['closed','leaky','throttled','lowered'].includes(s);
  const num=x=>Number.isFinite(x)?Number(x.toFixed(5)).toString():'待算';
  function caption(c){
    return c?(name(c)+'（'+state[c.kind][c.state]+'） · '+num(c.position*100)+'%'+
              (enabled(c.state)?' · R '+c.resistance_ns2_m8:'')+' · '+c.basis):'无设施';
  }
  let on=false,row,model,head,editing,preview,locked=false,kept='';
  // Local alternatives are scoped to one selected airway and draft revision.
  // The station belongs to the airway; never copy resistance between kinds.
  const alternatives=new Map();
  let formKind='',baseline='',generation=0;
  function forget(){
    alternatives.clear();formKind=baseline=kept='';
  }
  function signature(){
    const scalar=id=>{
      const f=$(id);
      return f.validity?.badInput?'invalid':f.value===''?'':f.valueAsNumber;
    };
    return JSON.stringify([$('vcKind').value,$('vcState').value,scalar('vcPosition'),
      scalar('vcLoss'),$('vcBasis').value.trim(),formKind==='door'?door.value:null]);
  }
  let lesson=null,graded=null;
  function lessonBox(){
    $('vcLessons').hidden=!model.control_lesson;
    for(const id of ['V01','V02','V03'])
      $('vc'+id).setAttribute('aria-pressed',String(lesson?.id===id));
    $('vcGrade').hidden=!lesson;
    const score=$('vcScore'),goals=$('vcGoals');
    goals.replaceChildren();score.hidden=!lesson;
    score.dataset.exercise=lesson?.id||'';
    score.dataset.grade=lesson&&graded===head?(lesson.passed?'passed':'review'):'';
    $('vcExample').textContent=lesson?.id==='V03'?'预览 V02 八态起点':'预览整题布置';
    $('vcExample').hidden=!lesson||graded!==head||model.segments.some(x=>x.control);
    if(!lesson){
      $('vcGuide').textContent='在西翼调坡加宽教学风网选题。按要求逐段布置，点「核对本题」读取草稿。';
      return;
    }
    const active=graded===head,l=lesson;
    $('vcGuide').textContent=l.id==='V03'
      ?'保持 V02 的八处布置，仅将 V064 风门的附加风阻从 0.08 改为 0.12。对照原生存档，本次不执行 F5。'
      :'点目标定位。按设计方向填位置和附加风阻，注明教学假设。核对使用本题原生存档，本次不执行 F5。';
    score.textContent=active?(l.id+' · '+(l.passed?'通过':'待核对')+'　'+l.correct+'/'+l.total+' 处符合\n'+
      l.airways+' 条风路最大差 '+Number(l.max_delta_m3s.toPrecision(4))+' m³/s'+
      (l.extra.length?' · 额外布置 '+l.extra.map(tag).join('、'):'')):'草稿已更新，点「核对本题」重新检查。';
    if(active&&l.id==='V03'&&l.compare){
      const c=l.compare;
      score.textContent+='\nV064 存档 '+num(c.before_m3s)+' → '+num(c.reference_m3s)+' m³/s'+
        '\n当前试算 '+num(c.current_m3s)+' m³/s';
    }
    for(const v of l.rows){
      const c=v.target,b=el('button','');
      b.type='button';
      b.setAttribute('aria-current',String(v.airway_id===row.airway_id));
      b.append(el('span',tag(v.airway_id)+'　'+v.label),
        el('small',num(c.position*100)+'% · '+(c.state==='sealed'?'阻断':'R '+c.resistance_ns2_m8)+
          (active?'　'+(v.issues.join('、')||'符合'):'')));
      b.addEventListener('click',()=>{
        if(locked||editing)return;
        select(v.airway_id);focus();
        $('vcSelection').scrollIntoView?.({block:'nearest'});
      });
      goals.append(b);
    }
    const activeGoal=Array.from(goals.children).find(b=>b.getAttribute?.('aria-current')==='true');
    if(activeGoal)goals.scrollTop=Math.max(0,activeGoal.offsetTop-(goals.clientHeight-activeGoal.offsetHeight)/2);
  }
  const has=()=>!!row&&row.role!=='external'&&row.fixed_flow_m3s==null;
  function buttons(){
    $('vcActions').hidden=!editing;
    const cancel=preview?'取消预览':'取消输入';
    if(on&&row&&has())$('vcSelection').textContent=(editing?'原稿 · ':'')+
      (row.control?caption(row.control):'未布置 · 从 '+row.start_node+' 向 '+row.end_node+' 量取')+
      (editing?'\n点「'+cancel+'」可切换风路。':'');
    $('vcChoices').hidden=!has()||!!preview||!!editing&&editing!==head;
    $('vcFooter').hidden=$('vcActions').hidden&&$('vcChoices').hidden;
    $('vcApply').hidden=!preview;
    $('vcApply').disabled=locked||!preview||editing!==head;
    $('vcPreview').disabled=locked||!has()||!!editing&&editing!==head;
    $('vcRemove').disabled=locked||!!editing;
    $('vcDemo').disabled=locked||!!editing;
    for(const b of [$('vcV01'),$('vcV02'),$('vcV03'),$('vcGrade'),$('vcExample'),...$('vcGoals').children])
      b.disabled=locked||!!editing;
    $('vcForm').inert=locked||!!editing&&editing!==head;
    door.disabled=doorLabel.hidden||$('vcForm').inert;
    if(on&&has())paintControls?.(row,!!editing,!!editing&&editing!==head,preview?.changes);
    $('vcCancel').textContent=cancel;
    const title=$('vcList').children[0];
    if(title)title.textContent='已布置 '+($('vcList').children.length-1)+' 处 · '+
      (editing?'点「'+cancel+'」可切换风路':'点击定位');
    for(const b of $('vcList').children)b.disabled=locked||!!editing;
  }
  function invalidate(){
    generation++;
    preview=null;$('vcResult').hidden=true;
    $('vcResult').replaceChildren();
  }
  function change(){
    if(!on||locked||!has()||editing&&editing!==head)return;
    editing=signature()===baseline?null:head;
    invalidate();buttons();onChange();
  }
  function resistance(){
    const s=$('vcState').value,input=$('vcLoss'),use=enabled(s);
    if(input.disabled&&!use)input.value='0';
    if(input.disabled&&use)input.value=kept;
    if(!input.disabled&&!use){kept=input.value;input.value='0';}
    input.disabled=!use;
    $('vcHelp').textContent=s==='sealed'?'该段按零通流约束计算。若切断其他节点的通路，试算会停止。':
      use?'填写双向等效附加风阻。调节风窗仅模拟当前开度的阻力。':'该状态不附加风阻，保留井巷摩擦损失。';
  }
  function states(value){
    const opts=state[$('vcKind').value];
    doorLabel.hidden=$('vcKind').value!=='door';
    $('vcState').replaceChildren(...Object.entries(opts).map(([k,t])=>new Option(t,k)));
    $('vcState').value=value||Object.keys(opts)[0];resistance();
  }
  $('vcKind').addEventListener('change',()=>{
    const next=$('vcKind').value;
    if(!on||locked||!has()||editing&&editing!==head||next===formKind||!Object.hasOwn(state,next))return;
    const loss=$('vcLoss'),basis=$('vcBasis'),saved=alternatives.get(next);
    alternatives.set(formKind,{state:$('vcState').value,loss:loss.disabled?kept:loss.value,basis:basis.value,type:door.value});
    formKind=next;kept='';loss.disabled=false;
    door.value=saved?.type||'unknown';
    loss.value=saved?.loss??'';basis.value=saved?.basis??'';
    states(saved?.state);change();
  });
  $('vcState').addEventListener('change',()=>{resistance();change();});
  door.addEventListener('change',change);
  for(const k of ['vcPosition','vcLoss','vcBasis'])$(k).addEventListener('input',change);
  function display(){
    $('rtVent').hidden=!on;$('rtForm').hidden=on;
    panel.dataset.mode=on?'vent':'geometry';
    const toggle=$('rtVentMode');
    toggle.dataset.on=String(on);toggle.setAttribute('aria-pressed',String(on));
    if(!model||!row){toggle.hidden=true;return;}
    const list=model.segments.filter(v=>v.control);
    toggle.hidden=!model.controls_available;
    toggle.title=(list.length?'已布置 '+list.length+' 处。':'')+(on?'再次点击返回断面':'布置风门、密闭、调节风窗和风帘');
    if(!on)return;
    $('vcTitle').textContent=tag(row.airway_id)+' · 通风设施';
    if(!has())$('vcSelection').textContent='该段为计算边界，请选择实际井巷。';
    $('vcForm').hidden=!has();
    $('vcDemo').hidden=!model.control_lesson||list.length>0;
    $('vcRemove').hidden=!row.control;
    lessonBox();
    const dest=$('vcList');
    dest.hidden=!list.length;dest.replaceChildren();
    if(list.length){
      dest.append(el('strong','已布置 '+list.length+' 处 · 点击定位'));
      for(const v of list){
        const c=v.control,[sign,color]=mark[c.kind];
        const b=el('button',''),badge=el('b',sign);
        badge.style.backgroundColor=color;
        b.type='button';b.title=caption(c);
        b.setAttribute('aria-current',String(v.airway_id===row.airway_id));
        b.append(badge,el('span',tag(v.airway_id)+' · '+(c.kind==='door'?name(c)+' · ':'')+state[c.kind][c.state]),el('small',num(c.flow_m3s)+' m³/s'));
        b.addEventListener('click',()=>{if(!locked&&!editing){select(v.airway_id);focus();}});
        dest.append(b);
      }
    }
    if(!editing){
      const c=row.control;
      $('vcKind').value=c?.kind||'door';
      door.value=c?.door_type||'unknown';
      $('vcPosition').value=c?String(Number((100*c.position).toPrecision(15))):'50';
      kept='';$('vcLoss').disabled=false;
      $('vcLoss').value=c&&enabled(c.state)?String(c.resistance_ns2_m8):'';
      $('vcBasis').value=c?.basis||'';
      states(c?.state);formKind=$('vcKind').value;baseline=signature();invalidate();
    }else if(editing!==head){
      invalidate();
      $('vcResult').textContent='草稿已更新。请取消输入，核对当前风网后重新试算。';
      $('vcResult').hidden=false;
    }
    buttons();
  }
  function render(summary,demo){
    const dst=$('vcResult');dst.replaceChildren();dst.hidden=false;
    dst.append(el('b',demo?demo+' · 待应用':'全网试算 · 待应用'));
    dst.append(el('p','改前 → 改后 · m³/s · '+summary.airways+' 条风路'));
    for(const v of summary.rows){
      const x=el('div','');x.className='vc-row';
      const c=v.after;
      const item=c||v.before;
      x.append(el('span',tag(v.airway_id)+'　'+(c?'':'拆除')+(item.kind==='door'?name(item)+' · '+state.door[item.state]:item.label)+
        (c?' · '+num(100*c.position)+'%':'')+(c?.resistance_ns2_m8?' · R '+c.resistance_ns2_m8:'')),
        el('strong',v.before_m3s.toFixed(6)+' → '+v.after_m3s.toFixed(6)+(v.direction_changed?'　反向':'')));
      dst.append(x);
    }
    if(summary.largest.length){
      const line=summary.largest.slice(0,3).map(v=>tag(v.airway_id)+' '+(v.delta_m3s>=0?'+':'')+num(v.delta_m3s));
      dst.append(el('p','其他风路变化较大　'+line.join('，')+' m³/s'));
    }
    dst.append(el('p','仅独立试算。应用后原存档风量失效，可撤回。'));
    $('vcApply').textContent='应用 '+summary.rows.length+' 处到草稿';
  }
  function changes(act){
    if(act==='vent_example'&&lesson&&graded===head&&model.control_lesson&&!model.segments.some(x=>x.control))
      return lesson.id==='V03'?lesson.compare.initial.map(c=>({...c})):lesson.rows.map(x=>({...x.target}));
    if(act==='vent_demo'&&model.control_lesson&&!model.segments.some(x=>x.control)){
      return [[64,'door','closed',.08],[74,'stopping','sealed',0],
              [88,'regulator','throttled',.15],[120,'curtain','lowered',.04]]
        .map(([airway_id,kind,state,resistance_ns2_m8])=>({airway_id,kind,state,resistance_ns2_m8,position:.5,basis:'西翼教学假设'}));
    }
    if(!has())throw Error('请选择实际井巷。');
    const airway_id=row.airway_id;
    if(act==='vent_remove'&&row.control)return [{airway_id,kind:'remove'}];
    if(act!=='vent_preview')throw Error('请选择可用的设施操作。');
    const kind=$('vcKind').value,state=$('vcState').value;
    const position=$('vcPosition').valueAsNumber/100,basis=$('vcBasis').value.trim();
    const resistance_ns2_m8=enabled(state)?$('vcLoss').valueAsNumber:0;
    if(!(position>0&&position<1))throw Error('距设计起点应大于 0%、小于 100%。');
    if(enabled(state)&&!(Number.isFinite(resistance_ns2_m8)&&resistance_ns2_m8>0))throw Error('请填写有依据的正附加风阻。');
    if(!basis)throw Error('请注明取值依据或教学假设。');
    const item={airway_id,kind,state,position,resistance_ns2_m8,basis};
    if(kind==='door'){
      if(!Object.hasOwn(types,door.value))throw Error('请核对门型。');
      if(door.value!=='unknown'||row.control?.door_type)item.door_type=door.value;
    }
    return [item];
  }
  async function send(act,pin){
    if(act==='vent_toggle'&&!editing){
      forget();on=!on;display();panel.scrollTop=0;
      return;
    }
    if(act==='vent_cancel'){
      editing=null;forget();invalidate();display();return;
    }
    if(!on||pin.live_revision!==head||editing&&editing!==head)throw Error('请重新核对设施与草稿版本。');
    if(['vent_v01','vent_v02','vent_v03','vent_grade'].includes(act)){
      if(editing||!model.control_lesson)throw Error('请先结束输入，确认当前教学风网。');
      const id=act==='vent_grade'?lesson?.id:act.slice(-3).toUpperCase();
      if(!id)throw Error('请先选题。');
      graded=null;lessonBox();buttons();
      const out=await call('live_controls',{...pin,mode:'lesson',lesson:id});
      if(out.applied||out.live_revision!==head||out.lesson?.id!==id)
        throw Error('核对结果与草稿不符，请重新选题。');
      lesson=out.lesson;graded=head;lessonBox();buttons();
      $('vcScore').scrollIntoView?.({block:'nearest'});
      return;
    }
    if(act==='vent_apply'){
      if(!preview)throw Error('请先预览本次设施变化。');
      const out=await call('live_controls',{...pin,mode:'apply',changes:preview.changes,preview_sha256:preview.sha});
      if(!out.applied||out.preview_sha256!==preview.sha)throw Error('预览与返回值不符，请重新核对。');
      editing=null;forget();invalidate();return out;
    }
    const batch=changes(act);
    invalidate();editing=head;
    const request=generation;
    const p=await call('live_controls',{...pin,mode:'preview',changes:batch});
    if(request!==generation||p.applied||p.live_revision!==head||!p.preview_sha256)throw Error('输入或草稿已有变化，请重新预览。');
    if(p.trial_map&&(p.session!==pin.session||p.revision!==pin.revision))throw Error('设施试算与当前方案不符。');
    const trial=window.MineStation?.trialModel(model,p,batch);
    preview={sha:p.preview_sha256,changes:batch,model:trial};
    render(p.preview,act==='vent_demo'?'西翼四设施':act==='vent_example'?(lesson.id==='V03'?'V02 八态起点':lesson.title):'');
    buttons();$('vcResult').scrollIntoView?.({block:'nearest'});
  }
  return {send,caption,dirty:()=>!!editing,active:()=>on,
    current:()=>editing===head,trial:()=>editing===head?preview:null,
    station(){
      if(!on||!has())return null;
      const pending=preview?.changes;
      const group=pending&&(pending.length!==1||pending[0].airway_id!==row.airway_id||pending[0].kind==='remove');
      const stale=!!editing&&editing!==head;
      return {row,head,trial:!!preview?.model,enabled:!locked&&!stale&&!group,
        note:stale?'请先取消输入，重新核对风路。':group?'正在预览其他操作，取消后可调整位置。':''};
    },
    reset(){on=false;lesson=graded=null;$('vcLessons').open=false;editing=null;model=row=head=null;forget();invalidate();display();},
    show(m,r,rev){
      const switched=row?.airway_id!==r?.airway_id;
      if(switched||rev!==head){forget();invalidate();}
      if(switched)editing=null;
      model=m;row=r;head=rev;display();
    },
    lock(disabled,writing){
      locked=disabled;
      $('rtVentMode').disabled=locked||!!editing;
      $('vcCancel').disabled=writing;buttons();
    }};
};
