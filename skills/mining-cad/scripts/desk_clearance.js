/* Closest points on the current preview's triangulated surfaces in local ENZ
   metres. No visibility, centreline, solid containment or safety assumptions. */
(()=>{
'use strict';
const sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]];
const plus=(p,d,t)=>[p[0]+t*d[0],p[1]+t*d[1],p[2]+t*d[2]];
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const norm2=v=>dot(v,v);
const validId=n=>Number.isSafeInteger(n)&&n>0;
const validNode=k=>typeof k==='string'?k.trim().length>0:Number.isSafeInteger(k);
const buffer=v=>Array.isArray(v)||ArrayBuffer.isView(v)&&Number.isInteger(v.length);

function bounds(vertices){
  const lo=vertices[0].slice(),hi=lo.slice();
  for(const v of vertices)for(let k=0;k<3;k++){
    if(v[k]<lo[k])lo[k]=v[k];
    if(v[k]>hi[k])hi[k]=v[k];
  }
  return {lo,hi};
}
function lower2(a,b){
  let sum=0;
  for(let k=0;k<3;k++){
    const gap=Math.max(0,a.lo[k]-b.hi[k],b.lo[k]-a.hi[k]);
    sum+=gap*gap;
  }
  return sum;
}

function surface({row,points,faces}){
  const {airway_id:id,start_node:start,end_node:end}=row;
  if(!validNode(start)||!validNode(end))throw Error('V'+id+' 的连接节点无效。');
  if(!buffer(points)||!points.length||points.length%3||!buffer(faces)||!faces.length||faces.length%3)
    throw Error('V'+id+' 的外表面顶点或三角面数据不完整。');
  const vertices=[];
  for(let i=0;i<points.length;i+=3){
    const p=[points[i],points[i+1],points[i+2]];
    // Reject magnitudes that could overflow the degree-six products below.
    if(p.some(v=>!Number.isFinite(v)||Math.abs(v)>1e49))
      throw Error('V'+id+' 的外表面坐标无效。');
    vertices.push(p);
  }
  for(const i of faces)if(!Number.isInteger(i)||i<0||i>=vertices.length)
    throw Error('V'+id+' 的三角面索引无效。');
  // Build triangles only for pairs surviving the piece bounds. previewAxes
  // replaces buffers in place, so this cache must not survive a query.
  let cache;
  function triangles(){
    if(!cache){
      cache=[];
      for(let i=0;i<faces.length;i+=3)
        cache.push(triangle([vertices[faces[i]],vertices[faces[i+1]],vertices[faces[i+2]]]));
    }
    return cache;
  }
  return {id,start,end,box:bounds(vertices),triangles,vertices,faces};
}

// Long oblique tubes can have overlapping ENZ boxes for hundreds of pairs.
// Use the first generator of the two rings to suggest a separating direction.
// Only the projected extents of *all* vertices are used to reject a pair,
// so the bound also holds for arbitrary triangles and non-circular sections.
function transverse(x,y){
  const v=x.vertices;
  if(v.length<6||v.length%2)return null;
  const axis=sub(v[v.length/2],v[0]),offset=sub(y.vertices[0],v[0]);
  const n=cross(cross(axis,offset),axis),length=Math.hypot(...n);
  if(!length)return null;
  const dir=n.map(a=>a/length);
  let extent=0;
  function project({vertices}){
    let lo=Infinity,hi=-Infinity;
    const values=vertices.map(p=>{
      const d=sub(p,v[0]),value=dot(d,dir);
      extent=Math.max(extent,norm2(d));
      if(value<lo)lo=value;
      if(value>hi)hi=value;
      return value;
    });
    return {lo,hi,values};
  }
  const a=project(x),b=project(y);
  // Widen the intervals for projection and normalisation roundoff.
  const pad=32*Number.EPSILON*Math.sqrt(extent);
  function spans({faces},values){
    const list=[];
    for(let i=0;i<faces.length;i+=3){
      const p=values[faces[i]],q=values[faces[i+1]],r=values[faces[i+2]];
      list.push({lo:Math.min(p,q,r),hi:Math.max(p,q,r)});
    }
    return list;
  }
  return {gap:Math.max(0,a.lo-b.hi,b.lo-a.hi)-pad,pad,
    intervals:()=>[spans(x,a.values),spans(y,b.values)]};
}

