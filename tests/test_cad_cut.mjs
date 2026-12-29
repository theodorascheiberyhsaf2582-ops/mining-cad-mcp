import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {types} from 'node:util';
import vm from 'node:vm';

const window={};
const source=new URL('../skills/mining-cad/scripts/desk_cut.js',import.meta.url);
vm.runInNewContext(readFileSync(source,'utf8'),{window},{filename:'desk_cut.js'});
const {plane,clipItem}=window.MineCut;
const origin=Object.freeze([36542935,2896000,841.5]);
const path=(p,closed=false)=>({p,closed,faces:null});
const triangle=p=>({p,closed:false,faces:[[0,1,2]]});
const close=(a,b,tol=1e-8)=>assert.ok(Math.abs(a-b)<=tol,a+' != '+b);
const delta=(a,b)=>a.map((v,i)=>v-b[i]);
const distance=(a,b)=>Math.hypot(...delta(a,b));

function area({p,faces}){
  let sum=0;
  for(const face of faces){
    assert.equal(face.length,3);
    for(const i of face)assert.ok(Number.isInteger(i)&&i>=0&&i<p.length);
    const [a,b,c]=face.map(i=>p[i]);
    const [x,y,z]=delta(b,a),[u,v,w]=delta(c,a);
    sum+=Math.hypot(y*w-z*v,z*u-x*w,x*v-y*u)/2;
  }
  return sum;
}

function clip(item,axis,offset,high){
  const before=structuredClone(item);
  const out=clipItem(item,plane(axis,origin[axis]+offset,high,origin));
  assert.deepEqual(item,before);
  const {p,faces,edges,cuts}=out;
  assert.ok(Array.isArray(p)&&Array.isArray(edges)&&Array.isArray(cuts));
  assert.ok(faces===null||Array.isArray(faces));
  for(const point of [...p,...edges.flat(),...cuts.flat()]){
    assert.equal(point.length,3);
    assert.ok(point.every(Number.isFinite));
    assert.ok((high?1:-1)*(point[axis]-offset)>=-1e-8);
  }
  for(const seg of [...edges,...cuts]){
    assert.equal(seg.length,2);
    assert.ok(distance(...seg)>0);
  }
  for(const q of cuts.flat())close(q[axis],offset);
  return out;
}

test('planes reject invalid axes, world coordinates, side flags and incomplete origins',()=>{
  for(const axis of [-1,3,1.5,'1',null,false,NaN,undefined])
    assert.throws(()=>plane(axis,0,true,origin),types.isNativeError);
  for(const v of [null,undefined,'0',true,NaN,Infinity,-Infinity])
    assert.throws(()=>plane(1,v,false,origin),types.isNativeError);
  for(const flag of [0,1,'false',null,undefined])
    assert.throws(()=>plane(2,0,flag,origin),types.isNativeError);
  for(const p of [null,undefined,[],[0,1],[0,1,2,3],[0,,2],[0,'1',2],[0,1,NaN],[Infinity,1,2]])
    assert.throws(()=>plane(0,0,true,p),types.isNativeError);
});

test('a millimetre step at a large easting remains distinct on both sides',()=>{
  const [a,b,c]=[[0,2,3],[.001,2,3],[.002,2,3]];
  for(const high of [true,false]){
    const out=clip(path([a,c]),0,.001,high);
    assert.equal(out.edges.length,1);
    const [start,end]=out.edges[0];
    close(distance(start,high?b:a),0);
    close(distance(end,high?c:b),0);
    assert.equal(clip(path([high?a:c]),0,.001,high).p.length,0);
  }
});

test('single points and strokes on the section belong to either side',()=>{
  const a=[1,2,-3],b=[4,6,-3];
  for(const high of [true,false]){
    const point=clip(path([a]),2,-3,high);
    assert.deepEqual(structuredClone(point.p),[a]);
    assert.equal(point.edges.length,0);
    assert.deepEqual(structuredClone(clip(path([a,b]),2,-3,high).edges),[[a,b]]);
  }
});

test('a clipped polyline keeps its direction without bridging a hidden gap',()=>{
  const a=[1,4,0],b=[3,0,2],c=[5,4,4],d=[7,4,6];
  const item=path([a,b,c,d]);
  const expected=[[a,[2,2,1]],[[4,2,3],c],[c,d]];
  assert.deepEqual(structuredClone(clip(item,1,2,true).edges),expected);
  item.closed=true;
  assert.deepEqual(structuredClone(clip(item,1,2,true).edges),[...expected,[d,a]]);
  assert.deepEqual(structuredClone(clip(item,1,2,false).edges),[[[2,2,1],b],[b,[4,2,3]]]);
});

test('a rectangle clipped across its diagonal has the correct area and section length',()=>{
  const rect={p:[[0,0,2],[8,0,2],[8,6,2],[0,6,2]],faces:[[0,1,2],[0,2,3]],closed:false};
  for(const high of [false,true]){
    const out=clip(rect,0,3,high);
    close(area(out),high?30:18);
    close(out.cuts.reduce((s,[a,b])=>s+distance(a,b),0),6);
    for(const q of out.cuts.flat()){
      close(q[2],2);
      assert.ok(q[1]>=0&&q[1]<=6);
    }
    close(area(clip(rect,2,2,high)),48);
    const empty=clip(rect,2,high?3:1,high);
    assert.equal(empty.p.length,0);
    assert.equal(empty.faces?.length??0,0);
    assert.equal(empty.edges.length+empty.cuts.length,0);
  }
});

