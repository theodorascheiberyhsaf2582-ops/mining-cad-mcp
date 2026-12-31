'use strict';
/* A temporary position handle. Nothing here applies a facility or writes a file. */
window.MineFacilityMap=function({$,view,read}){
  const {point,project}=window.MineStation;
  const pin=$('vcPin'),text=$('vcPinText'),track=$('vcTrack'),field=$('vcPosition');
  const kinds={door:['风门','门','#ffbb4f'],stopping:['密闭','密','#ff9c94'],
    regulator:['调节风窗','窗','#67cbff'],curtain:['风帘','帘','#cea9ff']};
  const overlaps=(a,b)=>a[0]<b[2]&&a[2]>b[0]&&a[1]<b[3]&&a[3]>b[1];
  const meter=n=>Number(n.toFixed(3))+' m';
  const put=(node,value)=>{if(node.textContent!==value)node.textContent=value;};
  let drag=null;
  function hide(){
    pin.hidden=text.hidden=true;
    delete pin.dataset.path;
  }
  function abort(){
    const d=drag;if(!d)return;
    drag=null;delete pin.dataset.drag;
    if(pin.hasPointerCapture?.(d.pointer))pin.releasePointerCapture(d.pointer);
    view.draw();
  }
  const doorType=()=>$('vcKind').value==='door'?$('vcDoorType').value:'';
  function good(d,s){
    return !!s?.enabled&&d.head===s.head&&d.id===s.row.airway_id&&d.before===field.value&&
      d.kind===$('vcKind').value&&d.type===doorType();
  }
  function axes(row){
    return [row.start_m,row.end_m].map(x=>view.at(x.map((v,i)=>v-view.origin[i])).slice(0,2));
  }
  function canDrag(s){
    return s?.enabled&&!view.cad?.locked('v'+s.row.airway_id)&&!view.cad?.hidden('v'+s.row.airway_id);
  }
  function reserve(blocked){
    const s=read();
    if(drag&&(!good(drag,s)||!canDrag(s)))abort();
    if(!s){hide();return [];}
    const r=s.row,id='v'+r.airway_id,[a,b]=axes(r);
    const value=drag?.value??field.valueAsNumber,xyz=point(r,value);
    const dist=Math.hypot(...r.end_m.map((x,i)=>x-r.start_m[i]));
    const kind=$('vcKind').value,type=doorType();
    const [name,symbol,color]=kinds[kind]||kinds.door;
    const label=kind==='door'?window.MineView.doorName(type):name;
    const update=value=>put($('vcMapTip'),value);
    $('vcStation').dataset.note=String(!!drag);
    const unavailable=msg=>{hide();$('vcStation').dataset.note='true';update(msg);return [];};
    const from=xyz?value*dist/100:0;
    track.disabled=!s.enabled||!!drag;
    if(xyz&&!track.matches(':active'))track.value=String(value);
    track.setAttribute('aria-valuetext',xyz?value+'%，距 '+r.start_node+' '+meter(from):'请填写有效位置');
    put($('vcFrom'),r.start_node+'　'+(xyz?meter(from):'—'));
    put($('vcTo'),(xyz?meter(dist-from):'—')+'　'+r.end_node);
    put($('vcPoint'),xyz?'东 '+Number(xyz[0].toFixed(4))+'　北 '+Number(xyz[1].toFixed(4))+'　高 '+Number(xyz[2].toFixed(4))+' m':'位置应在起点和终点之间');
    $('vcStation').dataset.invalid=String(!xyz);
    if(!xyz)return unavailable('请输入大于 0、小于 100 的百分数。');
    if(view.shade?.mode==='impact')return unavailable('风量对照中，退出对照后可拖动设施。');
    if(!s.enabled)return unavailable(s.note||'当前不能修改位置。');
    if(view.cad?.hidden(id))return unavailable('所选风路已隐藏，恢复显示后可在图上定位。');
    if(view.cad?.locked(id))return unavailable('所选风路已锁定，解锁后可拖动图上标记。');
    if(Math.hypot(a[0]-b[0],a[1]-b[1])<36)return unavailable('投影过短，点「定位」放大或切换视角。');
    const [x,y]=a.map((v,i)=>v+(b[i]-v)*value/100);
    const rect=[x-15,y-15,x+15,y+15];
    if(!drag&&(x<15||y<15||x>view.w-15||y>view.h-15||blocked.some(b=>overlaps(rect,b))))
      return unavailable('标记在视野外或被遮挡，点「定位」或平移视图。');
    const existing=r.control?.kind===kind&&Math.abs(r.control.position*100-value)<1e-9&&
      (kind!=='door'||(r.control.door_type??'unknown')===type);
    const prefix=s.trial?'试算':existing?'现有':r.control?'拟改':'拟设';
    const title=prefix+label+' · '+Number(value.toFixed(4))+'%';
    update(drag?'松开确认位置，Esc 取消拖动。':'可拖动图上标记或滑块。试算后再应用到草稿。');
    pin.hidden=false;put(pin,symbol);
    pin.style.setProperty('--vc-pin',color);
    pin.style.left=x+'px';pin.style.top=y+'px';
    pin.setAttribute('aria-valuenow',String(value));
    pin.setAttribute('aria-valuetext',title+'，距 '+r.start_node+' '+meter(from));
    pin.title=title+'，拖动或用方向键微调';
    pin.dataset.path=JSON.stringify([a,b]);
    put(text,title);text.hidden=false;
    const w=text.offsetWidth,h=text.offsetHeight;
    const left=Math.max(5,Math.min(view.w-w-5,x-w/2));
    const candidates=[[left,y+21],[left,y-h-21],[x+23,y-h/2],[x-w-23,y-h/2]];
    for(const [left,top] of candidates){
      const badge=[left-3,top-3,left+w+3,top+h+3];
      if(left<5||top<5||left+w>view.w-5||top+h>view.h-5||blocked.some(c=>overlaps(c,badge)))continue;
      text.style.left=left+'px';text.style.top=top+'px';
      return [rect,badge];
    }
    text.hidden=true;
    return [rect];
  }
  function apply(n){
    if(!read()?.enabled||!Number.isFinite(n)||n<=0||n>=100||Math.abs(n-field.valueAsNumber)<1e-10)return;
    field.value=String(n);
    field.dispatchEvent(new Event('input',{bubbles:true}));
    view.draw();
  }
  track.addEventListener('input',()=>apply(track.valueAsNumber));
  pin.addEventListener('keydown',e=>{
    if(e.isComposing)return;
    if(e.key==='Escape'&&drag){e.preventDefault();e.stopPropagation();abort();return;}
    if(drag||!canDrag(read()))return;
    const step=e.shiftKey?1:.1;
    const change={ArrowUp:step,ArrowRight:step,ArrowDown:-step,ArrowLeft:-step,PageUp:5,PageDown:-5}[e.key];
    if(change===undefined)return;
    e.preventDefault();e.stopPropagation();
    apply(Math.min(99.9,Math.max(.1,Number((field.valueAsNumber+change).toFixed(6)))));
  });
  pin.addEventListener('pointerdown',e=>{
    if(e.button!==0||drag||view.drag?.size)return;
    const s=read();
    if(!canDrag(s)||!point(s.row,field.valueAsNumber))return;
    const [a,b]=axes(s.row);
    e.preventDefault();e.stopPropagation();pin.focus({preventScroll:true});
    try{pin.setPointerCapture(e.pointerId);}catch{return;}
    drag={pointer:e.pointerId,head:s.head,id:s.row.airway_id,before:field.value,kind:$('vcKind').value,type:doorType(),
      a,b,pos:a.map((v,i)=>v+(b[i]-v)*field.valueAsNumber/100),x:e.clientX,y:e.clientY};
    pin.dataset.drag='true';
  });
  function move(e,end){
    const d=drag;if(!d||e.pointerId!==d.pointer)return;
    e.preventDefault();e.stopPropagation();
    const s=read();
    if(!good(d,s)||!canDrag(s))return abort();
    const [a,b]=axes(s.row);
    if(a.some((x,i)=>Math.abs(x-d.a[i])>.01||Math.abs(b[i]-d.b[i])>.01))return abort();
    const rect=view.canvas.getBoundingClientRect();
    const dx=(e.clientX-d.x)*view.w/rect.width,dy=(e.clientY-d.y)*view.h/rect.height;
    if(Math.hypot(dx,dy)>=2||d.value!=null){
      const result=project(a,b,[d.pos[0]+dx,d.pos[1]+dy],{maxDistance:Infinity,step:e.shiftKey?1:.1});
      if(!result)return abort();
      d.value=result.percent;
      view.draw();
    }
    if(end){abort();if(d.value!=null)apply(d.value);}
  }
  pin.addEventListener('pointermove',e=>move(e,false));
  pin.addEventListener('pointerup',e=>move(e,true));
  for(const evt of ['lostpointercapture','pointercancel'])pin.addEventListener(evt,e=>{if(e.pointerId===drag?.pointer)abort();});
  window.addEventListener('blur',abort);
  return {reserve,dragging:()=>!!drag,abort,clear(){abort();hide();}};
};
