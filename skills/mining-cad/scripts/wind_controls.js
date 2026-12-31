/* Published wind network. Navigation and drawing options only.
   Edits always go through the existing revision-checked facilities editor. */
(()=>{
'use strict';
const kinds={
  door:['门','风门',{closed:'关闭有漏风',open:'开启'}],
  regulator:['窗','调节风窗',{throttled:'调节中',open:'全开'}],
  stopping:['密','密闭',{sealed:'完全密闭',leaky:'有漏风'}],
  curtain:['帘','风帘',{lowered:'放下',raised:'掀起'}]
};
const esc=x=>String(x??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
const code=id=>'V'+String(id).padStart(3,'0');
const known=c=>!!c&&Object.hasOwn(kinds,c.kind);
const doors={ordinary:'普通风门',automatic:'自动风门',regulating:'调节风门'};
const name=(kind,t)=>kind!=='door'?kinds[kind][1]:window.MineView?.doorName?.(t)||
  (Object.hasOwn(doors,t)?doors[t]:'风门 · 门型待核');
const state=c=>known(c)&&Object.hasOwn(kinds[c.kind][2],c.state)?kinds[c.kind][2][c.state]:'状态待核对';
const icon=kind=>'<span aria-hidden="true" class="wc-icon wc-'+kind+'">'+kinds[kind][0]+'</span>';
function index(model){
  const groups=new Map(Object.keys(kinds).map(k=>[k,[]])),rows=[];
  for(const row of model.segments){
    if(!row.control||!Number.isSafeInteger(row.airway_id))continue;
    rows.push(row);
    groups.get(row.control.kind)?.push(row);
  }
  return {groups,rows};
}
function unavailable({model,canEdit,reason,example},row){
  if(row.role==='external'||example==='yunxiu_air'&&[239,240,241].includes(row.airway_id))
    return '外部计算边界，不能布置设施。';
  if(row.fixed_flow_m3s!=null)return '定风量边界，不能布置设施。';
  if(row.control&&(!known(row.control)||!Object.hasOwn(kinds[row.control.kind][2],row.control.state)))
    return '设施记录待核对，暂不可修改。';
  if(!canEdit&&reason)return reason;
  if(model.kind!=='network'||model.segments.some(s=>s.shape!=='rectangle'||s.equivalent))
    return '仅可查看。设施编辑需要矩形风网方案。';
  if(model.segments.length>250)return '仅可查看。设施编辑最多支持 250 条风路。';
  if(!model.segments.some(s=>s.fixed_flow_m3s!=null))return '仅可查看。当前风网没有定风量边界。';
  if(!canEdit||model.controls_available===false)return reason||'当前方案只读，请在可编辑的风网方案中设置。';
  return '';
}
function wind(row){
  const {axis,wind,value,source,sign}=window.MineView.segmentReading(row);
  const solved=!!source,arrow=sign&&axis!=='—';
  const note=!solved?'暂无风量结果，无法判断风向。':Number.isFinite(row.saved_m3s)?
    'VSM 存档读数，未核对本次 F5 解算。':'工作台独立试算，未经 Ventsim 原生复算。';
  const direction=arrow?'<div class="wc-direction" dir="ltr" role="img" aria-label="风向 '+esc(wind)+'">'+
    '<bdi>'+esc(row.start_node)+'</bdi><span aria-hidden="true">'+(sign<0?'←':'→')+'</span><bdi>'+esc(row.end_node)+'</bdi></div>':
    '<strong class="wc-quiet">'+(solved?esc(wind):'风向待核对')+'</strong>';
  return '<div class="wc-wind"><div class="wc-line"><span>风向</span><b>'+
    (solved?esc(source)+'　'+esc(value):'未解算或未提供')+'</b></div>'+direction+
    '<div class="wc-axis">设计起终点　'+esc(axis)+'</div><div class="wc-note">'+note+'</div></div>';
}
function facility(row){
  const c=row.control;
  if(!c)return '<div class="wc-empty">当前风路未设置设施</div>';
  if(!known(c))return '<div class="wc-empty">设施类型待核对</div>';
  const at=Number.isFinite(c.position)&&c.position>0&&c.position<1?
    (c.position>.99999999?'<100':parseFloat((100*c.position).toPrecision(8)))+'%':'待核对';
  const loss=c.blocked===true||c.state==='sealed'?'完全密闭 · 零通流':
    Number.isFinite(c.resistance_ns2_m8)?c.resistance_ns2_m8+' N·s²/m⁸':'待核对';
  return '<div class="wc-current">'+icon(c.kind)+'<b>'+name(c.kind,c.door_type)+'</b><span>'+state(c)+'</span></div>'+
    '<div class="wc-line"><span>距设计起点</span><b>'+esc(at)+'</b></div>'+
    '<div class="wc-line"><span>附加风阻</span><b>'+loss+'</b></div>'+
    '<details class="wc-basis"><summary>取值依据</summary>'+esc(c.basis||'未提供')+'</details>';
}
function category(kind,rows,selected){
  const [,name,states]=kinds[kind],counts=new Map();
  for(const s of rows){
    const label=state(s.control);
    counts.set(label,(counts.get(label)||0)+1);
  }
  const description=[...Object.values(states),'状态待核对'].filter(k=>counts.has(k)).map(k=>k+' '+counts.get(k)).join(' · ');
  return '<button type="button" class="wc-category" data-wc="'+kind+'" aria-pressed="'+(kind===selected)+'"'+
    (rows.length?' title="筛选'+name+'，再次点击显示全部"':' disabled')+'>'+
    icon(kind)+'<span>'+name+'</span><b>'+rows.length+'</b><small>'+(description||'未设置')+'</small></button>';
}
function entries(rows,row){
  if(!rows.length)return '';
  return '<div class="wc-list" role="group" aria-label="选择并定位设施所在风路">'+rows.map(s=>{
    const c=s.control,info=window.MineView.segmentReading(s),current=s.airway_id===row.airway_id;
    const title=window.MineView.airwayName(s,true);
    return '<button type="button" data-wc="locate" data-wc-id="'+s.airway_id+'" title="定位 '+esc(title)+'"'+
      (current?' aria-current="true"':'')+'>'+(known(c)?icon(c.kind):'<span>？</span>')+
      '<span><b>'+code(s.airway_id)+'</b>　'+(known(c)?name(c.kind,c.door_type)+' · '+state(c):'设施类型待核对')+
      '<small>'+esc(info.source?info.wind:info.axis+' · 风向待核对')+'</small></span><span aria-hidden="true">'+
      (current?'当前':'定位')+'</span></button>';
  }).join('')+'</div>';
}
function create(){
  let source,filter='',origin=null,active=null,surface,scope,watch;
  const page=app=>(app?.dataset.section||'')+'/'+(app?.dataset.module||'');
  function sync(app){
    watch?.disconnect();watch=null;
    if(!surface)return;
    if(filter&&app&&window.MutationObserver){
      watch=new window.MutationObserver(()=>{if(page(app)!==scope)reset();});
      watch.observe(app,{attributes:true,attributeFilter:['data-section','data-module']});
    }
    const before=surface.facilityFilter;
    if((before?.kind||'')===filter&&(!filter||before.model===source))return;
    surface.facilityFilter=filter?{kind:filter,model:source}:null;
    surface.facilityHits=[];surface.draw?.();
  }
  function reset(){
    filter='';sync();source=active=surface=null;origin=null;
  }
  function mount(host,options){
    if(!host)return;
    const {model,view,pick,open,warn}=options;
    const app=host.closest?.('#app');
    if(model!==source||surface!==view||scope!==page(app)){
      reset();source=model;surface=view;scope=page(app);
    }
    const rows=model?.segments||[];
    const row=rows.find(s=>s.airway_id===options.row?.airway_id);
    if(!row||!Number.isSafeInteger(row.airway_id)){
      reset();host.textContent='请先选择一条风路。';return;
    }
    const all=index(model),count=all.rows.length,id=row.airway_id;
    if(!all.groups.get(filter)?.length)filter='';
    sync(app);
    if(origin===id||!rows.some(s=>s.airway_id===origin))origin=null;
    const reason=unavailable(options,row),c=row.control;
    const edit=reason?'<div class="wc-note">'+esc(reason)+'</div>':
      '<button type="button" class="wc-edit primary" '+(open?'data-wc="edit"':'data-do="facilities"')+
      ' title="打开共享草稿，核对后试算风量">'+(c?'修改'+kinds[c.kind][1]:'设置通风设施')+' · 试算风量</button>';
    const selected=filter?all.groups.get(filter):all.rows;
    const name=window.MineView.airwayName(row,true);
    const canLabel=typeof view?.draw==='function',show=view?.facilityLabels!==false;
    host.innerHTML='<section class="wc-panel" aria-label="通风设置">'+
      '<div class="wc-line wc-head"><strong>'+esc(name)+'</strong>'+
      (typeof pick==='function'?'<button type="button" data-wc="focus" aria-label="定位当前风路">定位</button>':'')+'</div>'+
      (origin!=null?'<button type="button" class="wc-back" data-wc="back">← 回到 '+code(origin)+'</button>':'')+
      '<div class="wc-overview">'+wind(row)+'<div class="wc-settings">'+facility(row)+edit+'</div></div>'+
      '<div class="wc-line wc-total"><strong>全网设施 · '+count+' 处</strong>'+
      (canLabel?'<button type="button" class="wc-label" data-wc="labels" aria-pressed="'+show+
        '" aria-label="设施文字标注" title="切换文字标注，保留设施符号"><span aria-hidden="true"></span>标注'+(show?'开':'关')+'</button>':'')+'</div>'+
      '<div class="wc-kinds" data-filtered="'+!!filter+'" role="group" aria-label="按设施类别筛选">'+
      [...all.groups].map(([kind,list])=>category(kind,list,filter)).join('')+'</div>'+
      (count?'<div class="wc-line wc-results"><span role="status">'+(filter?kinds[filter][1]:'全部设施')+
        ' · '+selected.length+' 处</span>'+(filter?'<button type="button" data-wc="all">显示全部</button>':'')+'</div>'+
        entries(selected,row):'<div class="wc-note">本版风网未设置通风设施。</div>')+
      '<div class="wc-error" role="alert" hidden></div></section>';
    const panel=host.firstElementChild;
    active=panel;
    const error=e=>{
      if(warn)return warn(e);
      const out=panel.querySelector('.wc-error');out.textContent=e.message||String(e);out.hidden=false;
    };
    function focus(key){active?.querySelector('[data-wc="'+key+'"]')?.focus({preventScroll:true});}
    function locate(target){
      if(typeof pick!=='function')throw Error('当前视图不支持定位。');
      const dest=rows.find(s=>s.airway_id===target);
      if(!dest||!Number.isSafeInteger(target))throw Error('风路已变化，请重新选择。');
      const before=origin;
      if(target!==id&&origin==null)origin=id;
      try{
        if(pick(target)===false){origin=before;return;}
      }catch(e){origin=before;throw e;}
      if(active!==panel)active?.querySelector('[data-wc="focus"]')?.focus();
    }
    panel.onclick=e=>{
      const button=e.target.closest('button[data-wc]');
      if(active!==panel||!button||button.disabled||scope!==page(app))return;
      const action=button.dataset.wc;
      try{
        if(action==='focus')return locate(id);
        if(action==='locate')return locate(Number(button.dataset.wcId));
        if(action==='back'&&origin!=null)return locate(origin);
        if(action==='edit'&&open&&!reason)return open(row);
        if(action==='labels'&&canLabel){
          view.facilityLabels=view.facilityLabels===false;
          view.draw();
          button.setAttribute('aria-pressed',String(view.facilityLabels));
          button.lastChild.textContent='标注'+(view.facilityLabels?'开':'关');
          return;
        }
        if(action==='all'||all.groups.has(action)){
          const old=filter;
          filter=action==='all'||action===filter?'':action;
          mount(host,options);focus(action==='all'?old:action);
        }
      }catch(e){error(e);}
    };
  }
  return {mount,reset};
}
// Mirror the live editor's native controls. Only a deliberate change of kind
// dispatches an event; paint, focus, and repeated clicks never alter a draft.
function editor($){
  const form=$('vcForm'),doc=form?.ownerDocument;
  if(!doc)return;
  const kind=$('vcKind'),mode=$('vcState'),position=$('vcPosition');
  const choices=doc.createElement('div'),buttons=[];
  choices.className='wc-choices';
  choices.setAttribute('role','group');choices.setAttribute('aria-label','选择设施类型');
  for(const key of ['door','stopping','regulator','curtain']){
    const button=doc.createElement('button');
    button.type='button';button.dataset.wcKind=key;
    button.innerHTML=icon(key)+'<span>'+kinds[key][1]+'</span>';
    button.title='切换到'+kinds[key][1]+'，恢复本段本次输入的状态、风阻和依据';
    button.addEventListener('click',()=>{
      if(button.disabled||kind.disabled||form.hidden||form.inert||kind.value===key)return;
      kind.value=key;
      kind.dispatchEvent(new Event('change',{bubbles:true}));
    });
    choices.append(button);buttons.push(button);
  }
  form.prepend(choices);
  const chart=doc.createElement('div'),caption=doc.createElement('div'),line=doc.createElement('div');
  const lane=doc.createElement('span'),marker=doc.createElement('span');
  chart.className='wc-station';caption.className='wc-position';line.className='wc-route';
  line.dir='ltr';lane.className='wc-lane';marker.setAttribute('aria-hidden','true');
  lane.append(marker);line.append('设计起点',lane,'终点');chart.append(caption,line);
  chart.setAttribute('role','img');$('vcStation').prepend(chart);
  return function paint(row,editing,stale,trial){
    const key=kind.value,value=position.valueAsNumber;
    for(const b of buttons){
      b.disabled=form.inert||kind.disabled;
      b.setAttribute('aria-pressed',String(b.dataset.wcKind===key));
    }
    const valid=value>0&&value<100&&Number.isFinite(value);
    const single=trial?.length===1&&trial[0].airway_id===row.airway_id;
    const note=stale?'输入基准已变化':trial&&!single?'批量试算中，请核对试算结果':
      single&&trial[0].kind==='remove'?'正在预览拆除':!Object.hasOwn(kinds,key)?'请选择设施类型':'';
    line.hidden=!!note;
    marker.hidden=!valid||!!note;
    if(!marker.hidden){
      marker.className='wc-icon wc-'+key;
      marker.textContent=kinds[key][0];marker.style.left=value+'%';
    }
    const tag=trial?'试算':editing?(row.control?'拟改':'拟设'):row.control?'原稿':'待设置';
    const text=note||tag+' · '+name(key,$('vcDoorType').value)+' · '+state({kind:key,state:mode.value})+
      (valid?' · '+value+'%':' · 位置无效');
    caption.textContent=text;
    chart.dataset.invalid=String(!valid&&!note);
    chart.setAttribute('aria-label',note||text+'，设计起点 '+row.start_node+'，终点 '+row.end_node);
  };
}
window.MineWindControls=Object.freeze({create,editor});
})();
