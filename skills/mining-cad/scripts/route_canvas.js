/* Ortho views in metres. The profile uses true horizontal station and labelled Z exaggeration. */
'use strict';
window.MineRouteCanvas=({canvas,graph,get,onPick,onChoose,onMove,onHint,onGuard,onMeter,onError})=>{
  const ctx=canvas.getContext('2d');
  const colors={ink:'#dbe7ea',soft:'#a5bfc9',line:'#637f89',teal:'#65ebcf',hot:'#ffcc79',ghost:'#edae64',edge:'#85bdf4',ext:'#c6a5ec'};
  const cuts=[[0,1],[0,2],[1,2],[-1,2]];
  const words=[['E','N'],['E','Z'],['N','Z'],['桩距','Z']];
  const axes=['东','北','高'];
  let w=0,h=0,cam=null,pointer=null,raf=0,disposed=false,scene=null;
  const ctl=new AbortController(),opt={signal:ctl.signal};
  const bind=(obj,evt,f,more={})=>obj.addEventListener(evt,f,{...opt,...more});
  const fmt=(v,n=2)=>String(+v.toFixed(n));
  const grade=g=>g===null?'竖直':(g>0?'+':'')+fmt(g,2)+'%';
  const rect=(x,y,a,b,r,fill,stroke='')=>{
    ctx.beginPath();ctx.roundRect(x,y,a,b,r);ctx.fillStyle=fill;ctx.fill();
    if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=1;ctx.stroke();}
  };
  const line=(a,b,color,width=1,dash=[])=>{
    ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...b);ctx.strokeStyle=color;ctx.lineWidth=width;
    ctx.setLineDash(dash);ctx.stroke();ctx.setLineDash([]);
  };
  const dot=(p,r,color,stroke='',width=1)=>{
    ctx.beginPath();ctx.arc(p[0],p[1],r,0,2*Math.PI);
    ctx.fillStyle=color;ctx.fill();if(stroke){ctx.lineWidth=width;ctx.strokeStyle=stroke;ctx.stroke();}
  };
  function text(t,x,y,fill,size=11,align='left',weight=400,max=Infinity){
    ctx.font=weight+' '+size+'px "Segoe UI","Microsoft YaHei UI",sans-serif';
    ctx.textAlign=align;ctx.textBaseline='middle';ctx.fillStyle=fill;
    if(Number.isFinite(max))ctx.fillText(t,x,y,max);else ctx.fillText(t,x,y);
  }
  function step(t){
    const unit=10**Math.floor(Math.log10(t));
    return unit*([1,2,5,10].find(x=>x*unit>=t)||10);
  }
  function point(n,view,path,axis){
    const a=view.pts.get(n),[u,v]=cuts[axis];
    return [u<0?path.stations.get(n):a[u],a[v]];
  }
  function fit(all=false){
    const {route,view,active,axis,factor}=get();
    if(!w||!h)return;
    const path=graph.path(route,view),profile=axis===3;
    const chosen=profile?route:all?[...view.pts.keys()]:[...new Set([...route,active])];
    const xy=chosen.map(n=>point(n,view,path,axis));
    const u=xy.map(s=>s[0]),v=xy.map(s=>s[1]);
    const minX=Math.min(...u),maxX=Math.max(...u),minY=Math.min(...v),maxY=Math.max(...v);
    const spread=Math.max(maxX-minX,maxY-minY);
    const fallback=spread<.01?40:Math.min(12,Math.max(.1,spread*.24));
    const sx=Math.max(fallback,maxX-minX),sy=Math.max(fallback*.25,maxY-minY);
    const zx=Math.max(55,w-(w<360?85:152))/sx,zy=Math.max(45,h-112)/sy;
    const mult=profile?factor:1;
    const zoom=Math.min(zx,zy/mult,2000);
    cam={x:minX+(maxX-minX)/2,y:minY+(maxY-minY)/2,k:Math.max(1e-7,zoom),mult};
    request();
  }
  function project(p){
    return [w/2+(p[0]-cam.x)*cam.k,h/2-(p[1]-cam.y)*cam.k*cam.mult];
  }
  function world(x,y){
    return [cam.x+(x-w/2)/cam.k,cam.y-(y-h/2)/(cam.k*cam.mult)];
  }
  function zoom(f,x=w/2,y=h/2){
    if(!cam||pointer)return;
    const p=world(x,y);
    cam.k=Math.min(5000,Math.max(1e-7,cam.k*f));
    cam.x=p[0]-(x-w/2)/cam.k;cam.y=p[1]+(y-h/2)/(cam.k*cam.mult);request();
  }
  function grid(axis){
    const tone=ctx.createLinearGradient(0,0,0,h);
    tone.addColorStop(0,'#102a34');tone.addColorStop(1,'#0b202b');
    ctx.fillStyle=tone;ctx.fillRect(0,0,w,h);
    const sizeX=step((w<430?82:98)/cam.k),sizeY=step(60/(cam.k*cam.mult));
    const corner=world(0,h),top=world(w,0),labels=words[axis];
    const decimals=s=>Math.max(0,Math.min(5,-Math.floor(Math.log10(s))));
    // Iterate by index so a small step on a large mine grid never stalls.
    for(const j of [0,1]){
      const s=j?sizeY:sizeX,base=Math.ceil(corner[j]*4/s);
      const count=Math.min(800,Math.ceil((top[j]-corner[j])*4/s)+1);
      for(let k=0;k<count;k++){
        const at=(base+k)*s/4;
        const major=(base+k)%4===0;
        const coord=project([at,at])[j];
        if(j)line([0,coord],[w,coord],major?'#25414b':'#193540',major ? .95 : .6);
        else line([coord,0],[coord,h],major?'#25414b':'#193540',major?.95:.6);
        if(major){
          const t=fmt(at,decimals(s));
          if(j&&coord>28&&coord<h-28)text(t,8,coord-8,'#91acb5',10);
          if(!j&&coord>40&&coord<w-40)text(t,coord,h-14,'#91acb5',10,'center');
        }
      }
    }
    text(labels[1]+' ↑',9,15,colors.soft,11,'left',600);
    text(labels[0]+' →',w-8,h-14,colors.soft,11,'right',600);
    const d=step(45/cam.k),b=d*cam.k;
    line([w-14-b,18],[w-14,18],colors.soft,1.5);
    for(const x of [w-14,w-14-b])line([x,15],[x,21],colors.soft);
    text(fmt(d,6)+' m',w-14-b-6,18,colors.soft,10,'right',500);
  }
  function render(){
    raf=0;if(!w||!h||disposed)return;
    if(!cam)fit();if(!cam)return;
    const {view:fixed,route,active,axis}=get();
    const view=pointer?.preview||fixed;
    const stats=graph.list(view),path=graph.path(route,view),origin=graph.from([]),initial=graph.path(route,origin);
    const inRoute=new Set(path.legs.map(x=>x.id)),focus=new Set(route);
    const profile=axis===3,marks=new Map(),old=new Map(),activeNeighbors=new Set();
    for(const r of graph.refs.get(active))activeNeighbors.add(r.other);
    const eligible=profile?route:view.pts.keys();
    for(const n of eligible){
      marks.set(n,project(point(n,view,path,axis)));
      old.set(n,project(point(n,origin,initial,axis)));
    }
    scene={marks,path,profile,axis};
    ctx.save();ctx.lineJoin=ctx.lineCap='round';
    grid(axis);
    const visible=([x,y])=>x>-15&&x<w+15&&y>-10&&y<h+10;
    function draw(id,r,main){
      if(profile&&!main)return;
      const a=marks.get(r.start_node),b=marks.get(r.end_node);
      const isNear=r.start_node===active||r.end_node===active;
      const ext=graph.outside.has(id),changed=stats.affected.has(id);
      const c=ext?colors.ext:changed&&!main?colors.hot:main?colors.teal:isNear?colors.edge:colors.line;
      if(!main&&!isNear&&!changed)ctx.globalAlpha=.52;
      if(main||changed){
        const wh=view.dim.get(id)||[r.width_m,r.height_m];
        const span=axis===0?wh[0]:wh[1];
        ctx.globalAlpha=.14;
        line(a,b,c,Math.max(6,Math.min(22,span*cam.k)));
        ctx.globalAlpha=1;
      }
      line(a,b,c,main?3.1:changed||isNear?2:1.3,ext?[5,5]:[]);
      ctx.globalAlpha=1;
    }
    if(!profile)for(const [id,r] of graph.edges)if(!inRoute.has(id))draw(id,r,false);
    for(const leg of path.legs)draw(leg.id,graph.edges.get(leg.id),true);
    for(const id of stats.affected){
      const r=graph.edges.get(id);
      if(profile&&!inRoute.has(id))continue;
      const a=old.get(r.start_node),b=old.get(r.end_node);
      const pa=marks.get(r.start_node),pb=marks.get(r.end_node);
      if(!a||!b||Math.max(Math.hypot(a[0]-pa[0],a[1]-pa[1]),Math.hypot(b[0]-pb[0],b[1]-pb[1]))<.4)continue;
      line(a,b,colors.ghost,1.6,[6,5]);
    }
    for(const n of stats.changed){
      if(!marks.has(n))continue;
      const p=marks.get(n),o=old.get(n);
      line(o,p,colors.hot,1.1,[2,3]);dot(o,4,'#102630',colors.hot,1.5);
    }
    for(const leg of path.legs){
      const a=marks.get(leg.a),b=marks.get(leg.b),dx=b[0]-a[0],dy=b[1]-a[1],dist=Math.hypot(dx,dy);
      if(!dist||dist<58)continue;
      const x=(a[0]+b[0])/2,y=(a[1]+b[1])/2;
      ctx.save();ctx.translate(x,y);ctx.rotate(Math.atan2(dy,dx));
      line([-6,-4],[1,0],colors.teal,2);line([-6,4],[1,0],colors.teal,2);ctx.restore();
      if(dist>96&&visible([x,y])){
        const label=graph.idName(leg.id)+(dist>180?'  '+grade(leg.grade):'');
        const k=Math.abs(dx)>Math.abs(dy),lx=x+(k?0:49),ly=y-(k?16:0);
        const wide=dist>180?94:43;
        if(lx-wide/2>2&&lx+wide/2<w-2&&ly>15&&ly<h-22){
          rect(lx-wide/2,ly-10,wide,20,5,'#12353b');text(label,lx,ly,'#a6f6e4',11,'center',600);
        }
      }
    }
    for(const [n,p] of marks){
      if(n===active||!visible(p))continue;
      const main=focus.has(n);
      dot(p,main?5:activeNeighbors.has(n)?4:2.6,stats.changed.includes(n)?colors.hot:main?colors.teal:activeNeighbors.has(n)?colors.edge:'#65828c','#102630',1.45);
    }
    const used=[];
    function label(n,isActive){
      const p=marks.get(n);if(!p||!visible(p))return;
      const x=p[0],y=p[1];
      const value=n.length>18?n.slice(0,17)+'…':n;
      const title=isActive?value+'  ·  '+fmt(view.pts.get(n)[2],3)+' m':value;
      ctx.font=(isActive?600:500)+' 12px "Segoe UI","Microsoft YaHei UI",sans-serif';
      const width=Math.min(w-12,Math.ceil(ctx.measureText(title).width)+16,isActive?193:122),ht=isActive?24:21;
      const xx=Math.max(4,Math.min(w-width-4,x-width/2));
      for(const yy of [y-ht-13,y+13]){
        if(yy<2||yy+ht>h-4)continue;
        if(used.some(([a,b,c,d])=>xx<c+3&&xx+width>a-3&&yy<d+2&&yy+ht>b-2))continue;
        used.push([xx,yy,xx+width,yy+ht]);
        rect(xx,yy,width,ht,5,isActive?'#f6ca84':'#132f39',isActive?'':'#32505b');
        text(title,xx+width/2,yy+ht/2,isActive?'#172f37':'#d6e4e8',isActive?12:11,'center',600,width-9);
        return;
      }
    }
    const p=marks.get(active);
    if(p&&visible(p)){
      dot(p,14,'#efb86f32',colors.hot,1);
      dot(p,6.8,colors.hot,'#102630',2);
      label(active,true);
    }
    for(const n of route)if(n!==active)label(n,false);
    for(const n of activeNeighbors)if(!focus.has(n)&&n!==active)label(n,false);
    ctx.restore();
    onMeter(path,view,stats);
  }
  function request(){if(!raf&&!disposed)raf=requestAnimationFrame(render);}
  function measure(){
    if(disposed)return;
    const r=canvas.getBoundingClientRect();
    if(!r.width||!r.height)return;
    const initial=w===0||!cam;
    const pixel=Math.min(3,window.devicePixelRatio||1);
    const prev=[w,h];w=r.width;h=r.height;
    canvas.width=Math.ceil(w*pixel);canvas.height=Math.ceil(h*pixel);
    ctx.setTransform(canvas.width/w,0,0,canvas.height/h,0,0);
    if(initial)fit();else if(prev[0]&&prev[1])cam.k*=Math.min(w/prev[0],h/prev[1]);
    request();
  }
  function near(x,y,rad=11){
    if(!scene)return [];
    return Array.from(scene.marks,([n,p])=>({n,d:Math.hypot(p[0]-x,p[1]-y)}))
      .filter(t=>t.d<=rad).sort((a,b)=>a.d-b.d).map(t=>t.n);
  }
  function onLine(x,y){
    const results=[];
    for(const [id,r] of graph.edges){
      if(scene.profile&&!scene.path.legs.some(l=>l.id===id))continue;
      const a=scene.marks.get(r.start_node),b=scene.marks.get(r.end_node);
      if(!a||!b)continue;
      const dx=b[0]-a[0],dy=b[1]-a[1],d=dx*dx+dy*dy;
      if(d<4)continue;
      const s=((x-a[0])*dx+(y-a[1])*dy)/d;
      if(s<=0||s>=1)continue;
      const dist=Math.hypot(x-a[0]-s*dx,y-a[1]-s*dy);
      if(dist<=6)results.push({id,dist});
    }
    return results.sort((a,b)=>a.dist-b.dist).map(t=>t.id);
  }
  function xy(e){const r=canvas.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top];}
  function stop(){
    const pid=pointer?.id;pointer=null;canvas.style.cursor='grab';
    if(pid!=null&&canvas.hasPointerCapture(pid))canvas.releasePointerCapture(pid);
    request();
  }
  function safe(fn){return e=>{try{fn(e);}catch(err){stop();onError(err);}};}
  function down(e){
    if(pointer||!scene||!cam||e.button>1)return;
    const [x,y]=xy(e),st=get();
    const hits=e.button===0?near(x,y,e.pointerType==='touch'?17:11):[];
    const onNode=hits.includes(st.active);
    const canDrag=onNode&&(hits.length===1||st.resolved===st.active)&&graph.allowed(st.active);
    pointer={x,y,id:e.pointerId,cam:{...cam},hits,drag:canDrag,button:e.button,base:st.view,
             group:st.bulk&&st.route.includes(st.active)?[...st.route]:[st.active],moved:false};
    canvas.focus({preventScroll:true});canvas.setPointerCapture(e.pointerId);
    canvas.style.cursor=canDrag?'move':'grabbing';
    e.preventDefault();
  }
  function pointerMove(e){
    const p=pointer,[x,y]=xy(e),st=get();
    if(!p){
      const hits=near(x,y);
      canvas.style.cursor=hits.includes(st.active)&&graph.allowed(st.active)?'move':hits.length?'pointer':'grab';
      return;
    }
    if(p.id!==e.pointerId)return;
    const dx=x-p.x,dy=y-p.y;
    if(!p.moved&&Math.hypot(dx,dy)<3)return;
    if(!p.moved&&p.drag)onGuard();
    p.moved=true;
    if(p.drag){
      const [a,b]=cuts[st.axis],delta=[0,0,0],unit=st.step;
      const scale=x=>unit?+(Math.sign(x)*Math.round(Math.abs(x)/unit)*unit).toFixed(6):+x.toFixed(5);
      if(a!==-1&&(!e.shiftKey||Math.abs(dx)>=Math.abs(dy)))delta[a]=scale(dx/p.cam.k);
      if(a===-1||!e.shiftKey||Math.abs(dy)>Math.abs(dx))delta[b]=scale(-dy/p.cam.k/p.cam.mult);
      p.preview=graph.move(p.base,p.group,delta);
      graph.list(p.preview);
      onHint(p.group.length+' 个节点　'+delta.map((d,j)=>axes[j]+' '+(d>0?'+':'')+fmt(d,5)).join('　')+' m');
    }else if(!p.hits.length){
      cam.x=p.cam.x-dx/cam.k;cam.y=p.cam.y+dy/(cam.k*cam.mult);
    }
    request();e.preventDefault();
  }
  function up(e){
    if(!pointer||e.pointerId!==pointer.id)return;
    pointerMove(e);
    const p=pointer;stop();
    if(p.preview)return onMove(p.preview);
    if(p.hits.length&&(!p.moved||!p.drag))return onPick(p.hits,e.shiftKey);
    if(!p.moved&&!p.button){const ids=onLine(p.x,p.y);if(ids.length)onChoose(ids);}
  }
  function key(e){
    if(e.key==='Escape'&&pointer){
      e.preventDefault();e.stopPropagation();stop();onHint('已取消本次拖动。');return;
    }
    if(pointer||e.ctrlKey||e.altKey||e.metaKey)return;
    const dir={ArrowUp:[1,1],ArrowDown:[1,-1],ArrowLeft:[0,-1],ArrowRight:[0,1]}[e.key];
    if(!dir)return;
    e.preventDefault();onGuard();
    const st=get(),ax=cuts[st.axis][dir[0]],d=[0,0,0];
    if(ax<0)return onHint('纵断面只调整高程，请使用上下方向键。');
    d[ax]=dir[1]*(st.step||.01)*(e.shiftKey?10:1);
    onMove(graph.move(st.view,st.bulk&&st.route.includes(st.active)?st.route:[st.active],d));
  }
  bind(canvas,'pointerdown',safe(down));bind(canvas,'pointermove',safe(pointerMove));
  bind(canvas,'pointerup',safe(up));
  for(const mode of ['pointercancel','lostpointercapture'])bind(canvas,mode,e=>{
    if(pointer?.id===e.pointerId){stop();onHint('已取消本次拖动。');}
  });
  bind(window,'blur',()=>{if(pointer)stop();});
  bind(canvas,'keydown',safe(key));
  bind(canvas,'wheel',e=>{
    if(e.ctrlKey||e.metaKey)return;
    e.preventDefault();
    zoom(Math.exp(Math.max(-.55,Math.min(.55,-e.deltaY*(e.deltaMode ? .03 : .00165)))),...xy(e));
  },{passive:false});
  const watcher=new ResizeObserver(measure);watcher.observe(canvas);measure();
  return {request,fit,zoom,dragging:()=>!!pointer,
          dispose:()=>{disposed=true;ctl.abort();watcher.disconnect();stop();cancelAnimationFrame(raf);}};
};
