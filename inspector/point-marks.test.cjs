'use strict';
const test=require('node:test'),a=require('node:assert/strict');
const core=require('./core.cjs')(),classic=require('../viewer/core.cjs')();
const readers=[core,classic];
const meters=require('./metrics.cjs')(core),notes=require('./notebook.cjs')();
const records=require('./records.cjs')(core,meters,notes,k=>k);
const {compareSheets}=require('./compare.cjs')(core,meters);
const shapes=[
  [[-1,-1],[1,-1],[1,1],[-1,1]],
  [[0,-1],[1,0],[0,1],[-1,0]],
  [[-1,-3],[1,-3],[1,-1],[3,-1],[3,1],[1,1],[1,3],[-1,3],[-1,1],[-3,1],[-3,-1],[-1,-1]].map(p=>p.map(x=>x/3))
];
const model=(code,...items)=>({code,items,box:[34,42,305,248],unit:'m',scale:2,view:{cx:40000,cy:35000}});
const glyph=(layer,shape=shapes[0],r=1,x=100,y=80)=>({kind:'LWPOLYLINE',closed:true,layer,
  points:shape.map(([u,v])=>[x+r*u,y+r*v])});

test('only the point centre is available to both readers, independent of the artist’s pen size',()=>{
  for(const [code,layers] of [
    ['UG-01',['JUNCTION','FOCUS_NODE']],['UG-02',['JUNCTION','FOCUS_NODE']],['UG-03',['SECTION_POINT']],
    ['RD-01',['SELECTED','OPEN_END']],['RD-02',['DESIGN_VERTEX','ENDPOINT','GAP_POINT']],
    ['RD-02-0005',['DESIGN_VERTEX','ENDPOINT','GAP_POINT']]
  ])for(const layer of layers)for(const shape of shapes){
    const mark=glyph(layer,shape,layer==='OPEN_END'?.276:layer==='SELECTED'?2.4:1);
    const m=model(code,{...mark,kind:'HATCH',layer:'FILL_'+layer},mark);
    for(const c of readers){
      const refs=c.references(m);
      a.deepEqual(refs,[{layer,p:[100,80]}]);
      a.equal(c.snap(mark.points[0],refs,.1,new Set()),null);
      a.equal(c.snap([100,80],refs,.1,new Set([layer])),null);
      a.equal(c.snap([100,80],refs,.1,new Set()),refs[0]);
      a.deepEqual(c.world(m,refs[0].p),[39780,35137]);
    }
    a.deepEqual(meters.paths(m),[]);
    const direct=meters.measure(m,mark);
    a.equal(direct.vertices,1);a.equal(direct.area,null);a.equal(direct.length,null);
    a.deepEqual(direct.start,[39780,35137]);a.deepEqual(direct.end,direct.start);
  }
});

test('reject broken glyphs, foreign codes and decorative strokes without swallowing real closed geometry',()=>{
  const base=glyph('SELECTED'),wrong=glyph('SELECTED',shapes[2]);
  wrong.points[3][0]-=.03;
  const cases=[wrong,{...base,closed:false},{...base,points:[...base.points,base.points[0]]},
    {...base,points:[...base.points].reverse()},glyph('SELECTED',shapes[0],12),
    glyph('SELECTED',shapes[0],1,33.8),glyph('SECTION_POINT'),glyph('CENTER'),glyph('VERTICAL'),
    glyph('SECTION_ORIGIN'),glyph('LEGEND'),glyph('ANCHOR'),glyph('PROFILE_SELECTED')];
  for(const c of readers){
    a.deepEqual(c.references(model('RD-01',...cases)),[]);
    a.deepEqual(c.references(model('RD-02-1',glyph('ENDPOINT'))),[]);
    a.deepEqual(c.references(model('RD-01',glyph('SELECTED',shapes[0],1,34,42))),[{p:[34,42],layer:'SELECTED'}]);
    for(const [code,layer] of [['OP-01','PIT_RIM'],['UG-03','SECTION_PROFILE'],['UG-01','FOCUS_BOUNDARY']]){
      const ring=glyph(layer),m=model(code,ring);
      a.deepEqual(c.references(m).map(t=>t.p),ring.points);
      const [path]=meters.paths(m);
      a.equal(meters.measure(m,path).area,16);
    }
  }
});

