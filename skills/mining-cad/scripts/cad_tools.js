/* CAD presentation is a local preference, independent of publication & engineering data. */
(()=>{
'use strict';
const stores=new Map();
let send=null,workspace=()=>'';
const clean=v=>String(v||'').replace(/[\u0000-\u001f\u007f]/g,' ').trim().normalize('NFC');
const color=v=>/^#[a-f\d]{6}$/i.test(v||'')?v.toLowerCase():'#8eb7c9';
// The appearance sample stays inside this workbench window. It contains
// only rendering properties, not model names, source paths or edit locks.
let sample=null;
const sampleListeners=new Set();
function lookOf(row,settings={}){
  const result={color:color(settings.color||row.color),
    opacity:Math.max(5,Math.min(100,Math.round(settings.opacity??row.opacity??100)))};
  if(row.width)result.width=Math.max(1,Math.min(6,Math.round(settings.width||row.width)));
  if(row.wire!==false)result.wire=!!settings.wire;
  return result;
}
function paintDelta(row,settings,look){
  const before=lookOf(row,settings);
  const patch={};
  for(const k of Object.keys(before)){
    if(look[k]!==undefined&&look[k]!==before[k])patch[k]=look[k];
  }
  return patch;
}
const stable=(workspace_id,kind,key)=>JSON.stringify([workspace_id,kind,key]);
const swatches=['#50cab9','#37a875','#8ccb5b','#f1d461','#ffac4d','#f67b55',
  '#e45163','#e08dc7','#a390f2','#5d92ed','#69c6fb','#b3e5eb',
  '#aa795d','#d5b391','#f5f8fa','#b3c2cc','#819ba9','#68849d'];
const icons={
  copy:'M8 8h12v13H8zM4 16V3h12',
  brush:'M4 4h15v7H4zM19 7h2v7H11v3M9 17h4v5H9z',
  paint:'M12 3a9 9 0 1 0 0 18h2a2 2 0 0 0 1-3.7 2 2 0 0 1 1-3.7h2A3 3 0 0 0 21 10c0-4-4-7-9-7zM7 12h.01M9 8h.01M14 7h.01M17 10h.01',
  close:'M6 6l12 12M18 6 6 18',undo:'M9 5 4 10l5 5M4 10h9a6 6 0 0 1 6 8',
  redo:'m15 5 5 5-5 5m5-5h-9a6 6 0 0 0-6 8',eye:'M2 12C7 3 17 3 22 12 17 21 7 21 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  hide:'M3 3l18 18M10 6Q17 5 22 12l-3 4M6 7 2 12Q9 20 16 18M10 10l4 4',
  lock:'M6 10h12v10H6Zm2 0V7a4 4 0 0 1 8 0v3m-4 4v2',
  unlock:'M5 11h13v10H5zM8 11V7a4.5 4.5 0 1 1 9-1M11 15v2',
  move:'M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3',
  isolate:'M4 4h5M4 4v5M20 4h-5m5 0v5M4 20h5m-5 0v-5m16 5h-5m5 0v-5M9 9h6v6H9Z',
  fit:'M21 12h-5M8 12H3m9-9v5m0 8v5M19 12a7 7 0 1 1-14 0 7 7 0 1 1 14 0',
  reset:'M4 4v6h6M4 10a8 8 0 1 1 .6 6',save:'m5 12 4 4L19 6',
  solid:'m12 3 9 5v9l-9 5-9-5V8Zm0 19V12M3 8l9 4 9-4',
  wire:'M3 4h18v16H3ZM3 4l18 16M3 20 21 4M12 4v16'
};
const svg=k=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" aria-hidden="true"><path d="'+icons[k]+'"></path></svg>';
const same=(a,b)=>a===b||!!a&&!!b&&Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>a[k]===b[k]);
// All three hosts use the same small requests. The desktop silently ignores
// messages above its ceiling, and the embedded tool accepts only a 64K body.
async function requestStyles(call,spec){
  if(!spec.items)return call('desk_nav',{appearance:spec});
  const chunk=32768,raw=new TextEncoder().encode(JSON.stringify(spec.items));
  if(raw.length<=chunk)return call('desk_nav',{appearance:spec});
  if(raw.length>1048576)throw Error('外观设置超过 1 MB，请减少单独设置的对象数。');
  const {kind,scope,stamp,workspace_id}=spec;
  let key='';
  for(let offset=0;offset<raw.length;offset+=chunk){
    const bytes=raw.subarray(offset,offset+chunk);
    let binary='';
    for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
    const part={workspace_id,offset,base64:btoa(binary)};
    if(offset===0)Object.assign(part,{head:{kind,scope,stamp},bytes:raw.length});
    else part.key=key;
    const reply=await call('desk_nav',{appearance_part:part});
    if(offset+bytes.length===raw.length)return reply;
    if(!reply||!(/^[a-f0-9]{32}$/.test(reply.key))||reply.offset!==offset+chunk||key&&reply.key!==key)
      throw Error('外观传输未完成，请核对工作台版本后重试。');
    key=reply.key;
  }
}
const fields={color:'颜色',wire:'显示方式',opacity:'透明度',width:'线宽',hidden:'显隐',locked:'锁定'};
function fieldText(field,x){
  if(x===undefined)return '默认';
  if(field==='wire')return x?'线框':'实体';
  if(field==='hidden')return x?'隐藏':'可见';
  if(field==='locked')return x?'已锁定':'可拾取';
  if(field==='opacity')return (100-x)+'%';
  if(field==='width')return x+' px';
  return String(x).toUpperCase();
}
const drafts=new Map();
let onDrafts=null;
function pendingStyles(){
  if(!send)return [];
  const id=workspace();
  return [...drafts.values()].filter(v=>v.id===id).map(v=>v.store);
}
function viewName(kind,scope){
  if(kind==='case')return '云岫铜矿 · 全矿示例';
  const label=({mine:'巷道',report:'报告模型',bundle:'项目图层',road:'道路',overlay:'全矿总览'})[kind]||'模型';
  let name=scope;
  if(['bundle','report'].includes(kind)){
    try{
      const pair=JSON.parse(scope);
      if(Array.isArray(pair))name=pair.filter(x=>typeof x==='string'&&x).join(' · ');
    }catch{/* Older workspaces can have a single plain name. */}
  }
  return label+' · '+name;
}
function preferences(kind,scope){
  const workspace_id=workspace(),key=stable(workspace_id,kind,scope);
  if(stores.has(key))return stores.get(key);
  // A reversible command contains only changed rows. All views of this logical model
  // share one instance, including the independent real-time dialog.
  let items=new Map(),baseline=new Map(),stamp='',message='',waiting=false,invalid=false;
  const listeners=new Set(),undo=[],redo=[],spec={workspace_id,kind,scope};
  const get=k=>items.get(k)||{};
  const dirty=()=>items.size!==baseline.size||[...items].some(([k,v])=>!same(v,baseline.get(k)));
  function play(steps,before){
    for(const [id,a,b] of steps){
      const v=before?a:b;
      if(v)items.set(id,v);else items.delete(id);
    }
    message='';notify();
  }
  function change(keys,patch,combine=''){
    if(blocked())return false;
    const move=[];
    for(const k of keys){
      const a=items.get(k),fields=typeof patch==='function'?patch(k):patch,v=fields===null?{}:{...a,...fields};
      for(const f in v)if(v[f]===undefined)delete v[f];
      const b=Object.keys(v).length?v:undefined;
      if(!same(a,b))move.push([k,a,b]);
    }
    if(!move.length)return false;
    const last=undo.at(-1);
    if(combine&&last?.combine===combine&&last.rows.length===move.length&&
       last.rows.every((v,i)=>v[0]===move[i][0])){
      last.rows=move.map(([id,,b],i)=>[id,last.rows[i][1],b]);
    }else{
      undo.push({rows:move,combine});if(undo.length>50)undo.shift();
    }
    redo.length=0;play(move,false);return true;
  }
  function reverse(forward){
    if(blocked())return;
    const [from,to]=forward?[redo,undo]:[undo,redo];
    if(!from.length)return;
    const cmd=from.pop();cmd.combine='';to.push(cmd);play(cmd.rows,!forward);
  }
  // Rebase field by field. A reset is represented by an absent field, so a
  // local colour change can coexist with another window's visibility change.
  let loaded=!send,choices=[],at=0;
  const blocked=()=>waiting||!loaded||at<choices.length;
  const guard=()=>!loaded?(waiting?'正在读取锁定状态。':'锁定状态未读到。请在外观中重新读取。'):
    at<choices.length?'请在外观中处理两窗口的差异。':waiting?'正在核对外观，请稍后再操作。':'';
  function historyAfterMerge(){
    const move=[];
    for(const k of new Set([...baseline.keys(),...items.keys()])){
      const a=baseline.get(k),b=items.get(k);
      if(!same(a,b))move.push([k,a,b]);
    }
    undo.length=redo.length=0;
    if(move.length)undo.push({rows:move,combine:''});
    message=move.length?'已合并，请核对后保存':'与本机设置一致';
  }
  function integrate(record){
    const incoming=new Map(Object.entries(record.items)),result=new Map();
    choices=[];at=0;
    for(const k of new Set([...items.keys(),...incoming.keys(),...baseline.keys()])){
      const next={},was=baseline.get(k)||{},mine=items.get(k)||{},other=incoming.get(k)||{};
      for(const field of new Set([...Object.keys(was),...Object.keys(mine),...Object.keys(other)])){
        const before=was[field],a=mine[field],b=other[field];
        if(a!==before&&b!==before&&a!==b)choices.push({key:k,field,before,mine:a,theirs:b});
        const value=a===before?b:a;
        if(value!==undefined)next[field]=value;
      }
      if(Object.keys(next).length)result.set(k,next);
    }
    stamp=record.stamp;baseline=incoming;items=result;invalid=false;
    if(choices.length){
      undo.length=redo.length=0;message='另一窗口也改了这些外观';
    }else historyAfterMerge();
  }
  function choose(useMine,all=false){
    if(waiting||at>=choices.length||typeof useMine!=='boolean')return;
    do{
      const {key,field,theirs}=choices[at++];
      if(!useMine){
        const row={...items.get(key)};
        if(theirs===undefined)delete row[field];else row[field]=theirs;
        if(Object.keys(row).length)items.set(key,row);else items.delete(key);
      }
    }while(all&&at<choices.length);
    if(at>=choices.length){choices=[];at=0;historyAfterMerge();}
    notify();
  }
  function check(reply){
    if(!reply||typeof reply.stamp!=='string'||!reply.items||typeof reply.items!=='object'||Array.isArray(reply.items))
      throw Error('工作台需要更新，外观暂存于本窗口。');
    return reply;
  }
  // Returning to a cached scheme must pick up other windows' locks. Unlike
  // explicit discard, a refresh preserves local edits and unchanged undo history.
  async function transfer(store,preserve=false){
    if(!send||waiting||choices.length||store&&!loaded)return;
    if(workspace_id!==workspace()){message='已切换工作区，请返回原工作区处理外观。';notify(false);return;}
    waiting=true;message=store?'保存中…':'读取外观…';notify(!preserve);
    try{
      const reply=check(await send(store?{...spec,stamp,items:Object.fromEntries(items)}:spec));
      if(workspace_id!==workspace())throw Error('工作区已切换，请返回原工作区重新核对。');
      if(preserve){
        message='';
        if(reply.stamp!==stamp||!loaded&&!baseline.size&&!items.size)integrate(reply);
      }else{
        stamp=reply.stamp;baseline=new Map(Object.entries(reply.items));
        if(!store){items=new Map(baseline);undo.length=redo.length=0;}
        message=store?'已保存到本机':'';
      }
      invalid=false;loaded=true;
    }catch(err){
      message=err.message||'外观读写失败';invalid=true;
      if(preserve)loaded=false;
      if(store&&workspace_id===workspace()){
        // Read the winning revision once. Never retry a write automatically.
        try{
          const record=check(await send(spec));
          if(workspace_id===workspace()&&record.stamp!==stamp)integrate(record);
        }catch{/* Keep the draft and the original write error. */}
      }
    }finally{waiting=false;notify();}
  }
  const labels=new Map();
  function review(){
    const changes=[];
    for(const k of new Set([...items.keys(),...baseline.keys()])){
      const a=baseline.get(k)||{},b=get(k);
      if(same(a,b))continue;
      const values=[];
      for(const [field,title] of Object.entries(fields)){
        if(a[field]===b[field])continue;
        values.push({title,was:fieldText(field,a[field]),now:fieldText(field,b[field])});
      }
      changes.push({name:labels.get(k)||k,values});
    }
    const v=choices[at];
    const difference=v&&{name:labels.get(v.key)||v.key,field:fields[v.field],
      mine:fieldText(v.field,v.mine),theirs:fieldText(v.field,v.theirs),was:fieldText(v.field,v.before)};
    return {title:viewName(kind,scope),changes,difference};
  }
  function notify(apply=true){
    if(send){
      const before=drafts.has(key);
      if(dirty()||at<choices.length)drafts.set(key,{id:workspace_id,store:api});
      else drafts.delete(key);
      if(before!==drafts.has(key)||before&&(waiting||choices.length||invalid||message))onDrafts?.();
    }
    for(const cb of listeners)cb(apply);
  }
  const api={get,change,reverse,transfer,recheck:()=>transfer(false,true),listeners,guard,choose,blocked,review,
    // Restoring a model default removes the override. Preserve an explicit
    // equivalent setting when it was already saved by an earlier version.
    override:(key,field,value,fallback)=>value===fallback&&baseline.get(key)?.[field]!==value?undefined:value,
    remember:rows=>{if(send)for(const row of rows)labels.set(row.key,row.label);},
    status:()=>({undo:undo.length,redo:redo.length,dirty:dirty(),waiting,message,invalid,loaded,
      conflict:choices[at],position:at+1,count:choices.length})};
  stores.set(key,api);if(send)transfer(false);
  return api;
}
// Use axis intersections, including exact boundary points. Never crop the
// geometry. Shared endpoints, locks and quantities still use the full model.
function elevationRows(segments,low,high){
  if(!Number.isFinite(low)||!Number.isFinite(high)||low>high)throw Error('请输入有效的标高范围。');
  return segments.filter(s=>{
    const start=s?.start_m?.[2],end=s?.end_m?.[2];
    return Number.isFinite(start)&&Number.isFinite(end)&&Math.min(start,end)<=high&&Math.max(start,end)>=low;
  });
}
// Only cut between distinct values. Minimizing the sum of squared bin sizes
// minimizes their variance. For this convex cost the best cut moves right
// (or stays put) as the prefix grows, so we can bound both recursive searches.
function shadeCuts(ends,groups){
  const n=ends.length-1,cuts=[];
  if(!groups)return [0];
  let costs=ends.map(size=>size*size);
  for(let k=2;k<=groups;k++){
    const best=cuts[k]=new Uint32Array(n+1),next=new Float64Array(n+1);
    function solve(left,right,first,last){
      if(left>right)return;
      const mid=Math.floor((left+right)/2);
      next[mid]=Infinity;
      for(let j=first;j<=last&&j<mid;j++){
        const size=ends[mid]-ends[j],cost=costs[j]+size*size;
        if(cost<next[mid]){next[mid]=cost;best[mid]=j;}
      }
      solve(left,mid-1,first,best[mid]);
      solve(mid+1,right,best[mid],last);
    }
    solve(k,n,k-1,n-1);
    costs=next;
  }
  const edges=[ends[n]];
  let end=n;
  for(let k=groups;k>1;k--){
    end=cuts[k][end];
    edges.unshift(ends[end]);
  }
  return [0,...edges];
}
function shadeScale(segments,mode){
  if(!['level','width','flow'].includes(mode))throw Error('未知的分色属性。');
  const saved=mode==='flow'&&segments.some(s=>s.role!=='external'&&Number.isFinite(s.saved_m3s));
  const source=mode==='flow'?(saved?'saved':'independent'):'';
  const title=mode==='level'?'中点标高':mode==='width'?'模型宽度':saved?'存档风量':'试算风量';
  const unit=mode==='flow'?'m³/s':'m',values=new Map(),colors=new Map(),bins=[];
  let missing=0,external=0;
  for(const s of segments){
    if(s.role==='external'){external++;continue;}
    const key='v'+s.airway_id;
    let value;
    if(mode==='level'){
      const a=s.start_m?.[2],b=s.end_m?.[2];
      if(Number.isFinite(a)&&Number.isFinite(b))value=a/2+b/2;
    }else if(mode==='width')value=s.width_m;
    else{
      const flow=saved?s.saved_m3s:s.independent_m3s;
      if(Number.isFinite(flow))value=Math.abs(flow);
    }
    if(Number.isFinite(value))values.set(key,value);
    else{missing++;colors.set(key,'#8794a3');}
  }
  const palette=['#9075de','#568eee','#35b9cf','#51d3a4','#c9e673'];
  const sorted=[...values].sort((a,b)=>a[1]-b[1]),ends=[0];
  for(let i=0;i<sorted.length;i++)if(sorted[i][1]!==sorted[i+1]?.[1])ends.push(i+1);
  const groups=Math.min(palette.length,ends.length-1),edges=shadeCuts(ends,groups);
  for(let i=0;i<groups;i++){
    const start=edges[i],end=edges[i+1],color=palette[groups===1?2:Math.round(4*i/(groups-1))];
    bins.push({low:sorted[start][1],high:sorted[end-1][1],count:end-start,color});
    for(let j=start;j<end;j++)colors.set(sorted[j][0],color);
  }
  return {mode,source,title,unit,bins,values,colors,missing,external};
}
function appearance({container,kind,scope,rows,selected:initialSelection,onPaint,focus,onPick,allow,beforeOpen,caption='图层',position='right'}){
  if(!container||!rows?.length)return null;
  const map=new Map(rows.map(o=>[o.key,o])),allRows=rows;
  let band=null,within=null;
  const excluded=k=>!!within&&!within.has(k);
  if(map.size!==rows.length)throw Error('存在重复的显示对象。');
  const store=preferences(kind,clean(scope)),get=store.get;
  // The first read starts synchronously inside preferences(). A remount
  // shares the store, but the copy on disk may have changed in the meantime.
  if(!store.status().waiting)store.recheck();
  store.remember(rows);
  const app=document.getElementById('app'),dock=container.id==='viewport'?document.getElementById('cadInspector'):null;
  const host=document.createElement('div');host.className='cad-surface';host.dataset.cad=kind;
  Object.assign(host.style,{position:'absolute',inset:'0',zIndex:'7',pointerEvents:'none',overflow:'hidden'});
  container.append(host);
  const shadow=host.attachShadow({mode:'open'}),style=document.createElement('style');
  style.textContent=document.getElementById('cadSkin').content.textContent;
  const box=document.createElement('div');box.className='ac '+position;
  shadow.append(style,box);
  let current=map.has(initialSelection)?initialSelection:rows[0].key,mode='one',isolated=null,loaded=false,closed=false;
  let targetRows=rows,gesture=0;
  const root=sel=>shadow.querySelector(sel),all=sel=>[...shadow.querySelectorAll(sel)];
  const control=(key,icon,text,title,cls='')=>'<button type="button" data-ac="'+key+'" class="'+cls+'" title="'+title+'" aria-label="'+title+'">'+svg(icon)+text+'</button>';
  box.innerHTML=control('open','paint','外观','模型颜色、透明度与图层','opener')+
   '<section class="drawer" role="region" aria-label="模型外观" hidden>'+
     '<div class="top"><span class="heading">'+svg('paint')+'<span id="appearanceTitle">外观与图层</span></span>'+
      control('undo','undo','','撤销外观')+control('redo','redo','','重做外观')+control('close','close','','关闭外观')+'</div>'+
     '<section class="resolve" aria-label="核对外观差异" hidden>'+
       '<div class="row"><b>两处修改了同一项</b><output id="ofStep"></output></div>'+
       '<div class="of-object"><b id="ofName"></b><span id="ofWas"></span></div>'+
       '<div class="of-actions"><button type="button" data-ac="mine"><span>保留本窗口</span><strong></strong></button>'+
       '<button type="button" data-ac="theirs"><span>用另一窗口</span><strong></strong></button></div>'+
       '<label><input type="checkbox" id="ofRest">其余差异也选同一窗口</label>'+
       '<small>其余修改已合并。核对后点“保存外观”才会写入本机。</small></section>'+
     '<div id="batch" hidden><div class="batch-head"><b>多选'+caption+'</b><small id="batchCount"></small></div>'+
       '<input id="batchSearch" type="search" aria-label="筛选多选对象" placeholder="按名称、编号或分组搜索" autocomplete="off">'+
       '<div class="batch-links"><button data-ac="batch-all">选中搜索结果</button><button data-ac="batch-clear">清空</button></div>'+
       '<div id="batchItems" role="group" aria-label="可选对象"></div>'+
       '<div class="batch-buttons"><button data-ac="batch-back">取消</button><button data-ac="batch-use" class="save">应用选择</button></div></div>'+
     '<div class="scroll"><div class="block first"><div class="row"><label for="target" id="targetLabel">当前'+caption+'</label>'+
       control('move','move','移动','移动当前巷道','link')+
       control('focus','fit','定位','定位到当前对象','link')+'</div>'+
       '<input id="filter" type="search" autocomplete="off" placeholder="按名称或编号搜索" aria-label="搜索显示对象" '+(rows.length<12?'hidden':'')+'>'+
       '<select id="target" aria-label="选择显示对象"></select>'+
       '<div id="targets" aria-label="应用范围" role="group"><button data-scope="one">当前</button>'+
       '<button data-scope="group" title="同组对象">同组</button>'+
       '<button data-scope="picked" title="自选多项">多选</button><button data-scope="all">全部</button></div>'+
       '<small id="range"></small>'+
       '<div class="actions">'+control('visible','eye','可见','显示或隐藏所选范围')+control('lock','unlock','解锁','切换图上拾取锁定')+
       control('isolate','isolate','隔离','暂时只显示所选范围，关闭隔离后恢复')+'</div>'+
       '</div>'+
     '<div class="block"><div class="row"><b>颜色</b><div class="hex"><input id="swatch" type="color" aria-label="自定义颜色">'+
        '<input id="hex" aria-label="十六进制颜色" spellcheck="false" maxlength="7"></div></div>'+
       '<div class="swatches">'+swatches.map(c=>'<button class="chip" data-color="'+c+'" title="'+c+'" aria-label="颜色 '+c+'" style="--chip:'+c+'"></button>').join('')+'</div>'+
       '<label class="row" for="fade">透明度 <output id="percent"></output></label>'+
       '<input type="range" id="fade" min="0" max="95" step="1">'+
       '<div id="stroke"><label class="row" for="width">线宽 <output id="weight"></output></label><input id="width" type="range" min="1" max="6"></div>'+
       '<div class="styles">'+control('solid','solid','实体','实体显示')+control('wire','wire','线框','显示三角网')+'</div>'+
       '<div class="brush">'+control('copy-look','copy','<span aria-live="polite">复制外观</span>','复制当前对象的外观')+
       control('paste-look','brush','<i hidden aria-hidden="true"></i>粘贴外观','粘贴外观')+'</div>'+
     '</div></div>'+
     '<div class="bottom"><div class="read-confirm" hidden><span>放弃未保存的外观，重新读取本机设置？</span>'+
       '<button data-ac="keep">保留</button><button data-ac="discard">重新读取</button></div><div class="row status"><span id="message" role="status"></span><button type="button" data-ac="read" class="link">重新读取</button></div>'+
     '<div class="row">'+control('reset','reset','恢复默认','还原当前应用范围的外观')+control('save','save','保存外观','保存此模型的本机外观（Ctrl+S）','save')+'</div></div>'+
   '</section>';
  const drawer=root('.drawer'),search=root('#filter'),list=root('#target'),button=k=>root('[data-ac="'+k+'"]');
  const batch=root('#batch'),pickSearch=root('#batchSearch'),pickList=root('#batchItems');
  let chosen=new Set(),pending=null,askRead=false;
  const picked=k=>mode==='picked'&&chosen.has(k)&&!drawer.hidden;
  function countBatch(){
    const count=pending.size;
    root('#batchCount').textContent='已选 '+count+' / '+rows.length;
    button('batch-use').disabled=!count;
    button('batch-clear').disabled=!count;
    button('batch-all').disabled=!pickList.querySelector('input:not(:checked)');
  }
  function filterBatch(){
    const query=pickSearch.value.trim().toLowerCase().split(/\s+/);
    const part=document.createDocumentFragment();
    for(const r of rows){
      const text=[r.label,r.key,r.group].join(' ').toLowerCase();
      if(!query.every(t=>text.includes(t)))continue;
      const label=document.createElement('label'),input=document.createElement('input');
      input.type='checkbox';input.value=r.key;input.checked=pending.has(r.key);
      label.append(input,document.createTextNode(r.label));label.title=r.label;
      part.append(label);
    }
    pickList.replaceChildren(part.childNodes.length?part:'没有匹配项');
    pickList.scrollTop=0;countBatch();
  }
  function startBatch(){
    pending=new Set(mode==='picked'?chosen:[current]);refresh(false);onPaint(api);
    pickSearch.value='';filterBatch();
    drawer.classList.add('choosing');batch.hidden=false;
    pickSearch.focus({preventScroll:true});
  }
  function finishBatch(use){
    if(!pending)return;
    if(use&&pending.size){
      if(!pending.has(current)&&!take(pending.values().next().value)){
        root('#batchCount').textContent='请保留当前项';return;
      }
      chosen=pending;mode='picked';isolated=null;
    }
    pending=null;batch.hidden=true;drawer.classList.remove('choosing');
    pickList.replaceChildren();
    if(!closed){
      refresh();root('[data-scope=picked]').focus({preventScroll:true});
    }
  }
  function extend(k){
    if(closed||!map.has(k)||excluded(k)||store.blocked()||allow?.()===false)return;
    if(pending){
      if(pending.has(k))pending.delete(k);else pending.add(k);
      filterBatch();return;
    }
    const next=new Set(mode==='picked'?chosen:[current]);
    if(next.has(k)&&next.size>1)next.delete(k);else next.add(k);
    if(!next.has(current)&&!take(next.values().next().value))return;
    chosen=next;mode='picked';isolated=null;
    if(drawer.hidden)open();
    refresh();
  }
  pickSearch.oninput=filterBatch;
  pickList.onchange=e=>{
    const el=e.target;
    if(!pending||!map.has(el.value)||excluded(el.value))return;
    if(el.checked)pending.add(el.value);else pending.delete(el.value);
    countBatch();
  };
  function keys(){
    if(mode==='one')return [current];
    if(mode==='picked')return [...chosen];
    const g=map.get(current).group;
    return rows.filter(r=>mode==='all'||r.group===g).map(r=>r.key);
  }
  const masked=k=>get(k).hidden??map.get(k)?.hidden??false;
  const hidden=k=>excluded(k)||(isolated?!isolated.has(k):masked(k));
  function setBand(bounds,keys,primary){
    if(closed||kind!=='mine'||!map.has(primary)||!dock||allow?.()===false)return false;
    const limit=bounds?new Set(keys):null;
    if(limit&&!limit.has(primary))return false;
    if(pending)finishBatch(false);
    isolated=null;mode='one';chosen.clear();askRead=false;
    band=bounds;within=limit;current=primary;gesture++;
    rows=limit?allRows.filter(r=>limit.has(r.key)):allRows;
    search.value='';search.hidden=rows.length<12;options();refresh();
    return true;
  }
  const locked=k=>!!get(k).locked;
  const tint=k=>color(get(k).color||map.get(k)?.color);
  function options(){
    const text=search.value.trim().toLowerCase();
    targetRows=rows.filter(r=>!text||[r.label,r.group,r.key].join(' ').toLowerCase().includes(text));
    const fragment=document.createDocumentFragment();
    for(const r of targetRows){
      const o=document.createElement('option');o.value=r.key;o.textContent=r.label;fragment.append(o);
    }
    list.replaceChildren(fragment);
    list.value=current;
    if(!targetRows.length){const o=document.createElement('option');o.value='';o.textContent='没有匹配项';list.append(o);}
    else if(list.selectedIndex<0){const o=document.createElement('option');o.value='';o.textContent='选择匹配项（'+targetRows.length+'）';list.prepend(o);list.value='';}
  }
  const press=(el,v)=>el.setAttribute('aria-pressed',String(!!v));
  function resolution(s){
    const v=s.conflict,panel=root('.resolve');
    drawer.classList.toggle('resolving',!!v);
    host.dataset.conflicts=String(v?s.count-s.position+1:0);
    panel.hidden=!v;
    if(!v)return;
    const value=x=>fieldText(v.field,x);
    if(panel._active!==v){
      panel._active=v;panel.scrollTop=0;
      root('#ofRest').checked=false;
    }
    root('#ofStep').textContent=s.position+' / '+s.count;
    root('#ofName').textContent=(map.get(v.key)?.label||v.key)+' · '+fields[v.field];
    root('#ofWas').textContent='原设置　'+value(v.before);
    root('#ofRest').parentElement.hidden=s.position===s.count;
    for(const side of ['mine','theirs']){
      const b=button(side),el=b.querySelector('strong');
      el.textContent=value(v[side]);
      if(v.field==='color'&&v[side]){
        const dot=document.createElement('i');dot.style.backgroundColor=v[side];el.prepend(dot);
      }
    }
  }
  const scopeId=workspace();
  function updateSample(){
    if(closed)return;
    const brush=scopeId===workspace()&&sample?.scope===scopeId?sample.look:null;
    const ids=keys(),one=ids.length===1;
    const source=button('copy-look'),target=button('paste-look');
    const match=one&&brush&&same(brush,lookOf(map.get(ids[0]),get(ids[0])));
    source.disabled=!one||store.blocked()||scopeId!==workspace();
    source.title=one?'复制颜色、透明度及适用的线宽和线框设置':'请先选中一个取样对象';
    source.querySelector('span').textContent=match?'已复制':'复制外观';
    const ready=!!brush&&ids.some(k=>Object.keys(paintDelta(map.get(k),get(k),brush)).length);
    target.disabled=!ready||store.blocked();
    const chip=target.querySelector('i');
    chip.hidden=!brush;chip.style.backgroundColor=brush?.color||'';
    const tip=brush?(ready?'应用到 '+ids.length+' 项':'外观已相同')+' · '+brush.color.toUpperCase()+
      ' · 透明度 '+(100-brush.opacity)+'%'+(brush.width?' · '+brush.width+' px':'')+
      (brush.wire===undefined?'':brush.wire?' · 线框':' · 实体')+'。保留锁定和显隐。':'先从一个对象复制外观';
    target.title=tip;target.setAttribute('aria-label','粘贴外观，'+tip);
    source.setAttribute('aria-label',source.querySelector('span').textContent+'，'+source.title);
  }
  sampleListeners.add(updateSample);
  function copyLook(){
    if(store.blocked()||keys().length!==1||scopeId!==workspace())return;
    sample={scope:scopeId,look:lookOf(map.get(current),get(current))};
    for(const update of sampleListeners)update();
  }
  function pasteLook(){
    if(!sample||sample.scope!==scopeId||scopeId!==workspace()||store.blocked())return;
    const look=sample.look;
    change(k=>paintDelta(map.get(k),get(k),look));
  }
  function update(){
    if(closed)return;
    updateSample();
    const r=map.get(current),c=tint(current),s=store.status();
    resolution(s);
    const groupCount=rows.filter(x=>x.group===r.group).length;
    if(!r.group||groupCount<2||groupCount===rows.length)if(mode==='group')mode='one';
    root('[data-scope=group]').hidden=!r.group||groupCount<2||groupCount===rows.length;
    root('#targets').hidden=rows.length===1;
    const ids=keys(),isHidden=hidden(current);
    const key=ids.includes(current)?current:ids[0],colorKey=tint(key);
    const stacked=ids.length>1;
    root('#targetLabel').textContent=(stacked?'主选':'当前')+caption;
    root('#appearanceTitle').textContent=stacked?'已选 '+ids.length+' 项':'外观与图层';
    const move=dock&&kind==='mine'?document.getElementById('cadStart'):null;
    const multiple=stacked&&mode==='picked';
    const obstacle=move&&multiple?ids.find(k=>hidden(k)||locked(k)||map.get(k).boundary):null;
    button('move').hidden=!move||stacked&&!multiple||!!s.conflict;
    button('move').disabled=!move||move.disabled||!!obstacle||store.blocked();
    button('move').title=obstacle?map.get(obstacle).label+' 已隐藏、已锁定或为外部边界':multiple?'平移已选 '+ids.length+' 段巷道':move?.title||'移动所选巷道';
    if(button('move').dataset.multiple!==String(multiple)){
      button('move').innerHTML=svg('move')+(multiple?'平移':'移动');
      button('move').dataset.multiple=String(multiple);
    }
    button('focus').title=stacked?'定位主选对象':'定位到当前对象';
    const rangeText=mode==='group'?'同组 · '+r.group:mode==='all'?'全部'+caption:
      mode==='picked'?(stacked?'自选'+caption:map.get(key).label):r.label;
    const someColor=ids.some(k=>tint(k)!==colorKey);
    const shown=ids.filter(k=>!hidden(k)).length,locks=ids.filter(locked).length;
    const solids=ids.filter(k=>map.get(k).wire!==false),lines=ids.filter(k=>map.get(k).width);
    const visibility=shown===ids.length,unlocked=locks===0;
    const range=root('#range');
    range.textContent=rangeText+' · '+ids.length+' 项'+(band?'　标高内':'')+(isolated?'　临时隔离':'');
    range.title=stacked?ids.slice(0,15).map(k=>map.get(k).label).join('、')+(ids.length>15?'…':''):rangeText;
    host.dataset.scope=mode;host.dataset.count=String(ids.length);
    all('[data-scope]').forEach(b=>press(b,b.dataset.scope===mode));
    button('visible').innerHTML=svg(visibility?'eye':'hide')+(visibility?'可见':shown?'部分可见':'已隐藏');
    button('lock').innerHTML=svg(unlocked?'unlock':'lock')+(unlocked?'可拾取':locks===ids.length?'已锁定':'部分锁定');
    button('isolate').innerHTML=svg('isolate')+(isolated?'退出隔离':'隔离');
    button('isolate').disabled=!isolated&&ids.length===rows.length;
    button('visible').disabled=!!isolated;
    button('visible').title=isolated?'退出隔离后可调整显隐':visibility?'隐藏应用范围内的对象':'显示应用范围内的对象';
    button('lock').title=locks?'解锁应用范围内的对象':
      kind==='mine'?'锁定图上拾取和工作台几何编辑，不影响外部软件回件':'锁定图上拾取，防止误选';
    button('focus').hidden=!focus;button('focus').disabled=isHidden;
    press(button('visible'),visibility);press(button('lock'),unlocked);press(button('isolate'),isolated);
    if(shown&&!visibility)button('visible').setAttribute('aria-pressed','mixed');
    if(locks&&locks!==ids.length)button('lock').setAttribute('aria-pressed','mixed');
    const hex=root('#hex');
    if(shadow.activeElement!==hex)hex.value=someColor?'':colorKey.toUpperCase();
    hex.placeholder=someColor?'混合颜色':'#RRGGBB';
    root('#swatch').value=colorKey;
    const sample=root('.hex');
    sample.classList.toggle('mixed',someColor);
    if(someColor){
      sample.style.setProperty('--colour-a',colorKey);
      sample.style.setProperty('--colour-b',tint(ids.find(k=>tint(k)!==colorKey)));
    }
    root('#swatch').title=someColor?'多种颜色，点击统一所选项颜色':'自定义颜色';
    all('[data-color]').forEach(b=>press(b,!someColor&&b.dataset.color===colorKey));
    const opacity=k=>get(k).opacity??map.get(k).opacity??100;
    const width=k=>get(k).width||map.get(k)?.width||1;
    root('#fade').value=100-opacity(key);
    root('#percent').textContent=ids.some(k=>opacity(k)!==opacity(key))?'混合':root('#fade').value+'%';
    root('#stroke').hidden=!lines.length;
    root('#width').value=width(lines[0]);
    root('#weight').textContent=lines.some(k=>width(k)!==width(lines[0]))?'混合':root('#width').value+' px';
    root('.styles').hidden=!solids.length;
    press(button('wire'),solids.every(k=>get(k).wire));press(button('solid'),solids.every(k=>!get(k).wire));
    const msg=root('#message');
    msg.textContent=s.message||(s.dirty?(send?'外观尚未保存':'仅在本窗口生效'):(send?'仅修改本机显示':'仅在本窗口生效'));
    msg.classList.toggle('error',s.invalid);
    root('.heading').classList.toggle('unsaved',(s.dirty||!!s.conflict)&&!!send);
    root('.read-confirm').hidden=!askRead;
    root('.status').hidden=askRead;
    root('.scroll').classList.toggle('pending',s.invalid);
    root('.scroll').inert=store.blocked();
    button('save').hidden=!send;
    button('read').hidden=!send;
    button('save').disabled=store.blocked()||!s.dirty;
    button('read').disabled=s.waiting;
    button('undo').disabled=store.blocked()||!s.undo;button('redo').disabled=store.blocked()||!s.redo;
    button('reset').disabled=store.blocked()||!ids.some(k=>Object.keys(get(k)).length)&&!isolated;
    button('open').classList.toggle('changed',s.dirty||!!s.conflict);
    if(button('open').dataset.isolated!==String(!!isolated)){
      button('open').dataset.isolated=String(!!isolated);
      button('open').innerHTML=svg(isolated?'isolate':'paint')+(isolated?'已隔离':'外观');
    }
    host.dataset.selected=current;host.dataset.color=c;
    host.dataset.ready=String(s.loaded&&!s.waiting);host.dataset.dirty=String(s.dirty);
    host.dataset.hidden=String(isHidden);host.dataset.locked=String(locked(current));
    host.dataset.opacity=String(100-(+root('#fade').value));
  }
  function selected(key){
    if(closed||!map.has(key)||excluded(key))return;
    if(key===current&&mode==='one')return;
    // Only explicit bulk actions may continue to target more than one object.
    mode='one';chosen.clear();
    current=key;askRead=false;
    search.value='';options();
    if(isolated){isolated=new Set(keys());refresh();}
    else update();
  }
  function refresh(redraw=true){
    if(closed)return;
    if(redraw)onPaint(api);
    update();
  }
  function open(key){
    if(closed||allow?.()===false||key&&excluded(key))return;
    beforeOpen?.();
    if(map.has(key)){
      // A direct swatch or object action always targets exactly that object.
      mode='one';chosen.clear();
      if(isolated&&!isolated.has(key))isolated=null;
      selected(key);
    }
    if(dock){
      app.classList.remove('wide');app.classList.add('inspecting');
      dock.hidden=false;
      dock.append(host);box.classList.add('attached');
      if(matchMedia('(max-width:1000px)').matches){
        requestAnimationFrame(()=>{if(dock.contains(host))dock.parentElement.scrollIntoView({block:'nearest'});});
      }
    }
    search.value='';options();drawer.hidden=false;button('open').hidden=true;
    host.dataset.open='true';
    askRead=false;refresh();
  }
  function close(){
    askRead=false;
    if(pending)finishBatch(false);
    if(dock&&dock.contains(host)){
      dock.hidden=true;app.classList.remove('inspecting');box.classList.remove('attached');container.append(host);
    }
    const redraw=!drawer.hidden;
    mode='one';chosen.clear();
    drawer.hidden=true;button('open').hidden=false;host.dataset.open='false';
    if(!closed&&redraw)refresh();
  }
  function change(patch,token=''){
    const unmask=isolated&&(patch?.hidden!==undefined||patch===null);
    if(unmask)isolated=null;
    askRead=false;
    const ids=keys().filter(k=>!(patch?.wire!==undefined&&map.get(k).wire===false)&&
      !(patch?.width!==undefined&&!map.get(k).width));
    const normalized=patch?.hidden!==undefined?k=>({hidden:store.override(k,'hidden',patch.hidden,!!map.get(k).hidden)}):
      patch?.locked!==undefined?k=>({locked:store.override(k,'locked',patch.locked,false)}):patch;
    if(!store.change(ids,normalized,token))refresh(!!unmask);
  }
  function setVisibility(mapping){
    const show=Object.entries(mapping);
    isolated=null;
    // Keep the normal layer tree and this panel consistent without coupling
    // engineering measurements or the underlying geometry to visibility.
    const entries=show.filter(([k])=>map.has(k));
    const values=new Map(entries);
    if(!store.change([...values.keys()],k=>({hidden:store.override(k,'hidden',!values.get(k),!!map.get(k).hidden)})))refresh();
  }
  function dispose(){
    closed=true;sampleListeners.delete(updateSample);close();host.remove();store.listeners.delete(refresh);
  }
  // The context menu always targets exactly the row that opened it.
  function quick(k,op){
    if(closed||kind!=='mine'||!map.has(k)||excluded(k)||store.blocked()||pending||allow?.()===false)return false;
    if(op==='isolate'){
      if(!isolated&&hidden(k))return false;
      isolated=isolated?null:new Set([k]);refresh();return true;
    }
    if(op==='visible'&&!isolated){
      setVisibility({[k]:masked(k)});return true;
    }
    if(op==='show'){
      setVisibility(Object.fromEntries(rows.map(r=>[r.key,true])));return true;
    }
    if(op==='lock'){
      return store.change([k],{locked:store.override(k,'locked',!locked(k),false)});
    }
    return false;
  }
  const api={selected,open,close,dispose,hidden,locked,get,tint,quick,guard:store.guard,
    recheck:store.recheck,count:()=>keys().length,setVisibility,picked,extend,
    ready:()=>new Promise(resolve=>{
      const check=()=>{if(!store.status().waiting){store.listeners.delete(check);resolve();}};
      store.listeners.add(check);check();
    }),
    isolated:()=>isolated!==null,refresh,get rows(){return rows;},key:()=>current,
    band:()=>band,setBand,masked,excluded,boundary:k=>!!map.get(k)?.boundary,
    // Moving a group is opt-in: style scopes such as “全部” never select geometry.
    explicit:()=>pending?null:mode==='picked'?[...chosen]:mode==='one'?[current]:null,
    resumePick(list){
      if(closed||!list?.includes(current)||list.some(k=>!map.has(k)||excluded(k)))return;
      open();if(drawer.hidden)return;
      mode='picked';chosen=new Set(list);refresh();
    },
    obstruction:()=>{
      const node=drawer.hidden?button('open'):drawer;
      if(!node.getClientRects().length||dock&&!drawer.hidden)return null;
      return node.getBoundingClientRect();
    },
    inset:()=>{
      if(drawer.hidden||dock||!drawer.clientWidth)return 0;
      const w=container.clientWidth;
      return Math.min(Math.max(0,w-150),drawer.offsetWidth+16)*(position==='left'?-1:1);
    }};
  store.listeners.add(refresh);
  function take(k){
    if(!map.has(k)||excluded(k))return false;
    if(onPick?.(k)===false){
      search.value='';options();update();return false;
    }
    selected(k);return true;
  }
  search.oninput=options;
  search.onkeydown=e=>{if(e.key==='Enter'&&!e.repeat&&!e.isComposing&&e.keyCode!==229&&targetRows.length)take(targetRows[0].key);};
  list.onchange=()=>take(list.value);
  const hexInput=root('#hex');
  let typingHex=false,cancelHex=false;
  hexInput.oninput=()=>{typingHex=true;hexInput.removeAttribute('aria-invalid');};
  function acceptHex(keepFocus){
    const value='#'+hexInput.value.trim().replace(/^#/,'');
    if(!/^#[\da-fA-F]{6}$/.test(value)){
      if(keepFocus){
        hexInput.setAttribute('aria-invalid','true');hexInput.select();
      }else{
        typingHex=false;hexInput.removeAttribute('aria-invalid');
        hexInput.value=tint(current).toUpperCase();
      }
      root('#message').textContent='请输入六位颜色值';return false;
    }
    if(store.blocked())return false;
    typingHex=false;hexInput.removeAttribute('aria-invalid');
    change({color:value.toLowerCase()});hexInput.value=value.toUpperCase();
    return true;
  }
  hexInput.onkeydown=e=>{
    if(e.key==='Enter'&&!e.isComposing&&e.keyCode!==229){
      e.preventDefault();if(!typingHex||acceptHex(true))hexInput.blur();
    }
  };
  hexInput.onchange=()=>{if(!cancelHex)acceptHex(false);};
  for(const [q,k,convert] of [['#swatch','color',color],['#fade','opacity',v=>100-Number(v)],['#width','width',Number]]){
    const el=root(q);
    el.oninput=()=>change({[k]:convert(el.value)},[k,current,mode,gesture].join(':'));
    el.onchange=()=>gesture++;
    el.onpointerdown=()=>gesture++;
  }
  box.addEventListener('click',e=>{
    const b=e.target.closest('button');if(!b||b.disabled)return;
    const {ac,scope:range,color:c}=b.dataset;gesture++;
    if(c)return change({color:c});
    if(range){
      if(range==='picked')return startBatch();
      mode=range;askRead=false;
      if(isolated)isolated=range==='all'?null:new Set(keys());
      refresh();return;
    }
    switch(ac){
      case 'copy-look':copyLook();break;
      case 'paste-look':pasteLook();break;
      case 'open':open();break;
      case 'close':close();break;
      case 'batch-back':finishBatch(false);break;
      case 'batch-use':finishBatch(true);break;
      case 'batch-all':
        for(const el of pickList.querySelectorAll('input')){el.checked=true;pending.add(el.value);}
        countBatch();break;
      case 'batch-clear':pending.clear();filterBatch();break;
      case 'mine':case 'theirs':{
        const all=root('#ofRest').checked,more=store.status().count>store.status().position;
        store.choose(ac==='mine',all);
        if(all||!more)button('read').focus({preventScroll:true});
        break;
      }
      case 'save':askRead=false;store.transfer(true);break;
      case 'read':
        if(!store.status().loaded)store.recheck();
        else if(store.status().dirty){askRead=true;update();button('keep').focus();}
        else store.transfer(false);
        break;
      case 'keep':askRead=false;update();break;
      case 'discard':askRead=false;store.transfer(false);break;
      case 'undo':case 'redo':store.reverse(ac==='redo');break;
      case 'move':if(dock&&kind==='mine')document.getElementById('cadStart')?.click();break;
      case 'focus':focus?.(current);break;
      case 'wire':case 'solid':change({wire:ac==='wire'});break;
      case 'reset':change(null);break;
      case 'visible':change({hidden:keys().every(k=>!hidden(k))});break;
      case 'lock':change({locked:!keys().some(locked)});break;
      case 'isolate':isolated=isolated?null:new Set(keys());refresh();break;
    }
  });
  host.addEventListener('keydown',e=>{
    e.stopPropagation();
    if(e.key==='Escape'&&!e.isComposing&&e.keyCode!==229){
      e.preventDefault();
      if(shadow.activeElement===hexInput&&typingHex){
        typingHex=false;hexInput.removeAttribute('aria-invalid');
        cancelHex=true;try{hexInput.blur();}finally{cancelHex=false;}
        update();return;
      }
      if(pending)return finishBatch(false);
      if(askRead){askRead=false;update();return;}
      close();button('open').focus({preventScroll:true});return;
    }
    if(send&&(e.ctrlKey||e.metaKey)&&!e.shiftKey&&!e.altKey&&!e.isComposing&&e.key.toLowerCase()==='s'){
      e.preventDefault();
      if(pending||askRead||drawer.hidden||e.repeat||e.keyCode===229)return;
      if(shadow.activeElement===hexInput&&typingHex&&!acceptHex(true))return;
      if(!button('save').disabled)store.transfer(true);
      return;
    }
    if(pending)return;
    if(dock&&kind==='mine'&&!e.defaultPrevented&&e.key.toLowerCase()==='m'&&!e.repeat&&
       !e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229&&
       !askRead&&!typingHex&&!drawer.hidden&&!button('move').disabled&&!button('move').hidden&&
       !shadow.activeElement?.matches('input,select,textarea,[contenteditable]')){
      e.preventDefault();button('move').click();return;
    }
    if((e.ctrlKey||e.metaKey)&&!['INPUT','SELECT'].includes(shadow.activeElement?.tagName)&&['z','y'].includes(e.key.toLowerCase())){
      e.preventDefault();store.reverse(e.shiftKey||e.key.toLowerCase()==='y');
    }
  });
  // Initial material application runs after the owner has installed its handler.
  queueMicrotask(()=>{if(!closed){refresh();}});
  return api;
}
function painted(obj,c,style,visible,emissive=null){
  if(!obj?.material)return;
  const m=obj.material;
  const saved=m.userData.cadBase??={color:'#'+m.color.getHexString(),opacity:m.opacity,
    transparent:m.transparent,depthWrite:m.depthWrite,wire:m.wireframe,vertexColors:m.vertexColors};
  const alpha=style.opacity===undefined?saved.opacity:style.opacity*.01;
  const transparent=style.opacity===undefined?saved.transparent:alpha<.999;
  const wire=style.wire??saved.wire;
  const vertexColors=style.color?false:saved.vertexColors;
  if(transparent!==m.transparent||obj.isMesh&&wire!==m.wireframe||m.vertexColors!==vertexColors)m.needsUpdate=true;
  m.color.set(c||saved.color);m.opacity=alpha;m.transparent=transparent;
  m.depthWrite=style.opacity===undefined?saved.depthWrite:(alpha>=.999&&obj.isMesh===true);
  if(obj.isMesh)m.wireframe=wire;
  m.vertexColors=vertexColors;
  if(emissive&&m.emissive)m.emissive.set(emissive);
  obj.visible=visible;
}
// A local picking/geometry lock is a workbench editing aid. It never
// changes the source files or the rules for accepting a native return.
function checkGeometry(cad,model,changes){
  if(!cad||!model?.segments?.length||!changes?.length)return;
  const touched=new Set(),nodes=new Set(),byId=new Map(model.segments.map(s=>[s.airway_id,s]));
  for(const {airway_id,field,value} of changes){
    const s=byId.get(airway_id);
    if(!s||!['length_m','start_m','end_m','width_m','height_m'].includes(field))continue;
    const before=s[field];
    if(Array.isArray(before)?Array.isArray(value)&&before.every((v,i)=>v===value[i]):before===value)continue;
    touched.add(airway_id);
    if(field==='start_m')nodes.add(s.start_node);
    if(field==='end_m'||field==='length_m')nodes.add(s.end_node);
  }
  if(!touched.size)return;
  const problem=cad.guard?.();if(problem)throw Error(problem);
  for(const row of model.segments){
    if((touched.has(row.airway_id)||nodes.has(row.start_node)||nodes.has(row.end_node))&&cad.locked('v'+row.airway_id))
      throw Error('V'+String(row.airway_id).padStart(3,'0')+' 已锁定。请在外观中解锁后再编辑几何或共享端点。');
  }
}
function network(view,scope,options={}){
  const rows=view.pieces.map(p=>{
    const s=p.row;
    return {key:'v'+s.airway_id,label:window.MineView.airwayName(s,true)+
      (s.segment>1?' / '+s.segment:''),group:s.source_route||s.route||s.axis_layer||'',boundary:s.role==='external',color:p.color,width:1,wire:s.role!=='external'};
  });
  const byKey=new Map(rows.map(row=>[row.key,row]));
  const repaint=a=>{
    for(const p of view.pieces){
      const id=p.row.airway_id,k='v'+id,source=a.get(k),selected=view.id===id;
      const other=view.movePair&&!view.movePair.has(id);
      const style=other?{...source,opacity:Math.min(7,source.opacity??100)}:source;
      // Live grade changes may turn a level gallery into a ramp or a shaft.
      // Retain explicit colour overrides and update only the automatic swatch.
      byKey.get(k).color=p.color;
      const show=!a.hidden(k)&&view.layers.solid!==false;
      const c=view.shade?.colors.get(k)||style.color||p.color;
      painted(p.mesh,c,style,show,'#000000');
      const edge={opacity:Math.round((style.opacity??100)*(view.shade?.muted?.has(k)?.08:selected?.56:.4))};
      painted(p.outline,'#cbeaff',edge,show&&!style.wire);
    }
    options.onPaint?.(a);
    view.draw();
  };
  const select=k=>{const n=+k.slice(1);if(n!==view.id)view.onPick(n);return n===view.id;};
  view.cad=appearance({container:view.el.parentElement,kind:'mine',scope,rows,caption:'巷道',position:options.position||'right',
    selected:'v'+view.id,onPaint:repaint,onPick:select,focus:k=>{select(k);if('v'+view.id===k)view.focus();},
    allow:()=>!view.cadMoving,beforeOpen:options.beforeStyle});
  return view.cad;
}
function focusBounds(view,objects){
  const lo=[Infinity,Infinity,Infinity],hi=lo.map(x=>-x);
  for(const o of objects)for(let i=0;i<3;i++){
    lo[i]=Math.min(lo[i],o.bounds.lo[i]);hi[i]=Math.max(hi[i],o.bounds.hi[i]);
  }
  if(!Number.isFinite(lo[0]))return;
  view.centre=lo.map((n,i)=>(n+hi[i])/2);
  const inset=view.cad?.inset?.()||0;
  view.fitted=false;view.s=.73*Math.min(view.w-Math.abs(inset),view.h)/Math.max(1,Math.hypot(...lo.map((n,i)=>hi[i]-n)));
  if(inset)view.centre=view.centre.map((v,i)=>v+view.right[i]*inset/(2*view.s));
  view.draw();
}
function layerLook(view,id,style){
  return view.xray?.has(id)?{...style,opacity:Math.min(style.opacity??100,8)}:style;
}
function layers(view,{scope,kind,rows,position='right',onPaint,onPick,focus,container,prepare}){
  const lookup=new Map(rows.map(r=>[r.key,r]));
  const ids=new Map(rows.map(r=>[r.layer,r.key]));
  let edge=0;
  const draw=a=>{
    const inset=a.inset();
    prepare?.(a);
    let recenter=inset!==edge;
    edge=inset;
    for(const r of rows){
      const k=r.key,id=r.layer,c=a.tint(k),s=layerLook(view,id,a.get(k)),visible=!a.hidden(k);
      const group=view.groups?.get(id);
      if(group)group.color=c;
      recenter||=view.layers[id]!==visible;
      view.layers[id]=visible;
      for(const obj of view.layerObjects[id]||[]){
        const line=obj.isLineSegments&&r.wire!==false;
        painted(obj,s.color||r.color,line&&s.opacity!==undefined?{...s,opacity:Math.round(.83*s.opacity)}:s,visible);
      }
    }
    if(view.chosen&&!view.layers[view.chosen.key])view.select(null);
    onPaint?.(a);
    if(recenter&&view.fitted&&view.groups)view.fit();else view.draw();
  };
  const api=appearance({container:container||view.el.parentElement,scope,kind,rows,position,onPick,onPaint:draw,
    focus:focus||((view.groups)?(k=>focusBounds(view,view.groups.get(lookup.get(k).layer).items)):null)});
  if(api){
    api.keyFor=layer=>ids.get(layer);
    api.byLayer=k=>layerLook(view,k,api.get(ids.get(k)));
    api.layers=entries=>{
      const pairs=entries.map(([k,v])=>[ids.get(k),v]).filter(([key])=>key!==undefined);
      if(pairs.length)api.setVisibility(Object.fromEntries(pairs));
    };
  }
  view.cad=api;
  return api;
}
function road(view,scope,paint){
  const rows=view.model.groups.map(g=>({key:'r-'+g.key,layer:g.key,label:g.name,color:paint(g),group:'道路曲面'}));
  for(const [id,label,c,opacity,width] of [['trace','路线中线','#f9f2c7',100,2],['gaps','待核断面','#ff8a65',100,3],['ground','地形等高线','#a7c4ba',21,1]]){
    if(id==='ground'&&!view.contours.length)continue;
    rows.push({key:'r-'+id,layer:id,label,color:c,opacity,width,wire:false,group:'道路参照'});
  }
  return layers(view,{kind:'road',scope,rows,onPaint:a=>{
    for(const el of document.querySelectorAll('#tree [data-layer],#legend [data-layer]')){
      const k=a.keyFor(el.dataset.layer);if(!k)continue;
      const show=!a.hidden(k);
      if(el.tagName==='INPUT')el.checked=show;
      else el.classList.toggle('off',!show);
      const sw=(el.tagName==='INPUT'?el.parentElement:el).querySelector('.sw');
      if(sw)sw.style.background=a.tint(k);
    }
  }});
}
function swatch(el,open,name){
  el.setAttribute('tabindex','0');el.setAttribute('role','button');
  el.setAttribute('aria-label','修改外观 · '+name);
  el.title='修改外观 · '+name;
  const see=e=>{e.stopPropagation();e.preventDefault();open();};
  el.onclick=see;
  el.onkeydown=e=>{if(e.key==='Enter'||e.key===' ')see(e);};
}
window.MineCAD={layerLook,lookOf,paintDelta,elevationRows,shadeScale,swatch,checkGeometry,requestStyles,pendingStyles,configure:(request,current=()=>'',changed=null)=>{send=request;workspace=current;onDrafts=changed;},appearance,painted,network,layers,road,preferences,focusBounds};
})();
