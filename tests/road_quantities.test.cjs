'use strict';
const test=require('node:test'),a=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const sandbox={window:{}};
const local=path.join(__dirname,'road_quantities.js');
const file=fs.existsSync(local)?local:path.join(__dirname,'../skills/mining-cad/scripts/road_quantities.js');
vm.runInNewContext(fs.readFileSync(file,'utf8'),sandbox);
const {read,panel,csv}=sandbox.window.MineRoadQuantities;

// Sloping 3-4-5 triangle, vertical support and reversed overlay.
function model(){
  return {
    schema:'mining-road-view/1',name:'教学弯道',origin:[530000,3200000,100],
    points:[0,0,0, -3,0,4, -3,0,8, 4,0,0, 0,4,3, -5,4,7, 5,4,3],
    sections:[[1000,0,2,1,1,0,[],[],.3,-.2],[1005.5,4,1,1,1,0,[],[],null,0]],
    groups:[{key:'surface',name:'行车道',faces:[0,3,4]}, {key:'wall',name:'支挡面',faces:[0,1,2]},
      {key:'fill',name:'向下坡面',faces:[4,3,0]}],
    check:{first:1000,last:1005.5,plan_m:5.5,shared_vertices:7,triangles:3,
      ground_checked:true,station_count:2,negative_plan_faces:1},
    contours:[[1,2,3,4,5,6]],gaps:[[1000,'left',.3],[1000,'right',-.2]]
  };
}

test('metres, chord lengths, station limits and zero-based section selection',()=>{
  const d=model(),q=read(d,0),c=q.current,r=read(d,1).current;
  a.deepEqual([q.planLength,q.spatialLength,q.alignmentLength],[4,5,5.5]);
  a.deepEqual([q.first,q.last,q.sectionCount],[1000,1005.5,2]);
  a.deepEqual([q.pendingCount,q.missingGroundCount],[1,1]);
  a.deepEqual([c.station,c.leftOffset,c.rightOffset,c.leftPoints,c.rightPoints,c.points,c.pending],
    [1000,-3,4,2,1,4,true]);
  a.deepEqual([r.station,r.leftOffset,r.rightOffset,r.points,r.pending],[1005.5,-5,5,3,false]);
  for(const i of [-1,2,1.5,NaN,undefined,'1',null]){
    a.equal(read(d,i).current,null);a.equal(read(d,i).planLength,4);
  }
});

test('translation and rotation preserve signed lateral offsets',()=>{
  const d=model();
  d.origin=[-1000000,550000,800];
  for(let i=0;i<d.points.length;i+=3){
    const [x,y]=d.points.slice(i,i+2);
    d.points[i]=100-y;d.points[i+1]=200+x;
  }
  for(const s of d.sections){s[4]=0;s[5]=1;}
  const q=read(d,0);
  a.deepEqual([q.planLength,q.spatialLength,q.area,q.projectedArea],[4,5,26,16]);
  a.deepEqual([q.current.leftOffset,q.current.rightOffset],[-3,4]);
  d.sections[0][5]=2;
  a.equal(read(d,0).current.leftOffset,null);
  d.sections[0][2]=5;
  a.equal(read(d,0).current,null);
});

test('3D area, zero projection of a wall and absolute overlays',()=>{
  const q=read(model(),0);
  a.deepEqual(Array.from(q.groups,g=>[g.key,g.area,g.projectedArea]),
    [['surface',10,8],['wall',6,0],['fill',10,8]]);
  a.deepEqual([q.area,q.projectedArea,q.triangles],[26,16,3]);
  for(const s of [panel(model(),0),csv(model(),0)]){
    a.match(s,/开放曲面/);a.match(s,/重叠处重复计入/);a.match(s,/不能作为占地面积/);
    a.doesNotMatch(s,/m³|土方量合计/);
  }
});

test('only mesh faces count, filtering never shortens the route',()=>{
  const d=model();
  d.groups.push({key:'trace',faces:[0,3,4]},{key:'samples',type:'LineSegments',faces:[0,1,2]},
    {key:'dots',mode:0,faces:[1,3,4]}, {key:'reference',lines:[1,2,3]}, {key:'guide',primitive:'line_strip'});
  a.equal(read(d,0).triangles,3);
  for(const keys of [new Set(['wall','grid']),['wall','wall']]){
    const q=read(d,0,keys);
    a.deepEqual([q.area,q.projectedArea,q.triangles,q.spatialLength],[6,0,1,5]);
    a.equal(q.groups.length,1);
    a.doesNotMatch(csv(d,0,keys),/向下坡面|行车道/);
    a.match(panel(d,0,keys),/所选面组/);
  }
  for(const keys of [[],new Set(),['grid','trace'],'surface']){
    const q=read(d,0,keys);
    a.equal(q.area,null);a.equal(q.groups.length,0);a.ok(q.warnings.length);
  }
});

