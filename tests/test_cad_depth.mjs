import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const window={};
Function('window',readFileSync(new URL('../skills/mining-cad/scripts/desk_depth.js',import.meta.url),'utf8'))(window);
const {create}=window.MineDepth;
const red=[255,0,0],blue=[0,0,255],green=[0,255,0];
function rect(d,x,y,u,v,z,rgb,alpha){
  const a=[x,y,z],b=[u,y,z],c=[u,v,z],e=[x,v,z];
  d.fill(a,b,c,rgb,alpha);
  d.fill(e,c,a,rgb,alpha);
}
function pixel(d,x,y){
  const i=4*(d.width*y+x);
  return [...d.rgba.subarray(i,i+4)];
}
function near(a,b){assert.ok(Math.abs(a-b)<1e-4,`${a} != ${b}`);}
test('clamped dimensions, transparent initial state and invalid geometry',()=>{
  for(const [w,h,r] of [[0,0],[-10,NaN],[1e6,1],[1e6,1e6,2],[4096,2160,2],[Infinity,1]]){
    const d=create(w,h,r);
    assert.ok(d.width>0&&d.height>0&&d.width*d.height<=3000000);
    assert.ok(d.rgba instanceof Uint8ClampedArray);
    assert.equal(d.rgba.length,d.width*d.height*4);
  }
  const d=create(6,4,10);
  assert.deepEqual([d.width,d.height],[12,8]);
  for(const p of [null,[],[0,NaN,0],[Infinity,2,3]]){
    d.fill(p,[6,0,1],[0,4,1],red);
    assert.equal(d.visible(p),false);
    assert.deepEqual(d.runs(p,[1,1,1]),[]);
  }
  d.fill([0,0,1],[2,1,1],[4,2,1],red);
  d.fill([0,0,1],[6,0,1],[0,4,1],red,0);
  assert.ok(!d.rgba.some(Boolean));
  assert.ok(d.visible([0,0,-42]));
  assert.ok(!d.visible([6,0,1]));
  assert.deepEqual(d.runs([1,1,0],[1,1,8]),[]);
});
test('crossing opaque faces are order-independent, including negative depth',()=>{
  const build=reverse=>{
    const d=create(10,10);
    const a=()=>rect(d,0,0,10,10,-5,blue);
    const b=()=>d.fill([0,0,-10],[10,0,0],[0,10,-10],red);
    for(const draw of reverse?[a,b]:[b,a])draw();
    return d;
  };
  const d=build(true);
  assert.deepEqual(build(false).rgba,d.rgba);
  assert.deepEqual(pixel(d,2,1),[...blue,255]);
  assert.deepEqual(pixel(d,6,1),[...red,255]);
  assert.deepEqual(pixel(d,9,9),[...blue,255]);
});
test('transparent depth test and unpremultiplied source-over without a diagonal seam',()=>{
  const d=create(8,8);
  rect(d,0,0,4,8,4,green);
  rect(d,0,0,8,8,3,red,.5);
  assert.deepEqual(pixel(d,2,2),[...green,255]);
  rect(d,0,0,8,8,5,blue,.5);
  for(let y=0;y<8;y++)for(let x=0;x<8;x++)
    assert.deepEqual(pixel(d,x,y),x<4?[0,128,128,255]:[85,0,170,192]);
  assert.ok(d.visible([5,5,-999]));
  assert.ok(d.visible([1,1,4]));
  assert.ok(!d.visible([1,1,3]));
});
test('occluded lines split in both directions, clipped before traversal',()=>{
  for(const ratio of [1,1.5,2]){
    const d=create(12,12,ratio);
    rect(d,4,4,8,8,5,green);
    for(const [x,y] of [[1,0],[0,1],[1,1]]){
      const at=t=>[6+t*x,6+t*y,4];
      for(const sign of [1,-1]){
        const runs=d.runs(at(-1e9*sign),at(1e9*sign));
        assert.equal(runs.length,2);
        const expected=[-6,-2,2,6].flatMap(t=>at(t*sign));
        runs.flat(2).forEach((v,i)=>near(v,expected[i]));
      }
    }
    assert.deepEqual(d.runs([0,-5,1],[10,-5,1]),[]);
    assert.deepEqual(d.runs([4,4,5],[8,8,5]),[[[4,4,5],[8,8,5]]]);
  }
});
test('fractional scale keeps lines entering along the right and bottom edges',()=>{
  const d=create(41,41,1.37);
  assert.equal(d.runs([41,4,1],[0,4,1]).length,1);
  assert.equal(d.runs([7,41,1],[7,0,1]).length,1);
});
test('steep sloping planes keep coplanar lines and clip depth crossings inside a pixel',()=>{
  const d=create(20,20,1.25);
  const p=(x,y,offset=0)=>[x,y,37*x-21*y+offset];
  d.fill(p(-10,-10),p(60,-10),p(-10,60),red);
  const a=p(.11,.15),b=p(18.2,19.1);
  assert.equal(d.runs(a,b).length,1);
  assert.ok(d.visible(a)&&d.visible(b));
  assert.deepEqual(d.runs(p(.11,.15,-.1),p(18.2,19.1,-.1)),[]);
  const runs=d.runs(p(3,4,-2),p(7.5,4,2));
  assert.equal(runs.length,1);
  near(runs[0][0][0],5.25);
  near(runs[0][1][0],7.5);
  rect(d,-1e9,-1e9,1e9,1e9,1000,blue);
  assert.ok(!d.visible(b));
  assert.ok(d.visible([19.9,19.9,1000]));
});

test('a second frame starts transparent, with no leftover colour or occluding planes',()=>{
  const d=create(45,24,1.4),buffer=d.rgba;
  rect(d,0,0,45,24,100,red);
  assert.equal(d.visible([14,12,99]),false);
  d.reset();
  assert.equal(d.rgba,buffer);
  assert.ok(buffer.every(v=>!v));
  assert.equal(d.visible([14,12,-900]),true);
  rect(d,4,5,35,21,0,green);
  assert.equal(d.visible([14,12,-1]),false);
  assert.equal(d.visible([14,12,1]),true);
});
