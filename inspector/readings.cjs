'use strict';
// Standalone review tools. The notebook belongs to a single checked drawing set.
// A download is created only when the user presses the CSV button.
module.exports=function drawingReadings(ctx,inspectFactory,notebookFactory){
  'use strict';
  const {c,svg,icon,make,layerTitle,toast,mode,unmark,select,panel,applyLayers,files,fitObjects,restorePair,get}=ctx;
  const $=id=>document.getElementById(id);
  const meters=inspectFactory(c),notes=notebookFactory();
  // Keep only removed records of the current edit sequence, in memory only.
  const undo=new WeakMap();
  const ledger=new Map(),book=$('notebook'),list=$('noteList'),bar=$('objectBar');
  const art=$('objectHilite'),pick=$('inspect'),op=$('objectText');
  const number=x=>Math.abs(x)>0&&Math.abs(x)<.0005?x.toPrecision(3):
    new Intl.NumberFormat('en-US',{minimumFractionDigits:3,maximumFractionDigits:3}).format(x===0?0:x);
  const xy=(a,axes)=>axes[0]+' '+number(a[0])+'   '+axes[1]+' '+number(a[1]);
  let active=false,current=null,hits=[],which=0,catalog=[],page=null,doc=null;
  let rows=[],confirmClear=false,downloadUrl=null;
  function put(node,value){node.textContent=value}
  function badge(){
    $('noteCount').hidden=!rows.length;
    put($('noteCount'),rows.length>99?'99+':rows.length);
    $('notes').title='测量记录（R） · '+rows.length+' 条';
    $('notes').setAttribute('aria-label','测量记录，共 '+rows.length+' 条');
  }
  function change(){
    const g=get();
    if(g.doc!==doc){
      // Reset confirmation synchronously, before installing another ledger.
      if(book.open){arm(false);list.replaceChildren();book.close()}
      doc=g.doc;
      const id=doc.seal;
      if(!ledger.has(id))ledger.set(id,[]);
      rows=ledger.get(id);
    }
    page=g.s;
    catalog=meters.paths(page.model);
    pick.disabled=!catalog.length;
    pick.title=pick.disabled?'本张图没有可量取的模型图线':'点选图元，读取二维长度或面积（I）';
    badge();leave();
  }
  function pairReady(){
    const {measuring,measure}=get();
    $('savePair').hidden=!measuring||measure.length!==2;
  }
  function leave(){
    active=false;hits=[];which=0;current=null;
    art.replaceChildren();bar.hidden=true;
    $('desk').classList.remove('inspecting');
    pick.setAttribute('aria-pressed','false');
    $('savePair').hidden=true;
  }
  function controls(clear=false){
    $('pathFit').hidden=!current;
    $('savePath').hidden=!current;
    $('cyclePath').hidden=hits.length<2;
    if(hits.length>1)put($('cyclePath').querySelector('b'),(which+1)+' / '+hits.length);
    if(clear)art.replaceChildren();
  }
  function reset(msg='点选主图线条或闭合轮廓'){
    current=null;which=0;hits=[];controls(true);put(op,msg);
  }
  function enter(){
    if(pick.disabled)return;
    mode(false);unmark();files(false);panel(false);
    active=true;
    $('desk').classList.add('inTool','inspecting');
    $('board').classList.add('measuring');
    $('pan').setAttribute('aria-pressed','false');pick.setAttribute('aria-pressed','true');
    bar.hidden=false;
    $('frameNote').hidden=false;
    put($('frameNote'),page.code==='RD-01'?'二维图线长度与桩号差分开读取':'只计主图可见图线 · 结果为二维读数');
    reset();$('board').focus({preventScroll:true});
  }
  function context(item){
    if(item.layer==='ALIGNMENT')return '路线中线二维折线长，与首尾桩号差分开读取';
    if(page.code.startsWith('RD-02'))return '偏距与高程断面内的二维读数';
    if(page.code==='UG-03')return '巷道局部 U、V 坐标';
    if(page.code.startsWith('UG-'))return '平面投影，不含高差';
    return '平面投影';
  }
  function label(row){
    if(row.kind==='perimeter')return '周长';
    if(row.kind==='pair')return '两点距离';
    if(row.layer==='ALIGNMENT')return '中线折线长';
    if(row.code==='UG-03'||row.code.startsWith('RD-02'))return '断面线长';
    return '投影长度';
  }
  function entity(item){
    const a=meters.measure(page.model,item);
    if(!a.start||!a.end||a.vertices<2||!Number.isFinite(a.length)||a.length<=0)return null;
    const kind=a.closed?'perimeter':'line';
    return {...base(),index:item.index,kind,layer:item.layer,
      start:a.start,end:a.end,vertices:a.vertices,length:a.length,area:a.area,
      reason:[context(item),a.closed&&a.area===null?a.reason:''].filter(Boolean).join(' · ')};
  }
  function base(){
    return {project:page.project,code:page.code,title:page.title,axes:c.axes(page.code),sha256:page.files.dxf.digest};
  }
  function show(){
    const item=hits[which];if(!item)return;
    const row=entity(item);
    if(!row){reset('图线过短或超出范围，请重新选择。');return}
    current={item,row};
    art.replaceChildren();
    const trace={points:item.points.map(p=>p.join(',')).join(' '),'vector-effect':'non-scaling-stroke',
      'stroke-linecap':'round','stroke-linejoin':'round',fill:'none'};
    const tag=item.closed?'polygon':'polyline';
    art.append(svg(tag,{...trace,stroke:'white','stroke-width':5,'stroke-opacity':.94}),
      svg(tag,{...trace,stroke:'#bc4f0b','stroke-width':2.5,fill:row.area!==null?'#fba444':'none','fill-opacity':.23}));
    op.replaceChildren(make('strong',layerTitle(row.layer)+' · '+row.vertices+' 点 · #'+(row.index+1)));
    op.append(label(row)+' ',make('b',number(row.length)+' m'));
    if(row.area!==null)op.append('　面积 ',make('b',number(row.area)+' m²'));
    else if(row.kind==='perimeter')op.append('　',make('small',row.reason.split(' · ').at(-1)+'，未计面积'));
    controls();
  }
  function at(p){
    const {scale}=get();
    if(!c.inside(p,page.model.box)){reset('请在主图坐标框内选取图线。');return}
    const nearby=meters.nearest(catalog,p,9/scale,page.hidden);
    if(!nearby.length){reset('附近没有可测图线，请放大后点选边线。');return}
    hits=nearby;which=0;show();
  }
  function syncHidden(){
    if(!active||!current)return;
    if(page.hidden.has(current.row.layer)){reset('图线已隐藏，请重新选择。');return}
    hits=hits.filter(h=>!page.hidden.has(h.layer));
    which=Math.max(0,hits.findIndex(h=>h.index===current.row.index));controls();
  }
  function add(row,marks){
    const id=notes.identity(row);
    if(rows.some(r=>notes.identity(r.row)===id)){toast('本册已记录这一项');return}
    if(rows.length>=500){toast('已记录 500 条，请先导出 CSV 再清空本册。');return}
    undo.delete(rows);rows.push({row,marks});badge();toast('已加入本册记录 · 共 '+rows.length+' 条');
  }
  function savePair(){
    const {measuring,measure}=get();if(!measuring||measure.length!==2)return;
    const [a,b]=measure;
    const d=c.distance(page.model,a.p,b.p);if(!d)return;
    const start=c.world(page.model,a.p),end=c.world(page.model,b.p);
    const describe=r=>r.layer?'捕捉 '+layerTitle(r.layer):'自由选点';
    const reason=[context({}),describe(a)+' 至 '+describe(b)].join(' · ');
    add({...base(),kind:'pair',index:null,layer:'POINT_PAIR',start,end,length:d.length,area:null,vertices:2,reason},
      measure.map(r=>({p:r.p.slice(),layer:r.layer})));
  }
  function feedback(message=''){
    const count=confirmClear?0:undo.get(rows)?.at(-1)?.removed.length||0;
    put($('bookMsg'),message||(count?'已移除 '+count+' 条记录。':''));
    $('bookStatus').hidden=!message&&!count;$('undoNotes').hidden=!count;
  }
  function arm(enable){
    confirmClear=enable;
    $('purge').hidden=$('csv').hidden=enable;
    $('purgeNow').hidden=$('cancelPurge').hidden=!enable;
    feedback(enable?'将移除本册全部 '+rows.length+' 条记录。需要留存时，请取消并导出 CSV。':'');
  }
  function removeAt(index,count){
    const stack=undo.get(rows)||[];
    stack.push({index,removed:rows.splice(index,count)});undo.set(rows,stack);drawBook();
  }
  function undoRemove(){
    if(!book.open||confirmClear||doc!==get().doc)return;
    const edit=undo.get(rows)?.pop();if(!edit)return;
    rows.splice(edit.index,0,...edit.removed);drawBook();
    feedback('已恢复 '+edit.removed.length+' 条记录。');
    ($('undoNotes').hidden?$('closeBook'):$('undoNotes')).focus();
  }
  function restore(rec){
    const {row,marks}=rec;
    const i=doc.sheets.findIndex(v=>v.code===row.code&&v.files.dxf.digest===row.sha256);
    if(i<0){feedback('本套图册没有匹配的原始 DXF。');return}
    book.close();select(i);
    const restoreLayers=new Set(row.kind==='pair'?marks.map(t=>t.layer):[row.layer]);
    let unhidden=false;
    for(const k of restoreLayers)if(k&&page.hidden.delete(k))unhidden=true;
    if(unhidden){applyLayers();toast('已显示这条记录涉及的图层')}
    if(row.kind==='pair'){
      restorePair(marks.map(t=>({p:t.p.slice(),layer:t.layer})));fitObjects(marks.map(t=>t.p));
    }else{
      const item=catalog.find(r=>r.index===row.index&&r.layer===row.layer);
      if(!item){toast('图元不再可用');return}
      enter();hits=[item];which=0;show();fitObjects(item.points);
    }
    $('board').focus({preventScroll:true});
  }
  function drawBook(){
    arm(false);badge();list.replaceChildren();
    $('bookEmpty').hidden=rows.length>0;
    $('csv').disabled=$('purge').disabled=!rows.length;
    put($('bookTotal'),rows.length+' 条');
    put($('bookSource'),doc.sheets[0].project+' · '+doc.sheets.length+' 张图纸');
    const fragment=document.createDocumentFragment();
    for(const [n,rec] of rows.entries()){
      const r=rec.row,li=make('li'),head=make('div',undefined,'bookRow'),actions=make('div',undefined,'noteAction');
      const tag=r.kind==='pair'?'两点量距':layerTitle(r.layer)+' #'+(r.index+1);
      const title=make('h3',r.code+'　'+tag);
      title.append(make('small',r.project+' · '+r.title));
      const jump=make('button'),remove=make('button',undefined,'icon');
      jump.append(icon('loc'),'定位');jump.onclick=()=>restore(rec);
      jump.setAttribute('aria-label','定位 '+r.code+' '+tag);
      remove.append(icon('trash'));remove.title='移除本条';remove.setAttribute('aria-label','移除 '+r.code+' '+tag);
      remove.onclick=()=>{
        if(!book.open||rows[n]!==rec||doc!==get().doc)return;
        removeAt(n,1);
        const target=list.children[Math.min(n,rows.length-1)];
        (target?.querySelector('button.icon')||$('closeBook')).focus();
      };
      actions.append(jump,remove);head.append(title,actions);
      const data=make('div',undefined,'noteData');
      function stat(label,text){const span=make('span',label);span.append(make('b',text));data.append(span)}
      stat(label(r),number(r.length)+' m');
      if(r.area!==null)stat('面积',number(r.area)+' m²');
      if(r.kind!=='pair')stat('顶点',r.vertices);
      const coord=r.kind==='perimeter'?'起点 '+xy(r.start,r.axes):xy(r.start,r.axes)+'　→　'+xy(r.end,r.axes);
      li.append(head,data,make('div',coord,'noteCoords'),make('p',r.reason));fragment.append(li);
    }
    list.append(fragment);
  }
  function review(){
    files(false);drawBook();book.showModal();book.querySelector('.bookMain').scrollTop=0;
  }
  function revoke(){if(downloadUrl)URL.revokeObjectURL(downloadUrl);downloadUrl=null}
  function exportCSV(){
    if(!book.open||!rows.length||doc!==get().doc)return;
    try{
      const text=notes.csv(rows.map(r=>r.row));
      revoke();
      downloadUrl=URL.createObjectURL(new Blob([text],{type:'text/csv;charset=utf-8'}));
      const link=make('a');
      const suffix=doc.seal.slice(0,10);
      link.download='CAD测量记录-'+suffix+'-'+rows.length+'条.csv';
      link.href=downloadUrl;link.hidden=true;book.append(link);link.click();link.remove();
      arm(false);feedback('已请求下载 '+rows.length+' 条记录。CSV 含当前图册的名称、坐标和图纸摘要，请按原图权限保管。');
    }catch(e){feedback('导出失败，请核对记录。'+String(e.message||'').slice(0,70))}
  }
  $('cyclePath').onclick=()=>{if(hits.length>1){which=(which+1)%hits.length;show()}};
  $('pathFit').onclick=()=>{if(current)fitObjects(current.item.points)};
  $('savePath').onclick=()=>{if(current)add(current.row)};
  $('savePair').onclick=savePair;
  pick.onclick=()=>active?mode(false):enter();
  $('endInspect').onclick=()=>{mode(false);$('board').focus()};
  $('notes').onclick=review;
  $('closeBook').onclick=()=>book.close();
  $('purge').onclick=()=>{
    if(!book.open||confirmClear||!rows.length||doc!==get().doc)return;
    arm(true);$('cancelPurge').focus();
  };
  $('purgeNow').onclick=()=>{
    if(!book.open||!confirmClear||!rows.length||doc!==get().doc)return;
    removeAt(0,rows.length);$('closeBook').focus();
  };
  $('undoNotes').onclick=undoRemove;
  $('cancelPurge').onclick=()=>{arm(false);$('purge').focus()};
  $('csv').onclick=exportCSV;
  book.addEventListener('close',()=>{if(!book.open){arm(false);list.replaceChildren()}});
  addEventListener('pagehide',()=>revoke());
  return {leave,change,at,syncHidden,pairReady,active:()=>active};
};
