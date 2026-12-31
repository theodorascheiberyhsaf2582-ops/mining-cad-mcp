'use strict';
// Build the independent, empty reader. Reuse only the static toolbox, SVG
// symbols and stylesheet of the versioned desktop-style viewer.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const strict=require('node:assert/strict');
const lf=text=>text.replace(/\r\n?/g,'\n');
const sha=(text,mode='hex')=>crypto.createHash('sha256').update(text).digest(mode);
const name='矿山工作台-CAD复核工具.html';
function read(relative){
 const file=path.resolve(__dirname,relative);
 const st=fs.lstatSync(file);
 strict.ok(st.isFile()&&st.nlink===1&&fs.realpathSync.native(file)===file&&st.size<64000);
 return lf(fs.readFileSync(file,'utf8'));
}
function one(text,needle,repl){
 strict.equal(text.split(needle).length,2,needle);
 return text.replace(needle,()=>repl);
}
function library(){
 const original=read('../viewer/frame.html');
 strict.equal(sha(original),'c7e6dbde7a9a8b79754f9b0eea253fa95197c01854f1c43accac41e1c916d197');
 const style=original.match(/<style>([\s\S]+?)<\/style>/)[1];
 const symbols=original.match(/<body>\s*(<svg[^>]+>[\s\S]+?<\/svg>)/)[1];
 const desk=original.match(/<main id="root" hidden>[\s\S]+?<\/main>/)[0];
 strict.doesNotMatch(style+symbols+desk,/<script|__\w+__|data:|<image\b|<object\b|<iframe\b/i);
 return {style,symbols,desk};
}
const icon=k=>'<svg class="ic" aria-hidden="true"><use href="#i-'+k+'"/></svg>';
const button=(id,label,key,attrs='')=>'<button id="'+id+'" title="'+label+'" aria-label="'+label+'" '+attrs+'>'+icon(key)+'</button>';
function controls(desk){
 const diff='<button id="diffOpen" aria-label="叠图对比" aria-haspopup="dialog" aria-controls="diffDialog" title="叠图对比（D）">'+icon('diff')+'<span>比图</span></button>';
 const open=diff+'<button id="kitOpen" title="切换图册" aria-label="切换图册">'+icon('folder')+'<span>换图册</span></button>';
 let body=one(desk,'<div id="download">',open+'<div id="download">');
 body=one(body,'CAD 图纸联查','CAD 图纸复核');
 body=one(body,'<button id="measure"', '<button id="inspect" aria-pressed="false" class="caption" aria-label="图元" title="点选主图图元（I）">'+icon('inspect')+'<span class="textSmall">图元</span></button><button id="measure"');
 body=one(body,'<button id="layerBtn"', '<button id="notes" aria-haspopup="dialog" aria-controls="notebook" class="caption" aria-label="记录" title="测量记录（R）">'+icon('table')+'<span class="textSmall">记录</span><b id="noteCount" hidden></b></button><button id="layerBtn"');
 body=one(body,'<g id="art" class="art"></g>','<g id="art" class="art"></g><g id="objectHilite" pointer-events="none"></g>');
 body=one(body,'<button id="snap"', '<button id="savePair" aria-label="记录这段量距" title="记录这段量距" hidden>'+icon('link')+'<span>记录</span></button><button id="snap"');
 const objects='<div id="objectBar" hidden><div id="objectText" role="status"></div><div class="opRow">'+
   '<button id="cyclePath" aria-label="下一条邻近图线" title="切换邻近图线" hidden>'+icon('layer')+'<b></b></button>'+
   button('pathFit','放大所选图元','fit','class="icon" hidden')+
   '<button id="savePath" hidden>'+icon('link')+'记录</button>'+button('endInspect','结束选择','close','class="icon"')+'</div></div>';
 body=one(body,'<div id="matches"',objects+'<div id="matches"');
 const modal='<dialog id="openLocal" aria-labelledby="swapTitle"><div id="openHead"><h2 id="swapTitle">切换本地图册</h2>'+
   button('kitCancel','保留当前图册','close','class="icon"')+'</div></dialog>';
 const notes='<dialog id="notebook" aria-labelledby="recordTitle"><div class="recordTop"><h2 id="recordTitle">测量记录 <span id="bookTotal"></span></h2>'+
   button('closeBook','关闭记录','close','class="icon"')+'</div><div class="bookMain"><p id="bookSource"></p>'+
   '<div id="bookEmpty">'+icon('ruler')+'<strong>还没有测量记录</strong><p>按 I 点选图线，或用 M 量取两点距离。点「记录」加入清单，也可导入本册的原始 CSV。</p></div>'+
   '<ol id="noteList"></ol><p class="tip">读数为二维结果。关闭前请导出 CSV。下次打开同一套图纸后可导入原始记录，先核对原图，再合并。</p></div>'+
   '<div id="bookStatus" hidden><span id="bookMsg" role="status"></span><button id="undoNotes" hidden>撤销移除</button></div>'+
   '<div class="recordActions"><input type="file" id="csvFile" hidden accept=".csv,text/csv" aria-label="测量记录 CSV"><button id="loadNotes" title="导入本工具导出的原始 CSV">导入 CSV</button><button id="purge">清空本册</button><button id="cancelPurge" hidden>取消</button>'+
   '<button id="mergeNotes" hidden aria-describedby="bookMsg">确认导入</button><button id="purgeNow" hidden aria-describedby="bookMsg">确认清空</button><button id="csv">'+icon('save')+'导出 CSV</button></div></dialog>';
 return one(body,'<footer>',modal+notes+read('diff.html')+'<footer>');
}
function htmlFor(){
 const {style,symbols,desk}=library();
 const suffix='<symbol id="i-diff" viewBox="0 0 24 24"><rect x="3" y="3" width="13" height="13" rx="2"/><rect x="8" y="8" width="13" height="13" rx="2" stroke-dasharray="3 3"/></symbol><symbol id="i-inspect" viewBox="0 0 24 24"><path d="m5 3 15 9-7 1 4 7-3 1-4-7-5 5Z"/><path d="M2 7v15h8"/></symbol><symbol id="i-folder" viewBox="0 0 24 24"><path d="M2 18V5h7l3 3h10v11H2zM2 10h20"/></symbol>';
 const css=style+'\n'+read('entry.css')+'\n'+read('tools.css')+'\n'+read('diff.css');
 const core=require('./core.cjs');
 const script=lf('(loader=>('+require('./viewer.cjs')+')(('+core+')(('+core.marks+')()),api=>('+require('./intake.cjs')+
    ')(api,loader),api=>('+require('./readings.cjs')+')(api,'+require('./metrics.cjs')+','+require('./notebook.cjs')+','+
    require('./csv-input.cjs')+','+require('./records.cjs')+',(ctx,m,n)=>('+require('./diff-ui.cjs')+
    ')(ctx,loader,'+require('./compare.cjs')+','+require('./diff-data.cjs')+','+require('./diff-plot.cjs')+',m,n))))('+
    require('./review-loader.cjs')+');');
 const ui=one(symbols,'</svg>',suffix+'</svg>')+read('welcome.html')+'\n'+controls(desk);
 strict.doesNotMatch(ui,/<script|<iframe|<image|<object|<embed|<link|\ssrc=|\son\w+=["']|__\w+__/i);
 strict.doesNotMatch(css,/@import|url\s*\(|<\/style/i);
 strict.doesNotMatch(script,/<\/script|\batob\b|DecompressionStream|XMLHttpRequest|WebSocket|fetch\s*\(|indexedDB|localStorage|sessionStorage/);
 const csp="default-src 'none'; base-uri 'none'; object-src 'none'; connect-src 'none'; form-action 'none'; style-src 'sha256-"+
   sha(css,'base64')+"'; script-src 'sha256-"+sha(script,'base64')+"'";
 const html='<!doctype html>\n<html lang="zh-CN"><head><meta charset="utf-8">\n'+
   '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'+
   '<meta http-equiv="Content-Security-Policy" content="'+csp+'">\n<title>矿山工作台 · CAD 图纸复核</title>\n'+
   '<style>'+css+'</style></head>\n<body>'+ui+'\n<script>'+script+'</script></body></html>\n';
 strict.doesNotMatch(html,/base64,|application\/octet-stream["'] id=|;base64|[0-9A-Za-z+/]{300,}|__DATA__|<script[^>]+>/i);
 strict.ok(Buffer.byteLength(html)<218000);
 return html;
}
if(require.main===module){
 const html=htmlFor();
 if(process.argv[2]==='--stdout')process.stdout.write(html);
 else{
  fs.writeFileSync(name,html,{flag:'wx'});
  console.log(name,Buffer.byteLength(html),sha(html));
 }
}
module.exports={htmlFor,name,sha};
