/* Report workflow in the desktop, Codex side panel and MCP App. */
'use strict';
window.MineStudies=({$,btn,esc,field,note,option,pathRow,modal,call,run,native,tag,home,open,guard,fail,project,completed,printSheet})=>{
  const invoke=(task,args={})=>call('study',{task,args});
  const button=(name,text,icon='',cls='framed',attr='')=>btn('rep-'+name,text,icon,cls,text,attr);
  const back=()=>button('home','报告首页','left');
  const done=()=>btn('close','关闭','','framed');
  const action=(name,label,ico='right')=>button(name,label,ico,'primary');
  const section=(t,b,expand=false)=>'<details class="rp-fold" '+(expand?'open':'')+'><summary>'+esc(t)+'</summary>'+b+'</details>';
  const line=(k,v)=>'<div class="rp-line"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>';
  const names={needs_inputs:'待补依据',native_pending:'待建原生件',native_ready:'已生成原生文件',session:'联用会话',batch:'联用批次',project:'报告项目'};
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
      '<div class="rp-row">'+action('blank','从报告建模','plus')+button('example','生成林溪练习资料','book')+
      btn('wind-lab','增阻与加宽','wind','framed')+'</div></div>'+
      '<div class="rp-open">'+entry('project',stages[0]?.name||scope||'','输入已有报告项目名')+button('review','复查项目','search')+'</div>'+
      (recent?'<h3>最近生成</h3><div class="rp-recent-list">'+recent+'</div>':'')+
      info('工作区 · 文件在本机处理')+pathRow(home().workspace)+
      note('练习会在「工作台资料」中新建虚构的 Word 报告和配套 JSON。旧版项目可直接按目录名复查。'),
      (native?btn('legacy-project','独立报告工具','doc','framed'):'')+done());
  }
  function demo(mode){
    const full=mode==='all',simple=mode==='single';
    const auto=k=>'林溪-'+sample.report.split('/').at(-2).slice(-6)+'-'+({all:'联用',single:'查缺',base:'方案'}[k]);
    const custom=practice&&val('project')&&val('project')!==auto(practice)?val('project'):'';
    opts={project:custom||auto(mode),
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
    return '<div class="rp-src"><label for="rp-'+k+'"><b>'+esc(parts[k])+'</b>'+(spec?' <small>JSON</small>':'')+
      ' <span id="rp-need-'+k+'"></span></label><div><div class="rp-pathbox">'+el+
      '<div class="rp-attachments"></div></div>'+(native?button('pick','选文件','folder','framed',where(k)):'')+'</div></div>';
  }
  function filesIn(value){
    return value.split(/\r?\n/).map(s=>s.trim()).filter(Boolean);
  }
  function attachments(k,update){
    const input=$('rp-'+k);
    if(!input)return;
    const box=input.parentElement.querySelector('.rp-attachments');
    const edit=()=>{input.hidden=false;box.hidden=true;input.focus();};
    const show=()=>{
      const list=filesIn(input.value);
      input.hidden=!!list.length;box.hidden=!list.length;
      box.replaceChildren();
      list.forEach((path,i)=>{
        const name=path.split(/[\\/]/).at(-1)||path;
        const part=document.createElement('div');
        const label=document.createElement('button');
        label.type='button';label.textContent=name;label.title='编辑路径 · '+path;
        label.onclick=edit;
        const remove=document.createElement('button');
        remove.type='button';remove.textContent='×';
        remove.title='从本轮移除 '+name;remove.setAttribute('aria-label',remove.title);
        remove.onclick=()=>{
          list.splice(i,1);input.value=list.join('\n');show();update();
          (box.querySelector('button')||input).focus();
        };
        part.append(label,remove);box.append(part);
      });
    };
    input.addEventListener('input',update);
    input.addEventListener('change',()=>{show();update();});
    input.addEventListener('blur',show);
    input.closest('.rp-src').querySelector('label').onclick=e=>{e.preventDefault();edit();};
    show();
  }
  function owner(){
    const name=project?.(),g=home()?.projects?.find(g=>g.name===name);
    if(!g||g.members||g.report||g.view==='yunxiu'||last?.project===name)return '';
    return g.name;
  }
  function edit(){
    const prior=opts.previous||opts.existing,reuse=!!opts.existing,add=!!opts.previous;
    const locks=opts.locked||{};
    const fill=k=>locks[k]&&!multi.includes(k)?'':source(k);
    const branch=practice&&!prior?'<div class="rp-demo">'+tag('林溪 · 虚构教学')+['all','single','base'].map((k,i)=>
       button('sample',['完整联用','仅地质报告','报告含条件'][i],'',practice===k?'primary':'framed',where(k))).join('')+'</div>':'';
    const inherited=Object.entries(locks).filter(([k,n])=>parts[k]&&n>0)
      .map(([k,n])=>'<span>'+esc(parts[k]+(n>1?' × '+n:''))+'</span>').join('');
    const urgent=last?.report?.urgent;
    const head=prior?'<div class="rp-retain">'+
      '<b>'+esc((add?'续建自「'+opts.previous:'复用「'+opts.project)+'」')+'</b>'+
      (urgent?'<strong>'+esc(urgent)+' 项优先复核</strong>':'')+
      '<small title="'+esc(opts.expected_sha256)+'">基线 '+numPin(opts.expected_sha256)+'…</small>'+
      (add?'<div>沿用原件 '+inherited+'</div><small>只选本轮补充资料，原阶段保留。</small>':'<small>只建立新批次，沿用已核对的方案。</small>')+'</div>':'';
    const roadLocked=!!locks.road;
    const selected=opts.connect&&!roadLocked?'connect':reuse||opts.link?'link':'solo';
    const choices=[['solo','报告建模','查缺与原生场景'],['link',reuse?'联用文件':'＋ 联用文件','供建模软件打开'],['connect','＋ 工作副本','在工作台编辑井巷']];
    const goal='<fieldset class="rp-level"><legend>本轮生成到哪一步</legend><div>'+
      choices.slice(reuse?1:0).map(([k,t,h])=>'<label><input type="radio" name="rpLevel" id="rp-'+k+'"'+
        (selected===k?' checked':'')+(k==='connect'&&roadLocked?' disabled':'')+'><span><b>'+t+'</b><small>'+(k==='connect'&&roadLocked?'已沿用露天道路':h)+'</small></span></label>').join('')+
      '</div></fieldset><div id="rp-guide" role="status"></div>';
    const scope=!prior&&owner();
    const separate=!!scope&&(opts.separate??(opts.project!==scope));
    const ownerRow=scope?'<div id="rp-owner"><span>当前项目　<b>'+esc(scope)+'</b></span>'+
      toggle('separate','另列新项目',separate)+'</div>':'';
    const help=section('文件位置与格式',info(native?'选择本机文件或输入工作区相对路径。外部文件会复制到「工作台资料」。':
      '请填写当前工作区内的相对路径。')+pathRow(home().workspace)+
      info('报告和附表支持 DOCX、XLSX、文字 PDF、TXT、CSV、TSV。专题数据使用 JSON。点文件名可编辑路径，移除仅取消本轮选用。'));
    const main=!prior?source('report')+toggle('combined','主报告已包含本轮设计条件',opts.combined):'';
    const core='<div id="rp-primary" class="rp-grid">'+(!reuse&&!roadLocked?fill('drifts'):'')+(roadLocked?'':source('vent_settings'))+'</div>';
    const items=!reuse?'<details id="rp-basis-box" class="rp-fold" '+(opts.basis?.length?'open':'')+'>'+
      '<summary>另附设计条件 <span></span></summary>'+fill('basis')+'</details>'+
      '<details class="rp-fold" id="rp-options" '+(opts.systems||(!opts.connect&&opts.drifts)?'open':'')+'>'+
      '<summary><b id="rp-type"></b> <span></span></summary><div id="rp-extra"></div>'+fill('systems')+
      section('地质附表、钻孔映射与其他选项',extra.map(fill).join('')+(!prior?
        '<div class="rp-grid">'+field('H 版品位列名',entry('grade',opts.grade||'GRADE','GRADE',8))+
        toggle('basic','只生成基础成果，略过 Word 和 PDF',opts.basic)+'</div>':''),extra.some(k=>opts[k]))+'</details>':'';
    const ids='<div class="rp-grid">'+field('联用批次名'+(reuse?' · 必填':''),entry('batch',opts.batch,reuse?'输入新批次名':'默认同本轮成果名'))+
       field('工作副本名',entry('session',opts.session,'默认同联用批次名'))+'</div>';
    show(add?'补件续建':reuse?'由已有方案联用':'准备建模资料',tabs(0)+branch+head+goal+ownerRow+
      (!reuse?field(add?'续建成果名 · 必填':scope||project?.()?'新项目名 · 必填':'本轮成果名 · 必填',
        entry('project',opts.project,'新名称，保留已有成果')):'')+
      main+'<div id="rp-essential">'+core+'</div>'+items+
      '<div id="rp-branch">'+(reuse?ids:section('自定义批次与副本名称',ids,!!(opts.batch||opts.session)))+'</div>'+help,
      back()+action('preview','预检资料','check'));
    const resetError=()=>{
      const panel=$('dcontent');
      if(!panel.inert)$('derror').hidden=true;
      for(const e of panel.querySelectorAll('[aria-invalid]')){
        e.removeAttribute('aria-invalid');e.removeAttribute('aria-describedby');
      }
    };
    const sync=()=>{
      resetError();
      const copy=$('rp-connect').checked,link=copy||$('rp-link').checked;
      const missing=[];
      $('rp-branch').hidden=!link;$('rp-session').disabled=!copy;
      $('rp-session').closest('label').hidden=!copy;
      if($('rp-vent_settings'))$('rp-vent_settings').closest('.rp-src').hidden=!link;
      const group=$('rp-primary'),box=$(copy||reuse?'rp-essential':'rp-extra');
      if(group.parentElement!==box)box.append(group);
      for(const k in parts){
        const input=$('rp-'+k);if(!input)continue;
        const required=k==='report'||copy&&k==='vent_settings'||k==='drifts'&&link&&(copy||!!val('vent_settings'));
        input.setAttribute('aria-required',String(required));
        $('rp-need-'+k).textContent=required?'必填':'选填';
        if(required&&!val(k))missing.push(parts[k]);
      }
      if(!reuse){
        const count=keys=>keys.reduce((n,k)=>n+filesIn(val(k)).length,0);
        const mark=(n,fallback)=>n?'已选 '+n+' 份':fallback;
        const basis=$('rp-basis-box');
        basis.querySelector('summary span').textContent=mark(count(['basis']),$('rp-combined')?.checked?'可补充':'选填');
        $('rp-type').textContent=copy?'工况与附表':'井巷、工况与附表';
        $('rp-options').querySelector('summary span').textContent=mark(count(['systems',...extra,
          ...(!copy?['drifts']:[]),...(!copy&&link?['vent_settings']:[])]),'选填');
        if(scope)$('rp-project').closest('label').hidden=!$('rp-separate').checked;
      }
      const plan=copy?(reuse?'同时申请联用文件。':'含报告与联用文件。')+'风量需另行解算。':
        link?reuse?'复用已核对方案生成联用文件。':'含报告成果，资料齐全后生成联用文件。':'先查缺，依据齐全时再生成原生场景。';
      const conflict=val('road')&&(val('drifts')||locks.drifts||copy||link&&val('vent_settings'));
      $('rp-guide').textContent=(conflict?'请分轮使用露天道路与井巷断面。':missing.length?'待选 '+missing.join('、')+'。':'')+plan;
    };
    for(const k in parts)attachments(k,sync);
    for(const id of ['project','session','batch','grade'])$('rp-'+id)?.addEventListener('input',resetError);
    $('rp-combined')?.addEventListener('change',sync);
    if(scope){
      let name=separate?val('project'):opts.otherName||'';
      $('rp-separate').onchange=()=>{
        const el=$('rp-project'),flag=$('rp-separate').checked;
        if(!flag)name=el.value;
        opts.otherName=name;el.value=flag?name:scope;
        sync();if(flag)el.focus();
      };
    }
    for(const key of ['solo','link','connect'])$('rp-'+key)?.addEventListener('change',sync);
    sync();
  }
  function gather(){
    if(!opts.existing)opts.project=val('project');
    if($('rp-separate'))opts.separate=$('rp-separate').checked;
    for(const key in parts){
      if(!$('rp-'+key))continue;
      const v=val(key);
      if(!v)delete opts[key];
      else opts[key]=multi.includes(key)?v.split(/\r?\n/).map(p=>p.trim()).filter(Boolean):v;
    }
    for(const key of ['combined','basic','connect'])if($('rp-'+key))opts[key]=$('rp-'+key).checked;
    opts.link=opts.connect||$('rp-link').checked;
    if($('rp-grade'))opts.grade=val('grade').toUpperCase()||'GRADE';
    opts.batch=val('batch');opts.session=val('session');
  }
  function missing(key,message){
    const el=$('rp-'+key);
    if(el){
      for(let p=el.parentElement;p&&p!==$('dialog');p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;
      const target=el.hidden?el.closest('.rp-src')?.querySelector('button'):el;
      if(target){
        target.setAttribute('aria-invalid','true');target.setAttribute('aria-describedby','derror');
        target.focus({preventScroll:true});
        requestAnimationFrame(()=>{if(target.isConnected)target.scrollIntoView({block:'center',inline:'nearest'});});
      }
    }
    throw Error(message);
  }
  function args(){
    gather();
    if(!opts.project)missing('project','请填写本轮成果名。');
    if($('rp-separate')&&(opts.separate===(opts.project===project?.())))missing('project','请为新项目填写其他名称，或取消「另列新项目」。');
    if(!opts.previous&&!opts.existing&&!opts.report)missing('report','请选择主地质报告。');
    if(opts.locked?.road&&(opts.connect||opts.link&&opts.vent_settings))
      throw Error('本阶段已沿用露天道路，不能创建井巷副本或指定初始风路。');
    if(!opts.existing&&opts.link&&opts.vent_settings&&!opts.drifts&&!opts.locked?.drifts)
      missing('drifts','初始风路条件需要搭配井巷断面，请补齐断面或先移除风路条件。');
    if(!opts.existing&&(opts.drifts||opts.locked?.drifts)&&(opts.road||opts.locked?.road))missing(opts.road?'road':'drifts','请分轮使用井巷断面和露天道路资料。');
    if(opts.previous&&!Object.keys(parts).some(k=>k!=='vent_settings'&&opts[k]))missing('basis','续建请至少添加一份新的附件或条件。');
    const obj={project:opts.project};
    for(const k of ['previous','existing','expected_sha256','grade','combined','basic',...Object.keys(parts)])
      if(k!=='vent_settings'&&opts[k])obj[k]=opts[k];
    if(opts.link||opts.existing){
      if(opts.existing&&!opts.batch)missing('batch','请填写新的联用批次名。');
      obj.batch=opts.batch||obj.project;
      if(opts.vent_settings)obj.vent_settings=opts.vent_settings;
      if(opts.connect){
        if(!opts.existing&&!opts.drifts&&!opts.locked?.drifts)missing('drifts','建立工作副本需要井巷断面，可先选择「报告建模」查缺。');
        if(!obj.vent_settings)missing('vent_settings','建立工作副本需要初始风路条件。选择「联用文件」可先生成几何成果。');
        obj.session=opts.session||obj.batch;
      }
    }
    return obj;
  }
  function check(a,p){
    proof={...a,input_sha256:p.input_sha256};
    const added=new Set(Object.keys(parts).filter(k=>k!=='report').flatMap(k=>
      !a.previous||!a[k]?[]:[a[k]].flat().map(v=>v.split(/[\\/]/).at(-1).toLowerCase())));
    const role=f=>!a.previous?'':added.has(f.name.toLowerCase())?' <em>本轮新增</em>':' <i>沿用</i>';
    const files=p.files.map(f=>'<div class="rp-file"><span>'+esc(f.label)+'</span><b>'+esc(f.name)+role(f)+'</b><small>'+
      esc((f.records==null?size(f.bytes):f.records+' 条非空记录')+'　·　'+numPin(f.sha256))+'</small></div>').join('');
    const list=section('文件摘要与用途',p.files.map(f=>line(f.label,f.name)+pathRow(f.sha256)).join('')+
      line('本轮预检','SHA-256')+pathRow(p.input_sha256));
    show('核对输入 · '+p.project,tabs(1)+
      (p.prior_sha256?line('已复查基线',numPin(p.prior_sha256)+'…'):'')+
      (files?'<div class="rp-files">'+files+'</div>':'')+
      line('本轮成果',p.project)+(p.batch?line('联用批次',p.batch):'')+(p.session?line('工作副本',p.session):'')+
      (p.plan?line('现有专题',p.plan.applications.join('、')):'')+
      p.notes.map(t=>note(t)).join('')+list+
      note('仅向新目录生成复核成果，不打开商业软件。'+(p.batch?'本轮不执行 Ventsim 风量解算。':'原生重算须另行核对。'),'rp-alert'),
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
          if(data.result){result(data.result);completed?.(data.result);return;}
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
    const headline='<div class="rp-summary"><div>'+tag(r.teaching?'虚构教学':'本机资料')+' '+tag(state)+
      '<h2>'+esc(data.project)+'</h2><small>'+esc([r.mode,
       n?n.scene_count+' 个原生场景':'',n?n.block_count+' 个原块':''].filter(Boolean).join('　·　'))+'</small></div>'+
      (home()?.cad_sheets&&printSheet&&r.baseline_sha256&&['native_ready','native_pending'].includes(r.stage)?button('print','CAD 出图','doc'):'')+
      (n?action('scene','查看三维','cube'):'')+'</div>';
    const prior=r.urgent?' · 优先处理 '+r.urgent+' 项':'';
    const watch=r.tasks?'<div class="rp-job">'+esc('复核事项 '+r.tasks+' 项'+prior)+button('issues','逐项查看','search')+'</div>':'';
    const reveals=(target,label)=>native?button('show',label,'folder','framed',where(target)):'';
    const output=section('成果位置与版本',line('报告项目','SHA-256')+pathRow(r.index)+pathRow(r.baseline_sha256)+
      (n?line('3DMine 原生','SHA-256')+pathRow(n.index)+pathRow(n.native_sha256):'')+
      (l?line('联用批次','SHA-256')+pathRow(l.index)+pathRow(l.sha256):'')+
      (s?line('工作副本','第 '+s.no+' 版')+pathRow(s.working)+pathRow(s.revision):'')+
      '<div class="rp-row">'+reveals('report','报告目录')+(n?reveals('native','原生目录'):'')+
      (l?reveals('linked','联用目录'):'')+'</div>');
    const sectionAction=n&&r.mode==='地下'?
      '<div class="rp-job rp-good"><span>'+esc(r.input_counts?.drifts?'沿用原断面，单独核对风路系数':'按中心线补录断面，无需手写 JSON')+'</span>'+
      button('sec-load',r.input_counts?.drifts?'补录风路条件':'录入井巷断面','pen','framed',
        'data-project="'+esc(data.project)+'" data-pin="'+esc(r.baseline_sha256)+'"')+'</div>':'';
    const files=l?line('批次核对文件',count(l.files)+' 个')+
      (shared?line('SolidCraft 总装',shared.assembly_verified?'总装文件已核对':'待核对'):'')+
      (b.cad?line('CAD','已核对 DXF 文件'):'')+(b.gis?line('GIS','已生成交换文件'):''):'';
    const route=l?'<h3>联用批次　'+esc(l.batch)+'</h3>'+
      (shared?line('共用井巷',count(shared.requested)+' 段　·　'+count(shared.total_length_m)+' m'):'')+
      (vent?line('Ventsim 初始模型',vent.initial_verified?'已核对 VSM 文件 · 不含解算结果':'待补条件或组件')+
      line('通风网络',count(vent.metrics?.nodes)+' 节点　·　'+count(vent.metrics?.airways)+' 风路　·　'+count(vent.metrics?.cycles)+' 环')+
      note(vent.metrics?.cycles===0?'没有闭合回风环路。仅核对初始模型，不能据此判断风量。':'此批次不含原生 F5 复测结果。请另行核对边界和解算结果。','warnbox')+
      section('风路条件与注意事项',[...(vent.missing||[]),...(vent.review||[]),...(vent.warnings||[])].map(s=>note(s)).join('')):'')+
      section('联用文件核对记录',files):'';
    const nav=s?'<div class="rp-job rp-good"><span><b>'+esc(s.session)+'</b>　·　第 '+esc(s.no)+' 版</span>'+
      action('open','编辑巷道','sync')+action('air','补充风网','wind')+'</div>':'';
    const totals='<h3>项目计量表</h3>'+info((r.balance==='balanced'?'表内矿量收支相符':'表内矿量待核')+
      ' · 数据来自建模项目，未按当前三维视图重算。');
    const needs=!n&&r.stage==='needs_inputs'?note('资料不足，尚未生成三维模型。先查看复核清单，再从本轮补件续建。','rp-alert'):'';
    show('报告成果',headline+needs+watch+(metrics.length?totals+cards(metrics):'')+
      (data.notes||[]).filter(t=>!vent||!t.includes('未执行 Ventsim')).map(t=>note(t)).join('')+
      nav+route+sectionAction+section('各阶段状态',(r.step_status||[]).map(v=>line(v.step,v.status)).join(''))+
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
      button('result','返回成果','left')+(last.session?action('open','编辑巷道','sync'):'')+done(),true);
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
    const rows=[...view.groups.values()].map(g=>{
      const solid=view.layerObjects[g.key]?.find(o=>o.isMesh);
      return {key:'g-'+g.key,layer:g.key,label:g.name,group:'',hidden:!view.layers[g.key],
        color:g.color,opacity:solid?Math.round(solid.material.opacity*100):100,
        wire:g.items.some(i=>i.faces),width:g.items.some(i=>!i.faces)?(g.key==='axis'?2:1):0};
    });
    const controls=[...$('rp-legend').querySelectorAll('input')];
    const cad=window.MineCAD.layers(view,{kind:'report',scope:JSON.stringify([data.project,data.scene]),rows,
      onPaint:a=>{for(const c of controls){const k=a.keyFor(c.value);c.checked=!a.hidden(k);c.nextElementSibling.style.background=a.tint(k);}}});
    for(const c of controls)window.MineCAD.swatch(c.nextElementSibling,()=>cad.open(cad.keyFor(c.value)),c.parentElement.textContent);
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
      opts={link:false,project:owner()};sample=null;practice='';return edit();
    }
    if(k==='example')return run('生成林溪 Word 报告和配套附件',async()=>{sample=await invoke('example');demo('all');});
    if(k==='sample')return demo(name);
    if(k==='pick')return run('读取所选资料',async()=>{
      const list=(await invoke('choose',{role:name})).paths;
      $('derror').hidden=true;
      if(list.length){
        const input=$('rp-'+name);
        input.value=multi.includes(name)?[val(name),...list].filter(Boolean).join('\n'):list[0];
        input.dispatchEvent(new Event('change'));
      }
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
      opts={expected_sha256:a.baseline_sha256,link:k==='reuse',locked:a.input_counts||{}};
      if(k==='reuse'){opts.project=last.project;opts.existing=true;}
      else{
        opts.previous=last.project;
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
    if(k==='print'&&last&&printSheet){
      const {project:name,baseline_sha256:pin}=pinned();
      return printSheet({name,pin});
    }
    if(k==='scene')return run('读取本轮原生场景',()=>readScene(last.report.native.block_count?'overlay':'overview'));
    if(k==='angle')return view.orientation(el.dataset.reportAngle);
    if(k==='fit')return view.fit();
    if(k==='focus')return view.focus();
    if(k==='result')return result(last);
    if(k==='back')return edit();
    if(k==='open'||k==='air'){
      guard();
      return run('复查并载入井巷联动',()=>open(last.session.session,k==='air',last));
    }
  }
  return {
    release,
    showHome:async()=>start(await invoke('recent')),
    showRecord:async (key,index_stamp,intent,accept)=>{
      const data=await invoke('review',{key,index_stamp});
      if(accept)await accept(data);
      if(intent==='scene'){
        if(!data.report.native)throw Error('原生场景已变化，请重新复查。');
        last=data;page=0;
        return readScene(last.report.native.block_count?'overlay':'overview');
      }
      if(intent==='issues'||intent==='add'){
        last=data;page=0;
        if(intent==='issues')return showIssues(data.report,0);
        return step({dataset:{}},'add');
      }
      result(data);
    },
    showProject:async t=>result(await invoke('review',{project:t.project,...(t.baseline_sha256?{baseline_sha256:t.baseline_sha256}:{})})),
    handle(el,action){
      if(!action.startsWith('rep-'))return false;
      step(el,action.slice(4));
      return true;
    }
  };
};
