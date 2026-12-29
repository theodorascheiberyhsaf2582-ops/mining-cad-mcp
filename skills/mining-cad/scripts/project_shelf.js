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
 // Installed controls are independent of project files. A new model appears unless explicitly hidden.
 const catalogGroups=[
   ['通用',[
     ['m-geology','地质建模','layers','矿岩分层、地形与界线'],
     ['full','全矿模型','cube','联看项目内各模块'],
     ['report','报告建模','doc','报告、建模及复查记录']]],
   ['露天矿山',[
     ['m-pit','采场','cube','境界、台阶及采场模型'],
     ['m-road','道路','road','矿山道路原生图层'],
     ['m-dump','排土场','layers','堆排范围及边坡'],
     ['m-industrial','工业场地','cube','场地及工程布置'],
     ['m-drainage','排水','path','沟渠与排水设施'],
     ['m-reclamation','复垦','layers','复垦范围与地形'],
     ['road','道路三维','road','导入纬地路线及横断面']]],
   ['地下矿山',[
     ['mine','井巷联动','cube','会话、节点与工作副本'],
     ['route','断面改线调坡','pen','图上改线、断面与纵坡'],
     ['quantities','井巷几何量','chart','复查实体及交汇体积'],
     ['network','通风网络','wind','查看风路或补充风网'],
     ['facilities','通风设施','wind','风门、密闭及调节风窗'],
     ['ventsim','Ventsim 复测','sync','初值、任务与回件核对'],
     ['plans','方案对比','layers','版本差异及另建方案'],
     ['history','历史版本','history','查看当前会话发布记录']]]
 ];
 const items=catalogGroups.flatMap(([,rows])=>rows);
 const byId=new Map(items.map(item=>[item[0],item]));
 const labelFor=id=>byId.get('m-'+id)?.[1]||id;
 const occupied=g=>(g.modules||[]).filter(m=>m.count>0);
 const modelOf=(g,k)=>occupied(g).find(m=>'m-'+m.id===k);
 function available(g,key){
   if(key.startsWith('m-'))return g.view==='bundle'&&!!modelOf(g,key);
   if(key==='full')return !!g.view;
   if(key==='report')return !!g.report;
   if(key==='road')return !!g.roads.length;
   return !!g.sessions.length;
 }
 function autoTab(g,key){
   if(!available(g,key))return false;
   if(key==='full')return !occupied(g).length||occupied(g).some(m=>!byId.has('m-'+m.id));
   return key.startsWith('m-')||['mine','road','report'].includes(key);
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
   manager={project:g.name,active:new Set(tabsOf(g).map(([k])=>k))};
   const choice=([k,label,ico,hint])=>{
     const m=modelOf(g,k),text=m?m.count+' 个图层':hint;
     return '<label><input type="checkbox" data-tab-choice="'+k+'"'+(manager.active.has(k)?' checked':'')+'>'+
       '<span><b>'+esc(label)+'</b><small>'+esc(text)+'</small></span></label>';
   };
   modal('项目模块 · '+g.name,'<div id="pcChooser"><p>勾选要在本项目显示的功能。取消勾选只隐藏入口，保留项目文件。</p>'+
     catalogGroups.map(([title,rows])=>'<section><h3>'+esc(title)+'</h3><div>'+rows.map(choice).join('')+'</div></section>').join('')+
     '</div>',cancel+btn('pc-apply','保存选择','check','primary'));
 }
 async function applyTabs(){
   if(!manager||manager.project!==current)throw Error('当前项目已变化，请重新选择。');
   const change={show:[],hide:[]};
   for(const el of $('pcChooser').querySelectorAll('[data-tab-choice]')){
     const k=el.dataset.tabChoice;
     if(manager.active.has(k)!==el.checked)change[el.checked?'show':'hide'].push(k);
   }
   if(change.show.length||change.hide.length)await call('desk_nav',{project:current,tabs:change});
   home=await call('home');
   manager=null;close();
   if(!pick())return choose('');
   if(change.hide.includes(activeTab()))return overview();
   catalog(home);
 }
 function summaryOf(g,k,hint){
   const m=modelOf(g,k);
   if(m)return m.count+' 个图层'+(m.views?.length?'　·　'+m.views.length+' 个视图':'');
   if(k==='full')return g.view?(g.view==='yunxiu'?'井上下工程与通风教学模型':g.view==='overlay'?'按类别查看矿山图层并定位井巷':'查看已生成的全矿模型'):'等待接入模型';
   if(k==='mine'&&g.sessions.length)return g.sessions.join('、');
   if(k==='road'&&g.roads.length)return g.roads.join('、');
   if(k==='report'&&g.report)return '复查已有建模成果';
   return k.startsWith('m-')?'接入'+labelFor(k.slice(2))+'图层':hint;
 }
 function bodyHead(title,ico,detail){
   return '<div class="pc-heading">'+icon(ico)+'<div><h1>'+esc(title)+'</h1><p>'+esc(detail)+'</p></div></div>';
 }
 function rootAt(g){return home.workspace+'\\全矿项目\\'+(g.baseProject||g.name);}
 function overview(){
   const g=pick();if(!g)return;
   enter('about');
   const enabled=tabsOf(g),modules=occupied(g),summary=[];
   if(modules.length)summary.push(modules.length+' 个模型模块',modules.reduce((n,m)=>n+m.count,0)+' 个图层');
   if(g.sessions.length)summary.push(g.sessions.length+' 个井巷会话');
   if(g.roads.length)summary.push(g.roads.length+' 条道路');
   if(g.report)summary.push(g.reportStages?.length?g.reportStages.length+' 轮报告':'已有报告记录');
   if(g.view==='yunxiu')summary.push('教学项目');
   if(g.view==='overlay')summary.push('全矿分层模型');
   const entries=enabled.map(([k,label,ico,hint])=>btn('pc-'+k,
     '<span><strong>'+esc(label)+'</strong><small>'+esc(summaryOf(g,k,hint))+'</small></span>'+icon('right'),
     ico,'pc-card',label,k.startsWith('m-')?'data-module-id="'+k.slice(2)+'"':'')).join('');
   const quick=g.quick&&enabled.some(([k])=>k==='mine')?btn('pc-quick',
     '<span><strong>即时联动 · V'+String(g.quick.airway).padStart(3,'0')+'</strong><small>'+esc(g.quick.session)+'</small></span>'+icon('right'),
     'sync','pc-card pc-quick','定位并打开即时联动'):'';
   const whole=g.view&&modules.length&&!g.tabs?.hide?.includes('full')&&!enabled.some(([k])=>k==='full')?btn('pc-full','全矿联看','layers','framed'):'';
   page.innerHTML='<div class="pc-width">'+bodyHead(g.name,'folder',summary.join('　·　')||'项目概况')+
     (g.moduleError?note(esc(g.moduleError),'warnbox'):'')+
     (entries?'<div class="pc-subhead"><h2>项目模块</h2>'+whole+'</div><div class="pc-cards" id="pcEntries">'+entries+quick+'</div>':
       '<div class="pc-empty"><button class="pc-card framed" data-do="pc-manage">选择项目模块</button>也可以点击项目概况右侧的“＋”。</div>')+
     '<p class="pc-foot">'+icon('folder')+esc(g.created||g.modules||g.view==='bundle'?rootAt(g):home.workspace)+'</p></div>';
 }
 const featureText={
   mine:'从联用会话查看井巷、断面、节点及工作副本。',
   route:'在矩形风网会话中查看断面、编辑节点或调整纵坡。可先预览差异再决定是否生成新版。',
   quantities:'核对所选版本的原生实体、交汇体积和合并体积。请先处理工作副本中未确认的改动。',
   network:'在风网会话中查看风路、节点及风量。报告井巷可从原始断面和补充条件建立风网。',
   facilities:'选择带固定风量的矩形风网会话，进入设施布置及试算。最多支持 250 条非等效矩形风路。',
   ventsim:'需要含 Ventsim 初值、环路及固定风量的风网会话。可核对复测任务和回件，解算需在 Ventsim 中手动完成。',
   plans:'比较同一会话的历史版本，或核对关联方案的差异。先处理工作副本中的待确认项。',
   history:'查看已发布版本及来源，按需核对工作副本。',
   full:'本项目尚无全矿模型。可接入已核验的 3DMine 模型或创建井巷会话。'
 };
 function featurePage(k){
   const g=pick(),item=byId.get(k);if(!g||!item)return;
   const [,label,ico]=item;
   enter('feature',k);
   let body='',detail=featureText[k]||'';
   if(k.startsWith('m-')||k==='full'){
     const folder=k==='m-geology'?'地质':label;
     if(k!=='full')detail='本项目尚无'+label+'图层。将已核验的 3DMine 成果放入对应位置后刷新。';
     const base=rootAt(g)+(k==='full'?'':'\\'+folder);
     body='<div class="pc-source"><h3>原生模型目录</h3>'+pathRow(base+'\\3DMine')+
       '<p>目录内应有 manifest.json 和配套的原生文件。'+(k==='full'?'':('使用已登记的 3DP 时，将模块.json 与对应文件保存在“'+esc(folder)+'”目录。'))+'</p></div>'+
       '<div class="pc-options">'+btn('pc-reload','刷新项目','sync','primary')+
       (k==='m-road'?btn('pc-road','导入纬地道路','road','framed'):'')+
       (k==='full'?btn('pc-build','新建井巷会话','plus','framed'):'')+'</div>';
   }else{
     const wantAir=['network','facilities','ventsim','route'].includes(k)&&g.reportStages?.length;
     const last=remembered.get(current+':sessions')||(wantAir&&home.sessions.find(s=>g.sessions.includes(s.session)&&s.air_variant==='air')?.session);
     body=(g.sessions.length?
       '<div class="pc-source">'+field('本项目井巷会话','<select id="pcSession">'+g.sessions.map(v=>option(v,v,v===last)).join('')+'</select>')+'</div>'+
       '<div class="pc-options">'+btn('pc-run','打开'+label,ico,'primary','打开'+label,'data-feature="'+k+'"')+btn('pc-mine','井巷联动','cube','framed')+'</div>':
       '<div class="pc-source"><h3>本项目尚无井巷会话</h3><p>先从报告建模，或选择已核对的联合建模批次。教学案例会作为独立项目打开。</p></div>'+
       '<div class="pc-options">'+btn('pc-build','新建井巷会话','plus','primary')+btn('pc-report','报告建模','doc','framed')+'</div>');
   }
   page.innerHTML='<div class="pc-width pc-feature">'+bodyHead(g.name+' · '+label,ico,detail)+
     (g.moduleError?note(esc(g.moduleError),'warnbox'):'')+body+'</div>';
 }
 async function runFeature(el){
   const k=el.dataset.feature,id=$('pcSession')?.value,owner=current;
   // Only this explicit button opens a tool. Restoring a tab never replays a dialog or a connection.
   let action='';
   await run('核对井巷会话',async()=>{
     home=await call('home');
     if(current!==owner||!id||!pick()?.sessions.includes(id))throw Error('井巷会话归属已变化，请刷新后重试。');
     await loadSession(id);
     if(current!==owner||session?.session!==id)throw Error('请重新选择当前项目的会话。');
     if(k==='network'&&model.kind!=='report'){view.fit();return;}
     if(k!=='history'&&(session.state!=='clean'||session.pending?.length||latest))throw Error('请先核对本版工作副本中的变动。');
     if(k==='facilities'&&!mayPlace()||k==='ventsim'&&!mayTest()||k==='route'&&model.kind!=='network')
       throw Error('所选会话暂不满足条件。'+featureText[k]);
     action=({route:'routeOpen',quantities:'quantities',network:'air-start',facilities:'facilities',ventsim:'f5-start',plans:'plans',history:'history'})[k];
   });
   if(action&&current===owner&&session?.session===id&&!busy)act({dataset:{do:action}});
 }

 const strata=['矿体','夹石','第四系','地形','等高线','矿界及治理','资源量及地质界线','待核'];
 function category(id,l){
   if(l.group)return l.group;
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
   const rank=name=>strata.includes(name)?strata.indexOf(name):strata.length;
   for(const g of result){
     g.parts=[...g.parts.values()];
     if(g.id==='geology')g.parts.sort((a,b)=>rank(a.name)-rank(b.name));
   }
   return result;
 }
 function modulePanel(groups,styles,focus){
   const layerRow=l=>{
     const raw=l.object?.id||styles[l.layer][0],label=l.label||raw;
     return '<div class="bm-layer"><label title="'+esc(raw)+'"><input type="checkbox" data-layer-id="'+l.layer+'">'+
       '<i style="background:'+styles[l.layer][1]+'"></i><span>'+esc(label)+'</span></label>'+
       '<button type="button" data-layer-only="'+l.layer+'" title="只看图层「'+esc(label)+'」" aria-label="只看图层「'+esc(label)+'」">'+icon('aim')+'</button></div>';
   };
   const head=(type,key,title,id,cls)=>'<div class="bm-header '+cls+'">'+
     '<input type="checkbox" data-'+type+'-toggle="'+key+'" aria-label="显示或隐藏'+title+'">'+
     '<button type="button" data-'+type+'-fold="'+key+'" aria-expanded="true" aria-controls="'+id+'">'+icon('right')+'<strong>'+title+'</strong><span></span></button>'+
     '<button type="button" data-'+type+'-only="'+key+'" title="只看'+title+'" aria-label="只看'+title+'">只看</button></div>';
   return '<aside class="bm-panel"><div class="bm-title"><h3>'+esc(focus?labelFor(focus):'全矿图层')+'</h3><span id="bundleCount" aria-live="polite"></span>'+
     '<button type="button" id="bundleRestore" title="恢复当前模型的默认图层">恢复默认</button></div>'+
     '<div class="bm-search"><input type="search" id="bundleSearch" aria-label="搜索分类或图层" placeholder="搜索分类或图层">'+
     '<button type="button" id="bundleFold">全部展开</button></div>'+
     '<div id="bundleList">'+groups.map(({id,name,parts,views=[]},i)=>{
       const key=esc(id),title=esc(name);
       const choices=views.length?'<div class="bm-views"><select aria-label="'+title+'视图" data-module-view="'+key+'"><option value="" disabled>自选图层</option>'+views.map((v,j)=>'<option value="'+j+'">'+esc(v.name)+'</option>').join('')+'</select></div>':'';
       return '<div class="bm-group" data-module-id="'+key+'">'+(focus?'':head('module',key,title,'bmRows'+i,'bm-parent'))+
         '<div id="bmRows'+i+'">'+choices+parts.map((part,j)=>{
           const ref='bmPart'+i+'_'+j;
           return '<section class="bm-part" data-category="'+esc(part.name)+'">'+head('category',ref,esc(part.name),ref,'bm-child')+
             '<div id="'+ref+'">'+part.rows.map(layerRow).join('')+'</div></section>';
         }).join('')+'</div></div>';
     }).join('')+'<p id="bundleNoMatch" hidden>没有匹配的分类或图层</p></div>';
 }
 function bindModules(groups,layers,focus){
   const list=$('bundleList'),search=$('bundleSearch'),defaults=l=>l.visible!==false;
   const controls=new Map([...list.querySelectorAll('[data-layer-id]')].map(x=>[x.dataset.layerId,x]));
   const shown=l=>generic.layers[l.layer],all=$('bundleFold');
   const branches=[];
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
     g.toggle.onchange=()=>show(g.rows,l=>g.toggle.checked&&(!isModule||!g.rows.some(defaults)||defaults(l)));
     g.only.onclick=()=>{
       if(!search.value.trim())g.expanded=true;
       expand(g,true);
       show(layers,l=>g.rows.includes(l)&&(!isModule||!g.rows.some(defaults)||defaults(l)));
       foldLabel();
     };
   }
   for(const [i,g] of groups.entries()){
     link(g,list.children[i],'module',true);
     const parts=g.root.querySelectorAll('.bm-part');
     for(const [j,p] of g.parts.entries())
       link(p,parts[j],'category',g.parts.length===1||!!focus&&j<(innerHeight>=870&&innerWidth>600?2:1));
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
     for(const g of branches){
       const n=g.rows.filter(shown).length;
       g.toggle.checked=n>0;g.toggle.indeterminate=n>0&&n<g.rows.length;
       g.toggle.title=n?'隐藏'+g.name:'显示'+g.name;
       g.fold.querySelector('span').textContent=n+'/'+g.rows.length;
     }
     if(!generic.chosen)$('bundleDetails').textContent=active.length?'单击模型查看图层及标高':'图层已全部隐藏，可勾选图层或恢复默认';
   }
   function show(rows,visible){
     for(const l of rows){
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
     const q=search.value.trim().toLowerCase(),contains=t=>String(t||'').toLowerCase().includes(q);
     for(const g of groups){
       const match=contains(g.name)||contains(labelFor(g.id));
       for(const p of g.parts){
         const hit=match||contains(p.name);
         let found=false;
         for(const l of p.rows){
           const ok=hit||contains(l.label)||contains(l.object?.id);
           controls.get(l.layer).closest('.bm-layer').hidden=!ok;
           if(ok)found=true;
         }
         p.root.hidden=!found;
         expand(p,q?true:p.expanded);
       }
       g.root.hidden=g.parts.every(p=>p.root.hidden);
       expand(g,q?true:g.expanded);
     }
     $('bundleNoMatch').hidden=groups.some(g=>!g.root.hidden);
     list.scrollTop=0;foldLabel();
   }
   search.oninput=filterList;
   $('bundleRestore').onclick=()=>{search.value='';for(const g of groups)g.expanded=true;filterList();show(layers,defaults);};
   filterList();show(layers,defaults);
 }

 function stageOf(g){
   const saved=remembered.get(g.name+':modelStages');
   return g.modelStages?.includes(saved)?saved:g.modelStages?.[0]||g.name;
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
   const data=await call('project_model',{project:stageOf(g),session:g.view==='session'?(g.sessions.includes(id)?id:g.sessions[0]):null,...(focusModule?{module:focusModule}:{})});
   const styles=Object.create(null);
   const colors=['#71dbc8','#e5aa69','#84bef6','#bf98dd','#8eb792','#fdc086','#88b6c3'];
   const layers=data.layers.map((l,i)=>{
      const k='L'+i;styles[k]=[l.layer,/^#[0-9a-f]{6}$/i.test(l.color)?l.color:colors[i%colors.length]];
      return {...l,layer:k};
   });
   clearModel();panel.hidden=false;
   const modules=data.modules||g.modules||[];
   const groups=g.view==='bundle'&&(modules.length||layers.some(l=>l.module))?bundleGroups(modules,layers):null;
   const title=g.modelStages?.length>1?
     '<label class="pc-model-stage">模型阶段<select id="pcModelStage" aria-label="选择模型阶段">'+
       g.modelStages.map(n=>option(n,n,n===stageOf(g))).join('')+'</select></label>':
     '<b>'+esc(focusModule?g.name+' · '+labelFor(focusModule):data.version)+'</b>';
   panel.innerHTML=(groups?modulePanel(groups,styles,focusModule):'<aside><h3>全矿图层 · '+layers.length+'</h3><input id="bundleSearch" aria-label="筛选图层" placeholder="搜索图层">'+
   '<div id="bundleList">'+layers.map(l=>'<label><input type="checkbox" checked data-layer-id="'+l.layer+'"><i style="background:'+styles[l.layer][1]+'"></i><span>'+esc(l.object.id)+'</span></label>').join('')+
   '</div>')+'<div id="bundleStats">'+(data.points?data.points+' 个点　':'')+data.lines+' 条线　'+data.meshes+' 个网体</div></aside><div id="bundleCanvas" tabindex="0"><div id="bundleV"></div>'+
   '<div class="bundleTop">'+title+'<span>'+(focusModule?btn('pc-full','全矿联看','','bm-whole'):'')+'<button data-report-angle="iso">轴测</button><button data-report-angle="top">俯视</button><button data-report-angle="side">正视</button><button data-report-angle="east">侧视</button><button id="bundleFit">全图</button></span></div>'+
   '<span id="reportScale"></span><div id="bundleDetails">单击模型查看图层及标高</div></div>';
   generic=new MineReportView($('bundleV'),{...data,layers},item=>{
      $('bundleDetails').textContent=item?item.meta.id+'　标高 '+item.world.lo[2].toFixed(2)+' ～ '+item.world.hi[2].toFixed(2)+' m':'单击模型查看图层及标高';
   },styles);
   if(groups){
     // Offset mesh depth only for display. Contours and outlines keep surveyed coordinates.
     for(const o of generic.objects||[])if(o.isMesh&&o.material){
       o.material.polygonOffset=true;o.material.polygonOffsetFactor=1;o.material.polygonOffsetUnits=1;
     }
     bindModules(groups,layers,focusModule)
   }
   else{
     panel.querySelectorAll('[data-layer-id]').forEach(x=>x.onchange=()=>generic.toggle(x.dataset.layerId,x.checked));
     $('bundleSearch').oninput=e=>panel.querySelectorAll('#bundleList label').forEach(x=>x.hidden=!x.textContent.toLowerCase().includes(e.target.value.toLowerCase()));
   }
   panel.querySelectorAll('[data-report-angle]').forEach(x=>x.onclick=()=>generic.orientation(x.dataset.reportAngle));
   $('bundleFit').onclick=()=>generic.fit();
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
   const tool=([k,t,i])=>btn('pc-'+k,t,i,activeTab()===k?'chosen':'',t,'aria-pressed="'+(activeTab()===k)+'"'+
     (k.startsWith('m-')?' data-module-id="'+k.slice(2)+'"':''));
   const old=tools.querySelector('.pc-tabs')?.scrollLeft||0;
   tools.innerHTML=tool(['about','项目概况','folder'])+'<div class="pc-tabs">'+tabsOf(g).map(tool).join('')+'</div>'+
     btn('pc-manage','＋','','pc-plus','添加或隐藏项目模块','aria-label="添加或隐藏项目模块" aria-haspopup="dialog"')+
     '<div class="spacer"></div><span class="pc-note">'+(home.monitored?'监听中 · '+esc(home.monitored):g.view==='yunxiu'?'教学项目':g.view==='overlay'?'全矿图层 · 空间核对':'本机项目')+'</span>';
   const strip=tools.querySelector('.pc-tabs'),chosen=strip.querySelector('.chosen');
   strip.scrollLeft=old;
   if(chosen&&(chosen.offsetLeft<old||chosen.offsetLeft+chosen.offsetWidth>old+strip.clientWidth))
     strip.scrollLeft=chosen.offsetLeft-(strip.clientWidth-chosen.offsetWidth)/2;
   strip.onwheel=e=>{
     if(strip.scrollWidth<=strip.clientWidth||Math.abs(e.deltaX)>Math.abs(e.deltaY))return;
     e.preventDefault();strip.scrollLeft+=e.deltaY;
   };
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
 function enter(next,sub=''){
   subpage=sub;mode=next;app.dataset.section=mode;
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
   if(workspace!==home.workspace){workspace=home.workspace;current='';remembered.clear();}
   if(current!==name){current=name;mode='';subpage='';leave();reset();}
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

 function stageList(g){
   if(!g.reportStages?.length)return '';
   const rows=g.reportStages.map((s,i)=>{
     const attr='data-stage="'+i+'"';
     const model=s.model&&!g.tabs?.hide?.includes('full')?btn('pc-view-stage','打开模型','cube','framed','打开'+s.name+'模型',attr):'';
     return '<div class="pc-stage"><strong>'+esc(s.name)+'</strong><div>'+
       btn('pc-review-stage','复查报告','doc','framed','复查'+s.name,attr)+
       (model||(s.model?'':'<small>待补资料</small>'))+'</div></div>';
   }).join('');
   return '<section class="pc-stage-list"><h2>报告与模型阶段</h2>'+rows+'</section>';
 }
 async function reviewStage(el){
   const owner=current,stage=pick()?.reportStages?.[Number(el.dataset.stage)];
   home=await call('home');
   if(!stage||current!==owner||!pick()?.reportStages?.some(s=>s.key===stage.key&&s.name===stage.name))
     throw Error('报告记录已更新，请刷新后重试。');
   await studies.showRecord(stage.key);
 }
 async function quickFollow(){
   const owner=current,q=pick()?.quick;
   draftGuard();
   home=await call('home');
   const fresh=pick()?.quick;
   if(!q||current!==owner||q.session!==fresh?.session||q.airway!==fresh.airway)
     throw Error('会话归属已变化，请刷新后重试。');
   await loadSession(q.session);
   if(current!==owner||session?.session!==q.session||!mayFollow()||MineLive.message(session)||
       !model.segments.some(s=>s.airway_id===q.airway))throw Error('请核对风路编号、版本和待处理的保存。');
   selectSegment(q.airway);view.focus();
   await realtime.open(session,q.airway,null,false);
 }
 function reportPage(){
    const g=pick();if(!g)return;
    enter('report');
    page.innerHTML='<div class="pc-width"><div class="pc-heading">'+icon('doc')+'<div><h1>'+esc(g.name)+' · 报告建模</h1>'+
      '<p>选择地质报告、井巷断面和配套资料，核对输入后生成成果。</p></div></div>'+stageList(g)+'<div class="pc-cards">'+
      (g.report&&!g.reportStages?.length?btn('pc-review','<span><strong>复查已有成果</strong><small>模型、原始资料与核对事项</small></span>','cube','pc-card','复查已有成果'):'')+
      btn('rep-blank','<span><strong>从报告建模</strong><small>选择 Word 及工程配套文件</small></span>','doc','pc-card','从报告建模')+
      btn('rep-home','<span><strong>报告记录与工具</strong><small>查看本项目记录或按名称复查项目</small></span>','history','pc-card','报告记录与工具')+
      '</div></div>';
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
         if(!MineScene.match(data,g)||hit?.axis_layer!=='AX_'+key||hit.segment!==n)throw Error('井巷会话已改变，请先核对版本。');
         showState(data);selectSegment(id);view.focus();
       })});
     }
   }catch(e){overview();throw e;}
 }
 async function section(next,axis=null){
   const g=pick();if(!g)return;
   if(next==='about'||!byId.has(next))return overview();
   if(next.startsWith('m-'))return available(g,next)?whole(null,null,next.slice(2)):featurePage(next);
   if(!['full','mine','road','report'].includes(next))return featurePage(next);
   if(next==='full')return whole(null,axis);
   if(next==='report'){
     return reportPage();
   }
   if(next==='mine'){
     if(!g.sessions.length)return featurePage('mine');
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
   // Projects with several modules open on their catalog. An explicit saved page still wins.
   const next=prefer||(g.modules?.length||g.members||g.quick?'about':g.view&&autoTab(g,'full')?'full':g.sessions.length?'mine':g.roads.length?'road':'about');
   if(!prefer&&g.tabs?.hide?.includes(next))return overview();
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
 const actions={
   'pc-manage':manage,
   'pc-quick':()=>run('打开即时联动',quickFollow),
   'pc-review-stage':el=>run('复查阶段报告',()=>reviewStage(el)),
   'pc-view-stage':el=>run('打开阶段模型',()=>openStage(pick()?.reportStages?.[Number(el.dataset.stage)]?.name)),
   'pc-apply':()=>run('保存项目模块',applyTabs),
   'pc-run':el=>runFeature(el).catch(fail),
   'pc-review':()=>run('读取项目报告',()=>studies.showProject({project:current})),
   'pc-new':()=>{
      modal('新建项目',field('项目名称',txt('pcName','例如 青山磷矿',80))+note('建好后点击“＋”，按需选择地质、露天或地下矿山模块。'),cancel+btn('pc-create','创建项目','plus','primary'));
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
     return JSON.stringify([g.view,g.manifest_sha256,g.modelStamp,g.modules,g.reportStages,linked]);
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
 const idle=()=>appReady&&!busy&&!draft&&!polling&&!document.hidden&&!$('dialog').open&&!$('rt').open;
 // Share only the project and page. Do not replay edits, camera movements,
 // modal requests, native connections or file-monitor controls.
 const navEnabled=!document.documentElement.hasAttribute('data-self-test');
 let stamp='',localKey='',pending=null,epoch=0,reading=false,sending=false,applying=false;
 let navError=false,sendTimer;
 function navType(g,page){
   if(page==='road')return 'roads';
   if(page==='mine'||(page==='full'&&g.view==='session'))return 'sessions';
   if(g.modelStages?.length&&(page==='full'||page.startsWith('m-')))return 'modelStages';
   return '';
 }
 function selectedView(){
   const g=pick();
   if(!g||!mode)return null;
   const page=activeTab();
   const type=navType(g,page);
   const prev=remembered.get(current+':'+type);
   const item=type?(g[type].includes(prev)?prev:g[type][0]||''):'';
   return {project:current,page,item};
 }
 function warnNavigation(e){
   if(!navError)toast('页面暂未同步，将自动重试。'+e.message,true);
   navError=true;
 }
 function navigationChanged(){
   if(!navEnabled||!appReady||applying)return;
   const view=selectedView(),key=JSON.stringify(view);
   if(!view||key===localKey)return;
   localKey=key;
   pending={view,workspace:home.workspace};
   epoch++;
   clearTimeout(sendTimer);
   sendTimer=setTimeout(publish,30);
 }
 async function publish(){
   if(!pending||sending||!appReady)return;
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
     if(!v.item&&navType(g,v.page)==='modelStages'&&g.modelStages.includes(v.project))v.item=v.project;
     v.project=g.name;
   }
   if(!g||v.page!=='about'&&!byId.has(v.page)||g.tabs?.hide?.includes(v.page))return null;
   const type=navType(g,v.page);
   if(v.item&&(!type||!g[type].includes(v.item)))return null;
   return {v,g,type};
 }
 async function follow(data,r,dest){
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
     await choose(g.name,v.page);
     stamp=r.stamp;
   }finally{
     localKey=JSON.stringify(selectedView());
     applying=false;
   }
 }
 async function restore(){
   if(!navEnabled)return false;
   epoch++;stamp='';pending=null;
   try{
     const r=await call('desk_nav'),dest=destination(home,r);
     if(!dest||target)return false;
     await follow(home,r,dest);
     return true;
   }catch(e){warnNavigation(e);return false;}
 }
 async function followLatest(){
   if(!navEnabled||reading||applying||pending||sending||!idle()||refreshing)return;
   reading=true;
   const start=epoch;
   const available=()=>idle()&&!refreshing&&!pending&&start===epoch&&!target;
   try{
     const r=await call('desk_nav');
     if(!r.stamp||r.stamp===stamp||!available())return;
     if(JSON.stringify(r.view)===localKey){stamp=r.stamp;return;}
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
 return {canLocate:()=>MineScene.match(session,pick()),act:actLocal,current:()=>current,observe,initial,choose,whole,updatePicker,bind,filter,restore,startNavigation,
   main:()=>['mine','road'].includes(mode),scan,draw,mode:()=>mode};
})();
