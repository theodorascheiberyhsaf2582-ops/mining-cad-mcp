'use strict';
// Keep the read-only VSM comparison out of draft fields and model colours.
// A save can change results with no new revision or edition. Count receipts too.
window.MineSavedFlows=function({$,call,el,tag,pin,choose,showMap}){
  const host=$('rtStored'),group=$('rtFlowGroup'),card=$('rtFlowCard'),list=$('rtFlowRows');
  const title=$('rtStoredTitle'),read=$('rtFlowRead'),note=$('rtFlowNote');
  const prev=$('rtFlowPrev'),next=$('rtFlowNext'),worst=$('rtFlowWorst'),facility=$('rtFlowFacility');
  const exportBtn=$('rtExportFlow'),result=$('rtExportNote'),reveal=$('rtExportBox');
  const ref=$('rtFlowRef'),markBtn=$('rtMarkFlow'),clearBtn=$('rtClearFlow'),biggest=$('rtChangeMax');
  const lesson=$('rtSaveLesson'),grade=$('rtGradeFlow'),score=$('rtSaveGrade');
  const number=v=>v===0?'0.000000':Math.abs(v)<1e-6||Math.abs(v)>=10000?v.toExponential(3):v.toFixed(6);
  const delta=v=>v===0?'0':v.toExponential(2);
  const names={stopping:'密闭',regulator:'调节风窗',curtain:'风帘'};
  const door=v=>window.MineView?.doorName?.(v)||'风门（门型待核）';
  let files,axis,shown,request=0,exportId=0,mark='',automatic=0,locked=true,receipt='';
  const toggle=$('rtMapEnabled'),output=$('rtMapExport'),mapNote=$('rtMapState');
  let mapVisible=true,mapKey='',readingMap=0,busyExport=false;
  function mapState(text,alert=false){
    mapNote.textContent=text;mapNote.hidden=!text;mapNote.dataset.alert=String(alert);
  }
  function removeMap(msg='',alert=false){
    ++readingMap;
    if(mapKey){mapKey='';showMap(null);}
    mapState(msg,alert);
  }
  async function updateMap(v){
    if(locked||!mapVisible||!showMap||!v?.flow_sha256||v.status!=='compared')
      return removeMap(!mapVisible?'当前使用草稿原有的风量来源。':v?.status==='difference'?'独立核对有差异，存档暂不上图。':'');
    if(mapKey===v.flow_sha256)return;
    removeMap('正在核对上图范围…');
    const current=pin(),seq=++readingMap;
    try{
      const r=await call('live_files',{...current,edition:v.version,mode:'flow_map',ticket:v.flow_sha256});
      if(seq!==readingMap||locked||!mapVisible||shown?.flow_sha256!==v.flow_sha256)return;
      const m=r.map;
      if(!r.files?.active||r.files.phase!=='following'||r.files.received!==v.received||
         r.files.latest?.token!==v.head||m?.head!==v.head||m.version!==v.version||
         m.flow_sha256!==v.flow_sha256||m.token!==v.token||m.sha256!==v.sha256||
         m.received!==v.received||m.reference?.sha256!==v.reference?.sha256||
         m.reference?.version!==v.reference?.version||m.reference?.token!==v.reference?.token||
         m.reference?.received!==v.reference?.received||
         m.live_revision!==current.live_revision||current.live_revision!==pin().live_revision)
        throw Error('上图期间存档发生了变化。请等保存稳定后复核。');
      showMap(m);
      mapKey=m.flow_sha256;
      mapState('已上图 · 第 '+m.version+' 组，累计接收 '+m.received+' 次。'+(v.change?
        '全矿风流视图可与参照存档比较。':'箭头按存档实际流向显示。'));
    }catch(e){if(seq===readingMap)removeMap(e.message||'暂不能上图。',true);}
  }
  function toggleState(){
    toggle.textContent=mapVisible?'存档上图 · 开':'存档上图 · 关';
    toggle.setAttribute('aria-pressed',String(mapVisible));
  }
  toggle.addEventListener('click',()=>{
    if(locked)return;
    mapVisible=!mapVisible;toggleState();updateMap(shown);
  });
  function clearRows(text='',alert=false){
    shown=null;output.disabled=true;toggle.disabled=true;
    title.textContent='VSM 存档风量';
    card.dataset.alert=String(alert);
    card.replaceChildren(...(text?[el('span',text)]:[]));
    note.textContent='';
    list.replaceChildren();
    $('rtFlowRange').textContent='';
    ref.hidden=$('rtRefActions').hidden=true;ref.replaceChildren();
    lesson.hidden=true;grade.disabled=true;score.replaceChildren();
    prev.hidden=next.hidden=$('rtFlowJump').hidden=true;
  }
  function clear(){
    removeMap();mapVisible=true;busyExport=false;toggleState();
    ++request;++exportId;files=null;locked=true;automatic=0;mark=receipt='';
    result.textContent='';result.hidden=reveal.hidden=true;
    host.hidden=true;host.open=lesson.open=false;group.dataset.list='';group.value='';
    clearRows();
  }
  function row(values,item){
    const n=el(item?'button':'div','');
    n.className='rt-qrow';
    if(item){
      n.type='button';n.dataset.focus=String(item.id===axis);
      n.setAttribute('aria-label','定位 '+tag(item.id)+'，设计方向存档 '+values[1]+
        (item.change_m3s==null?'，试算 ':'，较参照 ')+values[2]);
      n.addEventListener('click',()=>{if(!locked&&shown?.rows.includes(item))choose(item.id);});
    }
    n.append(...values.map(s=>el('span',s)));
    return n;
  }
  function drawReference(v){
    const b=v.reference,c=v.change,a=v.selected;
    markBtn.hidden=!!b||v.status!=='compared';
    clearBtn.hidden=!b;biggest.hidden=!c?.count;
    $('rtRefActions').hidden=markBtn.hidden&&clearBtn.hidden;
    if(!b)return;
    ref.hidden=false;
    ref.append(el('b','参照 · 第 '+b.version+' 组 · 累计接收 '+b.received+' 次时'));
    if(c&&a){
      const same=a.kind&&a.kind===a.reference_kind;
      if(same&&a.kind==='door'&&a.door_type!==a.reference_door_type)
        ref.append(el('span','门型 '+door(a.reference_door_type)+' → '+door(a.door_type)));
      if(same&&a.resistance_ns2_m8!==a.reference_resistance_ns2_m8&&a.state!=='sealed'&&a.reference_state!=='sealed')
        ref.append(el('span','附加风阻 '+a.reference_resistance_ns2_m8+' → '+a.resistance_ns2_m8+' N·s²/m⁸'));
      const signed=v=>(v>0?'+':'')+number(v);
      ref.append(el('span',tag(a.id)+'　'+number(a.reference_m3s)+' → '+number(a.saved_m3s)+'　差 '+signed(a.change_m3s)+' m³/s'));
      if(a.saved_m3s<0||a.reference_m3s<0)
        ref.append(el('span','风量大小变化 '+signed(a.magnitude_change_m3s)+' m³/s'));
      if(c.input_changes)ref.append(el('span','输入改变 '+c.input_changes+' 项 · '+c.fields.slice(0,2).join('、')+(c.input_changes>2?' 等':'')));
      const change=c.count?'按风量大小，增加 '+c.larger+' 条，减少 '+c.smaller+' 条。风向改变 '+c.reversals+' 条。按设计方向变化最大的是 '+tag(c.max_id)+' '+number(c.max_abs_m3s)+' m³/s。':
        '没有风路超出该差值。';
      ref.append(el('span','按设计方向，绝对变化超过 '+c.threshold_m3s+' m³/s 的有 '+c.count+' 条。'+change));
    }
    ref.append(el('small','参照只保留在本次连接，停止或超时后清除。'));
  }
  function render(v){
    if(!v.file_checks_passed){
      removeMap();clearRows(v.message,true);
      shown=v;drawReference(v);
      title.textContent='第 '+v.version+' 组存档 · 待核对';
      if(v.review_ids?.length)note.textContent='请检查 '+v.review_ids.map(tag).join('、')+'。';
      return;
    }
    const a=v.selected;
    if(!a||a.id!==axis||v.flow_axis!=='design'||!v.rows?.length)throw Error('选中风路已变化，请重新核对。');
    drawReference(v);
    lesson.hidden=!v.west_practice;
    grade.disabled=!v.west_practice||!v.reference||!v.flow_sha256;
    if(v.west_practice&&!v.reference)score.append(el('span','记下参照后可核对。'));
    const warn=v.status==='difference';
    title.textContent='存档 '+tag(axis)+' · '+number(a.saved_m3s)+' m³/s'+(warn?' · 有差异':'');
    const info=a.state==='sealed'?'完全密闭':a.kind==='door'?door(a.door_type):names[a.kind]||'';
    const ends=a.start+' → '+a.end;
    const source=a.file_axis_reversed?'文件反向记录，原值 '+number(a.file_quantity_m3s)+' m³/s。':'';
    const direction=a.saved_m3s<0?'实际流向 '+a.end+' → '+a.start+'。':'';
    const summary='第 '+v.version+' 组 · '+tag(axis)+(info?' '+info:'')+' · '+ends;
    card.dataset.alert=String(warn);
    card.replaceChildren(el('b',summary),
      el('span','存档 '+number(a.saved_m3s)+'　试算 '+number(a.trial_m3s)),
      el('span','存档减试算　'+delta(a.delta_m3s)+' m³/s'));
    if(source||direction)card.append(el('span',source+direction));
    const max='最大绝对差 '+tag(v.worst_id)+' '+delta(v.max_abs_delta_m3s)+' m³/s';
    note.textContent=v.total+' 条，文件首尾调换 '+v.reversed_count+' 条，完全密闭 '+v.sealed_count+' 条。'+
      max+(warn?'，超过对照容差 '+v.flow_tolerance_m3s+' m³/s，需复核。':'。')+
      '存档最大节点偏差 '+delta(v.max_node_residual_m3s)+' m³/s，回路偏差 '+delta(v.max_loop_residual_pa)+' Pa。'+v.message;
    list.replaceChildren(row(['设计方向','存档 m³/s',v.change?'较参照 m³/s':'试算 m³/s']),
      ...v.rows.map(r=>row([tag(r.id),number(r.saved_m3s),
        v.change?(r.change_m3s>0?'+':'')+number(r.change_m3s):number(r.trial_m3s)],r)));
    $('rtFlowRange').textContent=(v.offset+1)+'–'+(v.offset+v.rows.length)+' / '+v.total;
    prev.hidden=!v.offset;next.hidden=v.next_offset==null;
    $('rtFlowJump').hidden=false;exportBtn.disabled=busyExport||!v.flow_sha256;
    facility.hidden=!v.control_ids.length;
    shown=v;toggle.disabled=warn;output.disabled=busyExport||warn||!v.flow_sha256;
    updateMap(v);
  }
  async function fetchPage(offset,mode='flows',ticket=null){
    if(locked||!files)return;
    const target=Number(group.value)||automatic;
    const key=++request;
    if(!target||!files.vent_editions.includes(target)){
      removeMap();read.disabled=true;clearRows('本轮有多组 VSM 记录，请选择要核对的一组。');return;
    }
    const current=pin(),head=files.latest.token,saves=files.received,selected=axis;
    if(mode!=='flows')removeMap();
    read.disabled=true;
    clearRows('正在核对第 '+target+' 组全部风路…');
    try{
      const response=await call('live_files',{...current,mode,edition:target,...(ticket?{ticket}:{}),
        airway_id:selected,...(offset==null?{}:{offset})});
      if(request!==key)return;
      const v=response.flows,f=response.files;
      if(!f?.active||f.phase!=='following'||head!==f.latest?.token||f.received!==saves||
         v.head!==head||v.received!==saves||v.version!==target||v.live_revision!==current.live_revision||
         f.latest.live_revision!==current.live_revision||current.live_revision!==pin().live_revision){
        removeMap();clearRows('保存状态已变化，等同步完成后核对。');return;
      }
      render(v);
    }catch(e){
      if(request===key){removeMap();clearRows(e.message||'暂时无法读取存档，请重新核对。',true);}
    }finally{if(request===key)read.disabled=locked;}
  }
  function update(f,id,allow,busy){
    const versions=f?.vent_editions;
    if(!allow||!versions?.length){if(!host.hidden||files)clear();return;}
    files=f;axis=id;host.hidden=false;
    const options=versions.join(',');
    if(options!==group.dataset.list){
      const keep=Number(group.value);
      group.replaceChildren(new Option('跟随保存',''),...versions.map(i=>new Option('第 '+i+' 组',String(i))));
      group.value=versions.includes(keep)?String(keep):'';group.dataset.list=options;
    }
    const saveKey=[f.latest?.token,f.received].join('-');
    if(saveKey!==receipt){
      removeMap();
      const saved=f.last?.vent_saves;
      if(versions.length===1)automatic=versions[0];
      else if(saved?.length)automatic=saved.length===1?saved[0]:0;
      else if(!versions.includes(automatic))automatic=0;
      receipt=saveKey;
    }
    group.disabled=locked=busy||f.phase!=='following'||!f.latest||f.latest.live_revision!==pin().live_revision;
    if(locked){
      removeMap();
      if(mark||!read.disabled){++request;mark='';clearRows('待同步稳定且输入确认后重新核对。');}
      read.disabled=true;return;
    }
    const key=[saveKey,pin().live_revision,axis,options].join('/');
    if(mark!==key){mark=key;fetchPage();}
  }
  grade.addEventListener('click',async()=>{
    if(locked||grade.disabled||!shown?.reference)return;
    const key=request,source=shown;
    grade.disabled=true;score.replaceChildren(el('span','核对两份存档中…'));
    try{
      const r=await call('live_files',{...pin(),edition:source.version,mode:'grade_flow',ticket:source.flow_sha256});
      if(key!==request)return;
      const v=r.lesson;
      if(v.flow_sha256!==source.flow_sha256||r.files?.received!==source.received||r.files.phase!=='following')
        throw Error('风量或参照改变，请重新核对。');
      const title=el('b','V04 · '+v.correct+' / '+v.total+(v.passed?'　通过':'　待核对'));
      title.dataset.ok=String(v.passed);
      score.replaceChildren(title,...v.rows.map(row=>el('span',(row.passed?'✓ ':'○ ')+row.label)),el('small',v.note));
    }catch(e){
      if(key===request)score.replaceChildren(el('span',e.message||'练习核对未完成。'));
    }finally{if(key===request)grade.disabled=false;}
  });
  async function deliver(drawing){
    if(locked||busyExport||(drawing?output:exportBtn).disabled||!shown?.flow_sha256||
       drawing&&shown.status!=='compared')return;
    const source=shown,task=++exportId;
    busyExport=output.disabled=exportBtn.disabled=true;result.hidden=false;reveal.hidden=true;
    result.textContent=drawing?'正在制作并复读独立 3DMine 流向图…':'正在复核并导出全网风量…';
    try{
      const r=await call('live_files',{...pin(),edition:source.version,mode:drawing?'export_map':'export_flows',ticket:source.flow_sha256});
      if(!files||host.hidden||task!==exportId)return;
      if(r.exported.flow_sha256!==source.flow_sha256)throw Error('已导出记录与本次选择不符，请复查。');
      result.textContent='已导出第 '+source.version+' 组接收 '+source.received+' 次时的 '+r.exported.airways+
        ' 条风路。'+(drawing?'打开 Flow.3dp 查看 '+r.exported.physical+' 条井巷和 '+r.exported.controls+' 处设施，'+
          r.exported.boundaries.length+' 条计算边界仅列入索引。目录 ':'网页、CSV 与数据在 ')+r.exported.folder+'。';
      reveal.hidden=false;
    }catch(e){
      if(task===exportId&&!host.hidden)result.textContent=e.message||'导出中断，请重新核对。';
    }finally{
      if(task===exportId){
        busyExport=false;exportBtn.disabled=locked||!shown?.flow_sha256;
        output.disabled=exportBtn.disabled||shown.status!=='compared';
      }
    }
  }
  exportBtn.addEventListener('click',()=>deliver(false));
  output.addEventListener('click',()=>deliver(true));
  $('rtExportFolder').addEventListener('click',async()=>{
    try{await call('reveal',{target:'export'});}catch(e){result.textContent+=' '+(e.message||'请在本工作区查找工作台导出。');}
  });
  markBtn.addEventListener('click',()=>shown?.sha256&&fetchPage(shown.offset,'mark_flow',shown.sha256));
  clearBtn.addEventListener('click',()=>shown?.reference&&fetchPage(shown.offset,'clear_flow',shown.reference.sha256));
  biggest.addEventListener('click',()=>{if(shown?.change)choose(shown.change.max_id);});
  group.addEventListener('change',()=>{removeMap();return fetchPage();});
  read.addEventListener('click',()=>fetchPage());
  prev.addEventListener('click',()=>shown&&fetchPage(Math.max(0,shown.offset-12)));
  next.addEventListener('click',()=>shown?.next_offset!=null&&fetchPage(shown.next_offset));
  worst.addEventListener('click',()=>{if(shown)choose(shown.worst_id);});
  facility.addEventListener('click',()=>{
    const controls=shown?.control_ids;
    if(controls?.length)choose(controls.find(i=>i>axis)??controls[0]);
  });
  $('rtFlowHere').addEventListener('click',()=>fetchPage());
  return {update,clear};
};
