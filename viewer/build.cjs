'use strict';
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),assert=require('node:assert/strict');
const crypto=require('node:crypto');
const hash=(data,encoding='hex')=>crypto.createHash('sha256').update(data).digest(encoding);
const approved=require('./checked-demo.json');
const examples=[
 ['OP-01','pit','青峰露天矿','露天采场与运输系统平面图','采场与运输系统','露天','pit',5000,'从环坑道路读台阶走向，切换地形图层查看采场境界。'],
 ['UG-02','mine','云岫铜矿','井巷局部平面及断面图','西翼井巷平面','地下','focus',2000,'定位 V088 两端及邻接巷道。右侧断面示意不参与量距。'],
 ['UG-03','normal','云岫铜矿','巷道法向断面图','V088 法向断面','地下','box',40,'局部 U、V 坐标。使用角点捕捉可复核图示净宽和净高。']
];
function bundle(){
 const doc={schema:'cad-viewer/1',sheets:[]},c=core(),loader=reader(c);
 for(const [code,id,project,title,short,subject,symbol,ratio,caption] of examples){
   const spec=approved[code];
   const row={code,project,title,short,subject,symbol,ratio,caption,dxf:spec.audit,files:{}};
   for(const ext of ['dxf','pdf']){
     const target=path.resolve(__dirname,'..','qa','workbench-r3',id+'.'+ext);
     const st=fs.lstatSync(target);
     assert.ok(st.isFile()&&!st.isSymbolicLink()&&st.size>0&&st.size<4000000);
     const bytes=fs.readFileSync(target);
     const digest=hash(bytes);
     assert.equal(digest,spec.hashes[ext]);
     if(ext==='dxf')c.geometry(bytes,row);
     else loader.checkPDF(bytes,1);
     row.files[ext]={digest,content:bytes.toString('base64')};
   }
   doc.sheets.push(row);
 }
 return doc;
}
const viewer=require('./viewer.cjs'),core=require('./core.cjs'),panel=require('./local-panel.cjs'),reader=require('./review-loader.cjs');
const lf=s=>s.replace(/\r\n?/g,'\n');
const source=name=>lf(fs.readFileSync(path.join(__dirname,name),'utf8')).trimEnd();
const key='矿山工作台-CAD图纸查看器.html';
function htmlFor(){
 const builtIn=bundle();
 const content=zlib.gzipSync(JSON.stringify(builtIn),{level:9});
 const js=lf('('+String(viewer)+')(('+String(core)+')(('+core.marks+')()),"'+hash(content)+'",api=>('+String(panel)+')(api,'+String(reader)+'));');
 const script=js;
 const css=source('local-panel.css');
 const icon='<symbol id="i-folder" viewBox="0 0 24 24"><path d="M3 19V5h6l3 3h9v11H3Zm0-8h18"/></symbol>';
 const open='<button id="kitOpen" title="打开工作台导出的图纸" aria-label="打开工作台导出的图纸"><svg class="ic" aria-hidden="true"><use href="#i-folder"></use></svg><span>打开图册</span></button>';
 const shell=source('frame.html').replace('<symbol id="i-brand"',icon+'<symbol id="i-brand"')
    .replace('</style>',css+'\n</style>').replace('<div id="download">',open+'\n      <div id="download">')
    .replace('    <footer>',source('open.html')+'\n    <footer>');
 const style=shell.match(/<style>([\s\S]+?)<\/style>/)[1];
 const html=shell.replace('__STYLE__',hash(style,'base64')).replace('__SCRIPT__',hash(script,'base64'))
    .replace('__CODE__',()=>script).replace('__DATA__',()=>content.toString('base64'));
 assert.ok(!/<\/script/i.test(script)&&!html.includes('__CODE__')&&html.includes('id="kitOpen"'));
 return html;
}
if(require.main===module){
 const html=htmlFor();
 if(process.argv[2]==='--stdout')process.stdout.write(Buffer.from(html,'utf8'));
 else{
   const out=path.resolve(process.cwd(),key);
   fs.writeFileSync(out,html,{flag:'wx'});
   console.log(key,Buffer.byteLength(html),hash(html));
 }
}
module.exports={htmlFor,bundle,key,hash};
