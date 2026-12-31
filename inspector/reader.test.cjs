'use strict';
const test=require('node:test'),a=require('node:assert/strict'),vm=require('node:vm');
const {htmlFor,sha}=require('./build.cjs');
const core=require('./core.cjs')(),reader=require('./review-loader.cjs')(core);
test('the reader starts without documents and cannot connect or load embedded examples',()=>{
 const html=htmlFor();
 const source=html.match(/<script>([\s\S]+?)<\/script>/)[1];
 const style=html.match(/<style>([\s\S]+?)<\/style>/)[1];
 a.equal((html.match(/<script/g)||[]).length,1);
 a.ok(html.includes("script-src 'sha256-"+sha(source,'base64')+"'"));
 a.ok(html.includes("style-src 'sha256-"+sha(style,'base64')+"'"));
 a.ok(html.includes("connect-src 'none'")&&html.includes("object-src 'none'"));
 a.match(html,/<main id="root" hidden>/);
 a.match(html,/<g id="art" class="art"><\/g>/);
 a.match(html,/<ol id="noteList"><\/ol>/);
 a.match(html,/<input id="kitFiles" type="file" multiple/);
 a.match(html,/<canvas id="diffCanvas"[^>]*><\/canvas>/);
 a.match(html,/<select hidden id="diffSheets"[^>]*><\/select>/);
 a.match(html,/<input hidden id="diffFiles"[^>]* type="file" multiple/);
 a.match(html,/<input type="file" id="csvFile" hidden/);
 a.doesNotMatch(html,/base64,|id="payload"|[A-Za-z0-9+/]{256,}|\.3dp\b|[a-f0-9]{64}/i);
 a.doesNotMatch(source,/atob\b|DecompressionStream|XMLHttpRequest|WebSocket|postMessage|fetch\s*\(|localStorage|sessionStorage|indexedDB|document\.cookie/);
 const ids=[...html.matchAll(/\sid="([^"]+)"/g)].map(m=>m[1]);
 a.equal(new Set(ids).size,ids.length);
 for(const [,id] of source.matchAll(/\$\('([a-zA-Z0-9_-]+)'\)/g))a.ok(ids.includes(id),'missing '+id);
 new vm.Script(source);
});
test('reader does not accept a dropped document while the measurement dialog owns the page',()=>{
 const handlers={},book={open:true},diff={open:false};
 let switches=0,reads=0,prevented=0;
 const stub={classList:{add(){},remove(){},toggle(){}},addEventListener(){},setAttribute(){}};
 const doc={getElementById:id=>id==='notebook'?book:id==='diffDialog'?diff:stub,addEventListener:(kind,fn)=>{handlers[kind]=fn}};
 const panel=vm.runInNewContext('('+String(require('./intake.cjs'))+')',{document:doc,addEventListener(){}});
 panel({current:()=>null,load:()=>switches++},()=>({parseFiles(){reads++;throw Error('unexpected read')}}));
 const transfer={types:['Files'],files:[{}],dropEffect:'copy'};
 for(const type of ['dragenter','dragover','drop']){
   handlers[type]({dataTransfer:transfer,preventDefault(){prevented++}});
 }
 a.equal(prevented,3);a.equal(transfer.dropEffect,'none');
 a.equal(reads,0);a.equal(switches,0);
 book.open=false;diff.open=true;
 for(const type of ['dragenter','dragover','drop']){
   handlers[type]({dataTransfer:transfer,preventDefault(){prevented++}});
 }
 a.equal(prevented,6);a.equal(reads,0);a.equal(switches,0);
 diff.open=false;handlers.dragover({dataTransfer:transfer,preventDefault(){}});
 a.equal(transfer.dropEffect,'copy');
});

// Public synthetic fixtures for the parser tests only. The builder never runs this file.
const data=require('../viewer/build.cjs').bundle(),bytes=f=>Buffer.from(f.content,'base64');
const sheets=data.sheets.map(s=>({...s,model:core.geometry(bytes(s.files.dxf),s)}));
const near=(x,y,e=.00001)=>a.ok(Math.abs(x-y)<e,[x,y]);
test('model coordinates keep the DXF precision before a distance or area is formatted',()=>{
 const tools=require('./metrics.cjs')(core);
 function read(model,layer){
   const item=tools.paths(model).find(r=>r.layer===layer);
   a.ok(item,layer);
   return tools.measure(model,item);
 }
 const section=read(sheets[2].model,'SECTION_PROFILE');
 a.equal(section.vertices,4);near(section.length,20.6,1e-11);near(section.area,26.32,1e-11);
 const pit=read(sheets[0].model,'PIT_RIM');
 a.equal(pit.vertices,96);near(pit.length,2256.326472985394,1e-9);near(pit.area,379738.3097075,1e-8);
 // The published plan uses a view origin with 11 decimal places.
 // Premature rounding in paper space shifts both ends of the focus line.
 const axis=read(sheets[1].model,'FOCUS_AXIS');
 a.deepEqual(axis.start,[-231,40]);a.deepEqual(axis.end,[-187,40]);
 near(axis.length,44,1e-11);a.equal(axis.area,null);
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
