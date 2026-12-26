/* Only injected in the optional loopback panel, never in the MCP App or exports. */
(()=>{
 'use strict';
 const id='mining-panel-v1';
 if(parent!==window||location.hostname!=='127.0.0.1')return;
 let code=location.hash.slice(1),key='',tick=null;
 if(code)history.replaceState(null,'','/');
 const message='临时面板已断开。请在 Codex 里重新打开矿山模型工作台。';
 const send=async(action,args,token)=>{
   let r;
   try{
     r=await fetch('/panel',{method:'POST',mode:'same-origin',credentials:'omit',cache:'no-store',
       referrerPolicy:'no-referrer',redirect:'error',
       headers:{'Content-Type':'application/json','X-Mining-Panel':token},
       body:JSON.stringify({action,args})});
   }catch{throw Error(message);}
   const v=await r.json();
   if(!r.ok)throw Error(v?.error||message);
   return v;
 };
 const forget=()=>{clearInterval(tick);key='';try{sessionStorage.removeItem(id);}catch{}};
 const end=()=>{
    forget();
    const note=document.createElement('main');
    note.style.cssText='padding:10vh 8vw;line-height:2;font-size:16px';
    note.textContent='矿山模型工作台已关闭。本机项目与已提交的版本已保留。';
    document.body.replaceChildren(note);
 };
 window.MiningPanel={
   async connect(){
     if(code){
       const result=await send('connect',{},code);
       key=result.key;code='';
       try{sessionStorage.setItem(id,key);}catch{}
     }else if(!key){try{key=sessionStorage.getItem(id)||'';}catch{}}
     if(!key)throw Error(message);
     clearInterval(tick);
     tick=setInterval(async()=>{
       if(document.hidden||!key)return;
       try{await send('ping',{},key);}catch{
         const ch=document.getElementById('channel');
         if(ch)ch.textContent='面板断开 · 请重新打开';
         clearInterval(tick);
       }
     },30000);
   },
   async call(action,args){
     if(!key)throw Error(message);
     const result=await send(action,args,key);
     if(action==='close_panel')end();
     return result;
   }
 };
})();
