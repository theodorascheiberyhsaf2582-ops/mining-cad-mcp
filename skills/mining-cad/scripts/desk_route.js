/* Interactive point and route drafts. Publication goes through the normal plan preview. */
'use strict';
window.MineRoute=({$,esc,btn,modal,call,run,close,model,session,selected,saved,preview,grade})=>{
  const g=window.MineRouteGraph(model,session);
  const label=g.idName,check=g.check;
  const fmt=(x,k=3)=>x==null?'—':String(+x.toFixed(k));
  const signed=x=>(x>0?'+':'')+fmt(x,5);
  const tag=(s,cl='')=>'<span class="ar-label '+cl+'">'+esc(s)+'</span>';
  const button=(key,t,extra='',data='',title='')=>'<button type="button" data-ar="'+key+'" class="'+extra+'" '+
       (title?'title="'+esc(title)+'" aria-label="'+esc(title)+'" ':'')+data+'>'+t+'</button>';
  const nodeTag=n=>'data-node="'+esc(n)+'"';
  const idTag=i=>'data-number="'+i+'"';
  const opt=(v,t,active)=>'<option value="'+esc(v)+'"'+(v===active?' selected':'')+'>'+esc(t)+'</option>';
  const number=(k,t,v='',hint='')=>'<label><span>'+esc(t)+'</span><input id="ar'+k+
       '" data-number-entry type="number" step="any" value="'+esc(v)+'" placeholder="'+esc(hint)+'" autocomplete="off"></label>';
  const band=(name,body)=>'<section class="ar-block"><h4>'+esc(name)+'</h4>'+body+'</section>';
  const row=(k,v)=>'<div class="ar-stat"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>';
  const score=(id,title)=>'<div><small>'+title+'</small><b id="ar'+id+'">—</b></div>';
  const values=['东 E','北 N','高 Z'];
  check(model.kind==='network'&&session.state==='clean'&&!session.pending?.length,'请先选择无待交接文件的矩形风网会话。');
  const initial=g.edges.get(selected);
  check(initial,'请选择要编辑的井巷。');
  if(saved)check(saved.revision===session.revision&&saved.session===session.session,'改线草案的原版本已变，请重新读取。');
  const preferred=g.refs.get(initial.start_node).length>=g.refs.get(initial.end_node).length?initial.start_node:initial.end_node;
  const st=saved||{session:session.session,revision:session.revision,edits:[],back:[],next:[],axis:0,
    route:[initial.start_node,initial.end_node],active:preferred,bulk:false,step:.5,factor:5,
    tab:0,method:'grade',resolved:null};
  let view=g.from(st.edits),draft=g.list(view),pad=null,dirty=false,disposed=false;
  const current=()=>({...st,view});
  const actions='<span id="arStatus" class="ar-foot"></span>'+btn('close','关闭','','framed')+
      btn('routePreview','预览差异','layers','primary','核对几何量、体积分摊与可用的独立试算');
  const lesson=st.lesson;
  const practice=lesson?'<div class="ar-assignment"><span>'+esc(lesson.prompt)+'</span>'+button('review','核对草案','framed')+'</div>':'';
  modal(lesson?lesson.code+' · '+lesson.title:'图上改线','<div id="arWrap" class="ar-wrap">'+practice+
    '<div class="ar-top"><div class="ar-views">'+['平面','东立面','北立面','纵断面'].map((x,i)=>
      button('axis',x,'',idTag(i),['东 / 北','东 / 高程','北 / 高程','沿所选路线的水平距离 / 高程'][i])).join('')+'</div>'+
    '<div class="ar-find"><input id="arSearch" type="search" autocomplete="off" maxlength="128" placeholder="节点或 V 编号" aria-label="定位节点或井巷" list="arHits">'+
    '<datalist id="arHits"></datalist>'+button('find','定位','framed')+'</div></div>'+
    '<div class="ar-main"><div class="ar-left">'+
      '<div class="ar-stage"><canvas id="arCanvas" tabindex="0" aria-label="井巷图。方向键移动当前节点，滚轮缩放，拖动空白处平移。"></canvas>'+
        '<div class="ar-maptools">'+button('plus','＋','','','放大')+button('minus','−','','','缩小')+
        button('fit','选段','','','缩放至所选路线')+button('all','全图','','','查看全部井巷')+'</div>'+
        '<div class="ar-legend"><span>选段</span><span>活动点</span><span>原线</span></div>'+
        '<div class="ar-layer" id="arStack" hidden></div></div>'+
      '<div class="ar-scale"><label>步长 <select id="arStep" aria-label="位移步长">'+[0,.01,.1,.5,1,5,10].map(n=>opt(n,n?n+' m':'自由',st.step)).join('')+'</select></label>'+
      '<label id="arMagnify">竖向 <select id="arFactor" aria-label="高程放大倍数">'+[1,2,5,10,20].map(v=>opt(v,v+'×',st.factor)).join('')+'</select></label>'+
      '<label class="ar-whole"><input type="checkbox" id="arBulk" '+(st.bulk?'checked':'')+'>整线平移</label>'+
      '<span class="ar-spacer"></span>'+button('undo','撤销','framed','','撤销改动 Ctrl + Z')+button('redo','重做','framed','','重做改动 Ctrl + Y')+'</div>'+
      '<div class="ar-read">'+score('Hor','水平距 · m')+score('Len','轴长 · m')+score('Rise','高差 · m')+score('Grade','纵坡 · %')+'</div>'+
      '<div id="arHint" role="status" class="ar-tip"></div></div>'+
      '<div class="ar-side"><div class="ar-tabs">'+['节点','路线','改动'].map((x,i)=>button('tab',x,'',idTag(i))).join('')+
      '</div><div id="arSide" class="ar-box"></div></div></div>'+
    '<div id="arConfirm" class="ar-confirm" hidden><div><b>有尚未提交的改线</b><p>关闭会清除本次临时输入和撤销记录，工程文件不变。</p>'+
    button('continue','继续编辑','framed')+button('abandon','放弃并关闭','danger')+'</div></div></div>',actions);
  const dlg=$('dialog'),root=$('arWrap'),side=$('arSide'),stack=$('arStack');
  dlg.classList.add('ar-wide');
  const ctl=new AbortController(),listen=(e,k,fn)=>e.addEventListener(k,fn,{signal:ctl.signal});
  const many=(query,fn)=>root.querySelectorAll(query).forEach(fn);
  const show=(msg='',bad=false)=>{
    $('arHint').textContent=msg||'拖动金色节点或用方向键微调。拖空白处移动视图，滚轮缩放。';
    $('arHint').classList.toggle('ar-warn',bad);
    if(!bad&&$('derror')&&!$('dcontent').inert)$('derror').hidden=true;
  };
  const error=err=>{
    const text=err?.message||String(err);
    if(disposed)return;
    show(text,true);$('derror').textContent=text;$('derror').hidden=false;
  };
  const safe=f=>e=>{try{f(e);}catch(err){error(err);}};
  function guard(){
    check(!$('dcontent').inert,'计算中，请稍后再试。');
    check(!dirty,'请先应用输入，或点“还原输入”再切换。');
  }
  const route=()=>g.path(st.route,view);
  let profileId=selected;
  function profileControl(legs){
    if(!window.MineProfile?.render)return '';
    if(!legs.some(l=>l.id===profileId))profileId=legs[0].id;
    const title=legs.length===1?'<p class="ar-muted">参照巷段 · '+label(profileId)+'</p>':
      '<label class="ar-profile-ref"><span>参照巷段 · 应用时调整全部 '+legs.length+' 段</span>'+
      '<select id="arProfileLeg">'+legs.map(l=>opt(l.id,label(l.id)+'　'+l.a+' → '+l.b,profileId)).join('')+'</select></label>';
    return title+'<div id="arProfile"></div>';
  }
  function refreshProfile(){
    if(st.tab!==1||st.method!=='section'||!window.MineProfile?.render)return;
    const slot=$('arProfile');
    if(!slot)return;
    const leg=route().legs.find(l=>l.id===profileId);
    if(!leg||g.outside.has(leg.id)){slot.innerHTML='';return;}
    // Blank fields retain this leg's draft dimensions, including earlier changes.
    const options={editable:true};
    try{
      options.width=value('Width',true)??leg.wh[0];
      options.height=value('Height',true)??leg.wh[1];
    }catch{options.invalid=true;}
    slot.innerHTML=window.MineProfile.render(g.edges.get(leg.id),options);
  }
  const neighbor=(n,k)=>g.refs.get(n).map(x=>{
    const can=k!=='append'||!st.route.includes(x.other);
    return button(k,'<b>'+esc(x.other)+'</b><small>'+label(x.id)+(g.outside.has(x.id)?' · 边界':'')+'</small>',
      'ar-chip',nodeTag(x.other)+' '+idTag(x.id)+(can?'':' disabled'),k==='append'?'将相邻节点加入路线末尾':'选此段并定位相邻节点');
  }).join('');
  function track(name='当前路线'){
    return band(name,'<div class="ar-tags">'+st.route.map((n,j)=>button('active',
      '<small>'+(j+1)+'</small>'+esc(n),'ar-tag'+(st.active===n?' here':''),nodeTag(n),'选中此点')).join('')+
      '</div><div class="ar-line">'+button('restart','从此点开始','framed')+button('flip','反向','framed','', '将路线起点与终点对调')+
      button('shorten','去末点','framed',st.route.length<2?'disabled':'')+'</div>');
  }
  function applyBar(caption){
    return '<div class="ar-buttons">'+button('resetField','还原输入','framed')+button('apply',caption,'primary')+'</div>';
  }
  function nodePanel(){
    const n=st.active,p=view.pts.get(n),diff=p.map((x,j)=>x-g.origin.get(n)[j]);
    const controls=g.allowed(n)?
        '<div class="ar-fields node">'+values.map((t,i)=>number('Point'+i,t,p[i])).join('')+'</div>'+
        (draft.changed.includes(n)?'<p class="ar-muted">相对原点　'+diff.map(x=>signed(x)).join(' / ')+' m</p>':'')+
        applyBar(st.bulk?'按此点平移全线':'应用坐标'):
        '<p class="ar-muted">外部边界节点只读。</p>';
    return '<div class="ar-name"><b>'+esc(n)+'</b>'+tag('连接 '+g.refs.get(n).length+' 段')+'</div>'+
      band('节点坐标 · m',controls)+track()+
      band('相邻井巷 · 点击切换','<div class="ar-tags">'+neighbor(n,'neighbor')+'</div>')+
      '<div class="ar-hintbox">'+esc(model.crs)+'<br>'+esc(model.z_datum)+' · 第 '+session.no+' 版</div>';
  }
  function routePanel(){
    const path=route(),last=st.route[st.route.length-1];
    const method=st.method;
    const methods={grade:'按坡度调整',interpolate:'固定两端高程',shift:'整条路线平移',section:'统一断面'};
    const first=path.legs[0];
    let form='<select id="arMethod" aria-label="路线调整方法">'+Object.entries(methods).map(([k,v])=>opt(k,v,method)).join('')+'</select>';
    let can=!path.legs.some(l=>g.outside.has(l.id))&&st.route.every(g.allowed);
    let info=can?'':'外部计算边界只读，请选实体井巷。';
    if(can&&method==='shift'){
      form+='<div class="ar-fields">'+values.map((v,i)=>number('Delta'+i,'Δ'+v,0)).join('')+'</div>';
      info='沿东、北和高程方向移动全部选点，单位 m。';
    }else if(can&&method==='section'){
      can=!!first;
      if(can)form+='<div class="ar-fields duo">'+number('Width','宽度 · m','','原值')+number('Height','高度 · m','','原值')+'</div>';
      info=can?'留空的尺寸沿用各段当前草案值。':'至少选择一段井巷。';
    }else if(can){
      can=!!first&&path.grade!=null;
      if(!can)info='选取有水平长度的井巷，竖直段请单独处理。';
      else if(method==='grade'){
        form+=number('Slope','沿路线方向的纵坡 · %','','例如 1.5');
        info='固定起点高程，按累计水平距离重算后续节点。上升为正。';
      }else{
        can=st.route.length>2;
        info=can?'保留首尾高程，按水平距离重算中间节点。':'至少需要 3 个节点。';
      }
    }
    form+='<p class="ar-muted">'+esc(info)+'</p>'+(can?applyBar('应用到草案'):'');
    if(can&&method==='section')form+=profileControl(path.legs);
    return track('按行进顺序选点')+band('从 '+last+' 继续选点','<div class="ar-tags">'+neighbor(last,'append')+'</div>')+
      band('路线参数',form)+band('沿线读数 · m',path.legs.length?
        path.legs.map(l=>'<div class="ar-leg"><b>'+label(l.id)+'　'+esc(l.a)+' → '+esc(l.b)+'</b>'+
          row('水平 / 轴长',fmt(l.run)+' / '+fmt(l.len))+row('方位角 / 坡度',l.az==null?'竖直段':fmt(l.az,2)+'° / '+fmt(l.grade,3)+'%')+
          row('宽 × 高',fmt(l.wh[0])+' × '+fmt(l.wh[1]))+'</div>').join(''):'选取相邻节点后显示。');
  }
  function changesPanel(){
    if(!st.edits.length)return band('草案为空','<p class="ar-muted">拖动节点或应用路线参数后，这里会列出直接联动的井巷。完成预览才能另建方案或生成新版。</p>');
    const ids=Array.from(draft.affected).sort((a,b)=>a-b);
    const warning=ids.some(i=>g.outside.has(i))?'<p class="ar-bound">有计算风路接入改动节点。请核查外部边界和后续风量。</p>':'';
    return band('已修改的节点 · m',draft.changed.map(n=>{
      const a=g.origin.get(n),b=view.pts.get(n);
      return button('changed','<b>'+esc(n)+'</b><span>Δ '+b.map((x,j)=>signed(x-a[j])).join(' / ')+'</span>','ar-item',nodeTag(n));
    }).join('')||'节点位置不变。')+band('直接联动 '+ids.length+' 段',warning+ids.map(i=>{
      const r=g.edges.get(i),length=pts=>g.measure(pts.get(r.start_node),pts.get(r.end_node)).len;
      return '<div class="ar-leg">'+button('line',label(i)+'　'+esc(r.start_node)+' → '+esc(r.end_node)+(g.outside.has(i)?' · 边界':''),'ar-link',idTag(i))+
        row('轴长变化',signed(length(view.pts)-length(g.origin))+' m')+
        (draft.resized.includes(i)?row('原断面',r.width_m+' × '+r.height_m)+row('新断面',view.dim.get(i).join(' × ')):'')+'</div>';
    }).join(''))+'<div class="ar-hintbox">这里列出直接连接和改过断面的井巷。预览还会检查交点、重复体积、邻段分摊和可用的风量试算。</div>';
  }
  function meter(p,v,d){
    $('arHor').textContent=fmt(p.run);$('arLen').textContent=fmt(p.chain);
    $('arRise').textContent=signed(p.rise);$('arGrade').textContent=fmt(p.grade,4);
    $('arStatus').textContent='草案 · '+d.changed.length+' 点 / '+d.resized.length+' 段断面 · 联动 '+d.affected.size+' 段';
  }
  function display(reset=false){
    if(disposed)return;
    dirty=false;
    const top=reset?0:side.scrollTop;
    many('[data-ar="tab"]',b=>{const i=+b.dataset.number;
      b.setAttribute('aria-pressed',String(st.tab===i));if(i===2)b.textContent='改动 '+st.edits.length;});
    many('[data-ar="axis"]',b=>b.setAttribute('aria-pressed',String(st.axis===+b.dataset.number)));
    many('[data-ar="undo"]',b=>b.disabled=!st.back.length);
    many('[data-ar="redo"]',b=>b.disabled=!st.next.length);
    $('arMagnify').hidden=st.axis!==3;
    $('arBulk').disabled=st.route.length<2||!st.route.every(g.allowed)||route().legs.some(l=>g.outside.has(l.id));
    if($('arBulk').disabled)st.bulk=false;
    $('arBulk').checked=st.bulk;
    side.innerHTML=[nodePanel,routePanel,changesPanel][st.tab]();
    refreshProfile();
    side.scrollTop=top;
    const confirm=$('dactions').querySelector('[data-do="routePreview"]');
    confirm.disabled=st.edits.length===0;
    many('[data-ar="review"]',x=>x.disabled=!st.edits.length);
    stack.hidden=true;meter(route(),view,draft);pad?.request();
  }
  function install(edits){
    st.edits=edits;view=g.from(edits);draft=g.list(view);display();
  }
  function put(next){
    const d=g.list(next);
    if(JSON.stringify(d.edits)===JSON.stringify(st.edits)){display();show('位置或尺寸没有变化。');return;}
    st.back.push(st.edits);if(st.back.length>60)st.back.shift();
    st.next=[];install(d.edits);
    show(draft.affected.size?'已放入草案，直接联动 '+draft.affected.size+' 段。预览后可另建方案。':'已恢复原始几何。');
  }
  function undo(redo){
    const a=redo?st.next:st.back,b=redo?st.back:st.next;
    if(a.length){b.push(st.edits);install(a.pop());show(redo?'已重做。':'已撤销。');}
  }
  function node(n,fit=false){
    check(g.origin.has(n),'未找到节点。');
    st.resolved=n;
    if(!st.route.includes(n)){st.route=[n];st.bulk=false;}
    st.active=n;
    if(st.tab===2)st.tab=0;
    display(true);if(fit)pad.fit();
    show(g.allowed(n)?'已选 '+n+'。拖动金色节点，按住 Shift 限制为单轴。':'外部边界节点，只可查看。');
  }
  function segment(id,to){
    const r=g.edges.get(id);check(r,'未找到该井巷。');
    st.route=[r.start_node,r.end_node];st.active=to||r.start_node;st.resolved=null;
    st.bulk=false;st.tab=0;display(true);pad.fit();
    show(label(id)+'　'+r.start_node+' → '+r.end_node+'　'+(g.outside.has(id)?'外部计算边界':'已定位'));
  }
  function append(n){
    check(st.route.length<64,'单条路线最多 64 个节点。');
    check(!st.route.includes(n),'节点已在路线内，闭合环路请拆开调整。');
    g.leg(st.route[st.route.length-1],n);
    st.route.push(n);st.active=n;st.resolved=n;st.tab=1;
    display(true);pad.fit();show('已加入 '+n+'。沿线坡度按选点方向计算。');
  }
  function stackList(keys,lines,extend=false){
    stack.innerHTML='<div>投影重合 · 请选择'+button('collapse','×','','','关闭列表')+'</div>'+
      keys.map(x=>{
        if(lines){const r=g.edges.get(x);return button('line',label(x)+'　'+esc(r.start_node)+' → '+esc(r.end_node)+
          '　'+fmt(view.pts.get(r.start_node)[2])+' m','',idTag(x));}
        return button(extend?'append':'active',esc(x)+'　Z '+fmt(view.pts.get(x)[2],5)+' m','',nodeTag(x));
      }).join('');
    stack.hidden=false;stack.scrollTop=0;
    show('这里有多个投影。先按名称和高程选定，再拖动。');
  }
  function choose(keys,extend=false){
    guard();
    if(keys.length>1)return stackList(keys,false,extend);
    if(extend)return append(keys[0]);node(keys[0]);
  }
  function find(){
    const q=$('arSearch').value.trim();check(q,'输入节点名称或 V 编号。');
    const exact=g.origin.has(q)?q:null;
    const hits=exact?[exact]:[...g.origin.keys()].filter(k=>k.toLowerCase()===q.toLowerCase());
    if(hits.length===1)node(hits[0],true);
    else if(/^V\d+$/i.test(q))segment(Number(q.slice(1)));
    else throw Error('找不到唯一匹配，请输入完整节点名或 V 编号。');
    $('arSearch').value='';
  }
  function value(k,optional=false){
    const input=$('ar'+k);
    check(input&&!input.validity.badInput,'请输入完整数值。');
    if(optional&&input.value==='')return null;
    const n=input.valueAsNumber;check(g.valid(n),'请检查输入是否为有效数值。');return n;
  }
  function apply(){
    if(st.tab===0){
      const pt=values.map((_,j)=>value('Point'+j)),old=view.pts.get(st.active);
      const next=g.move(view,st.bulk?st.route:[st.active],pt.map((x,j)=>x-old[j]));
      next.pts.set(st.active,pt);put(next);return;
    }
    const args={session:st.session,revision:st.revision,nodes:st.route.slice(),prior:st.edits,mode:st.method};
    if(args.mode==='shift')args.delta_m=values.map((_,j)=>value('Delta'+j));
    if(args.mode==='grade')args.grade_pct=value('Slope');
    if(args.mode==='section'){
      const width=value('Width',true),height=value('Height',true);
      if(width!=null)args.width_m=width;if(height!=null)args.height_m=height;
      check(width!=null||height!=null,'请填写宽度或高度。');
    }
    run('按原始节点和草案计算路线',async()=>{
      const r=await call('route_step',args);
      check(!disposed&&r.source.revision===st.revision&&r.source.session===st.session,'返回版本已变化。');
      put(g.from(r.edits));pad.fit();
    });
  }
  function ask(){
    if(!(dirty||st.edits.length))return false;
    if(pad?.dragging())return true;
    $('arConfirm').hidden=false;
    for(const k of root.children)if(k.id!=='arConfirm')k.inert=true;
    $('dactions').inert=true;
    $('arConfirm').querySelector('button').focus({preventScroll:true});
    return true;
  }
  function resume(){
    $('arConfirm').hidden=true;
    for(const k of root.children)k.inert=false;
    $('dactions').inert=false;
  }
  function act(el){
    const k=el.dataset.ar,n=el.dataset.node,i=+el.dataset.number;
    if(k==='continue'){resume();return;}
    if(k==='abandon'){resume();close();return;}
    if(pad.dragging()||$('dcontent').inert||!$('arConfirm').hidden)return;
    if(k==='collapse'){stack.hidden=true;return;}
    if(k==='resetField'){display();show('已还原本组输入，草案保持不变。');return;}
    if(k==='apply'){apply();return;}
    if(k==='plus'||k==='minus'){pad.zoom(k==='plus'?1.4:1/1.4);return;}
    if(k==='fit'||k==='all'){pad.fit(k==='all');return;}
    if(k==='axis'){st.axis=i;many('[data-ar="axis"]',b=>b.setAttribute('aria-pressed',String(+b.dataset.number===i)));
      stack.hidden=true;$('arMagnify').hidden=i!==3;pad.fit();
      show(i===3?'横轴为累计水平距离，纵轴为高程。拖动只改高程。':'');return;}
    guard();
    if(k==='review'&&st.lesson){grade(st);return;}
    if(k==='find'){find();return;}
    if(k==='active'){node(n);return;}
    if(k==='changed'){node(n,true);return;}
    if(k==='neighbor'){segment(i,n);return;}
    if(k==='line'){segment(i);return;}
    if(k==='append'){append(n);return;}
    if(k==='tab'){st.tab=i;display(true);show();return;}
    if(k==='undo'||k==='redo'){undo(k==='redo');return;}
    if(k==='flip'){st.route.reverse();st.active=st.route[st.route.length-1];}
    if(k==='restart'){st.route=[st.active];st.tab=1;}
    if(k==='shorten'&&st.route.length>=2){st.route.pop();st.active=st.route[st.route.length-1];}
    st.resolved=null;display(true);pad.fit();show('路线按当前选点顺序计算，改过的几何保持在草案内。');
  }
  listen(root,'click',safe(e=>{
    const field=e.target.closest('#arProfile button[data-profile-field]')?.dataset.profileField;
    if(field){
      const input=$(field==='width_m'?'arWidth':'arHeight');
      input.focus();input.select();return;
    }
    const el=e.target.closest('button[data-ar]');if(el&&!el.disabled)act(el);
  }));
  listen(side,'input',e=>{
    if(e.target.hasAttribute('data-number-entry')){
      dirty=true;show('修改尚未应用。确认本组输入后再切换节点或预览。');
      if(e.target.id==='arWidth'||e.target.id==='arHeight')refreshProfile();
    }
  });
  listen(root,'change',safe(e=>{
    const el=e.target;
    if(el.id==='arProfileLeg'){profileId=+el.value;refreshProfile();return;}
    if(el.id==='arStep'){st.step=+el.value;return;}
    if(el.id==='arFactor'){st.factor=+el.value;pad.fit();return;}
    if(el.id==='arBulk'){
      if(dirty){el.checked=st.bulk;guard();}
      st.bulk=el.checked;display();show(st.bulk?'拖动、微调或修改当前节点坐标时，全部选点将同量移动。':'只移动当前节点。');return;
    }
    if(el.id==='arMethod'){
      if(dirty){el.value=st.method;guard();}
      st.method=el.value;display();show();
      $('arMethod')?.focus?.();
      if(st.method==='section'&&$('arProfile'))$('arMethod')?.scrollIntoView?.({block:'start'});
    }
  }));
  listen(root,'keydown',safe(e=>{
    if(e.isComposing||$('dcontent').inert||!$('arConfirm').hidden||pad.dragging())return;
    if(e.key==='Enter'&&e.target.id==='arSearch'){e.preventDefault();guard();find();return;}
    if(e.key==='Enter'&&e.target.hasAttribute('data-number-entry')){e.preventDefault();apply();return;}
    if((e.ctrlKey||e.metaKey)&&!e.target.matches('input,select')&&['z','y'].includes(e.key.toLowerCase())){
      e.preventDefault();guard();undo(e.shiftKey||e.key.toLowerCase()==='y');
    }
  }));
  listen(dlg,'cancel',e=>{
    if(disposed||e.defaultPrevented)return;
    if(!$('arConfirm').hidden){e.preventDefault();resume();}
    else if(!$('dcontent').inert&&ask())e.preventDefault();
  });
  $('arHits').innerHTML=[...g.origin.keys()].map(n=>opt(n,n+' · '+fmt(g.origin.get(n)[2])+' m')).join('')+
    [...g.edges].map(([id,r])=>opt(label(id),r.start_node+' → '+r.end_node)).join('');
  display(true);show(st.fromMcp?(st.edits.length?'来自对话的草案已复核，工程尚未修改。可调整后重新预览。':'已按对话指定的节点顺序定位。'):'');
  st.fromMcp=false;
  pad=window.MineRouteCanvas({canvas:$('arCanvas'),graph:g,get:current,onPick:choose,
    onChoose:ids=>{guard();if(ids.length===1)segment(ids[0]);else stackList(ids,true);},
    onMove:put,onHint:show,onGuard:guard,onMeter:meter,onError:error});
  return {ask,preview:()=>{
    guard();check(!pad.dragging()&&st.edits.length,'请先完成改线。');
    preview(st.edits,st);
  },dispose:()=>{disposed=true;pad.dispose();ctl.abort();dlg.classList.remove('ar-wide');}};
};