function triangle(v){
  const edges=v.map((p,i)=>{
    const d=sub(v[(i+1)%3],p);
    return {p,d,len2:norm2(d)};
  });
  const n=cross(edges[0].d,sub(v[2],v[0])),area2=norm2(n);
  const size2=Math.max(...edges.map(e=>e.len2));
  // Collapsed faces still contribute all their edges and points.
  const normal=area2>(8*Number.EPSILON*size2)**2?n:null;
  return {v,edges,normal,area2,size2,box:bounds(v)};
}

// w is relative to the first vertex. These oriented half-space tests also
// work for an orthogonal projection since the normal component cancels.
function inside(face,w){
  for(let i=0;i<3;i++){
    const {p,d}=face.edges[i];
    const offset=i?sub(w,sub(p,face.v[0])):w;
    if(dot(cross(d,offset),face.normal)<0)return false;
  }
  return true;
}

function compare(left,right,limit,overlap){
  let best=null;
  const noise2=overlap?(16*Number.EPSILON)**2*Math.max(left.size2,right.size2):0;
  function offer(a,b,sq,reverse=false){
    if(sq>=limit)return;
    if(reverse)[a,b]=[b,a];
    // Roundoff in coincident, oblique edges can leave a few ulps of residual.
    if(sq<=noise2){sq=0;b=a;}
    limit=sq;
    best={a,b,sq};
  }
  function againstFace(tri,face,reverse){
    if(!face.normal)return;
    const offsets=tri.v.map(p=>sub(p,face.v[0]));
    const h=offsets.map(w=>dot(w,face.normal));
    for(let i=0;i<3;i++){
      const {p,d}=tri.edges[i],a=h[i],b=h[(i+1)%3];
      // A transverse edge can pierce the interior without touching the rim.
      if((a<0&&b>0)||(a>0&&b<0)){
        const t=a/(a-b);
        if(inside(face,plus(offsets[i],d,t))){
          const hit=plus(p,d,t);
          offer(hit,hit,0);
          return;
        }
      }
      const sq=a*a/face.area2;
      if(sq<limit&&inside(face,offsets[i]))offer(p,plus(p,face.normal,-a/face.area2),sq,reverse);
    }
  }
  againstFace(left,right,false);
  if(limit)againstFace(right,left,true);
  if(!limit)return best;
  // Boundary minima occur at a vertex against an edge (including parallel
  // edges and point faces) or at an interior common perpendicular.
  function toEdge(p,edge,w,reverse){
    const t=edge.len2?Math.max(0,Math.min(1,dot(w,edge.d)/edge.len2)):0;
    const sq=norm2(plus(w,edge.d,-t));
    if(sq<limit)offer(p,plus(edge.p,edge.d,t),sq,reverse);
  }
  for(const a of left.edges)for(const b of right.edges){
    const w=sub(b.p,a.p);
    // |u x v|² avoids subtracting nearly equal squared dot products.
    // Prefer the common perpendicular if the two endpoint distances
    // happen to round to the same value for nearly parallel edges.
    const n=cross(a.d,b.d),den=norm2(n);
    if(den){
      const s=dot(cross(w,b.d),n)/den,t=dot(cross(w,a.d),n)/den;
      if(s>0&&s<1&&t>0&&t<1){
        const sq=norm2(plus(plus(w,b.d,t),a.d,-s));
        if(sq<limit)offer(plus(a.p,a.d,s),plus(b.p,b.d,t),sq);
      }
    }
    toEdge(b.p,a,w,true);
    toEdge(a.p,b,sub(a.p,b.p),false);
    if(!limit)return best;
  }
  return best;
}

