/* An overview previews a revision. Only an explicit Open action can leave
   this page. Display rows carry verified IDs, never inferred file paths. */
(()=>{
'use strict';
const code=id=>'V'+String(id).padStart(3,'0');
const fold=s=>String(s).normalize('NFKC').trim().toLocaleLowerCase();
function resumeCandidate(work,group,entries,ref){
  if(!ref||ref.project!==group.name||ref.workspace!==work||!work||!group.sessions.includes(ref.item)||
     !Number.isSafeInteger(ref.selection)||ref.selection<1)return null;
  return entries.find(e=>e.session===ref.item&&e.revision===ref.revision)||null;
}
function contains(row,query,type){
  const text=fold(row.session+' '+type+' 第'+row.no+'版');
  return fold(query).split(/\s+/).every(q=>text.includes(q));
}
function show(page,config){
  const {group:g,entry,recent,home,call,sessionKind,icon,esc,identity,actions,note,path,prior,marks}=config;
  let selected=entry;
  const mark=resumeCandidate(home.workspace_id,g,recent,prior);
  const hint='拖动旋转，右拖平移。点选后可用滚轮缩放，双击复位。';
  const tool=(cls,ico,title)=>'<button class="'+cls+'" type="button" aria-label="'+title+'" title="'+title+'">'+icon(ico)+'</button>';
  const tile=(s,i)=>{
    const name=esc(s.session),type=sessionKind(s);
    const glyph=type==='通风网络'?'wind':type==='报告井巷'?'doc':type==='设计方案'?'pen':'cube';
    const stamp=esc((s.at||'').slice(5,16).replace('T',' '));
    return '<div class="hp-record"><button type="button" class="hp-activity" data-do="pc-resume" data-irow="'+i+'" title="打开 '+name+'">'+
      '<span class="hp-icon" data-kind="'+glyph+'">'+icon(glyph)+'</span><span class="hp-name"><b>'+name+
      '</b><small>'+esc(type)+' · 第 '+s.no+' 版<time>'+stamp+'</time></small></span></button>'+
      '<button type="button" class="hp-look" data-look="'+i+'" aria-label="预览 '+name+'" title="只预览 '+name+'">'+
      icon('eye')+'<span>预览</span></button></div>';
  };
  const preview='<section class="hp-preview" id="hpPreview" aria-label="井巷轴线预览">'+
    '<div class="hp-plot"><canvas tabindex="0" title="'+hint+'" aria-label="井巷预览。方向键旋转，加减号缩放，Home 复位，Enter 打开方案。"></canvas></div>'+
    '<div class="hp-cover-top"><div class="hp-heading"><div class="hp-overline"><i></i>井巷预览<span id="hpKind"></span></div>'+
    '<h2 id="hpSession"></h2></div><div class="hp-orbit">'+tool('hp-turn','sync','旋转 90 度')+tool('hp-reset','aim','恢复视角')+tool('hp-fold','down','收起预览')+'</div></div>'+
    '<div class="hp-zooms">'+tool('hp-plus','plus','放大')+tool('hp-minus','minus','缩小')+'</div>'+
    '<div class="hp-cover-bottom"><div class="hp-reading" aria-live="polite"><div class="hp-caption"></div>'+
    '<span class="hp-guide">拖动旋转 · 单击选择巷道</span></div>'+
    '<div class="hp-hot"><button type="button" class="hp-cycle" hidden></button>'+tool('hp-clear','x','取消选择')+
    '<button type="button" id="hpDetail" aria-pressed="false" hidden></button>'+
    '<button type="button" data-do="pc-resume" id="hpOpen">'+icon('pen')+'<span>打开方案</span>'+icon('right')+'</button></div></div></section>';
  const kinds=Array.from(new Set(recent.map(sessionKind)));
  const filter=kinds.length>1?'<select id="hpFilter" aria-label="按方案类型筛选"><option value="">全部类型</option>'+
    kinds.map(k=>'<option value="'+esc(k)+'">'+esc(k)+' · '+recent.filter(s=>sessionKind(s)===k).length+'</option>').join('')+'</select>':'';
  const more=recent.length>1?'<div class="hp-search">'+icon('search')+'<input type="search" id="hpSearch" aria-label="筛选井巷方案" placeholder="搜索方案或版本" title="按名称或版本筛选，按 ↓ 逐项预览">'+filter+'</div>':'';
  const compare=recent.length>1?'<button type="button" id="hpMatch" disabled aria-pressed="false">'+icon('layers')+'<span>方案对照</span></button>':'';
  const findSegments='<button type="button" id="hpFindSegments" title="按 V 号、节点和标高找巷段（/）" disabled>'+icon('aim')+'<span>找巷段</span></button>';
  const list='<aside class="hp-aside"><div class="hp-subhead"><h2>最近方案</h2><small id="hpTotal">'+recent.length+' 个方案</small>'+
    '<button class="hp-find" type="button" hidden>'+icon('aim')+'<span>找预览</span></button>'+findSegments+compare+'</div>'+
    more+'<div class="hp-recents">'+recent.map(tile).join('')+
    '<div id="hpEmpty" hidden>没有匹配的方案<button type="button" id="hpResetSearch">清除筛选</button></div></div></aside>';
  page.innerHTML='<div class="hp-page hp-dashboard"><header class="hp-intro">'+identity+'<div class="hp-links">'+actions+'</div></header>'+note+
    '<div class="hp-board">'+preview+list+'</div><section class="hp-continue" hidden><h2>继续查看</h2><div id="hpTrail"></div></section>'+path+'</div>';
  const $=s=>page.querySelector(s);
  const root=$('#hpPreview'),action=$('#hpOpen'),trail=$('#hpTrail'),search=$('#hpSearch');
  const rows=Array.from(page.querySelectorAll('.hp-record')),kind=$('#hpFilter');
  function clear(){if(kind)kind.value='';search.value='';search.oninput();}
  const bind=(button,row,id)=>{
    Object.assign(button.dataset,{id:row.session,revision:row.revision,workspace:home.workspace_id,airway:id?String(id):''});
  };
  const atlasGet=window.MineAtlas.book(home,g.name,recent,call);
  const atlas=window.MineAtlas.attach({page,root,rows,entries:recent,get:atlasGet,icon,bind});
  const segments=window.MineSegments.create({page,root,rows,icon,esc,action,exitAtlas:atlas.exit});
  const pane=$('.hp-recents'),find=$('.hp-find'),fold=$('.hp-fold');
  function expand(open){
    root.classList.toggle('folded',!open);
    fold.setAttribute('aria-expanded',open);
    fold.setAttribute('aria-label',fold.title=open?'收起预览':'展开预览');
  }
  expand(true);
  fold.onclick=()=>expand(root.classList.contains('folded'));
  function pointToPreview(scroll=false){
    const record=rows[recent.indexOf(selected)];
    if(!record)return;
    if(scroll){
      if(record.hidden&&search)clear();
      const b=record.getBoundingClientRect(),p=pane.getBoundingClientRect();
      if(b.top<p.top-1||b.bottom>p.bottom+1)pane.scrollTop+=b.top-p.top-(p.height-b.height)/2;
    }
    const r=record.getBoundingClientRect(),p=pane.getBoundingClientRect();
    find.hidden=!record.hidden&&r.top>=p.top-1&&r.bottom<=p.bottom+1;
    find.title='在列表中定位 '+selected.session;
    $('#hpTotal').hidden=!find.hidden&&!search?.value;
  }
  find.onclick=()=>pointToPreview(true);
  pane.addEventListener('scroll',()=>pointToPreview(),{passive:true});
  function onPick(id){
    const label=id?'定位 '+code(id):'打开方案';
    action.querySelector('span').textContent=label;
    action.title=label+' · '+selected.session;
    $('.hp-clear').hidden=!id;const guide=$('.hp-guide');
    guide.textContent=id?'已选 '+code(id)+' · '+selected.session:'拖动旋转 · 单击选择巷道';
    guide.title=id?guide.textContent:hint;
    bind(action,selected,id);segments.modelPick(id);
  }
  function orient(pose){
    action._pose=pose;
    const peer=$('#hpVisit');if(peer)peer._pose=pose;
  }
  function change(row,scroll=false){
    orient(null);
    segments.reset();atlas.reset?.(row);
    selected=row;onPick(null);$('.hp-cycle').hidden=true;
    $('#hpKind').textContent=sessionKind(row)+' · 第 '+row.no+' 版';
    $('#hpSession').textContent=row.session;$('#hpSession').title=row.session;
    root.dataset.session=row.session;
    for(const [i,record] of rows.entries()){
      const active=recent[i]===row;
      record.classList.toggle('is-preview',active);
      const btn=record.querySelector('.hp-look');
      btn.setAttribute('aria-pressed',String(active));
      btn.title=active?'正在预览 '+row.session:'预览 '+recent[i].session;
      btn.querySelector('span').textContent=active?'预览中':'预览';
    }
    const last=trail.querySelector('[data-do=pc-resume]');
    if(last){
      const same=row===mark;
      last.classList.toggle('hp-elsewhere',!same);
      last.querySelector('small').textContent=same?'上次查看 · 当前方案':'上次查看 · 其他方案';
    }
    pointToPreview(true);
    window.MineCover.preview(root,g.name,row,call,home,{onPick,orient,open:()=>action.click(),
      preload:recent.length>1?()=>atlasGet(row):null,
      ready:handle=>{segments.prepare(handle);atlas.ready?.(handle);},
      resize:()=>{segments.resized();if(!$('.hp-dashboard').hasAttribute('data-segments'))pointToPreview();},
      branch:segments.branch,release:segments.release,exit:atlas.exit,locate:atlas.locate,pin:atlas.pin});
    if(scroll&&root.getBoundingClientRect().top<page.getBoundingClientRect().top)
      root.scrollIntoView({block:'nearest'});
  }
  rows.forEach((record,i)=>{
    const row=recent[i];
    bind(record.querySelector('.hp-activity'),row);
    record.querySelector('.hp-look').onclick=()=>{
      expand(true);
      if(selected!==row||root.dataset.ready==='error')change(row,true);
      else if(root.getBoundingClientRect().top<page.getBoundingClientRect().top)root.scrollIntoView({block:'nearest'});
    };
  });
  if(search){
    search.oninput=()=>{
      let n=0;
      rows.forEach((record,i)=>{
        const row=recent[i];
        record.hidden=!!(kind?.value&&kind.value!==sessionKind(row))||!contains(row,search.value,sessionKind(row));
        record.querySelector('.hp-activity').hidden=record.hidden;
        if(!record.hidden)n++;
      });
      $('#hpEmpty').hidden=!!n;
      atlas.filtered?.();pointToPreview();
      $('#hpTotal').textContent=(n===recent.length?'':n+' / ')+recent.length+' 个方案';
    };
    if(kind)kind.onchange=search.oninput;
    $('#hpResetSearch').onclick=()=>{clear();search.focus();};
    $('.hp-aside').addEventListener('keydown',e=>{
      if(e.isComposing||e.keyCode===229||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||e.defaultPrevented||
        $('.hp-dashboard').matches('[data-matching],[data-segments]'))return;
      const from=e.target.closest('.hp-record');
      if(e.target!==search&&!from)return;
      if(e.key==='Escape'){e.preventDefault();clear();search.focus();return;}
      const shown=rows.filter(r=>!r.hidden);
      if(e.key==='Enter'&&e.target===search&&shown.length===1){e.preventDefault();shown[0].querySelector('.hp-look').click();return;}
      if(e.key!=='ArrowDown'&&e.key!=='ArrowUp')return;
      e.preventDefault();
      const i=shown.indexOf(from)+(e.key==='ArrowDown'?1:-1);
      if(i<0)return search.focus();
      const next=shown[i];
      if(next){
        next.querySelector('.hp-look').focus();
        if(recent[rows.indexOf(next)]!==selected)change(recent[rows.indexOf(next)]);
      }
    });
  }
  const card=(title,subtitle,name,ico)=>{
    const item=document.createElement('button');item.type='button';item.className='hp-saved';item.title=title+' · '+subtitle;
    item.innerHTML='<span class="hp-mini">'+(ico?icon(ico):'')+'</span><span class="hp-saved-text"><small>'+esc(name)+
      '</small><b>'+esc(title)+'</b><span>'+esc(subtitle)+'</span></span>'+icon('right');
    trail.append(item);return item;
  };
  if(mark){
    const b=card(mark.session,code(prior.selection)+' · 巷道编辑 · 第 '+mark.no+' 版','上次查看','aim');
    bind(b,mark,prior.selection);b.dataset.do='pc-resume';b._camera=prior;
  }
  for(const [index,saved] of marks.entries()){
    const {frame,i,session,stage}=saved,[title,sub]=window.MineMarks.describe(frame);
    const b=card(title,sub,'视点 '+(i+1)+' · '+(session||stage),'');
    b.querySelector('.hp-mini').append(window.MineMarks.thumbnail(frame.image));
    b.dataset.do='pc-viewmark';b.dataset.jumpMark=String(index);b._savedMark=saved;
  }
  if(trail.childElementCount)$('.hp-continue').hidden=false;
  page.scrollTop=0;
  change(entry);
}
window.MineLanding={show,resumeCandidate,contains};
})();


