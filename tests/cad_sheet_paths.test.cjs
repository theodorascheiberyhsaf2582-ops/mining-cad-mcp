'use strict';
// node --test tests/cad_sheet_paths.test.cjs. No host, project files or real clipboard.
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const code=fs.readFileSync(path.join(__dirname,'../skills/mining-cad/scripts/cad_sheet.js'),'utf8');
const digest='a'.repeat(64),ticket='b'.repeat(64),pin='c'.repeat(64);
const folder='测试盘\\工作区\\'+('长路径 & <脚本> '.repeat(12))+'\\工作台导出\\CAD-教学';
const base={ok:true,ticket,manifest_sha256:digest,folder,pages:1,
  file:folder+'\\01-RD-02-运输道路.dxf',pdf:folder+'\\A3-运输道路复核图.pdf',
  dwg:null,dwg_verified:false,csv:null,manifest:folder+'\\图纸清单.json'};
const esc=s=>String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
const unesc=s=>s.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&');
function setup({native=false,result={},write,pack=false,report=false,vectors=undefined,displayCode='',custom=null}={}){
  const events=new Map();
  const dialog={open:true,addEventListener(k,fn){events.set(k,fn);},
    removeEventListener(k,fn){if(events.get(k)===fn)events.delete(k);},events},calls=[],home={cad_sheets:true,cad_zip:pack,cad_vectors:vectors!==undefined,workspace_id:'lab',roads:[{name:'R',sha256:pin}]};
  const selection={selectAllChildren(n){this.node=n;},toString(){return this.node?.textContent??'';}};
  const fixture={calls,home,selection,dialog,async done(){await this.promise;}};
  const content={scrollTop:0};
  const $=id=>id==='dialog'?dialog:id==='dcontent'?content:fixture.nodes[id];
  function modal(title,html,actions){
    for(const n of Object.values(fixture.nodes||{}))n.isConnected=false;
    const nodes=fixture.nodes={};
    Object.assign(fixture,{title,html,actions});
    for(const match of (html+actions).matchAll(/<(\w+)\b([^<>]*?)\bid="(\w+)"([^<>]*)>/g)){
      const [,tag,a,id,b]=match;
      assert.ok(!nodes[id],id);
      nodes[id]={id,tag,isConnected:true,textContent:'',value:id==='csSource'?'0':'',checked:false,
        hidden:/\bhidden\b/.test(a+b),disabled:/\bdisabled\b/.test(a+b),parentElement:{},classList:{toggle(){},add(){},remove(){}},style:{setProperty(){}},addEventListener(){},selectedIndex:0,
        focus(){fixture.focus=this;},removeAttribute(){},setAttribute(){},scrollTo(){},async decode(){},
        set innerHTML(v){this.length=(v.match(/<option /g)||[]).length;}
      };
    }
    for(const m of html.matchAll(/<code [^>]*id="(\w+)"[^>]*>(.*?)<\/code>/g))nodes[m[1]].textContent=unesc(m[2]);
  }
  const env={busy:false,snapshot:false,native,home,hub:{mode:()=> 'road'},roadItem:{name:'R',sha256:pin},index:1,longitudinal:false,
    $,esc,btn:(op,text)=>'<button data-do="'+op+'">'+text+'</button>',icon:k=>'<svg>'+k+'</svg>',
    field:(t,s)=>s,option:(i,t)=>'<option value="'+i+'">'+esc(t)+'</option>',note:esc,
    draftGuard(){},modal,window:{getSelection:()=>selection},navigator:write?{clipboard:{writeText:write}}:{},
    run:(label,fn)=>{fixture.progress=true;return fixture.promise=fn().finally(()=>{fixture.progress=false;});},
    async call(action,args){
      calls.push({action,args:JSON.parse(JSON.stringify(args))});
      if(action==='reveal')return {ok:true};
      if(args.task==='publish')return {...base,...result};
      assert.equal(args.task,'preview');
      if(custom)return custom(args);
      const batch=args.source.batch;
      return {ok:true,mode:args.source.type,mono:args.mono,page:args.page,ticket,preview:'iVBORw0KGgoA',
        vectors,ratio:'1 : 100',pages:[{code:'RD-02',title:'第一张'},{code:displayCode||'RD-02-0002',title:'第二张'}],
        pending_book:{total:102,size:50,volumes:3,batch}};
    }};
  vm.runInNewContext(code,env);
  if(report)env.cadSheets.openReport({name:'练习',pin});
  else env.cadSheets.open({name:'练习',roads:['R']});
  fixture.publish=async()=>{
    await fixture.done();
    fixture.nodes.csPublish.onclick();
    await fixture.done();
  };
  return fixture;
}

