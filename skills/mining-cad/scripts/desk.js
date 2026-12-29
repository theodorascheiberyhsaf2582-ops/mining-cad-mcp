/* Mining CAD workbench. */
(() => {
'use strict';
const $=id=>document.getElementById(id);
const {View,station,nearest,profile,tint,paint,number,flow}=window.MineView;
const on=(node,event,fn)=>node.addEventListener(event,fn);
const esc=s=>String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
const icons={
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
  if((!child&&!side)||!['case_data','project_model','project_scene'].includes(action))return transport(action,args);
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
    if(busy)$('task').textContent='载入项目模型　'+Math.round(100*offset/bytes)+'%';
  }
  if(globalThis.crypto?.subtle){
    const sum=new Uint8Array(await crypto.subtle.digest('SHA-256',buffer));
    if(Array.from(sum,x=>x.toString(16).padStart(2,'0')).join('')!==key)throw Error('项目数据校验失败。');
  }
  return new Response(new Blob([buffer]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
}
if(!snapshot&&(native||child||side))window.MiningCaseData=()=>call('case_data');

function setTheme(dark){
  document.documentElement.classList.toggle('dark',dark);
  if(currentRoad)drawProfile();
}
function context(ctx){
  hostContext={...hostContext,...ctx};
  if(hostContext.theme&&!userTheme)setTheme(hostContext.theme==='dark');
  canExpand=(hostContext.availableDisplayModes||[]).includes('fullscreen');
  $('expand').hidden=!canExpand;
}
let caseRequested=!!document.body.dataset.yunxiu||(!snapshot&&!child&&location.hash==='#yunxiu');
let initialAxis=null,reportRequested=null;
function windLesson(axis=6){
  if(snapshot||draft)return;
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
    if(!$('yxCase')?.open&&!$('dialog').open&&!busy)(hub?hub.choose('云岫铜矿','full',axis):window.MiningShowcase(null,axis)).catch(fail);
    return;
  }
  if(!t?.session&&!t?.road)return;
  if((!hub||hub.mode()==='mine')&&!t.alignment&&!t.follow_revision&&!t.live_revision&&t.session&&t.session===session?.session&&kind==='mine'&&(!t.airway_id||t.airway_id===selected))return;
  if(t.road&&t.road===roadItem?.name&&kind==='road')return;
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
if(!snapshot&&(native||child||side))window.MiningCaseEdit=arg=>$('rt')?.open?'请先退出即时联动，再创建新会话。':examples.start(arg);
const plans=window.MinePlans({$,btn,esc,field,note,txt,option,pathRow,modal,close,call,run,commit,toast,
  state:()=>({session,kind,latest,model,selected,native,home}),history,coords,coordChanges,captureChanges,draftGuard,
  opened:async (data,id)=>{
    home.sessions=[data,...home.sessions.filter(s=>s.session!==data.session)];
    showState(data);
    if(id!=null){selectSegment(id);view.focus();}
    try{home=await call('home');bar();}catch{statusNote();}
  }});
// Following an edition is read-only. Only the same explicit consent dialog as the main view starts a watcher.
if(!snapshot&&(native||child||side))window.MiningCaseWatch=async(entry,oldState)=>{
  if(draft||busy||kind!=='mine'||!appReady||!$('yxCase')?.open||$('dialog').open||
     session?.session!==entry.session||session?.source_sha256!==entry.source||
     MineLive.watcher(session)!==oldState||oldState==='elsewhere')throw Error('请在当前会话复核监听状态。');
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
  project:()=>hub?.current(),home:()=>home,guard:draftGuard,fail,open:async(name,addAir=false)=>{await openSession(name);if(addAir)await air.start();}});
const view=new View($('render'),id=>{
  if(busy||$('dialog').open)return;
  if(kind==='mine')selectSegment(id);else setStation(id);
});
function toast(message,error=false){
  clearTimeout(toastTimer);$('toast').textContent=message;$('toast').classList.toggle('error',error);
  $('toast').hidden=false;toastTimer=setTimeout(()=>$('toast').hidden=true,error?9000:3600);
}
function fail(err){
  const msg=err?.message||String(err);
  if($('dialog').open){$('derror').hidden=false;$('derror').textContent=msg;}
  else toast(msg,true);
}
function waiting(value,label='处理中'){
  busy=value;
  if(!value&&appReady&&target){
    const pending=target;target=null;
    queueMicrotask(()=>applyTarget(pending));
  }
  if(!value)updateDialogProgress();
  $('app').inert=value;
  $('dcontent').inert=value;$('dactions').inert=value;
  $('overlay').hidden=!value;$('task').textContent=label;
  if(value&&$('dialog').open){$('derror').hidden=false;$('derror').textContent=label+'…';}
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
  return btn('layer',sw(c)+esc(t),'',view.layers[k]===false?'off':'',t,'data-layer="'+esc(k)+'"');
}
function check(k,label,c='',tail=''){
  return '<label class="check"><input type="checkbox" data-layer="'+esc(k)+'" '+(view.layers[k]===false?'':'checked')+'>'+
    (c?sw(c):'')+'<span>'+esc(label)+'</span><small>'+esc(tail)+'</small></label>';
}
function titleText(name,detail){$('viewTitle').innerHTML=esc(name)+'<small>'+esc(detail)+'</small>';}
function shortcuts(){
  const mine=kind==='mine';
  $('app').dataset.mode=kind;
  $('slimList').textContent=mine?'列表 · '+model.segments.length:'图层';
  $('slimDetail').textContent=mine?'属性 · '+selected:'断面';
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
  run('更新会话列表',async()=>{home=await call('home');bar();});
}});
function mayFollow(){
  return !snapshot&&kind==='mine'&&session&&model?.kind==='network'&&model.segments.length<=250&&
    model.segments.every(s=>s.shape==='rectangle'&&!s.equivalent);
}
function mayPlace(){
  return mayFollow()&&model.segments.some(s=>s.fixed_flow_m3s!=null);
}
function bar(){
  const mine=kind==='mine';
  $('mineTab').classList.toggle('active',mine);$('roadTab').classList.toggle('active',!mine);
  $('project').innerHTML=mine?((session?'':option('','内置样例 · 星岚矿',true))+
      (home.sessions||[]).map(s=>option(s.session,s.session,session?.session===s.session)).join('')):
      (home.roads?.length?home.roads.map(s=>option(s.name,s.name,roadItem?.name===s.name)).join(''):option('','选择道路项目'));
  $('subtitle').textContent=mine?(session?'第 '+session.no+' 版  ·  '+(session.teaching?'教学会话':'联用会话'):'只读预览'):
      (roadItem?'纬地横断面  ·  开放曲面':'读取同名配套数据');
  $('profile').hidden=mine||!currentRoad;
  $('add').title=mine?'新建联用会话':'导入纬地项目';
  if(snapshot){
    $('tabs').hidden=true;$('picker').hidden=true;$('more').hidden=true;$('add').hidden=true;
    $('subtitle').style.display='block';$('subtitle').textContent=snapshot.name+(snapshot.no?'  ·  第 '+snapshot.no+' 版':'');
    $('stateButtons').innerHTML=btn('fit','全图','fit','framed')+btn('focus','定位','aim','framed');
    return;
  }
  hub?.updatePicker();
  const monitor=session?.monitor;
  $('stateButtons').innerHTML=ic('refresh','sync','重新加载项目','framed')+
    (mine?(session?ic('paths','folder','查看工作副本与版本文件','framed hideSmall')+
    (mayFollow()?btn('realtime','联动','sync','framed rt-launch','即时联动 · 工作台、MCP 与 SolidCraft 原生文档'):'')+btn('plans','方案','layers','framed plan-tab','对比、批量调整或另建方案')+btn('history','历史','history','framed')+
    btn('watch',monitor?.enabled?'暂停监听':monitor?.elsewhere?'其他窗口监听':'开启监听',monitor?.enabled?'pause':'play',
      monitor?.enabled?'green':'primary','保存后校验并同步当前会话',monitor?.elsewhere?'disabled':''):
    btn('new','新建会话','plus','primary')):((roadItem?ic('paths','folder','道路成果位置','framed'):'')+btn('new','导入纬地','plus','primary')));
}
function channel(){
  $('channel').innerHTML='<span class="dot live"></span>'+ (snapshot?'离线浏览':native?'本机工作区':side?'本机侧栏':'GPT 工作台');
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
  const same=keep&&session?.session===data.session&&kind==='mine';
  hub?.observe('sessions',data.session);
  kind='mine';currentRoad=null;roadItem=null;model=data.model;
  session=data.session?data:null;draft=false;latest=null;editBaseline=null;$('empty').hidden=true;
  if(!same){slim('detail',false);query='';selected=model.segments.find(x=>x.length_editable)?.airway_id??model.segments[0].airway_id;}
  view.mine(model,selected,same);
  bar();statusNote();mineTree();mineDetails();shortcuts();$('detail').scrollTop=0;
  titleText(model.name,model.crs+'  ·  m');
  $('legend').innerHTML=legend('solid','#5ac7b8','实体')+legend('axis','#d8effb','轴线')+legend('flow','#ffe3a9','风向')+legend('nodes','#c1bfef','节点')+
    (model.metrics.external_airways?legend('external','#f49b70','外部'):'');
  footer();
}
function footer(){
  const m=session?.monitor;
  if(kind==='mine'&&model){
    const a=model.metrics;
    $('footerText').textContent=(m?.elsewhere?'其他窗口监听':m?phase[m.phase]||'本机会话':snapshot?'离线模型':'预览')+'    ·    '+a.airways+' 条风路  /  '+a.nodes+' 个节点    ·    '+
      (a.external_airways?'实体 '+number(a.physical_length_m,2)+' m　外部 '+number(a.external_length_m,2):'总长 '+number(a.total_length_m,2))+' m    ·    '+(model.teaching?'教学数据':'待工程复核');
  }else if(currentRoad){
    const a=currentRoad.check;
    $('footerText').textContent='原始东、北、高坐标  ·  m    /    '+count(a.shared_vertices)+' 个顶点    ·    '+count(a.triangles)+' 个三角面    ·    开放曲面';
  }else $('footerText').textContent='工作区内的数据保留在本机';
  $('footerText').title=$('footerText').textContent;
}
function mineTree(){
  const parts=model.components||{};
  const bottom=['3dmine','ventsim','solidcraft'].map(k=>'<div class="row"><span>'+({['3dmine']:'3DMine',ventsim:'Ventsim',solidcraft:'SolidCraft'})[k]+'</span>'+
    tag(parts[k]?({'3dmine':'3DP · 3DS',ventsim:'VSM',solidcraft:'SC · STEP'})[k]:session?'待配置':'预览',parts[k]?'ok':'')+'</div>').join('');
  $('tree').innerHTML=heading(model.metrics.external_airways?'风路与边界':'井巷列表',tag(model.segments.length))+
    '<label class="search">'+icon('search')+'<input id="filter" value="'+esc(query)+'" aria-label="搜索风路、井巷或实体" placeholder="搜索井巷、编号"></label>'+
    '<div class="grow" id="segments"></div>'+block('软件文件',bottom,'topline')+
    '<div class="block topline">'+check('grid','参考网格')+'</div>';
  segmentList();
}
function airRole(s){
  return s.role==='external'?'外部':s.role==='added'?'新增':s.role==='retained'?s.source_route+' / '+s.source_segment:'';
}
function segmentList(){
  const token=query.trim().toLowerCase();
  const list=model.segments.filter(x=>[x.route,x.airway_name,x.start_node,x.end_node,x.body,x.source_route,airRole(x),x.axis_layer,'V'+x.airway_id,'V'+String(x.airway_id).padStart(3,'0')].join(' ').toLowerCase().includes(token));
  $('segments').innerHTML=list.map(x=>btn('segment',sw(tint(x))+'<span>'+esc(x.route)+(x.segment>1?' / '+x.segment:'')+(x.role?' · '+esc(airRole(x)):'')+'</span>'+
    '<small>'+number(x.length_m,1)+' m</small>','','treeItem '+(selected===x.airway_id?'active':''),
    x.airway_name+'  /  '+x.start_node+' → '+x.end_node,'data-segment="'+x.airway_id+'"')).join('')||note('没有匹配的井巷。');
}
function selectSegment(id){
  if(selected===id){slim('detail');return;}
  if(draft){toast('请先提交或撤销当前输入。',true);return;}
  selected=id;view.select(id);segmentList();mineDetails();shortcuts();slim('detail');
  const item=$('segments').querySelector('.active');
  if(item){
    const a=item.getBoundingClientRect(),b=$('segments').getBoundingClientRect();
    if(a.top<b.top||a.bottom>b.bottom)$('segments').scrollTop+=a.top-b.top-b.height*.35;
  }
}
const activeRow=()=>model.segments.find(s=>s.airway_id===selected);
function adjacent(s){
  const group=(node,label)=>{
    if(!node)return '';
    const rows=model.segments.filter(x=>x.airway_id!==s.airway_id&&(x.start_node===node||x.end_node===node))
        .sort((a,b)=>a.airway_id-b.airway_id);
    const links=rows.map(x=>{
      const code='V'+String(x.airway_id).padStart(3,'0');
      const other=x.start_node===node?x.end_node:x.start_node;
      return btn('neighbor','<b>'+code+'</b><span>'+esc(other)+'</span><small>'+number(x.length_m,1)+' m</small>',
        '','framed',code+' · '+x.airway_name+' · '+x.start_node+' → '+x.end_node,'data-neighbor="'+x.airway_id+'"');
    }).join('');
    return '<div class="neighbors"><div>'+label+' · '+esc(node)+'　'+(rows.length?rows.length+' 段':'无其他连接')+'</div>'+links+'</div>';
  };
  const body=group(s.start_node,'起点')+group(s.end_node,'终点');
  return body?block('相邻井巷',body):'';
}
function mayTest(){
  return kind==='mine'&&session&&model.kind==='network'&&model.components?.ventsim&&
    model.metrics.cycles&&model.metrics.fixed_branches&&model.flow_source!=='none';
}
function mineDetails(){
  const s=activeRow();if(!s)return;
  const canEdit=!snapshot&&session&&!session.pending?.length&&session.state==='clean'&&!latest;
  const rect=model.kind==='network',saved=Number.isFinite(s.saved_m3s);
  const num=(key,label,enabled)=>field(label,'<input type="number" step="any" min="0.0000001" id="'+key+'" data-edit="'+key+'" value="'+val(s[key])+'" '+(enabled&&canEdit?'':'readonly')+'>');
  const value=flow(s);
  $('detail').innerHTML=heading('对象属性',tag('风路 '+s.airway_id))+
    block('','<div class="row"><div class="big cut" title="'+esc(s.route)+'">'+esc(s.route)+'</div>'+ic('focus','aim','定位到这段井巷','framed')+'</div>'+
    '<p class="muted">'+esc(s.start_node)+' → '+esc(s.end_node)+'　'+esc(s.airway_name)+'</p>'+
      '<div class="pills">'+tag(s.length_editable?'自由端':'连接段',s.length_editable?'ok':'')+tag(s.equivalent?'等效通风断面':rect?'矩形断面':s.profile||'报告断面')+'</div>'+
      (model.report_air&&model.report_air.surface_elevation_m==null?note('地表未声明，不能沿用模板环境。','warnbox'):'')+
      (s.role==='external'?note('外部计算边界 · 仅作示意，不计入实体长度和体积。','warnbox'):
        s.role?note((s.role==='added'?'补充实体井巷':'源井巷　'+airRole(s))+'　·　'+(model.report_air.variant==='air'?'通风方案':'实体井巷版')):'')+
      (canEdit&&model.kind==='report'?'<div class="gap"></div>'+btn('air-start','补充风网','wind','framed full'):'')+
      (hub&&hub.canLocate()?'<div class="gap"></div>'+btn('overlayLocate','在全矿中定位','layers','framed full'):'')+
      (!snapshot?examples.reverse(session,s):'')+
      (canEdit&&home?.sessions?.some(t=>plans.canShare(session,t))?
        '<div class="gap"></div>'+btn('share','共用几何','sync','framed full','核对其他会话的节点与断面') :''))+
    block('几何与风阻'+(canEdit&&rect?btn('coords','节点坐标','pen','link'):''),
      '<div class="pair">'+num('length_m','轴长 / m',s.length_editable)+num('k_kg_m3','摩擦系数 / kg·m⁻³',true)+
      num('width_m',(s.equivalent?'等效':'')+'宽 / m',rect)+num('height_m',(s.equivalent?'等效':'')+'高 / m',rect)+'</div>'+
      (canEdit&&rect?'<div class="gap"></div>'+btn('routeOpen','图上改线 · 调坡','pen','framed full','平面、立面和沿线纵断面'):'')+
      (canEdit?'<div id="editControls" hidden>'+field(session.teaching?'说明（选填）':'变更依据（必填）',txt('reason','记录这次调整',256))+
        '<div class="gap"></div>'+btn('previewForm','预览差异 · 可另建方案','layers','framed full')+
        '<div class="gap"></div><div class="row">'+btn('cancelEdit','撤销输入','','framed')+btn('commit','生成新版','check','primary')+'</div></div>'+
        '<p class="muted" id="editHint">'+(s.length_editable?'可直接修改轴长和摩擦系数。':rect?'调整节点坐标可联动连接段。':'断面与轴线受报告资料约束。')+'</p>':
        !session&&!snapshot?btn('new','新建会话后编辑','plus','framed full'):'')+
      (s.equivalent?note('等效通风宽高仅用于风网。开挖轮廓以报告断面为准。','warnbox'):''))+
    block(saved?'VSM 存档风量':'独立风网试算',
       '<div class="row"><div class="big">'+(Number.isFinite(value)?number(value,2):'—')+'<small>m³/s</small></div>'+
       (s.fixed_flow_m3s!=null?tag('固定风量'):'')+'</div>'+
       (saved&&Number.isFinite(s.independent_m3s)?row('独立试算',number(s.independent_m3s,3)+' m³/s')+
        row('存档与试算绝对差',(Math.abs(value-s.independent_m3s)>0&&Math.abs(value-s.independent_m3s)<.0001?
          Math.abs(value-s.independent_m3s).toExponential(3):number(Math.abs(value-s.independent_m3s),6))+' m³/s'):'')+
       '<p class="muted">'+(Number.isFinite(value)?(saved?'文件读数，未验证本次 F5 解算。':'工作台试算，原厂 F5 结果待核对。'):'暂无风量结果。')+'</p>'+
       (canEdit&&mayTest()?btn('f5-start','复测 F5 · 核对存档','wind','framed full'):''),'dataStop')+
    (s.control||canEdit&&mayPlace()?block('通风设施',
       (s.control?row('类型与状态',s.control.label)+row('距设计起点',number(100*s.control.position,3)+'%')+
        row('附加风阻',s.control.blocked?'零通流':s.control.resistance_ns2_m8+' N·s²/m⁸')+
        row('取值依据',s.control.basis):'')+
       (canEdit&&mayPlace()?btn('facilities','布置设施 · 试算风量','wind','framed full'):'') ):'')+
    block('三端对应',row('3DMine',s.axis_layer)+row('Ventsim','ID '+s.airway_id)+row('SolidCraft',s.body)+row('断面积',number(s.mesh_area_m2,2)+' m²')+
      (s.role!=='external'&&!(session?.example==='yunxiu_air'&&s.airway_id>=239)&&s.prism_m3!=null?
        row('直棱柱体积',number(s.prism_m3,2)+' m³'):'')+
      (canEdit?btn('quantities','交叠与合并体积','cube','framed full','按工程原生断面复核'):'')+
      (s.length_editable?row('长度参数',s.length_parameter):''),'props')+
    block('起止点 · 东 / 北 / 高','<div class="mono">'+esc(val(s.start_m))+'<br>'+esc(val(s.end_m))+'</div><p class="muted">'+esc(model.z_datum)+'</p>')+
    adjacent(s);
}
function captureChanges(){
  const s=activeRow(),changes=[];
  for(const el of $('detail').querySelectorAll('[data-edit]:not([readonly])')){
    const field=el.dataset.edit;
    if(el.value!==val(s[field])){
      const value=el.valueAsNumber;
      if(!Number.isFinite(value)||value<=0)throw Error('所有长度和系数须填写正数。');
      if(s[field]!==value)changes.push({airway_id:s.airway_id,field,value});
    }
  }
  if(!changes.length)throw Error('当前输入与原数值一致。');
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
async function loadRoad(item){
  if(!item)return roadEmpty();
  if(roadCache&&roadCache.pin===item.sha256){const v=await call('open_road',item);return showRoad({...item,folder:v.info.folder},roadCache.data);}
  const r=await call('open_road',item),bytes=new Uint8Array(r.bytes);
  for(let offset=0;offset<r.bytes;){
    const chunk=await call('road_chunk',{key:r.key,offset,size:child?140*1024:512*1024});
    const piece=b64(chunk.base64);
    if(chunk.offset!==offset||!piece.length)throw Error('道路资源已变化，请重试。');
    bytes.set(piece,offset);offset+=piece.length;
    $('task').textContent='加载道路模型  '+Math.round(100*offset/r.bytes)+'%';
  }
  const data=await unpack(bytes,r.key);
  roadCache={pin:item.sha256,data};showRoad({...item,folder:r.info.folder},data);
}
function roadEmpty(){
  kind='road';model=null;currentRoad=null;roadItem=null;view.clear();
  $('tree').innerHTML=heading('道路图层')+block('',note('导入后可控制路面、边沟、边坡等图层。'));
  $('detail').innerHTML=heading('项目数据')+block('输入要点','<p>选择同一项目的 Prj、PM 或 3DR 文件，配套数据应放在同一目录。</p>'+note('可读取路线、设计横断与原地面数据。仅有平面 DWG 时需先补齐高程和横断。'));
  $('empty').innerHTML=icon('road')+'<h2>导入纬地道路</h2><p>从平面线形和设计横断生成三维曲面，按桩号核对设计线与原地面。</p>'+btn('new','选择项目','plus');
  $('empty').hidden=false;bar();statusNote();footer();shortcuts();
}
function showRoad(item,data){
  if(hub){session=null;hub.observe('roads',item.name);}
  kind='road';currentRoad=data;roadItem=item;track=false;model=null;
  $('empty').hidden=true;$('profile').hidden=false;$('track').classList.remove('active');
  index=0;$('slider').max=data.sections.length-1;
  view.road(data,index);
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
  bar();statusNote();footer();setStation(index);shortcuts();
}
function drawProfile(){
  if(currentRoad&&kind==='road')profile($('section'),view.section);
}
const gapText=v=>Number.isFinite(v)?(v>.0005?'+':'')+number(Math.abs(v)<.0005?0:v,3)+' m':'无数据';
function setStation(i,focus=false){
  if(!currentRoad||!Number.isFinite(i))return;
  index=Math.min(currentRoad.sections.length-1,Math.max(0,Math.round(i)));
  view.select(index);if(focus||track)view.focus(!focus);
  const data=currentRoad,p=view.section,w=p.centreWorld,a=data.check;
  $('slider').value=index;$('chainage').value=station(p.chain);
  const gapIndices=view.gapIndices;
  const alert=gapIndices.includes(index);
  const gaps=data.gaps.length;
  const list=data.gaps.map(([pos,side,d],k)=>btn('gap',esc(station(pos))+'<span>'+(side==='right'?'右':'左')+' '+gapText(d)+'</span>','',
    'gaprow'+(gapIndices[k]===index?' active':''),'定位到该断面','data-idx="'+gapIndices[k]+'"')).join('');
  const keep=$('gaps')?.scrollTop||0;
  $('detail').innerHTML=heading('横断面核对',tag((index+1)+' / '+a.station_count))+
    block('','<div class="row"><div class="big">'+station(p.chain)+'</div>'+ic('focus','aim','定位当前桩','framed')+'</div>'+
    '<div class="gap"></div>'+row('中桩高程',number(w[2],3)+' m')+row('东坐标',number(w[0],3))+row('北坐标',number(w[1],3))+
    row('左 / 右点数',(data.sections[index][2])+' / '+data.sections[index][3]),'props')+
    block('端点高差'+tag(alert?'待核':a.ground_checked?'已对照':'缺地面',alert?'alert':a.ground_checked?'ok':''),
      row('左侧',gapText(p.dl))+row('右侧',gapText(p.dr))+
      '<p class="muted">原地面减设计高程。正值表示原地面更高。横断图横纵比例自动适配。</p>','props')+
    block('未接合端'+tag(a.ground_checked?gaps:'—',gaps?'alert':''),
      gaps?note('选择一项可查看所在断面。保留原设计端点，未向外延伸。','warnbox')+
      '<div id="gaps">'+list+'</div>':note(a.ground_checked?'未发现超出本次检查容差的端点。':'原地面不足，未检查端点。'),'dataStop')+
    block('路线范围',row('起点',station(a.first))+row('终点',station(a.last)),'props');
  if($('gaps'))$('gaps').scrollTop=keep;
  drawProfile();
}
new ResizeObserver(drawProfile).observe($('section'));
function draftGuard(){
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
  if(target){t=target;target=null;}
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
      }else toast('全矿跟随尚未开启。请核对指定会话、井巷编号和待处理的保存。',true);
    }else if(t?.session&&t.follow_revision&&!snapshot){
      if(t.follow_revision!==session?.revision||t.source_sha256!==session?.source_sha256||
         t.version_no!==session.no||!Number.isInteger(t.airway_id)||t.airway_id>238||
         !MineLive.capable(session)||MineLive.message(session))throw Error('会话或副本有变化，请复核后重新进入全矿跟随。');
      if(!model.segments.some(s=>s.airway_id===t.airway_id))throw Error('没有对应的实体井巷。');
      selectSegment(t.airway_id);view.focus();
      await examples.locate(session,activeRow(),true);
    }else if(t?.session&&t.alignment&&!snapshot){
      try{
        const line=await call('route_open',{session:t.session,alignment:t.alignment});
        if(line.session!==session.session||line.revision!==session.revision)throw Error('会话已变更，改线草案未打开。');
        selectSegment(line.airway_id);view.focus();plans.openRoute(line);
      }catch(err){fail(err);}
    }else if(t?.session&&Number.isInteger(t.airway_id)){
      if(!model.segments.some(s=>s.airway_id===t.airway_id))throw Error('当前会话中未找到指定风路。');
      selectSegment(t.airway_id);view.focus();
    }
  }else if(home.roads.length)await loadRoad(home.roads[0]);
  else showState(await call('preview'));
}
async function refresh(){
  if(kind==='mine'&&session)await loadHome({session:session.session});
  else if(kind==='road'){
    home=await call('home');
    roadCache=null;
    await loadRoad(home.roads.find(r=>r.name===roadItem?.name)||(hub?hub.filter('roads',home.roads)[0]:home.roads[0]));
  }else await loadHome();
}
function chooseNew(){
  if(kind==='road'){
    modal('从纬地项目生成三维道路',field('新成果名称',txt('newName','例如 矿区进场路 01'))+
      (native?'<p>下一步在本机选择 Prj、PM 或 3DR，程序会读取同名的平面线形、设计横断和可用的地面资料。</p>':
       field('工作区内相对路径',txt('projectFile','例如 道路资料/进场路.Prj',240))+pathRow(home.workspace))+
       note('新建成果目录，保留原项目。当前支持直线和圆曲线的连续桩号，断链或未支持的曲线会提示停止。'),
       cancel+btn('createRoad',native?'选择项目并建模':'生成曲面','road','primary'));
    return;
  }
  const options=option('demo','星岚教学矿 · 12 条风路')+examples.options()+(home.batches||[]).map((b,k)=>option(k,b.name+' · '+b.count+' 段')).join('');
  modal('新建井巷联用会话',field('会话名称',txt('newName','例如 星岚方案 02'))+
    field('基础模型','<select id="seed">'+options+'</select>')+
    '<div id="batchPin" hidden></div>'+note('为每个会话准备独立的工作副本，并核对可用的 3DMine、Ventsim 和 SolidCraft 文件。')+
    (home.batches?.length?'':note('要使用自己的工程，先将已复核的联合建模批次放进当前工作区。'))+
    pathRow(home.workspace),cancel+btn('create','创建并核对','plus','primary'));
  pinBatch=null;$('newName').focus();
}
function loadBatchPin(){
  const k=$('seed').value,el=$('batchPin');pinBatch=k==='demo'||examples.known(k)?null:home.batches[Number(k)];
  if(examples.known(k)){el.hidden=false;el.innerHTML=examples.description(k);return;}
  el.hidden=!pinBatch;el.innerHTML=pinBatch?'<small>当前检测到的清单摘要</small>'+pathRow(pinBatch.sha256)+
      field('请按原交接记录核对并输入 SHA-256',txt('pin','64 位摘要',64)):'';
}
async function saveNew(){
  const name=$('newName').value.trim();
  if(!name)throw Error('请填写未使用的名称。');
  if(kind==='mine'){
    const key=$('seed').value;
    const args=examples.known(key)?{session:name,example:key}:{session:name,demo:key==='demo'};
    if(pinBatch){
      args.batch=pinBatch.name;args.expected_sha256=$('pin').value.trim().toLowerCase();
      if(args.expected_sha256!==pinBatch.sha256)throw Error('输入的摘要与本批次不符。');
    }
    const data=await call('new',args);
    if(hub&&!data.teaching)await hub.bind('mine',name,data.source_sha256);
    home=await call('home');close();showState(data);
    if(key==='yunxiu_west'&&data.example==='yunxiu_air'&&!MineLive.message(data)){
      selectSegment(88);view.focus();
      await examples.locate(data,activeRow(),true);
    }else toast('会话已创建。可在“文件位置”中查看副本。');
  }else{
    const result=await call(native?'choose_road':'build_road',{name,project:$('projectFile')?.value.trim()});
    if(result.cancelled){$('derror').hidden=true;return;}
    home=await call('home');close();
    if(hub){
      const created=home.roads.find(x=>x.name===name);
      if(created)await hub.bind('road',name,created.sha256);
      home=await call('home');
    }
    await loadRoad(home.roads.find(x=>x.name===name));
    toast('三维道路已生成，共 '+count(result.station_count)+' 个横断面。');
  }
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
async function commit(mode,more={}){
  const before=session.no;
  const args={session:session.session,revision:session.revision,mode,...more};
  if(['sync','resolve','reset'].includes(mode))args.ticket=session.ticket;
  const data=await call('apply',args);
  close();home.sessions=home.sessions.map(s=>s.session===data.session?{...s,no:data.no,revision:data.revision}:s);
  showState(data,true);toast(data.pending?.length?'已有另一笔保存等待核对。请先查看差异。':before===data.no?'已重新核对副本。':'已生成并核对第 '+data.no+' 版，原版本保留。');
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
  home=data;session=roadItem=roadCache=latest=null;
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
function quantities(number=null,sc=false){
  draftGuard();
  if(snapshot||kind!=='mine'||!session||latest||session.state!=='clean')throw Error('请先核对联用会话和工作副本，再复核井巷体积。');
  const args={session:session.session,revision:session.revision,revision_no:number??session.no,solidcraft:sc};
  const saved=selected;
  return run(sc?'用 SolidCraft 复查相交与合并体积':'读取原生断面并核对多重覆盖',async()=>{
    const data=await call('quantities',args);
    if(session?.revision!==args.revision||data.source.head!==args.revision||data.source.no!==args.revision_no)
      throw Error('计量版本发生变化，请先刷新。');
    modal('井巷几何量复核','<div id="qRoot" class="mq"></div>',btn('close','关闭','','framed'));
    $('dialog').classList.add('q-wide');
    const hooks={
      selected:saved,
      actions:node=>{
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
    if(data.source.no===session.no)hooks.jump=id=>{
      if(busy||!model.segments.some(s=>s.airway_id===id))return;
      close();selectSegment(id);view.focus();$('detail').scrollTop=0;
    };
    window.MineQuantities.mount($('qRoot'),data,hooks);
  });
}
function more(){
  const option=(code,ic,label,desc)=>btn(code,'<span>'+label+'<small>'+desc+'</small></span>',ic,'tool',label);
  const actions=native?
   option('legacy-project','doc','独立报告工具','单独打开传统报告窗口')+
   option('legacy-suite','layers','联合建模','已有报告项目的多软件路线')+
   option('legacy-practice','book','独立练习窗口','打开完整练习工具，可导出进度和查阅作答历史')+
   option('switch','sync','切换工作区','仅更改本窗口，选择包含各项目的上级目录')+
   option('return','path','回到默认工作区','与默认 MCP 项目目录共用')+
   option('workspace','folder','打开工作区','使用本机资源管理器'):'';
  const exporting=(!hub||hub.main())&&(kind==='road'?roadItem:session)?option('export','copy','导出离线网页','在本机生成可独立浏览的三维模型'):'';
  const locations=(!hub||hub.main())&&(kind==='road'?roadItem:session)?option('paths','folder','文件位置',kind==='road'?'成果目录与核对清单':'工作副本与封存版本'):'';
  const planning=(!hub||hub.main())&&(kind==='mine'&&session)?option('plans','layers','方案与版本','预览批量修改、另建方案、对比差异与导出')+
    (model?.kind==='network'?option('routeOpen','pen','图上改线 · 调坡','拖动节点、平移路线、固定两端调坡与批量改断面'):'')+
    option('quantities','cube','井巷几何量复核','核对原生实体、交汇体积、重复量与合并体积')+
    option('share','sync','共用几何','在两个会话间核对节点和断面，保留各自的通风条件')+
    (mayFollow()?option('realtime','sync','即时联动','更新共享草稿，在桌面端连接 SolidCraft 参数副本')+
     option('history','history','历史版本','查阅已发布版本与取回记录')+option('refresh','sync','重新读取项目','核对磁盘上的最新版本'):'')+
    (mayPlace()?option('facilities','wind','通风设施','布置风门、密闭、调节风窗和风帘，试算前后变化'):'')+
    (mayTest()?option('f5-start','wind','Ventsim 复测','准备会话初值、核对 F5.vsm、将存档读数接收为新版'):'')+
    (session.kind==='report'?option('air-start','wind','补充风网','用 Word 补充井巷和边界，分开建立实体与通风方案'):''):'';
  modal('工作区与工具',option('rep-home','doc','报告建模','从 Word 报告到方案图、原生文件和联用会话')+planning+option('yunxiu','cube','云岫全矿','虚构案例 · 井下、工业广场、道路与 F5 对照')+option('classroom','book','练习中心','查找 128 题、交读数与文件、继续上次进度')+locations+exporting+actions+option('refresh','sync','重新读取项目','检查当前会话与可用批次')+
    option('selfCheck','check','非道路自检','用内置教学数据检查练习、3DP、实体映射与风网')+
    option('help','help','联用说明','支持的文件、方向与限制')+
    (side?option('stopPanel','x','关闭临时面板','停止本机侧栏与本窗口的监听，保留项目和历史'):'')+'<h3>本机工作区</h3>'+pathRow(home.workspace)+
    note((home.monitored?'当前监听 · '+home.monitored+'。':'')+'版本 '+home.version+' · 3DMine / Ventsim / SolidCraft / 纬地'));
}
function help(){
  modal('工作台使用说明',
    '<h3>观察模型</h3><p>窄屏可在主视图下切换列表、属性、风量，或在道路页切换图层、断面与待核项。左键拖动旋转，右键或 Shift 拖动平移，滚轮缩放。点击一段井巷或路线，双击定位。按 F 看全图，按 1、2、3 切换视角。</p>'+
    (snapshot?'':('<h3>井巷保存联动</h3><p>新建会话，先用教学矿的 V11 长度试一次。打开“文件位置”查看工作副本。开启监听后只处理保存到约定文件的改动。</p>'+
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
  view.layer(key,on);
  for(const e of document.querySelectorAll('[data-layer]'))if(e.dataset.layer===key){
    if(e.tagName==='INPUT')e.checked=on;else e.classList.toggle('off',!on);
  }
}
function showStation(){
  const text=$('chainage').value.trim().replace(/^k/i,'').replace('＋','+').replace('−','-');
  const m=/^(-?)(\d+)\+(\d+(?:\.\d+)?)$/.exec(text);
  const value=m?((+m[2])*1000+Number(m[3]))*(m[1]?-1:1):/^-?\d+(\.\d+)?$/.test(text)?Number(text):NaN;
  if(!Number.isFinite(value)||value<currentRoad.check.first-.001||value>currentRoad.check.last+.001){
    toast('请输入本路线范围内的桩号或米数。',true);return;
  }
  const j=nearest(currentRoad.sections,value);
  setStation(j,true);
  if(Math.abs(value-view.section.chain)>.00051)toast('已定位最近的实际断面 '+station(view.section.chain));
}
function updateDialogProgress(){
  if($('dialog').open&&$('derror').textContent.endsWith('…'))$('derror').hidden=true;
}
function act(el){
  const action=el.dataset.do;
  if(busy)return;
  if(hub?.act(el,action))return;
  if(action==='realtime'||action==='facilities'){
    draftGuard();
    if(!mayFollow())throw Error('请先选择一份矩形风网会话。');
    close();return run('读取共享草稿',()=>realtime.open(session,selected,null,action==='facilities'));
  }
  if(action==='slim')return slim(el.dataset.pane);
  if(['iso','top','side','east'].includes(action))return view.orientation(action);
  if(action==='fit')return view.fit();
  if(action==='focus')return view.focus();
  if(action==='plus'||action==='minus')return view.zoom(action==='plus'?1.3:1/1.3);
  if(action==='screen')return $('app').classList.toggle('wide');
  if(action==='theme'){userTheme=true;return setTheme(!document.documentElement.classList.contains('dark'));}
  if(action==='expand')return rpc('ui/request-display-mode',{mode:hostContext.displayMode==='fullscreen'?'inline':'fullscreen'}).then(context).catch(fail);
  if(action==='help')return help();
  if(action==='close'){if(!plans.keepDraft())close();return;}
  if(action==='layer')return chooseLayer(el.dataset.layer,view.layers[el.dataset.layer]===false);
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
  if(action==='quantities')return quantities();
  if(action==='wind-lab'){draftGuard();return windLesson();}
  if(f5.handle(el,action)||air.handle(el,action)||studies.handle(el,action)||plans.handle(el,action)||classroom.handle(el,action))return;
  if(action==='cancelEdit'){draft=false;if(latest)return run('读取最新版本',refresh);mineDetails();return;}
  if(action==='commit')return run('重新建模并逐项检查',()=>commit('edit',{changes:captureChanges(),reason:$('reason').value.trim()}));
  if(hub&&action==='refresh'&&!hub.main()){close();return run('刷新项目',async()=>{home=await call('home');await hub.choose(hub.current());});}
  if(action==='refresh'||action==='discard'){
    if(draft&&action!=='discard')return modal('重新读取会话',note('面板里的未提交输入将被放弃。工作副本和历史版本保持不变。','warnbox'),
      cancel+btn('discard','放弃输入并刷新','','danger'));
    close();return run('核对最新项目',refresh);
  }
  if(action==='paths')return paths();
  if(action==='reveal')return run('打开成果位置',async()=>{await reveal(el.dataset.target);close();});
  if(native&&action==='askOpenH'){
    draftGuard();
    if(latest||session.state!=='clean')throw Error('请先刷新并核对工作副本。');
    return modal('在 3DMine H 版中打开',note('会话　'+session.session+' · 第 '+session.no+' 版')+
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
  if(hub&&action==='overlayLocate'){
    draftGuard();
    return run('打开全矿模型',()=>hub.whole(activeRow()));
  }
  if(action==='yunxiu'&&!snapshot){
    close();if(hub)return run('打开云岫',()=>hub.choose('云岫铜矿'));return window.MiningShowcase().catch(fail);
  }
  if(action==='yxBack')return $('yxCase')?.close();
  if(action==='yxFollow'&&kind==='mine'&&!snapshot){
    draftGuard();
    const before=session,id=selected;
    return run('核对云岫会话，打开全矿跟随',async()=>{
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
  if(action==='create'||action==='createRoad')return run(action==='create'?'生成工作副本并回读':'选择文件后将核对路线和横断面',saveNew);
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
  try{act(el);}catch(err){fail(err);}
});
on(document,'input',e=>{
  const el=e.target;
  if(el.id==='filter'){query=el.value;segmentList();return;}
  if(el.id==='slider')return setStation(+el.value);
  if(el.dataset.edit&&!el.readOnly){
    draft=true;$('editControls').hidden=false;$('editHint').hidden=true;
  }
});
on(document,'change',e=>{
  const el=e.target;
  if(el.id==='seed')loadBatchPin();
  if(el.dataset.layer)chooseLayer(el.dataset.layer,el.checked);
  if(el.id==='project'){
    const next=el.value;
    if(draft){bar();toast('请先提交或撤销当前输入。',true);return;}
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
  if((hub&&!hub.main())||busy||$('rt').open||$('dialog').open||$('yxCase')?.open||$('overlayCase')?.open||e.altKey||e.ctrlKey||e.metaKey)return;
  if(e.target.id==='chainage'&&e.key==='Enter'){e.preventDefault();showStation();return;}
  if(['INPUT','SELECT','BUTTON','TEXTAREA'].includes(e.target.tagName))return;
  if(e.key.toLowerCase()==='f')view.fit();
  if(['1','2','3','4'].includes(e.key))view.orientation(['iso','top','side','east'][+e.key-1]);
  if(e.key==='Escape')$('app').classList.remove('wide');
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
let hub=null;
/*LOCAL_PROJECTS*/
boot();
/* end */
})();
