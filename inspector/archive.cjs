'use strict';

// A narrow ZIP32 adapter for the offline reader. Nothing is extracted to disk.
module.exports=function archive(){
  'use strict';
  const M=1024*1024,index='图纸清单.json';
  const invalid='ZIP 目录或文件头不一致，请重新选择完整的图册包。';
  const unsupported='仅支持普通 ZIP 的存储和 Deflate 压缩。请先解压，再选择整套文件。';
  const decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
  const table=new Uint32Array(256);
  for(let i=0;i<table.length;i++){
    let crc=i;
    for(let j=0;j<8;j++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);
    table[i]=crc;
  }
  function check(ok,message=invalid){
    if(!ok)throw new TypeError(message);
  }
  function crc32(bytes){
    let value=0xffffffff;
    for(let i=0;i<bytes.length;i++)value=(value>>>8)^table[(value^bytes[i])&255];
    return (value^0xffffffff)>>>0;
  }
  async function bytes(file,start,length){
    check(start>=0&&length>=0&&start+length<=file.size);
    try{
      const b=new Uint8Array(await file.slice(start,start+length).arrayBuffer());
      if(b.length===length)return b;
    }catch{}
    throw new TypeError('ZIP 读取不完整，请重新选择文件。');
  }
  const u16=(b,p)=>b[p]|b[p+1]<<8;
  const u32=(b,p)=>(u16(b,p)|u16(b,p+2)<<16)>>>0;

  function pathOf(raw,flags,paths){
    const encoding='ZIP 文件名须为 UTF-8 或纯英文字符，请先解压再选取。';
    check((flags&0x800)||raw.every(b=>b<128),encoding);
    let path;
    try{path=decoder.decode(raw);}catch{throw new TypeError(encoding);}
    const folder=path.endsWith('/');
    const parts=(folder?path.slice(0,-1):path).split('/');
    const safe=s=>s.length<=120&&/^[\p{L}\p{N} ().+_-]+$/u.test(s)&&
      !/^[ .]|\.\.|[ .]$/.test(s)&&!/^(?:con|prn|aux|nul|com[1-9]|lpt[1-9]) *(?:\.|$)/i.test(s);
    check(parts.length<=3+Number(!folder),'ZIP 图册目录最多 3 层。');
    let full='';
    for(let i=0;i<parts.length;i++){
      const part=parts[i],last=i===parts.length-1,isDir=!last||folder;
      check(safe(part)&&safe(part.normalize('NFKC')),'ZIP 中的目录或文件名不受支持。');
      full+=(i?'/':'')+part;
      const key=full.normalize('NFKC').toLowerCase(),old=paths.get(key);
      // An implicit parent may later have one explicit directory record.
      check(!old||(isDir&&old.folder&&old.full===full&&(!last||!old.explicit)),
        'ZIP 中有重名文件、目录或冲突的路径。');
      if(!old||last)paths.set(key,{full,folder:isDir,explicit:last});
    }
    const name=parts.pop();
    return {dir:parts.join('/'),name,folder};
  }

  async function directory(file){
    check(file&&Number.isSafeInteger(file.size)&&file.size>=22&&file.size<=64*M,
      '请选择完整的 ZIP 文件，压缩包最多 64 MiB。');
    // Require a single disk without archive comments, ZIP64 or appended data.
    const end=await bytes(file,file.size-22,22);
    check(u32(end,0)===0x06054b50&&!u32(end,4)&&!u16(end,20)&&u16(end,8)===u16(end,10),unsupported);
    const count=u16(end,10),length=u32(end,12),at=u32(end,16);
    check(count>0&&count<=1024&&length<=M,'ZIP 目录须含 1 至 1024 项，目录表最多 1 MiB。');
    check(at+length===file.size-22&&length>=count*46);
    const central=await bytes(file,at,length),records=[],paths=new Map();
    let p=0,total=0;
    for(let i=0;i<count;i++){
      check(p+46<=length&&u32(central,p)===0x02014b50);
      const flags=u16(central,p+8),method=u16(central,p+10);
      const crc=u32(central,p+16),packed=u32(central,p+20),size=u32(central,p+24);
      const n=u16(central,p+28),attr=u32(central,p+38),offset=u32(central,p+42);
      // Do not guess legacy encodings, alternate names or trailing data descriptors.
      check(u16(central,p+6)<=20&&(method===0||method===8)&&
        !(flags&~(method===8?0x806:0x800))&&!u16(central,p+30)&&
        !u16(central,p+32)&&!u16(central,p+34),unsupported);
      check(n>0&&n<=1924&&p+46+n<=length);
      const raw=central.subarray(p+46,p+46+n);
      const {dir,name,folder}=pathOf(raw,flags,paths);
      const type=attr>>>28;
      check((!type||type===(folder?4:8))&&!(attr&0x408)&&(!(attr&16)||folder),
        'ZIP 只接受普通文件和目录，不支持链接或特殊文件。');
      check(offset+30+n+packed<=at&&(method!==0||packed===size));
      if(folder)check(!size&&!crc&&(method===0||packed===2));
      else{
        const limit=name===index?3*M:name.endsWith('.dxf')?8*M:64*M;
        check(packed>0&&size>0&&size<=limit,'ZIP 成员为空或超过单文件上限。');
        total+=size;
        check(total<=128*M,'ZIP 展开合计超过 128 MiB，请分册导出。');
      }
      records.push({dir,name,folder,method,crc,packed,size,offset,raw,fields:central.subarray(p+6,p+32)});
      p+=46+n;
    }
    check(p===length);
    // Prove that every local record is accounted for, without reading drawing bodies.
    let next=0;
    for(const r of records.sort((a,b)=>a.offset-b.offset)){
      check(r.offset===next);
      const h=await bytes(file,next,30+r.raw.length);
      check(u32(h,0)===0x04034b50&&r.fields.every((v,j)=>h[4+j]===v)&&r.raw.every((v,j)=>h[30+j]===v));
      r.start=next+h.length;
      if(r.folder&&r.packed)check(u16(await bytes(file,r.start,2),0)===3);
      next=r.start+r.packed;
    }
    check(next===at);
    return records;
  }

  async function inflate(file,r){
    let decoder;
    try{decoder=new DecompressionStream('deflate-raw');}
    catch{throw new TypeError('浏览器缺少 ZIP 解压功能，请先解压再选择整套文件。');}
    // Bound both the compressed input queued per pull and the actual output.
    let pos=r.start,used=0;
    const end=pos+r.packed,out=new Uint8Array(r.size);
    const stream=new ReadableStream({
      async pull(controller){
        if(pos===end){controller.close();return;}
        const chunk=await bytes(file,pos,Math.min(8192,end-pos));
        pos+=chunk.length;
        controller.enqueue(chunk);
      }
    });
    const reader=stream.pipeThrough(decoder).getReader();
    try{
      for(;;){
        const {done,value}=await reader.read();
        if(done)break;
        if(used+value.length>r.size)throw Error();
        out.set(value,used);used+=value.length;
      }
    }catch{
      try{await reader.cancel();}catch{}
      throw new TypeError('ZIP 解压失败或展开长度超出声明，请核对文件。');
    }finally{reader.releaseLock();}
    check(used===r.size,'ZIP 成员展开长度与目录不一致。');
    return out;
  }
  function member(file,r){
    return {name:r.name,size:r.size,async arrayBuffer(){
      const b=r.method===0?await bytes(file,r.start,r.size):await inflate(file,r);
      check(crc32(b)===r.crc,'ZIP 成员 CRC 校验失败，请重新获取图册。');
      return b.buffer;
    }};
  }
  async function groups(file){
    const folders=new Map(),result=[];
    for(const r of await directory(file)){
      if(r.folder)continue;
      if(!folders.has(r.dir))folders.set(r.dir,[]);
      folders.get(r.dir).push(r);
    }
    for(const [dir,list] of folders){
      if(!list.some(r=>r.name===index)){
        // Delivery notes outside a drawing set never become readable members.
        check(list.every(r=>/\.(?:html|txt)$/i.test(r.name)),
          'ZIP 内有未配套的文件，请选择含图纸清单.json 的完整图册。');
        continue;
      }
      check(result.length<32,'每个 ZIP 最多支持 32 套图册。');
      check(list.length>=3&&list.length<=516,'每套图册须包含 3 至 516 个文件。');
      check(list.every(r=>r.name===index||/\.(?:dxf|dwg|pdf|csv)$/.test(r.name))&&
        list.some(r=>r.name.endsWith('.dxf'))&&list.some(r=>r.name.endsWith('.pdf')),
        '图纸清单所在目录须有 DXF、PDF 和对应的附属文件，请勿混入其他资料。');
      result.push({dir,files:list.map(r=>member(file,r))});
    }
    check(result.length,'ZIP 内未找到图纸清单.json，请选择工作台图册包。');
    return result.sort((a,b)=>a.dir<b.dir?-1:a.dir>b.dir?1:0);
  }
  return {groups};
};