test('Desktop shows the exact single DXF and DWG paths; reveal takes only sealed host arguments',async()=>{
  const dwg=folder+'\\01-RD-02-运输道路.dwg',writes=[];
  const app=setup({native:true,result:{dwg,dwg_verified:true},write:async s=>writes.push(s)});
  await app.done();
  app.nodes.csDwg.checked=true;app.nodes.csDwg.onchange();
  await app.publish();
  const n=app.nodes;
  assert.equal(app.calls[1].args.dwg,true);
  assert.equal(app.calls[1].args.book,false);
  assert.equal(n.csDxfPath.textContent,base.file);
  assert.equal(n.csPdfPath.textContent,base.pdf);
  assert.equal(n.csDwgPath.textContent,dwg);
  assert.ok(!n.csCsvPath&&!n.csSelectFolder);
  assert.doesNotMatch(app.html,/<脚本>|href=|data-do="reveal"/);
  assert.match(app.html,/&lt;脚本&gt;/);
  await n.csDxfPathCopy.onclick();assert.match(n.csDxfPathStatus.textContent,/已复制/);
  await n.csDigestCopy.onclick();assert.deepEqual(writes,[base.file,digest]);
  assert.equal(n.csDxfPathStatus.textContent,'');
  n.csDir.textContent='临时\\different';await n.csFolder.onclick();
  assert.deepEqual(app.calls[2],{action:'reveal',args:{target:'cad_output',digest}});
});

test('Restricted panel supports keyboard and selectable paths without clipboard access',async()=>{
  const app=setup();await app.publish();
  const n=app.nodes;
  assert.ok(n.csSelectFolder&&!n.csFolder);
  assert.match(app.html,/资源管理器/);
  n.csSelectFolder.onclick();
  assert.equal(app.selection.toString(),folder);
  assert.equal(app.focus,n.csDir);
  await n.csDxfPathCopy.onclick();
  assert.equal(app.selection.toString(),base.file);
  assert.match(n.csDxfPathStatus.textContent,/Ctrl\+C/);
  n.csPdfPath.onkeydown({key:'Enter',preventDefault(){}});
  assert.equal(app.selection.toString(),base.pdf);
  n.csManifest.onclick();
  assert.equal(app.selection.toString(),base.manifest);
  assert.equal(app.calls.length,2);
});

test('Denied clipboard selects SHA-256, DWG warning and report return remain present',async()=>{
  const app=setup({report:true,result:{warning:'无法核验 DWG <示例>'},write:async()=>{throw Error('blocked');}});
  await app.done();app.nodes.csDwg.checked=true;
  await app.publish();
  assert.match(app.actions,/rep-result/);
  assert.match(app.html,/无法核验 DWG &lt;示例&gt;/);
  assert.ok(!app.nodes.csDwgPath);
  assert.ok(app.nodes.csDxfPath);
  await app.nodes.csDigestCopy.onclick();
  assert.equal(app.selection.toString(),digest);
  assert.match(app.nodes.csDigestStatus.textContent,/Ctrl\+C/);
});

test('Batch selection survives publish; multi-page DXF listing points to folder and preserves CSV',async()=>{
  const csv=folder+'\\断面索引.csv';
  const app=setup({result:{file:null,pages:2,csv}});
  await app.done();
  const n=app.nodes;
  n.csVolume.value='2';n.csVolume.onchange();await app.done();
  assert.equal(n.csBook.checked,true);
  assert.equal(n.csDwg.disabled,true);
  await app.publish();
  const args=app.calls.at(-1).args;
  assert.deepEqual(args.source,{type:'road',name:'R',pin,batch:2});
  assert.equal(args.book,true);assert.equal(args.dwg,false);
  assert.ok(!app.nodes.csDxfPath);
  assert.equal(app.nodes.csCsvPath.textContent,csv);
  assert.match(app.html,/2 张 DXF 分别保存在上方目录/);
  assert.match(app.html,/多页 PDF/);
  assert.doesNotMatch(app.html,/null|undefined/);
});

test('A single page within a batch exposes DXF plus CSV and keeps DWG available',async()=>{
  const app=setup({result:{csv:folder+'\\断面索引.csv'}});
  await app.done();
  const n=app.nodes;
  n.csVolume.value='1';n.csVolume.onchange();await app.done();
  n.csBook.checked=false;n.csBook.onchange();assert.equal(n.csDwg.disabled,false);
  await app.publish();
  assert.ok(app.nodes.csDxfPath&&app.nodes.csCsvPath);
  assert.equal(app.calls.at(-1).args.source.batch,1);
  assert.equal(app.calls.at(-1).args.book,false);
});

test('Stale export credentials are rejected before exposing any action',async()=>{
  for(const result of [{ticket:'wrong'},{manifest_sha256:'wrong'},{ok:false}]){
    const app=setup({result,native:true});
    await assert.rejects(app.publish(),/导出记录/);
    assert.ok(!app.nodes.csFolder&&!app.nodes.csDir);
    assert.ok(app.nodes.csPublish);
  }
});

