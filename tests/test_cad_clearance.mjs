import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const window={};
const source=new URL('../skills/mining-cad/scripts/desk_clearance.js',import.meta.url);
vm.runInNewContext(readFileSync(source,'utf8'),{window},{filename:'desk_clearance.js'});
const {nearest,pair}=window.MineClearance;
const close=(a,b,tol=1e-9)=>assert.ok(Math.abs(a-b)<=tol,a+' != '+b);
const sub=(a,b)=>a.map((v,i)=>v-b[i]);
const dist=(a,b)=>Math.hypot(...sub(a,b));
const near=(p,q,tol)=>close(dist(p,q),0,tol);
const row=id=>({airway_id:id,start_node:'a'+id,end_node:'b'+id});
const tri=(id,a,b,c)=>({row:row(id),points:[...a,...b,...c],faces:[0,1,2]});
const point=(id,p)=>tri(id,p,p,p);
const floor=(id,z=0)=>tri(id,[-10,-10,z],[10,-10,z],[0,10,z]);

// Same flat ring and cap indexing as desk_view.rings for convex sections.
function prism(id,start,end,section){
  const n=section.length,faces=[];
  for(let k=0;k<n;k++){
    const j=(k+1)%n;
    faces.push(k,j,k+n,j,j+n,k+n);
  }
  for(let j=1;j<n-1;j++)faces.push(0,j+1,j,n,n+j,n+j+1);
  const points=[start,end].flatMap(x=>section.flatMap(([y,z])=>[x,y,z]));
  return {row:row(id),points,faces};
}
const box=(id,x,y,z,d=1)=>prism(id,x,x+d,[[y,z],[y+d,z],[y+d,z+d],[y,z+d]]);

function check(pieces,selected,id,other,distance,tol=1e-9){
  const r=nearest(pieces,selected);
  assert.equal(r?.id,id);
  assert.equal(r.other,other);
  for(const p of [r.a,r.b]){
    assert.equal(p.length,3);
    assert.ok(p.every(Number.isFinite));
  }
  close(r.distance,distance,tol);
  close(dist(r.a,r.b),distance,tol);
  return r;
}

test('closed prisms use actual side and cap faces, including hidden segments and updated previews',()=>{
  const x=box(14,0,0,0),y=box(25,3,0,0);
  x.a=y.a=[30,0,0];x.b=y.b=[31,0,0];y.mesh={visible:false};
  const before=structuredClone([x,y]);
  const r=check([x,y],[14],14,25,2);
  close(r.a[0],1);close(r.b[0],3);
  r.b[0]=1000;
  assert.deepEqual([x,y],before);
  Object.assign(y,box(25,0,-5,0));
  const s=check([x,y],[14],14,25,4);
  close(s.a[1],0);close(s.b[1],-4);
  check([x,box(26,2,3,4)],[14],14,26,Math.sqrt(14));
});

test('face-interior projection preserves the selected side and local coordinates',()=>{
  const a=tri(1,[0,0,0],[0,3,-3],[3,0,-3]);
  const b=tri(2,[2,2,-1],[3,3,0],[4,2,0]);
  for(const id of [1,2]){
    const r=check([b,a],[id],id,3-id,Math.sqrt(3));
    near(id===1?r.a:r.b,[1,1,-2]);
    near(id===1?r.b:r.a,[2,2,-1]);
  }
});

test('interior skew edges and very nearly parallel edges give the common perpendicular',()=>{
  const a=tri(1,[-4,0,0],[4,0,0],[0,0,-3]);
  for(const dy of [1,1e-9]){
    const b=tri(2,[-2,-dy,2],[2,dy,2],[0,0,5]);
    const r=check([a,b],[1],1,2,2);
    near(r.a,[0,0,0]);near(r.b,[0,0,2]);
  }
});

test('piercing the interior counts as intersection even when the rims never meet',()=>{
  const a=floor(1),b=tri(2,[0,0,-3],[0,0,7],[2,0,8]);
  for(const id of [1,2]){
    const hit=check([a,b],[id],id,3-id,0);
    assert.equal(hit.distance,0);
    near(hit.a,hit.b);close(hit.a[2],0);close(hit.a[1],0);
    assert.ok(hit.a[0]>=0&&hit.a[0]<=2);
  }
});

