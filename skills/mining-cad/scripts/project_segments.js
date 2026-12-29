/* A spatial index over the displayed, sealed physical axes. This is deliberately
   independent of the edit selection. Node ID and position must both agree. */
(()=>{
'use strict';
const code=id=>'V'+String(id).padStart(3,'0');
const num=x=>String(Number(x.toFixed(3)));
const key=s=>String(s).normalize('NFKC').trim().toLocaleUpperCase();
const label=n=>((typeof n==='string'&&n.trim()&&n.length<=128)||Number.isSafeInteger(n))?n:null;
const metric=x=>Math.abs(x)>1e-7&&Math.abs(x)<.001?Number((x*1e3).toPrecision(3))+' mm':num(x)+' m';
const sign=v=>v>0?'升':'降';
function savedLabel(row){
  if(!row||!row.wind)return '';
  if(row.wind==='zero'||row.wind==='trace')return row.wind==='zero'?'存档 · 零风量':'存档 · 风量接近零';
  const [a,b]=row.ends;
  if(a===null||b===null||a===b)return '';
  if(row.wind==='forward')return '存档风向　'+a+' → '+b;
  if(row.wind==='reverse')return '存档风向　'+b+' → '+a;
  return '';
}
function index(data){
  const items=new Map(),joints=new Map(),levels=new Set();
  const complete=data.total===data.ids.length;
  for(const [i,line] of data.lines.entries()){
    const id=data.ids[i],ends=[0,1].map(k=>label(data.ends?.[i]?.[k]));
    const [e,n,z,x,y,h]=line,flat=Math.hypot(x-e,y-n),dz=h-z,length=Math.hypot(flat,dz);
    const kind=length<=1e-7?'点':flat<=1e-7?'竖直':Math.abs(dz)<=1e-7?'水平':'倾斜';
    const wind=Array.isArray(data.wind)&&data.wind.length===data.ids.length?data.wind[i]:null;
    const row={id,ends,line,length,flat,dz,kind,wind,levels:[z,h].map(num)};
    items.set(id,row);
    for(const level of row.levels)levels.add(level);
    for(const [k,ref] of ends.entries()){
      if(ref===null)continue;
      const p=line.slice(k*3,k*3+3);
      if(!joints.has(ref))joints.set(ref,{p,rows:[],ok:true});
      const joint=joints.get(ref);
      joint.ok&&=Math.hypot(...p.map((v,a)=>v-joint.p[a]))<=1e-7;
      joint.rows.push({id,p});
    }
  }
  // A sampled graph cannot reliably describe immediate neighbours.
  function adjacent(id,port=null){
    const row=items.get(id),result=new Set();
    if(!complete||!row)return result;
    for(const [k,ref] of row.ends.entries()){
      if(port!==null&&k!==port)continue;
      const joint=joints.get(ref);
      if(!joint?.ok)continue;
      for(const neighbour of joint.rows)if(neighbour.id!==id&&
        Math.hypot(...neighbour.p.map((x,j)=>x-row.line[k*3+j]))<=1e-7)result.add(neighbour.id);
    }
    return result;
  }
  return {complete,items,adjacent,all:[...items.values()].sort((a,b)=>a.id-b.id),levels:[...levels].sort((a,b)=>+b-a)};
}
function editorGraph(segments){
  return index({total:segments.length,ids:segments.map(x=>x.airway_id),
    lines:segments.map(x=>[...x.start_m,...x.end_m]),
    ends:segments.map(x=>[x.start_node,x.end_node])});
}
// A list filter does not change isolation, camera, current selection or a draft.
function connected(graph,pivot,rows,only){
  const links=graph.adjacent(pivot),ids=new Set();
  for(const r of rows)if(links.has(r.airway_id))ids.add(r.airway_id);
  const active=!!(only&&ids.size);
  return {ids,active,rows:active?rows.filter(x=>x.airway_id===pivot||ids.has(x.airway_id)):rows};
}
function match(graph,filter){
  const {query='',kind='',level='',near=null,anchor=null}=filter;
  const terms=key(query).split(/\s+/).filter(Boolean);
  const n=terms.length===1&&/^V?\d+$/.test(terms[0])?Number(terms[0].replace('V','')):null;
  const origin=graph.items.get(anchor),pivot=graph.items.get(near),linked=graph.adjacent(anchor),vicinity=graph.adjacent(near,filter.branch);
  const matches=(r,t)=>{
    if(/^Z[=+-]?\d+(?:\.\d+)?$/.test(t))return r.levels.includes(num(Number(t.replace(/^Z=?/,''))));
    if(/^V\d+$/.test(t))return code(r.id).includes(t)||String(r.id).startsWith(t.slice(1))||r.id===Number(t.slice(1));
    return [code(r.id),r.kind,...r.ends.filter(v=>v!=null)].some(s=>key(s).includes(t));
  };
  const group=graph.all.filter(r=>(!level||r.levels.includes(level))&&(!kind||kind===r.kind)&&
    (!pivot||pivot===r||vicinity.has(r.id))&&terms.every(t=>matches(r,t)));
  const priority=r=>n!==null&&n===r.id?0:terms.length?3:r===origin?1:linked.has(r.id)?2:3;
  return group.sort((a,b)=>priority(a)-priority(b)||a.id-b.id);
}
function description(row){
  const [p,q]=row.ends,about=p===null||q===null?row.kind:p+' → '+q;
  return [about,row.kind+' · '+metric(row.length)+' · '+(Math.abs(row.dz)>1e-7?sign(row.dz)+' '+metric(Math.abs(row.dz)):'Z '+row.levels[0]+' m')];
}
function create({page,root,rows,icon,esc,action,exitAtlas}){
  const $=s=>page.querySelector(s);
  const panel=$('.hp-dashboard'),side=$('.hp-aside'),quick=$('#hpFindSegments');
  const single=rows.length===1;
  const element=document.createElement('section');
  element.className='hp-segments';element.hidden=true;side.append(element);
  element.innerHTML='<div class="hs-title"><h2>巷段定位</h2><small class="hs-count"></small>'+
     (single?'':'<button type="button" class="hs-exit">'+icon('layers')+'方案列表</button>')+'</div>'+
    '<div class="hs-query">'+icon('search')+'<input type="search" id="hsQuery" role="combobox" aria-label="按巷段编号、节点或端点标高查找" aria-autocomplete="list" aria-controls="hsResults" aria-expanded="true" placeholder="V 号、节点或标高 Z120" autocomplete="off"><kbd>/</kbd></div>'+
    '<div class="hs-refine"><div class="hs-kinds"></div><select id="hsLevel" aria-label="端点标高（米）" title="任一端点标高，单位米"></select></div>'+
    '<div class="hs-near" hidden><b></b><button type="button" aria-pressed="false"></button></div>'+
    '<div id="hsResults" role="listbox" aria-label="预览中的实体巷段" tabindex="-1"></div>'+
    '<div class="hs-footer"><small role="status"></small><button type="button" class="hs-go"></button></div>';
  const query=$('#hsQuery'),list=$('#hsResults'),count=$('.hs-count'),level=$('#hsLevel'),kinds=$('.hs-kinds');
  const near=$('.hs-near'),around=near.querySelector('button'),go=$('.hs-go'),hint=$('.hs-footer small');
  let control,graph,result=[],filter,selected=null,expanded=false,opened=false,local=false;
  const resetFilter=()=>{
    filter={query:'',kind:'',level:'',near:null,branch:null,anchor:null};
    query.value='';level.value='';expanded=false;
  };
  const detail=$('#hpDetail'),surface=root.querySelector('canvas'),guide=root.querySelector('.hp-guide');
  let locked=false,holding=false;
  function narrow(){
    return !!(filter.kind||filter.level||filter.near||filter.query.trim())&&result.length<graph.all.length;
  }
  function focusArea(){
    const primary=graph.items.get(selected),shown=new Set(),ids=new Set();
    let row=null;
    if(primary){
      const {ends,line,id}=primary;
      const slots=[graph.adjacent(id,0).size,graph.adjacent(id,1).size];
      row={ends,line,slots,id};ids.add(id);shown.add(id);
      if(graph.complete){
        for(const target of graph.adjacent(id)){
          if(filter.near&&!result.some(r=>r.id===target))continue;
          shown.add(target);
          if(holding)ids.add(target);
        }
      }
    }else for(const r of result){shown.add(r.id);ids.add(r.id);}
    return {key:(holding?'group':'near')+'-'+(selected||'results'),ids,shown,row};
  }
  function refreshDetail(){
    const active=opened&&(!!selected||narrow()&&result.length>0);
    if(!active)locked=holding=false;
    const close=locked||holding;
    detail.hidden=!active;
    detail.textContent=holding?'松开还原':locked?'回全矿':selected?'细看 '+code(selected):'细看结果';
    detail.setAttribute('aria-pressed',String(close));
    detail.title=close?'回到原视角（F）':'细看当前范围（F）。在图上或巷段列表按住空格可临时放大。';
    if(holding&&selected)putGuide('临时查看相连段 · 松开空格还原');
    else if(locked&&selected){
      const row=graph.items.get(selected),line=row.line;
      putGuide(code(selected)+' · 宽 '+num(line[6])+' × 高 '+num(line[7])+' m · '+description(row)[1]);
    }else if(locked)putGuide('已放大 '+result.length+' 段 · 点选可细看');
    else if(opened&&selected)putGuide('已选 '+code(selected)+' · '+action.dataset.id);
    else if(opened)putGuide('拖动旋转 · 单击选择巷道');
    control?.detail(close?focusArea():null);
  }
  function putGuide(text){
    guide.textContent=text;guide.title=text;
  }
  function detailMode(){
    if(!opened||detail.hidden)return;
    holding=false;locked=!locked;
    refreshDetail();
  }
  function release(){
    if(!holding)return;
    holding=false;refreshDetail();
  }
  function branch(k){
    if(!opened||!selected||!graph.adjacent(selected,k).size)return;
    const all=filter.near===selected&&filter.branch===k;
    resetFilter();
    filter.anchor=selected;
    if(!all){filter.near=selected;filter.branch=k;}
    update(true);
  }
  detail.onclick=()=>{
    detailMode();
    surface.focus({preventScroll:true});
  };
  panel.addEventListener('keydown',e=>{
    if(!opened||e.isComposing||e.keyCode===229||e.metaKey||e.altKey||e.ctrlKey||e.defaultPrevented||
      (e.target!==list&&e.target!==surface&&e.target!==detail))return;
    if(e.key==='Escape'&&(holding||locked)){locked=holding=false;refreshDetail();}
    else if(e.key.toLowerCase()==='f'&&!detail.hidden){if(!e.repeat)detailMode();}
    else if(e.key===' '&&!detail.hidden&&!locked&&e.target!==detail){if(!e.repeat){holding=true;refreshDetail();}}
    else if(e.target===list&&(e.key==='ArrowLeft'||e.key==='ArrowRight')&&selected){
      if(!e.repeat)branch(e.key==='ArrowLeft'?0:1);
    }else return;
    e.preventDefault();e.stopPropagation();
  },true);
  function gesture(id){
    local=true;
    try{control.select(id);}finally{local=false;}
  }
  function modelPick(id){
    selected=id;
    if(!opened||local)return;
    if(id&&(locked||holding)&&!result.some(row=>row.id===id)){
      // Context segments in a close-up remain selectable even if the query
      // matched only the first airway. Move the visible neighbourhood with it.
      resetFilter();filter.near=graph.adjacent(id).size?id:null;
    }
    if(filter.near&&!id){filter.near=null;filter.branch=null;}
    filter.anchor=id;
    update(true);
  }
  function notify(){
    const row=graph.items.get(selected),anchor=filter.near||selected;
    const port=filter.near?filter.branch:null,links=graph.adjacent(anchor,port);
    const active=!!row&&result.includes(row);
    const linked=!!filter.near;
    near.hidden=!anchor||(!links.size&&!linked);
    if(!near.hidden){
      const end=port==null?'':' · '+graph.items.get(anchor).ends[port];
      near.querySelector('b').textContent=code(anchor)+end+' · 直连 '+links.size+' 段';
      near.querySelector('b').title=near.querySelector('b').textContent;
      around.setAttribute('aria-pressed',String(linked));
      around.textContent=linked?'显示全部':'只看相连';
    }
    const dir=filter.kind||filter.query||filter.level;
    const note=graph.complete?(active?'↑ ↓ 切换 · Enter 定位':dir?'从结果中选择巷段':'在图上或列表中点选'):'抽样轴线，非全网';
    hint.textContent=note;
    go.textContent=active?'进入编辑 '+code(selected):'打开方案';
    refreshDetail();
    go.title=active?'进入 '+action.dataset.id+' · '+code(selected):'打开 '+action.dataset.id;
    const current=list.querySelector('[data-index-id="'+selected+'"]');
    if(current)query.setAttribute('aria-activedescendant',current.id);
    else query.removeAttribute('aria-activedescendant');
    list.querySelector('[aria-selected=true]')?.setAttribute('aria-selected','false');
    current?.setAttribute('aria-selected','true');
    list.querySelector('.hs-wind')?.remove();
    const wind=savedLabel(row);
    if(current&&wind){
      const direction=document.createElement('small');direction.className='hs-wind';
      direction.textContent=wind;direction.title=wind+' · VSM 文件读数，未核对本次解算';
      current.querySelector('.hs-body').append(direction);
    }
  }
  function choose(id,scroll=false){
    if(!opened||!result.some(r=>r.id===id))return;
    gesture(id);
    if(!list.querySelector('[data-index-id="'+id+'"]')){expanded=true;drawRows();}
    notify();
    if(scroll){
      const item=list.querySelector('[aria-selected=true]'),a=item?.getBoundingClientRect(),b=list.getBoundingClientRect();
      if(a&&a.top<b.top)list.scrollTop+=a.top-b.top;
      if(a&&a.bottom>b.bottom)list.scrollTop+=a.bottom-b.bottom;
    }
  }
  function drawRows(){
    const small=page.clientWidth<=660;
    const compact=small&&!expanded&&!filter.query&&!filter.kind&&!filter.level;
    const links=graph.adjacent(filter.anchor);
    const subset=compact?result.slice(0,Math.max(3,Math.min(6,links.size+1))):result;
    const markup=subset.map(r=>{
      const [nodes,desc]=description(r);
      const sy=r.kind==='竖直'?'M12 3v18':r.kind==='水平'?'M3 12h18':r.dz>0?'M3 18L21 6':'M3 6l18 12';
      const adjacent=links.has(r.id);
      return '<button type="button" class="hs-row" id="hsOpt'+r.id+'" role="option" aria-selected="'+(r.id===selected)+'" tabindex="-1" data-index-id="'+r.id+'" title="'+esc(code(r.id)+'　'+nodes+' · '+desc+'　宽 '+num(r.line[6])+' m · 高 '+num(r.line[7])+' m')+'">'+
        '<span class="hs-id">'+code(r.id)+'</span><span class="hs-body"><b>'+esc(nodes)+'</b><small>'+esc(desc)+'</small></span>'+
        (adjacent?'<span class="hs-linked">相连</span>':'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+sy+'"/></svg>')+'</button>';
    });
    if(!markup.length)markup.push('<div class="hs-empty">未匹配到巷段<button type="button" class="hs-reset">清空筛选</button></div>');
    if(subset.length<result.length)markup.push('<button type="button" class="hs-more">显示其余 '+(result.length-subset.length)+' 段</button>');
    list.innerHTML=markup.join('');
    element.dataset.compact=String(compact&&result.length>subset.length);
  }
  function mask(items){
    control.shade(items.length===graph.all.length?null:new Set(items.map(r=>r.id)));
  }
  function update(reset=false){
    if(!opened)return;
    result=match(graph,filter);
    if(selected&&!result.some(r=>r.id===selected))gesture(null);
    count.textContent=(result.length===graph.all.length?'':result.length+' / ')+graph.all.length+' 段';
    for(const el of kinds.children)el.setAttribute('aria-pressed',String(el.dataset.kind===filter.kind));
    drawRows();notify();mask(result);
    if(reset)list.scrollTop=0;
  }
  function runQuery(){
    filter.query=query.value;filter.anchor=null;filter.near=null;filter.branch=null;expanded=false;
    gesture(null);update(true);
    const s=key(query.value);
    if(s&&result.length&&(result.length===1||(/^V?\d+$/.test(s)&&Number(s.replace(/^V/,''))===result[0].id)))choose(result[0].id);
  }
  function reach(){
    if(!opened||!selected||!result.some(r=>r.id===selected)||action.dataset.airway!==String(selected))return;
    action.click();
  }
  function close(){
    if(!opened)return;
    opened=false;
    refreshDetail();control.shade(null);
    putGuide(selected?'已选 '+code(selected)+' · '+action.dataset.id:'拖动旋转 · 单击选择巷道');
    panel.removeAttribute('data-segments');
    element.hidden=true;
  }
  function show(focus=false){
    if(!control||!graph)return;
    exitAtlas?.();
    if(!opened){
      opened=true;panel.setAttribute('data-segments','');
      element.hidden=false;resetFilter();filter.anchor=selected;update(true);
    }
    if(focus){
      query.focus();
      query.select();
    }
  }
  function prepare(handle){
    control=handle;graph=index(control.data);
    const types=['水平','倾斜','竖直'].filter(k=>graph.all.some(r=>r.kind===k));
    const choices=types.length>=2?['',...types]:[];
    kinds.innerHTML=choices.map(k=>'<button type="button" data-kind="'+k+'">'+(k||'全部')+'</button>').join('');
    level.hidden=graph.levels.length<=1||graph.levels.length>300;
    level.innerHTML='<option value="">标高</option>'+(level.hidden?'':graph.levels.map(z=>'<option value="'+z+'">Z '+z+' m</option>').join(''));
    $('.hs-refine').hidden=!choices.length&&level.hidden;
    quick.disabled=false;
    if(single)show();
  }
  function reset(){
    close();selected=null;control=graph=null;quick.disabled=true;
  }
  function clear(){
    resetFilter();gesture(null);update(true);query.focus();
  }
  query.oninput=e=>{if(!e.isComposing)runQuery();};
  query.oncompositionend=runQuery;
  query.onkeydown=e=>{
    if(e.isComposing||e.keyCode===229||e.metaKey||e.ctrlKey||e.altKey)return;
    const k=e.key;
    if(!['ArrowDown','ArrowUp','Enter','Escape'].includes(k))return;
    e.preventDefault();e.stopPropagation();
    if(k==='Escape'){
      if(query.value||filter.near||filter.kind||filter.level)clear();
      else if(!single){close();quick.focus();}
      else root.querySelector('canvas').focus();
    }else if(k==='Enter'){
      if(e.repeat)return;
      if(selected)reach();else if(result.length===1)choose(result[0].id);else hint.textContent=result.length?'按 ↑ ↓ 选段，再按 Enter':'请调整筛选';
    }else if(result.length){
      const i=result.findIndex(r=>r.id===selected),n=result.length;
      choose(result[k==='ArrowDown'?(i+1)%n:i<0?n-1:(i+n-1)%n].id,true);
    }
  };
  list.onkeydown=e=>{if(e.target===list)query.onkeydown(e);};
  list.onclick=e=>{
    const row=e.target.closest('[data-index-id]');
    if(row){choose(Number(row.dataset.indexId));list.focus({preventScroll:true});}
    else if(e.target.closest('.hs-reset'))clear();
    else if(e.target.closest('.hs-more')){expanded=true;drawRows();notify();}
  };
  list.ondblclick=e=>{
    const row=e.target.closest('[data-index-id]');
    if(row&&row.dataset.indexId===String(selected))detailMode();
  };
  for(const b of [level,kinds]){
    b.onpointerleave=()=>{if(opened)mask(result);};
    b.onpointercancel=b.onpointerleave;
  }
  kinds.onpointerover=e=>{
    const item=e.target.closest('[data-kind]');
    if(opened&&item&&e.pointerType==='mouse')mask(match(graph,{...filter,near:null,kind:item.dataset.kind}));
  };
  kinds.onclick=e=>{
    const item=e.target.closest('[data-kind]');
    if(!item)return;
    filter.kind=item.dataset.kind;filter.near=null;filter.branch=null;filter.anchor=null;expanded=false;
    update(true);
  };
  level.onchange=()=>{filter.level=level.value;filter.near=null;filter.branch=null;filter.anchor=null;expanded=false;update(true);};
  around.onclick=()=>{
    const origin=filter.near?null:selected;
    resetFilter();filter.near=origin;filter.anchor=origin||selected;update(true);
  };
  go.onclick=()=>{if(selected)reach();else action.click();};
  const back=$('.hs-exit');
  if(back)back.onclick=()=>{close();quick.focus({preventScroll:true});};
  quick.onclick=()=>show(true);
  quick.openSearch=()=>show(true);
  let compact;
  function resized(){
    if(!opened)return;
    const small=page.clientWidth<=660;
    if(compact!==small){compact=small;drawRows();notify();}
  }
  return {reset,prepare,modelPick,resized,branch,release};
}
// Score label placement against actual visible strokes, including short branches.
function covers(t,{a,b,thick=2}){
  let lo=0,hi=1;
  const gap=thick*.5+3;
  for(const [i,p,size] of [[0,t.x,t.w],[1,t.y,t.h]]){
    const d=b[i]-a[i],m=p-gap-a[i],n=p+size+gap-a[i];
    if(!d){if(m>0||n<0)return false;continue;}
    lo=Math.max(lo,Math.min(m/d,n/d));hi=Math.min(hi,Math.max(m/d,n/d));
    if(lo>hi)return false;
  }
  return true;
}
function endpoints(g,path,w,h,item,visible=[path]){
  const {ends,line,slots}=item;
  const boxes=[],obstacles=[path.a,path.b];
  const middle=[(path.a[0]+path.b[0])/2,(path.a[1]+path.b[1])/2];
  const tagHeight=24,safe=w-(w<360?44:58);
  const feasible=(x,y,b)=>x>=4&&x+b<=safe&&y>=3&&y+tagHeight<=h-3;
  const outside=(x,y,b,[u,v],gap)=>u<x-gap||v<y-gap||u>x+b+gap||v>y+tagHeight+gap;
  g.save();
  g.font='600 11.5px "Segoe UI","Microsoft YaHei UI",sans-serif';g.textBaseline='middle';g.textAlign='center';
  for(const [k,[x,y]] of obstacles.entries()){
    if(x<0||x>w||y<0||y>h)continue;
    const linked=slots[k]>0,ref=ends[k],label=(k?'终点':'起点')+(ref===null?'':' '+ref);
    const tint=k?'#ffce83':'#9ff5df';
    const sign=x<middle[0]?1:-1;
    let rect,cost=Infinity;
    for(const s of [label+' · Z '+num(line[k*3+2])+' m',label,(k?'终点':'起点')]){
      const width=Math.ceil(g.measureText(s).width)+18;
      for(const dy of (y<=middle[1]?[-36,12,-12]:[12,-36,-12])){
        for(const dx of [-width/2,sign===1?12:-width-12,sign===1?-width-12:12,40,-width-40]){
          const a=Math.min(safe-width,Math.max(4,x+dx)),b=y+dy;
          if(!feasible(a,b,width)||obstacles.some(p=>!outside(a,b,width,p,7))||
             !outside(a,b,width,middle,4)||
             (path.label&&a<path.label.x+path.label.w+2&&a+width>path.label.x-2&&
              b<path.label.y+path.label.h+2&&b+tagHeight>path.label.y-2)||
             boxes.some(t=>a<t.x+t.w+3&&a+width>t.x-3&&Math.abs(b-t.y)<tagHeight+3))continue;
          const candidate={x:a,y:b,w:width,h:tagHeight,text:s,k,linked};
          const score=visible.reduce((n,l)=>n+Number(covers(candidate,l)),0);
          if(score<cost){rect=candidate;cost=score;}
          if(!cost)break;
        }
        if(!cost)break;
      }
      if(rect)break;
    }
    g.beginPath();g.arc(x,y,5.5,0,2*Math.PI);g.fillStyle=tint;g.fill();g.strokeStyle='#122b36';g.lineWidth=2;g.stroke();
    if(!rect)continue;
    const {x:a,y:b,w:width,text}=rect;
    g.beginPath();g.moveTo(x,y);g.lineTo(Math.max(a+5,Math.min(a+width-5,x)),Math.max(b,Math.min(y,b+tagHeight)));
    g.strokeStyle=tint;g.lineWidth=1;g.stroke();
    g.beginPath();g.roundRect(a,b,width,tagHeight,5);g.fillStyle='#0b2331f7';g.fill();
    g.strokeStyle=linked?tint:'#9abbc5';g.stroke();g.fillStyle=tint;g.fillText(text,a+width*.5,b+tagHeight*.5);
    boxes.push(rect);
  }
  g.restore();
  return boxes;
}
function endpointHit(boxes,x,y){
  return boxes.find(b=>b.linked&&x>=b.x&&x<=b.x+b.w&&y>=b.y&&y<=b.y+b.h)?.k;
}
// Compare with this loaded revision, including the six-place display fallback.
// Typing back an unchanged display value must not round the underlying model.
function editDiff(before,shown,text,n){
  if(text===shown||before===n)return null;
  if(!(n>0&&Number.isFinite(n)))return {invalid:true};
  const d=n-before;
  return {value:n,caption:(d>0?'+':'')+String(Number(d.toPrecision(6)))};
}
window.MineSegments={create,editDiff,index,savedLabel,editorGraph,connected,match,description,endpoints,endpointHit};
})();
