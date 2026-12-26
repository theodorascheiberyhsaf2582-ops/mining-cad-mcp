/* A Word supplement extends the source in two separate sessions. */
'use strict';
window.MineAir=({$,btn,esc,field,note,txt,tag,modal,close,call,run,native,number,pathRow,guard,state,home,open})=>{
  const titles={physical:'实体井巷',air:'通风方案'};
  const role={retained:'原井巷',added:'新增',external:'外部'};
  const action=(key,text,ico='',primary=false)=>btn('air-'+key,text,ico,primary?'primary':'framed');
  const finish=btn('close','关闭','','framed');
  const fold=(heading,body)=>'<details class="av-fold"><summary>'+esc(heading)+'</summary>'+body+'</details>';
  const card=(label,value)=>'<div><small>'+esc(label)+'</small><b>'+esc(value)+'</b></div>';
  const len=x=>number(x,2)+' m';
  const source=()=>({session:info.source.session,revision:info.source.revision});
  let info,plan,file='',variant,created={},key='';
  function sheet(title,body,actions){
    modal(title,'<div class="av-sheet">'+body+'</div>',actions);
    $('dialog').classList.add('av-wide');
  }
  function introduction(){
    const m=info.source_metrics;
    return '<div class="av-heading">'+tag(info.teaching?'教学':'待工程复核')+
      '<strong>'+esc(info.source.session)+'</strong> · 第 '+info.source.no+' 版</div>'+
      '<div class="av-summary">'+card('原井巷',m.airways+' 段')+card('原轴长',len(m.total_length_m))+
      card('未闭合端点',info.terminals.length+' 个')+'</div>';
  }
  function begin(message=''){
    const ends=info.terminals.map(n=>'<div class="av-point"><b>'+esc(n.id)+'</b><span>'+
      n.enz_m.map(x=>number(x,3)).join('　/　')+'</span></div>').join('');
    sheet('补充风网',introduction()+
      fold('端点与坐标基准',note(info.crs+' · '+info.z_datum+' · '+(info.axis_position==='centre'?'中心轴线':'底板中点'))+ends)+
      '<h3>1　取表或选用已有补充表</h3>'+
      '<div class="av-tools">'+action('blank','生成 Word 空表','doc')+
      (info.linxi_ready?action('sample','林溪教学 B','book'):'')+
      (native?action('choose','选择补充表','folder'):'')+'</div>'+
      note(info.linxi_ready?'林溪教学 B 自带新增井巷和 24 m³/s 的虚构边界。空表不预设补充条件。':'按资料填写新增节点、风路、上向与固定风量。软件不推定缺失条件。')+
      '<h3>2　填写并保存后核对</h3>'+
      field('工作区内 Word 文件',txt('airFile','工作台资料/…/通风补充条件.docx',512))+
      (file?pathRow(file):'')+
      (native&&file?action('folder','打开所在文件夹','folder'):'')+
      (message?note(message,'okbox'):'')+
      fold('工作区与来源说明',pathRow(home().workspace)+info.warnings.map(x=>note(x)).join('')),
      finish+action('check','核对并试算','check',true));
    $('airFile').value=file;
  }
  async function start(){
    guard();
    const {session:s,latest}=state();
    if(!s||s.kind!=='report'||latest||s.state!=='clean')throw Error('请先核对报告会话和待处理的保存。');
    info=await call('air_preview',{session:s.session,revision:s.revision});
    if(key!==s.revision){file='';key=s.revision;}
    plan=null;created={};
    begin();
  }
  function detail(){
    const m=plan.projections.air,a=plan.independent_check,q=m.quantity;
    const cards='<div class="av-summary">'+card('保留 '+m.retained_airways+' 段',len(m.retained_length_m))+
      card('新增 '+m.added_airways+' 段',len(m.added_length_m))+card('外部 '+m.external_airways+' 段',len(m.external_length_m))+'</div>';
    const table='<div class="av-grid"><table><thead><tr><th>风路</th><th>用途</th><th>起 → 止</th><th>轴长 m</th><th>试算 m³/s</th></tr></thead><tbody>'+
      plan.segments.map(r=>'<tr class="av-'+r.role+'"><th>V'+r.airway_id+'</th><td>'+role[r.role]+'</td><td>'+
      esc(r.start_node)+' → '+esc(r.end_node)+'</td><td>'+number(r.length_m,2)+'</td><td>'+
      (r.fixed_flow_m3s!=null?'定量　':'')+number(r.independent_m3s,4)+'</td></tr>').join('')+'</tbody></table></div>';
    sheet('核对两套方案', '<div class="av-heading">'+tag('独立试算','ok')+'<strong>'+esc(plan.name)+'</strong></div>'+
      cards+'<div class="av-two"><div><b>实体井巷　'+m.physical_airways+' 段 · '+len(m.physical_length_m)+'</b>'+
      '<p>仅保留实体，不带固定风量。</p></div><div><b>通风方案　'+m.airways+' 段 · '+len(m.total_length_m)+'</b><p>'+
      m.nodes+' 个节点，'+m.cycles+' 个环。外部支路不计入实体长度。</p></div></div>'+
      (q&&q.verified?note('实体断面预览　毛量 '+number(q.gross_m3,3)+' m³　−　重复量 '+number(q.deduction_m3,3)+
        ' m³　＝　合并体积 '+number(q.union_m3,3)+' m³。外部支路已排除，建好后请用井巷几何量复核回读。'):
        (q?note('合并体积待核。'+q.reason,'warnbox'):''))+
      note(plan.fixed.map(r=>'V'+r.id+' 指定 '+number(r.fixed_flow_m3s,4)+' m³/s').join('　·　')+'。尚未核验原厂 F5。','warnbox')+
      (plan.surface_elevation_m==null?note('未声明地表，VSM 可能保留模板值。补齐依据后再准备 F5。','warnbox'):
        note('地表标高 '+number(plan.surface_elevation_m,3)+' m　·　'+plan.surface_source))+
      table+fold('补充依据与试算残差',note(plan.evidence)+plan.fixed.map(r=>note('V'+r.id+'　'+r.source)).join('')+
        note('最大节点残差 '+a.max_flow_residual_m3s.toExponential(3)+' m³/s。最大无源回路残差 '+
        a.max_passive_cycle_residual_pa.toExponential(3)+' Pa。')+pathRow(file)+pathRow(plan.file_sha256)+
        plan.warnings.map(x=>note(x)).join('')),
      action('back','返回','left')+action('physical','建实体版','cube')+action('air','建通风版','wind',true));
  }
  function nameIt(which){
    variant=which;
    const isAir=variant==='air',m=plan.projections[variant];
    sheet('另建'+titles[variant],introduction()+note((isAir?'保留计算边界，试算数据单列。':'排除计算边界与指定风量。')+
      '新建 '+m.airways+' 段，合计 '+len(m.total_length_m)+'。原联用会话保持不变。')+
      field('新会话名',txt('airName','输入不重复的名称',80))+pathRow(file)+note('回件需按新风路标识另行核对。'),
      action('detail','返回','left')+action('save','校验并新建','check',true));
    $('airName').value=plan.name.slice(0,36)+'-'+titles[variant];
  }
  async function publish(){
    const name=$('airName').value.trim();
    if(!name)throw Error('请填写新会话名。');
    const data=await call('air_fork',{...source(),file,variant,new_session:name,preview_sha256:plan.preview_sha256});
    created[variant]=name;
    home().sessions=[data,...home().sessions.filter(x=>x.session!==data.session)];
    const next=variant==='air'?'physical':'air';
    const both=!!created[next];
    sheet('新会话已生成',note(both?'两套方案均已创建。可从对象属性中的“共用几何”核对和传递改动。':'原报告和联用会话均已保留。还可以用同一份补充表创建另一版。','okbox')+
      Object.keys(created).map(k=>'<div class="av-point"><b>'+titles[k]+'</b>'+esc(created[k])+'</div>').join('')+
      pathRow(data.working)+data.warnings.map(s=>note(s)).join(''),
      (both?action('view-'+next,'查看'+titles[next]):action(next,'再建'+titles[next],'plus'))+
      action('view-'+variant,'查看'+titles[variant],'right',true));
  }
  function handle(el,act){
    if(!act.startsWith('air-'))return false;
    const k=act.slice(4);
    if(k==='start')run('核对报告井巷',start);
    if(k==='blank'||k==='sample')run('生成版本对应的补充表',async()=>{
      const out=await call('air_template',{...source(),...(k==='sample'?{example:'linxi'}:{})});
      file=out.file;begin(k==='sample'?'已生成林溪练习。可直接核对或另行编辑。':'已生成空表。请填写并保存后再核对。');
    });
    if(k==='choose'&&native)run('选择 Word 补充表',async()=>{
      const out=await call('air_choose');
      if(out.paths.length){file=out.paths[0];begin();}
    });
    if(k==='folder'&&native)run('打开补充表所在目录',()=>call('air_folder',{file:$('airFile').value.trim()}));
    if(k==='check')run('复核几何、边界与独立试算',async()=>{
      file=$('airFile').value.trim();
      if(!file)throw Error('请先生成补充表或填入相对路径。');
      const data=await call('air_preview',{...source(),file});
      if(plan?.preview_sha256!==data.preview_sha256)created={};
      plan=data;detail();
    });
    if(k==='back')begin();
    if(k==='detail')detail();
    if(k==='air'||k==='physical')nameIt(k);
    if(k==='save')run('重建三端文件并核对来源',publish);
    if(k.startsWith('view-'))run('载入派生会话',async()=>{await open(created[k.slice(5)]);close();});
    return true;
  }
  return {start,handle};
};
