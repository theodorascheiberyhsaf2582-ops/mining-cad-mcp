/* Raw project_model geometry only. A source module owns each layer, irrespective of visibility. */
(()=>{
'use strict';
const titles=new Map([['pit','采场'],['road','三维路线'],['industrial','工业场地']]);
const notes=new Map([
  ['pit','台阶坡面按原组逐层列出。边界、平台和坡道分别保留图层归属。'],
  ['road','长度包含所列图层的全部折线。核对路线长度时，请单看对应的中线图层。'],
  ['industrial','台坪、厂房和设备等表面分别累计，重叠部分未扣除。']
]);
const text=v=>typeof v==='string'?v:'';
const esc=v=>text(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function points(pts){
  if(!Array.isArray(pts)||!pts.length)return false;
  for(const p of pts){
    if(!Array.isArray(p)||p.length!==3)return false;
    for(const v of p)if(!Number.isFinite(v)||Math.abs(v)>1e9)return false;
  }
  return true;
}
const distance=(a,b)=>Math.hypot(b[0]-a[0],b[1]-a[1],b[2]-a[2]);
function triangle(a,b,c){
  const x=b[0]-a[0],y=b[1]-a[1],z=b[2]-a[2],u=c[0]-a[0],v=c[1]-a[1],w=c[2]-a[2];
  return Math.hypot(y*w-z*v,z*u-x*w,x*v-y*u)/2;
}
function blank(){
  return {layers:0,lines:0,length_m:null,triangles:0,area_m2:null,points:0,rejected:0};
}
function add(total,row){
  for(const k of ['layers','lines','triangles','points','rejected'])total[k]+=row[k];
  for(const k of ['length_m','area_m2'])if(row[k]!=null)total[k]=(total[k]??0)+row[k];
}
function measure(layer){
  const row={...blank(),layers:1,layer:layer.layer,label:text(layer.label)||layer.layer,visible:layer.visible!==false};
  if(!Array.isArray(layer.paths)||!Array.isArray(layer.solids)){row.rejected++;return row;}
  for(const path of layer.paths){
    if(!Array.isArray(path)||path.length!==2||typeof path[0]!=='boolean'||!points(path[1])){row.rejected++;continue;}
    const [closed,pts]=path;
    if(pts.length===1){row.points++;continue;}
    let length=closed?distance(pts[pts.length-1],pts[0]):0;
    for(let i=1;i<pts.length;i++)length+=distance(pts[i-1],pts[i]);
    if(!(length>0&&Number.isFinite(length))){row.rejected++;continue;}
    row.lines++;row.length_m=(row.length_m??0)+length;
  }
  for(const mesh of layer.solids){
    if(!Array.isArray(mesh)||mesh.length!==2||!points(mesh[0])||!Array.isArray(mesh[1])||
       !mesh[1].length){row.rejected++;continue;}
    const [pts,faces]=mesh;
    // Do not present a fraction of a malformed mesh as its surface area.
    let area=0;
    for(const f of faces){
      if(!Array.isArray(f)||f.length!==3||!f.every(i=>Number.isInteger(i)&&i>=0&&i<pts.length)||
         !pts[f[0]]||!pts[f[1]]||!pts[f[2]]){area=0;break;}
      const a=triangle(pts[f[0]],pts[f[1]],pts[f[2]]);
      if(!(a>0)){area=0;break;}
      area+=a;
    }
    if(!(area>0&&Number.isFinite(area))){row.rejected++;continue;}
    row.triangles+=faces.length;row.area_m2=(row.area_m2??0)+area;
  }
  return row;
}
function read(model,key){
  if(!titles.has(key))throw Error('请选择采场、三维路线或工业场地。');
  const title=titles.get(key),totals=blank(),groups=[];
  const result={ok:false,key,title,version:text(model?.version),partial:false,totals,groups,message:''};
  const fail=reason=>({...result,message:'资料不足。'+reason});
  if(!Array.isArray(model?.layers)||model.layers.length>2048)return fail('请核对模型图层清单。');
  const layers=model.layers.filter(l=>l?.module===key);
  if(!layers.length)return fail('没有明确归属'+title+'的图层。请先登记对应模块。');
  if(model.modules!=null){
    const entries=Array.isArray(model.modules)?model.modules.filter(m=>m?.id===key):[];
    if(entries.length!==1||entries[0].count!==layers.length)return fail('模块和图层数量不一致，请刷新项目。');
  }
  if(layers.some(l=>!text(l.layer).trim())||new Set(layers.map(l=>l.layer)).size!==layers.length)
    return fail('图层标识缺失或重复，请核对模块登记。');
  const byGroup=new Map();
  for(const layer of layers){
    const name=text(layer.group)||null;
    if(!byGroup.has(name)){
      const g={...blank(),name,rows:[]};
      groups.push(g);byGroup.set(name,g);
    }
    const group=byGroup.get(name),row=measure(layer);
    group.rows.push(row);add(group,row);add(totals,row);
  }
  result.ok=!!(totals.lines||totals.triangles);
  result.partial=result.ok&&totals.rejected>0;
  if(!result.ok)result.message='资料不足。没有有效折线或三角面。';
  else if(!totals.lines)result.message='缺少有效折线，无法统计长度。';
  else if(!totals.triangles)result.message='缺少有效三角面，无法统计表面积。';
  if(totals.rejected)result.message+='已排除 '+totals.rejected+' 项无效几何，仅统计有效部分。';
  return result;
}
const fmt=n=>n==null?'—':n<.0005?n.toExponential(3):n.toLocaleString('en-US',{minimumFractionDigits:3,maximumFractionDigits:3});
const metrics=r=>'<span class="sq-value">'+fmt(r.length_m)+'</span><span class="sq-value">'+fmt(r.area_m2)+'</span>';
const detail=r=>[r.lines&&r.lines+' 条线',r.triangles&&r.triangles+' 个三角面',r.points&&r.points+' 个点',
                 r.rejected&&'排除 '+r.rejected+' 项',!r.visible&&'默认隐藏'].filter(Boolean).join(' · ')||'无几何';
function panel(model,key){
  const data=read(model,key),t=data.totals;
  const head='<div class="sq-head"><strong>'+data.title+' · '+t.layers+' 层</strong><span>'+esc(data.version)+'</span></div>';
  const warn=data.message?'<p class="sq-warn" role="status">'+esc(data.message)+'</p>':'';
  const block=g=>'<section class="sq-group"><div class="sq-line sq-title"><strong>'+esc(g.name??'未分组')+
    '<small>'+g.layers+' 层小计</small></strong>'+metrics(g)+'</div>'+g.rows.map(r=>
    '<div class="sq-line"><div title="'+esc(r.layer)+'">'+esc(r.label)+'<small>'+detail(r)+'</small></div>'+metrics(r)+'</div>').join('')+'</section>';
  const report='<div class="sq-summary"><div><span>折线空间长度 · m</span><b>'+fmt(t.length_m)+'</b></div>'+
    '<div><span>三角面表面积 · m²</span><b>'+fmt(t.area_m2)+'</b></div></div>';
  return '<div class="sq-panel">'+head+warn+(t.layers?report+
    '<p class="sq-note">'+notes.get(key)+'包含默认隐藏层。各图元直接累加，未去重。'+
    '不据此推算占地、土石方或实体体积。缺少读数时以“—”表示。</p>'+
    '<div class="sq-line sq-columns"><span>分组 / 图层</span><span>长度 (m)</span><span>表面积 (m²)</span></div>'+
    data.groups.map(block).join(''):'')+'</div>';
}
function cell(v){
  if(v==null)return '';
  if(typeof v==='number')return String(v);
  const s=v.replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/g,' ');
  const prefix=/^[\s\p{Cf}]*[=+\-@]/u.test(s.normalize('NFKC'))?"'":'';
  return '"'+prefix+s.replace(/"/g,'""')+'"';
}
function csv(model,key){
  const data=read(model,key);
  if(!data.ok)return '';
  // One source layer per row. Subtotals would be double-counted by spreadsheet sums.
  const rows=[['模型版本','专业','分组','图层','图层标识','默认显示','折线数','折线空间长度 (m)',
               '三角面数','三角面表面积 (m²)','独立点数','排除项数','读数说明']];
  for(const g of data.groups)for(const r of g.rows)
    rows.push([data.version,data.title,g.name??'未分组',r.label,r.layer,r.visible?'是':'否',r.lines,r.length_m,
               r.triangles,r.area_m2,r.points,r.rejected,r.rejected?'仅有效部分':'按图元累加，未去重']);
  return rows.map(row=>row.map(cell).join(',')).join('\r\n')+'\r\n';
}
window.MineSurfaceQuantities=Object.freeze({read,panel,csv});
})();
