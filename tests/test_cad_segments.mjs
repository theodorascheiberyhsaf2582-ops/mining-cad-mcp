import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const window={};
vm.runInNewContext(readFileSync(new URL('../skills/mining-cad/scripts/project_segments.js',import.meta.url),'utf8'),{window});
const {index,match,description}=window.MineSegments;
const record=(id,start,end,a,b)=>({id,ends:[start,end],line:[...a,...b,5,4]});
function model(rows,sampled=false){
  return {total:rows.length+Number(sampled),ids:rows.map(r=>r.id),ends:rows.map(r=>r.ends),lines:rows.map(r=>r.line)};
}
const a=[12,30,120],b=[22,32,120],c=[17,30,110],d=[12,30,180],e=[-8,2,140],f=[10,0,154];
const data=[
  record(88,'T21','J2',a,b),record(12,'J2','J3',b,c),
  record(33,'J4','T21',d,a),record(7,'E','T21',e,a),
  record(9,'B','T21',f,a),record(137,'节点乙','J8',f,e),
  record(2,'D','F',[-8,-10,90],[-8,2,90]),
];
function run(g,fields){
  return Array.from(match(g,fields),r=>r.id);
}
test('adjacency uses both ends and is independent of source row order',()=>{
  for(const rows of [data,[...data].reverse()]){
    const g=index(model(rows));
    assert.deepEqual([...g.adjacent(88)].sort((a,b)=>a-b),[7,9,12,33]);
    assert.deepEqual(run(g,{near:88,anchor:88}),[88,7,9,12,33]);
    assert.deepEqual(run(g,{anchor:88}),[88,7,9,12,33,2,137]);
    assert.deepEqual(run(g,{near:88,kind:'竖直'}),[33]);
  }
});
test('close coordinates, crossings, missing labels and mixed identifier types do not invent links',()=>{
  const g=index(model([
    record(1,'A','B',a,b),record(4,'C','D',a,c),record(6,4,'E',a,d),
    record(7,'4','G',a,f),record(9,'','F',a,e),record(8,undefined,'J',a,e),
    record(2,'K','H',[17,0,120],[17,80,120])
  ]));
  for(const id of g.items.keys())assert.equal(g.adjacent(id).size,0);
});
test('an ambiguous node cannot connect a partial neighbourhood, and samples cannot assert it',()=>{
  const g=index(model([...data,record(500,'T21','X',[12.0002,30,120],d)]));
  assert.deepEqual([...g.adjacent(88)],[12]);
  assert.equal(g.adjacent(500).size,0);
  const subset=index(model(data,true));
  assert.equal(subset.complete,false);assert.equal(subset.adjacent(88).size,0);
});
test('query normalisation, version-independent IDs, level and direction filters',()=>{
  const g=index(model(data));
  assert.deepEqual(run(g,{query:'Ｖ０８８'}),[88]);
  assert.deepEqual(run(g,{query:'８８'}),[88]);
  assert.deepEqual(run(g,{query:'  ｊ２　水平 '}),[88]);
  assert.deepEqual(run(g,{query:'节点乙'}),[137]);
  assert.deepEqual(run(g,{query:' Z=120 '}),[7,9,12,33,88]);
  assert.deepEqual(run(g,{level:'120',kind:'水平'}),[88]);
  assert.deepEqual(run(g,{kind:'竖直'}),[33]);
  assert.deepEqual(run(g,{level:'120',query:'J2'}),[12,88]);
  assert.deepEqual(run(g,{query:'missing'}),[]);
  assert.deepEqual(run(g,{query:'V9'}),[9]);
  assert.deepEqual([...g.levels],['180','154','140','120','110','90']);
});
test('ID priority beats substring matches and ordered key navigation remains stable',()=>{
  const g=index(model(data));
  assert.equal(run(g,{query:'2'})[0],2);
  assert.deepEqual(run(g,{query:'J2',anchor:88}),[12,88]);
  assert.equal(run(g,{query:'Ｖ００２'})[0],2);
  assert.deepEqual([...g.items.keys()],data.map(r=>r.id));
});
test('report the true sloping centre-line length and retain submillimetre rises',()=>{
  const g=index(model([record(8,'北一','北二',[0,0,3],[0,3,7]),record(99,1,2,[0,0,1],[20,0,1.0002])]));
  assert.equal(g.items.get(8).length,5);
  assert.deepEqual([...description(g.items.get(8))],['北一 → 北二','倾斜 · 5 m · 升 4 m']);
  assert.match(description(g.items.get(99))[1],/0\.2 mm/);
});