test('coplanar crossing with no vertex inside, nested patches, point, edge and cap contact',()=>{
  const a=tri(1,[-3,-1,0],[3,-1,0],[0,3,0]);
  const b=tri(2,[-3,1,0],[3,1,0],[0,-3,0]);
  const c=tri(2,[-1,0,0],[1,0,0],[0,1,0]);
  for(const pair of [[a,b],[a,c],[box(1,0,0,0),box(2,1,1,1)],
    [box(1,0,0,0),box(2,1,1,0)],[box(1,0,0,0),box(2,1,0,0)]]){
    const hit=check(pair,[1],1,2,0);
    assert.equal(hit.distance,0);
    near(hit.a,hit.b);
  }
});

test('degenerate faces reduce to segments or points with no lost crossings',()=>{
  const line=tri(1,[0,0,-2],[0,0,2],[0,0,1]);
  check([line,floor(2)],[1],1,2,0);
  check([line,tri(2,[2,0,1],[2,0,2],[2,0,3])],[1],1,2,2);
  const hit=check([line,point(2,[1,1,0])],[2],2,1,Math.SQRT2);
  near(hit.b,[0,0,0]);
  check([point(1,[1,2,3]),point(2,[4,6,3])],[1],1,2,5);
});

test('a fully enclosed surface has positive separation, without a containment verdict',()=>{
  check([box(1,0,0,0,10),box(2,3,3,3,1)],[2],2,1,3);
});

test('large offsets preserve millimetre gaps and oblique submillimetre translations',()=>{
  const x=36542935,y=2896000,z=841.5;
  const a=box(1,x,y,z),b=box(2,x+1.001,y,z);
  const gap=check([a,b],[1],1,2,.001,5e-9);
  close(gap.a[0],x+1);close(gap.b[0],x+1.001);
  const c=tri(3,[x,y,z],[x+4,y,z-4],[x,y+4,z-4]);
  const d=point(4,[x+1,y+1,z-2+.0001]);
  check([c,d],[4],4,3,.0001/Math.sqrt(3),5e-9);
  check([floor(1),floor(2,1e-10)],[1],1,2,1e-10,1e-16);
});

test('group and external exclusions are bidirectional, adjacency applies to each pair only',()=>{
  const x=box(1,0,0,0),y=box(2,0,0,0),z=box(3,3,0,0),external=box(4,0,0,0);
  external.row.role='external';
  for(const a of ['start_node','end_node'])for(const b of ['start_node','end_node']){
    x.row=row(1);z.row=row(3);z.row[a]=x.row[b];
    assert.equal(nearest([x,z,external],[1]),null);
    check([x,y,z,external],[1,2],2,3,2);
    check([x,y,z,external],[1],1,2,0);
  }
  assert.equal(nearest([x,y,external],[4]),null);
  assert.equal(nearest([x,y,external],[1,2]),null);
  assert.equal(nearest([x,y],[]),null);
});

test('multiple solutions are deterministic across selection and scene order',()=>{
  const p=[box(2,0,0,0),box(5,0,0,0),box(8,3,0,0),box(9,-3,0,0)];
  const a=check(p,[5,2],2,8,2);
  assert.deepEqual(nearest(p.reverse(),[2,5]),a);
});

test('an ordered pair stays fixed when another surface becomes nearer',()=>{
  const scene=[box(1,0,0,0),box(2,3,0,0),box(3,7,0,0)];
  assert.equal(nearest(scene,[1]).other,2);
  assert.equal(pair(scene,1,3).distance,6);
  Object.assign(scene[0],box(1,5,0,0));
  Object.assign(scene[1],box(2,-1,0,0));
  assert.equal(nearest(scene,[1]).other,3);
  const r=pair(scene,1,2);
  assert.equal(r.id,1);assert.equal(r.other,2);
  close(r.distance,5);close(r.a[0],5);close(r.b[0],0);
  const reverse=pair(scene,2,1);
  close(reverse.distance,5);close(reverse.a[0],0);close(reverse.b[0],5);
});

