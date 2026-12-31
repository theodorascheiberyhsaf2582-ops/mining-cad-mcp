// Guarded A3 drawing preview. Export uses the same workspace, revision, view and page.
if(!snapshot)cadSheets=(()=>{
  const types={pit:'采场',mine:'井巷',road:'道路',report:'报告'};
  const valid=pin=>typeof pin==='string'&&/^[0-9a-f]{64}$/.test(pin);
  function outdatedMap(g){
    if(!g||hub?.mode()!=='about')return false;
    const map=$('hpPreview')?.dataset;
    if(!map?.routeName||!g.roads?.includes(map.routeName))return false;
    return !home.roads?.some(r=>r.name===map.routeName&&valid(r.sha256)&&r.sha256===map.routePin);
  }
  function sources(g,view={}){
    const rows=[];
    if(!g||!home.cad_sheets||!home.workspace_id||outdatedMap(g))return rows;
    const add=(source,label,priority=0,page=0)=>rows.push({source,label,priority,page,project:g.name});
    if(g.lesson==='pit'&&g.view==='bundle'&&valid(g.modelStamp)){
      add({type:'pit',name:g.name,pin:g.modelStamp},g.name,3);
    }
    const active=hub?.mode();
    const target=active==='about'?$('hpOpen')?.dataset:null;
    for(const r of home.sessions||[]){
      if(!g.sessions?.includes(r.session)||!valid(r.revision))continue;
      const here=active==='mine'&&session?.session===r.session,quick=g.quick?.session===r.session;
      const shown=target?.workspace===home.workspace_id&&target.id===r.session;
      const airway=here?selected:shown?(target.airway?Number(target.airway):null):quick?g.quick.airway:null;
      const ref={type:'mine',name:r.session,pin:here?session.revision:shown?target.revision:r.revision,airway};
      const version=here?session.no:r.no;
      add(ref,r.session+' · 第 '+version+' 版'+(airway?' · V'+String(airway).padStart(3,'0'):''),
        here?8:shown?7:view.item===r.session?6:quick?4:0,airway?0:1);
    }
    const board=active==='about'?$('hpPreview')?.dataset:null;
    for(const r of home.roads||[]){
      if(!g.roads?.includes(r.name)||!valid(r.sha256))continue;
      const here=active==='road'&&roadItem?.name===r.name;
      const overview=board?.routeName===r.name&&board.routePin===r.sha256;
      const id=here?index:overview?Number(board.stationIndex):0;
      add({type:'road',name:r.name,pin:here?roadItem.sha256:r.sha256,index:id},
        r.name,here?8:overview?7:0,here&&!longitudinal?1:0);
    }
    return rows.sort((a,b)=>b.priority-a.priority);
  }
  const button=(id,text,cls='framed',extra='')=>'<button type="button" id="'+id+'" class="'+cls+'" '+extra+'>'+text+'</button>';
  const dismiss=btn('close','关闭','','framed');
  function showExport(r,back,workspace){
    const rows=[];
    function item(id,label,value,hash=false){
      if(!value)return '';
      rows.push({id,label,value});
      const action=hash?'复制摘要':'复制路径';
      return '<h3 class="row"><span>'+label+'</span>'+
        button(id+'Copy',action,'framed','aria-label="'+label+'，'+action+'"')+'</h3>'+
        '<code class="path" id="'+id+'" tabindex="0" dir="ltr" aria-label="'+label+'">'+esc(value)+'</code>'+
        '<small role="status" id="'+id+'Status"></small>';
    }
    const summary=r.pages+' 张 DXF · '+(r.pages>1?'多页':'A3')+' PDF'+
      (r.dwg_verified?' · DWG 已重开核验':'')+(r.csv?' · CSV 索引':'');
    const hint=native?'打开目录可查看本次全部文件。':'将目录路径粘贴到文件资源管理器地址栏，按 Enter 打开。';
    modal('已导出 CAD 图纸',note(summary,'okbox')+(r.warning?note(r.warning,'warnbox'):'')+
      '<p class="muted">'+hint+'点选路径后也可按 Ctrl+C 复制。</p>'+
      item('csDir','本次导出目录',r.folder)+
      (r.pages>1?'<p class="muted">本册 '+esc(r.pages)+' 张 DXF 分别保存在上方目录，文件名按页码排列。</p>':
        item('csDxfPath','DXF 图纸',r.file))+
      item('csPdfPath','PDF 图纸',r.pdf)+item('csDwgPath','DWG 文件',r.dwg)+item('csCsvPath','断面索引 CSV',r.csv)+
      '<details class="cs-files"><summary>图纸清单与文件摘要</summary>'+
        item('csManifest','图纸清单',r.manifest)+item('csDigest','清单 SHA-256',r.manifest_sha256,true)+'</details>',
      back+dismiss+(native?button('csFolder',icon('folder')+'打开目录','primary'):
        button('csSelectFolder','选中目录路径','primary')));
    let step=0,last;
    function begin(status){
      if(last)last.textContent='';
      last=status;
      return ++step;
    }
    for(const {id,label,value} of rows){
      const field=$(id),status=$(id+'Status');
      const live=()=>!busy&&field.isConnected&&$('dialog').open&&home.workspace_id===workspace;
      function select(){
        if(!live())return;
        begin(status);
        field.focus();
        const selection=window.getSelection();
        selection?.selectAllChildren(field);
        status.textContent=selection?.toString()===value?'已选中，按 Ctrl+C 复制。':'请手动选中文字，按 Ctrl+C 复制。';
      }
      field.onclick=select;
      field.onkeydown=e=>{
        if(e.key==='Enter'||e.key===' '){e.preventDefault();select();}
      };
      $(id+'Copy').onclick=async()=>{
        if(!live())return;
        const attempt=begin(status);
        try{
          await navigator.clipboard.writeText(value);
          if(live()&&attempt===step)status.textContent=label+'已复制。';
        }catch{
          if(live()&&attempt===step)select();
        }
      };
      if(!native&&id==='csDir')$('csSelectFolder').onclick=select;
    }
    // Only the native host may reveal its sealed export. Never send a displayed path.
    if(native)$('csFolder').onclick=()=>run('核对导出目录',()=>call('reveal',{target:'cad_output',digest:r.manifest_sha256}));
  }
  function openReport({name,pin}={}){
    if(!home.cad_sheets||!home.workspace_id||!valid(pin)||typeof name!=='string'||!name.trim())
      throw Error('请从核对后的报告成果页重新打开 CAD 出图。');
    open([{source:{type:'report',name,pin},label:name,project:name,page:0}],true);
  }
  function open(rows,report=false){
    draftGuard();
    if(!rows.length)throw Error('暂无可出图的模型，请重新读取项目。');
    const workspace=home.workspace_id;
    const output=(id,t)=>'<label class="cs-tick"><input type="checkbox" id="'+id+'"><span>'+t+'</span></label>';
    const options=rows.map(({source,label},i)=>option(i,types[source.type]+' · '+label)).join('');
    const back=report?btn('rep-result','返回报告','left','framed'):'';
    const tool=(id,key,text,extra='')=>button(id,icon(key),'cs-tool',
      'aria-controls="csPaper" aria-label="'+text+'" title="'+text+'" disabled '+extra);
    const bar='<div class="cs-toolbar"><strong id="csTitle">A3 图纸</strong>'+
      '<div class="cs-controls"><div id="csPaging" class="cs-set" role="group" aria-label="翻页" hidden>'+
      tool('csPrev','left','上一张（Page Up）')+'<span id="csCount"></span>'+tool('csNext','right','下一张（Page Down）')+'</div>'+
      '<div class="cs-set" role="group" aria-label="预览缩放">'+tool('csMinus','minus','缩小（−）')+
      button('csZoom','100%','cs-tool','aria-pressed="false" aria-controls="csPaper" aria-label="放大预览" title="放大预览" disabled')+
      tool('csPlus','plus','放大（+）')+'</div>'+
      button('csFocus',icon('max')+'看大图','framed','aria-pressed="false" title="展开预览，专注看图" disabled')+'</div></div>';
    const html='<div id="cadPrint"><div class="cs-view">'+bar+
      '<div id="csPaper" tabindex="0" role="region" aria-label="图纸预览" aria-describedby="csReadHelp">'+
      '<span id="csLoading">正在核对模型…</span>'+
      '<img id="csImage" alt="A3 图纸预览" hidden draggable="false"></div>'+
      '<div id="csInfo" role="status"></div><div id="csReadHelp"><div id="csRegions" role="group" aria-label="快速定位" hidden>'+
        '<button type="button" data-region="all">全图</button><button type="button" data-region="main">'+(report?'中部':'主图')+'</button>'+
        '<button type="button" data-region="side">右栏</button><button type="button" data-region="stamp">右下角</button></div>'+
        '<span>拖动平移 · 按 0 还原 · Page Up / Page Down 翻页</span></div></div><div class="cs-config">'+
      field('出图来源','<select id="csSource"'+(rows.length===1?' disabled':'')+'>'+options+'</select>')+
      '<label id="csRange" class="field" hidden><small>出图范围</small><select id="csVolume"></select></label>'+
      field('图纸','<select id="csPage" disabled></select>')+
      '<div class="cs-colors" role="group" aria-label="图纸配色">'+
        button('csColor','彩色','', 'aria-pressed="true"')+button('csMono','灰度','','aria-pressed="false"')+'</div>'+
      '<div class="cs-output"><strong>输出文件</strong><p id="csFormat">可编辑 DXF 和矢量 PDF</p>'+
      output('csBook','整套图纸 <small id="csPages"></small>')+
      output('csDwg','另存 DWG <small>仅当前图</small>')+
      '<div id="csTip">DWG 需本机 AutoCAD 2026 重开核验。</div></div>'+
      '<small class="cs-safe">仅供复核，图纸和清单另存至工作台导出目录。</small>'+
      button('csRetry','重新预览','framed','hidden')+'</div></div>';
    modal('CAD 出图',html,back+dismiss+button('csReturn','返回出图设置','primary','hidden')+button('csPublish','导出图纸','primary','disabled'));
    const panel=$('cadPrint'),source=$('csSource'),pages=$('csPage'),book=$('csBook'),dwg=$('csDwg');
    const publish=$('csPublish'),zoom=$('csZoom'),img=$('csImage'),paper=$('csPaper'),retry=$('csRetry');
    const scope=$('csRange'),volume=$('csVolume');
    let current=null,mono=false;
    const inSeries=()=>!scope.hidden&&volume.value!=='';
    function ranges(info){
      if(!info?.total){scope.hidden=true;volume.innerHTML='';return;}
      const number=rows[+source.value].source.index+1;
      const parts=[option('','路线平面和第 '+number+' 个断面',info.batch==null)];
      for(let i=0;i<info.volumes;i++){
        const first=i*info.size+1,last=Math.min((i+1)*info.size,info.total);
        const detail=info.volumes===1?'共 '+info.total+' 张':(first===last?first:first+'–'+last)+' / '+info.total+' 张';
        parts.push(option(i,'待核断面 · '+detail,info.batch===i));
      }
      volume.innerHTML=parts.join('');scope.hidden=false;
    }
    const active=()=>panel.isConnected&&$('dialog').open&&home.workspace_id===workspace;
    const prev=$('csPrev'),next=$('csNext'),paging=$('csPaging'),minus=$('csMinus'),plus=$('csPlus'),focus=$('csFocus');
    // Ratios are relative to the fitted sheet. They never affect the export scale.
    const steps=[1,1.25,1.6,2,2.5,3.2,4,5,6.4];
    let level=0,drag=null,moved=false,wide=false;
    function controls(){
      const locked=!current;
      prev.disabled=locked||pages.selectedIndex<=0;
      next.disabled=locked||pages.selectedIndex>=pages.length-1;
      paging.hidden=pages.length<2;
      $('csCount').textContent=locked?'…':(pages.selectedIndex+1)+' / '+pages.length;
      minus.disabled=locked||level===0;plus.disabled=locked||level===steps.length-1;
      zoom.disabled=locked;
      zoom.textContent=Math.round(steps[level]*100)+'%';
      zoom.title=level?'还原全图（0）':'点击放大图纸';
      zoom.setAttribute('aria-label','相对全图 '+zoom.textContent+'，'+zoom.title);
      zoom.setAttribute('aria-pressed',String(level!==0));
      focus.disabled=locked&&!wide;
      focus.setAttribute('aria-pressed',String(wide));
      focus.title=wide?'返回出图设置':'展开预览，专注看图';
      focus.innerHTML=icon(wide?'fit':'max')+(wide?'返回':'看大图');
    }
    function anchor(client){
      const r=img.getBoundingClientRect(),box=paper.getBoundingClientRect();
      if(!r.width||!r.height)return null;
      const cx=client?client.clientX:box.left+paper.clientWidth/2;
      const cy=client?client.clientY:box.top+paper.clientHeight/2;
      const clamp=x=>Math.max(0,Math.min(1,x));
      return {u:clamp((cx-r.left)/r.width),v:clamp((cy-r.top)/r.height)};
    }
    function zoomTo(n,at,client){
      level=Math.max(0,Math.min(n,steps.length-1));
      paper.classList.toggle('cs-actual',level!==0);
      paper.style.setProperty('--cs-factor',String(steps[level]));
      controls();
      if(!level||!at){paper.scrollTo(0,0);return;}
      const box=paper.getBoundingClientRect(),r=img.getBoundingClientRect();
      paper.scrollBy(r.left+r.width*at.u-(client?client.clientX:box.left+paper.clientWidth/2),
        r.top+r.height*at.v-(client?client.clientY:box.top+paper.clientHeight/2));
    }
    function changeZoom(delta,client){
      if(!active()||!current||busy)return;
      zoomTo(level+delta,anchor(client),client);
    }
    function toggle(at){
      if(!active()||!current||busy)return;
      zoomTo(level?0:paper.clientWidth<500?5:3,at);
    }
    function frameView(part){
      if(!current||!active())return;
      zoomTo(0);
      if(part==='all')return;
      // Viewport presets only. The checked page and export ticket do not change.
      const r=img.getBoundingClientRect();
      if(!r.width||!r.height)return;
      const height=(paper.clientHeight-14)/r.height,width=(paper.clientWidth-14)/r.width;
      let factor=1,at={u:.406,v:.5};
      if(part==='side'){
        factor=Math.min(4,3.15*width);at={u:.855,v:.34};
      }else if(part==='main'){
        factor=Math.min(4,Math.max(1.6,Math.min(1.55*width,1.35*height)));
      }else if(part==='stamp'){
        factor=Math.min(4,3.6*width);at={u:.87,v:.95};
      }else{
        factor=Math.min(4,Math.max(1,height));
        if(factor<1.19)return;
        if(report)at.u=.5;
      }
      let id=0;
      for(let i=1;i<steps.length;i++)if(Math.abs(factor-steps[i])<Math.abs(factor-steps[id]))id=i;
      zoomTo(id,at);
    }
    function displayWide(value){
      wide=value;panel.classList.toggle('cs-focus',wide);
      publish.hidden=wide;focus.hidden=wide;
      $('csReturn').hidden=!wide;
      $('csRegions').hidden=!wide;
    }
    function expand(){
      if(!active()||busy||!current&&!wide)return;
      const at=level?anchor():null;
      displayWide(!wide);
      if(!level&&wide)frameView('auto');else zoomTo(level,at);
      $('dcontent').scrollTop=0;$('dialog').scrollTop=0;
      paper.focus({preventScroll:true});
    }
    $('csRegions').onclick=e=>{
      const key=e.target.closest('button')?.dataset.region;
      if(wide&&!busy&&key){frameView(key);paper.focus({preventScroll:true});}
    };
    function turn(delta){
      const i=pages.selectedIndex+delta;
      if(busy||!active()||!current||i<0||i>=pages.length)return;
      pages.selectedIndex=i;
      return preview(i,false,false,wide&&inSeries())?.then(()=>{if(active()&&current)paper.focus({preventScroll:true});});
    }
    prev.onclick=()=>turn(-1);next.onclick=()=>turn(1);
    plus.onclick=()=>changeZoom(1);minus.onclick=()=>changeZoom(-1);
    zoom.onclick=()=>toggle(anchor());
    focus.onclick=$('csReturn').onclick=expand;
    img.onclick=e=>{if(!moved)toggle(anchor(e));};
    function stopDrag(){
      if(!drag)return;
      const id=drag.id;drag=null;paper.classList.remove('cs-drag');
      if(img.hasPointerCapture?.(id))img.releasePointerCapture(id);
    }
    img.onpointerdown=e=>{
      if(!e.isPrimary||e.button!==0)return;
      stopDrag();moved=false;
      if(!level||e.pointerType==='touch'||busy)return;
      drag={id:e.pointerId,x:e.clientX,y:e.clientY,left:paper.scrollLeft,top:paper.scrollTop};
      img.setPointerCapture(e.pointerId);
      paper.focus({preventScroll:true});
    };
    img.onpointermove=e=>{
      if(!drag||e.pointerId!==drag.id)return;
      const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
      if(!moved&&Math.hypot(dx,dy)<4)return;
      moved=true;paper.classList.add('cs-drag');paper.scrollTo(drag.left-dx,drag.top-dy);
    };
    img.onpointercancel=img.onpointerup=img.onlostpointercapture=e=>{if(drag?.id===e.pointerId)stopDrag()};
    paper.addEventListener('wheel',e=>{
      if(!e.ctrlKey||busy||!current||!e.deltaY)return;
      e.preventDefault();changeZoom(e.deltaY>0?-1:1,e);
    },{passive:false});
    panel.onkeydown=e=>{
      if(!active()||busy||e.isComposing||e.ctrlKey||e.altKey||e.metaKey||e.defaultPrevented)return;
      if(e.key==='Escape'&&(wide||level)){
        e.preventDefault();e.stopPropagation();if(!e.repeat){if(level)zoomTo(0);else expand();}
        return;
      }
      if(!current||![paper,plus,minus,zoom,prev,next,focus].includes(e.target))return;
      if(e.key==='PageUp'||e.key==='PageDown'){
        e.preventDefault();if(!e.repeat)turn(e.key==='PageUp'?-1:1);
      }else if(['+','=','-','0'].includes(e.key)){
        e.preventDefault();if(e.key==='0')zoomTo(0);else changeZoom(e.key==='-'?-1:1);
      }
    };
    function formats(){
      if(book.checked)dwg.checked=false;
      dwg.disabled=book.checked;
      $('csFormat').textContent=book.checked?(pages.length+' 张 DXF、1 份多页 PDF'):
        dwg.checked?'DXF、PDF 和重开核验后的 DWG':'可编辑 DXF 和矢量 PDF';
      if(inSeries())$('csFormat').textContent+='、1 份 CSV 索引';
      $('csTip').textContent=book.checked?'取消整套输出后，可核验当前图的 DWG。':
        'DWG 需本机 AutoCAD 2026 重开核验。';
      publish.textContent=book.checked?'导出图册':'导出图纸';
    }
    book.onchange=dwg.onchange=formats;
    function preview(page,reset=false,forceBook=false,keepView=false){
      if(busy||!active())return;
      const row=rows[+source.value];
      const last=keepView&&current?{level,at:anchor()}:null;
      stopDrag();moved=false;
      if(reset){
        book.checked=dwg.checked=false;
        pages.innerHTML='';pages.disabled=true;
      }
      current=null;publish.disabled=zoom.disabled=true;retry.hidden=true;
      zoomTo(0);
      img.hidden=true;img.removeAttribute('src');
      $('csLoading').hidden=false;$('csLoading').textContent='正在核对模型…';
      $('csTitle').textContent='A3 图纸';$('csInfo').textContent='';
      $('csColor').setAttribute('aria-pressed',String(!mono));
      $('csMono').setAttribute('aria-pressed',String(mono));
      let ready=null;
      return run('核对来源并生成图纸预览',async()=>{
        try{
          const project=row.project;
          let ref=row.source;
          if(ref.type==='road'&&inSeries())ref={type:'road',name:ref.name,pin:ref.pin,batch:+volume.value};
          const args={kind:'cad_sheet',workspace_id:workspace,source:ref,project,page,mono};
          const r=await call('export',{...args,task:'preview'});
          if(!active())return;
          if(!r.ok||r.page!==page||r.mode!==ref.type||r.mono!==mono||!valid(r.ticket)||
             !r.pages?.[page]||!/^iVBORw0KGgo[A-Za-z0-9+/=]+$/.test(r.preview))
            throw Error('预览数据不完整，请重新读取模型。');
          img.src='data:image/png;base64,'+r.preview;
          await img.decode();
          if(!active())return;
          current={...args,ticket:r.ticket};
          const t=r.pages[page];
          img.alt=t.code+' · '+t.title+'，'+(mono?'灰度':'彩色')+'预览';
          img.hidden=false;$('csLoading').hidden=true;
          $('csTitle').textContent=t.code+'　'+t.title;
          ranges(r.pending_book);
          const details=['A3',r.ratio,r.unit,r.detail];
          if(inSeries()){
            const v=r.pending_book;
            if(v.first!==v.last)details.push('本册 '+v.first+' 至 '+v.last);
          }
          $('csInfo').textContent=details.join('  ·  ');
          pages.innerHTML=r.pages.map((p,i)=>option(i,p.code+' · '+p.title,i===page)).join('');
          pages.disabled=book.parentElement.hidden=r.pages.length===1;
          if(forceBook)book.checked=true;
          if(pages.disabled)book.checked=false;
          $('csPages').textContent='共 '+pages.length+' 张';
          formats();publish.disabled=false;
          ready=current;
        }catch(e){
          if(active()){
            current=null;publish.disabled=true;controls();
            if(wide)displayWide(false);
            $('csLoading').textContent='无法预览当前图纸';retry.hidden=false;
            retry.onclick=()=>preview(page,false,forceBook);
          }
          throw e;
        }
      }).then(()=>{
        // The temporary progress message takes height away from the preview.
        // Restore the viewport only after run() has released the dialog.
        if(!ready||current!==ready||!active())return;
        if(last)zoomTo(last.level,last.at);
        else if(wide&&!keepView)frameView('auto');else controls();
      });
    }
    source.onchange=()=>{ranges(null);preview(rows[+source.value].page,true);};
    volume.onchange=()=>preview(inSeries()?0:rows[+source.value].page,true,inSeries());
    pages.onchange=()=>preview(+pages.value);
    for(const m of [false,true])$(m?'csMono':'csColor').onclick=()=>{
      if(m===mono||busy)return;
      mono=m;preview(pages.length?+pages.value:rows[+source.value].page,false,false,true);
    };
    publish.onclick=()=>{
      if(!active()||!current||busy)return;
      const args={...current,task:'publish',book:book.checked,dwg:dwg.checked};
      run(args.dwg?'正在生成图纸，并用 AutoCAD 重开核验':'正在复核图纸并写入新目录',async()=>{
        const r=await call('export',args);
        if(!active())return;
        if(!r.ok||r.ticket!==args.ticket||!valid(r.manifest_sha256))throw Error('请检查工作区内的导出记录。');
        showExport(r,back,workspace);
      });
    };
    preview(rows[0].page,true);
  }
  return {available:g=>!!sources(g).length||!!(home.cad_sheets&&home.workspace_id&&outdatedMap(g)),open:(g,view)=>{
    if(outdatedMap(g))throw Error('道路版本已变化，请刷新项目并重新选择桩号后出图。');
    open(sources(g,view||{}));
  },openReport};
})();
