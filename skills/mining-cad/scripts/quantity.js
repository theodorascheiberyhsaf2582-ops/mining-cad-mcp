/* Interactive 3DMine overlap review. Contains no network access. */
(function(){
'use strict';
const esc=v=>String(v??'').replace(/[&<>"']/g,s=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[s]));
const label=i=>'V'+String(i).padStart(3,'0');
const ids=a=>a.map(label).join(' · ');
const fmt=(v,p=3)=>Number.isFinite(v)?v.toLocaleString('en-US',{minimumFractionDigits:p,maximumFractionDigits:p}):'—';
const tiny=v=>v!=null&&v!==0&&Math.abs(v)<.0005?v.toExponential(3):fmt(v);
const diff=v=>v>0?'+'+tiny(v):tiny(v);
const center=pts=>[0,1,2].map(k=>pts.reduce((s,p)=>s+p[k],0)/pts.length);
const sub=(a,b)=>a.map((x,k)=>x-b[k]);
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
const palette=['#46d0c1','#71adf5','#bd9ded','#bada7a','#f69f9f','#8bcee1'];
const axis=(v,k)=>Math.abs(v[k]);
const button=(a,title,cls='')=>'<button type="button" data-q="'+a+'" class="'+cls+'">'+esc(title)+'</button>';
const parts=pts=>{
 const n=pts.length/2,A=Array.from({length:n},(_,i)=>i);
 return [A.slice().reverse(),A.map(i=>i+n),...A.map(i=>[i,(i+1)%n,n+(i+1)%n,n+i])];
};
function plot(host,solids,hit,origin){
 const svg=host.querySelector('svg');
 let yaw=-.68, pitch=.46, zoom=1, alone=false, wide=!hit, drag=null;
 const occupied=solids.filter(r=>r.rings?.length).map((r,k)=>({p:r.rings,f:parts(r.rings),color:palette[k%palette.length]}));
 const all=occupied.flatMap(r=>r.p),mesh=hit?.mesh;
 if(!all.length&&!mesh){svg.outerHTML='<span class="q-muted">请从原生断面查看此处。</span>';return;}
 const at=hit?sub(hit.center_m,origin):center(all);
 const overall=all.length?center(all):at;
 function draw(){
  const c=Math.cos(yaw),s=Math.sin(yaw),d=Math.cos(pitch),h=Math.sin(pitch);
  const ex=[c,-s,0],ey=[-s*h,-c*h,d],ez=[s*d,c*d,h],anchor=wide?overall:at;
  const project=p=>{const a=sub(p,anchor);return [dot(a,ex),-dot(a,ey),dot(a,ez)];};
  const shown=wide&&all.length?all:mesh?mesh[0]:all;
  const sizes=shown.map(project);
  const scale=zoom/Math.max(.001,...sizes.map(t=>Math.max(axis(t,0)/(wide?214:112),axis(t,1)/(wide?118:78))));
  const path=p=>p.map(v=>[(252+v[0]*scale).toFixed(2),(141+v[1]*scale).toFixed(2)].join(',')).join(' ');
  function shell(body,fill){
   const points=body.p.map(project);
   return body.f.map(indices=>{
    const face=indices.map(i=>points[i]),z=center(face)[2];
    const p=path(face),shape=fill?'fill="#ffba50" fill-opacity=".76" stroke="#ffe2a1" stroke-width="1.35"':
      'fill="'+body.color+'" fill-opacity="'+(wide&&!hit?.mesh?'.22':'.105')+'" stroke="'+body.color+'" stroke-opacity=".77" stroke-width="1.1"';
    return {z,tag:'<polygon '+shape+' stroke-linejoin="round" points="'+p+'"/>'};
   });
  }
  let shapes=alone&&mesh?[]:occupied.flatMap(body=>shell(body,false));
  const order=xs=>xs.sort((a,b)=>a.z-b.z).map(a=>a.tag).join('');
  let ink=order(shapes);
  if(mesh)ink+=order(shell({p:mesh[0],f:mesh[1]},true));
  const basis=[[1,0,0],[0,1,0],[0,0,1]];
  ink+='<g font-family="Consolas,monospace" font-size="11" text-anchor="middle">'+basis.map((b,i)=>{
   const x=dot(ex,b),y=-dot(ey,b),col=['#f7ae80','#56d8c3','#85bfff'][i];
   return '<path d="M44 237l'+(x*24)+' '+(y*24)+'" stroke="'+col+'" stroke-width="1.6"/><text fill="'+col+'" x="'+(44+33*x)+'" y="'+(241+33*y)+'">'+'ENZ'[i]+'</text>';
  }).join('')+'</g>';
  const ideal=72/scale,decade=10**Math.floor(Math.log10(ideal)),unit=(ideal/decade>=5?5:ideal/decade>=2?2:1)*decade;
  const x=472-unit*scale;
  ink+='<g stroke="#c2dbe2" stroke-width="1.7"><path d="M'+x+' 246v6H472v-6"/></g><text x="'+((x+472)/2)+'" y="241" text-anchor="middle" font-size="12" fill="#e5eff2">'+Number(unit.toPrecision(4))+' m</text>';
  svg.innerHTML=ink;
  host.querySelector('.q-viewtag').textContent=alone?'只看交体':wide?'完整段图':'交汇处局部';
  host.querySelectorAll('[data-plot]').forEach(b=>{const key=b.dataset.plot;
   if(key==='fit')b.textContent=wide?'交汇处':'看全段';
   if(key==='solo'){b.setAttribute('aria-pressed',String(alone));b.textContent=alone?'显示井巷':'只看交体';}
  });
 }
 const zoomBy=m=>{zoom=Math.min(18,Math.max(.1,zoom*m));draw();};
 function turn(a,b){yaw+=a;pitch=Math.min(1.5707963268,Math.max(-1.57,pitch+b));draw();}
 svg.onpointerdown=e=>{if(e.button!==0)return;drag=[e.pointerId,e.clientX,e.clientY];svg.setPointerCapture(e.pointerId);};
 svg.onpointermove=e=>{if(!drag||drag[0]!==e.pointerId)return;turn((e.clientX-drag[1])*.013,(e.clientY-drag[2])*.012);drag=[e.pointerId,e.clientX,e.clientY];};
 svg.onpointerup=svg.onlostpointercapture=svg.onpointercancel=()=>{drag=null;};
 svg.onkeydown=e=>{const delta={ArrowLeft:[-.15,0],ArrowRight:[.15,0],ArrowUp:[0,.15],ArrowDown:[0,-.15]}[e.key];
  if(delta){e.preventDefault();turn(...delta);}if(['=','+','-'].includes(e.key)){e.preventDefault();zoomBy(e.key==='-'?.8:1.25);}};
 host.querySelectorAll('[data-plot]').forEach(b=>b.onclick=()=>{
  const k=b.dataset.plot;
  if(k==='more'||k==='less')return zoomBy(k==='more'?1.25:.8);
  if(k==='fit'){wide=!wide;alone=false;}
  if(k==='solo'){alone=!alone;wide=false;}
  if(k==='plan'){yaw=0;pitch=Math.PI/2;}
  if(k==='iso'){yaw=-.68;pitch=.46;}
  zoom=1;draw();
 });
 draw();
}
function mount(root, data, hooks={}){
 const $=sel=>root.querySelector(sel),many=sel=>[...root.querySelectorAll(sel)];
 const s=data.summary,proof=data.solidcraft,source=data.source;
 const lookup=new Map(data.rows.map(r=>[r.id,r]));
 const ix=data.overlaps.map((r,n)=>({...r,n,kind:'hit'}));
 const pieces=data.rows.map((row,n)=>({n,kind:'piece',ids:[row.id],row}));
 const pending=data.contacts.map((r,n)=>({...r,n,kind:'edge'}));
 const multi=ix.filter(r=>r.ids.length>2).sort((a,b)=>b.ids.length-a.ids.length||b.volume_m3-a.volume_m3),unlinked=ix.filter(r=>r.ids.length===2&&!r.common_nodes.length);
 const groups={all:['交体',ix],many:['三段及以上',multi],apart:['无共用端点',unlinked],edges:['接触待核',pending],rows:['分段',pieces]};
 let tab=ix.length?'all':'rows',list=[],chosen=null,page=0,search='';
 const metric=(k,v,unit='',tone='')=>'<div class="q-stat '+tone+'"><span>'+esc(k)+'</span><b>'+esc(v)+'</b><small>'+esc(unit)+'</small></div>';
 const tile=(k,v)=>'<span><small>'+esc(k)+'</small> <b>'+esc(v)+'</b></span>';
 const check=proof.state==='matched'?
   '<div class="q-proof pass"><strong>SolidCraft 已复核</strong> '+proof.bodies+' 个实体，'+proof.pairs+' 对交叠。合并后闭合，体积差 '+esc(tiny(proof.delta_m3))+' m³。</div>':
   proof.state==='unconfirmed'?'<div class="q-proof caution"><strong>SolidCraft 未确认</strong> '+esc(proof.reason)+'</div>':'';
 const beyond=data.excluded.map(r=>label(r.id)+'　'+esc(r.name)+'　'+fmt(r.length_m,2)+' m').join('　 /　');
 const proofTable='<details class="q-table"><summary>接头与多重覆盖计算</summary>'+
    '<div class="q-calc">'+tile('直棱柱',fmt(s.prism_m3)+' m³')+tile('接头差',diff(s.miter_m3)+' m³')+tile('含斜切分段',s.mitered)+tile('相交段对求和',fmt(s.pair_sum_m3)+' m³')+'</div>'+
    '<div class="q-scroll" tabindex="0"><table><thead><tr><th>覆盖层数</th><th>组合数</th><th>本阶合计 m³</th><th>实际占用 m³</th><th>重复 m³</th></tr></thead><tbody>'+
    data.coverage.map(r=>'<tr><td>'+r.multiplicity+'</td><td>'+r.intersections+'</td><td>'+tiny(r.inclusive_m3)+'</td><td>'+tiny(r.space_m3)+'</td><td>'+tiny(r.deduction_m3)+'</td></tr>').join('')+
    '</tbody></table></div><p>实际占用按恰好覆盖该层数的空间统计。覆盖 k 次的一处空间计入毛量 k 次，重复量扣除 k − 1 次。'+(s.max_multiplicity>2?'直接按段对求和会多扣 '+tiny(s.pair_excess_m3)+' m³。':'本次没有三重及以上正体积交叠。')+'</p></details>';
 const title=esc(source.session)+'　·　第 '+source.no+' 版';
 root.innerHTML='<div class="q-head"><div><strong>'+title+'</strong><div>'+esc(data.scope_name)+'　·　'+s.segments+' 段　·　'+fmt(s.length_m,2)+' m'+(data.teaching?'　·　教学数据':'')+'</div></div><div class="q-actions"></div></div>'+
    '<div class="q-kpi">'+metric('原生毛量',fmt(s.gross_m3),'m³')+metric('重复量',tiny(s.deduction_m3),'m³','cut')+metric('合并体积',fmt(s.union_m3),'m³','net')+metric('相交段对',s.pairs,'最多 '+s.max_multiplicity+' 重')+'</div>'+
    (beyond?'<details class="q-omit"><summary>已排除 '+data.excluded.length+' 条外部风路，合计 '+fmt(s.excluded_length_m,2)+' m</summary><p>'+beyond+'</p></details>':'')+
    (s.max_multiplicity>2?'<div class="q-warn">存在多重覆盖。逐对相减会多扣 <b>'+tiny(s.pair_excess_m3)+' m³</b>，已按实际覆盖层数修正。</div>':'')+
    check+'<div class="q-body"><div class="q-choices"><div class="q-tabs"></div><div class="q-filter"><input aria-label="按风路号、节点或图层查找" placeholder="输入 V006、节点或图层">'+button('reset','清空')+'</div><div class="q-list"></div><div class="q-pager"></div></div><div class="q-diagram"></div></div>'+
    proofTable+'<details class="q-notes"><summary>计量口径与文件依据</summary><ul>'+data.notes.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul><div>'+esc(data.crs)+' · '+esc(data.z_datum)+'</div>'+
    '<p>原生 3DP　<code>'+esc(data.native_sha256)+'</code></p>'+(proof.state==='matched'?'<p>SolidCraft SC　<code>'+esc(proof.file_sha256)+'</code></p>':'')+
    '<p>计量摘要　<code>'+esc(data.quantity_sha256)+'</code></p></details>'+
    '<div class="q-limit">仅为本版井巷几何量，未核定开采、支护或结算工程量。</div>';
 if(hooks.actions)hooks.actions($('.q-actions'));
 function show(item){
  const el=$('.q-diagram');
  if(!item){el.innerHTML='<div class="q-empty">当前筛选没有匹配项。</div>';return;}
  const piece=item.kind==='piece',touch=item.kind==='edge',hit=piece||touch?null:item;
  const r=item.row;
  const controls=[['iso','斜视'],['plan','俯视'],['less','−'],['more','＋']];
  if(hit)controls.push(['fit','看全段']);
  if(hit?.mesh)controls.push(['solo','只看交体']);
  const tags=item.ids.map((id,k)=>{
    const link=hooks.jump?'button':'span',p=lookup.get(id);
    return '<'+link+(hooks.jump?' type="button" data-back="'+id+'"':'')+' title="'+esc(p.name)+' · '+esc(p.mesh_layer)+'"><i style="background:'+palette[k%palette.length]+'"></i>'+esc(label(id))+(hooks.jump?' ↗':'')+'</'+link+'>';
  }).join('');
  const summary=piece?'分段毛量 '+tiny(r.gross_m3)+' m³':touch?'接触或薄交叠，未扣量':item.ids.length+' 段交体　'+tiny(item.volume_m3)+' m³';
  const desc=piece?'<div class="q-calc">'+tile('分段独占',tiny(r.exclusive_m3)+' m³')+tile('均摊后',tiny(r.allocated_m3)+' m³')+tile('原生层',r.mesh_layer)+tile('实体',r.body)+tile('接头差',diff(r.miter_m3)+' m³')+'</div><p>'+esc(r.name)+'　'+esc(r.start_node)+' → '+esc(r.end_node)+'</p>':
   touch?'<p>在本次精度下未确认正体积交叠。请查看两段的接头和断面。该项没有计入重复量。</p>':
   '<p>'+ (item.common_nodes.length?'共用节点　<b>'+esc(item.common_nodes.join(' / '))+'</b>':'<b>没有共同端点，请核对原图。</b>')+
     '　<span>交体形心 E / N / Z　'+item.center_m.map(v=>fmt(v,3)).join(' / ')+' m</span></p>'+
     (!item.mesh?'<p>交体预览受限。图中仅显示相关井巷。</p>':'')+
     (s.max_multiplicity>2?'<p>本项显示共同交体，可能包含其他段的覆盖。</p>':'');
  el.innerHTML='<div class="q-panel"><div class="q-stage"><span class="q-viewtag"></span>'+
    '<svg class="q-proj" viewBox="0 0 504 282" tabindex="0" role="img" aria-label="'+esc(ids(item.ids))+' 断面实体投影。拖动或按方向键旋转，用加减键缩放。"></svg>'+
    '<div class="q-rot">'+controls.map(([k,t])=>'<button type="button" data-plot="'+k+'" aria-label="'+(k==='less'?'缩小':k==='more'?'放大':t)+'">'+t+'</button>').join('')+'</div></div>'+
    '<div class="q-desc"><div class="q-key">'+tags+(hit?.mesh?'<span><i style="background:#ffba50"></i>交体</span>':'')+'</div>'+
    '<strong>'+esc(summary)+'</strong>'+desc+'</div></div>';
  plot(el,item.ids.map(id=>lookup.get(id)),hit,data.origin_m);
 }
 const pagesize=7;
 function pick(item){
  chosen=item;
  many('.q-hit').forEach(b=>b.setAttribute('aria-pressed',String(list[+b.dataset.n]===chosen)));
  show(item);
 }
 function draw(){
  $('.q-tabs').innerHTML=Object.entries(groups).map(([id,[name,set]])=>'<button type="button" data-group="'+id+'" aria-pressed="'+(id===tab)+'">'+name+' <b>'+set.length+'</b></button>').join('');
  const first=page*pagesize;
  $('.q-list').innerHTML=list.slice(first,first+pagesize).map((r,k)=>{
   const left=r.kind==='piece'?r.row.name:r.kind==='edge'?'需复核':(r.common_nodes.length?'节点 '+r.common_nodes.join(' / '):'无共用端点');
   const right=r.kind==='piece'?tiny(r.row.gross_m3)+' m³':r.kind==='edge'?'未扣减':tiny(r.volume_m3)+' m³';
   return '<button type="button" class="q-hit" data-n="'+(first+k)+'" aria-pressed="'+(r===chosen)+'"><span><b>'+esc(ids(r.ids))+'</b><small>'+esc(left)+'</small></span><strong>'+esc(right)+'</strong></button>';
  }).join('')||'<p class="q-empty">未找到符合条件的分段。</p>';
  $('.q-pager').innerHTML=button('prev','上一页')+'<span>'+Math.min(first+1,list.length)+'–'+Math.min(first+pagesize,list.length)+' / '+list.length+'</span>'+button('next','下一页');
  $('[data-q=prev]').disabled=page===0;$('[data-q=next]').disabled=first+pagesize>=list.length;
  show(chosen);
 }
 function filter(preferred){
  const needle=search.trim().toLowerCase(),code=/^v?0*(\d+)$/.exec(needle);
  list=groups[tab][1].filter(k=>!needle||k.ids.some(i=>{
   const p=lookup.get(i);
   if(code&&needle[0]==='v')return i===+code[1];
   return [label(i),p.route,p.name,p.mesh_layer,p.body,p.start_node,p.end_node].some(t=>String(t).toLowerCase().includes(needle));
  }));
  if(needle&&['all','many'].includes(tab)){
   const local=list.filter(r=>r.common_nodes.some(x=>String(x).toLowerCase()===needle));
   if(local.length)list=local;
  }
  const idx=Math.max(0,preferred?list.findIndex(k=>k.ids.includes(preferred)):0);
  chosen=list[idx];page=Math.floor(idx/pagesize);draw();
 }
 $('.q-filter input').oninput=e=>{search=e.target.value;filter();};
 root.onclick=e=>{
  const b=e.target.closest('button');
  if(!b||!root.contains(b)||b.disabled)return;
  const {q,n,group,back}=b.dataset;
  if(back&&hooks.jump){hooks.jump(+back);return;}
  if(group){tab=group;filter();return;}
  if(n!==undefined){pick(list[+n]);return;}
  if(q==='reset'){search='';$('.q-filter input').value='';filter();return;}
  if(q==='prev'||q==='next'){page+=q==='prev'?-1:1;chosen=list[page*pagesize];draw();}
 };
 if(!hooks.selected&&multi.length)tab='many';
 if(hooks.selected&&!ix.some(r=>r.ids.includes(hooks.selected))&&lookup.has(hooks.selected))tab='rows';
 filter(hooks.selected);
}
window.MineQuantities={mount};
})();
