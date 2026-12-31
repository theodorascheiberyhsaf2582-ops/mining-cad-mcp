'use strict';
module.exports=function comparison(ctx,loaderFactory,compareFactory,dataFactory,plotFactory,meters,notes){
  'use strict';
  const {c,make,layerTitle,rail,files,get,fixed}=ctx;
  const $=id=>document.getElementById(id),put=(id,t)=>{$(id).textContent=t};
  const box=$('diffDialog'),start=$('diffStart'),input=$('diffFiles'),choose=$('diffChoose');
  const drop=$('diffDrop'),pin=$('diffPin'),menu=$('diffSheets'),view=$('diffResult');
  const prev=$('diffPrev'),next=$('diffNext'),csv=$('diffCsv'),info=$('diffInfo');
  const toggles=[$('diffA'),$('diffB'),$('diffCommon')],roles=['仅本图','仅对照图','两图共有'];
  const data=dataFactory(c,meters,notes,compareFactory),loader=loaderFactory(c);
  const plot=plotFactory($('diffCanvas'),item=>select(item,false),fixed);
  let before,other,state,chosen,shown,ticket=0,busy=false,depth=0;
  const status=(id,message='')=>{put(id,message);$(id).hidden=!message};
  const reason=err=>/[\u3400-\u9fff]/.test(err?.message)?err.message.slice(0,240):'文件不完整或无法读取。';
  function lock(on){
    busy=on;choose.disabled=input.disabled=pin.disabled=menu.disabled=$('diffReplace').disabled=on;
    csv.disabled=on||!state?.different.length;
    box.setAttribute('aria-busy',String(on));
  }
  function release(){
    ticket++;plot.display(null);state=before=other=chosen=null;lock(false);
    pin.value=input.value='';depth=0;drop.classList.remove('over');menu.replaceChildren();
    for(const id of ['diffOriginal','diffName','diffDigests','diffSection','diffInfo','diffGuide','diffMsg','diffSummary','diffState'])put(id,'');
  }
  function mode(loading){
    ticket++;lock(false);pin.value=input.value='';depth=0;drop.classList.remove('over');
    box.classList.toggle('wide',!loading);
    start.hidden=!loading;view.hidden=$('diffReplace').hidden=loading;
    menu.hidden=loading||menu.options.length<2;
    $('diffBack').hidden=!state;
    status('diffMsg');status('diffState');
    const s=state?.pages[0]||before;
    put('diffName',menu.hidden?s.code+' · '+s.title:s.title);
    $('diffName').title=s.project+' · '+s.code+' · '+s.title;
    if(loading){
      put('diffOriginal','本图　'+s.project+' · '+s.title);
      put('diffGuide','选择同项目、同图号 '+s.code+' 的导出。当前视图和记录会保留。');
      start.scrollTop=0;choose.focus({preventScroll:true});
    }else{
      $('diffCanvas').focus({preventScroll:true});
    }
  }
  function open(){
    const s=get().s;
    if(!s||box.open||document.querySelector('dialog[open]'))return;
    files(false);rail(false);release();before=s;
    box.showModal();mode(true);
    try{data.build(s,s)}
    catch(e){
      choose.disabled=pin.disabled=input.disabled=true;
      status('diffMsg',reason(e)+' 请先关闭比图并选择支持的图纸。');$('diffClose').focus();
    }
  }
  const digest=(s)=>s.files.dxf.digest;
  function details(){
    const area=$('diffDigests');area.replaceChildren();
    state.pages.forEach((s,i)=>{
      const name=i?'对照图':'本图',d=i?other:get().doc;
      area.append(make('b',name+' · '+s.project),make('div',s.files.dxf.name),make('code',digest(s)),
        make('div',d.pinned?'另存的清单摘要一致':'已核对清单内的文件'));
    });
    $('diffDetails').open=false;
    const region=$('diffSection'),r=state.profile;
    region.replaceChildren();
    if(!r)return;
    const table=make('table');
    const row=(values,tag='td')=>{const tr=make('tr');tr.append(...values.map(v=>make(tag,v)));table.append(tr)};
    row(['断面','本图','对照图','差值'],'th');
    for(const [title,key] of [['U 跨度 m','u'],['V 跨度 m','v'],['周长 m','perimeter'],['面积 m²','area']]){
      const v=r.map(p=>p[key]),delta=Number((v[1]-v[0]).toFixed(9));
      row([title,...v.map(x=>x===null?'—':fixed(x)),v.includes(null)?'—':(delta>0?'+':'')+fixed(delta)]);
    }
    region.append(table,make('small','差值按对照图减本图计算。'));
  }
  function select(item=null,focus=true){
    chosen=item;const list=state.different,i=list.indexOf(item);
    if(item)shown[item.side]=true;
    toggles.forEach((b,k)=>b.setAttribute('aria-pressed',String(shown[k])));
    const label=item?roles[item.side]+'　'+(i+1)+' / '+list.length:list.length?'差异图线　'+list.length+' 条':'图线已配对';
    put('diffIndex',label);$('diffIndex').disabled=!list.length;
    info.replaceChildren();
    if(item){
      const v=data.info(item);
      info.append(make('strong',layerTitle(item.path.layer)+' · #'+(item.index+1)+' · '+v.vertices+' 点'),
        make('p',(v.closed?'周长 ':'二维长 ')+(v.length===null?'—':fixed(v.length)+' m')+
         (v.area===null?'':'　面积 '+fixed(v.area)+' m²')));
      if(v.closed&&v.reason)info.append(make('p',v.reason+'，未计面积。'));
    }else if(state.profile){
      const tint=state.profile.every(s=>s.area!==null)&&shown[0]&&shown[1];
      info.append(make('strong','法向断面 · 局部 U、V 坐标'),make('p',tint?'着色区为两版轮廓未重合的部分。':'可切换图线，分别核对轮廓。'));
    }else if(list.length){
      info.append(make('strong','点图线或按左右按钮逐条查看'),make('p','颜色标明图线来自哪张图，未配对的线条不一定是新增或删除。'));
    }else{
      info.append(make('strong',state.hashes[0]===state.hashes[1]?'两张 DXF 摘要相同':'主图可量图线一致'),
        make('p','图签、文字与其他图面内容需另行复核。'));
    }
    $('diffFocus').textContent=item?'看选中':'看差异';
    plot.display(state,shown,item,focus?(item?.box||state.changes):null);
  }
  function cycle(step){
    const list=state.different;
    if(!list.length)return;
    const at=chosen?list.indexOf(chosen):step>0?-1:0;
    select(list[(at+step+list.length)%list.length]);
  }
  function render(result){
    state=result;state.profile=data.section(state);shown=result.groups.map(g=>!!g.length);
    toggles.forEach((b,i)=>{
      const count=result.groups[i].length;
      b.querySelector('b').textContent=String(count);b.disabled=!count;
      b.title='显示或隐藏'+roles[i]+'的 '+count+' 条图线';
    });
    menu.value=state.pages[0].code;
    mode(false);
    prev.disabled=next.disabled=$('diffFocus').disabled=!state.different.length;
    $('diffPanel').scrollTop=0;
    put('diffSummary','仅对比二维图线 · 网格 '+notes.decimal(state.grid)+' m');
    details();select();
  }
  function matched(kit,s){
    const t=kit.sheets.find(q=>q.code===s.code);
    if(!t)throw new TypeError('对照图册缺少 '+s.code+'。');
    return data.build(s,t);
  }
  async function load(list){
    if(!box.open||start.hidden||busy||!list.length||choose.disabled)return;
    const id=++ticket;lock(true);
    const valid=()=>id===ticket&&box.open&&before===get().s;
    const progress=m=>{if(!valid())throw Error();status('diffMsg',m)};
    try{
      progress('正在核对对照图册…');
      const kit=await loader.parseFiles(list,pin.value,progress);
      if(!valid())return;
      const model=matched(kit,state?.pages[0]||before);
      const codes=new Set(kit.sheets.map(s=>s.code));
      menu.replaceChildren();
      for(const s of get().doc.sheets)if(codes.has(s.code)){
        const o=make('option',s.code);o.value=s.code;o.title=s.title;menu.append(o);
      }
      other=kit;render(model);
    }catch(e){
      if(valid())status('diffMsg',reason(e)+(state?' 可返回上次比图。':' 原图保留。'));
    }finally{if(id===ticket)lock(false)}
  }
  async function download(){
    if(!box.open||view.hidden||busy||!state?.different.length)return;
    const id=++ticket;lock(true);
    const check=()=>{if(id!==ticket||!box.open)throw Error()};
    try{
      const rows=await data.csv(state,async(i,n)=>{
        check();status('diffState','整理本页差异 '+i+' / '+n);
        await new Promise(resolve=>setTimeout(resolve,0));check();
      });
      check();
      const link=make('a'),url=URL.createObjectURL(new Blob(rows,{type:'text/csv;charset=utf-8'}));
      try{
        link.download='比图-'+state.pages[0].code+'-'+state.hashes.map(s=>s.slice(0,8)).join('-')+'.csv';
        link.href=url;link.hidden=true;box.append(link);link.click();
      }finally{link.remove();setTimeout(()=>URL.revokeObjectURL(url),30000)}
      status('diffState','已生成本页全部 '+(rows.length-1)+' 条差异记录。');
    }catch(e){if(id===ticket)status('diffState','导出中断，请重试。')}
    finally{if(id===ticket)lock(false)}
  }
  menu.onchange=()=>{
    if(busy||!state)return;
    const s=get().doc.sheets.find(q=>q.code===menu.value);
    try{render(matched(other,s))}
    catch(e){menu.value=state.pages[0].code;status('diffState',reason(e)+' 已保留上张比图。');$('diffState').scrollIntoView({block:'nearest'})}
  };
  $('diffOpen').onclick=open;
  $('diffClose').onclick=()=>box.close();
  $('diffReplace').onclick=()=>mode(true);
  $('diffBack').onclick=()=>mode(false);
  $('diffFull').onclick=()=>{if(state)plot.display(state,shown,chosen,state.all)};
  $('diffFocus').onclick=()=>{if(state)select(chosen)};
  $('diffIndex').onclick=()=>{shown=state.groups.map(g=>!!g.length);select()};
  $('diffMinus').onclick=()=>plot.zoom(.7);
  $('diffPlus').onclick=()=>plot.zoom(1/.7);
  next.onclick=()=>cycle(1);prev.onclick=()=>cycle(-1);csv.onclick=download;
  toggles.forEach((b,k)=>b.onclick=()=>{
    if(!state||!shown.some((v,j)=>v&&j!==k)&&shown[k]){
      status('diffState','请至少保留一类图线。');return;
    }
    status('diffState');shown[k]=!shown[k];select(chosen?.side===k?null:chosen,false);
  });
  choose.onclick=()=>{input.value='';input.click()};
  input.onchange=()=>{const list=Array.from(input.files);input.value='';load(list)};
  box.addEventListener('close',()=>{if(!box.open){release();$('diffName').title=''}});
  box.addEventListener('cancel',e=>{if(!start.hidden&&state){e.preventDefault();mode(false)}});
  box.addEventListener('keydown',e=>{
    if(view.hidden||e.isComposing||e.ctrlKey||e.altKey||e.metaKey||e.target===menu)return;
    const id={PageUp:'diffPrev',PageDown:'diffNext','0':'diffFull','+':'diffPlus','=':'diffPlus','-':'diffMinus'}[e.key];
    if(id){e.preventDefault();$(id).click()}
  });
  for(const kind of ['dragenter','dragover','dragleave','drop'])box.addEventListener(kind,e=>{
    const d=e.dataTransfer;if(!d||!d.types.includes('Files')&&kind!=='dragleave')return;
    e.stopPropagation();e.preventDefault();
    if(busy||start.hidden||choose.disabled){d.dropEffect='none';return}
    if(kind==='dragenter')depth++;
    if(kind==='dragover'||kind==='dragenter'){d.dropEffect='copy';drop.classList.add('over')}
    else if(kind==='dragleave'){if(!(depth=Math.max(0,depth-1)))drop.classList.remove('over')}
    else{depth=0;drop.classList.remove('over');load(Array.from(d.files))}
  });
  return {change(){if(box.open)box.close();release()}};
};
