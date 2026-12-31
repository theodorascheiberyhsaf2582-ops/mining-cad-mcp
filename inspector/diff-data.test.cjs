'use strict';
const test=require('node:test'),a=require('node:assert/strict');
const c=require('./core.cjs')(),measures=require('./metrics.cjs')(c),notes=require('./notebook.cjs')();
const api=require('./diff-data.cjs')(c,measures,notes,require('./compare.cjs'));
const original=require('../viewer/build.cjs').bundle().sheets.find(s=>s.code==='UG-03');
original.model=c.geometry(Buffer.from(original.files.dxf.content,'base64'),original);
function sample(factor=1){
  const changed=structuredClone(original);
  changed.files.dxf.digest='c'.repeat(64);
  const outline=changed.model.items.find(e=>e.layer==='SECTION_PROFILE'&&e.kind==='LWPOLYLINE');
  outline.points=outline.points.map(p=>{
    const [x,y]=c.world(changed.model,p);
    return c.paper(changed.model,[x*factor,y]);
  });
  return changed;
}
test('grid match is distinct from binary equality and does not invent differences',async()=>{
  const same=sample();
  const match=api.build(original,same);
  a.deepEqual(match.groups.map(g=>g.length),[0,0,1]);
  a.notEqual(match.hashes[0],match.hashes[1]);a.deepEqual(match.changes,match.all);
  a.equal(api.section(match),null);await a.rejects(api.csv(match),/没有/);
  same.project='不同工程';a.throws(()=>api.build(original,same),/同一项目/);
});
test('normal section remains in U and V metres and reports only original unmatched paths',async()=>{
  const changed=sample(1.05);
  const left=structuredClone(original),right=structuredClone(changed);
  const result=api.build(original,changed),profile=api.section(result);
  a.deepEqual(result.groups.map(g=>g.length),[1,1,0]);a.deepEqual(result.axes,['U','V']);
  a.equal(c.metres(profile[0].u),'5.600');a.equal(c.metres(profile[0].v),'4.700');
  a.equal(c.metres(profile[1].u),'5.880');a.equal(c.metres(profile[1].v),'4.700');
  a.equal(c.metres(profile[0].area),'26.320');a.equal(c.metres(profile[1].area),'27.636');
  a.deepEqual(api.section(api.build(changed,original)),[profile[1],profile[0]]);
  for(const e of result.different){
    a.equal(e.sheet.model.items[e.index].layer,'SECTION_PROFILE');
    a.equal(e.path.index,e.index);a.equal(api.info(e).vertices,4);
  }
  const events=[];
  const lines=await api.csv(result,async(i,n)=>events.push([i,n]));
  a.deepEqual(events,[[0,2],[2,2]]);a.equal(lines.length,3);
  a.ok(lines[0].startsWith('\uFEFF项目,图号'));
  for(const line of lines){a.ok(line.endsWith('\r\n'));a.equal(line.split(',').length,20)}
  a.equal(lines[1].split(',')[5],'"本图"');a.equal(lines[2].split(',')[5],'"对照图"');
  for(const h of result.hashes)for(const row of lines.slice(1))a.ok(row.includes(h));
  a.deepEqual(original,left);a.deepEqual(changed,right);
});
test('text is safe to open as CSV, cancellation returns no partial result',async()=>{
  const s=sample(),other=sample(.94);
  s.project=other.project='  ＝测试,"A"\u0009完成';
  const d=api.build(s,other),r=await api.csv(d);
  a.ok(r[1].startsWith('"\'  ＝测试,""A"" 完成"'));
  await a.rejects(api.csv(d,async(i,n)=>{if(i===n)throw Error('stop')}),/stop/);
  a.deepEqual(await api.csv(d),r);
});
test('reprojected and original lengths use the same nine-decimal input before millimetre rounding',()=>{
  for(const [x,expected] of [[1.2525,'1.253'],[6.262499999999989,'6.263'],[6.26250000000006,'6.263'],
    [-.0625,'-0.063'],[-0,'0.000'],[0.00023,'0.000230']]){
    a.equal(c.metres(x),expected);a.equal(c.metres(Number(notes.decimal(x)),true),expected);
  }
  a.equal(c.metres(1358.9995,true),'1,359.000');
});
