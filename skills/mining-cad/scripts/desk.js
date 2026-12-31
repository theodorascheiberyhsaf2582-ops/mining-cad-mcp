/* Mining CAD workbench. */
(async () => {
'use strict';
const $=id=>document.getElementById(id);
// The desktop host uses NavigateToString. Restore static styles before
// creating a camera or reading layout. Standalone pages keep inline CSS.
const sheet=$('desktopCSS');
if(sheet){
  try{
    const stream=new Blob([Uint8Array.from(atob(sheet.textContent),c=>c.charCodeAt(0))]).stream();
    const css=await new Response(stream.pipeThrough(new DecompressionStream('gzip'))).json();
    const tags=['cadStyle','deskBase','deskShelf','deskWind'].map($);
    for(const id of ['yxShell','overlayShell','cadSkin'])tags.push($(id).content.querySelector('style'));
    if(!Array.isArray(css)||css.length!==tags.length||css.some(x=>!x||typeof x!=='string')||
       tags.some(el=>el?.tagName!=='STYLE'||el.textContent))throw Error();
    tags.forEach((el,i)=>{el.textContent=css[i];});
    sheet.remove();
  }catch{
    document.documentElement.dataset.ready='error';
    document.body.textContent='无法读取工作台样式，请核对本机安装文件与 WebView2 运行库。';
    return;
  }finally{$('deskWait')?.remove();}
}
const {View,station,nearest,profile,tint,paint,number,flow}=window.MineView;
const on=(node,event,fn)=>node.addEventListener(event,fn);
const esc=s=>String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
const icons={
  moon:'M20.7 14.1A9 9 0 0 1 9.9 3.3a9 9 0 1 0 10.8 10.8Z',
  lock:'M7 11V8a5 5 0 0 1 10 0v3M5 11h14v10H5zM12 15v2',
  unlock:'M7 11V8a5 5 0 0 1 10-2M5 11h14v10H5zM12 15v2',
  pin:'M8 3h8m-7 0v6l-3 3v2h12v-2l-3-3V3m-3 11v7',
  eye:'M2 12C7 3 17 3 22 12 17 21 7 21 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  hide:'M3 3l18 18M10 6Q17 5 22 12l-3 4M6 7 2 12Q9 20 16 18M10 10l4 4',
  ruler:'M3 15 15 3l6 6L9 21ZM6 12l3 3m0-6 2 2m1-5 3 3',
  mark:'M4 8V5h16v3M12 5v14M8 19h8',
  move:'M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3',
  paint:'M12 3a9 9 0 1 0 0 18h2a2 2 0 0 0 1-3.7 2 2 0 0 1 1-3.7h2A3 3 0 0 0 21 10c0-4-4-7-9-7zM7 12h.01M9 8h.01M14 7h.01M17 10h.01',
  adjust:'M3 6h9m4 0h5M3 12h4m4 0h10M3 18h12m4 0h2M12 4h4v4h-4zM7 10h4v4H7zM15 16h4v4h-4z',
 cube:'M12 2 3 7v10l9 5 9-5V7ZM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',
 road:'m7 3-5 18M17 3l5 18M12 3v3m0 4v4m0 4v3',sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0ZM12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM9 9a3 3 0 1 1 4.5 2.6C12 12.4 12 13 12 14m0 3h.01',
 folder:'M3 5a1 1 0 0 1 1-1h5l3 3h8a1 1 0 0 1 1 1v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2ZM3 10h18',
 down:'m6 9 6 6 6-6',left:'m15 6-6 6 6 6',right:'m9 6 6 6-6 6',plus:'M12 5v14M5 12h14',minus:'M5 12h14',x:'M6 6l12 12M18 6 6 18',
 more:'M4 12a1 1 0 1 0 2 0 1 1 0 1 0-2 0m7 0a1 1 0 1 0 2 0 1 1 0 1 0-2 0m7 0a1 1 0 1 0 2 0 1 1 0 1 0-2 0',
 fit:'M9 3H3v6m12-6h6v6M3 15v6h6m12-6v6h-6M9 9h6v6H9z',
 aim:'M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0ZM12 1v4m0 14v4M1 12h4m14 0h4M14 12a2 2 0 1 0-4 0 2 2 0 1 0 4 0',
 max:'M9 3H3v6m12-6h6v6M3 15v6h6m12-6v6h-6M3 3l6 6m12-6-6 6M3 21l6-6m12 6-6-6',
 chart:'M3 4v16h18M6 15l4-6 4 4 6-9',layers:'m12 3 10 5-10 5L2 8ZM2 12l10 5 10-5M2 16l10 5 10-5',
 history:'M3 11a9 9 0 1 1 2 7M3 4v7h7m2-4v6l4 2',sync:'M20 6v6h-6M4 18v-6h6M4.5 8A8 8 0 0 1 20 12M4 12a8 8 0 0 0 15.5 4',
 pause:'M8 5v14m8-14v14',play:'m6 4 13 8-13 8Z',search:'M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0ZM16 16l5 5',
 check:'m4 12 5 5L20 6',book:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',pen:'m4 15-1 6 6-1L21 8l-5-5ZM13 6l5 5',
 path:'M7 6h10a4 4 0 1 1 0 8H7a3 3 0 1 0 0 6h11M7 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
 doc:'M5 3h10l4 4v14H5ZM14 3v6h5M9 13h6m-6 4h5',
 copy:'M8 8h12v13H8zM4 16V3h12',wind:'M3 8h11a3 3 0 1 0-3-3M3 12h16a3 3 0 1 0-3-3M4 16h9a3 3 0 1 1-3 3',
};
const icon=k=>'<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+(icons[k]||icons.cube)+'"/></svg>';
const btn=(action,label,ico='',cls='',title='',props='')=>'<button type="button" data-do="'+action+'" class="'+cls+'" title="'+esc(title||label)+'" '+props+'>'+(ico?icon(ico):'')+label+'</button>';
const ic=(a,i,title,cls='')=>btn(a,'',i,'icon '+cls,title),tag=(s,c='')=>'<span class="tag '+c+'">'+esc(s)+'</span>';
const row=(k,v)=>'<div class="row"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>';
const sw=color=>'<span class="sw" style="background:'+color+'"></span>';
const option=(value,text,sel=false)=>'<option value="'+esc(value)+'" '+(sel?'selected':'')+'>'+esc(text)+'</option>';
const block=(title,body,cls='')=>'<div class="block '+cls+'">'+(title?'<div class="subhead">'+title+'</div>':'')+body+'</div>';
const heading=(title,tail='')=>'<div class="heading"><strong>'+esc(title)+'</strong><span class="spacer"></span>'+tail+'</div>';
const note=(text,kind='note')=>'<div class="'+kind+'">'+esc(text)+'</div>';
const field=(label,html)=>'<label class="field"><small>'+esc(label)+'</small>'+html+'</label>';
const txt=(id,placeholder,max=80)=>'<input id="'+id+'" maxlength="'+max+'" placeholder="'+esc(placeholder)+'" autocomplete="off">';
const count=n=>Number.isFinite(n)?n.toLocaleString('zh-CN'):'—';
const short=h=>String(h||'').slice(0,12);
const val=v=>Array.isArray(v)?v.map(x=>number(x,3)).join(' / '):typeof v==='number'?String(Number(v.toFixed(6))):String(v);
for(const el of document.querySelectorAll('i[data-i]'))el.innerHTML=icon(el.dataset.i);
const names={'3dmine':'3DMine 工程',strings:'3DMine 点线',solidcraft:'SolidCraft',ventsim:'Ventsim',open:'建模',desk:'工作台',merge:'合并',reset:'恢复副本',restore:'取回版本',fork:'另建方案'};
const phase={review:'待确认附加改动',paused:'监听关闭',watching:'保存监听中',settling:'等待保存完成',writing:'正在建立新版本',failed:'监听暂停处理',blocked:'保存内容待核对',conflict:'字段冲突',no_change:'未检测到参数变化',interrupted:'交接中断',ready:'已核对'};
const snapshot=JSON.parse($('snapshot').textContent);
$('snapshot').remove();
// An embedded browser may expose chrome.webview without the desktop message handler.
// MiningDesk only accepts messages from its own top-level about:blank document.
const child=!snapshot&&parent!==window;
const side=!snapshot&&!child&&location.protocol==='http:'&&location.hostname==='127.0.0.1'&&
  typeof window.MiningPanel?.connect==='function'&&typeof window.MiningPanel?.call==='function'
  ?window.MiningPanel:null;
const native=!snapshot&&!child&&!side&&location.href==='about:blank'&&!!window.chrome?.webview;
let hostContext={},target=null,hostOrigin='',canExpand=false;
let appReady=false,busy=false,toastTimer,seq=0;
const queue=new Map();
function finish(id,ok,value){
  if(!queue.has(id))return;
  const item=queue.get(id);clearTimeout(item.timer);queue.delete(id);
  if(ok)item.resolve(value);else item.reject(Error(String(value||'工作台请求未完成。')));
}
function send(obj){parent.postMessage(obj,hostOrigin&&hostOrigin!=='null'?hostOrigin:'*');}
function notify(method,params){if(child)send({jsonrpc:'2.0',method,params});}
function rpc(method,params,timeout=120000){
  return new Promise((resolve,reject)=>{
    const id=++seq;
    const timer=setTimeout(()=>finish(id,false,'等待工作台服务超时。请刷新确认版本后再试。'),timeout);
    queue.set(id,{resolve,reject,timer});
    if(native)window.chrome.webview.postMessage({id,action:method,args:params});
    else if(child)send({jsonrpc:'2.0',id,method,params});
    else finish(id,false,'此界面需要从桌面程序或 GPT 工作台打开。');
  });
}
async function transport(action,args={}){
  if(side)return side.call(action,args);
  if(native)return await rpc(action,args,600000);
  if(!child)throw Error('此视图仅供本地浏览。');
  const result=await rpc('tools/call',{name:'mining_desk_request',arguments:{action,body:JSON.stringify(args)}});
  const text=result?.content?.find(x=>x.type==='text')?.text;
  if(result?.isError)throw Error(text||'请求被拒绝。');
  if(result?._meta?.desk!==undefined)return result._meta.desk;
  if(result?.structuredContent)return result.structuredContent;
  try{return JSON.parse(text);}catch{throw Error('宿主未转交工作台数据。请重新加载 MCP 连接。');}
}
async function call(action,args={}){
  const vector=action==='export'&&args?.kind==='cad_sheet'&&args.task==='preview'&&args.vectors===true;
  if((!child&&!side)||(!vector&&!['case_data','project_model','project_scene'].includes(action)&&!(action==='desk_nav'&&args?.stage_preview)))return transport(action,args);
  let part=await transport('project_transfer',{action,body:args});
  const {key,bytes}=part;
  if(!Number.isSafeInteger(bytes)||bytes<1||bytes>132*1024*1024)throw Error('模型尺寸无效。');
  const buffer=new Uint8Array(bytes);
  for(let offset=0;offset<bytes;){
    if(offset)part=await transport('project_transfer',{key,offset});
    const piece=b64(part.base64);
    if(part.key!==key||part.bytes!==bytes||part.offset!==offset||!piece.length||offset+piece.length>bytes)
      throw Error('项目数据已变动，请刷新。');
    buffer.set(piece,offset);offset+=piece.length;
    if(busy)$('task').textContent=(vector?'载入矢量图纸　':'载入项目模型　')+Math.round(100*offset/bytes)+'%';
  }
  if(globalThis.crypto?.subtle){
    const sum=new Uint8Array(await crypto.subtle.digest('SHA-256',buffer));
    if(Array.from(sum,x=>x.toString(16).padStart(2,'0')).join('')!==key)throw Error('项目数据校验失败。');
  }
  return new Response(new Blob([buffer]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
}
if(!snapshot&&(native||child||side))window.MiningCaseData=()=>call('case_data');

let themeChange=0, savingTheme=false, localTheme='';
function setTheme(dark){
  const button=document.querySelector('[data-do=theme]');
  button.title=dark?'切换为浅色主题':'切换为深色主题';
  button.setAttribute('aria-label',button.title);
  button.innerHTML=icon(dark?'sun':'moon');
  document.documentElement.classList.toggle('dark',dark);
  if(currentRoad)drawProfile();
}
function syncTheme(data,seq){
  if(!data.theme||savingTheme||seq!==themeChange||localTheme===data.workspace_id)return;
  if(document.documentElement.classList.contains('dark')!==(data.theme==='dark'))setTheme(data.theme==='dark');
}
async function toggleTheme(){
  userTheme=true;
  const dark=!document.documentElement.classList.contains('dark');
  setTheme(dark);
  if(!hub||!home.workspace_id)return;
  const seq=++themeChange, workspace_id=home.workspace_id, theme=dark?'dark':'light';
  savingTheme=true;
  try{
    await call('desk_nav',{theme,workspace_id});
    if(seq===themeChange&&workspace_id===home.workspace_id){localTheme='';home.theme=theme;}
  }catch{
    if(seq===themeChange&&workspace_id===home.workspace_id){
      localTheme=workspace_id;toast('主题仅在此窗口生效，未能保存到本机。',true);
    }
  }finally{if(seq===themeChange)savingTheme=false;}
}
function context(ctx){
  hostContext={...hostContext,...ctx};
  if(hostContext.theme&&!userTheme&&!hub)setTheme(hostContext.theme==='dark');
  canExpand=(hostContext.availableDisplayModes||[]).includes('fullscreen');
  $('expand').hidden=!canExpand;
}
let caseRequested=!!document.body.dataset.yunxiu||(!snapshot&&!child&&location.hash==='#yunxiu');
let initialAxis=null,reportRequested=null;
function windLesson(axis=6){
  if(snapshot||draft)return;
  if(dualTeaching()){toast('请在“教学项目”里选择青峰露天矿或云岫铜矿。');return;}
  modal('林溪 · 增阻与加宽','<div class="lxw" id="windPanel"></div>',
    btn('rep-home','报告建模','doc','framed')+btn('classroom','练习中心','','framed')+btn('close','关闭','','primary'));
  $('dialog').classList.add('lw-wide');
  window.LinxiWind($('windPanel'),axis);
}
let studyRequested=null;
function applyTarget(t){
  if($('rt').open){toast('退出即时联动后再切换项目。',true);return;}
  if(t?.example==='linxi_air'&&!snapshot){
    if(!appReady){studyRequested=t;return;}
    if(busy){target=t;return;}
    if(!$('yxCase')?.open&&!$('dialog').open&&!draft)windLesson(t.airway_id);
    return;
  }
  if(t?.project&&!snapshot){
    if(!appReady){reportRequested=t;return;}
    if(busy){target=t;return;}
    if($('dialog').open||$('yxCase')?.open||draft)return;
    run('复查报告成果',()=>studies.showProject(t));return;
  }
  if(t?.example==='yunxiu'){
    const axis=Number.isInteger(t.airway_id)&&t.airway_id>=1&&t.airway_id<=238?t.airway_id:null;
    if(!appReady){caseRequested=true;initialAxis=axis;return;}
    if(busy){target=t;return;}
    if(draft){toast('请先完成当前编辑，再打开云岫全矿。',true);return;}
    if(!$('yxCase')?.open&&!$('dialog').open&&!busy)(hub?hub.choose('云岫铜矿','full',axis):window.MiningShowcase(null,axis)).catch(fail);
    return;
  }
  if(!t?.session&&!t?.road)return;
  if((!hub||hub.mode()==='mine')&&!t.alignment&&!t.follow_revision&&!t.live_revision&&t.session&&t.session===session?.session&&kind==='mine'&&(!t.airway_id||t.airway_id===selected))return;
  if((!hub||hub.mode()==='road')&&t.road&&t.road===roadItem?.name&&kind==='road')return;
  if(appReady&&(draft||$('dialog').open||(!hub&&$('yxCase')?.open))){toast('请先完成当前输入，再切换项目。',true);return;}
  target=t;
  if(appReady&&!busy)run('正在切换项目',()=>loadHome(t));
}
if(native)on(window.chrome.webview,'message',e=>{
  const r=e.data;if(r&&Number.isInteger(r.id))finish(r.id,r.ok,r.ok?r.data:r.error);
});
if(child)on(window,'message',e=>{
  if(e.source!==parent||hostOrigin&&e.origin!==hostOrigin)return;
  const m=e.data;if(m?.jsonrpc!=='2.0')return;
  if('id' in m&&('result' in m||'error' in m)){
    if(!hostOrigin&&queue.has(m.id))hostOrigin=e.origin;
    finish(m.id,!m.error,m.error?m.error.message:m.result);return;
  }
  // A pinned alignment is opened from the verified tool result, never from partial input.
  if(m.method==='ui/notifications/tool-input'&&!m.params?.arguments?.alignment&&!m.params?.arguments?.follow_revision&&!m.params?.arguments?.live_revision)applyTarget(m.params?.arguments);
  if(m.method==='ui/notifications/tool-result')applyTarget(m.params?.structuredContent||m.params?.result?.structuredContent);
  if(m.method==='ui/notifications/host-context-changed')context(m.params||{});
  if(m.method==='ui/resource-teardown'){
    if(session?.monitor?.enabled)call('watch',{session:session.session,enabled:false}).catch(()=>{});
    send({jsonrpc:'2.0',id:m.id,result:{}});appReady=false;
  }
});
let connectionIndex,directOnly=false;
let userTheme=false,home={},kind='mine',session=null,model=null,selected=11,query='',draft=false;
let currentRoad=null,roadItem=null,index=0,track=false,polling=false,latest=null,pinBatch=null,editBaseline=null;
let roadCache=null;
const examples=window.MineExamples({$,btn,esc,field,note,txt,option,pathRow,modal,close,call,run,toast,
  state:()=>({session,busy,draft,ready:appReady}),
  activate:(data,id)=>{
    home.sessions=[data,...home.sessions.filter(x=>x.session!==data.session)];
    showState(data);
    if(id!==null){selectSegment(id);view.focus();}
  },
  refreshCatalog:async()=>{home=await call('home');if(model||currentRoad)bar();return home;}});
if(!snapshot&&(native||child||side))window.MiningCaseEdit=arg=>$('rt')?.open?'请先退出即时联动，再创建新方案。':examples.start(arg);
const plans=window.MinePlans({$,btn,esc,field,note,txt,option,pathRow,modal,close,call,run,commit,toast,
  state:()=>({session,kind,latest,model,selected,native,home}),guardGeometry:verifyGeometry,history,coords,coordChanges,captureChanges,draftGuard,
  opened:async (data,id)=>{
    try{home=await call('home');}catch{home.sessions=[data,...home.sessions.filter(s=>s.session!==data.session)];}
    showState(data);
    if(id!=null&&model.segments.some(s=>s.airway_id===id)){selectSegment(id);view.focus();}
  }});
// Following an edition is read-only. Only the same explicit consent dialog as the main view starts a watcher.
if(!snapshot&&(native||child||side))window.MiningCaseWatch=async(entry,oldState)=>{
  if(draft||busy||kind!=='mine'||!appReady||!$('yxCase')?.open||$('dialog').open||
     session?.session!==entry.session||session?.source_sha256!==entry.source||
     MineLive.watcher(session)!==oldState||oldState==='elsewhere')throw Error('请在当前方案复核监听状态。');
  if(oldState==='here'){
    await run('暂停监听',()=>monitor(false));
    return;
  }
  if(!MineLive.inspect(entry,session).same)throw Error('显示版本或副本已变化，先返回工作台核对。');
  watchDialog();
};
// Re-read before jumping from the scene to a route editor. Never edit the displayed mesh directly.
if(!snapshot&&(native||child||side))window.MiningCaseReturn=async(entry,id,edit,isCurrent)=>{
  const before=session,available=()=>!draft&&!busy&&kind==='mine'&&appReady&&
    session?.session===before?.session&&$('yxCase')?.open&&!$('dialog').open&&isCurrent();
  if(!available()||!MineLive.inspect(entry,session).same)throw Error('显示的版本已变化，请恢复跟随后再定位。');
  const data=await call('state',{session:before.session,verify:true,include:true,inspect:true});
  if(!available())return;
  const line=data.model?.segments?.find(s=>s.airway_id===id);
  const old=entry.rows.find(x=>x.id===id);
  if(!MineLive.inspect(entry,data).same||!MineLive.inspect(entry,session).same||!line||!old||
     line.start_node!==old.from||line.end_node!==old.to)throw Error('副本或版号已变化。请先核对保存。');
  if(edit==='f5'){
    if(!entry.canTest||!mayTest())throw Error('本版没有可用的通风初值文件。');
    showState(data,true);selectSegment(id);
    return f5.handle(null,'f5-start');
  }
  $('yxCase').close();
  showState(data,true);selectSegment(id);view.focus();
  if(edit)plans.handle(null,'routeOpen');
};
const classroom=window.MineClassroom({$,btn,esc,field,note,txt,option,pathRow,modal,call,run,native,tag});
const openSession=async name=>{await loadHome({session:name});close();view.fit();};
const f5=window.MineF5({$,btn,note,field,esc,txt,tag,option,modal,close,run,call,
  state:()=>({session,latest,selected}),guard:draftGuard,native,number,pathRow,open:async name=>{
    await openSession(name);
    if($('yxCase')?.open)window.MiningCaseTick?.(session);
  },toast});
const air=window.MineAir({$,btn,esc,field,note,txt,tag,modal,close,call,run,native,number,pathRow,
  guard:draftGuard,state:()=>({session,latest}),home:()=>home,open:openSession});
const studies=window.MineStudies({$,btn,esc,field,note,option,pathRow,modal,call,run,native,tag,
  project:()=>hub?.current(),printSheet:data=>cadSheets?.openReport(data),completed:r=>hub?.built(r),home:()=>home,guard:draftGuard,fail,open:async(name,addAir=false,data)=>{await openSession(name);if(data)hub?.afterOpen(data);if(addAir)await air.start();}});
const view=new View($('render'),(id,extend)=>{
  if(busy||$('dialog').open)return;
  if(extend&&!draft&&kind==='mine'&&view.cad)return view.cad.extend('v'+id);
  if(kind==='mine')selectSegment(id);else setStation(id);
});
view.onShade=shadeBar;
function frameViewHere(frame){
  if(frame==='all')view.fit();else view.focus();
  if(kind==='road'&&currentRoad)hub?.selectionChanged(frame);
}
view.canvas.addEventListener('dblclick',()=>{
  if(!busy&&kind==='road'&&currentRoad&&!view.meter?.picking())hub?.selectionChanged('station');
});
// A pointer trace is transient. It cannot select, scroll a list, write a draft
// or change the camera. The keyboard can also trace a row before choosing it.
function pointerTrace(){
  const canvas=view.canvas;
  let queued=0,tag=null;
  const ready=()=>kind==='mine'&&!!model&&!draft&&!busy&&!view.drag.size&&!view.meter?.picking()&&
     !$('app').classList.contains('inspecting')&&!document.querySelector('dialog[open]')&&canvas.clientWidth>0;
  function clear(){
    if(queued){cancelAnimationFrame(queued);queued=0;}
    if(!view.pointed)return;
    if(tag)delete tag.dataset.pointed;
    tag=view.pointed=null;delete canvas.dataset.target;
    view.draw();
  }
  function set(id,count=1){
    if(!id||view.shade?.muted?.has('v'+id))return clear();
    if(view.pointed?.id===id&&view.pointed.count===count)return;
    clear();
    view.pointed={id,count};
    canvas.dataset.target=String(id);
    tag=$('segments')?.querySelector('[data-segment="'+id+'"]');
    if(tag)tag.dataset.pointed='true';
    view.draw();
  }
  on(canvas,'pointermove',e=>{
    if(e.pointerType==='touch'||e.buttons||view.drag.size)return clear();
    if(queued)cancelAnimationFrame(queued);
    queued=requestAnimationFrame(()=>{
      queued=0;
      if(!ready())return clear();
      const box=canvas.getBoundingClientRect();
      const x=(e.clientX-box.left)*view.w/box.width,y=(e.clientY-box.top)*view.h/box.height;
      const [id]=view.targets(x,y);
      set(id,id?view.targets(x,y,true).length:0);
    });
  });
  for(const root of [$('tree'),$('detail')]){
    const point=e=>{
      const btn=e.target.closest('[data-segment],[data-neighbor]');
      if(!btn||e.pointerType==='touch'||e.buttons||!ready()||view.cad?.guard?.())return clear();
      const id=Number(btn.dataset.segment||btn.dataset.neighbor);
      const row=model.segments.find(s=>s.airway_id===id);
      if(row&&view.pickable(row))set(id);else clear();
    };
    on(root,'pointerover',point);on(root,'focusin',point);
    on(root,'focusout',clear);
    root.addEventListener('scroll',clear,true);
  }
  for(const elem of [canvas,$('tree'),$('detail')]){
    on(elem,'pointerleave',clear);on(elem,'pointercancel',clear);
  }
  for(const type of ['pointerdown','wheel','keydown'])document.addEventListener(type,clear,true);
  on(window,'blur',clear);on(window,'resize',clear);
  return clear;
}
const unpoint=pointerTrace();

window.MineCAD.configure(!snapshot&&(native||child||side)?appearance=>window.MineCAD.requestStyles(call,appearance):null,()=>home?.workspace_id||'',styleIndicator);
// A model may no longer have a canvas after the user switches projects.
// Only explicit saves are sent, each with that model's original revision.
function styleIndicator(){
  const drafts=window.MineCAD.pendingStyles(),n=drafts.length,b=$('cadPending');
  b.hidden=!n;
  b.querySelector('b').textContent=String(n);
  b.title=n+' 份外观尚未保存，查看改动';
  b.setAttribute('aria-label',b.title);
  b.classList.toggle('attention',drafts.some(store=>store.status().conflict));
}
function styleReview(){
  const rows=window.MineCAD.pendingStyles();
  if(!rows.length||$('dialog').open)return;
  modal('待保存的外观',
    '<div class="cp-tip">外观保存在本机，不修改模型。关闭工作台会丢失未保存的设置。</div>'+
    '<div id="cadReview"></div><span id="cadReviewState" role="status"></span>',
    btn('close','关闭','','framed','','id="cadDone"')+'<button type="button" id="cadSaveAll" class="primary">全部保存</button>');
  const container=$('cadReview'),all=$('cadSaveAll'),dialog=$('dialog');
  const pageSize=20,formats=rows.map(()=>({page:0,open:rows.length===1}));
  const value=t=>/^#[a-f0-9]{6}$/i.test(t)?'<i style="background:'+t+'" aria-hidden="true"></i>'+esc(t):esc(t);
  const line=x=>'<span class="cp-prop"><span>'+esc(x.title)+'</span><s>'+value(x.was)+'</s><span aria-hidden="true">→</span><strong>'+value(x.now)+'</strong></span>';
  const action=(k,t,c='',other='')=>'<button type="button" class="'+c+'" data-cp="'+k+'" '+other+'>'+t+'</button>';
  function box(store,i){
    const s=store.status(),{title,changes,difference:d}=store.review(),f=formats[i];
    const count=changes.length,pages=Math.ceil(count/pageSize);
    f.page=Math.max(0,Math.min(pages-1,f.page));
    const a=f.page*pageSize,b=Math.min(a+pageSize,count);
    const changed=d?'需要选择':s.waiting?'正在保存':count?count+' 个对象':'';
    const tip=s.invalid||d?'<div class="cp-warning">'+esc(s.message)+'</div>':
      s.message&&count&&!s.waiting?'<div class="cp-result">'+esc(s.message)+'</div>':'';
    const mark=!s.waiting&&!d&&!count?'<span class="cp-ok">'+icon('check')+(s.message==='已保存到本机'?'已保存':'与本机一致')+'</span>':
      d?'':!s.loaded&&!s.waiting?action('recheck','重新核对','framed'):
        action('save',s.waiting?'处理中…':'保存','framed',s.waiting?'disabled':'');
    const diff=d?'<div class="cp-choice"><b>'+esc(d.name)+' · '+esc(d.field)+'</b><span>原设置 '+esc(d.was)+
      '　'+s.position+' / '+s.count+'</span><div>'+action('mine','保留本窗口 '+value(d.mine),'framed')+
      action('theirs','采用已存 '+value(d.theirs),'framed')+'</div></div>':'';
    const pager=pages<2?'':'<div class="cp-pages">'+action('prev','上一页','framed',!a?'disabled':'')+
      '<span>'+(a+1)+' – '+b+' / '+count+'</span>'+action('next','下一页','framed',b===count?'disabled':'')+'</div>';
    const list=count?'<details'+(f.open?' open':'')+'><summary>查看改动</summary><div class="cp-items">'+
      changes.slice(a,b).map(row=>'<div><b>'+esc(row.name)+'</b>'+row.values.map(line).join('')+'</div>').join('')+'</div>'+pager+'</details>':'';
    return '<section class="cp-entry" data-index="'+i+'"><div class="cp-name"><div><b>'+esc(title)+
      '</b>'+(changed?'<small>'+changed+'</small>':'')+'</div>'+mark+'</div>'+tip+diff+list+'</section>';
  }
  function paint(){
    if(!dialog.open||!container.isConnected)return;
    const active=document.activeElement,ix=active.closest('.cp-entry')?.dataset.index,cmd=active.dataset.cp;
    for(const el of container.querySelectorAll('.cp-entry details'))formats[el.closest('.cp-entry').dataset.index].open=el.open;
    const states=rows.map(row=>row.status()),left=states.filter(s=>s.dirty||s.conflict).length;
    all.hidden=left<2;
    $('cadDone').textContent=left?'关闭':'完成';
    $('cadDone').title=$('cadDone').textContent;
    $('cadDone').className=left?'framed':'primary';
    all.disabled=states.some(s=>s.conflict||s.waiting||!s.loaded);
    all.textContent='全部保存（'+left+'）';
    container.innerHTML=rows.map(box).join('');
    $('cadReviewState').textContent=left?'还有 '+left+' 份外观尚未保存':'已全部与本机设置一致';
    if(active===all&&all.hidden)$('cadDone').focus({preventScroll:true});
    if(ix!==undefined&&cmd){
      const entry=container.children[ix];
      (entry.querySelector('[data-cp="'+cmd+'"]:not(:disabled)')||entry.querySelector('button:not(:disabled)')||
        $('dactions').querySelector('button')).focus({preventScroll:true});
    }
  }
  async function save(stores){
    if(busy)return;
    await run('保存外观',async()=>{
      for(const store of stores){
        if(!window.MineCAD.pendingStyles().includes(store)||store.blocked())continue;
        await store.transfer(true);
      }
    });
    paint();
  }
  all.onclick=()=>save(rows);
  on(container,'click',e=>{
    const button=e.target.closest('button[data-cp]');
    if(!button||button.disabled||busy)return;
    const item=button.closest('.cp-entry'),i=+item.dataset.index,k=button.dataset.cp;
    if(k==='save')return save([rows[i]]);
    if(k==='recheck')return rows[i].recheck();
    if(k==='mine'||k==='theirs')rows[i].choose(k==='mine');
    if(k==='prev'||k==='next')formats[i].page+=k==='next'?1:-1;
    paint();
    if(k==='prev'||k==='next')container.children[i].querySelector('summary').scrollIntoView({block:'nearest'});
  });
  const refresh=()=>{if(!busy)paint();};
  for(const store of rows)store.listeners.add(refresh);
  dialog.addEventListener('close',()=>{for(const store of rows)store.listeners.delete(refresh);},{once:true});
  paint();
}
function stackStatus(ids){
  const b=$('cadStackButton');
  if(!b||kind!=='mine')return;
  const k=ids.join(',');
  if(b.dataset.ids===k)return;
  b.dataset.ids=k;b.hidden=ids.length<2;
  if(!b.hidden){
    b.querySelector('span').textContent='投影重叠 · '+ids.length+' 段';
    b.setAttribute('aria-label',b.querySelector('span').textContent+'，按标高选择巷道');
  }
}
view.onStack=stackStatus;
function airwayMenu(ids,x,y){
  if(busy||kind!=='mine'||!model||!view.cad||$('dialog').open||$('rt').open||hub&&!hub.main())return;
  if(draft||mover.current()){toast('编辑中的巷道保持不变。请先完成当前输入。');return;}
  const a=view.cad,source=model,owner=session,dialog=$('dialog');
  const valid=()=>a===view.cad&&model===source&&session===owner&&kind==='mine'&&!draft&&!busy;
  const location=s=>{
    const lo=Math.min(s.start_m[2],s.end_m[2]),hi=Math.max(s.start_m[2],s.end_m[2]);
    return '标高 '+number(lo,2)+(hi-lo<.005?'':' ～ '+number(hi,2))+' m';
  };
  const set=new Set(ids);
  const rows=source.segments.filter(s=>set.has(s.airway_id)&&!a.excluded('v'+s.airway_id));
  if(!rows.length)return;
  if($('cadInspector')?.querySelector('[data-cad]')?.shadowRoot?.querySelector('.choosing'))return;
  const button=(name,label,i,reason='',tail='')=>'<button type="button" data-quick="'+name+'" title="'+
    esc(reason||label)+'"'+(reason?' disabled':'')+'>'+icon(i)+'<span>'+esc(label)+'</span>'+tail+'</button>';
  modal('巷道快捷操作','<div id="cadContext"></div>');
  const box=$('cadContext');
  function place(){
    const r=dialog.getBoundingClientRect(),w=innerWidth,h=innerHeight,b=7;
    dialog.style.setProperty('--quick-x',Math.round(Math.max(b,Math.min(w-r.width-b,x+r.width+b>w?x-r.width-3:x+3)))+'px');
    dialog.style.setProperty('--quick-y',Math.round(Math.max(b,Math.min(h-r.height-b,y)))+'px');
    dialog.scrollTop=0;
    box.querySelector('button:enabled')?.focus({preventScroll:true});
  }
  function actions(s){
    const id=s.airway_id,k='v'+id,locked=a.locked(k),hidden=a.hidden(k),isolated=a.isolated();
    const off=a.guard()||'',outside=s.role==='external';
    const blocked=off||(hidden?'请先恢复显示':locked?'这段巷道已锁定':'');
    const reason=blocked||model.section_warning||(outside?'外部边界不能移动':snapshot?'离线快照仅供查看':
      !session||session.state!=='clean'||session.pending?.length||latest?'请先核对最新版本及工作副本':'');
    const title=window.MineView.airwayName(s,true);
    $('dialogTitle').textContent=title;
    const detail=window.MineView.airwaySubtitle(s);
    const restore=a.rows.filter(r=>a.masked(r.key)).length;
    box.innerHTML='<div class="cq-description">'+(detail?'<b>'+esc(detail)+'</b>':'')+
      '<span>'+esc([s.start_node+' → '+s.end_node,number(s.length_m,3)+' m'].join('　'))+'</span></div>'+
      button('focus','定位并放大','aim',hidden?'请先恢复显示':'')+
      (!outside?button('measure','测量两端距离','ruler',blocked||(!canPick(s)?'请先显示巷道体或轴线':'')):'')+
      button('style','编辑外观','paint','',sw(a.tint(k)))+
      (!snapshot&&!outside?button('move','移动这段巷道','move',reason):'')+
      '<hr>'+button('isolate',isolated?'退出隔离':'只看这段巷道','cube',isolated?'':off||(hidden?'请先恢复显示':''))+
      button('visible',a.masked(k)?'显示巷道':'隐藏巷道',a.masked(k)?'eye':'hide',off||(isolated?'请先退出隔离':''))+
      button('lock',locked?'解锁巷道':'锁定巷道',locked?'unlock':'lock',off)+
      (restore?button('show','恢复本范围隐藏项','layers',off,'<small>'+restore+'</small>'):'')+
      (rows.length>1?'<hr>'+button('back','返回重叠巷道','left'):'');
    box.onclick=e=>{
      const b=e.target.closest('[data-quick]');if(!b||b.disabled)return;
      const op=b.dataset.quick;
      try{
        if(!valid()||a.excluded(k))throw Error('巷道已变化，请重新选择。');
        if(op==='back'){list();return;}
        close();
        if(op==='measure')return measureDialog(id);
        if(op==='style'){selectSegment(id);a.open(k);return;}
        if(a.guard())throw Error(a.guard());
        if(op==='focus'||op==='move'||op==='isolate'&&!a.isolated()){
          if(a.hidden(k))throw Error('巷道已隐藏，请先恢复显示。');
          selectSegment(id);
          if(selected!==id)return;
          if(op==='focus'){view.focus();$('viewport').focus({preventScroll:true});return;}
          if(op==='move'){mover.start();return;}
        }
        if(!a.quick(k,op))throw Error('操作范围已变化，请重新选择。');
        if(op==='isolate'||op==='show')view.fit();
      }catch(error){close();fail(error);}
    };
    place();
  }
  function list(){
    $('dialogTitle').textContent='选择巷道 · '+rows.length+' 段';
    const z=s=>(s.start_m[2]+s.end_m[2])*.5;
    rows.sort((a,b)=>z(b)-z(a)||a.airway_id-b.airway_id);
    box.innerHTML='<p class="cq-description">按中点标高从高到低排列</p>'+rows.map((s,i)=>
      '<button type="button" data-candidate="'+i+'"'+(s.airway_id===selected?' aria-current="true"':'')+'>'+
      sw(view.shade?.colors.get('v'+s.airway_id)||a.tint('v'+s.airway_id))+
      '<span><b>'+esc(window.MineView.airwayName(s,true))+'</b><small>'+esc(location(s))+'</small></span></button>').join('');
    box.onclick=e=>{
      const el=e.target.closest('[data-candidate]');if(!el)return;
      if(!valid()){close();return;}
      actions(rows[Number(el.dataset.candidate)]);
    };
    place();
  }
  box.onkeydown=e=>{
    if(e.isComposing)return;
    if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close();return;}
    if(!['ArrowUp','ArrowDown','Home','End'].includes(e.key))return;
    e.preventDefault();e.stopPropagation();
    const buttons=[...box.querySelectorAll('button:enabled')],n=buttons.length,i=buttons.indexOf(document.activeElement);
    const j=e.key==='Home'?0:e.key==='End'?n-1:(i+(e.key==='ArrowDown'?1:-1)+n)%n;
    buttons[j]?.focus();
  };
  if(rows.length===1)actions(rows[0]);else list();
}
view.onContext=airwayMenu;
function menuByButton(el){
  const r=el.getBoundingClientRect();
  airwayMenu([Number(el.dataset.segment||selected)],r.right,r.top);
}
on($('tree'),'contextmenu',e=>{
  const el=e.target.closest('[data-segment]');
  if(!el)return;
  e.preventDefault();airwayMenu([Number(el.dataset.segment)],e.clientX,e.clientY);
});
on($('dialog'),'click',e=>{
  if(e.target!==$('dialog')||!$('cadContext')||!$('dialog').open)return;
  const r=e.target.getBoundingClientRect();
  if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close();
});
on($('dialog'),'contextmenu',e=>{if($('cadContext'))e.preventDefault();});
on(window,'resize',()=>{if($('cadContext')&&$('dialog').open)close();});
function canPick(s){return view.pickable(s);}
// Measurements are transient. Use original endpoint coordinates for numbers,
// and only project to the viewport for hit testing and drawing.
function measureDialog(target=null){
  if(kind!=='mine'||!model||busy||$('dialog').open)return;
  draftGuard();
  const blocked=view.cad?.guard();if(blocked)throw Error(blocked);
  const base=model,a=view.cad,bar=$('measureBadge');
  const allowed=()=>model===base&&kind==='mine'&&a===view.cad&&!draft&&!mover.current()&&!a?.guard();
  const eligible=()=>base.segments.filter(s=>s.role!=='external'&&canPick(s));
  const segments=eligible(),{nodes,conflicts}=window.MineMove.measureNodes(segments);
  if(nodes.size<2)throw Error('至少需要两个可见、未锁定且坐标一致的实体节点。请核对图层和标高范围。');
  const active=segments.find(s=>s.airway_id===(target??selected));
  if(target!=null&&!active)throw Error('这段巷道已发生变化，请重新选择。');
  const list=[...nodes.values()].sort((x,y)=>x.id.localeCompare(y.id,'zh-CN',{numeric:true}));
  const previous=target==null?view.meter?.pair():null;
  const pair=previous?previous.map(n=>nodes.get(n?.id)):[nodes.get(String(active?.start_node??'')),nodes.get(String(active?.end_node??''))];
  const description=n=>n.id+'　·　标高 '+number(n.point[2],3)+' m';
  const project=p=>view.at(p.map((v,i)=>v-view.origin[i]));
  const valid=()=>pair[0]&&pair[1]&&pair[0]!==pair[1];
  const measure=()=>window.MineMove.measurePair(pair[0].point,pair[1].point);
  const signed=v=>(v>=.0005?'+':'')+number(Math.abs(v)<.0005?0:v,3);
  const m=v=>number(v,3)+' m',names=['起点 A','终点 B'];
  let picking=-1;
  function edit(){
    if(!allowed())return stop();
    const select=i=>'<div class="mp-end"><label for="mp'+i+'"><b>'+('AB'[i])+'</b>'+names[i].slice(0,2)+'</label>'+
      '<select id="mp'+i+'">'+option('','选择节点',!pair[i])+list.map((n,k)=>option(k,description(n),pair[i]===n)).join('')+'</select>'+
      '<button type="button" class="framed" data-end="'+i+'" aria-label="在图上选'+names[i]+'">'+icon('aim')+'图上选</button>'+
      '<div id="mpPoint'+i+'"></div></div>';
    modal('节点量距','<div id="meterPanel">'+select(0)+select(1)+
      '<div id="mpResult" aria-live="polite"></div>'+
      note('按模型坐标计算两点直距，不沿巷道累加。仅列出可见、未锁定的实体巷道节点。'+
        (conflicts?' 已跳过 '+conflicts+' 个坐标冲突的节点。':''))+'</div>',
      '<button type="button" id="meterSwap" class="framed">'+icon('sync')+'互换起终点</button>'+btn('close','取消','','framed')+
      '<button type="button" id="meterView" class="primary">'+icon('aim')+'在图中查看</button>');
    function update(){
      for(const [i,n] of pair.entries()){
        $('mp'+i).value=n?String(list.indexOf(n)):'';
        $('mpPoint'+i).textContent=n?n.point.map((v,k)=>'ENZ'[k]+' '+number(v,3)).join('　'):'';
      }
      const stats=$('mpResult');
      $('meterView').disabled=!valid();
      $('meterSwap').disabled=!pair[0]&&!pair[1];
      if(!valid()){stats.textContent=pair[0]&&pair[1]?'起终点相同，请选择另一个节点。':'选好起点和终点后显示量距结果。';return;}
      const r=measure();
      const cell=(k,v)=>'<span><small>'+esc(k)+'</small><b>'+esc(v)+'</b></span>';
      stats.innerHTML='<div>'+cell('空间直距',m(r.distance))+cell('水平距',m(r.plan))+cell('高差 ΔZ',signed(r.rise)+' m')+'</div>'+
        '<small>从 A 到 B　ΔE '+signed(r.east)+' m　ΔN '+signed(r.north)+' m</small>';
    }
    const panel=$('meterPanel');
    panel.onchange=()=>{
      for(let i=0;i<2;i++){const k=$('mp'+i).value;pair[i]=k===''?undefined:list[+k];}
      update();
    };
    panel.onclick=e=>{
      const b=e.target.closest('[data-end]');if(!b)return;
      start(+b.dataset.end);
    };
    $('meterSwap').onclick=()=>{pair.reverse();update();};
    $('meterView').onclick=()=>{if(valid())start(-1);};
    update();
  }
  function stop(){
    if(view.meter!==tool)return;
    view.meter=null;bar.hidden=true;bar.replaceChildren();
    $('viewport').classList.remove('measuring');
    $('cadMeasure')?.setAttribute('aria-pressed','false');
    view.draw();
  }
  function frame(){
    if(view.meter!==tool||!valid()||picking>=0)return;
    const s=measure(),[a,b]=pair.map(n=>n.point);
    view.centre=a.map((v,i)=>((v-view.origin[i])+(b[i]-v)*.5));
    view.s=Math.min(3100,Math.min(view.w,view.h)*.60/Math.max(.1,s.distance));
    view.fitted=false;view.draw();
  }
  function start(index){
    if(!allowed())throw Error('模型已发生变化，请重新量距。');
    close();view.meter?.stop();view.cad?.close();
    view.meter=tool;picking=index;
    const prompt=picking>=0?'点选'+names[index]:'直距 '+m(measure().distance);
    const detail=picking>=0?'可拖动旋转，滚轮缩放':'高差 '+signed(measure().rise)+' m';
    const desc=picking>=0?'':pair[0].id+' → '+pair[1].id;
    bar.innerHTML=icon('ruler')+(desc?'<b title="'+esc(desc)+'">'+esc(desc)+'</b>':'')+'<strong>'+esc(prompt)+'</strong><span>'+esc(detail)+'</span>'+
      (desc?'<small hidden>投影重合</small>':'')+
      (picking<0?ic('measureFrame','aim','定位起终点'):'')+btn('measure','详情','','framed','查看节点与坐标（D）')+ic('measureExit','x','退出量距（Esc）');
    bar.hidden=false;
    $('cadMeasure')?.setAttribute('aria-pressed','true');
    $('viewport').classList.toggle('measuring',picking>=0);
    $('viewport').focus({preventScroll:true});
    if(matchMedia('(max-width:600px)').matches)$('viewport').scrollIntoView({block:'nearest'});
    const out=([x,y])=>x<36||x>view.w-55||y<62||y>view.h-(view.shade?102:64);
    if(picking<0&&pair.some(n=>out(project(n.point))))frame();
    else view.draw();
  }
  function accept(id){
    if(view.meter!==tool||!allowed()||picking<0||!nodes.has(id))return;
    pair[picking]=nodes.get(id);picking=-1;
    stop();edit();
  }
  function pick(x,y){
    if(picking<0)return false;
    if(busy||$('dialog').open||$('rt').open)return true;
    if(!allowed()){stop();return true;}
    const hits=window.MineMove.measureHits(nodes,project,x,y,12);
    if(!hits.length){toast('请点选青色圆点，或在详情中按编号选择。');return true;}
    if(hits.length===1){accept(hits[0]);return true;}
    modal('选择'+names[picking],note('附近有多个节点，按编号和标高选择。')+
      '<div id="meterHits">'+hits.map((k,i)=>'<button type="button" class="framed" data-hit="'+i+'">'+
        esc(description(nodes.get(k)))+icon('right')+'</button>').join('')+'</div>',btn('close','返回图中','','framed'));
    $('meterHits').onclick=e=>{
      const b=e.target.closest('[data-hit]');if(!b)return;
      accept(hits[+b.dataset.hit]);
    };
    return true;
  }
  function markers(){
    const pts=pair.map((n,i)=>n&&picking!==i?project(n.point):null);
    const overlap=pts[0]&&pts[1]&&Math.hypot(pts[0][0]-pts[1][0],pts[0][1]-pts[1][1])<23;
    return {pts,overlap};
  }
  function reserve(){
    const {pts,overlap}=markers();
    return pts.filter(Boolean).map(([x,y])=>overlap?[x-27,y-30,x+27,y+6]:[x-12,y-12,x+12,y+12]);
  }
  function draw(g){
    g.save();
    const circle=([x,y],r,ink)=>{
      g.beginPath();g.arc(x,y,r,0,Math.PI*2);g.fillStyle=ink;g.fill();
      g.strokeStyle='#071a27';g.lineWidth=r>=9?2.6:1.8;g.stroke();
    };
    if(picking>=0){
      for(const n of nodes.values())circle(project(n.point),4.4,'#69ebff');
    }
    const {pts,overlap}=markers();
    if(pts[0]&&pts[1]){
      const marker=bar.querySelector('small');
      if(marker&&marker.hidden===!!overlap)marker.hidden=!overlap;
      const [[x,y],[u,v]]=pts;
      g.beginPath();g.moveTo(x,y);g.lineTo(u,v);
      g.lineWidth=4;g.strokeStyle='#082531';g.stroke();g.setLineDash([7,4]);
      g.lineWidth=2.3;g.strokeStyle='#8df5ff';g.stroke();g.setLineDash([]);
    }
    g.textAlign='center';g.textBaseline='middle';g.font='700 12px "Segoe UI",sans-serif';
    for(const [i,p] of pts.entries()){
      if(!p)continue;
      const [x,y]=p,ink=i?'#c7c6ff':'#8df5ff';
      if(overlap){
        const dx=i?14:-14;
        g.beginPath();g.moveTo(x,y);g.lineTo(x+dx,y-17);g.strokeStyle=ink;g.lineWidth=2;g.stroke();
        circle(p,3,ink);circle([x+dx,y-17],10,ink);
        g.fillStyle='#092333';g.fillText('AB'[i],x+dx,y-17);
      }else{
        circle(p,10,ink);g.fillStyle='#092333';g.fillText('AB'[i],x,y);
      }
    }
    g.restore();
  }
  function recheck(){
    if(!allowed()||segments.some(s=>!canPick(s))||eligible().length!==segments.length)stop();
  }
  const tool={stop,frame,reserve,pair:()=>pair.slice(),pick,draw,recheck,picking:()=>picking>=0};
  edit();
}
function chooseAt(ids,projected=false){
  if(busy||kind!=='mine'||$('dialog').open)return;
  draftGuard();
  const problem=view.cad?.guard();
  if(problem)throw Error(problem);
  const target=new Set(ids);
  const list=model.segments.filter(s=>target.has(s.airway_id)&&!view.cad?.hidden('v'+s.airway_id));
  const height=r=>(r.start_m[2]+r.end_m[2])/2;
  list.sort((a,b)=>height(b)-height(a)||a.airway_id-b.airway_id);
  if(list.length<2){toast('当前没有可切换的重叠巷道。');return;}
  const cards=list.map(s=>{
    const a=s.start_m[2],b=s.end_m[2],id=s.airway_id;
    const z=(a===b?number(a,3):number(a,3)+' → '+number(b,3))+' m';
    const name=window.MineView.airwayName(s,true);
    const q=Number.isFinite(flow(s))?window.MineView.branchText(s,'flow',false).split(' · ').pop():'';
    const current=id===selected,enabled=canPick(s);
    return btn('cadPickAt','<span class="cs-name"><b>'+esc(name)+'</b><span>'+(current?'当前':enabled?'选择':'已锁定')+'</span></span>'+
      '<span class="cs-height">标高 '+esc(z)+'</span><small>'+esc(s.start_node)+' → '+esc(s.end_node)+
      '　'+number(s.length_m,3)+' m'+(q?'　'+esc(q):'')+'</small>','','cs-item',
      name+' · '+z+(q?' · '+q:''),'data-airway="'+id+'" aria-pressed="'+current+'"'+(enabled?'':' disabled'));
  }).join('');
  const desc=projected?'这些巷道在当前视角下重叠，实际空间位置可能不同。':'这些巷道经过点选位置附近。';
  modal('选择巷道 · '+list.length+' 段','<div class="cs-tip">'+desc+'按中点标高从高到低排列。</div>'+
    '<div id="cadStackList">'+cards+'</div><div class="cs-hint">也可以按住 Alt 点选模型，查看附近的巷道。</div>',
    btn('close','取消','','framed'));
  const active=$('cadStackList').querySelector('[aria-pressed="true"]:enabled');
  if(active){active.focus({preventScroll:true});active.scrollIntoView({block:'nearest'});}
}
view.onCandidates=ids=>{try{chooseAt(ids);}catch(err){fail(err);}};
function selectAt(id){
  draftGuard();
  const row=model?.segments.find(s=>s.airway_id===id);
  if(view.cad?.guard()||!row||!canPick(row))throw Error('这段巷道已锁定、隐藏或发生变化，请重新点选。');
  close();
  selectSegment(id);
  $('viewport').focus({preventScroll:true});
}
function cadMode(name){
  for(const key of ['Info','Style','Move'])$('cadMode'+key).setAttribute('aria-pressed',String(name===key));
}
function cadList(a,rows=true){
  if(kind!=='mine'||!a)return;
  view.meter?.recheck();
  if(view.shade)shadeBar();
  if(rows)for(const e of document.querySelectorAll('#segments [data-segment]')){
    const k='v'+e.dataset.segment;
    e.querySelector('.sw').style.background=view.shade?.colors.get(k)||a.tint(k);
    e.classList.toggle('cad-picked',a.picked(k)||!!view.moveMembers?.has(+e.dataset.segment));
    e.querySelector('.sw').title=view.shade?'退出分色并编辑外观':'编辑外观，按 Ctrl 点选多段';
    e.classList.toggle('cad-off',a.hidden(k));e.classList.toggle('cad-locked',a.locked(k));
  }
  const k='v'+selected,button=$('cadStyleOpen'),move=$('cadStart'),problem=a.guard?.()||'';
  if(button){
    button.querySelector('.sw').style.background=a.tint(k);
    button.closest('.cad-object-row').classList.toggle('cad-blocked',!!(a.locked(k)||a.hidden(k)||problem));
    button.title=problem|| (a.hidden(k)?'巷道已隐藏，点击恢复显示':a.locked(k)?'巷道已锁定，点击解锁':'颜色、透明度与线框');
    button.querySelector('span:last-child').textContent=a.hidden(k)?'已隐藏':a.locked(k)?'已锁定':'外观';
  }
  const locked=a.locked(k)||!!problem,geometry=$('cadGeometryHint');
  if(geometry){
    geometry.hidden=!locked;
    geometry.textContent=problem||'几何已锁定。在外观中解锁后可编辑，摩擦系数仍可修改。';
  }
  for(const el of $('detail').querySelectorAll('[data-geometry-edit]')){
    el.readOnly=locked;el.title=problem||(locked?'先在外观中解锁几何编辑':'');
  }
  const coords=$('detail').querySelector('[data-do=coords]');
  if(coords)coords.disabled=locked;
  if(move){move.disabled=a.hidden(k)||locked||!!model.section_warning;move.title=problem||model.section_warning||(move.disabled?'先在外观中显示或解锁所选巷道':'拖动起点、终点或整段巷道，按 M 开始');}
  const moving=!!$('cadMove'),entry=$('cadModeMove');
  const list=a.explicit(),multiple=list?.length>1;
  const blocked=multiple&&list.some(k=>a.hidden(k)||a.locked(k)||a.boundary(k));
  entry.disabled=!moving&&(!move||move.disabled||!list||!!blocked);
  entry.title=moving?'当前正在移动巷道':!list?'选择“当前”或应用“多选”后可移动巷道':
    blocked?'请移出隐藏、锁定或外部边界项':multiple?'整体平移已选 '+list.length+' 段巷道':move?.title||'当前巷道不可移动';
  $('slimMove').disabled=entry.disabled;$('slimMove').title=entry.title;
  cadMode(moving?'Move':$('cadInspector').hidden?'Info':'Style');
}
const mover=window.MineMove.attach({view,$,esc,state:()=>({session,kind,latest,selected,model,busy}),
  paint:mineDetails,guard:()=>{
    draftGuard();
    if(model?.section_warning)throw Error(model.section_warning);
    if(session&&!model?.section_up)throw Error('请刷新模型，重新核对断面方向后再移动。');
  },mark:v=>{draft=v;if(v){view.meter?.stop();clearShade();cadMode('Move');$('app').classList.remove('wide');slim('detail',false);}},
  run,plan:(...args)=>plans.move(...args),toast,modal,close,
  confirm:(reset,row,count,apply,group)=>{
    const text=reset?'复位到原位置':'放弃移动并退出';
    modal(reset?'要复位这次移动吗？':'要放弃未提交的移动吗？',
      note((group?'整组平移 '+group.members.size+' 段，涉及 '+group.nodes.size+' 个选中节点':row.route+'　·　'+row.start_node+' → '+row.end_node)+(count?'　·　影响 '+count+' 段':''))+
      note(reset?'恢复原始坐标，保留调整说明。可以撤销这次复位。':'退出会丢弃本次坐标调整和说明，模型文件不会改变。','warnbox'),
      btn('close','继续编辑','','framed','继续编辑','id="mvKeep"')+
      '<button type="button" class="danger" id="mvConfirm">'+text+'</button>');
    $('mvConfirm').onclick=()=>{if(!busy){close();apply();}};
    $('mvKeep').focus();
  }});
function toast(message,error=false){
  clearTimeout(toastTimer);$('toast').textContent=message;$('toast').classList.toggle('error',error);
  $('toast').hidden=false;toastTimer=setTimeout(()=>$('toast').hidden=true,error?9000:3600);
}
if('ResizeObserver' in window){
  const dlg=$('dialog'),observeSize=new ResizeObserver(changes=>{
    for(const {target:t} of changes){
      const name=t.id==='dactions'?'actions':t.id==='derror'?'msg':'head';
      dlg.style.setProperty('--dlg-'+name,t.offsetHeight+'px');
    }
  });
  for(const t of [dlg.querySelector('.dhead'),$('derror'),$('dactions')])if(t)observeSize.observe(t);
}
function fail(err){
  const msg=err?.message||String(err);
  if($('dialog').open){
    const el=$('derror');
    delete el.dataset.wait;el.hidden=false;el.textContent=msg;el.scrollTop=0;
  }
  else toast(msg,true);
}
let dialogFocus=null;
function waiting(value,label='处理中'){
  busy=value;
  if(!value&&appReady&&target){
    const pending=target;target=null;
    queueMicrotask(()=>applyTarget(pending));
  }
  if(!value)updateDialogProgress();
  $('app').inert=value;
  $('dcontent').inert=value;$('dactions').inert=value;
  if(!value&&dialogFocus){
    if($('dialog').open&&dialogFocus.isConnected)dialogFocus.focus();
    dialogFocus=null;
  }
  $('overlay').hidden=!value;$('task').textContent=label;
  if(value&&$('dialog').open){
    const el=$('derror');
    el.dataset.wait=label+'…';el.textContent=el.dataset.wait;el.hidden=false;el.scrollTop=0;
  }
}
async function run(label,fn){
  if(busy)return;
  waiting(true,label);
  try{await fn();}
  catch(err){fail(err);}
  finally{waiting(false);}
}
function modal(title,content,actions=''){
  plans.release();studies.release();
  $('dialog').classList.remove('study-wide','av-wide','lw-wide','q-wide');
  $('dialogTitle').textContent=title;$('dcontent').innerHTML=content;$('dactions').innerHTML=actions;
  $('derror').hidden=true;
  if(!$('dialog').open)$('dialog').showModal();
  $('dialog').scrollTop=0;
}
function close(){if($('dialog').open)$('dialog').close();}
const cancel=btn('close','取消','','framed');
function pathRow(text){return '<code class="path">'+esc(text)+'</code>';}
function legend(k,c,t){
  const graphic=k==='flow'?'<svg aria-hidden="true" class="dirGlyph" viewBox="0 0 20 16"><path d="m2 1 16 7-16 7 4-7Z"/></svg>':sw(c);
  const tooltip=k==='flow'?'切换风向箭头，密集区域可放大查看':t;
  return btn('layer',graphic+esc(t),'',view.layers[k]===false?'off':'',tooltip,
    'data-layer="'+esc(k)+'" aria-pressed="'+(view.layers[k]!==false)+'"');
}
function windLegend(){
  const flows=model.segments.map(flow);
  if(flows.some(window.MineView.flowSign))return legend('flow','#e2f6ff','风向');
  const none=flows.every(x=>!Number.isFinite(x));
  const zero=flows.every(Number.isFinite);
  return '<span class="flow-empty" title="仅在有非零风量的风路上显示方向">'+
    (none?'暂无风量':zero?'风量为零':'无风向数据')+'</span>';
}
function check(k,label,c='',tail=''){
  return '<label class="check"><input type="checkbox" data-layer="'+esc(k)+'" '+(view.layers[k]===false?'':'checked')+'>'+
    (c?sw(c):'')+'<span>'+esc(label)+'</span><small>'+esc(tail)+'</small></label>';
}
function titleText(name,detail){$('viewTitle').title=detail;$('viewTitle').innerHTML=esc(name)+'<small>'+esc(detail)+'</small>';}
function shortcuts(){
  const mine=kind==='mine';
  $('app').dataset.mode=kind;
  if(!mine)$('slimList').textContent='图层';
  else segmentCount($('segments').querySelectorAll('[data-segment]').length);
  $('slimDetail').textContent=mine?'属性 V'+String(selected).padStart(3,'0'):'断面';
  $('slimData').textContent=mine?'风量':currentRoad?.check.ground_checked?'待核 · '+currentRoad.gaps.length:'端点';
  $('slimData').disabled=!mine&&!currentRoad;
  slim('detail',false);
}
function slim(name,scroll=true){
  const holder=$('app'), detail=$('detail');
  holder.dataset.pane=name==='list'?'list':'detail';
  for(const item of $('slim').children)item.setAttribute('aria-pressed',String(item.dataset.pane===name));
  if(!scroll||!matchMedia('(max-width:600px)').matches)return;
  const goal=name==='data'?detail.querySelector('.dataStop'):null;
  if(name!=='list')detail.scrollTop=goal?goal.getBoundingClientRect().top-detail.getBoundingClientRect().top+detail.scrollTop:0;
  if($('slim').getBoundingClientRect().bottom>innerHeight-96)$('slim').scrollIntoView({block:'start'});
}
const realtime=window.MineRealtime({$,call,View,flow,child,native,onBranch:()=>{
  run('更新方案列表',async()=>{home=await call('home');bar();});
}});
const supportsFollow=m=>m?.kind==='network'&&m.segments.length<=250&&
  m.segments.every(s=>s.shape==='rectangle'&&!s.equivalent);
const supportsFacilities=m=>supportsFollow(m)&&m.segments.some(s=>s.fixed_flow_m3s!=null);
function mayFollow(){return !snapshot&&kind==='mine'&&session&&supportsFollow(model);}
function mayPlace(){return !snapshot&&kind==='mine'&&session&&supportsFacilities(model);}
function bar(){
  const mine=kind==='mine';
  $('mineTab').classList.toggle('active',mine);$('roadTab').classList.toggle('active',!mine);
  $('project').innerHTML=mine?((session?'':option('','内置样例 · 星岚矿',true))+
      (home.sessions||[]).map(s=>option(s.session,s.session,session?.session===s.session)).join('')):
      (home.roads?.length?home.roads.map(s=>option(s.name,s.name,roadItem?.name===s.name)).join(''):option('','选择道路项目'));
  $('subtitle').textContent=mine?(session?'第 '+session.no+' 版  ·  '+(model?.kind==='report'?'工作副本':session.teaching?'教学方案':'联用方案'):'只读预览'):
      (roadItem?'纬地横断面  ·  开放曲面':'读取同名配套数据');
  $('profile').hidden=mine||!currentRoad;
  if(mine||!currentRoad)finishStationEdit();
  $('cadModes').hidden=snapshot||!mine||!session;
  $('add').hidden=!mine||!session;
  $('add').title=mine?'新建井巷方案':'导入纬地项目';
  if(snapshot){
    $('tabs').hidden=true;$('picker').hidden=true;$('more').hidden=true;$('add').hidden=true;
    $('subtitle').style.display='block';$('subtitle').textContent=snapshot.name+(snapshot.no?'  ·  第 '+snapshot.no+' 版':'');
    $('stateButtons').innerHTML=btn('fit','全图','fit','framed')+btn('focus','定位','aim','framed');
    return;
  }
  hub?.updatePicker();
  const monitor=session?.monitor;
  $('stateButtons').innerHTML=ic('refresh','sync',mine?'重载当前井巷方案':'重载道路数据','framed')+
    (mine?(session?ic('paths','folder','查看工作副本与版本文件','framed hideSmall')+
    (mayFollow()?btn('realtime','联动','sync','framed rt-launch','即时联动 · 工作台、MCP 与 SolidCraft 原生文档'):'')+btn('plans','方案管理','layers','framed plan-tab','对比、批量调整或另建方案')+btn('history','历史','history','framed')+
    btn('watch',monitor?.enabled?'暂停监听':monitor?.elsewhere?'其他窗口监听':'开启监听',monitor?.enabled?'pause':'play',
      monitor?.enabled?'green':'framed','保存后校验并同步当前方案',monitor?.elsewhere?'disabled':''):
    btn('new','新建方案','plus','primary')):((roadItem?ic('paths','folder','道路成果位置','framed'):'')+btn('new','导入纬地','plus','primary')));
}
function channel(){
  if(!snapshot&&home.workspace_id&&channel.work!==home.workspace_id){
    channel.work=home.workspace_id;localTheme='';userTheme=true;
    setTheme(home.theme==='dark');
  }
  styleIndicator();
  const where=snapshot?'离线浏览':native?'本机工作区':side?'本机侧栏':'GPT 工作台';
  const local=hub?.independent();
  $('more').classList.toggle('pc-independent',!!local);
  $('more').title=(local?'工作台菜单 · 本窗口独立浏览':'工作台菜单')+(home.desk_patch?' · '+home.desk_patch:'');
  $('channel').innerHTML=hub?.navEnabled?
    btn('pageMode','<span>'+(local?'独立浏览':'页面联动')+'</span>',local?'layers':'sync','pc-link-mode',
      where+' · '+(local?'本窗口独立浏览':'跟随工作区')+'，点击设置','id="pcLinkMode" aria-haspopup="dialog" data-local="'+local+'"'):
    '<span class="dot live"></span>'+where;
}
function statusNote(){
  const m=session?.monitor,notice=$('notice');
  notice.hidden=true;
  if(kind!=='mine'||!session)return;
  const state=session.state;
  let text='',action='diff',label='核对改动';
  if(latest){text='项目已产生第 '+latest.no+' 版。当前输入尚未提交，刷新将放弃输入。';action='refresh';label='查看新版';}
  else if(state==='interrupted'){text='上次工作副本交接中断，已停止自动处理。';label='检查恢复';}
  else if(state==='conflict')text='同一字段有不同改动。已保留双方文件，等待选择。';
  else if(state==='blocked')text='工作副本未通过检查，当前版本已保留。';
  else if(state==='review')text=Object.keys(session.marker_moves||{}).length?
      '发现单独移动的 3DMine 节点标记。请核对坐标和关联风路后手动发布。':'部分保存含未映射的设置，自动交接已暂停，需核对后手动发布。';
  else if(state==='no_change')text='保存内容没有可同步的模型变化，原文件已保留。';
  else if(m?.error){text=m.error;action='refresh';label='重新检查';}
  else if(session.pending?.length)text=session.pending.map(k=>names[k]).join('、')+' 有新保存。'+(m.enabled?(phase[m.phase]||'正在检查'):'');
  if(text){notice.innerHTML='<span>'+esc(text)+'</span>'+btn(action,label);notice.hidden=false;}
}
function showState(data,keep=false){
  unpoint();
  mover.release(false);
  const same=keep&&session?.session===data.session&&kind==='mine';
  hub?.observe('sessions',data.session,data.model?.kind==='network'&&data.model?.report_air?.variant!=='physical');
  kind='mine';currentRoad=null;roadItem=null;model=data.model;
  if(model.section_up){
    try{model.segments=window.MineMove.sectionFrames(model,model.segments);}
    catch(err){model.section_warning='断面方向或接头未通过核对，已暂停移动。'+String(err.message||'');}
  }
  session=data.session?data:null;draft=false;latest=null;editBaseline=null;$('empty').hidden=true;
  connectionIndex=window.MineSegments.editorGraph(model.segments);
  if(!same){directOnly=false;slim('detail',false);query='';selected=model.segments.find(x=>x.length_editable)?.airway_id??model.segments[0].airway_id;}
  view.mine(model,selected,same);
  window.MineCAD.network(view,session?.session||model.name,{onPaint:cadList,beforeStyle:()=>{view.meter?.stop();clearShade();}});
  bar();statusNote();mineTree();mineDetails();shortcuts();$('detail').scrollTop=0;
  $('legend').innerHTML=legend('solid','#5ac7b8','巷道体')+legend('axis','#d8effb','轴线')+windLegend()+legend('nodes','#c1bfef','节点')+
    (model.metrics.external_airways?legend('external','#f49b70','外部'):'');
  footer();
}
function footer(){
  const m=session?.monitor;
  if(kind==='mine'&&model){
    const a=model.metrics;
    $('footerText').textContent=(m?.elsewhere?'其他窗口监听':m?phase[m.phase]||'本机方案':snapshot?'离线模型':'预览')+'    ·    '+a.airways+' 条风路  /  '+a.nodes+' 个节点    ·    '+
      (a.external_airways?'实体 '+number(a.physical_length_m,2)+' m　外部 '+number(a.external_length_m,2):'总长 '+number(a.total_length_m,2))+' m    ·    '+(model.teaching?'教学数据':'待工程复核');
  }else if(currentRoad){
    const a=currentRoad.check;
    $('footerText').textContent='原始东、北、高坐标  ·  m    /    '+count(a.shared_vertices)+' 个顶点    ·    '+count(a.triangles)+' 个三角面    ·    开放曲面';
  }else $('footerText').textContent='工作区内的数据保留在本机';
  $('footerText').title=$('footerText').textContent;
}
// The elevation band belongs to this viewport. Reloading a model discards it.
// Axis crossings are included intact. The editing graph is never filtered.
// Temporary thematic colours do not enter object styles or the engineering model.
// The scale always uses the full scheme so a filter cannot move its breakpoints.
function shadeNumber(x){
  if(!Number.isFinite(x))return '无数据';
  if(x&&Math.abs(x)<.001)return x.toExponential(2);
  return String(Number(x.toFixed(3)));
}
function shadeSpan(b){
  const lo=shadeNumber(b.low),hi=shadeNumber(b.high);
  if(b.low!==b.high&&lo===hi)return '约 '+lo;
  return lo===hi?lo:lo+' – '+hi;
}
function shadeValue(scale){
  const k='v'+selected;
  if(!scale.colors.has(k))return '外部边界';
  if(!scale.values.has(k))return '主选缺值';
  return shadeNumber(scale.values.get(k))+' '+scale.unit;
}
function shadeBand(scale){
  return '<span class="shade-swatch" aria-hidden="true">'+scale.bins.map(b=>
    '<i style="background:'+b.color+'" title="'+esc(shadeSpan(b)+' '+scale.unit+' · '+b.count+' 段')+'"></i>').join('')+'</span>';
}
function shadeBar(){
  const scale=view.shade,box=$('shadeReadout'),entry=$('shadeOpen');
  if(entry){
    entry.classList.toggle('levelOn',!!scale);
    entry.setAttribute('aria-label',scale?'分色查看 · '+scale.title:'按标高、宽度或风量分色');
    entry.title=scale?'正在按'+scale.title+'分色，点击更换':'按标高、宽度或风量分色';
  }
  if(!box)return;
  box.hidden=!scale;
  const swatch=$('legend')?.querySelector('[data-layer=solid] .sw');
  if(swatch){
    if(scale)swatch.style.background='linear-gradient(to right,'+scale.bins.map(b=>b.color).concat(scale.bins.at(-1).color).join(',')+')';
    else swatch.style.background='#5ac7b8';
  }
  if(!scale){
    box.replaceChildren();delete box.dataset.mode;box.scale=null;return;
  }
  if(box.dataset.mode!==scale.mode||box.scale!==scale){
    const lo=shadeNumber(scale.bins[0].low),hi=shadeNumber(scale.bins.at(-1).high);
    // These are discrete groups with different widths in model units. A
    // marker identifies the whole group, never an interpolated numeric value.
    const mid=scale.bins.length>=3&&scale.bins[Math.floor((scale.bins.length-1)/2)];
    const tick=mid?'中档 '+shadeSpan(mid)+' '+scale.unit:'';
    box.dataset.mode=scale.mode;box.scale=scale;
    box.innerHTML='<button type="button" data-do="shade" aria-haspopup="dialog" title="查看色阶、数量或更换分色方式">'+
      '<span><b>'+esc(scale.title)+(scale.mode==='flow'?' · 绝对值':'')+'</b><strong></strong></span>'+
      shadeBand(scale)+'<span class="shade-range"><span>'+esc(lo+' '+scale.unit)+'</span>'+
      (tick?'<span class="shade-mid">'+esc(tick)+'</span>':'')+'<span>'+esc(hi+' '+scale.unit)+'</span></span></button>'+
      ic('shadeClear','x','退出分色，恢复对象原色');
  }
  const text=shadeValue(scale),value=scale.values.get('v'+selected);
  const idx=scale.bins.findIndex(b=>value>=b.low&&value<=b.high);
  const current=idx<0?'':'第 '+(idx+1)+' 档，'+shadeSpan(scale.bins[idx])+' '+scale.unit;
  const button=box.querySelector('[data-do=shade]');
  box.querySelector('strong').textContent=Number.isFinite(value)?'主选 '+text:text;
  box.querySelectorAll('.shade-swatch i').forEach((el,n)=>el.classList.toggle('current',idx===n));
  button.title=[scale.title+(scale.mode==='flow'?'绝对值':''),'主选 '+text,current,'打开完整图例'].filter(Boolean).join('，');
  button.setAttribute('aria-label',button.title);
}
function clearShade(){
  if(!view.shade)return;
  view.shade=null;shadeBar();view.cad?.refresh();
  if(view.fitted)view.fit();
}
function showShade(){
  if(kind!=='mine'||!model||mover.current()||$('dialog').open)return;
  draftGuard();
  const base=model;
  const scales=new Map(['level','width','flow'].map(k=>[k,window.MineCAD.shadeScale(base.segments,k)]));
  const modes=['off',...scales.keys()];
  const start=view.shade?.mode||[...scales].find(([,s])=>s.bins.length>1)?.[0]||
    [...scales].find(([,s])=>s.bins.length)?.[0]||'off';
  const buttons=modes.map(key=>{
    const item=scales.get(key),title=item?.title||'对象原色',empty=item&&!item.bins.length;
    return '<label'+(empty?' title="当前方案没有这类数据"':'')+'><input type="radio" name="metric" value="'+key+'" '+
      (key===start?'checked ':'')+(empty?'disabled':'')+'><span>'+esc(title)+(empty?'<small>暂无数据</small>':'')+'</span></label>';
  }).join('');
  modal('分色查看',
    '<div id="shadePanel"><fieldset><legend>按什么显示颜色</legend><div>'+buttons+'</div></fieldset>'+
    '<section id="shadeGroups" aria-live="polite"></section>'+
    '<p class="shade-note">临时显示，不改图层外观。切换方案、编辑外观或移动巷道会恢复对象原色。</p></div>',
    cancel+btn('shadeApply','应用分色','check','primary','','id="shadeApply"'));
  const panel=$('shadePanel'),out=$('shadeGroups'),button=$('shadeApply');
  const current=()=>scales.get(panel.querySelector('input:checked')?.value);
  const draw=()=>{
    const scale=current();
    button.textContent=scale?'应用分色':'恢复对象原色';
    button.disabled=scale?!scale.bins.length:!view.shade;
    if(!scale){
      out.innerHTML='<p>使用每个对象的自定义颜色。未单独设置的对象使用原始配色。</p>';return;
    }
    const focus=scale.values.get('v'+selected);
    const info=scale.mode==='level'?'取巷段两端标高的平均值。':
      scale.mode==='flow'?(scale.source==='saved'?'只取存档风量的绝对值，缺值保留为灰色。':'取独立试算风量的绝对值，结果未经 Ventsim 原生复算。')+
        '方向见箭头。':'按本版模型的宽度分色。';
    const row=(color,label,count,active)=>'<div class="shade-row'+(active?' mine':'')+'">'+
      '<i style="background:'+color+'"></i><span>'+esc(label)+'</span>'+(active?'<b>主选</b>':'')+'<small>'+count+' 段</small></div>';
    out.innerHTML='<div class="shade-top"><b>'+esc(scale.title)+' / '+esc(scale.unit)+'</b><span>主选　'+esc(shadeValue(scale))+'</span></div>'+
      scale.bins.map(b=>row(b.color,shadeSpan(b),b.count,focus>=b.low&&focus<=b.high)).join('')+
      (scale.missing?row('#8794a3','缺少数值',scale.missing,!scale.values.has('v'+selected)&&scale.colors.has('v'+selected)):'')+
      '<p>'+info+'按整个方案分档，筛选后色阶不变。三角标记指向主选巷道所在的色档。'+
      (scale.external?'另有 '+scale.external+' 段外部边界沿用原色。':'')+'</p>';
  };
  on(panel,'change',draw);
  button.onclick=()=>{
    if(busy||button.disabled||!$('dialog').open)return;
    const scale=current();
    if(model!==base||kind!=='mine'||!view.cad||mover.current()){
      fail(Error('方案已切换，请重新打开分色查看。'));return;
    }
    view.cad.close();
    view.shade=scale||null;
    close();shadeBar();view.cad.refresh();
    if(view.fitted)view.fit();
    $('viewport').focus({preventScroll:true});
  };
  draw();
}

function levelStatus(){
  const a=view.cad,band=a?.band(),n=model.segments.length;
  const label=band?band.low+' – '+band.high+' m':'按标高查看';
  const desc=band?'标高 '+label+' · '+a.rows.length+' / '+n+' 段':'按轴线标高筛选井巷';
  $('levelFilterBar').innerHTML=btn('cadLevels','<span>'+esc(label)+'</span>','layers',band?'framed levelOn':'framed',desc,
    'aria-haspopup="dialog" aria-label="'+esc(desc)+'"') +(band?btn('cadClear','全部','','framed','退出标高筛选，显示全部标高'):'')+
    btn('shade','<i aria-hidden="true"></i><span>分色</span>','','framed','按标高、宽度或风量分色','id="shadeOpen" aria-haspopup="dialog"');
  shadeBar();
  segmentCount($('segments').querySelectorAll('[data-segment]').length);
  const crs=String(model.crs||'').trim(),unit=/(?:米|\bm\b)/i.test(crs)?crs:[crs,'m'].filter(Boolean).join(' · ');
  titleText(session?.session||model.name,band?desc:unit);
  $('viewTitle').title=[session?.session,model.name,band&&desc,unit].filter(Boolean).join(' · ');
}
function levelDialog(){
  draftGuard();
  const a=view.cad,s=activeRow(),b=a.band();
  const z=[s.start_m[2],s.end_m[2]];
  const near=[Math.floor(Math.min(...z))-5,Math.ceil(Math.max(...z))+5];
  const bins=new Map();
  for(const r of model.segments)for(const point of [r.start_m,r.end_m]){
    const middle=Math.round(point[2]/10)*10;
    if(Number.isFinite(middle))bins.set(middle,(bins.get(middle)||0)+1);
  }
  const presets=[...bins].sort((m,n)=>n[1]-m[1]||n[0]-m[0]).slice(0,6).map(t=>t[0]).sort((m,n)=>n-m);
  const choice=(low,high,name)=>btn('cadBandPreset',esc(name),'','framed',low+' 至 '+high+' m',
    'data-low="'+low+'" data-high="'+high+'" aria-pressed="false"');
  const input=(key,label,value)=>field(label,'<input id="'+key+'" value="'+value+'" type="number" step="any" required autocomplete="off">');
  modal('按标高查看',
    '<div class="levelBounds">'+input('levelLow','最低标高 / m',b?.low??near[0])+input('levelHigh','最高标高 / m',b?.high??near[1])+'</div>'+
    '<div id="levelChoices">'+choice(...near,'当前巷道附近')+presets.map(c=>choice(c-5,c+5,c+' ± 5 m')).join('')+'</div>'+
    '<div id="levelResults" role="status" aria-live="polite"></div>'+
    '<label class="check"><input type="checkbox" id="levelPlan" checked>切到俯视图</label>'+
    note('与标高范围相交的巷道会整段显示。切换或重新载入方案后恢复全部标高。')+
    note('仅筛选视图和外观操作范围。移动共享节点仍会带动相邻巷道。'),
    cancel+btn('cadApply','应用筛选','check','primary','','id="levelApply"'));
  levelPreview();
}
function levelPreview(){
  const a=view.cad,low=$('levelLow').valueAsNumber,high=$('levelHigh').valueAsNumber;
  const msg=$('levelResults');
  let text='',rows=[],available=[];
  if(!Number.isFinite(low)||!Number.isFinite(high))text='请填写最低和最高标高。';
  else if(low>high)text='最低标高不能大于最高标高。';
  else{
    rows=window.MineCAD.elevationRows(model.segments,low,high);
    available=rows.filter(s=>!a.masked('v'+s.airway_id)&&(s.role!=='external'||view.layers.external!==false));
    if(!rows.length)text='范围内没有井巷，请调整标高。';
    else if(!available.length)text='范围内的井巷均已隐藏，请先在外观或图层中恢复显示。';
    else text='符合 '+rows.length+' / '+model.segments.length+' 段'+
      (available.length<rows.length?'，其中 '+(rows.length-available.length)+' 段已隐藏':'')+
      (a.isolated()?'。应用后将退出临时隔离。':'');
  }
  for(const btn of $('levelChoices').children)btn.setAttribute('aria-pressed',String(+btn.dataset.low===low&&+btn.dataset.high===high));
  $('levelApply').disabled=!available.length;
  msg.textContent=text;msg.classList.toggle('invalid',!available.length);
  if(available.length)return {bounds:{low,high},rows,main:available.find(s=>s.airway_id===selected)||available[0]};
}
function setLevels(clear){
  draftGuard();
  const next=clear?{bounds:null,rows:[],main:activeRow()}:levelPreview();
  if(!next)return;
  const top=!clear&&$('levelPlan').checked,a=view.cad;
  a.close();
  const id=next.main.airway_id;
  if(!a.setBand(next.bounds,next.rows.map(r=>'v'+r.airway_id),'v'+id))return;
  query='';$('filter').value='';
  selected=id;view.select(id);segmentList();mineDetails();shortcuts();levelStatus();
  close();
  if(top)view.orientation('top');
  view.fit();
  const list=$('segments'),item=list.querySelector('.active');
  if(item)list.scrollTop+=item.getBoundingClientRect().top-list.getBoundingClientRect().top-list.clientHeight*.35;
  if(!clear&&matchMedia('(max-width:600px)').matches)$('viewport').scrollIntoView({block:'nearest'});
}
const lineLabels={selected:'只标主选',name:'巷道名称',length:'轴线长度',flow:'风量',none:'不标巷道'};
const nodeLabels={auto:'自动疏密',ends:'主选两端',number:'节点编号',height:'节点标高',points:'仅显示点',off:'关闭节点'};
function labelButton(){
  const b=$('cadLabelOpen');if(!b||kind!=='mine')return;
  const {line,nodes}=view.annotation;
  const opts=lineLabels[line]+' · '+nodeLabels[view.layers.nodes?nodes:'off'];
  b.title='图上标注（L） · '+opts;
  b.setAttribute('aria-label',b.title);
  b.classList.toggle('custom',line!=='selected'||nodes!=='auto'||!view.layers.nodes);
}
function labelDialog(){
  if(kind!=='mine'||!model||$('dialog').open||mover.current())return;
  const enabled=model.segments.some(s=>Number.isFinite(flow(s)));
  const source=model.segments.some(s=>Number.isFinite(s.saved_m3s)),row=activeRow();
  const group=(name,title,values,picked)=>'<fieldset><legend>'+title+'</legend><div>'+
    Object.entries(values).map(([key,text])=>'<label><input type="radio" name="'+name+'" value="'+key+'" '+
      (picked===key?'checked ':'')+(key==='flow'&&!enabled?'disabled ':'')+'><span>'+text+'</span></label>').join('')+'</div></fieldset>';
  modal('图上标注',
    '<div id="cadLabels">'+group('lineNote','巷道',lineLabels,view.annotation.line==='flow'&&!enabled?'selected':view.annotation.line)+
    group('nodeNote','节点',nodeLabels,view.layers.nodes?view.annotation.nodes:'off')+
    '<div id="labelSample" aria-live="polite"></div><p id="labelHelp"></p></div>',
    btn('labelDefault','恢复默认','','link')+btn('close','取消','','framed')+
    btn('labelApply','应用标注','check','primary'));
  const pane=$('cadLabels');
  const draw=()=>{
    const {line,nodes}=labelInput();
    const a=window.MineView.nodeText(row.start_node,row.start_m[2],nodes,true);
    const b=window.MineView.nodeText(row.end_node,row.end_m[2],nodes,true);
    const title=window.MineView.branchText(row,line,true);
    const dot=nodes==='off'?'':'<i></i>';
    $('labelSample').innerHTML='<div class="cl-text">'+(title?'<b>'+esc(title)+'</b>':'')+'</div>'+
      '<div class="cl-axis">'+dot+dot+'</div><div class="cl-names"><span>'+esc(a)+'</span><span>'+esc(b)+'</span></div>';
    const note=line==='flow'?(source?'优先显示 VSM 存档。':'本模型显示独立试算值。')+'负值表示风向从终点到起点。':
      !enabled?'当前模型暂无风量。':'';
    $('labelHelp').textContent=note+(nodes==='height'?'标高按模型坐标显示。':'')+'标注拥挤时会自动避让，放大可看更多。';
    $('labelSample').setAttribute('aria-label','主选巷道示意，'+(title||'无巷道标注')+'，'+(a?a+' 到 '+b:nodeLabels[nodes]));
  };
  on(pane,'change',draw);
  draw();
}
function labelInput(){
  const selected=n=>$('cadLabels').querySelector('input[name="'+n+'"]:checked')?.value;
  const line=selected('lineNote'),nodes=selected('nodeNote');
  if(!Object.hasOwn(lineLabels,line)||!Object.hasOwn(nodeLabels,nodes))throw Error('请选择巷道和节点标注方式。');
  return {line,nodes};
}
function applyLabels(){
  const {line,nodes}=labelInput();
  view.annotation={line,nodes:nodes==='off'?'auto':nodes};
  chooseLayer('nodes',nodes!=='off');
  close();labelButton();
  $('viewport').focus({preventScroll:true});
}
function mineTree(){
  const parts=model.components||{};
  const bottom=['3dmine','ventsim','solidcraft'].map(k=>'<div class="row"><span>'+({['3dmine']:'3DMine',ventsim:'Ventsim',solidcraft:'SolidCraft'})[k]+'</span>'+
    tag(parts[k]?({'3dmine':'3DP · 3DS',ventsim:'VSM',solidcraft:'SC · STEP'})[k]:session?'待配置':'预览',parts[k]?'ok':'')+'</div>').join('');
  $('tree').innerHTML=heading(model.metrics.external_airways?'风路与边界':'井巷列表',
    btn('directOnly','','','framed','仅在列表中查看所选段与直接连接的井巷','id="directOnly" aria-pressed="false" aria-controls="segments"')+tag(model.segments.length))+
    '<label class="search">'+icon('search')+'<input id="filter" type="search" value="'+esc(query)+'" autocomplete="off" aria-controls="segments" aria-label="搜索井巷、节点或设施" title="用空格组合编号、名称、节点或设施。Ctrl+F 查找，Enter 定位，Esc 清除。" placeholder="搜编号、井巷或节点"></label>'+
    '<div id="levelFilterBar"></div><div class="grow" id="segments"></div>'+block('软件文件',bottom,'topline')+
    '<div class="block topline" id="cadDisplay">'+check('grid','网格')+
      '<div class="measure-actions">'+btn('cadLabels','标注','mark','framed','图上标注（L）','id="cadLabelOpen" aria-haspopup="dialog"')+
      btn('measure','量距','ruler','framed','节点量距（D）','id="cadMeasure" aria-haspopup="dialog" aria-pressed="false"')+'</div></div>';
  on($('filter'),'keydown',listKey);on($('segments'),'keydown',listKey);
  segmentList();levelStatus();labelButton();
}
function airRole(s){
  return s.role==='external'?'外部':s.role==='added'?'新增':s.role==='retained'?s.source_route+' / '+s.source_segment:'';
}
function segmentCount(n){
  const tag=$('tree').querySelector('.heading .tag'),total=model.segments.length,band=view.cad?.band();
  const search=!!query.trim();
  if(tag){
    tag.textContent=search||band||directOnly?n+' / '+total:String(total);
    tag.title=(search?'搜索匹配 ':directOnly?'当前和直连 ':band?'当前标高内 ':'共 ')+n+' 段';
  }
  $('slimList').textContent=(search?'匹配':directOnly?'直连':band?'标高':'列表')+' '+(directOnly?Math.max(0,n-1):n);
}
function segmentList(reuse=false){
  unpoint();
  const panel=$('segments'),focus=panel.contains(document.activeElement);
  const rows=model.segments.filter(s=>!view.cad?.excluded('v'+s.airway_id));
  const group=window.MineSegments.connected(connectionIndex,selected,rows,directOnly);
  const filter=$('directOnly');
  directOnly=group.active;
  filter.disabled=!group.ids.size;
  filter.setAttribute('aria-pressed',String(directOnly));
  filter.textContent='直连 '+group.ids.size;
  filter.title='V'+String(selected).padStart(3,'0')+' · '+(directOnly?'返回全部列表':group.ids.size?'只列出当前段和直连的 '+group.ids.size+' 段，保留标高范围':'当前范围内没有其他直连巷道');
  const active=panel.querySelector('[data-segment="'+selected+'"]');
  if(reuse&&!directOnly&&panel.query===query&&active){
    const previous=panel.querySelector('.active');
    previous?.classList.remove('active');previous?.setAttribute('aria-pressed','false');
    active.classList.add('active');active.setAttribute('aria-pressed','true');
    return;
  }
  panel.query=query;
  const list=window.MineView.airwayMatches(group.rows,query);
  segmentCount(list.length);
  $('segments').innerHTML=list.map(x=>{
    const title=window.MineView.airwayName(x,true)+(x.segment>1?' / '+x.segment:'')+(x.role?' · '+airRole(x):'');
    const sub=window.MineView.airwaySubtitle(x);
    const tip=[title,x.airway_name,x.start_node+' → '+x.end_node,window.MineView.facilityCaption(x.control)].filter(Boolean).join('  /  ');
    return btn('segment',sw(tint(x))+'<span class="seg-name">'+esc(title)+'</span>'+
      '<small>'+number(x.length_m,3)+' m</small>'+(sub?'<span class="seg-sub">'+esc(sub)+'</span>':''),
      '','treeItem '+(selected===x.airway_id?'active':''),tip,'data-segment="'+x.airway_id+'" aria-pressed="'+(selected===x.airway_id)+'"');
  }).join('')||'<p class="seg-no-match">'+(view.cad?.band()?'当前标高范围内没有匹配项。':'没有匹配的井巷。')+'</p>';
  cadList(view.cad);
  if(focus)panel.querySelector('.active')?.focus({preventScroll:true});
}
function resetSearch(){
  directOnly=false;query='';$('filter').value='';segmentList();
}
function listKey(e){
  if(e.isComposing||e.keyCode===229||e.ctrlKey||e.metaKey||e.altKey)return;
  const rows=Array.from($('segments').querySelectorAll('[data-segment]'));
  const input=$('filter'),editing=e.target===input;
  if(e.key==='Escape'){
    e.preventDefault();e.stopPropagation();
    if(query.trim()||directOnly||!editing){resetSearch();input.focus({preventScroll:true});}
    else $('viewport').focus({preventScroll:true});
    return;
  }
  if(!rows.length)return;
  if(e.key==='Enter'&&editing){
    e.preventDefault();
    if(busy||draft||e.repeat)return;
    if(rows.length>1){rows[0].focus();return;}
    const el=rows[0];
    selectSegment(Number(el.dataset.segment));
    if(!view.cad?.hidden('v'+selected))view.focus();
    else toast('已选中隐藏的巷道，可在外观中恢复显示。');
    $('viewport').focus({preventScroll:true});return;
  }
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){
    if(editing&&e.key==='ArrowUp')return;
    e.preventDefault();e.stopPropagation();
    const next=editing?0:rows.indexOf(e.target.closest('[data-segment]'))+(e.key==='ArrowUp'?-1:1);
    if(next<0)input.focus();
    else rows[Math.min(next,rows.length-1)].focus();
  }
}
function selectSegment(id){
  if(!draft&&query&&$('filter')&&!$('segments').querySelector('[data-segment="'+Number(id)+'"]'))resetSearch();
  if(selected===id){view.cad?.selected('v'+id);view.cad?.refresh();slim('detail');return;}
  if(draft){toast('请先提交或撤销当前输入。',true);return;}
  if(view.cad?.excluded('v'+id)){
    setLevels(true);toast('已退出标高筛选，定位到相邻巷道。');
  }
  const reuse=!directOnly&&!view.cad?.excluded('v'+selected);
  selected=id;view.select(id);segmentList(reuse);mineDetails();shortcuts();slim('detail');
  hub?.selectionChanged();
  const item=$('segments').querySelector('.active');
  if(item){
    const a=item.getBoundingClientRect(),b=$('segments').getBoundingClientRect();
    if(a.top<b.top||a.bottom>b.bottom)$('segments').scrollTop+=a.top-b.top-b.height*.35;
  }
}
const activeRow=()=>model.segments.find(s=>s.airway_id===selected);
function adjacent(s){
  const group=(node,label,port)=>{
    if(node==null||node==='')return '';
    const linked=connectionIndex.adjacent(s.airway_id,port);
    const rows=model.segments.filter(x=>linked.has(x.airway_id))
        .sort((a,b)=>a.airway_id-b.airway_id);
    const links=rows.map(x=>{
      const code='V'+String(x.airway_id).padStart(3,'0');
      const other=x.start_node===node?x.end_node:x.start_node;
      return btn('neighbor','<b>'+code+'</b><span>'+esc(other)+'</span><small>'+number(x.length_m,3)+' m</small>',
        '','framed',code+' · '+x.airway_name+' · '+x.start_node+' → '+x.end_node,'data-neighbor="'+x.airway_id+'"');
    }).join('');
    return '<div class="neighbors"><div>'+label+' · '+esc(node)+'　'+(rows.length?rows.length+' 段':'无其他连接')+'</div>'+links+'</div>';
  };
  const body=group(s.start_node,'起点',0)+group(s.end_node,'终点',1);
  return body?block('相邻井巷',body):'';
}
const supportsTest=m=>m?.kind==='network'&&m.components?.ventsim&&m.metrics.cycles&&m.metrics.fixed_branches&&m.flow_source!=='none';
function mayTest(){return kind==='mine'&&session&&supportsTest(model);}
const windInspector=window.MineWindControls?.create();
let profileTick=0;
function revealMineDimensions(){
  cancelAnimationFrame(profileTick);
  profileTick=requestAnimationFrame(()=>{
    const active=document.activeElement,view=$('detail'),chart=$('mineProfile');
    if(!chart||!view||!['width_m','height_m'].includes(active?.dataset.edit)||!chart.offsetHeight)return;
    const pane=view.getBoundingClientRect(),controls=$('width_m').closest('label').getBoundingClientRect();
    const bottom=(chart.querySelector('.mp-area')||chart).getBoundingClientRect().bottom;
    const padded=Math.min(innerHeight,pane.bottom)-9;
    const delta=bottom-padded;
    // Scroll the inspector, never the model. Keep both fields within reach even on a small display.
    const maxShift=controls.top-Math.max(0,pane.top)-7;
    if(delta>0&&maxShift>0)view.scrollTop+=Math.min(maxShift,delta);
    else if(maxShift<0)view.scrollTop+=maxShift;
  });
}
on(document,'focusin',e=>{
  if(e.target.matches?.('#editValues [data-edit=width_m],#editValues [data-edit=height_m]'))revealMineDimensions();
});
function drawMineProfile(){
  const host=$('mineProfile');
  if(!host||!window.MineProfile||!model||kind!=='mine')return;
  const width=$('width_m'),height=$('height_m'),s=activeRow();
  if(!s||!width||!height)return;
  const editable=!!(model.kind==='network'&&!width.readOnly&&!height.readOnly&&
    !snapshot&&session&&!session.pending?.length&&session.state==='clean'&&!latest);
  const w=width.valueAsNumber,h=height.valueAsNumber;
  const opts={editable,held:$('editValues').classList.contains('show-base'),
    invalid:!(w>0&&h>0&&Number.isFinite(w)&&Number.isFinite(h)),width:w,height:h};
  host.innerHTML=window.MineProfile.render(s,opts);
  host.onclick=e=>{
    const key=e.target.closest('[data-profile-field]')?.dataset.profileField;
    if(!editable||!['width_m','height_m'].includes(key))return;
    const input=key==='width_m'?width:height;
    if(!input.isConnected||input.readOnly)return;
    input.focus();input.select();
  };
}
function mountWindInspector(s,canEdit){
  const host=$('windInspector');
  if(!host||!windInspector)return;
  windInspector.mount(host,{model,row:s,view,canEdit:!!(canEdit&&mayPlace()),example:session?.example,
    reason:snapshot?'离线快照，仅可查看。':!session?'内置样例，仅可查看。':
      session.pending?.length?'请先核对待交接文件。':latest||session.state!=='clean'?'请先切换到最新可编辑版本。':'',
    pick(id){
      draftGuard();
      const row=model.segments.find(t=>t.airway_id===id);
      if(!row||!canPick(row))throw Error('请先核对巷道的显示、锁定和标高筛选状态。');
      selectSegment(id);
      if(selected!==id)return false;
      view.focus();
      $('windInspector')?.scrollIntoView({block:'nearest'});
    },warn:fail});
}
function mineDetails(){
  if(view.lengthDraft){view.lengthDraft=null;view.draw();}
  const s=activeRow();if(!s)return;
  const canEdit=!snapshot&&session&&!session.pending?.length&&session.state==='clean'&&!latest;
  const rect=model.kind==='network',saved=Number.isFinite(s.saved_m3s);
  const num=(key,label,enabled)=>field(label,'<span class="edit-cell" data-base="'+esc(s[key])+'"><input type="number" step="any" min="0.0000001" id="'+key+'" data-edit="'+key+'" title="'+val(s[key])+'" value="'+
    (key==='length_m'&&!enabled&&s[key]>=.001?number(s[key],3):val(s[key]))+'" '+(enabled&&canEdit?(key==='k_kg_m3'?'':'data-geometry-edit'):'readonly')+'></span>');
  const value=flow(s),reading=window.MineView.segmentReading(s);
  const label=window.MineView.airwayName(s,true),caption=window.MineView.airwaySubtitle(s);
  const links=(canEdit&&model.kind==='report'?'<div class="gap"></div>'+btn('air-start','补充风网','wind','framed full'):'')+
      (hub&&hub.canLocate()?'<div class="gap"></div>'+btn('overlayLocate','在全矿中定位','layers','framed full'):'')+
      (!snapshot?examples.reverse(session,s):'')+
      (canEdit&&home?.sessions?.some(t=>plans.canShare(session,t))?
        '<div class="gap"></div>'+btn('share','共用几何','sync','framed full','核对其他方案的节点与断面') :'');
  const showWind=!!(reading.source||model.components?.ventsim||model.report_air?.variant==='air');
  const basis=label=>canEdit?'<span class="mp-basis" hidden>第 '+esc(session.no)+' 版 · '+label+'</span>':'';
  const windBasis=basis('风量未按当前输入重算');
  const flowValue=q=>(q&&Math.abs(q)<.0001?q.toExponential(3):number(q,6))+' m³/s';
  const shape=window.MineMove.lineSurvey([s.start_m,s.end_m]);
  const slope=shape.distance<1e-7?(shape.rise?'竖直':'零长度'):Math.abs(shape.rise)<1e-7?'水平':
    '轴线坡度 '+(shape.percent>0?'+':'')+(Math.abs(shape.percent)<.005?shape.percent.toExponential(2):number(shape.percent,2))+'%';
  const airflow=showWind?'<div id="cadWind" class="'+(reading.source?'':'waiting')+'" title="'+esc(saved?'VSM 存档读数，未验证本次 F5 解算':reading.source?'工作台独立试算，非原厂解算结果':'暂无风量结果')+'">'+
    windBasis+'<span>'+reading.source+'风向</span><b'+(reading.sign?' id="cadFlowDirection"':'')+'>'+esc(reading.wind)+'</b>'+
    (reading.source?'<span>'+reading.source+'风量</span><b class="cad-reading-q">'+esc(reading.value)+'</b><small>'+(saved?'VSM 读数 · 未核对本次 F5 解算':'工作台试算 · 未核对原厂解算')+'</small>':'')+'</div>':'';
  const windMode=!!hub?.wind?.(),withWind=windInspector&&(showWind||s.control||mayPlace()||windMode);
  const settings=withWind?block('通风设置',windBasis+'<div id="windInspector"></div>','wn-wind'):'';
  $('detail').innerHTML=(windMode?settings:'')+heading(s.role==='external'?'边界属性':'巷道属性',tag(s.length_editable?'自由端':'连接段',s.length_editable?'ok':''))+
    block('','<div class="row"><div class="big cut" title="'+esc(label)+'">'+esc(label)+'</div>'+ic('focus','aim','定位到这段井巷','framed')+
      btn('cadQuick','','more','icon framed','巷道快捷操作','id="cadQuick" aria-label="巷道快捷操作" aria-haspopup="dialog"')+'</div>'+
      (caption?'<p class="cad-caption">'+esc(caption)+'</p>':'')+
      '<div class="pills">'+tag(s.equivalent?'等效通风断面':rect?'矩形断面':s.profile||'报告断面')+tag(slope)+'</div>'+
      '<div class="cad-reading">'+row('轴线方向',reading.axis)+airflow+'</div>'+
      (model.report_air&&model.report_air.surface_elevation_m==null?note('地表未声明，不能沿用模板环境。','warnbox'):'')+
      (s.role==='external'?note('外部计算边界 · 仅作示意，不计入实体长度和体积。','warnbox'):
        s.role?note((s.role==='added'?'补充实体井巷':'源井巷　'+airRole(s))+'　·　'+(model.report_air.variant==='air'?'通风方案':'实体井巷版')):'')+
      btn('cadStack','<span></span><small>按标高选</small>','layers','','按标高切换当前视角下的巷道，或按住 Alt 点选',
        'id="cadStackButton" aria-haspopup="dialog" hidden')+
      '<div class="cad-object-row">'+(canEdit&&s.role!=='external'?btn('cadMove','移动巷道<kbd>M</kbd>','move','full cad-start','拖动起点、终点或整段巷道，按 M 开始','id="cadStart"'):'')+
      btn('cadStyle',sw(view.cad?.tint('v'+selected)||tint(s))+'<span>外观</span>','','framed','颜色、透明度与线框','id="cadStyleOpen"')+'</div>'+
      (hub?.fromReport?.()||'')+(links?'<details id="cadLinks"><summary>全矿与方案联动</summary>'+links+'</details>':''),'cad-object')+
    block('巷道参数'+(canEdit&&rect?btn('coords','节点坐标','pen','link'):''),
      '<p id="cadGeometryHint" role="status" hidden></p>'+
      '<div class="pair" id="editValues">'+num('length_m','轴长 / m',s.length_editable)+num('k_kg_m3','摩擦系数 / kg·m⁻³',true)+
      num('width_m',(s.equivalent?'等效':'')+'宽 / m',rect)+num('height_m',(s.equivalent?'等效':'')+'高 / m',rect)+'</div><div id="mineProfile"></div>'+
      (canEdit&&rect?'<div class="gap"></div>'+btn('routeOpen','图上改线 · 调坡','pen','framed full','平面、立面和沿线纵断面'):'')+
      (canEdit?'<div id="editControls" hidden><div class="draft-owner" role="status">未提交 · '+esc(session.session)+' · V'+String(selected).padStart(3,'0')+'<br>当前输入仅保留在本窗口</div>'+
        '<div class="draft-line"><span>本版差值 · 点按恢复</span><button type="button" id="holdOriginal" aria-pressed="false" title="按住或长按空格查看此版本保存的数值，松开继续编辑">按住看原值</button></div>'+
        '<div id="draftDiff" aria-live="polite"></div>'+field(session.teaching?'说明（选填）':'变更依据（必填）',txt('reason','记录这次调整',256))+
        '<div class="gap"></div>'+btn('previewForm','预览差异 · 可另建方案','layers','framed full')+
        '<div class="gap"></div><div class="row">'+btn('cancelEdit','撤销输入','','framed')+btn('commit','生成新版','check','primary')+'</div></div>'+
        '<p class="muted" id="editHint">'+(s.length_editable?(rect?'可直接修改轴长和摩擦系数。':'只改工作副本的轴长和摩擦系数，报告原件保留。'):rect?'调整节点坐标可联动连接段。':'报告原件只读。此处可调摩擦系数，移动巷道须另建方案。')+'</p>':
        !session&&!snapshot?btn('new','新建方案后编辑','plus','framed full'):'')+
      (s.equivalent?note('等效通风宽高仅用于风网。开挖轮廓以报告断面为准。','warnbox'):''))+
    block(saved?'存档与试算核对':Number.isFinite(value)?'独立风网试算':'风量记录',
       '<div id="cadReading">'+windBasis+(s.fixed_flow_m3s!=null?tag('固定风量'):'')+
       (Number.isFinite(value)?row(saved?'VSM 存档':'独立试算',flowValue(value)):note('暂无风量结果。'))+
       (saved&&Number.isFinite(s.independent_m3s)?row('独立试算',flowValue(s.independent_m3s))+
        row('绝对差',flowValue(Math.abs(value-s.independent_m3s))):'')+'</div>'+
       (canEdit&&mayTest()?btn('f5-start','复测 F5 · 核对存档','wind','framed full'):''),'dataStop')+
    (windMode?'':settings)+
    block('三端对应',row('3DMine',s.axis_layer)+row('Ventsim','ID '+s.airway_id)+row('SolidCraft',s.body)+
      basis('按已保存断面计量，未计入当前输入')+row('断面积',number(s.mesh_area_m2,2)+' m²')+
      (s.role!=='external'&&!(session?.example==='yunxiu_air'&&s.airway_id>=239)&&s.prism_m3!=null?
        row('直棱柱体积',number(s.prism_m3,2)+' m³'):'')+
      (canEdit?btn('quantities','交叠与合并体积','cube','framed full','按已保存的工程原生断面复核'):'')+
      (s.length_editable?row('长度参数',s.length_parameter):''),'props')+
    block('起止点 · 东 / 北 / 高','<div class="mono">'+esc(val(s.start_m))+'<br>'+esc(val(s.end_m))+'</div><p class="muted">'+esc(model.z_datum)+'</p>')+
    adjacent(s);
  bindOriginal();drawMineProfile();mountWindInspector(s,canEdit);
  cadList(view.cad,false);
}
function draftRows(){
  const s=activeRow(),rows=[];
  for(const el of $('detail').querySelectorAll('[data-edit]:not([readonly]),[data-geometry-edit]')){
    const key=el.dataset.edit,base=s[key],d=window.MineSegments.editDiff(base,val(base),el.value,el.valueAsNumber);
    if(d)rows.push({el,key,base,...d});
  }
  return rows;
}
function editAudit(){
  drawMineProfile();revealMineDimensions();
  const rows=draftRows(),list=$('draftDiff');
  for(const label of $('detail').querySelectorAll('.mp-basis'))label.hidden=!rows.length;
  list.replaceChildren();
  const s=activeRow(),r=rows.find(x=>x.key==='length_m'),preview=r&&window.MineView.proposedAxis(s,r.value);
  if(r&&!preview)r.invalid=true;
  view.lengthDraft=preview?{row:s,preview}:null;view.draw();
  for(const el of $('editValues').querySelectorAll('[data-edit]'))el.parentElement.classList.toggle('altered',rows.some(x=>x.el===el));
  const symbols={length_m:'轴长',width_m:'宽',height_m:'高',k_kg_m3:'摩擦系数'};
  for(const r of rows){
    const b=document.createElement('button'),k=symbols[r.key];
    b.type='button';b.dataset.undoField=r.key;b.className='framed';
    b.textContent=k+' '+(r.invalid?'待修正':r.caption+(r.key==='k_kg_m3'?'':' m'))+' ↶';
    b.title='仅恢复'+k+' · 本版原值 '+r.base+(r.invalid&&r.key==='length_m'?' · 允许 0.00001 至 100000 m':'');
    b.setAttribute('aria-label',b.title);
    b.onclick=()=>{
      r.el.value=val(r.base);r.el.focus();
      editAudit();
    };
    list.append(b);
  }
  if(!rows.length){
    list.textContent='输入与本版相同';
    if(!latest&&!$('reason').value){draft=false;$('editControls').hidden=true;$('editHint').hidden=false;}
  }
  for(const b of $('editControls').querySelectorAll('[data-do=commit],[data-do=previewForm]'))
    b.disabled=!rows.length||rows.some(x=>x.invalid);
}
function bindOriginal(){
  const hold=$('holdOriginal');
  if(!hold)return;
  const pair=$('editValues');
  let pointer=null;
  function press(active){
    pair.classList.toggle('show-base',active);drawMineProfile();
    if(view.lengthDraft){view.lengthDraft.held=active;view.draw();}
    hold.setAttribute('aria-pressed',String(active));
    hold.textContent=active?'本版原值':'按住看原值';
  }
  const stop=()=>{pointer=null;press(false);};
  hold.onpointerdown=e=>{
    if(!e.isPrimary||e.button!==0)return;
    try{hold.setPointerCapture(e.pointerId);}catch{}
    pointer=e.pointerId;press(true);
  };
  hold.onpointerup=hold.onpointercancel=hold.onlostpointercapture=hold.onpointerleave=e=>{
    if(e.pointerId===pointer)stop();
  };
  hold.oncontextmenu=e=>e.preventDefault();
  hold.onkeydown=e=>{
    if(e.key==='Escape')stop();
    if(e.key===' '||e.key==='Enter'){e.preventDefault();press(true);}
  };
  hold.onkeyup=e=>{if(e.key===' '||e.key==='Enter')stop();};
  hold.onblur=hold._release=stop;
}
function releaseOriginal(){$('holdOriginal')?._release?.();}
on(window,'blur',releaseOriginal);
on(document,'visibilitychange',releaseOriginal);
function captureChanges(){
  const changes=draftRows().map(({key,value,invalid})=>{
    if(invalid)throw Error('所有长度和系数须填写正数。');
    return {airway_id:activeRow().airway_id,field:key,value};
  });
  if(!changes.length)throw Error('当前输入与原数值一致。');
  window.MineCAD.checkGeometry(view.cad,model,changes);
  return changes;
}
function coords(){
  if(draft)return toast('请先完成面板中的参数修改。',true);
  const s=activeRow();
  editBaseline=session.revision;
  const inputs=(p,k)=>'<div class="pair triple">'+p.map((v,j)=>field(['东 E','北 N','高 Z'][j],
    '<input type="number" step="any" id="'+k+j+'" value="'+v+'">')).join('')+'</div>';
  modal('编辑节点坐标 · m','<h3>起点 '+esc(s.start_node)+'</h3>'+inputs(s.start_m,'a')+
    '<h3>终点 '+esc(s.end_node)+'</h3>'+inputs(s.end_m,'b')+
    note('同一节点连接的全部风路会随坐标移动。新增交点、重叠或断开时停止。')+
    field(session.teaching?'修改说明':'变更依据（必填）',txt('coordReason','输入调整说明',256)),cancel+btn('previewCoords','预览差异','','framed')+btn('saveCoords','校验并生成新版','check','primary'));
}
function coordChanges(){
  const s=activeRow(),changes=[];
  for(const [k,field] of [['a','start_m'],['b','end_m']]){
    const value=[0,1,2].map(i=>$(k+i).valueAsNumber);
    if(!value.every(Number.isFinite))throw Error('请填写完整坐标。');
    if(value.some((x,i)=>x!==s[field][i]))changes.push({airway_id:s.airway_id,field,value});
  }
  if(!changes.length)throw Error('坐标未变化。');
  window.MineCAD.checkGeometry(view.cad,model,changes);
  return changes;
}
async function unpack(bytes,key){
  if(globalThis.crypto?.subtle&&key){
    const sum=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
    if(Array.from(sum,x=>x.toString(16).padStart(2,'0')).join('')!==key)throw Error('道路数据校验失败，请重新读取。');
  }
  const data=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
  if(data.schema!=='mining-road-view/1'||!data.sections?.length||data.points.length%3||
     data.points.length!==3*data.check.shared_vertices||!data.points.every(Number.isFinite)||
     !data.groups.every(g=>/^[a-z0-9_-]{1,36}$/i.test(g.key)&&Array.isArray(g.rgb)&&g.rgb.length===3&&
      g.rgb.every(x=>Number.isInteger(x)&&x>=0&&x<=255)&&g.faces.length%3===0&&
      g.faces.every(i=>Number.isInteger(i)&&i>=0&&i<data.check.shared_vertices)))throw Error('道路三维数据与本版不匹配。');
  return data;
}
const b64=data=>Uint8Array.from(atob(data),c=>c.charCodeAt(0));
async function loadRoad(item,present=showRoad){
  if(!item)return roadEmpty();
  if(roadCache&&roadCache.pin===item.sha256){const v=await call('open_road',item);return present({...item,folder:v.info.folder},roadCache.data);}
  const r=await call('open_road',item),bytes=new Uint8Array(r.bytes);
  for(let offset=0;offset<r.bytes;){
    const chunk=await call('road_chunk',{key:r.key,offset,size:child?140*1024:512*1024});
    const piece=b64(chunk.base64);
    if(chunk.offset!==offset||!piece.length)throw Error('道路资源已变化，请重试。');
    bytes.set(piece,offset);offset+=piece.length;
    $('task').textContent='加载道路模型  '+Math.round(100*offset/r.bytes)+'%';
  }
  const data=await unpack(bytes,r.key);
  roadCache={pin:item.sha256,data};present({...item,folder:r.info.folder},data);
}
function roadEmpty(){
  kind='road';model=null;currentRoad=null;roadItem=null;view.clear();
  $('tree').innerHTML=heading('道路图层')+block('',note('导入后可控制路面、边沟、边坡等图层。'));
  $('detail').innerHTML=heading('项目数据')+block('输入要点','<p>选择同一项目的 Prj、PM 或 3DR 文件，配套数据应放在同一目录。</p>'+note('可读取路线、设计横断与原地面数据。仅有平面 DWG 时需先补齐高程和横断。'));
  $('empty').innerHTML=icon('road')+'<h2>导入纬地道路</h2><p>从平面线形和设计横断生成三维曲面，按桩号核对设计线与原地面。</p>'+btn('new','选择项目','plus');
  $('empty').hidden=false;bar();statusNote();footer();shortcuts();
}
function showRoad(item,data,initialIndex=0){
  // Let the project shelf save the previous mine selection before dropping the session.
  if(hub){hub.observe('roads',item.name);session=null;}
  kind='road';currentRoad=data;roadItem=item;track=false;model=null;
  $('empty').hidden=true;$('profile').hidden=false;$('track').classList.remove('active');
  index=initialIndex;$('slider').max=data.sections.length-1;
  view.road(data,index);
  window.MineCAD.road(view,item.name,paint);
  titleText(data.name,'设计横断 · 东 / 北 / 高');
  const a=data.check;
  $('tree').innerHTML=heading('道路图层',tag(data.groups.length))+
    block('',data.groups.map(g=>check(g.key,g.name,paint(g),count(g.faces.length/3))).join(''))+
    block('参照',check('trace','路线中线','#eddfac')+check('gaps','待核断面','#ff8a65')+
        (data.contours?.length?check('ground','地形等高线','#97bcb4'):'')+check('grid','参考网格'))+
    block('道路模型',row('桩号长度',number(a.plan_m/1000,3)+' km')+row('横断面',count(a.station_count))+
      row('三角面',count(a.triangles))+row('顶点',count(a.shared_vertices)),'metrics')+
    block('','<p class="muted">开放曲面，不能直接作为闭合体计算土石方量。</p>');
  $('legend').innerHTML=legend('trace','#eadfb2','中线')+legend('gaps','#fc8e69','待核')+
    (data.contours?.length?legend('ground','#96b8b4','等高线'):'');
  bar();statusNote();footer();setStation(index,false,false);shortcuts();
}
let longitudinal=false,profilePointer=null;
const profileCanvas=$('section');
$('track').insertAdjacentHTML('beforebegin','<div id="sectionModes" role="group" aria-label="断面视图">'+
  '<button type="button" data-chart-mode="cross" aria-label="横断面" aria-pressed="true" title="核对设计线与原地面">横断</button>'+
  '<button type="button" data-chart-mode="route" aria-label="纵断面" aria-pressed="false" title="查看中桩高程，拖动定位断面">纵断</button></div>');
function switchProfile(route,remote=false){
  if(kind!=='road'||!currentRoad||busy&&!remote)return;
  longitudinal=route;hub?.profile?.(route);
  $('profile').classList.remove('collapsed');
  for(const b of $('sectionModes').querySelectorAll('button'))b.setAttribute('aria-pressed',String((b.dataset.chartMode==='route')===route));
  profileCanvas.setAttribute('aria-label',route?'中桩高程纵断面。拖动定位，左右键切换，Home 和 End 跳至首尾。':'设计线与原地面横断面');
  profileCanvas.title=route?'拖动选择原始桩号，双击定位到三维图。横纵比例自动适配。':'';
  profileCanvas.classList.toggle('longitudinal',route);
  profileCanvas.tabIndex=route?0:-1;
  drawProfile();
  if(!remote)hub?.selectionChanged();
}
$('sectionModes').onclick=e=>{
  const b=e.target.closest('[data-chart-mode]');
  if(b)switchProfile(b.dataset.chartMode==='route');
};
function drawProfile(){
  if(!currentRoad||kind!=='road'||!profileCanvas.clientHeight)return;
  if(longitudinal)window.MineRoadProfile.draw(profileCanvas,currentRoad,index);
  else profile(profileCanvas,view.section);
}
function scrubProfile(e,focus=false){
  if(busy||!longitudinal||kind!=='road'||!currentRoad)return;
  const j=window.MineRoadProfile.hit(profileCanvas,currentRoad,e.clientX);
  if(!Number.isInteger(j)||j===index&&!focus)return;
  setStation(j,focus);
}
profileCanvas.onpointerdown=e=>{
  if(!longitudinal||e.button!==0||!e.isPrimary||busy||!currentRoad||kind!=='road')return;
  e.preventDefault();
  profilePointer=e.pointerId;profileCanvas.setPointerCapture(e.pointerId);
  profileCanvas.focus({preventScroll:true});scrubProfile(e);
};
profileCanvas.onpointermove=e=>{
  if(e.pointerId!==profilePointer||!longitudinal||kind!=='road')return;
  const j=window.MineRoadProfile.hit(profileCanvas,currentRoad,e.clientX);
  if(Number.isInteger(j))scheduleStation(j);
};
profileCanvas.onpointerup=e=>{
  if(e.pointerId!==profilePointer)return;
  profilePointer=null;
  if(slideFrame){cancelAnimationFrame(slideFrame);slideFrame=0;}
  scrubProfile(e);
};
profileCanvas.onpointercancel=profileCanvas.onlostpointercapture=e=>{if(e.pointerId===profilePointer)profilePointer=null;};
profileCanvas.ondblclick=e=>scrubProfile(e,true);
profileCanvas.onkeydown=e=>{
  if(!longitudinal||busy||e.isComposing||e.altKey||kind!=='road'||!currentRoad)return;
  if(e.key==='Home'||e.key==='End'){e.preventDefault();e.stopPropagation();setStation(e.key==='Home'?0:currentRoad.sections.length-1);}
};
let upcomingStation=0;
function scheduleStation(next){
  upcomingStation=next;
  const owner=currentRoad;
  if(!slideFrame)slideFrame=requestAnimationFrame(()=>{
    slideFrame=0;
    if(!busy&&kind==='road'&&currentRoad===owner)setStation(upcomingStation);
  });
}
const gapText=v=>Number.isFinite(v)?window.MineRoadProfile.formatElevation(v,true)+' m':'无数据';
let slideFrame=0,roadPane=null;
function exportEnds(data,filter){
  if(snapshot||busy||kind!=='road'||currentRoad!==data||!roadItem)return;
  const args={kind:'road_ends',workspace_id:home.workspace_id,name:roadItem.name,sha256:roadItem.sha256,...filter};
  run('核对道路并导出待核端点',async()=>{
    const result=await call('export',args);
    if(result.count!==filter.count||result.source!==args.sha256)throw Error('清单来源发生变化，请重新载入道路。');
    const scope=({left:'左侧',right:'右侧',all:'两侧'})[filter.side]+' · '+
      ({high:'原地面较高',low:'原地面较低',unknown:'缺地面',all:'全部高差'})[filter.sign];
    modal('待核端点清单',note(args.name+' · '+scope+' · 已导出 '+result.count+' / '+data.gaps.length+' 个待核端点。清单含桩号、侧别、横向偏距、设计与原地面高程及高差。','okbox')+
      pathRow(result.file)+'<h3>文件摘要</h3>'+pathRow(result.sha256),
      (native?btn('reveal','打开导出目录','folder','framed','打开导出目录','data-target="export"'):'')+btn('close','完成','','primary'));
  });
}
function roadInspector(data){
  const panel=$('detail'),a=data.check;
  const value=(label,id)=>'<div class="row"><span>'+label+'</span><b id="'+id+'"></b></div>';
  panel.innerHTML=heading('断面核对','<span class="tag" id="roadIndex"></span>')+
    block('','<div class="row"><div class="big" id="roadStation"></div>'+ic('focus','aim','定位当前桩','framed')+'</div>'+
      '<div id="roadExact" hidden></div><div class="gap"></div>'+value('中桩设计高程','roadZ')+value('中桩原地面','roadGround')+
      value('中桩高差','roadDelta')+'<div class="gap"></div>'+value('东坐标','roadE')+value('北坐标','roadN')+
      value('左 / 右点数','roadPoints'),'props road-metrics')+
    block('端点高差<span class="tag" id="roadChecked"></span>',value('左侧','roadL')+value('右侧','roadR')+
      '<p class="muted">高差取原地面减设计高程。中桩和两端分别取值，缺测处不插值。</p>','props')+
    block('未接合端'+tag(a.ground_checked?data.gaps.length:'—',data.gaps.length?'alert':''),'<div id="roadGapTable"></div>','dataStop')+
    block('路线范围',row('起点',station(a.first))+row('终点',station(a.last)),'props');
  panel.scrollTop=0;
  const host=$('roadGapTable'),alerts=new Set(view.gapIndices);
  const table=window.MineRoadReview.table(host,data,view.gapIndices,{
    station,gapText,btn,note,option,jump:j=>{if(!busy&&kind==='road'&&currentRoad===data)setStation(j,true);},
    save:snapshot?null:filter=>exportEnds(data,filter)
  });
  return {data,host,alerts,table};
}
function setStation(i,focus=false,share=true){
  if(slideFrame){cancelAnimationFrame(slideFrame);slideFrame=0;}
  if(!currentRoad||kind!=='road'||!Number.isFinite(i))return;
  index=Math.min(currentRoad.sections.length-1,Math.max(0,Math.round(i)));
  view.select(index);if(focus||track)view.focus(!focus);
  const data=currentRoad,p=view.section,w=p.centreWorld,a=data.check;
  const label=station(p.chain);
  $('slider').value=index;$('slider').setAttribute('aria-valuetext',label);
  finishStationEdit();
  $('chainage').title=stationCaption(data,index)+' · Ctrl+F 输入桩号或米数，按 [ 或 ] 跳转待核断面';
  $('chainage').value=label;
  if(roadPane?.data!==data||!roadPane.host.isConnected)roadPane=roadInspector(data);
  const needs=roadPane.alerts.has(index),coverage=a.ground_checked&&[p.dl,p.dr].every(Number.isFinite);
  $('roadIndex').textContent=(index+1)+' / '+a.station_count;
  $('roadStation').textContent=label;
  const exact=$('roadExact');
  exact.hidden=!stationCoincides(data,index);
  exact.textContent=exact.hidden?'':'原始里程 '+p.chain+' m · 同名桩号';
  const profile=window.MineRoadProfile,reading=profile.reading(data,index);
  const elevation=(v,sign=false)=>Number.isFinite(v)?profile.formatElevation(v,sign)+' m':'缺测';
  $('roadZ').textContent=elevation(reading?.design??w[2]);
  $('roadGround').textContent=elevation(reading?.ground);
  $('roadDelta').textContent=elevation(reading?.difference,true);
  for(const k of ['roadGround','roadDelta'])$(k).classList.toggle('unread',!Number.isFinite(reading?.ground));
  $('roadE').textContent=number(w[0],3);$('roadN').textContent=number(w[1],3);
  $('roadPoints').textContent=data.sections[index][2]+' / '+data.sections[index][3];
  $('roadChecked').textContent=needs?'待核':coverage?'已对照':'缺地面';
  $('roadChecked').className='tag '+(needs?'alert':coverage?'ok':'');
  $('roadL').textContent=gapText(p.dl);$('roadR').textContent=gapText(p.dr);
  roadPane.table.select(index,focus);
  drawProfile();
  if(share)hub?.selectionChanged(focus?'station':undefined);
}
new ResizeObserver(drawProfile).observe($('section'));
function draftGuard(){
  if(mover.current())throw Error('请先预览巷道调整，或按 Esc 退出移动。');
  if(draft)throw Error('当前还有未提交的输入。请先生成新版或撤销输入。');
}
async function loadSession(name,keep=false){
  const data=await call('state',{session:name,inspect:true,verify:true,include:true});
  showState(data,keep);
}
async function loadHome(t,first=false){
  home=await call('home');channel();
  const launch=first&&!t&&(native&&document.body.dataset.follow?
    {session:new TextDecoder('utf-8',{fatal:true}).decode(b64(document.body.dataset.follow)),airway_id:Number(document.body.dataset.airway),live:document.body.dataset.live==='1',facilities:document.body.dataset.facilities==='1',exercise:document.body.dataset.exercise}:
    side&&home.initial_follow);
  if(launch)t={session:launch.session};
  // Host notifications can arrive while the initial directory request is in flight.
  // Consume only the most recent target. A later request remains queued during state loading.
  // Only session and road targets belong here. Reports and examples are replayed by waiting().
  if(target&&!target.project&&!['linxi_air','yunxiu'].includes(target.example)){t=target;target=null;}
  if(t?.road){
    const item=home.roads.find(s=>s.name===t.road);
    if(!item)throw Error('未找到该道路项目。');
    await loadRoad(item);
  }else if(t?.session||home.sessions.length){
    await loadSession(t?.session||home.monitored||home.sessions[0].session,true);
    if(launch?.live&&launch.session===t?.session||t?.live_revision&&!snapshot){
      const req=launch?.live?launch:t,n=req.airway_id;
      if(!mayFollow()||(req.facilities?!mayPlace():MineLive.message(session))||!Number.isInteger(n)||!model.segments.some(s=>s.airway_id===n))
        throw Error('未进入即时联动。请核对风路编号、版本和待处理的保存。');
      if(req.live_revision&&(req.revision!==session.revision||req.source_sha256!==session.source_sha256||req.version_no!==session.no))
        throw Error('发布版已变化，不能直接定位旧草稿。');
      selectSegment(n);view.focus();
      await realtime.open(session,n,req.live_revision,!!req.facilities,req.exercise);
    }else if(launch&&launch.session===t?.session){
      const id=launch.airway_id;
      if(session?.session===launch.session&&MineLive.capable(session)&&!MineLive.message(session)&&
         Number.isInteger(id)&&id>0&&id<=238&&model.segments.some(r=>r.airway_id===id)){
        selectSegment(id);view.focus();
        await examples.locate(session,activeRow(),true);
      }else toast('全矿跟随尚未开启。请核对指定方案、井巷编号和待处理的保存。',true);
    }else if(t?.session&&t.follow_revision&&!snapshot){
      if(t.follow_revision!==session?.revision||t.source_sha256!==session?.source_sha256||
         t.version_no!==session.no||!Number.isInteger(t.airway_id)||t.airway_id>238||
         !MineLive.capable(session)||MineLive.message(session))throw Error('方案或副本有变化，请复核后重新进入全矿跟随。');
      if(!model.segments.some(s=>s.airway_id===t.airway_id))throw Error('没有对应的实体井巷。');
      selectSegment(t.airway_id);view.focus();
      await examples.locate(session,activeRow(),true);
    }else if(t?.session&&t.alignment&&!snapshot){
      try{
        const line=await call('route_open',{session:t.session,alignment:t.alignment});
        if(line.session!==session.session||line.revision!==session.revision)throw Error('方案已变更，改线草案未打开。');
        selectSegment(line.airway_id);view.focus();plans.openRoute(line);
      }catch(err){fail(err);}
    }else if(t?.session&&Number.isInteger(t.airway_id)){
      if(!model.segments.some(s=>s.airway_id===t.airway_id))throw Error('当前方案中未找到指定风路。');
      selectSegment(t.airway_id);view.focus();
    }
  }else if(home.roads.length)await loadRoad(home.roads[0]);
  else showState(await call('preview'));
}
async function refresh(){
  if(kind==='mine'&&session)await loadHome({session:session.session});
  else if(kind==='road'){
    if(!stationReady('刷新'))return;
    const prior=home,road=currentRoad,source=roadItem,project=hub?.current();
    const ready=()=>kind==='road'&&home===prior&&road===currentRoad&&source===roadItem&&
      project===hub?.current()&&stationReady('刷新');
    const fresh=await call('home');
    if(!ready())return;
    const item=fresh.roads.find(r=>r.name===source?.name)||(hub?hub.filter('roads',fresh.roads)[0]:fresh.roads[0]);
    roadCache=null;
    if(!item){home=fresh;return roadEmpty();}
    await loadRoad(item,(row,data)=>{
      if(!ready())return;
      // Displayed millimetres can coincide. Keep the original section only on the same source.
      const keep=road&&source?.sha256&&source.sha256===row.sha256&&source.name===row.name&&
        fresh.workspace===prior.workspace&&fresh.workspace_id===prior.workspace_id&&
        (!hub||fresh.projects?.find(g=>g.roads?.includes(row.name))?.name===project)&&
        data.sections[index]?.[0]===road.sections[index][0];
      home=fresh;showRoad(row,data,keep?index:0);
    });
  }else await loadHome();
}
function dualTeaching(){return !!hub&&!!home?.projects?.some(g=>g.lesson==='pit');}
let roadImport=null;
function roadConflict(data,name,owner){
  const key=name.toLowerCase(),same=n=>n.toLowerCase()===key;
  if(owner){
    const targets=data.projects?.filter(g=>g.name.toLowerCase()===owner.toLowerCase());
    if(targets?.length!==1||targets[0].name!==owner)return '目标项目已变化，请刷新后重新导入。';
  }
  if(data.roads?.some(r=>same(r.name)))return '已有同名道路，请更换成果名称。';
  const clash=data.projects?.find(g=>!(g.name===owner&&same(g.name))&&
    [g.name,...(g.members||[]),...(g.sessions||[])].some(same));
  return clash?'与项目「'+clash.name+'」或其成员重名，请更换成果名称。':'';
}
function chooseNew(target=kind){
  if(target==='road'){
    const owner=hub?.current()||null;
    const destination=owner?'拟归属当前项目「'+owner+'」。':'当前未指定项目，按新成果名称独立显示。';
    modal('从纬地项目生成三维道路',note(destination)+
      field('新成果名称',txt('newName','例如 矿区进场路 01'))+
      '<div id="roadNameHint" class="warnbox" role="status" hidden></div>'+
      (native?'<p>下一步在本机选择 Prj、PM 或 3DR，程序会读取同名的平面线形、设计横断和可用的地面资料。</p>':
       field('工作区内相对路径',txt('projectFile','例如 道路资料/进场路.Prj',240)))+
       pathRow(home.workspace)+
       note('新建成果目录，保留原项目。当前支持直线和圆曲线的连续桩号，断链或未支持的曲线会提示停止。'),
       cancel+btn('createRoad',native?'选择纬地文件并建模':'生成曲面','road','primary'));
    const input=$('newName'),hint=$('roadNameHint');
    roadImport={owner,workspace:home.workspace,token:home.workspace_id,input};
    input.oninput=()=>{
      hint.textContent=roadConflict(home,input.value.trim(),owner);
      hint.hidden=!hint.textContent;
      $('derror').hidden=true;
    };
    if(busy)dialogFocus=input;else input.focus();
    return;
  }
  const options=(dualTeaching()?'':option('demo','星岚教学矿 · 12 条风路'))+examples.options()+(home.batches||[]).map((b,k)=>option(k,b.name+' · '+b.count+' 段')).join('');
  modal('新建井巷方案',field('方案名称',txt('newName','例如 西翼调整方案 02'))+
    field('基础模型','<select id="seed" aria-describedby="newOwner">'+options+'</select>')+
    '<div class="note" id="newOwner" role="status"></div>'+
    '<div id="batchPin" hidden></div>'+note('为每个方案准备独立的工作副本，并核对可用的 3DMine、Ventsim 和 SolidCraft 文件。')+
    (home.batches?.length?'':note('要使用自己的工程，先将已复核的联合建模批次放进当前工作区。'))+
    pathRow(home.workspace),cancel+btn('create','创建并核对','plus','primary'));
  pinBatch=null;loadBatchPin();
  if(busy)dialogFocus=$('newName');else $('newName').focus();
}
function loadBatchPin(){
  const k=$('seed').value,el=$('batchPin');pinBatch=k==='demo'||examples.known(k)?null:home.batches[Number(k)];
  const current=hub?.current(),owner=$('newOwner');
  if(examples.known(k)){
    owner.textContent='教学方案将保存到「云岫铜矿」。'+
      (current&&current!=='云岫铜矿'?'创建后将离开「'+current+'」，打开教学方案。':'');
    el.hidden=false;el.innerHTML=examples.description(k);return;
  }
  owner.textContent=k==='demo'?'星岚教学方案通常按方案名显示，已有项目归属时沿用原归属。':
    pinBatch?.teaching?'教学批次沿用已有项目归属。没有归属时按方案名显示。':
    current?'将尝试把方案加入「'+current+'」。已有项目归属时保留原归属。':
    '已有项目归属时保留原归属，否则按方案名显示。';
  el.hidden=!pinBatch;el.innerHTML=pinBatch?'<small>当前检测到的清单摘要</small>'+pathRow(pinBatch.sha256)+
      field('请按原交接记录核对并输入 SHA-256',txt('pin','64 位摘要',64)):'';
}
async function saveRoad(name){
  const intent=roadImport;
  if(!intent)throw Error('请重新打开道路导入窗口。');
  const {owner,workspace,token,input}=intent,project=$('projectFile')?.value.trim();
  const ready=data=>roadImport===intent&&$('dialog')?.open!==false&&input===$('newName')&&input.value.trim()===name&&
    project===$('projectFile')?.value.trim()&&(hub?.current()||null)===owner&&
    home.workspace===workspace&&home.workspace_id===token&&data.workspace===workspace&&data.workspace_id===token;
  dialogFocus=input;
  if(!ready(home)||(owner&&!token))throw Error('项目或工作区已切换，请重新打开道路导入窗口。');
  const fresh=await call('home');
  if(!ready(fresh))throw Error('项目或工作区已切换，请重新打开道路导入窗口。');
  const conflict=roadConflict(fresh,name,owner);
  if(conflict)throw Error(conflict);
  const args={name,project};
  if(token)args.workspace_id=token;
  if(owner)args.owner=owner;
  const result=await call(native?'choose_road':'build_road',args);
  if(result.cancelled){$('derror').hidden=true;return;}

  // A successful build and a verified destination are separate outcomes.
  const folder=result.folder||workspace+'\\道路三维\\'+name;
  const saved='道路「'+name+'」已生成。';
  const expected=owner||name;
  function checked(data){
    if(!ready(data)||token&&result.workspace_id!==token)throw Error('项目或工作区已切换。');
    const rows=data.roads.filter(r=>r.name.toLowerCase()===name.toLowerCase());
    if(!result.sha256||rows.length!==1||rows[0].name!==name||rows[0].sha256!==result.sha256)
      throw Error('无法核对新成果摘要。');
    if(owner||hub||data.projects){
      const owners=data.projects?.flatMap(g=>(g.roads||[]).filter(n=>n.toLowerCase()===name.toLowerCase())
        .map(n=>({group:g,road:n})))||[];
      if(owners.length!==1||owners[0].road!==name)throw Error('无法确认唯一项目归属。');
      const g=owners[0].group;
      if(g.name!==expected)throw Error('当前目录显示在「'+g.name+'」，未加入「'+expected+'」。');
      if(expected===name){
        const independent=!(g.created||g.report||g.view||g.sessions?.length||g.members?.length||g.roads.length!==1);
        if(independent!==!owner)throw Error('同名项目在生成期间发生变化，请核对道路归属。');
      }
    }
    if(token&&(result.ownership_verified!==true||result.owner!==expected))
      throw Error(result.ownership_warning||'未能核实项目归属。');
    return rows[0];
  }
  try{
    const item=checked(await call('home'));
    let loaded;
    await loadRoad(item,(row,data)=>{loaded={row,data};});
    const latest=await call('home');
    checked(latest);
    if(!loaded||loaded.row.name!==name||loaded.row.sha256!==result.sha256)
      throw Error('无法核对已加载的道路。');
    home=latest;
    close();
    showRoad(loaded.row,loaded.data);
    toast(saved+(owner?'已加入「'+owner+'」。':'')+'共 '+count(result.station_count)+' 个横断面。');
  }catch(error){
    const warning=saved+(error.message||'归属核验失败。')+'请刷新项目目录核对，勿重复生成。';
    if(!ready(home))throw Error(warning+' 成果目录：'+folder);
    modal('道路已生成，未自动打开',note(warning,'warnbox')+pathRow(folder),btn('close','关闭','','primary'));
  }
}
async function saveNew(target){
  const name=$('newName').value.trim();
  if(!name){dialogFocus=$('newName');throw Error('请填写未使用的名称。');}
  if(target==='mine'){
    const key=$('seed').value;
    const args=examples.known(key)?{session:name,example:key}:{session:name,demo:key==='demo'};
    if(pinBatch){
      args.batch=pinBatch.name;args.expected_sha256=$('pin').value.trim().toLowerCase();
      if(args.expected_sha256!==pinBatch.sha256)throw Error('输入的摘要与本批次不符。');
    }
    const current=hub?.current();
    const data=await call('new',args);
    if(hub&&!data.teaching)await hub.bind('mine',name,data.source_sha256);
    close();
    const saved='方案「'+data.session+'」已创建。';
    try{home=await call('home');}
    catch{throw Error(saved+'请刷新项目目录查看归属。');}
    // Read membership before showState can add a provisional entry to the picker.
    const owners=home.projects?.filter(g=>g.sessions.includes(data.session))||[];
    if(hub&&owners.length!==1)throw Error(saved+'暂未确认项目归属，请刷新项目目录。');
    const owner=owners[0]?.name;
    showState(data);
    const location=owner?'已保存到「'+owner+'」→「巷道编辑」→「'+data.session+'」。':saved;
    if(!data.teaching&&current&&owner!==current)toast(location+'未加入「'+current+'」。',true);
    else toast(location+'可在“文件位置”中查看副本。');
    if(key==='yunxiu_west'&&data.example==='yunxiu_air'&&!MineLive.message(data)){
      selectSegment(88);view.focus();
      await examples.locate(data,activeRow(),true);
    }
  }else await saveRoad(name);
}
function history(){
  const records=session.history.slice().reverse().map(x=>{
    const joint=x.forked_from?.shared_geometry;
    const handoff=joint?note('共用几何 · '+joint.source.session+' 第 '+joint.source.no+' 版 → '+
      x.forked_from.session+' 第 '+x.forked_from.no+' 版。共用 '+joint.shared_axes+' 段，联动 '+joint.geometry_ids.length+
      ' 段。核对摘要 '+short(joint.preview_sha256)):'';
    const changes=Object.values(x.fields||{}).map(a=>'<p>'+esc(a.label)+'　'+esc(val(a.before))+' → '+esc(val(a.after))+'</p>').join('');
    return '<div class="record"><div class="row"><b>第 '+x.no+' 版　'+esc(names[x.source]||x.source)+'</b>'+
      (x.no===session.no?tag('当前','ok'):btn('restore','取回此版','history','framed','发布为新版本','data-no="'+x.no+'"'))+'</div>'+
      '<p>'+esc(x.reason)+'</p>'+handoff+
      (x.air_receipt?note('通风复测存档 · '+x.air_receipt.run_id+' · 接收摘要 '+short(x.air_receipt.return_sha256)+
       '。仅核对文件，未证明本次实机解算。'):'')+changes+'<small>'+esc(x.at.slice(0,19).replace('T',' '))+'　·　'+
      (x.external_m?'实体 '+number(x.physical_m,2)+' m　外部 '+number(x.external_m,2):number(x.total_m,2))+' m　·　'+
      short(x.sha256)+'</small><div class="plan-tools">'+
      (x.no===session.no?'':btn('compareHistory','与当前版对比','','link','与当前版对比','data-no="'+x.no+'"'))+
      btn('forkVersion','按此版另建方案','','link','按此版另建方案','data-no="'+x.no+'"')+'</div></div>';
  }).join('');
  modal('版本历史 · '+session.session,(session.no>60?note('显示最近 60 版。旧版仍保留，可直接输入版号。')+
    '<div class="row"><input type="number" min="1" max="'+(session.no-1)+'" id="oldNo" placeholder="历史版号">'+btn('restore','按版号取回','','framed')+'</div>':'')+
    records,btn('plans','方案对比','','framed')+btn('audit','逐版校验','check','framed')+btn('close','关闭','','primary'));
}
function paths(){
  const road=kind==='road';
  const location=road?roadItem.folder||home.workspace+'\\道路三维\\'+roadItem.name:session.working;
  const pathButton=(k,title)=>native?btn('reveal',title,'folder','framed',title,'data-target="'+k+'"'):'';
  let text=road?'<p>将 <code>3DMine/geometry.3dp</code> 与配套文件保存在一起。GLB 和 OBJ 按局部坐标导出，原点记录在 road.json 内。</p>':
   '<p>在相应软件中打开这里的工作副本。保存后核对同步状态。同步完成后，其他已打开的窗口需重新载入文件。</p>';
  text+=pathRow(location);
  if(!road){
    text+='<div class="gap"></div><div class="props">'+Object.entries(session.inputs).map(([k,v])=>row(names[k],v)).join('')+'</div>'+
      '<h3>第 '+session.no+' 版 · 只读成果</h3>'+pathRow(session.folder)+note('封存版本用于核对和取回。请只在工作副本内编辑。');
  }else text+='<h3>成果摘要</h3>'+pathRow(roadItem.sha256);
  modal(road?'道路成果位置':'文件位置 · '+session.session,text,
    (!road&&native&&session.inputs['3dmine']?btn('askOpenH','在 3DMine 中打开','cube','framed'):'')+
    (road?pathButton('road','打开成果目录'):pathButton('folder','版本目录')+pathButton('working','工作副本'))+btn('close','完成','','primary'));
}
async function reveal(target){
  await call('reveal',{target,session:session?.session,name:roadItem?.name,sha256:roadItem?.sha256});
}
function diff(){
  const s=session;
  if(s.state==='interrupted'){
    modal('检查中断的文件交接',note('将按版本记录核对已完成的写入。没有提交成功时，恢复已移走的文件，保留随后发生的新保存。','warnbox'),
      cancel+btn('recover','按交接记录恢复','history','primary'));return;
  }
  if(!s.pending.length){toast('副本与当前版匹配。');return;}
  const conflicting=Object.entries(s.conflicts||{});
  let html='<p>第 '+s.no+' 版 · '+esc(s.pending.map(x=>names[x]).join('、'))+'</p>';
  for(const [k,v] of Object.entries(s.errors||{}))html+=note((names[k]||k)+' · '+v,'warnbox');
  for(const [origin,items] of Object.entries(s.marker_moves||{})){
    for(const [node,change] of Object.entries(items)){
      const incident=model.segments.filter(a=>[a.start_node,a.end_node].includes(node)).map(a=>'V'+a.airway_id);
      html+='<h3>'+esc(names[origin]+' · 标记 '+node)+'</h3>'+row('原东、北、高 / m',change.before.join(' / '))+
        row('保存值 / m',change.after.join(' / '))+note('轴线保留原值。采用标记位置后将重建相连的 '+incident.join('、')+'。如误选请取消并在 H 版复核。','warnbox');
    }
  }
  const choose=s.pending.filter(k=>conflicting.every(([,field])=>k in field.proposals));
  if(conflicting.length){
    for(const [,p] of conflicting)html+='<h3>'+esc(p.label)+'</h3>'+row('原值',val(p.before))+Object.entries(p.proposals).map(([k,v])=>row(names[k],val(v))).join('');
    if(choose.length)html+=field('明确选择冲突字段来源，互不冲突的改动仍会合并','<select id="choice">'+option('','请选择来源')+choose.map(c=>option(c,names[c])).join('')+'</select>');
    else html+=note('没有一个来源覆盖全部冲突。请先核对并调整工作副本，再重新检查。','warnbox');
  }
  if(Object.keys(s.merged||{}).length){
    html+='<h3>可合并的修改</h3>';
    for(const [key,value] of Object.entries(s.merged)){
      const [type,id,attr]=key.split(':');
      const label=type==='node'?'节点 '+id+' 坐标':'风路 '+id+' '+({width:'宽度',height:'高度',k:'摩擦系数'})[attr];
      html+=row(label,val(value));
    }
  }
  if(s.unmapped?.length)html+=note(s.unmapped.map(k=>names[k]).join('、')+' 的保存没有可映射字段。发布后显示、图层和其他未映射设置可能恢复默认，现有回件会单独归档。','warnbox');
  if(s.observation?.length)html+=note('检测到 VSM 存档读数。若模型参数也发生变化，旧读数将作废。');
  if(s.state==='no_change')html+=note('未发现可发布的参数变化。可归档保存文件并还原当前副本。');
  html+=pathRow('本次核对 '+short(s.ticket));
  const accept=s.state==='ready'||s.state==='review'||(s.state==='conflict'&&choose.length);
  modal('核对软件保存',html,btn('confirmReset','归档并还原副本','','framed')+
    (accept?btn('sync',conflicting.length?'按选择合并':'发布新版','check','primary'):btn('close','关闭','','primary')));
}
async function verifyGeometry(changes){
  if(!changes?.some(c=>['start_m','end_m','length_m','width_m','height_m'].includes(c.field)))return;
  const cad=view.cad,src=model;
  await cad?.recheck?.();
  if(cad!==view.cad||src!==model)throw Error('模型已切换，请重新核对井巷。');
  window.MineCAD.checkGeometry(cad,src,changes);
  mover.checkFrames();
}
async function commit(mode,more={}){
  const before=session.no;
  if(mode==='edit')await verifyGeometry(more.changes);
  const args={session:session.session,revision:session.revision,mode,...more};
  if(['sync','resolve','reset'].includes(mode))args.ticket=session.ticket;
  const data=await call('apply',args);
  close();home.sessions=home.sessions.map(s=>s.session===data.session?{...s,no:data.no,revision:data.revision}:s);
  hub?.published(session,data);showState(data,true);toast(data.pending?.length?'已有另一笔保存等待核对。请先查看差异。':before===data.no?'已重新核对副本。':'已生成并核对第 '+data.no+' 版，原版本保留。');
}
function watchDialog(){
  const s=session;
  const intro=(home.monitored&&home.monitored!==s.session)?note('会停止本窗口对「'+home.monitored+'」的监听。','warnbox'):'';
  modal('开启保存监听',intro+'<p>仅监听「'+esc(s.session)+'」工作副本内的 '+Object.values(s.inputs).map(esc).join('、')+'。</p>'+
    '<h3>处理规则</h3><p>文件保存稳定后自动检查，合并可识别的改动，并在当前工作副本中更新对应文件。遇到冲突会保留各端文件并暂停该次交接。</p>'+
    note('同步仅传递支持的模型参数。显示和图层设置可能在重建后恢复默认，回件另存于交接记录。同步后已打开的原生窗口需要重新载入。旧存档风量随几何或参数变化失效。','warnbox')+
    note(native?'仅此窗口运行期间有效。关闭程序后停止监听。':'GPT 面板需保持连接。服务超过 120 秒未收到面板心跳时暂停。需要持续监听时可使用桌面版。'),
    cancel+btn('start','开启并同步','play','primary'));
}
async function monitor(enabled){
  const r=await call('watch',{session:session.session,enabled});
  session.monitor=r.monitor;home.monitored=enabled?session.session:null;
  close();bar();footer();statusNote();
  if($('yxCase')?.open)window.MiningCaseTick?.(session);
  toast(enabled?'已开启工作副本监听。':'监听已暂停。已开始的写入将完成或回退。');
}
async function poll(){
  if((hub&&!hub.main())||!appReady||snapshot||busy||polling||$('rt').open||$('dialog').open||!session||kind!=='mine'||document.hidden)return;
  polling=true;
  const before=session;
  let pulse;
  try{
    const body={session:before.session,include:false,inspect:false};
    let data=await call('state',body);
    if((hub&&!hub.main())||before!==session||busy||$('rt').open||$('dialog').open||kind!=='mine')return;
    pulse=true;
    if(data.revision!==before.revision){
      if(draft){latest=data;statusNote();return;}
      data=await call('state',{...body,include:true,inspect:true,verify:true});
      if((hub&&!hub.main())||before!==session||busy||$('rt').open||$('dialog').open||kind!=='mine'||draft)return;
      showState(data,true);toast(data.pending?.length?'版本已更新，另有一笔保存等待处理。':'已同步至第 '+data.no+' 版。其他软件可重新载入当前副本。');return;
    }
    if(data.ticket!==before.ticket||(data.state==='interrupted')!==(before.state==='interrupted')){
      if(data.pending.length&&!data.settling)data=await call('state',{...body,inspect:true});
      if((hub&&!hub.main())||before!==session||busy||$('rt').open||$('dialog').open||kind!=='mine'||data.revision!==before.revision)return;
      const {model:md,history}=session;session={...data,model:md,history};
      if(!draft)mineDetails();
    }else if(session.monitor.enabled===data.monitor.enabled&&session.monitor.elsewhere===data.monitor.elsewhere&&session.monitor.phase===data.monitor.phase&&session.monitor.error===data.monitor.error){
      if($('footerText').textContent.startsWith('正在重新检查'))footer();
      return;
    }else session.monitor=data.monitor;
    if(home.monitored===session.session&&!data.monitor.enabled)home.monitored=null;
    if(!$('project').matches(':focus'))bar();
    statusNote();footer();
  }catch(err){
    if(!busy&&session===before){
      pulse=false;
      $('footerText').textContent='正在重新检查工作副本 · '+err.message;
    }
  }finally{
    polling=false;
    if(pulse!==undefined&&!busy&&!draft&&kind==='mine'&&session?.session===before.session&&$('yxCase')?.open)
      window.MiningCaseTick?.(pulse?session:null);
  }
}
async function changeWorkspace(useDefault){
  const data=await call('workspace',{default:useDefault});
  if(data.cancelled){$('derror').hidden=true;return;}
  home=data;session=roadItem=roadCache=latest=null;channel();
  close();
  if(hub){if(!await hub.restore())await hub.choose('');}else await loadHome();
  toast('已切换本机工作区。');
}
async function saveView(){
  const data=await call('export',{kind,session:session?.session,revision:session?.revision,
    name:roadItem?.name,sha256:roadItem?.sha256});
  modal('已生成离线网页',note('单个 HTML 文件，双击即可浏览。网页内包含当前模型数值与坐标，请按项目资料要求保管。','okbox')+
    pathRow(data.file)+'<h3>SHA-256</h3>'+pathRow(data.sha256),
    (native?btn('reveal','打开导出目录','folder','framed','打开导出目录','data-target="export"'):'')+btn('close','完成','','primary'));
}
function quantities(number=null,sc=false,inspectSaved=false){
  if(!inspectSaved||mover.current())draftGuard();
  const previewOnly=!!(inspectSaved&&draft);
  if(previewOnly&&(sc||number!==null))throw Error('当前仅可查看已保存版本。');
  if(snapshot||kind!=='mine'||!session||latest||session.state!=='clean')throw Error('请先核对联用方案和工作副本，再复核井巷体积。');
  const args={session:session.session,revision:session.revision,revision_no:number??session.no,solidcraft:sc};
  const saved=selected;
  return run(sc?'用 SolidCraft 复查相交与合并体积':'读取原生断面并核对多重覆盖',async()=>{
    const data=await call('quantities',args);
    if(session?.revision!==args.revision||data.source.head!==args.revision||data.source.no!==args.revision_no)
      throw Error('计量版本发生变化，请先刷新。');
    modal('井巷工程量 · 第 '+data.source.no+' 版',
      (previewOnly?note('只读复核已保存版本，当前宽高和轴长输入尚未计入。关闭后可继续编辑。','warnbox'):'')+
      '<div id="qRoot" class="mq"></div>',btn('close','关闭','','framed'));
    $('dialog').classList.add('q-wide');
    const hooks={
      selected:saved,
      actions:node=>{
        if(previewOnly){node.textContent='已保存版 · 只读';return;}
        node.innerHTML='<select aria-label="选择计量版本" id="qEdition">'+session.history.slice().reverse().map(h=>
          option(h.no,'第 '+h.no+' 版'+(h.no===session.no?' · 当前':''),h.no===data.source.no)).join('')+'</select>'+
          '<button type="button" id="qVerify" title="使用已核验的本机命令行和临时总装副本">SolidCraft 复核</button>'+
          '<button type="button" id="qExport">导出复核包</button>';
        $('qEdition').onchange=e=>{
          const n=+e.target.value;e.target.value=String(args.revision_no);quantities(n);
        };
        $('qVerify').onclick=()=>quantities(data.source.no,true);
        $('qExport').onclick=()=>run('复算并导出计量图表',async()=>{
          const r=await call('quantity_export',{...args,quantity_sha256:data.quantity_sha256});
          modal('已导出井巷复核包',note('含交体定位图、分段计量、覆盖分布、接触待核、排除清单及数据。请按项目资料要求保管完整目录。','okbox')+
            pathRow(r.index)+'<h3>分段计量</h3>'+pathRow(r.csv)+'<h3>计量摘要</h3>'+pathRow(r.quantity_sha256),
            (native?btn('reveal','打开导出目录','folder','framed','打开导出目录','data-target="export"'):'')+btn('close','完成','','primary'));
        });
      }
    };
    if(!previewOnly&&data.source.no===session.no)hooks.jump=id=>{
      if(busy||!model.segments.some(s=>s.airway_id===id))return;
      close();selectSegment(id);view.focus();$('detail').scrollTop=0;
    };
    window.MineQuantities.mount($('qRoot'),data,hooks);
  });
}
function pageMode(){
  if(!hub?.navEnabled)return;
  const local=hub.independent();
  const row=(key,mark,title,tip,active)=>'<button type="button" data-do="'+key+'" class="pc-link-choice" aria-pressed="'+active+'">'+
    icon(mark)+'<span><b>'+title+'</b><small>'+tip+'</small></span>'+(active?icon('check'):'')+'</button>';
  modal('本窗口的页面联动','<div id="pcLinkChoices">'+
    row('linkPages','sync','跟随工作区','同一工作区同步项目、工具、方案、选中巷道、道路桩号及横纵断面。道路定位和全图操作会在两端同步。',!local)+
    row('isolatePages','layers','独立浏览','只在本窗口切换，方便在另一窗口对照图纸或方案。',local)+
    '</div><p class="pc-link-note">仅对本窗口生效。自由旋转和滚轮缩放保留在各自窗口。保存、监听和软件连接不受影响。</p>',
    btn('close','关闭','','framed'));
}
function more(){
  const option=(code,ic,label,desc)=>btn(code,'<span>'+label+'<small>'+desc+'</small></span>',ic,'tool',label);
  const actions=native?
   option('legacy-project','doc','独立报告工具','单独打开传统报告窗口')+
   option('legacy-suite','layers','联合建模','已有报告项目的多软件路线')+
   (dualTeaching()?'':option('legacy-practice','book','独立练习窗口','打开完整练习工具，可导出进度和查阅作答历史'))+
   option('switch','sync','切换工作区','仅更改本窗口，选择包含各项目的上级目录')+
   option('return','path','回到默认工作区','与默认 MCP 项目目录共用')+
   option('workspace','folder','打开工作区','使用本机资源管理器'):'';
  const exporting=(!hub||hub.main())&&(kind==='road'?roadItem:session)?option('export','copy','导出离线网页','在本机生成可独立浏览的三维模型'):'';
  const locations=(!hub||hub.main())&&(kind==='road'?roadItem:session)?option('paths','folder','文件位置',kind==='road'?'成果目录与核对清单':'工作副本与封存版本'):'';
  const planning=(!hub||hub.main())&&(kind==='mine'&&session)?option('plans','layers','方案与版本','预览批量修改、另建方案、对比差异与导出')+
    (model?.kind==='network'?option('routeOpen','pen','图上改线 · 调坡','拖动节点、平移路线、固定两端调坡与批量改断面'):'')+
    option('quantities','cube','井巷几何量复核','核对原生实体、交汇体积、重复量与合并体积')+
    option('share','sync','共用几何','在两个方案间核对节点和断面，保留各自的通风条件')+
    (mayFollow()?option('realtime','sync','即时联动','更新共享草稿，在桌面端连接 SolidCraft 参数副本')+
     option('history','history','历史版本','查阅已发布版本与取回记录')+option('refresh','sync','重新读取项目','核对磁盘上的最新版本'):'')+
    (mayPlace()?option('facilities','wind','通风设施','布置风门、密闭、调节风窗和风帘，试算前后变化'):'')+
    (mayTest()?option('f5-start','wind','Ventsim 复测','准备方案初值、核对 F5.vsm、将存档读数接收为新版'):'')+
    (session.kind==='report'?option('air-start','wind','补充风网','用 Word 补充井巷和边界，分开建立实体与通风方案'):''):'';
  const navigation=hub?.navEnabled?option('pageMode',hub.independent()?'layers':'sync','页面联动',
    hub.independent()?'本窗口独立浏览 · 设置跟随':'跟随工作区 · 设置独立浏览'):'';
  const drawings=cadSheets?.available(home.projects?.find(g=>g.name===hub?.current()))?option('pc-cad-sheet','doc','CAD 出图','平面、剖面与纵横断面，导出 DXF、PDF 和 DWG'):'';
  modal('工作区与工具',navigation+drawings+option('rep-home','doc','报告建模','从 Word 报告到方案图、原生文件和联用方案')+planning+
    (dualTeaching()?option('pc-lessons','book','教学项目','露天采场与运输道路 · 地下井巷与通风网络'):
    option('yunxiu','cube','云岫全矿','虚构案例 · 井下、工业广场、道路与 F5 对照')+option('classroom','book','练习中心','查找 128 题、交读数与文件、继续上次进度'))+
    locations+exporting+actions+(!planning.includes('data-do="refresh"')?option('refresh','sync','重新读取项目','检查当前方案与可用批次'):'')+
    option('selfCheck','check','非道路自检','用内置教学数据检查练习、3DP、实体映射与风网')+
    option('help','help','联用说明','支持的文件、方向与限制')+
    (side?option('stopPanel','x','关闭临时面板','停止本机侧栏与本窗口的监听，保留项目和历史'):'')+'<h3>本机工作区</h3>'+pathRow(home.workspace)+
    note((home.monitored?'当前监听 · '+home.monitored+'。':'')+'版本 '+(home.desk_patch||home.version)+' · 3DMine / Ventsim / SolidCraft / 纬地'));
}
function help(){
  modal('工作台使用说明',
    '<h3>观察模型</h3><p>窄屏可在主视图下切换列表、属性、风量，或在道路页切换图层、断面与待核项。左键拖动旋转，右键或 Shift 拖动平移，滚轮缩放。点选井巷或路线，双击定位。右击巷道或列表项可直接操作。按 Ctrl+F 查找巷道，D 量两点直距，L 改标注，F 看全图，1 至 4 切换视角。</p>'+
    (snapshot?'':('<h3>井巷保存联动</h3><p>选择教学方案后，先查看巷道长度和断面。打开“文件位置”查看工作副本。开启监听后只处理保存到约定文件的改动。</p>'+
       '<p>在矩形风网的几何与风阻面板选择“图上改线 · 调坡”。拖动金色节点或输入精确坐标，在路线页签继续添加相邻节点。坡度按水平投影累计。草案预览后可另建方案。</p>'+
       '<p>三端对应中的“交叠与合并体积”从保存的 3DMine 断面计算合并体积，支持按版本复核、交体定位与导出。可选的 SolidCraft 检查只在临时副本上运行。</p>'+
       '<p>在属性面板预览调整，或打开“历史 → 方案对比”来批量改参、另建独立方案，核对两次保存的差异。可导出逐段明细。另建方案的风量需要重新确认。</p>'+
       '<p>3DMine 接收已有轴线的坐标变化。Ventsim 检查风路标识、节点、断面与摩擦系数。SolidCraft 只回读符合条件的自由端长度参数。报告基准和拓扑保持不变。</p>'+
       '<p>发现冲突时先比较来源，核对后再选择或还原。历史只恢复几何与参数。切换到道路前可先暂停监听。</p>'))+
    '<h3>道路三维</h3><p>输入 K0+320 或米数，回车定位到最近一条实际横断。勾选参照层可查看地形或未接合端。横断图按窗口独立缩放横、纵轴，不能在屏幕上量取坡角。</p>'+
    note('工作台显示设计几何、文件读数与独立试算。原生解算、现场条件、拓扑和设计成果仍需核对，不能用于自动控制设备。','warnbox'),btn('close','知道了','','primary'));
}
function chooseLayer(key,on){
  if(!view.model)return;
  if(kind==='road'&&view.cad?.keyFor(key))view.cad.layers([[key,on]]);
  else view.layer(key,on);
  if(key==='nodes')labelButton();
  if(key==='axis'||key==='solid')view.meter?.recheck();
  for(const e of document.querySelectorAll('[data-layer]'))if(e.dataset.layer===key){
    if(e.tagName==='INPUT')e.checked=on;else{e.classList.toggle('off',!on);e.setAttribute('aria-pressed',String(on));}
  }
}
// Look up original section indices, never indices of a sampled profile or filtered list.
const roadLookup=new WeakMap();
function stationLookup(data){
  if(roadLookup.has(data))return roadLookup.get(data);
  const rows=[];
  for(let i=0;i<data.sections.length;i++){
    const m=data.sections[i]?.[0];
    if(Number.isFinite(m))rows.push({m,i});
  }
  rows.sort((a,b)=>a.m-b.m||a.i-b.i);
  const result={rows,byIndex:new Map(rows.map((p,j)=>[p.i,j]))};
  roadLookup.set(data,result);return result;
}
function stationCoincides(data,i){
  const {rows,byIndex}=stationLookup(data),j=byIndex.get(i);
  if(j==null)return false;
  return [rows[j-1],rows[j+1]].some(p=>p&&station(p.m)===station(rows[j].m));
}
function stationOffset(v){
  if(!Number.isFinite(v))return '';
  const abs=Math.abs(v);
  if(abs<1e-9)return '里程相同';
  if(abs<.0000005)return (v>0?'+':'−')+'<0.000001 m';
  return (v>0?'+':'−')+Number(abs.toFixed(6))+' m';
}
function stationOptions(data,text){
  const {rows}=stationLookup(data),value=window.MineRoadReview.chainage(text);
  const error=message=>({message,value,items:[],chosen:null});
  if(!Number.isFinite(value)||!rows.length)return error('请输入完整桩号或米数');
  const first=rows[0].m,last=rows.at(-1).m;
  const same=(a,b)=>Math.abs(a-b)<=Number.EPSILON*8*Math.max(1,Math.abs(a),Math.abs(b));
  const rounded=station(value),canonical=same(value,window.MineRoadReview.chainage(rounded));
  const exactLabel=m=>canonical&&station(m)===rounded;
  if(value<first&&!exactLabel(first)&&!same(first,value)||value>last&&!exactLabel(last)&&!same(last,value))
    return error('路线范围 '+station(first)+' 至 '+station(last));
  let lo=0,hi=rows.length;
  while(lo<hi){
    const mid=lo+Math.floor((hi-lo)/2);
    if(rows[mid].m<value)lo=mid+1;else hi=mid;
  }
  // Keep every row behind a rounded label. A sub-millimetre entry can disambiguate it.
  let left=lo,right=lo;
  while(left>0&&(exactLabel(rows[left-1].m)||same(rows[left-1].m,value)))left--;
  while(right<rows.length&&(exactLabel(rows[right].m)||same(rows[right].m,value)))right++;
  let items=rows.slice(left,right),message='',chosen=null;
  if(items.length){
    if(items.length>1)message='同一桩号有多个断面，请按序号选择';
    else chosen=items[0].i;
  }else{
    const a=rows[lo-1],b=rows[lo];
    if(!a||!b)return error('不在本路线内');
    while(left>0&&rows[left-1].m===a.m)left--;
    while(right<rows.length&&rows[right].m===b.m)right++;
    items=rows.slice(left,right);
    const da=value-a.m,db=b.m-value;
    if(same(da,db)||same(a.m+(b.m-a.m)/2,value))message='距两桩相同，请选择实际断面';
    else{
      const nearest=da<db?a:b;
      if(items.filter(q=>q.m===nearest.m).length===1)chosen=nearest.i;
      else message='最近里程有多个断面，请按序号选择';
    }
  }
  return {value,items,chosen,message};
}
function stationCaption(data,i){
  const m=data.sections[i][0];
  return station(m)+' · 第 '+(i+1)+' 断面'+(stationCoincides(data,i)?' · '+m+' m':'');
}
let pendingStation=null;
const chainInput=$('chainage'),chainDock=$('stationDock'),chainSelect=$('stationChoices');
function stationEditing(){
  return kind==='road'&&!!currentRoad&&
    (pendingStation?.data===currentRoad||chainInput.value!==station(currentRoad.sections[index][0]));
}
function finishStationEdit(){
  pendingStation=null;
  chainDock.hidden=true;chainInput.removeAttribute('aria-invalid');chainInput.classList.remove('pending');
  chainInput.setAttribute('aria-expanded','false');
  if(chainSelect.options.length)chainSelect.replaceChildren();
}
function focusStationField(){
  chainInput.focus({preventScroll:true});chainInput.select();
  if(chainInput.getBoundingClientRect().bottom>innerHeight||chainInput.getBoundingClientRect().top<0)
    chainInput.scrollIntoView({block:'center',inline:'nearest'});
}
function cancelStationInput(){
  finishStationEdit();
  if(kind==='road'&&currentRoad){
    chainInput.value=station(currentRoad.sections[index][0]);focusStationField();
  }
}
function updateStationInput(fromCad=false){
  if(kind!=='road'||!currentRoad)return;
  if(slideFrame){cancelAnimationFrame(slideFrame);slideFrame=0;$('slider').value=index;}
  const value=chainInput.value;
  const match=stationOptions(currentRoad,value);
  pendingStation={data:currentRoad,text:value,base:index,match,fromCad};
  const multiple=match.items.length>1,empty=!match.items.length;
  chainDock.hidden=false;chainInput.classList.add('pending');
  chainInput.setAttribute('aria-expanded','true');
  chainInput.setAttribute('aria-invalid',String(empty));
  $('stationActive').textContent='当前 '+stationCaption(currentRoad,index);
  $('stationState').textContent=fromCad?'出图前请确认桩号':'尚未定位';
  const itemLabel=p=>'第 '+(p.i+1)+' 断面 · '+station(p.m)+' · '+p.m+' m';
  chainSelect.innerHTML=(multiple&&match.chosen===null?option('','选择实际断面',true):'')+
    match.items.map(p=>option(p.i,itemLabel(p),p.i===match.chosen)).join('');
  chainSelect.hidden=!multiple;
  chainSelect.disabled=!multiple;
  chainSelect.value=match.chosen===null?'':String(match.chosen);
  updateStationChoice();
}
function selectedStationChoice(){
  if(!pendingStation||chainSelect.value==='')return null;
  return pendingStation.match.items.find(p=>String(p.i)===chainSelect.value)||null;
}
function updateStationChoice(){
  const p=selectedStationChoice(),match=pendingStation?.match;
  $('stationApply').disabled=!p;
  const offset=p?stationOffset(p.m-match.value):'';
  $('stationNote').textContent=p?'第 '+(p.i+1)+' 断面 · '+p.m+' m'+
    (offset==='里程相同'?' · 与输入一致':' · 与输入相差 '+offset):match?.message||'';
  $('stationNote').classList.toggle('station-warn',!p);
}
function showStation(){
  if(busy||kind!=='road'||!currentRoad)return;
  if(!stationEditing()){
    setStation(index,true);focusStationField();return;
  }
  if(!pendingStation||pendingStation.data!==currentRoad||pendingStation.text!==chainInput.value||pendingStation.base!==index)
    updateStationInput();
  const p=selectedStationChoice();
  if(!p){
    if(pendingStation.match.items.length)chainSelect.focus({preventScroll:true});
    else focusStationField();
    return;
  }
  const d=p.m-pendingStation.match.value;
  setStation(p.i,true);focusStationField();
  if(Math.abs(d)>1e-9||stationCoincides(currentRoad,p.i))
    toast('已定位 '+stationCaption(currentRoad,p.i)+(Math.abs(d)>1e-9?'，偏移 '+stationOffset(d):''));
}
function stationReadyForCAD(){return stationReady('出图');}
function stationReady(action){
  if(kind!=='road'||!currentRoad)return true;
  if(!stationEditing()){
    if(slideFrame)setStation(upcomingStation);
    return true;
  }
  if($('dialog').open)close();
  if(slideFrame||pendingStation?.data!==currentRoad||pendingStation?.text!==chainInput.value||pendingStation?.base!==index)
    updateStationInput(action==='出图');
  $('stationState').textContent=action+'前请确认桩号';
  focusStationField();return false;
}
chainInput.addEventListener('input',e=>{if(!e.isComposing)updateStationInput();});
chainInput.addEventListener('compositionend',()=>updateStationInput());
chainSelect.onchange=updateStationChoice;
$('stationApply').onclick=showStation;
$('stationCancel').onclick=cancelStationInput;
for(const event of ['pointerdown','pointermove','pointerup','click','dblclick','wheel','contextmenu'])
  chainDock.addEventListener(event,e=>e.stopPropagation());
chainDock.addEventListener('keydown',e=>{
  if(e.isComposing||e.keyCode===229)return;
  e.stopPropagation();
  if(e.key==='Escape'){e.preventDefault();cancelStationInput();}
  if(e.target===chainSelect&&e.key==='Enter'){e.preventDefault();showStation();}
});
function updateDialogProgress(){
  const el=$('derror');
  if(el.dataset.wait&&el.textContent===el.dataset.wait)el.hidden=true;
  delete el.dataset.wait;
}
function act(el){
  const action=el.dataset.do;
  if(busy)return;
  if(action==='cadReview')return styleReview();
  if(action==='measure')return measureDialog();
  if(action==='measureFrame')return view.meter?.frame();
  if(action==='measureExit'){view.meter?.stop();$('viewport').focus({preventScroll:true});return;}
  if(action==='cadQuick')return menuByButton(el);
  if(action==='cadMove')return mover.start();
  if(action==='cadStack')return chooseAt(el.dataset.ids.split(',').map(Number),true);
  if(action==='cadPickAt')return selectAt(+el.dataset.airway);
  if(action==='shade')return showShade();
  if(action==='shadeClear')return clearShade();
  if(action==='cadLabels')return labelDialog();
  if(action==='labelDefault'){
    $('cadLabels').querySelector('[name=lineNote][value=selected]').checked=true;
    $('cadLabels').querySelector('[name=nodeNote][value=auto]').checked=true;
    return $('cadLabels').dispatchEvent(new Event('change'));
  }
  if(action==='labelApply')return applyLabels();
  if(action==='cadLevels')return levelDialog();
  if(action==='cadBandPreset'){
    $('levelLow').value=el.dataset.low;$('levelHigh').value=el.dataset.high;
    return levelPreview();
  }
  if(action==='cadApply'||action==='cadClear')return setLevels(action==='cadClear');
  if(action==='cadProperties'||action==='cadStyle'){
    const show=()=>{
      if(action==='cadStyle'){
        if($('cadInspector').hidden)view.cad?.open('v'+selected);
      }else{
        view.cad?.close();slim('detail');$('detail').scrollTop=0;
      }
    };
    if(mover.current())return mover.leave(show);
    return show();
  }
  if(hub?.act(el,action))return;
  if(action==='realtime'||action==='facilities'){
    draftGuard();
    if(!mayFollow())throw Error('请先选择一份矩形风网方案。');
    close();return run('读取共享草稿',()=>realtime.open(session,selected,null,action==='facilities'));
  }
  if(action==='slim'){view.cad?.close();return slim(el.dataset.pane);}
  if(['iso','top','side','east'].includes(action))return view.orientation(action);
  if(action==='fit')return frameViewHere('all');
  if(action==='focus')return frameViewHere('station');
  if(action==='plus'||action==='minus')return view.zoom(action==='plus'?1.3:1/1.3);
  if(action==='screen'){
    if(mover.current())return;
    view.cad?.close();$('app').classList.toggle('wide');
    $('viewport').focus({preventScroll:true});return;
  }
  if(action==='theme')return toggleTheme();
  if(action==='expand')return rpc('ui/request-display-mode',{mode:hostContext.displayMode==='fullscreen'?'inline':'fullscreen'}).then(context).catch(fail);
  if(action==='help')return help();
  if(action==='close'){if(!plans.keepDraft())close();return;}
  if(action==='layer')return chooseLayer(el.dataset.layer,view.layers[el.dataset.layer]===false);
  if(action==='directOnly'){
    directOnly=!directOnly;
    if(directOnly){query='';$('filter').value='';}
    segmentList();$('segments').querySelector('.active')?.scrollIntoView({block:'nearest'});
    return;
  }
  if(action==='segment')return selectSegment(+el.dataset.segment);
  if(action==='neighbor'){
    if(draft){toast('请先提交或撤销当前输入。',true);return;}
    const id=Number(el.dataset.neighbor);
    if(!model?.segments?.some(s=>s.airway_id===id))return;
    query='';if($('filter'))$('filter').value='';
    selectSegment(id);$('detail').scrollTop=0;view.focus();return;
  }
  if(action==='gap')return setStation(+el.dataset.idx,true);
  if(action==='prev'||action==='next')return setStation(index+(action==='next'?1:-1));
  if(action==='chart'){$('profile').classList.toggle('collapsed');return;}
  if(action==='track'){
    track=!track;$('track').classList.toggle('active',track);if(track)view.focus();return;
  }
  if(snapshot)return;
  if(action==='quantities')return quantities(null,false,true);
  if(action==='wind-lab'){draftGuard();return windLesson();}
  if(f5.handle(el,action)||air.handle(el,action)||studies.handle(el,action)||plans.handle(el,action)||classroom.handle(el,action))return;
  if(action==='cancelEdit'){draft=false;if(latest)return run('读取最新版本',refresh);mineDetails();return;}
  if(action==='commit')return run('重新建模并逐项检查',()=>commit('edit',{changes:captureChanges(),reason:$('reason').value.trim()}));
  if(hub&&action==='refresh'&&!hub.main()){close();return run('刷新项目',async()=>{home=await call('home');await hub.choose(hub.current());});}
  if(action==='refresh'||action==='discard'){
    if(kind==='road'&&!stationReady('刷新'))return;
    if(draft&&action!=='discard')return modal('重新读取方案',note('面板里的未提交输入将被放弃。工作副本和历史版本保持不变。','warnbox'),
      cancel+btn('discard','放弃输入并刷新','','danger'));
    close();return run('核对最新项目',refresh);
  }
  if(action==='paths')return paths();
  if(action==='reveal')return run('打开成果位置',async()=>{await reveal(el.dataset.target);close();});
  if(native&&action==='askOpenH'){
    draftGuard();
    if(latest||session.state!=='clean')throw Error('请先刷新并核对工作副本。');
    return modal('在 3DMine H 版中打开',note('方案　'+session.session+' · 第 '+session.no+' 版')+
      pathRow(session.working+'\\'+session.inputs['3dmine'])+
      note('将检查工程和当前副本后打开 H 版窗口。请先保存其他窗口中的工作，避免重复打开同一文件。优先编辑已映射轴线。若只移动了一个节点标记，请在保存后核对坐标和受影响井巷，再确认接收。'),
      cancel+btn('openH','校验并打开','cube','primary'));
  }
  if(native&&action==='openH')return run('核对原生工程与副本',async()=>{
    const r=await call('open_h',{session:session.session,revision:session.revision,open_in_3dmine:true});
    if(!r.ok)throw Error('启动进程已退出，请检查 3DMine 是否接收了副本。');
    close();toast('已请求打开第 '+r.no+' 版，请在 3DMine 中核对图层和坐标。');
  });
  if(action==='more')return more();
  if(action==='pageMode')return pageMode();
  if(hub?.navEnabled&&(action==='linkPages'||action==='isolatePages')){
    const local=action==='isolatePages';
    if(hub.independent()===local)return close();
    return hub.setIndependent(local);
  }
  if(hub&&action==='overlayLocate'){
    draftGuard();
    return run('打开全矿模型',()=>hub.whole(activeRow()));
  }
  if(action==='yunxiu'&&!snapshot){
    draftGuard();close();if(hub)return run('打开云岫',()=>hub.choose('云岫铜矿'));return window.MiningShowcase().catch(fail);
  }
  if(action==='yxBack')return $('yxCase')?.close();
  if(action==='yxFollow'&&kind==='mine'&&!snapshot){
    draftGuard();
    const before=session,id=selected;
    return run('核对云岫方案，打开全矿跟随',async()=>{
      const data=await call('state',{session:before.session,include:true,verify:true,inspect:true});
      if(session!==before||selected!==id||!MineLive.inspect(MineLive.entry(before,id),data).same)
        throw Error('版本或副本有变化，请刷新后再进入全矿跟随。');
      await examples.locate(data,data.model.segments.find(s=>s.airway_id===id),true);
    });
  }
  if(action==='yxLocate'&&kind==='mine'&&!snapshot){
    draftGuard();return examples.locate(session,activeRow());
  }
  if(action==='selfCheck')return run('用内置教学模型检查本机功能',async()=>{
    const check=await call('self_check');
    const items=check.rows.map(r=>'<h3>'+tag(r.passed?'通过':'待查',r.passed?'ok':'')+'　'+esc(r.title)+'</h3>'+
      '<p>'+esc(r.detail)+(r.error?'　'+esc(r.error):'')+'</p>').join('');
    modal('非道路自检 · '+check.rows.filter(r=>r.passed).length+'/'+check.rows.length,
      note(check.scope,check.ok?'note':'warnbox')+items,btn('more','返回工具','','framed')+btn('close','完成','','primary'));
  });
  if(side&&action==='stopPanel')return modal('关闭临时面板',note('退出后请在 Codex 重新打开工作台。未提交的输入将丢失，其他窗口不受影响。','warnbox'),cancel+btn('exitPanel','关闭面板','','danger'));
  if(side&&action==='exitPanel'){appReady=false;return call('close_panel').catch(e=>{appReady=true;fail(e);});}
  if(action==='workspace')return run('打开本机目录',async()=>{await reveal('workspace');close();});
  if(action.startsWith('legacy-'))return run('打开本机工具',async()=>{await call('legacy',{tool:action.slice(7)});close();});
  draftGuard();
  if(action==='yxUse'||action==='yxMake')return examples.connect(action);
  if(action==='switch'||action==='return')return run('选择本机工作区',()=>changeWorkspace(action==='return'));
  if(action==='export')return run('核对数据并写入本机目录',saveView);
  if(action==='mine'||action==='road'){
    if(action===kind)return;
    return run('正在读取项目',async()=>{
      home=await call('home');
      if(action==='road')await loadRoad(home.roads[0]);
      else if(session||home.sessions.length)await loadSession(session?.session||home.sessions[0].session);
      else showState(await call('preview'));
    });
  }
  if(action==='new')return run('读取可用批次',async()=>{home=await call('home');chooseNew();});
  if(action==='create'||action==='createRoad')return run(action==='create'?'生成工作副本并回读':'选择文件后将核对路线和横断面',()=>saveNew(action==='create'?'mine':'road'));
  if(action==='history')return history();
  if(action==='audit')return run('正在逐版校验',async()=>{
    const r=await call('audit',{session:session.session});
    close();toast('已核对来源和 '+r.checked+' 个版本。'+(r.clean?'当前副本匹配。':'工作副本另有变动。'));
  });
  if(action==='restore'){
    const n=Number(el.dataset.no||$('oldNo')?.value);
    if(!Number.isInteger(n)||n<1||n>=session.no)throw Error('请指定早于当前版本的有效版号。');
    modal('取回第 '+n+' 版',note('将取回该版几何与参数，生成新的版本。保留全部历史，旧风量不视作本次解算。'),
      cancel+btn('confirmRestore','生成新版','history','primary','取回历史版本','data-no="'+n+'"'));return;
  }
  if(action==='confirmRestore')return run('检查并生成新版本',()=>commit('restore',{revision_no:+el.dataset.no}));
  if(action==='watch'){
    if(session.monitor.enabled)return run('暂停监听',()=>monitor(false));
    if(session.pending.length||session.state==='interrupted')return diff();
    return watchDialog();
  }
  if(action==='start')return run('检查监听条件',()=>monitor(true));
  if(action==='coords')return coords();
  if(action==='saveCoords')return run('重新核对全部关联风路',()=>commit('edit',{revision:editBaseline,changes:coordChanges(),reason:$('coordReason').value.trim()}));
  if(action==='diff')return run('读取保存内容',async()=>{await loadSession(session.session,true);diff();});
  if(action==='confirmReset')return modal('还原工作副本',note('将当前的变动文件归档到交接记录，再用本版本的模型恢复工作副本。请先确认其他软件中的修改都已保存。','warnbox'),
      cancel+btn('reset','确认归档并还原','','danger'));
  if(action==='recover'||action==='reset')return run('核对文件交接记录',()=>commit(action));
  if(action==='sync'){
    const choice=$('choice')?.value;
    if($('choice')&&!choice)throw Error('请选择冲突采用哪一端。');
    return run('核对改动并生成新版本',()=>commit(choice?'resolve':'sync',choice?{choice}:{}));
  }
  if(action==='retry')return boot();
}
on(document,'click',e=>{
  const el=e.target.closest('button[data-do]');if(!el||el.disabled)return;
  if((e.ctrlKey||e.metaKey)&&el.dataset.segment&&!draft&&!busy&&view.cad){
    view.cad.extend('v'+el.dataset.segment);return;
  }
  if(e.target.closest('.sw')&&el.dataset.segment&&!draft&&!busy){
    selectSegment(+el.dataset.segment);view.cad?.open('v'+selected);return;
  }
  try{act(el);}catch(err){fail(err);}
});
on(document,'input',e=>{
  const el=e.target;
  if(el.id==='filter'){query=el.value;if(query)directOnly=false;segmentList();return;}
  if(el.id==='levelLow'||el.id==='levelHigh')return levelPreview();
  if(el.id==='slider'){
    scheduleStation(+el.value);
    return;
  }
  if(el.dataset.edit&&!el.readOnly){
    view.meter?.stop();draft=true;$('editControls').hidden=false;$('editHint').hidden=true;editAudit();
  }
});
on(document,'change',e=>{
  const el=e.target;
  if(el.id==='seed')loadBatchPin();
  if(el.dataset.layer)chooseLayer(el.dataset.layer,el.checked);
  if(el.id==='project'){
    const next=el.value;
    if(draft){bar();toast('请先提交或撤销当前输入。',true);return;}
    if(kind==='road'&&!stationReady('切换道路')){el.value=roadItem?.name||'';return;}
    run('正在检查项目文件',async()=>{
      try{
        if(kind==='mine')await loadSession(next);
        else await loadRoad(home.roads.find(r=>r.name===next));
      }finally{bar();}
    });
  }
});
on($('dialog'),'close',()=>{if(!$('dialog').open){plans.release();studies.release();}});
on($('dialog'),'cancel',e=>{if(busy||plans.restorePreview())e.preventDefault();});
on(document,'keydown',e=>{
  if((hub&&!hub.main())||busy||$('rt').open||$('dialog').open||$('yxCase')?.open||$('overlayCase')?.open||e.altKey||e.isComposing||e.keyCode===229)return;
  if(e.target.classList?.contains('cad-surface'))return;
  if(kind==='mine'&&model&&(e.key==='ContextMenu'||e.key==='F10'&&e.shiftKey)&&!e.repeat){
    const anchor=e.target.closest?.('[data-segment],#viewport,#cadQuick');
    if(anchor){e.preventDefault();menuByButton(anchor);}
    return;
  }
  if(e.ctrlKey||e.metaKey){
    if(e.key.toLowerCase()==='f'&&!e.shiftKey&&!e.repeat&&kind==='road'&&currentRoad){
      e.preventDefault();$('chainage').focus();$('chainage').select();return;
    }
    if(e.key.toLowerCase()==='f'&&!e.shiftKey&&!e.repeat&&kind==='mine'&&model&&!draft&&$('filter')){
      e.preventDefault();
      if(matchMedia('(max-width:1000px)').matches){
        if(mover.current())return toast('结束移动后可查找巷道。');
        if(!$('cadInspector').hidden){
          if(view.cad?.explicit()?.length!==1)return toast('请先完成外观选择，再查找巷道。');
          view.cad?.close();
        }
      }
      $('app').classList.remove('wide');slim('list');
      $('filter').focus();$('filter').select();
    }
    return;
  }
  if(e.target.id==='chainage'){
    if(e.key==='Enter'){e.preventDefault();showStation();return;}
    if(e.key==='Escape'&&stationEditing()){e.preventDefault();cancelStationInput();return;}
    if(e.key==='ArrowDown'&&pendingStation&&!chainSelect.hidden){e.preventDefault();chainSelect.focus({preventScroll:true});return;}
  }
  if(e.defaultPrevented||e.target.isContentEditable||['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName))return;
  if(e.key.toLowerCase()==='m'&&kind==='mine'&&!snapshot&&!draft&&!e.repeat&&!e.shiftKey){
    const row=e.target.closest?.('#segments [data-segment]');
    if(row&&Number(row.dataset.segment)!==selected){
      e.preventDefault();toast('请先按 Enter 选中这段巷道，再按 M 移动。',true);return;
    }
    const move=$('cadModeMove');
    if(move&&!move.disabled&&$('cadStart')&&!$('cadStart').disabled){
      e.preventDefault();move.click();
    }
    return;
  }
  if(kind==='road'&&currentRoad&&(e.key==='['||e.key===']')){
    e.preventDefault();
    if(roadPane?.table.matched())roadPane.table.step(e.key==='['?-1:1);
    else toast('当前筛选没有待核端点。');
    return;
  }
  if(e.target.tagName==='BUTTON'&&!e.target.closest('.vside,.vbuttons'))return;
  if(e.key==='Escape'&&view.meter){e.preventDefault();return view.meter.stop();}
  if(e.key.toLowerCase()==='d'&&kind==='mine'&&!e.repeat&&!e.shiftKey){
    e.preventDefault();try{measureDialog();}catch(err){fail(err);}return;
  }
  if(e.key.toLowerCase()==='l'&&kind==='mine'&&!e.repeat&&!e.isComposing){
    e.preventDefault();return labelDialog();
  }
  if(e.key.toLowerCase()==='f')frameViewHere('all');
  if(['1','2','3','4'].includes(e.key))view.orientation(['iso','top','side','east'][+e.key-1]);
  if(e.key==='Escape'){view.cad?.close();$('app').classList.remove('wide');}
  if(kind==='road'&&(e.key==='ArrowLeft'||e.key==='ArrowRight')){
    e.preventDefault();setStation(index+(e.key==='ArrowRight'?1:-1));
  }
});
function resizePanel(){
  if(!child||!appReady)return;
  if(hostContext.displayMode==='fullscreen')return;
  const height=Math.min(Math.max(620,$('app').scrollHeight),1280);
  if(height!==resizePanel.last){notify('ui/notifications/size-changed',{height});resizePanel.last=height;}
}
async function boot(){
  waiting(true,'正在准备本地工作台');$('empty').hidden=true;
  try{
    if(side)await side.connect();
    if(!snapshot&&child){
      const init=await rpc('ui/initialize',{appInfo:{name:'mining-cad',version:'2.9.16'},appCapabilities:{},protocolVersion:'2025-11-21'},12000);
      context(init?.hostContext||{});notify('ui/notifications/initialized',{});
    }
    let directLaunch=!!target,restored=false;
    if(snapshot){
      channel();
      if(snapshot.road){
        const data=await unpack(b64(snapshot.road),snapshot.key);
        snapshot.road=null;showRoad({name:snapshot.name},data);
      }else showState({model:snapshot.model});
      document.title=snapshot.name+' · 矿山模型工作台';
    }else if(hub&&!target&&!document.body.dataset.follow&&!document.body.dataset.reports&&!caseRequested){
      home=await call('home');channel();
      if(target||home.initial_follow){directLaunch=true;await loadHome(target||home.initial_follow,true);}
      else if(await hub.restore())restored=true;
      else if(home.sessions.length)await loadSession(home.monitored||home.sessions[0].session);
      else if(home.roads.length)await loadRoad(home.roads[0]);
      else if(home.projects.length)await hub.choose(home.projects[0].name,'about');
    }else await loadHome(target,true);
    if(!snapshot&&reportRequested){
      $('task').textContent='复核指定报告的基线和原生件';
      const t=reportRequested;reportRequested=null;
      try{await studies.showProject(t);}catch(err){fail(err);}
      if(reportRequested?.project===t.project)reportRequested=null;
    }
    if(native&&!snapshot&&document.body.dataset.reports&&!$('dialog').open){
      try{await studies.showHome();}catch(err){fail(err);}
    }
    if(hub&&!target&&!home.initial_follow&&!directLaunch&&!restored&&!document.body.dataset.follow&&!document.body.dataset.reports&&!caseRequested&&!$('dialog').open){
      try{await hub.initial();}catch(e){fail(e);}
    }
    appReady=true;document.documentElement.dataset.ready='true';
    hub?.startNavigation(directLaunch);
    if(child){resizePanel();new ResizeObserver(resizePanel).observe($('app'));}
    if(!snapshot){
      setInterval(poll,child?3200:1650);
      on(document,'visibilitychange',()=>{if(!document.hidden)poll();});
    }
    if(!snapshot&&reportRequested){const t=reportRequested;reportRequested=null;queueMicrotask(()=>applyTarget(t));}
    if(!snapshot&&studyRequested){const t=studyRequested;studyRequested=null;queueMicrotask(()=>applyTarget(t));}
    if(hub&&document.body.dataset.reports&&!hub.current())await hub.choose(home.projects[0].name,'about');
    if(!snapshot&&caseRequested){caseRequested=false;
      if(hub)hub.choose('云岫铜矿','full',initialAxis).catch(fail);else window.MiningShowcase(null,initialAxis).catch(fail);}
  }catch(err){
    $('empty').hidden=false;
    $('empty').innerHTML=icon('cube')+'<h2>工作台未连接</h2><p>'+esc(err.message)+'</p>'+(snapshot?'':btn('retry','重新连接','sync'));
    document.documentElement.dataset.ready='error';
  }finally{waiting(false);}
}
let hub=null,cadSheets=null;
/*CAD_SHEETS*/
/*LOCAL_PROJECTS*/
boot();
/* end */
})();
