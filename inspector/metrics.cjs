'use strict';
// This factory is also embedded verbatim in the offline viewer.
module.exports=function inspector(c){
  'use strict';
  // Geometry in the primary viewport only. Dimension lines, leaders, section
  // insets and the crosses in shaft symbols also use LINE, so whitelist layers.
  const layers=new Set([
    'BENCH_CREST','BENCH_TOE','PIT_RIM','ROAD_AXIS','ROAD_EDGE','SURFACE_LIMIT',
    'CONTOUR','PLANT_YARD','MINERAL_BAND','TURNING_PAD','BUILDING','CONVEYOR','SILO','STOCKPILE',
    'LEVEL_AXIS','RAMP_AXIS','FOCUS_AXIS','DRIFT_BOUNDARY','FOCUS_BOUNDARY','SECTION_PROFILE',
    'TERRAIN_20M','ALIGNMENT','PAVEMENT_EDGE','EXISTING_GROUND','DESIGN_LINE'
  ]);
  const valid=p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite);
  const axes=new Set(['ALIGNMENT','ROAD_AXIS','DESIGN_LINE']);
  const priority=h=>h.layer==='FOCUS_AXIS'||h.layer==='VENT_FOCUS'?2:Number(axes.has(h.layer));
  const same=(a,b)=>a[0]===b[0]&&a[1]===b[1];
  const metric=m=>m?.unit==='m'&&m.box?.length===4&&Number.isFinite(m.scale)&&m.scale>0;
  function vertices(model,item){
    if(!metric(model)||!Array.isArray(item?.points))return null;
    const points=[];
    for(const p of item.points){
      if(!valid(p)||!c.inside(p,model.box))return null;
      if(!points.length||!same(p,points.at(-1)))points.push(p);
    }
    // Respect the CAD closed bit. A return trip on an open line is still a trip.
    if(item.closed&&points.length>1&&same(points[0],points.at(-1)))points.pop();
    return points;
  }
  function paths(model){
    if(!metric(model))return [];
    const out=[];
    for(const [index,item] of model.items.entries()){
      if(model.code==='UG-04'?!c.ventLine(item):model.code==='OP-02'?(!c.pitLine(item.layer)||item.closed):!layers.has(item.layer))continue;
      if(!['LINE','LWPOLYLINE'].includes(item.kind))continue;
      if(item.kind==='LINE'&&item.points?.length!==2)continue;
      const points=vertices(model,item);
      if(!points||points.length<2)continue;
      const closed=item.kind==='LWPOLYLINE'&&!!item.closed;
      out.push({index,layer:item.layer,points,closed});
    }
    return out;
  }

  // All hit testing uses paper millimetres, including the click tolerance.
  function nearest(candidates,p,margin,hidden=new Set()){
    if(!valid(p)||!Number.isFinite(margin)||margin<0)return [];
    const [x,y]=p,hits=new Map();
    for(const path of candidates){
      const {points,closed,index,layer}=path;
      if(hidden.has(layer))continue;
      let at=null,best=margin*margin;
      for(let i=1;i<points.length+Number(!!closed);i++){
        const a=points[i-1],b=points[i%points.length];
        const dx=b[0]-a[0],dy=b[1]-a[1],den=dx*dx+dy*dy;
        if(!den)continue;
        const t=((x-a[0])*dx+(y-a[1])*dy)/den;
        const u=t<=0?a[0]:t>=1?b[0]:a[0]+dx*t;
        const v=t<=0?a[1]:t>=1?b[1]:a[1]+dy*t;
        const d=(x-u)**2+(y-v)**2;
        if(d<=best){best=d;at=[u,v];if(!d)break;}
      }
      if(!at)continue;
      const distance=Math.sqrt(best);
      if(!hits.has(index)||hits.get(index).distance>distance)
        hits.set(index,{index,layer,points,closed,at,distance});
    }
    // Ignore roundoff below 1e-9 paper millimetres at exact crossings.
    const rank=h=>Math.round(h.distance*1e9);
    return [...hits.values()].sort((a,b)=>rank(a)-rank(b)||priority(b)-priority(a)||a.index-b.index);
  }

  function side(a,b,p){
    const x=(b[0]-a[0])*(p[1]-a[1]),y=(b[1]-a[1])*(p[0]-a[0]);
    return Math.abs(x-y)<=16*Number.EPSILON*(Math.abs(x)+Math.abs(y))?0:Math.sign(x-y);
  }
  function contourProblem(points){
    const n=points.length;
    if(n<3)return '轮廓顶点不足';
    if(n>16384)return '顶点过多，未核验面积';
    const edges=[];
    for(let i=0;i<n;i++){
      const a=points[i],b=points[(i+1)%n],d=points[(i+2)%n];
      // Adjacent edges may share their endpoint but must not double back.
      if(side(a,b,d)===0&&(a[0]-b[0])*(d[0]-b[0])+(a[1]-b[1])*(d[1]-b[1])>0)
        return '相邻边折返重叠';
      edges.push({a,b,i,lo:Math.min(a[0],b[0]),hi:Math.max(a[0],b[0]),
        bottom:Math.min(a[1],b[1]),top:Math.max(a[1],b[1])});
    }
    // Bound both normal work and worst-case overlap in dense paths.
    edges.sort((a,b)=>a.lo-b.lo);
    let budget=500000;
    for(let i=0;i<n;i++){
      const e=edges[i];
      for(let j=i+1;j<n&&edges[j].lo<=e.hi;j++){
        if(--budget<0)return '轮廓过密，未核验面积';
        const f=edges[j],offset=Math.abs(e.i-f.i);
        if(offset===1||offset===n-1||f.bottom>e.top||e.bottom>f.top)continue;
        if(side(e.a,e.b,f.a)*side(e.a,e.b,f.b)<=0&&side(f.a,f.b,e.a)*side(f.a,f.b,e.b)<=0)
          return '轮廓自交、接触或重叠';
      }
    }
    return '';
  }
  function measure(model,path){
    // A raw marker can supply its centre, never a model perimeter or area.
    // Already filtered paths carry the source vertices without a DXF kind.
    if(path?.kind&&Array.isArray(path.points)){
      const points=c.snapPoints(path,model?.code);
      if(points!==path.points)path={...path,points,closed:false};
    }
    const points=vertices(model,path),closed=!!path?.closed,n=points?.length||0;
    const result={vertices:n,closed,length:null,area:null,reason:'',start:null,end:null};
    if(!n)return {...result,reason:'无有效主图坐标'};
    result.start=c.world(model,points[0]);
    result.end=closed?result.start.slice():c.world(model,points.at(-1));
    if(n===1&&path.points.length===1)return {...result,reason:'单点没有可量测的图线。'};
    // Work in a translated metric frame to avoid subtracting large eastings.
    // These are 2D projections in the drawing plane, never 3D lengths.
    const local={...model,view:{...model.view,cx:0,cy:0}};
    const xy=points.map(p=>c.world(local,p));
    const [x,y]=xy[0];
    let length=0,correction=0,twice=0,magnitude=0;
    for(let i=1;i<n+Number(closed);i++){
      const a=xy[i-1],b=xy[i%n];
      const step=Math.hypot(b[0]-a[0],b[1]-a[1])-correction;
      const next=length+step;
      correction=(next-length)-step;length=next;
      if(closed){
        const u=(a[0]-x)*(b[1]-y),v=(b[0]-x)*(a[1]-y);
        twice+=u-v;magnitude+=Math.abs(u)+Math.abs(v);
      }
    }
    if(!Number.isFinite(length))return {...result,reason:'长度超出计算范围'};
    result.length=length;
    result.reason=!length?'图线退化为点':!closed?'图线未闭合':contourProblem(points);
    if(!result.reason){
      if(!Number.isFinite(twice)||Math.abs(twice)<=Number.EPSILON*n*magnitude)
        result.reason='轮廓退化或面积无法确定';
      else result.area=Math.abs(twice)/2;
    }
    return result;
  }
  return {paths,nearest,measure};
};
