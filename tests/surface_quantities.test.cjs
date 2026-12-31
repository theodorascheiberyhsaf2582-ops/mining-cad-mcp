/* node --test surface_quantities.test.cjs   No user workspace, browser, packages or RPC. */
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const local=path.join(__dirname,'surface_quantities.js');
const source=fs.existsSync(local)?local:path.join(__dirname,'../skills/mining-cad/scripts/surface_quantities.js');
const window={};
vm.runInNewContext(fs.readFileSync(source,'utf8'),{window});
const {read,panel,csv}=window.MineSurfaceQuantities;
const layer=(module,label,extra={})=>({module,label,layer:module+'_'+label,paths:[],solids:[],...extra});
const line=[false,[[100,20,30],[103,24,42]]]; // 5 m in plan, 13 m in space.
const tri=[[[0,0,0],[3,0,0],[0,0,4]],[[0,1,2]]]; // Vertical 6 m².
const near=(actual,expected)=>assert.ok(Math.abs(actual-expected)<1e-10);

test('full and module-filtered overlays agree, independent of hidden layers and global counters',()=>{
  const layers=[
    layer('geology','采场境界',{paths:[line],solids:[tri]}),
    layer('pit','螺旋坡道路基',{group:'平台与坡道',solids:[tri]}),
    layer('road','环坑运输',{paths:[line],visible:false}),
    layer('industrial','厂房屋面',{solids:[tri,tri]}),
    {layer:'采场_边界',paths:[line],solids:[tri]}];
  const modules=['pit','road','industrial','geology'].map(id=>({id,count:1}));
  const model={version:'教学 · 全矿模型',layers,modules,scene:'overlay',lines:100,meshes:200};
  const before=JSON.stringify(model);
  for(const key of ['pit','road','industrial']){
    const subset={...model,layers:layers.filter(l=>l.module===key),modules:modules.filter(m=>m.id===key)};
    assert.deepEqual(read(model,key),read(subset,key));
    assert.equal(read(model,key).totals.layers,1);
  }
  assert.equal(read(model,'road').totals.length_m,13);
  assert.equal(read(model,'pit').totals.length_m,null);
  assert.equal(read(model,'pit').totals.area_m2,6);
  assert.equal(read(model,'industrial').totals.area_m2,12);
  assert.match(panel(model,'road'),/默认隐藏/);
  assert.match(panel(model,'industrial'),/缺少有效折线/);
  assert.match(panel(model,'road'),/缺少有效三角面/);
  assert.equal(JSON.stringify(model),before);
});

test('bench group retains separate levels and does not absorb platforms, boundaries or ungrouped rows',()=>{
  const layers=Array.from({length:7},(_,i)=>layer('pit','第'+(i+1)+'级坡面',{group:'七级台阶',solids:[tri]}));
  layers.splice(1,0,layer('pit','台阶平台',{group:'平台与坡道',solids:[tri]}));
  layers.push(layer('pit','境界',{group:'采场边界',paths:[line]}),layer('pit','第8级坡面',{solids:[tri]}));
  const data=read({layers},'pit');
  assert.equal(data.groups.length,4);
  assert.equal(data.groups[0].name,'七级台阶');
  assert.equal(data.groups[0].rows.length,7);
  assert.equal(data.groups[0].rows[6].label,'第7级坡面');
  assert.equal(data.groups[0].area_m2,42);
  assert.equal(data.groups[3].name,null);
  assert.equal(data.totals.area_m2,54);
  assert.equal(data.totals.length_m,13);
  const rows=csv({layers},'pit').trim().split('\r\n');
  assert.equal(rows.length,11);
  assert.equal(rows.filter(r=>r.includes('七级台阶')).length,7);
});

test('explicitly closed and repeated endpoint paths, independent points and reversed faces',()=>{
  const pts=[[0,0,0],[3,0,0],[3,4,0]];
  const l=layer('industrial','轮廓',{paths:[[true,pts],[true,[...pts,pts[0]]],[false,pts],[false,[pts[0]]]],
    solids:[[[[0,0,0],[1,0,0],[0,1,1]],[[2,1,0]]]]});
  const t=read({layers:[l]},'industrial').totals;
  assert.equal(t.lines,3);
  assert.equal(t.points,1);
  assert.equal(t.length_m,31);
  near(t.area_m2,Math.SQRT1_2);
});

test('unallocated geometry, incomplete or duplicated registries are never counted',()=>{
  const l=layer('road','中线',{paths:[line]});
  for(const model of [null,{}, {layers:[]},{layers:[{...l,module:undefined}]},
    {layers:[l,l]},{layers:[l],modules:[]},{layers:[l],modules:[{id:'road',count:2}]},
    {layers:[l],modules:[{id:'road',count:1},{id:'road',count:1}]}]){
    assert.equal(read(model,'road').ok,false);
    assert.equal(csv(model,'road'),'');
    assert.match(panel(model,'road'),/资料不足/);
  }
  for(const key of ['other','geology','__proto__',null])assert.throws(()=>read({layers:[l]},key));
});

test('invalid mesh indices, degenerate triangles, bad coordinates and points do not produce false zeroes',()=>{
  const paths=[[false,[[1,2,3]]],[false,[[0,0,0],[0,0,0]]],[false,[[0,0,0],[Infinity,1,0]]],
    [false,[[0,0,0],[1,'2',3]]],[false,[[0,0,0],,[1,2,3]]],['true',[[0,0,0],[1,0,0]]]];
  const solids=[[[[0,0,0],[1,0,0],[2,0,0]],[[0,1,2]]],
    ...[[0,1,9],[0,1,-1],[0,1,1.1],[0,1,1],[0,1,2,0],[0,,2]].map(f=>[tri[0],[tri[1][0],f]])];
  const bad=layer('pit','问题层',{paths,solids});
  const missing=read({layers:[bad]},'pit');
  assert.equal(missing.ok,false);
  assert.equal(missing.totals.area_m2,null);
  assert.equal(missing.totals.length_m,null);
  assert.equal(missing.totals.rejected,12);
  const model={layers:[bad,layer('pit','有效层',{paths:[line],solids:[tri]})]};
  const valid=read(model,'pit');
  assert.equal(valid.partial,true);
  assert.equal(valid.totals.area_m2,6);
  assert.equal(valid.totals.length_m,13);
  assert.match(panel(model,'pit'),/仅统计有效部分/);
});

test('HTML and CSV handle untrusted metadata, including formulas, control characters and quotes',()=>{
  const model={version:'  =SUM(1,2)\r\n',layers:[layer('road','@cmd "a",b',{
    group:'＋<img src=x onerror=x>',layer:'\t-unsafe"><script>bad()</script>',paths:[line]})]};
  const html=panel(model,'road'),rows=csv(model,'road').trim().split('\r\n');
  assert.doesNotMatch(html,/<(?:img|script)\b/);
  assert.match(html,/&lt;img/);
  assert.equal(rows.length,2);
  assert.match(rows[1],/^"'  =SUM\(1,2\)/);
  assert.ok(rows[1].includes('"\u0027@cmd ""a"",b"'));
  assert.ok(rows[1].includes('"\u0027 -unsafe'));
  assert.ok(rows[1].includes('"\u0027＋'));
  assert.match(rows[1],/,1,13,0,,0,0,/);
});
