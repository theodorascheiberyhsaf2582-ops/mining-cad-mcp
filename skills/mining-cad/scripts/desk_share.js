/* Common-axis geometry travels separately from solver conditions and saved flow readings. */
'use strict';
window.MineShare=({$,btn,esc,field,note,txt,option,modal,close,call,run,toast,state,opened,assertClean,draftGuard})=>{
  const button=(action,label,primary=false)=>btn(action,label,'',primary?'primary':'framed');
  const cancel=button('close','取消');
  const tag=s=>s.session+' · 第 '+s.no+' 版';
  const ids=rows=>rows.map(i=>'V'+String(i).padStart(3,'0')).join('、');
  const caption=(k,v)=>'<div><small>'+esc(k)+'</small><strong>'+esc(v)+'</strong></div>';
  const same=(s,t)=>s.source_sha256&&s.source_sha256===t.source_sha256;
  const linked=(s,t)=>s.air_family&&s.air_family===t.air_family&&s.air_variant!==t.air_variant;
  const paired=(s,t)=>linked(s,t)||s.example==='yunxiu_air'&&t.example==='yunxiu_physical'||
    s.example==='yunxiu_physical'&&t.example==='yunxiu_air';
  const available=(s,t)=>s&&t&&s.session!==t.session&&s.kind===t.kind&&s.teaching===t.teaching&&
    (same(s,t)||paired(s,t));
  let sheet=null,dispose=null;
  function release(){
    if(dispose)dispose();
    dispose=null;
    $('dialog').classList.remove('share-wide');
  }
  async function start(){
    const s=assertClean(),{sessions}=await call('home');
    if(sessions.find(t=>t.session===s.session)?.revision!==s.revision)throw Error('当前版本已变动，请先刷新。');
    const peers=sessions.filter(t=>available(s,t)).sort((a,b)=>Number(paired(s,b))-Number(paired(s,a)));
    if(!peers.length){
      const suggest=s.example==='yunxiu_air'?'新建或打开云岫实体井巷会话。':
        s.example==='yunxiu_physical'?'新建或打开云岫通风教学会话。':'可先从版本历史另建一个同源方案。';
      modal('共用几何',note('当前工作区尚无可配对的会话。'+suggest)+note('支持同一封存来源、同一补充表的实体与通风版，或云岫的两种教学会话。'),
        button('close','关闭')+button(s.example?'new':'history',s.example?'新建会话':'版本历史',true));
      return;
    }
    sheet={s,peers,sessions,i:0,reversed:false};
    select();
  }
  function direction(){
    const {s,peers,i,reversed}=sheet;
    return reversed?[peers[i],s]:[s,peers[i]];
  }
  function arrow(a,b){
    return '<div class="share-direction">'+caption('提供几何',tag(a))+
      '<span aria-hidden="true">→</span>'+caption('保留工况',tag(b))+'</div>';
  }
  function select(){
    const {peers,i}=sheet;
    const choice=field('配对会话','<select id="sharePeer">'+peers.map((t,j)=>option(j,tag(t),i===j)).join('')+'</select>');
    modal('共用几何',choice+'<div id="shareDirection"></div>'+
      '<div class="share-turn">'+btn('shareSwap','交换方向','sync','link')+'</div>'+
      note('按最新已保存版本核对，以接收方为基础另建方案。坐标与断面逐项对照，保留接收方的风阻参数和定风量。')+
      note('不传递存档风量，不覆盖两边的原文件。'),cancel+button('shareInspect','检查差异',true));
    const render=()=>{
      const [a,b]=direction();
      $('shareDirection').innerHTML=arrow(a,b)+
        (linked(a,b)?note('同一来源与补充表。只传递共用实体轴线和断面，外部支路留在通风方案内。'):paired(a,b)?note('跨模型核对 196 条共用轴线。仅通风网含 3 条虚拟边界。'):'');
    };
    $('sharePeer').onchange=e=>{sheet.i=Number(e.target.value);sheet.name=sheet.reason='';render();};
    render();
  }
  function fieldRow(f,i){
    const kind=f.kind==='conflict'?'双方都有改动':f.kind==='source'?'来自提供方':'接收方已有改动';
    const badge=f.use==='source'?'传入':f.use==='target'?'保留':'待选择';
    const coord=xs=>xs.map(String).join(xs.length===3?' / ':' × ');
    const edit=f.kind!=='conflict'?'':field(f.label+' · 采用',
      '<select data-share-pick="'+i+'">'+option('','请选择',!f.use)+option('source','提供方',f.use==='source')+
      option('target','接收方',f.use==='target')+'</select>');
    return '<article class="share-field '+(f.kind==='conflict'?'dispute':'')+'"><header>'+
      '<b>'+esc(f.label)+' / m</b><small>'+kind+' · '+badge+'</small></header>'+
      '<div class="share-coords">'+caption('共同基准',coord(f.baseline))+caption('提供方',coord(f.source))+
      caption('接收方',coord(f.target))+'</div>'+edit+'</article>';
  }
  function rows(r){
    const marked=r.fields.map((f,i)=>({f,i}));
    const conflict=marked.filter(p=>p.f.kind==='conflict');
    const rest=marked.filter(p=>p.f.kind!=='conflict');
    const render=arr=>arr.map(({f,i})=>fieldRow(f,i)).join('');
    let html=render(conflict)+render(rest.slice(0,5));
    if(rest.length>5)html+='<details><summary>其余 '+(rest.length-5)+' 处差异</summary>'+render(rest.slice(5))+'</details>';
    return html;
  }
  function decide(){
    return Array.from($('dcontent').querySelectorAll('[data-share-pick]'),el=>{
      if(!el.value)throw Error('请为每个冲突选择一方的完整坐标或断面。');
      return {key:sheet.r.fields[Number(el.dataset.sharePick)].key,use:el.value};
    });
  }
  async function inspect(picks=[]){
    assertClean();
    const [a,b]=direction();
    const args={session:a.session,revision:a.revision,target_session:b.session,target_revision:b.revision,decisions:picks};
    const r=await call('share_preview',args);
    Object.assign(sheet,{r,args});
    review();
  }
  function review(){
    const {r}=sheet,ready=r.state==='ready',pending=r.state==='conflict';
    const metrics=[['共用轴线',r.shared_axes],['共用节点',r.shared_nodes],['传入项',pending?'待定':r.adopted.length],
      ['联动井巷',pending?'待定':r.geometry_ids.length]].map(pair=>caption(...pair)).join('');
    const info=pending?'有 '+r.unresolved.length+' 处冲突。为每一处选择一方的完整值，再核对联动范围。':
      ready?'将更新 '+ids(r.geometry_ids)+'。两份原件不变。':
      r.fields.length?'改动均保留在接收方，本轮无需另建方案。':'共用几何逐项一致，无需另建方案。';
    const links=r.linked_target_only.length?note('接收方专属段也连接了本次移动的节点，将一同调整端点。'+ids(r.linked_target_only),'warnbox'):'';
    const friction=r.retained_friction.length?note('以下井巷的摩擦系数有差异，保留接收方的数值。'+ids(r.retained_friction)):'';
    const parts=r.source_only.length||r.target_only.length?
      note('提供方独有 '+r.source_only.length+' 段不传入，接收方独有 '+r.target_only.length+' 段继续保留。'):'';
    const report=ready?btn('shareMap','查看受影响井巷和试算','layers','framed full'):'';
    modal('共用几何 · '+(pending?'处理冲突':ready?'核对差异':'核对完成'),
      arrow(r.source,r.target)+'<div id="shareSummary"><div class="share-metrics">'+metrics+'</div>'+
      note(info,pending?'warnbox':'okbox')+links+'</div><div role="status" id="shareStale" hidden>'+
      note('选择已变动。请点“重新核对”更新联动范围和试算结果。','warnbox')+'</div>'+
      '<div class="share-items">'+rows(r)+'</div>'+parts+friction+report,
      button('shareSelect','返回')+button('shareCheck','重新核对',true)+
      (pending?'':button(ready?'shareForm':'close',ready?'另建方案':'完成',true)));
    $('dialog').classList.add('share-wide');
    const recheck=$('dactions').querySelector('[data-do="shareCheck"]');
    recheck.hidden=!pending;
    for(const el of $('dcontent').querySelectorAll('[data-share-pick]'))el.onchange=()=>{
      $('shareSummary').hidden=true;
      $('shareStale').hidden=false;
      el.closest('.share-field').querySelector('header small').textContent='双方都有改动 · '+
        (el.value==='source'?'拟传入':el.value==='target'?'拟保留':'待选择');
      recheck.hidden=false;
      const next=$('dactions').querySelector('[data-do="shareForm"],[data-do="close"]');
      if(next)next.hidden=true;
      const map=$('dcontent').querySelector('[data-do="shareMap"]');
      if(map)map.hidden=true;
    };
  }
  function map(){
    modal('接收方 · 变更预览','<div id="mcResult"></div>',button('shareBack','返回差异')+button('shareForm','另建方案',true));
    $('dialog').classList.add('mc-wide');
    dispose=window.MineCompare.mount($('mcResult'),sheet.r.comparison);
  }
  function form(){
    const {r}=sheet;
    if(r.state!=='ready'||!r.preview_sha256)throw Error('请先核对差异。');
    const prefix=Array.from(r.target.session).slice(0,30).join('')+'-联用';
    const before=new Set(sheet.sessions.map(s=>s.session.toLowerCase()));
    let proposal=prefix;
    for(let i=2;before.has(proposal.toLowerCase());i++)proposal=prefix+'-'+i;
    modal('另建联用方案',arrow(r.source,r.target)+note('传入 '+r.adopted.length+' 项几何，将重建 '+r.geometry_ids.length+' 段关联井巷。')+
      field('新会话名称',txt('shareNew','请输入新名称'))+
      field(r.teaching?'说明（选填）':'变更依据（必填）',txt('shareReason','记录本次采用的方案',256))+
      note('创建全新工作副本。原会话和已保存的风量不变，新方案要单独核对工况并在 Ventsim 中重算。','warnbox'),
      button('shareBack','返回差异')+button('shareCreate','创建并打开',true));
    $('shareNew').value=sheet.name||proposal;
    $('shareReason').value=sheet.reason||'';
    $('shareNew').oninput=e=>sheet.name=e.target.value;
    $('shareReason').oninput=e=>sheet.reason=e.target.value;
  }
  async function create(){
    assertClean();
    const {args,r}=sheet;
    const name=$('shareNew').value.trim(),reason=$('shareReason').value.trim();
    if(!name)throw Error('请填写新会话名称。');
    if(!r.teaching&&!reason)throw Error('请填写变更依据。');
    const result=await call('share_fork',{...args,new_session:name,reason,preview_sha256:r.preview_sha256});
    const focus=r.geometry_ids.includes(state().selected)?state().selected:r.geometry_ids[0];
    close();
    await opened(result,focus);
    toast('已新建 '+result.session+' · 保留原会话和原风量记录');
  }
  function handle(action){
    switch(action){
      case 'share':draftGuard();run('配对共用几何',start);break;
      case 'shareSwap':sheet.reversed=!sheet.reversed;sheet.name=sheet.reason='';select();break;
      case 'shareSelect':select();break;
      case 'shareInspect':run('核对共用节点与断面',()=>inspect());break;
      case 'shareCheck':run('按选择重新核对',()=>inspect(decide()));break;
      case 'shareBack':review();break;
      case 'shareMap':map();break;
      case 'shareForm':form();break;
      case 'shareCreate':run('重建并回读独立方案',create);break;
      default:return false;
    }
    return true;
  }
  return {handle,release,available};
};