test('a section through one vertex crosses the opposite edge exactly once',()=>{
  const a=[0,3,0],b=[1,0,-2],c=[5,0,2];
  const tri=triangle([a,b,c]);
  for(const high of [false,true]){
    const out=clip(tri,2,0,high);
    close(area(out),area(tri)/2);
    assert.equal(out.cuts.length,1);
    for(const q of [a,[3,0,0]])assert.ok(out.cuts[0].some(p=>distance(p,q)<1e-8));
    // A coincident edge need not generate a separate section segment.
    const touching=triangle([a,[3,0,0],high?c:b]);
    close(area(clip(touching,2,0,high)),area(touching));
  }
});

test('complementary cuts conserve 3D area on seeded oblique triangles along E, N and Z',()=>{
  let seed=711;
  const random=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/2**32);
  for(let i=0;i<36;i++){
    const axis=i%3,offset=i%7-3,sign=i%2?1:-1;
    const [a,b,c]=Array.from({length:3},()=>[random()*20,random()*20,random()*20]);
    a[axis]=offset+sign*(1+random()*8);
    b[axis]=offset-sign*(1+random()*8);
    c[axis]=offset-sign*(1+random()*8);
    const tri=triangle([a,b,c]);
    const small=clip(tri,axis,offset,sign>0),other=clip(tri,axis,offset,sign<0);
    // The two edge fractions from the isolated vertex scale the triangle area.
    const fraction=q=>(offset-a[axis])/(q[axis]-a[axis]);
    close(area(small),area(tri)*fraction(b)*fraction(c));
    close(area(small)+area(other),area(tri));
    for(const half of [small,other]){
      assert.equal(half.cuts.length,1);
      for(const q of [b,c]){
        const hit=a.map((v,k)=>v+(q[k]-v)*fraction(q));
        assert.ok(half.cuts[0].some(p=>distance(p,hit)<1e-8));
      }
    }
  }
});

test('reference ruler groups matching levels without inventing horizontal stations on grades',()=>{
  const {references,nearestMark,magnet}=window.MineCut;
  const rows=[
    {displayName:'采场 1',displayGroup:'采场轮廓',layer:'s1',paths:[[true,[[2,2,120],[2,0,120],[3,0,120]]]]},
    {displayName:'V007 · D3 / 1 / 7',displayGroup:'巷道中心线',layer:'e3',paths:[[false,[[0,0,120],[5,0,120]]]]},
    {displayName:'V006 · D2 / 1 / 6',displayGroup:'巷道中心线',layer:'e2',paths:[[false,[[0,0,110],[5,0,110]]]]},
    {displayName:'有坡',displayGroup:'巷道中心线',layer:'slope',paths:[[false,[[0,0,142],[5,0,142.001]]]]},
    {displayName:'参照',displayGroup:'井巷节点',layer:'mark',paths:[[false,[[0,0,143],[5,0,143]]]]},
    {displayName:'立井',displayGroup:'巷道中心线',layer:'shaft',paths:[[false,[[0,0,120],[0,0,142]]]]},
  ];
  const before=structuredClone(rows),stops=references(rows,2);
  assert.deepEqual(Array.from(stops,s=>[s.value,s.main,s.labels.length]),[[110,'D2',1],[120,'D3',2]]);
  assert.equal(nearestMark([],0),undefined);
  assert.equal(nearestMark(stops,114),stops[0]);
  assert.equal(nearestMark(stops,116),stops[1]);
  assert.equal(nearestMark(stops,130),stops[1]);
  assert.equal(magnet(stops,119.35,10),stops[1]);
  assert.equal(magnet(stops,119.1,10),null);
  assert.equal(magnet(stops,119.1,10,stops[1]),stops[1]);
  assert.equal(magnet(stops,118.95,10,stops[1]),null);
  assert.deepEqual(Array.from(references(rows,2,k=>!['e2','s1'].includes(k)),r=>r.main),['D3']);
  assert.deepEqual(Array.from(references(rows,0),r=>r.value),[0]);
  assert.deepEqual(rows,before);
});

test('projected axis is invertible with arbitrary rotation and suppressed facing the plane',()=>{
  const {screenAxis}=window.MineCut;
  const v={right:[0,.6,.8],down:[0,-.8,.6],s:23};
  assert.equal(screenAxis(v,0),null);
  for(const i of [1,2]){
    const {x,y,scale}=screenAxis(v,i);
    for(const delta of [-1e3,-.0001,0,.5,20]){
      close((v.right[i]*v.s*delta*x+v.down[i]*v.s*delta*y)/scale,delta);
    }
  }
  assert.equal(screenAxis({right:[.1],down:[.19],s:1},0),null);
});