test('a single selected port excludes the branches at the opposite end',()=>{
  const g=index(model(data));
  assert.deepEqual([...g.adjacent(88,0)].sort((a,b)=>a-b),[7,9,33]);
  assert.deepEqual([...g.adjacent(88,1)],[12]);
  assert.deepEqual(run(g,{near:88,anchor:88,branch:1}),[88,12]);
  assert.deepEqual(run(g,{near:88,anchor:88,branch:0}),[88,7,9,33]);
});
test('only a linked port with a visible label accepts pointer input',()=>{
  const hit=window.MineSegments.endpointHit;
  const ports=[{x:15,y:24,w:83,h:26,k:0,linked:true},{x:150,y:101,w:102,h:28,k:1,linked:false}];
  assert.equal(hit(ports,17,50),0);
  assert.equal(hit(ports,14,22),undefined);
  assert.equal(hit(ports,160,116),undefined);
  ports[1].linked=true;
  assert.equal(hit(ports,160,116),1);
});
test('endpoint labels remain in view and outside the zoom controls',()=>{
  const item={ends:['T21','J2'],line:[-231,40,841.635,-187,40,842.295,5.6,4.7],slots:[2,2]};
  const g={measureText:t=>({width:t.length*7})};
  for(const op of ['save','restore','beginPath','arc','fill','stroke','lineTo','moveTo','roundRect','fillText'])g[op]=()=>{};
  for(const [w,h] of [[268,125],[465,182],[850,360]]){
    for(const path of [{a:[w*.22,h*.6],b:[w*.78,h*.4]},{a:[w*.5,h*.23],b:[w*.5,h*.77]}]){
      const rects=window.MineSegments.endpoints(g,path,w,h,item);
      assert.equal(rects.length,2);
      const [u,v]=rects;
      assert.ok(u.x+u.w<=v.x||v.x+v.w<=u.x||u.y+u.h<=v.y||v.y+v.h<=u.y);
      for(const box of rects)assert.ok(box.x>=0&&box.x+box.w<=w-42&&box.y>=0&&box.y+box.h<=h);
    }
  }
});

test('connected strokes are kept clear of endpoint labels where the viewport allows',()=>{
  const g={measureText:t=>({width:t.length*7})};
  for(const op of ['save','restore','beginPath','arc','fill','stroke','lineTo','moveTo','roundRect','fillText'])g[op]=()=>{};
  const path={a:[170,130],b:[600,290]};
  const near=[path,{a:path.a,b:[170,0]},{a:path.b,b:[600,450]}];
  const item={ends:['T21','J2'],line:[0,0,841.635,44,0,842.295],slots:[2,2]};
  const result=window.MineSegments.endpoints(g,path,840,480,item,near);
  assert.equal(result.length,2);
  for(const r of result){
    assert.match(r.text,/Z 84[12]\.\d+ m$/);
    const p=r.k?path.b:path.a;
    assert.ok(p[0]<r.x||p[0]>r.x+r.w||(r.k?r.y+r.h<p[1]:r.y>p[1]));
  }
});

test('editor filters direct connections without touching the upstream scope or pivot',()=>{
  const rows=[[88,'T21','J2',0,2],[89,'J2','A',2,4],[85,'X','T21',5,0],[12,'B','C',0,2],[13,'X','J',5,3]]
    .map(([airway_id,start_node,end_node,a,b])=>({airway_id,start_node,end_node,start_m:[a,0,1],end_m:[b,0,1]}));
  const before=structuredClone(rows);
  const {editorGraph,connected}=window.MineSegments, graph=editorGraph(rows);
  const check=(n,list=rows,only=true)=>connected(graph,n,list,only).rows.map(r=>r.airway_id);
  assert.deepEqual([...check(88)],[88,89,85]);
  assert.deepEqual([...check(85)],[88,85,13]);
  assert.deepEqual([...check(88,rows.slice(0,2))],[88,89]);
  assert.equal(connected(graph,88,rows.slice(0,1),true).active,false);
  assert.equal(connected(graph,88,rows,false).rows,rows);
  assert.equal(connected(graph,12,rows,true).rows,rows);
  assert.deepEqual(rows,before);
  rows[2].end_m[0]=.1;
  assert.deepEqual([...editorGraph(rows).adjacent(88)],[89]);
});

test('selected overview rows only mention directions flagged by the sealed sample',()=>{
  const {savedLabel}=window.MineSegments;
  const input=model(data),wind=['reverse','trace','forward','zero',null,9,'reverse'];
  const graph=index({...input,wind});
  const label=n=>savedLabel(graph.items.get(n));
  assert.equal(label(88),'存档风向　J2 → T21');
  assert.equal(label(12),'存档 · 风量接近零');
  assert.equal(label(33),'存档风向　J4 → T21');
  assert.equal(label(7),'存档 · 零风量');
  assert.equal(label(9),'');assert.equal(label(137),'');
  assert.equal(savedLabel(index({...input,wind:['forward']}).items.get(88)),'');
  assert.equal(savedLabel({ends:[null,'X'],wind:'forward'}),'');
  assert.equal(savedLabel({ends:[0,1],wind:'reverse'}),'存档风向　1 → 0');
  assert.equal(savedLabel({ends:[0,0],wind:'reverse'}),'');
  assert.equal(savedLabel({ends:['A','B'],wind:'unknown'}),'');
});

test('saved-value comparison retains numbers hidden by six-place input formatting',()=>{
  const {editDiff}=window.MineSegments;
  const x=27.542682262,shown='27.542682';
  assert.equal(editDiff(x,shown,shown,Number(shown)),null);
  assert.equal(editDiff(x,shown,String(x),x),null);
  assert.equal(editDiff(25,'25','25.000',25),null);
  assert.equal(editDiff(.012,'0.012','0.015',.015).caption,'+0.003');
  assert.equal(editDiff(.012,'0.012','.011',.011).caption,'-0.001');
  assert.equal(editDiff(25,'25','24.1',24.1).value,24.1);
  assert.ok(editDiff(x,shown,'27.5426821',27.5426821).caption.startsWith('-'));
});
test('empty, zero, negative and unrepresentable changes are not usable for previews',()=>{
  for(const n of [NaN,0,-0,-1,Infinity,-Infinity]){
    const d=window.MineSegments.editDiff(1,'1',Number.isNaN(n)?'':String(n),n);
    assert.equal(d.invalid,true);assert.equal(d.value,undefined);
  }
});