test('A late clipboard denial cannot steal selection after navigation or another click',async()=>{
  let reject;
  const app=setup({write:()=>new Promise((_,fail)=>{reject=fail;})});
  await app.publish();
  const pending=app.nodes.csPdfPathCopy.onclick();
  app.nodes.csSelectFolder.onclick();
  reject(Error('denied'));await pending;
  assert.equal(app.selection.toString(),folder);
  const other=app.nodes.csDxfPathCopy.onclick();
  app.dialog.open=false;
  reject(Error('closed'));await other;
  assert.equal(app.selection.toString(),folder);
});

// The simulated progress row consumes viewport height while run() is busy.
// Reading scroll coordinates too early makes a stationary view drift every page.
function viewport(app){
  const n=app.nodes,p=n.csPaper,img=n.csImage;
  let z=1,x=0,y=0;
  Object.assign(p,{clientWidth:500,clientHeight:340,
    style:{setProperty(k,v){if(k==='--cs-factor')z=Number(v);}},
    scrollTo(u,v){x=u;y=v;},
    scrollBy(u,v){x+=u;y+=v;},
    getBoundingClientRect:()=>({left:0,top:0,width:p.clientWidth,height:p.clientHeight})});
  Object.defineProperties(p,{scrollLeft:{get:()=>x},scrollTop:{get:()=>y}});
  const rect=()=>{const h=app.progress?250:340;return {left:-x,top:-y,width:h*1.414*z,height:h*z}};
  Object.assign(img,{getBoundingClientRect:rect,hasPointerCapture:()=>false,setPointerCapture(){}});
  return {center(){const q=rect();return [(250+x)/q.width,(170+y)/q.height];},get factor(){return z;},get x(){return x;}};
}

test('zoom, drag, keyboard and color changes leave the export geometry and page unchanged',async()=>{
  const app=setup();await app.done();const n=app.nodes,view=viewport(app);
  n.csPlus.onclick();n.csPlus.onclick();assert.equal(view.factor,1.6);
  const start=view.x;
  n.csImage.onpointerdown({button:0,isPrimary:true,pointerId:7,clientX:200,clientY:100,pointerType:'mouse'});
  n.csImage.onpointermove({pointerId:7,clientX:148,clientY:88});
  n.csImage.onpointerup({pointerId:7});n.csImage.onclick({clientX:148,clientY:88});
  assert.equal(view.factor,1.6);assert.equal(view.x,start+52);
  const before=view.center();
  n.csPage.value=String(app.calls[0].args.page);n.csMono.onclick();await app.done();await Promise.resolve();
  assert.equal(view.factor,1.6);assert.deepEqual(view.center(),before);
  assert.ok(app.calls[1].args.mono);assert.equal(app.calls[1].args.page,app.calls[0].args.page);
  n.cadPrint.onkeydown({target:n.csPaper,key:'0',preventDefault(){}});
  assert.equal(view.factor,1);assert.equal(n.csZoom.textContent,'100%');
  await app.publish();
  const sent=app.calls.at(-1).args;
  assert.equal(sent.page,app.calls[0].args.page);assert.equal(sent.ticket,ticket);
  assert.ok(!Object.hasOwn(sent,'scale')&&!Object.hasOwn(sent,'zoom'));
});

test('the same area stays centered across volume pages after the progress row is removed',async()=>{
  const app=setup();await app.done();const n=app.nodes,view=viewport(app);
  n.csVolume.value='0';n.csVolume.onchange();await app.done();await Promise.resolve();
  n.csPage.selectedIndex=0;n.csFocus.onclick();
  assert.equal(n.csPublish.hidden,true);
  n.csRegions.onclick({target:{closest:()=>({dataset:{region:'side'}})}});
  const before=view.center(),level=view.factor;
  assert.ok(level>1);
  await n.csNext.onclick();assert.equal(n.csPage.selectedIndex,1);
  assert.ok(n.csNext.disabled);assert.deepEqual(view.center(),before);
  assert.equal(view.factor,level);assert.equal(app.calls.at(-1).args.source.batch,0);
  const count=app.calls.length;await n.csNext.onclick();assert.equal(app.calls.length,count);
  await n.csPrev.onclick();assert.equal(n.csPage.selectedIndex,0);assert.ok(n.csPrev.disabled);
  assert.deepEqual(view.center(),before);
  n.csReturn.onclick();assert.ok(!n.csPublish.hidden&&n.csBook.checked);
});

