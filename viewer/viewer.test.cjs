'use strict';
const test=require('node:test'),a=require('node:assert/strict'),zlib=require('node:zlib');
const {htmlFor,bundle,hash}=require('./build.cjs');
const core=require('./core.cjs')(),reader=require('./review-loader.cjs')(core);
const data=bundle(),bytes=f=>Buffer.from(f.content,'base64');
const sheets=data.sheets.map(s=>({...s,model:core.geometry(bytes(s.files.dxf),s)}));
const near=(x,y,e=.00001)=>a.ok(Math.abs(x-y)<e,[x,y]);

test('a standalone offline document contains only the approved teaching files',()=>{
 const html=htmlFor(),source=html.match(/<script>([\s\S]+?)<\/script>/)[1];
 const style=html.match(/<style>([\s\S]+?)<\/style>/)[1];
 const payload=Buffer.from(html.match(/id="payload">([^<]+)<\/script>/)[1],'base64');
 a.ok(source.includes(hash(payload)));
 a.ok(html.includes("script-src 'sha256-"+hash(source,'base64')+"'"));
 a.ok(html.includes("style-src 'sha256-"+hash(style,'base64')+"'"));
 a.ok(html.includes("connect-src 'none'")&&html.includes("object-src 'none'"));
 a.doesNotMatch(source,/XMLHttpRequest|WebSocket|postMessage|fetch\s*\(|localStorage|sessionStorage|indexedDB/);
 a.deepEqual(JSON.parse(zlib.gunzipSync(payload)),data);
 a.deepEqual(sheets.map(s=>s.code),['OP-01','UG-02','UG-03']);
 a.deepEqual(sheets.map(s=>s.model.items.length),[870,240,159]);
 for(const s of sheets){
  a.deepEqual(Object.keys(s.files),['dxf','pdf']);
  a.ok(s.model.items.some(t=>t.value?.includes('虚构教学模型')));
  for(const f of Object.values(s.files))a.equal(hash(bytes(f)),f.digest);
 }
});

test('locked A3 model coordinates round trip and reject page furniture',()=>{
 for(const {model:m} of sheets){
  a.deepEqual(m.box,[34,42,305,248]);
  for(const p of [[60,44],[180,192],[290,245]]){
   const q=core.paper(m,core.world(m,p));near(p[0],q[0]);near(p[1],q[1]);
  }
  a.equal(core.distance(m,[55,99],[351,60]),null);
  a.equal(core.distance(m,[92,75],[90,256]),null);
 }
});

test('projected centre line, section dimensions and snapping use the model scale',()=>{
 const plan=sheets[1].model,section=sheets[2].model;
 const focus=core.references(plan).filter(p=>p.layer==='FOCUS_AXIS');
 near(core.distance(plan,focus[0].p,focus.at(-1).p).length,44);
 const [u,v,w,t]=section.items.find(i=>i.layer==='SECTION_PROFILE').points;
 near(core.distance(section,u,v).length,5.6);near(core.distance(section,u,t).length,4.7);
 near(core.distance(section,u,w).length,Math.hypot(5.6,4.7));
 a.deepEqual(core.snap([u[0]+.3,u[1]+.2],core.references(section),.45,new Set()).p,u);
 a.equal(core.snap(u,core.references(section),.45,new Set(['SECTION_PROFILE','SECTION_POINT'])),null);
});

test('full-width input, signed values and abbreviated airway numbers remain distinct',()=>{
 a.deepEqual(core.find(sheets,'ｕｇ ０３').map(s=>s.code),['UG-03']);
 a.deepEqual(core.find(sheets,'V88'),core.find(sheets,'V088'));
 a.ok(core.find(sheets,'坡脚').some(s=>s.code==='OP-01'));
 const hits=core.find(sheets,'UG03 -2.3500');
 a.equal(hits.length,1);a.equal(hits[0].hits.length,2);
 for(const n of hits[0].hits)a.equal(sheets[2].model.items[n].value,'-2.3500');
});

function sample(){
 const s=data.sheets[2],dxf='01-UG-03-井巷.dxf',pdf='A3-井巷复核图.pdf',index='图纸清单.json';
 const row={code:s.code,title:s.title,dxf:s.dxf,ratio:'1 : 40',drawing:dxf,airway:88,
    normal_section:{axes:['U','V'],unit:'m',vertices:4,width_m:5.6,height_m:4.7,area_m2:26.32,perimeter_m:20.6}};
 const pin='0'.repeat(64);
 const m={schema:'workbench-cad/1',production_approval:false,monochrome:false,project:s.project,
   source:{type:'mine',pin,airway:88},source_sha256:pin,pdf,sheets:[row],
   files:{[dxf]:s.files.dxf.digest,[pdf]:s.files.pdf.digest}};
 const list=()=>[new File([JSON.stringify(m)],index),new File([bytes(s.files.dxf)],dxf),new File([bytes(s.files.pdf)],pdf)];
 return {m,row,list};
}
test('opening an export verifies the selected files and optional separately held digest',async()=>{
 const {list}=sample(),files=list(),pin=await core.sha(await files[0].arrayBuffer());
 const d=await reader.parseFiles(files,pin);
 a.ok(d.pinned);a.equal(d.sheets[0].short,'V088 · 法向断面');
 a.equal(d.sheets[0].model.items.length,159);
 await a.rejects(reader.parseFiles(files,'a'.repeat(64)),/摘要/);
 await a.rejects(reader.parseFiles([...files,files[0]]),/重复/);
 await a.rejects(reader.parseFiles([files[0],files[1],new File(['X'],files[2].name)]),/文件有变化/);
});
test('an inconsistent identity, scale or geometric summary is rejected',async()=>{
 const {list,m,row}=sample();
 row.airway=91;await a.rejects(reader.parseFiles(list()),/巷段编号/);delete row.airway;
 a.equal((await reader.parseFiles(list())).sheets[0].short,'V088 · 法向断面');
 row.ratio='1 : 50';await a.rejects(reader.parseFiles(list()),/比例/);row.ratio='1 : 40';
 for(const k of ['vertices','width_m','height_m','perimeter_m','area_m2']){
  const old=row.normal_section[k];row.normal_section[k]++;
  await a.rejects(reader.parseFiles(list()),/断面/);row.normal_section[k]=old;
 }
 m.production_approval=true;await a.rejects(reader.parseFiles(list()),/复核图/);
});
test('unsupported filenames, keys and duplicate JSON names are rejected',()=>{
 for(const name of ['..','bad/f.pdf','x\\file.dxf','NUL.pdf','A\u202e.dxf','attachment.html','sheet.pdf.','x..y.dxf'])
  a.throws(()=>reader.safe(name));
 for(const txt of ['{"a":1,"a":2}','{"x":[{"q":1,"\\u0071":2}]}','{"constructor":0}','{"x":'.repeat(19)+'2'+'}'.repeat(19)])
  a.throws(()=>reader.parse(Buffer.from(txt)));
});
test('compressed PDF payload is not an action dictionary and lengths must match',()=>{
 const pdf=(body='a/JS,q!',tag='',length=body.length)=>Buffer.from('%PDF-1.4\n1 0 obj\n<< /Type /Page '+tag+' >>\nendobj\n2 0 obj\n<<\n/Filter [ /ASCII85Decode /FlateDecode ] /Length '+length+'\n>>\nstream\n'+body+'endstream\nendobj\n%%EOF\n');
 reader.checkPDF(pdf(),1);reader.checkPDF(pdf('a /Type /Page b'),1);
 for(const f of [pdf('xx','/JS (bad)'),pdf('yy','/J#53 (bad)'),pdf('ab','/OpenAction 2 0 R'),pdf('aa','',45),pdf('aa','',1)])
  a.throws(()=>reader.checkPDF(f,1),/PDF/);
 a.throws(()=>reader.checkPDF(pdf(),2),/PDF/);
});
