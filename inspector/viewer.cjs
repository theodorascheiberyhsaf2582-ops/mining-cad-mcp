'use strict';
function startViewer(c,connect,installReadings){
  'use strict';
  const $=id=>document.getElementById(id);
  const put=(id,text)=>{$(id).textContent=text};
  const attr=(node,name,value)=>node.setAttribute(name,String(value));
  const pressed=(id,yes)=>attr($(id),'aria-pressed',yes);
  const on=(id,f)=>{$(id).onclick=f};
  const make=(t,v,cls)=>{const n=document.createElement(t);if(v!==undefined)n.textContent=v;if(cls)n.className=cls;return n};
  const svg=(tag,data={})=>{const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(data))attr(n,k,v);return n};
  const icon=id=>{const node=svg('svg',{class:'ic','aria-hidden':'true'});node.append(svg('use',{href:'#i-'+id}));return node};
  const clamp=(v,min,max)=>Math.min(max,Math.max(min,v));
  const fixed=c.metres;
  const fmt=bytes=>bytes>=1048576?(bytes/1048576).toFixed(1)+' MB':Math.ceil(bytes/1024)+' KB';
  const openRail=matchMedia('(max-width:880px)');
  const board=$('board'),paper=$('paper'),art=$('art'),overlay=$('overlay');
  const layerText={
    VENT_AXIS:'风路设计轴线',VENT_FOCUS:'选中风路',VENT_NODE:'风路端点',VENT_ANCHOR:'设施定位点',VENT_LABEL:'风路引注',
    VENT_DETAIL:'选中风路详情',VENT_REGISTER:'风路复核表',VENT_DOOR:'风门',VENT_REGULATOR:'调节风窗',VENT_STOPPING:'密闭',
    VENT_CURTAIN:'风帘',VENT_FORWARD:'正向风量',VENT_REVERSE:'反向风量',VENT_ZERO:'零或近零风量',VENT_MISSING:'风量缺测或冲突',
    PIT_SEC_TERRAIN:'外围地表',PIT_SEC_SLOPE:'台阶坡面',PIT_SEC_BENCH:'平台与采场上缘',PIT_SEC_ROAD:'螺旋坡道路基',
    PIT_SEC_FLOOR:'坑底与接坡',PIT_SECTION_ID:'剖切位置',PIT_SECTION_WARN:'缺口与孤立触点',PIT_LOCATOR:'剖面位置图',
    PIT_TICK:'高程刻度',PIT_DIRECTION:'剖切方向',PROFILE_GROUND:'中桩原地面',PROFILE_VALUE:'当前中桩读数',PROFILE_SCALE:'横纵比例',
    ANCHOR:'标记点',ALIGNMENT:'路线中线',CENTER:'中桩',CENTER_LINE:'中桩轴线',DESIGN_LINE:'设计线',DESIGN_VERTEX:'设计顶点',
    ENDPOINT:'端点',EXISTING_GROUND:'原地面',GAP_LINE:'端部高差',GAP_POINT:'高差标记',BENCH_CREST:'台阶坡顶线',BENCH_TOE:'台阶坡脚线',
    BUILDING:'建筑',CONTOUR:'等高线',CONTOUR_TEXT:'等高线标高',CONVEYOR:'输送设施',LEVEL_LABELS:'台阶标高',MINERAL_BAND:'矿化带',
    PIT_RIM:'采场境界',PLANT_YARD:'工业场地',ROAD_AXIS:'运输道路中线',ROAD_EDGE:'运输道路外缘',SILO:'筒仓',SLOPE_TICK:'边坡示向',
    STOCKPILE:'堆场',SURFACE_LIMIT:'地形边界',TURNING_PAD:'回车场',DIMENSION:'尺寸线',DIM_ARROW:'尺寸箭头',DIM_LABEL:'尺寸文字',
    LABEL_BOX:'标注底框',PANEL:'数据栏',SECTION_CENTER:'断面中心线',SECTION_LABEL:'断面标注',SECTION_ORIGIN:'局部原点',SECTION_POINT:'断面顶点',
    SECTION_PROFILE:'断面轮廓',TABLE:'表格',TABLE_LINE:'表格线',TABLE_TEXT:'表格文字',DIM:'尺寸线',DIM_TEXT:'尺寸文字',
    DRIFT_BOUNDARY:'井巷边界',FOCUS_NODE:'选中节点',JUNCTION:'连接节点',SECTION_EDGE:'断面边缘',VERTICAL:'竖井',
    FOCUS_AXIS:'选中巷段中线',FOCUS_BOUNDARY:'选中巷段边界',LEGEND:'图例',LEGEND_TEXT:'图例文字',LEVEL_AXIS:'平巷轴线',RAMP_AXIS:'斜巷轴线',
    SECTION_REF:'断面索引',LEGEND_LINE:'图例线',OPEN_END:'待核端点',PROFILE_SELECTED:'高程图选中桩号',SELECTED:'选中桩号',
    STA_MARK:'桩号标记',INSET_TITLE:'附图标题',PAVEMENT_EDGE:'路面边缘',PROFILE_GRID:'高程图网格',PROFILE_TEXT:'高程图标注',PROFILE_TRACE:'中桩高程',
    STATION_RULE:'桩号线',STATION_TABLE:'中桩数据表',TERRAIN_20M:'地形等高线',STOPE:'采场',ACCESS:'开拓',DRIFT:'巷道',BOUNDARY:'边界',
    SECTION_AXIS:'剖切线',SUMMARY:'说明',FRAME:'图框',NORTH:'指北针',SCALE:'比例尺',NOTES:'图纸说明',TITLE:'图签',GRID:'坐标网',
    GRID_TEXT:'坐标标注',GRID_BORDER:'坐标边框',PAPER:'图面',LABEL:'标注',LEADER:'引线',PANEL_TEXT:'数据栏文字'
  };
  const layerTitle=key=>(layerText[key.replace(/^FILL_/,'')]||key)+(key.startsWith('FILL_')?' · 填充':'');
  const cats={model:'主图线条',features:'附属设施与道路',focus:'选中项与节点',terrain:'地形与坐标网',text:'尺寸与标注',panel:'附图与表格',base:'图签与图框'};
  function indexSheet(s){
    s.verts=c.references(s.model);
    s.hidden=new Set();
    s.layers=new Map();
    for(const o of s.model.items){
      if(!s.layers.has(o.layer))s.layers.set(o.layer,{key:o.layer,cat:c.category(o.layer,s.code),color:o.color,count:0});
      s.layers.get(o.layer).count++;
    }
  }
  function useDocument(current){
    const old=doc;
    if(!current?.imported||!current.sheets.length)throw Error('仅能打开已校验的本地出图。');
    if(current!==doc)for(const item of current.sheets)indexSheet(item);
    $('query').value='';
    if(document.fullscreenElement)document.exitFullscreen().catch(()=>{});
    const set=raw=>{
      doc=raw;sheets=doc.sheets;
      put('verified',sheets.length+(raw.pinned?' 张与独立摘要一致':' 张与所选清单一致'));
      mono=!!raw.monochrome;art.classList.toggle('mono',mono);pressed('mono',mono);
      select(0,[]);
    };
    try{
      $('root').hidden=false;
      set(current);
    }catch(error){
      if(old)set(old);
      else{doc=s=sheets=undefined;$('root').hidden=true}
      throw error;
    }
  }
  function draw(item){
    const [[x,y]]=item.points;
    let n;
    if(item.kind==='TEXT'){
      n=svg('text',{x:0,y:0,transform:'translate('+x+' '+y+') scale(.97 1)','text-anchor':item.anchor,
        'font-size':item.size,'font-weight':item.bold?700:400,'xml:space':'preserve',fill:item.color});
      n.textContent=item.value;
    }else{
      const fill=item.kind==='HATCH';
      n=item.kind==='CIRCLE'?svg('circle',{cx:x,cy:y,r:item.radius}):
        svg(item.closed?'polygon':'polyline',{points:item.points.map(pair=>pair.join(',')).join(' ')});
      attr(n,'fill',fill?item.color:'none');
      if(!fill){
        attr(n,'stroke',item.color);attr(n,'stroke-width',item.width);
        if(item.pattern.length)attr(n,'stroke-dasharray',item.pattern.join(' '));
      }
    }
    n.dataset.layer=item.layer;
    return n;
  }
  let doc,sheets,s,idx=0,nodes=[],hits=[],hitIndex=0,filtered=[],mono=false,snapping=true,measuring=false,measure=[],hover=null,mark=null;
  let width=0,height=0,fit=1,scale=1,tx=0,ty=0,preset='all',timer=null,raf=0;
  const seq={groups:new Map(),checks:new Map()};
  const pts=new Map();
  let gesture=null,reviewer=null;
  const toP=([x,y])=>[(x-tx)/scale,(y-ty)/scale], toV=([x,y])=>[x*scale+tx,y*scale+ty];
  function toast(message){
    clearTimeout(timer);put('toast',message);$('toast').hidden=false;
    timer=setTimeout(()=>{$('toast').hidden=true},3000);
  }
  function rail(open,search=false){
    open=!!open&&openRail.matches;
    $('rail').classList.toggle('on',open);$('scrim').hidden=!open;attr($('openRail'),'aria-expanded',open);
    $('desk').inert=open;
    if(search){$('query').focus();$('query').select()}
    else if(open)$('closeRail').focus();
  }
  function files(open){
    $('files').hidden=!open;attr($('filesBtn'),'aria-expanded',open);
  }
  function panel(open){
    $('panel').hidden=!open;attr($('layerBtn'),'aria-expanded',open);
    if(open){files(false);$('closePanel').focus()}
  }
  function downloads(){
    const target=$('files');target.replaceChildren();
    function link(file,type,name,base,cls){
      const a=make('a',undefined,cls);a.href=file.url;a.download=file.name||base+'.'+type;
      a.append(make('i',type.toUpperCase()),make('span',name),make('small',fmt(file.size)));
      a.onclick=()=>files(false);target.append(a);
    }
    for(const [type,title] of Object.entries({dwg:'CAD 原图',dxf:'CAD 交换图',pdf:'单张 PDF'})){
      if(s.files[type])link(s.files[type],type,title,s.code+'-'+s.project+'-'+s.title);
    }
    if(doc.full)link(doc.full,'pdf','整本图册','矿山工作台-'+sheets.length+'张CAD样图册-A3','all');
    if(doc.csv)link(doc.csv,'csv','断面索引','断面索引');
    target.append(make('p','下载保留原始图层和色彩，原幅打印请选择 A3 横向、实际大小。'));
  }
  function nav(){
    const el=$('sheetList'),q=$('query').value.trim();
    filtered=q?c.find(sheets,q):sheets.map(v=>({code:v.code,hits:[]}));
    $('clear').hidden=!q;$('keyHint').hidden=!!q;
    put('heading',q?'检索结果':'全部图纸');
    put('amount',filtered.length+' 张');
    el.replaceChildren();
    if(!filtered.length)el.append(make('div','未找到相符的图纸。试试 '+sheets[0].code+' 或图中文字。','empty'));
    for(const item of filtered){
      const i=sheets.findIndex(x=>x.code===item.code),r=sheets[i];
      const b=make('button'),mark=make('span',undefined,'ico'),text=make('span'),extra=make('span',undefined,'extra');
      attr(b,'aria-current',idx===i);b.dataset.code=r.code;
      mark.append(icon(r.symbol));
      extra.append(make('i',r.code),make('span',q&&item.hits.length?item.hits.length+' 处标注':
        r.code==='RD-03'?r.stationLabel:r.subject+' · '+c.ratio(r)));
      text.append(make('b',r.short),extra);b.append(mark,text);
      b.title=r.code+' · '+r.title;
      b.onclick=()=>{if(!q&&i===idx){rail(false);board.focus({preventScroll:true});return}select(i,item.hits)};el.append(b);
    }
  }
  function step(delta){
    if(sheets.length<2)return;
    if($('query').value)$('query').value='';
    select((idx+delta+sheets.length)%sheets.length);
  }
  function select(i,found=[]){
    if(i<0||i>=sheets.length)return;
    pts.clear();gesture=null;board.classList.remove('dragging');
    files(false);rail(false);if(openRail.matches)panel(false);
    idx=i;s=sheets[i];hits=found;hitIndex=0;
    measuring=false;measure=[];hover=null;mark=null;
    $('matches').hidden=true;
    put('title',s.title);put('code',s.code);put('subject',s.project);
    put('project','A3 横向');put('paperScale',c.ratio(s));
    $('paperScale').title=c.ratio(s);
    $('paperScale').parentElement.classList.toggle('profile',s.code==='RD-03');
    $('previous').disabled=$('next').disabled=sheets.length<2;
    $('previous').parentElement.hidden=sheets.length<2;
    $('title').title=s.title;
    $('subject').title=s.project;
    put('counter',String(i+1).padStart(2,'0')+' / '+String(sheets.length).padStart(2,'0'));
    document.title=s.code+' · '+s.title+' | 矿山工作台';
    attr(paper,'aria-label',s.title+' · '+s.project);$('measure').disabled=!s.model.box;
    $('measure').title=s.model.box?'量距（M）':s.code==='RD-03'?'横纵比例分别标注，不能测量模型距离':'原图为纸面毫米，不能测量模型距离';
    $('map').disabled=!s.model.box;
    nodes=s.model.items.map(draw);
    const fragment=document.createDocumentFragment();
    for(const n of nodes)fragment.append(n);
    art.replaceChildren(fragment);
    reviewer?.change();
    nav();downloads();readings();layerList();applyLayers();mode(false);resize();focusView('all');setXY();
    $('sheetList').querySelector('[aria-current=true]')?.scrollIntoView({block:'nearest'});
    if(hits.length)locate(0);
    board.focus({preventScroll:true});
  }
  function readings(){
    const rows=s.model.items.map((t,k)=>({v:t.value,k,layer:t.layer})).filter(r=>r.v&&
      ['PANEL_TEXT','LEGEND_TEXT','TABLE_TEXT','NOTES','DIM_LABEL','SUMMARY'].includes(r.layer));
    const selected=[];
    function field(label,offset=1,custom=label,unit=''){
      const index=rows.findIndex(r=>r.v===label),item=rows[index+offset];
      if(index<0||!item)return;
      selected.push({k:item.k,label:custom,value:item.v+unit});
    }
    if(s.code==='OP-01'){
      const start=rows.findIndex(r=>r.v==='级别');
      let n=0;
      if(start>=0)while(rows[start+4+4*n]?.v===String(n+1).padStart(2,'0')&&
          rows.slice(start+5+4*n,start+8+4*n).every(r=>/^-?[0-9.]+$/.test(r.v)))n++;
      if(n){field('级别',5,'首级坡顶',' m');field('级别',2+4*n,'末级坡脚',' m');field('级别',7,'首级高差',' m')}
    }else if(s.code==='OP-02'){
      const k=s.model.items.findIndex(t=>t.layer==='PIT_SECTION_ID'&&t.kind==='TEXT');
      selected.push({k,label:'剖切位置',value:s.model.items[k].value});
      field('水平跨度');field('高程范围');field('交线 / 线段');field('缺口 / 孤立触点',1,'缺口 / 触点');
    }else if(s.code==='UG-04'){
      const labels=['选中风路','','设施','位置占比','风量','相对方向'];
      const focus=s.model.items.map((t,k)=>({t,k})).filter(({t})=>t.layer==='VENT_REGISTER'&&
        t.kind==='TEXT'&&Math.abs(t.points[0][1]-196.8)<1e-5).sort((a,b)=>a.t.points[0][0]-b.t.points[0][0]);
      focus.forEach(({t,k},i)=>{
        if(labels[i])selected.push({k,label:labels[i],value:t.value+(i===4&&t.value!=='缺测'?' m³/s':'')});
      });
    }else if(s.code==='UG-03'){
      field('水平全宽');field('竖向全高');field('轮廓面积');
    }else if(s.code.startsWith('UG-')){
      field('水平投影长');field('轴线实长');field('起点至终点坡度',1,'起终点坡度');
    }else if(s.code==='RD-01'){
      field('桩号差');field('已建横断面',1,'已建断面',' 处');field('待核断面',1,'待核断面',' 处');
    }else if(s.code==='RD-03'){
      const labels=['当前桩号','断面序号','设计高程','原地面高程','地面减设计'];
      const readings=s.model.items.map((t,k)=>({t,k})).filter(({t})=>t.layer==='PROFILE_VALUE'&&t.kind==='TEXT')
        .sort((a,b)=>a.t.points[0][1]-b.t.points[0][1]);
      readings.forEach(({t,k},i)=>selected.push({k,label:labels[i],value:t.value+(i>=2&&t.value!=='缺测'?' m':'')}));
    }else if(s.code.startsWith('RD-02')){
      field('中桩高程 / m',1,'中桩高程',' m');field('高差 ΔZ',1,'左侧端点高差',' m');field('高差 ΔZ',2,'右侧端点高差',' m');
    }else{
      field('采场总数',1,'采场总数',' 个');field('主开拓实长 / m',1,'主开拓实长',' m');field('巷道实长 / m',1,'巷道实长',' m');
    }
    const airway=s.code==='UG-04'?null:s.model.items.find(t=>t.value&&t.layer==='PANEL_TEXT'&&/^V\d+\s/.test(t.value))?.value.match(/^V\d+/)?.[0];
    for(const id of ['factsDesk','factsPhone']){
      const box=$(id),h=make('h2');
      box.replaceChildren();
      h.append(icon('table'),make('b',airway?airway+' 读数':selected.length?'图上读数':'图纸信息'),make('span',selected.length?'点击定位原文':'A3 横向'));
      box.append(h);
      for(const {k,label,value} of selected){
        const b=make('button');b.title='定位 '+label;
        b.append(make('span',label),make('b',value),icon('loc'));
        b.onclick=()=>{hits=[k];hitIndex=0;rail(false);if(openRail.matches)panel(false);locate(0)};
        box.append(b);
      }
      if(!selected.length)box.append(make('div',s.dxf.entities+' 个图元 · '+s.dxf.layers+' 个图层 · '+c.ratio(s),'counts'));
      if(id==='factsPhone')box.append(make('p',s.caption));
    }
  }
  function layerList(){
    const layers=$('layers');layers.replaceChildren();seq.groups.clear();seq.checks.clear();
    for(const [cat,title] of Object.entries(cats)){
      const list=[...s.layers.values()].filter(x=>x.cat===cat);
      if(!list.length)continue;
      const group=make('details'),summary=make('summary',title),count=make('small');
      group.open=cat==='model'||cat==='focus';
      summary.append(count);group.append(summary);
      const keys=list.map(r=>r.key),all=make('button');
      if(cat!=='base'){
        all.onclick=e=>{
          e.preventDefault();const hide=keys.every(k=>!s.hidden.has(k));
          keys.forEach(k=>hide?s.hidden.add(k):s.hidden.delete(k));applyLayers();
        };
        summary.append(all);
      }
      seq.groups.set(cat,{keys,all,count});
      for(const r of list){
        const row=make('div',undefined,'row'),label=make('label'),box=make('input'),swatch=make('i',undefined,'swatch');
        box.type='checkbox';box.disabled=cat==='base';box.dataset.layer=r.key;seq.checks.set(r.key,box);
        box.onchange=()=>{box.checked?s.hidden.delete(r.key):s.hidden.add(r.key);applyLayers()};
        swatch.style.backgroundColor=r.color;
        label.append(box,swatch,make('span',layerTitle(r.key)));
        row.title=r.key;row.append(label,make('code',String(r.count)));
        if(cat!=='base'){
          const only=make('button',undefined,'icon');only.append(icon('eye'));only.title='单独查看 '+layerTitle(r.key);
          attr(only,'aria-label',only.title);
          only.onclick=()=>{
            const normal=k=>k.replace(/^FILL_/,'');
            const remove=[...s.layers.values()].filter(x=>x.cat!=='base'&&normal(x.key)!==normal(r.key));
            const restore=remove.length===s.hidden.size&&remove.every(x=>s.hidden.has(x.key));
            s.hidden=restore?new Set():new Set(remove.map(t=>t.key));applyLayers();
          };
          row.append(only);
        }
        group.append(row);
      }
      layers.append(group);
    }
  }
  function applyLayers(){
    if(mark&&s.hidden.has(mark.layer)){mark=null;$('matches').hidden=true;}
    let active=0;
    for(const [k,box] of seq.checks)box.checked=!s.hidden.has(k);
    for(const {keys,all,count} of seq.groups.values()){
      const n=keys.filter(k=>!s.hidden.has(k)).length;
      count.textContent=n+'/'+keys.length;all.textContent=n===keys.length?'隐藏':'显示';
    }
    for(const n of nodes){
      const visible=!s.hidden.has(n.dataset.layer);n.style.display=visible?'':'none';
      if(visible)active++;
    }
    if(hover?.layer&&s.hidden.has(hover.layer))hover=null;
    const saved=c.reattach(measure,s.verts,s.hidden);
    if(measure.length&&!saved.length)toast('捕捉点已隐藏，量距已清除');
    measure=saved;
    put('countLayers',(s.layers.size-s.hidden.size)+' / '+s.layers.size);
    put('note',s.hidden.size?'已隐藏 '+s.hidden.size+' 层 · 显示 '+active+' 个图元':s.caption);
    $('note').title=s.caption;
    $('layerBtn').title='图层（L） · '+(s.layers.size-s.hidden.size)+' / '+s.layers.size;
    reviewer?.syncHidden();setXY();overlayDraw();
  }
  function mask(f){
    s.hidden=new Set([...s.layers.values()].filter(r=>r.cat!=='base'&&f(r)).map(r=>r.key));
    applyLayers();
  }
  function apply(){
    if(!s)return;
    hover=null;setXY();
    tx=clamp(tx,Math.min(width*.5,width*.18)-420*scale,width*.82);
    ty=clamp(ty,height*.18-297*scale,height*.82);
    paper.style.left=tx+'px';paper.style.top=ty+'px';
    paper.style.width=420*scale+'px';paper.style.height=297*scale+'px';
    put('scale',Math.round(100*scale/fit)+'%');
    $('zoomIn').disabled=scale>=fit*19.99;$('zoomOut').disabled=scale<=fit*.651;
    pressed('whole',preset==='all');pressed('map',preset==='map');
    overlayDraw();
  }
  function focusView(name='all'){
    const box=name==='map'?s.model.box:[0,0,420,297];
    if(!box)return;
    preset=name;
    const space=width<540?9:22;
    scale=name==='all'?fit:Math.min((width-space*2)/(box[2]-box[0]+7),(height-space*2)/(box[3]-box[1]+7));
    tx=width/2-(box[0]+box[2])/2*scale;
    ty=height/2-(box[1]+box[3])/2*scale;
    apply();
  }
  function resize(){
    const w=board.clientWidth,h=board.clientHeight;
    if(!s||!w||!h)return;
    const center=toP([width/2,height/2]),rel=scale/fit;
    width=w;height=h;
    const space=w<550?8:Math.min(24,Math.max(12,h*.03));
    fit=Math.max(.12,Math.min((w-space*2)/420,(h-space*2)/297));
    if(preset)focusView(preset);
    else{
      scale=clamp(rel,.65,20)*fit;
      tx=w/2-center[0]*scale;ty=h/2-center[1]*scale;apply();
    }
  }
  function zoom(factor,p=[width/2,height/2]){
    const at=toP(p);preset='';
    scale=clamp(scale*factor,.65*fit,20*fit);tx=p[0]-at[0]*scale;ty=p[1]-at[1]*scale;
    apply();
  }
  function locate(offset){
    if(!hits.length)return;
    if(measuring||reviewer?.active())mode(false);
    hitIndex=(hitIndex+offset+hits.length)%hits.length;
    const id=hits[hitIndex],item=s.model.items[id],n=nodes[id];
    if(s.hidden.delete(item.layer))applyLayers();
    const b=n.getBBox(),[x,y]=item.points[0];
    mark={x:x+b.x*.97,y:y+b.y,w:Math.max(2,b.width*.97),h:Math.max(1,b.height),layer:item.layer};
    preset='';scale=clamp(Math.min(width*.59/mark.w,32/mark.h),fit*1.45,fit*8);
    tx=width/2-(mark.x+mark.w/2)*scale;ty=height/2-(mark.y+mark.h/2)*scale;
    put('hitCount',(hitIndex+1)+' / '+hits.length);
    $('matches').hidden=false;$('nextMark').disabled=$('prevMark').disabled=hits.length===1;
    apply();setXY();
  }
  function unmark(){
    mark=null;hits=[];$('matches').hidden=true;overlayDraw();
  }
  function setXY(p){
    const v=p?c.world(s.model,p):null;
    $('infoLine').hidden=!!v;$('xy').hidden=!v;
    if(v){
      const labels=c.axes(s.code);
      put('xy',labels[0]+' '+fixed(v[0])+'   '+labels[1]+' '+fixed(v[1])+' m');
    }
  }
  function mode(enable){
    reviewer?.leave();
    measuring=!!enable&&!!s.model.box;
    measure=[];hover=null;if(measuring)unmark();
    board.classList.toggle('measuring',measuring);
    $('desk').classList.toggle('inTool',measuring);
    $('strip').hidden=$('frameNote').hidden=!measuring;
    put('frameNote',s.code==='UG-04'?'主图平面投影 · 仅吸附风路轴线端点':
      s.code==='OP-02'?'主图 E、Z 等比 · 仅吸附剖面交线顶点':
      s.code==='RD-01'?'仅左侧路线平面可量距':'仅限主图坐标框内 · 结果供读图参考');
    pressed('pan',!measuring);pressed('measure',measuring);
    // The mobile facts panel changes the board bounds before ResizeObserver runs.
    if(board.clientWidth!==width||board.clientHeight!==height)resize();
    else overlayDraw();
  }
  function renderHint(dist){
    if(!measuring)return;
    const p=$('hint');p.replaceChildren();
    if(dist){
      const a=c.axes(s.code);
      p.append(make('b',fixed(dist.length)+' m'));
      if(width>560)p.append('   Δ'+a[0]+' '+fixed(dist.dx)+'   Δ'+a[1]+' '+fixed(dist.dy));
      else if(measure.length===2)p.append(' · 再点重测');
    }else p.append(measure.length?'选取第二点':'在主图上选取起点');
    $('erase').disabled=!measure.length;
  }
  function overlayDraw(){
    reviewer?.pairReady();
    cancelAnimationFrame(raf);
    raf=requestAnimationFrame(()=>{
      overlay.replaceChildren();
      if(!s)return;
      if(mark){
        const [x,y]=toV([mark.x,mark.y]);
        overlay.append(svg('rect',{x:x-5,y:y-4,width:mark.w*scale+10,height:mark.h*scale+8,rx:3,
          stroke:'#a85008','stroke-width':1.5,fill:'#ffd34e','fill-opacity':.29}));
      }
      if(!measuring)return;
      const b=s.model.box,[x1,y1]=toV(b),[x2,y2]=toV(b.slice(2));
      overlay.append(svg('rect',{x:x1,y:y1,width:x2-x1,height:y2-y1,fill:'none',stroke:'#088d80','stroke-width':1.5,'stroke-dasharray':'6 5'}));
      const picks=measure.slice();
      if(hover&&measure.length<2)picks.push(hover);
      const ends=picks.map(r=>toV(r.p));
      const distance=picks.length===2?c.distance(s.model,picks[0].p,picks[1].p):null;
      if(distance){
        const [[x1,y1],[x2,y2]]=ends;
        overlay.append(svg('line',{x1,y1,x2,y2,stroke:'white','stroke-width':5,'stroke-opacity':.94}),
          svg('line',{x1,y1,x2,y2,stroke:'#b3500a','stroke-width':2.5,'stroke-dasharray':measure.length===2?'none':'7 3'}));
        const txt=fixed(distance.length)+' m',w=Math.max(76,txt.length*8+18);
        const x=clamp((x1+x2)/2,w/2+6,width-w/2-6),y=clamp((y1+y2)/2-27,43,height-86);
        const caption=svg('text',{x,y:y+4});caption.textContent=txt;
        overlay.append(svg('rect',{x:x-w/2,y:y-13,rx:5,width:w,height:26,fill:'#893d06'}),caption);
      }
      ends.forEach(([x,y],i)=>{
        const r=picks[i],color=i>=measure.length?'#006e64':'#a3480c';
        overlay.append(svg('circle',{cx:x,cy:y,r:5,stroke:'white','stroke-width':2,fill:color}));
        if(r.layer)overlay.append(svg('rect',{x:x-8,y:y-8,width:16,height:16,fill:'none',stroke:color,'stroke-width':1.5}));
      });
      renderHint(distance);
    });
  }
  function choose(p){
    if(!c.inside(p,s.model.box))return null;
    return (snapping&&c.snap(p,s.verts,9/scale,s.hidden))||{p};
  }
  function addPoint(p){
    const r=choose(p);
    if(!r){toast('请在绿色坐标框内选点。');return;}
    if(measure.length===2)measure=[];
    if(measure.length&&c.distance(s.model,measure[0].p,r.p).length<.0005){toast('两点重合，请另选终点。');return;}
    measure.push(r);hover=null;setXY(r.p);overlayDraw();
  }
  function pointer(e){
    const bounds=board.getBoundingClientRect();
    return [e.clientX-bounds.left,e.clientY-bounds.top];
  }
  function startPinch(){
    const [a,b]=Array.from(pts.values()),mid=[(a[0]+b[0])/2,(a[1]+b[1])/2];
    gesture={pinch:true,span:Math.max(1,Math.hypot(a[0]-b[0],a[1]-b[1])),at:toP(mid),scale};
    hover=null;
  }
  function start(){
    const filter=()=>{unmark();nav()};
    $('query').oninput=filter;
    $('query').onkeydown=e=>{
      if(e.isComposing)return;
      if(e.key==='Enter'&&filtered.length){
        e.preventDefault();
        const row=filtered[0];select(sheets.findIndex(d=>d.code===row.code),row.hits);
      }else if(e.key==='Escape'){e.preventDefault();e.stopPropagation();$('query').value='';filter();rail(false);board.focus()}
    };
    on('clear',()=>{$('query').value='';filter();$('query').focus()});
    on('filesBtn',()=>files($('files').hidden));
    on('openRail',()=>rail(true));on('closeRail',()=>{rail(false);$('openRail').focus()});
    on('scrim',()=>rail(false));
    openRail.addEventListener('change',()=>rail(false));
    on('previous',()=>step(-1));on('next',()=>step(1));
    on('pan',()=>mode(false));on('measure',()=>{if(openRail.matches)panel(false);mode(!measuring)});
    on('whole',()=>focusView());on('map',()=>focusView('map'));
    on('zoomOut',()=>zoom(1/1.28));on('zoomIn',()=>zoom(1.28));on('scale',()=>focusView());
    on('mono',()=>{mono=!mono;art.classList.toggle('mono',mono);pressed('mono',mono)});
    on('layerBtn',()=>panel($('panel').hidden));
    on('closePanel',()=>{panel(false);$('layerBtn').focus()});
    on('showAll',()=>mask(()=>false));
    on('lines',()=>mask(r=>r.key.startsWith('FILL_')));
    on('simple',()=>mask(r=>r.key.startsWith('FILL_')||['text','terrain','panel'].includes(r.cat)));
    on('snap',()=>{snapping=!snapping;pressed('snap',snapping);hover=null;overlayDraw()});
    on('endMeasure',()=>mode(false));on('erase',()=>mode(true));
    on('nextMark',()=>locate(1));on('prevMark',()=>locate(-1));on('dismissHit',()=>{unmark();focusView()});
    on('expand',async()=>{
      try{
        if(document.fullscreenElement)await document.exitFullscreen();
        else await $('desk').requestFullscreen();
      }catch{toast('浏览器当前不允许全屏。')}
    });
    if(!document.fullscreenEnabled)$('expand').hidden=true;
    document.addEventListener('fullscreenchange',()=>{
      const full=!!document.fullscreenElement;
      $('expand').replaceChildren(icon(full?'exit':'expand'));
      $('expand').title=full?'退出全屏':'全屏查看';
      attr($('expand'),'aria-label',$('expand').title);
      resize();
    });
    document.addEventListener('pointerdown',e=>{
      document.body.classList.remove('keys');
      clearTimeout(timer);$('toast').hidden=true;
      if(!$('download').contains(e.target))files(false);
      if(!$('panel').hidden&&matchMedia('(max-width:1030px)').matches&&board.contains(e.target))panel(false);
    });
    document.addEventListener('focusin',e=>{if(!$('download').contains(e.target))files(false)});
    board.addEventListener('wheel',e=>{
      if(e.target.closest('#strip,#matches,#objectBar'))return;
      e.preventDefault();hover=null;
      const d=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?height:1);
      zoom(Math.exp(-clamp(d,-450,450)*.00175),pointer(e));
    },{passive:false});
    board.onpointerdown=e=>{
      if(e.target.closest('#strip,#matches,#objectBar')||e.button>1||pts.size>=2)return;
      const a=pointer(e);
      pts.set(e.pointerId,a);
      board.setPointerCapture(e.pointerId);
      if(pts.size===2){startPinch();return}
      gesture={a,tx,ty,moved:false,click:e.button===0};board.focus({preventScroll:true});
    };
    board.onpointermove=e=>{
      if(!pts.has(e.pointerId)){
        if(pts.size||e.target.closest('#strip,#matches,#objectBar'))return;
        const p=toP(pointer(e));
        hover=measuring&&measure.length<2?choose(p):null;
        setXY(hover?.p||p);if(measuring)overlayDraw();
        return;
      }
      const a=pointer(e);pts.set(e.pointerId,a);
      if(!gesture)return;
      if(gesture.pinch&&pts.size===2){
        const [l,r]=Array.from(pts.values()),k=gesture.at;
        preset='';scale=clamp(gesture.scale*Math.hypot(l[0]-r[0],l[1]-r[1])/gesture.span,fit*.65,fit*20);
        tx=(l[0]+r[0])/2-k[0]*scale;ty=(l[1]+r[1])/2-k[1]*scale;apply();return;
      }
      const dx=a[0]-gesture.a[0],dy=a[1]-gesture.a[1];
      if(Math.hypot(dx,dy)>4)gesture.moved=true;
      if(gesture.moved){
        board.classList.add('dragging');hover=null;preset='';tx=gesture.tx+dx;ty=gesture.ty+dy;apply();setXY(toP(a));
      }
    };
    const release=e=>{
      if(!pts.has(e.pointerId))return;
      pts.delete(e.pointerId);
      if(pts.size){
        gesture={a:[...pts.values()][0],tx,ty,moved:true,click:false};
      }else{
        if(e.type==='pointerup'&&gesture?.click&&!gesture.moved){
          if(measuring)addPoint(toP(pointer(e)));
          else if(reviewer?.active())reviewer.at(toP(pointer(e)));
        }
        gesture=null;board.classList.remove('dragging');
      }
    };
    board.onpointerup=board.onpointercancel=board.onlostpointercapture=release;
    board.onpointerleave=()=>{hover=null;setXY();if(measuring)overlayDraw()};
    board.ondblclick=e=>{
      if(!measuring&&!reviewer?.active()&&!e.target.closest('#strip,#matches,#objectBar'))zoom(1.8,pointer(e));
    };
    document.addEventListener('keydown',e=>{
      if(e.key==='Tab')document.body.classList.add('keys');
      if(e.isComposing||e.defaultPrevented||e.ctrlKey||e.altKey||e.metaKey||document.querySelector('dialog[open]'))return;
      if(e.key==='Escape'){
        if(!$('files').hidden){files(false);$('filesBtn').focus()}
        else if($('rail').classList.contains('on')){rail(false);$('openRail').focus()}
        else if(!$('panel').hidden){panel(false);$('layerBtn').focus()}
        else if(measuring||reviewer?.active())mode(false);
        else if(mark){unmark();focusView()}
        else focusView();
        return;
      }
      if(e.target.tagName==='INPUT')return;
      if(e.key==='/'&&!document.fullscreenElement){e.preventDefault();rail(true,true);return}
      if($('rail').classList.contains('on')||!$('files').hidden)return;
      const k=e.key.toLowerCase();
      const action={pageup:'previous',pagedown:'next',m:'measure',i:'inspect',r:'notes',d:'diffOpen',h:'pan',l:'layerBtn',b:'mono',f:'whole',
                   g:'map','+':'zoomIn','=':'zoomIn','-':'zoomOut','0':'whole'}[k];
      if(action){e.preventDefault();$(action).click();return}
      if(/^[1-9]$/.test(k)&&Number(k)<=sheets.length){e.preventDefault();if(Number(k)-1!==idx)select(Number(k)-1);return}
      if(e.target===board&&['arrowleft','arrowright','arrowup','arrowdown'].includes(k)){
        e.preventDefault();preset='';tx+=k==='arrowleft'?45:k==='arrowright'?-45:0;
        ty+=k==='arrowup'?45:k==='arrowdown'?-45:0;apply();
      }
    });
    new ResizeObserver(resize).observe(board);
  }
  try{
    c.check(globalThis.crypto?.subtle,'请使用近期版本的 Chrome 或 Edge 打开此文件。');
    reviewer=installReadings?.({c,resize,svg,icon,make,fixed,rail,layerTitle,toast,mode,unmark,select,panel,applyLayers,files,
      get:()=>({doc,s,scale,measuring,measure}),
      fitObjects(points){
        if(!points.length)return;
        let [x0,y0]=points[0],x1=x0,y1=y0;
        for(const [x,y] of points){
          x0=Math.min(x,x0);x1=Math.max(x,x1);y0=Math.min(y,y0);y1=Math.max(y,y1);
        }
        const h=Math.max(36,height-(width<520?154:112));
        preset='';scale=clamp(Math.min((width-46)/Math.max(.001,x1-x0),h/Math.max(.001,y1-y0)),fit*.65,fit*20);
        tx=width/2-(x0+x1)/2*scale;ty=height/2-(y0+y1)/2*scale-Math.min(height*.12,width<520?32:18);apply();
      },
      restorePair(points){
        panel(false);mode(true);measure=points;
        resize();overlayDraw();
      }
    });
    let started=false;
    connect({c,current:()=>doc,toast,rail,files,load(next){
      useDocument(next);
      if(!started){start();started=true}
      $('loading').hidden=true;
      board.focus({preventScroll:true});
    }});
  }catch(error){
    $('root').hidden=true;put('loadNote',String(error.message||error).slice(0,160));console.error(error);
  }
}
module.exports=startViewer;
