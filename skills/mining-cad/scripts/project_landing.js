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
    const stamp=esc((s.at||'').slice(5,16).replace('T',' '));
    return '<div class="hp-record"><button type="button" class="hp-activity" data-do="pc-resume" data-irow="'+i+'" title="打开 '+name+'">'+
      '<span class="hp-icon">'+icon(s.kind==='report'?'cube':'wind')+'</span><span class="hp-name"><b>'+name+
      '</b><small>'+esc(type)+' · 第 '+s.no+' 版<time>'+stamp+'</time></small></span></button>'+
      '<button type="button" class="hp-look" data-look="'+i+'" aria-label="预览 '+name+'" title="只预览 '+name+'">'+
      icon('eye')+'<span>预览</span></button></div>';
  };
  const preview='<section class="hp-preview" id="hpPreview" aria-label="井巷轴线预览">'+
    '<div class="hp-plot"><canvas tabindex="0" title="'+hint+'" aria-label="井巷预览。方向键旋转，加减号缩放，Home 复位，Enter 打开方案。"></canvas></div>'+
    '<div class="hp-cover-top"><div class="hp-heading"><div class="hp-overline"><i></i>井巷预览<span id="hpKind"></span></div>'+
    '<h2 id="hpSession"></h2></div><div class="hp-orbit">'+tool('hp-turn','sync','旋转 90 度')+tool('hp-reset','aim','恢复视角')+'</div></div>'+
    '<div class="hp-zooms">'+tool('hp-plus','plus','放大')+tool('hp-minus','minus','缩小')+'</div>'+
    '<div class="hp-cover-bottom"><div class="hp-reading" aria-live="polite"><div class="hp-caption"></div>'+
    '<span class="hp-guide">拖动旋转 · 单击选择巷道</span></div>'+
    '<div class="hp-hot"><button type="button" class="hp-cycle" hidden></button>'+tool('hp-clear','x','取消选择')+
    '<button type="button" id="hpDetail" aria-pressed="false" hidden></button>'+
    '<button type="button" data-do="pc-resume" id="hpOpen">'+icon('pen')+'<span>打开方案</span>'+icon('right')+'</button></div></div></section>';
  const more=recent.length>4?'<div class="hp-search">'+icon('search')+'<input type="search" id="hpSearch" aria-label="筛选井巷方案" placeholder="搜索名称、类型或版本"></div>':'';
  const compare=recent.length>1?'<button type="button" id="hpMatch" disabled aria-pressed="false">'+icon('layers')+'<span>方案对照</span></button>':'';
  const findSegments='<button type="button" id="hpFindSegments" title="按 V 号、节点和标高找巷段（/）" disabled>'+icon('aim')+'<span>找巷段</span></button>';
  const list='<aside class="hp-aside"><div class="hp-subhead"><h2>最近方案</h2><small id="hpTotal">'+recent.length+' 个方案</small>'+
    '<button class="hp-find" type="button" hidden>'+icon('aim')+'<span>找预览</span></button>'+findSegments+compare+'</div>'+
    more+'<div class="hp-recents">'+recent.map(tile).join('')+
    '<div id="hpEmpty" hidden>没有匹配的方案<button type="button" id="hpResetSearch">清空搜索</button></div></div></aside>';
  page.innerHTML='<div class="hp-page hp-dashboard"><header class="hp-intro">'+identity+'<div class="hp-links">'+actions+'</div></header>'+note+
    '<div class="hp-board">'+preview+list+'</div><section class="hp-continue" hidden><h2>继续查看</h2><div id="hpTrail"></div></section>'+path+'</div>';
  const $=s=>page.querySelector(s);
  const root=$('#hpPreview'),action=$('#hpOpen'),trail=$('#hpTrail'),search=$('#hpSearch');
  const rows=Array.from(page.querySelectorAll('.hp-record'));
  const bind=(button,row,id)=>{
    Object.assign(button.dataset,{id:row.session,revision:row.revision,workspace:home.workspace_id,airway:id?String(id):''});
  };
  const atlasGet=window.MineAtlas.book(home,g.name,recent,call);
  const atlas=window.MineAtlas.attach({page,root,rows,entries:recent,get:atlasGet,icon,bind});
  const segments=window.MineSegments.create({page,root,rows,icon,esc,action,exitAtlas:atlas.exit});
  const pane=$('.hp-recents'),find=$('.hp-find');
  function pointToPreview(scroll=false){
    const record=rows[recent.indexOf(selected)];
    if(!record)return;
    if(scroll){
      if(record.hidden&&search){search.value='';search.oninput();}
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
      if(selected!==row||root.dataset.ready==='error')change(row,true);
      else if(root.getBoundingClientRect().top<page.getBoundingClientRect().top)root.scrollIntoView({block:'nearest'});
    };
  });
  if(search){
    search.oninput=()=>{
      let n=0;
      rows.forEach((record,i)=>{
        const row=recent[i];
        record.hidden=!contains(row,search.value,sessionKind(row));
        record.querySelector('.hp-activity').hidden=record.hidden;
        if(!record.hidden)n++;
      });
      $('#hpEmpty').hidden=!!n;
      atlas.filtered?.();pointToPreview();
      $('#hpTotal').textContent=(n===recent.length?'':n+' / ')+recent.length+' 个方案';
    };
    $('#hpResetSearch').onclick=()=>{search.value='';search.oninput();search.focus();};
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
