// Guarded A3 drawing preview. Export uses the same workspace, revision, view and page.
if(!snapshot)cadSheets=(()=>{
  const styleMemory=new Map();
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
      if(home.cad_vent&&r.kind==='network'&&!['physical','solid'].includes(r.air_variant)&&r.example!=='yunxiu_physical')
        add({...ref,vent:true},r.session+' · 第 '+version+' 版'+(airway?' · V'+String(airway).padStart(3,'0'):''),
          here&&view.page==='network'?10:here?5:-1,0);
    }
    const board=active==='about'?$('hpPreview')?.dataset:null;
    for(const r of home.roads||[]){
      if(!g.roads?.includes(r.name)||!valid(r.sha256))continue;
      const here=active==='road'&&roadItem?.name===r.name;
      const overview=board?.routeName===r.name&&board.routePin===r.sha256;
      const id=here?index:overview?Number(board.stationIndex):0;
      add({type:'road',name:r.name,pin:here?roadItem.sha256:r.sha256,index:id},
        r.name,here?8:overview?7:0,here?(longitudinal?(home.cad_profiles?2:0):1):0);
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
      (r.dwg_verified?' · DWG 已重开核验':'')+(r.csv?' · CSV 索引':'')+(r.zip?' · ZIP':'');
    const hint=native?'打开目录可查看本次全部文件。':'将目录路径粘贴到文件资源管理器地址栏，按 Enter 打开。';
    const link=r.inspector;
    const offered=link?.sha256==='67a139cc7fe2086316436667610753dec56cf91cdb2b5772bff1babfe99a8bf4'&&
      typeof link.path==='string'&&/(?:^|[\\/])(?:cad_review|mining-cad-inspector-zip)\.html$/.test(link.path)&&
      !/[\r\n\0]/.test(link.path)&&!/^[a-z][\w+.-]+:/i.test(link.path);
    const review=r.review_oversize?note('超出离线复核容量。可直接查看 PDF 或 DXF。多页时可分册，单张过大时请缩小出图范围。','warnbox'):
      !offered?(home.cad_vectors?note('未找到配套复核工具，请核对安装文件。图纸可正常使用。','warnbox'):''):
      '<section class="cs-review"><div class="row"><strong>离线复核</strong>'+
        (native?button('csOpenReview','打开复核工具'):'<small>用浏览器打开工具</small>')+'</div>'+
        '<p>'+(native?'打开工具后，':'把下方工具路径粘贴到浏览器地址栏，按 Enter 打开。')+
        '拖入本次出图文件夹、整套文件或一个图册 ZIP。按 R 导入记录，按 D 叠图比对。</p>'+
        (native?'<details><summary>查看工具路径</summary>':'')+
        item('csInspector','复核工具',link.path)+(native?'</details>':'')+'</section>';
    modal('已导出 CAD 图纸',note(summary,'okbox')+(r.warning?note(r.warning,'warnbox'):'')+
      '<p class="muted">'+hint+'点选路径后也可按 Ctrl+C 复制。</p>'+
      (r.zip_warning?note(r.zip_warning,'warnbox'):'')+
      item('csZipPath','离线复核 ZIP',r.zip)+item('csDir',r.zip?'图纸文件夹':'本次导出目录',r.folder)+review+
      (r.pages>1?'<p class="muted">本册 '+esc(r.pages)+' 张 DXF 分别保存在上方目录，文件名按页码排列。</p>':
        item('csDxfPath','DXF 图纸',r.file))+
      item('csPdfPath','PDF 图纸',r.pdf)+item('csDwgPath','DWG 文件',r.dwg)+item('csCsvPath','断面索引 CSV',r.csv)+
      '<details class="cs-files"><summary>图纸清单与文件摘要</summary>'+
        item('csManifest','图纸清单',r.manifest)+item('csDigest','清单 SHA-256',r.manifest_sha256,true)+
        item('csZipDigest','ZIP SHA-256',r.zip_sha256,true)+'</details>',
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
    if(native&&offered&&!r.review_oversize){
      const launch=$('csOpenReview');
      launch.onclick=()=>{
        if(!busy&&launch.isConnected&&$('dialog').open&&home.workspace_id===workspace)
          return run('核对并打开离线复核工具',()=>call('reveal',{target:'cad_inspector',digest:r.manifest_sha256}));
      };
    }
    // Only the native host may reveal its sealed export. Never send a displayed path.
    if(native)$('csFolder').onclick=()=>run('核对导出目录',()=>call('reveal',{target:'cad_output',digest:r.manifest_sha256}));
  }
  // Render only the passive A3 format as an image. Never insert source SVG in the page.
  function imageUrl(v){
    const svg=v?.svg;
    if(v?.format!=='cad-preview/1'||typeof svg!=='string'||svg.length>2097152||
       !svg.startsWith('<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 420 297" ')||
       !svg.endsWith('</svg>')||/<(?!svg |\/svg>|text |\/text>|path |circle |rect )/.test(svg)||
       /<[^<>]*(?:\s(?:on[\w-]+|[\w:-]*href|style)\s*=|url\s*\()/i.test(svg))return null;
    try{return 'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg);}catch{return null;}
  }
  const layers={
    VENT_FOCUS:'当前风路',VENT_AXIS:'风路轴线',
    PIT_SEC_TERRAIN:'地形剖线',PIT_SEC_SLOPE:'台阶坡面',PIT_SEC_BENCH:'台阶平台',
    PIT_SEC_ROAD:'路基剖线',PIT_SEC_FLOOR:'坑底',
    BENCH_CREST:'坡顶',BENCH_TOE:'坡脚',PIT_RIM:'采场境界',ROAD_AXIS:'道路中线',
    ROAD_EDGE:'道路边缘',SURFACE_LIMIT:'地表边界',CONTOUR:'等高线',PLANT_YARD:'工业场地',
    MINERAL_BAND:'矿化带',TURNING_PAD:'回车场',BUILDING:'建筑',CONVEYOR:'输送廊',
    SILO:'料仓',STOCKPILE:'堆场',LEVEL_AXIS:'平巷轴线',RAMP_AXIS:'斜巷轴线',
    FOCUS_AXIS:'当前轴线',DRIFT_BOUNDARY:'巷道轮廓',FOCUS_BOUNDARY:'当前轮廓',SECTION_PROFILE:'断面轮廓',
    TERRAIN_20M:'地形线',ALIGNMENT:'路线中线',PAVEMENT_EDGE:'路面边缘',DESIGN_LINE:'设计线',
    EXISTING_GROUND:'地面线',FOCUS_NODE:'当前巷段节点',JUNCTION:'井巷节点',VERTICAL:'立井',
    SECTION_POINT:'断面顶点',SECTION_ORIGIN:'断面原点',SELECTED:'当前桩号',OPEN_END:'待核端点',
    DESIGN_VERTEX:'设计顶点',CENTER:'中桩',ENDPOINT:'端点',GAP_POINT:'待核点'
  };
  function calibration(data,t,ratio){
    const {box,axes,world,snap}=data||{};
    const tuple=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(Number.isFinite);
    const expected=t.code==='OP-02'?'E,Z':t.code==='UG-03'?'U,V':/^RD-02(?:-\d{4,8})?$/.test(t.code)?'偏距,高程':
      /^(?:OP-01|UG-01|UG-02|UG-04|RD-01)$/.test(t.code)?'E,N':'';
    const scale=/^1\s*:\s*([0-9]+(?:\.[0-9]+)?)$/.exec(ratio);
    if(!expected||!Array.isArray(axes)||axes.length!==2||!axes.every(a=>typeof a==='string')||
       axes.join(',')!==expected||!tuple(box,4)||!tuple(world,3)||!(world[2]>0&&world[2]<1e7)||
       !scale||Math.abs(+scale[1]-world[2]*1000)>1e-7||!Array.isArray(snap))return null;
    const [l,top,r,b]=box,[ox,oy,u]=world;
    if(!(0<=l&&l<r&&r<=420&&0<=top&&top<b&&b<=297))return null;
    const inside=(x,y)=>x>=l&&x<=r&&y>=top&&y<=b;
    const points=[],seen=new Set();
    let count=0;
    for(const row of snap){
      if(!Array.isArray(row?.points)||typeof row.layer!=='string'||!Object.hasOwn(layers,row.layer))return null;
      if((t.code==='OP-02')!==row.layer.startsWith('PIT_SEC_'))return null;
      if((t.code==='UG-04')!==row.layer.startsWith('VENT_'))return null;
      for(const pt of row.points){
        if(++count>25000||!tuple(pt,2)||!inside(...pt))return null;
        const key=pt.join(',');
        if(seen.has(key))continue;
        seen.add(key);
        const [x,y]=pt;
        points.push({x,y,layer:row.layer,i:points.length});
      }
    }
    if(points.length<2)return null;
    return {points,axes,ox,oy,u,inside,plane:t.code==='OP-02'?'剖面':axes[0]==='E'?'平面投影':'断面'};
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
    const options=rows.map(({source,label},i)=>option(i,(source.vent?'通风图':types[source.type])+' · '+label)).join('');
    const back=report?btn('rep-result','返回报告','left','framed'):'';
    const tool=(id,key,text,extra='')=>button(id,icon(key),'cs-tool',
      'aria-controls="csPaper" aria-label="'+text+'" title="'+text+'" disabled '+extra);
    const bar='<div class="cs-toolbar"><strong id="csTitle">A3 图纸</strong>'+
      '<div class="cs-controls"><div id="csPaging" class="cs-set" role="group" aria-label="翻页" hidden>'+
      tool('csPrev','left','上一张（Page Up）')+'<span id="csCount"></span>'+tool('csNext','right','下一张（Page Down）')+'</div>'+
      '<div class="cs-set" role="group" aria-label="预览缩放">'+tool('csMinus','minus','缩小（−）')+
      button('csZoom','100%','cs-tool','aria-pressed="false" aria-controls="csPaper" aria-label="放大预览" title="放大预览" disabled')+
      tool('csPlus','plus','放大（+）')+'</div>'+
      button('csMeasure','量距','framed','aria-controls="csPaper" aria-pressed="false" title="主图两点量距（M）" hidden')+
      (home.cad_styles?button('csStylePick','点选样式','framed','aria-controls="csPaper csAppearance" aria-pressed="false" title="点图定位可编辑的样式（P）" hidden'):'')+
      button('csFocus',icon('max')+'看大图','framed','aria-pressed="false" title="展开预览，专注看图" disabled')+'</div></div>';
    const html='<div id="cadPrint"><div class="cs-view">'+bar+
      '<div id="csPaper" tabindex="0" role="region" aria-label="图纸预览" aria-describedby="csReadHelp">'+
      '<span id="csLoading">正在核对模型…</span>'+
      '<img id="csImage" alt="A3 图纸预览" hidden draggable="false">'+
      '<svg id="csMeasureInk" viewBox="0 0 420 297" aria-hidden="true" hidden>'+
        '<line id="csRulerHalo"/><line id="csRulerLine"/><circle id="csPickA"/><circle id="csPickB"/><circle id="csPickHover"/>'+
      '</svg>'+
      (home.cad_styles?'<svg id="csStyleInk" viewBox="0 0 420 297" aria-hidden="true" hidden><path id="csStyleHalo"/><path id="csStylePath"/></svg>':'')+
      '</div><div id="csInfo" role="status"></div>'+
      (home.cad_styles?'<div id="csStyleBar" hidden><span id="csStyleTitle" role="status"></span>'+
        button('csStyleNext','换一项','framed','title="选取相邻的图元（N）" hidden')+
        (home.cad_check?button('csAsk','AI 提问','framed','title="查看选中样式的提问内容，不会自动发送" hidden'):'')+
        button('csStyleEdit','编辑','framed','title="定位样式设置（Enter）" hidden')+'</div>':'')+
      '<div id="csMeterBar" hidden><span id="csPicked"></span>'+
        button('csNearby','换邻点','framed','title="切换到邻近模型点（N）" disabled')+
        button('csUndo','撤销','framed','title="撤销上一个点（Backspace）" disabled')+
        button('csCopyLength','复制','framed','aria-label="复制量距结果" title="复制当前距离和两轴差值" hidden')+'</div>'+
      '<div id="csReadHelp"><div id="csRegions" role="group" aria-label="快速定位" hidden>'+
        '<button type="button" data-region="all">全图</button><button type="button" data-region="main">'+(report?'中部':'主图')+'</button>'+
        '<button type="button" data-region="side">右栏</button><button type="button" data-region="stamp">右下角</button></div>'+
        '<span>拖动平移 · 按 0 还原 · Page Up / Page Down 翻页</span>'+
        '<span class="cs-meter-help">← → 选点 · Enter 确认 · N 换邻点 · 再选重测 · Esc 退出</span></div></div><div class="cs-config">'+
      field('出图来源','<select id="csSource"'+(rows.length===1?' disabled':'')+'>'+options+'</select>')+
      '<label id="csRange" class="field" hidden><small>出图范围</small><select id="csVolume"></select></label>'+
      '<section id="csRoadStep" aria-label="联查横断面" hidden>'+
        '<strong id="csRoadAt"></strong><small id="csRoadWhere"></small>'+
        button('csRoadThis','','framed','hidden')+
        button('csRoadBack','','framed','hidden')+
        button('csRoadAhead','','framed','hidden')+
        button('csRoadOrigin','','framed','hidden')+'</section>'+
      field('图纸','<select id="csPage" disabled></select>')+
      '<div class="cs-colors" role="group" aria-label="图纸配色">'+
        button('csColor','彩色','', 'aria-pressed="true"')+button('csMono','灰度','','aria-pressed="false"')+'</div>'+
      (home.cad_styles?'<section id="csAppearance" aria-label="出图样式" hidden></section>':'')+
      (home.cad_trial?button('csTrialUndo','还原试用前样式','framed','hidden title="还原本次试用，换图或重新预览后结束"'):'')+
      (home.cad_styles?'<section id="csReview" aria-label="出图核对" hidden></section>':'')+
      '<div class="cs-output" id="csOutput"><strong>输出文件</strong><p id="csFormat">可编辑 DXF 和矢量 PDF</p>'+
      output('csBook','整套图纸 <small id="csPages"></small>')+
      output('csDwg','另存 DWG <small>仅当前图</small>')+
      (home.cad_zip?output('csZip','同时打包 ZIP <small>含图纸和清单</small>'):'')+
      '<div id="csTip">DWG 需本机 AutoCAD 2026 重开核验。</div></div>'+
      '<small class="cs-safe">仅供复核，图纸和清单另存至工作台导出目录。</small>'+
      button('csRetry','重新预览','framed','hidden')+'</div></div>';
    modal('CAD 出图',html,back+dismiss+button('csJump','输出选项','framed','aria-controls="csOutput"')+button('csReturn','返回出图设置','primary','hidden')+button('csPublish','导出图纸','primary','disabled'));
    const panel=$('cadPrint'),source=$('csSource'),pages=$('csPage'),book=$('csBook'),dwg=$('csDwg');
    const publish=$('csPublish'),zoom=$('csZoom'),img=$('csImage'),paper=$('csPaper'),retry=$('csRetry');
    const scope=$('csRange'),volume=$('csVolume'),zip=home.cad_zip?$('csZip'):null;
    const jump=$('csJump');
    jump.onclick=()=>{
      if(!active()||busy||wide)return;
      const control=book.parentElement.hidden?dwg:book;
      $('csOutput').scrollIntoView({block:'center',inline:'nearest'});
      control.focus({preventScroll:true});
    };
    let current=null,mono=false,sheetCode='';
    const inSeries=()=>!scope.hidden&&volume.value!=='';
    const routeBox=$('csRoadStep'),stationLabel=$('csRoadAt'),where=$('csRoadWhere');
    let routeOrigin=null,displayedPoint=null;
    const fitsPoint=q=>q&&Number.isSafeInteger(q.index)&&q.index>=0&&
      Number.isFinite(q.station)&&typeof q.label==='string'&&/^-?K\d+\+\d{3}\.\d{3}$/.test(q.label);
    function samePoint(a,b){return !!(a&&b&&a.index===b.index&&a.station===b.station&&a.label===b.label);}
    function verifiedPoint(r,ref,wanted){
      if(ref.type!=='road')return null;
      const p=r.road_position,v=r.pending_book;
      if(p==null&&!wanted)return null; // An earlier service can still preview a plan.
      const bad=()=>{throw Error('断面或分册与所选桩号不符，请关闭出图窗口并重新载入道路。');};
      if(!fitsPoint(p)||r.source_sha256!==ref.pin||!v||!Number.isSafeInteger(v.total)||v.total<0||
         !Number.isSafeInteger(v.size)||v.size<=0||v.volumes!==Math.ceil(v.total/v.size))bad();
      if(ref.batch!=null){
        if(v.batch!==ref.batch||r.page>=Math.min(v.size,v.total-ref.batch*v.size)||
           r.pages.length!==Math.min(v.size,v.total-ref.batch*v.size)||
           r.pages[r.page].code!=='RD-02-'+String(p.index+1).padStart(4,'0'))bad();
        if(wanted&&(!samePoint(p,wanted)||r.page!==wanted.page||ref.batch!==wanted.batch))bad();
      }else{
        if(v.batch!=null||ref.index!==p.index||wanted&&!samePoint(p,wanted))bad();
        for(const link of [p.before,p.current,p.after]){
          if(link==null)continue;
          if(!fitsPoint(link)||!Number.isSafeInteger(link.batch)||link.batch<0||link.batch>=v.volumes||
             !Number.isSafeInteger(link.page)||link.page<0||link.page>=v.size||link.batch*v.size+link.page>=v.total)bad();
        }
        if(p.current&&!samePoint(p,p.current)||p.before&&p.before.index>=p.index||p.after&&p.after.index<=p.index)bad();
      }
      return p;
    }
    function routeSteps(p,ref,page,v){
      routeBox.hidden=!p;
      if(!p){routeOrigin=null;return;}
      const mark=q=>q.label+' · 断面 '+(q.index+1);
      const loc=q=>'第 '+(q.batch+1)+' 册 · 第 '+(q.page+1)+' 页';
      const isBook=ref.batch!=null;
      if(!isBook)routeOrigin={point:p,page};
      stationLabel.textContent=(isBook?'图册 ':'选中 ')+mark(p);
      stationLabel.title='原始里程 '+p.station+' m';
      where.textContent=isBook?loc({batch:ref.batch,page})+' · '+p.station+' m':
        (p.station+' m · '+(p.current?'待核，'+loc(p.current):v.total?'本桩未列入待核图册':'本路线未列出待核断面'));
      const control=(id,link,label)=>{
        const b=$(id);b.hidden=!link;b.onclick=null;
        if(!link)return;
        b.textContent=label+(id==='csRoadThis'?'':mark(link));
        b.title=loc(link)+' · '+link.station+' m';
        b.onclick=()=>{
          if(!active()||!current||busy||inSeries()||current.source!==ref||lockedSheet)return;
          volume.value=String(link.batch);
          if(!inSeries())return;
          return preview(link.page,true,false,false,link);
        };
      };
      control('csRoadThis',!isBook&&p.current,'查看本桩待核页');
      control('csRoadBack',!isBook&&!p.current&&p.before,'前一待核桩 · ');
      control('csRoadAhead',!isBook&&!p.current&&p.after,'后一待核桩 · ');
      const backTo=$('csRoadOrigin');
      backTo.hidden=!(isBook&&routeOrigin);backTo.onclick=null;
      if(!backTo.hidden){
        const target=routeOrigin;
        backTo.textContent='返回'+(['路线平面','单桩横断面','路线纵断面'][target.page]||'路线图')+' · '+target.point.label;
        backTo.title='返回出图时选中的断面，原始里程 '+target.point.station+' m';
        backTo.onclick=()=>{
          if(!active()||!current||busy||!inSeries()||current.source!==ref||lockedSheet)return;
          volume.value='';return preview(target.page,true,false,false,target.point);
        };
      }
    }
    function ranges(info){
      if(!info?.total){scope.hidden=true;volume.innerHTML='';return;}
      const number=rows[+source.value].source.index+1;
      const profile=home.cad_profiles&&info.longitudinal!==false;
      const parts=[option('','路线平面、'+(profile?'纵断面和':'')+'第 '+number+' 个横断面',info.batch==null)];
      for(let i=0;i<info.volumes;i++){
        const first=i*info.size+1,last=Math.min((i+1)*info.size,info.total);
        const detail=info.volumes===1?'共 '+info.total+' 张':(first===last?first:first+'–'+last)+' / '+info.total+' 张';
        parts.push(option(i,'待核断面 · '+detail,info.batch===i));
      }
      volume.innerHTML=parts.join('');scope.hidden=false;
    }
    const active=()=>panel.isConnected&&$('dialog').open&&home.workspace_id===workspace;
    const memoryKey=JSON.stringify([workspace,rows[0].project,report]);
    let reapply=null,lockedSheet=null;
    function lockSheet(pending){
      // A change must be previewed against its own drawing before moving to another one.
      if(!!lockedSheet===pending)return;
      if(pending)lockedSheet={source:source.value,page:pages.value,volume:volume.value};
      else lockedSheet=null;
      source.disabled=pending||rows.length===1;
      volume.disabled=pending;
      pages.disabled=pending||pages.length<2;
      for(const name of ['csRoadThis','csRoadBack','csRoadAhead','csRoadOrigin']){
        const b=$(name);if(b)b.disabled=pending;
      }
      controls();
    }
    function canChangeSheet(){
      if(!lockedSheet)return true;
      source.value=lockedSheet.source;pages.value=lockedSheet.page;volume.value=lockedSheet.volume;
      return false;
    }
    const undoTrial=$('csTrialUndo');
    let lastTrial=null;
    const cleanTrial=()=>{lastTrial=null;if(undoTrial)undoTrial.hidden=true;};
    const trialReady=origin=>active()&&current===origin&&!busy&&origin&&!editor.guard()&&!editor.holdReason();
    const stopTrial=text=>{if(active())toast(text,true);};
    function openTrial(doc){
      const origin=current;
      if(!trialReady(origin))return stopTrial(editor.holdReason()||'请先更新当前图纸。');
      const {ticket,...args}=origin;
      const start=img.src;
      const validParent=()=>active()&&origin===current&&!editor.guard();
      async function check(preset,display){
        if(!trialReady(origin))throw Error('原图已变动，请重新打开试用。');
        const payload={...args,task:'preview',vectors:true,review:true,trial:{ticket,preset_json:preset,display}};
        if(JSON.stringify({action:'export',body:payload}).length>65536)
          throw Error('请求内容过长。请仅保留要改动的字段，或拆成多份样式再试。');
        const r=await call('export',payload);
        if(!trialReady(origin)||!r?.ok||r.source_ticket!==ticket||r.page!==origin.page||
            r.page_family!==doc.page_family||r.mono!==origin.mono||
            r.scope!==r.assessment?.scope||!Array.isArray(r.assessment?.changes)||
            !Array.isArray(r.assessment?.warnings)||typeof r.assessment?.applicable!=='boolean')
          throw Error('图纸、连接或样式已更新，请重开当前图纸。');
        if(!r.assessment.applicable)return {result:r};
        const url=data=>imageUrl(data?.vectors)||(/^iVBORw0KGgo[A-Za-z0-9+/=]+$/.test(data?.preview)?'data:image/png;base64,'+data.preview:'');
        const pic=url(r),v=r.display;
        const validPage=i=>Number.isSafeInteger(i)&&i>=1&&i<=doc.page.total;
        const validList=list=>Array.isArray(list)&&list.every(validPage)&&new Set(list).size===list.length;
        const baseline=(v?.number===origin.page+1&&v?.mono===origin.mono)?start:url(r.baseline);
        if(!valid(r.ticket)||!pic||!baseline||!r.group||!r.patch||!Number.isSafeInteger(r.changed)||
            r.changed<0||!Array.isArray(r.layers)||!validPage(v?.number)||v.mono!==display.mono||
            (display.number&&display.number!==v.number)||!validList(v.eligible)||!v.eligible.includes(v.number)||
            !validList(v.color_pages)||!validList(v.mono_pages)||!validList(r.changed_pages)||
            [...v.color_pages,...v.mono_pages].some(n=>!v.eligible.includes(n))||
            JSON.stringify(r.changed_pages)!==JSON.stringify(v.mono?v.mono_pages:v.color_pages)||
            r.changed_pages.includes(v.number)!==(r.changed>0))
          throw Error('试用图像不完整。请更新预览后重新试用。');
        return {result:r,before:baseline,after:pic};
      }
      function adopt(r){
        if(!trialReady(origin)||r.source_ticket!==ticket||r.ticket===ticket||!r.changed||!r.changed_pages?.includes(r.display?.number))
          return stopTrial('暂时无法采用。请核对原图和试图差异。');
        const previous=origin.styles?.[doc.page_family]?.[r.scope]||{};
        if(!editor.stageTrial(doc.page_family,r.scope,r.group,r.patch))
          return stopTrial('本页样式未改变。');
        preview(origin.page,false,false,true,displayedPoint,r.ticket)?.then(()=>{
          if(!active()||current?.ticket!==r.ticket||!undoTrial)return;
          lastTrial={source:r.ticket,ticket,prior:previous,scope:r.scope,family:doc.page_family};
          undoTrial.hidden=false;
          const clue=r.display?.number!==origin.page+1||r.display?.mono!==origin.mono?
            '已采用并回到原页和原配色。':'已更新预览，可还原试用前样式。';
          toast(clue+'尚未保存或导出。');
        });
      }
      window.CadTrial.open(doc,{owner:$('dialog'),alive:validParent,check,adopt});
    }
    if(undoTrial)undoTrial.onclick=()=>{
      const last=lastTrial;
      if(!last||!trialReady(current)||last.source!==current.ticket)return stopTrial('请先处理未完成的样式操作。');
      if(editor.stageTrial(last.family,last.scope,last.prior,{}))
        preview(current.page,false,false,true,displayedPoint,last.ticket);
    };
    const checks=home.cad_styles&&home.cad_check?window.CadCheck?.create($('csReview'),{
      selection:()=>candidates[candidate]?.target.ref||editor?.selectedRef?.(),
      edit:locateCheck,active,busy:()=>busy,trial:home.cad_trial&&window.CadTrial&&home.cad_vectors?openTrial:null
    }):null;
    const editor=home.cad_styles&&window.CadAppearance?window.CadAppearance.create($('csAppearance'),{
      active,busy:()=>busy,initial:styleMemory.get(memoryKey),backToSheet,clearPick,
      service:body=>{
        if(body.op==='file_folder')return call('reveal',{target:'export'});
        if(body.op==='file_read'||body.op==='file_save')
          return call('export',{kind:'cad_preset_transfer',workspace_id:workspace,...body});
        return call('export',{kind:'cad_style_library',...body});
      },
      preview:()=>current?preview(current.page,false,false,true,displayedPoint):reapply?.(),
      onDirty:(value,pending)=>{publish.disabled=value||!current;lockSheet(!!pending);checks?.pending(!!value);},
      remember:value=>{
        styleMemory.delete(memoryKey);
        if(Object.keys(value).length)styleMemory.set(memoryKey,value);
        if(styleMemory.size>12)styleMemory.delete(styleMemory.keys().next().value);
      }
    }):null;
    const prev=$('csPrev'),next=$('csNext'),paging=$('csPaging'),minus=$('csMinus'),plus=$('csPlus'),focus=$('csFocus');
    // Ratios are relative to the fitted sheet. They never affect the export scale.
    const steps=[1,1.25,1.6,2,2.5,3.2,4,5,6.4];
    let level=0,drag=null,moved=false,wide=false,mainFit=false;
    // Measurement is a temporary overlay tied to this exact preview, never to the output ticket.
    const measure=$('csMeasure'),ink=$('csMeasureInk'),info=$('csInfo');
    let grid=null,measuring=false,start=null,end=null,hover=null,caption='',released=null;
    let nearby=[],origin=[];
    const chips=$('csMeterBar'),changePoint=$('csNearby'),undo=$('csUndo'),picked=$('csPicked');
    const copyLength=$('csCopyLength');
    const pick=$('csStylePick'),pickBar=$('csStyleBar'),pickText=$('csStyleTitle'),pickInk=$('csStyleInk');
    const editPick=$('csStyleEdit'),nextPick=$('csStyleNext'),askPick=$('csAsk');
    let picking=false,shapes=null,candidates=[],candidate=0;
    function backToSheet(){
      if(!current||!active()||busy)return;
      const box=pick?.closest?.('.cs-view');
      if(box)box.scrollIntoView({block:'start',inline:'nearest'});
      refocus();
    }
    function clearPick(note=''){
      candidate=0;candidates=[];released=null;
      pickInk?.setAttribute('hidden','');
      if(!pickText)return;
      pickText.textContent=note||'点图中的线、符号、文字或图框';
      pickText.title=pickText.textContent;
      editPick.hidden=nextPick.hidden=true;
      if(askPick)askPick.hidden=true;
    }
    function pickMode(enabled){
      if(!pick)return;
      if(enabled&&measuring)meterMode(false);
      picking=!!(enabled&&current&&shapes);
      clearPick();
      pick.setAttribute('aria-pressed',String(picking));
      pick.textContent=picking?'退出点选':'点选样式';
      pick.title=picking?'退出点选（P 或 Esc）':'点图定位可编辑的样式（P）';
      pickBar.hidden=!picking;info.hidden=picking;
      paper.classList.toggle('cs-picking',picking);
    }
    function togglePick(){
      if(!current||!shapes||!active()||busy)return;
      pickMode(!picking);
      refocus();
    }
    function editStyle(ref){
      if(!editor||!current||!active()||busy)return false;
      const warning=editor.holdReason();
      if(wide)expand();
      if(warning){
        if(picking)pickText.textContent=warning;
        $('csAppearance').scrollIntoView({block:'nearest'});
        return false;
      }
      return editor.focusTarget(ref);
    }
    function locateCheck(ref){
      if(!current||!active()||busy)return false;
      const label=editor?.describeTarget(ref);
      if(!label)return false;
      if(editor.holdReason())return editStyle(ref);
      if(shapes){
        const [scope,key,field]=ref;
        // A synced swatch and a main stroke may share an owner. Prefer
        // the legend sample itself, or the largest matching path in the body.
        let found=null,best=-1;
        for(const item of shapes){
          const k=item.target?.ref,o=item.o;
          if(!k||k[0]!==scope||k[1]!==key||(!key&&k[2]!==field))continue;
          if(field==='textColor'&&o.kind!=='text')continue;
          if((field==='color'||field==='width'||field==='dash')&&(!o.half||field==='dash'&&o.kind!=='path'))continue;
          const score=(scope==='legend'&&o.l>=314?2000:0)+(k[2]===field?1000:0)+Math.hypot(o.r-o.l,o.b-o.t);
          if(score>best){best=score;found=item;}
        }
        if(found){
          pickMode(true);
          // A direct pick has a default field. Reopening a checklist pick must retain its own field.
          candidates=[{o:found.o,target:{ref:ref.slice(),label}}];showPick(false);
          if(level)zoomTo(level,{u:(found.o.l+found.o.r)/840,v:(found.o.t+found.o.b)/594});
        }else if(picking)clearPick();
      }
      return editStyle(ref);
    }
    function showPick(auto){
      const c=candidates[candidate];
      if(!c)return;
      const d=window.CadPick.outline(c.o);
      $('csStylePath').setAttribute('d',d);
      $('csStyleHalo').setAttribute('d',d);
      pickInk.removeAttribute('hidden');
      pickText.textContent=pickText.title=c.target.label;
      nextPick.hidden=candidates.length<2;editPick.hidden=false;
      if(askPick)askPick.hidden=!checks;
      if(!nextPick.hidden)nextPick.textContent='换一项 '+(candidate+1)+'/'+candidates.length;
      if(auto&&!wide&&window.matchMedia?.('(min-width:851px)').matches){
        editStyle(c.target.ref);
        refocus();
      }
    }
    function selectStyle(e){
      if(!current||busy||!active()||!picking)return;
      const r=img.getBoundingClientRect();
      if(!r.width||!r.height)return;
      const hits=window.CadPick.hits(shapes,(e.clientX-r.left)*420/r.width,(e.clientY-r.top)*297/r.height,
                                     r.width/420,e.pointerType==='touch');
      if(!hits.length)return clearPick('此处未选中图元，放大后再点一次。');
      if(!hits[0].target)return clearPick('此项受保护，请点选其他图元。');
      candidates=hits;candidate=0;showPick(true);
    }
    if(pick){
      pick.onclick=togglePick;
      nextPick.onclick=()=>{
        if(!picking||candidates.length<2||busy||!active())return;
        candidate=(candidate+1)%candidates.length;
        showPick(true);
      };
      if(askPick)askPick.onclick=()=>{
        if(!picking||!candidates[candidate]||busy||!active())return;
        if(wide)expand();
        if(!checks?.ask(candidates[candidate].target.ref))stopTrial('请先更新预览，并确认本项已在核对表开放。');
      };
      editPick.onclick=()=>{
        if(picking&&candidates[candidate])editStyle(candidates[candidate].target.ref);
      };
    }
    let copySeq=0,copiedFrom=null,copiedTo=null;
    function resetCopy(){
      if(copiedFrom===start&&copiedTo===end)return;
      copiedFrom=start;copiedTo=end;++copySeq;
      copyLength.hidden=!end;
      copyLength.textContent='复制';
    }
    copyLength.onclick=async()=>{
      if(!active()||busy||!measuring||!end)return;
      const seq=++copySeq,live=()=>active()&&measuring&&seq===copySeq&&end;
      const value=resultText(start,end);
      info.textContent=value;
      try{
        await navigator.clipboard.writeText(value);
        if(live())copyLength.textContent='已复制';
      }catch{
        if(!live())return;
        const sel=window.getSelection();
        sel?.selectAllChildren(info);
        copyLength.textContent=sel?.toString()===value?'Ctrl+C':'手动复制';
      }
    };
    function chipState(){
      resetCopy();
      const final=end||start;
      const name=p=>layers[p.layer];
      const text=end?name(start)+' → '+name(end):start?'起点 · '+name(start):
        hover?'捕捉 · '+name(hover):'主图 · 二维复核';
      picked.textContent=text;
      picked.title=final?text+'　'+pointText(final):text;
      changePoint.disabled=nearby.length<2;
      changePoint.textContent=changePoint.disabled?'换邻点':'换点 '+(nearby.indexOf(final)+1)+'/'+nearby.length;
      undo.disabled=!start;
    }
    function refocus(){paper.focus({preventScroll:true});}
    changePoint.onclick=()=>{
      if(!measuring||!active()||busy||nearby.length<2)return;
      const p=nearby[(nearby.indexOf(end||start)+1)%nearby.length];
      if(end)end=p;else start=p;
      hover=null;marks();refocus();
    };
    undo.onclick=()=>{
      if(!measuring||!active()||busy)return;
      hover=null;
      if(end){end=null;nearby=origin;}
      else{start=null;nearby=origin=[];}
      marks();refocus();
    };
    const metric=n=>Number(n.toFixed(9)).toFixed(3).replace(/^-0\.000$/,'0.000');
    function pointText(p){
      const [a,b]=grid.axes;
      return a+' '+metric(grid.ox+p.x*grid.u)+'　'+b+' '+metric(grid.oy-p.y*grid.u)+' m';
    }
    function resultText(a,b){
      const dx=(b.x-a.x)*grid.u,dy=(a.y-b.y)*grid.u;
      const distance=Math.hypot(dx,dy);
      return grid.plane+' '+(distance<.001?'< 0.001':metric(distance))+' m　Δ'+grid.axes[0]+' '+metric(dx)+
        '　Δ'+grid.axes[1]+' '+metric(dy)+' m';
    }
    function marks(problem){
      if(!measuring)return;
      const r=img.getBoundingClientRect();
      const radius=5*420/Math.max(1,r.width);
      const dot=(key,p,scale)=>{
        const el=$(key);
        el.style.display=p?'':'none';
        if(!p)return;
        el.setAttribute('r',radius*scale);
        el.setAttribute('cx',p.x);el.setAttribute('cy',p.y);
      };
      dot('csPickA',start,1);dot('csPickB',end,1);dot('csPickHover',hover,1.38);
      const other=end||hover;
      for(const id of ['csRulerHalo','csRulerLine']){
        const el=$(id);
        el.style.display=start&&other?'':'none';
        if(start&&other){
          el.setAttribute('x1',start.x);el.setAttribute('y1',start.y);
          el.setAttribute('x2',other.x);el.setAttribute('y2',other.y);
        }
      }
      chipState();
      let say='在主图点选起点　·　只吸附模型顶点';
      if(end)say=resultText(start,end);
      else if(start)say=hover&&hover!==start?'预量 · '+resultText(start,hover):'点选终点　·　起点 '+pointText(start);
      else if(hover)say='起点 · '+pointText(hover);
      const label=problem||say;
      if(info.textContent!==label)info.textContent=label;
      info.title=(end?'起点 '+pointText(start)+' → 终点 '+pointText(end)+'。再点一次重测。':say)+
        (hover?'　'+hover.layer:'')+'　仅供二维复核';
    }
    function meterMode(enable){
      if(enable&&picking)pickMode(false);
      measuring=!!(enable&&current&&wide&&grid);
      start=end=hover=released=null;nearby=origin=[];chips.hidden=!measuring;resetCopy();
      paper.classList.toggle('cs-measuring',measuring);
      measure.setAttribute('aria-pressed',String(measuring));
      measure.title=measuring?'退出量距（M 或 Esc）':'主图两点量距（M）';
      measure.textContent=measuring?'退出量距':'量距';
      if(measuring)ink.removeAttribute('hidden');else ink.setAttribute('hidden','');
      info.textContent=caption;info.title=caption;
      if(measuring)marks();
    }
    function toggleMeter(){
      if(!current||!grid||busy||!active())return;
      if(!wide)expand();
      meterMode(!measuring);paper.focus({preventScroll:true});
    }
    measure.onclick=toggleMeter;
    function nearest(e){
      const r=img.getBoundingClientRect();
      if(!r.width||!r.height)return null;
      const x=(e.clientX-r.left)*420/r.width,y=(e.clientY-r.top)*297/r.height;
      if(!grid.inside(x,y))return null;
      let hit=null,best=e.pointerType==='touch'?19:12;
      for(const p of grid.points){
        const d=Math.hypot((p.x-x)*r.width/420,(p.y-y)*r.height/297);
        if(d<best){best=d;hit=p;}
      }
      return hit;
    }
    function choose(p){
      if(!active()||busy||!measuring)return;
      hover=null;
      if(!p)return marks('未捕捉到主图顶点，请放大后重试。');
      const first=!start||end;
      if(!first&&start===p)return marks('已选中起点，请另选终点。');
      const r=img.getBoundingClientRect();
      const dist=q=>Math.hypot((q.x-p.x)*r.width/420,(q.y-p.y)*r.height/297);
      nearby=grid.points.filter(q=>q!==p&&(first||q!==start)&&dist(q)<=7)
        .sort((a,b)=>dist(a)-dist(b)).slice(0,15);
      nearby.unshift(p);
      if(first){start=p;end=null;origin=nearby;}else end=p;
      marks();
    }
    function visit(step){
      const list=grid.points,n=list.length;
      const i=hover?.i??end?.i??start?.i??(step>0?-1:0);
      hover=list[(i+step+n)%n];
      const r=img.getBoundingClientRect(),box=paper.getBoundingClientRect();
      const x=r.left+r.width*hover.x/420-box.left,y=r.top+r.height*hover.y/297-box.top;
      if(x<12||y<12||x>paper.clientWidth-12||y>paper.clientHeight-12)
        paper.scrollBy(x-paper.clientWidth/2,y-paper.clientHeight/2);
      marks();
    }
    function unhover(){
      if(measuring&&hover){hover=null;marks();}
    }
    img.onpointerleave=unhover;
    {
      // The title and footer sit outside the panel. Escape there must step out
      // of measuring and zooming before allowing the dialog to close.
      const dialog=$('dialog');
      const outside=e=>{
        if(e.key==='Escape'&&!panel.contains(e.target))panel.onkeydown(e);
        if(e.key==='Escape'&&!e.defaultPrevented&&!e.repeat&&!e.isComposing&&e.keyCode!==229&&!measuring&&!wide&&!level&&lockedSheet)
          checkExit(e);
      };
      let leaving=false;
      const checkExit=e=>{
        if(leaving||!lockedSheet||busy||!active()||!editor)return;
        const back=e.type==='click'?e.target.closest?.('[data-do="close"],[data-do="rep-result"]'):null;
        if(e.type==='click'&&!back)return;
        if(measuring)meterMode(false);
        if(wide)displayWide(false);
        if(editor.requestLeave(()=>{
          if(!active()||busy)return;
          leaving=true;
          try{if(back?.isConnected)back.click();else dialog.close();}finally{leaving=false;}
        })){
          e.preventDefault();e.stopImmediatePropagation();
        }
      };
      const release=()=>{
        // The finder may have closed and reopened this dialog before its close event.
        if(active())return;
        size?.disconnect();container?.disconnect();dialog.removeEventListener('close',release);
        dialog.removeEventListener('keydown',outside);
        dialog.removeEventListener('click',checkExit,true);
        dialog.removeEventListener('cancel',checkExit,true);
      };
      const size=typeof ResizeObserver==='function'?new ResizeObserver(()=>{
        if(!active()){release();return;}
        if(measuring){hover=null;marks();}
      }):null;
      // A resized sidebar changes the available height and aspect ratio.
      const container=typeof ResizeObserver==='function'?new ResizeObserver(()=>{
        if(!active()){release();return;}
        if(mainFit&&wide&&current&&!busy&&!drag)frameView('main');
      }):null;
      container?.observe(panel);
      size?.observe(img);
      dialog.addEventListener('close',release);
      dialog.addEventListener('keydown',outside);
      if(editor){
        dialog.addEventListener('click',checkExit,true);
        dialog.addEventListener('cancel',checkExit,true);
      }
    }
    function controls(){
      const locked=!current;
      prev.disabled=locked||!!lockedSheet||pages.selectedIndex<=0;
      next.disabled=locked||!!lockedSheet||pages.selectedIndex>=pages.length-1;
      paging.hidden=pages.length<2;
      $('csCount').textContent=locked?'…':(pages.selectedIndex+1)+' / '+pages.length;
      minus.disabled=locked||level===0;plus.disabled=locked||level===steps.length-1;
      zoom.disabled=locked;
      zoom.textContent=Math.round(steps[level]*100)+'%';
      zoom.title=level?'还原全图（0）':'点击放大图纸';
      zoom.setAttribute('aria-label','相对全图 '+zoom.textContent+'，'+zoom.title);
      zoom.setAttribute('aria-pressed',String(level!==0));
      measure.hidden=locked||!wide||!grid;
      if(pick)pick.hidden=locked||!shapes;
      focus.disabled=locked&&!wide;
      focus.setAttribute('aria-pressed',String(wide));
      focus.title=wide?'返回出图设置':'展开预览，专注看图';
      focus.setAttribute('aria-label',wide?'返回出图设置':'看大图');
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
      mainFit=false;
      level=Math.max(0,Math.min(n,steps.length-1));
      paper.classList.toggle('cs-actual',level!==0);
      paper.style.setProperty('--cs-factor',String(steps[level]));
      controls();
      if(measuring){hover=null;marks();}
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
        if(sheetCode==='OP-02'||sheetCode==='RD-03'){
          // Fit both axes, tick labels and upper scale captions, in A3 paper coordinates.
          const bottom=sheetCode==='OP-02'?162:189,left=sheetCode==='RD-03'?30:10;
          const limit=Math.min(width*420/(314-left),height*297/(bottom-31));
          let fit=0;
          while(fit+1<steps.length&&steps[fit+1]<=limit)fit++;
          zoomTo(fit,{u:(left+314)/840,v:(31+bottom)/594});
          mainFit=true;
          return;
        }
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
      if(!value&&measuring)meterMode(false);
      wide=value;panel.classList.toggle('cs-focus',wide);
      publish.hidden=wide;focus.hidden=wide;jump.hidden=wide;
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
      if(busy||!active()||!current||lockedSheet||i<0||i>=pages.length)return;
      pages.selectedIndex=i;
      return preview(i,false,false,wide&&inSeries())?.then(()=>{if(active()&&current)paper.focus({preventScroll:true});});
    }
    prev.onclick=()=>turn(-1);next.onclick=()=>turn(1);
    plus.onclick=()=>changeZoom(1);minus.onclick=()=>changeZoom(-1);
    zoom.onclick=()=>toggle(anchor());
    focus.onclick=$('csReturn').onclick=expand;
    img.onclick=e=>{
      const pt=released;released=null;
      if(moved)return;
      // Chromium truncates click coordinates to whole CSS pixels. Use this gesture's
      // original pointer-up so a densely packed neighbour cannot replace the highlighted point.
      const point=pt&&pt.id===e.pointerId&&Math.abs(pt.clientX-e.clientX)<1&&Math.abs(pt.clientY-e.clientY)<1?pt:e;
      if(picking)selectStyle(point);
      else if(measuring)choose(nearest(point));
      else toggle(anchor(e));
    };
    function stopDrag(){
      if(!drag)return;
      const id=drag.id;drag=null;paper.classList.remove('cs-drag');
      if(img.hasPointerCapture?.(id))img.releasePointerCapture(id);
    }
    img.onpointerdown=e=>{
      if(!e.isPrimary||e.button!==0)return;
      stopDrag();moved=false;released=null;
      if(!level||e.pointerType==='touch'||busy)return;
      mainFit=false;
      drag={id:e.pointerId,x:e.clientX,y:e.clientY,left:paper.scrollLeft,top:paper.scrollTop};
      img.setPointerCapture(e.pointerId);
      paper.focus({preventScroll:true});
    };
    img.onpointermove=e=>{
      if(!drag&&measuring&&e.pointerType!=='touch'&&!busy&&active()){
        const p=nearest(e);if(p!==hover){hover=p;marks();}
      }
      if(!drag||e.pointerId!==drag.id)return;
      const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
      if(!moved&&Math.hypot(dx,dy)<4)return;
      unhover();moved=true;paper.classList.add('cs-drag');paper.scrollTo(drag.left-dx,drag.top-dy);
    };
    img.onpointerup=e=>{
      if((measuring||picking)&&e.isPrimary&&e.button===0&&!moved)
        released={id:e.pointerId,clientX:e.clientX,clientY:e.clientY,pointerType:e.pointerType};
      if(drag?.id===e.pointerId)stopDrag();
    };
    img.onpointercancel=img.onlostpointercapture=e=>{if(drag?.id===e.pointerId)stopDrag()};
    paper.addEventListener('wheel',e=>{
      if(!e.ctrlKey||busy||!current||!e.deltaY)return;
      e.preventDefault();changeZoom(e.deltaY>0?-1:1,e);
    },{passive:false});
    panel.onkeydown=e=>{
      if(!active()||busy||e.isComposing||e.ctrlKey||e.altKey||e.metaKey||e.defaultPrevented)return;
      if(e.key==='Escape'&&picking){
        e.preventDefault();e.stopPropagation();
        if(!e.repeat){pickMode(false);refocus();}
        return;
      }
      if(e.key==='Escape'&&measuring){
        e.preventDefault();e.stopPropagation();
        if(!e.repeat){meterMode(false);paper.focus({preventScroll:true});}
        return;
      }
      if(e.key==='Escape'&&(wide||level)){
        e.preventDefault();e.stopPropagation();if(!e.repeat){if(level)zoomTo(0);else expand();}
        return;
      }
      if(!current||![paper,plus,minus,zoom,prev,next,focus,measure,copyLength,changePoint,undo,pick,nextPick,editPick].includes(e.target))return;
      if(e.key.toLowerCase()==='p'&&shapes){
        e.preventDefault();if(!e.repeat)togglePick();return;
      }
      if(picking){
        if(e.key.toLowerCase()==='n'){e.preventDefault();if(!e.repeat)nextPick.onclick();return;}
        if(e.key==='Enter'&&e.target===paper){e.preventDefault();if(!e.repeat)editPick.onclick();return;}
      }
      if(e.key.toLowerCase()==='m'&&grid){
        e.preventDefault();if(!e.repeat)toggleMeter();return;
      }
      if(measuring){
        if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
          e.preventDefault();refocus();visit(e.key==='ArrowLeft'?-1:1);return;
        }
        if(e.key==='Enter'&&e.target===paper){e.preventDefault();if(!e.repeat)choose(hover);return;}
        if(e.key==='Backspace'){
          e.preventDefault();if(!e.repeat)undo.onclick();return;
        }
        if(e.key.toLowerCase()==='n'){
          e.preventDefault();if(!e.repeat)changePoint.onclick();return;
        }
      }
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
      jump.textContent=zip?.checked?'选项 · ZIP':'输出选项';
      if(zip?.checked)$('csFormat').textContent+='，附离线复核 ZIP';
      publish.textContent=book.checked?'导出图册':'导出图纸';
    }
    book.onchange=dwg.onchange=formats;
    if(zip)zip.onchange=formats;
    function preview(page,reset=false,forceBook=false,keepView=false,wanted=null,expectedTicket=null){
      if(busy||!active())return;
      cleanTrial();
      const row=rows[+source.value];
      const last=keepView&&current?{level,at:anchor()}:null;
      stopDrag();moved=false;
      retry.textContent='重新预览';
      if(reset){
        book.checked=dwg.checked=false;
        pages.innerHTML='';pages.disabled=true;
      }
      routeBox.hidden=true;displayedPoint=null;
      $('csColor').disabled=$('csMono').disabled=true;
      const restorePick=picking&&keepView&&current?.page===page;
      shapes=null;pickMode(false);checks?.reset();
      grid=null;caption='';meterMode(false);
      current=null;publish.disabled=zoom.disabled=true;retry.hidden=true;
      reapply=()=>preview(page,false,forceBook,false,wanted);
      editor?.start();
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
          if(editor)args.styles=editor.current();
          const r=await call('export',{...args,task:'preview',...(home.cad_vectors?{vectors:true}:{}),
            ...(editor&&home.cad_check?{review:true}:{})});
          if(!active())return;
          if(!r.ok||r.page!==page||r.mode!==ref.type||r.mono!==mono||!valid(r.ticket)||
             !r.pages?.[page]||!/^iVBORw0KGgo[A-Za-z0-9+/=]+$/.test(r.preview))
            throw Error('预览数据不完整，请重新读取模型。');
          if(expectedTicket&&expectedTicket!==r.ticket)throw Error('当前图纸已发生变化，请重新核对样式。');
          const point=verifiedPoint(r,ref,wanted);
          let vector=home.cad_vectors&&imageUrl(r.vectors);
          if(vector){
            img.src=vector;
            try{await img.decode();}catch{vector=null;}
          }
          if(!active())return;
          if(!vector){
            img.src='data:image/png;base64,'+r.preview;
            await img.decode();
          }
          if(!active())return;
          current={...args,ticket:r.ticket};
          editor?.ready(r.appearance,mono);
          if(editor&&vector)shapes=window.CadPick?.read(r.vectors,editor.describeTarget);
          if(restorePick&&shapes)pickMode(true);
          checks?.ready(r.review,r.appearance?.family,mono);
          const t=r.pages[page];
          sheetCode=t.code;
          if(vector&&!report)grid=calibration(r.vectors.measure,t,r.ratio);
          img.alt=t.code+' · '+t.title+'，'+(mono?'灰度':'彩色')+'预览';
          img.hidden=false;$('csLoading').hidden=true;
          $('csTitle').textContent=t.code+'　'+t.title;
          ranges(r.pending_book);
          routeSteps(point,ref,page,r.pending_book);
          const quality=vector?'A3 矢量':'A3';
          const details=t.code==='RD-03'?['不支持量距',r.detail,'横纵比例见图',r.unit,quality]:
            [quality,r.ratio,r.unit,r.detail];
          if(point)details.splice(t.code==='RD-03'?1:0,0,'断面 '+(point.index+1));
          info.classList.toggle('cs-can-measure',!!grid);
          if(inSeries()){
            const v=r.pending_book;
            if(v.first!==v.last)details.push('本册 '+v.first+' 至 '+v.last);
          }
          info.textContent=info.title=caption=details.join('  ·  ');
          pages.innerHTML=r.pages.map((p,i)=>option(i,p.code+' · '+p.title,i===page)).join('');
          pages.disabled=book.parentElement.hidden=r.pages.length===1;
          if(forceBook)book.checked=true;
          if(pages.disabled)book.checked=false;
          $('csPages').textContent='共 '+pages.length+' 张';
          formats();publish.disabled=false;
          displayedPoint=point&&ref.batch!=null?{...point,batch:ref.batch,page}:point;
          $('csColor').disabled=$('csMono').disabled=false;
          ready=current;
        }catch(e){
          if(active()){
            current=null;displayedPoint=null;shapes=null;pickMode(false);checks?.reset();editor?.fail();
            $('csColor').disabled=$('csMono').disabled=true;
            publish.disabled=true;controls();
            if(wide)displayWide(false);
            $('csLoading').textContent='无法预览当前图纸';retry.hidden=false;
            const fallback=page===2&&row.source.type==='road'&&!inSeries()&&reset;
            if(fallback)retry.textContent='改看路线平面';
            retry.onclick=()=>fallback?preview(0,true):preview(page,false,forceBook,false,wanted);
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
    source.onchange=()=>{if(!canChangeSheet())return;routeOrigin=null;ranges(null);preview(rows[+source.value].page,true);};
    volume.onchange=()=>{
      if(!canChangeSheet())return;
      const link=routeOrigin?.point.current;
      if(inSeries()){
        const target=link&&link.batch===+volume.value?link:null;
        preview(target?.page??0,true,true,false,target);
      }else preview(routeOrigin?.page??rows[+source.value].page,true,false,false,routeOrigin?.point);
    };
    pages.onchange=()=>canChangeSheet()?preview(+pages.value):undefined;
    for(const m of [false,true])$(m?'csMono':'csColor').onclick=()=>{
      if(m===mono||busy||!current||!active())return;
      mono=m;return preview(current.page,false,false,true,displayedPoint);
    };
    publish.onclick=()=>{
      if(!active()||!current||busy||editor?.guard())return;
      const args={...current,task:'publish',book:book.checked,dwg:dwg.checked};
      if(zip?.checked)args.zip=true;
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
    if(hub?.mode()==='road'&&typeof stationReadyForCAD==='function'&&!stationReadyForCAD())return;
    open(sources(g,view||{}));
  },openVentilation:(g,view)=>{
    const rows=sources(g,view||{}).filter(r=>r.source.vent&&r.source.name===session?.session);
    if(!rows.length)throw Error('请先选择可出图的通风方案和风路。');
    open(rows);
  },openReport};
})();
