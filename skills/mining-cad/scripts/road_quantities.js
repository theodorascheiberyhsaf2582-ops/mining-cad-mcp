// mining-road-view/1: local east, north, elevation in metres. Never use GPU coordinates.
;(function(root){
'use strict';
const valid=n=>Number.isFinite(n)&&Math.abs(n)<1e12;
const count=n=>Number.isSafeInteger(n)&&n>=0;
const array=a=>Array.isArray(a)||(ArrayBuffer.isView(a)&&count(a.length));
const text=(v,fallback)=>typeof v==='string'&&v.trim()?v.replace(/[\x00-\x1f\x7f-\x9f\u2028\u2029]/g,' ').trim():fallback;
const html=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const limits='开放曲面仅计设计面，不能推算挖填方或材料体积。水平投影逐三角面取绝对值累加，重叠处重复计入，不能作为占地面积。';
const method='轴长按相邻中桩连线累加，曲线段为弦长。设计里程取自原平面线形。';
const sides='偏距从中桩量至设计端点，左负右正。左右点数不含中桩，合计只计一次中桩。';

// Retain small facets when summing greatly differing areas.
function sum(){
  let total=0,error=0;
  return {add(x){const y=x-error,next=total+y;error=(next-total)-y;total=next;},value:()=>total};
}
function facets(group,points,size){
  const faces=group.faces,area=sum(),projection=sum();
  if(!array(faces)||!faces.length||faces.length%3)return null;
  for(let i=0;i<faces.length;i+=3){
    const a=faces[i],b=faces[i+1],c=faces[i+2];
    if(!count(a)||a>=size||!count(b)||b>=size||!count(c)||c>=size)return null;
    const j=a*3,k=b*3,l=c*3;
    const x=points[k]-points[j],y=points[k+1]-points[j+1],z=points[k+2]-points[j+2];
    const u=points[l]-points[j],v=points[l+1]-points[j+1],w=points[l+2]-points[j+2];
    const nz=x*v-y*u,s=Math.hypot(y*w-z*v,z*u-x*w,nz)/2;
    if(!(s>0&&Number.isFinite(s)))return null;
    area.add(s);projection.add(Math.abs(nz)/2);
  }
  return {area:area.value(),projectedArea:projection.value(),triangles:faces.length/3};
}

function surface(out,data,visibleKeys,points,size){
  const groups=data.groups,check=data.check||{};
  if(!Array.isArray(groups)||!groups.length||groups.length>128){
    out.warnings.push('缺少可核对的道路面组。');return;
  }
  const filter=Array.isArray(visibleKeys)?new Set(visibleKeys):visibleKeys;
  if(out.filtered&&typeof filter?.has!=='function'){
    out.warnings.push('图层筛选无效，未统计面积。');return;
  }
  const seen=new Set(),area=sum(),projection=sum();
  let all=0,selected=0,bad=false;
  const usable=size>0&&points.every(valid);
  for(const g of groups){
    // Trace lines, section markers, contours and the reference grid do not have area.
    if(g&&(['trace','gaps','ground','grid','contours'].includes(g.key)||
        /^(?:lines?|linesegments|line_loop|line_strip|polyline|points?)$/i.test(g.type??g.kind??g.primitive??g.key)||
        (g.faces==null&&(array(g.lines)||array(g.segments)||array(g.points)))||
        (g.mode!=null&&g.mode!==4&&g.mode!=='triangles')))continue;
    const key=g?.key,f=g?.faces;
    if(typeof key!=='string'||!/^[a-z0-9_-]{1,36}$/i.test(key)||seen.has(key)||
       !array(f)||f.length%3||all+f.length/3>1000000){bad=true;continue;}
    seen.add(key);all+=f.length/3;
    if(!f.length||(out.filtered&&!filter.has(key)))continue;
    const q=usable?facets(g,points,size):null;
    out.groups.push({key,name:text(g.name,key),...(q||{area:null,projectedArea:null,triangles:null})});
    if(!q){bad=true;continue;}
    area.add(q.area);projection.add(q.projectedArea);selected+=q.triangles;
  }
  if(bad||(check.triangles!=null&&check.triangles!==all)){
    out.warnings.push('面组、顶点、索引或三角面数量有误，缺失项及面积合计不出数。');return;
  }
  if(!selected){
    out.warnings.push(out.filtered?'所选图层没有可计量的三角面。':'没有可计量的三角面。');return;
  }
  out.area=area.value();out.projectedArea=projection.value();out.triangles=selected;
}

function section(rows,index,points,size){
  if(!count(index)||index>=rows.length||!Array.isArray(rows[index]))return null;
  const [station,c,l,r,nx,ny]=rows[index];
  if(!valid(station)||!count(c)||c>=size||!count(l)||!count(r)||c+l+r>=size||
     (index+1<rows.length&&c+l+r>=rows[index+1]?.[1]))return null;
  // The shared array stores centre, centre-to-left, then centre-to-right.
  const offset=(i,sign)=>{
    if(!valid(nx)||!valid(ny)||Math.abs(Math.hypot(nx,ny)-1)>1e-6)return null;
    const x=points[3*i],y=points[3*i+1],cx=points[3*c],cy=points[3*c+1];
    if(![x,y,cx,cy].every(valid))return null;
    const d=(x-cx)*nx+(y-cy)*ny;
    return d*sign>=0?d:null;
  };
  return {index,station,leftPoints:l,rightPoints:r,points:l+r+1,
    leftOffset:l?offset(c+l,-1):null,rightOffset:r?offset(c+l+r,1):null};
}

function route(out,data,index,points,size){
  const rows=data.sections,check=data.check||{};
  if(!Array.isArray(rows)||!rows.length||rows.length>250000){
    out.warnings.push('没有可读取的设计断面。');return;
  }
  out.sectionCount=rows.length;
  const plan=sum(),spatial=sum(),stations=new Map();
  let prev=null,missing=0,ordered=true,xy=true,xyz=true;
  for(const row of rows){
    const m=row?.[0],c=row?.[1],i=count(c)?3*c:-3;
    if(!Array.isArray(row)||!valid(m)||(prev&&m<=prev[0]))ordered=false;
    stations.set(m,row);
    if(!valid(row?.[8])||!valid(row?.[9]))missing++;
    if(!count(c)||c>=size||(prev&&prev[1]>=c)||!valid(points[i])||!valid(points[i+1]))xy=false;
    if(!valid(points?.[i+2]))xyz=false;
    if(prev&&xy){
      const j=3*prev[1],dx=points[i]-points[j],dy=points[i+1]-points[j+1];
      plan.add(Math.hypot(dx,dy));
      if(xyz)spatial.add(Math.hypot(dx,dy,points[i+2]-points[j+2]));
    }
    prev=row;
  }
  if(!ordered||(check.station_count!=null&&check.station_count!==rows.length)||
     (check.first!=null&&check.first!==rows[0][0])||(check.last!=null&&check.last!==rows[rows.length-1][0])){
    out.warnings.push('桩号顺序、首末里程或断面数量不一致，无法核定路线。');return;
  }
  out.first=rows[0][0];out.last=rows[rows.length-1][0];
  if(rows.length>1&&xy){
    out.planLength=plan.value();
    if(xyz)out.spatialLength=spatial.value();
  }
  if(out.spatialLength===null)out.warnings.push('中桩不足或坐标缺失，未跨缺测断面连接。');
  out.current=section(rows,index,points,size);
  if(!out.current)out.warnings.push('当前断面序号或点索引无效。');
  else if(out.current.leftOffset===null||out.current.rightOffset===null)
    out.warnings.push('端点或横向单位向量不完整，部分偏距无法核定。');
  if(!out.groundChecked){
    out.warnings.push('未核对原地面，待核桩数未知。');return;
  }
  out.missingGroundCount=missing;
  if(missing)out.warnings.push(missing+' 个断面缺少一侧或两侧端点地面对照。待核仅按模型标记统计。');
  const gaps=data.gaps,flagged=new Set();
  if(!Array.isArray(gaps)||gaps.length>2*rows.length||gaps.some(g=>!Array.isArray(g)||
      g.length!==3||!stations.has(g[0])||!['left','right'].includes(g[1])||!(g[2]===null||valid(g[2]))||
      stations.get(g[0])[g[1]==='left'?8:9]!==g[2])){
    out.warnings.push('待核记录缺失或与原始里程不匹配。');return;
  }
  for(const g of gaps)flagged.add(g[0]);
  out.pendingCount=flagged.size;
  if(out.current)out.current.pending=flagged.has(out.current.station);
}

function read(data,index,visibleKeys=null){
  const out={name:text(data?.name,'当前道路'),filtered:visibleKeys!==null,groups:[],warnings:[],
    area:null,projectedArea:null,triangles:null,planLength:null,spatialLength:null,alignmentLength:null,
    first:null,last:null,sectionCount:null,pendingCount:null,missingGroundCount:null,
    groundChecked:data?.check?.ground_checked===true,current:null};
  if(data?.schema!=='mining-road-view/1'){
    out.warnings.push('请先打开可核对的三维道路模型。');return out;
  }
  const p=data.points,check=data.check||{};
  if(valid(check.plan_m)&&check.plan_m>=0)out.alignmentLength=check.plan_m;
  const size=array(p)&&p.length%3===0&&p.length<=1440000&&
    (check.shared_vertices==null||check.shared_vertices===p.length/3)?p.length/3:0;
  if(!size)out.warnings.push('共享顶点数据缺失或数量不一致。');
  route(out,data,index,size?p:[],size);
  surface(out,data,visibleKeys,p,size);
  return out;
}

const value=(n,digits=3)=>Number.isFinite(n)?
  (Math.abs(n)<.5*10**-digits?0:n).toLocaleString('zh-CN',{minimumFractionDigits:digits,maximumFractionDigits:digits}):'—';
const num=n=>value(n,0);
function station(n){
  if(!Number.isFinite(n))return '—';
  const [base,exp]=String(Math.abs(n)).split('e'),mm=Math.round(Number(base+'e'+(Number(exp||0)+3)));
  return (n<0?'−':'')+'K'+Math.floor(mm/1000000)+'+'+(mm%1000000/1000).toFixed(3).padStart(7,'0');
}
const scope=q=>q.filtered?'所选面组 · 轴线和待核统计仍为全线':'全线面组 · 含隐藏图层';
function panel(data,index,visibleKeys=null){
  const q=read(data,index,visibleKeys),c=q.current;
  const metric=(label,n,unit)=>'<div><span>'+label+'</span><strong>'+value(n)+' <small>'+unit+'</small></strong></div>';
  const line=g=>'<tr><th scope="row">'+html(g.name)+'</th><td>'+num(g.triangles)+'</td><td>'+value(g.area)+
    '</td><td>'+value(g.projectedArea)+'</td></tr>';
  return '<section class="rq-panel" aria-label="道路设计工程量"><div class="rq-head"><strong>'+html(q.name)+
    '</strong><span>'+scope(q)+'</span></div><div class="rq-note">'+limits+'</div>'+
    q.warnings.map(s=>'<div class="rq-warning">'+html(s)+'</div>').join('')+
    '<div class="rq-metrics">'+metric('平面轴长',q.planLength,'m')+metric('空间轴长',q.spatialLength,'m')+
    metric('空间面积',q.area,'m²')+metric('水平投影累加',q.projectedArea,'m²')+'</div>'+
    '<div class="rq-detail"><div>'+station(q.first)+' 至 '+station(q.last)+'</div><div>设计里程 '+value(q.alignmentLength)+
    ' m</div><div>断面 '+num(q.sectionCount)+' 个</div><div>待核 '+num(q.pendingCount)+' 个桩号</div></div>'+
    '<div class="rq-caption">'+method+' 同桩两侧待核只计一次。</div>'+
    (c?'<div class="rq-current"><strong>第 '+(c.index+1)+' 断面　'+station(c.station)+'</strong>'+
    (c.pending?' <b>待核</b>':'')+'<div class="rq-detail"><div>左端 '+value(c.leftOffset)+' m · '+num(c.leftPoints)+
    ' 点</div><div>右端 '+value(c.rightOffset)+' m · '+num(c.rightPoints)+' 点</div></div>'+
    '<div class="rq-caption">原始里程 '+c.station+' m · 共 '+num(c.points)+' 点。'+sides+'</div></div>':'')+
    (q.groups.length?'<div class="rq-scroll" tabindex="0" role="region" aria-label="分组工程量">'+
    '<table class="rq-table"><thead><tr><th>设计面组</th><th>三角面</th><th>空间面积<br>m²</th>'+
    '<th>水平投影<br>m²</th></tr></thead><tbody>'+q.groups.map(line).join('')+
    '</tbody><tfoot>'+line({...q,name:'合计'})+'</tfoot></table></div>':'')+'</section>';
}

function cell(v){
  if(v==null)return '';
  if(typeof v==='number')return Number.isFinite(v)?String(v):'';
  let s=text(v,'');
  if(/^[\s\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]*[=+\-@＝＋－＠]/u.test(s))s="'"+s;
  return '"'+s.replace(/"/g,'""')+'"';
}
function csv(data,index,visibleKeys=null){
  const q=read(data,index,visibleKeys),c=q.current;
  const rows=[['类别','项目','数值','单位'],['道路','名称',q.name],['道路','统计范围',scope(q)],
    ['全线','平面轴长',q.planLength,'m'],['全线','空间轴长',q.spatialLength,'m'],
    ['全线','设计里程',q.alignmentLength,'m'],['全线','起点里程',q.first,'m'],['全线','终点里程',q.last,'m'],
    ['全线','断面数量',q.sectionCount,'个'],['全线','待核桩号（同桩只计一次）',q.pendingCount,'个'],
    ['全线','端点地面对照不完整',q.missingGroundCount,'个断面']];
  if(c)rows.push(['当前断面','序号',c.index+1],['当前断面','里程',c.station,'m'],
    ['当前断面','左端偏距',c.leftOffset,'m'],['当前断面','右端偏距',c.rightOffset,'m'],
    ['当前断面','左侧点数',c.leftPoints,'点'],['当前断面','右侧点数',c.rightPoints,'点'],
    ['当前断面','含中桩点数',c.points,'点']);
  for(const g of [...q.groups,{...q,name:'合计'}])rows.push([g.name,'三角面',g.triangles,'个'],
    [g.name,'空间面积',g.area,'m²'],[g.name,'水平投影累加',g.projectedArea,'m²']);
  for(const s of [limits,method,sides,...q.warnings])rows.push(['说明',s]);
  return rows.map(([a,b,c,d])=>[a,b,c,d].map(cell).join(',')).join('\r\n');
}
root.MineRoadQuantities=Object.freeze({read,panel,csv});
})(window);