test('zoom controls retain keyboard navigation without intercepting selects or text input',async()=>{
  const app=setup();await app.done();const n=app.nodes,view=viewport(app);
  function press(target,key,o={}){
    let handled=false;
    n.cadPrint.onkeydown({target,key,...o,preventDefault(){handled=true;}});
    return handled;
  }
  n.csPlus.onclick();assert.equal(view.factor,1.25);
  assert.ok(!press(n.csPage,'0'));assert.ok(!press(n.csSource,'PageDown'));
  assert.ok(!press(n.csPlus,'0',{ctrlKey:true}));assert.ok(!press(n.csZoom,'0',{isComposing:true}));
  assert.equal(view.factor,1.25);assert.ok(press(n.csPlus,'0'));assert.equal(view.factor,1);
  assert.ok(press(n.csMinus,'+'));assert.equal(view.factor,1.25);
  n.csVolume.value='0';n.csVolume.onchange();await app.done();await Promise.resolve();
  n.csPage.selectedIndex=0;
  assert.ok(press(n.csZoom,'PageDown'));await app.done();await Promise.resolve();
  assert.equal(n.csPage.selectedIndex,1);assert.ok(press(n.csPrev,'PageUp'));await app.done();
  assert.equal(n.csPage.selectedIndex,0);
});

const reader={sha256:'58e12c6ad8686f159a605d00edc259f556b7baef2f100f6fc1a266a513b99324',
  path:'盘符\\安装目录 & <示例>\\cad_review.html'};
test('A native review click only reveals the fixed offline reader for this export and workspace',async()=>{
  const app=setup({native:true,result:{inspector:reader}});await app.publish();
  const n=app.nodes;
  assert.equal(n.csInspector.textContent,reader.path);
  assert.doesNotMatch(app.html,/<示例>|href=/);
  assert.equal(app.calls.length,2);
  n.csInspector.textContent='different.html';
  await n.csOpenReview.onclick();
  assert.deepEqual(app.calls[2],{action:'reveal',args:{target:'cad_inspector',digest}});
  app.home.workspace_id='new';await n.csOpenReview.onclick();
  app.home.workspace_id='lab';app.dialog.open=false;await n.csOpenReview.onclick();
  assert.equal(app.calls.length,3);
});

test('Review paths on the sidebar are selectable without any file launch',async()=>{
  const app=setup({result:{inspector:reader}});await app.publish();
  assert.ok(!app.nodes.csOpenReview);
  await app.nodes.csInspectorCopy.onclick();
  assert.equal(app.selection.toString(),reader.path);
  assert.equal(app.calls.length,2);
  for(const result of [{inspector:{...reader,sha256:'0'.repeat(64)}},{inspector:null},
      {inspector:{...reader,path:'https://invalid.example/cad_review.html'}},
      {inspector:{...reader,path:'bad.file'}},{inspector:reader,review_oversize:true}]){
    const native=setup({native:true,result});await native.publish();
    assert.ok(!native.nodes.csInspector&&!native.nodes.csOpenReview);
    assert.ok(native.nodes.csFolder&&native.nodes.csDxfPath);
    if(result.review_oversize){
      assert.match(native.html,/超出离线复核容量/);
      assert.match(native.html,/PDF 或 DXF/);
      assert.match(native.html,/多页时可分册，单张过大时请缩小出图范围/);
      assert.doesNotMatch(native.html,/打开复核工具/);
    }
  }
});

const testSvg='<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 420 297" preserveAspectRatio="xMidYMid meet"><text x="25" y="28">&lt;测试&gt;</text></svg>';
const sample={format:'cad-preview/1',svg:testSvg,
  measure:{axes:['偏距','高程'],box:[20,30,300,240],world:[-10,123,.1],
    snap:[{layer:'DESIGN_LINE',points:[[100,100],[100,100],[130,60],[150,80]]}]}};
