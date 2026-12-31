/* ENZ coordinates throughout. Local origin before conversion to Float32. */
(() => {
'use strict';
const T=window.THREE, PI=Math.PI, tau=2*PI, rad=d=>PI*d/180;
const add=(p,q)=>p.map((v,i)=>v+q[i]), sub=(p,q)=>p.map((v,i)=>v-q[i]), mul=(p,c)=>p.map(x=>x*c);
const mid=(p,q)=>mul(add(p,q),.5), dot=(p,q)=>p[0]*q[0]+p[1]*q[1]+p[2]*q[2];
const length=p=>Math.hypot(...p), unit=p=>mul(p,1/(length(p)||1));
const clamp=(v,l,h)=>Math.max(l,Math.min(v,h));
const coord=(p,i)=>[p[i*3],p[i*3+1],p[i*3+2]];
const number=(v,n=2)=>Number.isFinite(v)?v.toFixed(n):'—';
function station(v){
  if(!Number.isFinite(v))return '—';
  // Move the decimal point before rounding so a half millimetre matches the CSV.
  const [part,exp]=String(Math.abs(v)).split('e');
  const mm=Math.round(Number(part+'e'+(Number(exp||0)+3)));
  return (v<0?'−':'')+'K'+Math.floor(mm/1000000)+'+'+(mm%1000000/1000).toFixed(3).padStart(7,'0');
}
const paint=g=>'#'+g.rgb.map(v=>v.toString(16).padStart(2,'0')).join('');
const shade=(hex,ratio)=>'#'+[1,3,5].map(i=>clamp(Math.floor(parseInt(hex.slice(i,i+2),16)*ratio),0,255).toString(16).padStart(2,'0')).join('');
const flow=s=>Number.isFinite(s.saved_m3s)?s.saved_m3s:s.independent_m3s;
const flowSign=value=>Number.isFinite(value)&&Math.abs(value)>1e-7?Math.sign(value):0;
// Only use displayed model attributes. Elevations are always world Z values.
// The saved result wins even when zero. Independent flow is labelled separately.
function airwayName(row,withId=false){
  const n=row.airway_id,id='V'+String(n).padStart(3,'0');
  const label=String(row.display_route||row.route||row.airway_name||'').trim();
  if(!label||(/^V0*\d+$/i.test(label)&&Number(label.slice(1))===n))return id;
  return (withId?id+' · ':'')+label;
}
const lookupWord=value=>String(value??'').normalize('NFKC').trim().toLowerCase();
function airwaySubtitle(row){
  const name=String(row.airway_name||'').trim();
  const pieces=name.split(/\s*\/\s*/);
  const primary=lookupWord(airwayName(row));
  const simple=lookupWord(pieces[0]);
  const generated=pieces.length===3&&pieces.slice(1).every(v=>/^\d+$/.test(v))&&
    (simple===lookupWord(row.route)||simple===lookupWord(row.source_route));
  const repeated=primary===lookupWord(name)||/^v\d+$/.test(simple)&&Number(simple.slice(1))===row.airway_id;
  const text=generated||repeated?'':name;
  return [facilityCaption(row.control),text].filter(Boolean).join(' · ');
}
function airwayMatches(rows,query){
  const tokens=lookupWord(query).replace(/(?:->|→|←)/g,' ').split(/\s+/).filter(Boolean);
  if(!tokens.length)return rows;
  const ids=tokens.filter(s=>/^v[0-9]+$/.test(s)).map(x=>Number(x.slice(1)));
  const words=tokens.filter(s=>!/^v[0-9]+$/.test(s));
  return rows.filter(s=>{
    if(ids.some(id=>s.airway_id!==id))return false;
    const role=s.role==='external'?'外部 边界':s.role==='added'?'新增 补充':s.role==='retained'?'源井巷':'';
    const text=lookupWord([s.route,s.display_route,s.airway_name,s.start_node,s.end_node,s.body,s.source_route,
      s.source_segment,s.profile,s.axis_layer,s.mesh_layer,s.section_layer,facilityCaption(s.control),s.control?'设施':'',role,
      s.length_editable?'自由端':'连接段','V'+s.airway_id,'V'+String(s.airway_id).padStart(3,'0')].join(' '));
    return words.every(k=>text.includes(k));
  });
}
function segmentReading(s){
  const known=n=>Number.isSafeInteger(n)||typeof n==='string'&&n.trim();
  const start=s.start_node,end=s.end_node;
  const axis=known(start)&&known(end)?start+' → '+end:'—';
  const q=flow(s),sign=flowSign(q),saved=Number.isFinite(s.saved_m3s),has=Number.isFinite(q);
  const wind=!has?'待核对':!sign?(q===0?'零风量':'接近零'):axis==='—'?'方向未知':sign>0?axis:end+' → '+start;
  const value=!has?'—':(q!==0&&Math.abs(q)<.0005?q.toExponential(2):number(q,3))+' m³/s';
  return {axis,wind,value,source:has?(saved?'存档':'试算'):'',sign};
}
function branchText(row,mode,active,noValue=false){
  if(mode==='none'||!active&&mode==='selected')return '';
  const external=row.role==='external',full=airwayName(row,active&&(mode==='selected'||mode==='length'));
  const name=(mode==='name'||full.length<=13?full:full.slice(0,12)+'…')+(external?' · 外部边界':'');
  if(mode==='name')return name;
  const prefix=active||external?name+' · ':'';
  if(mode==='flow'){
    const q=noValue?null:flow(row);
    if(!Number.isFinite(q))return active?prefix+'暂无风量':'';
    const result=q!==0&&Math.abs(q)<.005?q.toExponential(2):number(q);
    const value=(Number.isFinite(row.saved_m3s)?'存档 ':'试算 ')+result+' m³/s';
    return (!active||prefix.length+value.length>30?'V'+String(row.airway_id).padStart(3,'0')+' · ':prefix)+value;
  }
  return prefix+number(row.length_m,active?3:2)+' m';
}
// The free end follows sync_model.length_patch. Keep the actual mesh and
// pick targets on the loaded revision until the checked preview is accepted.
function proposedAxis(row,value){
  const a=row?.start_m,b=row?.end_m,L=row?.length_m;
  if(!row?.length_editable||!Number.isFinite(L)||L<=0||!Number.isFinite(value)||value<1e-5||value>1e5||
    L===value||![a,b].every(p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite)))return null;
  const end=a.map((x,i)=>x+(b[i]-x)*value/L);
  if(!end.every(Number.isFinite))return null;
  const label='草稿 V'+String(row.airway_id).padStart(3,'0')+' · ';
  const old=number(L,3),next=number(value,3);
  const text=label+old+' → '+next+' m';
  return {end,text:old!==next&&text.length<=30?text:label+'Δ '+Number((value-L).toPrecision(5))+' m'};
}
function ghostAxis(v,g,b,p,reserved){
  const [x,y]=v.at(sub(p.end,v.origin)),dx=x-b[0],dy=y-b[1];
  const length=Math.hypot(dx,dy);
  if(length<2||!Number.isFinite(length))return;
  // Clip before dashing so a remote proposed endpoint costs one viewport.
  let low=0,high=1;
  for(const [z,d,m] of [[b[0],dx,v.w],[b[1],dy,v.h]]){
    if(!d){if(z<0||z>m)return;continue;}
    const r=-z/d,s=(m-z)/d;
    low=Math.max(low,Math.min(r,s));high=Math.min(high,Math.max(r,s));
  }
  if(high<=low)return;
  const tip=[b[0]+dx*high,b[1]+dy*high];
  g.save();g.lineCap='round';
  g.beginPath();g.moveTo(b[0]+dx*low,b[1]+dy*low);g.lineTo(...tip);
  g.strokeStyle='#162736';g.lineWidth=4;g.stroke();
  g.setLineDash([4,5]);g.lineWidth=2;g.strokeStyle='#ffdf80';g.stroke();
  if(high===1){
    g.setLineDash([]);g.translate(x,y);g.rotate(Math.PI/4);
    g.fillStyle='#182c3a';g.fillRect(-4,-4,8,8);g.strokeRect(-4,-4,8,8);
    reserved.push([x-8,y-8,x+8,y+8]);
  }
  g.restore();
}
function nodeText(id,z,mode,endpoint){
  if(mode==='points'||mode==='off'||mode==='ends'&&!endpoint)return '';
  if(mode==='height')return Number.isFinite(z)?number(z)+' m':'';
  const s=String(id);return s.length>13?s.slice(0,12)+'…':s;
}
function overlaps(box,rectangles){
  return rectangles.some(([l,t,r,b])=>box[2]>l&&box[0]<r&&box[3]>t&&box[1]<b);
}
// Keep non-selected callouts near their own centreline, or omit them.
// Never move a facility or reverse an arrow to make room for lettering.
// A plan can project two different levels onto the same line. Identify
// shared projected spans only, never infer geometric connectivity from them.
function sameProjection(a,b,c,d){
  const ux=b[0]-a[0],uy=b[1]-a[1],vx=d[0]-c[0],vy=d[1]-c[1];
  const u=Math.hypot(ux,uy),v=Math.hypot(vx,vy);
  if(!Number.isFinite(u+v))return false;
  if(u<1||v<1)return u<1&&v<1&&Math.hypot(a[0]-c[0],a[1]-c[1])<1;
  if(Math.abs(ux*vy-uy*vx)>.035*u*v)return false;
  const along=p=>((p[0]-a[0])*ux+(p[1]-a[1])*uy)/u;
  const x=along(c),y=along(d);
  const lo=Math.max(0,Math.min(x,y)),hi=Math.min(u,Math.max(x,y));
  if(hi-lo<Math.max(.9,Math.min(u,v)*.35))return false;
  const offset=p=>((p[0]-a[0])*uy-(p[1]-a[1])*ux)/u;
  const start=offset(c),rate=(offset(d)-start)/(y-x);
  return Math.max(Math.abs(start+(lo-x)*rate),Math.abs(start+(hi-x)*rate))<1.5;
}
function secondaryBox(x,y,w,width,height,reserved,dx=1,dy=0){
  if(![x,y,w,width,height,dx,dy].every(Number.isFinite)||w<=0||x<0||x>width||y<0||y>height)return null;
  const len=Math.hypot(dx,dy);
  if(!len)return null;
  // A leader perpendicular to its own segment distinguishes parallel and
  // vertical drifts just as well as horizontal ones.
  const nx=dy/len,ny=-dx/len;
  const inset=Math.abs(nx)*w/2+Math.abs(ny)*10+13;
  for(const delta of [inset,-inset,inset+11,-inset-11]){
    const cx=x+nx*delta,cy=y+ny*delta;
    const box=[cx-w/2-3,cy-13,cx+w/2+3,cy+13];
    if(box[0]<3||box[2]>width-3||box[1]<3||box[3]>height-3||overlaps(box,reserved))continue;
    return {box,cx,cy,ax:x+nx*Math.sign(delta)*9,ay:y+ny*Math.sign(delta)*9};
  }
  return null;
}
function flowMarkers(a,b,value,position,picked,layout=null){
  const dx=b[0]-a[0],dy=b[1]-a[1],size=Math.hypot(dx,dy);
  if(!Number.isFinite(size)||size<22)return {};
  const point=t=>[a[0]+dx*t,a[1]+dy*t],sign=flowSign(value);
  const symbol=Number.isFinite(position)?position:null;
  const away=t=>{
    if(Math.min(t,1-t)*size<=10||symbol!==null&&Math.abs(t-symbol)*size<22)return false;
    if(!layout)return true;
    const [x,y]=point(t),{w,h,blocked}=layout;
    return x>=10&&x<=w-10&&y>=10&&y<=h-10&&!overlaps([x-10,y-10,x+10,y+10],blocked);
  };
  // A measured direction takes priority over a secondary selection tick. At
  // high zoom, test the visible span too. The design axis and station stay put.
  let t=sign?[.5,.65,.35,.78,.22,.85,.15].find(away):undefined;
  if(sign&&layout&&t===undefined){
    let lo=0,hi=1;
    for(const [start,span,max] of [[a[0],dx,layout.w],[a[1],dy,layout.h]]){
      if(!span)continue;
      const one=(10-start)/span,two=(max-10-start)/span;
      lo=Math.max(lo,Math.min(one,two));hi=Math.min(hi,Math.max(one,two));
    }
    if(hi>=lo)t=[.5,.32,.68,.18,.82,.08,.92].map(k=>lo+k*(hi-lo)).find(away);
  }
  const arrow=t!==undefined?{at:point(t),ux:sign*dx/size,uy:sign*dy/size}:null;
  const f=picked&&size>=58?[.22,.78,.36,.64,.5].find(i=>away(i)&&(t===undefined||Math.abs(t-i)*size>=17)):undefined;
  return {arrow,mark:f===undefined?null:point(f)};
}
// A plan view can collapse several levels onto the same line. Prioritise the
// selected branch and avoid drawing opposite arrowheads over one another.
function disjointArrows(arrows,w,h){
  const bins=new Map(),shown=[];
  const inside=arrows.filter(({at:[x,y]})=>x>=-8&&y>=-8&&x<=w+8&&y<=h+8);
  const spacing=clamp(inside.length*.58,15,47),cell=Math.max(24,spacing);
  for(const item of inside.sort((a,b)=>b.priority-a.priority||b.depth-a.depth)){
    const [x,y]=item.at;
    const i=Math.floor(x/cell),j=Math.floor(y/cell);
    let occupied=false;
    for(let ix=i-1;ix<=i+1&&!occupied;ix++)for(let iy=j-1;iy<=j+1&&!occupied;iy++){
      const group=bins.get(ix+','+iy);
      if(group)occupied=group.some(other=>Math.hypot(x-other.at[0],y-other.at[1])<Math.max(other.priority>=2?23:15,item.priority?15:spacing));
    }
    if(occupied)continue;
    const key=i+','+j;
    if(!bins.has(key))bins.set(key,[]);
    bins.get(key).push(item);shown.push(item);
  }
  return shown;
}
function windArrow(g,{at:[cx,cy],ux,uy}){
  const x=cx+ux*7,y=cy+uy*7;
  g.save();g.lineJoin='round';g.beginPath();
  g.moveTo(x,y);g.lineTo(x-ux*13-uy*5.4,y-uy*13+ux*5.4);
  g.lineTo(x-ux*9,y-uy*9);
  g.lineTo(x-ux*13+uy*5.4,y-uy*13-ux*5.4);g.closePath();
  g.fillStyle='#e2f6ff';g.fill();g.lineWidth=1.65;g.strokeStyle='#0b1620';g.stroke();g.restore();
}
const tint=s=>s.role==='external'?'#f49b70':s.role==='added'?'#70b8e7':Math.abs(s.start_m[2]-s.end_m[2])>.92*s.length_m?'#a19de8':
   Math.abs(s.start_m[2]-s.end_m[2])>.01?'#6babde':'#46c2b6';
const nearest=(rows,v)=>{
  let lo=0,hi=rows.length-1;
  while(hi>lo){const k=(lo+hi)>>1;if(rows[k][0]<v)lo=k+1;else hi=k;}
  return lo>0 && Math.abs(rows[lo-1][0]-v)<Math.abs(rows[lo][0]-v)?lo-1:lo;
};
function bounds(points){
  const lo=[Infinity,Infinity,Infinity], hi=lo.map(x=>-x);
  for(let i=0;i<points.length;i++) {const k=i%3;lo[k]=Math.min(lo[k],points[i]);hi[k]=Math.max(hi[k],points[i]);}
  return {lo,hi,mid:mid(lo,hi),diag:length(sub(hi,lo))||1};
}
// A non-destructive screen-space highlight around the projected section rings.
// It is a selection cue only. Engineering measurements always use the model.
function selectionHull(points){
  const pts=points.filter(p=>Number.isFinite(p[0])&&Number.isFinite(p[1])).sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
  const unique=pts.filter((p,i)=>!i||pts[i-1][0]!==p[0]||pts[i-1][1]!==p[1]);
  if(unique.length<=2)return unique;
  const half=list=>{
    const out=[];
    for(const p of list){
      while(out.length>1){
        const b=out[out.length-1],a=out[out.length-2];
        if((b[0]-a[0])*(p[1]-a[1])>(b[1]-a[1])*(p[0]-a[0]))break;
        out.pop();
      }
      out.push(p);
    }
    out.pop();return out;
  };
  return half(unique).concat(half(unique.reverse()));
}
function outlineSelection(g,hull,active,mark){
  if(hull.length<2)return;
  const ink='#0a1219',gold=active?'#ffb020':'#ffd166';
  g.save();g.lineJoin='round';g.lineCap='round';
  g.beginPath();g.moveTo(hull[0][0],hull[0][1]);
  for(const p of hull.slice(1))g.lineTo(p[0],p[1]);
  if(hull.length>2)g.closePath();
  g.lineWidth=active?4.2:3.6;g.strokeStyle=ink;g.stroke();
  if(!active||hull.length===2)g.setLineDash([6,4]);
  g.lineWidth=active?2:1.65;g.strokeStyle=gold;g.stroke();
  if(mark){
    const [x,y]=mark;
    g.setLineDash([]);g.lineWidth=1.5;g.fillStyle=gold;g.strokeStyle=ink;
    g.beginPath();g.roundRect(x-6.5,y-6.5,13,13,3);g.fill();g.stroke();
    g.beginPath();g.moveTo(x-3,y);g.lineTo(x-1,y+2.2);g.lineTo(x+3.5,y-2.2);g.lineWidth=1.75;g.stroke();
  }
  g.restore();
}
function sectionRing(s,p,origin,normal){
  const ref=sub(p,origin);
  const axis=unit(sub(s.end_m,s.start_m));
  const cosine=normal?dot(axis,normal):1;
  if(!Number.isFinite(cosine)||cosine<=1e-6)throw Error('巷道端面方向不稳定。');
  return s.section_xy_mm.map(([x,y])=>{
    const offset=add(mul(s.u_axis,x*.001),mul(s.v_axis,y*.001));
    const cut=normal?sub(offset,mul(axis,dot(offset,normal)/cosine)):offset;
    return add(ref,cut);
  });
}
function rings(s,origin){
  const a=sectionRing(s,s.start_m,origin,s.cut_start),b=sectionRing(s,s.end_m,origin,s.cut_end),n=a.length,faces=[],edges=[];
  for(let k=0;k<n;k++){
    const j=(k+1)%n;
    faces.push(k,j,k+n,j,j+n,k+n);
    edges.push(...a[k],...a[j],...b[k],...b[j]);
    if(n<12 || k%Math.ceil(n/6)===0)edges.push(...a[k],...b[k]);
  }
  const caps=T.ShapeUtils.triangulateShape(s.section_xy_mm.map(p=>new T.Vector2(...p)),[]);
  for(const [i,j,k] of caps)faces.push(i,k,j,i+n,j+n,k+n);
  return {points:[...a,...b].flat(),faces,edges,a:sub(s.start_m,origin),b:sub(s.end_m,origin)};
}
function getProfile(model,index){
  const [chain,c,l,r,nx,ny,gl,gr,dl,dr]=model.sections[index],p=model.points,o=model.origin;
  const centre=coord(p,c),design=[],indices=[];
  for(let i=l;i>0;i--)indices.push(c+i);
  indices.push(c);
  for(let i=1;i<=r;i++)indices.push(c+l+i);
  for(const j of indices){
    const a=coord(p,j);
    design.push([(a[0]-centre[0])*nx+(a[1]-centre[1])*ny,a[2]+o[2]]);
  }
  return {chain,centre,centreWorld:add(centre,o),design,indices,ground:[...(gl||[])].reverse().concat((gr||[]).slice(1)),dl,dr};
}
function context(canvas){
  const dpr=Math.min(2,window.devicePixelRatio||1),w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w||!h)return null;
  if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){
     canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
  }
  const g=canvas.getContext('2d');g.setTransform(dpr,0,0,dpr,0,0);g.clearRect(0,0,w,h);
  g.lineJoin='round';g.lineCap='round';g.textAlign='left';g.textBaseline='alphabetic';return g;
}
const font=(n=11)=>n+'px "Segoe UI","Microsoft YaHei UI",sans-serif';
function nice(v){
  const base=10**Math.floor(Math.log10(v||1));return base*(v/base>=5?5:v/base>=2?2:1);
}
function profile(canvas,row){
  const g=context(canvas);if(!g||!row)return;
  const dark=document.documentElement.classList.contains('dark');
  const w=canvas.clientWidth,h=canvas.clientHeight;
  const fg=dark?'#b5cdcb':'#647275',line=dark?'#76ded4':'#0a7a6b',terrain=dark?'#f0bd7f':'#b77a3b';
  const thin=dark?'#384647':'#e4eae7',hl=dark?'#ff9884':'#c55736';
  const compact=w<420, left=compact?38:56,right=w-16,top=26,bottom=h-19;
  if(bottom<=top||right<=left)return;
  g.font=font(compact?10:11);g.fillStyle=fg;
  g.fillText(compact?'横断面':'横断面    /    m',11,16);
  g.fillStyle=line;g.fillText('━━ 设计',compact?62:106,16);
  if(row.ground.length){g.fillStyle=terrain;g.fillText('┅┅ 原地面',compact?123:179,16);}
  g.textAlign='right';g.fillStyle=fg;
  if(w>300)g.fillText('中桩 '+number(row.centreWorld[2],3)+' m',right,16);
  const all=row.design.concat(row.ground);
  let xmin=Infinity,xmax=-Infinity,zmin=Infinity,zmax=-Infinity;
  for(const [x,z] of all){xmin=Math.min(x,xmin);xmax=Math.max(x,xmax);zmin=Math.min(z,zmin);zmax=Math.max(z,zmax);}
  const zspan=Math.max(.5,zmax-zmin),xspan=Math.max(.5,xmax-xmin);
  const X=x=>left+((x-xmin)/xspan)*(right-left), Z=z=>bottom-(.08+.84*(z-zmin)/zspan)*(bottom-top);
  const path=(arr,color,width=1,dash=[])=>{
    if(!arr.length)return;g.strokeStyle=color;g.lineWidth=width;g.setLineDash(dash);g.beginPath();
    for(const [x,z] of arr)g.lineTo(X(x),Z(z));g.stroke();g.setLineDash([]);
  };
  g.font=font(10);
  for(let i=0;i<3;i++){
    const z=zmin+i*.5*zspan;path([[xmin,z],[xmax,z]],thin);
    g.fillStyle=fg;g.fillText(number(z,compact?0:2),left-6,Z(z)+3);
  }
  path([[0,zmin],[0,zmax]],fg,1,[2,4]);
  for(const [x,align] of [[xmin,'left'],[0,'center'],[xmax,'right']]){
    if(x===0&&Math.min(right-X(x),X(x)-left)<42)continue;
    g.fillStyle=fg;g.textAlign=align;g.fillText(x===0?'0':number(x,1),X(x),h-5);
  }
  path(row.ground,terrain,1.6,[4,3]);path(row.design,line,2.1);
  for(const [x,z] of row.design){g.beginPath();g.arc(X(x),Z(z),1.8,0,tau);g.fillStyle=line;g.fill();}
  // Use the verified endpoint list, including missing ground, on every diagram.
  for(const [point,gap,mask] of [[row.design[0],row.dl,1],[row.design.at(-1),row.dr,2]]){
    if(!(row.endFlags&mask))continue;
    const [x,z]=point,known=Number.isFinite(gap),rightEnd=mask===2;
    if(known)path([point,[x,z+gap]],hl,2.7,[3,2]);
    g.textAlign=rightEnd?'right':'left';g.fillStyle=hl;
    const text=known?'Δ '+number(gap,3):'缺地面',width=g.measureText(text).width;
    const tx=clamp(X(x)+(rightEnd?-5:5),rightEnd?left+width:left,rightEnd?right:right-width);
    g.fillText(text,tx,clamp(Z(z+(known?gap/2:0)),top+10,bottom-5));
  }
}
// Clockwise angle in screen space. All projections use the same rotated basis.
function normalTurn(value){
  const deg=Math.round(value*1e6)/1e6;
  const a=(deg%360+540)%360-180;return a===-180?180:a;
}
function mountTurn(container,which,read,apply){
  if(!container)return null;
  const bar=document.createElement('span');
  bar.dataset.viewTurn=which;
  bar.setAttribute('role','group');
  bar.setAttribute('aria-label','画面旋转');
  Object.assign(bar.style,{display:'inline-flex',alignItems:'center',pointerEvents:'auto',flex:'none',alignSelf:'center'});
  const root=bar.attachShadow({mode:'open'});
  const arrow=reverse=>'<svg '+(reverse?'style="transform:scaleX(-1)"':'')+' viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 4v6h-6M20 10A8 8 0 1 0 19 16"/></svg>';
  root.innerHTML='<style>'+
    ':host{font:12px/1.4 "Segoe UI","Microsoft YaHei UI",sans-serif;color:#d4e8ef;color-scheme:dark;white-space:nowrap;user-select:none}'+
    '*{box-sizing:border-box}.box{display:flex;align-items:center;padding:1px 2px;gap:1px;border:1px solid #57788b75;border-radius:7px;background:#102333ef;color:#d6e8ed;height:32px}'+
    '.name{font-size:12px;margin:0 2px 0 6px;color:#b2cbd5}button,input{font:inherit;outline:none;min-width:0;line-height:1.4;border:none;color:inherit;background:none}button{cursor:pointer;padding:0 6px;height:26px;display:grid;place-items:center;border-radius:4px}button:hover{background:#294656;color:#fff}button:active{background:#356a67}svg{width:16px;height:16px}'+
    'label{background:#081b28;display:flex;align-items:center;border:1px solid #365364;border-radius:4px;padding-right:4px;color:#b9f3df;cursor:text}input{width:48px;height:22px;padding:0 2px 0 0;font-variant-numeric:tabular-nums;text-align:right;appearance:textfield;-moz-appearance:textfield;user-select:text}input::-webkit-inner-spin-button,input::-webkit-outer-spin-button{appearance:none;margin:0}label:focus-within,button:focus-visible{outline:2px solid #7addca;outline-offset:1px}'+
    '.reset{color:#9de7d6}.box:not(.turned) .reset{color:#acc0cd}:host([small]) .name{display:none}:host([small]) button{padding:0 4px}:host([tiny]) .box{height:29px}:host([tiny]) input{width:40px}:host([tiny]) button{padding:0 3px}'+
    '</style><div class="box"><span class="name">旋转</span>'+
    '<button type="button" data-turn="left" aria-label="逆时针旋转" title="逆时针 90° · 按住 Shift 微调 1°">'+arrow(true)+'</button>'+
    '<label title="输入角度后按 Enter，正值顺时针，负值逆时针"><input type="number" step="any" value="0" aria-label="画面旋转角度" autocomplete="off">°</label>'+
    '<button type="button" data-turn="right" aria-label="顺时针旋转" title="顺时针 90° · 按住 Shift 微调 1°">'+arrow(false)+'</button>'+
    '<button type="button" class="reset" data-turn="zero" aria-label="旋转归零" title="回正 · 保留当前视角、位置和缩放">回正</button></div>';
  const field=root.querySelector('input'),box=root.querySelector('.box');
  const label=()=>String(Math.round(read()*1000)/1000);
  function update(force=false){
    const value=label();
    if(force||root.activeElement!==field)field.value=value;
    box.classList.toggle('turned',value!=='0');
    if(bar.dataset.deg!==value)bar.dataset.deg=value;
  }
  function change(v){
    if(Number.isFinite(v)&&Math.abs(v)<1e7)apply(normalTurn(v));
    update(true);
  }
  const commit=()=>change(field.valueAsNumber);
  field.addEventListener('focus',()=>field.select());
  field.addEventListener('change',commit);
  field.addEventListener('blur',()=>update(true));
  root.addEventListener('keydown',e=>{
    e.stopPropagation();
    if(e.target!==field)return;
    if(e.key==='Enter'){e.preventDefault();commit();field.blur();}
    else if(e.key==='Escape'){e.preventDefault();update(true);field.blur();}
    else if(e.key==='ArrowUp'||e.key==='ArrowDown'){
      e.preventDefault();change(read()+(e.key==='ArrowUp'?1:-1)*(e.shiftKey?.1:1));field.select();
    }
  });
  root.addEventListener('click',e=>{
    e.stopPropagation();
    const b=e.target.closest('button');if(!b)return;
    const dir=b.dataset.turn;
    change(dir==='zero'?0:read()+(dir==='right'?1:-1)*(e.shiftKey?1:90));
  });
  bar.title='俯视时左右拖动旋转 · 任意视角按 Ctrl 加左键左右拖动';
  container.append(bar);
  if(which==='report')Object.assign(bar.style,{position:'absolute',right:'12px',top:'12px',zIndex:'3'});
  if(which==='bundle')bar.style.marginLeft='3px';
  if(which==='main')bar.style.marginLeft='4px';
  const size=w=>{
    const limited=w<({cloud:1130,overlay:820,main:710,bundle:810,report:670,live:850}[which]||700);
    bar.toggleAttribute('small',limited);bar.toggleAttribute('tiny',w<580);
    if(which==='main'||which==='overlay'||which==='cloud'||which==='bundle'||which==='live'){
      const edge={cloud:930,overlay:760,main:545,bundle:595,live:705}[which];
      const wrap=w<edge;
      Object.assign(bar.style,{position:wrap?'absolute':'relative',top:wrap?'calc(100% + 6px)':'auto',zIndex:'4',
        left:wrap&&which==='overlay'?'0':'auto',right:wrap&&which!=='overlay'?'0':'auto'});
    }
  };
  update();
  return {bar,update,size};
}
function controlsFor(view){
  const el=view.el,parent=el.parentElement;
  const where={
    v:['overlay','#bar'],render:['main','.vbuttons'],rtView:['live','.rt-nav'],
    bundleV:['bundle','.bundleTop>span'],'rp-view':['report',null]
  }[el.id];
  if(!where||!parent)return null;
  const target=where[1]?parent.querySelector(where[1]):parent;
  if(!target)return null;
  const controls=mountTurn(target,where[0],()=>view.roll,deg=>view.setRoll(deg));
  controls.size(el.clientWidth);
  return controls;
}



