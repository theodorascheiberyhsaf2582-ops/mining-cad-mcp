'use strict';
// Standalone review tools. The notebook belongs to a single checked drawing set.
// A download is created only when the user presses the CSV button.
module.exports=function drawingReadings(ctx,inspectFactory,notebookFactory,inputFactory,recordFactory,compareFactory){
  'use strict';
  const {c,svg,icon,make,layerTitle,toast,mode,unmark,select,panel,applyLayers,files,fitObjects,restorePair,get}=ctx;
  const $=id=>document.getElementById(id);
  const meters=inspectFactory(c),notes=notebookFactory();
  const reader=inputFactory(notes),records=recordFactory(c,meters,notes,layerTitle);
  const diff=compareFactory(ctx,meters,notes);
  let generation=0,loading=false,pending=null;
  // Structural edits can be undone within this in-memory record list.
  const undo=new WeakMap();
  const ledger=new Map(),book=$('notebook'),list=$('noteList'),bar=$('objectBar');
  const art=$('objectHilite'),pick=$('inspect'),op=$('objectText');
  const number=x=>c.metres(x,true);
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
    diff.change();
    const g=get();
    if(g.doc!==doc){
      // Reset confirmation synchronously, before installing another ledger.
      if(book.open){cancelImport();arm(false);list.replaceChildren();book.close()}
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
    put($('frameNote'),page.code==='UG-04'?'仅风路轴线平面投影 · 不含高差':
      page.code==='OP-02'?'仅主图剖面交线 · E、Z 等比':
      page.code==='RD-01'?'二维图线长度与桩号差分开读取':'只计主图可见图线 · 结果为二维读数');
    reset();ctx.resize();$('board').focus({preventScroll:true});
  }
  function label(row){
    if(row.kind==='perimeter')return '周长';
    if(row.kind==='pair')return '两点距离';
    if(row.layer==='ALIGNMENT')return '中线折线长';
    if(row.code==='OP-02')return '剖面线长';
    if(row.code==='UG-03'||row.code.startsWith('RD-02'))return '断面线长';
    return '投影长度';
  }
  function show(){
    const item=hits[which];if(!item)return;
    const row=records.entity(page,item);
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
    const id=records.id(row,marks);
    if(rows.some(r=>records.id(r.row,r.marks)===id)){toast('本册已记录这一项');return}
    if(rows.length>=500){toast('已记录 500 条，请先导出 CSV 再清空本册。');return}
    undo.delete(rows);rows.push({row,marks});badge();toast('已加入本册记录 · 共 '+rows.length+' 条');
  }
  function savePair(){
    const {measuring,measure}=get();if(!measuring||measure.length!==2)return;
    const rec=records.pair(page,...measure);
    if(rec)add(rec.row,rec.marks);
  }
  function feedback(message=''){
    const last=confirmClear||loading||pending?null:undo.get(rows)?.at(-1);
    const fallback=last?.added?'已导入 '+last.added+' 条记录。':
      last?.removed?'已移除 '+last.removed.length+' 条记录。':'';
    put($('bookMsg'),message||fallback);
    $('bookStatus').hidden=!message&&!last;$('undoNotes').hidden=!last;
    put($('undoNotes'),last?.added?'撤销导入':'撤销移除');
    $('bookStatus').classList.toggle('checked',!!pending||!!last?.added&&!message);
  }
  function buttons(){
    const taking=!!pending||loading;
    list.inert=taking;
    $('purge').hidden=$('csv').hidden=$('loadNotes').hidden=taking||confirmClear;
    $('purgeNow').hidden=!confirmClear;
    $('cancelPurge').hidden=!confirmClear&&!taking;
    $('mergeNotes').hidden=!pending;
    book.setAttribute('aria-busy',String(loading));
  }
  function cancelImport(){
    generation++;pending=null;loading=false;
    $('csvFile').value='';buttons();
  }
  function arm(enable){
    confirmClear=enable;buttons();
    feedback(enable?'将移除本册全部 '+rows.length+' 条记录。需要留存时，请取消并导出 CSV。':'');
  }
  async function readRecords(file){
    if(!file||!book.open||loading||pending||confirmClear||doc!==get().doc)return;
    const token=++generation,source=doc,original=rows;
    const alive=()=>book.open&&generation===token&&source===doc&&source===get().doc&&original===rows;
    loading=true;buttons();feedback('正在读取测量记录…');$('cancelPurge').focus();
    try{
      if(!/\.csv$/i.test(file.name)||!file.size||file.size>2*1024**2)throw new TypeError('请选择本工具导出的 CSV 原文件，大小不超过 2 MiB。');
      const buf=await file.arrayBuffer();
      if(!alive())return;
      if(buf.byteLength!==file.size)throw new TypeError('文件已变化，请重新选择。');
      let text;
      try{text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(buf)}
      catch{throw new TypeError('无法读取 UTF-8 文本，请使用原始 CSV。')}
      const incoming=reader.parse(text);
      const checked=await records.prepare(source,incoming,original,async(count,total)=>{
        if(!alive())throw new TypeError('已取消。');
        if(count===total)return;
        feedback('核对原图与读数　'+count+' / '+total);
        await new Promise(resolve=>setTimeout(resolve,0));
        if(!alive())throw new TypeError('已取消。');
      });
      if(!alive())return;
      loading=false;
      const n=checked.fresh.length;
      if(!n){
        cancelImport();feedback('原图核对通过。这 '+checked.skipped+' 条记录均已在本册中。');
        $('loadNotes').focus();return;
      }
      pending={...checked,source,original,size:rows.length};
      buttons();put($('mergeNotes'),'导入 '+n+' 条');
      feedback('原图核对通过。新增 '+n+' 条'+(checked.skipped?'，跳过重复 '+checked.skipped+' 条':'')+'，合并后共 '+(rows.length+n)+' 条。');
      $('mergeNotes').focus();
    }catch(e){
      if(!alive())return;
      cancelImport();feedback('未导入。'+(e instanceof TypeError?e.message:'文件读取失败，请检查原始 CSV。'));
      $('loadNotes').focus();
    }
  }
  $('loadNotes').onclick=()=>{
    if(book.open&&!pending&&!loading&&!confirmClear){$('csvFile').value='';$('csvFile').click()}
  };
  $('csvFile').onchange=()=>{const f=$('csvFile').files?.[0];$('csvFile').value='';if(f)readRecords(f)};
  $('mergeNotes').onclick=()=>{
    const entry=pending;
    if(!book.open||!entry||doc!==entry.source||get().doc!==doc||rows!==entry.original||rows.length!==entry.size)return;
    const count=entry.fresh.length;
    // Import is a single undo step. Never replace the user's existing rows.
    const stack=undo.get(rows)||[];
    stack.push({index:rows.length,added:count});undo.set(rows,stack);
    rows.push(...entry.fresh);cancelImport();drawBook();
    list.children[entry.size]?.scrollIntoView({block:'nearest'});
    $('undoNotes').focus({preventScroll:true});
  };
  function removeAt(index,count){
    const stack=undo.get(rows)||[];
    stack.push({index,removed:rows.splice(index,count)});undo.set(rows,stack);drawBook();
  }
  function undoRemove(){
    if(!book.open||confirmClear||pending||loading||doc!==get().doc)return;
    const edit=undo.get(rows)?.pop();if(!edit)return;
    if(edit.added)rows.splice(edit.index,edit.added);
    else rows.splice(edit.index,0,...edit.removed);
    drawBook();
    feedback(edit.added?'已撤销本次导入的 '+edit.added+' 条记录。':'已恢复 '+edit.removed.length+' 条记录。');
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
    files(false);cancelImport();drawBook();book.showModal();book.querySelector('.bookMain').scrollTop=0;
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
  $('cancelPurge').onclick=()=>{
    if(loading||pending){cancelImport();feedback('已取消导入，原记录未变。');$('loadNotes').focus()}
    else{arm(false);$('purge').focus()}
  };
  $('csv').onclick=exportCSV;
  book.addEventListener('cancel',e=>{
    if(loading||pending||confirmClear){e.preventDefault();$('cancelPurge').click()}
  });
  book.addEventListener('close',()=>{if(!book.open){cancelImport();arm(false);list.replaceChildren()}});
  addEventListener('pagehide',()=>revoke());
  return {leave,change,at,syncHidden,pairReady,active:()=>active};
};
