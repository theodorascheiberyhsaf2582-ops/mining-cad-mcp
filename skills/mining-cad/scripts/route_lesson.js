/* Separate from video exercises. The source is checked on every grade and never inferred from a title. */
'use strict';
window.MineRouteLessons=({$,btn,esc,field,note,txt,modal,call,run,state,draftGuard,opened,openRoute,routeOpen,assertClean})=>{
  let lesson=null, all=[], back=null;
  const menu=()=>btn('routeLab','全部实训','','framed');
  const request=args=>call('route_lesson',args);
  const pill=x=>'<span class="ar-label">'+esc(x)+'</span>';
  const text=x=>Array.isArray(x)?x.map(text).join(' / '):Number.isFinite(x)?String(+x.toFixed(6)):String(x);
  const entry=(k,v)=>'<div class="ar-stat"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>';
  async function catalogue(){
    draftGuard();all=(await request({})).items;
    const body=all.map(t=>btn('routeTopic','<strong>'+esc(t.code)+'</strong><span>'+esc(t.title)+
      '<small>'+esc(t.model)+'　'+esc(t.nodes.join(' → '))+'</small></span><b>›</b>','','study-item',t.title,'data-code="'+esc(t.code)+'"')).join('');
    modal('图上改线实训','<section class="study">'+note('每题可新建独立教学副本，或核对相同来源的已存方案。改线草案只在本窗口保留，提交新版或另建方案后可再查。')+
      body+'</section>',btn('classroom','练习中心','','framed')+btn('close','关闭','','primary'));
    $('dialog').classList.add('study-wide');
  }
  function topic(code){
    const x=all.find(t=>t.code===code);
    if(!x)throw Error('请返回列表重选题目。');
    lesson=x;
    const {session:s,kind,latest,home}=state();
    const active=kind==='mine'&&s&&s.teaching&&s.state==='clean'&&!latest&&!s.pending?.length;
    const names=new Set((home?.sessions||[]).map(s=>s.session));
    let name=code+'-'+x.title;
    for(let i=2;names.has(name);i++)name=code+'-'+x.title+'-'+i;
    const current=active?'<div class="ar-lesson-current"><b>当前教学会话</b>'+entry(s.session,'第 '+s.no+' 版')+
      '<div class="ar-line">'+btn('routeContinue','在此练习','','framed')+btn('routeSaved','核对已存结果','','framed')+'</div></div>':'';
    modal(code+' · '+x.title,'<div class="ar-lesson">'+pill(x.model)+'<p>'+esc(x.prompt)+'</p>'+entry('选点顺序',x.nodes.join(' → '))+
      '<details><summary>操作提示</summary><p>'+esc(x.hint)+'</p></details>'+current+
      field('独立练习会话名称',txt('arLessonName','名称不能与已有会话重复'))+
      note('从原配模型开始。除指定改动外，其他坐标、断面和摩擦系数均应保持不变。核对不会修改模型。')+'</div>',
      menu()+btn('routeCreate','新建并练习','plus','primary'));
    $('arLessonName').value=name;
  }
  async function begin(create){
    draftGuard();
    const t=lesson;
    if(create){
      const session=$('arLessonName').value.trim();
      if(!session)throw Error('请填写新练习会话名称。');
      const data=await call('new',{session,...t.create_args});
      await opened(data);
    }
    const s=assertClean();
    const r=await request({code:t.code,session:s.session,revision:s.revision});
    openRoute({session:s.session,revision:s.revision,nodes:t.nodes,mode:t.method,
               airway_id:r.focus_id,edits:[],lesson:t});
  }
  function result(r,from=null,reason=''){
    const m=r.grading,t=r.lesson;
    back=from?{from,reason}:null;
    const cards=m.details.map(q=>'<div class="ar-lesson-card"><div class="ar-name"><strong>'+esc(q.label)+'</strong>'+
      pill(q.passed?'通过':'待调整')+'</div>'+entry('原配',text(q.original))+entry('本次',text(q.actual))+
      entry('目标',text(q.target))+entry('偏差',text(q.error_m)+' m')+'</div>').join('');
    const extra='<div class="ar-lesson-card"><strong>其他参数</strong>'+
      entry('额外改动',m.extra_count?m.extra_count+' 项':'无')+
      m.extra.map(x=>entry(x.label,text(x.original)+' → '+text(x.actual))).join('')+
      (m.extra_count>m.extra.length?'<small>只列出前 '+m.extra.length+' 项。</small>':'')+'</div>';
    const proof=r.stage==='draft'?
      (r.preview_sha256?'草案已通过模型预览。另建方案或提交后可核对已存成果。':'当前改动尚未保存。'):
      (r.quantities?'已回读原生断面，合并体积 '+text(r.quantities.union_m3)+' m³。':'基于当前封存版本，不含未保存的输入。');
    const controls=from?btn('routeReturn','返回草案','','primary'):menu()+btn('routeContinue','在此练习','','primary');
    modal(t.code+' · '+(r.stage==='draft'?'核对草案':'核对已存结果'),
      '<div class="ar-lesson"><div class="ar-name"><b>'+m.matched+' / '+m.total+'</b>'+pill(m.passed?'全部通过':'待订正')+'</div>'+
      '<p>'+esc(t.prompt)+'</p>'+note(proof)+(m.passed?'':note(t.hint,'warnbox'))+
      cards+extra+'<small>坐标按东 / 北 / 高，单位 m。指定位置和尺寸的容差为 0.5 mm。无额外改动单独计 1 项。</small></div>',controls);
  }
  async function grade(sketch=null,reason=''){
    const s=assertClean(),t=sketch?.lesson||lesson;
    if(!t)throw Error('请先选择练习。');
    if(sketch&&(!sketch.edits.length||sketch.session!==s.session||sketch.revision!==s.revision))
      throw Error('请先完成当前版本的改线输入。');
    const args={code:t.code,session:s.session,revision:s.revision};
    if(sketch)args.changes=sketch.edits;
    const r=await request(args);
    result(r,sketch,reason);
  }
  function restore(){
    if(!back||!$('dactions').querySelector('[data-do="routeReturn"]'))return false;
    const last=back;routeOpen(last.from,last.reason);back=null;return true;
  }
  function handle(el,action){
    switch(action){
      case 'routeLab':run('读取改线实训',catalogue);break;
      case 'routeTopic':topic(el.dataset.code);break;
      case 'routeCreate':run('新建独立教学副本',()=>begin(true));break;
      case 'routeContinue':run('核对原配教学来源',()=>begin(false));break;
      case 'routeSaved':run('回读当前版本并核对',()=>grade());break;
      case 'routeReturn':restore();break;
      default:return false;
    }
    return true;
  }
  return {grade,handle,restore};
};
