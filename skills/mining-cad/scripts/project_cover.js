/* Isometric project preview. Use only verified, current centre lines. */
(()=>{
'use strict';
const caches=new WeakMap();
const colours=['#81baf5','#61d8c5','#f5be71','#b0a7f5','#96e1cb'];
const mix=(p,q,s)=>p.map((v,i)=>v+(q[i]-v)*s);
function size(canvas){
  const d=Math.min(2,devicePixelRatio||1),w=canvas.clientWidth,h=canvas.clientHeight;
  if(w<1||h<1)return;
  canvas.width=Math.round(w*d);canvas.height=Math.round(h*d);
  const ctx=canvas.getContext('2d');
  ctx.setTransform(d,0,0,d,0,0);
  return {ctx,w,h};
}
function hitPreview(paths,x,y){
  // Preserve the original airway id across the depth sort and any sampling.
  const hits=[];
  for(const p of paths){
    const a=p.a,b=p.b,dx=b[0]-a[0],dy=b[1]-a[1],denom=dx*dx+dy*dy;
    const t=denom?Math.max(0,Math.min(1,((x-a[0])*dx+(y-a[1])*dy)/denom)):0;
    const gap=Math.hypot(x-a[0]-dx*t,y-a[1]-dy*t);
    if(gap>Math.max(p.thick/2+3,7)||!Number.isSafeInteger(p.id)||p.id<=0)continue;
    hits.push({id:p.id,gap,z:p.z0+(p.z1-p.z0)*t});
  }
  hits.sort((a,b)=>Math.floor(a.gap)-Math.floor(b.gap)||b.z-a.z||a.id-b.id);
  return hits.map(h=>h.id);
}
function previewId(ids,current,cycle){
  if(!ids.length)return null;
  return cycle?ids[(ids.indexOf(current)+1)%ids.length]:ids[0];
}
const code=n=>'V'+String(n).padStart(3,'0');
function paintPick(g,path,w,h){
  const [x,y]=path.a,[u,v]=path.b,thick=Math.max(4,path.thick);
  g.save();g.lineCap='round';
  g.beginPath();g.moveTo(x,y);g.lineTo(u,v);g.strokeStyle='#061e2f';g.lineWidth=thick+5;g.stroke();
  g.strokeStyle='#ffbf58';g.lineWidth=thick+2;g.stroke();
  for(const [a,b] of [path.a,path.b]){
    g.beginPath();g.arc(a,b,4,0,Math.PI*2);g.fillStyle='#fffff5';g.fill();g.strokeStyle='#164051';g.lineWidth=1.7;g.stroke();
  }
  const label=code(path.id);
  g.font='600 12px "Segoe UI",sans-serif';g.textAlign='center';g.textBaseline='middle';
  const width=g.measureText(label).width+14;
  for(const off of [-23,23,0]){
    const cx=(x+u)/2,cy=(y+v)/2+off;
    if(cx<width/2+6||cx>w-width/2-6||cy<17||cy>h-18||
       [path.a,path.b].some(([u,v])=>Math.abs(cx-u)<width/2+6&&Math.abs(cy-v)<17))continue;
    g.beginPath();g.roundRect(cx-width/2,cy-11,width,22,5);g.fillStyle='#112534';g.fill();
    g.strokeStyle='#ffd68b';g.lineWidth=1;g.stroke();g.fillStyle='#ffda8e';g.fillText(label,cx,cy);path.label={x:cx-width/2,y:cy-11,w:width,h:22};break;
  }
  g.restore();
}
function render(canvas,info,azimuth,lift=0,zoom=1,pan=[0,0],chosen=null,comparison=null,mask=null,detail=null){
  const frame=size(canvas);if(!frame)return;
  const {ctx:g,w,h}=frame;
  const {lines}=info;
  if(!lines.length)return;
  const lo=[Infinity,Infinity,Infinity],hi=lo.map(n=>-n);
  for(const r of lines)for(const i of [0,1,2]){
    lo[i]=Math.min(lo[i],r[i],r[i+3]);hi[i]=Math.max(hi[i],r[i],r[i+3]);
  }
  const centre=mix(lo,hi,.5);
  const incline=Math.max(.33,Math.min(.84,.77-(hi[2]-lo[2])/(Math.hypot(hi[0]-lo[0],hi[1]-lo[1])+1)*.38));
  const pose={yaw:azimuth-Math.PI/2,pitch:Math.max(-1.5,Math.min(1.55,incline+lift))};
  const {right,down,eye}=window.MineView.frameAxes(pose.yaw,pose.pitch);
  const dot=([e,n,u],[a,b,c])=>e*a+n*b+u*c;
  const direction=v=>[dot(v,right),dot(v,down),dot(v,eye)];
  const project=p=>direction(p.map((v,i)=>v-centre[i]));
  const drawn=[],paths=lines.map((a,i)=>({id:info.ids?.[i],a:project(a.slice(0,3)),b:project(a.slice(3,6)),size:Math.max(1,a[6],a[7]),row:a}));
  const area=detail?paths.filter(p=>detail.ids.has(p.id)):paths;
  const range=key=>{
    const all=(area.length?area:paths).flatMap(p=>[p.a[key],p.b[key]]);
    return [Math.min(...all),Math.max(...all)];
  };
  const [x,X]=range(0),[y,Y]=range(1);
  const dx=detail?Math.max(w*.24,Math.min(160,w*.43)):Math.min(89,w*.22);
  const dy=detail?Math.max(h*.26,Math.min(90,h*.42)):Math.min(60,h*.21);
  const ratio=zoom*Math.max(.000001,Math.min((w-dx)/Math.max(2,X-x),(h-dy)/Math.max(2,Y-y)));
  const point=([a,b])=>[pan[0]+w*.5+(a-(x+X)*.5)*ratio,pan[1]+h*.5+(b-(y+Y)*.5)*ratio-1];
  const stroke=(a,b,width,col)=>{
    g.beginPath();g.moveTo(...a);g.lineTo(...b);g.lineWidth=width;g.strokeStyle=col;g.stroke();
  };
  // Ground lines share the camera orientation; the ruler uses the view plane.
  const span=Math.hypot(w,h);
  const grid=v=>{
    const [u,t]=direction(v),len=Math.hypot(u,t);
    if(len<.01)return;
    const dx=u/len,dy=t/len;
    for(let k=-Math.ceil(span/52);k<=span/52;k++){
      const px=w*.5-k*26*dy,py=h*.5+k*26*dx;
      stroke([px-span*dx,py-span*dy],[px+span*dx,py+span*dy],.75,k%5?'#89cfe315':'#89cfe32a');
    }
  };
  grid([1,0,0]);grid([0,1,0]);
  if(!comparison&&!detail&&w>435&&h>178){
    const step=10**Math.floor(Math.log10(94/ratio)),m=[5,2,1].find(n=>n*step*ratio<=94)*step;
    const a=22,b=a+m*ratio,y=h-15;
    g.save();g.font='12px Consolas, monospace';g.fillStyle='#c1d9e4';
    g.fillText(Number(m.toPrecision(2))+' m',a,y-8);
    for(const x of [a,b])stroke([x,y-4],[x,y+1],1.2,'#c1d9e4');
    stroke([a,y],[b,y],1,'#c1d9e4');
    g.restore();
  }
  const dense=lines.length>50;
  if(comparison){g.save();g.globalAlpha=.46;}
  paths.sort((a,b)=>a.a[2]+a.b[2]-b.a[2]-b.b[2]);
  g.lineCap=dense?'round':'square';
  for(const {a,b,size,row:r,id} of paths){
    const p=point(a),q=point(b);
    if(detail?.row&&!detail.shown.has(id)){
      stroke(p,q,dense?1.4:2.8,'#8eb9c52b');continue;
    }
    if(mask&&!mask.has(id)&&!comparison&&!detail?.shown.has(id)){
      stroke(p,q,dense?1.5:3.5,'#82a9c04a');
      continue;
    }
    const h0=hi[2]===lo[2]?0:((r[2]+r[5])/2-lo[2])/(hi[2]-lo[2]);
    const k=Math.hypot(r[3]-r[0],r[4]-r[1])<Math.abs(r[5]-r[2])*.6?2:[0,3,1,4][Math.min(3,Math.floor(h0*4))];
    const tint=detail?.row&&id!==chosen?'#b0a7f5':colours[k],thick=Math.min(dense?5:16,Math.max(dense?1.9:4,size*ratio*.85));
    drawn.push({a:p,b:q,thick,id,z0:a[2],z1:b[2]});
    if(comparison){
      stroke(p,q,Math.min(4,Math.max(1.4,thick*.64)),'#7393a7');
      continue;
    }
    const shift=Math.max(1.2,thick*.43);
    stroke([p[0],p[1]+shift],[q[0],q[1]+shift],thick+1.5,'#0a202caa');
    stroke([p[0],p[1]+shift],[q[0],q[1]+shift],thick,tint+'8c');
    stroke(p,q,thick,tint);
    if(!dense){
      stroke([p[0],p[1]-thick*.4],[q[0],q[1]-thick*.4],.85,'#ffffff86');
      for(const [cx,cy] of [p,q]){
        g.beginPath();g.arc(cx,cy,2.3,0,Math.PI*2);g.fillStyle='#ebfffb';g.fill();g.strokeStyle='#14303b';g.lineWidth=1;g.stroke();
      }
    }
  }
  const world=xyz=>{const p=project(xyz);return [...point(p),p[2]];};
  if(comparison){
    g.restore();
    return Object.assign(window.MineAtlas.paint(g,world,comparison,ratio,direction,w,h),{pose});
  }
  const path=chosen!=null&&drawn.find(v=>v.id===chosen);
  if(path)paintPick(g,path,w,h);
  if(path&&detail?.row&&detail.row.id===chosen)
    drawn.labels=window.MineSegments.endpoints(g,path,w,h,detail.row,drawn);
  return Object.assign(drawn,{pose});
}
function orbit(root,canvas,data,options){
  const abort=new AbortController();
  const listen=(node,type,fn,extra={})=>node?.addEventListener(type,fn,{...extra,signal:abort.signal});
  const turn=root.querySelector('.hp-turn'),home=root.querySelector('.hp-reset'),cycle=root.querySelector('.hp-cycle');
  const start=.59;
  let yaw=start,lift=0,zoom=1,pan=[0,0],model=[],chosen=null,hits=[],drag=null,frame=0,comparison=null,reviewing=false,mask=null,detail=null,saved=null;
  function repaint(){
    frame=0;
    if(!root.isConnected)return;
    model=render(canvas,data,yaw,lift,zoom,pan,reviewing?null:chosen,comparison,mask,detail)||[];
    options.orient?.(model.pose);
  }
  const redraw=()=>{if(!frame)frame=requestAnimationFrame(repaint);};
  const observer=new ResizeObserver(()=>{options.resize?.();redraw();});
  observer.observe(canvas);
  function select(id,stack=[]){
    chosen=id;hits=stack;
    root.dataset.selected=id?String(id):'';
    if(cycle){
      cycle.hidden=hits.length<2;
      cycle.textContent=(hits.indexOf(id)+1)+'/'+hits.length;
      cycle.title='切到下一条重叠巷段';
    }
    options.onPick?.(id);
    redraw();
  }
  function changeZoom(f){
    zoom=Math.max(.55,Math.min(6,zoom*f));redraw();
  }
  function reset(){
    yaw=start;lift=0;zoom=1;pan=[0,0];redraw();
  }
  const point=e=>{
    const r=canvas.getBoundingClientRect();
    return [(e.clientX-r.left)*canvas.clientWidth/(r.width||1),(e.clientY-r.top)*canvas.clientHeight/(r.height||1)];
  };
  const stop=()=>{
    if(!drag)return;
    const id=drag.id;drag=null;delete root.dataset.drag;
    if(canvas.hasPointerCapture?.(id))canvas.releasePointerCapture(id);
  };
  function down(e){
    if(drag||e.button!==0&&e.button!==2)return;
    e.preventDefault();
    canvas.focus({preventScroll:true});const [x,y]=point(e);
    drag={id:e.pointerId,x,y,dx:0,dy:0,yaw,lift,pan,slide:e.button===2||e.shiftKey,moved:false};
    try{canvas.setPointerCapture(e.pointerId);}catch{}
  }
  function move(e){
    const [x,y]=point(e);
    if(!drag){
      canvas.dataset.hover=(model.labels&&window.MineSegments.endpointHit(model.labels,x,y)!==undefined)||hitPreview(model,x,y).length?'true':'false';return;
    }
    if(drag.id!==e.pointerId)return;
    const dx=x-drag.x,dy=y-drag.y;
    if(!drag.moved&&Math.hypot(dx,dy)<5)return;
    root.dataset.drag=drag.slide?'pan':'orbit';drag.moved=true;
    if(drag.slide)pan=[drag.pan[0]+dx,drag.pan[1]+dy];
    else{yaw=drag.yaw-dx*.007;lift=Math.max(-2.4,Math.min(1.4,drag.lift+dy*.007));}
    redraw();
  }
  function up(e){
    if(!drag||drag.id!==e.pointerId)return;
    move(e);
    if(!drag.moved&&!drag.slide){
      const p=point(e),j=model.labels&&window.MineSegments.endpointHit(model.labels,...p);
      if(j!==undefined&&detail?.row?.id===chosen){stop();options.branch?.(j);return;}
      const ids=hitPreview(model,...p);
      if(reviewing){
        if(comparison&&ids.length)options.pin?.(previewId(ids,comparison.focus?.id,e.altKey));
      }else select(previewId(ids,chosen,e.altKey),ids);
    }
    stop();
  }
  turn.hidden=false;
  listen(turn,'click',()=>{yaw+=Math.PI/2;redraw();});
  listen(home,'click',reset);
  listen(cycle,'click',()=>select(previewId(hits,chosen,true),hits));
  listen(root.querySelector('.hp-plus'),'click',()=>changeZoom(1.24));
  listen(root.querySelector('.hp-minus'),'click',()=>changeZoom(1/1.24));
  listen(root.querySelector('.hp-clear'),'click',()=>select(null));
  listen(window,'blur',()=>{stop();options.release?.();});
  listen(window,'keyup',e=>{if(e.key===' '||e.code==='Space')options.release?.();},true);
  listen(window.document,'visibilitychange',()=>{if(document.hidden)options.release?.();});
  listen(canvas,'pointerdown',down);listen(canvas,'pointermove',move);listen(canvas,'pointerup',up);
  for(const ev of ['pointercancel','lostpointercapture'])listen(canvas,ev,stop);
  listen(canvas,'contextmenu',e=>e.preventDefault());
  listen(canvas,'dblclick',reset);
  listen(canvas,'wheel',e=>{
    if(document.activeElement!==canvas&&!e.ctrlKey)return;
    e.preventDefault();changeZoom(Math.exp(Math.max(-.4,Math.min(.4,-e.deltaY*(e.deltaMode?16:1)*.002))));
  },{passive:false});
  listen(canvas,'keydown',e=>{
    if(e.isComposing||e.ctrlKey||e.metaKey||e.altKey)return;
    if(e.key==='ArrowLeft'||e.key==='ArrowRight')yaw+=e.key==='ArrowLeft'?-.16:.16;
    else if(e.key==='ArrowUp'||e.key==='ArrowDown')lift=Math.max(-2.4,Math.min(1.4,lift+(e.key==='ArrowUp'?.14:-.14)));
    else if(e.key==='0'||e.key==='Home')reset();
    else if(e.key==='+'||e.key==='=')changeZoom(1.24);
    else if(e.key==='-')changeZoom(1/1.24);
    else if(e.key==='Escape'){if(reviewing)options.exit?.();else select(null);}
    else if(e.key==='Enter'&&!e.repeat){if(reviewing)options.locate?.();else options.open?.();}
    else return;
    e.preventDefault();e.stopPropagation();redraw();
  });
  repaint();
  options.ready?.({data,select,
    detail(next){
      if(next&&!saved)saved={yaw,lift,zoom,pan};
      if(!next&&saved){
        ({yaw,lift,zoom,pan}=saved);saved=null;
      }else if(next&&detail?.key!==next.key){
        zoom=1;pan=[0,0];
      }
      detail=next;
      if(next){root.dataset.detail=next.key;}
      else delete root.dataset.detail;
      redraw();
    },
    shade(ids){
      mask=ids;
      if(cycle&&mask&&hits.some(id=>!mask.has(id))){
        hits=hits.filter(id=>mask.has(id));
        cycle.hidden=hits.length<2||!hits.includes(chosen);
        cycle.textContent=(hits.indexOf(chosen)+1)+'/'+hits.length;
      }
      redraw();
    },
    compare(active,delta=null){
      reviewing=active;comparison=delta;
      delete canvas.dataset.hover;
      if(cycle)cycle.hidden=reviewing||hits.length<2;
      if(!reviewing)options.onPick?.(chosen);
      repaint();
    }
  });
  return ()=>{abort.abort();stop();observer.disconnect();cancelAnimationFrame(frame);};
}
async function preview(root,project,entry,call,home,options={}){
  const canvas=root.querySelector('canvas');
  if(!canvas||!entry)return;
  root.disconnect?.();
  let stale=false,detach;
  root.disconnect=()=>{stale=true;detach?.();};
  const hint=root.querySelector('.hp-caption');
  hint.textContent='读取预览…';hint.removeAttribute('title');
  canvas.width=canvas.width;
  root.dataset.ready='loading';root.dataset.selected='';delete canvas.dataset.hover;
  // A refreshed catalog must verify the files again, even for the same revision.
  if(!caches.has(home))caches.set(home,new Map());
  const cache=caches.get(home),workspace_id=home.workspace_id;
  const key=JSON.stringify([workspace_id,project,entry.session,entry.no,entry.revision]);
  let pending;
  try{
    if(!cache.has(key)&&options.preload){
      const record=await options.preload();
      if(stale||!root.isConnected)return;
      if(record)cache.set(key,Promise.resolve({...record,workspace_id}));
    }
    if(!cache.has(key)){
      if(cache.size>=16)cache.delete(cache.keys().next().value);
      cache.set(key,call('desk_nav',{outline:{workspace_id,project,session:entry.session,revision:entry.revision,no:entry.no}}));
    }
    pending=cache.get(key);
    const data=await pending;
    if(stale||!root.isConnected)return;
    if(!workspace_id||data.workspace_id!==workspace_id||data.revision!==entry.revision)throw Error('项目预览与当前版本不一致');
    if(!Array.isArray(data.lines)||!data.lines.length)throw Error('没有可预览的实体轴线');
    if(data.lines.length>1400||data.lines.some(line=>!Array.isArray(line)||line.length!==8||!line.every(Number.isFinite)))throw Error('预览轴线格式无效');
    if(!Array.isArray(data.ids)||data.ids.length!==data.lines.length||new Set(data.ids).size!==data.ids.length||
       data.ids.some(id=>!Number.isSafeInteger(id)||id<=0))throw Error('预览巷段编号不一致');
    detach=orbit(root,canvas,data,options);
    hint.textContent=data.total+' 段 · '+data.nodes+' 个节点'+(data.lines.length<data.total?' · 抽样显示':'');
    root.dataset.ready='true';
  }catch(e){
    if(cache.get(key)===pending)cache.delete(key);
    if(stale||!root.isConnected)return;
    root.dataset.ready='error';
    hint.textContent='预览不可用，请刷新项目';hint.title=e.message||'';
  }
}
// Each result keeps its owning project and the identity that was shown.
// Search labels are never used as a destination path or a session key.
const fold=value=>String(value||'').normalize('NFKC').trim().toLowerCase();
function projectBar(groups,current,settings,all=false){
  const pinned=new Map((settings?.pinned||[]).map((v,i)=>[v,i]));
  const hidden=new Set(settings?.hidden||[]);
  return groups.map((g,i)=>({g,i,pin:pinned.has(g.name),hidden:hidden.has(g.name)}))
    .filter(item=>all||!item.hidden||item.g.name===current)
    .sort((a,b)=>Number(b.pin)-Number(a.pin)||(a.pin?pinned.get(a.g.name)-pinned.get(b.g.name):a.i-b.i));
}
function editBar(config,names,name,action){
  if(action==='reset')return {pinned:[],hidden:[]};
  if(!names.includes(name))return config;
  const pinned=config.pinned.slice(),hidden=new Set(config.hidden);
  const i=pinned.indexOf(name);
  if(action==='pin'){
    if(i<0){hidden.delete(name);pinned.push(name);}else pinned.splice(i,1);
  }else if(action==='fold'){
    if(hidden.has(name))hidden.delete(name);
    else{if(i>=0)pinned.splice(i,1);hidden.add(name);}
  }else if(i>=0&&(action==='up'||action==='down')){
    const j=i+(action==='up'?-1:1);
    if(j>=0&&j<pinned.length)[pinned[i],pinned[j]]=[pinned[j],pinned[i]];
  }
  return {pinned,hidden:names.filter(n=>hidden.has(n))};
}
function indexProjects(home){
  const result=[],sessions=new Map(home.sessions.map(r=>[r.session,r])),roads=new Map(home.roads.map(r=>[r.name,r]));
  for(const {g} of projectBar(home.projects,'',home.project_bar,true)){
    const project=g.name,add=(type,label,meta,pin='',ref='')=>result.push({
      type,label,meta,project,pin,ref,scope:home.workspace_id,
      title:fold(label),text:fold(label+' '+project+' '+meta)
    });
    const n=g.sessions.length,m=g.roads.length,k=g.reportStages?.length||+!!g.report;
    const meta=[n?n+' 个井巷方案':'',k?k+' 份报告':'',m?m+' 条道路':''].filter(Boolean).join(' · ');
    add('project',project,meta||(g.view==='yunxiu'?'教学示例':g.view?'全矿模型':'新建项目'));
    for(const name of g.sessions){
      const item=sessions.get(name);if(!item)continue;
      add('mine',name,'井巷方案 · 第 '+item.no+' 版',item.revision);
    }
    if(!g.tabs?.hide?.includes('report')){
      for(const stage of g.reportStages||[])add('report',stage.name,'报告阶段',stage.brief?.stamp||stage.stamp||'',stage.key);
      if(g.report&&!g.reportStages?.length)add('report',project,'项目报告',g.brief?.stamp,g.brief?.key);
    }
    for(const name of g.roads){
      const road=roads.get(name);if(road)add('road',name,'道路方案',road.sha256);
    }
  }
  return result;
}
function findProjects(entries,query,scope='auto'){
  const q=fold(query),terms=q?q.split(/\s+/):[];
  const tab=scope==='auto'?(q?'all':'project'):scope;
  const weights=new Map();
  const results=entries.filter(e=>{
    if(tab!=='all'&&e.type!==tab||!terms.every(s=>e.text.includes(s)))return false;
    const rank=!q?0:e.title===q?0:e.title.startsWith(q)?1:terms.every(x=>e.title.includes(x))?2:3;
    weights.set(e,rank);return true;
  });
  return results.sort((a,b)=>weights.get(a)-weights.get(b));
}
function verifyResult(data,item){
  return item.scope===data.workspace_id&&indexProjects(data).some(i=>
    i.type===item.type&&i.project===item.project&&i.label===item.label&&i.pin===item.pin&&i.ref===item.ref);
}
// Display aliases do not enter the layer identifier or the saved-appearance key.
const sessionRoles=new Map([['巷道中心线','axis_layer'],['巷道实体','mesh_layer'],['巷道断面','section_layer']]);
function layerNames(rows,session){
  const known=rows.filter(l=>!l.module||l.module==='other');
  const keys=new Set(known.map(l=>l.layer));
  const standard=!session&&keys.has('UG_NODES')&&keys.has('UG_CUT_001')&&keys.has('UG_SOL_001');
  const outline=([,p])=>p.length>=4&&p[0].length===3&&p[0].every((v,i)=>v===p[p.length-1][i]);
  return rows.map(l=>{
    const raw=l.layer,original=l.label||l.object?.id||raw,paths=l.paths,solids=l.solids;
    let title=l.displayName||original,group=l.displayGroup||'';
    if(standard&&!l.displayName&&!l.displayGroup&&(!l.module||l.module==='other')&&!l.group&&(!l.label||l.label===raw)){
      const route=/^DRIFT_(\d{3})$/.exec(raw),part=/^UG_(SOL|CUT)_(\d{3})$/.exec(raw);
      const stope=/^ST_(\d{3})_(BASE|TOP|SIDE)$/.exec(raw);
      if(raw==='UG_NODES'&&paths.length&&!solids.length&&paths.every(([,p])=>p.length===1)){
        title='全部节点';group='井巷节点';
      }else if((raw==='ACCESS'||route)&&!solids.length&&paths.length===1&&paths[0][1].length>1){
        group='巷道中心线';title=route?'巷道 '+route[1]:'主开拓';
      }else if(part&&part[1]==='SOL'&&solids.length===1&&!paths.length){
        group='巷道实体';title='实体 '+part[2];
      }else if(part&&part[1]==='CUT'&&!solids.length&&paths.length>1&&paths.every(outline)){
        group='巷道断面';title='断面组 '+part[2];
      }else if(stope&&!solids.length&&paths.length&&
        (stope[2]==='SIDE'?paths.every(([,p])=>p.length===2):paths.length===1&&outline(paths[0]))){
        group='采场轮廓';title='采场 '+stope[1]+' · '+({BASE:'底面轮廓',TOP:'顶面轮廓',SIDE:'侧棱'})[stope[2]];
      }
    }
    const aliases=(l.airwayIds||[]).map(n=>'V'+n+' V'+String(n).padStart(3,'0'));
    const searchText=fold([title,original,raw,l.object?.id,group,...aliases].join(' '));
    return {...l,displayName:title,displayGroup:group,searchText};
  });
}
function layerSearch(query){
  const parts=fold(query).split(/\s+/).filter(Boolean);
  // Only layers linked to a scheme have authoritative V numbers.
  return (module,category,row)=>parts.every(term=>{
    if(row.airwayIds?.length&&/^v\d+$/.test(term))return row.airwayIds.includes(Number(term.slice(1)));
    return row.searchText.includes(term)||fold(module).includes(term)||fold(category).includes(term);
  });
}
function segmentChoices(ids,query){
  const numbers=new Set(fold(query).split(/\s+/).filter(s=>/^v\d+$/.test(s)).map(s=>Number(s.slice(1))));
  if(!numbers.size)return ids;
  const matches=ids.filter(n=>numbers.has(n));
  return matches.length===numbers.size?matches:[];
}
function segmentHint(ids,query){
  const matches=segmentChoices(ids,query);
  return matches.length===1?matches[0]:null;
}
// Grouping a report and a design on one tab does not prove that the axes
// coincide. Only the server can bind an issued physical layer to a session.
function stageRecord(home,target){
  const group=home.projects.find(g=>g.name===target.project);
  if(!group||group.view!=='bundle'||!group.sessions.includes(target.label))return null;
  if(group.reportStages?.length){
    const match=group.reportStages.filter(s=>s.name===target.stage&&s.model);
    if(match.length!==1||!group.modelStages?.includes(target.stage))return null;
    return match[0].reportLink||null;
  }
  return group.name===target.stage?group.reportLink||null:null;
}
function layerTarget(home,project,stage,session,data){
  const target={type:'mine',scope:home.workspace_id,project,label:session||data.sessionName,
    pin:data.sessionRevision,ref:''};
  if(!target.label||!target.pin||!verifyResult(home,target))return null;
  if(session)return target;
  target.stage=stage;
  const record=stageRecord(home,target);
  if(!record?.key||!record.sha256)return null;
  target.recordKey=record.key;target.recordSha=record.sha256;
  return target;
}
function verifyLayer(home,target,row,id,link){
  if(!target||!verifyResult(home,target)||!row?.airwayIds?.includes(id))return false;
  if(!target.stage)return true;
  const now=stageRecord(home,target);
  return !!now&&now.key===target.recordKey&&now.sha256===target.recordSha&&
    link?.sessionName===target.label&&link.sessionRevision===target.pin&&
    link.layer===row.originalLayer&&link.displayGroup===row.displayGroup&&
    sessionRoles.has(link.displayGroup)&&Array.isArray(link.airwayIds)&&
    link.airwayIds.length===row.airwayIds.length&&new Set(link.airwayIds).size===link.airwayIds.length&&
    link.airwayIds.every((n,i)=>Number.isSafeInteger(n)&&n>0&&n===row.airwayIds[i]);
}
function sessionLink(data,target,row,id){
  if(!target?.pin||!target.label||target.type!=='mine'||!data?.model?.segments||
     data.revision!==target.pin||data.session!==target.label||!Number.isSafeInteger(id)||id<=0)return false;
  const field=sessionRoles.get(row.displayGroup);
  if(!field||!row.originalLayer||!row.airwayIds?.includes(id))return false;
  const matches=data.model.segments.filter(s=>s.airway_id===id);
  return matches.length===1&&matches[0][field]===row.originalLayer;
}

// Bookmarks exist only for this window. A page can survive a new revision,
// but the selection and camera belong to one exact geometry.
function revisit(home,group,visible,prior){
  if(!prior||!home?.workspace_id||home.workspace_id!==prior.workspace||!group?.name||
     group.name!==prior.project||!prior.page||prior.page!=='about'&&!visible.includes(prior.page)||
     group.tabs?.hide?.includes(prior.page))return null;
  const {page,item,type}=prior;
  if(item&&(type==='reports'?page!=='report'||!group.reportStages?.some(s=>s.name===item):
     !['sessions','roads','modelStages'].includes(type)||!group[type]?.includes(item)))return null;
  const same=page==='mine'&&type==='sessions'&&item&&prior.revision&&
    home.sessions?.some(row=>row.session===item&&row.revision===prior.revision);
  return {page,item,type,selection:same?prior.selection:null,camera:same?prior.camera:null};
}
function geologyMask(layers){
  if(!layers.some(l=>l.module!=='geology'&&(l.solids?.length||l.paths?.length)))return null;
  const ids=new Set(layers.filter(l=>l.module==='geology'&&l.solids?.length).map(l=>l.layer));
  return ids.size?ids:null;
}
window.MineCover={hitPreview,previewId,geologyMask,revisit,layerNames,layerSearch,segmentHint,segmentChoices,layerTarget,verifyLayer,sessionLink,preview,indexProjects,findProjects,verifyResult,projectBar,editBar};
})();
