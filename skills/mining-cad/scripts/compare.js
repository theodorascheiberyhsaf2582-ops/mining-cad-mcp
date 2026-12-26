/* Shared by the offline report, WebView2, MCP App and the temporary local panel. */
(() => {
'use strict';
const esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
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
const group={geometry:'几何',parameters:'参数',quantity:'体积分摊',independent:'独立试算',saved:'VSM 存档',name:'风路名'};
const main=(o,k)=>k==='A'?'基准':o.no==null?'修改预览':'对比';
function stamp(o,k){
  const draft=o.no==null;
  const side=draft?'当前草案':o.session+' · 第 '+o.no+' 版';
  const flow=({none:'无风量结果',independent:'独立试算',saved:'另有 VSM 存档'})[o.flow_source]||'待核';
  return '<div class="mc-source"><em>'+k+'</em><b>'+esc(side)+'</b><small>'+main(o,k)+' · '+flow+' · '+esc(o.revision.slice(0,12))+'</small></div>';
}
function metrics(r){
  const s=r.summary;
  const tile=(label,n,unit,hint)=>'<div class="mc-metric"><span>'+label+'</span><b>'+n+'<i>'+unit+'</i></b><small>'+hint+'</small></div>';
  const delta=(label,row,units)=>tile(label,fmt(row.delta,3,true),units,fmt(row.before)+' → '+fmt(row.after));
  return '<div class="mc-stamps">'+stamp(r.base,'A')+'<span class="mc-arrow">→</span>'+stamp(r.target,'B')+'</div>'+
    '<div class="mc-metrics">'+tile('有变化的风路',s.changed,'/ '+s.airways,'几何 '+s.geometry+' 段 · 参数 '+s.parameters+' 段'+(s.quantity?' · 体积 '+s.quantity+' 段':''))+
    delta(s.external_ids?'实体轴长变化':'轴长合计变化',s.length_m,'m')+delta(s.external_ids?'实体直棱柱变化':'直棱柱合计变化',s.prism_m3,'m³')+
    tile('最大试算风量差',fmt(s.max_independent_delta_m3s),'m³/s',s.max_independent_delta_m3s==null?'缺少可比试算':'独立试算变化 '+s.independent+' 段')+'</div>'+
    (s.union_m3?'<div class="mc-metrics mc-volumes" aria-label="井巷几何量变化">'+
      delta('合并体积变化',s.union_m3,'m³')+delta('分段毛量变化',s.gross_m3,'m³')+
      delta('重复量变化',s.deduction_m3,'m³')+
      tile('相交段对',s.pairs.before+' → '+s.pairs.after,'对',r.mode==='draft'?'B 为 DXF 预览，待回读':'两版 3DMine 断面')+
      '</div>':'');
}
const planes={iso:'轴测',xy:'平面',xz:'正视',yz:'侧视'};
function mapPanel(){
  return '<div class="mc-map"><div class="mc-mapheader"><div class="mc-key"><i></i>A 基准轴线<i></i>B 对比轴线</div><div class="mc-project">'+
    Object.entries(planes).map(([k,v])=>'<button type="button" data-projection="'+k+'">'+v+'</button>').join('')+
    '<button type="button" data-local>放大选段</button></div></div>'+
    '<svg class="mc-svg" viewBox="0 0 720 248" preserveAspectRatio="xMidYMid meet" aria-label="两方案井巷轴线投影"></svg>'+
    '<div class="mc-mapfoot"><span data-selection></span><span>灰线为其余井巷 · 详见差异表</span></div></div>';
}
function draw(box,report,projection,chosen,zoom,visible){
  const svg=box.querySelector('svg');
  const s=report.changes.find(x=>x.airway_id===chosen);
  const size=svg.getBoundingClientRect();
  const w=Math.max(280,Math.round(size.width)||720),h=Math.max(152,Math.round(size.height)||238);
  svg.setAttribute('viewBox','0 0 '+w+' '+h);
  box.querySelectorAll('[data-projection]').forEach(b=>b.setAttribute('aria-pressed',String(projection===b.dataset.projection)));
  const near=box.querySelector('[data-local]');
  near.setAttribute('aria-pressed',String(zoom&&!!s));near.textContent=zoom&&s?'全图':'放大选段';near.disabled=!s;
  box.querySelector('[data-selection]').textContent=s?'V'+s.airway_id+' · '+s.route+' · 端点最大位移 '+fmt(s.moved_m)+' m'+
    (s.fields.allocated_m3?' · 分摊变化 '+fmt(s.fields.allocated_m3.delta,3,true)+' m³':''):'全模型 · '+report.summary.airways+' 条风路';
  const proj=([x,y,z])=>projection==='xy'?[x,-y]:projection==='xz'?[x,-z]:projection==='yz'?[y,-z]:
    [(x+y)*Math.SQRT1_2,(x-y)*.38-z*.844];
  const outline=report.axes.flatMap(a=>a.slice(1)).concat(report.changes.flatMap(r=>r.after_axis));
  const points=(zoom&&s?[...s.before_axis,...s.after_axis]:outline).map(proj);
  const bounds=[0,1].map(i=>{const v=points.map(p=>p[i]);return [Math.min(...v),Math.max(...v)];});
  const [[l,r],[t,b]]=bounds;
  const scale=Math.min((w-76)/Math.max(.5,r-l),(h-52)/Math.max(.5,b-t));
  const xy=p=>{const [u,v]=proj(p);return [w/2+(u-(l+r)/2)*scale,h/2+(v-(t+b)/2)*scale];};
  const line=(pair,color,width,attr='')=>{
    const [[x,y],[u,v]]=pair.map(xy);
    return '<line x1="'+x+'" y1="'+y+'" x2="'+u+'" y2="'+v+'" stroke="'+color+'" stroke-width="'+width+'" stroke-linecap="round" '+attr+'/>';
  };
  let out='';
  for(let x=w/2%28;x<w;x+=28)out+='<path d="M'+x+' 0v'+h+'" stroke="#9fbab9" opacity=".07"/>';
  for(let y=h/2%28;y<h;y+=28)out+='<path d="M0 '+y+'h'+w+'" stroke="#9fbab9" opacity=".07"/>';
  for(const [,p,q] of report.axes)out+=line([p,q],'#668386',2.6,'opacity=".8"');
  const on=report.changes.filter(a=>visible.has(a.airway_id)).sort((a,b)=>Number(a===s)-Number(b===s));
  for(const a of on){
    const active=a===s;
    const id=a.airway_id;
    const w0=active?9:5;
    out+=line(a.before_axis,'#ffbd62',w0,'stroke-dasharray="5 7"')+line(a.after_axis,'#5ddcbb',active?4.6:2.5);
    const [p,q]=a.after_axis.map(xy);
    for(const [x,y] of [p,q])out+='<circle cx="'+x+'" cy="'+y+'" r="'+(active?4:2.8)+'" stroke="#173836" stroke-width="1.1" fill="#79f5d4"/>';
    if(active||on.length<5){
      const x=Math.min(w-29,Math.max(29,(p[0]+q[0])/2+12)),y=Math.max(14,Math.min(h-6,(p[1]+q[1])/2-10));
      out+='<text x="'+x+'" y="'+y+'" text-anchor="middle">V'+Number(id)+'</text>';
    }
    out+=line(a.after_axis,'transparent',17,'class="pick" data-map-id="'+Number(id)+'"');
  }
  svg.innerHTML=out;
}
function rows(a,r){
  const cells=Object.entries(a.fields).map(([k,x])=>{
    const [label,unit]=r.labels[k];
    const axes=k==='start_m'||k==='end_m'?' · 东 / 北 / 高':'';
    let change=val(x.delta,true);
    if(k==='profile_change')change='轮廓或朝向有变';
    if(k==='name')change='名称有变';
    if(x.before!=null&&x.after==null)change=r.mode==='draft'?'提交后失效':'对比版缺值';
    if(x.before==null&&x.after!=null)change='新增读数';
    return '<tr><td>'+esc(label+axes)+(unit?' <small>'+esc(unit)+'</small>':'')+'</td><td>'+val(x.before)+'</td><td>'+val(x.after)+'</td><td>'+change+'</td></tr>';
  }).join('');
  return '<section class="mc-section" data-row="'+Number(a.airway_id)+'"><div class="mc-caption"><button type="button" data-which="'+Number(a.airway_id)+'" title="在轴线图定位">V'+Number(a.airway_id)+' · '+esc(a.route)+' / '+Number(a.segment)+'</button><b>'+esc(a.nodes.join(' → '))+'</b>'+
    a.groups.map(k=>'<span>'+esc(group[k])+'</span>').join('')+'<small>'+esc(a.axis_layer)+' · '+esc(a.body)+'</small></div>'+
    '<table class="mc-table" aria-label="风路 '+Number(a.airway_id)+' 变化"><thead><tr><th>字段</th><th>A 基准</th><th>B 对比</th><th>B − A</th></tr></thead><tbody>'+cells+'</tbody></table></section>';
}
function mount(box,r){
  box.classList.add('mc-view');
  // A single new section can change dozens of flows. Start at the edited
  // section, then show redistribution and downstream flow changes.
  const priority=a=>a.groups.includes('geometry')?0:a.groups.includes('parameters')?1:
    a.groups.includes('quantity')?2:3;
  const list=r.changes.slice().sort((a,b)=>priority(a)-priority(b)||a.airway_id-b.airway_id);
  const ids=new Set(list.map(x=>x.airway_id));
  const warning=r.invalidates_saved?'本版已有 VSM 存档读数。提交参数后这些读数将失效，原件留在历史版本中。':
    r.summary.saved?'VSM 文件读数共 '+r.summary.saved+' 段变化。缺值与零风量含义不同。':'';
  const note='<div class="mc-notes"><p>'+esc(r.crs)+' · '+esc(r.z_datum)+' · '+(r.teaching?'教学模型':'需工程复核')+'</p>'+
    r.notes.map(t=>'<p>'+esc(t)+'</p>').join('')+
    '<details><summary>查看版本和比对摘要</summary><p>A　<code>'+esc(r.base.revision)+'</code></p><p>B　<code>'+esc(r.target.revision)+'</code></p><p>比对　<code>'+esc(r.comparison_sha256)+'</code></p></details></div>';
  box.innerHTML=metrics(r)+(warning?'<div class="mc-caution">'+esc(warning)+'</div>':'')+mapPanel()+
    (list.length?'<div class="mc-toolbar"><input type="search" placeholder="查找风路、节点或零件" aria-label="查找风路、节点或零件"><select aria-label="筛选变化类型"><option value="">全部变化</option>'+
      Object.entries(group).filter(([k])=>list.some(a=>a.groups.includes(k))).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+
      '</select><span role="status"></span></div>':'')+'<div class="mc-records">'+list.map(a=>rows(a,r)).join('')+'</div>'+
    '<div class="mc-none" hidden>'+(list.length?'当前条件没有匹配的风路。':'在所核对的字段中，没有发现差异。')+'</div>'+note;
  const sections=Array.from(box.querySelectorAll('[data-row]'));
  let active=list[0]?.airway_id??null,plane='iso',zoom=false;
  function paint(){
    sections.forEach(el=>el.classList.toggle('active',+el.dataset.row===active));
    draw(box,r,plane,active,zoom,ids);
  }
  function update(){
    const query=(box.querySelector('input')?.value||'').trim().toLowerCase().replace(/^v0+(?=\d)/,'v');
    const exact=/^v\d+$/.test(query);
    const type=box.querySelector('select')?.value;
    ids.clear();
    list.forEach((a,i)=>{
      const hit=(!type||a.groups.includes(type))&&(exact?query==='v'+a.airway_id:
        ['V'+a.airway_id,a.route,a.axis_layer,a.body,a.name,...a.nodes].join(' ').toLowerCase().includes(query));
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
    const target=event.target.closest('[data-map-id],[data-which],[data-projection],[data-local]');
    if(!target)return;
    if(target.dataset.projection)plane=target.dataset.projection;
    else if(target.hasAttribute('data-local'))zoom=!zoom;
    else{
      active=Number(target.dataset.mapId||target.dataset.which);
      const goal=target.dataset.mapId?sections.find(el=>+el.dataset.row===active):box.querySelector('.mc-map');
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
window.MineCompare={mount};
})();