function screenDistance(a,b,x,y){
  const dx=b[0]-a[0],dy=b[1]-a[1],den=dx*dx+dy*dy;
  const t=den?clamp(((x-a[0])*dx+(y-a[1])*dy)/den,0,1):0;
  return {t,distance:Math.hypot(a[0]+t*dx-x,a[1]+t*dy-y)};
}
// Ventilation controls are symbols at verified stations. Only the attached
// labels move. Keep a screen-space hit map for this render, never model edits.
const facilityKinds={
  door:['门','#fbb13f','风门',{closed:'关闭有漏风',open:'开启'}],
  regulator:['窗','#35b5fc','调节风窗',{throttled:'调节中',open:'全开'}],
  stopping:['密','#f35e5c','密闭',{sealed:'完全密闭',leaky:'有漏风'}],
  curtain:['帘','#b595ff','风帘',{lowered:'放下',raised:'掀起'}]
};
// Door type is independent of the current state and resistance.
const doors={ordinary:'普通',automatic:'自动',regulating:'调节'};
const doorPrefix=t=>typeof t==='string'&&Object.hasOwn(doors,t)?doors[t]:'';
function doorName(t,status=''){
  const prefix=doorPrefix(t);
  return prefix+'风门'+status+(prefix?'':' · 门型待核');
}
function facilityCaption(c){
  if(!c||!Object.hasOwn(facilityKinds,c.kind))return c?.label||'';
  const [,,name,states]=facilityKinds[c.kind];
  const status=typeof c.state==='string'&&Object.hasOwn(states,c.state)?'（'+states[c.state]+'）':'';
  if(c.kind==='door')return doorName(c.door_type,status);
  return Object.hasOwn(c,'door_type')?name+status:c.label||name+status;
}
function stationVisible(v,row){
  const k='v'+row.airway_id,p=row.control?.point_m;
  return Array.isArray(p)&&p.length===3&&p.every(Number.isFinite)&&
    (!v.movePair||v.movePair.has(row.airway_id))&&!v.shade?.muted?.has(k)&&
    !v.cad?.hidden(k)&&!v.cad?.excluded?.(k)&&
    (row.role==='external'?v.layers.external!==false:
      v.layers.axis||v.layers.solid||(v.layers.axis===undefined&&v.layers.solid===undefined));
}
// A category is a visual emphasis on this model's station symbols only.
// Never change flow, geometry, visibility layers or engineering values here.
function facilityFilter(view){
  const f=view.facilityFilter;
  return f&&f.model===view.model&&!view.station&&!view.trialControls&&!view.cadMoving&&
    Object.hasOwn(facilityKinds,f.kind)?f.kind:'';
}
function facilitySymbol(g,item){
  const {x,y,row,active,staged}=item,c=row.control;
  const [glyph,color]=facilityKinds[c.kind];
  g.save();
  if(item.highlight){
    g.beginPath();g.arc(x,y,14,0,tau);g.lineWidth=2.2;g.strokeStyle=color;g.stroke();
  }else if(item.dimmed&&!active&&!staged)g.globalAlpha=.46;
  g.lineJoin='round';g.beginPath();
  // A point-only record carries no verified state. Keep its neutral tile.
  const shape=!c.label&&!c.state?null:{
    regulator:[[0,-13],[13,0],[0,13],[-13,0]],
    stopping:[[-5,-11],[5,-11],[11,-5],[11,5],[5,11],[-5,11],[-11,5],[-11,-5]],
    curtain:[[-11,-10],[11,-10],[11,11],[5,8],[0,11],[-5,8],[-11,11]]
  }[c.kind];
  if(shape){
    shape.forEach(([u,v],i)=>i?g.lineTo(x+u,y+v):g.moveTo(x+u,y+v));g.closePath();
  }else g.roundRect(x-10,y-10,20,20,3);
  g.fillStyle=color;g.fill();
  g.strokeStyle='#0c1d2a';g.lineWidth=active||staged?6:2;g.stroke();
  if(active||staged){
    if(staged)g.setLineDash([4,3]);
    g.strokeStyle=staged?'#ffdb80':'#fff';g.lineWidth=2.4;g.stroke();
  }
  g.fillStyle='#091d2c';g.font='bold '+font(13);g.textAlign='center';g.textBaseline='middle';
  const type=c.kind==='door'&&doorPrefix(c.door_type);
  if(type){
    g.font='bold '+font(10);g.fillText(type,x,y+.5,17);
  }else g.fillText(glyph,x,y+.5);
  g.restore();
}
function facilityText(v,item){
  const {row,active,staged,locked}=item,c=row.control;
  if(!c.label&&!c.state&&!c.door_type)return null;
  const title=facilityCaption(c);
  const tag='V'+String(row.airway_id).padStart(3,'0');
  const header=(staged?'预览 ':'')+(locked?'锁定 ':'')+tag+'  '+title;
  if(!active||!v.layers.flow)return [header];
  const missing=v.shade?.mode==='flow'&&row.role!=='external'&&!v.shade.values.has('v'+row.airway_id);
  const {wind,source,value}=segmentReading(row);
  return [header,missing||!source?'风量待核对':wind+'   '+source+' '+value];
}
const insideBox=([l,t,r,b],x,y)=>x>=l&&x<=r&&y>=t&&y<=b;
function cutsBox([x,y],[u,v],[l,t,r,b]){
  let lo=0,hi=1;
  for(const [a,d,min,max] of [[x,u-x,l,r],[y,v-y,t,b]]){
    if(!d){if(a<min||a>max)return false;continue;}
    const p=(min-a)/d,q=(max-a)/d;
    lo=Math.max(lo,Math.min(p,q));hi=Math.min(hi,Math.max(p,q));
    if(hi<lo)return false;
  }
  return true;
}
function facilityPlace(view,item,w,h,blocked,leaders){
  const {x,y}=item;
  if(w>view.w-12||h>view.h-12)return null;
  const a=w/2,b=h/2;
  // Fan a projected cluster into four corners before trying the ordinary slots.
  const offsets=[[21,21],[50,50],[80,80]];
  if(item.grouped)offsets.unshift([4,30]);
  for(const [gx,gy] of offsets){
    for(const [dx,dy] of [[0,-1],[0,1],[1,0],[-1,0],[1,-1],[-1,-1],[1,1],[-1,1]]){
      if(gx!==gy&&(!dx||!dy))continue;
      const cx=clamp(x+dx*(a+gx),a+6,view.w-a-6);
      const cy=clamp(y+dy*(b+gy),b+6,view.h-b-6);
      const box=[cx-a,cy-b,cx+a,cy+b],pad=[cx-a-3,cy-b-3,cx+a+3,cy+b+3];
      if(overlaps(pad,blocked)||leaders.some(s=>cutsBox(...s,pad)))continue;
      const end=[clamp(x,cx-a+4,cx+a-4),clamp(y,cy-b+4,cy+b-4)];
      const u=end[0]-x,v=end[1]-y,d=Math.hypot(u,v);
      if(d<20)continue;
      const start=[x+15*u/d,y+15*v/d];
      if(blocked.some(rect=>!insideBox(rect,x,y)&&cutsBox(start,end,rect)))continue;
      return {box,pad,leader:[start,end]};
    }
  }
  return null;
}
function countBox(view,group,w,blocked){
  const {x,y}=group[0];
  const own=new Set(group.map(item=>item.station));
  const others=blocked.filter(b=>!own.has(b));
  for(const [l,t] of [[x+9,y-21],[x-w-9,y-21],[x+9,y+5],[x-w-9,y+5],
                      [x-w/2,y-33],[x-w/2,y+17]]){
    const box=[l,t,l+w,t+16];
    if(l>=2&&t>=2&&box[2]<=view.w-2&&box[3]<=view.h-2&&!overlaps(box,others))return box;
  }
  // A single compact count can replace the glyph if no adjacent slot is free.
  const l=clamp(x-w/2,2,view.w-w-2),t=clamp(y-8,2,view.h-18);
  return [l,t,l+w,t+16];
}
function facilityCards(view,g,items,blocked){
  const groups=[],leaders=[];
  const hits=view.facilityHits=[];
  const filter=facilityFilter(view);
  view.facilityFrame={id:view.id,w:view.w,h:view.h,filter};
  if(filter){
    for(const item of items){
      item.highlight=item.control.kind===filter;
      item.dimmed=!item.highlight;
    }
    // Keep the selected flow card first. Within each projected group, put
    // the requested symbol on top and keep all other stations selectable.
    items.sort((a,b)=>b.active-a.active||b.highlight-a.highlight);
  }
  const detailed=view.facilityLabels!==false&&!view.meter?.picking?.()&&!view.station?.dragging?.()&&!view.cadMoving;
  for(const item of items){
    const {x,y}=item;
    if(x<0||x>view.w||y<0||y>view.h)continue;
    const group=groups.find(([p])=>Math.abs(p.x-x)<24&&Math.abs(p.y-y)<24);
    if(group)group.push(item);else groups.push([item]);
  }
  g.save();g.textBaseline='middle';g.textAlign='center';
  for(const group of groups){
    if(filter)group.sort((a,b)=>b.highlight-a.highlight);
    const [first]=group;
    for(const p of group.slice(1)){
      // Retain the actual station if projection places it beside the main icon.
      g.beginPath();g.arc(p.x,p.y,3,0,tau);g.fillStyle=p.dimmed?'#879fab':facilityKinds[p.row.control.kind][1];g.fill();
      g.lineWidth=1.5;g.strokeStyle='#0c1d2a';g.stroke();
    }
    facilitySymbol(g,first);
    if(group.length===1)continue;
    for(const item of group)item.grouped=true;
    const text='×'+group.length;
    g.font='bold '+font(11);
    const w=Math.ceil(g.measureText(text).width)+9;
    const box=countBox(view,group,w,blocked),[x,y]=box;
    g.beginPath();g.roundRect(x,y,w,16,6);g.fillStyle='#102333';g.fill();
    g.lineWidth=1.2;g.strokeStyle='#fff';g.stroke();
    g.fillStyle='#fff';g.fillText(text,x+w/2,y+8);
    hits.push({group,box});blocked.push(box);
  }
  if(detailed){
    const limit=Math.max(2,Math.floor(view.w*view.h/8200));
    let placed=0,attempts=0;
    for(const item of items){
      const {x,y,row,active,staged,locked}=item;
      if(x<0||x>view.w||y<0||y>view.h)continue;
      if(placed>=limit||++attempts>Math.max(16,limit*3))break;
      const text=facilityText(view,item);
      if(!text)continue;
      const size=active&&view.w>390?13:12;
      g.font='bold '+font(size);
      const widths=text.map(s=>Math.ceil(g.measureText(s).width)+20);
      if(row.control.kind==='door'&&widths[0]<=(view.w-12)*1.25)widths[0]=Math.min(widths[0],view.w-12);
      let pos=facilityPlace(view,item,Math.max(...widths),text.length===2?42:24,blocked,leaders);
      if(!pos&&text.length===2){
        text.pop();pos=facilityPlace(view,item,widths[0],24,blocked,leaders);
      }
      if(!pos)continue;
      const {box,pad,leader}=pos,[l,t,r,b]=box;
      const muted=item.dimmed&&!active&&!staged;
      const ink=muted?'#889da8':locked?'#d2dce5':facilityKinds[row.control.kind][1];
      g.beginPath();g.moveTo(...leader[0]);g.lineTo(...leader[1]);
      g.lineWidth=3.6;g.strokeStyle='#0b1c2b';g.stroke();
      g.lineWidth=1.5;g.strokeStyle=ink;g.stroke();
      g.beginPath();g.roundRect(l,t,r-l,b-t,6);
      g.fillStyle=active?'#fff9e7':'#102535';g.fill();
      g.lineWidth=active?3.5:item.highlight?2.4:1.3;g.strokeStyle=active?'#0b1c2b':ink;g.stroke();
      if(staged||active){
        if(staged)g.setLineDash([4,3]);
        g.lineWidth=1.7;g.strokeStyle=staged?'#ffce6a':ink;g.stroke();
        if(staged)g.setLineDash([]);
      }
      g.fillStyle=active?'#122435':muted?'#bcccd6':'#f6fcff';g.fillText(text[0],(l+r)/2,t+12,r-l-20);
      if(text[1]){
        g.font=font(12);g.fillStyle='#0b5569';g.fillText(text[1],(l+r)/2,t+30);
      }
      hits.push({group:[item],box,leader});leaders.push(leader);blocked.push(pad);placed++;
    }
  }
  g.restore();
}
// Validate against current geometry, selection, layers and viewport before
// reusing a projected label. A queued redraw must not make a stale label live.
function facilityHit(view,x,y,eligible){
  if(!view.facilityHits?.length||view.facilityFrame?.id!==view.id||
    view.facilityFrame.filter!==facilityFilter(view)||
    view.facilityFrame.w!==view.w||view.facilityFrame.h!==view.h||view.meter?.picking?.()||view.station?.dragging?.())return null;
  const d=hit=>hit.leader?screenDistance(...hit.leader,x,y).distance:Infinity;
  let best=Infinity,chosen=null;
  for(const hit of view.facilityHits){
    if(hit.leader&&view.facilityLabels===false)continue;
    if(insideBox(hit.box,x,y)){chosen=hit;break;}
    const distance=d(hit);
    if(distance<=3&&distance<best){best=distance;chosen=hit;}
  }
  if(!chosen)return null;
  const rows=new Set(eligible.map(p=>p.row));
  const group=chosen.group.filter(item=>{
    if(!rows.has(item.row)||!stationVisible(view,item.row)||item.row.control!==item.control)return false;
    const xy=view.at(sub(item.row.control.point_m,view.origin));
    return xy[0]===item.x&&xy[1]===item.y;
  });
  return group.map(p=>p.row.airway_id);
}
function visibleSection(a,b,w,h){
  const dx=b[0]-a[0],dy=b[1]-a[1];
  if(![a[0],a[1],dx,dy,w,h].every(Number.isFinite)||w<1||h<1)return null;
  let lo=0,hi=1;
  for(const [p,d,size] of [[a[0],dx,w],[a[1],dy,h]]){
    if(!d){if(p<0||p>size)return null;continue;}
    const low=-p/d,high=(size-p)/d;
    lo=Math.max(lo,Math.min(low,high));hi=Math.min(hi,Math.max(low,high));
    if(lo>hi)return null;
  }
  return [lo,hi].map(t=>[a[0]+dx*t,a[1]+dy*t]);
}
function pointTrace(g,v,reserved,hover){
  const {id,count}=v.pointed,key='v'+id;
  const p=v.pieces.find(x=>x.row.airway_id===id);
  if(!p||!v.pickable(p.row)||v.cadMoving||v.shade?.muted?.has(key)||v.cad?.guard?.())return;
  const a=v.at(p.a),b=v.at(p.b),visible=visibleSection(a,b,v.w,v.h),code='V'+String(id).padStart(3,'0');
  const text='指向 '+code;
  if(!visible){
    const dx=a[0]+b[0]-v.w,dy=a[1]+b[1]-v.h;
    const dir='→↘↓↙←↖↑↗'[(Math.round(Math.atan2(dy,dx)*4/Math.PI)+8)%8];
    hover.push([v.w*.5,v.h-56,text+' · 轴线在画外 '+dir,false]);
    return;
  }
  const [s,t]=visible,point=mid(s,t);
  if(id!==v.id){
    g.save();g.lineCap='round';g.lineJoin='round';
    g.beginPath();
    if(Math.hypot(t[0]-s[0],t[1]-s[1])<13)g.arc(...point,9,0,tau);
    else{g.moveTo(...s);g.lineTo(...t);}
    g.strokeStyle='#082337';g.lineWidth=5.5;g.stroke();
    g.setLineDash([7,5]);g.strokeStyle='#83f3ff';g.lineWidth=2.75;g.stroke();g.restore();
  }
  if(id!==v.id||count>1){
    const msg=(id===v.id?'已选 '+code:text)+(count>1?' · '+'Alt 切换 '+count+' 段':'');
    hover.push([point[0],clamp(point[1]-23,18,v.h-18),msg,false]);
  }
}
function frameAxes(yaw,pitch,roll=0){
  const a=Math.cos(yaw),b=Math.sin(yaw),s=Math.sin(pitch),c=Math.cos(pitch);
  const r=[-b,a,0],d=[s*a,s*b,-c],t=rad(roll);
  const right=add(mul(r,Math.cos(t)),mul(d,-Math.sin(t)));
  const down=add(mul(r,Math.sin(t)),mul(d,Math.cos(t)));
  const eye=[c*a,c*b,s];
  return {right,down,eye};
}
class View{
  constructor(el,onPick){
    this.facilityLabels=true;this.facilityHits=[];
    this.el=el;this.onPick=onPick;this.major=1;this.layers={};this.yaw=-1.12;this.pitch=.53;
    this.centre=[0,0,0];this.s=1;this.drag=new Map();this.w=1;this.h=1;this.objects=[];
    this.canvas=document.createElement('canvas');
    this.canvas.setAttribute('aria-label','三维主视图');
    el.append(this.canvas);
    this.scene=new T.Scene();
    this.camera=new T.OrthographicCamera(-1,1,1,-1,.01,1e6);
    this.camera.up.set(0,0,1);
    this.light=new T.DirectionalLight(0xfff8ed,2.25);this.light.position.set(-3,-6,9);
    this.scene.add(new T.HemisphereLight(0xf7fbff,0x90b6cd,1.85),this.light);
    this.scene.children[0].position.set(0,0,1);
    this.labels=document.createElement('canvas');this.labels.className='labels';el.append(this.labels);
    try{
      const gl=this.canvas.getContext('webgl2',{alpha:true,antialias:true,powerPreference:'low-power',preserveDrawingBuffer:true});
      if(!gl)throw Error('Canvas');
      this.gpu=new T.WebGLRenderer({canvas:this.canvas,context:gl,antialias:true,alpha:true});
      this.gpu.setPixelRatio(Math.min(2,devicePixelRatio||1));
      this.gpu.setClearColor(0,0);
      this.canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();this.lost=true;this.draw();});
      this.canvas.addEventListener('webglcontextrestored',()=>{this.lost=false;this.draw();});
    }catch(e){this.gpu=null;}
    this.roll=0;
    this.turn=controlsFor(this);
    this.input();
    this.resize=new ResizeObserver(()=>{
      const w=el.clientWidth,h=el.clientHeight;if(w<=0||h<=0)return;
      if(this.w>50&&this.h>50&&!this.fixedScale)this.s*=Math.min(w/this.w,h/this.h);
      this.turn?.size(w);this.w=w;this.h=h;this.gpu?.setSize(w,h,false);
      if(this.model&&this.fitted)this.fit();else this.draw();
    });
    this.resize.observe(el);
  }
  input(){
    const c=this.canvas;
    const relative=e=>{
      const r=c.getBoundingClientRect();
      return [(e.clientX-r.left)*this.w/(r.width||1),(e.clientY-r.top)*this.h/(r.height||1)];
    };
    c.addEventListener('contextmenu',e=>e.preventDefault());
    c.addEventListener('pointerdown',e=>{
      if(!this.model)return;
      c.setPointerCapture(e.pointerId);
      this.drag.set(e.pointerId,[e.clientX,e.clientY]);this.distance=0;this.panButton=e.button!==0||e.shiftKey;
      this.el.parentElement.focus({preventScroll:true});
    });
    c.addEventListener('pointermove',e=>{
      const p=this.drag.get(e.pointerId);if(!p)return;
      const now=[e.clientX,e.clientY],dx=now[0]-p[0],dy=now[1]-p[1];
      this.distance+=Math.abs(dx)+Math.abs(dy);
      if(this.drag.size===2){
        const q=Array.from(this.drag.values()).find(x=>x!==p);
        const ratio=Math.hypot(now[0]-q[0],now[1]-q[1])/Math.max(2,Math.hypot(p[0]-q[0],p[1]-q[1]));
        this.zoom(clamp(ratio,.7,1.45));this.pan(dx/2,dy/2);this.distance=50;
      }else if(this.panButton||e.shiftKey)this.pan(dx,dy);
      else if(this.mode==='top'||e.ctrlKey){
        if(this.distance>=5&&dx)this.setRoll(this.roll+dx*.4,true);
      }
      else{
        this.yaw-=dx*.007;this.pitch=clamp(this.pitch+dy*.007,-PI*.49,PI*.5-.00001);
        this.fitted=false;this.mode='free';this.draw();
      }
      this.drag.set(e.pointerId,now);
    });
    c.addEventListener('pointerup',e=>{
      const single=this.drag.size===1&&this.drag.has(e.pointerId)&&this.distance<5;
      this.drag.delete(e.pointerId);
      if(single&&!this.panButton)this.pick(...relative(e),e.ctrlKey||e.metaKey,e.altKey);
      else if(single&&e.button===2&&this.kind==='mine'&&this.onContext)
        this.pick(...relative(e),false,true,ids=>this.onContext(ids,e.clientX,e.clientY));
    });
    for(const event of ['pointercancel','lostpointercapture'])c.addEventListener(event,e=>this.drag.delete(e.pointerId));
    c.addEventListener('dblclick',()=>{if(!this.meter?.picking())this.focus();});
    c.addEventListener('wheel',e=>{
      if(!this.model)return;
      e.preventDefault();this.zoom(Math.exp(-clamp(e.deltaY*(e.deltaMode===1?16:1),-260,260)*.0018),...relative(e));
    },{passive:false});
  }
  clear(){
    this.facilityFilter=null;
    this.facilityHits=[];this.meter?.stop();this.station?.clear();this.impactId=null;this.trialControls=this.trialLinks=null;
    this.cad?.dispose();this.cad=null;this.syncLayers=null;this.movePair=null;
    if(this.shade){this.shade=null;this.onShade?.();}
    for(const obj of this.objects){this.scene.remove(obj);obj.geometry.dispose();obj.material.dispose();}
    this.objects=[];this.pieces=[];this.lines=[];this.layerObjects={};this.model=null;
    this.verts=null;this.trace=null;this.contours=null;this.cpuCache=null;
    this.draw();
  }
  mesh(points,faces,color,key){
    if(!this.gpu)return;
    const g=new T.BufferGeometry();
    g.setAttribute('position',points.isBufferAttribute?points:new T.Float32BufferAttribute(points,3));
    g.setIndex(faces);g.computeVertexNormals();g.computeBoundingSphere();
    const mesh=new T.Mesh(g,new T.MeshStandardMaterial({color,flatShading:true,side:T.DoubleSide,roughness:.86,metalness:.06}));
    this.track(mesh,key);return mesh;
  }
  line(p,c,alpha,key){
    if(!this.gpu||!p.length)return;
    const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(p,3));
    const obj=new T.LineSegments(g,new T.LineBasicMaterial({color:c,transparent:true,opacity:alpha,depthWrite:false}));
    this.track(obj,key);return obj;
  }
  track(obj,key){
    this.objects.push(obj);this.scene.add(obj);
    (this.layerObjects[key]??=[]).push(obj);obj.visible=this.layers[key]!==false;
  }
  layer(name,on){
    this.layers[name]=on;
    for(const o of this.layerObjects[name]||[])o.visible=on;
    if(this.kind==='mine'&&this.cad)this.cad.refresh();
    this.draw();
  }
  mine(model,id,keep){
    const before=this.model&&this.kind==='mine'?this.origin:null;
    this.clear();this.lengthDraft=null;this.model=model;this.kind='mine';
    if(!keep)this.layers={solid:true,axis:true,flow:true,nodes:true,grid:true};
    if(!keep||!this.annotation)this.annotation={line:'selected',nodes:'auto'};
    const all=model.segments.flatMap(s=>[...s.start_m,...s.end_m]);
    this.origin=bounds(all).mid;
    if(keep&&before)this.centre=add(this.centre,sub(before,this.origin));
    const pts=[];
    for(const s of model.segments){
      const piece=rings(s,this.origin);
      piece.row=s;piece.color=tint(s);
      for(const v of piece.points)pts.push(v);
      if(s.role!=='external'){
        piece.mesh=this.mesh(piece.points,piece.faces,piece.color,'solid');
        piece.outline=this.line(piece.edges,'#cbeaff',.38,'solid');
      }
      this.pieces.push(piece);
    }
    this.bounds=bounds(pts);this.verts=pts;
    this.grid();
    this.select(id);
    if(!keep||!before)this.orientation('iso');else if(this.fitted)this.fit();else this.draw();
  }
  previewAxes(rows){
    if(this.kind!=='mine'||rows.length!==this.pieces.length)throw Error('井巷数量已改变，请重新选择。');
    const changes=[];
    for(const [i,p] of this.pieces.entries()){
      const r=rows[i];
      if(r===p.row)continue;
      if(r.airway_id!==p.row.airway_id||r.start_node!==p.row.start_node||r.end_node!==p.row.end_node)
        throw Error('巷道连接关系已改变，已停止移动。');
      const next=rings(r,this.origin);
      if(next.points.length!==p.points.length||next.edges.length!==p.edges.length||
         next.faces.length!==p.faces.length||next.faces.some((x,j)=>x!==p.faces[j])||
         !next.points.every(Number.isFinite)||!next.edges.every(Number.isFinite))
        throw Error('断面拓扑已改变，请核对新位置。');
      changes.push([p,r,next]);
    }
    for(const [piece,row,geometry] of changes){
      for(const [obj,buf] of [[piece.mesh,geometry.points],[piece.outline,geometry.edges]])if(obj){
        const g=obj.geometry,pos=g.getAttribute('position');
        pos.array.set(buf);pos.needsUpdate=true;
        if(obj===piece.mesh)g.computeVertexNormals();
        g.computeBoundingSphere();
      }
      Object.assign(piece,geometry,{row});
    }
    if(changes.length){
      this.verts=this.pieces.flatMap(p=>p.points);
      this.bounds=bounds(this.verts);this.cpuCache=null;
    }
    this.draw();
  }
  followMine(model,id){
    // The network has fixed topology. Never replace the active camera, grid,
    // transform, selection or GPU objects when a parameter changes.
    const rows=new Map(model.segments.map(r=>[r.airway_id,r]));
    const equal=(a,b)=>a.length===b.length&&a.every((x,i)=>x===b[i]);
    if(this.kind!=='mine'||rows.size!==this.pieces.length||rows.size!==model.segments.length)
      throw Error('风网拓扑已变化，已暂停联动。');
    const patch=[];
    for(const p of this.pieces){
      const a=p.row,b=rows.get(a.airway_id);
      if(!b||a.start_node!==b.start_node||a.end_node!==b.end_node||a.role!==b.role||
         a.shape!=='rectangle'||b.shape!==a.shape||b.section_xy_mm.length!==4)
        throw Error('风路端点、类别或断面类型已变化。');
      if(!equal(a.start_m,b.start_m)||!equal(a.end_m,b.end_m)||a.width_m!==b.width_m||
         a.height_m!==b.height_m||!equal(a.u_axis,b.u_axis)||!equal(a.v_axis,b.v_axis)||
         a.section_xy_mm.length!==4||!a.section_xy_mm.every((p,i)=>equal(p,b.section_xy_mm[i]))){
        const next=rings(b,this.origin);
        if(next.points.length!==p.points.length||next.edges.length!==p.edges.length||
            !equal(next.faces,p.faces)||!next.points.every(Number.isFinite))
          throw Error('断面网格无法原位更新。');
        patch.push([p,next]);
      }
    }
    const apply=(obj,v,mesh)=>{
      if(!obj)return;
      const g=obj.geometry,pos=g.getAttribute('position');
      pos.array.set(v);pos.needsUpdate=true;
      if(mesh)g.computeVertexNormals();
      g.computeBoundingSphere();
    };
    for(const [p,next] of patch){
      apply(p.mesh,next.points,true);apply(p.outline,next.edges,false);
      Object.assign(p,next);
    }
    for(const p of this.pieces){
      p.row=rows.get(p.row.airway_id);p.color=tint(p.row);
    }
    // Even an unmodified edge may have new flow or direction.
    if(patch.length){
      this.verts=this.pieces.flatMap(p=>p.points);
      this.bounds=bounds(this.verts);this.cpuCache=null;
    }
    this.model=model;
    if(this.cad&&id===this.id)this.cad.refresh();
    else this.select(id);
    return patch.map(([p])=>p.row.airway_id);
  }
  grid(){
    const {lo,hi,diag,mid:c}=this.bounds;
    const gap=nice(diag/8),z=lo[2]-gap*.43,points=[],major=[];
    const x=Math.round(c[0]/gap)*gap,y=Math.round(c[1]/gap)*gap;
    const n=Math.max(10,Math.ceil(diag/gap)*1.35);
    for(let i=-Math.floor(n);i<=n;i++){
      (i%5?points:major).push(x-gap*n,y+i*gap,z,x+gap*n,y+i*gap,z,x+i*gap,y-gap*n,z,x+i*gap,y+gap*n,z);
    }
    this.gridPoints=points;this.gridMajor=major;
    this.line(points,'#527085',.27,'grid');this.line(major,'#638198',.44,'grid');
  }
  road(model,index){
    this.clear();this.model=model;this.kind='road';this.origin=model.origin;
    this.verts=model.points;this.bounds=bounds(model.points);this.layers={ground:true,trace:true,gaps:true,grid:true};
    const pos=new T.Float32BufferAttribute(model.points,3);
    for(const g of model.groups){this.layers[g.key]=true;this.mesh(pos,g.faces,paint(g),g.key);}
    this.trace=model.sections.map(r=>coord(model.points,r[1]));
    this.contours=model.contours||[];
    if(this.contours.length){
      const pts=[];
      for(const a of this.contours){
        for(let i=3;i<a.length;i+=3)pts.push(a[i-3],a[i-2],a[i-1],a[i],a[i+1],a[i+2]);
      }
      this.line(pts,'#a7c4ba',.21,'ground');
    }
    this.gapIndices=model.gaps.map(x=>nearest(model.sections,x[0]));
    this.endFlags=new Uint8Array(model.sections.length);
    model.gaps.forEach((gap,i)=>{this.endFlags[this.gapIndices[i]]|=gap[1]==='left'?1:2;});
    this.grid();this.select(index);this.orientation('iso');
  }
  select(id){
    this.id=id;
    if(this.kind==='mine'){
      if(this.cad){this.cad.selected('v'+id);this.cad.refresh();}
      else for(const p of this.pieces)if(p.mesh){
        p.mesh.material.color.set(p.color);
        p.mesh.material.emissive.set('#000000');
      }
    }else{
      this.section=getProfile(this.model,id);
      this.section.endFlags=this.endFlags[id];
    }
    this.draw();
  }
  bookmark(){
    if(!this.model||this.kind!=='mine'||this.cadMoving||!this.centre?.every(Number.isFinite))return null;
    const {yaw,pitch,roll,s,mode,fitted}=this;
    if(![yaw,pitch,roll,s].every(Number.isFinite)||s<=0)return null;
    return {yaw,pitch,roll,s,mode,fitted,centre:[...this.centre]};
  }
  recall(pos){
    if(!pos||!this.model||this.kind!=='mine'||this.cadMoving||!Array.isArray(pos.centre)||
       pos.centre.length!==3||![pos.s,pos.yaw,pos.pitch,pos.roll,...pos.centre].every(Number.isFinite)||
       pos.s<=0||!['iso','top','side','east','free'].includes(pos.mode))return false;
    this.mode=pos.mode;this.yaw=pos.yaw;this.pitch=pos.pitch;this.roll=pos.roll;
    this.turn?.update(true);this.axes();
    if(pos.fitted)this.fit();
    else{this.centre=[...pos.centre];this.s=pos.s;this.fitted=false;this.draw();}
    return true;
  }
  setRoll(value,drag=false){
    if(!this.model)return;
    this.roll=normalTurn(value);
    if(drag)this.fitted=false;
    this.turn?.update();
    this.axes();
    if(this.fitted)this.fit();else this.draw();
  }
  align(pose){
    if(!pose||!this.model||this.kind!=='mine'||this.cadMoving||
       !Number.isFinite(pose.yaw)||!Number.isFinite(pose.pitch)||Math.abs(pose.pitch)>PI/2)return false;
    this.mode='free';this.yaw=pose.yaw;this.pitch=pose.pitch;this.roll=0;
    this.turn?.update(true);this.axes();
    return true;
  }
  axes(){
    Object.assign(this,frameAxes(this.yaw,this.pitch,this.roll));
  }
  at(p){
    const q=sub(p,this.centre);
    return [this.w/2+dot(q,this.right)*this.s,this.h/2+dot(q,this.down)*this.s,dot(q,this.eye)];
  }
  orientation(key){
    if(!this.model)return;
    this.mode=key;this.roll=0;this.turn?.update(true);
    if(key==='iso'){this.yaw=this.kind==='road'?-.99:-.92;this.pitch=this.kind==='road'?.84:.90;}
    if(key==='top'){this.yaw=-PI/2;this.pitch=PI/2;}
    if(key==='east'){this.yaw=0;this.pitch=0;}
    if(key==='side'){this.yaw=-PI/2;this.pitch=0;}
    if(this.fitted||key==='iso')this.fit();else this.draw();
  }
  fit(){
    if(!this.model)return;
    this.axes();
    let p=this.verts;
    if(this.kind==='mine'&&this.cad){
      const visible=this.pieces.filter(piece=>(!this.moveMembers||this.moveMembers.has(piece.row.airway_id))&&
        !this.shade?.muted?.has('v'+piece.row.airway_id)&&!this.cad.hidden('v'+piece.row.airway_id)&&
        !(piece.row.role==='external'&&this.layers.external===false));
      if(visible.length&&visible.length!==this.pieces.length)p=visible.flatMap(piece=>piece.points);
    }
    const r=this.right, u=this.down;
    let x0=Infinity,x1=-Infinity,y0=Infinity,y1=-Infinity;
    for(let i=0;i<p.length;i+=3){
      const x=p[i]*r[0]+p[i+1]*r[1]+p[i+2]*r[2],y=p[i]*u[0]+p[i+1]*u[1]+p[i+2]*u[2];
      x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y);
    }
    const inset=this.kind==='report'?this.cad?.inset?.()||0:0;
    const usable=this.w-Math.abs(inset);
    const thematic=this.kind==='mine'&&!!this.shade;
    const comparing=this.shade?.mode==='impact';
    const top=comparing&&this.w<540?83:this.h>300?62:44;
    const bottom=comparing&&this.w<=610?45:this.w<=427?102:116;
    const stage=this.el?.id==='stageV'||this.el?.id==='stagePeer'||this.el?.id==='stageOverlay';
    const cover=this.el?.id==='hpSurface';
    const offset=cover?0:stage?-3:thematic?(bottom-top)*.5:-6;
    const w=Math.max(cover?1:94,usable-(cover?(usable>440?112:74):stage?(usable>440?134:50):usable>540?136:78));
    const h=Math.max(cover?1:comparing?54:86,this.h-(cover?Math.min(52,this.h*.18):stage?86:thematic?top+bottom:this.h>300?124:87));
    this.s=Math.max(1e-7,Math.min(w/Math.max(x1-x0,.5),h/Math.max(y1-y0,.5)));
    this.centre=add(add(mul(r,(x0+x1)*.5+(stage?0:8+inset*.5)/this.s),mul(u,(y0+y1)*.5+offset/this.s)),mul(this.eye,dot(this.bounds.mid,this.eye)));
    this.fitted=true;this.draw();
  }
  focus(follow=false,airway=this.id){
    if(!this.model)return;
    this.fitted=false;
    if(this.kind==='mine'){
      const p=this.pieces.find(q=>q.row.airway_id===airway);if(!p)return;
      this.centre=mid(p.a,p.b);
      // A draft can open before the first ResizeObserver delivery.
      const size=Math.min(this.el.clientWidth||this.w,this.el.clientHeight||this.h);
      this.s=size*.62/Math.max(p.row.length_m,p.row.width_m*2,p.row.height_m*2);
    }else{
      this.centre=this.section.centre;
      if(!follow||!this.s)this.s=Math.max(1.35,Math.min(this.w,this.h)/Math.max(48,1.55*(this.section.design.at(-1)[0]-this.section.design[0][0])));
    }
    this.draw();
  }
  zoom(f,x=this.w/2,y=this.h/2){
    if(!this.model)return;
    const prior=this.s;
    this.s=clamp(this.s*f,Math.min(this.w,this.h)/this.bounds.diag*.12,3100);
    this.centre=add(this.centre,mul(add(mul(this.right,x-this.w/2),mul(this.down,y-this.h/2)),1/prior-1/this.s));
    this.fitted=false;this.draw();
  }
  pan(dx,dy){
    this.centre=sub(this.centre,mul(add(mul(this.right,dx),mul(this.down,dy)),1/this.s));
    this.fitted=false;this.draw();
  }
  // The transient pointer label uses the same ordering as the actual pick.
  // A facility within its hit radius takes precedence on a normal click.
  targets(x,y,choose=false){
    if(this.kind!=='mine'||this.cadMoving||this.cad?.guard?.()||![x,y].every(Number.isFinite))return [];
    const matches=[],test=(a,b,id,limit)=>{
      const {distance}=screenDistance(a,b,x,y);
      if(distance<=limit)matches.push([distance,id]);
    };
    const eligible=this.pieces.filter(p=>this.pickable(p.row)&&(!p.row.control||stationVisible(this,p.row)));
    const explicit=facilityHit(this,x,y,eligible);
    if(explicit&&!choose)return explicit.slice(0,1);
    for(const p of eligible)if(p.row.control){
      const xy=this.at(sub(p.row.control.point_m,this.origin));
      test(xy,xy,p.row.airway_id,12);
    }
    // At an exact station tie, pick the same symbol that is drawn on top.
    const filter=facilityFilter(this);
    const emphasized=filter&&new Set(eligible.filter(p=>p.row.control?.kind===filter).map(p=>p.row.airway_id));
    matches.sort((a,b)=>a[0]-b[0]||(filter&&emphasized.has(b[1])-emphasized.has(a[1]))||
      Number(b[1]===this.id)-Number(a[1]===this.id));
    if(choose||!matches.length)for(const p of eligible)
      test(this.at(p.a),this.at(p.b),p.row.airway_id,Math.max(12,this.s*p.row.width_m*.65));
    matches.sort((a,b)=>a[0]-b[0]);
    return choose?[...new Set([...(explicit||[]),...matches.map(x=>x[1])])]:matches.length?[matches[0][1]]:[];
  }
  pickable(row){
    const k='v'+row.airway_id;
    return !this.cad?.hidden(k)&&!this.cad?.locked(k)&&!this.cad?.excluded?.(k)&&
      (row.role==='external'?this.layers.external!==false:this.layers.axis||this.layers.solid);
  }
  pick(x,y,extend=false,choose=false,context=null){
    if(this.cadMoving||(!context&&this.meter?.pick(x,y)))return;
    if(this.kind==='mine'){
      const ids=this.targets(x,y,choose||!!context);
      if(!ids.length)return;
      if(context)return context(ids);
      if(!choose&&!extend&&this.onCandidates&&this.facilityHits?.some(h=>!h.leader&&insideBox(h.box,x,y))){
        const members=facilityHit(this,x,y,this.pieces.filter(p=>this.pickable(p.row)));
        if(members?.length>1)return this.onCandidates(members);
      }
      if(choose&&this.onCandidates&&ids.length>1)return this.onCandidates(ids);
      this.onPick(ids[0],extend);
      return;
    }
    if(!this.layers.trace||this.cad?.locked('r-trace')||context)return;
    let best=Infinity,id=null,a=this.at(this.trace[0]);
    for(let i=1;i<this.trace.length;i++){
      const b=this.at(this.trace[i]),{t,distance}=screenDistance(a,b,x,y);
      if(distance<best&&distance<=Math.max(23,this.s*19)){best=distance;id=t<.5?i-1:i;}
      a=b;
    }
    if(id!==null)this.onPick(id,extend);
  }
  draw(){
    if(this.requested)return;
    this.requested=requestAnimationFrame(()=>{this.requested=null;this.render();});
  }
  render(){
    const g=context(this.labels);if(!g)return;
    if(!this.model){this.gpu?.clear();return;}
    this.axes();
    const dist=this.bounds.diag*6+length(this.centre)+1000,
          a=this.w/(2*this.s),b=this.h/(2*this.s),c=this.camera;
    c.position.set(...add(this.centre,mul(this.eye,dist)));
    c.up.set(...mul(this.down,-1));c.lookAt(...this.centre);c.near=.01;c.far=dist*3;c.left=-a;c.right=a;c.top=b;c.bottom=-b;
    c.updateProjectionMatrix();c.updateMatrixWorld();
    if(this.gpu&&!this.lost)this.gpu.render(this.scene,c);else this.fallback(g);
    const report=this.kind==='report';
    if(report)this.annotate(g);else if(this.kind==='mine')this.drawMine(g);else this.drawRoad(g);
    this.compass(g);this.grips?.(g);this.meter?.draw(g);
    const scope=this.el.getRootNode(),live=this.el.id==='rtView',stage=this.el.id==='stageV'||this.el.id==='stageOverlay';
    this.el.dataset.engine=this.gpu&&!this.lost?'webgl2':'canvas';
    if(this.el.id==='stagePeer')return;
    const scale=scope.getElementById(this.el.id==='hpSurface'?'hpSurfaceScale':stage?'stageScale':report?'reportScale':live?'rtScale':'scale'),v=nice((this.w>400?91:55)/this.s);
    if(!scale)return;
    scale.style.width=(v*this.s)+'px';scale.textContent=v>=1000?number(v/1000,1)+' km':v>=1?Math.round(v)+' m':number(v,3)+' m';
    if(stage||this.el.id==='hpSurface')return;
    if(report)scope.querySelectorAll('[data-report-angle]').forEach(el=>el.classList.toggle('active',el.dataset.reportAngle===this.mode));
    else if(live)this.el.parentElement.querySelectorAll('.rt-nav [data-rt]').forEach(el=>{
      if(['iso','top','side','east'].includes(el.dataset.rt))el.setAttribute('aria-pressed',String(el.dataset.rt===this.mode));
    });
    else document.querySelectorAll('.vbuttons button').forEach(el=>el.classList.toggle('active',el.dataset.do===this.mode));
    this.el.dataset.painted=this.kind;
  }
  fallback(g){
    const line=(a,b)=>{g.moveTo(a[0],a[1]);g.lineTo(b[0],b[1]);};
    if(this.layers.grid){
      for(const [points,colour] of [[this.gridPoints,'#52708545'],[this.gridMajor,'#63819870']]){
        if(!points)continue;
        g.beginPath();g.strokeStyle=colour;g.lineWidth=.85;
        for(let i=0;i<points.length;i+=6)line(this.at(points.slice(i,i+3)),this.at(points.slice(i+3,i+6)));
        g.stroke();
      }
    }
    if(this.kind==='road'&&this.layers.ground){
      g.beginPath();const ground=this.cad?.byLayer('ground')||{};g.save();g.strokeStyle=ground.color||'#afcbc3';g.lineWidth=ground.width||.7;g.globalAlpha=(ground.opacity??20)/100;
      for(const c of this.contours){
        const step=3*(this.drag.size?6:2);
        for(let j=step;j<c.length;j+=step)line(this.at(c.slice(j-step,j-step+3)),this.at(c.slice(j,j+3)));
      }
      g.stroke();g.restore();
    }
    const polys=[];
    const triangles=(points,faces,color,style={})=>{
      const pts=[];
      for(let i=0;i<points.length;i+=3)pts.push(this.at([points[i],points[i+1],points[i+2]]));
      for(let j=0;j<faces.length;j+=3){
        const a=pts[faces[j]],b=pts[faces[j+1]],c=pts[faces[j+2]];
        if(Math.max(a[0],b[0],c[0])<0||Math.min(a[0],b[0],c[0])>this.w||
           Math.max(a[1],b[1],c[1])<0||Math.min(a[1],b[1],c[1])>this.h)continue;
        const p=sub(a,b),q=sub(c,b);
        const n=unit([p[1]*q[2]-p[2]*q[1],p[2]*q[0]-p[0]*q[2],p[0]*q[1]-p[1]*q[0]]);
        const k=.68+.48*Math.abs(dot(n,[.24,.67,.7]));
        polys.push([a[2]+b[2]+c[2],a,b,c,shade(color,k),style]);
      }
    };
    if(this.kind==='mine'){
      if(this.layers.solid)for(const p of this.pieces){
        const k='v'+p.row.airway_id,source=this.cad?.get(k);
        const style=this.movePair&&!this.movePair.has(p.row.airway_id)?{...source,opacity:Math.min(7,source?.opacity??100)}:source;
        if(p.row.role!=='external'&&!this.cad?.hidden(k))
          triangles(p.points,p.faces,this.shade?.colors.get(k)||style?.color||p.color,style);
      }
    }else if(this.s<.7||this.drag.size>0){
      g.beginPath();g.lineWidth=Math.max(3,this.s*6);g.strokeStyle=this.cad?.byLayer('surface').color||'#70a9bf';
      if(this.layers.surface!==false)for(const p of this.trace){const [x,y]=this.at(p);g.lineTo(x,y);}g.stroke();
    }else{
      for(const l of this.model.groups)if(this.layers[l.key]){
        const style=this.cad?.byLayer(l.key);triangles(this.verts,l.faces,style?.color||paint(l),style);
      }
    }
    polys.sort((a,b)=>a[0]-b[0]);
    for(const [,a,b,c,fill,style] of polys){
      g.save();g.globalAlpha=(style.opacity??100)/100;
      g.beginPath();line(a,b);g.lineTo(c[0],c[1]);g.closePath();g.fillStyle=g.strokeStyle=fill;g.lineWidth=.7;if(!style.wire)g.fill();g.stroke();g.restore();
    }
  }
  chip(g,x,y,msg,active=false,reserved=null){
    g.font=font(11);msg=String(msg);if(msg.length>30)msg=msg.slice(0,29)+'…';
    const w=Math.ceil(g.measureText(msg).width)+14;
    if(x<-w||x>this.w+w||y<-20||y>this.h+20)return;
    x=clamp(x,6+w*.5,this.w-w*.5-6);
    if(reserved){
      if(w+12>this.w)return;
      // Projected labels can move. A facility marker stays at its true station.
      const fits=([cx,cy])=>cy>=15&&cy<=this.h-15&&!reserved.some(([l,t,r,b])=>
        cx+w*.5+4>l&&cx-w*.5-4<r&&cy+14>t&&cy-14<b);
      const places=[[0,0],[0,-28],[0,38],[-.7,-22],[.7,-22],[-.7,28],[.7,28],[0,-56],[0,64],[-1,-40],[1,-40],[-1,8],[1,8]];
      const free=places.map(([dx,dy])=>[clamp(x+dx*w,6+w*.5,this.w-w*.5-6),y+dy]).find(fits);
      if(!free)return;
      [x,y]=free;
      reserved.push([x-w*.5-3,y-13,x+w*.5+3,y+13]);
    }
    g.fillStyle=active?'#ffd166':'#101d27d6';g.beginPath();g.roundRect(x-w*.5,y-10,w,20,5);g.fill();
    g.fillStyle=active?'#342411':'#e4f0f4';g.textAlign='center';g.textBaseline='middle';g.fillText(msg,x,y+.35);
  }
  controlsOnCanvas(){
    // Geometry and facility markers are fixed. Place text around the real
    // toolbar, legend, scale and floating inspector, including wrapped rows.
    const parent=this.el?.parentElement;
    if(!parent?.querySelectorAll||!this.canvas?.getBoundingClientRect)return [];
    const area=this.canvas.getBoundingClientRect(),reserved=[];
    if(!area.width||!area.height)return reserved;
    const sx=this.w/area.width,sy=this.h/area.height;
    const add=box=>{
      if(box?.width&&box?.height&&box.right>area.left&&box.left<area.right&&box.bottom>area.top&&box.top<area.bottom)
        reserved.push([(box.left-area.left)*sx-3,(box.top-area.top)*sy-3,(box.right-area.left)*sx+3,(box.bottom-area.top)*sy+3]);
    };
    for(const el of parent.querySelectorAll('#viewTitle,.vbuttons,[data-view-turn],.vside,#legend,#scale,#shadeReadout,#cadMoveBar,.rt-nav,.rt-plate,.rt-overlay,#rtScale'))
      add(el.getBoundingClientRect());
    add(this.cad?.obstruction?.());
    if(this.w>=350&&this.h>=230)reserved.push([10,62,82,134]);
    return reserved;
  }
  drawMine(g){
    const nodes=new Map(),heights=new Map(),priorityNodes=new Set(),labels=[],others=[],arrows=[];
    const controls=this.controlsOnCanvas(),linkedLabels=[];
    let ghost;
    controls.push(...(this.station?.reserve(controls)||[]));
    const reserved=controls.concat(this.meter?.reserve()||[]);
    const shown=[];
    for(const {row} of this.pieces){
      if(!stationVisible(this,row)||!Object.hasOwn(facilityKinds,row.control.kind))continue;
      const [x,y,depth]=this.at(sub(row.control.point_m,this.origin));
      if(!Number.isFinite(x+y))continue;
      const id=row.airway_id,active=id===this.id,staged=!!this.trialControls?.has(id);
      const locked=!!this.cad?.locked('v'+id);
      const station=[x-15,y-15,x+15,y+15];
      shown.push({row,control:row.control,x,y,depth,active,staged,locked,station});
    }
    shown.sort((a,b)=>b.active-a.active||a.locked-b.locked||b.staged-a.staged||b.depth-a.depth);
    const stations=shown.map(p=>[p.x,p.y]);
    for(const item of shown)reserved.push(item.station);
    const avoid={blocked:reserved.slice(),w:this.w,h:this.h};
    // An inspection cursor can be at another level with the same plan
    // projection as the edited branch. Give that projection a single arrow.
    const primaryId=this.impactId??this.id;
    const primary=!this.cadMoving&&this.pieces.find(p=>p.row.airway_id===primaryId&&
      !this.cad?.hidden('v'+p.row.airway_id)&&(p.row.role==='external'?this.layers.external!==false:this.layers.solid||this.layers.axis));
    const main=primary&&[this.at(primary.a),this.at(primary.b)],stack=main?[primaryId]:[];
    g.lineCap='round';
    for(const p of this.pieces){
      const a=this.at(p.a),b=this.at(p.b),v=p.row,active=v.airway_id===this.id;
      const k='v'+v.airway_id;
      if(this.cad?.hidden(k)||this.movePair&&!this.movePair.has(v.airway_id))continue;
      const style=this.cad?.get(k)||{},ext=v.role==='external';
      if(ext&&this.layers.external===false)continue;
      const muted=this.shade?.muted?.has(k);
      if(!muted){
        nodes.set(v.start_node,a);nodes.set(v.end_node,b);
      }
      heights.set(v.start_node,v.start_m?.[2]);heights.set(v.end_node,v.end_m?.[2]);
      const inspected=!active&&this.impactId===v.airway_id;
      if(!muted&&(active||inspected)){priorityNodes.add(v.start_node);priorityNodes.add(v.end_node);}
      const noValue=this.shade?.mode==='flow'&&!ext&&!this.shade.values.has(k);
      const m=mid(a,b),q=noValue?null:flow(v);
      if(ext){
        g.save();g.setLineDash([7,6]);g.lineWidth=active?4:2.5;g.strokeStyle=(this.shade?.mode==='impact'&&this.shade.colors.get(k))||style.color||p.color;g.lineWidth=style.width||g.lineWidth;g.globalAlpha=(style.opacity??100)/100;
        g.beginPath();g.moveTo(...a.slice(0,2));g.lineTo(...b.slice(0,2));g.stroke();g.restore();
      }else if(this.layers.axis){
        g.strokeStyle=active&&!muted?'#fff6be':this.shade?.mode==='impact'?this.shade.colors.get(k):'#dcf7f6aa';g.lineWidth=active?1.7:1.1;
        if(!this.layers.solid){g.strokeStyle=this.shade?.colors.get(k)||style.color||p.color;g.lineWidth=3;}
        if(style.width)g.lineWidth=style.width;
        g.save();g.globalAlpha=(style.opacity??100)/100;
        g.beginPath();g.moveTo(...a.slice(0,2));g.lineTo(...b.slice(0,2));g.stroke();g.restore();
      }
      const picked=this.cad?.picked(k),linked=!active&&(inspected||this.trialLinks?.has(v.airway_id));
      const covered=main&&v.airway_id!==primaryId&&(ext||this.layers.axis||this.layers.solid)&&sameProjection(...main,a,b);
      if(covered)stack.push(v.airway_id);
      const {arrow,mark}=this.cadMoving?{}:flowMarkers(a,b,this.layers.flow&&!muted?q:null,v.control?.position,picked,active||inspected||picked?avoid:null);
      if(!this.cadMoving&&!muted&&((active||linked)&&!covered||picked&&!this.impactId)&&(ext||this.layers.solid||this.layers.axis)){
        let hull=[a,b];
        if(!ext&&this.layers.solid){
          const pts=[];
          for(let i=0;i<p.points.length;i+=3)pts.push(this.at([p.points[i],p.points[i+1],p.points[i+2]]));
          hull=selectionHull(pts);
        }
        outlineSelection(g,hull,active,mark);
        if(mark)reserved.push([mark[0]-9,mark[1]-9,mark[0]+9,mark[1]+9]);
      }
      if(linked&&!covered&&!muted){
        const text=(inspected?'核对 V':'关联 V')+String(v.airway_id).padStart(3,'0');
        if(m[0]>0&&m[0]<this.w&&m[1]>0&&m[1]<this.h)
          linkedLabels[inspected?'unshift':'push']([m[0],m[1]-21,text,false]);
      }
      if(arrow&&!covered){
        const [x,y]=arrow.at;
        if(!overlaps([x-9,y-9,x+9,y+9],controls))arrows.push({...arrow,priority:inspected?3:active?2:picked?1:0,depth:m[2]});
      }
      if(!this.cadMoving&&!covered&&!muted){
        const mode=this.annotation?.line||'selected',proposed=active&&this.lengthDraft;
        const hint=proposed?.row===v&&!proposed.held&&!this.cad?.locked?.(k)&&(ext||this.layers.solid||this.layers.axis)&&proposed.preview;
        if(hint)ghost={b,hint};
        const text=hint&&['selected','length'].includes(mode)?hint.text:branchText(v,mode,active,noValue);
        if(active&&text)labels.push([m[0],m[1]-Math.max(21,Math.min(45,this.s*v.height_m*.82)),text,true]);
        else if(text&&m[0]>0&&m[0]<this.w&&m[1]>0&&m[1]<this.h)
          others.push({text,x:m[0],y:m[1],depth:m[2],picked:!!picked,dx:b[0]-a[0],dy:b[1]-a[1],span:Math.hypot(b[0]-a[0],b[1]-a[1])});
      }
    }
    if(ghost)ghostAxis(this,g,ghost.b,ghost.hint,reserved);
    this.onStack?.(stack.length>1?stack:[]);
    const hover=[];
    if(this.pointed)pointTrace(g,this,reserved,hover);
    const visibleArrows=disjointArrows(stations.length?arrows.filter(({at:[x,y]})=>
      !stations.some(p=>Math.abs(p[0]-x)<19&&Math.abs(p[1]-y)<19)):arrows,this.w,this.h);
    const paintArrow=item=>{
      const [x,y]=item.at,box=[x-9,y-9,x+9,y+9];
      if(!item.priority&&overlaps(box,reserved))return;
      reserved.push(box);windArrow(g,item);
    };
    // Keep room for the selected caption and its two nodes ahead of background arrows.
    for(const item of visibleArrows)if(item.priority)paintArrow(item);
    const otherNodes=[];
    const mode=this.annotation?.nodes||'auto';
    const compact=mode==='auto'&&nodes.size>36;
    const gap=compact?(this.annotation?.line==='selected'||!this.annotation?63:87):24;
    const named=[];
    if(this.layers.nodes&&!this.movePair){
      const ordered=[...nodes].sort(([a,p],[b,q])=>Number(priorityNodes.has(b))-Number(priorityNodes.has(a))||q[2]-p[2]);
      for(const [k,p] of ordered){
        const [x,y]=p,isEnd=priorityNodes.has(k);
        if(x<-5||x>this.w+5||y<0||y>this.h)continue;
        if(!isEnd&&overlaps([x-4,y-4,x+4,y+4],reserved))continue;
        g.beginPath();g.arc(x,y,this.w>390?3.4:2.6,0,tau);g.fillStyle='#f1fbff';g.fill();g.lineWidth=1.4;g.strokeStyle='#284455';g.stroke();
        if(isEnd)reserved.push([x-4,y-4,x+4,y+4]);
        const text=nodeText(k,heights.get(k),mode,isEnd);
        if(text&&(isEnd||this.w>320||mode==='height'||mode==='number'))otherNodes.push({x,y,text,isEnd});
      }
    }
    facilityCards(this,g,shown,reserved);
    const nodeName=({x,y,text,isEnd})=>{
      if(!isEnd&&named.some(([a,b])=>(x-a)**2+(y-b)**2<gap**2))return;
      g.font=font(11);g.textAlign='left';g.textBaseline='bottom';g.lineWidth=3;
      g.strokeStyle='#112433ed';g.fillStyle=mode==='height'?'#acf6e8':'#eefaff';
      const w=g.measureText(text).width;
      const choices=[[x+6,y-4],[x-w-6,y-4]];
      if(isEnd||mode==='height')choices.push([x+6,y+18],[x-w-6,y+18]);
      for(const [tx,ty] of choices){
        const box=[tx-2,ty-15,tx+w+2,ty+2];
        if(box[0]<2||box[2]>this.w-2||box[1]<2||box[3]>this.h-2||overlaps(box,reserved))continue;
        g.strokeText(text,tx,ty);g.fillText(text,tx,ty);named.push([x,y]);reserved.push(box);break;
      }
    };
    for(const p of otherNodes)if(p.isEnd)nodeName(p);
    for(const args of hover)this.chip(g,...args,reserved);
    for(const args of labels)this.chip(g,...args,reserved);
    for(const args of linkedLabels.slice(0,8))this.chip(g,...args,reserved);
    for(const item of visibleArrows)if(!item.priority)paintArrow(item);
    let remaining=Math.max(1,Math.floor(this.w*this.h/11900));
    const space=Math.max(1,Math.round(this.w*this.h/3000));
    for(const {x,y,text,span,dx,dy} of others.sort((a,b)=>b.picked-a.picked||b.depth-a.depth||b.span-a.span)){
      if(!remaining)break;
      g.font=font(11);
      const short=text.length>30?text.slice(0,29)+'…':text;
      const w=Math.ceil(g.measureText(short).width)+14;
      if(span<Math.min(82,w*.6)||w>this.w*.62)continue;
      const free=secondaryBox(x,y,w,this.w,this.h,reserved,dx,dy);
      if(!free)continue;
      g.beginPath();g.moveTo(free.ax,free.ay);g.lineTo(free.cx,free.cy);g.strokeStyle='#d1e9f4ce';g.lineWidth=1;g.stroke();
      this.chip(g,free.cx,free.cy,short);reserved.push(free.box);remaining--;
    }
    for(const p of otherNodes)if(!p.isEnd&&named.length<space)nodeName(p);
  }
  drawRoad(g){
    if(this.layers.trace){
      g.beginPath();for(const p of this.trace){const [x,y]=this.at(p);g.lineTo(x,y);}
      const p=this.cad?.byLayer('trace')||{};
      g.save();g.lineWidth=p.width||(this.s<.7?1.8:1.25);g.strokeStyle=p.color||'#f9f2c7';
      g.globalAlpha=(p.opacity??100)/100;g.stroke();g.restore();
    }
    if(this.layers.gaps){
      const p=this.cad?.byLayer('gaps')||{},radius=p.width||2.7;g.save();g.globalAlpha=(p.opacity??100)/100;g.fillStyle=p.color||'#ff8a65';g.beginPath();
      for(const j of this.gapIndices){
        const [x,y]=this.at(this.trace[j]);g.moveTo(x+radius,y);g.arc(x,y,radius,0,tau);
      }g.fill();g.restore();
    }
    const row=this.section;
    g.beginPath();
    for(const j of row.indices){const [x,y]=this.at(coord(this.verts,j));g.lineTo(x,y);}
    g.strokeStyle='#111c27bc';g.lineWidth=4.4;g.stroke();g.strokeStyle='#ffbc5f';g.lineWidth=2.4;g.stroke();
    const [x,y]=this.at(row.centre);
    if(this.s<1.3){
      for(const [idx,label] of [[0,'起点'],[this.trace.length-1,'终点']]){
        const [u,v]=this.at(this.trace[idx]);
        if(Math.hypot(u-x,v-y)>82)this.chip(g,u,v>this.h*.5?v+14:v-14,label);
      }
    }
    g.beginPath();g.arc(x,y,5.4,0,tau);g.fillStyle='#ffd081';g.fill();g.strokeStyle='#14242c';g.lineWidth=2;g.stroke();
    this.chip(g,x,y-21,station(row.chain),true);
  }
  compass(g){
    if(this.w<350||this.h<230)return;
    const stage=this.el?.id==='stageV'||this.el?.id==='stagePeer'||this.el?.id==='stageOverlay';
    if(stage&&this.w<=440)return;
    const x=stage?39:46,y=stage?46:98;
    g.textBaseline='middle';g.textAlign='center';g.font=font(10);
    [[1,0,0,'E','#f29983'],[0,1,0,'N','#8ee2cd'],[0,0,1,'Z','#8dbfff']].forEach(a=>{
      const u=dot(a,this.right),v=dot(a,this.down);
      if(Math.hypot(u,v)<.15)return;
      g.beginPath();g.moveTo(x,y);g.lineTo(x+u*21,y+v*21);g.lineWidth=1.5;g.strokeStyle=a[4];g.stroke();
      g.fillStyle=a[4];g.fillText(a[3],x+u*30,y+v*30);
    });
  }
}
window.MineView={View,doorName,facilityCaption,ghostAxis,proposedAxis,visibleSection,frameAxes,segmentReading,sectionRing,sameProjection,airwayName,airwaySubtitle,airwayMatches,branchText,nodeText,secondaryBox,selectionHull,flowMarkers,flowSign,disjointArrows,normalTurn,mountTurn,station,nearest,profile,getProfile,tint,paint,number,flow};
})();