test('ordered pairs reject unknown IDs and exclude self, external and adjacent segments',()=>{
  const scene=[floor(1),floor(2,2),floor(3,3)];
  scene[1].row.end_node=scene[0].row.start_node;
  scene[2].row.role='external';
  for(const [x,y] of [[1,1],[1,2],[2,1],[3,2],[1,3]])assert.equal(pair(scene,x,y),null);
  for(const bad of [0,1.2,'3',NaN,4,null,undefined]){
    assert.throws(()=>pair(scene,1,bad),/编号|找不到/);
    assert.throws(()=>pair(scene,bad,1),/编号|找不到/);
  }
});

test('seeded oblique witnesses lie on both triangles and define supporting planes',()=>{
  let seed=1719;
  const random=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/2**32);
  const dot=(u,v)=>u[0]*v[0]+u[1]*v[1]+u[2]*v[2];
  function area(a,b,c){
    const [x,y,z]=sub(b,a),[i,j,k]=sub(c,a);
    return Math.hypot(y*k-z*j,z*i-x*k,x*j-y*i)/2;
  }
  function witness([a,b,c],p,q){
    close(area(p,a,b)+area(p,b,c)+area(p,c,a),area(a,b,c),1e-8);
    // These half-spaces bound the separation of any pair of convex
    // combinations of vertices, independently of the solver's feature tests.
    for(const v of [a,b,c])assert.ok(dot(sub(v,p),sub(p,q))>=-1e-8);
  }
  const patch=()=>Array.from({length:3},()=>[random()*10,random()*10,random()*10]);
  for(let i=0;i<160;i++){
    const a=patch(),b=patch(),pieces=[tri(17,...a),tri(31,...b)];
    const r=nearest(pieces,[17]);
    witness(a,r.a,r.b);witness(b,r.b,r.a);
    close(r.distance,dist(r.a,r.b));
    close(pair(pieces,31,17).distance,r.distance);
  }
});

test('invalid IDs, nodes and malformed geometry fail explicitly even outside the nearest pair',()=>{
  const a=floor(1),b=floor(2,1);
  for(const ids of [[0],[-1],[1,1],[1.2],[NaN],['1'],[10],null,{}])
    assert.throws(()=>nearest([a,b],ids),/编号|找不到/);
  for(const rowBad of [row(1),row('3'),row(0),{...row(3),start_node:' '}])
    assert.throws(()=>nearest([a,b,{...floor(3),row:rowBad}],[1]),/编号|节点/);
  for(const bad of [{points:[1,2]},{points:[0,,1]},{points:[0,1,NaN]},{points:[1,'2',3]},
    {points:[1,Infinity,2]},{points:[1e250,2,3]},{faces:[]},{faces:[0,1]},
    {faces:[0,-1,2]},{faces:[0,1,1.2]},{faces:[0,1,3]}])
    assert.throws(()=>nearest([a,b,{...floor(3,1000),...bad}],[1]),/V3.*(三角面|坐标)/);
});

test('199 synthetic 16-sided capped segments support both single and grouped queries',t=>{
  const pieces=Array.from({length:199},(_,i)=>prism(i+1,0,100,Array.from({length:16},(_,k)=>{
    const angle=k*Math.PI/8;
    return [5*i+2*Math.cos(angle),2*Math.sin(angle)];
  })));
  const group=pieces.filter((_,i)=>i%2===0).map(p=>p.row.airway_id);
  const start=performance.now();
  check(pieces,[88],88,87,1);
  const middle=performance.now();
  check(pieces,group,1,2,1);
  const end=performance.now();
  t.diagnostic('199 segments, single '+(middle-start).toFixed(1)+' ms, 100 selected '+(end-middle).toFixed(1)+' ms');
  // Diagonal tubes have overlapping axis-aligned boxes despite a real gap.
  for(const {points} of pieces)for(let j=0;j<points.length;j+=3){
    const x=points[j],y=points[j+1];
    points[j]=(x-y)/Math.SQRT2;
    points[j+1]=(x+y)/Math.SQRT2;
  }
  const rotated=performance.now(),r=nearest(pieces,group);
  t.diagnostic('199 diagonal segments, 100 selected '+(performance.now()-rotated).toFixed(1)+' ms');
  assert.ok(group.includes(r.id)&&!group.includes(r.other));
  assert.equal(Math.abs(r.id-r.other),1);
  close(r.distance,1);close(dist(r.a,r.b),1);
});

