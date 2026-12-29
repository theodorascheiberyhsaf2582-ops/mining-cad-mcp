/* Shared by the offline report, WebView2, MCP App and the temporary local panel. */
(() => {
'use strict';
const esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const identifier=n=>'V'+String(Number(n)).padStart(3,'0');
const fmt=(n,d=3,sign=false)=>{
  if(!Number.isFinite(n))return '—';
  if(n===0||Object.is(n,-0))return '0';
  if(Math.abs(n)<10**(-d))return (sign&&n>0?'+':'')+n.toExponential(3);
  return (sign&&n>0?'+':'')+n.toLocaleString('zh-CN',{maximumFractionDigits:d});
};
const val=(x,diff=false)=>{
  if(x==null)return '—';
  if(Array.isArray(x))return '<span class="mc-vector">'+x.map(k=>'<span title="'+esc(k)+'">'+fmt(k,5,diff)+'</span>').join('<wbr>')+'</span>';
  return typeof x==='number'?'<span title="'+esc(x)+'">'+fmt(x,6,diff)+'</span>':esc(x);
};
const group={geometry:'几何',parameters:'参数',controls:'通风设施',joints:'巷道接头',quantity:'体积分摊',independent:'独立试算',saved:'VSM 存档',name:'风路名'};
const main=(o,k)=>k==='A'?'基准':o.no==null?'修改预览':'对比';
function stamp(o,k){
  const draft=o.no==null;
  const side=draft?'当前草案':o.session+' · 第 '+o.no+' 版';
  const flow=({none:'无风量结果',independent:'独立试算',saved:'另有 VSM 存档'})[o.flow_source]||'待核';
  return '<div class="mc-source"><em>'+k+'</em><b>'+esc(side)+'</b><small>'+main(o,k)+' · '+flow+' · '+esc(o.revision.slice(0,12))+'</small></div>';
}
function stamps(r){
  return '<div class="mc-stamps">'+stamp(r.base,'A')+'<span class="mc-arrow">→</span>'+stamp(r.target,'B')+'</div>';
}
function parameterNote(s){
  // Show the selected airway's inputs. Trial results and calculated resistance stay separate.
  const parts=[];
  for(const [key,label,unit] of [['k_kg_m3','摩擦系数','kg/m³'],['width_m','通风宽度','m'],
    ['height_m','通风高度','m'],['fixed_flow_m3s','固定风量','m³/s'],['vent_area_m2','通风断面积','m²']]){
    const change=s?.fields?.[key];
    if(!change)continue;
    const {before:a,after:b}=change;
    if(a===b||![a,b].every(v=>Number.isFinite(v)||(key==='fixed_flow_m3s'&&v===null)))continue;
    let left=a===null?'未设':fmt(a,6),right=b===null?'未设':fmt(b,6);
    if(left===right){left=String(a);right=String(b);}
    parts.push(label+' '+left+' → '+right+'\u00a0'+unit);
  }
  return parts.length?' · '+parts.slice(0,2).join(' · ')+(parts.length>2?' · 另 '+(parts.length-2)+' 项见明细':''):'';
}
function metrics(r){
  const s=r.summary;
  const tile=(label,n,unit,hint)=>'<div class="mc-metric"><span>'+label+'</span><b>'+n+'<i>'+unit+'</i></b><small>'+hint+'</small></div>';
  const delta=(label,row,units)=>tile(label,fmt(row.delta,3,true),units,fmt(row.before)+' → '+fmt(row.after));
  return '<div class="mc-metrics">'+tile('有变化的风路',s.changed,'/ '+s.airways,'几何 '+s.geometry+' 段 · 参数 '+s.parameters+' 段'+(s.joints?' · 接头影响 '+s.joints+' 段':'')+(s.controls?' · 设施 '+s.controls+' 段':'')+(s.quantity?' · 体积 '+s.quantity+' 段':''))+
    delta(s.external_ids?'实体轴长变化':'轴长合计变化',s.length_m,'m')+delta(s.external_ids?'实体直棱柱变化':'直棱柱合计变化',s.prism_m3,'m³')+
    (Number.isFinite(s.max_independent_delta_m3s)?
      tile('最大试算风量差',fmt(s.max_independent_delta_m3s),'m³/s','独立试算变化 '+s.independent+' 段'):
      tile('最大试算风量差','暂无对比','','需两版同段的试算风量'))+'</div>'+
    (s.union_m3?'<div class="mc-metrics mc-volumes" aria-label="井巷几何量变化">'+
      delta('合并体积变化',s.union_m3,'m³')+delta('分段毛量变化',s.gross_m3,'m³')+
      delta('重复量变化',s.deduction_m3,'m³')+
      tile('相交段对',s.pairs.before+' → '+s.pairs.after,'对',r.mode==='draft'?'B 为 DXF 预览，待回读':'两版 3DMine 断面')+
      '</div>':'');
}
const planes={iso:'轴测',xy:'平面',xz:'正视',yz:'侧视'};
const impactLabel={direct:'所选巷道',adjacent:'联动巷道',section:'断面联动',other:'其他变化'};
function movementGroups(changes,selection){
  const selected=new Set(selection);
  if(!selected.size)return new Map();
  // Quantities and trial flows can change far beyond the translated axes.
  // Classify actual node displacements independently from those effects.
  return new Map(changes.map(s=>[s.airway_id,selected.has(s.airway_id)?'direct':
    s.moved_m>0?'adjacent':s.groups?.includes('joints')||s.fields?.profile_change?'section':'other']));
}
function impactChoices(impact){
  if(!impact.size)return '';
  const items={all:'全部变化',...impactLabel};
  return '<div class="mc-impact" role="group" aria-label="按移动影响筛选">'+Object.entries(items).map(([key,name])=>{
    const n=key==='all'?impact.size:[...impact.values()].filter(m=>m===key).length;
    return n?'<button type="button" data-impact="'+key+'" aria-pressed="'+(key==='all')+'">'+name+' <b>'+n+'</b></button>':'';
  }).join('')+'</div>';
}
function displacement(s){
  if(!s||!s.moved_m)return '';
  const points=s.before_axis.map((p,i)=>s.after_axis[i].map((v,j)=>v-p[j]));
  const numbers=delta=>delta.map((d,i)=>'<span>'+['东','北','高'][i]+' <b>'+fmt(d,6,true)+'</b></span>').join('');
  const common=points[0].every((d,i)=>Math.abs(d-points[1][i])<1e-8&&
    Math.round(d*1e6)===Math.round(points[1][i]*1e6)&&(d===0)===(points[1][i]===0));
  const parts=common?[['两端',points[0]]]:points.map((delta,i)=>[i===0?'起点':'终点',delta]);
  return '<div class="mc-shift"><span>位移 / m</span>'+parts.map(([label,values])=>'<div><strong>'+label+'</strong>'+numbers(values)+'</div>').join('')+'</div>';
}
// The context always follows B, even if an impact or field filter hides a
// connected change. The gold overlay is reserved for the visible A axes.
function contextAxes(report){
  const changed=new Map(report.changes.map(s=>[s.airway_id,s.after_axis]));
  return report.axes.map(([id,a,b])=>[id,...(changed.get(id)||[a,b])]);
}
function projection([x,y,z],plane){
  if(plane==='xy')return [x,-y];
  if(plane==='xz')return [x,-z];
  if(plane==='yz')return [y,-z];
  return [(x+y)*Math.SQRT1_2,(x-y)*.38-z*Math.sqrt(1-2*.38**2)];
}
function inspectPoints(s){
  if(!s)return [];
  const pairs=s.before_axis.map((a,i)=>({a,b:s.after_axis[i],key:i?'end':'start',name:i?'终点':'起点'}));
  const point=s.fields?.control_point_m;
  if(point)pairs.push({key:'facility',name:'设施',a:point.before,b:point.after});
  return pairs.filter(({a,b})=>a&&b&&a.some((v,i)=>v!==b[i])).map(o=>{
    const d=o.b.map((v,i)=>v-o.a[i]);
    return {...o,d,distance:Math.hypot(...d)};
  });
}
function projectionInfo(point,plane,scale){
  const size=k=>Math.hypot(...projection(point.d,k));
  const best=['xy','xz','yz'].sort((a,b)=>size(b)-size(a))[0];
  const gap=size(plane),pixels=gap*scale;
  return {gap,pixels,best,hidden:gap<=point.distance*1e-10,small:pixels<1};
}
function compareScene(report,plane,chosen,local,detail,w,h){
  const axes=contextAxes(report),points=inspectPoints(chosen);
  const pin=points.find(p=>p.key===detail);
  const focus=pin&& !projectionInfo(pin,plane,1).hidden;
  const shapes=chosen&&(local||pin)?[...chosen.before_axis,...chosen.after_axis]:
    [...report.axes.flatMap(a=>a.slice(1)),...axes.flatMap(a=>a.slice(1))];
  const target=focus?[pin.a,pin.b]:shapes;
  const origin=target[0]||[0,0,0];
  const view=p=>projection(p.map((v,i)=>v-origin[i]),plane);
  const flat=target.length?target.map(view):[[0,0]];
  const [[l,r],[t,b]]=[0,1].map(i=>{const values=flat.map(p=>p[i]);return [Math.min(...values),Math.max(...values)];});
  const min=focus?1e-10:.5;
  const scale=Math.min((w-(focus?112:76))/Math.max(min,r-l),(h-(focus?84:64))/Math.max(min,b-t));
  const xy=p=>{const [u,v]=view(p);return [w/2+(u-(l+r)/2)*scale,h/2+(v-(t+b)/2)*scale];};
  return {axes,points,pin,xy,scale};
}
// Clip before serialising to SVG. A millimetre detail can put the rest of
// the mine millions of screen units outside the current viewport.
function clipAxis([[x,y],[u,v]],w,h,margin=14){
  let lo=0,hi=1;
  const dx=u-x,dy=v-y;
  for(const [p,q] of [[-dx,x+margin],[dx,w+margin-x],[-dy,y+margin],[dy,h+margin-y]]){
    if(!p){if(q<0)return null;continue;}
    if(p<0)lo=Math.max(lo,q/p);else hi=Math.min(hi,q/p);
    if(lo>hi)return null;
  }
  return [[x+dx*lo,y+dy*lo],[x+dx*hi,y+dy*hi]];
}
function nearby(lines,x,y,tol=9){
  const result=new Map();
  for(const {id,xy:[[a,b],[c,d]]} of lines){
    const dx=c-a,dy=d-b;
    const k=Math.max(0,Math.min(1,((x-a)*dx+(y-b)*dy)/(dx*dx+dy*dy||1)));
    const distance=Math.hypot(x-a-k*dx,y-b-k*dy);
    if(distance<=tol&&distance<(result.get(id)??Infinity))result.set(id,distance);
  }
  return [...result].sort((a,b)=>a[1]-b[1]||a[0]-b[0]).map(k=>k[0]);
}
function probeHint(scene,plane){
  const {pin,points,scale}=scene;
  if(!points.length)return '';
  const choices=points.map(p=>({point:p,...projectionInfo(p,plane,scale)}));
  const chosen=choices.find(r=>r.point===pin)||choices.find(r=>r.hidden)||choices.find(r=>r.small);
  const metric=n=>fmt(n,6)+' m'+(scaleLabel(scale).m<.1?'（'+fmt(n*1000,3)+' mm）':'');
  const message=!chosen?'':chosen.hidden?'该视角两点重合':chosen.small?'图上间距不足 1 像素':'投影间距 '+metric(chosen.gap);
  const axis=chosen?chosen.point.name+'位移 '+metric(chosen.point.distance):'';
  const hint=chosen?'<span>'+esc(axis+' · '+message)+'</span>':'';
  const change=chosen?.hidden?'<button type="button" data-best="'+chosen.best+'" data-pin="'+chosen.point.key+'">切换至'+planes[chosen.best]+'</button>':'';
  const list=points.map(p=>'<button type="button" data-pin="'+p.key+'" aria-pressed="'+(p===pin)+'" title="查看'+p.name+'位置前后差异">'+p.name+'</button>').join('');
  return '<div class="mc-probe"><span>局部放大</span>'+list+hint+change+'</div>';
}
function jointNote(s){
  if(!s?.groups?.includes('joints'))return '';
  const changes=[];
  for(const [key,label] of [['start_cut_normal','起点'],['end_cut_normal','终点']]){
    const cut=s.fields[key];
    if(!cut)continue;
    const degrees=2*Math.asin(Math.min(1,Math.hypot(...cut.delta)/2))*180/Math.PI;
    changes.push(label+'接头转动 '+fmt(degrees,5)+'°');
  }
  return '<div class="mc-control"><strong>'+(!s.moved_m?'端点未移动，断面联动':'接头变化')+'</strong>'+changes.map(t=>'<span>'+esc(t)+'</span>').join('')+'</div>';
}
function controlNote(s){
  if(!s?.groups.includes('controls'))return '';
  const name=s.fields.control_kind,state=s.fields.control_state;
  const role=name?.before==null&&name?.after?'新增'+name.after:name?.after==null&&name?.before?'拆除'+name.before:
    name?name.before+' → '+name.after:s.facility?.label||'通风设施';
  const where=s.fields.control_position;
  const ratio=v=>v==null?'—':fmt(v*100,4)+'%';
  return '<div class="mc-control"><strong>'+esc(role)+'</strong>'+
    (state?'<span>状态　'+esc((state.before??'—')+' → '+(state.after??'—'))+'</span>':'')+
    (where?'<span>距设计起点　'+ratio(where.before)+' → '+ratio(where.after)+'</span>':'')+
    (s.fields.control_point_m?.delta?'<span>设施位移　'+fmt(Math.hypot(...s.fields.control_point_m.delta),6)+' m</span>':'')+'</div>';
}
function motionArrow(a,b){
  if(!a||!b)return '';
  const dx=b[0]-a[0],dy=b[1]-a[1],span=Math.hypot(dx,dy);
  if(!Number.isFinite(span)||span<31)return '';
  const ux=dx/span,uy=dy/span;
  const offset=(t,n=0)=>[a[0]+t*ux-n*uy,a[1]+t*uy+n*ux].join(' ');
  const shaft='M'+offset(10)+' L'+offset(span-9);
  const tip='M'+offset(span-16,4.5)+' L'+offset(span-9)+' L'+offset(span-16,-4.5);
  return '<g data-motion="A-B" pointer-events="none" fill="none" stroke-linejoin="round" stroke-linecap="round">'+
    '<path d="'+shaft+' '+tip+'" stroke="#051521" stroke-width="4.2"/>'+
    '<path d="'+shaft+'" stroke="#e9f9ff" stroke-width="1.6" stroke-dasharray="4 4"/>'+
    '<path d="'+tip+'" stroke="#fff" stroke-width="2.2"/></g>';
}
function motionLegend(a,b,feature,arrow){
  const src='<span class="mc-symbol"><b>○</b>A 原位置</span>';
  const dst='<span class="mc-symbol mc-symbol-end"><b>◆</b>B 新位置</span>';
  const dir=arrow?'<span class="mc-motion"><svg viewBox="0 0 32 14" aria-hidden="true"><path d="M1 7H29" stroke-dasharray="4 3"/><path d="M21 2L29 7L21 12"/></svg>位移方向</span>':'';
  return (a||b?((a?src:'')+(b?dst:'')+dir):'')+(feature?'<span>灰线为巷道轴线</span>':'<span>灰线为 B 全网</span>');
}
function scaleLabel(scale){
  const desired=76/scale,power=10**Math.floor(Math.log10(desired)),m=([5,2,1].find(v=>power*v<=desired)||1)*power;
  const label=m>=1000?fmt(m/1000)+' km':m<.1?fmt(m*1000)+' mm':fmt(m)+' m';
  return {m,label};
}
function barScale(scale,h){
  const {m,label}=scaleLabel(scale);
  return '<g transform="translate(14 '+(h-9)+')" pointer-events="none"><path d="M0 -4 V0 h'+(m*scale)+' v-4" stroke="#eaf8ff" stroke-width="1.5" fill="none"/><text x="0" y="-7" class="mc-scale">'+label+'</text></g>';
}
function mapPanel(){
  return '<div class="mc-map"><div class="mc-mapheader"><div class="mc-key"><i></i>A 基准轴线<i></i>B 对比轴线 <span>灰线为 B 全网</span></div><div class="mc-project">'+
    Object.entries(planes).map(([k,v])=>'<button type="button" data-projection="'+k+'">'+v+'</button>').join('')+
    '<button type="button" data-local>放大选段</button></div></div>'+
    '<svg class="mc-svg" viewBox="0 0 720 248" preserveAspectRatio="xMidYMid meet" aria-label="两方案井巷轴线投影"></svg>'+
    '<div class="mc-nearby" hidden></div><div class="mc-mapfoot"><span data-selection></span>'+
     '<div class="mc-paging" hidden><button type="button" data-step="-1" aria-label="上一条变化">上一段</button><output></output>'+
     '<button type="button" data-step="1" aria-label="下一条变化">下一段</button></div></div><div class="mc-peek"></div><div class="mc-detail"></div></div>';
}
function draw(box,report,projection,chosen,zoom,visible,detail=null){
  const svg=box.querySelector('.mc-svg');
  const s=report.changes.find(x=>x.airway_id===chosen);
  const pager=box.querySelector('.mc-paging');
  pager.hidden=visible.size<2||!s;
  pager.querySelector('output').textContent=s?([...visible].indexOf(chosen)+1)+' / '+visible.size:'';
  box.querySelector('.mc-detail').innerHTML=displacement(s);
  const size=svg.getBoundingClientRect();
  const w=Math.max(280,Math.round(size.width)||720),h=Math.max(152,Math.round(size.height)||238);
  svg.setAttribute('viewBox','0 0 '+w+' '+h);
  box.querySelectorAll('[data-projection]').forEach(b=>b.setAttribute('aria-pressed',String(projection===b.dataset.projection)));
  const near=box.querySelector('[data-local]');
  near.disabled=!s;
  const route=s&&(s.route==='V'+s.airway_id?s.nodes.join(' → '):s.route);
  box.querySelector('[data-selection]').textContent=s?identifier(s.airway_id)+' · '+route+(s.groups.includes('controls')&&!s.moved_m?' · 轴线位置不变':' · 端点最大位移 '+fmt(s.moved_m)+' m')+
    parameterNote(s)+(s.fields.allocated_m3?' · 分摊变化 '+fmt(s.fields.allocated_m3.delta,3,true)+' m³':''):'全模型 · '+report.summary.airways+' 条风路';
  const {xy,axes,pin,scale,points}=compareScene(report,projection,s,zoom,detail,w,h);
  const peek=box.querySelector('.mc-peek');
  const probe=jointNote(s)+controlNote(s)+probeHint({pin,scale,points},projection);
  if(peek.innerHTML!==probe)peek.innerHTML=probe;
  near.setAttribute('aria-pressed',String((zoom||!!pin)&&!!s));
  near.textContent=pin?'返回选段':zoom&&s?'全图':'放大选段';
  const hits=[],targets=[];
  const facility=s?.facility||s?.fields.control_point_m;
  const feature=!!facility&&!s.moved_m;
  const fixed=!pin&&facility?.before&&facility?.after&&facility.before.every((v,i)=>v===facility.after[i]);
  const line=(coords,color,width,attr='')=>{
    const segment=clipAxis(coords,w,h);
    if(!segment)return '';
    const [[x,y],[u,v]]=segment;
    return '<line x1="'+x+'" y1="'+y+'" x2="'+u+'" y2="'+v+'" stroke="'+color+'" stroke-width="'+width+'" stroke-linecap="round" '+attr+'/>';
  };
  let out='';
  for(let x=w/2%28;x<w;x+=28)out+='<path d="M'+x+' 0v'+h+'" stroke="#9fbab9" opacity=".07"/>';
  for(let y=h/2%28;y<h;y+=28)out+='<path d="M0 '+y+'h'+w+'" stroke="#9fbab9" opacity=".07"/>';
  for(const [n,p,q] of axes)out+=line([xy(p),xy(q)],'#66858f',2.6,'opacity=".83" data-context-id="'+Number(n)+'"');
  const on=report.changes.filter(a=>visible.has(a.airway_id)).sort((a,b)=>Number(a===s)-Number(b===s));
  for(const a of on){
    const active=a===s,id=Number(a.airway_id);
    const old=a.before_axis.map(xy),now=a.after_axis.map(xy);
    const ab=clipAxis(old,w,h),bb=clipAxis(now,w,h);
    if(!ab&&!bb)continue;
    if(!a.moved_m&&a.facility){
      out+=line(now,active?'#b7ccd4':'#799ca8',active?2.4:2.1,'data-facility-axis="true"');
      if(bb){
        const segment=bb;
        hits.push({id,xy:segment});
        targets.push(line(segment,'transparent',17,'class="pick" data-map-id="'+id+'"'));
      }
      continue;
    }
    out+=line(old,'#ffbd62',active?9:5,'stroke-dasharray="5 7"')+line(now,'#5ddcbb',active?4.6:2.5);
    for(const [x,y] of now)if(x>=-4&&x<=w+4&&y>=-4&&y<=h+4)
      out+='<circle cx="'+x+'" cy="'+y+'" r="'+(active?4:2.8)+'" stroke="#173836" stroke-width="1.1" fill="#79f5d4"/>';
    if(!pin&&bb&&(!active||!s?.facility)&&(active||on.length<5)){
      const [p,q]=bb;
      const x=Math.min(w-29,Math.max(29,(p[0]+q[0])/2+12)),y=Math.max(14,Math.min(h-6,(p[1]+q[1])/2-10));
      out+='<text x="'+x+'" y="'+y+'" text-anchor="middle">'+identifier(id)+'</text>';
    }
    for(const segment of [ab,bb])if(segment){
      hits.push({id,xy:segment});
      targets.push(line(segment,'transparent',17,'class="pick" data-map-id="'+id+'"'));
    }
  }
  const marks=pin?[pin.a,pin.b]:[fixed?null:facility?.before,facility?.after];
  const places=marks.map(p=>p&&xy(p));
  const close=places[0]&&places[1]&&Math.abs(places[1][0]-places[0][0])<(pin&&pin.key!=='facility'?28:56)&&
    Math.abs(places[1][1]-places[0][1])<30;
  const arrow=motionArrow(...places);
  const legend=box.querySelector('.mc-key');
  const key=feature&&fixed?'<span class="mc-symbol mc-symbol-end"><b>◆</b>设施位置</span><span>灰线为巷道轴线</span>':
    pin||feature?motionLegend(...marks,feature,arrow):
    '<i></i>A 基准轴线<i></i>B 对比轴线 <span>灰线为 B 全网</span>';
  if(legend.innerHTML!==key)legend.innerHTML=key;
  out+=arrow;
  for(const [i,p] of places.entries()){
    if(!p)continue;
    const [x,y]=p;
    if(x<-10||x>w+10||y<-10||y>h+10)continue;
    const c=i?'#abffef':'#ffd18e';
    const tag=fixed?'设施':(pin&&pin.key!=='facility'?'':'设施')+(i?'B':'A');
    const dx=close?(i?28:-28)*(places[1][0]>=places[0][0]?1:-1):0;
    const labelX=Math.max(27,Math.min(w-27,x+dx))-x;
    const labelY=y<31?29:close?-19:-15;
    out+='<g transform="translate('+x+' '+y+')" pointer-events="none">'+
      (i?'<path d="M0 -8 8 0 0 8 -8 0Z" fill="#12333d" stroke="#061923" stroke-width="2"/>'+
        '<path d="M0 -6 6 0 0 6 -6 0Z" fill="#10a59c" stroke="#f2fffd" stroke-width="2"/>':
        '<circle r="8" fill="none" stroke="#0c1b29" stroke-width="5"/><circle r="8" fill="none" stroke="'+c+'" stroke-width="3"/>')+
      (close?'<path d="M0 0L'+labelX+' '+(labelY<0?labelY+4:labelY-13)+'" stroke="'+c+'" stroke-width="1"/>':'')+
      '<rect x="'+(labelX-(tag.length>1?22:10))+'" y="'+(labelY-14)+'" width="'+(tag.length>1?44:20)+'" height="18" rx="4" fill="#0a1923" opacity=".93"/>'+
      '<text x="'+labelX+'" y="'+labelY+'" text-anchor="middle" style="fill:'+c+';font-weight:650;stroke:none">'+tag+'</text></g>';
  }
  out+=barScale(scale,h);
  svg.innerHTML=out+targets.join('');
  return hits;
}
function rows(a,r){
  const cells=Object.entries(a.fields).map(([k,x])=>{
    const [label,unit]=r.labels[k];
    const axes=k==='start_m'||k==='end_m'||k==='control_point_m'||k.endsWith('_cut_normal')?' · 东 / 北 / 高':'';
    let change=val(x.delta,true);
    if(k==='profile_change')change='轮廓或朝向有变';
    if(k==='name')change='名称有变';
    if(x.before!=null&&x.after==null)change=r.mode==='draft'?'提交后失效':'对比版缺值';
    if(x.before==null&&x.after!=null)change='新增读数';
    if(k.startsWith('control_')){
      const type=a.fields.control_kind;
      if(type?.after!=null&&type.before==null)change='新增设施';
      else if(type?.before!=null&&type.after==null)change='拆除设施';
      else if(k==='control_kind'||k==='control_state')change='已调整';
      else if(k==='control_resistance_ns2_m8'&&(x.after==null||x.before==null))
        change=x.after==null?'完全密闭':'恢复有限风阻';
    }
    return '<tr><td>'+esc(label+axes)+(unit?' <small>'+esc(unit)+'</small>':'')+'</td><td>'+val(x.before)+'</td><td>'+val(x.after)+'</td><td>'+change+'</td></tr>';
  }).join('');
  return '<section class="mc-section" data-row="'+Number(a.airway_id)+'"><div class="mc-caption"><button type="button" data-which="'+Number(a.airway_id)+'" title="在轴线图定位">'+identifier(a.airway_id)+(a.route==='V'+a.airway_id?'':' · '+esc(a.route)+' / '+Number(a.segment))+'</button><b>'+esc(a.nodes.join(' → '))+'</b>'+
    a.groups.map(k=>'<span>'+esc(group[k])+'</span>').join('')+'<small>'+esc(a.axis_layer)+' · '+esc(a.body)+'</small></div>'+
    '<table class="mc-table" aria-label="风路 '+Number(a.airway_id)+' 变化"><thead><tr><th>字段</th><th>A 基准</th><th>B 对比</th><th>B − A</th></tr></thead><tbody>'+cells+'</tbody></table></section>';
}
function mount(box,r,selection=[],highlight){
  box.classList.add('mc-view');
  // A single new section can change dozens of flows. Start at the edited
  // section, then show redistribution and downstream flow changes.
  const impact=movementGroups(r.changes,selection);
  const priority=a=>a.airway_id===selection[0]?-3:impact.get(a.airway_id)==='direct'?-2:
    impact.get(a.airway_id)==='adjacent'?-1:a.groups.includes('geometry')||a.groups.includes('joints')?0:(a.groups.includes('parameters')||a.groups.includes('controls'))?1:
    a.groups.includes('quantity')?2:3;
  const list=r.changes.slice().sort((a,b)=>priority(a)-priority(b)||a.airway_id-b.airway_id);
  const ids=new Set(list.map(x=>x.airway_id));
  const warning=r.invalidates_saved?'本版已有 VSM 存档读数。提交参数后这些读数将失效，原件留在历史版本中。':
    r.summary.saved?'VSM 文件读数共 '+r.summary.saved+' 段变化。缺值与零风量含义不同。':'';
  const note='<div class="mc-notes"><p>'+esc(r.crs)+' · '+esc(r.z_datum)+' · '+(r.teaching?'教学模型':'需工程复核')+'</p>'+
    r.notes.map(t=>'<p>'+esc(t)+'</p>').join('')+
    '<details><summary>查看版本和比对摘要</summary><p>A　<code>'+esc(r.base.revision)+'</code></p><p>B　<code>'+esc(r.target.revision)+'</code></p><p>比对　<code>'+esc(r.comparison_sha256)+'</code></p></details></div>';
  const map=impactChoices(impact)+mapPanel();
  const status=warning?'<div class="mc-caution">'+esc(warning)+'</div>':'';
  box.innerHTML=stamps(r)+(impact.size?status+map+metrics(r):'<div class="mc-first">'+metrics(r)+status+map+'</div>')+
    (list.length?'<div class="mc-toolbar"><input type="search" placeholder="查找风路、节点、零件或设施" aria-label="查找风路、节点、零件或设施"><select aria-label="筛选变化类型"><option value="">全部变化</option>'+
      Object.entries(group).filter(([k])=>list.some(a=>a.groups.includes(k))).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+
      '</select><span role="status"></span></div>':'')+'<div class="mc-records">'+list.map(a=>rows(a,r)).join('')+'</div>'+
    '<div class="mc-none" hidden>'+(list.length?'当前条件没有匹配的风路。':'在所核对的字段中，没有发现差异。')+'</div>'+note;
  const sections=Array.from(box.querySelectorAll('[data-row]'));
  let active=list[0]?.airway_id??null,plane='iso',zoom=false,scope='all',detail=null,hits=[];
  const nearbyBox=box.querySelector('.mc-nearby');
  const clearNearby=()=>{nearbyBox.hidden=true;nearbyBox.replaceChildren();};
  function chooseNearby(picks){
    nearbyBox.hidden=false;
    nearbyBox.innerHTML='<div><strong>同一位置有 '+picks.length+' 段</strong><button type="button" data-dismiss>收起</button></div>'+
      '<div>'+picks.map(id=>{
        const item=r.changes.find(s=>s.airway_id===id);
        const z=item.after_axis.map(p=>p[2]),lo=Math.min(...z),hi=Math.max(...z);
        const level=fmt(lo)+(lo===hi?'':' ～ '+fmt(hi))+' m';
        return '<button type="button" data-near-id="'+Number(id)+'" aria-pressed="'+(active===id)+'">'+
          '<b>'+identifier(id)+'</b> '+esc(item.route)+'　'+esc(level)+'</button>';
      }).join('')+'</div>';
    nearbyBox.querySelector('[data-near-id]')?.focus({preventScroll:true});
  }
  nearbyBox.onkeydown=e=>{
    if(e.key==='Escape'){e.preventDefault();e.stopPropagation();clearNearby();box.querySelector('[data-local]')?.focus({preventScroll:true});}
  };
  function paint(){
    sections.forEach(el=>el.classList.toggle('active',+el.dataset.row===active));
    hits=draw(box,r,plane,active,zoom,ids,detail);
    highlight?.(active);
  }
  function update(){
    clearNearby();detail=null;
    const query=(box.querySelector('input')?.value||'').normalize('NFKC').trim().toLowerCase().replace(/^v0+(?=\d)/,'v');
    const exact=/^v\d+$/.test(query);
    const type=box.querySelector('select')?.value;
    ids.clear();
    list.forEach((a,i)=>{
      const hit=(scope==='all'||impact.get(a.airway_id)===scope)&&(!type||a.groups.includes(type))&&(exact?query==='v'+a.airway_id:
        ['V'+a.airway_id,a.route,a.axis_layer,a.body,a.name,a.facility?.label,a.fields.control_kind?.before,a.fields.control_kind?.after,...a.nodes].join(' ').normalize('NFKC').toLowerCase().includes(query));
      sections[i].hidden=!hit;
      if(hit)ids.add(a.airway_id);
    });
    const count=box.querySelector('.mc-toolbar>span');
    if(count)count.textContent=ids.size+' / '+list.length+' 段';
    box.querySelector('.mc-none').hidden=ids.size>0;
    if(!ids.has(active))active=ids.values().next().value??null;
    paint();
  }
  box.addEventListener('click',event=>{
    const target=event.target.closest('[data-map-id],[data-which],[data-projection],[data-local],[data-impact],[data-step],[data-near-id],[data-dismiss],[data-pin]');
    if(!target)return;
    if(target.hasAttribute('data-dismiss')){clearNearby();return;}
    const nearId=target.dataset.nearId;
    const mapId=target.dataset.mapId;
    if(mapId&&event.detail!==0){
      const root=target.ownerSVGElement,matrix=root?.getScreenCTM();
      if(matrix){
        const point=root.createSVGPoint();
        point.x=event.clientX;point.y=event.clientY;
        const p=point.matrixTransform(matrix.inverse());
        const picks=nearby(hits,p.x,p.y,9/Math.max(.1,Math.hypot(matrix.a,matrix.b)));
        if(picks.length>1){chooseNearby(picks);return;}
      }
    }
    clearNearby();
    if(target.dataset.pin){
      const pin=target.dataset.pin;
      if(target.dataset.best)plane=target.dataset.best;
      detail=pin===detail&&!target.dataset.best?null:pin;
      zoom=true;
      paint();
      box.querySelector('.mc-probe [data-pin="'+pin+'"]')?.focus({preventScroll:true});
      return;
    }
    if(target.dataset.impact){
      scope=target.dataset.impact;
      for(const b of box.querySelectorAll('[data-impact]'))b.setAttribute('aria-pressed',String(b===target));
      return update();
    }
    if(target.dataset.step&&ids.size){
      const seq=[...ids];active=seq[(seq.indexOf(active)+Number(target.dataset.step)+seq.length)%seq.length];
      detail=null;
    }else if(target.dataset.projection)plane=target.dataset.projection;
    else if(target.hasAttribute('data-local')){
      zoom=detail?true:!zoom;detail=null;
    }else{
      active=Number(nearId||mapId||target.dataset.which);detail=null;
      const goal=mapId?sections.find(el=>+el.dataset.row===active):box.querySelector('.mc-map');
      goal?.scrollIntoView({block:'center',behavior:'smooth'});
    }
    paint();
  });
  box.querySelector('input')?.addEventListener('input',update);
  box.querySelector('select')?.addEventListener('change',update);
  update();
  const observer=new ResizeObserver(()=>paint());
  observer.observe(box.querySelector('.mc-map'));
  const beforePrint=()=>draw(box,r,plane,null,false,new Set(list.map(a=>a.airway_id)));
  window.addEventListener("beforeprint",beforePrint);
  window.addEventListener("afterprint",paint);
  return ()=>{
    observer.disconnect();
    window.removeEventListener("beforeprint",beforePrint);
    window.removeEventListener("afterprint",paint);
  };
}
window.MineCompare={mount,metrics,parameterNote,movementGroups,displacement,inspectPoints,projectionInfo,compareScene,clipAxis,nearby,controlNote,jointNote,rows,motionArrow,scaleLabel};
})();