// Keep the gap table and controls mounted as the station changes. An individual row
// represents a side, while navigation stops once for each distinct section.
window.MineRoadReview=(()=>{
'use strict';
function rows(gaps,indices,filter){
  const items=[];
  for(let id=0;id<gaps.length;id++){
    const [chain,side,delta]=gaps[id];
    const sign=!Number.isFinite(delta)?'unknown':delta>0?'high':delta<0?'low':'zero';
    if(filter.side!=='all'&&filter.side!==side||filter.sign!=='all'&&filter.sign!==sign)continue;
    items.push({id,chain,side,delta,idx:indices[id]});
  }
  const seq=(a,b)=>a.chain-b.chain||a.id-b.id;
  return items.sort(filter.order==='magnitude'?(a,b)=>{
    const x=Number.isFinite(a.delta)?Math.abs(a.delta):-1,y=Number.isFinite(b.delta)?Math.abs(b.delta):-1;
    return y-x||seq(a,b);
  }:seq);
}
function adjacent(indices,selected,dir){
  if(!indices.length)return null;
  if(dir<0){
    for(let i=indices.length-1;i>=0;i--)if(indices[i]<selected)return indices[i];
    return indices.at(-1);
  }
  return indices.find(j=>j>selected)??indices[0];
}
function chainage(text){
  // station() uses a true minus before K. Accept that exact output, as well as ASCII and full-width input.
  const v=String(text).normalize('NFKC').trim().replace(/−/g,'-').replace(/\s+/g,'').toUpperCase();
  const match=/^(-?)K?(-?)(\d+)\+(\d{1,3}(?:\.\d+)?)$/.exec(v);
  if(match){
    if(match[1]&&match[2]||Number(match[4])>=1000)return NaN;
    return (Number(match[3])*1000+Number(match[4]))*(match[1]||match[2]?-1:1);
  }
  const plain=v.replace(/^K/,'');
  return /^-?\d+(?:\.\d+)?$/.test(plain)?Number(plain):NaN;
}
function table(host,data,indices,{station,gapText,jump,btn,note,option,save}){
  const list=data.gaps,covered=data.check.ground_checked;
  if(!list.length){
    const missing=covered&&data.sections.some(s=>![s[8],s[9]].every(Number.isFinite));
    host.innerHTML=note(!covered?'原地面不足，未检查端点。':missing?'可对照的端点均在容差内，部分端点缺少原地面。':'未发现超出本次检查容差的端点。');
    return {select(){},step(){},matched:()=>0};
  }
  const select=(name,label,items)=>'<select data-gap-filter="'+name+'" aria-label="'+label+'" title="'+label+'">'+
    items.map(([v,t])=>option(v,t)).join('')+'</select>';
  const unknown=list.some(row=>!Number.isFinite(row[2]));
  const all=new Set(indices);
  host.innerHTML='<div class="gap-tools">'+
    '<div class="gap-field">'+select('side','筛选左右侧',[['all','两侧'],['left','左侧'],['right','右侧']])+
    select('sign','原地面减设计高程',[['all','全部高差'],['high','正高差'],['low','负高差'],...(unknown?[['unknown','无数据']]:[])])+
    select('order','清单排序',[['station','桩号顺序'],['magnitude','高差绝对值 ↓']])+'</div>'+
    '<div class="gap-head"><span id="gapCount" aria-live="polite"></span><button id="gapReset" type="button" hidden>清除筛选</button></div>'+
    '<div class="gap-steps"><button id="gapPrev" type="button" title="按桩号跳到上一个待核断面，快捷键 [">上一处</button>'+
    '<button id="gapNext" type="button" title="按桩号跳到下一个待核断面，快捷键 ]">下一处</button>'+
    (save?'<button type="button" id="gapSave" title="导出当前筛选结果为 CSV">导出清单</button>':'')+'</div></div>'+
    '<div id="gaps" aria-label="未接合端点列表"></div><p class="muted gap-help">点选定位到原断面。上一处、下一处按桩号跳转，不改变设计端点。</p>';
  const $=id=>host.querySelector('#'+id),pane=$('gaps');
  const filters=Array.from(host.querySelectorAll('[data-gap-filter]'));
  const controls=() => Object.fromEntries(filters.map(c=>[c.dataset.gapFilter,c.value]));
  let pos=0,matches=[],stops=[],painted=new Map();
  const empty=document.createElement('p');
  empty.textContent='没有符合筛选条件的端点';empty.className='muted gap-empty';
  function highlight(n,reveal=false){
    for(const b of painted.get(pos)||[]){b.classList.remove('active');b.removeAttribute('aria-current');}
    pos=n;
    const hits=painted.get(pos)||[];
    for(const b of hits){b.classList.add('active');b.setAttribute('aria-current','location');}
    if(reveal&&hits.length){
      const box=pane.getBoundingClientRect(),first=hits[0].getBoundingClientRect();
      if(first.top<box.top||first.bottom>box.bottom)pane.scrollTop+=first.top-box.top-(box.height-first.height)/2;
    }
  }
  function update(){
    const filter=controls();
    matches=rows(list,indices,filter);
    stops=[...new Set(matches.map(x=>x.idx))].sort((a,b)=>a-b);
    const reset=$('gapReset');
    reset.hidden=filter.side==='all'&&filter.sign==='all'&&filter.order==='station';
    const count=$('gapCount');
    count.textContent=matches.length+' / '+list.length+' 端点 · '+stops.length+' 断面';
    count.title='全部 '+all.size+' 个待核断面';
    $('gapPrev').disabled=$('gapNext').disabled=!stops.length;
    if(save)$('gapSave').disabled=!matches.length;
    pane.innerHTML=matches.map(({chain,idx,side,delta})=>btn('gap',station(chain)+'<span>'+(side==='right'?'右':'左')+' '+gapText(delta)+'</span>',
      '','gaprow','定位到该断面','data-idx="'+idx+'"')).join('');
    if(!matches.length)pane.appendChild(empty);
    painted=new Map();
    for(const b of pane.querySelectorAll('[data-idx]')){
      const i=Number(b.dataset.idx);
      if(!painted.has(i))painted.set(i,[]);
      painted.get(i).push(b);
    }
    pane.scrollTop=0;highlight(pos,true);
  }
  const step=dir=>{const j=adjacent(stops,pos,dir);if(j!==null)jump(j);};
  filters.forEach(el=>el.onchange=update);
  $('gapReset').onclick=()=>{filters.forEach(el=>el.selectedIndex=0);update();filters[0].focus({preventScroll:true});};
  $('gapPrev').onclick=()=>step(-1);
  $('gapNext').onclick=()=>step(1);
  if(save)$('gapSave').onclick=()=>{if(matches.length)save({...controls(),count:matches.length});};
  update();
  return {select:highlight,step,matched:()=>matches.length};
}
return {rows,adjacent,chainage,table};
})();

