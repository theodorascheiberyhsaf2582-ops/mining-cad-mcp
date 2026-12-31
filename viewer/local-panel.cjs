'use strict';
function localPanel(api,reader){
  'use strict';
  const {c,samples,current,useDocument,toast,rail,files,make,icon}=api;
  const $=id=>document.getElementById(id);
  const dialog=$('openLocal'),picker=$('kitFiles'),entry=$('kitOpen'),msg=$('kitMessage');
  const send=$('kitChoose'),back=$('kitBack'),drop=$('kitDrop'),pin=$('kitPin');
  const loader=reader(c);
  const activeURLs=new Set();
  let busy=false;
  function say(text,problem=false){
    msg.classList.toggle('issue',problem);msg.textContent=text;
  }
  function detail(){
    const doc=current(),box=$('kitDetails');
    back.hidden=!doc.imported;box.hidden=!doc.imported;
    if(!doc.imported)return;
    $('kitState').textContent=doc.pinned?'已比对单独留存的摘要':'已比对图册内的清单';
    $('kitDigest').textContent=doc.seal;
    $('kitSource').textContent=doc.source;
    $('kitName').textContent=doc.sheets[0].project+' · '+doc.sheets.length+' 张';
  }
  function release(urls){
    for(const url of urls)URL.revokeObjectURL(url);
    urls.clear();
  }
  function activate(doc){
    const urls=new Set();
    function prepare(file,type){
      const mime=type==='pdf'?'application/pdf':type==='csv'?'text/csv;charset=utf-8':'application/octet-stream';
      const url=URL.createObjectURL(new Blob([file.bytes],{type:mime}));urls.add(url);file.url=url;file.size=file.bytes.length;
    }
    try{
      if(doc.imported){
        for(const s of doc.sheets)for(const [type,file] of Object.entries(s.files))prepare(file,type);
        if(doc.full)prepare(doc.full,'pdf');
        if(doc.csv)prepare(doc.csv,'csv');
      }
      useDocument(doc);
      $('query').placeholder=doc.imported?'搜图号、图名或标注':'搜图号、巷段或标注';
    }catch(err){release(urls);throw err}
    release(activeURLs);for(const url of urls)activeURLs.add(url);
    dialog.close();pin.value='';
    toast(doc.imported?'已打开 '+doc.sheets.length+' 张图纸，'+(doc.pinned?'清单摘要已核对':'文件与清单一致'):'已返回教学图纸');
  }
  function lock(value){
    busy=value;send.disabled=value;back.disabled=value;$('kitCancel').disabled=value;pin.disabled=value;
    dialog.setAttribute('aria-busy',String(value));
  }
  async function accept(list){
    if(busy||!list.length)return;
    lock(true);say('正在读取已选择的文件…');
    try{
      const doc=await loader.parseFiles(list,pin.value,t=>say(t));
      activate(doc);
    }catch(e){
      const why=String(e.message||'');
      say((/[\u3400-\u9fff]/.test(why)?why:'文件结构不完整，或图纸与当前查看器不兼容。')+' 当前图册仍然保留。',true);
    }finally{
      lock(false);picker.value='';
    }
  }
  function open(){
    if(dialog.open)return;
    files(false);rail(false);pin.value='';picker.value='';
    detail();say('所有校验都在本浏览器中完成。');
    dialog.showModal();
  }
  entry.onclick=open;
  $('kitCancel').onclick=()=>dialog.close();
  dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
  dialog.addEventListener('close',()=>{pin.value='';picker.value='';drop.classList.remove('over');entry.focus({preventScroll:true})});
  send.onclick=()=>picker.click();
  picker.onchange=()=>accept(Array.from(picker.files));
  back.onclick=()=>{if(!busy)activate(samples)};
  for(const event of ['dragenter','dragover','dragleave','drop']){
    document.addEventListener(event,e=>{
      if(!e.dataTransfer||(!e.dataTransfer.types.includes('Files')&&event!=='dragleave'))return;
      e.preventDefault();
      if(busy)return;
      if(event==='dragenter'||event==='dragover'){
        e.dataTransfer.dropEffect='copy';
        if(dialog.open)drop.classList.add('over');
      }else if(event==='dragleave')drop.classList.remove('over');
      else{
        drop.classList.remove('over');const was=dialog.open;
        if(!was)open();
        const selected=Array.from(e.dataTransfer.files);
        if(!selected.length){say('拖入同一套导出文件，或使用选择文件按钮。',true);return}
        accept(selected);
      }
    });
  }
  addEventListener('pagehide',e=>{if(!e.persisted)release(activeURLs)});
}
module.exports=localPanel;