function search(pieces,selectedNumbers,target){
  if(!Array.isArray(pieces)||!Array.isArray(selectedNumbers))throw Error('请提供井巷实体和所选编号列表。');
  const group=new Set(selectedNumbers),seen=new Set(),moving=[],others=[];
  if(group.size!==selectedNumbers.length||[...group].some(id=>!validId(id)))
    throw Error('所选井巷编号须为不重复的正整数。');
  for(const piece of pieces){
    const id=piece?.row?.airway_id;
    if(!validId(id)||seen.has(id))throw Error('井巷编号无效或重复。');
    seen.add(id);
    if(piece.row.role==='external')continue;
    const item=surface(piece);
    if(group.has(id))moving.push(item);
    else if(!target||target===id)others.push(item);
  }
  for(const id of group)if(!seen.has(id))throw Error('找不到所选井巷 V'+id+'。');
  if(target&&!seen.has(target))throw Error('找不到对照井巷 V'+target+'。');
  const pairs=[];
  for(const x of moving)for(const y of others){
    if(x.start===y.start||x.start===y.end||x.end===y.start||x.end===y.end)continue;
    pairs.push({x,y,lower:lower2(x.box,y.box)});
  }
  // Stable ties by lower bound, airway numbers, then original face order.
  pairs.sort((a,b)=>a.lower-b.lower||a.x.id-b.x.id||a.y.id-b.y.id);
  let limit=Infinity,result=null;
  for(const {x,y,lower} of pairs){
    if(lower>=limit)break;
    const axis=transverse(x,y);
    if(axis&&axis.gap>=Math.sqrt(limit))continue;
    const [a,b]=axis?axis.intervals():[null,null];
    let reach=axis?Math.sqrt(limit)+axis.pad:Infinity;
    const left=x.triangles(),right=y.triangles();
    faces:for(let i=0;i<left.length;i++)for(let j=0;j<right.length;j++){
      if(axis&&(a[i].lo-b[j].hi>=reach||b[j].lo-a[i].hi>=reach))continue;
      const p=left[i],q=right[j];
      const bound=lower2(p.box,q.box);
      if(bound>=limit)continue;
      const hit=compare(p,q,limit,bound===0);
      if(!hit)continue;
      limit=hit.sq;
      result={id:x.id,other:y.id,a:hit.a.slice(),b:hit.b.slice(),distance:Math.sqrt(limit)};
      if(limit<=lower)break faces;
      if(axis)reach=result.distance+axis.pad;
    }
  }
  return result;
}
function nearest(pieces,selectedNumbers){
  return search(pieces,selectedNumbers,null);
}
function pair(pieces,id,other){
  if(!validId(other))throw Error('对照井巷编号须为正整数。');
  return search(pieces,[id],other);
}

