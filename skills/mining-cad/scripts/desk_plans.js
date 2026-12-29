/* Form state belongs to the local model pane. Opening a comparison never publishes a revision. */
'use strict';
window.MinePlans=({$,btn,esc,field,note,txt,option,pathRow,modal,close,call,run,commit,toast,
                   state,history,coords,coordChanges,captureChanges,opened,draftGuard,guardGeometry})=>{
  let dispose=null, pending=null, editor=null;
  const lessons=window.MineRouteLessons({$,btn,esc,field,note,txt,modal,call,run,state,draftGuard,opened,openRoute,routeOpen,assertClean});
  const share=window.MineShare({$,btn,esc,field,note,txt,option,modal,close,call,run,toast,state,opened,assertClean,draftGuard});
  function release(){
    share.release();
    if(editor){editor.dispose();editor=null;}
    if(dispose)dispose();
    dispose=null;
    $('dialog').classList.remove('mc-wide','mc-batch');
  }
  function assertClean(){
    const {session:s,latest,kind}=state();
    if(kind!=='mine'||!s)throw Error('请先选择一个井巷联用方案。');
    if(latest||s.state!=='clean'||s.pending?.length)throw Error('当前副本有待处理的变动，请先刷新并核对。');
    return s;
  }
  const ref=s=>({session:s.session,revision:s.revision});
  const plain=(action,label,attr='')=>btn(action,label,'','framed',label,attr);
  const primary=(action,label)=>btn(action,label,'','primary');
  const back=plain('planReturn','返回');
  const cancel=plain('close','取消');
  const versionBox=(id,tip,num,max)=>field(tip,'<input type="number" id="'+id+'" min="1" max="'+max+'" step="1" value="'+num+'">');
  const basis=(s,a)=>field(s.teaching?'方案说明（选填）':'变更依据（调整参数时必填）',txt(a,'记录本次调整的原因',256));
  const titleText=(s,no)=>s.session+' · 第 '+no+' 版';
  const validNo=(key,n)=>{
    const num=$(key).valueAsNumber;
    if(!Number.isInteger(num)||num<1||num>n)throw Error('请填写有效的版本号。');
    return num;
  };
  async function choose(){
    const s=assertClean();
    const catalog=await call('home');
    const current=catalog.sessions.find(t=>t.session===s.session);
    if(current?.revision!==s.revision)throw Error('当前版有更新，请刷新后再对比。');
    const alternatives=catalog.sessions.filter(t=>t.session!==s.session&&s.teaching===t.teaching&&s.kind===t.kind&&
      !(s.example&&t.example&&s.example!==t.example)&&s.air_variant===t.air_variant);
    const list=[current,...alternatives];
    const init=current.no===1&&list.length>1?1:0;
    const opts=list.map((t,i)=>option(i,(i?t.session:'当前方案')+' · 共 '+t.no+' 版',i===init)).join('');
    const disabled=s.no===1&&!alternatives.length;
    const chooseNo=disabled?note('当前只有第 1 版。可先另建方案，或预览一组参数调整。'):
      field('B 对比方案','<select id="compareTarget">'+opts+'</select>')+
      '<div class="pair">'+versionBox('fromNo','A 基准版号',Math.max(1,s.no-(init?0:1)),s.no)+
      versionBox('toNo','B 对比版号',list[init].no,list[init].no)+'</div>'+
      note('按相同的坐标和高程基准、风路编号、端点方向及分段映射核对。差值为 B 减 A。');
    pending={list};
    modal('方案与版本',note('A 基准方案　'+s.session+' · 当前第 '+s.no+' 版')+chooseNo+
      '<div class="plan-tools">'+plain('batchOpen','批量改参')+plain('forkVersion','另建方案')+plain('history','版本历史')+plain('share','共用几何')+'</div>',
      cancel+(disabled?'':primary('compareNow','查看方案差异')));
    if(!disabled)$('compareTarget').onchange=()=>{
      const i=+$('compareTarget').value;
      $('toNo').max=list[i].no;$('toNo').value=list[i].no;
      $('fromNo').value=i?s.no:Math.max(1,s.no-1);
    };
  }
  function comparisonForm(){
    const s=assertClean();
    const other=pending.list[+$('compareTarget').value];
    const n=validNo('fromNo',s.no),m=validNo('toNo',other.no);
    const params={...ref(s),from_no:n,to_no:m};
    if(s.session!==other.session){params.other_session=other.session;params.other_revision=other.revision;}
    return params;
  }
  async function compare(params){
    const result=await call('compare',params);
    pending={params,result};
    display();
  }
  function versions(result,open){
    pending=null;
    modal('工作副本 · 首版 → 第 '+result.target.no+' 版','<div id="mcResult"></div>',
      plain('close','回快照')+'<button type="button" id="editionOpen" class="primary">打开第 '+result.target.no+' 版</button>');
    $('dialog').classList.add('mc-wide');
    const next=$('editionOpen'),title=next.textContent;
    let active=null;
    dispose=window.MineCompare.mount($('mcResult'),result,[],id=>{
      active=id;
      next.textContent=title+(id?' · V'+String(id).padStart(3,'0'):'');
    });
    next.onclick=()=>open(active);
  }
  function display(){
    const {result:r}=pending;
    let controls=back;
    if(r.mode==='draft'){
      controls+=r.layout?primary('forkDraft','另建设计方案'):plain('forkDraft','另建方案')+primary('publishDraft','提交为新版');
    }else{
      controls+=plain('exportComparison','导出对比表')+primary('close','完成');
    }
    const target=r.layout?'巷道移动预览 · 保留原报告':r.mode==='draft'?'修改预览 · 尚未写入':'方案对比 · '+r.summary.changed+' 段有变化';
    modal(target,'<div id="mcResult"></div>'+(r.mode==='draft'?basis(assertClean(),'reviewReason'):''),controls);
    if(r.mode==='draft'){
      $('reviewReason').value=pending.reason;
      $('reviewReason').oninput=e=>{
        pending.reason=e.target.value;
        if(pending.source==='form')$('reason').value=pending.reason;
        if(pending.source==='move'&&$('mvReason'))$('mvReason').value=pending.reason;
      };
    }
    $('dialog').classList.add('mc-wide');
    dispose=window.MineCompare.mount($('mcResult'),r,pending.source==='move'?pending.alternative.selection:undefined);
  }
  async function exportReport(){
    const {params,result}=pending;
    const file=await call('comparison_export',{...params,comparison_sha256:result.comparison_sha256});
    const show=state().native?btn('reveal','打开导出目录','folder','framed','打开导出目录','data-target="export"'):'';
    modal('对比表已导出',note('浏览网页、逐段 CSV、JSON 数据和校验清单已写入同一个新目录。')+
      '<h3>离线网页</h3>'+pathRow(file.index)+'<h3>逐段差异</h3>'+pathRow(file.csv)+
      '<h3>对比摘要</h3>'+pathRow(file.comparison_sha256),plain('returnDiff','返回对比')+show+primary('close','完成'));
  }
  function routeOpen(saved=null,reason=''){
    draftGuard();
    const s=assertClean(),{model,selected}=state();
    editor=window.MineRoute({$,esc,btn,modal,call,run,close,model,session:s,selected,saved,
      grade:sketch=>run('核对教学模型与未提交的草案',()=>lessons.grade(sketch,reason)),
      preview:(edits,state)=>run('检查相连井巷、交汇体积和风量',()=>plan('route',edits,reason,state))});
  }
  async function plan(source,changes,reason,sketch=null,layout=false,alternative={}){
    const s=assertClean(),args={...ref(s),changes};
    await guardGeometry?.(changes);
    if(layout)args.layout=true;
    const result=await call('plan',args);
    pending={params:args,result,source,reason,sketch,alternative};
    display();
  }
  function goBack(){
    if(!pending?.source)return run('读取方案目录',choose);
    const {source,params,reason}=pending;
    if(source==='route')return routeOpen(pending.sketch,reason);
    if(source==='form'||source==='move'){close();return;}
    if(source==='coords'){
      coords();
      for(const item of params.changes){
        const prefix=item.field==='start_m'?'a':'b';
        item.value.forEach((x,i)=>$(prefix+i).value=x);
      }
      $('coordReason').value=reason;return;
    }
    if(source==='batch')batch(params.changes,reason);
  }
  function forkForm(from,draft){
    const s=assertClean();
    if(!draft)pending={params:ref(s)};
    const label=draft&&pending.result?.layout?'另建独立巷道设计方案':draft?'按当前草案另建方案':'以选定版本另建方案';
    const el=field('新方案名称',txt('forkName','例如 方案 B'));
    const info=note('独立重建工作文件和风路标识，保留原方案。新方案不继承旧的 VSM 存档风量。');
    modal(label,note('来源　'+titleText(s,from||s.no))+(draft?'':versionBox('forkNo','来源版号',from||s.no,s.no))+
      el+basis(s,'forkReason')+info+(s.monitor?.enabled?note('原方案的保存监听会继续运行。','warnbox'):''),
      (draft?plain('returnDiff','返回预览'):cancel)+primary('makeAlternative','创建并打开'));
    $('forkReason').value=draft?pending.reason:'';
    if(draft&&pending.result?.layout){
      const used=new Set(state().home.sessions.map(s=>s.session.toLowerCase()));
      const base=[...s.session].slice(0,25).join('')+'-设计';
      let i=1;while(used.has((base+i).toLowerCase()))i++;
      $('forkName').value=base+i;$('forkName').select();
    }
    if(draft){
      const memo=pending.alternative??={};
      // Keep the proposed name across edits, but reuse a fork note only for
      // the same verified geometry and the same explanation in the preview.
      const pin=pending.result.preview_sha256,reason=pending.reason.trim();
      if(pin&&memo.basis?.pin===pin&&memo.basis.reason===reason)$('forkReason').value=memo.basis.text;
      else delete memo.basis;
      if(memo.name!==undefined)$('forkName').value=memo.name;
      $('forkName').oninput=e=>{memo.name=e.target.value;};
      $('forkReason').oninput=e=>{memo.basis={pin,reason,text:e.target.value};};
    }
    $('forkName').focus();
  }
  async function publishFork(){
    const s=assertClean(),draft=!!pending.source;
    if(draft)await guardGeometry?.(pending.params.changes);
    const name=$('forkName').value.trim();
    if(!name)throw Error('请输入新方案名称。');
    const fields=draft?{changes:pending.params.changes,preview_sha256:pending.result.preview_sha256}:
      {from_no:validNo('forkNo',s.no)};
    const args={...ref(s),...fields,new_session:name,reason:$('forkReason').value.trim()};
    const selected=pending.source==='move'?state().selected:null;
    if(draft&&pending.result?.layout)args.layout=true;
    const data=await call('fork',args);
    close();await opened(data,selected);
    toast('已新建 '+data.session+'，原方案保持不变。');
  }

  const labels={length_m:'轴长 / m',width_m:'宽 / m',height_m:'高 / m',k_kg_m3:'摩擦系数 / kg·m⁻³'};
  function allowed(model,s){
    return [...(s.length_editable?['length_m']:[]),...(model.kind==='network'?['width_m','height_m']:[]),'k_kg_m3'];
  }
  function batch(changes=[],reason=''){
    const s=assertClean();
    pending={params:ref(s)};
    modal('批量调整井巷参数',note('每行只改一项，最多 250 项。点击预览会同步检查关联风路。')+
      '<div id="planRows"></div>'+plain('batchAdd','增加一行')+'<div class="gap"></div>'+basis(s,'batchReason')+
      (s.kind==='report'?note('报告断面由资料控制。此处只调整摩擦系数与允许修改的自由端轴长。'):''),
      plain('plans','返回方案')+primary('previewBatch','预览整组差异'));
    $('dialog').classList.add('mc-batch');
    $('batchReason').value=reason;
    if(changes.length)changes.forEach(addRow);else addRow();
  }
  function addRow(change){
    const rows=$('planRows'),{model,selected}=state();
    if(rows.children.length>=250)throw Error('一次最多 250 项。');
    const segments=model.segments;
    const used=new Set(Array.from(rows.children,r=>r.querySelector('.plan-id').value+'-'+r.querySelector('.plan-key').value));
    const preferred=segments.find(s=>s.airway_id===selected)||segments[0];
    const target=change?segments.find(s=>s.airway_id===change.airway_id):
      [preferred,...segments].find(s=>allowed(model,s).some(k=>!used.has(s.airway_id+'-'+k)));
    if(!target)throw Error('已列出全部可修改项。');
    const row=document.createElement('div');
    row.className='plan-batch-row';
    row.innerHTML=field('风路与井巷','<select class="plan-id">'+segments.map(s=>option(s.airway_id,
      'V'+s.airway_id+' · '+s.route+' / '+s.segment,target===s)).join('')+'</select>')+
      field('参数','<select class="plan-key"></select>')+
      '<label class="field"><small class="plan-before"></small><input class="plan-after" type="number" step="any" autocomplete="off"></label>'+
      btn('batchRemove','','x','icon framed','删除本行','aria-label="删除本行"');
    rows.appendChild(row);
    const id=row.querySelector('.plan-id'),key=row.querySelector('.plan-key'),after=row.querySelector('.plan-after');
    const item=()=>segments.find(s=>s.airway_id===+id.value);
    const refresh=()=>{
      const old=item()[key.value];
      row.querySelector('.plan-before').textContent='新值 · 原 '+old;
      after.placeholder=String(old);after.value='';
    };
    const list=desired=>{
      const s=item(),keys=allowed(model,s);
      const def=keys.includes(desired)?desired:keys.find(k=>!used.has(s.airway_id+'-'+k))||keys[0];
      key.innerHTML=keys.map(k=>option(k,labels[k],def===k)).join('');
      refresh();
    };
    id.onchange=()=>list(key.value);key.onchange=refresh;
    list(change?.field);
    if(change)after.value=change.value;
  }
  function batchValues(){
    const seen=new Set(),changes=[];
    for(const row of $('planRows').children){
      const airway_id=+row.querySelector('.plan-id').value,field=row.querySelector('.plan-key').value;
      const input=row.querySelector('.plan-after'),value=input.valueAsNumber;
      const key=airway_id+'-'+field;
      if(seen.has(key)){input.focus();throw Error('V'+airway_id+' 的'+labels[field]+'重复出现，请合并后预览。');}
      if(!Number.isFinite(value)||value<=0){input.focus();throw Error('请填写大于零的新值。');}
      seen.add(key);
      changes.push({airway_id,field,value});
    }
    if(!changes.length)throw Error('请先添加要修改的参数。');
    return changes;
  }
  function handle(el,action){
    if(share.handle(action)||lessons.handle(el,action))return true;
    switch(action){
      case 'routeOpen':routeOpen();break;
      case 'routePreview':editor?.preview();break;
      case 'plans':draftGuard();run('读取方案目录',choose);break;
      case 'compareNow':run('核对两个版本',()=>compare(comparisonForm()));break;
      case 'compareHistory':{
        draftGuard();
        const s=assertClean();
        run('核对当前版与历史版',()=>compare({...ref(s),from_no:+el.dataset.no,to_no:s.no}));break;
      }
      case 'previewForm':run('预览修改',()=>plan('form',captureChanges(),$('reason').value.trim()));break;
      case 'previewCoords':run('检查所有关联风路',()=>plan('coords',coordChanges(),$('coordReason').value.trim()));break;
      case 'batchOpen':draftGuard();batch();break;
      case 'batchAdd':addRow();$('planRows').lastElementChild.querySelector('.plan-after').focus();break;
      case 'batchRemove':el.closest('.plan-batch-row').remove();break;
      case 'previewBatch':run('检查整组调整',()=>plan('batch',batchValues(),$('batchReason').value.trim()));break;
      case 'planReturn':goBack();break;
      case 'returnDiff':display();break;
      case 'forkVersion':draftGuard();forkForm(+el.dataset.no||null,false);break;
      case 'forkDraft':forkForm(null,true);break;
      case 'makeAlternative':run('重建独立工作副本',publishFork);break;
      case 'publishDraft':{
        const {params,reason,result}=pending;
        if(result.layout)throw Error('报告巷道位置调整只能另建方案。');
        run('核验预览并生成新版',()=>commit('edit',{revision:params.revision,changes:params.changes,
          reason:reason.trim(),preview_sha256:result.preview_sha256}));break;
      }
      case 'exportComparison':run('检查版本并导出对比表',exportReport);break;
      default:return false;
    }
    return true;
  }
  function openRoute(line){
    const profile=['grade','interpolate'].includes(line.mode);
    const active=line.nodes[0];
    routeOpen({session:line.session,revision:line.revision,edits:line.edits,back:line.edits.length?[[]]:[],next:[],
      route:line.nodes.slice(),active,resolved:active,axis:profile?3:0,factor:profile?10:5,method:line.mode||'grade',
      tab:line.nodes.length>1&&line.mode!=='point'?1:0,step:.5,bulk:false,fromMcp:!line.lesson,lesson:line.lesson||null});
  }
  function restorePreview(){
    if(lessons.restore())return true;
    if(pending?.source&&!editor&&$('dialog').open){
      if($('reviewReason')){goBack();return true;}
      if($('forkName')&&$('dactions').querySelector('[data-do="returnDiff"]')){display();return true;}
    }
    return false;
  }
  return {release,handle,versions,move:(changes,reason,layout,alternative)=>plan('move',changes,reason,null,layout,alternative),canShare:share.available,openRoute,restorePreview,keepDraft:()=>editor?editor.ask():restorePreview()};
};
