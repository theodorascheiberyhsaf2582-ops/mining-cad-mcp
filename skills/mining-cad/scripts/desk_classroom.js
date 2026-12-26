/* One local lesson record, whether opened from WebView2, the side panel, or the MCP App. */
'use strict';
window.MineClassroom=({$,btn,esc,field,note,txt,option,pathRow,modal,call,run,native,tag})=>{
  let filters={},offset=0,active=null,mode='search',pending=false;
  const invoke=(task,args={})=>call('lesson',{task,args});
  const basic=(key,label,attr='')=>btn(key,label,'','framed',label,attr);
  const primary=(key,label)=>btn(key,label,'','primary');
  const close=basic('close','关闭');
  const ref=()=>({code:active.code,round_id:active.round_id});
  const summary=row=>{
    let content=row.status;
    if(row.total!=null&&row.correct!=null)content+=' · 读数 '+row.correct+'/'+row.total;
    if(row.file_ok!=null)content+=' · 文件'+(row.file_ok?'相符':'待核');
    const kind=['待订正','待复核','记录待核'].includes(row.status)?'warnbox':'note';
    return note(content,kind);
  };
  function filter(){
    const args={},q=$('studySearch').value.trim();
    if(q)args.query=q;
    if($('studySeries').value)args.series=$('studySeries').value;
    if($('studyFileOnly').checked)args.file_only=true;
    return args;
  }
  function show(title,body,actions){
    modal(title,'<section class="study">'+body+'</section>',actions);
    $('dialog').classList.add('study-wide');
  }
  const series=[['','全部系列'],['V','V · 视频 80 讲'],['P','P · 实操 47 讲'],['D','D · 综合设计']];
  async function catalog(start=0,query=filters){
    const r=await invoke('search',{...query,limit:10,offset:start});
    filters=query;offset=start;mode='search';
    const group='<div class="study-find">'+field('题号或关键词',txt('studySearch','如 P12、四表或等高线',96))+
      field('系列','<select id="studySeries">'+series.map(([k,t])=>option(k,t,k===filters.series)).join('')+'</select>')+
      primary('studyFilter','查找')+'</div>'+
      '<div class="study-nav"><label><input type="checkbox" id="studyFileOnly" '+(query.file_only?'checked':'')+'> 可交文件</label>'+
      '<span class="spacer"></span>'+basic('studyProgress','我的进度')+basic('studyReview','待订正')+'</div>';
    const body=r.items.map(c=>btn('studyStart','<strong>'+esc(c.code)+'</strong><span>'+esc(c.title)+
      '<small>'+esc(c.group)+' · 合订本第 '+esc(c.pages.join('、'))+' 页'+(c.accepts_file?' · 可交文件':'')+
      '</small></span><b>›</b>','','study-item','开始或继续 '+c.code,'data-code="'+esc(c.code)+'"')).join('');
    const footer=(offset>0?basic('studyPrev','上一页'):'')+(offset+r.items.length<r.total?basic('studyNext','下一页'):'');
    const quick=basic('studyStart','青岚综合题','data-code="D01"');
    const range=r.total?'第 '+(offset+1)+'–'+(offset+r.items.length)+' 题，共 '+r.total+' 题。点击题目开始或继续上次练习。':'没有符合条件的练习，请调整关键词。';
    show('练习中心',group+'<div class="study-nav">'+basic('wind-lab','林溪 · 增阻与加宽')+
      basic('routeLab','图上改线 · 8 道实训')+'</div>'+note(range)+body,quick+footer+close);
    $('studySearch').value=filters.query||'';
    $('studySearch').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();run('查找练习',()=>catalog(0,filter()));}};
  }
  async function progress(review=false){
    const result=await invoke('progress',{needs_review:review});
    mode=review?'review':'progress';
    const rows=result.items.map(r=>btn('studyStart','<strong>'+esc(r.code)+'</strong><span>'+esc(r.status)+
      '<small>累计 '+r.rounds+' 轮'+(r.total==null?'':' · 读数 '+r.correct+'/'+r.total)+
      (r.file_ok==null?'':r.file_ok?' · 文件相符':' · 文件待核')+'</small></span><b>›</b>','','study-item',
      '继续 '+r.code,'data-code="'+esc(r.code)+'"')).join('');
    show(review?'待订正与待复核':'我的练习进度',note(result.total?'已重新核对 '+result.total+' 题的最新轮次。点击题号继续练习。':
      review?'没有待订正的记录。':'尚未开始。可先选择一题，用教学数据跟做。')+rows,
      basic('classroom','返回选题')+(review?basic('studyProgress','全部进度'):basic('studyReview','只看待订正'))+close);
  }
  function navigation(){
    return mode==='progress'?basic('studyProgress','返回进度'):mode==='review'?basic('studyReview','返回待订正'):basic('classroom','返回选题');
  }
  const openButton=(key,label)=>native?basic('studyReveal',label,'data-target="'+key+'"'):'';
  const files=(title,items)=>items?.length?'<details><summary>'+esc(title)+' · '+items.length+'</summary>'+
    items.map(x=>'<p>'+esc(x)+'</p>').join('')+'</details>':'';
  function view(){
    const r=active;
    const answers=r.questions.map((a,i)=>field((i+1)+'. '+a.label+(a.unit?' / '+a.unit:''),
      '<input autocomplete="off" maxlength="48" inputmode="decimal" id="answer'+i+'" placeholder="填写读数">')).join('');
    const detail=files('材料文件',r.materials)+files('相关菜单',r.menus)+
      '<details><summary>本轮目录和题目范围</summary>'+pathRow(r.folder)+note(r.scope||r.note)+'</details>';
    const actionbar='<div class="study-nav">'+openButton('folder','本轮目录')+openButton('materials','打开材料')+
      (r.code==='D01'?primary('studyBuild','生成青岚方案'):'')+basic('studyRedo','重新开一轮')+'</div>';
    const submit=r.file_rule?'<div class="study-submit"><h3>核对回件</h3>'+note(r.file_rule)+
      pathRow(r.submission_folder)+openButton('submission','打开提交目录')+field(r.folder_submission?'四表子目录名，直接放在提交目录时填 .':
      '本轮「提交」下的相对文件名',txt('studyPath',r.folder_submission?'如 成果 或 .':'按上方格式填写文件名及扩展名',220))+'</div>':'';
    const scope=note('可单交整组读数或文件，也可以一起核对。文件和读数相符只能说明结果一致，原生操作需另行确认。');
    show(r.code+' · '+r.title,
      '<div class="study-nav">'+tag(r.created?'新一轮':'继续练习','ok')+'<small>合订本第 '+esc(r.pages.join('、'))+' 页</small></div>'+
      '<p class="study-task">'+esc(r.task)+'</p>'+detail+actionbar+'<div id="studyBuildResult"></div>'+
      '<h3>提交读数</h3><div class="study-grid">'+answers+'</div>'+submit+
      (r.file_rule?scope:note('本题只交读数。请按题目要求填写整组数值。'))+'<div id="studyOutcome" role="status">'+
      (r.progress?summary(r.progress):'')+'</div>',
      navigation()+close+primary('studySubmit','核对并记录'));
    pending=false;
    for(const el of $('dcontent').querySelectorAll('input'))el.addEventListener('input',()=>{
      pending=false;
      const b=$('dactions').querySelector('[data-do="studySubmit"]');if(b){b.disabled=false;b.textContent='核对并记录';}
      $('studyOutcome').textContent='';
    });
  }
  async function start(code,redo=false){
    active=await invoke('start',{code,redo});
    view();
  }
  function revealResult(id){
    const dest=$(id),box=$('dialog');
    box.scrollTop+=dest.getBoundingClientRect().top-box.getBoundingClientRect().top-72;
  }
  async function submit(){
    if(pending)return;
    const args=ref(),answers=active.questions.map((_,i)=>$('answer'+i).value.trim());
    if(answers.some(Boolean)){
      if(answers.some(x=>!x))throw Error('请补齐整组读数，或清空读数只交文件。');
      args.answers=answers;
    }
    const name=$('studyPath')?.value.trim();
    if(name)args.submission=name;
    if(!args.answers&&!args.submission)throw Error('请填写读数'+(active.file_rule?'或提交文件名':'')+'。');
    const result=await invoke('submit',args);
    pending=true;
    const b=$('dactions').querySelector('[data-do="studySubmit"]');
    b.disabled=true;b.textContent='已记录';
    $('studyOutcome').innerHTML='<h3>本轮核对结果</h3>'+summary(result)+
      (result.check_items?.length?note('请复查第 '+result.check_items.join('、')+' 项的读数和单位。'):'')+
      (result.file_note?note(result.file_note,'warnbox'):'')+note('记录已保留。需要重交时修改读数或文件名，或点下方按钮再次检查刚保存的文件。')+
      (name?basic('studyAgain','重新核对同一文件'):'');
    revealResult('studyOutcome');
  }
  async function build(){
    const result=await invoke('d01',{round_id:active.round_id});
    $('studyBuildResult').innerHTML='<h3>教学方案已生成</h3>'+note(result.summary,'okbox')+
      '<h3>方案索引</h3>'+pathRow(result.index)+'<h3>H 版质心输入</h3>'+pathRow(result.h_input);
    revealResult('studyBuildResult');
  }
  function handle(el,action){
    switch(action){
      case 'classroom':run('读取练习目录',()=>catalog(offset));break;
      case 'studyFilter':run('查找练习',()=>catalog(0,filter()));break;
      case 'studyPrev':run('上一页',()=>catalog(Math.max(0,offset-10)));break;
      case 'studyNext':run('下一页',()=>catalog(offset+10));break;
      case 'studyProgress':case 'studyReview':run('复核练习记录',()=>progress(action==='studyReview'));break;
      case 'studyStart':run('准备本轮材料',()=>start(el.dataset.code));break;
      case 'studyRedo':run('保留旧轮次并准备新材料',()=>start(active.code,true));break;
      case 'studySubmit':run('核对材料和读数',submit);break;
      case 'studyAgain':pending=false;run('重新核对文件',submit);break;
      case 'studyBuild':run('读取青岚教学报告并建模',build);break;
      case 'studyReveal':run('打开练习目录',()=>invoke('reveal',{...ref(),target:el.dataset.target}));break;
      default:return false;
    }
    return true;
  }
  return {handle};
};
