'use strict';
// Optional ZIP-aware viewer. Build on the pinned, empty r5 reader. Do not replace
// the file used by r5 updates or include any project, manifest or archive here.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const vm=require('node:vm'),{htmlFor,sha}=require('./build.cjs');
const name='mining-cad-inspector-zip.html';
function read(file){
  const full=path.resolve(__dirname,file),s=fs.lstatSync(full);
  assert.ok(s.isFile()&&s.nlink===1&&fs.realpathSync.native(full)===full&&s.size<16384);
  return fs.readFileSync(full,'utf8').replace(/\r\n?/g,'\n');
}
const body=fn=>String(fn).replace(/\r\n?/g,'\n');
function one(source,pattern,next){
  assert.equal(source.split(pattern).length,2,pattern.slice(0,64));
  return source.replace(pattern,()=>next);
}
function zipHTML(){
  const base=htmlFor();
  assert.equal(sha(base),'2d2682b128cb49d2b768ee5b9ccbdc5ea98132216c0e136bc8cb5b287af13772');
  const style=base.match(/<style>([\s\S]+?)<\/style>/)[1];
  const source=base.match(/<script>([\s\S]+?)<\/script>/)[1];
  const card=read('archive.html'),css=style+'\n'+read('archive.css');
  const loader=body(require('./review-loader.cjs'));
  const ext=body(require('./archive-ui.cjs')),zip=body(require('./archive.cjs'));
  const folder=body(require('./folder-drop.cjs'));
  const decoder="new DecompressionStream('deflate-raw')";
  assert.doesNotMatch(one(zip,decoder,''),/DecompressionStream/);
  assert.doesNotMatch(ext+source+folder,/DecompressionStream/);
  assert.doesNotMatch(css,/@import|url\s*\(|<\/style/i);
  assert.doesNotMatch(card,/<script|<iframe|<image|<object|<embed|<link|\ssrc=|\son\w+=["']|__\w+__/i);
  // Keep all geometry, SHA-256 checks and comparison logic exactly as in r5.
  // These small hooks expose previous-archive buttons to the two existing dialogs.
  let script=one(source,loader,'('+ext+')('+loader+','+zip+','+folder+')');
  script=one(script,'const next=Array.from(transfer.files);','const next=loader.dropped(transfer);');
  script=one(script,'load(Array.from(d.files))','load(loader.dropped(d))');
  script=one(script,'button.disabled=input.disabled=cancel.disabled=', 'loader.again.disabled=button.disabled=input.disabled=cancel.disabled=');
  script=one(script,'      load(kit);','      load(kit);loader.bind(kit);');
  script=one(script,'  open.onclick=show;', '  loader.again.onclick=()=>loader.fromCurrent(accept);\n  open.onclick=show;');
  script=one(script,'busy=on;choose.disabled=input.disabled=', 'busy=on;loader.compare.disabled=choose.disabled=input.disabled=');
  script=one(script,'choose.disabled=pin.disabled=input.disabled=true;', 'loader.compare.disabled=choose.disabled=pin.disabled=input.disabled=true;');
  script=one(script,"  choose.onclick=()=>{input.value='';input.click()};",
    "  loader.compare.onclick=()=>loader.fromCurrent(load);\n  choose.onclick=()=>{input.value='';input.click()};");
  assert.doesNotMatch(script,/<\/script|\batob\b|XMLHttpRequest|WebSocket|fetch\s*\(|postMessage|indexedDB|localStorage|sessionStorage|document\.cookie/);
  new vm.Script(script);
  let page=one(base,'<title>矿山工作台 · CAD 图纸复核</title>','<title>矿山工作台 · CAD 图册复核与 ZIP 选图</title>');
  page=one(page,'<body>', '<body>'+card);
  page=one(page,'选择工作台的导出文件','打开工作台导出的图册');
  page=one(page,'进入「CAD 出图」生成的单次输出目录，按 <kbd>Ctrl</kbd> + <kbd>A</kbd> 全选。多卷图册请逐卷打开。',
    '可从 ZIP 中选图，也可拖入一次出图的文件夹。若浏览器不支持，请进入目录按 <kbd>Ctrl</kbd> + <kbd>A</kbd> 全选。');
  page=one(page,'将整套文件拖到这里','拖入 ZIP、出图文件夹或整套文件');
  page=one(page,'>选择整套文件 <svg','>选择 ZIP 或文件 <svg');
  page=one(page,'每套最多 128 MiB · 单张 DXF 不超过 8 MiB','ZIP ≤ 64 MiB · 展开 ≤ 128 MiB');
  page=one(page,'<label for="kitPin">','<button id="zipAgain" hidden></button><label for="kitPin">');
  page=one(page,'<label for="diffPin">','<button id="zipCompare" hidden>从当前 ZIP 中选取对照图</button><label for="diffPin">');
  page=one(page,'拖入另一版的整套文件','拖入对照图的 ZIP、文件夹或整套文件');
  page=one(page,'在工作台的单次导出目录中全选，含清单、DXF、PDF 和附属文件。','可从 ZIP 中选择一套，或在单次出图目录中全选。');
  const files='accept=".dxf,.dwg,.json,.pdf,.csv"';
  assert.equal(page.split(files).length,3);
  page=page.replaceAll(files,'accept=".zip,.dxf,.dwg,.json,.pdf,.csv"');
  page=one(page,style,css);page=one(page,source,script);
  page=one(page,sha(style,'base64'),sha(css,'base64'));
  page=one(page,sha(source,'base64'),sha(script,'base64'));
  assert.doesNotMatch(page,/base64,|application\/octet-stream["'] id=|;base64|[0-9A-Za-z+/]{256,}|__DATA__|<script[^>]+>/i);
  assert.ok(Buffer.byteLength(page)<220000);
  return page;
}
if(require.main===module){
  const html=zipHTML();
  if(process.argv[2]==='--stdout')process.stdout.write(html);
  else{
    fs.writeFileSync(name,html,{flag:'wx'});
    console.log(name,Buffer.byteLength(html),sha(html));
  }
}
module.exports={zipHTML,name};
