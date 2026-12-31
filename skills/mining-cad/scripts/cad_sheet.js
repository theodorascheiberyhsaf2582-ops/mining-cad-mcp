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
    const html='<div id="cadPrint"><div class="cs-view"><div class="cs-toolbar"><strong id="csTitle">A3 图纸</strong>'+
      button('csZoom','放大','framed','aria-pressed="false" aria-controls="csPaper" disabled')+'</div>'+
      '<div id="csPaper" tabindex="0" aria-label="图纸预览"><span id="csLoading">正在核对模型…</span>'+
      '<img id="csImage" alt="A3 图纸预览" hidden draggable="false"></div>'+
      '<div id="csInfo" role="status"></div></div><div class="cs-config">'+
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
    modal('CAD 出图',html,back+dismiss+button('csPublish','导出图纸','primary','disabled'));
    const panel=$('cadPrint'),source=$('csSource'),pages=$('csPage'),book=$('csBook'),dwg=$('csDwg');
    const publish=$('csPublish'),zoom=$('csZoom'),img=$('csImage'),paper=$('csPaper'),retry=$('csRetry');
    const scope=$('csRange'),volume=$('csVolume');
    let current=null,mono=false,zoomed=false;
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
    function zoomTo(value){
      zoomed=value;
      paper.classList.toggle('cs-actual',value);
      zoom.textContent=value?'适合窗口':'放大';
      zoom.setAttribute('aria-pressed',String(value));
      paper.scrollTo(0,0);
    }
    zoom.onclick=()=>zoomTo(!zoomed);
    img.onclick=e=>{
      const r=img.getBoundingClientRect(),x=(e.clientX-r.left)/r.width,y=(e.clientY-r.top)/r.height;
      zoomTo(!zoomed);
      if(zoomed)paper.scrollTo(x*img.clientWidth-paper.clientWidth/2,y*img.clientHeight-paper.clientHeight/2);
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
    function preview(page,reset=false,forceBook=false){
      if(busy||!active())return;
      const row=rows[+source.value];
      if(reset){
        book.checked=dwg.checked=false;
        pages.innerHTML='';pages.disabled=true;
      }
      current=null;publish.disabled=zoom.disabled=true;retry.hidden=true;
      zoomTo(false);
      img.hidden=true;img.removeAttribute('src');
      $('csLoading').hidden=false;$('csLoading').textContent='正在核对模型…';
      $('csTitle').textContent='A3 图纸';$('csInfo').textContent='';
      $('csColor').setAttribute('aria-pressed',String(!mono));
      $('csMono').setAttribute('aria-pressed',String(mono));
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
          formats();publish.disabled=zoom.disabled=false;
        }catch(e){
          if(active()){
            $('csLoading').textContent='无法预览当前图纸';retry.hidden=false;
            retry.onclick=()=>preview(page,false,forceBook);
          }
          throw e;
        }
      });
    }
    source.onchange=()=>{ranges(null);preview(rows[+source.value].page,true);};
    volume.onchange=()=>preview(inSeries()?0:rows[+source.value].page,true,inSeries());
    pages.onchange=()=>preview(+pages.value);
    for(const m of [false,true])$(m?'csMono':'csColor').onclick=()=>{
      if(m===mono||busy)return;
      mono=m;preview(pages.length?+pages.value:rows[+source.value].page);
    };
    publish.onclick=()=>{
      if(!active()||!current||busy)return;
      const args={...current,task:'publish',book:book.checked,dwg:dwg.checked};
      run(args.dwg?'正在生成图纸，并用 AutoCAD 重开核验':'正在复核图纸并写入新目录',async()=>{
        const r=await call('export',args);
        if(!active())return;
        if(!r.ok||r.ticket!==args.ticket||!valid(r.manifest_sha256))throw Error('请检查工作区内的导出记录。');
        const summary=r.pages+' 张 DXF · '+(r.pages>1?'多页':'A3')+' PDF'+(r.dwg_verified?' · DWG 已重开核验':'');
        modal('已导出 CAD 图纸',note(summary,'okbox')+(r.warning?note(r.warning,'warnbox'):'')+
          '<h3>本次导出目录</h3>'+pathRow(r.folder)+'<h3>PDF 图纸</h3>'+pathRow(r.pdf)+
          (r.dwg?'<h3>DWG 文件</h3>'+pathRow(r.dwg):'')+
          (r.csv?'<h3>断面索引</h3>'+pathRow(r.csv):'')+
          '<details class="cs-files"><summary>图纸清单与文件摘要</summary>'+pathRow(r.manifest)+pathRow(r.manifest_sha256)+'</details>',
          back+dismiss+(native?button('csFolder',icon('folder')+'打开目录','primary'):''));
        if(native)$('csFolder').onclick=()=>run('核对导出目录',()=>call('reveal',{target:'cad_output',digest:r.manifest_sha256}));
      });
    };
    preview(rows[0].page,true);
  }
  return {available:g=>!!sources(g).length||!!(home.cad_sheets&&home.workspace_id&&outdatedMap(g)),open:(g,view)=>{
    if(outdatedMap(g))throw Error('道路版本已变化，请刷新项目并重新选择桩号后出图。');
    open(sources(g,view||{}));
  },openReport};
})();