test('a changed nearest neighbour uses its own baseline, never the old minimum',()=>{
  const {comparison,measure}=window.MineClearance;
  const before=[point(1,[0,0,0]),point(2,[0,2,0]),point(3,[0,-4,0])];
  const moved=[point(1,[0,-3,0]),...before.slice(1)];
  const old=nearest(before,[1]),hit=nearest(moved,[1]);
  assert.equal(old.other,2);assert.equal(hit.other,3);
  assert.throws(()=>comparison(old,hit),/同一对/);
  const text=comparison(pair(before,hit.id,hit.other),hit);
  assert.deepEqual({...text},{label:'V001 ↔ V003',before:'4.000 m',now:'1.000 m',change:'缩短 3.000 m'});
  assert.equal(measure(0),'0 m');
  assert.equal(measure(.0002),'0.200 mm');
  assert.equal(measure(2e-8),'<0.001 mm');
  assert.throws(()=>measure(-1));
});

test('changing a movement invalidates old labels, cancels stale timers and follows fresh mesh buffers',()=>{
  const w={},jobs=[];
  const el=()=>({hidden:true,dataset:{},textContent:''});
  const parts=new Map(),box={...el(),isConnected:true,querySelector:q=>{
    if(!parts.has(q))parts.set(q,el());
    return parts.get(q);
  }};
  const timers={setTimeout:f=>{jobs.push(f);return jobs.length;},clearTimeout:()=>{}};
  vm.runInNewContext(readFileSync(source,'utf8'),{window:w,...timers});
  const view={pieces:[point(1,[0,0,0]),point(2,[0,2,0]),point(3,[0,-4,0])],
    cad:{hidden:k=>k==='v3'},draw:()=>{}};
  const monitor=w.MineClearance.monitor(view,box,[1],()=>false);
  view.pieces[0].points=point(1,[0,1,0]).points;
  monitor.update('first');
  view.pieces[0].points=point(1,[0,-3,0]).points;
  monitor.update('second');jobs[0]();
  assert.equal(box.dataset.state,'waiting');assert.equal(box.dataset.a,undefined);
  jobs[1]();
  assert.equal(box.dataset.state,'ready');assert.equal(box.dataset.before,4);
  assert.equal(box.dataset.distance,1);
  assert.match(parts.get('#mvGapNote').textContent,/V003 当前隐藏/);
  monitor.update('third');
  assert.equal(box.dataset.distance,undefined);
  monitor.update('');jobs[2]();
  assert.equal(box.hidden,true);assert.equal(box.dataset.b,undefined);
  monitor.update('last');monitor.dispose();jobs[3]();
  assert.equal(box.dataset.distance,undefined);
});

test('breaks the actual witness line into horizontal magnitude and signed height',()=>{
  const {witness,comparison}=window.MineClearance;
  const a=[474321.125,2500221,120],b=[474324.125,2500217,108];
  const d=witness(a,b),reverse=witness(b,a);
  assert.deepEqual({...d},{horizontal:5,rise:-12,h:'5.000 m',z:'−12.000 m'});
  assert.equal(reverse.z,'+12.000 m');assert.equal(reverse.h,d.h);
  close(Math.hypot(d.horizontal,d.rise),13);
  assert.equal(witness(a,a).z,'0 m');
  assert.equal(witness([0,0,0],[0,0,-.0002]).z,'−0.200 mm');
  const diff=comparison({id:6,other:7,distance:7},{id:6,other:7,distance:.0002});
  assert.equal(diff.change,'缩短 6.999800 m');
});

test('measured separation projects to scale even looking straight through both points',()=>{
  const {sideView}=window.MineClearance;
  const start=[14,-32,8];
  assert.equal(sideView([0,1,0],start,start),null);
  for(const v of [[1,0,0],[0,-1,0],[0,0,1],[3,-4,-12],[-18,4.2,.0002]]){
    const end=start.map((x,i)=>x+v[i]),n=Math.hypot(...v),d=v.map(x=>x/n);
    for(const eye of [[0,0,1],[1,0,0],d,d.map(x=>-x),[.8,.6,0]]){
      const {yaw,pitch}=sideView(eye,start,end),c=Math.cos(pitch);
      const dir=[c*Math.cos(yaw),c*Math.sin(yaw),Math.sin(pitch)];
      close(d.reduce((s,value,i)=>s+dir[i]*value,0),0,1e-12);
      close(Math.hypot(...dir),1,1e-12);
    }
  }
});
