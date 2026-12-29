import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const window={};
for(const filename of ['desk_contour.js','desk_cut.js']){
  const source=new URL('../skills/mining-cad/scripts/'+filename,import.meta.url);
  vm.runInNewContext(readFileSync(source,'utf8'),{window},{filename});
}
const {edges}=window.MineContour;
const square=[[0,0,0],[4,0,0],[4,4,0],[0,4,0]];
const tris=[[0,1,2],[0,2,3]];
function check(p,faces,want){
  const actual=Array.from(edges(p,faces),([i,j])=>[Math.min(i,j),Math.max(i,j)].join('-'));
  assert.deepEqual(actual.sort(),want.split(' ').filter(Boolean).sort());
}

test('interior diagonal disappears for both windings, duplicate triangles and loose vertices',()=>{
  const p=[...square,[-0,0,0],[4,4,0]];
  const copy=structuredClone(p);
  for(const t of [[0,2,3],[0,3,2],[4,5,3],[3,5,4]]){
    check(p,[tris[0],t,[2,1,0]],'0-1 1-2 2-3 0-3');
  }
  assert.deepEqual(p,copy);
});

test('coincident screen coordinates at distinct depths remain separate',()=>{
  const p=[...square,[0,0,1e-12],[4,4,1e-12]];
  check(p,[[0,1,2],[4,5,3]],'0-1 1-2 0-2 4-5 3-5 3-4');
});

test('real section cut welds shared intersections and hides both fan and seam diagonals',()=>{
  const {clipItem,plane}=window.MineCut;
  const {p,faces}=clipItem({p:square,faces:tris},plane(0,1.25,true,[0,0,0]));
  assert.equal(faces.length,3);
  assert.equal(p.length,6);
  const rim=Array.from(edges(p,faces),([i,j])=>[p[i],p[j]]);
  assert.equal(rim.length,5);
  let perimeter=0;
  for(const [a,b] of rim){
    assert.ok(a[0]===b[0]||a[1]===b[1]);
    perimeter+=Math.hypot(a[0]-b[0],a[1]-b[1]);
  }
  assert.equal(perimeter,13.5);
});

test('concave outline follows the notch rather than spanning it',()=>{
  const p=[[0,0,0],[4,0,0],[4,1,0],[1,1,0],[1,4,0],[0,4,0]];
  check(p,[[0,1,3],[1,2,3],[0,3,5],[3,5,4]],'0-1 1-2 2-3 3-4 4-5 0-5');
});

test('folded, grazing and exactly edge-on neighbors retain the silhouette',()=>{
  for(const y of [2,-1e-13,0]){
    const p=[[0,0,0],[4,0,0],[0,4,0],[2,y,8]];
    check(p,[[0,1,2],[1,0,3]],'0-1 1-2 0-2 0-3 1-3');
  }
});

test('closed tetrahedron keeps the outer triangle and drops projected spokes',()=>{
  const p=[[0,0,0],[4,0,0],[0,4,0],[1,1,5]];
  check(p,[[0,1,2],[0,1,3],[1,2,3],[2,0,3]],'0-1 1-2 0-2');
});

test('side view removes a shared flat diagonal and skips collapsed strokes',()=>{
  const p=[[0,0,0],[3,0,0],[3,0,2],[0,0,2]];
  check(p,tris,'0-1 2-3');
  check(p,[...tris,...tris],'0-1 0-2 2-3');
  check([[0,0,0],[0,0,1],[0,0,2]],[[0,1,2]],'');
});

test('missing or invalid triangles do not invent segments or hide open boundaries',()=>{
  for(const missing of [null,undefined,[]])check(square,missing,'');
  check([...square,[0,NaN,0]],[null,[1],[1,1,2],[0,4,2],[0,-1,2],[0,2,99],tris[0]],'0-1 1-2 0-2');
});
