/* Pinned, manual Ventsim simulator exchange. Never calls a solver or injects keys. */
'use strict';
window.MineF5=({$,btn,note,field,esc,txt,tag,option,modal,close,run,call,state,guard,native,number,pathRow,open,toast})=>{
  const steps={unknown:'仅核对文件，重开未确认',reopened:'已在原厂窗口重开并对照',viewer:'查看器',
    no_result:'未观察到计算结果',not_converged:'未收敛',save_unavailable:'不能另存',elevation_review:'地表待复核'};
  const difference=q=>q===0?'0':Math.abs(q)<.0001?q.toExponential(3):number(q,7);
  const action=(k,t,i='',p=false)=>btn('f5-'+k,t,i,p?'primary':'framed');
  const finish=btn('close','关闭','','framed');
  const fold=(t,body)=>'<details class="av-fold"><summary>'+esc(t)+'</summary>'+body+'</details>';
  const card=(t,v)=>'<div><small>'+esc(t)+'</small><b>'+esc(v)+'</b></div>';
  const location=(r)=>'<div class="av-point">'+tag('本轮目录')+(native?action('folder','打开目录','folder'):'')+'</div>'+pathRow(r.folder);
  let source,data,task,verified,pick;
  function focusInfo(returned=null){
    if(!pick||!Number.isFinite(pick.independent_m3s))return '';
    const id=pick.airway_id;
    const q=returned?.flows?.find(x=>x.id===id);
    const line='V'+String(id).padStart(3,'0')+'　'+pick.start_node+' → '+pick.end_node+
      '　'+number(pick.width_m,2)+' × '+number(pick.height_m,2)+' m。沿轴独立试算 '+
      number(pick.independent_m3s,6)+' m³/s。'+(q?'本轮存档 '+number(q.saved_m3s,6)+'，差值 '+difference(q.delta_m3s)+
      ' m³/s。'+(q.file_axis_reversed?'已按参考轴向换号。':''):'负值表示反向。');
    return note(line);
  }
  const ref=()=>({...source,run_id:task.run_id,task_sha256:task.task_sha256});
  function show(title,body,actions){
    modal(title,'<div class="av-sheet">'+body+'</div>',actions);
    $('dialog').classList.add('av-wide');
  }
  function sourceInfo(){
    const p=data.summary;
    return '<div class="av-heading">'+tag('零初值')+'<strong>'+esc(source.session)+'</strong></div>'+
      '<div class="av-summary">'+card('风路',p.airways+' 条')+card('环路',p.cycles+' 个')+
      card('地表',number(p.stored_surface_m,3)+' m')+'</div>'+
      focusInfo()+note(p.fixed.map(r=>'V'+r.id+' 指定 '+number(r.target_m3s,3)+' m³/s').join('　·　'))+
      p.warnings.map(t=>note(t,'warnbox')).join('');
  }
  function choose(){
    const jobs=data.tasks.map((t,i)=>option(i,t.created_utc.slice(0,19).replace('T',' ')+' UTC · '+
      t.run_id.slice(-6)+' · '+(t.exists?(t.has_reopen?'两份待核':'发现回件'):'待另存'))).join('');
    show('Ventsim 复测',sourceInfo()+note('仅创建独立副本。请在有解算权限的 Ventsim 窗口中完成 F5、F12 另存和重新打开。')+
      (jobs?field('本版任务 · 最近 20 轮','<select id="f5Task">'+jobs+'</select>'):'')+
      fold('用已留存的编号和摘要查找',field('任务编号',txt('f5Id','run_id',28))+
        field('任务摘要',txt('f5Pin','task_sha256',64))+action('locate','核对任务','search'))+
      note('回件应另存为本轮的 F5.vsm。工作副本、原始文件和其他轮次保持不变。','warnbox'),
      finish+action('new','新建复测','plus',!jobs)+(jobs?action('recent','继续本轮','right',true):''));
  }
  function panel(){
    show('实机操作与存档核对',sourceInfo()+location(task)+
      note('本轮标识　'+task.run_id.slice(-12)+'。请同时比对所在目录末尾，派生方案可能沿用同一模型标题。','okbox')+
      note('打开 initial.vsm，核对标题“'+data.summary.title+'”。打开时可能自动模拟，需另行记录实按 F5 的结果。')+
      note('F12 另存到本轮 F5.vsm。若要比较重开前后风量，再打开这份 F5.vsm，用 F12 另存同一目录的 Reopen.vsm。已有同名文件时新建一轮。')+
      fold('实机步骤和凭据',data.steps.map(t=>note(t)).join('')+
        pathRow(task.run_id)+pathRow(task.task_sha256))+
      field('本轮实际观察','<select id="f5Observation">'+Object.entries(steps).map(([k,v])=>option(k,v)).join('')+'</select>'),
      action('start','复测列表','left')+action('check','核对回件','check',true));
  }
  async function start(){
    guard();
    const {session:s,latest,selected}=state();
    if(!s||latest||s.state!=='clean')throw Error('先刷新会话，核对工作副本中的待处理变化。');
    pick=s.model?.segments?.find(x=>x.airway_id===selected);
    source={session:s.session,revision:s.revision};
    data=await call('f5_recent',source);
    choose();
  }
  async function check(){
    verified=await call('f5_check',{...ref(),observation:$('f5Observation').value});
    const r=verified;
    if(!r.ok){
      show('回件待核对',note(r.note,'warnbox')+focusInfo()+location(task)+note('没有写入会话新版。'),
        action('start','复测列表','left')+action('panel','返回本轮','right',true));
      return;
    }
    const second=r.reopen;
    const compare=second?note(second.note,second.same_bytes?'warnbox':'okbox')+
      note('两份存档最大绝对差 '+difference(second.max_delta_m3s)+' m³/s，按设计方向比较。教学容差 '+second.tolerance_m3s+' m³/s。'):
      note('未提供 Reopen.vsm。本轮只核对了首次另存件。');
    const table='<div class="av-grid"><table><thead><tr><th>风路</th><th>存档 m³/s</th><th>独立 m³/s</th><th>存档减试算</th>'+
      (second?'<th>重开存档 m³/s</th><th>重开减首次</th>':'')+'</tr></thead><tbody>'+
      r.flows.map(f=>'<tr><th>V'+f.id+(f.file_axis_reversed?'　反向':'')+'</th><td>'+number(f.saved_m3s,6)+'</td><td>'+
        number(f.independent_m3s,6)+'</td><td>'+difference(f.delta_m3s)+'</td>'+
        (second?'<td>'+number(f.reopened_m3s,6)+'</td><td>'+difference(f.reopen_delta_m3s)+'</td>':'')+'</tr>').join('')+'</tbody></table></div>';
    show('另存风量核对',note('按设计轴向显示 '+r.flows.length+' 条风路。存档调换首尾 '+r.reversed_airways.length+
      ' 条。最大绝对差 '+r.max_delta_m3s.toPrecision(5)+' m³/s。','okbox')+compare+focusInfo(r)+table+
      fold('观察与回件',note(steps[r.observation])+
        (Number.isFinite(r.max_passive_pressure_error_pa)?note('无源支路最大压差误差 '+
          difference(r.max_passive_pressure_error_pa)+' Pa。'):'')+
        pathRow(r.save_as)+pathRow(r.return_sha256)+(second?pathRow(r.reopen_as)+pathRow(second.sha256):''))+
      note('接收将新建一个版本并更新工作副本，保留旧版。文件核对不能证明已按 F5、收敛或重开。','warnbox')+
      field(state().session.teaching?'记录说明（选填）':'接收依据（必填）',txt('f5Reason','记录文件来源与复核情况',256)),
      action('panel','返回本轮','left')+action('accept','接收为新版','check',true));
  }
  function handle(el,act){
    if(!act.startsWith('f5-'))return false;
    const k=act.slice(3);
    if(k==='start')run('复查当前风网与任务',start);
    if(k==='new')run('复制并核对零初值',async()=>{task=await call('f5_prepare',source);panel();});
    if(k==='recent'){task=data.tasks[+$('f5Task').value];panel();}
    if(k==='locate')run('核实任务凭据',async()=>{
      task=await call('f5_check',{...source,run_id:$('f5Id').value.trim(),task_sha256:$('f5Pin').value.trim()});
      panel();
    });
    if(k==='panel')panel();
    if(k==='folder'&&native)run('打开复测目录',()=>call('f5_folder',ref()));
    if(k==='check')run('复核标识、初值、风量与压差',check);
    if(k==='accept')run('重验本轮回件并创建新版',async()=>{
      const data=await call('f5_accept',{...ref(),observation:verified.observation,
        reason:$('f5Reason').value.trim(),review_sha256:verified.review_sha256});
      close();await open(data.session);
      toast('已接收第 '+data.no+' 版 VSM 存档读数。');
    });
    return true;
  }
  return {handle};
};
