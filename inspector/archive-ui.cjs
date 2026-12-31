'use strict';

// Add local ZIPs ahead of the existing review pipeline. Nothing is trusted on
// directory listing alone. Only keep the last successfully opened multi-set File.
module.exports=function archiveUI(reader,makeArchive,makeDrop){
  'use strict';
  const $=id=>document.getElementById(id);
  const picker=$('zipPicker'),list=$('zipChoices'),search=$('zipFilter');
  const again=$('zipAgain'),compare=$('zipCompare');
  const archive=makeArchive(),opened=new WeakMap();
  const cancelled='已取消选择。';
  let current=null;
  function bind(kit){
    current=opened.get(kit)||null;
    for(const b of [again,compare]){
      b.hidden=!current;
      b.title=current?current.file.name:'';
    }
    if(current)again.textContent='选择同一 ZIP 内的其他图册（共 '+current.count+' 套）';
  }
  function pick(file,sets,diff){
    if(picker.open)throw Error('请先完成当前选择。');
    const text=(tag,value,cls)=>{
      const el=document.createElement(tag);el.textContent=value;
      if(cls)el.className=cls;
      return el;
    };
    const normalize=s=>s.normalize('NFKC').toLowerCase().replace(/\s+/g,'');
    const rows=sets.map((set,index)=>{
      const lines=set.files.filter(f=>f.name.endsWith('.dxf'));
      const title=set.dir||'根目录';
      const bytes=set.files.reduce((n,f)=>n+f.size,0);
      const hint=lines.length+' 张 DXF · '+set.files.length+' 个文件 · '+
        (bytes<1048576?Math.ceil(bytes/1024)+' KiB':(bytes/1048576).toFixed(1)+' MiB');
      const active=current&&current.file===file&&current.dir===set.dir;
      const b=document.createElement('button'),body=document.createElement('span');
      b.type='button';b.className='zRow';body.className='zBody';
      if(active)b.setAttribute('aria-current','true');
      const detail=lines.length===1?lines[0].name.slice(0,-4):'';
      b.title=title+(detail&&detail!==title?' · '+detail:'');
      body.append(text('strong',title),text('small',(active?'当前  ·  ':'')+hint));
      b.append(text('span',String(index+1).padStart(2,'0'),'zId'),body);
      return {set,b,match:normalize(title+' '+lines.map(f=>f.name).join(' '))};
    });
    return new Promise((resolve,reject)=>{
      const lifetime=new AbortController(),options={signal:lifetime.signal};
      let done=false;
      function finish(set){
        if(done)return;done=true;
        lifetime.abort();
        if(picker.open)picker.close();
        list.replaceChildren();search.value='';
        $('zipFileName').textContent='';$('zipFileName').title='';
        $('zipCount').textContent='';$('zipEmpty').hidden=true;
        if(set)resolve(set);else reject(Error(cancelled));
      }
      function filter(){
        const word=normalize(search.value);
        const visible=rows.filter(r=>r.match.includes(word));
        list.replaceChildren(...visible.map(r=>r.b));list.scrollTop=0;
        $('zipCount').textContent=visible.length+' / '+sets.length+' 套';
        $('zipEmpty').hidden=!!visible.length;
      }
      const stop=e=>{e.preventDefault();e.stopImmediatePropagation();};
      for(const kind of ['dragenter','dragover','dragleave','drop'])
        document.addEventListener(kind,stop,{...options,capture:true});
      for(const row of rows)row.b.addEventListener('click',()=>finish(row.set),options);
      $('zipTitle').textContent=diff?'选择对照图册':'选择图册';
      $('zipFileName').textContent=$('zipFileName').title=file.name;
      search.value='';filter();
      search.addEventListener('input',filter,options);
      $('zipCancel').addEventListener('click',()=>finish(null),options);
      picker.addEventListener('cancel',e=>{e.preventDefault();finish(null);},options);
      picker.addEventListener('close',()=>{if(!picker.open)finish(null);},options);
      picker.addEventListener('keydown',e=>{
        e.stopPropagation();
        if(e.altKey||e.metaKey||e.ctrlKey||e.isComposing||e.keyCode===229)return;
        if(e.key==='Escape'){
          e.preventDefault();
          if(!e.repeat)finish(null);
          return;
        }
        const el=e.target,n=list.children.length;
        if(el===search&&e.key==='Enter'){
          e.preventDefault();if(!e.repeat&&n===1)list.firstElementChild.click();return;
        }
        if(!n)return;
        if(el===search&&(e.key==='ArrowDown'||e.key==='ArrowUp')){
          e.preventDefault();list.children[e.key==='ArrowDown'?0:n-1].focus();return;
        }
        if(el.parentElement!==list)return;
        const i=Array.prototype.indexOf.call(list.children,el);
        if(e.key==='ArrowUp'&&!i){e.preventDefault();search.focus();return;}
        const next={ArrowUp:i-1,ArrowDown:Math.min(n-1,i+1),Home:0,End:n-1};
        if(Object.hasOwn(next,e.key)){e.preventDefault();list.children[next[e.key]].focus();}
      },options);
      try{
        picker.showModal();
        (sets.length>4?search:list.firstElementChild).focus();
      }catch{finish(null);}
    });
  }
  return function zipReader(c){
    const base=reader(c),folder=makeDrop(base.safe);
    async function parseFiles(files,pin,progress){
      files=await folder.unpack(files,progress);
      if(!files.some(f=>/\.zip$/i.test(f.name)))return base.parseFiles(files,pin,progress);
      if(files.length!==1)throw Error('请单独选择一个 ZIP，或在同一次出图目录中全选文件。');
      const file=files[0],diff=$('diffDialog').open;
      progress('正在读取 ZIP 目录…');
      const sets=await archive.groups(file);
      // For comparisons progress also checks the dialog lifetime and request number.
      progress(sets.length>1?'请在列表中选择一套图册。':'正在核对图纸清单…');
      const set=sets.length===1?sets[0]:await pick(file,sets,diff);
      progress('正在核对所选目录…');
      const kit=await base.parseFiles(set.files,pin,progress);
      if(!diff&&sets.length>1)opened.set(kit,{file,dir:set.dir,count:sets.length});
      return kit;
    }
    return {parseFiles,bind,again,compare,dropped:folder.dropped,
      fromCurrent(fn){if(current)fn([current.file]);}};
  };
};