test('typed point and index arrays',()=>{
  const d=model();
  d.points=Float64Array.from(d.points);
  d.groups.forEach(g=>{g.faces=Uint32Array.from(g.faces);});
  a.equal(read(d,1).area,26);
});

test('malformed faces and inconsistent metadata do not produce partial totals',()=>{
  for(const bad of [[0,3],[0,1,7],[0,-1,2],[0,1.5,2],[0,1,'2'],[0,0,1],[0,null,1],null]){
    const d=model();d.groups[0].faces=bad;
    const q=read(d,0);
    a.equal(q.area,null);a.equal(q.projectedArea,null);a.equal(q.triangles,null);a.ok(q.warnings.length);
  }
  const mismatch=model();mismatch.check.triangles=4;
  a.equal(read(mismatch,0).area,null);
  const d=model();d.check.shared_vertices=100;
  a.equal(read(d,0).area,null);a.equal(read(d,0).planLength,null);
  const dup=model();dup.groups[1].key='surface';
  a.equal(read(dup,0).area,null);
});

test('missing coordinates and broken station order never bridge gaps',()=>{
  const d=model();
  d.points[14]=null;
  const q=read(d,0);
  a.equal(q.planLength,4);a.equal(q.spatialLength,null);a.equal(q.area,null);
  const bad=model();bad.sections.splice(1,0,[1001,100,0,0,1,0]);bad.check.station_count=3;
  a.equal(read(bad,0).planLength,null);
  for(const m of [999,1000,null,Infinity]){
    const d=model();d.sections[1][0]=d.check.last=m;
    a.equal(read(d,1).planLength,null);
  }
  const single=model();single.sections.pop();single.check.station_count=1;single.check.last=1000;
  a.equal(read(single,0).spatialLength,null);
});

test('ground missing, zero alerts and distinct chainages with coincident labels',()=>{
  const d=model();
  d.check.ground_checked=false;d.gaps=[];
  a.equal(read(d,0).pendingCount,null);
  a.match(panel(d,0),/未核对原地面/);
  d.check.ground_checked=true;
  a.equal(read(d,0).pendingCount,0);
  d.sections[1][0]=d.check.last=1000.0001;
  d.gaps=[[1000,'left',.3],[1000.0001,'left',null]];
  a.equal(read(d,0).pendingCount,2);
  a.match(csv(d,1),/1000\.0001/);
  d.gaps.push([1002,'left',.1]);
  a.equal(read(d,0).pendingCount,null);
  d.gaps=[[1000,'right',.3]];
  a.equal(read(d,0).pendingCount,null);
  d.gaps=undefined;
  a.equal(read(d,0).pendingCount,null);
});

test('missing model or fields yield visible warnings without invalid numbers',()=>{
  for(const d of [null,{}, {...model(),schema:'other'}, {...model(),points:null},
    {...model(),sections:null}, {...model(),groups:[]}, {...model(),check:null}]){
    a.ok(read(d,0).warnings.length);
    a.doesNotMatch(panel(d,0)+csv(d,0),/Infinity|NaN|undefined|\[object Object\]/);
  }
});

test('escape HTML, formulas, delimiters and newlines while preserving signed numbers',()=>{
  const d=model();
  d.name=' \t=HYPERLINK("bad","file")\r\ntext';d.groups[0].name='<img src=x onerror="x">&';
  const rendered=panel(d,0),file=csv(d,0);
  a.doesNotMatch(rendered,/<img|onerror="x"/);
  a.match(rendered,/&lt;img/);
  a.match(file,/"'=HYPERLINK\(""bad"",""file""\)/);
  a.match(file,/"左端偏距",-3,"m"/);
  for(const char of ['@','+','-','=','＝','＋','－','＠']){
    d.groups[1].name='\n\t'+char+'attack';
    a.ok(csv(d,0).includes("\"'"+char+"attack\""));
  }
});

test('repeated reads, panel and CSV leave the original frozen tree intact',()=>{
  const d=model(),before=JSON.stringify(d);
  function freeze(o){
    if(o&&typeof o==='object'){Object.values(o).forEach(freeze);Object.freeze(o);}
  }
  freeze(d);
  a.equal(panel(d,0),panel(d,0));a.equal(csv(d,0),csv(d,0));
  a.equal(read(d,1,['surface']).area,10);
  a.equal(JSON.stringify(d),before);
});
