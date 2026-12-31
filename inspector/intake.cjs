'use strict';
// The first document only exists after an explicit file selection or drop.
// Files are never stored, embedded in a new page, or sent to a server.
module.exports=function intake(api,reader){
  'use strict';
  const {c,current,load,toast,rail,files}=api,loader=reader(c);
  const $=id=>document.getElementById(id);
  const modal=$('openLocal'),input=$('kitFiles'),open=$('kitOpen'),button=$('kitChoose');
  const msg=$('kitMessage'),drop=$('kitDrop'),pin=$('kitPin'),cancel=$('kitCancel');
  const form=$('kitBody'),details=$('kitDetails');
  const occupied=()=>$('notebook').open||$('diffDialog').open;
  let busy=false,urls=[];
  function status(message='',problem=false){
    msg.classList.toggle('issue',problem);msg.textContent=message;msg.hidden=!message;
  }
  function lock(value){
    busy=value;button.disabled=input.disabled=cancel.disabled=pin.disabled=value;
    form.setAttribute('aria-busy',String(value));
  }
  function show(){
    if(busy||occupied()||!current()||modal.open)return;
    files(false);rail(false);status();
    pin.value='';input.value='';
    const kit=current();
    $('kitSummary').textContent=kit.sheets[0].project+' · '+kit.sheets.length+' 张';
    $('kitState').textContent=kit.pinned?'已比对另外留存的清单摘要':'已比对所选文件与清单';
    $('kitDigest').textContent=kit.seal;$('kitSource').textContent=kit.source;
    details.hidden=false;details.open=false;
    modal.append(form);modal.showModal();
    button.focus({preventScroll:true});
  }
  function release(list){
    for(const url of list)URL.revokeObjectURL(url);
  }
  function replace(kit){
    const created=[];
    function prepare(file,type){
      const mime=type==='pdf'?'application/pdf':type==='csv'?'text/csv;charset=utf-8':'application/octet-stream';
      file.url=URL.createObjectURL(new Blob([file.bytes],{type:mime}));
      created.push(file.url);file.size=file.bytes.length;
    }
    try{
      for(const sheet of kit.sheets)
        for(const [type,file] of Object.entries(sheet.files))prepare(file,type);
      if(kit.full)prepare(kit.full,'pdf');
      if(kit.csv)prepare(kit.csv,'csv');
      load(kit);
    }catch(error){release(created);throw error}
    release(urls);urls=created;
    pin.value='';status();
    if(modal.open)modal.close();
    $('board').focus({preventScroll:true});
    toast('已打开 '+kit.sheets.length+' 张 · '+(kit.pinned?'独立摘要一致':'文件与清单一致'));
  }
  async function accept(list){
    if(busy||!list.length||occupied()||current()&&!modal.open)return;
    lock(true);status('正在核对所选图册…');
    try{
      const kit=await loader.parseFiles(list,pin.value,t=>status(t));
      if(occupied()||current()&&!modal.open)throw Error('打开方式已经改变，请重新选择图册。');
      replace(kit);
    }catch(error){
      const why=String(error.message||'');
      status((/[\u3400-\u9fff]/.test(why)?why.slice(0,240):'所选文件不完整或格式不受支持。')+
        (current()?' 已保留原图册。':''),true);
    }finally{lock(false);input.value=''}
  }
  open.onclick=show;
  button.onclick=()=>{if(!busy)input.click()};
  input.onchange=()=>accept(Array.from(input.files));
  cancel.onclick=()=>{if(!busy)modal.close()};
  modal.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
  modal.addEventListener('close',()=>{
    if(modal.open)return;
    input.value='';pin.value='';drop.classList.remove('over');
    if(document.activeElement===document.body)open.focus({preventScroll:true});
  });
  let depth=0;
  for(const kind of ['dragenter','dragover','dragleave','drop']){
    document.addEventListener(kind,e=>{
      const transfer=e.dataTransfer;
      if(!transfer||(!transfer.types.includes('Files')&&kind!=='dragleave'))return;
      e.preventDefault();
      if(busy||occupied()){
        if(kind==='dragover'||kind==='dragenter')transfer.dropEffect='none';
        depth=0;drop.classList.remove('over');return;
      }
      if(kind==='dragenter')depth++;
      if(kind==='dragenter'||kind==='dragover'){
        transfer.dropEffect='copy';
        if(!current()||modal.open)drop.classList.add('over');
      }else if(kind==='dragleave'){
        depth=Math.max(0,depth-1);if(!depth)drop.classList.remove('over');
      }else{
        depth=0;drop.classList.remove('over');
        if(current()&&!modal.open)show();
        const next=Array.from(transfer.files);
        if(!next.length)status('请拖入同一次出图的全部文件。',true);
        else accept(next);
      }
    });
  }
  addEventListener('pagehide',e=>{if(!e.persisted)release(urls)});
  $('kitChoose').disabled=false;
};
