// Integrated navigation across desktop, MCP App and loopback panel. Use explicit membership only.
if(!snapshot&&(native||child||side))hub=(()=>{
 const app=$('app'),tabs=$('tabs'),bar=$('bar'),overlay=$('overlayCase'),yx=$('yxCase');
 let current='',mode='',workspace='',refreshing=false,syncError=false;
 const remembered=new Map();
 const lines=()=>home.projects||[],pick=()=>lines().find(g=>g.name===current);
 const own=(type,id)=>lines().find(g=>g[type]?.includes(id));
 const el=(id,cls='')=>{const e=document.createElement('div');e.id=id;e.className=cls;return e};
 const stale=el('modelVersionNotice');
 stale.hidden=true;stale.textContent='全矿图层与当前井巷版本不同。最新成果请查看「井巷联动」。';
 const tools=el('moduleBar'),page=el('projectPage'),dock=el('projectScene'),newBox=el('newBox'),globalTabs=el('legacyTabs');
 app.classList.add('projectMode');
 globalTabs.hidden=true;globalTabs.append(...tabs.children);app.append(globalTabs);
 tabs.setAttribute('aria-label','项目列表');
 newBox.innerHTML=btn('pc-new','新建项目','plus','framed')+ic('pc-reload','sync','刷新项目列表');
 tabs.after(newBox);
 bar.before(tools,stale);app.append(page,dock);
 dock.append(overlay,yx);
 for(const d of [overlay,yx]){
   d.classList.add('embeddedCase');
   d.addEventListener('close',()=>{
     if(d.open||mode!=='full'||d!==activeCase())return;
     if(session&&pick()?.sessions.includes(session.session))enter('mine');
     else overview();
   });
 }
 let generic=null;
 const panel=el('bundleView');dock.append(panel);panel.hidden=true;
 function clearModel(){
   generic?.dispose();generic=null;panel.hidden=true;panel.replaceChildren();
 }
 async function renderBundle(g){
   const id=remembered.get(g.name+':sessions');
   const data=await call('project_model',{project:g.name,session:g.view==='session'?(g.sessions.includes(id)?id:g.sessions[0]):null});
   const styles=Object.create(null);
   const colors=['#71dbc8','#e5aa69','#84bef6','#bf98dd','#8eb792','#fdc086','#88b6c3'];
   const layers=data.layers.map((l,i)=>{
      const k='L'+i;styles[k]=[l.layer,colors[i%colors.length]];
      return {...l,layer:k};
   });
   clearModel();panel.hidden=false;
   panel.innerHTML='<aside><h3>全矿图层 · '+layers.length+'</h3><input id="bundleSearch" aria-label="筛选图层" placeholder="搜索图层">'+
   '<div id="bundleList">'+layers.map(l=>'<label><input type="checkbox" checked data-layer-id="'+l.layer+'"><i style="background:'+styles[l.layer][1]+'"></i><span>'+esc(l.object.id)+'</span></label>').join('')+
   '</div><div id="bundleStats">'+(data.points?data.points+' 个点　':'')+data.lines+' 条线　'+data.meshes+' 个网体</div></aside><div id="bundleCanvas" tabindex="0"><div id="bundleV"></div>'+
   '<div class="bundleTop"><b>'+esc(data.version)+'</b><span><button data-report-angle="iso">轴测</button><button data-report-angle="top">俯视</button><button data-report-angle="side">正视</button><button data-report-angle="east">侧视</button><button id="bundleFit">全图</button></span></div>'+
   '<span id="reportScale"></span><div id="bundleDetails">单击模型查看图层及标高</div></div>';
   generic=new MineReportView($('bundleV'),{...data,layers},item=>{
      $('bundleDetails').textContent=item?item.meta.id+'　标高 '+item.world.lo[2].toFixed(2)+' ～ '+item.world.hi[2].toFixed(2)+' m':'单击模型查看图层及标高';
   },styles);
   panel.querySelectorAll('[data-layer-id]').forEach(x=>x.onchange=()=>generic.toggle(x.dataset.layerId,x.checked));
   panel.querySelectorAll('[data-report-angle]').forEach(x=>x.onclick=()=>generic.orientation(x.dataset.reportAngle));
   $('bundleFit').onclick=()=>generic.fit();
   $('bundleSearch').oninput=e=>panel.querySelectorAll('#bundleList label').forEach(x=>x.hidden=!x.textContent.toLowerCase().includes(e.target.value.toLowerCase()));
 }


 const activeCase=()=>pick()?.view==='yunxiu'?yx:pick()?.view==='overlay'?overlay:null;
 function filter(type,arr){
   const g=pick();
   if(!g)return arr||[];
   const key=type==='sessions'?'session':'name';
   return (arr||[]).filter(x=>g[type].includes(x[key]));
 }
 function draw(){
   tabs.innerHTML=lines().map((g,i)=>btn('pc-pick','<span>'+esc(g.name)+'</span>'+(g.view==='yunxiu'?'<small>示例</small>':''),g.view?'layers':'folder',g.name===current?'active':'',g.name,
     'data-index="'+i+'" aria-pressed="'+(g.name===current)+'"')).join('');
   const selectedTab=tabs.querySelector('.active');
   if(selectedTab){
     if(selectedTab.offsetLeft<tabs.scrollLeft||selectedTab.offsetLeft+selectedTab.offsetWidth>tabs.scrollLeft+tabs.clientWidth)
       tabs.scrollLeft=selectedTab.offsetLeft-(tabs.clientWidth-selectedTab.offsetWidth)/2;
   }
   const g=pick();
   if(!g)return;
   const tool=(k,t,i)=>btn('pc-'+k,t,i,mode===k?'chosen':'',t,'aria-pressed="'+(mode===k)+'"');
   tools.innerHTML=tool('about','项目概览','folder')+(g.view?tool('full','全矿模型','layers'):'')+
       tool('mine','井巷联动','cube')+tool('road','道路三维','road')+tool('report','报告建模','doc')+
       '<div class="spacer"></div><span class="pc-note">'+(home.monitored?'监听中 · '+esc(home.monitored):g.view==='yunxiu'?'教学项目':g.view==='overlay'?'全矿图层 · 空间核对':'本机项目')+'</span>';
   stale.hidden=!(mode==='full'&&g.session_revision&&home.sessions.some(s=>s.session===g.name&&s.revision!==g.session_revision));
   document.title=g.name+' · 矿山模型工作台';
 }
 tabs.addEventListener('wheel',e=>{
   if(tabs.scrollWidth<=tabs.clientWidth||Math.abs(e.deltaX)>Math.abs(e.deltaY))return;
   e.preventDefault();tabs.scrollLeft+=e.deltaY;
 },{passive:false});
 function leave(){
   clearModel();
   for(const d of [overlay,yx])if(d.open)d.close();
   app.classList.remove('pcMax','wide');
 }
 function enter(next){
   mode=next;app.dataset.section=mode;
   if(next!=='full')leave();
   draw();
 }
 function reset(){
   session=null;model=null;currentRoad=null;roadItem=null;latest=null;kind='mine';query='';
   $('notice').hidden=true;$('profile').hidden=true;
   view.clear();
 }
 function use(name){
   if(workspace!==home.workspace){workspace=home.workspace;current='';remembered.clear();}
   if(current!==name){current=name;mode='';leave();reset();}
 }
 function observe(type,id){
   if(!id)return;
   let g=own(type,id);
   if(!g&&type==='sessions'){
     const r=home.sessions.find(x=>x.session===id);
     if(r?.example?.startsWith('yunxiu'))g=lines().find(v=>v.view==='yunxiu');
     else g=lines().find(v=>v.name===id);
     if(!g){g={name:id,view:'',sessions:[],roads:[]};home.projects.push(g);}
     if(!g.sessions.includes(id))g.sessions.unshift(id);
   }
   if(!g)return;
   if(workspace!==home.workspace){workspace=home.workspace;remembered.clear();}
   current=g.name;remembered.set(current+':'+type,id);enter(type==='sessions'?'mine':'road');
 }
 function overview(empty=false){
   const g=pick();if(!g)return;
   enter(empty?'no-mine':'about');
   const button=(action,ico,t,body)=>btn(action,'<span><strong>'+esc(t)+'</strong><small>'+esc(body)+'</small></span>'+icon('right'),ico,'pc-card',t);
   const mine=g.sessions.length,roads=g.roads.length;
   const summary=g.view==='overlay'?'按类别查看矿山图层并定位井巷':g.view==='yunxiu'?'井上下工程与通风教学模型':'浏览本项目已生成的原生图层';
   page.innerHTML='<div class="pc-width"><div class="pc-heading">'+icon(empty?'cube':'folder')+'<div><h1>'+esc(g.name)+'</h1><p>'+
     (empty?'本项目还没有井巷会话。可从报告生成井巷，或选用工作区内已核对的建模批次。':
       (mine?mine+' 个井巷会话':'暂未建立井巷会话')+'　·　'+(roads?roads+' 条道路':'暂未导入道路')+'　·　'+(g.report?'已有报告记录':'暂未生成报告'))+
     '</p></div></div><div class="pc-cards">'+
     (g.view?button('pc-full','layers','全矿模型',summary):'')+
     button(mine?'pc-mine':'pc-build','cube',mine?'井巷联动':'新建井巷会话',mine?g.sessions.join('、'):'选择已核对的批次或单独创建教学案例')+
     button('pc-road','road','道路三维',roads?g.roads.join('、'):'导入本项目的纬地道路')+
     button('pc-report','doc','报告建模',g.report?'打开项目成果与复核记录':'从地质报告和设计资料开始')+
     '</div><p class="pc-foot">'+icon('folder')+esc(home.workspace)+'</p></div>';
   if(empty)tools.querySelector('[data-do="pc-mine"]').classList.add('chosen');
 }
 function reportPage(){
    const g=pick();if(!g)return;
    enter('report');
    page.innerHTML='<div class="pc-width"><div class="pc-heading">'+icon('doc')+'<div><h1>'+esc(g.name)+' · 报告建模</h1>'+
      '<p>选择地质报告、井巷断面和配套资料，核对输入后生成成果。</p></div></div><div class="pc-cards">'+
      (g.report?btn('pc-review','<span><strong>复查已有成果</strong><small>模型、原始资料与核对事项</small></span>','cube','pc-card','复查已有成果'):'')+
      btn('rep-blank','<span><strong>从报告建模</strong><small>选择 Word 及工程配套文件</small></span>','doc','pc-card','从报告建模')+
      btn('rep-home','<span><strong>报告记录与工具</strong><small>查看本项目记录或按名称复查项目</small></span>','history','pc-card','报告记录与工具')+
      '</div></div>';
 }
 function canLink(g,info){return g?.name===info.project&&!!info.session_revision&&g.sessions.includes(info.project)&&home.sessions.some(s=>s.session===info.project&&s.revision===info.session_revision)&&
     (session?.session!==info.project||MineScene.match(session,g));}
 async function whole(segment=null,axis=null){
   const g=pick();
   if(!g?.view){overview();return;}
   if(mode==='full'&&(activeCase()?.open||generic))return;
   enter('full');
   try{
     if(g.view==='bundle'||g.view==='session'){
       await renderBundle(g);
     }else if(g.view==='yunxiu'){
       if(!yx.open)yx.show();
       await window.MiningShowcase(null,axis);
     }else{
       await window.MineScene.open({call,project:g,segment,available:info=>canLink(g,info),jump:(info,key,n,id)=>run('定位井巷',async()=>{
         draftGuard();
         const data=await call('state',{session:info.project,verify:true,inspect:true,include:true});
         const hit=data.model.segments.find(s=>s.airway_id===id);
         if(!MineScene.match(data,g)||hit?.axis_layer!=='AX_'+key||hit.segment!==n)throw Error('井巷会话已改变，请先核对版本。');
         showState(data);selectSegment(id);view.focus();
       })});
     }
   }catch(e){overview();throw e;}
 }
 async function section(next,axis=null){
   const g=pick();if(!g)return;
   if(next==='about')return overview();
   if(next==='full')return whole(null,axis);
   if(next==='report'){
     return reportPage();
   }
   if(next==='mine'){
     if(!g.sessions.length)return overview(true);
     const prev=remembered.get(current+':sessions');
     const name=g.sessions.includes(prev)?prev:g.sessions[0];
     if(session?.session===name&&kind==='mine'&&model&&mode==='mine')return;
     await loadSession(name);
   }
   if(next==='road'){
     const choices=filter('roads',home.roads);
     const prev=remembered.get(current+':roads');
     const item=choices.find(i=>i.name===prev)||choices[0];
     if(!item){session=null;enter('road');roadEmpty();return;}
     await loadRoad(item);
   }
 }

 async function choose(name,prefer='',axis=null){
   const g=lines().find(p=>p.name===name)||lines()[0];
   if(!g)return;
   use(g.name);
   const next=prefer||(g.view?'full':g.sessions.length?'mine':g.roads.length?'road':'about');
   try{await section(next,axis);}catch(e){overview();throw e;}
 }
 function updatePicker(){
   const g=pick();if(!g)return;
   const mine=kind==='mine',items=mine?g.sessions:g.roads,which=mine?session?.session:roadItem?.name;
   $('picker').hidden=items.length===0;
   $('project').setAttribute('aria-label',mine?'项目内井巷会话':'项目内道路');
   $('project').innerHTML=items.map(x=>option(x,x,x===which)).join('');
   draw();
 }
 function catalog(data){
   home=data;
   if(!pick())return;
   if(mode==='report')reportPage();
   else if(mode==='about'||mode==='no-mine')overview(mode==='no-mine'&&!pick().sessions.length);
   else updatePicker();
 }
 async function reload(){
   await reconcile(await call('home'),true);
 }
 async function bind(kind,name,pin,project=current){
   if(!project||!name)return;
   try{await call('project_attach',{kind,name,pin,project});}
   catch(e){toast('成果已保存，项目归属未改变。'+e.message,true);}
 }
 const actions={
   'pc-review':()=>run('读取项目报告',()=>studies.showProject({project:current})),
   'pc-new':()=>{
      modal('新建项目',field('项目名称',txt('pcName','例如 青山磷矿',80))+note('建好后可在项目内添加井巷、道路和报告。'),cancel+btn('pc-create','创建项目','plus','primary'));
      $('pcName').focus();
   },
   'pc-create':()=>run('创建项目',async()=>{
      const name=$('pcName').value.trim();if(!name)throw Error('请填写项目名称。');
      await call('project_create',{name});home=await call('home');close();await choose(name);
   }),
   'pc-reload':()=>run('刷新项目列表',reload),
   'pc-pick':el=>{const name=lines()[+el.dataset.index]?.name;if(!name||name===current)return;
      return run('打开项目',async()=>{home=await call('home');await choose(name);});},
   'pc-build':()=>{kind='mine';return run('选择建模批次',async()=>{home=await call('home');chooseNew();});}
 };
 function actLocal(el,action){
   if(!action.startsWith('pc-'))return false;
   draftGuard();
   if(Object.hasOwn(actions,action))actions[action](el);
   else run('打开项目功能',async()=>{
     home=await call('home');
     if(!pick())return choose('');
     await section(action.slice(3));
   });
   return true;
 }
 async function initial(){
   // Let the primary canvas acquire its size and draw before docking another view.
   if(mode==='mine'||mode==='road'){
     await new Promise(resolve=>{
       const timeout=setTimeout(resolve,500);
       requestAnimationFrame(()=>requestAnimationFrame(()=>{
         clearTimeout(timeout);resolve();
       }));
     });
   }
   const g=pick()||lines()[0];
   if(!g)return;
   if(!pick()||g.view==='overlay'||g.view==='bundle')await choose(g.name);
   else draw();
 }
 function fingerprint(data){
   return JSON.stringify([data.projects,data.sessions.map(s=>[s.session,s.revision]),data.roads.map(r=>[r.name,r.sha256]),data.monitored]);
 }
 function modelKey(data,g){
   if(!g)return '';
   if(g.view!=='session'){
     const linked=g.session_revision?data.sessions.find(s=>s.session===g.name)?.revision:null;
     return JSON.stringify([g.view,g.manifest_sha256,g.modelStamp,linked]);
   }
   const prev=remembered.get(g.name+':sessions');
   const name=g.sessions.includes(prev)?prev:g.sessions[0];
   return JSON.stringify([g.view,name,data.sessions.find(s=>s.session===name)?.revision]);
 }
 async function reconcile(data,force=false){
   const next=data.projects?.find(g=>g.name===current);
   if(!next){home=data;return choose('');}
   const before=pick();
   const changed=modelKey(home,before)!==modelKey(data,next);
   const road=mode==='road'&&data.roads.find(x=>x.name===roadItem?.name&&next.roads.includes(x.name));
   home=data;
   if(mode==='full'&&(changed||force)){
     leave();
     return section(next.view?'full':'about');
   }
   if(mode==='mine'&&session&&!next.sessions.includes(session.session)){
     reset();return section('mine');
   }
   if(mode==='road'&&(!road||road.sha256!==roadItem?.sha256)){
     reset();return section('road');
   }
   if(mode==='no-mine'&&next.sessions.length)return section('mine');
   catalog(data);
 }
 const idle=()=>appReady&&!busy&&!draft&&!polling&&!document.hidden&&!$('dialog').open&&!$('rt').open;
 async function scan(){
   if(!idle()||refreshing)return;
   const prior=home,scope=current,sectionName=mode;
   refreshing=true;
   try{
     const data=await call('home');
     if(home===prior&&scope===current&&sectionName===mode&&idle()&&fingerprint(data)!==fingerprint(prior)){
       await run('同步项目',()=>reconcile(data));
     }
   }catch(e){
     if(!syncError){syncError=true;toast('工作区暂时无法同步，将自动重试。'+e.message,true);}
     return;
   }finally{refreshing=false;}
   syncError=false;
 }
 setInterval(scan,3500);
 window.addEventListener('focus',scan);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)scan();});

 $('dialog').addEventListener('close',()=>setTimeout(scan,120));
 on(document,'keydown',e=>{
   if(e.key==='Enter'&&e.target.id==='pcName'&&!busy){e.preventDefault();$('dialog').querySelector('[data-do="pc-create"]')?.click();}
 });
 return {canLocate:()=>MineScene.match(session,pick()),act:actLocal,current:()=>current,observe,initial,choose,whole,updatePicker,bind,filter,
   main:()=>['mine','road'].includes(mode),scan,draw,mode:()=>mode};
})();
