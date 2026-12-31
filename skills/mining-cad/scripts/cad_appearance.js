// Independent per-sheet styles. Keep model geometry, CAD preview tickets and library revisions separate.
(function(global){
'use strict';
const scopes={layers:'图层',frame:'图框',legend:'图例'};
const captions={color:'线色',width:'线宽',dash:'线型',fill:'填充色',point:'点大小',symbol:'点符号',textColor:'字色',weight:'字形',size:'字号',
  accent:'强调色',panel:'分栏底色',border:'外框',heading:'图例标题',sample:'线样长度',label:'条目名称',
  banner:'图签附注',reference:'图签编号',sync:'同步主图'};
const lists={
  symbol:{circle:'○ 圆形',square:'□ 方形',diamond:'◇ 菱形',cross:'＋ 十字形'},
  weight:{regular:'常规',bold:'加粗'},dash:{solid:'实线',dash:'虚线',dot:'点线',axis:'点划线'},
  border:{single:'单框',double:'双框',corner:'角标框'},sample:{short:'短',normal:'标准',long:'长'}
};
const defaults={border:'double',weight:'regular',size:100,point:100,symbol:'circle',sample:'normal',dash:'solid',
  color:'#172f40',fill:'#ddecef',accent:'#006f69',textColor:'#172f40',panel:'#eaf2f2'};
const colors=['color','fill','textColor','accent','panel'];
const limits={heading:14,label:32,banner:32,reference:14};
const copy=v=>JSON.parse(JSON.stringify(v));
const plain=o=>o&&typeof o==='object'&&!Array.isArray(o);
function compact(data){
  if(!plain(data))return data;
  const out={};
  for(const [key,v] of Object.entries(data)){
    const val=compact(v);
    if((plain(val)&&!Object.keys(val).length)||val===undefined||val==='')continue;
    out[key]=val;
  }
  return out;
}
const fold=v=>String(v).normalize('NFC').toUpperCase().toLowerCase().normalize('NFC');
const normalizeHex=v=>typeof v==='string'&&/^#[0-9a-f]{6}$/i.test(v)?v.toLowerCase():null;
function option(value,label,selected=false){
  return '<option value="'+escape(value)+'"'+(selected?' selected':'')+'>'+escape(label)+'</option>';
}
function escape(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function button(op,label,cls='',disabled=false){
  return '<button type="button" class="'+cls+'" data-ink-action="'+op+'"'+(disabled?' disabled':'')+'>'+label+'</button>';
}
function create(host,api){
  let spec=null,styles=copy(api.initial||{}),applied=copy(styles),scope='layers',available=false,open=false;
  let library=null,loading=false,message='',warning=false,confirm='',failed=false,mono=false;
  const selection=new Map(),names=new Map(),choices=new Map();
  let libraryOpen=false,leave=null;
  const el=s=>host.querySelector(s);
  const stamp=()=>spec.family+'/'+scope;
  const page=()=>styles[spec.family]||{};
  const value=()=>page()[scope]||{};
  const rows=()=>scope==='layers'?spec.layers:scope==='legend'?spec.legend:[];
  const selected=()=>rows().find(r=>r.key===selection.get(stamp()))||rows()[0];
  const dirty=()=>JSON.stringify(compact(styles))!==JSON.stringify(compact(applied));
  const edited=(group)=>Object.keys(page()[group]||{}).length>0;
  const live=()=>api.active()&&host.isConnected;
  const pickList=()=>library?.items?.filter(i=>i.scope===scope)||[];
  const chosen=()=>pickList().find(i=>i.name===choices.get(stamp()));
  function messageText(text,bad=false){
    message=text;warning=bad;
    const m=el('.ca-message');
    if(m){m.hidden=!text;m.textContent=text;m.classList.toggle('ca-error',bad);}
  }
  function assign(next){
    const family=spec.family;
    const candidate=compact({...styles,[family]:{...page(),[scope]:next}});
    // Focusing the discard prompt can dispatch an input's final change event.
    // It is the same value, so keep the prompt and the pending decision intact.
    if(JSON.stringify(candidate)===JSON.stringify(styles))return;
    leave=null;
    const box=el('.ca-exit');if(box)box.hidden=true;
    styles=candidate;
    messageText('');confirm='';
    refresh();
  }
  function affect(prop,val,group){
    const next=copy(value()),row=selected();
    if(group==='item'&&row){
      const target=scope==='legend'?(next.items??={}):next;
      (target[row.key]??={})[prop]=val;
    }else next[prop]=val;
    assign(next);
  }
  function refresh(){
    const changed=dirty();
    api.onDirty(changed||failed||!available,changed);
    if(!spec)return;
    host.dataset.dirty=String(changed||failed);
    const status=el('.ca-status');
    if(status)status.textContent=failed?'上次预览失败':changed?'图纸待更新':Object.keys(page()).length?'已应用':'原始样式';
    const update=el('[data-ink-action=apply]');
    if(update)update.disabled=loading||(!changed&&!failed);
    const reset=el('[data-ink-action=reset]');
    if(reset)reset.disabled=loading||!edited(scope);
    const undo=el('[data-ink-action=undo]');
    if(undo)undo.hidden=!changed;
    const save=el('[data-ink-action=save]');
    if(save){
      const name=(names.get(stamp())||'').trim().normalize('NFC');
      const reason=loading?'正在访问样式库。':!library?'请先刷新样式库。':failed?'请修正错误并更新预览。':
        changed||!available?'先更新预览，确认效果后即可保存。':!edited(scope)?'先修改至少一项'+scopes[scope]+'设置。':
        !name||name.length>40?'请填写 1 至 40 个字符的样式名称。':'';
      save.disabled=!!reason;save.title=reason;
      const why=el('.ca-why');
      if(why){why.hidden=!reason;why.textContent=reason;}
    }
    for(const tab of host.querySelectorAll('[data-ink-tab]'))tab.classList.toggle('is-styled',edited(tab.dataset.inkTab));
    drawChip();
  }
  const penKeys=['color','width','dash','fill','symbol','point'],typeKeys=['textColor','weight','size'];
  const take=(rule,keys)=>Object.fromEntries(keys.filter(k=>Object.hasOwn(rule||{},k)).map(k=>[k,rule[k]]));
  const legendKeys=()=>[...(spec.heading!==false?['heading']:[]),...(spec.framed&&spec.sample!==false?['sample']:[]),...typeKeys];
  const hasPen=row=>!row?.fixed&&row?.layer&&penKeys.some(k=>Object.hasOwn(row.source||{},k));
  function compatible(data){
    const framed=['border','panel','accent','banner','reference'];
    const sizeCap=(rule,limit=100)=>{
      if(rule.size>limit)delete rule.size;
      return rule;
    };
    if(scope==='frame')return sizeCap(take(data,['color','width','dash',...typeKeys,...(spec.framed?framed:[])]));
    const legend=scope==='legend';
    if(!rows().some(r=>!r.fixed))return {};
    const obj=legend?sizeCap(take(data,legendKeys())):{},rules={};
    for(const row of rows()){
      if(row.fixed)continue;
      const input=(legend?data.items:data)?.[row.key];
      if(!input)continue;
      const keys=Object.keys(row.source||{});
      if(legend)keys.push('label',...(hasPen(row)?['sync']:[]));
      const next=sizeCap(take(input,keys),legend&&spec.framed?110:100);
      if(Object.keys(next).length)rules[row.key]=next;
    }
    if(!legend)return rules;
    if(Object.keys(rules).length)obj.items=rules;
    return obj;
  }
  function loadPreset(saved){
    const next=compatible(saved);
    if(!Object.keys(next).length)
      return messageText('这份'+scopes[scope]+'样式在当前图纸没有可用项，原设置已保留。',true);
    const count=o=>Object.values(o).reduce((n,v)=>n+(plain(v)?count(v):1),0);
    const partial=count(compact(next))<count(compact(saved));
    // An exchange file may deliberately omit private labels and title-block text.
    // Apply only supplied fields. An explicit false also turns off an existing link.
    const existing=value();
    const merge=(a,b)=>Object.fromEntries([...new Set([...Object.keys(a),...Object.keys(b)])].map(k=>
      [k,!Object.hasOwn(b,k)?a[k]:plain(b[k])?merge(a[k]||{},b[k]):b[k]]));
    const merged=merge(existing,next);
    let linked=0,off=0;
    if(scope==='legend')for(const [key,item] of Object.entries(next.items||{})){
      const current=merged.items[key];
      if(item.sync===false)off++;
      if(current.sync&&penKeys.some(k=>Object.hasOwn(current,k)))linked++;
    }
    assign(merged);render();
    const note=(partial?'仅套用本图支持的设置。':'')+
      (linked?linked+' 项图例会同步主图符号。':'')+(off?off+' 项图例明确关闭同步。':'');
    messageText(note+(dirty()?'已套用，更新预览后可导出。':'当前已使用此样式。'));
  }
  function inherited(sel=selected()){
    if(!sel||sel.fixed)return {};
    if(scope==='legend')return {...take(page().layers?.[sel.layer],penKeys.filter(k=>Object.hasOwn(sel.source,k))),...take(value(),typeKeys)};
    return {};
  }
  function livePen(sel=selected()){
    const override={},partial=[];
    if(scope!=='layers'||!sel)return {override,partial};
    const other=spec.legend.find(r=>!r.fixed&&r.layer===sel.key);
    const links=Object.entries(sel.bindings||(other?{[other.key]:penKeys}:{}));
    for(const key of penKeys){
      if(!Object.hasOwn(sel.source,key))continue;
      const values=links.filter(([,props])=>props.includes(key)).map(([id])=>{
        const item=page().legend?.items?.[id];
        return item?.sync?item[key]:undefined;
      });
      if(!values.some(v=>v!==undefined))continue;
      if(values.every(v=>v===values[0]))override[key]=values[0];
      else partial.push(key);
    }
    return {override,partial};
  }
  function pointChip(symbol,x,r,fill,stroke){
    const t=r/3;
    const vertices=symbol==='square'?[[-r,-r],[r,-r],[r,r],[-r,r]]:
      symbol==='diamond'?[[0,-r],[r,0],[0,r],[-r,0]]:
      symbol==='cross'?[[-t,-r],[t,-r],[t,-t],[r,-t],[r,t],[t,t],[t,r],[-t,r],[-t,t],[-r,t],[-r,-t],[-t,-t]]:null;
    const ink=' fill="'+(fill||'none')+'" '+stroke+' stroke-linejoin="round"/>';
    return vertices?'<path d="M'+vertices.map(([u,v])=>(x+u)+','+(15+v)).join(' ')+'Z"'+ink:
      '<circle cx="'+x+'" cy="15" r="'+r+'"'+ink;
  }
  function drawChip(){
    const node=el('.ca-swatch');if(!node)return;
    const sel=selected(),s=value(),rule=scope==='frame'?s:sel?.fixed?{}:scope==='legend'?s.items?.[sel?.key]:s[sel?.key];
    const source=inherited(sel),{override,partial}=livePen(sel);
    // A family preset can contain fields unsupported on the current sheet.
    const ink={...sel?.source,...source,...(scope==='frame'?rule:take(rule,Object.keys(sel?.source||{}))),...override};
    if(scope==='frame'&&spec.family.startsWith('RD-'))ink.border??='single';
    const fill=normalizeHex(ink.fill)||normalizeHex(ink.panel),color=normalizeHex(ink.color)||normalizeHex(ink.textColor)||defaults.color;
    const dash=({solid:'none',dash:'9 5',dot:'2 4',axis:'14 4 2 4'})[ink.dash]||'none';
    const width=Number.isFinite(ink.width)?Math.min(5,Math.max(.8,ink.width/18)):1.5;
    const point=Object.hasOwn(sel?.source||{},'point')&&Number.isFinite(ink.point)?Math.min(10,ink.point/16):0;
    const line='color' in ink&&(!point||Object.hasOwn(sel.source,'dash'));
    const stroke='stroke="'+color+'" stroke-width="'+width+'" stroke-dasharray="'+dash+'"';
    const frame=scope==='frame',hasText=frame||'textColor' in ink;
    const split=hasText&&!frame&&('color' in ink||point||fill);
    const label=frame?'A3':'文字';
    const hint=el('.ca-inherit');
    if(hint){
      const covered=Object.keys(override).filter(k=>Object.hasOwn(sel.source,k));
      const shared=Object.keys(source).filter(k=>penKeys.includes(k)&&!Object.hasOwn(rule||{},k)&&Object.hasOwn(sel.source,k));
      const inheritedHint=covered.length?'小样使用图例同步的'+covered.map(k=>captions[k]).join('、')+'。到「图例」取消同步，可改回图层设置。':
        shared.length?'小样沿用图层的'+shared.map(k=>captions[k]).join('、')+'。':'';
      hint.textContent=inheritedHint+(partial.length?'部分图元的'+partial.map(k=>captions[k]).join('、')+
        '由图例单独设置，小样仅示图层样式。':'');
      hint.hidden=!hint.textContent;
    }
    const corners='<path d="M6 10V4H18 M122 4H134V10 M6 20V26H18 M122 26H134V20" fill="none" '+stroke+'/>';
    const outer='<rect x="5" y="4" width="130" height="22" fill="none" '+stroke+'/>';
    const inner='<rect x="10" y="8" width="120" height="14" fill="'+(fill||'#fff')+'" '+stroke+'/>';
    const fs=Math.min(14,Math.max(9,12*(Number.isFinite(ink.size)?ink.size/100:1)));
    node.innerHTML='<svg aria-hidden="true" viewBox="0 0 140 30">'+
      (frame?(ink.border==='single'?'':ink.border==='corner'?corners:outer)+inner:
        (fill&&!point?'<rect x="7" y="6" width="'+(split?77:126)+'" height="18" fill="'+fill+'"/>':'')+
        (line?'<path d="M7 15H'+(split?84:133)+'" fill="none" '+stroke+'/>':'')+
        (point?pointChip(ink.symbol,split?45:70,point,fill,
          'stroke="'+('color' in ink?color:'none')+'" stroke-width="'+width+'"') :''))+
      (hasText?'<text x="'+(split?112:70)+'" y="19" text-anchor="middle" font-size="'+fs+'" font-weight="'+
        (ink.weight==='bold'?'bold':'normal')+'" fill="'+(normalizeHex(ink.textColor)||defaults.textColor)+'">'+label+'</text>':'')+'</svg>';
  }
  function field(key,rule,source={},mode='base'){
    const current=rule[key],orig=Object.hasOwn(source,key)?source[key]:defaults[key];
    const title=captions[key],id=mode+'-'+key;
    const bind=' data-ink-field="'+key+'" data-mode="'+mode+'" aria-label="'+title+'"';
    const inherited=current===undefined;
    const hint=orig===null?'多种':orig===undefined?'原值':orig;
    const reset=key==='sync'?'恢复为未指定':('恢复'+title);
    const clear='<button type="button" class="ca-clear" data-ink-clear="'+key+'" data-mode="'+mode+
      '" aria-label="'+reset+'" title="'+reset+'"'+(inherited?' disabled':'')+'>↶</button>';
    let widget='';
    if(colors.includes(key)){
      const hex=normalizeHex(current)||normalizeHex(orig);
      widget='<label class="ca-color"><input type="color"'+bind+' value="'+(hex||defaults[key])+'">'+
        '<span class="ca-hex">'+escape(hex||hint)+'</span></label>';
    }else if(limits[key]){
      const placeholder=source[key]||({banner:'设计单位或说明',reference:'420 x 297 mm',heading:'默认标题'})[key]||'原值';
      widget='<input type="text" maxlength="'+limits[key]+'"'+bind+' autocomplete="off" placeholder="'+escape(placeholder)+'" value="'+escape(current)+'">';
    }else if(key==='sync'){
      widget='<select'+bind+'>'+option('','未指定',inherited)+option('false','明确关闭',current===false)+
        option('true','开启同步',current===true)+'</select>';
    }else{
      const choices=lists[key]||Object.fromEntries((key==='width'?spec.widths:key==='point'?[60,80,100,120,140,160]:
        scope==='legend'&&mode==='item'&&spec.framed?[80,85,90,95,100,105,110]:[80,85,90,95,100]).map(n=>[n,key==='width'?(n/100).toFixed(2)+' mm':n+'%']));
      const label=choices[orig]||hint;
      widget='<select'+bind+'>'+option('',orig==null?hint:'原 · '+label,inherited)+
        Object.entries(choices).map(([k,t])=>option(k,t,String(current)===k)).join('')+'</select>';
    }
    return '<div class="ca-field" data-ink-id="'+id+'"><span>'+title+'</span>'+widget+clear+'</div>';
  }
  function fields(keys,rule,src,mode){return keys.map(k=>field(k,rule,src,mode)).join('');}
  function editor(){
    const row=selected(),s=value(),mark='<span class="ca-swatch"></span>';
    const text=['textColor','weight','size'];
    if(scope==='frame'){
      return '<div class="ca-caption"><strong>图框</strong>'+mark+'</div>'+
        fields([...(spec.framed?['border']:[]),'color','width','dash',...text],s,spec.family.startsWith('RD-')?{border:'single'}:{},'base')+
        (spec.framed?fields(['accent','panel','banner','reference'],s,{},'base'):'')+
        (spec.family.startsWith('RD-')?'<small>主框左侧留 30 mm，其余 10 mm。双框和角标会在主框外另加装饰。</small>':'')+
        '<small>保留原图名、比例、来源及安全说明。图签附注过长时请缩短文字。</small>';
    }
    if(!row)return '<small>本图暂无可单独修改的'+scopes[scope]+'。</small>';
    const legend=scope==='legend',rule=(legend?s.items?.[row.key]:s[row.key])||{};
    const selector='<label class="ca-target"><span>'+(legend?'图例条目':'图层')+'</span><select data-ink-target aria-label="'+(legend?'选择图例条目':'选择图层')+'">'+
      rows().map(r=>option(r.key,r.label+(legend?'':' · '+r.count)+((legend?s.items?.[r.key]:s[r.key])?' *':''),r.key===row.key)).join('')+'</select></label>';
    const source=row.source||{},src={...source,...inherited(row)},keys=[...penKeys,...text].filter(k=>Object.hasOwn(source,k));
    const link=legend&&hasPen(row);
    return (legend?'<div class="ca-caption"><strong>图例通用设置</strong></div>'+
      fields(legendKeys(),s,{},'base'):'')+
      selector+'<div class="ca-caption"><code>'+escape(row.layer||row.key)+'</code>'+mark+'</div>'+
      '<small class="ca-inherit" hidden></small>'+
      (row.fixed?'<small>数据缺测提示随资料自动更新，保留原标识和文字。</small>':
      (legend?field('label',rule,{label:row.label},'item'):'')+fields(keys,rule,src,'item'))+
      (link?field('sync',rule,{},'item')+'<small>开启后，图例符号优先于图层设置。关闭会解除覆盖。另存样式时选「未指定」，套用时保留目标图的同步设置。</small>':'')+
      (!legend?'<small>只影响当前图种。修改图层时，未单独设置的图例样本会同步。</small>':'');
  }
  function libraryBox(){
    const list=pickList(),item=chosen(),key=stamp(),title=scopes[scope];
    const placeholder=library?list.length?'选择'+title+'样式':'尚未保存'+title+'样式':'读取样式库';
    const options=option('',placeholder,!item)+list.map(i=>option(i.name,i.name,i===item)).join('');
    return '<div class="ca-library"><div class="ca-inline">'+
      '<select data-ink-user aria-label="选择已保存的'+title+'样式">'+options+'</select>'+
      button('load','套用','framed',!item||loading)+button('reload','刷新','link',loading)+'</div>'+
      '<div class="ca-inline"><input type="text" data-ink-name placeholder="为'+title+'样式命名" aria-label="'+title+'样式名称" maxlength="40" autocomplete="off" value="'+
      escape(names.get(key))+'">'+button('save','保存'+title,'framed',true)+'</div>'+
      '<small class="ca-why" role="status" hidden></small>'+
      (item?'<div class="ca-remove">'+button('remove','删除所选样式','link',loading)+'</div>':'')+
      (confirm?'<div class="ca-verify"><span>'+escape(confirm==='save'?'覆盖同名样式？':'删除「'+item?.name+'」？')+'</span>'+
        button('cancel','取消','framed')+button('yes','确认','primary')+'</div>':'')+
      '<small>桌面和侧栏共用本机样式库。只改样式中列出的字段，保留其余设置。要从原图开始，请先重置本组。</small></div>';
  }
  function render(){
    if(!spec)return;
    leave=null;
    const title=scopes[scope];
    const tabs=Object.entries(scopes).map(([k,label])=>'<button type="button" data-ink-tab="'+k+'" aria-pressed="'+(k===scope&&open)+
      '" aria-controls="csAppearanceFields" aria-expanded="'+(k===scope&&open)+'">'+label+'</button>').join('');
    const changed=dirty();
    host.innerHTML='<div class="ca-heading"><strong>出图样式</strong><code>'+escape(spec.family)+'</code>'+
      (api.backToSheet?button('back-to-sheet','返回图纸','link ca-back'):'')+
      '<span class="ca-status"></span></div><div class="ca-tabs" role="group" aria-label="出图样式">'+tabs+'</div>'+
      '<div id="csAppearanceFields"'+(open?'':' hidden')+'>'+
      (open?'<div class="ca-fields">'+editor()+'</div>'+
        '<div class="ca-actions">'+button('reset','重置'+title,'link')+
        '<button type="button" data-ink-action="library" class="framed" aria-expanded="'+libraryOpen+'">'+title+'样式库</button></div>'+
        (libraryOpen?libraryBox():''):'')+'</div>'+
      '<p class="ca-message" role="status" hidden></p>'+
      '<div class="ca-apply"'+(!changed&&!failed?' hidden':'')+'>'+
        '<div class="ca-exit" role="alert" hidden><small>本次样式修改尚未应用。</small>'+
          button('stay','继续编辑','framed')+button('discard','放弃并退出','link')+'</div>'+
        '<small>更新预览或还原修改后可换图。</small>'+button('undo','还原修改','framed')+
        button('apply','更新预览','primary')+'</div>'+
      (mono&&open?'<small>灰度预览会转换彩色笔。切换到彩色可查看所选颜色。</small>':'');
    host.classList.toggle('ca-open',open);
    messageText(message,warning);
    refresh();
    if(open&&libraryOpen&&!loading&&!confirm&&global.CadStyleTransfer){
      const root=el('.ca-library');
      if(root)global.CadStyleTransfer.mount(root,{scope,library,current:chosen(),service:api.service,
        alive:()=>live()&&root.isConnected&&!api.busy()&&!loading,
        imported:(reply,name)=>{
          library=reply;choices.set(stamp(),name);names.set(stamp(),name);
          messageText('已导入'+scopes[scope]+'「'+name+'」，点击套用可预览。');render();
        }});
    }
  }
  function changed(){
    const bar=el('.ca-apply');if(bar)bar.hidden=!dirty()&&!failed;
    const ask=el('.ca-verify');if(ask)ask.remove();
  }
  async function service(op,verified=false){
    if(loading||!live())return;
    const name=(names.get(stamp())||'').trim().normalize('NFC'),item=chosen();
    const currentKey=stamp(),nameBefore=names.get(currentKey),choiceBefore=choices.get(currentKey);
    if(op==='save'&&(!name||name.length>40))return messageText('请先为样式填写一个名称。',true);
    if(op==='save'&&(dirty()||failed||!available||!edited(scope)))return messageText('请先预览并检查当前样式。',true);
    if(op==='remove'&&!item)return;
    if(op!=='list'&&(!library||(!verified||confirm!==op)&&(op==='remove'||pickList().some(i=>fold(i.name)===fold(name))))){
      if(!library)return messageText('请刷新样式库。',true);
      confirm=op;render();el('[data-ink-action=cancel]')?.focus();return;
    }
    const body=op==='list'?{op}:{op,scope,name:op==='remove'?item.name:name,revision:library.revision};
    if(op==='save'){body.data=copy(value());body.replace=!!(verified&&confirm==='save');}
    loading=true;confirm='';host.setAttribute('aria-busy','true');
    messageText(op==='list'?'正在读取样式库…':'正在保存样式库…');
    refresh();
    try{
      const r=await api.service(body);
      if(!live())return;
      if(!r?.ok||typeof r.revision!=='string'||!Array.isArray(r.items))throw Error('样式库返回内容不完整。');
      library=r;
      const same=names.get(currentKey)===nameBefore&&choices.get(currentKey)===choiceBefore;
      if(op==='save'){
        if(same){choices.set(currentKey,name);names.set(currentKey,name);}
        messageText('已单独保存'+scopes[body.scope]+'样式「'+name+'」。');
      }else if(op==='remove'){
        if(same){choices.delete(currentKey);names.delete(currentKey);}
        messageText('已删除本机样式。当前图纸保持原样。');
      }else messageText('');
    }catch(e){
      if(!live())return;
      messageText((e?.message||String(e))+' 请刷新后重试。',true);
    }finally{
      loading=false;
      if(live()){host.removeAttribute('aria-busy');render();}
    }
  }
  function handleField(node){
    const prop=node.dataset.inkField;
    if(!prop||!Object.hasOwn(captions,prop))return;
    let val=node.value;
    if(limits[prop])val=val.trim().normalize('NFC');
    if(prop==='sync'){
      if(!['','true','false'].includes(val))return;
      val=val===''?undefined:val==='true';
    }
    if(['size','point','width'].includes(prop)&&val!=='')val=Number(val);
    if(colors.includes(prop)){
      val=normalizeHex(val);
      if(!val)return;
      node.nextElementSibling.textContent=val;
    }
    affect(prop,val,node.dataset.mode);
    const clear=node.closest('.ca-field')?.querySelector('button');
    if(clear)clear.disabled=val===''||val===undefined;
    changed();
  }
  host.addEventListener('input',e=>{
    if(!live()||!spec||api.busy())return;
    const t=e.target;
    if(Object.hasOwn(t.dataset,'inkName')){
      names.set(stamp(),t.value);confirm='';el('.ca-verify')?.remove();messageText('');refresh();
    }
    if(t.dataset.inkField)handleField(t);
  });
  host.addEventListener('change',e=>{
    if(!live()||!spec||api.busy())return;
    const t=e.target;
    if(t.dataset.inkField){
      if(limits[t.dataset.inkField])t.value=t.value.trim().normalize('NFC');
      return handleField(t);
    }
    if(Object.hasOwn(t.dataset,'inkTarget')){
      api.clearPick?.();selection.set(stamp(),t.value);confirm='';render();el('[data-ink-target]')?.focus({preventScroll:true});
    }else if(Object.hasOwn(t.dataset,'inkUser')){
      choices.set(stamp(),t.value);names.set(stamp(),t.value);confirm='';render();el('[data-ink-user]')?.focus({preventScroll:true});
    }
  });
  host.addEventListener('click',e=>{
    const b=e.target.closest('button');if(!b||b.disabled||!live()||!spec||api.busy()||loading)return;
    const {inkAction:op,inkTab:tab,inkClear:clear,mode}=b.dataset;
    if(op==='back-to-sheet'){api.backToSheet?.();return;}
    if(tab&&Object.hasOwn(scopes,tab)){
      api.clearPick?.();
      open=scope!==tab||!open;scope=tab;confirm='';messageText('');render();
      el('[data-ink-tab="'+scope+'"]')?.focus({preventScroll:true});
      if(open)el('.ca-tabs')?.scrollIntoView({block:'nearest'});
      return;
    }
    if(clear){
      affect(clear,undefined,mode);render();
      el('[data-ink-id="'+mode+'-'+clear+'"] [data-ink-field]')?.focus({preventScroll:true});
      return;
    }
    if(op==='library'){
      libraryOpen=!libraryOpen;confirm='';messageText('');render();
      if(libraryOpen){
        el('.ca-library')?.scrollIntoView({block:'nearest'});
        return service('list');
      }
      return;
    }
    if(op==='stay'||op==='discard'){
      const exit=leave;leave=null;el('.ca-exit').hidden=true;
      if(op==='discard'&&exit)return exit();
      el('[data-ink-action=apply]')?.focus({preventScroll:true});return;
    }
    if(op==='apply')return api.preview();
    if(op==='reload')return service('list');
    if(op==='save'||op==='remove')return service(op);
    if(op==='yes'&&confirm)return service(confirm,true);
    if(op==='cancel'){confirm='';render();return;}
    if(op==='reset'){assign({});render();return;}
    if(op==='undo'){
      styles=copy(applied);confirm='';messageText('');render();
      if(failed)return api.preview();
      return;
    }
    if(op==='load'&&chosen())return loadPreset(chosen().data);
  });
  host.addEventListener('keydown',e=>{
    if(!spec||!live()||e.key!=='Enter'||e.repeat||e.isComposing||e.keyCode===229||!e.target.matches('input[type=text]')||api.busy()||loading)return;
    e.preventDefault();
    if(e.target.dataset.inkField&&dirty())return api.preview();
    if(Object.hasOwn(e.target.dataset,'inkName'))el('[data-ink-action=save]')?.click();
  });
  // A graphic reference is meaningful only in the catalog of this exact preview.
  // Never use selected() here: that function defaults to the first row.
  function describeTarget(ref){
    if(!available||!spec||!Array.isArray(ref)||ref.length!==3||ref.some(s=>typeof s!=='string'))return '';
    const [group,key,prop]=ref;
    if(!Object.hasOwn(scopes,group)||prop&&!Object.hasOwn(captions,prop))return '';
    if(group==='frame'){
      const keys=spec.framed?['color','textColor','accent','panel','border','banner','reference']:['color','textColor'];
      return !key&&keys.includes(prop)?'图框 · '+captions[prop]:'';
    }
    const list=spec[group];
    if(!key){
      if(group!=='legend'||!list.length)return '';
      if(prop==='textColor'&&list.some(r=>!r.fixed))return '图例 · 文字颜色';
      return prop==='heading'&&spec.heading?'图例 · 标题':'';
    }
    const row=list.find(s=>s.key===key);
    if(!row||row.fixed||(prop&&!(group==='legend'&&prop==='label')&&!Object.hasOwn(row.source||{},prop)))return '';
    const text=group==='legend'?(applied[spec.family]?.legend?.items?.[key]?.label||row.label):row.label;
    return scopes[group]+' · '+text+(group==='layers'?' · '+row.count+' 处':
      applied[spec.family]?.legend?.items?.[key]?.sync?' · 同步主图':'');
  }
  function holdReason(){
    if(!available||!live()||api.busy())return '请等预览完成。';
    if(loading||el('.ct-root[aria-busy="true"]'))return '请等样式库操作完成。';
    if(confirm||leave)return '请先处理右侧或下方的确认提示。';
    if(el('.ct-body:not([hidden])'))return '请先收起样式导入或导出面板。';
    return '';
  }
  function focusTarget(ref){
    if(!describeTarget(ref)||holdReason())return false;
    const [group,key,prop]=ref;
    open=true;scope=group;libraryOpen=false;
    if(key)selection.set(stamp(),key);
    messageText('');render();
    const mode=key?'item':'base';
    const row=prop?el('[data-ink-id="'+mode+'-'+prop+'"]'):null;
    const control=prop?el('[data-ink-id="'+mode+'-'+prop+'"] [data-ink-field]'):el('[data-ink-target]');
    row?.classList.add('ca-located');
    (control||el('[data-ink-target]'))?.focus({preventScroll:true});
    const box=row||control||el('.ca-fields');
    if(box){
      const inColumn=typeof window.matchMedia==='function'&&window.matchMedia('(min-width:851px)').matches;
      if(inColumn)box.scrollIntoView({block:'nearest',inline:'nearest'});
      else{
        host.scrollIntoView({block:'start',inline:'nearest'});
        const bounds=box.getBoundingClientRect?.();
        if(bounds&&(bounds.bottom>window.innerHeight-132||bounds.top<76))
          box.scrollIntoView({block:'center',inline:'nearest'});
      }
    }
    return true;
  }
  return {
    describeTarget,focusTarget,holdReason,
    selectedRef:()=>available&&open&&!dirty()?[scope,selected()?.key||'']:null,
    stageTrial(family,group,values,patch){
      if(!spec||family!==spec.family||!Object.hasOwn(scopes,group)||!plain(values)||!plain(patch)||
         failed||dirty()||holdReason())return false;
      scope=group;confirm='';open=true;libraryOpen=false;
      const first=Object.keys(scope==='legend'?patch.items||{}:scope==='layers'?patch:{})[0];
      if(first)selection.set(stamp(),first);
      assign(copy(values));render();
      return dirty();
    },
    current:()=>compact(copy(styles)),
    guard:()=>!available||dirty()||failed,
    requestLeave(exit){
      if(!live()||!dirty())return false;
      const box=el('.ca-exit');
      if(!box)return false;
      leave=exit;box.hidden=false;
      box.scrollIntoView({block:'nearest'});el('[data-ink-action=stay]')?.focus({preventScroll:true});
      return true;
    },
    start(){available=false;confirm='';leave=null;},
    ready(data,gray){
      if(!data?.family||!Array.isArray(data.layers)||!Array.isArray(data.legend)||!Array.isArray(data.widths))
        throw Error('样式信息不完整，请刷新项目后重试。');
      spec=data;mono=gray;available=true;failed=false;
      applied=copy(compact(styles));styles=copy(applied);
      confirm='';message='';warning=false;api.remember(copy(applied));
      host.hidden=false;render();
    },
    fail(){
      available=false;failed=true;
      if(spec){messageText('可修正样式后重试，或还原到上次预览。',true);render();}
    }
  };
}
global.CadAppearance=Object.freeze({create,compact});
})(window);
