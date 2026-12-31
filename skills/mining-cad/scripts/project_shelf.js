// Integrated navigation across desktop, MCP App and loopback panel. Use explicit membership only.
if(!snapshot&&(native||child||side))hub=(()=>{
 const app=$('app'),tabs=$('tabs'),bar=$('bar'),overlay=$('overlayCase'),yx=$('yxCase');
 let current='',mode='',workspace='',refreshing=false,syncError=false;
 const remembered=new Map(),modelViews=new Map();
 // Switching projects remembers a location, never an operation or unsaved geometry.
 const visits=new Map(),previousMine=new Map();
 function saveLocation(){
   rememberMine();
   if(!current||!mode||workspace!==home.workspace||!home.workspace_id)return;
   const v=selectedView(),g=pick();
   if(!v||!g)return;
   const record={...v,type:navType(g,v.page),workspace:home.workspace_id};
   if(v.page==='mine'&&session?.session===v.item&&!draft&&view.model){
     record.revision=session.revision;
     record.selection=selected;
     record.camera=view.bookmark();
   }
   visits.set(current,record);
 }
 function lastPlace(g){
   if(!g)return null;
   return window.MineCover.revisit(home,g,tabsOf(g).map(t=>t[0]),visits.get(g.name));
 }
 function returnTitle(g){
   const prior=g?.name!==current&&lastPlace(g);
   if(!prior||prior.page==='about')return '';
   const caption=byId.get(prior.page)?.[1];
   return caption?'返回'+caption+(prior.item?' · '+prior.item:''):'';
 }
 async function recallLocation(prev){
   if(!prev?.camera||!Number.isSafeInteger(prev.selection)||mode!=='mine'||draft||!view.cad)return;
   const {selection:id,camera,item}=prev,cad=view.cad;
   await cad.ready();
   if(cad!==view.cad||draft||cad.guard()||mode!=='mine'||session?.session!==item||
      session.revision!==visits.get(current)?.revision||!model.segments.some(s=>s.airway_id===id)||
      cad.hidden('v'+id)||cad.locked('v'+id))return;
   selectSegment(id);
   if(selected===id)view.recall(camera);
 }

 const lines=()=>home.projects||[],pick=()=>lines().find(g=>g.name===current);
 const own=(type,id)=>lines().find(g=>g[type]?.includes(id));
 const el=(id,cls='')=>{const e=document.createElement('div');e.id=id;e.className=cls;return e};
 const stale=el('modelVersionNotice');
 stale.hidden=true;stale.textContent='全矿图层与当前井巷版本不同。最新成果请查看「巷道编辑」。';
 const tools=el('moduleBar'),page=el('projectPage'),dock=el('projectScene'),newBox=el('newBox'),globalTabs=el('legacyTabs');
 app.classList.add('projectMode');
 globalTabs.hidden=true;globalTabs.append(...tabs.children);app.append(globalTabs);
 tabs.setAttribute('aria-label','项目列表');
 const scopeName=el('pcScopeLabel');
 scopeName.textContent='项目';scopeName.setAttribute('aria-hidden','true');
 tabs.before(scopeName);
 const planLabel=document.createElement('label');
 planLabel.id='planLabel';planLabel.htmlFor='project';planLabel.textContent='方案';
 $('picker').before(planLabel);
 newBox.innerHTML=btn('pc-switch','<span></span>'+icon('down'),'','pc-switch','切换项目','id="pcSwitcher" aria-haspopup="dialog"')+
   btn('pc-new','<span>新建项目</span>','plus','framed','新建项目','aria-label="新建项目"')+ic('pc-reload','sync','刷新项目目录');
 tabs.after(newBox);
 bar.before(tools,stale);app.append(page,dock);
 dock.append(overlay,yx);
 function childDialogs(d){
   return Array.from($(d===yx?'yxHost':'overlayHost')?.shadowRoot?.querySelectorAll('dialog[open]')||[]);
 }
 const hasModal=()=>$('dialog').open||$('rt').open||[overlay,yx].some(d=>d.open&&childDialogs(d).length);
 for(const d of [overlay,yx]){
   d.classList.add('embeddedCase');
   d.addEventListener('close',()=>{
     if(d.open)return;
     for(const dialog of childDialogs(d))dialog.close();
     if(mode!=='full'||d!==activeCase())return;
     if(session&&pick()?.sessions.includes(session.session))enter('mine');
     else overview();
   });
 }
 let generic=null,canvasSource=null;
 const panel=el('bundleView');dock.append(panel);panel.hidden=true;
 function clearModel(){
   canvasSource=null;
   generic?.dispose();generic=null;panel.hidden=true;panel.replaceChildren();
 }
 // Installed controls are independent of project files. A new model appears unless explicitly hidden.
 const catalogGroups=[
   ['项目资料',[
     ['full','全矿总览','cube','把项目里的各类模型放在一起看'],
     ['m-geology','地质图层','layers','查看矿体、岩层、地形和界线'],
     ['report','地质建模','doc','从地质报告建模，复查各轮成果']]],
   ['巷道设计',[
     ['mine','巷道设计','cube','选中巷道，拖动端点或整段移动'],
     ['route','路线编辑','pen','调整矩形风网的路线、断面和坡度'],
     ['quantities','井巷工程量','chart','核对井巷实体、交汇和合并体积']]],
   ['通风设计',[
     ['network','通风设计','wind','查看风路与风量，或为井巷补建风网'],
     ['facilities','通风设施','wind','在风网上布置风门、密闭、调节风窗和风帘'],
     ['ventsim','Ventsim 复测','sync','准备复测任务，核对返回的计算结果']]],
   ['总图设计',[
     ['m-road','道路图层','road','查看项目中已建好的道路模型'],
     ['road','道路设计','road','导入纬地路线和横断面，生成三维道路'],
     ['m-industrial','工业场地','cube','查看工业广场和地面工程布置'],
     ['m-drainage','排水工程','path','查看排水沟渠及附属设施']]],
   ['露天开采',[
     ['m-pit','采场设计','cube','查看采场境界与台阶模型'],
     ['m-dump','排土场','layers','查看堆排范围和边坡'],
     ['m-reclamation','土地复垦','layers','查看复垦范围和地形']]],
   ['方案管理',[
     ['plans','方案对比','layers','比较设计差异，另建一套方案'],
     ['history','历史版本','history','查看当前井巷的发布记录和来源']]]
 ];
 // Folder names are part of the import contract and independent of the labels.
 const sourceDirs={geology:'地质',pit:'采场',road:'道路',dump:'排土场',industrial:'工业场地',drainage:'排水',reclamation:'复垦'};
 const oldTerms={mine:'巷道编辑 井巷联动 工作副本 会话 节点 位置',network:'风图 通风网络',route:'断面 改线与调坡',quantities:'井巷几何量',
   full:'全矿模型 全矿联看',report:'报告建模','m-geology':'地质建模',road:'道路三维 纬地道路建模 道路工程量','m-pit':'露天采场 采场工程量','m-industrial':'场地工程量',ventsim:'F5 解算'};
 const items=catalogGroups.flatMap(([,rows])=>rows);
 const byId=new Map(items.map(item=>[item[0],item]));
 const labelFor=id=>byId.get('m-'+id)?.[1]||id;
 const occupied=g=>(g.modules||[]).filter(m=>m.count>0);
 const modelOf=(g,k)=>occupied(g).find(m=>'m-'+m.id===k);
 const isPhysical=s=>s.air_variant==='physical'||s.air_variant==='solid'||s.example==='yunxiu_physical';
 function available(g,key){
   if(key.startsWith('m-'))return g.view==='bundle'&&!!modelOf(g,key);
   if(key==='full')return !!g.view;
   if(key==='report')return !!g.report;
   if(key==='road')return !!g.roads.length;
   return !!g.sessions.length;
 }
 function autoTab(g,key){
   if(!available(g,key))return false;
   if(key==='full')return g.lesson==='pit'||!occupied(g).length||occupied(g).some(m=>!byId.has('m-'+m.id));
   if(['network','route','facilities','ventsim'].includes(key))
     return (home.sessions||[]).some(s=>g.sessions.includes(s.session)&&s.kind==='network'&&(key==='route'||!isPhysical(s)));
   return key.startsWith('m-')||['mine','road','report','quantities'].includes(key);
 }
 function tabsOf(g){
   const pref=g.tabs||{};
   return items.filter(([k])=>!pref.hide?.includes(k)&&(autoTab(g,k)||pref.show?.includes(k)));
 }
 let subpage='',manager=null;
 const activeTab=()=>subpage||mode;
 function manage(){
   const g=pick();
   if(!g)return;
   manager={project:g.name,scope:home.workspace_id,active:new Set(tabsOf(g).map(([k])=>k))};
   const initial=manager.active;
   let category=Math.max(0,catalogGroups.findIndex(([,rows])=>rows.some(([k])=>k===activeTab())));
   if(activeTab()==='about')category=Math.max(0,catalogGroups.findIndex(([,rows])=>rows.some(([k])=>initial.has(k))));
   const mineKinds=home.sessions.filter(s=>g.sessions.includes(s.session));
   const network=mineKinds.some(s=>s.kind==='network');
   const state=key=>{
     const model=modelOf(g,key);
     if(model)return model.count+' 个图层';
     if(key.startsWith('m-'))return '待接入图层';
     if(key==='road')return g.roads.length?g.roads.length+' 条道路':'可导入';
     if(key==='report')return g.report?'已有报告':'可新建';
     if(key==='full')return g.view?'已有模型':'待接入';
     if(!g.sessions.length)return '待建井巷';
     if(['route','facilities','ventsim'].includes(key)&&!network)return '需建风网';
     if(key==='facilities')return '需固定风量';
     if(key==='ventsim')return '需存档初值';
     return '';
   };
   const choice=([k,label,ico,hint])=>{
     const status=state(k);
     const wait=/^(待|需)/.test(status);
     return '<label class="pc-option" data-module="'+k+'"><input type="checkbox" data-tab-choice="'+k+'"'+(initial.has(k)?' checked':'')+'>'+
       '<span class="pc-choice-icon">'+icon(ico)+'</span><span class="pc-caption"><b>'+esc(label)+'</b><small>'+esc(hint)+'</small></span>'+
       (status?'<span class="pc-stock'+(wait?' pc-later':'')+'"'+(wait?' title="可先添加工具，使用时需要满足条件"':'')+'>'+esc(status)+'</span>':'')+'</label>';
   };
   modal('设置项目工具栏 · '+g.name,'<div id="pcChooser">'+
     '<div class="pc-find"><input id="pcQuery" type="search" placeholder="搜索功能，例如 移动、风门、道路" aria-label="搜索所有功能" autocomplete="off">'+
       '<button id="pcEnabled" type="button" aria-pressed="false"></button></div>'+
     '<div class="pc-board"><div class="pc-categories" role="group" aria-label="按工作内容选择">'+
     catalogGroups.map(([title,rows],i)=>'<button type="button" data-group="'+i+'">'+icon(rows[0][2])+'<span>'+esc(title)+'</span><small></small></button>').join('')+
     '</div><section class="pc-checks"><div class="pc-current"><h3 id="pcGroupTitle"></h3>'+
       '<button id="pcToggleGroup" type="button" class="link"></button></div><div class="pc-result">'+items.map(choice).join('')+
     '<p id="pcNoMatch" hidden></p></div></section></div>'+
     '<div class="pc-explain">'+icon('layers')+'<span>勾选只控制本项目的入口。可先添加工具，资料齐备后使用。取消勾选会保留模型和文件。</span></div></div>',
     '<span id="pcDirtyCount" role="status"></span><button id="pcRevert" class="link" type="button">还原选择</button>'+cancel+btn('pc-apply','保存选择','check','primary'));
   const root=$('pcChooser'),query=$('pcQuery'),only=$('pcEnabled'),toggle=$('pcToggleGroup');
   const boxes=Array.from(root.querySelectorAll('[data-tab-choice]'));
   const groups=Array.from(root.querySelectorAll('[data-group]'));
   const clearButton=$('pcRevert');
   let enabled=false,visible=[];
   function update(resetScroll=false){
     const chosen=new Set(boxes.filter(x=>x.checked).map(x=>x.dataset.tabChoice));
     const diff=boxes.filter(x=>x.checked!==initial.has(x.dataset.tabChoice)).length;
     const text=query.value.trim().toLowerCase(),filter=!!text||enabled;
     only.textContent='已选 '+chosen.size+' / '+items.length;
     only.setAttribute('aria-pressed',String(enabled));
     only.title=enabled?'返回工作分类':'只看已选功能';
     groups.forEach((btn,i)=>{
       const rows=catalogGroups[i][1];
       btn.setAttribute('aria-pressed',String(!filter&&category===i));
       btn.querySelector('small').textContent=rows.filter(([k])=>chosen.has(k)).length+' / '+rows.length;
     });
     visible=[];
     boxes.forEach((box,i)=>{
       const row=items[i],k=row[0],group=catalogGroups.find(([,rows])=>rows.includes(row));
       const words=[group[0],row[1],row[3],oldTerms[k]||''].join(' ').toLowerCase();
       const match=filter?(!enabled||box.checked)&&text.split(/\s+/).every(w=>words.includes(w)):group===catalogGroups[category];
       box.closest('label').hidden=!match;
       if(match)visible.push(box);
     });
     $('pcGroupTitle').textContent=(text?'搜索结果':enabled?'已选功能':catalogGroups[category][0])+(filter?' · '+visible.length:'');
     const fully=visible.every(x=>x.checked);
     toggle.hidden=!visible.length;
     toggle.textContent=(fully?'取消全选':'全部选中')+(filter?'结果':'本组');
     $('pcNoMatch').hidden=visible.length>0;
     $('pcNoMatch').textContent=text?'没有匹配的功能，试试“巷道”或“风门”。':'还没有选择功能，请从工作分类中添加。';
     clearButton.hidden=!diff;
     $('pcDirtyCount').textContent=diff?'已更改 '+diff+' 项':'共 '+items.length+' 项功能';
     if(resetScroll)root.querySelector('.pc-result').scrollTop=0;
   }
   for(const [i,b] of groups.entries())b.onclick=()=>{category=i;query.value='';enabled=false;update(true);};
   query.oninput=()=>{enabled=false;update(true);};
   query.onkeydown=e=>{if(e.key==='Escape'&&query.value){e.preventDefault();query.value='';update(true);}};
   only.onclick=()=>{enabled=!enabled;query.value='';update(true);};
   toggle.onclick=()=>{const value=visible.some(x=>!x.checked);visible.forEach(x=>x.checked=value);update();};
   clearButton.onclick=()=>{for(const x of boxes)x.checked=initial.has(x.dataset.tabChoice);update();};
   root.onchange=()=>update();
   update();
 }
 async function applyTabs(){
   if(!manager||manager.project!==current)throw Error('当前项目已变化，请重新选择。');
   const change={show:[],hide:[]};
   for(const el of $('pcChooser').querySelectorAll('[data-tab-choice]')){
     const k=el.dataset.tabChoice;
     if(manager.active.has(k)!==el.checked)change[el.checked?'show':'hide'].push(k);
   }
   if(mode==='road'&&change.hide.includes('road')&&stationEditing())
     throw Error('桩号尚未确认。请保留道路设计模块，或取消设置并先处理桩号输入。');
   if(change.hide.includes(activeTab())&&moduleInputs())
     throw Error('当前模块有尚未完成的编辑。请保留该模块，或取消设置并先完成编辑。');
   const owner=manager,check=data=>{
     if(manager!==owner||owner.project!==current||owner.scope!==home.workspace_id||
        owner.scope!==data.workspace_id||!data.projects.some(g=>g.name===current))
       throw Error('当前项目已变化，请重新选择。');
   };
   check(home);
   if(change.show.length||change.hide.length){
     check(await call('home'));
     await call('desk_nav',{project:current,tabs:change});
   }
   const data=await call('home');check(data);
   manager=null;close();
   await updateModuleCatalog(data,change);
 }
 function summaryOf(g,k,hint){
   const m=modelOf(g,k);
   if(m)return m.count+' 个图层'+(m.views?.length?'　·　'+m.views.length+' 个视图':'');
   if(k==='full')return g.view?(g.view==='yunxiu'?'井上下工程与通风教学模型':g.view==='overlay'?'按类别查看矿山图层并定位井巷':'查看已生成的全矿模型'):'等待接入模型';
   if(k==='mine'&&g.sessions.length)return '移动和编辑巷道 · '+g.sessions.length+' 个方案';
   if(k==='road'&&g.roads.length)return g.roads.join('、');
   if(k==='report'&&g.report)return '复查已有建模成果';
   return k.startsWith('m-')?'接入'+(sourceDirs[k.slice(2)]||labelFor(k.slice(2)))+'图层':hint;
 }
 function bodyHead(title,ico,detail){
   return '<div class="pc-heading">'+icon(ico)+'<div><h1>'+esc(title)+'</h1><p>'+esc(detail)+'</p></div></div>';
 }
 function rootAt(g){return home.workspace+'\\全矿项目\\'+(g.baseProject||g.name);}
 function rememberMine(){
   if(mode!=='mine'||draft||!current||!view.model||!session||workspace!==home.workspace||!home.workspace_id)return;
   const g=pick(),item=session.session;
   if(!g?.sessions.includes(item)||!Number.isSafeInteger(selected)||!model?.segments?.some(s=>s.airway_id===selected))return;
   const camera=view.bookmark();
   if(!camera)return;
   previousMine.set(current,{project:current,workspace:home.workspace_id,item,revision:session.revision,
     selection:selected,camera,w:view.w,h:view.h});
 }
 function savedViews(data,g,entries){
   const shown=new Set(tabsOf(g).map(r=>r[0]));
   if(g.view&&!g.tabs?.hide?.includes('full'))shown.add('full');
   return window.MineMarks.recent(modelViews,data.workspace_id,g,shown,entries);
 }
 const lesson=g=>g.view==='yunxiu'?'地下教学':g.lesson==='pit'?'露天教学':'';
 function overview(){
   const g=pick();if(!g)return;
   enter('about');
   const enabled=tabsOf(g),modules=occupied(g);
   const has=k=>enabled.some(row=>row[0]===k);
   const entryId=remembered.get(current+':sessions');
   const entries=g.sessions.map(k=>home.sessions.find(v=>v.session===k)).filter(Boolean);
   const recent=entries.slice().sort((a,b)=>String(b.at).localeCompare(String(a.at)));
   const entry=entries.find(s=>s.session===entryId)||entries.find(s=>s.session===g.quick?.session)||recent[0];
   const details=has('mine')&&entry;
   const layerCount=modules.reduce((n,m)=>n+m.count,0);
   const dataType=lesson(g)||(entry?.teaching?'教学项目':g.roads.length&&!entry?'道路项目':'本机项目');
   const stat=(v,title)=>'<div>'+icon(title==='井巷方案'?'cube':title==='模型图层'?'layers':title==='道路'||title==='km'?'road':title==='断面'?'layers':title==='待核端点'?'aim':'doc')+'<strong>'+v+'</strong><span>'+title+'</span></div>';
   const counts=(g.sessions.length?stat(entries.length,'井巷方案'):'')+
      (g.reportStages?.length?stat(g.reportStages.length,'报告阶段'):g.report?stat(1,'报告记录'):'')+
      (layerCount?stat(layerCount,'模型图层'):'')+(g.roads.length?stat(g.roads.length,'道路'):'');
   const linkModel=g.view&&!g.tabs?.hide?.includes('full');
   const identity='<div class="hp-identity"><div class="hp-tag">'+icon('folder')+dataType+'</div>'+
       '<h1>'+esc(g.name)+'</h1>'+(counts?'<div class="hp-counts">'+counts+'</div>':'<p>'+(g.view==='yunxiu'?'打开井上下联合示范，查看中段、采场、通风网络和地面设施。':g.view?'已接入全矿模型，可在总览中查看图层。':'从报告、巷道或道路开始，已有成果会在这里汇总。')+'</p>')+'</div>';
   const problem=g.moduleError?note(esc(g.moduleError),'warnbox'):'';
   const path='<details class="hp-path"><summary>'+icon('folder')+' 项目文件位置</summary>'+
       pathRow(g.created||g.modules||g.view==='bundle'?rootAt(g):home.workspace)+'</details>';
   if(details){
     const buttons=(g.view==='yunxiu'&&dualTeaching()?btn('pc-lessons','教学项目','book','framed'):'')+(g.quick?btn('pc-quick','<span>联动 V'+String(g.quick.airway).padStart(3,'0')+'<small>'+esc(g.quick.session)+'</small></span>','sync','framed','打开即时联动 · '+g.quick.session):'')+
        (linkModel?btn('pc-full','查看全矿','cube','primary'):'');
     window.MineLanding.show(page,{group:g,home,recent,entry,sessionKind,icon,esc,call,identity,actions:buttons,note:problem,path,
       prior:previousMine.get(current),marks:savedViews(home,g,entries).slice(0,3)});
     return;
   }
   if(linkModel&&g.lesson==='pit'&&g.view==='bundle'&&!g.moduleError){
     const id=home.workspace_id;
     return window.MineSurface.show(page,{g,call,esc,icon,identity,path,note:problem,
       modules:modules.filter(m=>has('m-'+m.id)),actions:btn('pc-lessons','教学项目','book','framed'),
       active:()=>mode==='about'&&g.name===current&&id===home.workspace_id});
   }
   if(home.road_outline&&!g.view&&!g.report&&!g.sessions.length&&!modules.length&&has('road')&&g.roads.length){
     const choices=filter('roads',home.roads);
     const item=choices.find(i=>i.name===remembered.get(current+':roads'))||choices[0];
     if(item){
       const data={project:g.name,name:item.name,sha256:item.sha256,workspace_id:home.workspace_id};
       const active=()=>mode==='about'&&current===g.name&&home.workspace_id===data.workspace_id&&
           pick()?.roads.includes(item.name)&&home.roads.some(r=>r.name===item.name&&r.sha256===item.sha256);
       const info=stat(number(item.length/1000,3),'km')+stat(count(item.stations),'断面')+
         stat(item.gaps==null?'—':count(item.gaps),'待核端点');
       const choose=choices.length<=1?'':'<select id="rpPicker" aria-label="选择道路">'+choices.map(r=>option(r.name,r.name,item.name===r.name)).join('')+'</select>';
       function open(p,long){
         if(busy||!active())return;
         draftGuard();
         run('定位道路断面',async()=>{
           const latest=await call('home'),group=latest.projects?.find(r=>r.name===g.name);
           const row=latest.roads?.find(r=>r.name===item.name&&r.sha256===item.sha256);
           const message='道路或工作区有变化，请刷新项目概况。';
           if(!active()||latest.workspace_id!==data.workspace_id||!row||!group?.roads.includes(item.name)||
              group.tabs?.hide?.includes('road')||!Number.isInteger(p[0])||p[0]<0||p[0]>=row.stations)throw Error(message);
           home=latest;
           await loadRoad(row);
           if(mode!=='road'||current!==g.name||roadItem?.sha256!==row.sha256||currentRoad?.sections[p[0]]?.[0]!==p[1])
             throw Error(message);
           switchProfile(long,true);setStation(p[0],true);
         });
       }
       window.MineRouteLanding.show(page,{data,icon,esc,call,path,note:problem,open,choose,active,
         prior:roadItem?.sha256===item.sha256?index:null,
         identity:identity.replace(counts,info),action:btn('pc-road','查看道路','road','primary')});
       const picker=$('rpPicker');
       if(picker)picker.onchange=()=>{
         if(!busy&&active()&&g.roads.includes(picker.value)){
           remembered.set(g.name+':roads',picker.value);overview();$('rpPicker')?.focus();
         }
       };
       return;
     }
   }
   const principal=linkModel?btn('pc-full','查看全矿','cube','primary'):
     has('mine')?btn('pc-mine','打开巷道','pen','primary'):has('road')?btn('pc-road','查看道路','road','primary'):
     has('report')?btn('pc-report','报告建模','doc','primary'):btn('pc-find','查找工具','search','primary');
   const blank=!counts&&!g.view&&!g.moduleError&&!g.report&&!g.sessions.length;
   const first=has('m-pit')?'road':has('mine')||has('network')?'mine':'report';
   const startActions=[
     ['report','pc-report','从报告开始','doc'],['mine','pc-build','新建巷道方案','cube'],['road','pc-road','导入纬地道路','road']
   ].filter(([k])=>!g.tabs?.hide?.includes(k));
   const initialButtons=startActions.sort(([k],[j])=>Number(j===first)-Number(k===first))
     .map(([,key,text,ico],i)=>btn(key,text,ico,i?'framed':'primary')).join('');
   const buttons=blank&&initialButtons?initialButtons:principal;
   const card=([k,label,ico,hint])=>btn('pc-'+k,
     '<span><strong>'+esc(label)+'</strong><small>'+esc(summaryOf(g,k,hint))+'</small></span>'+icon('right'),
     ico,'pc-card',hint,k.startsWith('m-')?'data-module-id="'+k.slice(2)+'"':'');
   const tools=catalogGroups.map(([title,rows],i)=>{
     const show=rows.filter(row=>enabled.includes(row));if(!show.length)return '';
     return '<section class="pc-tasks" data-hue="'+i+'"><h3>'+icon(show[0][2])+esc(title)+'</h3><div class="pc-cards">'+show.map(card).join('')+'</div></section>';
   }).join('');
   page.innerHTML='<div class="hp-page"><section class="hp-intro hp-no-preview">'+identity+
       '<div class="hp-links">'+buttons+'</div></section>'+problem+
       '<div class="hp-work hp-no-list"><div class="hp-left"><div class="hp-subhead"><h2>项目工具</h2><small>'+enabled.length+' 项</small></div>'+
       (tools?'<div id="pcEntries">'+tools+'</div>':'<div class="hp-blank">在上方“工具设置”中选择常用功能，也可按 Ctrl + K 查找工具。</div>')+
       '</div></div>'+path+'</div>';
   page.scrollTop=0;
 }
 async function recentSession(el,origin=null){
   const {id,revision,workspace,airway}=el.dataset,owner=current,prior=el._camera,pose=el._pose;
   const data=await call('home'),group=data.projects?.find(g=>g.name===owner);
   const valid=()=>owner===current&&id&&el.isConnected&&el.dataset.id===id&&el.dataset.airway===airway&&
     el.dataset.revision===revision&&workspace&&workspace===data.workspace_id&&workspace===home.workspace_id;
   if(!valid()||origin&&!validCopy(origin,data)||!group?.sessions.includes(id)||group.tabs?.hide?.includes('mine')||
      !data.sessions?.some(s=>s.session===id&&s.revision===revision))throw Error('方案或工作区已变动，请刷新项目。');
   const target=airway?Number(airway):null;
   const state=await call('state',{session:id,inspect:true,verify:true,include:true});
   if(!valid()||state.session!==id||state.revision!==revision||
      origin&&(state.state!=='clean'||state.pending?.length||state.settling||sourceCopy!==origin))
     throw Error('方案版本已有变化，请刷新项目。');
   if(target!==null&&(!Number.isSafeInteger(target)||target<=0||!state.model.segments.some(s=>s.airway_id===target)))
     throw Error('原巷段已不存在，请刷新预览。');
   home=data;showState(state);
   if(target===null)return;
   const cad=view.cad;
   await cad?.ready();
   if(mode!=='mine'||current!==owner||view.cad!==cad||session?.session!==id||session.revision!==revision)return;
   if(cad?.hidden('v'+target)||cad?.locked('v'+target)){
     toast('方案已打开，原巷段已隐藏或锁定。请在外观中核对。');return;
   }
   selectSegment(target);
   if(selected!==target)return;
   if(prior&&prior.item===id&&prior.revision===revision&&prior.selection===target&&prior.project===owner&&prior.workspace===workspace&&prior.w>0&&prior.h>0){
     if(view.recall({...prior.camera,s:prior.camera.s*Math.min(view.w/prior.w,view.h/prior.h)}))return;
   }
   view.align(pose);view.focus();
 }
 async function resumeView(el){
   const record=el._savedMark,owner=current;
   let target;
   await run('核对视点所属模型',async()=>{
     const fresh=await call('home'),g=fresh.projects.find(p=>p.name===owner);
     const rows=g?fresh.sessions.filter(row=>g.sessions.includes(row.session)):[];
     if(!record||current!==owner||!el.isConnected||!g||record.workspace!==fresh.workspace_id||
        record.project!==owner||!savedViews(fresh,g,rows).some(s=>s.frame===record.frame))
       throw Error('视点所属的项目或方案已变化，请刷新后再试。');
     home=fresh;
     if(record.session)remembered.set(owner+':sessions',record.session);
     if(g.modelStages?.length)remembered.set(owner+':modelStages',record.stage);
     await whole(null,null,record.module);
     const candidate=generic;
     await candidate?.cad?.ready();
     if(candidate===generic&&current===owner&&mode==='full')target=candidate;
   });
   if(target&&!target.marks?.resume(record.i,record.frame))toast('模型已打开，视点不再匹配。请在当前版本重新记录。',true);
 }
 const featureText={
   mine:'从联用方案查看井巷、断面、节点及工作副本。',
   route:'在矩形风网方案中查看断面、编辑节点或调整纵坡。可先预览差异再决定是否生成新版。',
   quantities:'核对所选版本的原生实体、交汇体积和合并体积。请先处理工作副本中未确认的改动。',
   network:'在风网方案中查看风路、节点及风量。报告井巷可从原始断面和补充条件建立风网。',
   facilities:'选择带固定风量的矩形风网方案，进入设施布置及试算。最多支持 250 条非等效矩形风路。',
   ventsim:'需要含 Ventsim 初值、环路及固定风量的风网方案。可核对复测任务和回件，解算需在 Ventsim 中手动完成。',
   plans:'比较同一方案的历史版本，或核对关联方案的差异。先处理工作副本中的待确认项。',
   history:'查看已发布版本及来源，按需核对工作副本。',
   full:'本项目尚无全矿模型。可接入已核验的 3DMine 模型或创建井巷方案。'
 };
 // Catalog hints are a first pass only. Working files and component
 // availability are checked on the selected revision before changing view.
 const needsNetwork=k=>['route','facilities','ventsim'].includes(k);
 const usableFor=(k,s)=>!!s&&(!needsNetwork(k)||s.kind==='network'&&(k==='route'||!isPhysical(s)));
 const sessionKind=s=>s.layout_origin?'设计方案':s.kind==='report'?'报告井巷':isPhysical(s)?'井巷实体':'通风网络';
 function schemeOptions(g,k,label,ico){
   const sessions=new Map(home.sessions.map(s=>[s.session,s]));
   const all=g.sessions.map(v=>sessions.get(v)).filter(Boolean);
   const rows=all.filter(s=>usableFor(k,s));
   const wantAir=needsNetwork(k)||k==='network';
   const prev=remembered.get(current+':sessions');
   const chosen=rows.find(s=>s.session===prev)||(wantAir&&rows.find(s=>s.kind==='network'&&!isPhysical(s)))||rows[0];
   if(!all.length)return '<div class="pc-source"><h3>本项目尚无井巷方案</h3><p>从报告建模，或选择已核对的联合建模批次。教学案例会作为独立项目打开。</p></div>'+
     '<div class="pc-options">'+btn('pc-build','新建井巷方案','plus','primary')+btn('pc-report','报告建模','doc','framed')+'</div>';
   if(!chosen){
     const msg=k==='route'?'先从报告井巷补建矩形风网，再调整路线和纵坡。':
       '先补建包含固定风量的风网，再打开'+label+'。';
     return '<div class="pc-source"><h3>本项目暂无适用的风网方案</h3><p>'+esc(msg)+'</p></div>'+
       '<div class="pc-options">'+btn('pc-network','前往通风网络','wind','primary')+btn('pc-mine','查看巷道','cube','framed')+'</div>';
   }
   const count=rows.length===all.length?'共 '+rows.length+' 个方案':'已按类型筛选 '+rows.length+' / '+all.length+' 个方案';
   const opts=rows.map(s=>option(s.session,s.session+'　·　'+sessionKind(s)+'　·　第 '+s.no+' 版',s===chosen)).join('');
   return '<div class="pc-source pc-session"><div class="pc-which"><label for="pcSession">本项目井巷方案</label><small>'+count+'</small></div>'+
     '<select id="pcSession">'+opts+'</select><p id="pcRunDetail"></p></div>'+
     '<div class="pc-options">'+btn('pc-run','<span>打开'+(k==='ventsim'?' ':'')+esc(label)+'</span>',ico,'primary','打开'+label,'data-feature="'+k+'"')+
     btn('pc-edit-chosen','查看所选巷道','cube','framed')+'</div>';
 }
 function prepareSession(g,k,prior){
   const select=$('pcSession'),run=page.querySelector('[data-do=pc-run]');
   if(!select||!run)return;
   const title=run.querySelector('span'),edit=page.querySelector('[data-do=pc-edit-chosen]');
   select.dataset.owner=g.name;select.dataset.workspace=home.workspace_id;select.dataset.feature=k;
   // A redraw of this chooser must not replace an explicit selection with the first scheme.
   if(prior&&prior.dataset.feature===k&&prior.dataset.owner===g.name&&prior.dataset.workspace===home.workspace_id){
     const row=home.sessions.find(s=>s.session===prior.value&&g.sessions.includes(s.session));
     if(usableFor(k,row)&&row.revision===prior.dataset.revision)select.value=prior.value;
     else{
       select.insertAdjacentHTML('afterbegin',option('','请选择方案',true));
       select.value='';
     }
   }
   const refresh=()=>{
     const s=home.sessions.find(r=>r.session===select.value&&g.sessions.includes(r.session));
     const hintNode=$('pcRunDetail');
     run.disabled=edit.disabled=!usableFor(k,s);
     if(run.disabled){
       delete select.dataset.revision;
       hintNode.textContent='方案或版本已变化，请重新选择。';hintNode.hidden=false;return;
     }
     const report=s.kind==='report',physical=isPhysical(s);
     if(k==='network'){
       title.textContent=report?'补建风网':physical?'查看实体井巷':'查看通风网络';
       run.title=title.textContent;
     }
     const hint=k==='network'&&report?'可补充风路、固定风量及边界。':
       k==='network'&&physical?'实体方案用于核对巷道位置。需要试算风量时请选择通风网络方案。':
       k==='ventsim'?'打开时核对 VSM 初值、固定风量和环路。':
       k==='facilities'?'打开时核对固定风量和断面类型。':'';
     hintNode.textContent=hint;hintNode.hidden=!hint;
     select.dataset.revision=s.revision;
   };
   select.onchange=refresh;refresh();
 }
 function featurePage(k){
   const g=pick(),item=byId.get(k);if(!g||!item)return;
   const prior=mode==='feature'&&subpage===k?$('pcSession'):null;
   const [,label,ico]=item;
   enter('feature',k);
   let body='',detail=featureText[k]||'';
   if(k.startsWith('m-')||k==='full'){
     const folder=sourceDirs[k.slice(2)]||label;
     if(k!=='full')detail='本项目尚无'+label+'图层。将已核验的 3DMine 成果放入对应位置后刷新。';
     const base=rootAt(g)+(k==='full'?'':'\\'+folder);
     body='<div class="pc-source"><h3>原生模型目录</h3>'+pathRow(base+'\\3DMine')+
       '<p>目录内应有 manifest.json 和配套的原生文件。'+(k==='full'?'':('使用已登记的 3DP 时，将模块.json 与对应文件保存在“'+esc(folder)+'”目录。'))+'</p></div>'+
       '<div class="pc-options">'+btn('pc-reload','刷新项目','sync','primary')+
       (k==='m-road'?btn('pc-road','导入纬地道路','road','framed'):'')+
       (k==='full'?btn('pc-build','新建井巷方案','plus','framed'):'')+'</div>';
   }else{
     body=schemeOptions(g,k,label,ico);
   }
   page.innerHTML='<div class="pc-width pc-feature">'+bodyHead(g.name+' · '+label,ico,detail)+
     (g.moduleError?note(esc(g.moduleError),'warnbox'):'')+body+'</div>';
   prepareSession(g,k,prior);
 }
 async function runFeature(el){
   const k=el.dataset.feature||'mine',picker=$('pcSession'),id=picker?.value,owner=current;
   const revision=picker?.dataset.revision,scope=picker?.dataset.workspace;
   // Only an explicit click can open a dialog or connection. Do not leave
   // this chooser on failed checks, so a different scheme can still be selected.
   let action='';
   await run('核对井巷方案',async()=>{
     const fresh=await call('home'),group=fresh.projects.find(g=>g.name===owner);
     const row=fresh.sessions.find(s=>s.session===id);
     if(scope!==fresh.workspace_id||current!==owner||!id||!group?.sessions.includes(id)||!row)
       throw Error('井巷方案归属已变化，请刷新后重试。');
     if(row.revision!==revision)throw Error('井巷方案已有新版，请刷新项目后重试。');
     if(!usableFor(k,row))throw Error('方案类型不匹配。'+featureText[k]);
     const data=await call('state',{session:id,inspect:true,verify:true,include:true});
     if(current!==owner||data.session!==id||data.revision!==revision||picker!==$('pcSession')||picker.value!==id)
       throw Error('所选版本已变化，请刷新项目后重试。');
     const m=data.model,viewOnly=k==='mine'||k==='network'&&m.kind!=='report';
     if(!viewOnly&&k!=='history'&&(data.state!=='clean'||data.pending?.length||data.settling))
       throw Error('请先查看所选巷道，核对工作副本中的变动。');
     if(k==='facilities'&&!supportsFacilities(m)||k==='ventsim'&&!supportsTest(m)||k==='route'&&m.kind!=='network')
       throw Error('所选方案暂不满足条件。'+featureText[k]);
     home=fresh;
     if(['network','facilities','ventsim'].includes(k))windTarget=id;
     try{showState(data);}finally{windTarget='';}
     if(viewOnly){view.fit();return;}
     action=({route:'routeOpen',quantities:'quantities',network:'air-start',facilities:'facilities',ventsim:'f5-start',plans:'plans',history:'history'})[k];
   });
   if(action&&current===owner&&session?.session===id&&!busy)act({dataset:{do:action}});
 }

 const strata=['矿体','夹石','第四系','地形','等高线','矿界及治理','资源量及地质界线','待核'];
 function category(id,l){
   if(l.group||l.displayGroup)return l.group||l.displayGroup;
   const label=l.label||l.object?.id||'';
   if(id==='geology'){
     if(/待判|待核|未测|^U\d/i.test(label))return strata[7];
     if(/资源量|地质界|夹石界|堆积界|残坡积界|^图\s*\d+.*界/.test(label))return strata[6];
     if(/计曲线|首曲线|等高线/.test(label))return strata[4];
     if(/地形|地表面/.test(label))return strata[3];
     if(/矿界|矿区范围|治理|矿权/.test(label))return strata[5];
     if(/夹石|^J\d/i.test(label))return strata[1];
     if(/第四系|^Qs?\b/i.test(label))return strata[2];
     if(/矿体|净矿|^M\d/i.test(label))return strata[0];
   }else if(id==='pit'){
     if(/境界|采场范围|采场边界/.test(label))return '采场境界';
     if(/台阶|平台/.test(label))return '台阶及平台';
     if(/边坡|坡顶|坡底/.test(label))return '边坡';
     if(/地形|曲线/.test(label))return '地形及等高线';
   }
   return id==='geology'?'其他地质图层':'模型图层';
 }
 function bundleGroups(modules,layers){
   const map=new Map(modules.map(m=>[m.id,{...m,rows:[],parts:new Map()}]));
   for(const row of layers){
     const id=row.module||'other';
     if(!map.has(id))map.set(id,{id,name:'其他图层',rows:[],parts:new Map()});
     const g=map.get(id),title=category(id,row);
     g.rows.push(row);
     if(!g.parts.has(title))g.parts.set(title,{name:title,rows:[]});
     g.parts.get(title).rows.push(row);
   }
   const result=[...map.values()].filter(g=>g.rows.length);
   const order=['巷道实体','巷道中心线','巷道断面','井巷节点','采场轮廓'];
   const weight=name=>order.includes(name)?order.indexOf(name):order.length;
   const rank=name=>strata.includes(name)?strata.indexOf(name):strata.length;
   for(const g of result){
     g.parts=[...g.parts.values()];
     if(g.id==='geology')g.parts.sort((a,b)=>rank(a.name)-rank(b.name));
     if(g.id==='other'){
       if(g.rows.some(l=>l.displayGroup))g.name='井巷与采场';
       g.parts.sort((a,b)=>weight(a.name)-weight(b.name));
     }
   }
   return result;
 }
 function modulePanel(groups,styles,focus,flat){
   const layerRow=l=>{
     const raw=l.object?.id||l.originalLayer,label=l.displayName;
     const tip=esc([label,raw!==label?raw:''].filter(Boolean).join(' · '));
     return '<div class="bm-layer" title="'+tip+'"><label><input type="checkbox" aria-label="显示 '+esc(label)+'" data-layer-id="'+l.layer+'">'+
       '<i style="background:'+styles[l.layer][1]+'"></i></label>'+
       '<button type="button" data-layer-pick="'+l.layer+'" title="选择图层 · '+tip+'">'+esc(label)+'</button>'+
       '<button type="button" data-layer-only="'+l.layer+'" title="只看图层「'+esc(label)+'」" aria-label="只看图层「'+esc(label)+'」">'+icon('aim')+'</button></div>';
   };
   const head=(type,key,title,id,cls)=>'<div class="bm-header '+cls+'">'+
     '<input type="checkbox" data-'+type+'-toggle="'+key+'" aria-label="显示或隐藏'+title+'">'+
     '<button type="button" data-'+type+'-fold="'+key+'" aria-expanded="true" aria-controls="'+id+'">'+icon('right')+'<strong>'+title+'</strong><span></span></button>'+
     '<button type="button" data-'+type+'-only="'+key+'" title="只看'+title+'" aria-label="只看'+title+'">只看</button></div>';
   return '<aside class="bm-panel"><div class="bm-title"><h3>'+esc(focus?labelFor(focus):'全矿图层')+'</h3><span id="bundleCount" aria-live="polite"></span>'+
     '<button type="button" id="bundleRestore" title="恢复当前模型的默认图层">恢复默认</button></div>'+
     '<div class="bm-search"><input type="search" id="bundleSearch" aria-label="搜索巷道编号、图层或分类" aria-controls="bundleList" placeholder="搜编号、图层或分类">'+
     '<button type="button" id="bundleFold">全部展开</button></div>'+
     '<div id="bundleList"><small id="bundleFilterNote" role="status" hidden></small>'+groups.map(({id,name,parts,views=[]},i)=>{
       const key=esc(id),title=esc(name);
       const choices=views.length?'<div class="bm-views"><select aria-label="'+title+'视图" data-module-view="'+key+'"><option value="" disabled>自选图层</option>'+views.map((v,j)=>'<option value="'+j+'">'+esc(v.name)+'</option>').join('')+'</select></div>':'';
       return '<div class="bm-group" data-module-id="'+key+'">'+(focus||flat?'':head('module',key,title,'bmRows'+i,'bm-parent'))+
         '<div id="bmRows'+i+'">'+choices+parts.map((part,j)=>{
           const ref='bmPart'+i+'_'+j;
           return '<section class="bm-part" data-category="'+esc(part.name)+'">'+head('category',ref,esc(part.name),ref,'bm-child')+
             '<div id="'+ref+'">'+part.rows.map(layerRow).join('')+'</div></section>';
         }).join('')+'</div></div>';
     }).join('')+'<p id="bundleNoMatch" hidden>没有匹配的分类或图层</p></div>';
 }
 function bindModules(groups,layers,focus,onFilter){
   const list=$('bundleList'),search=$('bundleSearch'),defaults=l=>l.visible!==false;
   const controls=new Map([...list.querySelectorAll('[data-layer-id]')].map(x=>[x.dataset.layerId,x]));
   const shown=l=>generic.layers[l.layer],all=$('bundleFold');
   const branches=[],roots=list.querySelectorAll('.bm-group'),note=$('bundleFilterNote');
   let matches=null;
   function link(g,root,type,open){
     g.root=root;
     g.body=root.lastElementChild;
     g.fold=root.querySelector('[data-'+type+'-fold]');
     if(!g.fold)return;
     g.toggle=root.querySelector('[data-'+type+'-toggle]');
     g.only=root.querySelector('[data-'+type+'-only]');
     g.expanded=open;
     branches.push(g);
     g.fold.onclick=()=>{
       if(!search.value.trim())g.expanded=g.body.hidden;
       expand(g,g.body.hidden);foldLabel();
     };
     const isModule=type==='module';
     const preferDefaults=isModule&&g.rows.some(defaults);
     const enabled=l=>!!matches||!preferDefaults||defaults(l);
     g.toggle.onchange=()=>show(g.scope,l=>g.toggle.checked&&enabled(l));
     g.only.onclick=()=>{
       if(!search.value.trim())g.expanded=true;
       expand(g,true);
       const keep=new Set(g.scope);
       show(layers,l=>keep.has(l)&&enabled(l));
       foldLabel();
     };
   }
   for(const [i,g] of groups.entries()){
     link(g,roots[i],'module',true);
     const parts=g.root.querySelectorAll('.bm-part');
     for(const [j,p] of g.parts.entries())
       link(p,parts[j],'category',g.parts.length===1||!!focus&&j<(innerHeight>=870&&innerWidth>600&&g.rows.length<=30?2:1)||g.id==='other'&&g.rows.length<40&&j===0);
     const views=g.root.querySelector('[data-module-view]');
     if(views)views.onchange=()=>{
       const preset=g.views[Number(views.value)];if(!preset)return;
       search.value='';g.expanded=true;filterList();
       const active=new Set(preset.layers);show(g.rows,l=>active.has(l.label));
     };
     for(const l of g.rows){
       const control=controls.get(l.layer);
       control.onchange=()=>{generic.toggle(l.layer,control.checked);refresh();};
       control.closest('.bm-layer').querySelector('[data-layer-only]').onclick=()=>show(layers,row=>row===l);
     }
   }
   const clippedRows=layers.map(l=>{
     const pick=controls.get(l.layer).closest('.bm-layer').querySelector('[data-layer-pick]');
     return {l,pick,tip:pick.title};
   });
   let paintedCut=false;
   function cutCounts(){
     const active=!!generic.cutPlane;
     let visible=0,checked=0,paths=0,solids=0,points=0;
     for(const {l,pick,tip} of clippedRows){
       const include=shown(l);let any=false;
       if(active&&include){
         checked++;
         for(const item of generic.groups.get(l.layer)?.items||[]){
           if(!generic.retains(item))continue;
           any=true;
           if(item.faces)solids++;else if(item.p.length===1)points++;else paths++;
         }
       }
       if(any)visible++;
       const outside=active&&include&&!any;
       if(pick.hasAttribute('data-cut-away')!==outside){
         pick.toggleAttribute('data-cut-away',outside);
         pick.title=outside?'在当前剖切范围外 · '+tip:tip;
       }
       const disabled=outside||!include||!!generic.cad?.locked(generic.cad.keyFor(l.layer));
       if(pick.getAttribute('aria-disabled')!==String(disabled))pick.setAttribute('aria-disabled',String(disabled));
     }
     paintedCut=active;
     if(!active)return;
     const mark=$('cutSummary');
     mark.textContent='切后 '+visible+'/'+checked+' 层';
     mark.title='已勾选 '+checked+' 层，其中 '+visible+' 层在保留范围内';
     $('bundleStats').textContent=visible?'切后　'+(points?points+' 个点　':'')+paths+' 条线　'+solids+' 个网体':'保留范围内没有已显示的模型';
     if(!generic.chosen&&!visible)$('bundleDetails').textContent=checked?'此处没有模型，试试翻面或移动切面':'请先勾选图层';
   }
   function refreshBranches(){
     note.hidden=!matches;
     note.textContent=matches?'匹配 '+matches.size+' 层，已显示 '+[...matches].filter(shown).length+' 层。分组勾选只影响匹配项。':'';
     for(const g of branches){
       const n=g.scope.filter(shown).length,total=g.scope.length;
       g.toggle.checked=n>0;g.toggle.indeterminate=n>0&&n<total;
       g.toggle.disabled=g.only.disabled=!total;
       const name=g.name+(matches?'中的 '+total+' 个匹配图层':'');
       g.toggle.title=(n?'隐藏':'显示')+name;
       g.toggle.setAttribute('aria-label',g.toggle.title);
       g.only.title='只看'+name+'，隐藏其他图层';
       g.only.setAttribute('aria-label',g.only.title);
       g.fold.querySelector('span').textContent=n+'/'+total;
     }
   }
   function refresh(){
     const active=layers.filter(shown);
     $('bundleCount').textContent=active.length+'/'+layers.length+' 层';
     let paths=0,solids=0,points=0;
     for(const l of active){for(const pair of l.paths)pair[1].length===1?points++:paths++;solids+=l.solids.length}
     $('bundleStats').textContent='当前显示　'+(points?points+' 个点　':'')+paths+' 条线　'+solids+' 个网体';
     for(const g of groups){
       if(g.views?.length){
         const n=g.rows.filter(shown).length;
         const i=g.views.findIndex(v=>v.layers.length===n&&g.rows.every(l=>!!shown(l)===v.layers.includes(l.label)));
         g.root.querySelector('[data-module-view]').value=i<0?'':String(i);
       }
       for(const l of g.rows)controls.get(l.layer).checked=shown(l);
     }
     refreshBranches();
     if(!generic.chosen)$('bundleDetails').textContent=generic.xray?'穿透地质中 · 可点选内部模型':
       active.length?'单击模型或图层名查看标高':'图层已全部隐藏，可勾选图层或恢复默认';
     if(generic.cutPlane||paintedCut)cutCounts();
   }
   function show(rows,visible){
     if(generic.cad)generic.cad.layers(rows.map(l=>[l.layer,!!visible(l)]));
     else for(const l of rows){
       const on=visible(l);
       if(shown(l)!==on)generic.layer(l.layer,on);
     }
     if(generic.chosen&&!generic.layers[generic.chosen.key])generic.select(null);
     generic.fit();refresh();
   }
   function expand(g,open){
     if(!g.fold)return;
     g.body.hidden=!open;
     g.fold.setAttribute('aria-expanded',String(open));
   }
   const allOpen=()=>branches.every(g=>g.root.hidden||!g.body.hidden);
   function foldLabel(){all.textContent=allOpen()?'全部折叠':'全部展开';}
   all.onclick=()=>{
     const open=!allOpen();
     for(const g of branches){
       if(!search.value.trim())g.expanded=open;
       expand(g,open);
     }
     list.scrollTop=0;foldLabel();
   };
   function filterList(){
     const q=search.value.trim(),test=window.MineCover.layerSearch(q);
     matches=q?new Set():null;
     for(const g of groups){
       const title=g.name+' '+labelFor(g.id);
       for(const p of g.parts){
         let found=false;
         for(const l of p.rows){
           const ok=test(title,p.name,l);
           controls.get(l.layer).closest('.bm-layer').hidden=!ok;
           if(ok){found=true;matches?.add(l);}
         }
         p.root.hidden=!found;
         expand(p,q?true:p.expanded);
       }
       g.root.hidden=g.parts.every(p=>p.root.hidden);
       expand(g,q?true:g.expanded);
     }
     $('bundleNoMatch').hidden=groups.some(g=>!g.root.hidden);
     for(const g of branches)g.scope=matches?g.rows.filter(l=>matches.has(l)):g.rows;
     refreshBranches();onFilter?.();
     list.scrollTop=0;foldLabel();
   }
   search.oninput=filterList;
   $('bundleRestore').onclick=()=>{search.value='';for(const g of groups)g.expanded=true;filterList();show(layers,defaults);};
   filterList();show(layers,defaults);generic.syncLayers=refresh;
   generic.syncCut=()=>{
     if(generic.cutPlane){
       if(!generic.chosen)$('bundleDetails').textContent=generic.xray?'穿透地质中 · 可点选内部模型':'正在剖切 · 点选查看原标高范围';
       cutCounts();
     }else refresh();
   };
 }

 function stageOf(g){
   const saved=remembered.get(g.name+':modelStages');
   return g.modelStages?.includes(saved)?saved:g.modelStages?.[0]||g.name;
 }
 function surfaceKey(data,g,key){
   return JSON.stringify([data.workspace_id,g.name,stageOf(g),key,modelKey(data,g)]);
 }
 async function openStage(name,focus=null){
   draftGuard();
   const owner=current;
   home=await call('home');
   if(owner!==current||!pick()?.modelStages?.includes(name))throw Error('项目模型已变化，请刷新后重试。');
   leave();
   remembered.set(owner+':modelStages',name);
   await whole(null,null,focus);
 }
 async function renderBundle(g,focusModule=null){
   const id=remembered.get(g.name+':sessions');
   const name=g.view==='session'?(g.sessions.includes(id)?id:g.sessions[0]):null;
   const source=surfaceKey(home,g,focusModule);
   const data=await call('project_model',{project:stageOf(g),session:name,...(focusModule?{module:focusModule}:{})});
   if(focusModule){
     const fresh=await call('home'),group=fresh.projects.find(p=>p.name===current);
     if(!group||mode!=='full'||subpage!=='m-'+focusModule||home.workspace_id!==fresh.workspace_id||
        surfaceKey(fresh,group,focusModule)!==source)
       throw Error('模型或项目已变化，请刷新后重新打开模块。');
   }
   const {layers,styles}=window.MineSurface.geometry(data,!!name);
   clearModel();panel.hidden=false;
   const modules=data.modules||g.modules||[];
   const flat=!modules.length&&!layers.some(l=>l.module);
   const groups=bundleGroups(modules,layers);
   const title=g.modelStages?.length>1?
     '<label class="pc-model-stage">模型阶段<select id="pcModelStage" aria-label="选择模型阶段">'+
       g.modelStages.map(n=>option(n,n,n===stageOf(g))).join('')+'</select></label>':
     '<b>'+esc(focusModule?g.name+' · '+labelFor(focusModule):data.version)+'</b>';
   panel.innerHTML=modulePanel(groups,styles,focusModule,flat)+'<div id="bundleStats">'+(data.points?data.points+' 个点　':'')+data.lines+' 条线　'+data.meshes+' 个网体</div></aside><div id="bundleCanvas" tabindex="0"><div id="bundleV"></div>'+
   '<div class="bundleTop">'+title+'<button id="bundleAngles" type="button" aria-expanded="false" aria-controls="bundleAngleBox">视角'+icon('down')+'</button><span id="bundleAngleBox">'+(focusModule?btn('pc-full','全矿联看','','bm-whole'):'')+'<button data-report-angle="iso">轴测</button><button data-report-angle="top">俯视</button><button data-report-angle="side">正视</button><button data-report-angle="east">侧视</button><button id="bundleFit">全图</button></span></div>'+
   '<span id="reportScale"></span><div id="bundleDetails">单击模型或图层名查看标高</div></div>';

   const byLayer=new Map(layers.map(l=>[l.layer,l]));
   const grid=$('bundleList'),info=$('bundleDetails');
   const target=focusModule?null:window.MineCover.layerTarget(home,g.name,stageOf(g),name,data);
   let refreshStack=null,refreshTarget=null;
   function putInfo(item,hits=[]){
     refreshStack=null;refreshTarget=null;
     const row=item&&byLayer.get(item.key);
     grid.querySelector('.is-picked')?.classList.remove('is-picked');
     if(row)grid.querySelector('.is-chosen')?.classList.remove('is-chosen');
     info.classList.toggle('bm-picked',!!row);info.removeAttribute('title');
     if(!row){info.textContent=generic?.xray?'穿透地质中 · 可点选内部模型':'单击模型或图层名查看标高';return;}
     const line=grid.querySelector('[data-layer-pick="'+row.layer+'"]');
     const node=line?.closest('.bm-layer');
     if(node){
       node.classList.add('is-picked');
       if(!$('bundleSearch').value.trim()){
         for(const btn of [node.closest('.bm-group').querySelector('[data-module-fold]'),node.closest('.bm-part').querySelector('[data-category-fold]')]){
           if(btn?.getAttribute('aria-expanded')==='false')btn.click();
         }
       }
       if(node.offsetHeight){
         const a=node.getBoundingClientRect(),b=grid.getBoundingClientRect();
         if(a.top<b.top||a.bottom>b.bottom)grid.scrollTop+=a.top-b.top-(b.height-a.height)*.45;
       }
     }
     const w=item.world,low=w.lo[2].toFixed(2),high=w.hi[2].toFixed(2);
     const code=row.originalLayer,alt=(low===high?low:low+' ～ '+high)+' m';
     const title=[row.displayGroup,row.displayName].filter(Boolean).join(' · ');
     info.title=title+'  /  '+code+'  /  标高 '+alt;
     info.innerHTML='<div><b>'+esc(title)+'</b><span>标高 '+esc(alt)+'</span></div>';
     if(hits.length>1){
       const scene=generic,cycle=document.createElement('button');
       cycle.type='button';cycle.id='bundleNext';
       info.append(cycle);
       const visible=()=>hits.filter(o=>scene.canPick(o.key)&&scene.retains(o));
       const mark=()=>{
         const valid=visible(),i=valid.indexOf(item);
         cycle.hidden=i<0||valid.length<2;
         if(cycle.hidden)return;
         const label='切换重叠对象，当前第 '+(i+1)+' 个，共 '+valid.length+' 个';
         cycle.title=label+'。也可以按住 Alt 再点同一位置';
         cycle.setAttribute('aria-label',label);
         cycle.innerHTML=icon('layers')+'<span>'+(i+1)+'/'+valid.length+'</span>';
       };
       refreshStack=mark;mark();
       cycle.onclick=()=>{
         if(busy||scene!==generic||scene.chosen!==item)return;
         const valid=visible(),i=valid.indexOf(item);
         if(i<0||valid.length<2)return mark();
         scene.select(valid[(i+1)%valid.length],valid,scene.lensPicked);
         $('bundleNext')?.focus({preventScroll:true});
       };
     }
     const ids=row.airwayIds;
     if(!target||!ids?.length)return;
     const select=ids.length>1?'<select aria-label="选择巷道段"></select>':'';
     info.insertAdjacentHTML('beforeend',select+
       '<button type="button" id="bundleJump" title="在巷道编辑中定位，不修改方案">'+icon('aim')+'定位巷道</button>'+
       '<button type="button" id="bundleMove" title="进入移动预览，可按 Esc 退出">'+icon('move')+'移动</button>');
     const owner=generic,choice=info.querySelector('select'),jump=$('bundleJump'),move=$('bundleMove');
     let allowed=[];
     const which=()=>{
       const id=choice?Number(choice.value):ids[0];
       return node&&!node.hidden&&allowed.includes(id)?id:null;
     };
     const describe=()=>{
       const id=which(),ready=id!==null,label=target.label+(ready?' · V'+String(id).padStart(3,'0'):'');
       jump.disabled=move.disabled=!ready;
       const why=allowed.length?'请先选择巷道段':'当前图层不在搜索结果中，请重新选择或清除筛选';
       jump.title=ready?'定位到 '+label:why;move.title=ready?'在 '+label+' 中预览移动，按 Esc 退出':why;
       jump.setAttribute('aria-label',jump.title);move.setAttribute('aria-label',move.title);
     };
     if(choice)choice.onchange=describe;
     // Selection may outlive a search. Never carry a prior segment into the next query.
     refreshTarget=()=>{
       const query=$('bundleSearch').value;
       allowed=node&&!node.hidden?window.MineCover.segmentChoices(ids,query):[];
       if(choice){
         choice.disabled=allowed.length<2;
         choice.innerHTML=(allowed.length===1?'':'<option value="" disabled selected>'+(allowed.length?'选巷段':'未匹配')+'</option>')+
           allowed.map(n=>option(n,'V'+String(n).padStart(3,'0'),allowed.length===1)).join('');
       }
       describe();
     };
     refreshTarget();
     function visitLayer(edit){
       const tid=which();
       if(busy||tid===null)return;
       const failure='图层、方案归属或版本已变化，请刷新全矿总览再定位。';
       run('正在核对并定位巷道',async()=>{
         draftGuard();
         const active=()=>current===target.project&&generic===owner&&owner.chosen===item&&
           owner.layers[row.layer]&&!owner.cad?.locked(owner.cad.keyFor(row.layer))&&
           which()===tid&&jump.isConnected&&(!target.stage||stageOf(g)===target.stage);
         await owner.cad?.ready?.();
         await owner.cad?.recheck?.();
         if(!active()||owner.cad?.guard?.())throw Error(failure);
         const link=target.stage?await call('project_model',{project:target.stage,session:null,layer_link:code}):null;
         const fresh=await call('home');
         if(!active()||!window.MineCover.verifyLayer(fresh,target,row,tid,link))throw Error(failure);
         const d=await call('state',{session:target.label,inspect:true,verify:true,include:true});
         if(!active()||!window.MineCover.sessionLink(d,target,row,tid))throw Error(failure);
         if((target.stage||edit)&&(d.state!=='clean'||d.pending?.length||d.settling))throw Error('工作副本有新保存，先核对后再打开巷道。');
         home=fresh;showState(d);selectSegment(tid);view.focus();
         if(!edit)return;
         const editor=view.cad;
         await editor?.ready?.();
         const moveButton=$('cadStart');
         if(!editor||editor!==view.cad||kind!=='mine'||session?.session!==target.label||
            session.revision!==target.pin||selected!==tid||current!==target.project||
            editor.key()!=='v'+tid||editor.explicit()?.length!==1||draft)throw Error(failure);
         if(!moveButton||moveButton.disabled)throw Error(moveButton?.title||'当前巷道无法移动，请核对工作副本。');
         mover.start();
       });
     }
     jump.onclick=()=>visitLayer(false);
     move.onclick=()=>visitLayer(true);
   }
   generic=new MineReportView($('bundleV'),{...data,layers},putInfo,styles);
   canvasSource=source;
   // Offset mesh depth only for display. Contours retain their surveyed coordinates.
   window.MineSurface.shade(generic,g.lesson==='pit');
   bindModules(groups,layers,focusModule||flat,()=>refreshTarget?.());
   const toolbar=panel.querySelector('.bundleTop'),toggle=$('bundleAngles');
   const menuState=expanded=>toggle.setAttribute('aria-expanded',String(expanded));
   toggle.onclick=()=>menuState(toggle.getAttribute('aria-expanded')!=='true');
   toolbar.onfocusout=e=>{if(!toolbar.contains(e.relatedTarget))menuState(false);};
   toolbar.onkeydown=e=>{
     if(e.key==='Escape'&&toggle.offsetWidth&&toggle.getAttribute('aria-expanded')==='true'){
       e.preventDefault();e.stopPropagation();menuState(false);toggle.focus({preventScroll:true});
     }
   };
   function dismissCamera(){
     if(toggle.offsetWidth&&toggle.getAttribute('aria-expanded')==='true'){
       menuState(false);toggle.focus({preventScroll:true});
     }
   }
   panel.querySelectorAll('[data-report-angle]').forEach(x=>x.onclick=()=>{dismissCamera();generic.orientation(x.dataset.reportAngle);});
   $('bundleFit').onclick=()=>{dismissCamera();generic.fit();};
   // Layer numbers vary with a module filter. Use the source identifiers so
   // the same ore layer keeps its appearance when opened independently.
   const seen=new Map(),layerRows=layers.filter(l=>generic.groups.has(l.layer)).map(l=>{
     const label=l.airwayIds?.length?l.displayGroup+' · '+l.displayName:l.displayName;
     const ref=JSON.stringify([l.module||'',l.originalLayer,l.object?.id||'',l.label||'']);
     const num=seen.get(ref)||0;seen.set(ref,num+1);
     return {key:ref+'#'+num,layer:l.layer,label,group:l.displayGroup||(l.module?labelFor(l.module):''),
       hidden:!generic.layers[l.layer],color:styles[l.layer][1],wire:!!l.solids.length,width:l.paths.length?1:0};
   });
   const controls=Array.from(panel.querySelectorAll('[data-layer-id]'));
   // The geology veil belongs to this camera only. Keep it out of style history and saved overrides.
   const veil=!focusModule?window.MineCover.geologyMask(layers):null;
   const scene=generic;
   let xray=null;
   if(veil){
     $('bundleFold').insertAdjacentHTML('beforebegin','<button type="button" id="bundleXray" aria-pressed="false" aria-label="穿透地质">'+icon('eye')+'<span>穿透地质</span></button>');
     xray=$('bundleXray');
   }
   function updateVeil(a){
     if(!xray)return;
     const visible=r=>!a.hidden(r.key);
     const usable=layerRows.some(r=>veil.has(r.layer)&&visible(r))&&layerRows.some(r=>!veil.has(r.layer)&&visible(r));
     const styling=!!scene.el.parentElement.querySelector('[data-cad][data-open=true]');
     xray.disabled=styling||!usable;
     if(xray.disabled)scene.xray=null;
     const on=!!scene.xray;
     xray.setAttribute('aria-pressed',String(on));
     xray.querySelector('span').textContent=on?'退出穿透':'穿透地质';
     xray.title=styling?'关闭外观面板即可穿透地质':!usable?'请同时显示地质实体和井巷等图层':
       on?'恢复原有地质外观和点选':scene.lens?'单击穿透全部地质。图中按住 X 局部透视，滚轮调范围，单击选巷道，松开还原':'临时淡化地质，直接点选内部模型。不会修改图层外观';
     if(xray.disabled||on)scene.lens?.off();
     xray.toggleAttribute('data-lens-key',!!scene.lens&&!xray.disabled&&!on);
   }
   function toggleVeil(enable){
     if(!xray||scene!==generic||!!scene.xray===enable)return;
     scene.xray=enable?veil:null;
     if(scene.xray?.has(scene.chosen?.key))scene.select(null);
     scene.cad.refresh();
   }
   if(xray){
     scene.lens=window.MineLens.mount(scene,veil,xray);
     if(scene.lens){
       xray.setAttribute('aria-description','光标移入图中，按住 X 局部透视，滚轮调整范围，单击选中巷道，松开还原');
       scene.canvas.setAttribute('aria-keyshortcuts','X');
     }
     xray.onclick=()=>toggleVeil(!scene.xray);
     $('bundleRestore').addEventListener('click',()=>toggleVeil(false));
   }
   const paint=a=>{
     for(const c of controls){
       const k=a.keyFor(c.dataset.layerId);if(!k)continue;
       c.checked=!a.hidden(k);
       const sw=c.parentElement.querySelector('i');
       if(sw)sw.style.background=a.tint(k);
       c.closest('.bm-layer').classList.toggle('is-chosen',k===a.key()&&!scene.xray?.has(c.dataset.layerId));
       const line=c.closest('.bm-layer').querySelector('[data-layer-pick]');
       line.setAttribute('aria-disabled',String(a.hidden(k)||a.locked(k)));
       if(generic.chosen?.key===c.dataset.layerId&&a.locked(k))generic.select(null);
       c.closest('label').classList.toggle('is-locked',a.locked(k));
     }
     refreshStack?.();
     generic.syncLayers?.();
   };
   const styleScope=JSON.stringify([stageOf(g),name||'']);
   const cad=window.MineCAD.layers(generic,{kind:'bundle',scope:styleScope,rows:layerRows,onPaint:paint,prepare:updateVeil});
   for(const input of controls){
     const sw=input.parentElement.querySelector('i'),k=cad?.keyFor(input.dataset.layerId);

     if(sw&&k)window.MineCAD.swatch(sw,()=>cad.open(k),byLayer.get(input.dataset.layerId).displayName);
     const pick=input.closest('.bm-layer').querySelector('[data-layer-pick]');
     pick.onclick=()=>{
       if(busy||!k)return;
       const id=input.dataset.layerId,items=generic.groups.get(id)?.items;
       if(!generic.layers[id])return toast('请先勾选图层，或退出隔离后再选择。');
       if(cad.locked(k))return toast('此图层已锁定。可点色块在外观中解锁。');
       if(!items?.length)return;
       if(scene.cutPlane&&!items.some(o=>scene.retains(o)))return toast('这层在剖切范围外，请移动切面或结束剖切。');
       if(scene.xray?.has(id))toggleVeil(false);
       if(items.length===1){generic.select(items[0]);return;}
       // A layer name refers to the whole layer, even when it holds several sections.
       const bounds=key=>{
         const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
         for(const o of items)for(let i=0;i<3;i++){
           lo[i]=Math.min(lo[i],o[key].lo[i]);hi[i]=Math.max(hi[i],o[key].hi[i]);
         }
         return {lo,hi,mid:lo.map((n,i)=>(n+hi[i])/2),diag:Math.hypot(...hi.map((n,i)=>n-lo[i]))};
       };
       generic.select({...items[0],related:items,world:bounds('world'),bounds:bounds('bounds')});
     };
   }
   window.MineCut.controls(scene,{panel,icon,onChange:()=>{refreshStack?.();scene.syncCut?.();}});
   scene.marks=window.MineMarks.mount(scene,{bank:modelViews,scope:[home.workspace_id,g.name,styleScope,focusModule],panel,
     toggleVeil,toggle:xray,busy:()=>busy||scene!==generic||hasModal(),icon,toast,dismiss:dismissCamera});
   const select=$('pcModelStage');
   if(select)select.onchange=()=>{
     const name=select.value;
     select.value=stageOf(g);
     if(!busy&&name!==stageOf(g))run('切换模型阶段',()=>openStage(name,focusModule));
   };
 }


 const activeCase=()=>pick()?.view==='yunxiu'?yx:pick()?.view==='overlay'?overlay:null;
 function filter(type,arr){
   const g=pick();
   if(!g)return arr||[];
   const key=type==='sessions'?'session':'name';
   return (arr||[]).filter(x=>g[type].includes(x[key]));
 }
 function findTools(){
   const g=pick();if(!g)return;
   const scope=home.workspace_id;
   const enabled=new Set(tabsOf(g).map(row=>row[0]));
   const active=activeTab();
   const matches=[];
   const folded=new Set([...app.querySelectorAll('#wnStrip .pc-tabs button[hidden]')].map(el=>el.dataset.do.slice(3)).filter(k=>byId.has(k)));
   const stock=catalogGroups.map(([title,rows])=>[title,rows.filter(([key])=>!folded.has(key))]);
   if(folded.size)stock.unshift(['已选 · 工具栏已收起',tabsOf(g).filter(([key])=>folded.has(key))]);
   // Dialog actions are not project tabs. Recheck the same entry points on activation.
   const links=[];
   function link(key,label,ico,hint,aliases,available){
     if(available())links.push([key,label,ico,hint,aliases,available]);
   }
   link('cad-sheet','CAD 出图','doc','预览 A3 图纸、量距与复核，导出 DXF、PDF 或核验 DWG',
     'CAD出图 CAD导出 导出CAD 导出图纸 图册 打印 导出DXF 导出PDF 导出DWG 量距 测距 两点量距 尺寸 读图 离线复核 比图 叠图 采场剖面 道路纵断面 纵断面图 横断面图 OP-02 RD-03',()=>cadSheets?.available(pick()));
   link('lessons','教学项目','book','查看露天采场与地下井巷教学项目',
     '双教学 教学案例 教学示例 露天教学 地下教学 云岫',()=>dualTeaching()&&lines().some(v=>v.view==='yunxiu'));
   if(links.length)stock.push(['快捷入口',links]);
   const groups=stock.filter(([,rows])=>rows.length).map(([title,rows])=>{
     const list=rows.map(([key,label,ico,hint,aliases,available])=>{
       const original=catalogGroups.find(([,group])=>group.some(row=>row[0]===key))?.[0]||'';
       const i=matches.push({key,available,text:[title,original,label,hint,aliases||oldTerms[key]||''].join(' ').toLowerCase()})-1;
       const status=available?'':key===active?'当前':!enabled.has(key)?'临时打开':folded.has(key)?'已收起':'';
       return '<button type="button" class="pc-hit" data-item="'+i+'">'+icon(ico)+'<span><b>'+esc(label)+'</b>'+
         '<small>'+esc(hint)+'</small></span><em>'+status+'</em>'+icon('right')+'</button>';
     }).join('');
     return '<section><h3>'+title+'</h3>'+list+'</section>';
   }).join('');
   modal('查找工具 · '+g.name,
      '<div id="pcFind"><div class="pc-find-box">'+icon('search')+
      '<input id="pcFindText" type="search" placeholder="输入功能名称，例如 断面、移动、风门" aria-label="查找功能" autocomplete="off"></div>'+
      '<div id="pcFindHits">'+groups+'<p id="pcFindEmpty" hidden>没有找到。可以试试“道路”或“通风”。</p></div></div>',
      '<span class="pc-keys">↑ ↓ 选择　Enter 打开　Esc 退出</span>'+btn('pc-manage','工具设置','adjust','framed'));
   searchList(matches, item=>{
     if(item.available&&(home.workspace_id!==scope||pick()?.name!==g.name||!item.available()))
       return fail(Error('当前项目或可用工具已变化，请重新查找。'));
     try{close();act({dataset:{do:'pc-'+item.key}});}catch(err){fail(err);}
   });
 }
 // A second visit to the current model must not replace the selection used for CAD.
 // A changed owner, workspace or revision still takes the normal loading path.
 function sameMine(project,name,revision){
   return current===project&&workspace===home.workspace&&mode==='mine'&&kind==='mine'&&
     !!model&&!draft&&session?.session===name&&!!revision&&session.revision===revision;
 }
 async function visitRoad(project,item){
   if(current===project&&workspace===home.workspace&&mode==='road'&&kind==='road'&&
      currentRoad&&item?.sha256&&roadItem?.name===item.name&&roadItem.sha256===item.sha256){
     // Recheck the selected source, including changes since the project list was read.
     await call('open_road',item);
     return;
   }
   await loadRoad(item);
 }
 async function openFound(item){
   draftGuard();
   const after=await call('home');
   if(!window.MineCover.verifyResult(after,item))throw Error('项目、归属或版本已变化，请刷新后重新选择。');
   if(item.type==='mine'){
     const d=await call('state',{session:item.label,inspect:true,verify:true,include:true});
     if(d?.session!==item.label||d.revision!==item.pin)throw Error('方案版本已更新，请刷新后重新选择。');
     close();home=after;
     if(!sameMine(item.project,d.session,d.revision))showState(d);
     return;
   }
   if(item.type==='road'){
     home=after;await visitRoad(item.project,after.roads.find(r=>r.name===item.label));close();return;
   }
   close();home=after;
   if(item.type==='report'){
     use(item.project);
     remembered.set(current+':reports',item.label);
     reportPage();
     if(item.ref)await studies.showRecord(item.ref,item.pin,'read',async data=>{
       const latest=await call('home');
       if(data.project!==item.label||!window.MineCover.verifyResult(latest,item))throw Error('报告记录已更新，请刷新后重试。');
     });
     else await studies.showProject({project:item.project});
     return;
   }
   if(current!==item.project)await choose(item.project,'',null,true);
 }
 function barSettings(){
   const {projectBar,editBar}=window.MineCover;
   const names=lines().map(g=>g.name),known=new Set(names);
   const old=home.project_bar||{stamp:'',pinned:[],hidden:[]};
   if(old.invalid)throw Error('本机项目栏设置无法读取。已显示全部项目，原有设置保留。');
   const workspace_id=home.workspace_id;
   const baseline={pinned:old.pinned.filter(n=>known.has(n)),hidden:names.filter(n=>old.hidden.includes(n))};
   let prefs=baseline;
   modal('整理项目栏',
     '<div id="pcArrange"><p>置顶的项目排在最前面。收起后仍可搜索，打开时会临时显示在项目栏。</p>'+
     (names.length>8?'<label class="pc-find-box">'+icon('search')+'<input id="pcBarQuery" type="search" placeholder="筛选项目" aria-label="筛选项目"></label>':'')+
     '<div id="pcBarSummary" role="status"></div><div id="pcBarRows"></div>'+
     '<small>仅更改本机的项目栏，项目文件和方案归属保持不变。</small></div>',
     '<button id="pcBarReset" class="link" type="button">恢复默认</button>'+
     btn('close','取消','','framed')+'<button id="pcBarApply" class="primary" type="button">保存项目栏</button>');
   const rows=$('pcBarRows'),q=$('pcBarQuery'),save=$('pcBarApply'),defaults=$('pcBarReset');
   const button=(k,label,inner,attrs='')=>'<button type="button" data-arrange="'+k+'" aria-label="'+
     esc(label)+'" title="'+esc(label)+'" '+attrs+'>'+inner+'</button>';
   const drawRows=(i=-1,op='')=>{
     const sequence=projectBar(lines(),current,prefs,true);
     const selected=(q?.value||'').trim().toLowerCase();
     const entries=sequence.filter(({g})=>g.name.toLowerCase().includes(selected));
     rows.innerHTML=entries.map(({g,i,pin,hidden})=>{
       const n=g.name,idx=prefs.pinned.indexOf(n);
       const info=[n===current?'当前项目':'',pin?'置顶 '+(idx+1):hidden?'已收起':''].filter(Boolean).join(' · ');
       const order=pin?'<div class="pca-order">'+
         button('up',n+' 上移',icon('left'),!idx?'disabled':'')+
         button('down',n+' 下移',icon('right'),idx===prefs.pinned.length-1?'disabled':'')+'</div>':'';
       return '<div class="pca-item" data-index="'+i+'" data-state="'+(pin?'pin':hidden?'fold':'show')+'">'+
         '<div class="pca-name"><b>'+esc(n)+'</b>'+(info?'<small>'+info+'</small>':'')+'</div>'+
         '<div class="pca-actions">'+order+
         button('pin',n+(pin?' 取消置顶':' 置顶'),icon('pin')+(pin?'已置顶':'置顶'),'aria-pressed="'+pin+'"')+
         button('fold',n+(hidden?' 显示在项目栏':' 从项目栏收起'),icon(hidden?'eye':'hide')+(hidden?'显示':'收起'))+
         '</div></div>';
     }).join('')||'<p>没有匹配的项目</p>';
     $('pcBarSummary').textContent=names.length+' 个项目　'+prefs.pinned.length+' 个置顶　'+prefs.hidden.length+' 个收起';
     save.disabled=JSON.stringify(prefs)===JSON.stringify(baseline);
     defaults.disabled=!prefs.pinned.length&&!prefs.hidden.length;
     if(i>=0){
       const node=rows.querySelector('[data-index="'+i+'"]');
       const key=node?.querySelector('[data-arrange="'+op+'"]:enabled')||node?.querySelector('[data-arrange=pin]');
       if(key){key.focus({preventScroll:true});node.scrollIntoView({block:'nearest'});}
     }
   };
   rows.onclick=e=>{
     const b=e.target.closest('[data-arrange]');
     if(!b||b.disabled||busy)return;
     const i=+b.closest('[data-index]').dataset.index,op=b.dataset.arrange;
     prefs=editBar(prefs,names,names[i],op);drawRows(i,op);
   };
   if(q)q.oninput=()=>drawRows();
   defaults.onclick=()=>{if(q)q.value='';prefs=editBar(prefs,names,'','reset');drawRows();};
   save.onclick=()=>run('保存项目栏',async()=>{
     const result=await call('desk_nav',{project_bar:{workspace_id,stamp:old.stamp,...prefs}});
     if(!result||!Array.isArray(result.pinned)||!Array.isArray(result.hidden)||home.workspace_id!==workspace_id)
       throw Error('项目栏未确认保存，请刷新后重试。');
     home.project_bar=result;close();draw();toast('已保存本机项目栏');
   });
   drawRows();
 }
 function projectList(){
   const index=window.MineCover.indexProjects(home);
   const types={project:['项目','folder'],mine:['井巷','cube'],report:['报告','doc'],road:['道路','road']};
   const filters=Object.keys(types).filter(k=>index.some(e=>e.type===k));
   const chips=(key,label)=>'<button type="button" data-search="'+key+'" aria-pressed="false">'+label+'</button>';
   modal('切换项目与方案',
     '<div id="pcFind" data-list="projects"><div class="pc-find-box">'+icon('search')+
     '<input id="pcFindText" type="search" aria-controls="pcFindHits" placeholder="搜索项目、方案、报告或道路" aria-label="搜索项目和成果" autocomplete="off"></div>'+
     '<div id="pcFindFilters" role="group" aria-label="搜索范围">'+chips('auto','全部')+
     filters.map(k=>chips(k,types[k][0])).join('')+'</div>'+
     '<div id="pcFindHits"></div><div id="pcHitStatus" role="status"></div></div>',
     '<span class="pc-keys">↑ ↓ 选择　Enter 打开</span>'+btn('pc-bar','整理项目栏','pin','framed')+btn('pc-new','新建项目','plus','framed'));
   const q=$('pcFindText'),list=$('pcFindHits'),choices=$('pcFindFilters');
   let scope='auto',matches=[],at=0;
   const row=(item,i)=>{
     const {type,label,project,meta}=item;
     const active=current===project&&(type==='project'||type==='mine'&&mode==='mine'&&session?.session===label||
        type==='road'&&mode==='road'&&roadItem?.name===label);
     const pinned=type==='project'&&home.project_bar?.pinned?.includes(project);
     const hidden=type==='project'&&home.project_bar?.hidden?.includes(project);
     const last=type==='project'?returnTitle(lines().find(g=>g.name===project)):'';
     const note=type==='project'?(pinned?'已置顶 · ':hidden?'已收起 · ':'')+(last||meta):project+' · '+meta;
     return '<button type="button" class="pc-hit" id="pcResult'+i+'" data-item="'+i+'" data-kind="'+type+'" aria-current="'+active+'">'+icon(pinned?'pin':types[type][1])+
       '<span><b>'+esc(label)+'</b><small>'+esc(note)+'</small></span><em>'+(active?(type==='project'?'当前项目':'当前方案'):types[type][0])+'</em>'+icon('right')+'</button>';
   };
   const point=()=>{
     for(const hit of list.querySelectorAll('.pointing'))hit.classList.remove('pointing');
     const el=$('pcResult'+at);
     if(!el){q.removeAttribute('aria-activedescendant');return;}
     el.classList.add('pointing');q.setAttribute('aria-activedescendant',el.id);
     el.scrollIntoView({block:'nearest'});
   };
   const update=()=>{
     const query=q.value.trim();
     if(!query&&scope==='project')scope='auto';
     matches=window.MineCover.findProjects(index,query,scope);
     for(const b of choices.children)b.setAttribute('aria-pressed',String(b.dataset.search===scope));
     choices.querySelector('[data-search=auto]').textContent=query?'全部':'项目';
     choices.querySelector('[data-search=project]').hidden=!query;
     list.innerHTML=matches.map(row).join('')||'<p id="pcFindEmpty">没有匹配的项目或成果</p>';
     list.scrollTop=0;
     const initial=scope==='auto'&&!query;
     at=initial?Math.max(0,matches.findIndex(x=>x.project===current)):0;
     $('pcHitStatus').textContent=initial?'共 '+matches.length+' 个项目，输入关键词可同时查找项目内的成果。':'找到 '+matches.length+' 项';
     point();
   };
   choices.onclick=e=>{
     const b=e.target.closest('[data-search]');if(!b)return;
     scope=b.dataset.search;update();q.focus({preventScroll:true});
   };
   list.onclick=e=>{
     const el=e.target.closest('[data-item]');if(!el||busy)return;
     const item=matches[+el.dataset.item];if(!item)return;
     if(mode==='road'&&(item.type!=='project'||item.project!==current)&&!stationReady('切换项目'))return;
     run('打开所选项目或成果',()=>openFound(item));
   };
   q.onkeydown=e=>{
     if(e.isComposing||e.keyCode===229||e.repeat&&e.key==='Enter')return;
     if(e.key==='Escape'&&(q.value||scope!=='auto')){
       e.preventDefault();e.stopPropagation();q.value='';scope='auto';update();return;
     }
     if(!matches.length)return;
     if(e.key==='Enter'){e.preventDefault();$('pcResult'+at)?.click();return;}
     if(e.key==='ArrowUp'||e.key==='ArrowDown'){
       e.preventDefault();at=(at+(e.key==='ArrowUp'?-1:1)+matches.length)%matches.length;point();
     }
   };
   q.oninput=update;update();q.focus({preventScroll:true});
 }
 function searchList(matches,select){
   const q=$('pcFindText'),list=$('pcFindHits'),nodes=[...list.querySelectorAll('[data-item]')];
   let visible=[],at=0;
   const highlight=()=>{
     for(const hit of nodes)hit.classList.toggle('pointing',hit===visible[at]);
     visible[at]?.scrollIntoView({block:'nearest'});
   };
   const update=()=>{
     const terms=q.value.normalize('NFKC').trim().toLowerCase().split(/\s+/);
     visible=[];
     for(const [i,hit] of nodes.entries()){
       hit.hidden=!terms.every(t=>matches[i].text.includes(t));
       if(!hit.hidden)visible.push(hit);
     }
     list.querySelectorAll('section').forEach(el=>el.hidden=!el.querySelector('button:not([hidden])'));
     $('pcFindEmpty').hidden=!!visible.length;list.scrollTop=0;
     at=0;
     highlight();
   };
   list.onclick=e=>{
     const target=e.target.closest('[data-item]');if(!target||busy)return;
     const item=matches[Number(target.dataset.item)];if(!item)return;
     if(visible.includes(target))select(item);
   };
   q.onkeydown=e=>{
     if(e.isComposing||e.keyCode===229||e.repeat&&e.key==='Enter'||!visible.length)return;
     if(e.key==='Enter'){e.preventDefault();visible[at]?.click();return;}
     if(!['ArrowUp','ArrowDown'].includes(e.key))return;
     e.preventDefault();at=(at+(e.key==='ArrowUp'?-1:1)+visible.length)%visible.length;
     highlight();
   };
   q.oninput=update;update();q.focus();
 }
 const invoke=k=>{try{act({dataset:{do:'pc-'+k}});}catch(err){fail(err);}};
 const toolSlot=el('wnToolsSlot');$('add').after(toolSlot);
 const nav=window.MineWorkbenchNav.create(tools,{btn,icon,esc,invoke,more:moreTools,slot:toolSlot});
 const fullButton=el('wnFull'),context=el('wnContext');
 newBox.append(fullButton,context);
 function moreTools(label,rows){
   const scope=home.workspace_id,owner=current,tab=activeTab();
   modal(label+'工具','<div id="wnMore">'+rows.map(({title,tip,ico},i)=>
     '<button type="button" class="framed" data-index="'+i+'">'+icon(ico)+'<span><b>'+esc(title)+'</b><small>'+esc(tip)+'</small></span></button>').join('')+
     '</div>',btn('close','关闭','','framed'));
   $('wnMore').onclick=e=>{
     const b=e.target.closest('button');
     if(!b||busy)return;
     if(scope!==home.workspace_id||owner!==current||tab!==activeTab())return fail(Error('当前项目已变化，请重新打开。'));
     const item=rows[+b.dataset.index];
     if(!item)return;
     close();invoke(item.key);
   };
 }
 function addModule(){
   const g=pick(),owner=current,scope=home.workspace_id;
   if(!g)return;
   const enabled=new Set(tabsOf(g).map(([k])=>k)),order=window.MineWorkbenchNav.modules;
   const rows=order.filter(k=>k!=='about'&&!enabled.has(k)).map(k=>byId.get(k)).filter(Boolean);
   const body=rows.map(([key,title,ico,hint],i)=>{
     const summary=summaryOf(g,key,hint);
     return '<button type="button" class="framed" data-add="'+i+'">'+icon(ico)+'<span><b>'+esc(title)+'</b>'+
       '<small>'+esc(summary)+'</small></span>'+icon('plus')+'</button>';
   }).join('');
   modal('添加模块 · '+owner,
     '<p class="wn-source">'+(rows.length?'选择一项添加到当前项目。已有模型和文件保持不变。':'可用模块已全部添加。可在工具设置中隐藏不用的入口。')+'</p>'+
     '<div id="wnMore">'+body+'</div>',btn('pc-manage','工具设置','adjust','framed')+btn('close','关闭','','framed'));
   $('wnMore').onclick=e=>{
     const b=e.target.closest('button[data-add]');
     if(!b||busy)return;
     const choice=rows[+b.dataset.add];if(!choice)return;
     const [key,title]=choice;
     b.setAttribute('aria-busy','true');
     return run('添加'+title,async()=>{
       const check=data=>{
         if(scope!==home.workspace_id||scope!==data.workspace_id||owner!==current||!b.isConnected||!$('dialog').open||
           !data.projects.some(p=>p.name===owner))throw Error('当前项目已变化，请重新打开。');
       };
       check(await call('home'));
       await call('desk_nav',{project:owner,tabs:{show:[key],hide:[]}});
       const data=await call('home');
       check(data);
       if(!tabsOf(data.projects.find(p=>p.name===owner)).some(t=>t[0]===key))throw Error('项目设置已变，请重新打开。');
       close();
       await updateModuleCatalog(data,{show:[key],hide:[]});
       toast('已在当前项目添加「'+title+'」。');
       const button=tools.querySelector('.wn-row [data-do="pc-'+key+'"]');
       const target=button?.offsetWidth?button:tools.querySelector('.wn-picker');
       if(target){
         requestAnimationFrame(()=>{if(target.isConnected&&!busy)target.focus({preventScroll:true});});
         target.classList.add('wn-added');setTimeout(()=>target.classList.remove('wn-added'),2000);
       }
     }).finally(()=>b.removeAttribute('aria-busy'));
   };
 }
 function moduleInputs(){
   return draft||mover.current()||mode==='road'&&typeof stationEditing==='function'&&stationEditing();
 }
 async function updateModuleCatalog(data,change){
   if(moduleInputs()){
     // Only acknowledge our own tab changes. A later scan must still see every pending model change.
     const group=pick(),tabs=group.tabs||{},next={};
     for(const list of ['show','hide']){
       const opposite=change[list==='show'?'hide':'show'];
       next[list]=[...new Set([...(tabs[list]||[]).filter(k=>!opposite.includes(k)),...change[list]])];
     }
     group.tabs={...tabs,...next};draw();return;
   }
   // Scheme choosers preserve their local selection when their controls are redrawn.
   if(mode==='feature'&&!subpage.startsWith('m-')&&!['mine','full'].includes(subpage)){
     if(data.projects.find(g=>g.name===current)?.tabs?.hide?.includes(subpage)){home=data;return overview();}
     return catalog(data);
   }
   await reconcile(data);
 }
 function fitToolbar(){nav.fit();}
 on(document,'keydown',e=>{
   if(mode==='about'&&e.key==='/'&&!e.repeat&&!e.defaultPrevented&&!e.isComposing&&e.keyCode!==229&&
     !e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.altKey&&!busy&&!hasModal()&&
     !e.composedPath().some(t=>t.isContentEditable||t.matches?.('input,select,textarea,dialog,[role="textbox"]'))){
     const quick=$('hpFindSegments');
     if(quick&&!quick.disabled&&quick.openSearch){e.preventDefault();quick.openSearch();}
     return;
   }
   if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!e.altKey&&!e.isComposing&&
      !busy&&!hasModal()&&pick()&&!e.repeat&&e.keyCode!==229){
     e.preventDefault();try{if(e.shiftKey){draftGuard();projectList();}else findTools();}catch(err){fail(err);}
   }
 });
 function revealTab(){
   const tab=tabs.querySelector('.active');
   if(!tab||!tabs.clientWidth)return;
   tab.setAttribute('aria-current','page');
   const a=tab.getBoundingClientRect(),b=tabs.getBoundingClientRect();
   if(a.left<b.left+2||a.right>b.right-2)tabs.scrollLeft+=(a.left+a.right-b.left-b.right)*.5;
 }
 new ResizeObserver(revealTab).observe(tabs);
 function draw(){
   tabs.innerHTML=window.MineCover.projectBar(lines(),current,home.project_bar).map(({g,i,pin,hidden})=>
     btn('pc-pick','<span>'+esc(g.name)+'</span>'+(lesson(g)?'<small>'+lesson(g)+'</small>':''),
       pin?'pin':'folder',[(g.name===current?'active':''),pin?'pc-pinned':'',hidden?'pc-peek':''].filter(Boolean).join(' '),
       [g.name,pin?'已置顶':hidden?'临时显示':'',returnTitle(g)].filter(Boolean).join(' · '),
       'data-index="'+i+'" aria-pressed="'+(g.name===current)+'"')).join('');
   const selector=$('pcSwitcher');
   selector.querySelector('span').textContent=current||'选择项目';
   selector.title='切换项目与方案（'+lines().length+' 个项目） · Ctrl+Shift+K';
   selector.setAttribute('aria-label',(current?current+'，':'')+selector.title);
   revealTab();
   const g=pick();
   if(!g)return;
   const show=tabsOf(g).map(([k])=>k),hidden=g.tabs?.hide||[],active=activeTab();
   const ready=items.filter(([k])=>available(g,k)).map(([k])=>k);
   const note=home.monitored?'监听中 · '+home.monitored:lesson(g)?'虚构示例':'';
   context.hidden=!note;
   context.innerHTML=note?'<span>'+esc(note)+'</span>':'';
   context.title=note;
   fullButton.innerHTML=(g.view&&!hidden.includes('full')||show.includes('full'))?
     btn('pc-full','<span>全矿总览</span>','cube',active==='full'?'here':'','全矿总览','aria-pressed="'+(active==='full')+'"'):'';
   nav.render({active,show,hidden,ready,catalog:byId,cad:!!cadSheets?.available(g),
     loaded:(mode==='mine'||mode==='road')&&ready.includes(active),long:longitudinal,
     vent:!!(mode==='mine'&&active==='network'&&home.cad_vent&&cadSheets?.available(g))});
   stale.hidden=!(mode==='full'&&g.session_revision&&home.sessions.some(s=>s.session===g.name&&s.revision!==g.session_revision));
   fitToolbar();
   document.title=g.name+' · 矿山模型工作台';
 }
 tabs.addEventListener('wheel',e=>{
   if(tabs.scrollWidth<=tabs.clientWidth||Math.abs(e.deltaX)>Math.abs(e.deltaY))return;
   e.preventDefault();tabs.scrollLeft+=e.deltaY;
 },{passive:false});
 function leave(){
   clearModel();
   for(const d of [overlay,yx])if(d.open){
     for(const dialog of childDialogs(d))dialog.close();
     d.close();
   }
   app.classList.remove('pcMax','wide');
 }
 function enter(next,sub=''){
   if(next!==mode&&mode==='road'&&typeof finishStationEdit==='function'){
     finishStationEdit();if(currentRoad)$('chainage').value=station(currentRoad.sections[index][0]);
   }
   if(next!==mode)rememberMine();
   if(mode!==next&&!$('toast').classList.contains('error'))$('toast').hidden=true;
   $('hpPreview')?.disconnect?.();
   $('rhStage')?.disconnect?.();
   if(next!==mode){view.meter?.stop();view.cad?.close?.();}
   subpage=sub;mode=next;app.dataset.section=mode;app.dataset.module=activeTab();
   if(next!=='full')leave();
   draw();
   navigationChanged();
 }
 function reset(){
   session=null;model=null;currentRoad=null;roadItem=null;latest=null;kind='mine';query='';
   $('notice').hidden=true;$('profile').hidden=true;
   view.clear();
 }
 function use(name){
   if(workspace!==home.workspace){workspace=home.workspace;current='';remembered.clear();visits.clear();modelViews.clear();previousMine.clear();}
   if(current!==name)saveLocation();
   if(current!==name){current=name;mode='';subpage='';leave();reset();}
 }
 let windTarget='';
 function observe(type,id,network=false){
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
   if(workspace!==home.workspace){workspace=home.workspace;current='';remembered.clear();visits.clear();modelViews.clear();previousMine.clear();}
   if(current!==g.name)saveLocation();
   const inWind=network&&type==='sessions'&&(windTarget===id||(current===g.name&&activeTab()==='network'&&mode==='mine'));
   current=g.name;remembered.set(current+':'+type,id);enter(type==='sessions'?'mine':'road',inWind?'network':'');
 }

 async function stageAction(el,open=false){
   draftGuard();
   const owner=current,w=home.workspace_id,n=Number(el.dataset.stage),R=window.MineReportHome;
   const stage=R.records(pick())[n],stale='报告记录或项目归属已更新，请刷新后重试。';
   if(!stage||!el.isConnected||stage.stamp!==el.dataset.stamp)throw Error(stale);
   const check=h=>{
     const g=h.projects?.find(x=>x.name===owner);
     if(mode!=='report'||owner!==current||w!==home.workspace_id||h.workspace_id!==w||
        !el.isConnected||!R.same(stage,R.records(g)[n])||g.tabs?.hide?.includes('report')||
        (open&&!stage.visible))throw Error(stale);
   };
   const fresh=await call('home');
   check(fresh);home=fresh;
   if(open&&!stage.native){
     remembered.set(owner+':modelStages',stage.name);
     return whole();
   }
   await studies.showRecord(stage.key,stage.stamp,open?'scene':el.dataset.intent,async data=>{
     check(await call('home'));
     if(data.project!==stage.name||data.record!==stage.key)throw Error(stale);
   });
 }
 async function quickFollow(){
   const owner=current,q=pick()?.quick;
   draftGuard();
   home=await call('home');
   const fresh=pick()?.quick;
   if(!q||current!==owner||q.session!==fresh?.session||q.airway!==fresh.airway)
     throw Error('方案归属已变化，请刷新后重试。');
   await loadSession(q.session);
   if(current!==owner||session?.session!==q.session||!mayFollow()||MineLive.message(session)||
       !model.segments.some(s=>s.airway_id===q.airway))throw Error('请核对风路编号、版本和待处理的保存。');
   selectSegment(q.airway);view.focus();
   await realtime.open(session,q.airway,null,false);
 }
 // Keep the return address local to this window and this exact report revision.
 let sourceCopy=null;
 function validCopy(s,data=home){
   const q=s?.query,R=window.MineReportHome;
   if(!q||q.workspace_id!==data?.workspace_id||q.project!==current)return false;
   const group=data.projects.find(g=>g.name===q.project);
   return !!group?.sessions?.includes(s.name)&&R.linkFor(group,s.stage)&&
     R.records(group).some(r=>R.same(r,s.stage))&&
     data.sessions.some(x=>x.session===s.name&&x.revision===s.revision);
 }
 function fromReport(){
   const s=sourceCopy;
   if(!s||mode!=='mine'||session?.session!==s.name||session.revision!==s.revision||!validCopy(s))return '';
   const urgent=s.review?.urgent;
   return btn('pc-origin','<span>工作副本</span><b>'+(urgent?'优先 '+urgent+' 项 · ':'')+
     '回快照</b>','doc','rh-origin','回到报告只读快照 · '+s.stage.name,'id="rhOrigin"');
 }
 function afterOpen(data){
   const s=data?.session,g=pick(),R=window.MineReportHome;
   const r=R.records(g).find(x=>x.key===data?.record&&x.name===data.project);
   if(!s||!r||!R.linkFor(g,r)||s.session!==session?.session||s.revision!==session?.revision)return;
   const proof={query:{workspace_id:home.workspace_id,project:current},stage:r,name:s.session,revision:s.revision,
     review:{urgent:data.report?.urgent}};
   if(!validCopy(proof))return;
   sourceCopy=proof;mineDetails();
 }
 async function originReport(el){
   const s=sourceCopy,data=await call('home');
   if(!el.isConnected||s!==sourceCopy||!validCopy(s,data)||mode!=='mine'||
      session?.session!==s.name||session.revision!==s.revision)throw Error('报告或副本已更新，请刷新后选择。');
   home=data;remembered.set(current+':reports',s.stage.name);reportPage();
 }
 const vLabel=n=>'V'+String(n).padStart(3,'0');
 function resumeCopy(r,host,valid){
   const s=sourceCopy,p=previousMine.get(current);
   if(!p||s?.later||!validCopy(s)||s.stage.name!==r.name||p.item!==s.name||p.revision!==s.revision||
      p.workspace!==home.workspace_id||!p.camera)return;
   const b=document.createElement('button');
   b.className='rh-resume';b.type='button';b.textContent='回副本 · '+vLabel(p.selection)+' ↗';
   b.title='返回「'+s.name+'」，恢复巷段和视角';
   Object.assign(b.dataset,{id:s.name,revision:s.revision,workspace:p.workspace,airway:String(p.selection)});
   b._camera=p;host.append(b);
   b.onclick=()=>{
     if(busy||!valid())return;
     run('核对同源副本',async()=>{
       draftGuard();
       if(s!==sourceCopy||p!==previousMine.get(current))throw Error('副本已切换，请重新定位。');
       await recentSession(b,s);
     });
   };
   if(session?.session===p.item&&session.revision===p.revision&&session.no===1)
     return model?.segments?.find(l=>l.airway_id===p.selection);
 }
 function compareCopy({valid,stage,query,e,review}){
   const R=window.MineReportHome,s={name:e.session,revision:e.revision,stage,query,review,later:true};
   const check=ok=>{if(!ok||!valid()||current!==query.project||home.workspace_id!==query.workspace_id)
     throw Error('来源或副本已变化，请刷新后再看差异。');};
   async function verify(){
     draftGuard();check(true);
     const d=await call('desk_nav',{stage_preview:query}),data=await call('home');
     const g=data.projects.find(x=>x.name===current);
     check(R.accept(query,stage,d)&&d.model&&R.editionMatch(e,d.edition)&&validCopy(s,data)&&
       !data.project_bar?.hidden?.includes(current)&&!g.tabs?.hide?.some(k=>k==='plans'||k==='history')&&
       data.sessions.some(x=>x.session===e.session&&x.revision===e.revision&&x.no===e.no));
     return data;
   }
   if(!busy)run('核对首版与当前工作副本',async()=>{
     await verify();
     const result=await call('compare',{session:e.session,revision:e.revision,from_no:1,to_no:e.no});
     check(R.editionReport(e,result));await verify();
     plans.versions(result,id=>{
       if(!busy)run('打开已核对的工作副本',async()=>{
         const state=await call('state',{session:e.session,inspect:true,verify:true,include:true});
         const data=await verify();
         check(state.session===e.session&&state.revision===e.revision&&state.no===e.no&&
           state.state==='clean'&&!state.pending?.length&&!state.settling&&$('dialog').open&&$('editionOpen'));
         if(id!==null)check(Number.isSafeInteger(id)&&result.changes.some(x=>x.airway_id===id)&&
           state.model.segments.filter(x=>x.airway_id===id).length===1);
         close();home=data;sourceCopy=s;showState(state);
         if(id===null)return;
         const cad=view.cad;
         await cad?.ready();
         if(cad!==view.cad||session!==state||mode!=='mine'||!validCopy(s))return;
         if(cad?.hidden('v'+id)||cad?.locked('v'+id)){
           toast(vLabel(id)+' 已隐藏或锁定，请先核对外观。');return;
         }
         selectSegment(id);if(selected===id)view.focus();
       });
     });
   });
 }
 function published(old,data){
   const s=sourceCopy;
   if(s&&s.name===old?.session&&data.session===s.name&&s.revision===old.revision&&
      data.no===old.no+1&&data.history?.at(-2)?.sha256===s.revision&&data.source_sha256===old.source_sha256)
     sourceCopy={...s,revision:data.revision,later:true};
 }
 function locateCopy(ctx){
   if(busy||!ctx.live())return;
   const R=window.MineReportHome,stale='图层、版本或项目归属已变化，请刷新后再定位。';
   const {stage,query}=ctx;
   function check(){
     draftGuard();
     if(!ctx.live()||home.workspace_id!==query.workspace_id||current!==query.project)throw Error(stale);
   }
   async function visit(airway,prior=null,choice=null){
     check();
     const proof=await (!prior&&ctx.pending||call('desk_nav',{stage_locate:query}));
     check();
     if(!R.sameLink(query,proof))throw Error(stale);
     const {airwayIds:ids,sessionName:name,sessionRevision:revision}=proof;
     if(prior&&(prior.sessionName!==name||prior.sessionRevision!==revision||
        prior.displayGroup!==proof.displayGroup||String(prior.airwayIds)!==String(ids)||!choice?.isConnected||
        !$('dialog').open))throw Error(stale);
     const target={type:'mine',label:name,pin:revision};
     const row={originalLayer:proof.sourceLayer,displayGroup:proof.displayGroup,airwayIds:ids};
     const fresh=await call('home'),s={name,revision,stage,query,review:ctx.review};
     if(!validCopy(s,fresh))throw Error(stale);
     const state=await call('state',{session:name,inspect:true,verify:true,include:true});
     check();
     if(state.no!==1||state.state!=='clean'||state.pending?.length||state.settling||
        !ids.every(n=>window.MineCover.sessionLink(state,target,row,n)))throw Error(stale);
     if(!airway&&ids.length>1){
       const parts=ids.map(id=>{
         const line=state.model.segments.find(l=>l.airway_id===id);
         return '<button type="button" data-copy-id="'+id+'"><b>'+vLabel(id)+'</b><small>'+
           esc(line.start_node+' → '+line.end_node)+'</small><strong>'+esc(number(line.length_m,3))+' m</strong></button>';
       });
       modal('选择要定位的巷段',note(name+' · 首版工作副本。此图层对应 '+ids.length+' 段，定位不会更改报告。')+
         '<div class="rh-branch-list">'+parts.join('')+'</div>',cancel);
       for(const b of $('dcontent').querySelectorAll('[data-copy-id]'))b.onclick=()=>{
         if(!busy)run('复查巷段与副本',()=>visit(Number(b.dataset.copyId),proof,b));
       };
       return;
     }
     const chosen=airway||ids[0];
     if(!ids.includes(chosen)||prior&&(!choice.isConnected||!$('dialog').open))throw Error(stale);
     if(prior)close();
     home=fresh;sourceCopy=s;showState(state);
     const cad=view.cad;
     await cad?.ready();
     if(cad!==view.cad||mode!=='mine'||!validCopy(s)||session?.session!==name||session.revision!==revision)return;
     if(cad?.hidden('v'+chosen)||cad?.locked('v'+chosen)){
       toast('副本已打开，'+vLabel(chosen)+' 已隐藏或锁定，请在外观面板核对。');return;
     }
     selectSegment(chosen);if(selected===chosen)view.focus();
   }
   run('核对报告原件、图层和首版工作副本',()=>visit(null));
 }
 let freshReport=null;
 function built(r){
   if(mode==='report'&&r?.record&&r.project){
     freshReport={owner:current,workspace:home.workspace_id,stage:r.project,key:r.record};
   }
 }
 function reportPage(){
   const g=pick();if(!g)return;
   enter('report');
   const key=g.name+':reports',w=home.workspace_id;
   const fresh=freshReport;
   freshReport=null;
   if(fresh&&fresh.owner===current&&fresh.workspace===w&&window.MineReportHome.records(g).some(
     r=>r.name===fresh.stage&&r.key===fresh.key))remembered.set(key,fresh.stage);
   window.MineReportHome.mount(page,{
     g,workspace:w,prior:remembered.get(key)||remembered.get(g.name+':modelStages'),
     active:()=>mode==='report'&&current===g.name&&home.workspace_id===w,
     remember:name=>{remembered.set(key,name);navigationChanged();},
     fetch:query=>call('desk_nav',{stage_preview:query}),btn,icon,esc,locate:locateCopy,resume:resumeCopy,
     compare:compareCopy,lookup:body=>call('desk_nav',{stage_locate:body})
   });
 }
 function canLink(g,info){return g?.name===info.project&&!!info.session_revision&&g.sessions.includes(info.project)&&home.sessions.some(s=>s.session===info.project&&s.revision===info.session_revision)&&
     (session?.session!==info.project||MineScene.match(session,g));}
 async function whole(segment=null,axis=null,focusModule=null){
   const g=pick();
   if(!g?.view)return featurePage('full');
   const sub=focusModule?'m-'+focusModule:'';
   if(mode==='full'&&subpage===sub&&(activeCase()?.open||generic))return;
   if(mode==='full')leave();
   enter('full',sub);
   try{
     if(g.view==='bundle'||g.view==='session'){
       await renderBundle(g,focusModule);
     }else if(g.view==='yunxiu'){
       if(!yx.open)yx.show();
       await window.MiningShowcase(null,axis);
     }else{
       await window.MineScene.open({call,project:g,segment,available:info=>canLink(g,info),jump:(info,key,n,id)=>run('定位井巷',async()=>{
         draftGuard();
         const data=await call('state',{session:info.project,verify:true,inspect:true,include:true});
         const hit=data.model.segments.find(s=>s.airway_id===id);
         if(!MineScene.match(data,g)||hit?.axis_layer!=='AX_'+key||hit.segment!==n)throw Error('井巷方案已改变，请先核对版本。');
         showState(data);selectSegment(id);view.focus();
       })});
     }
   }catch(e){overview();throw e;}
 }
 async function section(next,axis=null){
   const g=pick();if(!g)return;
   if(next==='about'||!byId.has(next))return overview();
   if(next.startsWith('m-'))return available(g,next)?whole(null,null,next.slice(2)):featurePage(next);
   if(next==='network'){
     const prev=remembered.get(current+':sessions');
     const choices=g.sessions.map(id=>home.sessions.find(s=>s.session===id)).filter(s=>s?.kind==='network'&&!isPhysical(s));
     const row=choices.find(s=>s.session===prev)||choices[0];
     if(!row)return featurePage('network');
     if(sameMine(current,row.session,row.revision)){
       if(activeTab()!=='network'){enter('mine','network');mineDetails();slim('detail');$('detail').scrollTop=0;}
       return;
     }
     windTarget=row.session;
     try{return await loadSession(row.session);}finally{windTarget='';}
   }
   if(!['full','mine','road','report'].includes(next))return featurePage(next);
   if(next==='full')return whole(null,axis);
   if(next==='report'){
     return reportPage();
   }
   if(next==='mine'){
     if(!g.sessions.length)return featurePage('mine');
     const prev=remembered.get(current+':sessions');
     const name=g.sessions.includes(prev)?prev:g.sessions[0];
     if(sameMine(g.name,name,home.sessions.find(s=>s.session===name)?.revision)){
       if(subpage){enter('mine');mineDetails();slim('detail');$('detail').scrollTop=0;}
       return;
     }
     await loadSession(name);
   }
   if(next==='road'){
     const choices=filter('roads',home.roads);
     const prev=remembered.get(current+':roads');
     const item=choices.find(i=>i.name===prev)||choices[0];
     if(!item){session=null;enter('road');roadEmpty();return;}
     await visitRoad(g.name,item);
   }
 }

 async function choose(name,prefer='',axis=null,resume=false){
   draftGuard();
   const g=name?lines().find(p=>p.name===name):lines()[0];
   if(name&&!g)throw Error('找不到指定项目，请刷新项目目录后重试。');
   if(!g)return;
   use(g.name);
   // Explicit links and the other workbench's page always take precedence.
   const prior=resume&&!prefer&&!axis?lastPlace(g):null;
   if(prior?.type&&prior.item)remembered.set(current+':'+prior.type,prior.item);
   const next=prefer||prior?.page||(g.modules?.length||g.members||g.quick?'about':g.view&&autoTab(g,'full')?'full':g.sessions.length?'mine':g.roads.length&&!home.road_outline?'road':'about');
   if(!prefer&&g.tabs?.hide?.includes(next))return overview();
   try{await section(next,axis);await recallLocation(prior);}catch(e){overview();throw e;}
 }
 function updatePicker(){
   const g=pick();if(!g)return;
   const mine=kind==='mine',items=mine?g.sessions:g.roads,which=mine?session?.session:roadItem?.name;
   $('picker').hidden=planLabel.hidden=items.length===0;
   $('project').setAttribute('aria-label',mine?'当前井巷方案':'当前道路方案');
   $('project').innerHTML=items.map(x=>option(x,x,x===which)).join('');
   draw();
 }
 function catalog(data){
   home=data;
   if(!pick())return;
   if(mode==='report')reportPage();
   else if(mode==='about')overview();
   else if(mode==='feature')featurePage(subpage);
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
 function openProject(name){
   if(!name||name===current)return;
   draftGuard();
   return run('打开项目',async()=>{
     home=await call('home');
     if(!lines().some(g=>g.name===name))throw Error('找不到此项目，请刷新项目目录。');
     await choose(name,'',null,true);
   });
 }
 // A starter configures shortcuts only. It never creates or assumes mine data.
 const starters=[
   ['auto','自动显示','folder','接入资料后自动显示相关工具',[]],
   ['underground','地下矿山','cube','巷道设计、通风、地质建模和方案对比',['full','m-geology','report','mine','route','quantities','network','plans']],
   ['surface','露天矿山','layers','采场、道路、排土场和工业场地',['full','m-geology','report','m-pit','m-dump','road','m-industrial','m-drainage','m-reclamation']],
   ['air','通风分析','wind','风网、设施、复测和历史版本',['mine','network','facilities','ventsim','plans','history']]
 ];
 function newProject(){
   const choices=starters.map(([key,label,ico,hint],i)=>
     '<label><input name="pcStarter" type="radio" value="'+key+'"'+(!i?' checked':'')+'>'+
     '<span>'+icon(ico)+'<b>'+esc(label)+'</b><small>'+esc(hint)+'</small></span></label>').join('');
   modal('新建项目',field('项目名称',txt('pcName','例如 青山磷矿',80))+
     '<fieldset id="pcStarter"><legend>常用工具</legend><div>'+choices+'</div></fieldset>'+
     '<p class="pc-start-note">只设置本机工具栏，可随时在“工具设置”里调整。项目建好后再接入资料。</p>',
     cancel+btn('pc-create','创建项目','plus','primary'));
   if(busy)dialogFocus=$('pcName');else $('pcName').focus();
 }
 async function createProject(){
   const name=$('pcName').value.trim();
   if(!name){dialogFocus=$('pcName');throw Error('请填写项目名称。');}
   const id=$('pcStarter').querySelector(':checked')?.value;
   const starter=starters.find(row=>row[0]===id);
   if(!starter)throw Error('请选择一组常用工具。');
   const created=await call('project_create',{name});
   close();
   let problem='';
   if(starter[4].length){
     try{await call('desk_nav',{project:created.name,tabs:{show:starter[4],hide:[]}});}
     catch(e){problem=e.message;}
   }
   try{
     home=await call('home');
     if(!lines().some(g=>g.name===created.name))throw Error('未在当前工作区中找到新项目。');
     await choose(created.name,'about');
   }catch(e){throw Error('项目已创建，请刷新项目列表。'+e.message);}
   if(problem)toast('项目已创建，工具栏未保存，可在工具设置中重试。'+problem,true);
 }
 function lessons(){
   const pit=lines().find(g=>g.lesson==='pit'),cloud=lines().find(g=>g.view==='yunxiu');
   if(!pit||!cloud)throw Error('教学项目已变化，请刷新项目目录。');
   const card=(g,kind,ico,desc)=>btn('pc-study','<span><small>'+lesson(g)+'</small><b>'+esc(g.name)+'</b><span>'+desc+
     '</span></span>'+icon('right'),ico,'hp-example','打开'+g.name,'data-study="'+kind+'"');
   modal('教学项目','<div class="hp-examples">'+card(pit,'pit','layers','看采场台阶、环坑道路与地表设施，切换图层和剖面。')+
     card(cloud,'mine','cube','看井上下关系，选择井巷或风网方案，定位巷段并对照不同版本。')+
     '</div>'+note('两个项目都使用虚构数据，仅供练习。打开项目概况不会修改模型。'),btn('close','关闭','','framed'));
   $('dcontent').querySelector('.hp-example')?.focus();
 }
 function study(el){
   const pit=el.dataset.study==='pit',id=home.workspace_id;
   run('核对教学项目',async()=>{
     const fresh=await call('home');
     const g=fresh.projects.find(v=>pit?v.lesson==='pit':v.view==='yunxiu');
     if(fresh.workspace_id!==id||!g||!el.isConnected||!$('dialog').open)throw Error('工作区或教学项目已变化，请刷新项目目录。');
     home=fresh;close();await choose(g.name,'about');
   });
 }
 const actions={
   'pc-lessons':lessons,
   'pc-study':study,
   'pc-cad-sheet':()=>cadSheets?.open(pick(),selectedView()),
   'pc-resume':el=>run('打开井巷方案',()=>recentSession(el)),
   'pc-viewmark':el=>resumeView(el).catch(fail),
   'pc-quick':()=>run('打开即时联动',quickFollow),
   'pc-review-stage':el=>run('复查阶段报告',()=>stageAction(el)),
   'pc-origin':el=>run('核对来源阶段',()=>originReport(el)),
   'pc-view-stage':el=>run('打开阶段模型',()=>stageAction(el,true)),
   'pc-apply':()=>run('保存项目模块',applyTabs),
   'pc-run':el=>runFeature(el).catch(fail),
   'pc-edit-chosen':el=>runFeature(el).catch(fail),
   'pc-review':()=>run('读取项目报告',()=>studies.showProject({project:current})),
   'pc-switch':projectList,
   'pc-bar':barSettings,
   'pc-new':newProject,
   'pc-create':()=>run('创建项目',createProject),
   'pc-reload':()=>run('刷新项目列表',reload),
   'pc-pick':el=>openProject(lines()[+el.dataset.index]?.name),
   'pc-build':()=>run('选择建模批次',async()=>{home=await call('home');chooseNew('mine');})
 };
 function showMeasurements(label,source,body,csv){
   modal(label+'工程量','<div class="wn-source">'+esc(source)+'</div>'+body+
     '<textarea id="wnTable" class="path" aria-label="工程量 CSV 表" readonly hidden></textarea>',
     '<span class="wn-source" id="wnState" role="status"></span>'+btn('close','关闭','','framed')+
     (csv?'<button type="button" id="wnCopy" class="primary">复制 CSV</button>':''));
   $('dialog').classList.add('q-wide');
   const area=$('wnTable'),state=$('wnState'),copy=$('wnCopy');
   if(!copy)return;
   copy.onclick=async()=>{
     if(!area.isConnected||busy)return;
     try{
       const table=csv();
       try{await navigator.clipboard.writeText(table);state.textContent='已复制工程量表';}
       catch{
         if(!area.isConnected||!$('dialog').open)return;
         area.value=table;area.hidden=false;area.focus();area.select();state.textContent='按 Ctrl+C 复制选中的表格';
       }
     }catch(e){fail(e);}
   };
 }
 async function measureSection(k){
   const g=pick(),owner=current,scope=home.workspace_id;
   const stale='模型或项目已变化，请刷新并重新打开工程量。';
   if(!g||activeTab()!==k||!available(g,k))throw Error(stale);
   const stage=stageOf(g),orig=modelKey(home,g),road=roadItem,data=currentRoad,at=index;
   const viewer=k==='road'?null:generic;
   const check=data=>{
     const group=data.projects.find(p=>p.name===owner);
     if(!group||scope!==home.workspace_id||scope!==data.workspace_id||owner!==current||activeTab()!==k||stage!==stageOf(group)||
        group.tabs?.hide?.includes(k)||modelKey(data,group)!==orig||!available(group,k))throw Error(stale);
     if(k==='road'&&(!road||road!==roadItem||!group.roads.includes(road.name)||
        !data.roads.some(r=>r.name===road.name&&r.sha256===road.sha256)))throw Error(stale);
     if(k!=='road'&&(!viewer||generic!==viewer||mode!=='full'||
        canvasSource!==surfaceKey(data,group,k.slice(2))))throw Error(stale);
   };
   check(home);
   check(await call('home'));
   if(k==='road'){
     if(!stationReady('计算工程量'))return;
     if(!data||currentRoad!==data||at!==index||data.schema!=='mining-road-view/1')throw Error(stale);
     const q=window.MineRoadQuantities;
     return showMeasurements('道路',owner+' · '+road.name+' · '+road.sha256.slice(0,10),q.panel(data,at),()=>q.csv(data,at));
   }
   if(!['m-road','m-pit','m-industrial'].includes(k)||g.view!=='bundle')throw Error(stale);
   const key=k.slice(2),model=await call('project_model',{project:stage,session:null,module:key});
   check(await call('home'));
   check(home);
   const q=window.MineSurfaceQuantities,result=q.read(model,key);
   showMeasurements(result.title,stage+' · 已登记模型的全部图层',q.panel(model,key),result.ok?()=>q.csv(model,key):null);
 }
 function contextAction(key){
   if(key==='pc-add-module'){addModule();return true;}
   if(key==='pc-profile'&&mode==='mine'){
     slim('detail',false);
     const node=$('mineProfile');
     if(node){node.scrollIntoView({block:'nearest'});node.querySelector('button')?.focus({preventScroll:true});}
     return true;
   }
   if(key==='pc-quantities'&&mode==='mine'&&window.MineWorkbenchNav.parent(activeTab())==='mine'&&session){
     quantities(null,false,true);return true;
   }
   if(key.startsWith('pc-q-')){
     if(key==='pc-q-road'&&!stationReady('计算工程量'))return true;
     run('核对模型工程量',()=>measureSection(key.slice(5)));return true;
   }
   if(mode==='road'&&currentRoad&&(key==='pc-cross'||key==='pc-long')){
     switchProfile(key==='pc-long');return true;
   }
   if(key==='pc-vent-sheet'){
     draftGuard();cadSheets?.openVentilation(pick(),selectedView());return true;
   }
   if(key==='pc-networks'){draftGuard();featurePage('network');return true;}
   if(mode==='mine'&&session&&model){
     const command={route:'routeOpen',facilities:'facilities',ventsim:'f5-start',plans:'plans',history:'history'}[key.slice(3)];
     if(command&&(
       command==='routeOpen'&&model.kind==='network'||
       command==='facilities'&&mayPlace()||
       command==='f5-start'&&mayTest()||command==='plans'||command==='history')){
       draftGuard();
       if(command!=='history'&&(latest||session.state!=='clean'||session.pending?.length||session.settling))
         throw Error('请先核对工作副本并切换到最新方案。');
       act({dataset:{do:command}});return true;
     }
   }
   return false;
 }
 function actLocal(el,action){
   if(!action.startsWith('pc-'))return false;
   if(contextAction(action))return true;
   if(action==='pc-pick'&&lines()[+el.dataset.index]?.name===current)return true;
   if(action==='pc-'+activeTab()&&mode!=='feature')return true;
   if(action==='pc-find'){findTools();return true;}
   if(action==='pc-manage'){manage();return true;}
   draftGuard();
   if(mode==='road'){
     const reason=action==='pc-new'?'新建项目':action==='pc-reload'?'刷新':
       ['pc-pick','pc-study'].includes(action)?'切换项目':!Object.hasOwn(actions,action)?'切换模块':'';
     if(reason&&!stationReady(reason))return true;
   }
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
   return JSON.stringify([data.project_bar,data.projects,data.sessions.map(s=>[s.session,s.revision]),data.roads.map(r=>[r.name,r.sha256]),data.monitored]);
 }
 function modelKey(data,g){
   if(!g)return '';
   if(g.view!=='session'){
     const linked=g.session_revision?data.sessions.find(s=>s.session===g.name)?.revision:null;
     return JSON.stringify([g.view,g.manifest_sha256,g.modelStamp,g.modules,g.reportStages,linked]);
   }
   const prev=remembered.get(g.name+':sessions');
   const name=g.sessions.includes(prev)?prev:g.sessions[0];
   return JSON.stringify([g.view,name,data.sessions.find(s=>s.session===name)?.revision]);
 }
 async function reconcile(data,force=false){
   if(moduleInputs())return;
   const next=data.projects?.find(g=>g.name===current);
   if(!next){home=data;return choose('');}
   const before=pick();
   const changed=modelKey(home,before)!==modelKey(data,next)||mode==='full'&&generic&&
     canvasSource!==surfaceKey(data,next,subpage.startsWith('m-')?subpage.slice(2):null);
   const selected=activeTab(),hidden=next.tabs?.hide?.includes(selected)&&!before?.tabs?.hide?.includes(selected);
   const road=mode==='road'&&data.roads.find(x=>x.name===roadItem?.name&&next.roads.includes(x.name));
   home=data;
   if(hidden)return overview();
   if(mode==='full'&&(changed||force)){
     leave();
     return section(selected);
   }
   if(mode==='mine'&&session&&!next.sessions.includes(session.session)){
     reset();return section('mine');
   }
   if(mode==='road'&&(!road||road.sha256!==roadItem?.sha256)){
     reset();return section('road');
   }
   if(mode==='feature'&&available(next,subpage)&&(['mine','full'].includes(subpage)||subpage.startsWith('m-')))return section(subpage);
   catalog(data);
 }
 const idle=()=>appReady&&!busy&&!draft&&!polling&&!document.hidden&&!hasModal()&&
   !(mode==='road'&&typeof stationEditing==='function'&&stationEditing());
 // Share the current page and optional, version-specific selection.
 const navEnabled=!document.documentElement.hasAttribute('data-self-test');
 let stamp='',localKey='',pending=null,epoch=0,reading=false,sending=false,applying=false;
 let independent=false;
 let navError=false,sendTimer;
 function navItems(g,type){
   return type==='reports'?g.reportStages.filter(s=>s.brief?.key===s.key).map(s=>s.name):g[type]||[];
 }
 function navType(g,page){
   if(page==='report'&&g.reportStages?.length)return 'reports';
   if(page==='road')return 'roads';
   if(page==='mine'||page==='network'||(page==='full'&&g.view==='session'))return 'sessions';
   if(g.modelStages?.length&&(page==='full'||page.startsWith('m-')))return 'modelStages';
   return '';
 }
 function selectedView(){
   const g=pick();
   if(!g||!mode)return null;
   const page=activeTab();
   const type=navType(g,page);
   const prev=remembered.get(current+':'+type);
   const options=navItems(g,type),item=type?(options.includes(prev)?prev:options[0]||''):'';
   return {project:current,page,item:page==='network'&&mode!=='mine'?'':item};
 }
 function warnNavigation(e){
   if(!navError)toast('页面暂未同步，将自动重试。'+e.message,true);
   navError=true;
 }
 // A position can highlight an existing item only on the same page and revision.
 // Never replay a camera, a file operation, a native connection or any edit.
 let localSpot=null,spotTimer=0,spotSending=false,spotStamp='',remoteSpot=false;
 function forgetSpot(){
   clearTimeout(spotTimer);localSpot=null;spotStamp='';
 }
 function selectedSpot(){
   if(mode==='road'&&currentRoad&&roadItem)
     return {pin:roadItem.sha256,index,profile:longitudinal?'route':'cross'};
   if(mode==='mine'&&session?.revision&&Number.isSafeInteger(selected)&&selected>0)
     return {pin:session.revision,airway:selected};
   return null;
 }
 function selectionChanged(frame){
   if(!home.positions||!navEnabled||independent||!appReady||applying||remoteSpot||draft||mover.current())return;
   const value=selectedSpot(),v=selectedView();
   if(!value||!v?.item)return;
   if(mode==='road'&&home.road_frame===true){
     if(frame==='station'||frame==='all')value.frame=frame;
     else if(localSpot?.value?.pin===value.pin&&localSpot.value.index===value.index&&localSpot.value.frame)
       value.frame=localSpot.value.frame;
   }
   if(!stamp&&!pending){localKey='';navigationChanged();}
   localSpot={value,view:v,workspace_id:home.workspace_id};epoch++;
   clearTimeout(spotTimer);spotTimer=setTimeout(publishSpot,260);
 }
 async function publishSpot(){
   if(!localSpot||independent||!appReady||spotSending)return;
   if(pending||sending||busy||applying){spotTimer=setTimeout(publishSpot,140);return;}
   const s=localSpot;
   if(!stamp||s.workspace_id!==home.workspace_id||JSON.stringify(s.view)!==JSON.stringify(selectedView())){
     localSpot=null;return;
   }
   spotSending=true;
   try{
     const result=await call('desk_nav',{workspace_id:s.workspace_id,position:{value:s.value,view:s.view,page_stamp:stamp}});
     if(s===localSpot){
       if(result?.stamp)spotStamp=result.stamp;
       localSpot=null;
     }
   }catch(e){
     if(s===localSpot){localSpot=null;warnNavigation(e);}
   }finally{
     spotSending=false;
     if(localSpot){clearTimeout(spotTimer);spotTimer=setTimeout(publishSpot,180);}
   }
 }
 function applySpot(record){
   const r=record.position,value=r?.value;
   if(!r?.stamp||r.stamp===spotStamp||!value||r.page_stamp!==stamp||independent||localSpot||
      JSON.stringify(record.view)!==JSON.stringify(selectedView())||draft||mover.current())return;
   if(mode==='road'&&typeof stationEditing==='function'&&stationEditing())return;
   // A new position may arrive before the new model. Retry until applied.
   remoteSpot=true;
   try{
     if(mode==='road'&&currentRoad&&value.pin===roadItem?.sha256&&Number.isInteger(value.index)&&
       value.index>=0&&value.index<currentRoad.sections.length&&['route','cross'].includes(value.profile)){
       if(longitudinal!==(value.profile==='route'))switchProfile(value.profile==='route',true);
       const focus=value.frame==='station';
       if(index!==value.index||focus)setStation(value.index,focus,false);
       if(value.frame==='all')view.fit();
       if(index===value.index&&longitudinal===(value.profile==='route'))spotStamp=r.stamp;
     }
     if(mode==='mine'&&value.pin===session?.revision&&Number.isSafeInteger(value.airway)&&
        model?.segments.some(s=>s.airway_id===value.airway)){
       const key='v'+value.airway;
       if(view.cad?.hidden(key)||view.cad?.locked(key)||view.cad?.excluded(key))return;
       if(value.airway!==selected)selectSegment(value.airway);
       if(selected===value.airway)spotStamp=r.stamp;
     }
   }finally{remoteSpot=false;}
 }
 function navigationChanged(){
   if(!navEnabled||independent||!appReady||applying)return;
   const view=selectedView(),key=JSON.stringify(view);
   if(!view||key===localKey)return;
   localKey=key;forgetSpot();
   pending={view,workspace:home.workspace};
   epoch++;
   clearTimeout(sendTimer);
   sendTimer=setTimeout(publish,30);
 }
 async function publish(){
   if(!pending||independent||sending||!appReady)return;
   if(busy||applying){sendTimer=setTimeout(publish,90);return;}
   const next=pending;
   if(next.workspace!==home.workspace){pending=null;return;}
   sending=true;
   try{
     const r=await call('desk_nav',{view:next.view});
     if(pending===next){pending=null;stamp=r.stamp;}
     navError=false;
   }catch(e){
     warnNavigation(e);
     if(!lines().some(g=>g.name===next.view.project)&&pending===next)pending=null;
   }finally{
     sending=false;
     if(pending)sendTimer=setTimeout(publish,pending===next?1800:20);
   }
 }
 function destination(data,r){
   if(!r?.view)return null;
   const v={...r.view},g=data.projects?.find(x=>x.name===v.project)||data.projects?.find(x=>x.members?.includes(v.project));
   // Versions before grouping saved the physical phase or a single session as a project.
   if(g&&v.project!==g.name){
     if(v.page==='full'&&g.view==='bundle'&&g.sessions.includes(v.item))v.page='mine';
     const type=navType(g,v.page);
     if(!v.item&&['modelStages','reports'].includes(type)&&navItems(g,type).includes(v.project))v.item=v.project;
     v.project=g.name;
   }
   if(!g||v.page!=='about'&&!byId.has(v.page)||g.tabs?.hide?.includes(v.page))return null;
   const type=navType(g,v.page);
   if(v.item&&(!type||!navItems(g,type).includes(v.item)))return null;
   if(v.page==='network'&&v.item&&!data.sessions.some(s=>s.session===v.item&&s.kind==='network'&&!isPhysical(s)))return null;
   return {v,g,type};
 }
 async function follow(data,r,dest){
   draftGuard();
   const {g,v,type}=dest;
   applying=true;
   try{
     home=data;
     use(g.name);
     const key=g.name+':'+type;
     if(type&&v.item){
       if(mode==='full'&&(v.page==='full'||type==='modelStages')&&remembered.get(key)!==v.item)leave();
       remembered.set(key,v.item);
     }
     if(v.page==='network'&&!v.item)featurePage('network');
     else await choose(g.name,v.page);
     forgetSpot();stamp=r.stamp;
     if(mode==='mine')await view.cad?.ready?.();
     applySpot(r);
   }finally{
     localKey=JSON.stringify(selectedView());
     applying=false;
   }
 }
 async function restore(){
   if(!navEnabled||independent)return false;
   epoch++;stamp='';pending=null;forgetSpot();
   try{
     const r=await call('desk_nav'),dest=destination(home,r);
     if(!dest||target)return false;
     await follow(home,r,dest);
     return true;
   }catch(e){warnNavigation(e);return false;}
 }
 function allowFollow(){
   // A picker, hex input or unconfirmed group in the inspector belongs to
   // the local scheme. A page broadcast must not tear it down mid-gesture.
   const editing=document.activeElement;
   if(editing?.id==='chainage'&&kind==='road'&&currentRoad&&editing.value!==station(view.section.chain))return false;
   if(editing?.matches?.('input[type="search"],textarea,[contenteditable="true"]')&&editing.value)return false;
   return navEnabled&&!independent&&idle()&&!refreshing&&!pending&&!target&&!localSpot&&!spotSending&&
     !mover.current()&&!view.meter?.picking?.()&&!view.drag?.size&&profilePointer===null&&
     !Array.from(document.querySelectorAll('[data-cad][data-open="true"]')).some(h=>h.getClientRects().length);
 }
 function setIndependent(enabled){
   if(!navEnabled||independent===enabled||busy||applying)return;
   if(!enabled)draftGuard();
   independent=enabled;forgetSpot();
   clearTimeout(sendTimer);
   epoch++;pending=null;stamp='';localKey=JSON.stringify(selectedView());
   close();channel();
   toast(independent?'本窗口独立浏览。模型保存和软件连接不变。':'已开启页面联动，将跟随工作区最近打开的页面。');
   if(!independent)followLatest();
 }
 async function followLatest(){
   if(reading||applying||sending||!allowFollow())return;
   reading=true;
   const start=epoch;
   const available=()=>start===epoch&&allowFollow();
   try{
     const r=await call('desk_nav');
     if(!r.stamp||!available())return;
     if(r.stamp===stamp){applySpot(r);return;}
     if(JSON.stringify(r.view)===localKey){stamp=r.stamp;applySpot(r);return;}
     const data=await call('home');
     if(!available()||data.workspace!==home.workspace)return;
     const dest=destination(data,r);
     if(!dest){stamp=r.stamp;return;}
     await run('同步工作台页面',()=>follow(data,r,dest));
     navError=false;
   }catch(e){warnNavigation(e);}
   finally{reading=false;}
 }
 function startNavigation(direct){
   if(!navEnabled)return;
   if(direct)navigationChanged();
   else localKey=JSON.stringify(selectedView());
 }
 if(navEnabled){
   setInterval(followLatest,child?1200:850);
   window.addEventListener('focus',followLatest);
   document.addEventListener('visibilitychange',followLatest);
   for(const d of [$('dialog'),$('rt')])d.addEventListener('close',()=>setTimeout(followLatest,50));
 }
 async function scan(){
   if(!idle()||refreshing)return;
   const prior=home,scope=current,sectionName=mode,seq=themeChange;
   refreshing=true;
   try{
     const data=await call('home');
     if(data.workspace_id===home.workspace_id)syncTheme(data,seq);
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
   if(e.key==='Enter'&&e.target.id==='pcName'&&!busy&&!e.isComposing&&e.keyCode!==229&&!e.repeat){e.preventDefault();$('dialog').querySelector('[data-do="pc-create"]')?.click();}
 });
 return {canLocate:()=>MineScene.match(session,pick()),act:actLocal,current:()=>current,built,published,afterOpen,fromReport,observe,initial,choose,whole,updatePicker,bind,filter,restore,startNavigation,
   navEnabled,independent:()=>independent,setIndependent,selectionChanged,
   profile:nav.profile,wind:()=>mode==='mine'&&activeTab()==='network',
   main:()=>['mine','road'].includes(mode),scan,draw,mode:()=>mode};
})();