// Module-driven project cover. It only requests data from the verified project model reader.
window.MineSurface=(()=>{
'use strict';
function geometry(data,physical=false){
  const styles=Object.create(null);
  const colors=['#71dbc8','#e5aa69','#84bef6','#bf98dd','#8eb792','#fdc086','#88b6c3'];
  const layers=window.MineCover.layerNames(data.layers,physical).map((l,i)=>{
    const key='L'+i;
    styles[key]=[l.displayName,/^#[0-9a-f]{6}$/i.test(l.color)?l.color:colors[i%colors.length]];
    return {...l,originalLayer:l.layer,layer:key};
  });
  return {styles,layers};
}
function shade(scene,pit=false){
  for(const o of scene.objects||[])if(o.isMesh&&o.material){
    o.material.polygonOffset=true;o.material.polygonOffsetFactor=1;o.material.polygonOffsetUnits=1;
  }
  if(pit){scene.yaw=-1.09;scene.pitch=.91;scene.fit();}
}
const guides={
  pit:['采场台阶','切换到俯视，对照平台边线与坡道。','layers'],
  road:['运输道路','沿中线从厂区追踪到坑底。','road'],
  geology:['地形与矿体','切换图层，观察矿体的位置与倾向。','cube'],
  industrial:['工业场地','查看场地、设施与道路的连接。','folder'],
  dump:['排土场','对照堆排范围和场地地形。','layers'],
  drainage:['排水工程','查看沟渠与场地的相对位置。','path'],
  reclamation:['土地复垦','查看复垦范围与地形。','layers']
};
function show(page,{g,actions,modules,identity,note,path,call,icon,esc,active}){
  const tool=(cls,ico,title)=>'<button class="'+cls+'" type="button" aria-label="'+title+'" title="'+title+'">'+icon(ico)+'</button>';
  const modulesOf=Object.keys(guides).map(id=>modules.find(m=>m.id===id)).filter(Boolean);
  const views=modulesOf.reduce((sum,m)=>sum+(m.views?.length||0),0);
  const cards=modulesOf.map(m=>{
    const [title,hint,glyph]=guides[m.id];
    return '<button type="button" class="hp-module" data-do="pc-m-'+m.id+'" data-module-id="'+m.id+'">'+
      '<span class="hp-icon" data-kind="'+glyph+'">'+icon(glyph)+'</span><span><b>'+title+'</b><small>'+hint+'</small></span>'+
      '<span class="hp-layer-count">'+m.count+' 层</span>'+icon('right')+'</button>';
  }).join('');
  page.innerHTML='<div class="hp-page hp-dashboard surface-dash"><header class="hp-intro">'+identity+
    '<div class="hp-links">'+actions+'</div></header>'+note+'<div class="hp-board">'+
    '<section class="hp-preview" id="hpPreview" data-ready="loading" aria-label="全矿预览">'+
    '<div class="hp-cover-top"><div class="hp-heading"><div class="hp-overline"><i></i>全矿预览<span> · 虚构模型</span></div>'+
    '<h2 id="hpSession">露天采场与地表设施</h2></div><div class="hp-orbit">'+
    tool('hp-turn','sync','旋转 90 度')+tool('hp-reset','aim','恢复视角')+tool('hp-fold','down','收起预览')+'</div></div>'+
    '<div class="hp-plot" tabindex="0" aria-label="露天模型。方向键旋转，加减键缩放，Home 复位，Enter 查看全矿。">'+
    '<div id="hpSurface"></div><span id="hpSurfaceScale"></span></div>'+
    '<div class="hp-zooms">'+tool('hp-plus','plus','放大')+tool('hp-minus','minus','缩小')+'</div>'+
    '<div class="hp-cover-bottom"><div class="hp-reading" aria-live="polite"><div class="hp-caption">正在读取模型</div>'+
    '<span class="hp-guide">拖动旋转 · 点选查看图层</span></div><div class="hp-hot">'+
    '<button id="hpOpen" type="button" data-do="pc-full">'+icon('cube')+'查看全矿'+icon('right')+'</button></div></div></section>'+
    '<aside class="hp-aside"><div class="hp-subhead"><h2>读图练习</h2><small>'+modulesOf.length+' 个模块 · '+views+' 个视图</small></div>'+
    '<div class="hp-lessons">'+(cards||'<p>工具设置中可启用项目模块。</p>')+'</div>'+
    '<div class="hp-lesson-note">'+icon('book')+'<span>模型使用虚构的局部坐标和标高，仅供读图练习。</span></div></aside>'+
    '</div>'+path+'</div>';
  page.scrollTop=0;
  const $=s=>page.querySelector(s),root=$('#hpPreview'),canvas=$('#hpSurface'),plot=$('.hp-plot'),fold=$('.hp-fold');
  let scene=null,closed=false;
  root.disconnect=()=>{closed=true;scene?.dispose();scene=null;};
  const current=()=>!closed&&root.isConnected&&active();
  const caption=$('.hp-caption'),guide=$('.hp-guide');
  const toggle=open=>{
    root.classList.toggle('folded',!open);
    fold.setAttribute('aria-expanded',String(open));fold.setAttribute('aria-label',fold.title=open?'收起预览':'展开预览');
  };
  fold.onclick=()=>toggle(root.classList.contains('folded'));
  toggle(true);
  const reset=()=>{
    if(!scene)return;
    scene.roll=0;scene.mode='iso';scene.select(null);shade(scene,true);
  };
  const rotate=(dx,dy=0)=>{
    if(!scene)return;
    scene.yaw+=dx;scene.pitch=Math.max(-1.48,Math.min(1.56,scene.pitch+dy));scene.mode='free';
    if(scene.fitted)scene.fit();else scene.draw();
  };
  $('.hp-turn').onclick=()=>rotate(Math.PI/2);
  $('.hp-reset').onclick=reset;
  $('.hp-plus').onclick=()=>scene?.zoom(1.35);
  $('.hp-minus').onclick=()=>scene?.zoom(1/1.35);
  plot.onkeydown=e=>{
    if(e.ctrlKey||e.metaKey||e.altKey||e.isComposing||!scene)return;
    const actions={ArrowLeft:()=>rotate(.15),ArrowRight:()=>rotate(-.15),ArrowUp:()=>rotate(0,.1),ArrowDown:()=>rotate(0,-.1),
      '+':()=>scene.zoom(1.22),'=':()=>scene.zoom(1.22),'-':()=>scene.zoom(1/1.22),Home:reset,Enter:()=>$('#hpOpen').click()};
    if(Object.hasOwn(actions,e.key)){e.preventDefault();e.stopPropagation();actions[e.key]();}
  };
  (async()=>{
    try{
      const data=await call('project_model',{project:g.name,session:null});
      if(!current())return;
      const {layers,styles}=geometry(data);
      const stat=layers.filter(l=>l.visible!==false).length+' 个可见图层';
      function describe(item){
        caption.textContent=item?.displayName||stat;
        guide.textContent=item?'模型标高 '+item.world.lo[2].toFixed(1)+' – '+item.world.hi[2].toFixed(1)+' m':'拖动旋转 · 点选查看图层';
      }
      scene=new window.MineReportView(canvas,{...data,layers},describe,styles);
      scene.canvas.setAttribute('aria-label','露天模型。拖动旋转，右键平移，双击定位。');
      for(const layer of layers)if(layer.visible===false)scene.layer(layer.layer,false);
      reset();describe(null);
      root.dataset.ready='true';
    }catch(e){
      if(!current())return;
      scene?.dispose();scene=null;
      root.dataset.ready='error';caption.textContent='预览不可用';guide.textContent='可刷新项目或打开全矿核对';
      root.title=String(e.message||'').slice(0,160);
    }
  })();
}
return {geometry,shade,show};
})();

// Dedicated route overview. Only the source index is used for 3D navigation.
window.MineRouteLanding=(()=>{
'use strict';
const project=(a,k)=>a.map(p=>p[k]);
function nearest(a,x,y,scale){
  let best=Infinity,pick=0;
  for(let i=0;i<a.length;i++){
    const dx=x-scale.x(a[i]),dy=scale.y?y-scale.y(a[i]):0;
    if(dx*dx+dy*dy<best){best=dx*dx+dy*dy;pick=i;}
  }
  return pick;
}
function routePlot(canvas,p,selected,map){
  const w=canvas.clientWidth,h=canvas.clientHeight;
  if(w<130||h<60)return null;
  const d=Math.min(2,window.devicePixelRatio||1);
  if(canvas.width!==Math.round(w*d))canvas.width=Math.round(w*d);
  if(canvas.height!==Math.round(h*d))canvas.height=Math.round(h*d);
  const c=canvas.getContext('2d');
  c.setTransform(d,0,0,d,0,0);c.clearRect(0,0,w,h);
  c.lineJoin=c.lineCap='round';c.textBaseline='middle';
  const el=p[selected],small=w<410,font=(n=11,b=false)=>(b?'600 ':'')+n+'px "Segoe UI","Microsoft YaHei UI",sans-serif';
  const styles=getComputedStyle(canvas),color=n=>styles.getPropertyValue('--'+n).trim();
  function drawLine(path,color,width=1,close=false){
    c.beginPath();
    for(const [x,y] of path)c.lineTo(x,y);
    if(close){c.closePath();c.fillStyle=color;c.fill();}
    else{c.strokeStyle=color;c.lineWidth=width;c.stroke();}
  }
  const dot=(x,y,r,col)=>{
    c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fillStyle=col;c.fill();
  };
  function text(s,x,y,color,align='left',n=11,b=false){
    c.font=font(n,b);c.fillStyle=color;c.textAlign=align;c.fillText(s,x,y);
  }
  const range=k=>[Math.min(...project(p,k)),Math.max(...project(p,k))];
  if(map){
    const [xmin,xmax]=range(2),[ymin,ymax]=range(3);
    const s=Math.min((w-86)/Math.max(.01,xmax-xmin),(h-49)/Math.max(.01,ymax-ymin));
    const x=r=>w*.5+s*(r[2]-(xmin+xmax)*.5),y=r=>h*.5-s*(r[3]-(ymin+ymax)*.5);
    const target=Math.min(w*.16,66)/s,mag=10**Math.floor(Math.log10(target)),m=[5,2,1].find(i=>i*mag<=target)*mag;
    const grid=Math.max(m*s,20);
    for(let i=w*.5%grid;i<w;i+=grid)drawLine([[i,0],[i,h]],'#a9e8e619');
    for(let i=h*.5%grid;i<h;i+=grid)drawLine([[0,i],[w,i]],'#a9e8e619');
    const path=p.map(r=>[x(r),y(r)]);
    drawLine(path,'#031d29',small?5:7);drawLine(path,'#74e3d2',small?2.4:3.1);
    for(const r of p)if(r[5])dot(x(r),y(r),small?2.5:3.5,'#ff986b');
    // Labels are anchored to true points. Alternate their sides if the line loops back.
    for(const i of [0,p.length-1]){
      const r=p[i],u=x(r),v=y(r),label=i===0?'起点':'终点',col=i===0?'#9af2d4':'#bad8ff';
      const close=Math.hypot(x(p[0])-x(p.at(-1)),y(p[0])-y(p.at(-1)))<68;
      // Move the label off the centreline, especially at tight hairpins.
      const other=p[i===0?Math.min(p.length-1,3):Math.max(i-3,0)];
      const flip=close?i===0:x(other)>u;
      const tx=u+(flip?-12:12);
      const ty=v;
      c.fillStyle='#0b253bf2';
      c.beginPath();c.roundRect(tx-(flip?28:4),ty-9,32,18,4);c.fill();
      dot(u,v,5,'#103243');dot(u,v,3.5,col);
      text(label,tx,ty,col,flip?'right':'left',small?11:12,true);
    }
    const u=x(el),v=y(el);
    dot(u,v,12,'#ffe7a331');dot(u,v,7.5,'#0d263b');dot(u,v,5,'#ffdd76');
    text('N',w-22,16,'#b8dcd9','center',11,true);
    drawLine([[w-22,27],[w-16,46],[w-22,41],[w-28,46]],'#d8fffb',1,true);
    drawLine([[16,h-18],[16,h-12],[16+m*s,h-12],[16+m*s,h-18]],'#b6d6de',1.3);
    text(+m.toPrecision(3)+' m',16,h-27,'#d6eff2');
    return {x,y};
  }
  const [first,last]=range(1),[zmin,zmax]=range(4);
  const fg=color('muted'),ink=color('ink'),line=color('brand'),grid=color('border'),paper=color('paper');
  const l=zmin<0||zmax>9999?62:49,end=w-14,t=15,b=h-29;
  const x=r=>l+(end-l)*(r[1]-first)/Math.max(.000001,last-first),y=r=>b-(b-t)*(r[4]-zmin)/Math.max(.001,zmax-zmin);
  const zAt=k=>zmin+(zmax-zmin)*k;
  for(const k of zmin===zmax?[0]:h<110?[0,1]:[0,.5,1]){
    const v=b-(b-t)*k;
    drawLine([[l,v],[end,v]],grid);
    text(zAt(k).toFixed(zmax-zmin<2?2:1),l-6,v,fg,'right',small?10:11);
  }
  for(const k of small?[0,.5,1]:[0,.25,.5,.75,1]){
    const u=l+(end-l)*k;
    text(+(first+(last-first)*k).toFixed(2)+'',u,h-10,fg,k===0?'left':k===1?'right':'center',small?10:11);
  }
  const profile=p.map(r=>[x(r),y(r)]),fade=c.createLinearGradient(0,t,0,b);
  fade.addColorStop(0,'#19a58c48');fade.addColorStop(1,'#19a58c05');
  drawLine([[l,b],...profile,[end,b]],fade,1,true);
  drawLine(profile,line,2.2);
  for(const r of p)if(r[5])drawLine([[x(r),b+2],[x(r),b+6]],'#e78439',1.6);
  drawLine([[x(el),t],[x(el),b]],ink,1);
  dot(x(el),y(el),6,paper);dot(x(el),y(el),4,line);
  return {x};
}
function show(page,{data,identity,icon,esc,action,note,path,call,active,open,choose,prior}){
  const {project,name,sha256,workspace_id}=data;
  page.innerHTML='<div class="hp-page hp-dashboard rpl-home"><header class="hp-intro">'+identity+
    '<div class="hp-links">'+choose+action+'</div></header>'+note+
    '<section id="hpPreview" class="rpl-board" data-ready="loading" aria-label="道路概况">'+
    '<div class="rpl-panel rpl-map"><div class="rpl-head"><h2>'+icon('road')+'路线平面</h2>'+
    '<span id="rpCount">正在核对路线</span><button type="button" id="rpFold" aria-expanded="true" aria-controls="rpPlan" title="收起平面图">'+icon('down')+'</button></div>'+
    '<canvas tabindex="0" id="rpPlan" aria-label="路线平面。点选、方向键切换样点，回车进入横断面"></canvas>'+
    '<div class="rpl-key"><span>中线</span><span>待核</span><span>选中</span><small>点选样点 · 双击定位</small></div></div>'+
    '<div class="rpl-info"><section class="rpl-panel rpl-reader"><div class="rpl-head"><h2>中桩高程</h2>'+
    '<span>桩号与高程均为 m · 非等比</span></div>'+
    '<canvas tabindex="0" id="rpHeight" aria-label="中桩高程。点选、方向键切换样点，回车进入纵断面"></canvas>'+
    '<div class="rpl-choice"><div class="rpl-selection" aria-live="polite"><b id="rpChain">读取中</b><span id="rpZ"></span></div>'+
    '<div class="rpl-acts"><button type="button" id="rpCross" class="primary" disabled>'+icon('aim')+'定位横断</button>'+
    '<button type="button" id="rpRoute" class="framed" disabled>打开纵断</button></div></div>'+
    '<div class="rpl-quick"></div></section>'+
    '<section class="rpl-panel rpl-alerts"><div class="rpl-head"><h2>待核端点</h2><span id="rpFlags"></span></div>'+
    '<div id="rpList"></div></section></div></section>'+path+'</div>';
  page.scrollTop=0;
  const $=id=>page.querySelector('#'+id),board=$('hpPreview'),map=$('rpPlan'),chart=$('rpHeight');
  let alive=true,observer,theme,frame=0,selected=0,plan,curve;
  const current=()=>alive&&board.isConnected&&active();
  board.disconnect=()=>{alive=false;observer?.disconnect();theme?.disconnect();cancelAnimationFrame(frame);};
  $('rpFold').onclick=()=>{
    const on=board.classList.toggle('rpl-closed');
    $('rpFold').setAttribute('aria-expanded',String(!on));$('rpFold').title=on?'展开平面图':'收起平面图';
  };
  (async()=>{
    try{
      const summary=await call('desk_nav',{road_outline:data});
      if(!current())return;
      const {points,stations,ground,flagged,sides,unknown,worst,low,high}=summary;
      if(summary.workspace_id!==workspace_id||summary.name!==name||summary.project!==project||
        summary.sha256!==sha256||!points?.length||points[0][0]!==0||points.at(-1)[0]!==stations-1)throw Error('路线或工作区有变化，请刷新项目概况。');
      const {station}=window.MineView;
      for(const r of points)if(!Array.isArray(r)||r.length!==6||!r.every(Number.isFinite))throw Error('路线预览含无效数据。');
      $('rpCount').textContent=points.length===stations?stations+' 个断面':'抽样 '+points.length+' / '+stations.toLocaleString('zh-CN');
      $('rpFlags').textContent=!ground?'无原地面对照':flagged+' 个断面 · 左 '+sides[0]+' / 右 '+sides[1];
      const quick=board.querySelector('.rpl-quick');
      const shortcuts=[['起点',0],['终点',stations-1],['最低',low],['最高',high]];
      let items=[];
      for(const [label,id] of shortcuts){
        const prev=items.find(q=>q.id===id);
        if(prev)prev.label+=' · '+label;
        else items.push({label,id});
      }
      quick.innerHTML=items.map(({label,id})=>{
        const r=points.find(q=>q[0]===id);
        return '<button type="button" data-rp="'+id+'"><span>'+label+'</span><b>'+r[4].toFixed(3)+' m</b></button>';
      }).join('');
      const gap=points.find(r=>r[5]),lastGap=points.slice().reverse().find(r=>r[5]);
      const alert=(label,id,value)=>{
        const r=points.find(q=>q[0]===id);
        return '<button type="button" data-rp="'+id+'"><span>'+label+'</span><b>'+station(r[1])+'</b><strong>'+value+'</strong>'+icon('aim')+'</button>';
      };
      $('rpList').innerHTML=!gap?'<p>'+(ground?'当前道路没有待核端点。':'道路未提供原地面对照，无法判断端点高差。')+'</p>':
        (worst?alert('最大绝对高差',worst[0],(worst[1]==='left'?'左 ':'右 ')+(worst[2]>0?'+':'')+worst[2].toFixed(3)+' m'):'')+
        (gap[0]!==lastGap[0]?alert('末个待核断面',lastGap[0],'第 '+(lastGap[0]+1)+' 断面'):'')+
        '<p>高差为原地面减设计高程。'+(unknown?unknown+' 个端点缺少地面数据。':'')+'打开横断面可筛选并导出清单。</p>';
      const render=()=>{
        frame=0;if(!current())return;
        plan=routePlot(map,points,selected,true);curve=routePlot(chart,points,selected,false);
      };
      const paint=()=>{if(!frame&&current())frame=requestAnimationFrame(render);};
      function pick(i){
        selected=Math.max(0,Math.min(points.length-1,i));
        const r=points[selected];
        board.dataset.routeName=name;board.dataset.routePin=sha256;board.dataset.stationIndex=String(r[0]);
        $('rpChain').textContent=station(r[1]);
        $('rpZ').textContent=r[4].toFixed(3)+' m'+(['',' · 左待核',' · 右待核',' · 两侧待核'][r[5]]);
        for(const b of board.querySelectorAll('[data-rp]'))b.setAttribute('aria-pressed',String(+b.dataset.rp===r[0]));
        paint();
      }
      for(const b of board.querySelectorAll('[data-rp]'))b.onclick=()=>pick(points.findIndex(r=>r[0]===+b.dataset.rp));
      const jump=long=>{if(current())open(points[selected],long);};
      $('rpCross').disabled=$('rpRoute').disabled=false;
      $('rpCross').onclick=()=>jump(false);$('rpRoute').onclick=()=>jump(true);
      for(const canvas of [map,chart]){
        canvas.onkeydown=e=>{
          if(e.altKey||e.ctrlKey||e.metaKey||e.isComposing||e.keyCode===229)return;
          const key=e.key;
          const step={ArrowLeft:selected-1,ArrowDown:selected-1,ArrowRight:selected+1,ArrowUp:selected+1,Home:0,End:points.length-1};
          if(key!=='Enter'&&!Object.hasOwn(step,key))return;
          e.preventDefault();e.stopPropagation();
          if(key==='Enter'){if(!e.repeat)jump(canvas===chart);}else pick(step[key]);
        };
        canvas.onclick=e=>{
          const rect=canvas.getBoundingClientRect(),axes=canvas===map?plan:curve;
          if(!axes)return;
          pick(nearest(points,e.clientX-rect.left,e.clientY-rect.top,axes));
          if(e.detail===2)jump(canvas===chart);
        };
      }
      observer=new ResizeObserver(paint);observer.observe(chart);observer.observe(map);
      theme=new MutationObserver(paint);theme.observe(document.documentElement,{attributes:true,attributeFilter:['class']});
      const prev=points.findIndex(p=>p[0]===prior);
      pick(prev>=0?prev:worst?points.findIndex(p=>p[0]===worst[0]):0);
      board.dataset.ready='true';
    }catch(e){
      if(!current())return;
      board.dataset.ready='error';
      board.innerHTML='<div class="hp-blank"><b>暂时无法预览路线</b><p>'+esc(e.message)+'</p>也可从上方直接查看完整道路。</div>';
    }
  })();
}
return {show,nearest};
})();