// Distances compare the same two shapes before and after the edit, even
// when the identity of the nearest neighbour has just changed.
const code=n=>'V'+String(n).padStart(3,'0');
function measure(value){
  if(!Number.isFinite(value)||value<0)throw Error('无法读取表面距离。');
  if(!value)return '0 m';
  if(value<1e-6)return '<0.001 mm';
  if(value<.001)return (value*1000).toFixed(3)+' mm';
  return value.toFixed(3)+' m';
}
function comparison(base,current){
  if(!base||!current||base.id!==current.id||base.other!==current.other)throw Error('无法核对同一对巷段。');
  const delta=current.distance-base.distance;
  const magnitude=Math.abs(delta);
  const precise=[base.distance,current.distance].some(n=>n>0&&n<.001)&&magnitude>=.001;
  const change=magnitude<1e-9?'未变':(delta<0?'缩短 ':'增加 ')+(precise?magnitude.toFixed(6)+' m':measure(magnitude));
  return {label:code(current.id)+' ↔ '+code(current.other),before:measure(base.distance),now:measure(current.distance),change};
}
function witness(a,b){
  const delta=sub(b,a),horizontal=Math.hypot(delta[0],delta[1]),rise=delta[2];
  return {horizontal,rise,h:measure(horizontal),z:(rise<0?'−':rise>0?'+':'')+measure(Math.abs(rise))};
}
function sideView(eye,a,b){
  const d=sub(b,a),length=Math.hypot(...d);
  if(length<1e-8)return null;
  const normal=d.map(n=>n/length);
  // Remove the component along the measured separation so both witnesses
  // remain visible. If looking straight at the gap, take a stable side view.
  let n=plus(eye,normal,-dot(eye,normal));
  if(Math.hypot(...n)<.02){
    const ref=Math.abs(normal[2])<.9?[0,0,1]:[0,1,0];
    n=cross(normal,ref);
  }
  return {yaw:Math.atan2(n[1],n[0]),pitch:Math.atan2(n[2],Math.hypot(n[0],n[1]))};
}
const tones=['#ffcb72','#abeeff'];
function edgeGuide(g,piece,project,index,ghost){
  g.save();
  g.lineCap='round';g.lineJoin='round';
  if(ghost){
    const e=piece.edges;
    g.beginPath();
    for(let i=0;i<e.length;i+=6){
      const p=project(e.slice(i,i+3)),q=project(e.slice(i+3,i+6));
      g.moveTo(p[0],p[1]);g.lineTo(q[0],q[1]);
    }
    g.setLineDash([4,5]);g.strokeStyle='#c2cbd6ac';g.lineWidth=1.15;g.stroke();
  }else{
    const outline=[];
    for(let k=0;k<piece.points.length;k+=3)outline.push(project(piece.points.slice(k,k+3)));
    const hull=window.MineView.selectionHull(outline);
    if(hull.length>=2){
      g.beginPath();g.moveTo(hull[0][0],hull[0][1]);
      for(const v of hull.slice(1))g.lineTo(v[0],v[1]);
      if(hull.length>2)g.closePath();
      g.strokeStyle='#0c1e2d';g.lineWidth=3.4;g.stroke();
      g.strokeStyle=tones[index];g.lineWidth=1.65;g.stroke();
    }
  }
  g.restore();
}
function tagPair(g,view,handles,a,b,current,hidden,info){
  const avoid=view.controlsOnCanvas().map(b=>b.slice());
  for(const [x,y] of [...handles,a,b])avoid.push([x-13,y-13,x+13,y+13]);
  const {w,h}=view,targets=[[a,current.id],[b,current.other]];
  const tight=Math.hypot(b[0]-a[0],b[1]-a[1])<13;
  const mid=[(a[0]+b[0])*.5,(a[1]+b[1])*.5];
  g.font='600 11.5px "Segoe UI","Microsoft YaHei UI",sans-serif';g.textAlign='center';g.textBaseline='middle';
  function draw(text,p,dir,color,leader,dy=-1){
    const width=g.measureText(text).width+12;
    const offset=width*.5;
    // Keep labels on their own side of a narrow, almost coincident pair.
    for(const [u,v] of [[dir,dy*26],[-dir,dy*25],[dir,dy*47],[0,dy*43],[dir,0],[dir,-dy*26],[-dir,-dy*25],[dir,-dy*49],[0,-70],[0,70],[-dir,57]]){
      const x=p[0]+u*(offset+19),y=p[1]+v;
      if(x-offset<6||x+offset>w-6||y<14||y>h-14||avoid.some(([l,t,r,b])=>x+offset+4>l&&x-offset-4<r&&y+14>t&&y-14<b))continue;
      if(leader){
        g.beginPath();g.moveTo(p[0],p[1]);g.lineTo(x-u*offset,y);
        g.strokeStyle='#0e202c';g.lineWidth=2.4;g.stroke();g.strokeStyle=color;g.lineWidth=1;g.stroke();
      }
      g.beginPath();g.roundRect(x-offset,y-10,width,20,5);
      g.fillStyle='#102538f5';g.fill();g.strokeStyle=color;g.lineWidth=1;g.stroke();
      g.fillStyle=color;g.fillText(text,x,y+.5);avoid.push([x-offset-3,y-14,x+offset+3,y+14]);
      return;
    }
  }
  for(const [i,[p,n]] of targets.entries()){
    if(p[0]<0||p[0]>w||p[1]<0||p[1]>h)continue;
    const ghost=hidden(n);
    const piece=view.pieces.find(o=>o.row.airway_id===n);
    const offsetY=piece?(view.at(piece.a)[1]+view.at(piece.b)[1])*.5-p[1]:0;
    const ownSide=Math.abs(offsetY)>3?Math.sign(offsetY):((i?1:-1)*(a[1]<=b[1]?1:-1));
    draw(code(n)+(ghost?' · 已隐藏':''),p,(i?1:-1)*(tight||a[0]<=b[0]?1:-1),ghost?'#d5deea':tones[i],true,ownSide);
  }
  draw(current.distance?info.now:'表面相接或交叠',mid,1,'#f5fbff',false,tight?1:-1);
}
function diagram(el,hit){
  const {horizontal,rise,h,z}=witness(hit.a,hit.b),height=Math.abs(rise);
  const scale=Math.min(72/(horizontal||1e-24),40/(height||1e-24));
  const dx=horizontal*scale,dy=-rise*scale;
  const x=49-dx/2,y=27-dy/2,X=x+dx,Y=y+dy;
  // Coordinates and captions are derived only from finite model numbers.
  el.innerHTML='<svg viewBox="0 0 98 54" aria-hidden="true">'+
    '<path d="M'+x+' '+y+' H'+X+' V'+Y+'" stroke="#a5bad1" stroke-dasharray="3,3" fill="none"/>'+
    '<path d="M'+x+' '+y+' L'+X+' '+Y+'" stroke="#eef7ff" stroke-width="1.6"/>'+
    '<circle cx="'+x+'" cy="'+y+'" r="4.3" fill="'+tones[0]+'"/>'+
    '<circle cx="'+X+'" cy="'+Y+'" r="2.9" fill="'+tones[1]+'"/>'+
    '</svg><div><span>'+code(hit.id)+' → '+code(hit.other)+'</span><b>水平 '+h+'</b><b>高差 '+z+'</b></div>';
}
function monitor(view,el,ids,blocked){
  const base=view.pieces.map(p=>({
    row:{airway_id:p.row.airway_id,role:p.row.role,start_node:p.row.start_node,end_node:p.row.end_node},
    points:p.points?.slice(),faces:p.faces?.slice()
  }));
  const first=new Map(),chosen=[...ids];
  let current=null,timer=null,previous='',camera=null,disposed=false,info=null;
  el.innerHTML='<div class="gap-top"><b>最近表面距离</b><button type="button" id="mvGapFocus" hidden>定位两段</button></div>'+
    '<p id="mvGapNote" role="status"></p><div id="mvGapValues" hidden>'+
    '<div><span id="mvGapPair"></span><b id="mvGapNow"></b></div>'+
    '<div><span id="mvGapOld"></span><strong id="mvGapDelta"></strong></div>'+
    '</div>'+
    '<details id="mvGapScope"><summary>排除共端巷段 · 不作安全判定</summary>'+
    '<small>量取三角网格表面最近的两点，计入隐藏段。排除与所测段共端的巷段、同组巷段及外部风路。'+
    '不含采场和岩体，不判断实体包含关系。</small></details>'+
    '<details id="mvGapVector" hidden><summary>看水平距离和高差</summary><div id="mvGapDiagram"></div></details>';
  const at=q=>el.querySelector('#mvGap'+q);
  const focus=at('Focus'),note=at('Note'),values=at('Values');
  const hideId=n=>view.cad?.hidden('v'+n);
  function notice(t){
    note.hidden=!t;note.textContent=t;
  }
  function highlight(hit){
    if(!hit&&!view.movePair)return;
    view.movePair=hit?new Set([hit.id,hit.other]):null;
    view.cad?.refresh?.();
  }
  function restore(){
    if(!camera)return;
    const {w,h,...pos}=camera;
    Object.assign(view,pos);camera=null;highlight(null);
    view.turn?.update(true);view.axes();focus.textContent='定位两段';
    if(w!==view.w||h!==view.h)view.fit();else view.draw();
  }
  function locate(){
    if(disposed||blocked())return;
    if(camera)return restore();
    if(!current)return;
    const {yaw,pitch,roll,s,mode,fitted,w,h}=view;
    camera={yaw,pitch,roll,s,mode,fitted,w,h,centre:view.centre.slice()};
    const {a,b,id,other}=current;
    const angles=sideView(view.eye,a,b);
    if(angles){
      Object.assign(view,angles,{mode:'free',roll:0});view.axes();view.turn?.update(true);
    }
    const lo=[Infinity,Infinity],hi=[-Infinity,-Infinity];
    for(const p of view.pieces){
      if(p.row.airway_id!==id&&p.row.airway_id!==other)continue;
      for(let k=0;k<p.points.length;k+=3){
        const v=p.points.slice(k,k+3);
        for(const [i,axis] of [view.right,view.down].entries()){
          const q=dot(v,axis);lo[i]=Math.min(lo[i],q);hi[i]=Math.max(hi[i],q);
        }
      }
    }
    const cx=(lo[0]+hi[0])*.5,cy=(lo[1]+hi[1])*.5;
    view.fitted=false;
    view.s=Math.max(1e-7,Math.min(Math.max(56,w-92)/Math.max(1,hi[0]-lo[0]),Math.max(64,h-155)/Math.max(1,hi[1]-lo[1])));
    view.centre=view.right.map((n,i)=>cx*n+cy*view.down[i]+view.eye[i]*dot(a,view.eye));
    focus.textContent='返回视角';highlight(current);view.draw();
  }
  focus.onclick=locate;
  function clear(){
    clearTimeout(timer);timer=null;current=info=null;
    for(const k of ['a','b','before','distance','start','end'])delete el.dataset[k];
    at('Vector').hidden=values.hidden=true;focus.hidden=!camera;at('Diagram').textContent='';highlight(null);
    notice('');view.draw();
  }
  function update(key){
    if(disposed||key===previous)return;
    previous=key;clear();
    el.hidden=!key;
    if(!key){restore();return;}
    el.dataset.state='waiting';notice('等待位置稳定…');
    timer=setTimeout(()=>{
      if(disposed||key!==previous||!el.isConnected)return;
      timer=null;
      try{
        const hit=nearest(view.pieces,chosen);
        if(!hit){el.dataset.state='empty';notice('没有可比较的非共端实体。');return;}
        const ref=hit.id+'_'+hit.other;
        if(!first.has(ref))first.set(ref,pair(base,hit.id,hit.other));
        const original=first.get(ref);
        info=comparison(original,hit);
        current=hit;diagram(at('Diagram'),hit);
        at('Pair').textContent=info.label;at('Now').textContent=info.now;
        at('Old').textContent='原距离 '+info.before;at('Delta').textContent=info.change;
        const hidden=[hit.id,hit.other].filter(hideId).map(code);
        notice([hidden.length?hidden.join('、')+' 当前隐藏':'',!hit.distance?'表面相接或交叠':''].filter(Boolean).join(' · '));
        at('Vector').hidden=values.hidden=false;focus.hidden=false;
        if(camera)highlight(hit);
        Object.assign(el.dataset,{state:'ready',a:hit.id,b:hit.other,before:original.distance,distance:hit.distance,
          start:JSON.stringify(hit.a),end:JSON.stringify(hit.b)});
        view.draw();
      }catch(err){
        clear();el.dataset.state='error';notice(err.message||'暂时无法核对这组表面。');
      }
    },120);
  }
  function draw(g,handles){
    if(!current||!info||disposed)return;
    const {a,b,id,other,distance}=current,A=view.at(a),B=view.at(b);
    const w=view.w,h=view.h;
    const seen=([x,y])=>x>=4&&x<=w-4&&y>=4&&y<=h-4;
    if(!seen(A)&&!seen(B))return;
    g.save();
    const ink='#0c2034',tone='#deedff';
    if(camera){
      for(const [i,n] of [id,other].entries()){
        const piece=view.pieces.find(p=>p.row.airway_id===n);
        if(piece&&view.layers.solid!==false)edgeGuide(g,piece,p=>view.at(p),i,hideId(n));
      }
    }
    // Dashed guides are always on top; a hidden airway stays hidden.
    g.lineCap='round';g.lineJoin='round';
    g.beginPath();g.moveTo(A[0],A[1]);g.lineTo(B[0],B[1]);
    g.strokeStyle=ink;g.lineWidth=3;g.stroke();g.setLineDash([5,4]);
    g.strokeStyle=tone;g.lineWidth=1.7;g.stroke();g.setLineDash([]);
    const together=Math.hypot(B[0]-A[0],B[1]-A[1])<9;
    for(const [p,n,i] of [[A,id,0],[B,other,1]])if(seen(p)){
      g.beginPath();g.arc(p[0],p[1],together?(i?3.7:7.2):4.7,0,Math.PI*2);
      g.fillStyle=hideId(n)?'#aab8c8':tones[i];g.fill();g.lineWidth=1.6;g.strokeStyle=ink;g.stroke();
    }
    if(camera){
      tagPair(g,view,handles,A,B,current,hideId,info);
      g.restore();return;
    }
    const hidden=hideId(id)||hideId(other);
    const m=seen(A)&&seen(B)?[(A[0]+B[0])/2,(A[1]+B[1])/2]:seen(A)?A:B;
    if(w>210&&h>148){
      g.font='600 11.5px "Segoe UI","Microsoft YaHei UI",sans-serif';
      const caption=(hidden?'含隐藏段 · ':'')+(w>460?info.label+'  ':'')+(distance?info.now:'表面相接或交叠');
      const width=g.measureText(caption).width+15,height=23;
      const offsets=[[0,-32],[0,32],[width*.5+18,-16],[-width*.5-18,-16],[0,-56],[0,56]];
      for(const [dx,dy] of offsets){
        const x=m[0]+dx,y=m[1]+dy;
        if(x-width/2<13||x+width/2>w-49||y<65||y>h-84)continue;
        if([...handles,A,B].some(([u,v])=>Math.abs(x-u)<width*.5+18&&Math.abs(y-v)<height*.5+15))continue;
        g.beginPath();g.roundRect(x-width/2,y-height/2,width,height,5);
        g.fillStyle='#142c43f7';g.fill();g.strokeStyle='#a5cbee';g.lineWidth=1;g.stroke();
        g.fillStyle='#edf6ff';g.textAlign='center';g.textBaseline='middle';g.fillText(caption,x,y);
        break;
      }
    }
    g.restore();
  }
  function dispose(){
    disposed=true;clearTimeout(timer);
    if(camera)restore();
  }
  return {update,draw,dispose};
}
window.MineClearance={nearest,pair,monitor,measure,comparison,witness,sideView};
})();
