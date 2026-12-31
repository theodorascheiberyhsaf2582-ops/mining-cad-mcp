'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const vm=require('node:vm');
const {htmlFor,sha}=require('./build.cjs');
const {zipHTML}=require('./build-archive.cjs');
const folderDrop=require('./folder-drop.cjs');
const {safe}=require('./review-loader.cjs')(require('./core.cjs')());

test('ZIP edition is a separate empty page with its own script and stylesheet hashes',()=>{
  const html=zipHTML(),original=htmlFor();
  assert.equal(sha(original),'f39f0c4b952482b969ed5e5a14e6111b7c7f736440fd47237ca35e79e33ec081');
  assert.ok(Buffer.byteLength(html)<242000);
  const script=html.match(/<script>([\s\S]+?)<\/script>/)[1],style=html.match(/<style>([\s\S]+?)<\/style>/)[1];
  new vm.Script(script);
  const ids=[...html.matchAll(/\sid="([^"]+)"/g)].map(m=>m[1]);
  assert.equal(ids.length,new Set(ids).size);
  for(const [,id] of script.matchAll(/\$\('([a-zA-Z0-9_-]+)'\)/g))assert.ok(ids.includes(id),id);
  assert.equal((html.match(/<script/g)||[]).length,1);
  assert.equal((html.match(/<style/g)||[]).length,1);
  assert.equal((html.match(/accept="\.zip,/g)||[]).length,2);
  assert.ok(html.includes("script-src 'sha256-"+sha(script,'base64')+"'"));
  assert.ok(html.includes("style-src 'sha256-"+sha(style,'base64')+"'"));
  for(const kind of ['default-src','object-src','base-uri','connect-src','form-action'])
    assert.ok(html.includes(kind+" 'none'"));
  assert.equal(script.split("new DecompressionStream('deflate-raw')").length,2);
  assert.equal(script.split('DecompressionStream').length,2);
  assert.doesNotMatch(script,/fetch\s*\(|XMLHttpRequest|WebSocket|atob\b|postMessage|indexedDB|localStorage|sessionStorage|document\.cookie|showDirectoryPicker|requestPermission|createWritable/);
  assert.doesNotMatch(html,/;base64|[A-Za-z0-9+/]{256,}|\.3dp\b|[a-f0-9]{64}/i);
  assert.match(html,/<dialog id="zipPicker"/);
  assert.match(html,/<g id="art" class="art"><\/g>/);
  assert.match(html,/<div id="zipChoices"[^>]+><\/div>/);
  assert.match(html,/<button id="zipAgain" hidden><\/button>/);
  assert.doesNotMatch(original,/zipPicker|DecompressionStream|webkitGetAsEntry/);
});
function fixture(items,opts={}){
  const calls=[];
  const entry={
    kind:'directory',
    async *values(){
      for(const row of items){
        if(typeof row==='object'){yield row;continue;}
        yield {name:row,kind:'file',async getFile(){
          calls.push(row);return {name:opts.rename||row};
        }};
      }
    }
  };
  const item={kind:'file',webkitGetAsEntry:()=>({isDirectory:true}),
    getAsFileSystemHandle(){return opts.missing?Promise.reject(Error('Unavailable')):Promise.resolve(entry);}};
  const drop=folderDrop(safe);
  const files=drop.dropped({items:opts.mixed?[item,item]:[item],files:[]});
  return {calls,run:(signal=()=>{})=>drop.unpack(files,signal)};
}
const kit=['图纸清单.json','平面.dxf','平面.pdf'];
test('only a single dropped directory is listed, flat files stay on the original path',async()=>{
  const clip=folderDrop(safe),files=kit.map(name=>({name}));
  const a=clip.dropped({files,items:[]});
  assert.deepEqual(a,files);assert.equal(await clip.unpack(a),a);
  const bundle=fixture(kit);
  assert.deepEqual(bundle.calls,[]);assert.deepEqual(await bundle.run(),files);
  assert.deepEqual(bundle.calls,kit);
});
test('subfolders, mixed drops, missing files, duplicate aliases and unrelated files stop before reads',async()=>{
  const dir={kind:'directory',name:'other',values(){throw Error('unexpected recursion');}};
  for(const [items,options] of [[kit,{mixed:true}],[kit,{missing:true}],[[...kit,dir]],[[...kit,'其他资料.txt']],
    [kit.slice(1)],[[...kit,'x.dxf','X.dxf']],[[...kit,...Array.from({length:514},(_,i)=>i+'.dxf')]]]){
    const check=fixture(items,options);
    await assert.rejects(check.run());assert.deepEqual(check.calls,[]);
  }
});
test('directory handles are checked on read and a stale comparison stops before the next batch',async()=>{
  const replaced=fixture(kit,{rename:'资料.dxf'});await assert.rejects(replaced.run(),/读取/);
  const pending=fixture([...kit,...Array.from({length:20},(_,i)=>i+'.dxf')]);
  await assert.rejects(pending.run(()=>{if(pending.calls.length)throw Error('已取消');}),/取消/);
  assert.equal(pending.calls.length,8);
});
