/* This view reads a bundled teaching asset, never a file chosen by a user or returned by a tool. */
window.MiningShowcase=(()=>{
  'use strict';
  const dialog=document.getElementById('yxCase');
  const host=document.getElementById('yxHost');
  const status=document.getElementById('yxWait');
  let panel=null,loading=null;
  async function unpack(data){
    if(!window.DecompressionStream)throw Error('当前浏览器缺少本地解压接口，请使用配套的独立三维网页。');
    const raw=Uint8Array.from(atob(data.glb),c=>c.charCodeAt(0));
    const input=new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'));
    const bytes=new Uint8Array(await new Response(input).arrayBuffer());
    if(bytes.length!==data.length||bytes.length>8*1024*1024)throw Error('案例长度有误。');
    const u=new DataView(bytes.buffer);
    const header=28+u.getUint32(12,true);
    const g=JSON.parse(new TextDecoder().decode(bytes.subarray(20,header-8)));
    const file=new Uint8Array(bytes.length);
    file.set(bytes.subarray(0,header));
    let cursor=header;
    for(const [tag,step] of data.blocks){
      const views=g.accessors.filter(a=>a.componentType===tag).map(a=>g.bufferViews[a.bufferView]);
      const count=views.reduce((n,b)=>n+b.byteLength,0)/step;
      if(!Number.isInteger(count)||count<=0)throw Error('案例数据段不完整。');
      let n=0;
      for(const b of views){
        const start=header+b.byteOffset;
        for(let j=0;j<b.byteLength;j++,n++){
          file[start+j]=bytes[cursor+n%step*count+Math.floor(n/step)];
        }
      }
      cursor+=n;
    }
    if(cursor!==bytes.length)throw Error('案例解压后有额外数据。');
    if(globalThis.crypto?.subtle){
      const digest=await crypto.subtle.digest('SHA-256',file);
      const h=Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('');
      if(h!==data.sha256)throw Error('案例与打包时的三维模型摘要不符。');
      host.dataset.checked=h;
    }
    return file;
  }
  async function mount(){
    const inline=document.getElementById('yxPacked').textContent;
    const data=inline?JSON.parse(inline):await window.MiningCaseData();
    const bytes=await unpack(data);
    const root=host.shadowRoot||host.attachShadow({mode:'open'});
    root.replaceChildren(document.getElementById('yxShell').content.cloneNode(true));
    const p={info:data.info,bytes,active:()=>dialog.open,close:()=>dialog.close(),edit:window.MiningCaseEdit,back:window.MiningCaseReturn,watch:window.MiningCaseWatch};
    status.hidden=true;host.hidden=false;
    yunxiuViewer(root,p);
    panel=p;
    window.MiningCaseDraftTick=s=>{if(dialog.open&&panel===p)p.receiveDraft?.(s);};
    window.MiningCaseTick=s=>{if(dialog.open&&panel===p)p.receive?.(s);};
  }
  dialog.addEventListener('close',()=>{
    if(!document.getElementById('rt')?.open&&!document.getElementById('dialog')?.open)document.getElementById('yxLaunch')?.focus({preventScroll:true});
  });
  return async function startCase(pick=null,axis=null){
    if(!dialog.open)dialog.showModal();
    if(!panel&&!loading)loading=mount().catch(error=>{
      status.hidden=false;host.hidden=true;
      document.getElementById('yxStatus').textContent=error?.message||'无法打开案例。';
    }).finally(()=>{loading=null;});
    if(loading)await loading;
    if(panel&&dialog.open){
      panel.wake?.();panel.compare?.(pick);
      if(!pick&&Number.isInteger(axis))panel.locate?.('V'+String(axis).padStart(3,'0'));
    }
  };
})();
