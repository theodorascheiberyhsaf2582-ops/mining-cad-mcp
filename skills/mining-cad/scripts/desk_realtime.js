'use strict';
// Edit the workspace draft. A native adapter has its own explicit lifetime.
// The published view underneath this dialog is never a staging buffer.
window.MineRealtime=function({$,call,View,flow,child,native,onBranch}){
  const box=$('rt'),form=$('rtForm'),fields=['rtW','rtH','rtK','rtSE','rtSN','rtSZ','rtEE','rtEN','rtEZ'];
  const labels={facilities:'通风设施',desk:'工作台',draft:'工作台',paired:'两端合并',mcp:'MCP',solidcraft:'SolidCraft',ventsim:'Ventsim','3dmine':'3DMine',undo:'撤回',reset:'恢复基准'};
  const phases={off:'未连接',building:'准备参数',opening:'打开副本',following:'双向跟随',conflict:'冲突暂停',
                waiting:'等待提交',resuming:'重核原窗口',resolving:'核对取值',paused:'已暂停',stopping:'断开中',stopped:'已断开'};
  const tag=i=>'V'+String(i).padStart(3,'0');
  const str=v=>Array.isArray(v)?v.join(' / '):typeof v==='object'?vent.caption(v):String(v);
  let view,ref,data,id,model,items,alias,timer,epoch=0,reading=false,writing=false,serial=0;
  let editPin,editBase,formPin,formAxis,decision,branchPin,branchInputsPin,stale=false,created=false;
  const input=name=>$(name).valueAsNumber,selected=()=>items.get(id);
  const active=()=>['building','opening','resuming','following','conflict','resolving','waiting','stopping'].includes(data?.solidcraft?.phase);
  const filesActive=()=>!!data?.files?.active;
  const filePin=()=>data.files?.observer?data.files.live_revision:data.files?.latest?.live_revision;
  const filesBusy=()=>(filesActive()||data.files?.elsewhere)&&(data.files.phase!=='following'||filePin()!==data.live_revision);
  const connected=()=>active()||filesActive();
  const editing=()=>!!editPin||vent.dirty(),ask=()=>!$('rtConfirm').hidden;
  const pin=()=>({...ref,live_revision:data.live_revision});
  const busyLink=()=>['building','opening','resuming','conflict','resolving','waiting','stopping'].includes(data?.solidcraft?.phase);
  const undoBlocked=()=>stale||!data.can_undo||busyLink()||filesBusy();
  const fieldValues=r=>[r.width_m,r.height_m,r.k_kg_m3,...r.start_m,...r.end_m];
  const el=(what,txt)=>{const n=document.createElement(what);n.textContent=txt;return n;};
  const vent=window.MineFacilities({$,box,call,el,tag,select:pick,focus:()=>view.focus(),onChange:()=>{controls();if(vent.dirty())guide();}});
  const impact=window.MineStation?.impactPanel?.({$,scene:()=>view,editing:()=>id,el,tag});
  let overlay=null;
  let airModel=null,airState='';
  function showFacilityTrial(){
    if(!model||!data||!box.open)return;
    const dirty=pane==='vent'&&vent.dirty(),sample=dirty&&!stale?vent.trial():null;
    const next=sample?.model||null;
    const mode=dirty?(stale||!vent.current()?'stale':next?'trial':sample?'partial':'pending'):'';
    if(!mode&&!airState)return;
    const repaint=airModel!==next||mode!==airState;
    if(airModel!==next){
      view.trialControls=next?new Set(sample.changes.map(c=>c.airway_id)):null;
      view.followMine(next||model,id);
    }
    airState=mode;airModel=next;
    if(repaint)presentFlow();
    if(!mode){history();diagram();return;}
    $('rtView').dataset.preview='true';
    $('rtStrip').dataset.preview='true';
    $('rtStep').hidden=true;
    $('rtImpact').textContent=({pending:'设施位置与参数 · 待试算',stale:'草稿已变化 · 取消输入后核对',
      trial:'独立试算 · 尚未应用到草稿',partial:'试算仅见右栏 · 图中为原稿'})[mode];
  }
  function showMap(next){
    if(!box.open||!model||!data||!view){overlay=null;return;}
    if(!next&&!overlay)return;
    const rendered=next?window.MineLive.mapModel(data,model,next):model;
    const changed=view.followMine(rendered,id);
    if(changed?.length)throw Error('上图时几何发生变化，请重新核对。');
    overlay=next?{packet:next,segments:new Map(rendered.segments.map(r=>[r.airway_id,r]))}:null;
    presentFlow();
    sendCase();
  }
  const stored=window.MineSavedFlows({$,call,el,tag,pin,showMap:window.MineLive?.mapModel?showMap:null,choose:axis=>{
    pick(axis);if(id===axis)view.focus();
  }});
  function flash(msg='',error=false){
    $('rtFlash').textContent=msg;$('rtFlash').dataset.error=String(error);$('rtFlash').hidden=!msg;
  }
  let published=null,scene=false;
  const caseReady=()=>!!(published&&Number.isInteger(id)&&id>=1&&id<=238&&window.MiningShowcase);
  function wholeEntry(){
    if(!caseReady()||!box.open||stale)throw Error('草稿范围或来源已变化。');
    return MineLive.draft(published,id,data,model,overlay?.packet);
  }
  function sendCase(){
    if(!scene||!$('yxCase')?.open)return;
    const tell=window.MiningCaseDraftTick;
    if(!tell)return;
    try{tell(stale?null:wholeEntry());}catch{tell(null);}
  }
  async function whole(){
    if(editing()||writing||branchPin||ask()||stale||scene||!caseReady())return;
    const before=epoch;
    scene=true;
    try{
      await window.MiningShowcase(wholeEntry());
      if(epoch===before&&box.open)sendCase();
    }catch(err){
      scene=false;throw err;
    }
  }
  $('yxCase')?.addEventListener('close',()=>{
    if(!scene)return;scene=false;
    if(box.open)$('rtWhole').focus({preventScroll:true});
  });
  window.MiningDraftReturn=(entry,n)=>{
    if(!scene||!box.open||!$('yxCase')?.open||!items?.has(n)||stale||writing||ask()||editing()||branchPin||
       !MineLive.inspectDraft(entry,wholeEntry()).same)
      throw Error('当前显示与草稿不同，请恢复跟随后再定位。');
    $('yxCase').close();pick(n);view.focus();
  };
  let pane='geometry';
  const panel=box.querySelector('.rt-panel');
  function tabs(){
    const locked=writing||ask()||!!branchPin;
    const state=(btn,key)=>{
      $(btn).setAttribute('aria-pressed',String(pane===key));
      $(btn).disabled=locked||editing()&&pane!==key;
    };
    state('rtModeAxis','geometry');state('rtModeLink','link');state('rtModeGuide','guide');
    $('rtFilePanel').hidden=$('rtSolidPanel').hidden=pane!=='link';
    $('rtCheckPanel').hidden=pane!=='guide';
    $('rtEditPanel').hidden=pane==='link'||pane==='guide';
    $('rtConnectStrip').hidden=pane==='link';
    $('rtConnectStrip').disabled=locked||editing();
    for(const [name,key] of [['rtPairLabel','rtFilePhase'],['rtParamLabel','rtStatus']]){
      const label=$(name),s=$(key);
      if(label.textContent!==s.textContent)label.textContent=s.textContent;
      label.dataset.ok=s.dataset.ok||'false';
      label.dataset.alert=s.dataset.alert||'false';
    }
    const issue=$('rtPairLabel').dataset.alert==='true'||$('rtParamLabel').dataset.alert==='true';
    $('rtModeLink').dataset.alert=String(issue);
    $('rtModeLink').title=issue?'连接需要处理，查看冲突或暂停原因':'3DMine、Ventsim 和 SolidCraft';
  }
  const scroller=box.querySelector('.rt-main');
  function jumpLabel(){
    const target=$('rtJump');
    if(!box.open||!target.offsetWidth)return;
    const atForm=scroller.scrollTop>Math.min(100,scroller.clientHeight*.35);
    target.textContent=atForm?'看模型':'改参数';
    target.dataset.form=String(atForm);
  }
  scroller.addEventListener?.('scroll',jumpLabel,{passive:true});
  $('rtJump').addEventListener('click',()=>{
    if(!box.open)return;
    jumpLabel();
    if($('rtJump').dataset.form==='true')scroller.scrollTop=0;
    else scroller.scrollTop+=panel.getBoundingClientRect().top-scroller.getBoundingClientRect().top;
    jumpLabel();
  });
  function details(open){
    $('rtSelection').dataset.show=String(open);
    $('rtDetails').setAttribute('aria-expanded',String(open));
    $('rtDetails').textContent=open?'收起':'详情';
  }
  $('rtDetails').addEventListener('click',()=>details($('rtSelection').dataset.show!=='true'));
  function reveal(next){
    pane=next;
    panel.dataset.pane=next;
    tabs();
    panel.scrollTop=0;
    if(next==='guide'&&!$('rtGuide').open)$('rtGuide').open=true;
  }
  async function switchPanel(key){
    if(writing||ask()||branchPin||editing())return;
    if(key==='status')key='link';
    if(key==='vent'&&($('rtVentMode').disabled||$('rtVentMode').hidden))return;
    if(key===pane)return;
    const ticket=epoch;
    if(vent.active()!==(key==='vent'))await vent.send('vent_toggle',pin());
    if(ticket!==epoch||!box.open)return;
    reveal(key);
    controls();
    view.draw?.();
  }
  function controls(){
    if(!data)return;
    const gate=editing()||!!branchPin||ask()||writing||stale,lock=gate||busyLink()||filesBusy();
    $('rtFiles').disabled=writing||ask()||(!filesActive()&&gate);
    $('rtFilesResume').disabled=$('rtFilesReview').disabled=gate||filesActive();
    $('rtFilesFolder').disabled=writing||ask();
    $('rtSites').disabled=gate||filesActive()||!!data.files?.elsewhere;
    for(const key of ['rtSitePick','rtSiteSlide','rtSitePct','rtSiteBack','rtSiteFocus'])$(key).disabled=gate;
    sitePanel();
    const pending=gate||filesBusy()||!filesActive();
    stored.update(data.files,id,native&&data.can_connect&&filesActive(),pending);
    for(const k of ['rtEdition','rtReadVersion','rtPrevVersion','rtNextVersion'])$(k).disabled=pending;
    $('rtShowVersion').disabled=pending||!difference;
    for(const n of box.querySelectorAll('#rtFileChoices button'))n.disabled=gate;
    $('rtWhole').hidden=!caseReady();$('rtWhole').disabled=gate;
    $('rtUndo').disabled=lock||!data.can_undo;
    $('rtReset').disabled=lock||!data.dirty;
    $('rtBranch').disabled=lock||!data.dirty||active()&&data.solidcraft.live_revision!==data.live_revision;
    $('rtConnect').disabled=writing||ask()||data.solidcraft.phase==='stopping'||!active()&&gate;
    $('rtPick').disabled=gate;
    $('rtResume').disabled=gate||active()||!data.solidcraft.can_resume;
    form.inert=!!branchPin||writing||ask();
    vent.lock(!!editPin||!!branchPin||ask()||writing||stale||busyLink()||filesBusy(),writing||ask());
    tabs();
    showFacilityTrial();
    impact?.sync(model,stale?null:trial?.show?trial.model:airModel);
    if(view?.station&&pane==='vent')view.draw();
    $('rtRevert').disabled=!editPin;
    $('rtApply').disabled=writing||ask()||!editPin||busyLink()||filesBusy()||stale||data.live_revision!==editPin||formAxis!==id||editPin!==formPin;
    $('rtPreview').disabled=$('rtApply').disabled;
    $('riToggle').disabled=writing||ask()||stale;
    $('riPanel').inert=writing||ask()||stale;
    for(const n of box.querySelectorAll('#rtConflict button'))n.disabled=writing||ask()||stale;
    $('rtYes').disabled=writing||decision?.act==='undo'&&undoBlocked();
    box.querySelector('[data-rt=publish]').disabled=writing||stale||data.live_revision!==branchPin||busyLink()||filesBusy();
    box.querySelector('[data-rt=close]').disabled=writing;
  }
  let difference=null;
  function showDifference(value){
    const panel=$('rtVersionRows');
    panel.replaceChildren();
    difference=value;
    $('rtShowVersion').disabled=!value;
    $('rtPrevVersion').hidden=!value?.offset;
    $('rtNextVersion').hidden=value?.next_offset==null;
    if(!value)return;
    const names=value.counts;
    const count='3DMine '+names['3dmine']+' 项 · Ventsim '+names.ventsim+' 项';
    const range=value.total>value.rows.length?'，显示第 '+(value.offset+1)+'–'+(value.offset+value.rows.length)+' 项':'';
    const info=value.total?count+range+'。':
      '这组已接收的输入与草稿一致。';
    panel.append(el('b','第 '+value.version+' 组 · '+value.token),el('p',info));
    for(const row of value.rows){
      const box=el('div',''),ids=row.airways;
      box.className='rt-mismatch';
      box.append(el('b',labels[row.app]+' · '+row.field+(row.unit?'（'+row.unit+'）':'')),
        el('span','副本　'+str(row.saved)),el('span','草稿　'+str(row.draft)));
      if(row.kind==='node')box.append(el('small','共点 '+ids.slice(0,6).map(tag).join('、')+
        (ids.length>6?' 等 '+ids.length+' 条':'')));
      panel.append(box);
    }
  }
  function groupStatus(f,allow){
    const area=$('rtVersions'),select=$('rtEdition');
    const show=allow&&f.active&&f.editions>=2;
    area.hidden=!show;
    if(!show){
      if(difference)showDifference(null);
      area.open=false;select.dataset.count='';
      return;
    }
    const valid=!filesBusy()&&!stale&&f.phase==='following';
    const changed=select.dataset.count!==String(f.editions);
    if(changed){
      const keep=Number(select.value)||1;
      select.replaceChildren(...Array.from({length:f.editions},(_,i)=>new Option('第 '+(i+1)+' 组',String(i+1))));
      select.value=String(Math.min(keep,f.editions));select.dataset.count=String(f.editions);
    }
    if(difference&&(!valid||difference.head!==f.latest?.token||difference.received!==f.received||
      difference.live_revision!==data.live_revision||difference.version!==Number(select.value)))showDifference(null);
    $('rtVersionHint').textContent=valid?'比较已接收的输入和草稿。轴线只比坐标，不读取窗口内未保存的值或风量。':
      '等本轮保存、复核和冲突处理完成后再对照。';
  }
  $('rtEdition').addEventListener('change',()=>{showDifference(null);controls();});
  // The ruler is local guidance. Only an accepted save can move a marker.
  function sitePanel(){
    const f=data?.files,l=f?.latest,s=$('rtSiteCard'),list=$('rtSitePick');
    const valid=native&&data.can_connect&&f?.active&&!f.observer&&!f.elsewhere&&f.sites&&l?.sites&&
      f.phase==='following'&&!stale&&l.live_revision===data.live_revision&&Array.isArray(l.controls)&&l.controls.length;
    s.hidden=!valid;
    if(!valid){
      s.dataset.token='';$('rtSitePoint').textContent='';return;
    }
    const next=l.controls.some(c=>c.airway_id===id)?id:
      l.controls.some(c=>c.airway_id===Number(list.value))?Number(list.value):l.controls[0].airway_id;
    if(s.dataset.token!==l.token){
      list.replaceChildren(...l.controls.map(c=>new Option(tag(c.airway_id)+'　'+c.label,c.airway_id)));
      s.dataset.token=l.token;s.dataset.axis='';
    }
    if(s.dataset.axis!==String(next)){
      s.dataset.axis=list.value=String(next);
      const c=l.controls.find(x=>x.airway_id===next);
      $('rtSitePct').value=String(+(100*c.position).toFixed(7));
      drawSite();
    }
  }
  function drawSite(){
    const s=$('rtSiteCard'),l=data?.files?.latest;
    if(!l||s.hidden||s.dataset.token!==l.token)return;
    const axis=Number(s.dataset.axis),r=items.get(axis),c=l.controls.find(x=>x.airway_id===axis);
    const pct=$('rtSitePct').valueAsNumber,out=$('rtSitePoint'),slider=$('rtSiteSlide');
    if(!r||!c||!c.layer){s.hidden=true;s.dataset.token='';return;}
    const display=n=>String(+n.toFixed(7))+'%';
    $('rtSiteGroup').textContent='第 '+l.version+' 组 · 设施定位';
    $('rtSiteLabel').textContent=c.layer;
    const warn=$('rtSiteCoincide'),point=c.point_m;
    const same=point?.length===3?l.controls.filter(t=>t.airway_id!==axis&&t.point_m?.length===3&&
      Math.hypot(t.point_m[0]-point[0],t.point_m[1]-point[1])<=.00001):[];
    const info=t=>tag(t.airway_id)+'（高 '+t.point_m[2]+' 米）';
    warn.hidden=!same.length;
    warn.textContent=same.length?info(c)+' 与 '+same.map(info).join('、')+' 在俯视图重叠。请按本组 POS 图层和高程核对后再改第 2 点。':'';
    $('rtSiteBase').textContent=r.start_node+' → '+r.end_node+'　当前 '+display(c.position*100);
    const a=r.start_m,b=r.end_m,length=Math.hypot(...b.map((v,i)=>v-a[i]));
    const p=pct/100;
    out.dataset.error=String(!Number.isFinite(p)||Math.min(p,1-p)*length<=.00002||Math.min(p,1-p)<1e-7);
    if(out.dataset.error==='true'){
      out.textContent='请填 0 和 100 之间的百分数，避开端点。';return;
    }
    slider.value=String(pct);
    const xyz=a.map((v,i)=>(v+(b[i]-v)*p).toFixed(5));
    out.textContent='第 2 点（米）\n东 '+xyz[0]+'　北 '+xyz[1]+'　高 '+xyz[2]+'\n从 '+r.start_node+' 量 '+display(pct)+'，从 '+r.end_node+' 量 '+display(100-pct)+'。';
  }
  function focusSite(){
    const s=$('rtSiteCard'),list=$('rtSitePick');
    if(s.hidden||list.disabled)return;
    const n=Number(list.value);pick(n);
    if(id===n)view.focus();
    else list.value=s.dataset.axis;
  }
  $('rtSitePick').addEventListener('change',focusSite);
  $('rtSiteFocus').addEventListener('click',focusSite);
  $('rtSiteSlide').addEventListener('input',()=>{
    $('rtSitePct').value=$('rtSiteSlide').value;drawSite();
  });
  $('rtSitePct').addEventListener('input',drawSite);
  $('rtSiteBack').addEventListener('click',()=>{
    $('rtSiteCard').dataset.axis='';sitePanel();
  });
  function fileStatus(){
    const f=data.files||{phase:'off'},last=f.last,latest=f.latest;
    const ok=!stale&&f.phase==='following'&&!filesBusy(),can=native&&data.can_connect&&!f.elsewhere;
    groupStatus(f,can);
    const badge=$('rtFilePhase'),action=$('rtFiles'),resume=$('rtFilesResume');
    const state={off:'未连接',starting:'生成中',checking:'正在复核',saving:'等待保存完成',
      following:ok?'保存后同步':'正在传递',conflict:'冲突暂停',blocked:'等待修正',
      paused:'连接超时',stopped:'已停止',error:'未连接',unreadable:'记录无效',disconnected:'已离线'};
    badge.dataset.ok=String(ok);
    badge.dataset.alert=String(['blocked','conflict','error','unreadable','disconnected'].includes(f.phase));
    badge.textContent=stale?'等待核对':state[f.phase]||'请检查';
    $('rtSites').hidden=!can||filesActive()||!model?.segments.some(r=>r.control);
    action.hidden=!can;resume.hidden=!can||filesActive()||!f.can_resume;
    $('rtFilesReview').hidden=!can||filesActive()||!f.can_review;
    action.textContent=filesActive()?'停止同步':f.can_resume||f.can_review?'新建一组':'开启后台同步';
    $('rtFilesFolder').hidden=!can||!latest;
    let note=can?'在两边保存指定副本后自动合并。启动时高亮当前风路的共点。':
      '请在同一工作区的桌面端开启后台同步。此处跟随草稿变化。';
    if(filesActive())note=f.sites?'只接收本组设施位移。Sites 改 POS 末点，Icons 移同风路图标。':'保存 Axis 的 3DS 或 Network 的 VSM 后自动生成下一组。原窗口不会自动切换。';
    if(ok&&latest&&last){
      const from=last.sources.map(x=>labels[x]||x).join('、');
      const edits=last.changed.length?last.changed.slice(0,5).map(tag).join('、')+(last.changed.length>5?' 等 '+last.changed.length+' 条':''):'';
      note=last.reads?'已接收 '+f.received+' 次保存。最近来自 '+from+(edits?'，更新 '+edits:'，几何未变')+'。':
        '第 '+latest.version+' 组已生成。请打开本组的 3DS 和 VSM，用 Ctrl+S 保存修改。';
    }
    if(f.phase==='conflict')note='同一项出现不同取值。暂停期间保留双方文件，选择依据后再继续。';
    if(f.phase==='stopped'||f.phase==='paused')note='已停止读取文件。本组文件和修改均保留，可在原连接续接。';
    if(f.observer){
      const who=f.elsewhere?'另一连接正在同步。':'上次连接已结束。';
      const how=f.elsewhere?'请在原连接控制。':'保留上次保存的副本。';
      const detail=f.editions?'第 '+f.editions+' 组，已接收 '+f.received+' 次保存。':'';
      note=f.phase==='unreadable'?'无法核实其他连接的进度，请在原窗口查看。':who+detail+how;
      if(f.phase==='conflict'||f.phase==='blocked')note='另一连接的同步暂停。'+detail+'请在原连接核对。';
    }
    if(can&&f.can_review&&!filesActive()&&!f.can_resume)
      note+=' 可先复核上组，再接回原来的副本。';
    if(ok&&last?.reconnected)note='已接回 '+f.editions+' 组副本。请在原路径继续保存，已接收 '+f.received+' 次。';
    if(ok&&f.latest_saved_inputs?.length)
      note+=' 本组已有保存，清单摘要为生成时的值。';
    $('rtFileNote').textContent=(f.sites?'定位组 · ':'')+(f.message||note);
    const section=$('rtFilePaths'),list=$('rtFileList');
    section.hidden=!latest;
    if(latest&&list.dataset.token!==latest.token){
      list.replaceChildren();list.dataset.token=latest.token;
      $('rtFileCount').textContent='第 '+latest.version+' 组 · '+latest.airways+' 条风路 · '+latest.solids+' 个实体';
      const names=latest.files;
      list.append(el('p',names['3dmine'].split('/').slice(0,-1).join('/')));
      for(const [key,label] of [['3dmine','轴线'],['ventsim','风网'],['view','实体查看']]){
        list.append(el('div',(latest.sites?({'3dmine':'定位线',ventsim:'图标'})[key]||label:label)+'　'+names[key].split('/').pop()));
      }
      if(latest.focus?.length)list.append(el('p','高亮 '+latest.focus.map(tag).join('、')));
      list.append(el('p','每组保留原文件。新生成的 VSM 需重新计算，3DP 仅供查看。'));
    }
    const problem=$('rtFileProblem'),diff=$('rtFileDiff'),choices=$('rtFileChoices');
    problem.hidden=f.phase!=='conflict'||!!f.observer;
    if(!problem.hidden&&diff.dataset.ticket!==f.ticket){
      diff.replaceChildren();choices.replaceChildren();diff.dataset.ticket=f.ticket;
      for(const row of f.conflicts){
        diff.append(el('b',row.field),el('div','工作台 '+str(row.draft)));
        for(const p of row.proposals)diff.append(el('div',labels[p.app]+' · '+p.token.slice(-5)+'　'+str(p.value)));
      }
      if(f.conflict_count>f.conflicts.length)diff.append(el('p','共 '+f.conflict_count+' 项，取值方式对全部冲突生效。'));
      for(const key of f.choices){
        const b=el('button','用'+labels[key]);b.type='button';b.dataset.rt='files_keep_'+key;choices.append(b);
      }
    }
    const j=data.joint||{phase:'off'};
    const jState={aligned:'上次两端一致',pending:'等待另一端核对',conflict:'共点冲突',stale:'此前回执已过期',released:'已解除绑定',unreadable:'回执校验失败'};
    $('rtJoint').textContent=jState[j.phase]?
      (j.node?j.node+' · ':'')+jState[j.phase]+(j.points?'。3DMine '+str(j.points['3dmine'])+' m，Ventsim '+str(j.points.ventsim)+' m。':'')+
      (j.time?'记录于 '+new Date(j.time).toLocaleString('zh-CN')+'。':''):
      '按清单核对原窗口的端点和断面。核对记录与后台保存记录分开显示。';
  }
  function nativeStatus(){
    fileStatus();
    const s=data.solidcraft,phase=s.phase,match=s.live_revision===data.live_revision;
    $('rtStatus').textContent=stale?'等待核对':phase==='following'&&!match?'正在传递':phases[phase]||'待核对';
    $('rtStatus').dataset.ok=String(!stale&&phase==='following'&&match);
    $('rtStatus').dataset.alert=String(stale||['paused','conflict'].includes(phase));
    const bt=$('rtConnect'),info=$('rtInfo');bt.hidden=!data.can_connect||!native;
    const resume=!bt.hidden&&!active()&&s.can_resume;
    $('rtResume').hidden=!resume;
    bt.textContent=active()?'断开':resume?'新建副本':'连接副本';
    let msg=bt.hidden?'可与同一工作区的桌面端共用草稿。原生连接请在桌面端查看。':
       '首次连接将新建独立参数文档。连接后可在两边改尺寸和节点。';
    if(phase==='opening'||phase==='building')msg='正在创建独立参数副本并核对实体。请等到“双向跟随”后再编辑。';
    if(phase==='following'){
      const last={initial:'初始核对通过',pull:'从原生接收',push:'向原生更新',both:'两边已合并',same:'已对齐'}[s.direction]||'核对完成';
      msg=last+(s.cycles?' · '+s.ms+' ms':'')+'。累计推送 '+s.pushed+' 个参数，接收 '+s.pulled+' 项。';
      if(s.model)msg+=' 文档 '+s.model.split(/[\\/]/).pop();
    }
    if(phase==='waiting')msg='其他窗口正在提交。稍后自动核对两端的最新版本。';
    if(phase==='paused')msg=s.note||'连接中止，草稿和副本均保留。';
    if(phase==='stopped')msg='已停止传递，未关闭原生窗口。';
    if(resume)msg+=' 可续接 '+String(s.model||'').split(/[\\/]/).pop()+'，先重核两端，冲突时暂停。';
    if(phase==='resuming')msg='正在核对原标签、参数、实体和草稿，不会另开模型。';
    if(phase==='conflict')msg='两边改了同一项。以下选择仅用于本次冲突，其他独立修改会合并。';
    if(phase==='resolving')msg='正在核对冲突两端的版本。';
    if(phase==='stopping')msg='等待当前核对结束。';
    info.textContent=msg;
    const region=$('rtConflict'),diff=$('rtDiff'),p=s.conflict;
    region.hidden=phase!=='conflict'||!p;
    if(!region.hidden&&diff.dataset.ticket!==p.ticket){
      diff.replaceChildren();diff.dataset.ticket=p.ticket;
      for(const r of p.conflicts)
        diff.append(el('div',r.label+'　工作台 '+str(r.draft)+' / 原生 '+str(r.native)));
      if(p.count>p.conflicts.length)diff.append(el('b','共有 '+p.count+' 项，选择会应用到全部冲突。'));
    }
    controls();
  }
  const describeStep=e=>'第 '+e.seq+' 步 · '+(labels[e.source]||'其他')+' · '+e.count+' 项改动 · '+e.changed.length+' 条风路';
  function undoTarget(){
    // The server returns only the recent tail. Undo consumes a change and is not itself undoable.
    const stack=[];
    for(const e of data.events){
      if(e.source==='undo')stack.pop();
      else stack.push(e);
    }
    const e=stack.at(-1);
    if(!e)return '上一项修改（当前第 '+data.seq+' 步，待撤回的修改已超出最近记录）';
    return describeStep(e)+'（'+e.changed.slice(0,4).map(tag).join('、')+(e.changed.length>4?' 等':'')+'）';
  }
  function history(){
    const lines=data.events.slice().reverse(),dst=$('rtEvents');dst.replaceChildren();
    $('rtLast').textContent=lines.length?describeStep(lines[0]):'尚无改动 · 修改后可在这里核对';
    $('rtUndo').title=data.can_undo?'撤回共享草稿的'+undoTarget():'暂无可撤回的联动修改';
    for(const e of lines){
      const d=el('div',describeStep(e)+'　'+new Date(e.time).toLocaleTimeString());
      for(const v of e.values)d.append(el('small',v.field+'　'+str(v.before)+' → '+str(v.after)));
      if(e.count>e.values.length)d.append(el('small','另有 '+(e.count-e.values.length)+' 项'));
      dst.append(d);
    }
    $('rtStep').textContent=data.dirty?'草稿 '+data.seq+' · '+data.fields+' 项修改':'与第 '+data.no+' 版一致';
    const n=data.affected.length;
    $('rtImpact').textContent=n?'影响 '+n+' 条　'+data.affected.slice(0,5).map(tag).join('、')+(n>5?'…':''):'本地共用 · 已核对基准';
  }
  let checkSeq=0;
  async function guide(){
    const key=++checkSeq,dst=$('rtGuideBody'),toggle=$('rtGuide');
    dst.replaceChildren();dst.dataset.ready='';
    if(!data||!box.open||!toggle.open)return;
    if(stale||editing()){
      dst.append(el('p',stale?'请重新核对工作区。':'请先更新草稿或取消输入，再核对原生数据。'));return;
    }
    const endpoint=$('rtEndpoint').value,axis=id,stamp=data.live_revision;
    dst.append(el('p','核对节点、断面和投影…'));
    try{
      const result=await call('live_guide',{...pin(),airway_id:axis,endpoint});
      if(key!==checkSeq||!box.open||stamp!==data?.live_revision||id!==axis)return;
      if(result.airway_id!==axis||result.live_revision!==stamp||result.endpoint!==endpoint)
        throw Error('选择已改变，请重试。');
      const m=result.mine,v=result.ventsim;
      const value=v=>Number(v.toFixed(5));
      const point=p=>p.map(value).join(' / ');
      dst.replaceChildren(el('strong','3DMine · '+m.node+'　'+m.count+' 条相连'));
      dst.append(el('p',m.instruction));
      if(m.available){
        const list=el('div','');list.className='rt-axes';
        for(const s of m.axes){
          const b=el('button',tag(s.airway_id)+' '+(s.end==='start'?'起':'终'));
          b.type='button';b.dataset.axis=s.airway_id;b.title='定位 '+tag(s.airway_id);
          b.setAttribute('aria-label',b.title+' 的'+(s.end==='start'?'起点':'终点'));
          b.setAttribute('aria-pressed',String(s.airway_id===id));
          b.addEventListener('click',()=>{
            if(editing()||writing||ask()||branchPin||key!==checkSeq)return;
            $('rtEndpoint').value=s.end;
            pick(s.airway_id);view.focus();
          });
          list.append(b);
        }
        dst.append(list,el('p','东 / 北 / 高（米）'));
        const ends=el('div','');ends.className='rt-coords';
        for(const [label,pt] of [['起',selected().start_m],['终',selected().end_m]])
          ends.append(el('div',label+'　'+point(pt)));
        dst.append(ends);
      }
      if(m.same_plan.length){
        const warn=el('p','同一平面投影还有 '+m.same_plan.map(s=>tag(s.airway_id)+'（'+value(s.z_m)+' m）').join('、')+'。请核对高程。');
        warn.className='rt-warn';dst.append(warn);
      }
      dst.append(el('strong','Ventsim · 唯一编号 '+v.airway_id));
      if(v.available){
        dst.append(el('p',v.name+'　'+v.width_m.toFixed(2)+' × '+v.height_m.toFixed(2)+' m　'+v.area_m2.toFixed(2)+' m²'));
        dst.append(el('p','设计 '+v.start+' → '+v.end+(v.saved_reversed?'，已发布存档的方向相反。':'。')));
      }
      dst.append(el('p',v.instruction));dst.dataset.ready=String(axis);
    }catch(e){
      if(key===checkSeq)dst.replaceChildren(el('p',e.message||'核对失败，请重新选择。'));
    }
  }
  $('rtGuide').addEventListener('toggle',guide);
  $('rtEndpoint').addEventListener('change',guide);
  let trial=null;
  function changesFromForm(){
    if(formAxis!==id||editPin!==formPin||editPin!==data.live_revision)throw Error('输入基准已变化，请取消输入后核对。');
    const v=fields.map(input);
    if(!v.every(Number.isFinite)||v.slice(0,3).some(x=>x<=0))throw Error('请填写完整坐标，宽度、高度和摩擦系数须为正数。');
    const out=[];
    for(const [k,j,n] of [['width_m',0,1],['height_m',1,1],['k_kg_m3',2,1],['start_m',3,3],['end_m',6,3]]){
      if(v.slice(j,j+n).some((x,l)=>x!==editBase[j+l]))
        out.push({airway_id:id,field:k,value:n===1?v[j]:v.slice(j,j+n)});
    }
    window.MineCAD?.checkGeometry(view.cad,model,out);
    return out;
  }
  function diagram(){
    const shown=!!trial?.show,bt=$('rtPreview'),notice=$('rtPreviewSummary');
    bt.textContent=shown?'看原稿':trial?'看预览':'预览改动';
    bt.setAttribute('aria-pressed',String(shown));
    notice.hidden=!trial;
    if(!trial)notice.textContent='';
    notice.dataset.original=String(!shown);
    $('rtView').dataset.preview=String(shown);
    $('rtStrip').dataset.preview=String(shown);
    $('rtStep').hidden=shown;
    if(trial){
      const n=trial.affected.length;
      const ids=trial.affected.slice(0,6).map(tag).join('、')+(n>6?' 等':'');
      notice.textContent=(shown?'正在预览，尚未更新草稿。':'当前显示原稿，保留了输入。')+
        '涉及 '+n+' 条风路'+(ids?' · '+ids:'')+'。'+(shown&&n>1?'虚线为关联段。':'');
      $('rtImpact').textContent=shown?'预览中 · '+n+' 条风路 · 尚未提交':'对照中 · 原草稿';
    }
    const row=shown?trial.model.segments.find(s=>s.airway_id===id):selected();
    window.MineLiveProfile?.paint($,editBase,shown?fieldValues(row):fields.map(input),model.axis_position,
      {row,editing:!!editPin,previewing:shown,held:!!trial&&!shown,
       stale:!!editPin&&(editPin!==data.live_revision||formAxis!==id||editPin!==formPin)});
  }
  function stopPreview(restore=true){
    if(!trial)return;
    const shown=trial.show;
    impact?.sync(model,null);trial=null;view.trialLinks=null;
    if(restore&&model&&data){
      if(shown){view.followMine(model,id);presentFlow();}
      history();diagram();
    }
  }
  async function previewGeometry(current){
    if(fields.some((f,i)=>i!==2&&input(f)!==editBase[i]))await view.cad?.recheck?.();
    const changes=changesFromForm(),stamp=JSON.stringify(changes);
    if(!changes.length){fill();return;}
    if(overlay)throw Error('存档上图仍在切换，请稍后预览。');
    let next=trial;
    if(!next||stamp!==next.stamp){
      stopPreview();
      const r=await call('live_preview',{...current,changes});
      if(!box.open||!r?.ok||!r.preview||r.session!==ref.session||r.revision!==ref.revision||
         r.live_revision!==data?.live_revision||r.live_revision!==current.live_revision||
         !Array.isArray(r.affected)||r.affected.some(n=>!items.has(n))||
         !r.model?.segments?.some(row=>row.airway_id===id)||stamp!==JSON.stringify(changesFromForm()))
        throw Error('输入或草稿已发生变化，请重新预览。');
      next={...r,show:false,stamp};
    }
    const show=!next.show;
    view.followMine(show?next.model:model,id);
    view.trialLinks=show?new Set(next.affected):null;
    trial={...next,show};
    presentFlow();diagram();
  }
  function presentFlow(){
    const shown=trial?.show?trial.model:airModel;
    const r=shown?.segments.find(s=>s.airway_id===id)||overlay?.segments.get(id)||selected(),q=flow(r),source=(shown||model).flow_source;
    const layer=overlay?.packet;
    $('rtView').dataset.flowMap=layer?.flow_sha256||'';
    $('rtView').dataset.received=layer?String(layer.received):'';
    $('rtBadge').textContent=tag(id);
    $('rtFlow').textContent=Number.isFinite(q)?q.toFixed(6)+' m³/s':'风量待算';
    $('rtSource').textContent=layer?'VSM 存档 · 第 '+layer.version+' 组 · 接收 '+layer.received+' 次':
      source==='saved'?'发布版存档':source==='independent'?'工作台独立计算':'仅几何';
    if(airState)$('rtSource').textContent=airModel?'设施试算 · 待应用':
      (airState==='stale'?'输入已过期 · 原稿':'原稿 · 未应用设施');
    else if(shown)$('rtSource').textContent='预览 · '+$('rtSource').textContent;
    if(r.control)$('rtSource').textContent+=' · '+(window.MineView?.facilityCaption?.(r.control)||r.control.label);
    const dir=!Number.isFinite(q)||Math.abs(q)<=1e-7?'':q<0?r.end_node+' → '+r.start_node:r.start_node+' → '+r.end_node;
    const direction=$('rtDirection');
    direction.textContent=dir||(r.control?.blocked?'完全密闭':q===0?'零风量':'');
    direction.hidden=!direction.textContent;
    direction.dataset.reverse=String(!!dir&&q<0);
    direction.setAttribute('aria-label',dir?'风向 '+dir+(q<0?'，逆设计方向':''):direction.textContent);
    $('rtAttr').textContent='长 '+r.length_m.toFixed(3)+' m · 断面 '+r.vent_area_m2.toFixed(2)+' m²'+(dir?' · 风向 '+dir:'');
  }
  function readout(){
    const r=selected();diagram();
    guide();
    vent.show(model,r,data.live_revision);
    presentFlow();
    $('rtA').textContent='起点 '+r.start_node;$('rtB').textContent='终点 '+r.end_node;
    $('rtMap').textContent='SolidCraft 参数以米为单位。宽 W_'+tag(id)+'，高 H_'+tag(id)+'。节点高程 Z_'+alias.get(r.start_node)+'、Z_'+alias.get(r.end_node)+'。';
    $('rtHint').textContent=data.invalidates_saved?'输入已变化，原生存档风量暂不适用。':'节点坐标用米，摩擦系数用 kg/m³。';
  }
  function fill(){
    stopPreview();
    // The three ENZ coordinates are submitted together. Never label an old
    // form with the newest poll's revision when only its elevation changed.
    editPin=null;editBase=fieldValues(selected());formPin=data.live_revision;formAxis=id;
    fields.forEach((name,i)=>{$(name).value=String(editBase[i]);$(name).dataset.change='false';});
    $('rtPick').value=String(id);readout();controls();
  }
  function pick(n){
    if(!box.open||!items?.has(n)||writing||ask()||branchPin)return;
    if(impact?.pick(n))return;
    if(editing()){flash('先更新草稿或取消输入，已保留当前输入。',true);return;}
    id=n;view.select(id);fill();flash();
  }
  function adopt(r,initial=false){
    if(r.session!==ref.session||r.revision!==ref.revision||!initial&&r.seq<data.seq)
      throw Error('工作区或版本已改变，请退出联动后重新核对。');
    if(!r.same){
      impact?.sync(null,null);stopPreview(false);airState='';airModel=view.trialControls=null;overlay=null;model=r.model;
      items=new Map(model.segments.map(s=>[s.airway_id,s]));
      if(initial){
        id=items.has(id)?id:items.keys().next().value;
        const names=[...new Set(model.segments.flatMap(s=>[s.start_node,s.end_node]))].sort();
        const direct=names.every(n=>/^[A-Za-z0-9_]{1,26}$/.test(n))&&new Set(names.map(n=>n.toLowerCase())).size===names.length;
        alias=new Map(names.map((n,i)=>[n,direct?n:'MC'+String(i+1).padStart(4,'0')]));
        $('rtPick').replaceChildren(...model.segments.map(s=>new Option(tag(s.airway_id)+'　'+(s.airway_name||s.start_node+' → '+s.end_node),s.airway_id)));
        $('rtNetwork').textContent=r.nodes+' 节点 · '+r.airways+' 风路'+(model.teaching?' · 教学':'');
        view.mine(model,id,false);
        window.MineCAD?.network(view,ref.session,{beforeStyle:()=>impact?.exit()});
      }else{
        const changed=view.followMine(model,id);
        $('rtView').dataset.updated=changed.join(',');
      }
      data=r;history();
      if(!editing())fill();
      else{
        readout();
        if(editing()&&editPin!==r.live_revision)flash('草稿已从其他位置更新。保留了未提交输入，请先取消输入并核对最新值。',true);
      }
      if(branchPin&&branchPin!==r.live_revision)flash('另建方案期间草稿已更新。取消后请重新核对。',true);
      if(decision&&decision.pin!==r.live_revision&&decision.act!=='close'){
        dismiss();flash('草稿已变化，已取消本次确认。请重新核对。',true);
      }
    }else data={...data,...r};
    if(overlay&&(filesBusy()||!filesActive()||data.files.received!==overlay.packet.received||
        data.files.latest?.token!==overlay.packet.head))showMap(null);
    if(decision?.act==='files_reconnect'&&(!data.files?.can_review||data.files.elsewhere)){
      dismiss();flash('上组的连接状态已变化，请先查看其他窗口。',true);
    }
    nativeStatus();sendCase();
  }
  function schedule(){
    clearTimeout(timer);if(!box.open)return;
    timer=setTimeout(refresh,child?1400:connected()?570:930);
  }
  async function refresh(){
    if(!box.open||writing||reading||document.hidden&&!connected())return schedule();
    const ticket=serial,round=epoch;
    reading=true;
    try{
      const r=await call('live_state',{...ref,include:true,since:data.live_revision});
      if(ticket!==serial||round!==epoch||!box.open)return;
      if(stale||r.live_revision!==data.live_revision)flash();
      if(stale)$('rtGuide').open=false;
      stale=false;adopt(r);
    }catch(e){
      if(ticket===serial&&round===epoch&&box.open){
        stale=true;stopPreview();showMap(null);guide();sendCase();flash(e.message||'读取暂停，请核对工作区。',true);nativeStatus();
      }
    }finally{if(epoch===round){reading=false;schedule();}}
  }
  function reviewStep(r){
    const intro=(r.sites?'设施定位 · 只收位置。':'')+'本轮 '+r.group+' · 已生成 '+r.editions+' 组副本，已接收 '+r.received+' 次保存。';
    const edits=r.pending?'待接收 '+r.pending+' 个副本，可合并 '+r.fields+' 项。':'没有待接收的保存。';
    const warning=r.conflict_count?'另有 '+r.conflict_count+' 项冲突，接回后先暂停，核对取值后再合并。':
      '接回后继续监听原副本，保留两端窗口。';
    confirmStep('files_reconnect',intro+edits+(r.draft_changed?'离线期间草稿有更新。':'')+warning,
      '接回原组',r.ticket);
    const list=$('rtReviewed');
    const entries=[];
    for(const s of r.saves){
      const ids=s.changed.slice(0,5).map(tag).join('、');
      entries.push(el('span','第 '+s.version+' 组 · '+labels[s.app]+' · '+s.token+'　'+
        (s.fields?s.fields+' 项　'+ids+(s.changed.length>5?' 等':''):'已保存，输入未变')));
    }
    for(const v of r.values)entries.push(el('span',v.field+'　'+str(v.before)+' → '+str(v.after)));
    for(const v of r.conflicts)entries.push(el('b','取值冲突 · '+v.field));
    if(r.pending>r.saves.length||r.fields>r.values.length||r.conflict_count>r.conflicts.length)
      entries.push(el('span','仅列部分明细，接回后将复核全部原副本。'));
    list.replaceChildren(...entries);
    list.hidden=!entries.length;
  }
  function confirmStep(act,message,label,reviewTicket){
    $('rtReviewed').hidden=true;
    decision={act,pin:data.live_revision,ticket:reviewTicket|| (act.startsWith('files_keep_')?data.files.ticket:
      act.startsWith('keep_')?data.solidcraft.conflict?.ticket:null)};
    $('rtQuestion').textContent=message;$('rtYes').textContent=label;$('rtConfirm').hidden=false;
    controls();
  }
  function dismiss(){
    decision=null;branchPin=null;$('rtConfirm').hidden=$('rtFork').hidden=true;controls();
  }
  function done(){
    impact?.sync(null,null);stopPreview(false);++epoch;++serial;++checkSeq;clearTimeout(timer);overlay=null;stored.clear();view.clear();box.close();
    items=null;model=null;data=null;published=null;scene=false;
    if(created)onBranch();
  }
  function requestClose(){
    if(writing)return;
    if(view?.station?.dragging()){view.station.abort();return;}
    if(ask()||branchPin){dismiss();return;}
    if(impact?.active()){impact.exit();$('riToggle').focus?.({preventScroll:true});return;}
    if(editing()||connected()){
      const a=editing()?'未提交的输入会丢弃。':'';
      const b=(active()?'停止当前原生跟随，保留 SolidCraft 窗口。':'')+(filesActive()?'停止后台同步，保留两端副本。':'');
      confirmStep('close',a+b+'已更新的草稿仍保留。','退出联动');
    }else done();
  }
  async function send(act){
    if(writing||view?.station?.dragging())return;
    if(act==='impact'||act.startsWith('impact_')){
      if(!ask()&&!stale)impact?.command(act);
      return;
    }
    if(['iso','top','side','east'].includes(act))return view.orientation(act);
    if(act==='focus'&&impact?.active())return impact.command('impact_locate');
    if(act==='fit'||act==='focus')return view[act]();
    if(act==='locate'){view.focus();box.querySelector('.rt-viewport').scrollIntoView?.({block:'nearest'});return;}
    if(act==='vent_toggle')return switchPanel(vent.active()?'geometry':'vent');
    if(['pane_geometry','pane_link','pane_guide','pane_status'].includes(act))return switchPanel(act.slice(5));
    if(act==='close')return requestClose();
    if(act==='whole')return whole();
    if(act==='cancel')return dismiss();
    if(act==='revert'){fill();flash();return;}
    const current=pin();
    let ticket;
    if(act==='yes'){
      if(!decision)return;
      ({act,ticket}=decision);
      const newest=act==='files_reconnect'?(data.files?.can_review&&!data.files.elsewhere?ticket:null):
        act.startsWith('files_keep_')?data.files?.ticket:data.solidcraft.conflict?.ticket;
      if(act==='undo'&&undoBlocked()||act!=='close'&&(decision.pin!==data.live_revision||ticket&&ticket!==newest)){
        dismiss();flash('草稿或冲突已变化，请核对后再操作。',true);return;
      }
      dismiss();
      if(act==='files_start_sites'&&($('rtSites').hidden||$('rtSites').disabled))return;
      if(act==='close'&&!connected())return done();
    }else if(act==='files_start_sites'){
      if($('rtSites').hidden||$('rtSites').disabled)return;
      const replace=data.files?.can_resume||data.files?.can_review?'新建会替换上组接续记录，保留原文件。':'';
      return confirmStep(act,replace+'生成 Sites 和 Icons 副本，只接收原风路上的设施位移。断面、坐标和风阻请在普通组修改。','新建设施定位组');
    }else if(act==='files_toggle'&&!filesActive()&&(data.files?.can_resume||data.files?.can_review)){
      const how=data.files.can_review?'复核上组':'续接';
      return confirmStep(act,'新建会替换上组接续记录，保留原文件。继续使用原副本请取消并选择「'+how+'」。','新建一组');
    }else if(act.startsWith('files_keep_')){
      const choice=act.slice(11);
      if(data.files?.phase!=='conflict'||!data.files.choices.includes(choice))return;
      return confirmStep(act,'本次 '+data.files.conflict_count+' 项冲突使用'+labels[choice]+'的值，保留其余改动。','确认取值');
    }else if(act==='connect'&&!active()&&data.solidcraft.can_resume){
      return confirmStep(act,'将从草稿新建另一份模型。要保留原标签中的改动，请取消后选择「续接原窗口」。','新建副本');
    }else if(act==='undo'){
      if(undoBlocked()||editing()||branchPin||ask())return;
      flash();
      return confirmStep(act,'撤回共享草稿的'+undoTarget()+'？所有跟随窗口都会更新。','确认撤回');
    }else if(act==='reset')return confirmStep(act,'恢复到第 '+data.no+' 版，其他正在跟随的窗口也会更新。可撤回此步。','恢复基准');
    else if(act==='keep_draft'||act==='keep_native'){
      if(!data.solidcraft.conflict)return;
      return confirmStep(act,'本次 '+data.solidcraft.conflict.count+' 项冲突均使用'+(act==='keep_draft'?'工作台':'原生文档')+'的值。','确认取值');
    }
    if(act==='branch'){
      // Keep cancelled text only for this exact draft. Opening another session resets both pins.
      if(branchInputsPin!==data.live_revision)$('rtName').value=$('rtReason').value='';
      branchInputsPin=data.live_revision;
      branchPin=data.live_revision;$('rtFork').hidden=false;$('rtName').focus();controls();return;
    }
    if(act.startsWith('vent_')&&act!=='vent_cancel'&&(stale||busyLink()||filesBusy()||editPin||ask()||branchPin))return;
    writing=true;++serial;controls();flash();
    try{
      if(act.startsWith('vent_')){
        const out=await vent.send(act,current);
        if(act==='vent_cancel'){fill();return;}
        if(vent.dirty())guide();
        if(out){
          stale=false;adopt(out);
          const n=out.preview.rows.length;
          flash('共享草稿第 '+data.seq+' 步已应用 '+n+' 处设施变更。另建方案后再做原生 F5 核对。');
          if(n>1)view.fit();
        }
        return;
      }
      if(act.startsWith('version_')){
        const edition=Number($('rtEdition').value);
        if(act==='version_show'){
          if(difference&&difference.version===edition)
            await call('live_files_folder',{...ref,edition,token:difference.token,head:difference.head});
          return;
        }
        const offset=act==='version_next'?difference.next_offset:
          act==='version_prev'?Math.max(0,difference.offset-12):0;
        showDifference(null);
        const r=await call('live_files',{...current,mode:'compare',edition,offset});
        data.files=r.files;showDifference(r.comparison);nativeStatus();
        if(!difference)flash('保存状态已变化，请重新对照。',true);
        return;
      }
      if(act==='files_folder'){
        await call('live_files_folder',{...ref,token:data.files.latest.token});return;
      }
      if(act.startsWith('files_')||act==='close'&&filesActive()){
        const mode=act==='close'||act==='files_toggle'&&filesActive()?'stop':
          act==='files_toggle'?'start':act.slice(6);
        const focus=mode==='start'||mode==='start_sites'?{airway_id:id,endpoint:$('rtEndpoint').value}:{};
        const r=await call('live_files',{...current,mode,...focus,...(ticket?{ticket}:{})});
        data.files=r.files;nativeStatus();
        if(mode==='review')return reviewStep(r.review);
        if(act!=='close')return;
        if(!active())return done();
      }
      if(act==='publish'){
        const name=$('rtName').value.trim(),reason=$('rtReason').value.trim();
        if(!name)throw Error('请填写新方案名。');
        if(branchPin!==data.live_revision)throw Error('草稿已更新，请取消并核对后再另建方案。');
        flash('正在生成新方案副本…');
        const out=await call('live_publish',{...current,new_session:name,reason});
        created=true;dismiss();$('rtName').value=$('rtReason').value='';
        flash('已另建「'+out.session+'」。退出联动后可在项目列表中打开。原方案未更改。');
        return;
      }
      if(['connect','resume','close','keep_draft','keep_native'].includes(act)){
        const mode=act==='close'||act==='connect'&&active()?'stop':act==='connect'?'start':act;
        let result=await call('live_solidcraft',{...current,mode,...(ticket?{ticket}:{})});
        if(act==='close')return done();
        data.solidcraft=result.solidcraft;nativeStatus();return;
      }
      const body={...current};
      if(act==='preview_geometry')return await previewGeometry(current);
      if(act==='edit'){
        if(fields.some((f,i)=>i!==2&&input(f)!==editBase[i]))await view.cad?.recheck?.();
        body.changes=changesFromForm();
        if(!body.changes.length){fill();return;}
      }
      if(!['undo','reset','edit'].includes(act))throw Error('无法识别此次修改。');
      const result=await call('live_'+act,body);
      editPin=null;stale=false;adopt(result);
    }catch(e){flash(e.message||'未完成。请核对当前模型和本机连接。',true);}
    finally{
      writing=false;
      if(box.open){controls();clearTimeout(timer);timer=setTimeout(refresh,125);}
    }
  }
  for(const [prefix,key] of [['S','rtA'],['E','rtB']]){
    const title=el('div',''),set=el('div','');
    title.className='rt-nt';title.id=key;set.className='rt-fields';
    for(const [code,name] of [['E','东 E'],['N','北 N'],['Z','高程 Z']]){
      const label=el('label',name),i=document.createElement('input');
      i.id='rt'+prefix+code;i.type='number';i.step='any';i.required=true;
      label.append(i);set.append(label);
    }
    $('rtNodes').append(title,set);
  }
  box.addEventListener('cancel',e=>{e.preventDefault();requestClose();});
  box.addEventListener('click',e=>{
    const b=e.target.closest('button[data-rt]');
    if(b&&!b.disabled)send(b.dataset.rt).catch(err=>flash(err.message,true));
  });
  $('rtPick').addEventListener('change',e=>{
    const axis=+e.target.value;
    pick(axis);
    if(id===axis)view.focus();
    else e.target.value=String(id);
  });
  form.addEventListener('input',()=>{
    stopPreview();
    const had=editing();let diff=false;
    fields.forEach((name,i)=>{
      const changed=input(name)!==editBase[i];$(name).dataset.change=String(changed);diff||=changed;
    });
    if(!diff&&editPin&&editPin!==data.live_revision){fill();flash();return;}
    editPin=diff?(editPin||formPin):null;diagram();controls();if(had!==editing())guide();
  });
  // Enter in a numeric field only shows a preview. Leave native button activation alone.
  form.addEventListener('keydown',e=>{
    if(e.key!=='Enter'||e.defaultPrevented||e.isComposing||e.keyCode===229||!fields.includes(e.target.id))return;
    if(e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return;
    e.preventDefault();
    if(!e.repeat&&!trial?.show&&!$('rtPreview').disabled)$('rtPreview').click();
  });
  return {async open(source,axis,expected,facilities=false,exercise=null){
    if(box.open)return;
    const selectedRef={session:source.session,revision:source.revision};
    const initial=await call('live_state',{...selectedRef,include:true});
    if(expected&&expected!==initial.live_revision)throw Error('打开期间草稿已变化。请重新核对当前工作区。');
    ++epoch;++serial;
    reading=writing=stale=created=false;
    published=window.MineLive?.capable(source)&&!MineLive.message(source)?source:null;
    scene=false;overlay=airModel=null;airState='';
    showDifference(null);$('rtVersions').open=false;$('rtEdition').dataset.count='';$('rtEdition').value='1';
    ref=selectedRef;id=axis;editPin=decision=branchPin=branchInputsPin=null;vent.reset();flash();
    $('rtConfirm').hidden=$('rtFork').hidden=true;$('rtName').value=$('rtReason').value='';
    $('rtSession').textContent=source.session+' · 第 '+initial.no+' 版';
    $('rtGuide').open=false;$('rtEndpoint').value='start';
    box.showModal();box.querySelector('.rt-panel').scrollTop=0;box.querySelector('.rt-main').scrollTop=0;
    try{
      view??=new View($('rtView'),pick);
      view.fixedScale=true;
      if(window.MineFacilityMap&&!view.station)
        view.station=window.MineFacilityMap({$,view,read:()=>box.open&&pane==='vent'?vent.station():null});
      details(false);jumpLabel();pane='geometry';$('rtView').dataset.updated='';adopt(initial,true);reveal('geometry');
      if(facilities&&model.controls_available)await send('vent_toggle');
      if(facilities&&model.control_lesson&&['V01','V02','V03'].includes(exercise)){
        $('vcLessons').open=true;await send('vent_'+exercise.toLowerCase());
        $('rtVent').scrollIntoView?.({block:'start'});
      }
      if(facilities&&model.segments.some(r=>r.control))view.fit();
      else if(items.has(axis))view.focus();
      schedule();
    }catch(e){box.close();throw e;}
  }};
};