function point(n,x,y){
  const r=n.csImage.getBoundingClientRect();
  const e={clientX:r.left+x*r.width/420,clientY:r.top+y*r.height/297,pointerType:'mouse'};
  n.csImage.onpointermove(e);n.csImage.onclick(e);
}
function command(n,key,target=n.csPaper){
  let used=false;
  n.cadPrint.onkeydown({key,target,preventDefault(){used=true;},stopPropagation(){}});
  return used;
}
test('Preview-only vector transport, projected metre reading, cancellation and clean publish',async()=>{
  const app=setup({vectors:sample});await app.done();
  const n=app.nodes;viewport(app);
  assert.equal(app.calls[0].args.vectors,true);
  assert.ok(n.csImage.src.startsWith('data:image/svg+xml'));
  assert.equal(decodeURIComponent(n.csImage.src.split(',')[1]),testSvg);
  assert.doesNotMatch(app.html,/&lt;测试&gt;/);
  assert.ok(n.csMeasure.hidden);n.csFocus.onclick();assert.ok(!n.csMeasure.hidden);
  n.csMeasure.onclick();assert.equal(n.csMeasure.textContent,'退出量距');
  point(n,360,85);assert.match(n.csInfo.textContent,/未捕捉/);
  point(n,100,100);assert.match(n.csInfo.textContent,/起点.*偏距 0.000.*高程 113.000/);
  point(n,100,100);assert.match(n.csInfo.textContent,/另选终点/);
  point(n,130,60);assert.match(n.csInfo.textContent,/断面 5.000 m.*Δ偏距 3.000.*Δ高程 4.000 m/);
  n.csPlus.onclick();assert.match(n.csInfo.textContent,/5.000 m/);
  assert.ok(command(n,'Backspace'));assert.match(n.csInfo.textContent,/点选终点/);
  assert.ok(command(n,'ArrowRight')&&command(n,'Enter'));assert.match(n.csInfo.textContent,/5.000 m/);
  assert.ok(command(n,'Escape'));assert.ok(n.csPublish.hidden);
  assert.ok(command(n,'m'));assert.match(n.csInfo.textContent,/点选起点/);
  n.csReturn.onclick();assert.equal(n.csMeasure.textContent,'量距');
  await app.publish();
  const sent=app.calls.at(-1).args;
  assert.equal(sent.ticket,ticket);
  for(const key of ['vectors','measure','zoom','points'])assert.ok(!Object.hasOwn(sent,key));
});
test('Incompatible SVG falls back to the raster, malformed scales and report pages disable measurement',async()=>{
  for(const vectors of [null,{...sample,format:'cad-preview/2'},{...sample,svg:'<svg></svg>'},
      ...['<script/>','<image href="a"/>','<path onclick="f()"/>','<circle fill="url(test)"/>'].map(tag=>
        ({...sample,svg:testSvg.replace('</svg>',tag+'</svg>')}))]){
    const app=setup({vectors});await app.done();const n=app.nodes;viewport(app);
    assert.ok(n.csImage.src.startsWith('data:image/png'));
    n.csFocus.onclick();assert.ok(n.csMeasure.hidden&&!n.csPublish.disabled);
  }
  for(const measure of [null,{axes:['U','V']},{box:[0,10,0,10]},{world:[0,0,1]},
      {world:[0,0,Infinity]},{snap:[{layer:'XY',points:[[100,100],[301,67]]}]},{snap:[]}]){
    const app=setup({vectors:{...sample,measure:measure&&{...sample.measure,...measure}}});
    await app.done();const n=app.nodes;viewport(app);n.csFocus.onclick();
    assert.ok(n.csImage.src.startsWith('data:image/svg+xml'));assert.ok(n.csMeasure.hidden);
  }
  const report=setup({vectors:sample,report:true});await report.done();viewport(report);
  report.nodes.csFocus.onclick();assert.ok(report.nodes.csMeasure.hidden);
});

test('Turning a page removes all measurement state before the next preview',async()=>{
  const app=setup({vectors:sample});await app.done();const n=app.nodes;viewport(app);
  n.csPage.selectedIndex=0;n.csFocus.onclick();n.csMeasure.onclick();point(n,100,100);
  await n.csNext.onclick();assert.equal(n.csMeasure.textContent,'量距');
  assert.doesNotMatch(n.csInfo.textContent,/起点/);
  n.csMeasure.onclick();assert.match(n.csInfo.textContent,/点选起点/);
});

test('Subpixel pointer release and dense vertex selection keep the displayed point on a narrow drawing',async()=>{
  const vectors={...sample,measure:{...sample.measure,snap:[
    {layer:'DESIGN_VERTEX',points:[[100.6,100.7],[130.6,60.7]]},
    {layer:'EXISTING_GROUND',points:[[100,100],[130,60]]}
  ]}};
  const app=setup({vectors});await app.done();const n=app.nodes;viewport(app);
  n.csFocus.onclick();n.csMeasure.onclick();
  n.csImage.getBoundingClientRect=()=>({width:210,height:148.5,left:0,top:0});
  function tap(x,y){
    const p={clientX:x,clientY:y,pointerId:7,pointerType:'mouse',button:0,isPrimary:true};
    n.csImage.onpointerdown(p);n.csImage.onpointerup(p);
    n.csImage.onclick({...p,clientX:Math.floor(x),clientY:Math.floor(y)});
  }
  tap(50.3,50.35);
  assert.match(n.csPicked.textContent,/设计顶点/);
  assert.match(n.csInfo.textContent,/0.060/);
  assert.equal(n.csNearby.textContent,'换点 1/2');
  tap(65.3,30.35);
  assert.match(n.csInfo.textContent,/5.000 m/);
  assert.equal(n.csPicked.textContent,'设计顶点 → 设计顶点');
  n.csNearby.onclick();
  assert.equal(n.csPicked.textContent,'设计顶点 → 地面线');
  assert.doesNotMatch(n.csInfo.textContent,/5.000 m/);
  assert.ok(command(n,'n'));assert.match(n.csInfo.textContent,/5.000 m/);
  n.csUndo.onclick();n.csNearby.onclick();assert.match(n.csPicked.textContent,/地面线/);
  n.csUndo.onclick();assert.ok(n.csUndo.disabled&&n.csNearby.disabled);
});

