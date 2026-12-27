'use strict';
// Edit the workspace draft. A native adapter has its own explicit lifetime.
// The published view underneath this dialog is never a staging buffer.
window.MineRealtime=function({$,call,View,flow,child,native,onBranch}){
  const box=$('rt'),form=$('rtForm'),fields=['rtW','rtH','rtK','rtSE','rtSN','rtSZ','rtEE','rtEN','rtEZ'];
  const labels={desk:'工作台',mcp:'MCP',solidcraft:'SolidCraft',ventsim:'Ventsim','3dmine':'3DMine',undo:'撤回',reset:'恢复基准'};
  const phases={off:'未连接',building:'准备参数',opening:'打开副本',following:'双向跟随',conflict:'冲突暂停',
                waiting:'等待提交',resuming:'重核原窗口',resolving:'核对取值',paused:'已暂停',stopping:'断开中',stopped:'已断开'};
  const tag=i=>'V'+String(i).padStart(3,'0');
  const str=v=>Array.isArray(v)?v.join(' / '):String(v);
  let view,ref,data,id,model,items,alias,timer,epoch=0,reading=false,writing=false,serial=0;
  let editPin,editBase,decision,branchPin,stale=false,created=false;
  const input=name=>$(name).valueAsNumber,selected=()=>items.get(id);
  const active=()=>['building','opening','resuming','following','conflict','resolving','waiting','stopping'].includes(data?.solidcraft?.phase);
  const editing=()=>!!editPin,ask=()=>!$('rtConfirm').hidden;
  const pin=()=>({...ref,live_revision:data.live_revision});
  const busyLink=()=>['building','opening','resuming','conflict','resolving','waiting','stopping'].includes(data?.solidcraft?.phase);
  const fieldValues=r=>[r.width_m,r.height_m,r.k_kg_m3,...r.start_m,...r.end_m];
  const el=(what,txt)=>{const n=document.createElement(what);n.textContent=txt;return n;};
  function flash(msg='',error=false){
    $('rtFlash').textContent=msg;$('rtFlash').dataset.error=String(error);$('rtFlash').hidden=!msg;
  }
  let published=null,scene=false;
  const caseReady=()=>!!(published&&Number.isInteger(id)&&id>=1&&id<=238&&window.MiningShowcase);
  function wholeEntry(){
    if(!caseReady()||!box.open||stale)throw Error('草稿范围或来源已变化。');
    return MineLive.draft(published,id,data,model);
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
  function controls(){
    if(!data)return;
    const gate=editing()||!!branchPin||ask()||writing||stale,lock=gate||busyLink();
    $('rtWhole').hidden=!caseReady();$('rtWhole').disabled=gate;
    $('rtUndo').disabled=lock||!data.can_undo;
    $('rtReset').disabled=lock||!data.dirty;
    $('rtBranch').disabled=lock||!data.dirty||active()&&data.solidcraft.live_revision!==data.live_revision;
    $('rtConnect').disabled=writing||ask()||data.solidcraft.phase==='stopping'||!active()&&gate;
    $('rtPick').disabled=gate;
    $('rtResume').disabled=gate||active()||!data.solidcraft.can_resume;
    form.inert=!!branchPin||writing||ask();
    $('rtRevert').disabled=!editing();
    $('rtApply').disabled=writing||!editing()||busyLink()||stale||data.live_revision!==editPin;
    for(const n of box.querySelectorAll('#rtConflict button'))n.disabled=writing||ask()||stale;
    $('rtYes').disabled=writing;
    box.querySelector('[data-rt=publish]').disabled=writing||stale||data.live_revision!==branchPin||busyLink();
    box.querySelector('[data-rt=close]').disabled=writing;
  }
  function nativeStatus(){
    const s=data.solidcraft,phase=s.phase,match=s.live_revision===data.live_revision;
    $('rtStatus').textContent=stale?'等待核对':phase==='following'&&!match?'正在传递':phases[phase]||'待核对';
    $('rtStatus').dataset.ok=String(!stale&&phase==='following'&&match);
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
  function history(){
    const lines=data.events.slice().reverse(),dst=$('rtEvents');dst.replaceChildren();
    const desc=e=> '第 '+e.seq+' 步 · '+(labels[e.source]||'其他')+' · '+e.count+' 项改动 · '+e.changed.length+' 条风路';
    $('rtLast').textContent=lines.length?desc(lines[0]):'尚无改动 · 修改后可在这里核对';
    for(const e of lines){
      const d=el('div',desc(e)+'　'+new Date(e.time).toLocaleTimeString());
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
  function readout(){
    const r=selected(),q=flow(r),source=model.flow_source;
    guide();
    $('rtBadge').textContent=tag(id);
    $('rtFlow').textContent=Number.isFinite(q)?q.toFixed(6)+' m³/s':'风量待算';
    $('rtSource').textContent=source==='saved'?'Ventsim 存档':source==='independent'?'工作台独立计算':'仅几何';
    const dir=!Number.isFinite(q)||Math.abs(q)<1e-7?'':q<0?r.end_node+' → '+r.start_node:r.start_node+' → '+r.end_node;
    $('rtAttr').textContent='长 '+r.length_m.toFixed(3)+' m · 断面 '+r.vent_area_m2.toFixed(2)+' m²'+(dir?' · 风向 '+dir:'');
    $('rtA').textContent='起点 '+r.start_node;$('rtB').textContent='终点 '+r.end_node;
    $('rtMap').textContent='SolidCraft 参数以米为单位。宽 W_'+tag(id)+'，高 H_'+tag(id)+'。节点高程 Z_'+alias.get(r.start_node)+'、Z_'+alias.get(r.end_node)+'。';
    $('rtHint').textContent=data.invalidates_saved?'输入已变化，原生存档风量暂不适用。':'节点坐标用米，摩擦系数用 kg/m³。';
  }
  function fill(){
    editPin=null;editBase=fieldValues(selected());
    fields.forEach((name,i)=>{$(name).value=String(editBase[i]);$(name).dataset.change='false';});
    $('rtPick').value=String(id);readout();controls();
  }
  function pick(n){
    if(!box.open||!items?.has(n)||writing||ask()||branchPin)return;
    if(editing()){flash('先更新草稿或取消输入，已保留当前输入。',true);return;}
    id=n;view.select(id);fill();flash();
  }
  function adopt(r,initial=false){
    if(r.session!==ref.session||r.revision!==ref.revision||!initial&&r.seq<data.seq)
      throw Error('工作区或版本已改变，请退出联动后重新核对。');
    if(!r.same){
      model=r.model;
      items=new Map(model.segments.map(s=>[s.airway_id,s]));
      if(initial){
        id=items.has(id)?id:items.keys().next().value;
        const names=[...new Set(model.segments.flatMap(s=>[s.start_node,s.end_node]))].sort();
        const direct=names.every(n=>/^[A-Za-z0-9_]{1,26}$/.test(n))&&new Set(names.map(n=>n.toLowerCase())).size===names.length;
        alias=new Map(names.map((n,i)=>[n,direct?n:'MC'+String(i+1).padStart(4,'0')]));
        $('rtPick').replaceChildren(...model.segments.map(s=>new Option(tag(s.airway_id)+'　'+(s.airway_name||s.start_node+' → '+s.end_node),s.airway_id)));
        $('rtNetwork').textContent=r.nodes+' 节点 · '+r.airways+' 风路'+(model.teaching?' · 教学':'');
        view.mine(model,id,false);
      }else{
        const changed=view.followMine(model,id);
        $('rtView').dataset.updated=changed.join(',');
      }
      data=r;history();
      if(!editing())fill();
      else{
        readout();
        if(editPin!==r.live_revision)flash('草稿已从其他位置更新。保留了未提交输入，请先取消输入并核对最新值。',true);
      }
      if(branchPin&&branchPin!==r.live_revision)flash('另建方案期间草稿已更新。取消后请重新核对。',true);
      if(decision&&decision.pin!==r.live_revision&&decision.act!=='close')dismiss();
    }else data={...data,...r};
    nativeStatus();sendCase();
  }
  function schedule(){
    clearTimeout(timer);if(!box.open)return;
    timer=setTimeout(refresh,child?1400:active()?570:930);
  }
  async function refresh(){
    if(!box.open||writing||reading||document.hidden&&!active())return schedule();
    const ticket=serial,round=epoch;
    reading=true;
    try{
      const r=await call('live_state',{...ref,include:true,since:data.live_revision});
      if(ticket!==serial||round!==epoch||!box.open)return;
      if(stale)flash();
      if(stale)$('rtGuide').open=false;
      stale=false;adopt(r);
    }catch(e){
      if(ticket===serial&&round===epoch&&box.open){
        stale=true;guide();sendCase();flash(e.message||'读取暂停，请核对工作区。',true);nativeStatus();
      }
    }finally{if(epoch===round){reading=false;schedule();}}
  }
  function confirmStep(act,message,label){
    decision={act,pin:data.live_revision,ticket:act.startsWith('keep_')?data.solidcraft.conflict?.ticket:null};
    $('rtQuestion').textContent=message;$('rtYes').textContent=label;$('rtConfirm').hidden=false;
    controls();
  }
  function dismiss(){
    decision=null;branchPin=null;$('rtConfirm').hidden=$('rtFork').hidden=true;controls();
  }
  function done(){
    ++epoch;++serial;++checkSeq;clearTimeout(timer);view.clear();box.close();
    items=null;model=null;data=null;published=null;scene=false;
    if(created)onBranch();
  }
  function requestClose(){
    if(writing)return;
    if(ask()||branchPin){dismiss();return;}
    if(editing()||active()){
      const a=editing()?'未提交的输入会丢弃。':'';
      const b=active()?'停止当前原生跟随，保留 SolidCraft 窗口。':'';
      confirmStep('close',a+b+'已更新的草稿仍保留。','退出联动');
    }else done();
  }
  async function send(act){
    if(writing)return;
    if(['iso','top'].includes(act))return view.orientation(act);
    if(act==='fit'||act==='focus')return view[act]();
    if(act==='close')return requestClose();
    if(act==='whole')return whole();
    if(act==='cancel')return dismiss();
    if(act==='revert'){fill();flash();return;}
    const current=pin();
    let ticket;
    if(act==='yes'){
      if(!decision)return;
      ({act,ticket}=decision);
      if(act!=='close'&&(decision.pin!==data.live_revision||ticket&&ticket!==data.solidcraft.conflict?.ticket)){
        dismiss();flash('草稿或冲突已变化，请核对后再操作。',true);return;
      }
      dismiss();
      if(act==='close'&&!active())return done();
    }else if(act==='connect'&&!active()&&data.solidcraft.can_resume){
      return confirmStep(act,'将从草稿新建另一份模型。要保留原标签中的改动，请取消后选择「续接原窗口」。','新建副本');
    }else if(act==='reset')return confirmStep(act,'恢复到第 '+data.no+' 版，其他正在跟随的窗口也会更新。可撤回此步。','恢复基准');
    else if(act==='keep_draft'||act==='keep_native'){
      if(!data.solidcraft.conflict)return;
      return confirmStep(act,'本次 '+data.solidcraft.conflict.count+' 项冲突均使用'+(act==='keep_draft'?'工作台':'原生文档')+'的值。','确认取值');
    }
    if(act==='branch'){
      branchPin=data.live_revision;$('rtFork').hidden=false;$('rtName').focus();controls();return;
    }
    writing=true;++serial;controls();flash();
    try{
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
      if(act==='edit'){
        if(editPin!==data.live_revision)throw Error('输入基准已变化，请取消输入后核对。');
        const v=fields.map(input);
        if(!v.every(Number.isFinite)||v.slice(0,3).some(x=>x<=0))throw Error('请填写完整坐标，宽度、高度和摩擦系数须为正数。');
        body.changes=[];
        for(const [k,j,n] of [['width_m',0,1],['height_m',1,1],['k_kg_m3',2,1],['start_m',3,3],['end_m',6,3]]){
          if(v.slice(j,j+n).some((x,l)=>x!==editBase[j+l])){
            body.changes.push({airway_id:id,field:k,value:n===1?v[j]:v.slice(j,j+n)});
          }
        }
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
    const had=editing();let diff=false;
    fields.forEach((name,i)=>{
      const changed=input(name)!==editBase[i];$(name).dataset.change=String(changed);diff||=changed;
    });
    if(!diff&&editPin&&editPin!==data.live_revision){fill();flash();return;}
    editPin=diff?(editPin||data.live_revision):null;controls();if(had!==editing())guide();
  });
  // Sandboxed MCP App iframes allow scripts but block native HTML form submission.
  form.addEventListener('keydown',e=>{
    if(e.key!=='Enter'||e.isComposing||e.target.tagName!=='INPUT')return;
    e.preventDefault();if(!$('rtApply').disabled)$('rtApply').click();
  });
  return {async open(source,axis,expected){
    if(box.open)return;
    const selectedRef={session:source.session,revision:source.revision};
    const initial=await call('live_state',{...selectedRef,include:true});
    if(expected&&expected!==initial.live_revision)throw Error('打开期间草稿已变化。请重新核对当前工作区。');
    ++epoch;++serial;
    reading=writing=stale=created=false;
    published=window.MineLive?.capable(source)&&!MineLive.message(source)?source:null;
    scene=false;
    ref=selectedRef;id=axis;editPin=decision=branchPin=null;flash();
    $('rtConfirm').hidden=$('rtFork').hidden=true;$('rtName').value=$('rtReason').value='';
    $('rtSession').textContent=source.session+' · 第 '+initial.no+' 版';
    $('rtGuide').open=false;$('rtEndpoint').value='start';
    box.showModal();box.querySelector('.rt-panel').scrollTop=0;box.querySelector('.rt-main').scrollTop=0;
    try{
      view??=new View($('rtView'),pick);
      view.fixedScale=true;
      $('rtView').dataset.updated='';adopt(initial,true);
      if(items.has(axis))view.focus();
      schedule();
    }catch(e){box.close();throw e;}
  }};
};
