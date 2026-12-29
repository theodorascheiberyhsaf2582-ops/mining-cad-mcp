/* One temporary half-space in the same recentered ENZ frame as ReportView.
   Geometry here is for display and picking only. No cap, volume or file edits. */
(()=>{
'use strict';
const axisNames=['东坐标 E','北坐标 N','标高 Z'];
const directions=[['西侧','东侧'],['南侧','北侧'],['下方','上方']];
function plane(axis,world,keepHigh,origin){
  if(!Number.isInteger(axis)||axis<0||axis>2||typeof keepHigh!=='boolean'||
     !Array.isArray(origin)||origin.length!==3||![world,...origin].every(Number.isFinite))
    throw Error('剖切轴或坐标无效。');
  const offset=world-origin[axis],sign=keepHigh?1:-1;
  if(!Number.isFinite(offset))throw Error('剖切坐标超出有效范围。');
  return {axis,world,keepHigh,offset,sign};
}
const distance=(p,c)=>c.sign*(p[c.axis]-c.offset);
const same=(a,b)=>a[0]===b[0]&&a[1]===b[1]&&a[2]===b[2];
function intersection(a,b,da,db,c){
  if(!da)return a;
  if(!db)return b;
  // Always interpolate from the retained endpoint. Adjacent triangles
  // traversing a shared edge in opposite directions get identical points.
  if(da<0)return intersection(b,a,db,da,c);
  const t=da/(da-db);
  return a.map((v,i)=>i===c.axis?c.offset:v+(b[i]-v)*t);
}
function clipItem(item,c){
  const p=[],faces=item.faces?[]:null,edges=[],cuts=[];
  const src=item.p;
  if(faces){
    const include=new Map(),index=v=>{
      if(!include.has(v)){include.set(v,p.length);p.push(v);}
      return include.get(v);
    };
    for(const tri of item.faces){
      const input=tri.map(i=>src[i]);
      const d=input.map(a=>distance(a,c));
      if(d.every(v=>v>=0)){
        faces.push(input.map(index));
        if(d.filter(v=>v===0).length===2){
          const line=input.filter((v,i)=>!d[i]);
          if(!same(...line))cuts.push(line);
        }
        continue;
      }
      if(!d.some(v=>v>0))continue;
      const poly=[];
      for(let i=0,j=2;i<3;j=i++){
        const a=d[j],b=d[i];
        if(a<0&&b>0||a>0&&b<0)poly.push(intersection(input[j],input[i],a,b,c));
        if(b>=0)poly.push(input[i]);
      }
      if(poly.length<3)continue;
      const rim=poly.filter(v=>v[c.axis]===c.offset);
      if(rim.length===2&&!same(...rim))cuts.push(rim);
      const ids=poly.map(index);
      for(let i=1;i+1<ids.length;i++)faces.push([ids[0],ids[i],ids[i+1]]);
    }
  }else if(src.length===1){
    if(distance(src[0],c)>=0)p.push(src[0]);
  }else{
    const n=src.length;
    for(let i=0;i<n-(item.closed?0:1);i++){
      const a=src[i],b=src[(i+1)%n],da=distance(a,c),db=distance(b,c);
      if(da<0&&db<0)continue;
      const x=da>=0?a:intersection(a,b,da,db,c);
      const y=db>=0?b:intersection(a,b,da,db,c);
      if(same(x,y))continue;
      p.push(x,y);edges.push([x,y]);
    }
  }
  return {p,faces,edges,cuts};
}
function visiblePart(item,c,cache){
  if(!c)return item;
  const {axis,offset,keepHigh}=c,{lo,hi}=item.bounds;
  if(keepHigh?hi[axis]<offset:lo[axis]>offset)return null;
  if(keepHigh?lo[axis]>offset:hi[axis]<offset)return item;
  if(cache.has(item))return cache.get(item);
  const piece=clipItem(item,c);
  const value=piece.p.length?piece:null;
  cache.set(item,value);
  return value;
}

// Use only authored planes: a full centreline or a closed stope boundary
// must lie in the slice. Never round an inclined tunnel into a level.
function references(rows,axis,shown){
  const candidates=[];
  for(const row of rows){
    const center=row.displayGroup==='巷道中心线',outline=row.displayGroup==='采场轮廓';
    if(!(center||outline)||shown&&!shown(row.layer))continue;
    for(const [closed,pts] of row.paths||[]){
      if(pts.length<2||outline&&(pts.length<3||!closed&&!same(pts[0],pts.at(-1))))continue;
      const value=pts[0][axis];
      if(!Number.isFinite(value)||!pts.every(p=>p.length===3&&p.every(Number.isFinite)&&Math.abs(p[axis]-value)<=1e-7)||
         !pts.some(p=>!same(p,pts[0])))continue;
      const name=String(row.displayName||row.originalLayer||row.layer);
      const main=center?name.match(/^(?:V\d+\s*·\s*)?([^/·]+?)(?:\s*[/·]|$)/)?.[1]?.trim():null;
      candidates.push({value,name,main:main||name,priority:center?0:1});
    }
  }
  candidates.sort((a,b)=>a.value-b.value||a.priority-b.priority);
  const levels=[];
  for(const r of candidates){
    let p=levels.at(-1);
    if(!p||Math.abs(r.value-p.value)>1e-7){
      p={value:r.value,main:r.main,priority:r.priority,labels:[]};levels.push(p);
    }
    if(r.priority<p.priority){p.priority=r.priority;p.main=r.main;p.value=r.value;}
    if(!p.labels.includes(r.name))p.labels.push(r.name);
  }
  return levels;
}
function nearestMark(levels,value){
  let lo=0,hi=levels.length;
  while(lo<hi){
    const mid=(lo+hi)>>1;
    if(levels[mid].value<value)lo=mid+1;else hi=mid;
  }
  if(!lo)return levels[0];
  if(lo===levels.length||value-levels[lo-1].value<=levels[lo].value-value)return levels[lo-1];
  return levels[lo];
}
function screenAxis(view,axis){
  const dx=view.right[axis],dy=view.down[axis],len=Math.hypot(dx,dy);
  return len<.25882?null:{x:dx/len,y:dy/len,scale:view.s*len};
}
function magnet(levels,raw,scale,active=null){
  const prev=active&&Math.abs(active.value-raw)*scale<=10?active:null;
  const next=prev||nearestMark(levels,raw);
  return prev||next&&Math.abs(next.value-raw)*scale<=7?next:null;
}
function cutRect(scene,c){
  const a=(c.axis+1)%3,b=(c.axis+2)%3,{lo,hi}=scene.bounds;
  return [[0,0],[1,0],[1,1],[0,1]].map(([i,j])=>{
    const p=[0,0,0];
    p[c.axis]=c.offset;p[a]=i?hi[a]:lo[a];p[b]=j?hi[b]:lo[b];
    return scene.at(p);
  });
}
function cutRails(view,{panel,icon,apply,extents,label,limit,onChange}){
  const $=id=>panel.querySelector('#'+id);
  const canvas=$('bundleCanvas'),box=$('cutTools'),guide=$('cutGuide'),head=$('cutSummary');
  const rail=document.createElement('div');rail.id='cutScene';rail.hidden=true;
  const gripTitle='拖动切面 · Ctrl 精调 · Esc 撤回本次';
  rail.innerHTML=[0,1,2,3].map(i=>'<button type="button" class="mc-grip" data-grip="'+i+'" tabindex="-1" aria-label="剖切面拖动手柄 '+(i+1)+'" title="'+gripTitle+'">'+
    '<svg viewBox="0 0 22 22" aria-hidden="true"><path d="M5 11h12M8 8l-3 3 3 3M14 8l3 3-3 3" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/></svg></button>').join('')+
    '<div id="cutRail" role="slider" tabindex="0" aria-orientation="vertical" title="'+gripTitle+' · 上下键微调 · Page Up / Down 切换参考位置"><i></i><em hidden></em></div>'+
    '<div id="cutStops"></div><button type="button" id="cutFloat" hidden></button>';
  canvas.append(rail);
  const track=$('cutRail'),grips=[...rail.querySelectorAll('.mc-grip')],ticks=$('cutStops'),tip=$('cutFloat');
  const pin=$('cutPin'),fold=$('cutFold');
  let drag=null,marks=[],index='',priorTicks='',range=null;
  let recent=null,render=0;
  // Peeking is a render override. The current plane, chosen object,
  // numeric inputs, camera and saved appearances always stay in place.
  let held=null;
  const hold=$('cutHold');
  function release(){
    if(!held)return false;
    const {node,id}=held;held=null;
    if(id!==null)try{if(node.hasPointerCapture(id))node.releasePointerCapture(id);}catch{}
    panel.classList.remove('mc-peeking');
    view.peek(false);return true;
  }
  function peek(e,id){
    const node=e.currentTarget;
    if(drag||held||!view.cutPin||!view.cutPlane||node.disabled||box.hidden||
       Math.abs(view.cutPin.c.world-view.cutPlane.world)<1e-7)return;
    e.preventDefault();e.stopPropagation();
    node.focus({preventScroll:true});
    if(id!==null)try{node.setPointerCapture(id);}catch{}
    held={node,id};panel.classList.add('mc-peeking');view.peek(true);
  }
  for(const b of [tip,hold]){
    b.onpointerdown=e=>{if(e.button===0)peek(e,e.pointerId);};
    b.onpointerup=b.onpointercancel=b.onlostpointercapture=e=>{if(held?.id===e.pointerId)release();};
    b.onkeydown=e=>{if(!e.repeat&&(e.key===' '||e.key==='Enter'))peek(e,null);};
    b.onkeyup=e=>{if(e.key===' '||e.key==='Enter'){e.preventDefault();release();}};
    b.onblur=()=>{if(held?.node===b)release();};
    b.oncontextmenu=e=>{e.preventDefault();release();};
  }
  const compact=v=>{
    box.classList.toggle('mc-short',v);
    if(!v&&!box.hidden)onChange();
    view.draw();
    fold.setAttribute('aria-expanded',String(!v));
    fold.textContent=v?'展开':'收起';
  };
  fold.onclick=()=>compact(!box.classList.contains('mc-short'));
  function levels(){
    const c=view.cutPlane;
    if(!c)return [];
    const key=c.axis+':'+Object.values(view.layers).map(v=>v?'1':'0').join('');
    if(index!==key){
      marks=references(view.model.layers,c.axis,k=>view.layers[k]);
      index=key;priorTicks='';
    }
    return marks;
  }
  const title=(m,all=false)=>label(m.value)+' m · '+(all?m.labels.join('、'):m.main+(m.labels.length>1?' 等'+m.labels.length+'项':''));
  function keep(toggle,plane=view.cutPlane){
    release();
    const c=plane;
    view.cutPin=toggle&&c?{c,cache:new Map()}:null;
    pin.setAttribute('aria-pressed',String(!!view.cutPin));
    pin.title=view.cutPin?'清除 '+axisNames[c.axis]+' '+label(c.world)+' m 的对照线':'保留当前切面线，移动后对照';
    pin.setAttribute('aria-label',pin.title);
    view.draw();
  }
  pin.onclick=()=>keep(!view.cutPin);
  function frame(){
    const c=view.cutPlane;
    if(!c)return;
    const {axis,world}=c,[lo,hi]=extents[axis],w=view.w,h=view.h;
    const points=cutRect(view,c),proj=screenAxis(view,axis),items=levels();
    const small=w<=580,narrow=w<=380;
    const top=small?53:68,bottom=(narrow&&view.chosen?109:small?70:80);
    const height=Math.max(38,h-top-bottom);
    const factor=height/(hi-lo);
    const free=h-top-46>=38;
    rail.hidden=false;
    range={top,height,factor,lo,hi};
    const tickY=n=>top+(hi-n)*factor;
    track.hidden=ticks.hidden=!free;
    track.style.top=top+'px';track.style.height=height+'px';
    track.firstElementChild.style.top=(tickY(world)-top)+'px';
    track.setAttribute('aria-label',axisNames[axis]+' · 移动切面');
    track.setAttribute('aria-valuemin',label(lo));track.setAttribute('aria-valuemax',label(hi));
    track.setAttribute('aria-valuenow',label(world));
    const near=nearestMark(items,world),at=near&&Math.abs(near.value-world)<1e-7;
    const here=at?title(near):label(world)+' m';
    track.setAttribute('aria-valuetext',here);
    if(box.classList.contains('mc-short')&&fold.offsetWidth)head.textContent='ENZ'[axis]+' '+label(world)+' m';
    const taken=[];
    const stopXs=items.map(m=>tickY(m.value));
    for(const [i,node] of grips.entries()){
      const [x,y]=points[i];
      const conflict=x>w-(narrow?101:156)&&stopXs.some(py=>Math.abs(y-py)<28);
      const ok=guide.checked&&proj&&x>16&&x<w-44&&y>top-8&&y<h-bottom+21&&!conflict&&!taken.some(p=>Math.hypot(x-p[0],y-p[1])<31);
      node.hidden=!ok&&drag?.node!==node;
      if(node.hidden)continue;
      taken.push([x,y]);
      node.style.left=x+'px';node.style.top=y+'px';
      if(proj)node.firstElementChild.style.transform='rotate('+Math.atan2(proj.y,proj.x)+'rad)';
    }
    const stamp=[index,w,h,height,top,narrow].join('/');
    if(stamp!==priorTicks){
      priorTicks=stamp;ticks.replaceChildren();
      const distance=narrow?29:26;let last=-Infinity;
      for(const m of items.slice().reverse()){
        const y=tickY(m.value);
        if(y-last<distance)continue;
        last=y;
        const b=document.createElement('button');
        b.type='button';b.title=title(m,true);b.setAttribute('aria-label','对齐 '+b.title);
        b.textContent=(narrow||m.main.length>8?'':m.main+' · ')+label(m.value);
        b.style.top=y+'px';b.dataset.level=String(m.value);
        b.onclick=()=>{if(!drag&&view.cutPlane&&view.cutPlane.axis===axis)apply(m.value);};
        ticks.appendChild(b);
      }
    }
    const compare=view.cutPin?.c,delta=compare?world-compare.world:0;
    for(const b of ticks.children){
      b.classList.toggle('landed',!!at&&+b.dataset.level===near.value);
      b.classList.toggle('noted',!!compare&&Math.abs(+b.dataset.level-compare.world)<1e-7);
    }
    const back=!!compare&&Math.abs(delta)>1e-7;
    rail.classList.toggle('mc-dragging',!!drag);
    rail.classList.toggle('mc-on-level',!!at);
    box.classList.toggle('mc-pinned',!!compare);
    const distance=compare?'距留线 '+(delta>0?'+':'')+label(delta)+' m':'';
    const hint=back?'按住回看 '+label(compare.world)+' m':'';
    const fixed=back?'按住回看 '+label(compare.world)+' m，松开返回 '+label(world)+' m。可使用空格键':'移动切面后可按住此处回看';
    const live=(drag?(drag.fine?'精调 · ':drag.snap?'吸附 · ':''):'')+here;
    const preview=held?'回看 '+label(compare.world)+' m　松开回 '+label(world)+' m':'';
    tip.hidden=!drag&&!compare;hold.hidden=!compare;
    for(const b of [tip,hold]){
      b.title=fixed;
      b.setAttribute('aria-pressed',String(held?.node===b));
      b.disabled=!back||!!drag;
    }
    tip.textContent=preview||[live,distance,!drag&&hint].filter(Boolean).join('　');
    hold.textContent=preview||(drag?live+'　'+distance:(distance+'　'+hint).trim());
    track.lastElementChild.hidden=!compare;
    if(compare)track.lastElementChild.style.top=(tickY(compare.world)-top)+'px';
  }
  function rerender(){
    if(render)return;
    render=requestAnimationFrame(()=>{
      render=0;
      if(drag&&recent!==null)apply(recent);
      recent=null;
    });
  }
  function end(cancel=false){
    if(!drag)return;
    const d=drag;drag=null;
    if(render)cancelAnimationFrame(render);
    render=0;
    try{if(d.node.hasPointerCapture(d.id))d.node.releasePointerCapture(d.id);}catch{}
    if(!box.hidden&&view.cutPlane?.axis===d.axis){
      if(cancel){
        apply(d.start);
        if(d.chosen&&!view.chosen&&view.canPick(d.chosen.key)&&view.retains(d.chosen))view.select(d.chosen);
      }else if(recent!==null)apply(recent);
    }
    recent=null;view.draw();
  }
  function dragTo(e){
    if(!drag||drag.id!==e.pointerId)return;
    const d=drag;
    if(view.cutPlane?.axis!==d.axis||view.w!==d.width||view.h!==d.height){end(true);return;}
    const along=(e.clientX-d.x)*d.v.x+(e.clientY-d.y)*d.v.y;
    if(!along)return;
    if(!d.started&&Math.abs(along)<1.5)return;
    d.started=true;d.x=e.clientX;d.y=e.clientY;
    if(d.fine!==e.ctrlKey){d.raw=recent??view.cutPlane.world;d.snap=null;}
    d.fine=e.ctrlKey;
    d.raw=limit(d.axis,d.raw+along*(d.fine?.1:1)/d.v.scale);
    d.snap=d.fine?null:magnet(levels(),d.raw,d.v.scale,d.snap);
    recent=d.snap?.value??d.raw;rerender();
  }
  function begin(e){
    if(held||drag||e.button!==0||!view.cutPlane||view.drag?.size)return;
    const node=e.currentTarget,c=view.cutPlane,v=node===track?{x:0,y:-1,scale:range.factor}:screenAxis(view,c.axis);
    if(!v||node.hidden||!Number.isFinite(v.scale)||v.scale<=0)return;
    e.preventDefault();e.stopPropagation();node.focus({preventScroll:true});
    try{node.setPointerCapture(e.pointerId);}catch{}
    drag={id:e.pointerId,node,axis:c.axis,width:view.w,height:view.h,x:e.clientX,y:e.clientY,v,
      start:c.world,raw:c.world,fine:e.ctrlKey,snap:null,chosen:view.chosen};
    if(node===track&&!e.ctrlKey){
      const gap=node.getBoundingClientRect().top+(range.hi-c.world)*range.factor-e.clientY;
      if(Math.abs(gap)>10){
        drag.raw=limit(c.axis,c.world+gap/range.factor);
        drag.snap=magnet(levels(),drag.raw,range.factor);
        recent=drag.snap?.value??drag.raw;rerender();
      }
    }
    view.draw();
  }
  for(const b of [...grips,track]){
    b.onpointerdown=begin;
    b.onpointermove=dragTo;
    b.onpointerup=e=>{if(e.pointerId===drag?.id){dragTo(e);end();}};
    b.onpointercancel=b.onlostpointercapture=e=>{if(e.pointerId===drag?.id)end(true);};
    b.oncontextmenu=e=>{e.preventDefault();end(true);};
    b.onkeydown=e=>{
      if(!view.cutPlane||drag||e.altKey||e.metaKey)return;
      const {world,axis}=view.cutPlane,[lo,hi]=extents[axis],step=e.ctrlKey?.01:e.shiftKey?1:.1;
      const target={ArrowUp:world+step,ArrowRight:world+step,ArrowDown:world-step,ArrowLeft:world-step,Home:lo,End:hi};
      let n=target[e.key];
      if(e.key==='PageUp')n=levels().find(p=>p.value>world+1e-7)?.value??hi;
      if(e.key==='PageDown')n=levels().slice().reverse().find(p=>p.value<world-1e-7)?.value??lo;
      if(!Number.isFinite(n))return;
      e.preventDefault();e.stopPropagation();apply(n);
    };
  }
  const block=e=>{
    if(held){release();e.preventDefault();e.stopPropagation();return;}
    if(!drag)return;
    if(e.button===2)end(true);
    e.preventDefault();e.stopPropagation();
  };
  const blur=()=>{release();end(true);};
  window.addEventListener('blur',blur);panel.addEventListener('pointerdown',block,true);
  return {
    frame,compact,pin:c=>keep(true,c),busy:()=>!!(held||drag),
    change(axis){
      release();
      if(view.cutPin&&axis!==view.cutPin.c.axis)keep(false);
    },
    cancel(){
      if(release())return true;
      if(!drag)return false;
      end(true);return true;
    },
    close(){release();end();compact(false);rail.hidden=true;hold.hidden=true;box.classList.remove('mc-pinned');keep(false);},
    dispose(){
      release();drag=null;
      if(render)cancelAnimationFrame(render);
      window.removeEventListener('blur',blur);panel.removeEventListener('pointerdown',block,true);
      view.cutPin=null;
    }
  };
}
function ghost(view,g){
  const pin=view.cutPin;
  if(!pin||!view.cutPlane||Math.abs(pin.c.world-view.cutPlane.world)<1e-7)return;
  g.save();
  g.beginPath();
  for(const [key,group] of view.groups)if(view.layers[key])for(const item of group.items){
    if(!item.faces)continue;
    for(const [a,b] of visiblePart(item,pin.c,pin.cache)?.cuts||[]){
      const x=view.at(a),y=view.at(b);
      g.moveTo(x[0],x[1]);g.lineTo(y[0],y[1]);
    }
  }
  g.setLineDash([4,4]);g.globalAlpha=.85;g.lineWidth=2.9;g.strokeStyle='#142037';g.stroke();
  g.lineWidth=1.25;g.strokeStyle='#cdc5ff';g.stroke();
  const corners=cutRect(view,pin.c);
  g.beginPath();g.moveTo(...corners[0].slice(0,2));
  for(const q of corners.slice(1))g.lineTo(q[0],q[1]);
  g.closePath();g.globalAlpha=.64;g.setLineDash([2,6]);g.stroke();
  g.restore();
}
function controls(scene,{panel,icon,onChange}){
  const $=id=>panel.querySelector('#'+id);
  const {origin,bounds}=scene;
  const extents=axisNames.map((_,i)=>[bounds.lo[i]+origin[i],bounds.hi[i]+origin[i]]);
  const usable=i=>extents[i][1]-extents[i][0]>1e-8;
  const axes=[2,0,1];
  let axis=axes.find(usable);
  if(axis===undefined)return;
  const center=i=>extents[i][0]+(extents[i][1]-extents[i][0])*.5;
  const label=v=>String(+v.toFixed(6));
  const limit=(i,v)=>Math.max(extents[i][0],Math.min(extents[i][1],v));
  const direction=[false,true,false],places=axisNames.map((_,i)=>center(i));
  const btn=(id,name,title,body=name)=>'<button type="button" id="'+id+'" aria-label="'+name+'" title="'+title+'">'+body+'</button>';
  $('bundleFold').insertAdjacentHTML('beforebegin','<button type="button" id="bundleCut" aria-controls="cutTools" aria-expanded="false" title="临时剖切模型，按 Esc 结束">'+icon('layers')+'剖切</button>');
  $('bundleList').insertAdjacentHTML('beforebegin',
    '<section id="cutTools" aria-label="全矿剖切" hidden>'+
    '<div class="mc-head"><strong id="cutSummary">剖切预览</strong><label title="显示切面边框和相交轮廓"><input id="cutGuide" type="checkbox" checked>切面线</label>'+
    btn('cutPin','保留切面线','保留当前切面线，移动后对照',icon('pin'))+btn('cutFold','收起或展开剖切面板','给模型留出更多空间','收起')+
    btn('cutExit','结束剖切','结束剖切并显示完整模型 · Esc',icon('x'))+'</div>'+
    '<button type="button" id="cutHold" hidden></button>'+
    '<div id="cutAxes" role="group" aria-label="切面坐标">'+axes.map(i=>'<button type="button" data-cut-axis="'+i+'"'+(usable(i)?'':' disabled')+'>'+axisNames[i]+'</button>').join('')+'</div>'+
    '<div class="mc-field"><label><input id="cutOffset" inputmode="decimal" autocomplete="off" maxlength="30" spellcheck="false" aria-describedby="cutLimits cutError"><span>m</span></label>'+
    btn('cutFlip','翻转保留方向','翻转剖切方向',icon('sync')+'<span></span>')+'</div>'+
    '<div id="cutError" role="status" hidden></div>'+
    '<div class="mc-scale"><input type="range" id="cutSlider" min="0" max="10000" step="1">'+
    '<div id="cutLimits"><span></span><span></span></div></div>'+
    '<div class="mc-actions">'+btn('cutCenter','居中','将切面移到模型范围中点')+
    btn('cutThrough','过所选','通过选中对象原始包围盒的中心')+btn('cutFace','正看切面','从切除一侧垂直看向切面')+'</div></section>');
  const box=$('cutTools'),open=$('bundleCut'),field=$('cutOffset'),scale=$('cutSlider');
  const flip=$('cutFlip'),error=$('cutError'),guide=$('cutGuide'),face=$('cutFace'),through=$('cutThrough');
  const axisBtns=Array.from(box.querySelectorAll('[data-cut-axis]'));
  const rail=cutRails(scene,{panel,icon,apply,extents,label,limit,onChange});
  let saved=null,aligned=null;
  const marker=()=>[scene.yaw,scene.pitch,scene.roll].join(' ');
  const snapped=()=>!!saved&&marker()===aligned;
  function normal(){
    if(!snapped())saved={yaw:scene.yaw,pitch:scene.pitch,mode:scene.mode,roll:scene.roll,
      fitted:scene.fitted,centre:scene.centre.slice(),s:scene.s,w:scene.w,h:scene.h};
    const high=direction[axis];
    scene.mode='section';scene.roll=0;
    scene.yaw=axis===0?(high?Math.PI:0):axis===1?(high?-Math.PI/2:Math.PI/2):-Math.PI/2;
    scene.pitch=axis===2?(high?-Math.PI/2:Math.PI/2):0;
    scene.turn?.update(true);scene.fit();
    aligned=marker();face.textContent='返回视角';face.title='恢复正看前的角度和缩放';
    face.setAttribute('aria-label',face.textContent);
  }
  function leaveNormal(){
    if(snapped()){
      const {w,h,...prior}=saved;
      Object.assign(scene,prior);scene.turn?.update(true);scene.axes();
      if(scene.fitted||w!==scene.w||h!==scene.h)scene.fit();else scene.draw();
    }
    saved=aligned=null;
    face.textContent='正看切面';face.title='从切除一侧垂直看向切面';face.setAttribute('aria-label',face.textContent);
  }
  function clearError(){
    error.hidden=true;field.removeAttribute('aria-invalid');
  }
  function selected(){
    const item=scene.chosen;
    through.disabled=!item;
    through.title=item?'通过选中对象原始包围盒的中心':'请先在模型上选中一个对象';
  }
  function apply(value,realign=false){
    if(box.hidden)return;
    const [lo,hi]=extents[axis],high=direction[axis];
    const n=limit(axis,value);
    places[axis]=n;
    for(const b of axisBtns)b.setAttribute('aria-pressed',String(+b.dataset.cutAxis===axis));
    clearError();field.value=label(n);
    const keep='保留'+directions[axis][+high];
    flip.querySelector('span').textContent=keep;
    flip.setAttribute('aria-label',keep+'，点击切换为保留'+directions[axis][+!high]);
    field.setAttribute('aria-label',axisNames[axis]+'，米，回车确认');
    field.title='输入'+axisNames[axis]+'，按 Enter 确认';
    scale.value=String(Math.round((n-lo)*10000/(hi-lo)));
    scale.setAttribute('aria-label','拖动切面 · '+axisNames[axis]);
    scale.setAttribute('aria-valuetext',field.value+' 米，'+keep);
    $('cutLimits').firstElementChild.textContent=label(lo);
    $('cutLimits').lastElementChild.textContent=label(hi);
    rail.change(axis);scene.cutGuide=guide.checked;
    scene.slice(plane(axis,n,high,origin));selected();
    if(realign&&snapped())normal();
  }
  function finish(focus=true){
    if(box.hidden)return;
    leaveNormal();box.hidden=true;rail.close();open.setAttribute('aria-expanded','false');
    scene.slice(null);clearError();
    if(focus)open.focus({preventScroll:true});
  }
  function commit(){
    if(box.hidden)return;
    const raw=field.value.trim().normalize('NFKC'),n=Number(raw);
    const [lo,hi]=extents[axis];
    if(!/^[+-]?(?:\d+\.?\d*|\.\d+)$/.test(raw)||!Number.isFinite(n)||n<+label(lo)||n>+label(hi)){
      error.textContent='请输入范围内的坐标，切面未移动。';
      error.hidden=false;field.setAttribute('aria-invalid','true');return;
    }
    apply(n);
  }
  function escape(e){
    if(e.defaultPrevented||e.key!=='Escape'||e.isComposing||e.keyCode===229||e.repeat||box.hidden)return;
    if(e.target.closest?.('[data-cad]')||e.target.id==='bundleSearch'&&e.target.value)return;
    e.preventDefault();e.stopPropagation();
    if(rail.cancel())return;
    if(e.target===field&&(!error.hidden||field.value!==label(places[axis]))){
      clearError();field.value=label(places[axis]);field.select();return;
    }
    finish();
  }
  open.onclick=()=>{
    if(!box.hidden)return finish();
    box.hidden=false;open.setAttribute('aria-expanded','true');
    apply(scene.chosen?.world.mid[axis]??places[axis]);
    axisBtns.find(b=>+b.dataset.cutAxis===axis)?.focus({preventScroll:true});
  };
  field.oninput=clearError;field.onchange=commit;
  field.onkeydown=e=>{
    if(e.key==='Enter'&&!e.isComposing&&e.keyCode!==229){e.preventDefault();commit();field.select();}
  };
  for(const b of axisBtns)b.onclick=()=>{
    axis=+b.dataset.cutAxis;
    apply(scene.chosen?.world.mid[axis]??places[axis],true);
  };
  scale.oninput=()=>{
    const [lo,hi]=extents[axis];
    const fraction=Number(scale.value)/10000;
    apply(fraction===1?hi:lo+(hi-lo)*fraction);
  };
  flip.onclick=()=>{direction[axis]=!direction[axis];apply(places[axis],true);};
  guide.onchange=()=>{scene.cutGuide=guide.checked;scene.draw();};
  face.onclick=()=>snapped()?leaveNormal():normal();
  through.onclick=()=>{if(scene.chosen)apply(scene.chosen.world.mid[axis]);};
  $('cutCenter').onclick=()=>apply(center(axis));
  $('cutExit').onclick=()=>finish();
  $('bundleRestore').addEventListener('click',()=>finish(false));
  panel.addEventListener('keydown',escape);
  scene.onSlice=onChange;
  scene.onCutSelection=selected;
  scene.checkCutFace=()=>{if(saved&&!snapped())leaveNormal();if(scene.cutPlane)rail.frame();};
  // Viewpoints contain only display parameters. Rebuild clip caches from
  // the current geometry. Preserve the way back out of a normal section.
  scene.cutMarks={
    busy:()=>rail.busy()||(!box.hidden&&(!error.hidden||field.value!==label(places[axis]))),
    read(){
      if(!scene.cutPlane||box.hidden)return null;
      return {axis,world:places[axis],high:direction[axis],guide:guide.checked,
        pin:viewPin(),compact:box.classList.contains('mc-short'),
        prior:snapped()?{...saved,centre:saved.centre.slice()}:null};
    },
    apply(c){
      if(c&&(!Number.isInteger(c.axis)||c.axis<0||c.axis>2||!usable(c.axis)||
        !Number.isFinite(c.world)||limit(c.axis,c.world)!==c.world))return false;
      finish(false);
      if(!c)return true;
      axis=c.axis;direction[axis]=c.high;guide.checked=c.guide;
      box.hidden=false;open.setAttribute('aria-expanded','true');
      apply(c.world);
      if(c.pin)rail.pin(plane(axis,c.pin.world,c.pin.keepHigh,origin));
      if(c.compact)rail.compact(true);
      return true;
    },
    bind(c){
      if(!c?.prior)return;
      saved={...c.prior,centre:c.prior.centre.slice()};aligned=marker();
      face.textContent='返回视角';face.title='恢复正看前的角度和缩放';
      face.setAttribute('aria-label',face.textContent);
    }
  };
  function viewPin(){
    const p=scene.cutPin?.c;
    return p?{world:p.world,keepHigh:p.keepHigh}:null;
  }
  scene.disposeCut=()=>{scene.cutMarks=null;rail.dispose();panel.removeEventListener('keydown',escape);};
}
window.MineCut={plane,clipItem,visiblePart,references,nearestMark,screenAxis,magnet,cutRect,ghost,controls};
})();