// Longitudinal view of an immutable, unpacked mining-road-view/1 model.
;(function (root) {
  'use strict';
  const models = new WeakMap(), frames = new WeakMap();
  const finite = Number.isFinite;
  const font = size => size + 'px "Segoe UI","Microsoft YaHei UI",sans-serif';
  const light = {text:'#51666e', grid:'#d9e4e5', line:'#0c796c', ground:'#9c491e', fill:'16,145,126',
    left:'#c35a35', right:'#ac7014', paper:'#f9fbfb', cursor:'#155ba9'};
  const dark = {text:'#b1c6cc', grid:'#354550', line:'#6cddc9', ground:'#f4bc84', fill:'59,192,173',
    left:'#ff997c', right:'#f4c26b', paper:'#1b2127', cursor:'#8cc4ff'};

  const label=window.MineView.station;

  // Same centre samples as cad_longitudinal.py. The DMX elevation is already
  // absolute. Endpoint deltas, terrain contours and adjacent rows are unrelated.
  const valid=v=>finite(v)&&Math.abs(v)<1e10;
  function groundVerified(data){
    const check=data.check;
    return check?.ground_checked===true&&
      (check.station_count===undefined||check.station_count===data.sections.length);
  }
  function reading(data,index){
    const rows=data?.sections,o=data?.origin,p=data?.points;
    if(!Array.isArray(rows)||!Number.isSafeInteger(index)||index<0||index>=rows.length||
       !Array.isArray(o)||o.length!==3||!o.every(valid)||
       !(Array.isArray(p)||ArrayBuffer.isView(p))||p.length%3)return null;
    const r=rows[index],station=r?.[0],center=r?.[1];
    if(!Array.isArray(r)||!valid(station)||!Number.isSafeInteger(center)||center<0||
       center>=p.length/3)return null;
    const k=center*3;
    if(!valid(p[k])||!valid(p[k+1])||!valid(p[k+2]))return null;
    const design=o[2]+p[k+2];
    if(!valid(design))return null;
    let ground=null;
    if(r.length===10&&groundVerified(data)){
      const first=line=>Array.isArray(line)?line[0]:null;
      const l=first(r[6]),u=first(r[7]);
      if(Array.isArray(l)&&Array.isArray(u)&&l.length===2&&u.length===2&&
         l[0]===0&&u[0]===0&&valid(l[1])&&l[1]===u[1])ground=l[1];
    }
    return {index,station,design,ground,difference:ground===null?null:ground-design};
  }

  function formatElevation(value,signed=false){
    if(!finite(value))return '缺测';
    const a=Math.abs(value);
    if(a<.0005)return '0.000';
    // Match RD-03's .3f (nearest, ties to even). Exact binary half-mm
    // ties are odd multiples of 1/16 m. Only 1 mod 4 rounds down.
    const rounded=a*16%4===1?Math.floor(a*1000)/1000:a;
    return (value<0?'-':signed?'+':'')+rounded.toFixed(3);
  }

  // The desk's nearest() chooses the higher station in a tie. At duplicate
  // stations always select the first valid row, keeping all rows drawable.
  function nearest(rows, x) {
    let lo = 0, hi = rows.length - 1;
    while (lo < hi) {
      const k = Math.floor((lo + hi) / 2);
      if (rows[k].x < x) lo = k + 1;
      else hi = k;
    }
    if (lo && x - rows[lo - 1].x < rows[lo].x - x) lo--;
    return rows[lo].first;
  }

  function read(data) {
    if (!data || !Array.isArray(data.sections)) return null;
    if (models.has(data)) return models.get(data);
    const rows = [], byIndex = [];
    let min = Infinity, max = -Infinity;
    let known=0;
    data.sections.forEach((_, i) => {
      const sample=reading(data,i);
      if(!sample)return;
      const {station:x,design:z,ground}=sample;
      min=Math.min(min,z,ground??z);
      max=Math.max(max,z,ground??z);
      if(ground!==null)known++;
      rows.push(byIndex[i] = {x, z, ground, i, first:0, sides:0});
    });
    if (!rows.length) return null;
    rows.sort((a, b) => a.x - b.x || a.i - b.i);
    rows.forEach((r, i) => {
      r.first = i && rows[i-1].x === r.x ? rows[i-1].first : i;
    });
    let sides = 0;
    // Use the checked list, which already incorporates the project's tolerance.
    for (const entry of data.gaps || []) {
      const bit = entry?.[1] === 'left' ? 1 : entry?.[1] === 'right' ? 2 : 0;
      if (!bit || !finite(entry[0])) continue;
      rows[nearest(rows, entry[0])].sides |= bit;
      sides |= bit;
    }
    const start = rows[0].x, end = rows[rows.length - 1].x;
    if (!finite(end - start) || !finite(max - min)) return null;
    // As on RD-03, sub-millimetre differences must not look like steep ramps.
    if(known&&max-min<1){
      const mid=(min+max)/2;
      min=mid-.5;max=mid+.5;
    }
    const model = {rows, byIndex, min, max, start, end, sides, known, verified:groundVerified(data)};
    models.set(data, model);
    return model;
  }

  // Include the real endpoints. Intermediate ticks use multiples of 1, 2, 5.
  function ticks(a, b, count) {
    if (a === b) return [{value:a, text:String(+a.toFixed(3))}];
    const raw = (b - a) / Math.max(1, count);
    const power = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 5, 10].find(n => n * power >= raw) * power;
    const digits = Math.min(9, Math.max(3, 1 - Math.floor(Math.log10(raw))));
    const values = [a], first = Math.ceil(a / step);
    for (let i = 0; i <= count + 1; i++) {
      const v = (first + i) * step;
      if (v >= b) break;
      if (v > a) values.push(v);
    }
    values.push(b);
    return values.map(value => ({value, text:String(+value.toFixed(digits))}));
  }

  function layout(g, w, h, model) {
    const {start, end, min, max, sides} = model;
    const size = w < 420 || h < 130 ? 10 : 11;
    g.font = font(size);
    const width = s => g.measureText(s).width;
    const top = size + 17, bottom = h - 22 - (sides ? 26 : 0);
    const ys = ticks(min, max, Math.floor((bottom - top) / 24));
    let gutter = sides ? width('左待核') : 0;
    for (const t of ys) gutter = Math.max(gutter, width(t.text));
    const left = Math.ceil(Math.min(w * .32, gutter + 16)), right = w - 14;
    const X = x => start === end ? (left + right) / 2 :
      left + (x - start) / (end - start) * (right - left);
    const Y = z => min === max ? (top + bottom) / 2 :
      bottom - (z - min) / (max - min) * (bottom - top);
    let prev = Infinity;
    const vertical = ys.filter((t, i) => {
      t.y = Y(t.value);
      if (i && i < ys.length - 1 && (prev - t.y < size + 8 || t.y - top < size + 8)) return false;
      prev = t.y;
      return true;
    });
    const xs = ticks(start, end, Math.floor((right - left) / 62));
    for (const t of xs) {
      t.x = X(t.value);
      t.width = Math.min(width(t.text), (right - left) * .46);
      t.tx = Math.max(left, Math.min(t.x - t.width / 2, right - t.width));
    }
    const last = xs[xs.length - 1];
    prev = -Infinity;
    const horizontal = xs.filter((t, i) => {
      if (i && t !== last && (t.tx - prev < 14 || last.tx - t.tx - t.width < 14)) return false;
      prev = t.tx + t.width;
      return true;
    });
    return {w, h, model, size, top, bottom, left, right, X, Y, vertical, horizontal};
  }

  function frame(canvas, data) {
    const w = canvas?.clientWidth, h = canvas?.clientHeight;
    if (!(w >= 120 && h >= 86)) return null;
    const model = read(data);
    if (!model) return null;
    let f = frames.get(canvas);
    if (!f || f.w !== w || f.h !== h || f.model !== model) {
      const g = canvas.getContext('2d');
      g.save();
      f = layout(g, w, h, model);
      g.restore();
      frames.set(canvas, f);
    }
    return f;
  }

  function hit(canvas, data, clientX) {
    if (!finite(clientX)) return null;
    const f = frame(canvas, data);
    if (!f) return null;
    const bounds = canvas.getBoundingClientRect();
    if (!(bounds.width > 0) || !finite(bounds.left)) return null;
    const {start, end, rows} = f.model;
    const x = (clientX - bounds.left) / bounds.width * f.w;
    const ratio = Math.min(1, Math.max(0, (x - f.left) / (f.right - f.left)));
    return rows[nearest(rows, start + ratio * (end - start))].i;
  }

  function paint(g, f, c) {
    const {model, size, h, left, right, top, bottom, X, Y} = f;
    const {rows, sides} = model;
    g.font = font(size);
    g.textBaseline = 'middle';
    g.fillStyle = c.text;
    g.strokeStyle = c.grid;
    g.lineWidth = 1;
    g.beginPath();
    g.textAlign = 'right';
    for (const t of f.vertical) {
      g.moveTo(left, t.y); g.lineTo(right, t.y);
      g.fillText(t.text, left - 8, t.y, left - 12);
    }
    g.textAlign = 'left';
    for (const t of f.horizontal) {
      g.moveTo(t.x, top); g.lineTo(t.x, bottom);
      g.fillText(t.text, t.tx, h - 9, t.width);
    }
    g.stroke();
    if (sides) {
      g.textAlign = 'right';
      for (const bit of [1, 2]) {
        const y = bottom + (bit === 1 ? 12 : 25);
        g.fillStyle = c.grid;
        g.fillRect(left, y - .5, right - left, 1);
        g.fillStyle = bit === 1 ? c.left : c.right;
        g.fillText(bit === 1 ? '左待核' : '右待核', left - 8, y, left - 12);
        for (const row of rows) {
          if (row.sides & bit) g.fillRect(X(row.x) - 1, y - 3, 2, 6);
        }
      }
    }
    const gradient = g.createLinearGradient(0, top, 0, bottom + 5);
    gradient.addColorStop(0, 'rgba(' + c.fill + ',.24)');
    gradient.addColorStop(1, 'rgba(' + c.fill + ',.035)');
    g.beginPath();
    const adjacent=(a,b)=>a&&b&&a.i+1===b.i&&a.x<b.x;
    let continuous=true;
    for (let i=0;i<rows.length;i++) {
      const p=rows[i],x=X(p.x),y=Y(p.z);
      if(adjacent(rows[i-1],p))g.lineTo(x,y);
      else {g.moveTo(x,y);if(i)continuous=false;}
    }
    g.strokeStyle = c.line;
    g.lineWidth = 2;
    g.lineJoin = g.lineCap = 'round';
    g.stroke();
    if(continuous){
      g.lineTo(X(model.end), bottom + 5);
      g.lineTo(X(model.start), bottom + 5);
      g.closePath();
      g.fillStyle = gradient;
      g.fill();
    }
    if(!model.known)return;
    // Break at every gap. Thin only the dot symbols, never the line vertices.
    const joins=(a,b)=>adjacent(a,b)&&a.ground!==null&&b.ground!==null;
    g.beginPath();
    for(let i=0;i<rows.length;i++){
      const p=rows[i];
      if(p.ground===null)continue;
      if(joins(rows[i-1],p))g.lineTo(X(p.x),Y(p.ground));
      else g.moveTo(X(p.x),Y(p.ground));
    }
    g.strokeStyle=c.ground;g.lineWidth=1.6;
    g.setLineDash([5,3]);g.stroke();g.setLineDash([]);
    g.beginPath();g.fillStyle=c.ground;
    let last=-Infinity;
    for(let i=0;i<rows.length;i++){
      const p=rows[i];
      if(p.ground===null)continue;
      const x=X(p.x),y=Y(p.ground),before=joins(rows[i-1],p),after=joins(p,rows[i+1]);
      if(before&&after&&(x-last<12||X(rows[i+1].x)-x<6))continue;
      const radius=!before&&!after?2.4:1.6;
      g.moveTo(x+radius,y);g.arc(x,y,radius,0,Math.PI*2);last=x;
    }
    g.fill();
  }

  function selection(g, f, c, index) {
    const {model, size, w, top, bottom, X, Y} = f;
    const row = model.byIndex[index];
    g.font = font(w < 390 ? 10 : size + 1);
    g.textBaseline = 'middle';
    g.textAlign = 'left';
    if(!row){
      g.fillStyle=c.text;
      g.fillText('当前断面缺少有效高程 · 非等比',8,11,w-16);
      return;
    }
    const x = X(row.x), y = Y(row.z);
    const chain=label(row.x),ground=row.ground;
    const width=s=>g.measureText(s).width;
    const missing=ground===null,delta=missing?null:ground-row.z;
    const design='设计 '+formatElevation(row.z)+' m';
    const terrain=missing?(model.verified?'原地面缺测':'原地面未核'):'原地面 '+formatElevation(ground)+' m';
    const scale='桩号 / 中桩高程 (m) · 非等比';
    const diff=missing?'':'地面减设计 '+formatElevation(delta,true)+' m';
    const options=[[design,terrain,diff,scale],[design,terrain,'',scale],
      ['设计',missing?terrain:'原地面','','桩号/中桩高程(m) · 非等比']];
    const span=a=>a.reduce((n,s)=>n+(s?width(s)+10:0),0)+width(chain)+52;
    const parts=options.find(a=>span(a)<=w)||options.at(-1);
    const k=Math.min(1,w/span(parts));
    let pen=8*k;
    for(let j=0;j<parts.length;j++){
      const s=parts[j];
      if(!s)continue;
      g.fillStyle=j===0?c.line:j===1?c.ground:c.text;
      if(j<2&&(j===0||model.known)){
        g.strokeStyle=g.fillStyle;g.lineWidth=2;
        g.setLineDash(j?[4,2]:[]);
        g.beginPath();g.moveTo(pen,11);g.lineTo(pen+13*k,11);g.stroke();
        g.setLineDash([]);pen+=18*k;
      }else if(j===1)g.fillStyle=c.text;
      g.fillText(s,pen,11,width(s)*k);pen+=(width(s)+10)*k;
    }
    g.fillStyle=c.cursor;g.textAlign='right';
    g.fillText(chain,w-8*k,11,width(chain)*k);
    g.strokeStyle = c.cursor;
    g.lineWidth = 1.5;
    g.setLineDash([4, 3]);
    g.beginPath();
    g.moveTo(x, top - 4); g.lineTo(x, bottom + 5);
    g.stroke();
    g.setLineDash([]);
    if(!missing){
      g.beginPath();g.arc(x,Y(ground),Math.abs(Y(ground)-y)<5?6:4,0,2*Math.PI);
      g.strokeStyle=c.ground;g.lineWidth=2;g.stroke();
    }
    g.beginPath();
    g.arc(x, y, 4, 0, 2 * Math.PI);
    g.fill();
    g.lineWidth = 1.8;
    g.strokeStyle = c.paper;
    g.stroke();
  }

  function draw(canvas, data, index) {
    const w = canvas?.clientWidth, h = canvas?.clientHeight;
    if (!w || !h) return;
    const scale = Math.min(3, Math.max(1, root.devicePixelRatio || 1));
    const pw = Math.round(w * scale), ph = Math.round(h * scale);
    if (canvas.width !== pw) canvas.width = pw;
    if (canvas.height !== ph) canvas.height = ph;
    const g = canvas.getContext('2d'), f = frame(canvas, data);
    const c = root.document?.documentElement.classList.contains('dark') ? dark : light;
    g.save();
    g.setTransform(pw / w, 0, 0, ph / h, 0, 0);
    g.clearRect(0, 0, w, h);
    g.setLineDash([]);
    if (f) {
      // Cache the static grid, all samples and both marker tracks while scrubbing.
      if (root.OffscreenCanvas) {
        if (!f.layer || f.layer.width !== pw || f.layer.height !== ph || f.colors !== c) {
          f.layer = new root.OffscreenCanvas(pw, ph);
          f.colors = c;
          const layer = f.layer.getContext('2d');
          layer.setTransform(pw / w, 0, 0, ph / h, 0, 0);
          paint(layer, f, c);
        }
        g.drawImage(f.layer, 0, 0, w, h);
      } else paint(g, f, c);
      selection(g, f, c, index);
    } else if (w >= 120 && h >= 86) {
      g.fillStyle = c.text;
      g.font = font(11);
      g.textAlign = 'center';
      g.fillText('暂无中桩高程数据', w / 2, h / 2);
    }
    g.restore();
  }
  root.MineRoadProfile = Object.freeze({draw, hit, reading, formatElevation});
})(window);
