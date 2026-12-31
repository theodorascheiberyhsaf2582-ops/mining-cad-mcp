// A module opens one view. Context actions never appear as root modules.
(function(global){
'use strict';
const modules=['about','report','m-geology','m-pit','mine','road','m-road','m-industrial','m-dump','m-drainage','m-reclamation','network'];
const under={route:'mine',quantities:'mine',plans:'mine',history:'mine',facilities:'network',ventsim:'network'};
const parent=key=>under[key]||key;
const quantities=new Set(['mine','road','m-road','m-pit','m-industrial']);
function layout(data){
  const {active,show,hidden,ready,cad,vent=false,loaded=false}=data;
  const id=parent(active);
  const main=modules.filter(k=>k==='about'||k===active||(k===id||show.includes(k))&&!hidden.includes(k));
  const actions=[];
  const add=(k,when=true)=>{if(when&&!hidden.includes(k))actions.push(k);};
  if(quantities.has(id)&&ready.includes(id)){
    add(id==='mine'?'quantities':'q-'+id);
  }
  if(id==='mine'){
    add('profile',loaded);
    add('route',show.includes('route'));
    add('plans',show.includes('plans'));
    add('history',show.includes('history'));
  }
  if(id==='network'){
    add('facilities',show.includes('facilities'));
    add('vent-sheet',vent);
    add('ventsim',show.includes('ventsim'));
    add('networks',loaded);
  }
  if(id==='road'&&loaded){
    add('cross');
    add('long');
  }
  if(id==='about'||id==='full'){
    for(const k of ['plans','history'])add(k,show.includes(k)&&!show.includes('mine'));
  }
  if(active!==id&&!actions.includes(active))add(active);
  return {id,main,actions,cad};
}
const labels={
  about:['项目概况','folder','查看当前项目'],
  profile:['巷道断面','cube','查看当前巷道的断面尺寸'],
  'vent-sheet':['通风图','doc','预览当前风路和相邻设施'],
  networks:['选择风网','layers','切换到其他通风方案'],
  cross:['横断面','chart','核对路面设计线和地面'],
  long:['纵断面','path','查看中桩设计高程'],
  'cad-sheet':['CAD 出图','doc','预览并导出图纸，设置图层、图框和图例样式']
};
function create(host,{esc,btn,icon,invoke,more,slot}){
 let state=null,rows=[],extras=[],sub=null;
 function describe(k){
   if(k.startsWith('q-')||k==='quantities')return ['工程量','chart','查看已保存模型的工程量'];
   const item=state.catalog.get(k);
   return labels[k]||[item?.[1]||k,item?.[2]||'cube',item?.[3]||k];
 }
 function make(key,main){
    const [title,ico,tip]=describe(key);
    const active=main?state.plan.id:state.active;
    const chosen=key===active;
    const extra=key.startsWith('m-')?' data-module-id="'+key.slice(2)+'"':'';
    const html=btn('pc-'+key,'<span>'+esc(title)+'</span>',ico,
      (main?'wn-chapter':'wn-tool')+(!main&&(key==='quantities'||key.startsWith('q-'))?' wn-q':'')+(chosen?' chosen':''),title+' · '+tip,
      'aria-label="'+esc(title)+'" aria-pressed="'+chosen+'"'+extra);
    return {key,title,tip,ico,html};
 }
 function fit(){
   if(!host.clientWidth||!state)return;
   const main=host.querySelector('.wn-main'),row=host.querySelector('.wn-row');
   main.classList.remove('is-tight');
   if(main.scrollWidth>main.clientWidth+1||row.scrollWidth>row.clientWidth+1)
     main.classList.add('is-tight');
   const bar=sub,strip=bar?.querySelector('.pc-tabs');
   if(bar&&slot){
     const join=state.loaded&&host.clientWidth>=1220&&['mine','network','road'].includes(state.plan.id);
     if(join&&bar.parentNode!==slot)slot.append(bar);
     if((!join||slot.clientWidth<155)&&bar.parentNode!==host)host.append(bar);
   }
   if(!strip)return;
   const other=bar.querySelector('.wn-more'),children=Array.from(strip.children);
   for(const b of children)b.hidden=false;
   other.hidden=true;
   if(strip.scrollWidth>strip.clientWidth+1){
     other.hidden=false;
     const priority=b=>b.classList.contains('wn-q')?0:b.classList.contains('chosen')?1:2;
     const order=children.slice().reverse().sort((a,b)=>priority(b)-priority(a));
     for(const b of order){if(strip.scrollWidth<=strip.clientWidth+1)break;b.hidden=true;}
   }
   extras=rows.filter((_,i)=>children[i].hidden);
   other.hidden=!extras.length;
   other.title=extras.map(r=>r.title).join('、');
   other.setAttribute('aria-label','更多工具，共 '+extras.length+' 项');
 }
 function profile(route){
   for(const b of (sub||host).querySelectorAll('[data-do=pc-cross],[data-do=pc-long]')){
     const chosen=(b.dataset.do==='pc-long')===!!route;
     b.setAttribute('aria-pressed',String(chosen));b.classList.toggle('chosen',chosen);
   }
 }
 function render(data){
   const p=layout(data);state={...data,plan:p};
   const options=p.main.map(k=>make(k,true));
   if(slot)slot.replaceChildren();
   const picker='<label class="wn-compact"><span>模块</span><select class="wn-picker" aria-label="选择模块">'+
     (!p.main.includes(data.active)?'<option value="'+data.active+'" selected>'+esc(describe(data.active)[0])+'</option>':'')+
     options.map(r=>'<option value="'+r.key+'"'+(r.key===data.active?' selected':'')+'>'+esc(r.title)+'</option>').join('')+
     '</select>'+icon('down')+'</label>';
   rows=p.actions.map(k=>make(k,false));
   const add=btn('pc-add-module','','plus','wn-add','添加模块','aria-label="添加模块" aria-haspopup="dialog"');
   const cad=p.cad?btn('pc-cad-sheet','<span>CAD 出图</span>','doc','wn-cad','预览并导出 CAD 图纸','aria-label="CAD 出图" aria-haspopup="dialog"'):'';
   host.innerHTML='<div class="wn-main"><nav class="wn-row" aria-label="功能模块">'+options.map(r=>r.html).join('')+'</nav>'+
     picker+cad+add+'<div class="wn-actions">'+
     btn('pc-find','<span>查找工具</span><kbd>Ctrl K</kbd>','search','wn-find','查找全部工具 · Ctrl+K','aria-label="查找工具" aria-haspopup="dialog"')+
     btn('pc-manage','','adjust','wn-config','设置本项目显示的工具','aria-label="设置项目工具栏" aria-haspopup="dialog"')+
     '</div></div>'+
     (rows.length?'<div class="wn-sub" id="wnStrip" role="group" aria-label="'+esc(describe(p.id)[0])+'工具">'+
     '<div class="pc-tabs">'+rows.map(r=>r.html).join('')+'</div>'+
     '<button type="button" class="wn-more" aria-haspopup="dialog" hidden>更多'+icon('down')+'</button></div>':'');
   sub=host.querySelector('.wn-sub');
   const native=host.querySelector('.wn-picker');
   native.onchange=e=>{
     const k=e.currentTarget.value;e.currentTarget.value=data.active;
     if(options.some(o=>o.key===k))invoke(k);
   };
   const b=host.querySelector('.wn-more');
   if(b)b.onclick=()=>more(describe(p.id)[0],extras);
   if(p.id==='road')profile(data.long);
   fit();
 }
 const watch=new ResizeObserver(fit);watch.observe(host);
 if(slot)for(const el of slot.parentNode.children)if(el.id==='stateButtons'||el.id==='picker'||el.id==='cadModes')watch.observe(el);
 document.fonts?.ready.then(fit);
 return {render,fit,profile};
}
global.MineWorkbenchNav=Object.freeze({modules,parent,layout,create});
})(window);
