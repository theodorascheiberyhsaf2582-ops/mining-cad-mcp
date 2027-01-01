function createViewer(sheet,stage,shapes,onPick,onHover,onZoom){
 const NS="http://www.w3.org/2000/svg";
 const svg=(tag,attrs)=>{
  const node=document.createElementNS(NS,tag);
  for(const [k,v] of Object.entries(attrs))if(v!=null)node.setAttribute(k,String(v));
  return node;
 };
 const paper=svg("rect",{width:420,height:297,fill:"#fff"});
 const hall=svg("g",{"pointer-events":"none",opacity:.40});
 const ink=svg("g",{"pointer-events":"none"});
 const hits=svg("g",{"aria-hidden":"true"});
 sheet.replaceChildren(paper,hall,ink,hits);
 sheet.setAttributeNS("http://www.w3.org/XML/1998/namespace","xml:space","preserve");
 let parts=[],gray=false,choice="",camera={x:210,y:148.5,z:1},grab=null;
 function resize(){
  const w=Math.max(1,stage.clientWidth-(stage.clientWidth<510?20:44));
  const h=Math.max(1,stage.clientHeight-36);
  const width=Math.min(w,h*420/297);
  sheet.style.width=width+"px";sheet.style.height=(width*297/420)+"px";
 }
 new ResizeObserver(resize).observe(stage);
 function convert(ev){
  const mx=sheet.getScreenCTM();
  if(!mx)return null;
  return new DOMPoint(ev.clientX,ev.clientY).matrixTransform(mx.inverse());
 }
 function frame(x=210,y=148.5,z=1){
  z=Math.max(1,Math.min(10,z));
  const w=420/z,h=297/z;
  x=Math.max(w/2,Math.min(420-w/2,x));
  y=Math.max(h/2,Math.min(297-h/2,y));
  camera={x,y,z};
  sheet.setAttribute("viewBox",[x-w/2,y-h/2,w,h].join(" "));
  sheet.classList.toggle("zoomed",z>1);
  onZoom(z);
 }
 function zoom(f,p){
  const c=camera,z=Math.max(1,Math.min(10,c.z*f)),at=p||c;
  frame(at.x+(c.x-at.x)*c.z/z,at.y+(c.y-at.y)*c.z/z,z);
 }
 function nodeFor(o){
  if(o.type==="path"){
   const node=svg(o.closed?"polygon":"polyline",{points:o.xy.map(a=>a.join(",")).join(" ")});
   if(o.dash?.length)node.setAttribute("stroke-dasharray",o.dash.join(" "));
   return node;
  }
  if(o.type==="circle"){
   const shape=shapes[o.symbol];
   return !shape?svg("circle",{cx:o.x,cy:o.y,r:o.radius}):
     svg("polygon",{points:shape.map(([a,b])=>(o.x+a*o.radius)+","+(o.y+b*o.radius)).join(" ")});
  }
  const text=svg("text",{x:o.x,y:o.y,"text-anchor":o.align||"start","font-size":o.size,
   "font-weight":o.bold?700:400,textLength:o.textLength,lengthAdjust:"spacingAndGlyphs"});
  text.textContent=o.value;return text;
 }
 function load(card){
  grab=null;choice="";hall.replaceChildren();ink.replaceChildren();hits.replaceChildren();
  sheet.setAttribute("aria-label",card.title+"虚构示例。可在对象列表选择同一图元。");
  const paint=document.createDocumentFragment(),areas=document.createDocumentFragment();
  parts=card.ops.map(o=>{
   const n=nodeFor(o);paint.append(n);
   if(o.target){
    const b=n.cloneNode(true);
    b.removeAttribute("stroke-dasharray");
    b.dataset.ref=o.target;
    b.setAttribute("stroke","transparent");
    b.setAttribute("stroke-width",o.type==="text"?2:8);
    b.setAttribute("vector-effect","non-scaling-stroke");
    b.setAttribute("fill",o.fill||o.type!=="path"?"transparent":"none");
    b.setAttribute("pointer-events",o.type==="text"?"bounding-box":"painted");
    areas.append(b);
   }
   return {o,n};
  });
  ink.append(paint);hits.append(areas);
  shade(gray);frame();resize();
 }
 function shade(flag){
  gray=flag;
  for(const {o,n} of parts){
   const c=gray?(o.gray??o.color):o.color;
   const f=gray?(o.grayFill??o.fill):o.fill;
   if(o.type==="text")n.setAttribute("fill",c||"none");
   else{
    n.setAttribute("fill",f||"none");
    n.setAttribute("stroke",c||"none");
    n.setAttribute("stroke-width",o.width??0);
   }
  }
 }
 function pick(id){
  choice=id;
  hall.replaceChildren();
  let count=0;
  for(const {o,n} of parts){
   const focus=choice===o.target&&!!choice;
   n.style.opacity=!choice||focus?"1":".4";
   if(!focus)continue;
   count++;
   const halo=n.cloneNode(true);
   halo.removeAttribute("stroke-dasharray");
   halo.setAttribute("stroke","#0ccdb1");
   halo.setAttribute("fill","none");
   halo.setAttribute("stroke-width",(o.width||0)+(o.type==="text"?1:1.9));
   hall.append(halo);
  }
  return count;
 }
 function fit(){
  if(!choice||!hall.childElementCount){frame();return;}
  const r=hall.getBBox();
  frame(r.x+r.width/2,r.y+r.height/2,Math.min(420/(r.width+18),297/(r.height+18))*.91);
 }
 function under(ev){
  const list=document.elementsFromPoint(ev.clientX,ev.clientY);
  const out=new Set();
  for(const n of list)if(n.parentNode===hits&&n.dataset.ref)out.add(n.dataset.ref);
  return [...out];
 }
 sheet.addEventListener("pointerdown",e=>{
  if(e.button!==0||!e.isPrimary)return;
  const a=convert(e);
  if(!a)return;
  grab={x:e.clientX,y:e.clientY,id:e.pointerId,a,drag:false,values:under(e)};
  sheet.setPointerCapture(e.pointerId);
 });
 sheet.addEventListener("pointermove",e=>{
  if(!grab){if(e.pointerType!=="touch")onHover(e.target.dataset.ref||"");return;}
  if(e.pointerId!==grab.id)return;
  if(Math.hypot(e.clientX-grab.x,e.clientY-grab.y)>5)grab.drag=true;
  if(grab.drag&&camera.z>1){
   const p=convert(e);
   if(p)frame(camera.x+grab.a.x-p.x,camera.y+grab.a.y-p.y,camera.z);
  }
 });
 function reset(){grab=null;onHover("");}
 sheet.addEventListener("pointerup",e=>{
  if(grab?.id!==e.pointerId)return;
  const hit=grab;
  reset();
  if(hit.drag||Math.hypot(e.clientX-hit.x,e.clientY-hit.y)>5)return;
  const ids=hit.values;
  if(ids.length)onPick(ids[(ids.indexOf(choice)+1)%ids.length]);
 });
 sheet.addEventListener("pointercancel",reset);
 sheet.addEventListener("lostpointercapture",reset);
 sheet.addEventListener("pointerleave",()=>onHover(""));
 sheet.addEventListener("wheel",e=>{
  if(e.ctrlKey||e.metaKey||!e.deltaY||matchMedia("(pointer:coarse)").matches)return;
  if(e.deltaY>0&&camera.z===1||e.deltaY<0&&camera.z===10)return;
  e.preventDefault();zoom(e.deltaY<0?1.2:1/1.2,convert(e));
 },{passive:false});
 return {load,shade,pick,fit,reset:()=>frame(),zoom:f=>zoom(f),size:()=>camera.z};
}