test('Unknown drawing layers or measure axes cannot contribute annotation points',async()=>{
  for(const v of [{axes:['E','N']},{snap:[{layer:'GRID_TEXT',points:[[100,100],[130,60]]}]}]){
    const app=setup({vectors:{...sample,measure:{...sample.measure,...v}}});await app.done();
    const n=app.nodes;viewport(app);n.csFocus.onclick();
    assert.ok(n.csMeasure.hidden);assert.ok(!n.csPublish.disabled);
  }
});

test('Measurement copy supports a restricted webview and never changes the publish request',async()=>{
  for(const denied of [false,true]){
    const log=[];
    const app=setup({vectors:sample,write:async v=>{if(denied)throw Error('No permissions');log.push(v);}});
    await app.done();const n=app.nodes;viewport(app);
    n.csFocus.onclick();n.csMeasure.onclick();assert.ok(n.csCopyLength.hidden);
    point(n,100,100);point(n,130,60);
    assert.equal(n.csCopyLength.hidden,false);
    const value=n.csInfo.textContent;
    await n.csCopyLength.onclick();
    assert.equal(n.csCopyLength.textContent,denied?'Ctrl+C':'已复制');
    assert.equal(denied?app.selection.toString():log[0],value);
    assert.equal(app.calls.length,1);
    n.csUndo.onclick();assert.ok(n.csCopyLength.hidden);
    assert.equal(n.csCopyLength.textContent,'复制');
    n.csReturn.onclick();await app.publish();
    assert.equal(app.calls[1].args.ticket,ticket);
    assert.equal(app.calls.length,2);
  }
});
test('Changing the selected points cancels late clipboard fallback without changing focus',async()=>{
  let deny;
  const app=setup({vectors:sample,write:()=>new Promise((resolve,reject)=>{deny=reject;})});
  await app.done();const n=app.nodes;viewport(app);
  n.csFocus.onclick();n.csMeasure.onclick();
  point(n,100,100);point(n,130,60);
  const pending=n.csCopyLength.onclick();
  n.csUndo.onclick();point(n,150,80);
  deny(Error('denied'));await pending;
  assert.equal(app.selection.toString(),'');assert.equal(n.csCopyLength.textContent,'复制');
  assert.match(n.csInfo.textContent,/5.385 m/);
});

test('Toolbar focus keeps measurement keys and leaves Enter to the active button',async()=>{
  const app=setup({vectors:sample});await app.done();
  const n=app.nodes;viewport(app);n.csFocus.onclick();n.csMeasure.onclick();
  point(n,100,100);point(n,130,60);
  assert.ok(!command(n,'Enter',n.csCopyLength));
  assert.ok(!command(n,'Enter',n.csPlus));
  assert.ok(command(n,'Backspace',n.csCopyLength));
  assert.ok(n.csCopyLength.hidden);
  assert.ok(command(n,'ArrowRight',n.csPlus));
  assert.equal(app.focus,n.csPaper);
  assert.ok(command(n,'Enter'));assert.equal(n.csCopyLength.hidden,false);
  assert.ok(command(n,'n',n.csMinus));
  assert.ok(command(n,'m',n.csCopyLength));
  assert.ok(n.csMeterBar.hidden);
  assert.ok(!command(n,'m',n.csSource));
  assert.ok(!command(n,'PageUp',n.csPage));
});
test('Escape from the footer exits measuring before closing and releases the dialog listener',async()=>{
  const app=setup({vectors:sample});await app.done();
  const n=app.nodes;viewport(app);n.cadPrint.contains=target=>target===n.csPaper;
  n.csFocus.onclick();n.csMeasure.onclick();
  let used=false;
  const key=(target,repeat=false)=>app.dialog.events.get('keydown')({
    target,repeat,key:'Escape',preventDefault(){used=true;},stopPropagation(){}});
  key(n.csPaper);assert.equal(used,false);
  key(n.csReturn,true);assert.ok(used);assert.ok(!n.csMeterBar.hidden);
  used=false;key(n.csReturn);assert.ok(used);assert.ok(n.csMeterBar.hidden);
  app.dialog.events.get('close')();
  assert.ok(app.dialog.events.has('keydown'));
  app.dialog.open=false;app.dialog.events.get('close')();
  assert.equal(app.dialog.events.size,0);
});

