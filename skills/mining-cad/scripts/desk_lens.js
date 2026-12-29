/* Hold X over the whole model for a local, temporary view into the geology.
   The alternate pass has no saved layer or material changes. */
(()=>{
'use strict';
const clamp=(x,lo,hi)=>Math.max(lo,Math.min(x,hi));
function radius(w,h,value){
  const max=Math.max(16,Math.min(w*.45,h*.45,290));
  return clamp(value,Math.min(50,max*.6),max);
}
function place(w,h,x,y,r,tw,th,blocks){
  let best=null;
  for(const [i,[dx,dy]] of [[0,-1],[0,1],[1,0],[-1,0],[1,-1],[-1,-1],[1,1],[-1,1]].entries()){
    const d=(r+9)/Math.hypot(dx,dy);
    const left=clamp(x+dx*d+tw*(dx-1)*.5,4,w-tw-4),top=clamp(y+dy*d+th*(dy-1)*.5,4,h-th-4);
    const right=left+tw,bottom=top+th;
    const room=Math.hypot(x-clamp(x,left,right),y-clamp(y,top,bottom));
    if(room<Math.min(20,r*.65))continue;
    const cover=blocks.reduce((area,[l,t,u,v])=>area+Math.max(0,Math.min(u,right)-Math.max(left,l))*Math.max(0,Math.min(v,bottom)-Math.max(top,t)),0);
    const cost=cover*4+Math.max(0,r+5-room)+i*.01;
    if(!best||cost<best.cost)best={left,top,cost};
  }
  return best;
}
function capture(scene,mask,g){
  const w=scene.w,h=scene.h;
  g.fillStyle='#122d3d';g.fillRect(0,0,w,h);
  if(scene.gpu&&!scene.lost){
    const original=[];
    try{
      for(const key of mask)for(const obj of scene.layerObjects[key]||[]){
        original.push([obj,obj.visible]);obj.visible=false;
      }
      scene.gpu.render(scene.scene,scene.camera);
      g.drawImage(scene.canvas,0,0,w,h);
    }finally{
      for(const [obj,visible] of original)obj.visible=visible;
      scene.gpu.render(scene.scene,scene.camera);
    }
  }else scene.fallback(g,mask);
  scene.ink(g,mask);
}
function matches(scene,mask,x,y){
  const hits=scene.hits(x,y,mask);
  return hits.filter(it=>it.roadway);
}
function caption(item,selected,chosen=null,compact=false){
  const brief=o=>String(o.displayName||o.meta?.id||o.layer).split(' · ')[0];
  const prior=chosen?.roadway&&!selected?' · 已选 '+brief(chosen):'';
  if(!item)return (compact?'对准巷道':'局部透视 · 对准巷道')+prior;
  const name=(selected?'已选 ':'指向 ')+brief(item);
  if(prior||compact||selected)return name+prior;
  const lo=item.world.lo[2].toFixed(2),hi=item.world.hi[2].toFixed(2);
  return name+' · 标高 '+(lo===hi?lo:lo+' ～ '+hi)+' m';
}
function allow(e){
  return !e.defaultPrevented&&!e.isComposing&&!e.repeat&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&
    e.key?.toLowerCase()==='x'&&!e.composedPath().some(t=>t.isContentEditable||t.matches?.('input,textarea,select,[role="textbox"],dialog[open]'));
}
function mount(scene,veil,toggle){
  const host=scene.el,c=scene.canvas,panel=host.parentElement;
  if(!veil||!scene.model.layers.some(r=>r.airwayIds?.length))return;
  const controller=new AbortController();
  const listen=(node,type,fn,opts={})=>node.addEventListener(type,fn,{...opts,signal:controller.signal});
  const mask=new Set(veil);
  // Project geology linework can also cross the point under the cursor.
  for(const row of scene.model.layers)if(row.module==='geology')mask.add(row.layer);
  const back=document.createElement('canvas'),front=document.createElement('canvas'),label=document.createElement('span');
  const hint=document.createElement('span');
  hint.className='bm-lens-hint';hint.textContent='单击选中 · 滚轮调范围 · 松开 X 还原';
  front.className='bm-lens';label.className='bm-lens-note';
  front.setAttribute('aria-hidden','true');label.setAttribute('aria-hidden','true');
  let active=false,hover=false,x=0,y=0,requested=0,r=105,down=null,blocks=[],px=1;
  const valid=()=>!toggle.disabled&&!scene.xray&&!scene.cutPeek&&!scene.drag.size&&host.isConnected&&host.clientWidth>0&&host.clientHeight>0&&
    !document.querySelector('dialog[open]')&&scene.model.layers.some(l=>l.airwayIds?.length&&scene.canPick(l.layer));
  function off(){
    if(!active)return;
    active=false;down=null;
    cancelAnimationFrame(requested);requested=0;
    front.remove();label.remove();hint.remove();delete host.dataset.lens;
    scene.draw();
    back.width=front.width=0;
  }
  const point=e=>{
    const b=c.getBoundingClientRect();
    x=(e.clientX-b.left)*scene.w/(b.width||1);y=(e.clientY-b.top)*scene.h/(b.height||1);
    hover=x>=0&&x<scene.w&&y>=0&&y<scene.h&&e.pointerType!=='touch';
  };
  function render(){
    requested=0;
    if(!active||!back.width||!back.height)return;
    if(!valid())return off();
    const {w,h}=scene;
    r=radius(w,h,r);
    // Only redraw the small patch around the cursor as the pointer moves.
    const size=2*(r+4),left=x-r-4,top=y-r-4,side=Math.ceil(size*px);
    if(front.width!==side||front.height!==side)front.width=front.height=side;
    front.style.width=front.style.height=size+'px';
    front.style.transform='translate('+left+'px,'+top+'px)';
    const g=front.getContext('2d'),ratio=side/size;
    g.setTransform(ratio,0,0,ratio,-left*ratio,-top*ratio);g.clearRect(left,top,size,size);
    const item=matches(scene,mask,x,y)[0],selected=!!item&&item===scene.chosen;
    g.save();
    g.beginPath();g.arc(x,y,r,0,Math.PI*2);g.clip();
    g.drawImage(back,0,0,w,h);
    if(scene.chosen?.roadway)scene.outline(g,scene.chosen,false,'#ffcc75');
    if(item&&!selected)scene.outline(g,item,false,'#9cffea');
    g.restore();
    g.beginPath();g.arc(x,y,r,0,Math.PI*2);
    g.strokeStyle='#071c2b';g.lineWidth=5;g.stroke();
    g.lineWidth=2;g.strokeStyle=item?'#8bffe2':'#a6cada';g.stroke();
    g.beginPath();
    for(const [a,b] of [[0,1],[1,0],[0,-1],[-1,0]]){
      g.moveTo(x+a*4,y+b*4);g.lineTo(x+a*10,y+b*10);
    }
    g.lineWidth=3;g.strokeStyle='#0e1f2b';g.stroke();g.strokeStyle='#f8ffff';g.lineWidth=1.3;g.stroke();
    if(item){g.fillStyle='#fff';g.beginPath();g.arc(x,y,1.6,0,Math.PI*2);g.fill();}
    label.dataset.hit=item?'true':'false';
    const text=caption(item,selected,scene.chosen,w<460||h<270);
    label.dataset.selected=selected?'true':'false';
    if(text!==label.textContent)label.textContent=text;
    const pos=place(w,h,x,y,r,label.offsetWidth,label.offsetHeight,blocks);
    label.style.visibility=pos?'visible':'hidden';
    if(pos)label.style.transform='translate('+pos.left+'px,'+pos.top+'px)';
  }
  const paint=()=>{if(active&&!requested)requested=requestAnimationFrame(render);};
  function redraw(){
    if(!active)return;
    if(!valid()||x>=scene.w||y>=scene.h)return off();
    px=Math.min(1.75,devicePixelRatio||1);
    back.width=Math.round(scene.w*px);back.height=Math.round(scene.h*px);
    const g=back.getContext('2d');
    g.setTransform(px,0,0,px,0,0);
    try{capture(scene,mask,g);}catch{off();return;}
    const canvas=c.getBoundingClientRect();
    const objects=Array.from(panel.querySelectorAll('.bundleTop,#bundleAngleBox,#reportScale,.bm-lens-hint,#cutRail,#cutTools,[data-view-turn]'));
    const boxes=objects.filter(b=>b.offsetWidth).map(b=>b.getBoundingClientRect());
    const drawer=scene.cad?.obstruction?.();if(drawer)boxes.push(drawer);
    blocks=boxes.map(q=>{
      return [q.left-canvas.left-4,q.top-canvas.top-4,q.right-canvas.left+4,q.bottom-canvas.top+4];
    });
    paint();
  }
  const consume=e=>{e.preventDefault();e.stopImmediatePropagation();};
  function keydown(e){
    if(active&&e.key==='Escape'){consume(e);off();return;}
    if(active&&(e.key==='Tab'||e.ctrlKey||e.metaKey||e.altKey)){off();return;}
    if(active||!allow(e)||!valid())return;
    if(!hover){
      if(document.activeElement!==panel)return;
      x=scene.w/2;y=scene.h/2;
    }
    consume(e);active=true;host.dataset.lens='on';
    back.width=0;label.style.visibility='hidden';host.append(front,label,hint);scene.draw();
  }
  listen(window,'keydown',keydown,{capture:true});
  listen(window,'keyup',e=>{if(e.key?.toLowerCase()==='x'||e.code==='KeyX')off();},{capture:true});
  listen(window,'blur',()=>{hover=false;off();});
  listen(document,'visibilitychange',()=>{if(document.hidden){hover=false;off();}});
  listen(document,'focusin',e=>{if(active&&e.target!==panel)off();},{capture:true});
  listen(c,'pointerenter',point);
  listen(c,'pointermove',e=>{
    point(e);
    if(!active)return;
    if(!hover)return off();
    if(down&&Math.hypot(x-down.x,y-down.y)>5)down=null;
    paint();
  });
  for(const name of ['pointercancel','pointerleave'])listen(c,name,()=>{hover=false;off();});
  const opts={capture:true,passive:false};
  listen(c,'wheel',e=>{
    if(!active)return;
    consume(e);point(e);down=null;
    r=radius(scene.w,scene.h,r*Math.exp(-clamp(e.deltaY*(e.deltaMode?16:1),-140,140)*.0025));paint();
  },opts);
  listen(c,'pointerdown',e=>{
    if(!active)return;
    consume(e);point(e);
    if(e.button!==0||!hover)return off();
    down={id:e.pointerId,x,y};paint();
  },opts);
  listen(c,'pointerup',e=>{
    if(!active)return;
    consume(e);point(e);
    const press=down;down=null;
    if(!valid()||!press||press.id!==e.pointerId||Math.hypot(x-press.x,y-press.y)>5)return;
    const hits=matches(scene,mask,x,y);
    if(hits.length)scene.select(hits[0],hits,true);
    paint();
  },opts);
  listen(c,'dblclick',e=>{if(active)consume(e);},opts);
  return {get active(){return active;},off,redraw,dispose(){off();controller.abort();}};
}
window.MineLens={mount,radius,place,allow,caption,capture,matches};
})();
