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
const station=v=>(v<0?'−':'')+'K'+Math.floor(Math.round(Math.abs(v)*1000)/1000000)+'+'+(Math.round(Math.abs(v)*1000)%1000000/1000).toFixed(3).padStart(7,'0');
const paint=g=>'#'+g.rgb.map(v=>v.toString(16).padStart(2,'0')).join('');
const shade=(hex,ratio)=>'#'+[1,3,5].map(i=>clamp(Math.floor(parseInt(hex.slice(i,i+2),16)*ratio),0,255).toString(16).padStart(2,'0')).join('');
const flow=s=>Number.isFinite(s.saved_m3s)?s.saved_m3s:s.independent_m3s;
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
function rings(s,origin){
  const ring=p=>s.section_xy_mm.map(([x,y])=>add(sub(p,origin),add(mul(s.u_axis,x*.001),mul(s.v_axis,y*.001))));
  const a=ring(s.start_m),b=ring(s.end_m),n=a.length,faces=[],edges=[];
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
  for(const [point,gap] of [[row.design[0],row.dl],[row.design.at(-1),row.dr]]){
    if(Number.isFinite(gap)&&Math.abs(gap)>.01){
      const [x,z]=point;
      path([point,[x,z+gap]],hl,2.7,[3,2]);
      g.textAlign=x>0?'right':'left';g.fillStyle=hl;
      g.fillText('Δ '+number(gap,2),X(x)+(x>0?-5:5),clamp(Z(z+gap/2),top+10,bottom-5));
    }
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



class View{
  constructor(el,onPick){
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
        if(this.distance>3&&dx)this.setRoll(this.roll+dx*.4,true);
      }
      else{
        this.yaw-=dx*.007;this.pitch=clamp(this.pitch+dy*.007,-PI*.49,PI*.5-.00001);
        this.fitted=false;this.mode='free';this.draw();
      }
      this.drag.set(e.pointerId,now);
    });
    c.addEventListener('pointerup',e=>{
      if(this.drag.size===1&&this.distance<5&&!this.panButton)this.pick(...relative(e));
      this.drag.delete(e.pointerId);
    });
    for(const event of ['pointercancel','lostpointercapture'])c.addEventListener(event,e=>this.drag.delete(e.pointerId));
    c.addEventListener('dblclick',()=>this.focus());
    c.addEventListener('wheel',e=>{
      if(!this.model)return;
      e.preventDefault();this.zoom(Math.exp(-clamp(e.deltaY*(e.deltaMode===1?16:1),-260,260)*.0018),...relative(e));
    },{passive:false});
  }
  clear(){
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
    this.draw();
  }
  mine(model,id,keep){
    const before=this.model&&this.kind==='mine'?this.origin:null;
    this.clear();this.model=model;this.kind='mine';
    if(!keep)this.layers={solid:true,axis:true,flow:true,nodes:true,grid:true};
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
         a.height_m!==b.height_m||!equal(a.u_axis,b.u_axis)||!equal(a.v_axis,b.v_axis)){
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
    this.model=model;this.select(id);
    return patch.map(([p])=>p.row.airway_id);
  }
  grid(){
    const {lo,hi,diag,mid:c}=this.bounds;
    const gap=nice(diag/8),z=lo[2]-gap*.43,points=[];
    const x=Math.round(c[0]/gap)*gap,y=Math.round(c[1]/gap)*gap;
    const n=Math.max(10,Math.ceil(diag/gap)*1.35);
    for(let i=-Math.floor(n);i<=n;i++){
      points.push(x-gap*n,y+i*gap,z,x+gap*n,y+i*gap,z,x+i*gap,y-gap*n,z,x+i*gap,y+gap*n,z);
    }
    this.gridPoints=points;this.line(points,'#8db2bb',.125,'grid');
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
    this.grid();this.select(index);this.orientation('iso');
  }
  select(id){
    this.id=id;
    if(this.kind==='mine'){
      for(const p of this.pieces)if(p.mesh){
        const active=p.row.airway_id===id;
        p.mesh.material.color.set(active?'#ffb74e':p.color);
        p.mesh.material.emissive.set(active?'#633412':'#000000');
      }
    }else this.section=getProfile(this.model,id);
    this.draw();
  }
  setRoll(value,drag=false){
    if(!this.model)return;
    this.roll=normalTurn(value);
    if(drag)this.fitted=false;
    this.turn?.update();
    this.axes();
    if(this.fitted)this.fit();else this.draw();
  }
  axes(){
    const a=Math.cos(this.yaw),b=Math.sin(this.yaw),s=Math.sin(this.pitch),c=Math.cos(this.pitch);
    const r=[-b,a,0],d=[s*a,s*b,-c],t=rad(this.roll);
    this.right=add(mul(r,Math.cos(t)),mul(d,-Math.sin(t)));
    this.down=add(mul(r,Math.sin(t)),mul(d,Math.cos(t)));
    this.eye=[c*a,c*b,s];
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
    const p=this.verts, r=this.right, u=this.down;
    let x0=Infinity,x1=-Infinity,y0=Infinity,y1=-Infinity;
    for(let i=0;i<p.length;i+=3){
      const x=p[i]*r[0]+p[i+1]*r[1]+p[i+2]*r[2],y=p[i]*u[0]+p[i+1]*u[1]+p[i+2]*u[2];
      x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y);
    }
    const w=Math.max(100,this.w-(this.w>540?136:82)),h=Math.max(86,this.h-(this.h>300?124:87));
    this.s=Math.max(1e-7,Math.min(w/Math.max(x1-x0,.5),h/Math.max(y1-y0,.5)));
    this.centre=add(add(mul(r,(x0+x1)*.5+8/this.s),mul(u,(y0+y1)*.5-6/this.s)),mul(this.eye,dot(this.bounds.mid,this.eye)));
    this.fitted=true;this.draw();
  }
  focus(follow=false){
    if(!this.model)return;
    this.fitted=false;
    if(this.kind==='mine'){
      const p=this.pieces.find(q=>q.row.airway_id===this.id);if(!p)return;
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
  pick(x,y){
    let best=Infinity,id=null;
    const test=(a,b,k,limit)=>{
      const dx=b[0]-a[0],dy=b[1]-a[1],den=dx*dx+dy*dy;
      const t=den?clamp(((x-a[0])*dx+(y-a[1])*dy)/den,0,1):0;
      const d=Math.hypot(a[0]+t*dx-x,a[1]+t*dy-y);
      if(d<best&&d<=limit){best=d;id=typeof k==='function'?k(t):k;}
    };
    if(this.kind==='mine'){
      for(const p of this.pieces)if(p.row.control){
        const xy=this.at(sub(p.row.control.point_m,this.origin));test(xy,xy,p.row.airway_id,12);
      }
      if(id!==null){this.onPick(id);return;}
      for(const p of this.pieces)if(p.row.role!=='external'||this.layers.external!==false)
        test(this.at(p.a),this.at(p.b),p.row.airway_id,Math.max(12,this.s*p.row.width_m*.65));
    }
    else{
      let a=this.at(this.trace[0]);
      for(let i=1;i<this.trace.length;i++){
        const b=this.at(this.trace[i]);test(a,b,t=>t<.5?i-1:i,Math.max(23,this.s*19));a=b;
      }
    }
    if(id!==null)this.onPick(id);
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
    this.compass(g);
    const scope=this.el.getRootNode(),scale=scope.getElementById(report?'reportScale':'scale'),v=nice((this.w>400?91:55)/this.s);
    if(!scale)return;
    scale.style.width=(v*this.s)+'px';scale.textContent=v>=1000?number(v/1000,1)+' km':v>=1?Math.round(v)+' m':number(v,3)+' m';
    if(report)scope.querySelectorAll('[data-report-angle]').forEach(el=>el.classList.toggle('active',el.dataset.reportAngle===this.mode));
    else document.querySelectorAll('.vbuttons button').forEach(el=>el.classList.toggle('active',el.dataset.do===this.mode));
    this.el.dataset.engine=this.gpu&&!this.lost?'webgl2':'canvas';
    this.el.dataset.painted=this.kind;
  }
  fallback(g){
    const line=(a,b)=>{g.moveTo(a[0],a[1]);g.lineTo(b[0],b[1]);};
    if(this.layers.grid){
      g.beginPath();g.strokeStyle='#afd6dd21';g.lineWidth=.8;
      for(let i=0;i<this.gridPoints.length;i+=6)line(this.at(this.gridPoints.slice(i,i+3)),this.at(this.gridPoints.slice(i+3,i+6)));
      g.stroke();
    }
    if(this.kind==='road'&&this.layers.ground){
      g.beginPath();g.strokeStyle='#afcbc332';g.lineWidth=.7;
      for(const c of this.contours){
        const step=3*(this.drag.size?6:2);
        for(let j=step;j<c.length;j+=step)line(this.at(c.slice(j-step,j-step+3)),this.at(c.slice(j,j+3)));
      }
      g.stroke();
    }
    const polys=[];
    const triangles=(points,faces,color)=>{
      const pts=[];
      for(let i=0;i<points.length;i+=3)pts.push(this.at([points[i],points[i+1],points[i+2]]));
      for(let j=0;j<faces.length;j+=3){
        const a=pts[faces[j]],b=pts[faces[j+1]],c=pts[faces[j+2]];
        if(Math.max(a[0],b[0],c[0])<0||Math.min(a[0],b[0],c[0])>this.w||
           Math.max(a[1],b[1],c[1])<0||Math.min(a[1],b[1],c[1])>this.h)continue;
        const p=sub(a,b),q=sub(c,b);
        const n=unit([p[1]*q[2]-p[2]*q[1],p[2]*q[0]-p[0]*q[2],p[0]*q[1]-p[1]*q[0]]);
        const k=.68+.48*Math.abs(dot(n,[.24,.67,.7]));
        polys.push([a[2]+b[2]+c[2],a,b,c,shade(color,k)]);
      }
    };
    if(this.kind==='mine'){
      if(this.layers.solid)for(const p of this.pieces)if(p.row.role!=='external')triangles(p.points,p.faces,p.row.airway_id===this.id?'#ffbd55':p.color);
    }else if(this.s<.7||this.drag.size>0){
      g.beginPath();g.lineWidth=Math.max(3,this.s*6);g.strokeStyle='#70a9bf';
      if(this.layers.surface!==false)for(const p of this.trace){const [x,y]=this.at(p);g.lineTo(x,y);}g.stroke();
    }else{
      for(const l of this.model.groups)if(this.layers[l.key])triangles(this.verts,l.faces,paint(l));
    }
    polys.sort((a,b)=>a[0]-b[0]);
    for(const [,a,b,c,fill] of polys){
      g.beginPath();line(a,b);g.lineTo(c[0],c[1]);g.closePath();g.fillStyle=g.strokeStyle=fill;g.lineWidth=.7;g.fill();g.stroke();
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
      const places=[[0,0],[0,-28],[0,42],[0,-56],[0,68],[-.7,-26],[.7,-26],[-.7,32],[.7,32]];
      const free=places.map(([dx,dy])=>[clamp(x+dx*w,6+w*.5,this.w-w*.5-6),y+dy]).find(fits);
      if(!free)return;
      [x,y]=free;
    }
    g.fillStyle=active?'#ffcb73':'#101d27d6';g.beginPath();g.roundRect(x-w*.5,y-10,w,20,5);g.fill();
    g.fillStyle=active?'#342411':'#e4f0f4';g.textAlign='center';g.textBaseline='middle';g.fillText(msg,x,y+.35);
  }
  drawMine(g){
    const nodes=new Map(),labels=[],reserved=[];
    g.lineCap='round';
    for(const p of this.pieces){
      const a=this.at(p.a),b=this.at(p.b),v=p.row,active=v.airway_id===this.id;
      const ext=v.role==='external';
      if(ext&&this.layers.external===false)continue;
      nodes.set(v.start_node,a);nodes.set(v.end_node,b);
      let dx=b[0]-a[0],dy=b[1]-a[1],size=Math.hypot(dx,dy);
      const m=mid(a,b),q=flow(v);
      if(ext){
        g.save();g.setLineDash([7,6]);g.lineWidth=active?4:2.5;g.strokeStyle=active?'#ffd391':p.color;
        g.beginPath();g.moveTo(...a.slice(0,2));g.lineTo(...b.slice(0,2));g.stroke();g.restore();
      }else if(this.layers.axis){
        g.strokeStyle=active?'#fff6be':'#dcf7f6aa';g.lineWidth=active?1.7:1.1;
        if(!this.layers.solid){g.strokeStyle=active?'#ffc76f':p.color;g.lineWidth=3;}
        g.beginPath();g.moveTo(...a.slice(0,2));g.lineTo(...b.slice(0,2));g.stroke();
      }
      // If the centre falls inside a symbol, offset along the displayed
      // segment, without changing either the flow direction or the model.
      const pos=v.control?.position;
      let at=.5;
      if(size>22&&Number.isFinite(pos)&&Math.abs(.5-pos)*size<24)at=pos<.5?pos+24/size:pos-24/size;
      if(this.layers.flow&&Math.abs(q)>.0001&&size>22&&Math.min(at,1-at)*size>10){
        const size0=q>0?1:-1,ex=dx/size*size0,ey=dy/size*size0;
        const x=a[0]+at*dx+ex*6,y=a[1]+at*dy+ey*6;
        if(active)reserved.push([x-10,y-10,x+10,y+10]);
        g.beginPath();g.moveTo(x,y);g.lineTo(x-ex*11-ey*4.4,y-ey*11+ex*4.4);
        g.lineTo(x-ex*8,y-ey*8);g.lineTo(x-ex*11+ey*4.4,y-ey*11-ex*4.4);g.closePath();
        g.fillStyle='#fffbea';g.fill();g.lineWidth=.8;g.strokeStyle='#16272b88';g.stroke();
      }
      if(active)labels.push([m[0],m[1]-Math.max(21,Math.min(45,this.s*v.height_m*.82)),(v.display_route||v.route)+(ext?'  ·  外部边界  ·  ':'  ·  ')+number(v.length_m,2)+' m',true]);
    }
    if(this.layers.nodes){
      const taken=[];
      for(const [k,p] of nodes){
        const [x,y]=p;if(x<-5||x>this.w+5||y<0||y>this.h)continue;
        g.beginPath();g.arc(x,y,this.w>390?3.4:2.6,0,tau);g.fillStyle='#f1fbff';g.fill();g.lineWidth=1.4;g.strokeStyle='#284455';g.stroke();
        if(this.w>320&&!taken.some(a=>Math.hypot(x-a[0],y-a[1])<24)){
          g.font=font(11);g.textAlign='left';g.textBaseline='bottom';g.lineWidth=3;
          g.strokeStyle='#112433ed';g.fillStyle='#eefaff';
          const text=String(k).slice(0,13);
          reserved.push([x-4,y-18,x+7+g.measureText(text).width,y+4]);
          g.strokeText(text,x+6,y-4);g.fillText(text,x+6,y-4);taken.push(p);
        }
      }
    }
    const keys={door:['门','#fbb13f'],stopping:['密','#ff8885'],regulator:['窗','#60c7ff'],curtain:['帘','#b595ff']};
    const shown=this.pieces.filter(p=>p.row.control).sort((a,b)=>
        Number(a.row.airway_id===this.id)-Number(b.row.airway_id===this.id));
    for(const p of shown){
      const c=p.row.control,active=p.row.airway_id===this.id;
      const [x,y]=this.at(sub(c.point_m,this.origin));
      if(x<0||x>this.w||y<0||y>this.h)continue;
      reserved.push([x-12,y-12,x+12,y+12]);
      const [key,color]=keys[c.kind];
      g.save();g.fillStyle=color;g.beginPath();g.roundRect(x-10,y-10,20,20,6);g.fill();
      g.strokeStyle=active?'#fff':'#0f2232';g.lineWidth=active?2.5:1.5;g.stroke();
      g.fillStyle='#112435';g.font=font(13);g.textAlign='center';g.textBaseline='middle';
      g.fillText(key,x,y+.5);g.restore();
    }
    for(const args of labels)this.chip(g,...args,reserved);
  }
  drawRoad(g){
    if(this.layers.trace){
      g.beginPath();for(const p of this.trace){const [x,y]=this.at(p);g.lineTo(x,y);}
      g.lineWidth=this.s<.7?1.8:1.25;g.strokeStyle='#f9f2c7';g.stroke();
    }
    if(this.layers.gaps){
      g.fillStyle='#ff8a65';g.beginPath();
      for(const j of this.gapIndices){
        const [x,y]=this.at(this.trace[j]);g.moveTo(x+2.7,y);g.arc(x,y,2.7,0,tau);
      }g.fill();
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
    const x=46,y=98;
    g.textBaseline='middle';g.textAlign='center';g.font=font(10);
    [[1,0,0,'E','#f29983'],[0,1,0,'N','#8ee2cd'],[0,0,1,'Z','#8dbfff']].forEach(a=>{
      const u=dot(a,this.right),v=dot(a,this.down);
      if(Math.hypot(u,v)<.15)return;
      g.beginPath();g.moveTo(x,y);g.lineTo(x+u*21,y+v*21);g.lineWidth=1.5;g.strokeStyle=a[4];g.stroke();
      g.fillStyle=a[4];g.fillText(a[3],x+u*30,y+v*30);
    });
  }
}
window.MineView={View,normalTurn,mountTurn,station,nearest,profile,getProfile,tint,paint,number,flow};
})();
