'use strict';
const test=require('node:test'),a=require('node:assert/strict');
const c=require('./core.cjs')(),meters=require('./metrics.cjs')(c),notes=require('./notebook.cjs')();
const {parse}=require('./csv-input.cjs')(notes);
const records=require('./records.cjs')(c,meters,notes,k=>k);
function scene(){
  const source=require('../viewer/build.cjs').bundle();
  for(const page of source.sheets)page.model=c.geometry(Buffer.from(page.files.dxf.content,'base64'),page);
  return source;
}
const sheet=scene(),page=sheet.sheets.find(v=>v.code==='UG-03');
const paths=meters.paths(page.model);
const outline=records.entity(page,paths.find(v=>v.layer==='SECTION_PROFILE'));
const points=c.references(page.model).filter(t=>t.layer==='SECTION_POINT');
const coord=(x,y)=>({p:[x,y],layer:null});
const pair=records.pair(page,points[0],points[1]);
const replay=(rows,prev=[],doc=sheet)=>records.prepare(doc,parse(notes.csv(rows)),prev);
test('round trip all public examples against original entity indices and model geometry',async()=>{
  let list=sheet.sheets.flatMap(s=>meters.paths(s.model).map(t=>records.entity(s,t)).filter(Boolean));
  a.ok(list.length>50);
  const {fresh,skipped}=await replay(list);
  a.deepEqual(fresh.map(t=>t.row),list);a.equal(skipped,0);
  a.equal(notes.csv(fresh.map(t=>t.row)),notes.csv(list));
  a.equal(outline.vertices,4);a.ok(Math.abs(outline.area-26.32)<1e-6);
});
test('reattach a snapped pair to the actual vertices, preserving hidden layer references',async()=>{
  const {fresh}=await replay([pair.row]);
  a.deepEqual(fresh,[pair]);
  const opposite=records.pair(page,points[1],points[0]);
  const again=await replay([opposite.row,pair.row],fresh);
  a.equal(again.skipped,2);a.deepEqual(again.fresh,[]);
  for(const p of points){
    const val=records.pair(page,p,p);
    a.deepEqual((await replay([val.row])).fresh,[val]);
  }
});
test('invalid copies cannot hide behind a valid duplicate or modify previous records',async()=>{
  const prev=[{row:outline}],saved=structuredClone(prev);
  for(const [prop,value] of [['project','另一个项目'],['title','另一标题'],['layer','BENCH_CREST'],
    ['code','OP-01'],['sha256','a'.repeat(64)],['index',123456],['area',9000],['area',null],
    ['vertices',19],['length',1],['axes',['X','Y']],['start',[12,15]],['reason','其他']]){
    await a.rejects(replay([pair.row,{...outline,[prop]:value}],prev),/第 2 条/);
    a.deepEqual(prev,saved);
  }
  for(const bad of [{reason:'捕捉 不存在'}, {length:3}, {start:[1e8,1e8]}, {start:[0,0]}]){
    await a.rejects(replay([pair.row,{...pair.row,...bad}],prev),/第 2 条/);
    a.deepEqual(prev,saved);
  }
});
test('a matching code on an ambiguous or paper-only sheet is refused',async()=>{
  for(const list of [[],[page,page],[{...page,model:{...page.model,unit:'mm'}}]]){
    await a.rejects(replay([outline],[],{sheets:list}),TypeError);
  }
});
test('free and snapped points can be mixed, including rounded border positions',async()=>{
  const [x,y,w,h]=page.model.box;
  const clicks=[coord(x,y),coord(w,h),coord(x+.345678912345,y+.0789097777),
    coord(w-5.987654321,h-1.12345678901),points[0],points[2]];
  for(const m of clicks)for(const n of clicks){
    const row=records.pair(page,m,n).row,{fresh}=await replay([row]);
    const other=fresh[0];
    a.deepEqual(other.marks.map(t=>t.layer),[m.layer,n.layer]);
    a.ok(Math.abs(other.row.length-row.length)<3e-9);
    a.equal(records.id(row),records.id(other.row));
    a.equal((await replay([row],fresh)).skipped,1);
  }
});
test('limit applies to the actual merged size, with cancellation before commit',async()=>{
  const prior=Array.from({length:500},(_,index)=>({row:{...outline,index}}));
  a.equal((await replay([outline],prior)).skipped,1);
  await a.rejects(replay([pair.row],prior),/500/);
  const check=[];
  await a.rejects(records.prepare(sheet,Array(50).fill(outline),prior,async n=>{
    check.push(n);if(n===16)throw Error('cancel');
  }),/cancel/);
  a.deepEqual(check,[0,16]);a.equal(prior.length,500);
});
test('untrusted names are checked against the source after spreadsheet escaping',async()=>{
  const doc={sheets:[{...page,project:'＝测试,1',title:'说明 "A"'}]};
  const first=records.entity(doc.sheets[0],paths[0]);
  a.ok(notes.csv([first]).includes("'＝"));
  a.deepEqual((await replay([first],[],doc)).fresh[0].row,first);
  await a.rejects(replay([first]),/图名/);
});
test('independent coordinate rounding on an open path does not invalidate verified deltas',async()=>{
  for(const [cx,scale,positions] of [
    [650000,2,[[650001.1234567894,5],[650002.1234567896,10]]],
    [0,1,[[2.110306,-12.281968],[2.110307,-12.436475]]]
  ]){
    const model={unit:'m',view:{cx,cy:0},scale,box:[0,0,420,297]};
    model.items=[{kind:'LINE',layer:'LEVEL_AXIS',points:positions.map(p=>c.paper(model,p))}];
    const original={...page,code:'UG-02',model},doc={sheets:[original]};
    const row=records.entity(original,meters.paths(model)[0]);
    const {fresh,skipped}=await replay([row],[],doc);
    a.equal(skipped,0);a.deepEqual(fresh,[{row}]);
    const csv=notes.csv([row]);
    a.equal(notes.csv(fresh.map(t=>t.row)),csv);
    const delta=notes.decimal(row.end[0]-row.start[0]);
    const anchor=','+notes.decimal(row.end[1])+',';
    const bad=csv.replace(anchor+delta+',',anchor+'0.253,');
    a.notEqual(bad,csv);a.throws(()=>parse(bad),/坐标增量/);
    await a.rejects(replay([{...row,end:[row.end[0]+.1,row.end[1]]}],[],doc),/原图重算/);
  }
});
test('coincident endpoints keep their own snap layers when pairs reverse',async()=>{
  const a0=points[0],b0=points[1];
  const copy=p=>c.references(page.model).find(t=>t.layer==='SECTION_PROFILE'&&
    t.p[0]===p.p[0]&&t.p[1]===p.p[1]);
  const mixed=records.pair(page,copy(a0),b0),other=records.pair(page,a0,copy(b0));
  const free=records.pair(page,{...a0,layer:null},b0);
  const samePoint=records.pair(page,copy(a0),a0);
  const all=[pair,mixed,other,free,samePoint];
  const original=all.map(v=>v.row);
  const reversed=all.map(t=>records.pair(page,...t.marks.slice().reverse()).row);
  const merged=await replay([...original,...reversed]);
  a.equal(merged.fresh.length,5);a.equal(merged.skipped,5);
  a.deepEqual(merged.fresh.map(t=>t.row.reason),original.map(t=>t.reason));
  a.equal((await replay(reversed,merged.fresh)).skipped,5);
});
