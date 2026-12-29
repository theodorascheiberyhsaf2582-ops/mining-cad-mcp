/* Report workflow in the desktop, Codex side panel and MCP App. */
'use strict';
window.MineStudies=({$,btn,esc,field,note,option,pathRow,modal,call,run,native,tag,home,open,guard,fail,project})=>{
  const invoke=(task,args={})=>call('study',{task,args});
  const button=(name,text,icon='',cls='framed',attr='')=>btn('rep-'+name,text,icon,cls,text,attr);
  const back=()=>button('home','报告首页','left');
  const done=()=>btn('close','关闭','','framed');
  const action=(name,label,ico='right')=>button(name,label,ico,'primary');
  const section=(t,b,expand=false)=>'<details class="rp-fold" '+(expand?'open':'')+'><summary>'+esc(t)+'</summary>'+b+'</details>';
  const line=(k,v)=>'<div class="rp-line"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>';
  const names={needs_inputs:'待补依据',native_pending:'待建原生件',native_ready:'已生成 H 版',session:'联用会话',batch:'联用批次',project:'报告项目'};
  const info=(file,help='')=>'<small class="rp-caption">'+esc(file)+'</small>'+help;
  const count=x=>Number.isFinite(x)?x.toLocaleString('zh-CN',{maximumFractionDigits:3}):'—';
  const size=n=>n<1024?n+' B':n<1048576?count(n/1024)+' KiB':count(n/1048576)+' MiB';
  const numPin=h=>String(h||'').slice(0,12);
  const chip=(s,i)=>'<span class="rp-kpi"><small>'+esc(s)+'</small><strong>'+esc(i)+'</strong></span>';
  const cards=rows=>'<div class="rp-cards">'+rows.map(x=>chip(...x)).join('')+'</div>';
  const parts={report:'主地质报告',basis:'设计条件',drifts:'井巷断面',systems:'配套工况',vent_settings:'初始风路条件',
    geo:'地质附表',support:'仅登记索引',mapping:'设计字段映射',tables:'钻孔四表映射',road:'露天道路'};
  const multi=['basis','geo','support'],extra=['geo','support','mapping','tables','road'];
  const where=name=>'data-name="'+esc(name)+'"';
  const val=key=>($('rp-'+key)?.value||'').trim();
  const entry=(key,value='',ph='',max=80)=>'<input id="rp-'+key+'" placeholder="'+esc(ph)+'" value="'+esc(value)+'" maxlength="'+max+'" autocomplete="off">';
  const toggle=(key,label,checked)=>'<label class="rp-toggle"><input type="checkbox" id="rp-'+key+'" '+(checked?'checked':'')+'>'+esc(label)+'</label>';
  const tabs=i=>'<div class="rp-steps">'+['准备资料','核对输入','生成成果','复查模型'].map((s,j)=>
    '<span class="'+(i===j?'here':i>j?'past':'')+'"><b>'+(j+1)+'</b>'+s+'</span>').join('')+'</div>';
  let last=null,opts={},sample=null,practice='',proof=null,timer=0,generation=0,view=null,page=0;
  function release(){
    clearTimeout(timer);generation++;
    if(view){view.dispose();view=null;}
    $('dialog').classList.remove('rp-wide','rp-visual');
  }
  function show(title,html,buttons='',visual=false){
    modal(title,'<div class="rp-panel">'+html+'</div>',buttons);
    $('dialog').classList.add('rp-wide');
    if(visual)$('dialog').classList.add('rp-visual');
  }
  function start(data){
    const scope=project?.();
    const stages=home()?.projects?.find(g=>g.name===scope)?.reportStages||[];
    const belongs=id=>stages.length?stages.some(s=>s.name===id):id===scope;
    if(scope)data={...data,rows:data.rows.filter(x=>belongs(x.project)),current:belongs(data.current?.project)?data.current:null};
    const active=data.current;
    const recent=data.rows.map(r=>button('recent','<span><b>'+esc(r.project)+'</b><small>'+
        esc(r.created.replace('T',' ').slice(0,16))+'　'+(r.teaching?'教学资料':'本机资料')+'</small></span><em>'+
        esc(names[r.reached==='project'?r.stage:r.reached])+'</em>','doc','rp-recent','data-key="'+esc(r.key)+'"')).join('');
    const latest=active?.ticket&&active.project&&(!active.done||!data.rows.some(r=>r.project===active.project))?
      '<div class="rp-job">'+esc(active.project)+' · '+(active.done?'最近一次任务':'正在生成')+
      button('continue','查看进度','sync','framed','data-ticket="'+esc(active.ticket)+'"')+'</div>':'';
    show(scope?scope+' · 报告建模':'报告建模',latest+
      '<div class="rp-intro"><small>地质报告　/　方案复核</small><h2>从一份报告开始</h2>'+
      '<p>整理条件、核对矿量，再按已有资料生成 3DMine 工程、井巷实体和初始风路。</p>'+
      '<div class="rp-row">'+action('blank','新建项目','plus')+button('example','生成林溪练习资料','book')+
      btn('wind-lab','增阻与加宽','wind','framed')+'</div></div>'+
      '<div class="rp-open">'+entry('project',stages[0]?.name||scope||'','输入已有报告项目名')+button('review','复查项目','search')+'</div>'+
      (recent?'<h3>最近生成</h3><div class="rp-recent-list">'+recent+'</div>':'')+
      info('工作区 · 文件在本机处理')+pathRow(home().workspace)+
      note('练习会在「工作台资料」中新建虚构的 Word 报告和配套 JSON。旧版项目可直接按目录名复查。'),
      (native?btn('legacy-project','独立报告工具','doc','framed'):'')+done());
  }
  function demo(mode){
    const full=mode==='all',simple=mode==='single';
    opts={project:'林溪-'+sample.report.split('/').at(-2).slice(-6)+'-'+({all:'联用',single:'查缺',base:'方案'}[mode]),
          report:simple?sample.report:sample.combined,combined:!simple,link:!simple,connect:full};
    if(full)Object.assign(opts,{drifts:sample.drifts,systems:sample.systems,vent_settings:sample.vent_settings});
    practice=mode;
    edit();
  }
  function source(k){
    const hasMany=multi.includes(k),spec=!hasMany&&k!=='report';
    const value=opts[k]||'';
    const filename=Array.isArray(value)?value.join('\n'):value;
    const el=hasMany?'<textarea id="rp-'+k+'" rows="1" placeholder="每行一份，最多 12 份">'+esc(filename)+'</textarea>':
      entry(k,filename,k==='report'?'例如  来源/勘查报告.docx':spec?'工作区内的 JSON 文件':'',240);
    return '<div class="rp-src"><label for="rp-'+k+'">'+esc(parts[k])+(k==='report'?'<strong> 必填</strong>':spec?'<small> JSON</small>':'')+
      '</label><div>'+el+(native?button('pick','选文件','folder','framed',where(k)):'')+'</div></div>';
  }
  function edit(){
    const prior=opts.previous||opts.existing,reuse=!!opts.existing,add=!!opts.previous;
    const locks=opts.locked||{};
    const fill=k=>locks[k]&&!multi.includes(k)?'':source(k);
    const branch=practice&&!prior?'<div class="rp-demo">'+tag('林溪 · 虚构教学')+['all','single','base'].map((k,i)=>
       button('sample',['完整联用','仅地质报告','报告含条件'][i],'',practice===k?'primary':'framed',where(k))).join('')+'</div>':'';
    const head=prior?note((add?'从「'+opts.previous+'」续建，继承已核对的报告、附件和选项。本轮只增加未列资料。':
      '复用「'+opts.project+'」的已核对方案，只建立新批次。')+' 基线 '+numPin(opts.expected_sha256)+'…'):'';
    show(add?'补资料另建一轮':reuse?'由已有方案联用':'准备建模资料',tabs(0)+branch+head+
      (!reuse?field('新项目名',entry('project',opts.project,'新建单层目录，保留已有项目')):'')+
      info(native?'填工作区相对路径，或点「选文件」。外部文件将复制到本机「工作台资料」。':'只填当前工作区相对路径，支持 DOCX、XLSX、文字 PDF、TXT、CSV、TSV。')+
      pathRow(home().workspace)+
      (!prior?source('report')+toggle('combined','主报告内已包含本轮设计条件',opts.combined):'')+
      (!reuse?fill('basis')+'<div class="rp-grid">'+fill('drifts')+fill('systems')+'</div>'+
      section('地质附表、钻孔映射与其他选项',extra.map(fill).join('')+(!prior?
        '<div class="rp-grid">'+field('H 版品位列名',entry('grade',opts.grade||'GRADE','GRADE',8))+
        toggle('basic','只做基础成果，略过 Word 和 PDF',opts.basic)+'</div>':''),extra.some(k=>opts[k])):'')+
      '<div class="rp-join">'+(!reuse?toggle('link','按已有条件继续生成联用批次',opts.link):'')+
      '<div id="rp-branch">'+source('vent_settings')+
      '<div class="rp-grid">'+field('新批次名',entry('batch',opts.batch,reuse?'必填':'默认与新项目同名'))+
      field('新会话名',entry('session',opts.session,'默认与新批次同名'))+'</div>'+
      toggle('connect','建立三端联用会话，需要井巷和风路条件',opts.connect)+
      info('风路条件填写摩擦系数及出处。缺少时仅核对现有资料，系统不会代填。')+'</div></div>',
      back()+action('preview','预检资料','check'));
    const sync=()=>{
      $('rp-branch').hidden=!reuse&&!$('rp-link').checked;
      $('rp-session').disabled=!$('rp-connect').checked;
    };
    $('rp-link')?.addEventListener('change',sync);$('rp-connect').addEventListener('change',sync);sync();
  }
  function gather(){
    if(!opts.existing)opts.project=val('project');
    for(const key in parts){
      if(!$('rp-'+key))continue;
      const v=val(key);
      if(!v)delete opts[key];
      else opts[key]=multi.includes(key)?v.split(/\r?\n/).map(p=>p.trim()).filter(Boolean):v;
    }
    for(const key of ['combined','basic','connect','link'])if($('rp-'+key))opts[key]=$('rp-'+key).checked;
    if($('rp-grade'))opts.grade=val('grade').toUpperCase()||'GRADE';
    opts.batch=val('batch');opts.session=val('session');
  }
  function args(){
    gather();
    if(!opts.project)throw Error('请填写本轮项目名。');
    if(!opts.previous&&!opts.existing&&!opts.report)throw Error('请选择主地质报告。');
    const obj={project:opts.project};
    for(const k of ['previous','existing','expected_sha256','grade','combined','basic',...Object.keys(parts)])
      if(k!=='vent_settings'&&opts[k])obj[k]=opts[k];
    if(opts.link||opts.existing){
      if(opts.existing&&!opts.batch)throw Error('请填写新的联用批次名。');
      obj.batch=opts.batch||obj.project;
      if(opts.vent_settings)obj.vent_settings=opts.vent_settings;
      if(opts.connect){
        if(!obj.vent_settings)throw Error('联用会话需填写风路条件。也可以取消建立会话，先生成可核对的几何成果。');
        obj.session=opts.session||obj.batch;
      }
    }
    return obj;
  }
  function check(a,p){
    proof={...a,input_sha256:p.input_sha256};
    const files=p.files.map(f=>'<div class="rp-file"><span>'+esc(f.label)+'</span><b>'+esc(f.name)+'</b><small>'+
      esc((f.records==null?size(f.bytes):f.records+' 条非空记录')+'　·　'+numPin(f.sha256))+'</small></div>').join('');
    const list=section('文件摘要与用途',p.files.map(f=>line(f.label,f.name)+pathRow(f.sha256)).join('')+
      line('本轮预检','SHA-256')+pathRow(p.input_sha256));
    show('核对输入 · '+p.project,tabs(1)+
      (p.prior_sha256?line('已复查基线',numPin(p.prior_sha256)+'…'):'')+
      (files?'<div class="rp-files">'+files+'</div>':'')+
      line('项目',p.project)+(p.batch?line('联用批次',p.batch):'')+(p.session?line('工作副本',p.session):'')+
      (p.plan?line('现有专题',p.plan.applications.join('、')):'')+
      p.notes.map(t=>note(t)).join('')+list+
      note('只向新目录写入成果，不打开商业软件。原生重算需要在相应软件中另行核对。'),
      button('back','修改资料','left')+action('build','开始生成','play'));
  }
  function waiting(ticket,project){
    show('正在处理 · '+project,tabs(2)+
      '<div class="rp-progress"><div class="spin"></div><h2 id="rp-progress">正在核对本轮资料</h2>'+
      '<p id="rp-clock"></p></div>'+note('可以关闭这个对话框，在报告首页查看进度。请保留工作台进程，逐段生成实体可能需要几分钟。'),done());
    const id=generation;
    const poll=async()=>{
      if(id!==generation||!$('dialog').open)return;
      try{
        const data=await invoke('poll',{ticket});
        if(id!==generation||!$('dialog').open)return;
        if(data.done){
          if(data.result)return result(data.result);
          show('本轮待复查',note(data.error||'未能确认建模结果。','warnbox')+
            line('项目名',project)+note('已有目录不会被覆盖。若项目已生成，可按项目名复查。'),back()+
            button('find','复查本轮','search','framed',where(project)));
          return;
        }
        $('rp-progress').textContent=data.step;
        $('rp-clock').textContent='本机处理中　·　已用 '+data.seconds+' 秒';
        timer=setTimeout(poll,1050);
      }catch(err){if(id===generation)fail(err);}
    };
    timer=setTimeout(poll,320);
  }
  const issues=r=>(r.issues||[]).map(q=>'<div class="rp-issue">'+
    '<div>'+tag(q['类型'])+' <b>'+esc(q['事项'])+'</b> '+esc((q['数值']||'')+(q['单位']||''))+'</div>'+
    '<p>'+esc(q['原因或核对内容'])+'</p><small>'+esc(q['下一步'])+'</small>'+
    (q['查看文件']?pathRow(q['查看文件']):'')+'</div>').join('');
  function result(data){
    last=data;page=0;
    const r=data.report,n=r.native,l=data.linked,s=data.session,b=l?.results||{},shared=b.shared,vent=b.ventsim;
    const metrics=Object.entries(r.metrics||{}).map(([k,v])=>[k,count(v[0])+' '+v[1]]);
    const state=names[r.stage]||'待核查';
    const headline='<div class="rp-summary"><div>'+tag(r.teaching?'虚构教学':'本机资料')+' '+tag(state,n?'ok':'')+
      '<h2>'+esc(data.project)+'</h2><small>'+esc([r.mode,r.balance==='balanced'?'矿量收支相符':'矿量待核',
       n?n.scene_count+' 个 H 版场景':'',n?n.block_count+' 个原块':''].filter(Boolean).join('　·　'))+'</small></div>'+
      (n?action('scene','查看三维','cube'):'')+'</div>';
    const prior=r.urgent?' · 优先处理 '+r.urgent+' 项':'';
    const watch=r.tasks?'<div class="rp-job">'+esc('复核事项 '+r.tasks+' 项'+prior)+button('issues','逐项查看','search')+'</div>':'';
    const reveals=(target,label)=>native?button('show',label,'folder','framed',where(target)):'';
    const output=section('成果位置与版本',line('报告项目','SHA-256')+pathRow(r.index)+pathRow(r.baseline_sha256)+
      (n?line('3DMine 原生','SHA-256')+pathRow(n.index)+pathRow(n.native_sha256):'')+
      (l?line('联用批次','SHA-256')+pathRow(l.index)+pathRow(l.sha256):'')+
      (s?line('工作副本','第 '+s.no+' 版')+pathRow(s.working)+pathRow(s.revision):'')+
      '<div class="rp-row">'+reveals('report','报告目录')+(n?reveals('native','原生目录'):'')+
      (l?reveals('linked','联用目录'):'')+'</div>',!n);
    const sectionAction=n&&r.mode==='地下'?
      '<div class="rp-job rp-good"><span>'+esc(r.input_counts?.drifts?'沿用原断面，单独核对风路系数':'按中心线补录断面，无需手写 JSON')+'</span>'+
      button('sec-load',r.input_counts?.drifts?'补录风路条件':'录入井巷断面','pen','framed',
        'data-project="'+esc(data.project)+'" data-pin="'+esc(r.baseline_sha256)+'"')+'</div>':'';
    const route=l?'<h3>联用批次　'+esc(l.batch)+'</h3>'+
      line('已核对文件',count(l.files)+' 个')+
      (shared?line('共用井巷',count(shared.requested)+' 段　·　'+count(shared.total_length_m)+' m')+
       line('SolidCraft 总装',shared.assembly_verified?'已核对':'待核对'):'')+
      (vent?line('Ventsim',vent.initial_verified?'初始 VSM 已核对':'待补条件或组件')+
      line('通风网络',count(vent.metrics?.nodes)+' 节点　·　'+count(vent.metrics?.airways)+' 风路　·　'+count(vent.metrics?.cycles)+' 环')+
      note(vent.metrics?.cycles===0?'没有闭合回风环路。仅核对初始模型，不能据此判断风量。':'尚未执行原生 F5，须另行核对边界和解算结果。','warnbox')+
      section('风路条件与注意事项',[...(vent.missing||[]),...(vent.review||[]),...(vent.warnings||[])].map(s=>note(s)).join('')):'')+
      (b.cad?line('CAD','DXF 已核对'):'')+(b.gis?line('GIS','已生成交换文件'):''):'';
    const nav=s?'<div class="rp-job rp-good"><span><b>'+esc(s.session)+'</b>　·　第 '+esc(s.no)+' 版</span>'+
      action('open','进入井巷联动','sync')+action('air','补充风网','wind')+'</div>':'';
    show('报告成果',tabs(3)+headline+watch+(metrics.length?cards(metrics):'')+
      (data.notes||[]).filter(t=>!vent||!t.includes('未执行 Ventsim')).map(t=>note(t)).join('')+
      route+nav+sectionAction+section('各阶段状态',(r.step_status||[]).map(v=>line(v.step,v.status)).join(''))+
      output+note('文件核对只说明资料和几何的一致性。工况缺口、许可和专业审查须分别处理。'),
      back()+(n?button('reuse','新建联用批次','layers'):'')+button('add','补件续建','plus',n?'framed':'primary'));
  }
  function showIssues(r,p){
    page=p;
    const filter=r.tasks?'第 '+(p+1)+' 至 '+(p+r.issues.length)+' 项　/　共 '+r.tasks+' 项':'本轮没有待办';
    show('复核事项 · '+last.project,info(filter)+issues(r),button('result','返回成果','left')+
      (p>0?button('prev','上一页','left'):'')+(r.next_offset!=null?button('next','下一页','right'):''));
  }
  function pinned(){
    return {project:last.project,baseline_sha256:last.report.baseline_sha256};
  }
  async function readScene(key){
    const r=last.report,n=r.native;
    const ref=await invoke('scene',{...pinned(),native_sha256:n.native_sha256,scene:key});
    const raw=new Uint8Array(ref.bytes);
    for(let at=0;at<ref.bytes;){
      const data=await invoke('piece',{key:ref.key,offset:at,size:128*1024});
      const part=Uint8Array.from(atob(data.base64),x=>x.charCodeAt(0));
      if(at!==data.offset||!part.length)throw Error('场景数据不完整，请重新核对。');
      raw.set(part,at);at+=part.length;
    }
    if(globalThis.crypto?.subtle){
      const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',raw));
      if(Array.from(bytes,x=>x.toString(16).padStart(2,'0')).join('')!==ref.key)throw Error('原生场景数据校验失败。');
    }
    const scene=await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
    if(scene.schema!=='mine-study-scene/1'||scene.project!==last.project||scene.scene!==key||
       scene.native_sha256!==n.native_sha256||scene.baseline_sha256!==r.baseline_sha256)throw Error('场景版本不一致，请重新核对。');
    displayScene(scene);
  }
  function displayScene(data){
    const t=data.totals;
    const angles=[['iso','轴测'],['top','俯视'],['side','正视'],['east','侧视']].map(([k,label])=>
      button('angle',label,'','','data-report-angle="'+k+'"')).join('');
    show('三维核对 · '+data.project,
      '<div class="rp-tools"><select id="rp-scene" aria-label="原生专题">'+
      data.menu.map(m=>option(m.key,m.label,m.key===data.scene)).join('')+'</select><div>'+angles+
      button('fit','全图','fit','')+'</div></div>'+
      '<div class="rp-layout"><div class="rp-drawing" tabindex="0"><div id="rp-view"></div>'+
      '<div class="rp-badge">'+esc(data.teaching?'教学复核':'方案复核')+' · '+esc(data.title)+'</div>'+
      '<div id="reportScale"></div></div><div class="rp-layers"><h3>图层与图元数</h3><div id="rp-legend"></div>'+
      '<div id="rp-selection"></div></div></div>'+
      '<div class="rp-bottom"><span>'+esc(count(t.meshes)+' 个网格　·　'+count(t.faces)+' 个三角面　·　'+count(t.lines)+' 条线')+
      '</span><span>左键旋转　右键平移　滚轮缩放</span></div>'+
      section('原生场景来源', (data.evidence?.crs?line('平面坐标',data.evidence.crs)+line('高程基准',data.evidence.z_datum):'')+
        (data.evidence?.blocks?line('按八角点唯一对应的原块',data.evidence.located+' / '+data.evidence.blocks):'')+
        Object.entries(data.sources).map(([k,h])=>line(k,'SHA-256')+pathRow(h)).join('')),
      button('result','返回成果','left')+(last.session?action('open','进入井巷联动','sync'):'')+done(),true);
    const showItem=item=>{
      $('rp-selection').classList.toggle('rp-chosen',!!item);
      $('rp-selection').parentElement.scrollTop=0;
      const ranges=item&&item.world.lo.map((lo,i)=>[lo,item.world.hi[i]].map(v=>Number(v.toFixed(3))).join(' – '));
      const r=item?.meta,descr=r&&({block:'原地块',stope:'采场',axis:'轴线',route:'井巷'})[r.kind];
      const source=s=>s?'<div class="rp-cell"><small>'+esc(s.file)+'</small><b title="'+esc(s.location)+'">'+esc(s.label)+'</b></div>':'';
      const detail=!r?'':r.kind==='block'?
        line('品位',count(r.grade_pct)+' %')+line('体积质量',count(r.density)+' t/m³')+
        line('原地体积',count(r.volume_m3)+' m³')+line('原地吨数',count(r.in_situ_t)+' t')+
        (r.grade_pct_source?info('品位出处')+source(r.grade_pct_source):''):
        (r.kind==='route'?line('路线轴长',count(r.length_m)+' m')+line('断面',r.profile)+
        line('宽 × 高',[r.width_m,r.height_m].map(count).join(' × ')+' m')+
        (r.conditions?info(r.conditions):''):'')+
        (r.kind==='stope'&&Number.isFinite(r.volume_m3)?line('采场体积',count(r.volume_m3)+' m³'):'')+source(r.source);
      $('rp-selection').innerHTML=item?'<h3>'+esc(r?descr+' · '+r.id:item.layer+' · '+item.num)+'</h3>'+detail+
        (r?info(item.layer):'')+
        ['东坐标 m','北坐标 m','高程 m'].map((s,i)=>'<small>'+s+'</small><b>'+esc(ranges[i])+'</b>').join('')+
        button('focus','定位图元','aim'):note('点选图元读取坐标范围。隐藏外围图层，可查看内部井巷和采场。');
    };
    view=new window.MineReportView($('rp-view'),data,showItem);
    showItem(null);
    $('rp-legend').innerHTML=[...view.groups.values()].map(g=>'<label><input type="checkbox" value="'+esc(g.key)+'" '+
        (view.layers[g.key]?'checked':'')+'><i style="background:'+g.color+'"></i>'+esc(g.name)+'<small>'+g.items.length+'</small></label>').join('');
    $('rp-legend').onchange=e=>view.toggle(e.target.value,e.target.checked);
    $('rp-scene').onchange=e=>{
      const next=e.target.value;e.target.value=data.scene;
      run('复核原生场景',()=>readScene(next));
    };
  }
  const sections=window.MineSections({$,esc,option,field,button,action,show,note,info,cards,line,invoke,run,extra:section,
    next:r=>{
      const suffix='-'+r.preview_sha256.slice(0,6);
      const name=last.project.slice(0,69)+(r.existing_drifts?'-风路':'-断面')+suffix;
      opts={...r.next,locked:last.report.input_counts,link:true,connect:r.status==='ready_initial'&&r.segments<=250,
        batch:name,session:name,project:r.next.project||name};
      practice='';edit();
    }
  });
  function step(el,k){
    const name=el.dataset.name;
    if(k.startsWith('sec-'))return sections.handle(el,k);
    if(k==='home'){guard();return run('读取报告记录',async()=>start(await invoke('recent')));}
    if(k==='blank'){
      const scope=project?.(),group=home()?.projects?.find(g=>g.name===scope);
      opts={link:true,project:group?.members?'':scope||''};sample=null;practice='';return edit();
    }
    if(k==='example')return run('生成林溪 Word 报告和配套附件',async()=>{sample=await invoke('example');demo('all');});
    if(k==='sample')return demo(name);
    if(k==='pick')return run('读取所选资料',async()=>{
      const list=(await invoke('choose',{role:name})).paths;
      $('derror').hidden=true;
      if(list.length)$('rp-'+name).value=multi.includes(name)?[val(name),...list].filter(Boolean).join('\n'):list[0];
    });
    if(k==='preview'){
      const a=args();
      return run('读取指定文件和复核输入版本',async()=>check(a,await invoke('preview',a)));
    }
    if(k==='build')return run('开始建模',async()=>{
      const next=await invoke('start',proof);waiting(next.ticket,next.project);
    });
    if(k==='continue')return waiting(el.dataset.ticket,'最近任务');
    if(k==='recent'||k==='find'||k==='review')return run('复查本轮基线和全部成果',async()=>{
      const target=k==='recent'?{key:el.dataset.key}:{project:name||val('project')};
      if(!target.key&&!target.project)throw Error('请输入需要核对的报告项目名。');
      result(await invoke('review',target));
    });
    if(k==='reuse'||k==='add'){
      const a=last.report;
      opts={expected_sha256:a.baseline_sha256,link:true};
      if(k==='reuse'){opts.project=last.project;opts.existing=true;}
      else{
        opts.previous=last.project;opts.locked=a.input_counts||{};
        if(sample&&practice==='single'&&a.teaching&&proof?.report===sample.report&&last.input_sha256===proof.input_sha256){
          Object.assign(opts,{project:last.project.slice(0,77)+'-补件',basis:[sample.basis],drifts:sample.drifts,systems:sample.systems,
                              vent_settings:sample.vent_settings,connect:true});
        }
      }
      practice='';edit();return;
    }
    if(k==='show')return run('复查并打开成果目录',async()=>{
      const query={...pinned(),kind:name};
      if(name==='native')query.native_sha256=last.report.native.native_sha256;
      if(name==='linked'){query.batch=last.linked.batch;query.batch_sha256=last.linked.sha256;}
      await invoke('reveal',query);$('derror').hidden=true;
    });
    if(k==='issues')return showIssues(last.report,0);
    if(k==='next'||k==='prev')return run('复核任务清单',async()=>{
      const offset=page+(k==='next'?12:-12),r=await invoke('review',{...pinned(),offset});
      showIssues(r.report,offset);
    });
    if(k==='scene')return run('读取本轮原生场景',()=>readScene(last.report.native.block_count?'overlay':'overview'));
    if(k==='angle')return view.orientation(el.dataset.reportAngle);
    if(k==='fit')return view.fit();
    if(k==='focus')return view.focus();
    if(k==='result')return result(last);
    if(k==='back')return edit();
    if(k==='open'||k==='air'){
      guard();
      return run('复查并载入井巷联动',()=>open(last.session.session,k==='air'));
    }
  }
  return {
    release,
    showHome:async()=>start(await invoke('recent')),
    showRecord:async key=>result(await invoke('review',{key})),
    showProject:async t=>result(await invoke('review',{project:t.project,...(t.baseline_sha256?{baseline_sha256:t.baseline_sha256}:{})})),
    handle(el,action){
      if(!action.startsWith('rep-'))return false;
      step(el,action.slice(4));
      return true;
    }
  };
};