// Change only the in-memory public test page. Retain its viewport, original
// model coordinates, layer defaults and entity handles across the DXF read.
const demo=require('../viewer/build.cjs').bundle().sheets[1];
const bytes=Buffer.from(demo.files.dxf.content,'base64');
function styled(){
  const page=structuredClone(demo);
  const text=bytes.toString().replace(/\r\n/g,'\n').replace('\n图例\n','\nV777 旧版图例\n');
  const raw=text.split('\n  0\n').map(s=>{
    if(!s.startsWith('CIRCLE\n')||!s.includes('\nFOCUS_NODE\n'))return s;
    const [head,tail]=s.split('AcDbCircle\n');
    const [,x,,y,,,,r]=tail.split('\n').map(Number);
    const path=shapes[2].flatMap(([u,v])=>[10,x+u*r,20,y-v*r]);
    page.dxf.types.CIRCLE--;page.dxf.types.LWPOLYLINE++;
    return head.replace('CIRCLE\n','LWPOLYLINE\n')+
      ['AcDbPolyline',90,12,70,129,...path].join('\n');
  }).join('\n  0\n');
  return {page,data:Buffer.from(raw)};
}
test('styled DXF round trip, object comparison and CSV relocation preserve the selected axis endpoints',async()=>{
  const {page,data}=styled(),pdf=Buffer.from(demo.files.pdf.content,'base64');
  const pin='d'.repeat(64),row={code:page.code,title:page.title,ratio:'1 : 2000',dxf:page.dxf,airway:88,drawing:'01-UG-02-plan.dxf'};
  const manifest={schema:'workbench-cad/1',source:{type:'mine',pin,airway:88},source_sha256:pin,
    project:page.project,sheets:[row],production_approval:false,monochrome:false,pdf:'test.pdf',
    files:{[row.drawing]:await core.sha(data),'test.pdf':await core.sha(pdf)}};
  const files=[new File([JSON.stringify(manifest)],'图纸清单.json'),new File([data],row.drawing),new File([pdf],'test.pdf')];
  for(const [i,reader] of [require('./review-loader.cjs'),require('../viewer/review-loader.cjs')].entries()){
    const c=readers[i],doc=await reader(c).parseFiles(files),after=doc.sheets[0];
    const before={...demo,model:c.geometry(bytes,demo)};
    a.equal(c.airwayTag(after.model),'V088');
    a.equal(after.model.items.filter(t=>t.layer==='FOCUS_NODE'&&t.kind==='LWPOLYLINE').length,2);
    const refs=c.references(after.model).filter(t=>t.layer==='FOCUS_NODE');
    a.equal(refs.length,2);
    a.deepEqual(refs.map(t=>c.world(after.model,t.p)),[[-231,40],[-187,40]]);
    const diff=compareSheets(before,after);
    a.ok(diff.ok,diff.reason);a.ok(diff.pairs.length>0);
    a.deepEqual(diff.beforeOnly,[]);a.deepEqual(diff.afterOnly,[]);
    if(c!==core)continue; // Only the inspector has a CSV measurement ledger.
    const pair=records.pair(after,...refs);
    a.equal(pair.row.length,44);
    const csv=notes.csv([pair.row]),rows=require('./csv-input.cjs')(notes).parse(csv);
    const replay=await records.prepare(doc,rows);
    a.deepEqual(replay.fresh[0].marks,pair.marks);
  }
});

test('old and new legend headings never supply a missing or conflicting mine identity',()=>{
  const label=(value,x,y,layer='PANEL_TEXT')=>({kind:'TEXT',layer,value,points:[[x,y]]});
  const focus=label('V088 井巷',330,111.4),number=label('03',320,185.25),title=label('V923 图例',330,185.4);
  for(const [i,reader] of [require('./review-loader.cjs'),require('../viewer/review-loader.cjs')].entries()){
    const {checkedIdentity}=reader(readers[i]);
    for(const code of ['UG-01','UG-02']){
      const check=(items,airway=88,id=88)=>checkedIdentity(model(code,...items),{code,airway},{source:{type:'mine',airway:id}});
      a.equal(check([number,title,focus]),88);
      a.equal(check([number,{...title,layer:'LEGEND_TEXT'},focus]),88);
      for(const bad of [[number,title],[number,title,title,focus],[number,title,focus,focus],
        [number,title,focus,label('V917 错号',330,38.7)],[number,title,label('V088 错位',330,111.5)]]){
        a.throws(()=>check(bad),/巷段/);
      }
      a.throws(()=>check([number,title,focus],923,88),/巷段/);
      a.throws(()=>check([number,title,focus],88,923),/巷段/);
    }
  }
});
