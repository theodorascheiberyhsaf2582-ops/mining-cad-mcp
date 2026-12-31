'use strict';

// Only inspect the immediate children of a single directory deliberately dropped
// on the reader. Subdirectories and unrelated files never enter the CAD parser.
module.exports=function folderDrop(safe){
  'use strict';
  const folders=new WeakMap();
  const choose='请只拖入一次 CAD 出图的文件夹。也可进入该目录并全选文件。';
  const hint='无法读取该目录，请在出图目录中全选文件。';
  function dropped(transfer){
    const files=Array.from(transfer.files),items=Array.from(transfer.items||[]).filter(i=>i.kind==='file');
    if(items.length>516)return files;
    let directory;
    for(const item of items){
      try{if(item.webkitGetAsEntry?.()?.isDirectory){directory=item;break;}}catch{}
    }
    if(!directory)return files;
    const key={};
    // Request the drop handle inside the event. Do not open a separate disk picker,
    // ask for new permissions or retain the handle after this import.
    let pending;
    if(items.length===1){
      try{pending=Promise.resolve(directory.getAsFileSystemHandle?.()).catch(()=>null);}
      catch{pending=Promise.resolve(null);}
    }
    folders.set(key,pending);
    return [key];
  }
  async function unpack(list,progress){
    if(list.length!==1||!folders.has(list[0]))return list;
    const pending=folders.get(list[0]);folders.delete(list[0]);
    if(!pending)throw Error(choose);
    const entry=await pending;
    if(entry?.kind!=='directory'||typeof entry.values!=='function')throw Error(hint);
    const names=new Set(),members=[];
    progress('正在检查出图文件夹…');
    try{
      for await(const f of entry.values()){
        if(members.length>=516)throw Error('单次最多 516 个文件。请选择单次输出的图册。');
        if(f.kind!=='file')throw Error(choose);
        const key=safe(f.name).normalize('NFKC').toLowerCase();
        if(names.has(key))throw Error('所选目录内有重名文件。');
        names.add(key);members.push(f);
      }
    }catch(e){
      if(e instanceof Error&&e.constructor===Error)throw e;
      throw Error(hint);
    }
    if(!names.has('图纸清单.json')||!members.some(f=>f.name.endsWith('.dxf'))||
      !members.some(f=>f.name.endsWith('.pdf')))throw Error(choose);
    const files=[];
    for(let i=0;i<members.length;i+=8){
      progress('正在核对出图目录 '+i+' / '+members.length);
      const batch=await Promise.all(members.slice(i,i+8).map(async f=>{
        let file;
        try{file=await f.getFile();}catch{throw Error(hint);}
        if(file.name!==f.name)throw Error(hint);
        return file;
      }));
      files.push(...batch);
    }
    progress('正在核对图册…');
    return files;
  }
  return {dropped,unpack};
};