test('The ZIP choice applies only to explicit publication. A review path never becomes part of a request',async()=>{
  const result={zip:folder+'.zip',zip_sha256:'1'.repeat(64),
    inspector:{...reader,path:'测试盘\\inspector\\mining-cad-inspector-zip.html'}};
  for(const native of [false,true]){
    const app=setup({pack:true,native,result});await app.done();
    const n=app.nodes;
    assert.ok(n.csZip&&!n.csZip.checked);
    n.csZip.checked=true;n.csZip.onchange();
    assert.match(n.csFormat.textContent,/ZIP/);
    n.csBook.checked=true;n.csBook.onchange();
    assert.ok(n.csDwg.disabled&&n.csZip.checked);
    await app.publish();
    assert.ok(!('zip' in app.calls[0].args));
    const args=app.calls[1].args;
    assert.equal(args.zip,true);
    assert.equal(args.book,true);
    assert.ok(!JSON.stringify(args).includes(folder));
    assert.ok(!app.html.includes('<脚本>'));
    assert.equal(app.nodes.csInspector.textContent,result.inspector.path);
    assert.equal(app.nodes.csZipDigest.textContent,result.zip_sha256);
    await app.nodes.csZipPathCopy.onclick();
    assert.equal(app.selection.toString(),result.zip);
  }
});

test('Old hosts omit packing, and an over-limit output still shows the normal files',async()=>{
  for(const pack of [false,true]){
    const app=setup({pack,result:{zip_warning:'未生成 ZIP，已保留图纸。'}});
    await app.done();
    assert.equal(!!app.nodes.csZip,pack);
    await app.publish();
    assert.ok(!('zip' in app.calls[1].args));
    assert.ok(!app.nodes.csZipPath&&!app.nodes.csZipDigest);
    assert.ok(app.nodes.csDir&&app.nodes.csPdfPath);
    assert.match(app.html,/已保留图纸/);
  }
});

test('Main focus fits the axes and headings of the pit section and station profile',async()=>{
  for(const displayCode of ['OP-02','RD-03']){
    const app=setup({displayCode,pack:true});await app.done();
    const n=app.nodes,view=viewport(app);
    if(displayCode==='RD-03')assert.match(n.csInfo.textContent,/^不支持量距/);
    let at=null;
    n.csOutput.scrollIntoView=o=>{at=o.block};
    n.csJump.onclick();assert.equal(at,'center');assert.equal(app.focus,n.csBook);
    n.csBook.parentElement.hidden=true;n.csJump.onclick();assert.equal(app.focus,n.csDwg);
    n.csZip.checked=true;n.csZip.onchange();assert.match(n.csJump.textContent,/ZIP/);
    n.csFocus.onclick();assert.ok(n.csJump.hidden);
    n.csRegions.onclick({target:{closest:()=>({dataset:{region:'main'}})}});
    const a=n.csImage.getBoundingClientRect();
    assert.ok(view.factor>1);
    const bottom=displayCode==='OP-02'?160:187;
    assert.ok(a.left+12*a.width/420>=0&&a.left+311*a.width/420<=n.csPaper.clientWidth);
    assert.ok(a.top+33*a.height/297>=0&&a.top+bottom*a.height/297<=n.csPaper.clientHeight);
    n.csReturn.onclick();assert.ok(!n.csJump.hidden);
  }
});


