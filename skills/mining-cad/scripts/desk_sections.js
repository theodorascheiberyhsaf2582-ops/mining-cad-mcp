/* Only user-sourced values or an explicitly chosen, digest-matched teaching example. */
'use strict';
window.MineSections=({$,esc,option,field,button,action,show,note,info,cards,line,invoke,run,next,extra})=>{
  let base,rows,index=0,vent,provenance,policy,checked,original;
  const type=r=>r.start_m[2]===r.second_m[2]?'水平首段':
    (r.start_m[0]===r.second_m[0]&&r.start_m[1]===r.second_m[1]?'竖直首段':'倾斜首段');
  const num=v=>Number(v.toFixed(4)).toLocaleString('zh-CN',{maximumFractionDigits:4});
  const shapes=[['','选择形状'],['rectangle','矩形'],['three_center','对称三心拱']];
  const refs=[['','选择参考方向'],['z','向上'],['n','向北'],['e','向东'],['own','自填向量']];
  const anchors=[['','选择定位方式'],['floor','底边中点'],['mid','外包矩形中心'],['own','自填 U、V']];
  const directions={z:[0,0,1],n:[0,1,0],e:[1,0,0]};
  const keys=['shape','width','height','spring','rise','radius','count','anchor','u','v','up','x','y','z','source','k'];
  const control=k=>$('sec-'+k);
  const read=k=>control(k)?.value?.trim()||'';
  const input=(k,label,v,ph='',txt=false)=>field(label,'<input autocomplete="off" id="sec-'+k+'" maxlength="'+(txt?256:30)+
    '" '+(txt?'':'inputmode="decimal"')+' value="'+esc(v??'')+'" placeholder="'+esc(ph)+'">');
  const select=(k,label,list,v)=>field(label,'<select id="sec-'+k+'">'+list.map(([id,name])=>option(id,name,id===v)).join('')+'</select>');
  const check=(k,label,v)=>'<label class="rp-toggle"><input type="checkbox" id="sec-'+k+'" '+(v?'checked':'')+'>'+esc(label)+'</label>';
  const grid=body=>'<div class="rp-grid">'+body+'</div>';
  function save(){
    for(const k of keys)if(control(k))rows[index][k]=read(k);
    vent=base.existing_drifts||control('vent').checked;
    policy=read('policy');provenance=read('origin');
  }
  function profile(){
    if(!window.MineProfile?.render||base.existing_drifts)return;
    const slot=control('profile');
    if(!slot)return;
    slot.textContent='';
    if(read('shape')!=='rectangle')return;
    const anchor=read('anchor'),n=k=>number({[k]:read(k)},k,k);
    let w,h,u,v;
    try{
      w=n('width');h=n('height');
      if(!(w>0&&h>0&&w<=1e9&&h<=1e9&&w*h>1e-12))throw Error();
    }catch{slot.textContent='请填写有效的矩形宽高以查看断面。';return;}
    if(!['floor','mid','own'].includes(anchor)){slot.textContent='选择轴线位置后显示断面。';return;}
    try{
      u=anchor==='own'?n('u'):0;
      v=anchor==='own'?n('v'):anchor==='mid'?h/2:0;
      if(Math.abs(u)>w/2||v<0||v>h)throw Error();
    }catch{slot.textContent='请填写断面内或边上的 U、V 坐标。';return;}
    // Attachment coordinates are measured from the floor midpoint. The
    // normal plane is measured from the supplied route anchor instead.
    const points=[[-w/2,0],[w/2,0],[w/2,h],[-w/2,h]].map(([x,y])=>[(x-u)*1000,(y-v)*1000]);
    slot.innerHTML=window.MineProfile.render({shape:'rectangle',width_m:w,height_m:h,section_xy_mm:points});
    const badge=slot.querySelector('.mp-state');
    if(badge)badge.textContent='附件输入';
    // This form edits the source parameters directly, including off-centre
    // anchors. Never ask for a network-style resize of that outline.
    slot.querySelectorAll('.mp-fields > .mp-field').forEach((field,i)=>{
      const key=i?'height':'width',button=slot.ownerDocument.createElement('button');
      button.type='button';button.className=field.className;button.dataset.profileField=key+'_m';
      button.title='定位到'+(i?'高度':'宽度')+'输入框';
      button.append(...field.childNodes);field.replaceWith(button);
      button.addEventListener('click',()=>{control(key).focus();control(key).select();});
    });
  }
  function refresh(){
    if(!base.existing_drifts){
      control('rect').hidden=read('shape')!=='rectangle';
      control('arch').hidden=read('shape')!=='three_center';
      control('uv').hidden=read('anchor')!=='own';
      control('xyz').hidden=read('up')!=='own';
      profile();
    }
    control('air').hidden=!base.existing_drifts&&!control('vent').checked;
  }
  function edit(){
    const r=rows[index],a=base.routes[index],old=base.existing_drifts;
    const options=base.routes.map((v,i)=>option(String(i),(i+1)+'　'+v.id+' · '+type(v)+
      (old?rows[i].k?' · 已录':'':rows[i].source&&rows[i].up&&rows[i].anchor?' · 已录':''),i===index)).join('');
    const section=old?line('已封存断面',a.profile+'　'+num(a.width_m)+' × '+num(a.height_m)+' m'):
      '<div class="sec-form">'+grid(select('shape','断面形状',shapes,r.shape)+input('width','宽 m',r.width))+
      '<div id="sec-rect">'+input('height','高 m',r.height)+'</div>'+
      '<div id="sec-arch">'+grid(input('spring','直墙高 m',r.spring)+input('rise','矢高 m',r.rise)+
        input('radius','侧弧半径 m',r.radius)+input('count','每弧分段数',r.count,'1 至 40 的整数'))+'</div>'+
      grid(select('anchor','轴线在断面中的位置',anchors,r.anchor)+select('up','首段参考方向',refs,r.up))+
      '<div id="sec-uv">'+grid(input('u','U 坐标 m',r.u)+input('v','V 坐标 m',r.v))+'</div>'+
      '<div id="sec-xyz">'+grid(input('x','东分量',r.x)+input('y','北分量',r.y)+input('z','上分量',r.z))+'</div>'+
      (window.MineProfile?.render?'<div id="sec-profile"></div>':'')+
      input('source','本条断面、锚点和朝向依据',r.source,'填写图号、版次、断面或位置说明',true)+'</div>';
    show(old?'补录风路条件':'编制井巷断面附件',
      '<div class="rp-job rp-good"><b>'+esc(base.project)+'</b>'+
      (base.linxi_ready?button('sec-demo','填入林溪练习值','book'):'')+'</div>'+
      '<div class="sec-nav"><select id="sec-route" aria-label="路线">'+options+'</select>'+
      button('sec-prev','上一条','','framed',index===0?'disabled':'')+
      button('sec-next','下一条','','framed',index===rows.length-1?'disabled':'')+'</div>'+
      info('轴长 '+num(a.length_m)+' m　·　'+a.segments+' 段　·　东、北、高均用米')+
      line('起点',a.start_m.map(num).join(' / '))+line('首段终点',a.second_m.map(num).join(' / '))+
      (!old?'<div class="sec-ref">'+info('方案参考宽高 '+num(base.reference_width_m)+' × '+num(base.reference_height_m)+' m')+
      button('sec-ref','用作矩形尺寸')+'</div>':'')+section+
      '<div class="rp-join">'+(old?'':check('vent','另给全网风路条件',vent))+
      '<div id="sec-air">'+grid(input('k','本条 k（kg/m³）',r.k)+
      select('policy','全网断面处理方式',[['exact','只接受原矩形'],['area_perimeter','等面积与周长'],['area_resistance','等面积与阻力']],policy))+
      input('origin','全网系数、适用范围和断面处理依据',provenance,'注明来源和版次',true)+'</div></div>'+
      '<div class="sec-ref">'+button('sec-copy','复制到同类空白路线','copy')+
      info('仅复制到其余“'+type(a)+'”空白条目。请逐条核对。')+'</div>'+
      info('已填写 '+rows.filter(x=>old?x.k:x.source&&x.up&&x.anchor).length+' / '+rows.length+' 条。坐标方向和轴线位置按原始图件确认。'),
      button('result','返回成果','left')+action('sec-check','复核全部路线','check'));
    control('route').onchange=()=>{save();index=Number(read('route'));edit();};
    for(const k of ['shape','anchor','up','vent'])if(control(k))control(k).onchange=refresh;
    if(!old&&window.MineProfile?.render)for(const k of ['width','height','u','v'])control(k).oninput=profile;
    refresh();
  }
  function number(row,key,label){
    const value=String(row[key]??'').trim();
    if(!value||!/^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?$/.test(value)||!Number.isFinite(Number(value)))
      throw Error(row.id+' 请填写有效的'+label+'。');
    return Number(value);
  }
  function param(row){
    const n=(k,l)=>number(row,k,l);
    const item={id:row.id};
    if(!base.existing_drifts){
      if(!row.shape||!row.up||!row.anchor||!row.source)throw Error(row.id+' 缺少形状、方向、定位或出处。');
      item.shape=row.shape;item.width=n('width','断面宽度');item.source=row.source;
      if(row.shape==='rectangle')item.height=n('height','断面高度');
      else Object.assign(item,{spring_height:n('spring','直墙高'),rise:n('rise','矢高'),
                         side_radius:n('radius','侧弧半径'),segments_per_arc:n('count','分段数')});
      item.anchor=row.anchor==='own'?[n('u','U 坐标'),n('v','V 坐标')]:
          [0,row.anchor==='floor'?0:(item.height??(item.spring_height+item.rise))/2];
      item.up=row.up==='own'?[n('x','东分量'),n('y','北分量'),n('z','上分量')]:directions[row.up];
    }
    if(vent)item.k_kg_m3=n('k','摩擦系数 k');
    return item;
  }
  function diagram(p){
    const points=p.points;
    let lo=Infinity,hi=-Infinity,bot=Infinity,top=-Infinity;
    for(const [x,y] of points){lo=Math.min(x,lo);hi=Math.max(x,hi);bot=Math.min(y,bot);top=Math.max(y,top);}
    const k=Math.min(142/(hi-lo),89/(top-bot));
    const vals=points.map(([x,y])=>[90+(x-(lo+hi)/2)*k,57-(y-(bot+top)/2)*k].join(',')).join(' ');
    return '<div class="sec-sketch"><svg viewBox="0 0 180 115" role="img" aria-label="断面轮廓">'+
      '<polygon fill="var(--sel)" stroke="var(--brand)" stroke-width="1.6" points="'+esc(vals)+'"></polygon></svg><b>'+esc(p.id)+'</b></div>';
  }
  function reviewed(p){
    checked=p;
    const m=p.metrics;
    const tip=p.status==='ready_initial'?'初始风路条件齐全，尚未执行原生重算。':
      p.status==='needs_conditions'?'只生成井巷断面，尚无完整风路条件。':'网络需要复核，当前不会启用联用会话。';
    const drawn=p.drawings||[];
    show('核对断面与风路',cards([['路线',p.route_count+' 条'],['总轴长',num(m.total_length_m)+' m'],['网络',m.nodes+' 节点 / '+m.airways+' 风路'],
       ['独立环路',m.cycles+' 个']])+
      note(tip+(p.overlaps?' 检出 '+p.overlaps+' 对实体正体积相交，重叠量未扣减。':''),'warnbox')+
      '<div class="sec-sketches">'+drawn.map(diagram).join('')+'</div>'+
      (p.profiles.length>drawn.length?info('仅示前 '+drawn.length+' 个断面轮廓。'):'')+
      p.profiles.map(w=>line(w.id+' · '+num(w.width_m)+' × '+num(w.height_m)+' m',
        '断面 '+num(w.area_m2)+' m²　·　网格 '+num(w.mesh_area_m2)+' m²')).join('')+
      extra('路线与定位依据',original.routes.map(x=>line(x.id,
        (x.shape?(x.shape==='rectangle'?'矩形':'三心拱')+'　·　锚点 '+x.anchor.join(', ')+'　·　方向 '+x.up.join(', ')+'　·　'+x.source:'原断面')+
        (x.k_kg_m3?'　·　k = '+x.k_kg_m3:''))).join('')+(original.vent_source?line('风路依据',original.vent_source):''))+
      extra('核对说明',p.notes.map(t=>note(t)).join(''))+
      note('将附件写入「工作台资料」新目录，回到建模表单后仍可补充工况或修改新轮次名称。'),
      button('sec-back','返回录入','left')+action('sec-save','生成附件并带回','check'));
  }
  function handle(el,k){
    if(k==='sec-load')return run('复核地下中心线',async()=>{
      base=await invoke('sections',{project:el.dataset.project,expected_sha256:el.dataset.pin});
      rows=base.routes.map(v=>({id:v.id}));
      index=0;policy='exact';provenance='';vent=base.existing_drifts;edit();
    });
    if(k==='sec-demo'&&base.linxi_ready){
      for(const r of rows){
        if(!base.existing_drifts)Object.assign(r,{width:4,height:3,shape:'rectangle',up:r.id==='ACCESS'?'n':'z',
          anchor:'mid',source:'林溪教学 A1 · 矩形轴线居中，竖轴指北，平巷向上'});
        r.k=r.id==='ACCESS'?0.014:0.012;
      }
      vent=true;policy='exact';provenance='林溪表单练习 A3 · 主开拓与中段采用不同的虚拟摩擦系数，各路线内一致。';return edit();
    }
    if(k==='sec-ref'){
      control('shape').value='rectangle';
      control('width').value=base.reference_width_m;control('height').value=base.reference_height_m;
      refresh();return;
    }
    if(k==='sec-back')return edit();
    if(k==='sec-copy'){
      save();param(rows[index]);
      let updated=0;
      for(let i=0;i<rows.length;i++){
        if(index===i||type(base.routes[index])!==type(base.routes[i])||
          keys.some(key=>String(rows[i][key]??'').trim()))continue;
        rows[i]={...rows[index],id:rows[i].id};updated++;
      }
      edit();if(!updated)throw Error('没有同类的空白路线，未替换已填条目。');return;
    }
    if(k==='sec-prev'||k==='sec-next'){
      save();index=Math.min(rows.length-1,Math.max(0,index+(k==='sec-next'?1:-1)));return edit();
    }
    if(k==='sec-check'){
      save();
      const params=rows.map((r,i)=>{
        try{return param(r);}catch(e){index=i;edit();throw e;}
      });
      if(vent&&!provenance)throw Error('请填写全网摩擦系数及断面处理的出处。');
      original={project:base.project,expected_sha256:base.expected_sha256,routes:params,
          ...(vent?{section_policy:policy,vent_source:provenance}:{})};
      return run('计算断面与轴线交点',async()=>reviewed(await invoke('sections',original)));
    }
    if(k==='sec-save')return run('核对并写入独立附件',async()=>{
      const result=await invoke('save_sections',{...original,preview_sha256:checked.preview_sha256});
      next(result);
    });
  }
  return {handle};
};
