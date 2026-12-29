/* Editing the displayed ENZ axes never mutates the publication or a monitored working copy. */
(()=>{
'use strict';
const sum=(v,w)=>v.map((x,i)=>x+w[i]),sub=(v,w)=>v.map((x,i)=>x-w[i]);
const mul=(v,k)=>v.map(x=>x*k),dot=(v,w)=>v.reduce((t,x,i)=>t+x*w[i],0);
const cross=([x,y,z],[a,b,c])=>[y*c-z*b,z*a-x*c,x*b-y*a];
const unit=v=>mul(v,1/(Math.hypot(...v)||1));
const id=n=>'V'+String(n).padStart(3,'0');
// Snap half a cell away from the origin on both sides. A few ulps
// compensate for divisions such as 0.15 / 0.1 without moving whole cells.
function symmetricRound(value){
  const n=Math.abs(value);
  if(n>=2**52)return value;
  const pad=Math.min(1e-8,64*Number.EPSILON*Math.max(1,n));
  const result=Math.floor(n+pad+.5);
  return result===0?0:Math.sign(value)*result;
}
const rnd=n=>symmetricRound(n*1e6)/1e6;
const fmt=n=>String(rnd(n));
const basis=['E','N','Z'];
const anchors=['起点 A','整段','终点 B'];
const clone=arr=>arr.map(p=>p.slice());
const same=(a,b)=>a.every((p,i)=>p.every((x,j)=>x===b[i][j]));
const valid=p=>Array.isArray(p)&&p.length===3&&basis.every((_,i)=>Number.isFinite(p[i])&&Math.abs(p[i])<1e10);
const shift=(p,d)=>p.map((x,i)=>d[i]===0?x:x+d[i]);
// Bearings use local grid north (N) and run clockwise. Both signs refer to
// design A -> B, regardless of which endpoint is held or current airflow.
function lineSurvey(ends){
  if(!Array.isArray(ends)||ends.length!==2||!ends.every(valid))throw Error('请核对两端坐标。');
  const [e,n,rise]=sub(ends[1],ends[0]),distance=Math.hypot(e,n);
  const angle=Math.atan2(e,n)*180/Math.PI;
  return {distance,azimuth:distance?(angle<0?angle+360:angle)%360:null,rise,
    percent:distance?rise*100/distance:null,permille:distance?rise*1000/distance:null,
    length:Math.hypot(distance,rise)};
}
function surveyEndpoints(ends,{fixed,distance,azimuth,mode,value}){
  const before=lineSurvey(ends);
  if(fixed!=='A'&&fixed!=='B')throw Error('请选择固定端。');
  if(!Number.isFinite(distance)||distance<0)throw Error('水平长应为非负数，单位为米。');
  if(distance&&(!Number.isFinite(azimuth)||azimuth<0||azimuth>360))throw Error('请填写 0° 至 360° 的方位角。');
  if(!['rise','percent','permille'].includes(mode)||!Number.isFinite(value))
    throw Error('请填写有效的坡度或高差。');
  if(!distance&&mode!=='rise')throw Error('竖直井段请填写高差。');
  const angle=distance?azimuth%360:0,rad=angle*Math.PI/180;
  const old=sub(ends[1],ends[0]),d=old.slice();
  if(distance!==before.distance||distance&&angle!==before.azimuth){
    // Cardinal directions should not introduce tiny lateral displacements.
    d[0]=angle%180===0?0:distance*Math.sin(rad);
    d[1]=angle%180===90?0:distance*Math.cos(rad);
  }
  if(mode==='rise')d[2]=value;
  else if(before[mode]!==value||distance!==before.distance)d[2]=distance*value/(mode==='percent'?100:1000);
  const size=Math.hypot(...d);
  if(!Number.isFinite(size)||size<1e-5||size>100000)throw Error('轴长须在 0.00001 至 100000 米之间。');
  const base=fixed==='A'?0:1,moved=1-base,points=clone(ends);
  // A grade-only edit must leave both horizontal coordinates exactly as read.
  points[moved]=ends[base].map((x,i)=>d[i]===old[i]?ends[moved][i]:base?x-d[i]:x+d[i]);
  if(!valid(points[moved]))throw Error('端点超出坐标范围，请核对输入。');
  return points;
}
function delta(right,down,scale,x,y,mode,step,ortho=false){
  if(typeof mode!=='string'||!Number.isFinite(x)||!Number.isFinite(y)||!right||!down)return null;
  const axes=[...mode].map(a=>basis.indexOf(a));
  if(![1,2].includes(axes.length)||new Set(axes).size!==axes.length||axes.some(i=>i<0)||
     !Number.isFinite(scale)||scale<=0||!Number.isFinite(step)||step<0)return null;
  const [i,j]=axes,d=[0,0,0],u=x/scale,v=y/scale;
  if(axes.length===1){
    const len=right[i]**2+down[i]**2;
    if(len<.0025)return null;
    d[i]=(right[i]*u+down[i]*v)/len;
  }else{
    const det=right[i]*down[j]-right[j]*down[i];
    if(Math.abs(det)<.05)return null;
    d[i]=(u*down[j]-v*right[j])/det;
    d[j]=(v*right[i]-u*down[i])/det;
    if(ortho)d[Math.abs(d[i])>=Math.abs(d[j])?j:i]=0;
  }
  const out=d.map(v=>rnd(step?symmetricRound(v/step)*step:v));
  return valid(out)?out:null;
}
// A group is only made by explicitly picking rows. Resolve all incidence by
// node id (coincident coordinates alone do not establish a shared node).
function translationGroup(model,ids){
  const selected=new Set(Array.isArray(ids)?ids:[]);
  if(selected.size<2||selected.size!==ids.length||ids.some(n=>!Number.isSafeInteger(n)||n<1))
    throw Error('请明确选择两段以上不同的巷道。');
  const nodes=new Map(),members=new Set();
  const lo=[Infinity,Infinity,Infinity],hi=lo.map(v=>-v);
  for(const s of model.segments){
    if(!selected.has(s.airway_id))continue;
    if(s.role==='external')throw Error(id(s.airway_id)+' 是外部计算边界，请移出多选。');
    if(members.has(s.airway_id))throw Error('井巷编号重复，请核对当前版本。');
    members.add(s.airway_id);
    for(const side of ['start','end']){
      const key=s[side+'_node'],field=side+'_m',p=s[field];
      if(key==null||key===''||!valid(p))throw Error('井巷节点无效，请核对当前版本。');
      if(!nodes.has(key)){
        nodes.set(key,{airway_id:s.airway_id,field,value:p.slice()});
        for(let j=0;j<3;j++){lo[j]=Math.min(lo[j],p[j]);hi[j]=Math.max(hi[j],p[j]);}
      }
    }
  }
  if(members.size!==selected.size)throw Error('找不到全部所选巷道，请重新选择。');
  if(nodes.size>250)throw Error('选中的巷道超过 250 个不同节点，请分组平移。');
  const linked=[];
  for(const s of model.segments){
    let attached=false;
    for(const side of ['start','end']){
      const entry=nodes.get(s[side+'_node']);
      if(!entry)continue;
      const p=s[side+'_m'];
      if(!valid(p)||!same([entry.value],[p]))throw Error('共享节点坐标不一致，请先核对 '+id(s.airway_id)+'。');
      attached=true;
    }
    if(attached&&!members.has(s.airway_id))linked.push(s.airway_id);
  }
  return {members,nodes,linked,centre:mul(sum(lo,hi),.5),model};
}
function translateRows(model,group,offset){
  if(!group||group.model!==model||!valid(offset))throw Error('请核对当前模型与东、北、高三个平移量。');
  const points=new Map(),changes=[];
  for(const [key,entry] of group.nodes){
    const moved=shift(entry.value,offset);
    if(!valid(moved))throw Error('移动后的坐标超出允许范围。');
    if(same([entry.value],[moved]))continue;
    points.set(key,moved);
    changes.push({airway_id:entry.airway_id,field:entry.field,value:moved.slice()});
  }
  return {...applyAxes(model,points),changes};
}
function changedRows(model,segment,ends){
  if(!Array.isArray(ends)||ends.length!==2||!valid(ends[0])||!valid(ends[1]))
    throw Error('起点和终点必须分别提供三个有效的米制坐标。');
  const points=new Map([[segment.start_node,ends[0]],[segment.end_node,ends[1]]]);
  return applyAxes(model,points);
}
const frameFields=['u_axis','v_axis','cut_start','cut_end'];
const sameFrame=(a,b,tol)=>frameFields.every(k=>basis.every((_,j)=>Math.abs(a[k]?.[j]-b[k][j])<=tol));
// Match design_drifts.stations. A route has one initial up vector. Each
// common cut transfers its frame to the next axis, including unmoved axes.
function sectionFrames(model,rows){
  const result=rows.slice(),routes=new Map();
  if(!model.section_up)return result;
  rows.forEach((s,i)=>{
    const key=model.kind==='network'?s.airway_id:s.route??s.airway_id;
    if(!routes.has(key))routes.set(key,[]);
    routes.get(key).push(i);
  });
  for(const indices of routes.values()){
    indices.sort((i,j)=>rows[i].segment-rows[j].segment);
    const first=rows[indices[0]],origin=first.start_m,up=model.section_up[first.airway_id];
    if(!valid(up)||Math.hypot(...up)<=1e-12)throw Error(id(first.airway_id)+' 缺少有效的断面向上方向。');
    const axes=indices.map((index,j)=>{
      const s=rows[index],prev=rows[indices[j-1]],direction=model.section_up[s.airway_id];
      if(!valid(s.start_m)||!valid(s.end_m))throw Error(id(s.airway_id)+' 的轴线端点坐标无效。');
      if((s.segment??1)!==j+1||prev&&(prev.end_node!==s.start_node||!same([prev.end_m],[s.start_m])))
        throw Error(id(s.airway_id)+' 的巷道分段或节点不连续。');
      if(!valid(direction)||!same([up],[direction]))throw Error(id(s.airway_id)+' 的断面向上方向与首段不一致。');
      // sync_layout uses coordinates relative to the start of this route.
      const d=sub(sub(s.end_m,origin),sub(s.start_m,origin));
      if(!(Math.hypot(...d)>1e-12))throw Error(id(s.airway_id)+' 无法确定轴线方向。');
      return unit(d);
    });
    let u=cross(unit(up),axes[0]);
    if(Math.hypot(...u)<=1e-6)throw Error(id(first.airway_id)+' 轴线与断面向上方向近乎平行，请调整位置或核对竖井方向。');
    u=unit(u);
    const cuts=[axes[0]];
    for(let j=1;j<axes.length;j++){
      const normal=sum(axes[j-1],axes[j]);
      if(Math.hypot(...normal)<=1e-5)throw Error(id(rows[indices[j]].airway_id)+' 在接头处近乎原路折返，请调整位置。');
      cuts.push(unit(normal));
    }
    cuts.push(axes.at(-1));
    indices.forEach((index,j)=>{
      const s=rows[index],w=axes[j],t=axes[j-1]||w,a=cuts[j],b=cuts[j+1];
      u=unit(sub(u,mul(a,dot(u,w)/dot(a,t))));
      const v=unit(cross(w,u));
      if(indices.length>1&&s.section_xy_mm){
        // The two cut offsets along w must leave a positive generator
        // at every outline vertex (sync_layout.geometry, dr.MIN in metres).
        const slope=q=>dot(q,a)/dot(w,a)-dot(q,b)/dot(w,b);
        const du=slope(u),dv=slope(v),length=Math.hypot(...sub(s.end_m,s.start_m));
        if(s.section_xy_mm.some(([x,y])=>length+(x*du+y*dv)*.001<1e-5))
          throw Error(id(s.airway_id)+' 的接头重叠或出现折返，请减小位移。');
      }
      const frame={u_axis:u,v_axis:v,cut_start:a,cut_end:b};
      if(!sameFrame(s,frame,0))result[index]={...s,...frame};
    });
  }
  return result;
}
function applyAxes(model,points){
  const ids=[],frameIds=[];
  const rows=model.segments.map(s=>{
    const a=points.get(s.start_node)||s.start_m,b=points.get(s.end_node)||s.end_m;
    if(same([a,b],[s.start_m,s.end_m]))return s;
    const direction=sub(b,a),length=Math.hypot(...direction);
    if(!Number.isFinite(length)||length<1e-5||length>100000)throw Error(id(s.airway_id)+' 的轴长超出范围，请检查两端位置。');
    const row={...s,start_m:a,end_m:b,length_m:length};
    if(!model.section_up){
      // Legacy models do not carry the original placement conditions.
      const axis=unit(direction),old=unit(sub(s.end_m,s.start_m));
      const normal=unit(sum(old,axis));
      let u=sub(s.u_axis,mul(normal,2*dot(s.u_axis,normal)));
      if(Math.hypot(...sum(old,axis))<1e-7)u=s.u_axis;
      u=unit(sub(u,mul(axis,dot(axis,u))));
      if(!valid(u)||Math.hypot(...u)<.98)throw Error('断面方向不明确，请调整位移。');
      row.u_axis=u;row.v_axis=unit(cross(axis,u));
    }
    if(s.control&&Number.isFinite(s.control.position))row.control={...s.control,point_m:sum(a,mul(direction,s.control.position))};
    ids.push(s.airway_id);
    return row;
  });
  if(!model.section_up)return {rows,ids,frameIds};
  const framed=sectionFrames(model,rows);
  if(ids.length){
    const before=model.segments.every(s=>s.cut_start&&s.cut_end)?model.segments:sectionFrames(model,model.segments);
    framed.forEach((s,i)=>{
      if(rows[i]===model.segments[i]&&!sameFrame(before[i],s,1e-10))frameIds.push(s.airway_id);
    });
  }
  return {rows:framed,ids,frameIds};
}
// Keep the active handles visible even in a side view and on a short viewport.
// Always compute from the CSS anchor, never the previous translated position.
function barLift(points,x,bottom,w,h){
  let y=bottom;
  for(let i=0;i<=points.length;i++){
    const covered=points.filter(([u,v])=>u>=x-14&&u<=x+w+14&&v>=y-14&&v<=y+h+14);
    if(!covered.length)return Math.round(bottom-y);
    y=Math.floor(Math.min(...covered.map(p=>p[1]))-h-18);
    if(y<44)return null;
  }
  return null;
}
function attach({view,$,esc,state,paint,guard,mark,run,plan,toast,confirm,modal,close}){
  let tx=null,drag=null,host=null,strip=null,inputs=null;
  const canvas=view.canvas;
  const current=()=>!!tx;
  const blocked=()=>state().busy||$('dialog').open||$('rt').open;
  function validate(){
    const {session:s,latest,kind,selected}=state();
    if(!s||kind!=='mine'||latest||s.state!=='clean'||s.pending?.length||s.settling)
      throw Error('当前版本或工作副本有变化，先退出移动并核对保存。');
    if(tx&&(s.session!==tx.name||s.revision!==tx.revision||tx.s.airway_id!==selected))
      throw Error('当前方案或版本已改变，不能提交旧草稿。');
    return s;
  }
  const button=(k,t,title=t)=>'<button type="button" data-move="'+k+'" title="'+esc(title)+'">'+t+'</button>';
  function start(){
    if(tx)return;
    guard();
    const session=validate(),{model,selected}=state(),s=model.segments.find(r=>r.airway_id===selected);
    if(!s||s.role==='external')throw Error('外部计算边界不作为实体巷道移动。');
    const problem=view.cad?.guard?.();if(problem)throw Error(problem);
    const scope=view.cad?.explicit?.()||null;
    if(!scope&&view.cad)throw Error('请先选择“当前”或应用“多选”，再移动巷道。');
    const group=scope?.length>1?translationGroup(model,scope.map(k=>Number(k.slice(1)))):null;
    if(group&&!group.members.has(selected))throw Error('主选巷道已变化，请重新选择。');
    for(const key of scope||['v'+selected]){
      if(view.cad?.locked(key))throw Error(id(+key.slice(1))+' 已锁定，请先在外观中解锁。');
      if(view.cad?.hidden(key))throw Error(id(+key.slice(1))+' 已隐藏，请先恢复显示。');
    }
    const locked=group?.linked.find(n=>view.cad.locked('v'+n));
    if(locked!=null)throw Error('平移会带动已锁定的 '+id(locked)+'，请先解锁或更改选择。');
    if(model.kind==='report'&&!['report_drifts','layout_study'].includes(model.source_kind))
      throw Error('本类报告需要先核对来源，不能直接改动巷道。');
    const layout=model.kind==='report'&&model.source_kind==='report_drifts';
    view.cad?.close();
    // Keep group history in relative metres, independent of large ENZ origins.
    const points=group?[[0,0,0],[0,0,0]]:[s.start_m,s.end_m];
    tx={s,model,group,changes:[],name:session.session,revision:session.revision,layout,base:clone(points),ends:clone(points),
        part:1,undo:[],redo:[],ids:[],frameIds:[],invalid:false,alternative:{selection:group?[selected,...[...group.members].filter(n=>n!==selected)]:[selected]}};
    mark(true);
    $('app').classList.add('cad-moving');
    host=document.createElement('div');host.id='cadMove';
    const options=[['EN','EN 平面'],['EZ','EZ 平面'],['NZ','NZ 平面'],['E','仅东 E'],['N','仅北 N'],['Z','仅高 Z']];
    const partButtons=anchors.map((n,i)=>button('part'+i,n)).join('');
    const field=(k,v)=>'<input type="number" id="'+k+'" aria-label="'+v+'" step="any" autocomplete="off" inputmode="decimal">';
    host.innerHTML='<div class="mv-head"><b>移动巷道</b><span>'+id(selected)+'</span><strong title="'+esc(s.route)+'">'+esc(s.route)+'</strong>'+button('exit','×','退出移动 · Esc')+'</div>'+
      '<div class="mv-intro"><div><strong>'+esc(s.start_node)+' → '+esc(s.end_node)+'</strong>'+
      '<b id="mvCount"></b></div><small>'+(layout?'仅另建设计方案，保留报告原件':'先预览，确认后生成新版或另建方案')+'</small></div>'+
      '<div class="mv-scroll" tabindex="0" aria-label="移动参数">'+
      '<div class="mv-block"><div class="mv-seg">'+partButtons+'</div>'+
      '<div class="mv-two"><label>拖动方向<select id="mvPlane" title="自动跟随视图切换平面，手选后保持固定">'+
      '<optgroup label="跟随视图"><option value="auto">自动</option></optgroup><optgroup label="手选固定">'+
      options.map(([k,n])=>'<option value="'+k+'">'+n+'</option>').join('')+'</optgroup></select></label>'+
      '<label>捕捉间距 / m<select id="mvSnap"><option value="0">自由</option><option>0.01</option><option>0.1</option><option>0.5</option><option>1</option><option>5</option></select></label></div>'+
      '<div class="mv-caption">相对原位置偏移 / m</div><div class="mv-offset">'+['东 E','北 N','高 Z'].map((t,i)=>'<label>'+t+field('mvD'+i,t+' 偏移')+'</label>').join('')+'</div>'+
      '<small id="mvHint">拖动圆点调端点，拖动中间方块平移。Shift 限定单轴。</small></div>'+
      '<div class="mv-block"><details><summary>节点坐标 / m</summary><div class="mv-coords"><b></b><b>起点 A</b><b>终点 B</b>'+
      basis.map((n,i)=>'<span>'+n+'</span>'+field('mvA'+i,'起点 '+n)+field('mvB'+i,'终点 '+n)).join('')+'</div></details>'+
      (group?'':'<button type="button" data-move="bearing" id="mvSurveyLaunch" aria-haspopup="dialog">方位与坡度定位<span aria-hidden="true">↗</span></button>')+
      '<div class="mv-facts"><span>新轴长 <b id="mvLen"></b></span><span>坡度 <b id="mvGrade"></b></span></div></div>'+
      '<section id="mvGap" aria-label="移动前后最近巷道表面" hidden></section>'+
      '<div class="mv-block mv-reason"><small id="mvRows"></small>'+
      '<label>'+(session.teaching?'调整说明（选填）':'变更依据（必填）')+'<input id="mvReason" maxlength="256" placeholder="填写这次位置调整的原因"></label>'+
      '</div></div><small id="mvAlert" role="status"></small>'+
      '<div class="mv-actions">'+button('undo','撤销','撤销一次 · Ctrl+Z')+button('redo','重做','重做一次 · Ctrl+Y')+button('reset','复位')+button('preview','预览差异')+'</div>';
    $('detail').replaceChildren(host);$('detail').scrollTop=0;
    strip=document.createElement('div');strip.id='cadMoveBar';
    strip.innerHTML='<b>'+id(selected)+'</b><span id="mvStripText"></span>';
    $('viewport').append(strip);
    if(group){
      const n=group.members.size;
      host.dataset.group=String(n);
      host.querySelector('.mv-head b').textContent='整组平移';
      host.querySelector('.mv-head span').textContent=n+' 段';
      host.querySelector('.mv-head strong').textContent='';
      host.querySelector('.mv-intro strong').textContent=group.nodes.size+' 个选中节点';
      host.querySelector('.mv-seg').hidden=true;
      host.querySelector('.mv-two').style.marginTop='0';
      const coords=host.querySelector('.mv-coords');
      coords.hidden=true;coords.closest('details').hidden=true;
      host.querySelector('.mv-facts').hidden=true;
      for(const el of coords.querySelectorAll('input'))el.disabled=true;
      $('mvHint').textContent='拖动方块平移整组，Shift 限定单轴。共用节点只移动一次。';
      const card=coords.closest('.mv-block');
      const details=document.createElement('details'),summary=document.createElement('summary'),text=document.createElement('small');
      summary.textContent='已选巷道 · '+n+' 段';
      text.textContent=[...group.members].map(id).join('、');
      details.append(summary,text);details.id='mvMembers';details.open=n<=8;
      card.append(details);
      strip.querySelector('b').textContent='平移 '+n+' 段';
    }
    tx.gap=window.MineClearance.monitor(view,$('mvGap'),group?[...group.members]:[selected],()=>!tx||!!drag||blocked());
    inputs={A:basis.map((_,i)=>$('mvA'+i)),B:basis.map((_,i)=>$('mvB'+i)),D:basis.map((_,i)=>$('mvD'+i))};
    for(const box of [host,strip])box.addEventListener('click',click);
    for(const input of [...inputs.A,...inputs.B,...inputs.D]){
      input.onfocus=()=>{input.dataset.before=JSON.stringify(tx.ends);};
      input.oninput=()=>{
        input.dataset.before??=JSON.stringify(tx.ends);
        tx.editing=input;
        typed(input);
      };
      input.onblur=()=>{
        if(!tx)return;
        if(tx.editing===input)tx.editing=null;
        const before=input.dataset.before?JSON.parse(input.dataset.before):null;
        delete input.dataset.before;
        if(tx.invalid){
          // Intermediate keystrokes can be valid while the final number is not.
          const warning=$('mvAlert').textContent;
          if(set(before||clone(tx.ends)))message(warning+' 已恢复输入前的坐标。');
          return;
        }
        if(before)remember(before);
        sync();
      };
    }
    $('mvPlane').onchange=()=>{message('');sync();};
    $('mvSnap').onchange=()=>sync();
    for(const type of ['pointerover','pointerout','focusin','focusout']){
      $('mvRows').addEventListener(type,e=>{
        const n=Number(e.target.dataset.mvId);
        if(!tx||!n||drag)return;
        const next=type.endsWith('out')?null:n;
        if(tx.peek!==next){tx.peek=next;view.draw();}
      });
    }
    view.cadMoving=true;view.grips=draw;
    if(!view.layers.solid&&!view.layers.axis){view.layer('axis',true);view.syncLayers?.();}
    view.moveMembers=group?.members||null;
    if(group)view.cad.refresh();
    const [a,,b]=handles();
    if(group)view.fit();
    else if(Math.hypot(a[0]-b[0],a[1]-b[1])<82||[a,b].some(([x,y])=>x<40||x>view.w-52||y<62||y>view.h-88))view.focus();
    sync();view.draw();
    requestAnimationFrame(()=>{
      if(!tx||host?.parentElement!==$('detail'))return;
      if(matchMedia('(max-width:1000px)').matches)$('center').parentElement.scrollIntoView({block:'nearest'});
    });
  }
  function release(restore=true){
    if(!tx)return;
    const old=tx;
    old.gap.dispose();tx=null;
    if(drag&&canvas.hasPointerCapture?.(drag.id))canvas.releasePointerCapture(drag.id);
    drag=null;canvas.style.cursor='';
    host?.remove();strip?.remove();host=strip=inputs=null;
    $('app').classList.remove('cad-moving');
    mark(false);
    view.grips=null;view.cadMoving=false;view.moveMembers=null;
    if(restore){
      view.previewAxes(old.model.segments);paint();view.draw();
    }
  }
  function message(value){if(tx)$('mvAlert').textContent=value;}
  function remember(old){
    if(!tx||same(old,tx.ends))return;
    tx.undo.push(clone(old));if(tx.undo.length>60)tx.undo.shift();tx.redo=[];
    syncButtons();
  }
  function undo(reverse=false){
    if(!tx||drag)return;
    // An explicit toolbar undo can arrive before the number field loses focus.
    // Commit the whole typing gesture, not each intermediate digit.
    if(tx.editing)tx.editing.onblur();
    const [first,second]=reverse?[tx.redo,tx.undo]:[tx.undo,tx.redo];
    if(!first.length)return;
    const last=clone(tx.ends),invalid=tx.invalid;
    if(set(first.at(-1))){first.pop();second.push(last);syncButtons();}
    else{tx.invalid=invalid;syncButtons();}
  }
  function syncButtons(){
    if(!tx)return;
    tx.gap.update(tx.ids.length&&!tx.invalid?JSON.stringify(tx.ends):'');
    const pending=tx.editing&&!tx.invalid&&tx.editing.dataset.before!==JSON.stringify(tx.ends);
    host.querySelector('[data-move=undo]').disabled=!tx.undo.length&&!pending;
    host.querySelector('[data-move=preview]').disabled=!tx.ids.length||tx.invalid;
    host.querySelector('[data-move=reset]').disabled=!tx.ids.length;
    host.querySelector('[data-move=redo]').disabled=!!pending||!tx.redo.length;
  }
  function confirmChange(key,after){
    if(!tx||drag||blocked())return;
    const reset=key==='reset';
    const leave=()=>{
      const previous=tx.group;
      release();
      if(previous&&!after)view.cad?.resumePick([...previous.members].map(n=>'v'+n));
      after?.();
    };
    if(!tx.ids.length&&(reset||!$('mvReason').value.trim())){if(!reset)leave();return;}
    const owner=tx;
    confirm(reset,tx.s,tx.ids.length,()=>{
      if(tx!==owner||drag)return;
      if(!reset)return leave();
      const before=tx.ends;
      set(clone(tx.base));remember(before);
    },tx.group);
  }
  function statusLine(){
    const t=$('mvStripText'),select=$('mvPlane'),auto=select.options?.[0];
    const follow='自动 '+plane('auto');
    if(auto&&auto.textContent!==follow)auto.textContent=follow;
    const axes=select.value,mode=axes==='auto'?follow+' 平面':'固定 '+axes+(axes.length===2?' 平面':' 轴');
    const text=tx.group?mode+' · 联动 '+tx.group.linked.length+' 段':anchors[tx.part]+' · '+mode+(tx.ids.length?' · '+tx.ids.length+' 段':'')+
        (compactGrips(handles())?' · 仅当前手柄':'');
    if(t.textContent!==text)t.textContent=text;
  }
  function plane(key=$('mvPlane').value){
    if(key!=='auto')return key;
    const eye=(view.eye||[0,0,1]).map(Math.abs);
    return ['NZ','EZ','EN'][eye.indexOf(Math.max(...eye))];
  }
  function traceable(n){
    const key='v'+n,cad=view.cad;
    return !cad?.hidden(key)&&!cad?.excluded?.(key)&&!cad?.locked(key)&&!view.shade?.muted?.has(key);
  }
  function showRows(text,outside){
    const el=$('mvRows');
    el.classList.toggle('mv-band',!!outside.length);
    if(el.textContent===text)return;
    tx.peek=null;
    if(!view.pieces){el.textContent=text;return;}
    el.replaceChildren(...text.split(/(V\d+)/).map((part,i)=>{
      if(i%2===0)return part;
      const n=Number(part.slice(1));
      if(!traceable(n))return part;
      const span=document.createElement('span');
      span.dataset.mvId=n;span.tabIndex=0;span.textContent=part;
      span.title='在图上高亮 '+part+' 的可见轴线';
      return span;
    }));
  }
  function sync(writing=''){
    const {part,base,ends,ids,frameIds}=tx;
    const linkedFrames=frameIds.length?' 另有 '+frameIds.length+' 段断面联动。':'';
    const diff=ends.map((p,i)=>sub(p,base[i]));
    for(const key of ['A','B','D'])if(key!==writing){
      const p=key==='A'?ends[0]:key==='B'?ends[1]:part===0?diff[0]:part===2?diff[1]:mul(sum(...diff),.5);
      inputs[key].forEach((el,i)=>el.value=fmt(p[i]));
    }
    if(tx.group){
      const {linked}=tx.group;
      const outside=linked.filter(n=>view.cad.excluded('v'+n));
      $('mvCount').textContent='联动 '+linked.length+' 段';
      $('mvCount').title='所选巷道平移，未选中的连接段调整共用端点';
      const text=linked.length?'共用端点会带动 '+linked.map(id).join('、'):'没有其他相邻巷道。';
      showRows(text+(outside.length?'。其中 '+outside.map(id).join('、')+' 在筛选范围外。':'')+linkedFrames,outside);
      statusLine();syncButtons();return;
    }
    for(let i=0;i<3;i++)host.querySelector('[data-move=part'+i+']').setAttribute('aria-pressed',String(i===part));
    const v=sub(ends[1],ends[0]),h=Math.hypot(...v.slice(0,2));
    $('mvLen').textContent=Math.hypot(...v).toFixed(3)+' m';
    $('mvGrade').textContent=h<1e-6?'竖直':(100*v[2]/h).toFixed(2)+'%';
    const nodes=part===1?[tx.s.start_node,tx.s.end_node]:[part===0?tx.s.start_node:tx.s.end_node];
    const attached=tx.model.segments.filter(row=>row!==tx.s&&(nodes.includes(row.start_node)||nodes.includes(row.end_node)));
    $('mvCount').textContent=ids.length?'移动轴线 '+ids.length+' 段':attached.length?'关联 '+attached.length+' 段':'无相邻巷道';
    $('mvCount').title=attached.length?'共享端点会带动相邻巷道 '+attached.map(row=>id(row.airway_id)).join('、'):'当前所选部位没有共用节点';
    const text=ids.length?'本次调整　'+ids.map(id).join('、'):
      attached.length?'共享端点会带动 '+attached.map(row=>id(row.airway_id)).join('、'):'只移动所选巷道。';
    const outside=(ids.length?ids:attached.map(row=>row.airway_id)).filter(n=>view.cad?.excluded?.('v'+n));
    showRows(text+(outside.length?'。其中 '+outside.map(id).join('、')+' 在标高范围外，仍参与联动。':'')+linkedFrames,outside);
    statusLine();
    syncButtons();
  }
  function guardFrames(frameIds){
    const locked=frameIds.find(n=>view.cad?.locked('v'+n));
    if(locked!=null)throw Error('断面联动涉及已锁定的 '+id(locked)+'，请先解锁或调整位移。');
  }
  function inspect(points){
    if(!points.every(valid))throw Error('请输入完整、有效的米制坐标。');
    const preview=tx.group?translateRows(tx.model,tx.group,points[0]):changedRows(tx.model,tx.s,points);
    if(preview.ids.some(n=>view.cad?.locked('v'+n)))throw Error('关联巷道已锁定，请先解锁或改动另一端。');
    guardFrames(preview.frameIds);
    return preview;
  }
  function set(points,writing=''){
    try{
      const preview=inspect(points);
      view.previewAxes(preview.rows);
      tx.ends=points;tx.ids=preview.ids;tx.frameIds=preview.frameIds;tx.changes=preview.changes;tx.invalid=false;
      message('');sync(writing);return true;
    }catch(e){tx.invalid=true;message(e.message);syncButtons();return false;}
  }
  function typed(input){
    if(!tx)return;
    const type=input.id[2],i=+input.id.at(-1);
    const points=clone(tx.ends),p=input.valueAsNumber;
    if(!Number.isFinite(p)||inputs[type].some(el=>!Number.isFinite(el.valueAsNumber))){
      tx.invalid=true;message('请填完整数值，单位为米。');syncButtons();return;
    }
    if(type!=='D'){
      const j=type==='A'?0:1;
      points[j][i]=p;
    }else{
      const list=tx.part===1?[0,1]:[tx.part/2];
      const previous=list.reduce((n,j)=>n+(points[j][i]-tx.base[j][i]),0)/list.length;
      for(const j of list){
        if(tx.group)points[j][i]=p;
        else points[j][i]+=p-previous;
      }
    }
    set(points,type);
  }
  const screen=p=>view.at(sub(p,view.origin)).slice(0,2);
  function handles(){
    if(tx.group){
      const centre=screen(shift(tx.group.centre,tx.ends[0]));
      return [centre,centre,centre];
    }
    const [a,b]=tx.ends.map(screen);
    return [a,mul(sum(a,b),.5),b];
  }
  function draw(g){
    if(!tx)return;
    g.save();
    const pts=handles(),[a,m,b]=pts;
    strip.dataset.handles=JSON.stringify(pts);strip.dataset.affected=tx.ids.join(',');
    const path=(a,b,color,width)=>{
      g.strokeStyle=color;g.lineWidth=width;g.beginPath();g.moveTo(...a);g.lineTo(...b);g.stroke();
    };
    if(tx.group){
      const changed=new Set(tx.ids),selected=tx.group.members;
      if(changed.size&&!view.movePair){
        g.setLineDash([6,5]);
        for(const s of tx.model.segments)if(selected.has(s.airway_id))
          path(screen(s.start_m),screen(s.end_m),'#ffffffab',1.7);
        path(screen(tx.group.centre),m,'#ffd166',1.65);
        g.setLineDash([]);
      }
      for(const piece of view.pieces){
        const n=piece.row.airway_id;
        if(view.movePair&&!view.movePair.has(n)||(!selected.has(n)&&!changed.has(n))||view.cad.hidden('v'+n))continue;
        const start=view.at(piece.a),end=view.at(piece.b);
        if(!selected.has(n)){path(start,end,'#80e6db',2.2);continue;}
        path(start,end,'#0b1724',5.8);path(start,end,'#ffbf47',2.7);
        for(const [x,y] of [start,end]){
          g.fillStyle='#ffe0a0';g.beginPath();g.arc(x,y,3,0,Math.PI*2);g.fill();
          g.strokeStyle='#0b1724';g.lineWidth=1.3;g.stroke();
        }
      }
      strip.dataset.selected=[...selected].join(',');
    }else{
      if(tx.ids.length&&!view.movePair){
        g.setLineDash([6,5]);
        const line=tx.base.map(screen);
        path(...line,'#ffffff9e',1.6);
        for(let i=0;i<2;i++)path(line[i],pts[i*2],'#fcd786bf',1.5);
        g.setLineDash([]);
      }
      const involved=new Set(tx.ids);
      for(const piece of view.pieces)if(!view.movePair&&involved.has(piece.row.airway_id)&&piece.row.airway_id!==tx.s.airway_id&&!view.cad?.hidden('v'+piece.row.airway_id))
        path(view.at(piece.a),view.at(piece.b),'#80e6db',2.1);
      path(a,b,'#082634',5);path(a,b,'#78f4e7',2.2);
    }
    const n=tx.peek;
    if(n&&!drag&&!blocked()&&traceable(n)&&(!view.movePair||view.movePair.has(n))){
      const piece=view.pieces.find(p=>p.row.airway_id===n);
      if(piece&&(piece.row.role==='external'?view.layers.external!==false:view.layers.solid||view.layers.axis)){
        const start=view.at(piece.a),end=view.at(piece.b);
        g.save();g.lineCap='round';
        path(start,end,'#152231',8);path(start,end,'#fff383',4.5);
        // A shaft viewed end-on can sit entirely under an endpoint grip.
        if(Math.hypot(start[0]-end[0],start[1]-end[1])<16){
          g.beginPath();g.arc((start[0]+end[0])/2,(start[1]+end[1])/2,13,0,2*Math.PI);
          g.strokeStyle='#152231';g.lineWidth=5;g.stroke();
          g.strokeStyle='#fff383';g.lineWidth=2.5;g.stroke();
        }
        g.restore();
      }
    }
    tx.gap.draw(g,pts);
    const cramped=compactGrips(pts);
    for(const i of cramped?[tx.part]:[0,2,1]){
      const [x,y]=pts[i],r=i===1?7.4:7.8;
      if(!Number.isFinite(x+y))continue;
      g.beginPath();
      if(i===1)g.rect(x-r,y-r,r*2,r*2);
      else g.arc(x,y,r,0,2*Math.PI);
      g.lineWidth=3;g.strokeStyle='#092632';g.stroke();
      g.fillStyle=i===tx.part?'#ffcd74':'#94fff2';g.fill();
      g.lineWidth=1.5;g.strokeStyle='#fff';g.stroke();
      g.fillStyle='#082635';g.font='bold 11px "Segoe UI",sans-serif';g.textAlign='center';g.textBaseline='middle';
      g.fillText(i===0?'A':i===2?'B':'+',x,y+.7);
    }
    if(tx.group)strip.title='拖动方块平移整组，金色为选中轴线，青色为联动轴线。';
    else if(cramped)strip.title='当前投影视角下手柄重合。切换视角、放大，或在右侧选择要移动的部位。';
    else strip.title='圆点调端点，中间方块平移，Shift 限定单轴。';
    if(!drag)statusLine();
    const box=strip.getBoundingClientRect?.();
    if(box?.width&&box.height){
      const frame=canvas.getBoundingClientRect(),x=box.left-frame.left,y=box.top-frame.top+(tx.lift||0);
      const lift=barLift(cramped?[pts[tx.part]]:pts,x,y,box.width,box.height);
      if(tx.lift!==lift){
        strip.style.visibility=lift===null?'hidden':'';
        strip.style.translate=lift?'0 -'+lift+'px':'';
        tx.lift=lift;
      }
    }
    g.restore();
  }
  function coords(e){
    const r=canvas.getBoundingClientRect();
    return [(e.clientX-r.left)*view.w/(r.width||1),(e.clientY-r.top)*view.h/(r.height||1)];
  }
  // Never hit an invisible endpoint. With a short projected segment the
  // same active grip is used both for drawing and hit testing.
  const compactGrips=pts=>Math.hypot(...sub(pts[0],pts[2]))<46;
  function hit(e){
    const point=coords(e),pts=handles(),rad=e.pointerType==='touch'?21:14;
    const [a,m,b]=pts;
    if(compactGrips(pts))return Math.hypot(...sub(point,pts[tx.part]))<=rad?tx.part:-1;
    let best=rad,near=-1;
    pts.forEach((p,i)=>{const d=Math.hypot(...sub(point,p));if(d<=best){best=d;near=i;}});
    if(near>=0)return near;
    const ab=sub(b,a),ratio=dot(sub(point,a),ab)/(dot(ab,ab)||1);
    return ratio>0&&ratio<1&&Math.hypot(...sub(point,sum(a,mul(ab,ratio))))<7?1:-1;
  }
  const stop=e=>{e.stopImmediatePropagation();e.preventDefault();};
  function begin(e){
    if(!tx||blocked())return;
    if(drag){stop(e);return;}
    if(e.button!==0||view.drag?.size)return;
    const part=hit(e);
    if(part<0)return;
    stop(e);
    document.activeElement?.blur();
    tx.peek=null;tx.part=part;
    const mode=plane(),step=Number($('mvSnap').value),start=coords(e);
    sync();
    if(!delta(view.right,view.down,view.s,0,0,mode,step)){
      message('当前视角与方向重合。请切换到轴测或选择“自动”跟随视图平面。');
      toast('看不到该方向，请切换角度或拖动方向。',true);view.draw();return;
    }
    drag={id:e.pointerId,start,old:clone(tx.ends),part,mode,step,right:view.right.slice(),down:view.down.slice(),scale:view.s};
    if(e.isTrusted)try{canvas.setPointerCapture(e.pointerId);}catch{drag=null;return;}
    canvas.style.cursor='grabbing';view.draw();
  }
  function move(e){
    if(!tx)return;
    if(!drag){
      if(!view.drag?.size)canvas.style.cursor=hit(e)>=0?'grab':'';
      return;
    }
    if(e.pointerId!==drag.id)return;
    stop(e);
    const [x,y]=sub(coords(e),drag.start);
    const d=delta(drag.right,drag.down,drag.scale,x,y,drag.mode,drag.step,e.shiftKey);
    if(!d)return;
    set(drag.old.map((p,i)=>i*2===drag.part||drag.part===1?shift(p,d):p.slice()));
  }
  function end(e,cancel=false){
    if(!drag||(e&&e.pointerId!==drag.id))return;
    if(e)stop(e);
    const d=drag;drag=null;
    if(canvas.hasPointerCapture?.(d.id))canvas.releasePointerCapture(d.id);
    canvas.style.cursor='';
    if(cancel||tx.invalid){const text=$('mvAlert').textContent;set(d.old);if(!cancel)message(text);}
    else remember(d.old);
  }
  canvas.addEventListener('pointerdown',begin,true);
  canvas.addEventListener('pointermove',move,true);
  canvas.addEventListener('pointerup',e=>end(e),true);
  for(const type of ['pointercancel','lostpointercapture'])canvas.addEventListener(type,e=>end(e,true),true);
  canvas.addEventListener('wheel',e=>{if(drag)stop(e);},{capture:true,passive:false});
  window.addEventListener('blur',()=>{if(drag)end(null,true);if(tx?.peek){tx.peek=null;view.draw();}});
  function positionDialog(){
    if(!tx||tx.group||blocked()||drag)return;
    validate();
    const owner=tx,original=clone(tx.ends),before=lineSurvey(original);
    const vertical=before.distance===0;
    const entry=(key,label,unit)=>'<label><span>'+label+' / '+unit+'</span><input type="number" inputmode="decimal" step="any" autocomplete="off" id="'+key+'"></label>';
    const row=(k,n)=>'<div><span>'+n+'</span><span id="svPrev'+k+'"></span><b id="svNext'+k+'"></b></div>';
    const endpoint=i=>'<button type="button" data-hold="'+i+'"><b>固定'+(i?'终点 B':'起点 A')+'</b><small>'+esc(String(i?tx.s.end_node:tx.s.start_node))+'</small></button>';
    modal('按方位和坡度定位 · '+id(tx.s.airway_id),
      '<div id="mvSurvey"><div class="sv-fix" role="group" aria-label="保持哪个端点不动">'+endpoint(0)+endpoint(1)+'</div>'+
      '<div class="sv-form"><div>'+entry('svDistance','水平长','m')+entry('svAngle','方位角','°')+
      '<div class="sv-rise"><select id="svMode" aria-label="高差或坡度单位"><option value="percent">坡度 / %</option><option value="permille">坡度 / ‰</option><option value="rise">高差 / m</option></select>'+
      '<input id="svValue" type="number" step="any" inputmode="decimal" autocomplete="off"></div></div>'+
      '<div class="sv-compass"><svg viewBox="0 0 116 116" aria-hidden="true"><circle cx="58" cy="58" r="39" fill="none" stroke="var(--border)"/>'+
      '<g fill="currentColor" font-size="11" text-anchor="middle"><text x="58" y="13">北</text><text x="108" y="62">东</text>'+
      '<text x="58" y="113">南</text><text x="8" y="62">西</text></g>'+
      '<path d="M58 19V97M19 58H97" stroke="var(--border)"/>'+
      '<path id="svOldAxis" d="M58 58V23" stroke="var(--muted)" stroke-width="2" stroke-dasharray="4 4"/>'+
      '<path id="svNewAxis" d="M56.6 58V35H51L58 20L65 35H59.4V58Z" fill="var(--brand)"/>'+
      '<circle cx="58" cy="58" r="4" fill="var(--brand)"/></svg><b id="svAngleText"></b></div></div>'+
      '<p class="sv-note">从北顺时针量方位，按 A → B 计坡，向上为正。竖直时填水平长 0 和高差。</p>'+
      '<div class="sv-result"><div><b id="svEnd"></b><span>当前 / m</span><span>调整后 / m</span></div>'+
      row('E','东 E')+row('N','北 N')+row('Z','高 Z')+'</div>'+
      '<div class="sv-values"><span>轴长 <b id="svLength"></b></span><span>高差 <b id="svRise"></b></span><span>坡度 <b id="svGrade"></b></span></div>'+
      '<div id="svNote" role="status"></div></div>',
      '<button type="button" class="framed" data-do="close">取消</button><button type="button" id="svUse" class="primary">放到图上</button>');
    let base=tx.part===0?1:0,kind=vertical?'rise':'percent';
    const area=$('mvSurvey'),length=$('svDistance'),angle=$('svAngle'),grade=$('svValue'),mode=$('svMode'),use=$('svUse');
    const clean=new Map(),note=$('svNote');
    const read=input=>clean.get(input)?.text===input.value?clean.get(input).value:input.valueAsNumber;
    function fillNumber(input,v){
      input.value=Number.isFinite(v)?String(Number(v.toPrecision(13))):'';
      clean.set(input,{text:input.value,value:v});
    }
    function needle(key,direction){
      $(key).style.display=Number.isFinite(direction)?'':'none';
      if(Number.isFinite(direction))$(key).setAttribute('transform','rotate('+direction+' 58 58)');
    }
    needle('svOldAxis',before.azimuth);
    fillNumber(length,before.distance);fillNumber(angle,before.azimuth);
    angle.placeholder='输入方位';fillNumber(grade,before[kind]);mode.value=kind;
    function update(){
      if(tx!==owner||!$('dialog').open)return null;
      const to=1-base,point=original[to],distance=read(length);
      area.querySelectorAll('[data-hold]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.hold)===base)));
      $('svEnd').textContent=to?'终点 B':'起点 A';
      angle.disabled=distance===0;
      grade.setAttribute('aria-label',mode.selectedOptions[0].textContent);
      basis.forEach((k,i)=>{$('svPrev'+k).textContent=fmt(point[i]);$('svNext'+k).textContent='—';});
      use.disabled=true;note.dataset.error='false';
      const bearing=read(angle);
      const visible=Number.isFinite(bearing)&&bearing>=0&&bearing<=360&&distance>0;
      $('svAngleText').textContent=distance===0?'竖直':visible?'A → B　'+fmt(bearing%360)+'°':'—';
      needle('svNewAxis',visible?bearing:null);
      $('svLength').textContent=$('svRise').textContent=$('svGrade').textContent='—';
      try{
        const points=surveyEndpoints(original,{fixed:base?'B':'A',distance,azimuth:bearing,mode:kind,value:read(grade)});
        const s=lineSurvey(points);
        basis.forEach((k,i)=>{$('svNext'+k).textContent=fmt(points[to][i]);});
        $('svLength').textContent=fmt(s.length)+' m';
        $('svRise').textContent=(s.rise>0?'+':'')+fmt(s.rise)+' m';
        $('svGrade').textContent=s.percent===null?'竖直':Number(s.percent.toFixed(4))+'%';
        if(same(points,original)){note.textContent='修改参数后可放到图上查看。';return null;}
        const problem=view.cad?.guard?.();if(problem)throw Error(problem);
        const r=inspect(points);
        const extra=r.frameIds.length?' · 另有 '+r.frameIds.length+' 段断面联动':'';
        note.textContent='本次移动共涉及 '+r.ids.length+' 段轴线'+extra+'。仅更新图上位置，可以撤销。';
        use.disabled=false;
        return points;
      }catch(error){note.textContent=error.message;note.dataset.error='true';return null;}
    }
    mode.onchange=()=>{
      const v=read(grade),d=read(length),prev=kind;
      kind=mode.value;
      let converted=null;
      if(Number.isFinite(v)){
        if(prev!=='rise'&&kind!=='rise')converted=prev==='percent'?v*10:v/10;
        else if(d>0&&Number.isFinite(d)){
          const ratio=k=>k==='percent'?100:1000;
          converted=kind==='rise'?v*d/ratio(prev):v*ratio(kind)/d;
        }
        if(v===before[prev]&&(d===before.distance||!d&&kind==='rise'))converted=before[kind];
      }
      fillNumber(grade,converted);update();
    };
    for(const input of [length,angle,grade]){
      input.oninput=update;
      input.onkeydown=e=>{
        if(e.key==='Enter'&&!e.repeat&&!e.isComposing&&e.keyCode!==229){e.preventDefault();if(!use.disabled)use.click();}
      };
    }
    for(const hold of area.querySelectorAll('[data-hold]'))hold.onclick=()=>{base=Number(hold.dataset.hold);update();};
    use.onclick=()=>{
      const points=update();
      if(!points||tx!==owner||state().busy||!same(tx.ends,original))return;
      try{validate();}catch(err){note.textContent=err.message;note.dataset.error='true';return;}
      const oldPart=tx.part;
      tx.part=base?0:2;
      if(!set(points)){tx.part=oldPart;return;}
      remember(original);
      close();
      const [p,,q]=handles();
      if([p,q].some(([x,y])=>x<36||y<60||x>view.w-50||y>view.h-70))view.focus();
      $('mvSurveyLaunch').focus({preventScroll:true});
    };
    update();length.focus();length.select();
  }
  function click(e){
    const key=e.target.closest('[data-move]')?.dataset.move;
    if(!key||!tx||drag||blocked())return;
    if(key==='bearing'){
      try{positionDialog();}catch(error){message(error.message);}
      return;
    }
    if(key==='exit'||key==='reset')return confirmChange(key);
    if(key==='undo'||key==='redo')return undo(key==='redo');
    if(!tx.group&&key.startsWith('part')){tx.part=+key.at(-1);set(clone(tx.ends));view.draw();return;}
    if(key==='preview')return run('正在核对联动巷道',async()=>{
      const active=validate();
      if(tx.invalid||!tx.ids.length)throw Error('请先设置有效位移。');
      if(tx.ids.some(n=>view.cad?.locked('v'+n)))throw Error('关联巷道已锁定。');
      guardFrames(tx.frameIds);
      const reason=$('mvReason').value.trim();
      if(!active.teaching&&!reason)throw Error('请填写本次变更依据。');
      const changes=tx.group?tx.changes:tx.ends.flatMap((p,i)=>same([p],[tx.base[i]])?[]:
        [{airway_id:tx.s.airway_id,field:i?'end_m':'start_m',value:p.slice()}]);
      const summary=tx.group?('整组平移 '+tx.group.members.size+' 段巷道，联动 '+tx.group.linked.length+' 段'):'移动巷道 '+id(tx.s.airway_id);
      await plan(changes,reason||summary,tx.layout,tx.alternative);
    });
  }
  document.addEventListener('keydown',e=>{
    if(!tx||blocked()||e.isComposing||e.keyCode===229||e.target.id==='filter')return;
    // Capture precedes the key handler inside the rotation control's shadow root.
    if(e.composedPath().some(el=>el.matches?.('[data-view-turn],[data-cad]')))return;
    if(e.key==='Escape'){stop(e);if(drag)end(null,true);else confirmChange('exit');return;}
    if(e.target.closest?.('input,textarea,select,[contenteditable=true]'))return;
    if((e.ctrlKey||e.metaKey)&&['z','y'].includes(e.key.toLowerCase())){
      stop(e);undo(e.shiftKey||e.key.toLowerCase()==='y');
    }
  },true);
  return {current,start,release,leave:next=>confirmChange('exit',next),
    checkFrames:()=>{if(tx)guardFrames(tx.frameIds);}};
}
// Only visible, unlocked segments are supplied by the view. A conflicting
// node ID remains ambiguous even if a later occurrence matches the first.
function measureNodes(segments){
  const nodes=new Map(),conflicts=new Set();
  for(const s of segments){
    if(!s||s.role==='external')continue;
    for(const side of ['start','end']){
      const key=s[side+'_node'],point=s[side+'_m'];
      if(!(typeof key==='string'?key.trim():Number.isSafeInteger(key))||!valid(point))continue;
      const id=String(key);
      if(conflicts.has(id))continue;
      let node=nodes.get(id);
      if(!node){
        node={id,point:point.slice(),airways:[]};
        nodes.set(id,node);
      }else if(!same([node.point],[point])){
        nodes.delete(id);
        conflicts.add(id);
        continue;
      }
      if(Number.isSafeInteger(s.airway_id)&&!node.airways.includes(s.airway_id))node.airways.push(s.airway_id);
    }
  }
  return {nodes,conflicts:conflicts.size};
}
function measurePair(a,b){
  if(!valid(a)||!valid(b))throw Error('量距需要两个有效的米制节点坐标。');
  const [east,north,rise]=sub(b,a);
  return {east,north,rise,plan:Math.hypot(east,north),distance:Math.hypot(east,north,rise)};
}
function measureHits(nodes,project,x,y,radius=10){
  if(![x,y,radius].every(Number.isFinite)||radius<0)return [];
  const hits=[];
  for(const [id,node] of nodes){
    if(!valid(node?.point))continue;
    const p=project(node.point);
    if(!Array.isArray(p)||p.length!==3||!basis.every((_,i)=>Number.isFinite(p[i])))continue;
    const d=Math.hypot(p[0]-x,p[1]-y);
    if(d<=radius)hits.push({id,d,z:node.point[2]});
  }
  hits.sort((a,b)=>a.d-b.d||b.z-a.z||(a.id<b.id?-1:a.id>b.id?1:0));
  return hits.map(h=>h.id);
}
window.MineMove={attach,barLift,delta,lineSurvey,surveyEndpoints,changedRows,sectionFrames,translationGroup,translateRows,measureNodes,measurePair,measureHits};
})();