// The fake host returns original route indices, not indices in a filtered list.
function routeHost({selected=1,inside=true,bad=false}={}){
  const indexOf=n=>n===selected?1:n<selected?0:n+2;
  const marker=n=>({index:indexOf(n),station:10*n,label:'K0+'+String(10*n).padStart(3,'0')+'.000',
    batch:Math.floor(n/2),page:n%2});
  const code=n=>'RD-02-'+String(indexOf(n)+1).padStart(4,'0');
  return args=>{
    const batch=args.source.batch,series=batch!=null;
    const meta={total:4,size:2,volumes:2,batch};
    const i=series?batch*2+args.page:selected;
    const {index,station,label}=marker(i);
    const point=series?{index,station,label}:{index:1,station,label,before:marker(0),
      after:marker(2),current:inside?marker(selected):null};
    if(bad&&series)point.station+=.0001;
    return {ok:true,mode:'road',mono:args.mono,page:args.page,ticket,source_sha256:pin,
      preview:'iVBORw0KGgoA',ratio:'1 : 100',pending_book:meta,road_position:point,
      pages:[0,1].map(k=>({title:'断面',code:series?code(batch*2+k):'RD-0'+(k+1)}))};
  };
}
test('jump to the selected review page, retain the route reference and return to the original sheet',async()=>{
  const app=setup({custom:routeHost()});await app.done();
  const n=app.nodes;
  assert.equal(n.csRoadThis.hidden,false);assert.equal(n.csRoadBack.hidden,true);
  assert.match(n.csRoadAt.textContent,/断面 2/);assert.match(n.csRoadWhere.textContent,/第 2 页/);
  n.csRoadThis.onclick();await app.done();
  const a=app.calls.at(-1).args;
  assert.deepEqual(a.source,{type:'road',name:'R',pin,batch:0});assert.equal(a.page,1);
  assert.equal(n.csBook.checked,false);assert.equal(n.csRoadOrigin.hidden,false);
  n.csRoadOrigin.onclick();await app.done();
  assert.deepEqual(app.calls.at(-1).args.source,{type:'road',name:'R',pin,index:1});
  assert.equal(app.calls.at(-1).args.page,1);
});
test('choosing the current volume goes directly to the selected page but still exports the whole volume',async()=>{
  const app=setup({custom:routeHost()});await app.done();
  const n=app.nodes;
  n.csVolume.value='0';n.csVolume.onchange();await app.done();
  assert.equal(app.calls.at(-1).args.page,1);assert.equal(n.csBook.checked,true);
  n.csVolume.value='1';n.csVolume.onchange();await app.done();
  assert.equal(app.calls.at(-1).args.page,0);
  n.csVolume.value='';n.csVolume.onchange();await app.done();
  assert.equal(app.calls.at(-1).args.source.index,1);
});
test('a route position outside the book can reach both neighbouring review stations',async()=>{
  for(const [id,batch] of [['csRoadBack',0],['csRoadAhead',1]]){
    const app=setup({custom:routeHost({inside:false})});await app.done();
    const n=app.nodes;assert.match(n.csRoadWhere.textContent,/未列入/);assert.equal(n.csRoadThis.hidden,true);
    n[id].onclick();await app.done();
    assert.equal(app.calls.at(-1).args.source.batch,batch);assert.equal(app.calls.at(-1).args.page,0);
    assert.equal(n.csBook.checked,false);assert.equal(n.csRoadOrigin.hidden,false);
  }
});
test('a mismatched sub-millimetre station cannot be previewed, retried as another station or released',async()=>{
  const app=setup({custom:routeHost({bad:true})});await app.done();
  const n=app.nodes;
  await assert.rejects(n.csRoadThis.onclick(),/断面或分册/);
  assert.ok(n.csPublish.disabled);assert.equal(n.csRetry.hidden,false);
  assert.ok(n.csMono.disabled&&n.csColor.disabled);
  const before=app.calls.length;n.csMono.onclick();assert.equal(app.calls.length,before);
  await assert.rejects(n.csRetry.onclick(),/断面或分册/);
  assert.ok(n.csPublish.disabled);assert.ok(app.calls.every(c=>c.args.task==='preview'));
});
test('a service without the optional station record hides the new controls',async()=>{
  const app=setup();await app.done();assert.equal(app.nodes.csRoadStep.hidden,true);
  assert.equal(app.nodes.csPublish.disabled,false);
});


test('retinting a selected station keeps the verified page and rejects a changed reading',async()=>{
  let tamper=false;
  const app=setup({custom:args=>routeHost({bad:tamper})(args)});await app.done();
  const n=app.nodes;viewport(app);await n.csRoadThis.onclick();
  await n.csMono.onclick();
  assert.equal(app.calls.at(-1).args.page,1);assert.equal(app.calls.at(-1).args.mono,true);
  assert.equal(n.csColor.disabled,false);assert.equal(n.csPublish.disabled,false);
  tamper=true;await assert.rejects(n.csColor.onclick(),/断面或分册/);
  assert.ok(n.csColor.disabled&&n.csMono.disabled&&n.csPublish.disabled);
  tamper=false;await n.csRetry.onclick();
  assert.equal(n.csPublish.disabled,false);assert.equal(app.calls.at(-1).args.page,1);
});
test('a failed neighbour load has to retry the chosen page before colour or export is enabled',async()=>{
  const app=setup({custom:routeHost({inside:false})});await app.done();
  const n=app.nodes;
  viewport(app);n.csImage.decode=async()=>{throw Error('图片解码失败')};
  await assert.rejects(n.csRoadAhead.onclick(),/解码失败/);
  assert.equal(n.csMono.disabled,true);
  const attempts=app.calls.length;n.csMono.onclick();assert.equal(app.calls.length,attempts);
  n.csImage.decode=async()=>{};await n.csRetry.onclick();
  assert.equal(app.calls.at(-1).args.page,0);assert.equal(app.calls.at(-1).args.source.batch,1);
  await n.csMono.onclick();await app.publish();
  assert.equal(app.calls.at(-1).args.page,0);assert.equal(app.calls.at(-1).args.source.batch,1);
  assert.equal(app.calls.at(-1).args.mono,true);
});
