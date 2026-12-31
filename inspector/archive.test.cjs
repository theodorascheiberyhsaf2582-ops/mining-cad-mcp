'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {deflateRawSync,crc32}=require('node:zlib');
const {runInNewContext}=require('node:vm');
const archive=require('./archive.cjs');
const {groups}=archive();

// Build classic test archives entirely in memory. No fixture files are needed.
function zip(items){
  const local=[],directory=[],regions=[];
  let offset=0;
  for(const entry of items){
    const e=typeof entry==='string'?{name:entry}:entry;
    const name=Buffer.from(e.name),dir=name.at(-1)===47;
    const data=Buffer.from(e.body??(dir?'':'示例'));
    const compression=e.method??8;
    const packed=e.packed??(compression===8?deflateRawSync(data):data);
    const h=Buffer.alloc(30),d=Buffer.alloc(46);
    h.writeUInt32LE(0x04034b50);
    h.writeUInt16LE(20,4);h.writeUInt16LE(e.flags??0x800,6);
    h.writeUInt16LE(compression,8);h.writeUInt32LE(e.crc??crc32(data),14);
    h.writeUInt32LE(packed.length,18);h.writeUInt32LE(e.size??data.length,22);
    h.writeUInt16LE(name.length,26);
    d.writeUInt32LE(0x02014b50);d.writeUInt16LE(20,4);
    h.copy(d,6,4,30);
    d.writeUInt32LE(e.attr??(dir?16:32),38);
    d.writeUInt32LE(offset,42);
    local.push(h,name,packed);directory.push(d,name);
    offset+=h.length+name.length;
    regions.push([offset,offset+packed.length]);
    offset+=packed.length;
  }
  const end=Buffer.alloc(22),central=Buffer.concat(directory);
  end.writeUInt32LE(0x06054b50);
  end.writeUInt16LE(items.length,8);end.writeUInt16LE(items.length,10);
  end.writeUInt32LE(central.length,12);end.writeUInt32LE(offset,16);
  const raw=Buffer.concat([...local,central,end]);
  return {raw,regions,offset,end:offset+central.length};
}
const file=raw=>new File([raw],'练习.zip');
const set=(p='')=>[p+'图纸清单.json',p+'示意.dxf',p+'图册.pdf'];
const invalid=items=>assert.rejects(groups(file(zip(items).raw)),/[\u3400-\u9fff]/);
const replace=(props)=>[{name:'图纸清单.json',...props},...set().slice(1)];

test('独立浏览器工厂支持根目录、显式目录、存储和压缩成员',async()=>{
  const embed=runInNewContext('('+archive.toString()+')()',{TextDecoder,DecompressionStream,ReadableStream});
  const body='练习°'.repeat(5000);
  const {raw}=zip([...set(),{name:'资料/',method:0},'资料/分册/',...set('资料/分册/'),
    {name:'资料/分册/A.dwg',method:0,attr:0x81a40000,body},
    {name:'index.csv',flags:0,attr:0x01800000,body}]);
  const result=await embed.groups(file(raw));
  assert.equal(result.length,2);
  assert.equal(result[0].dir,'');
  assert.equal(result[1].dir,'资料/分册');
  for(const {files} of result){
    const member=files.at(-1);
    assert.equal(member.size,Buffer.byteLength(body));
    assert.equal(Buffer.from(await member.arrayBuffer()).toString(),body);
  }
});

test('按目录分组，未选的成员和层外 HTML、TXT 均不读取',async()=>{
  const {raw,regions}=zip(['说明.html','使用.txt',...set('B/'),...set('A/')]);
  const source=file(raw),touched=new Set();
  const inspected=await groups({size:source.size,slice(a,b){
    regions.forEach(([start,end],i)=>{if(start<b&&end>a)touched.add(i)});
    return source.slice(a,b);
  }});
  assert.deepEqual(inspected.map(x=>x.dir),['A','B']);
  assert.deepEqual(inspected[0].files.map(x=>x.name),set());
  assert.equal(touched.size,0);
  const member=inspected[0].files[0];
  const bytes=await member.arrayBuffer();
  assert.ok(bytes instanceof ArrayBuffer);
  new Uint8Array(bytes)[0]=1;
  assert.equal(Buffer.from(await member.arrayBuffer()).toString(),'示例');
  assert.deepEqual([...touched],[5]);
});

test('拒绝目录穿越、异常编码、同名或相互遮挡的路径',async()=>{
  for(const p of ['../','./','/','a//','a\\b/','a:/','a/.私藏/','a/尾. /','a/b/c/d/',
    'AUX/','Con.txt/','COM1/','LPT１/','\u202e/','\uFEFF/','a'.repeat(121)+'/']){
    await invalid(set(p));
  }
  for(const extra of ['示意.dxf','示意.DXF','示意.ｄｘｆ','图册.pdf/','图册.pdf/下级/']){
    await invalid([...set(),extra]);
  }
  await invalid([...set('A/'),...set('ａ/B/')]);
  await invalid([...set('A/'),'A/','A/']);
  await invalid([...set(),{name:Buffer.from([0xff,0xfe])}]);
  await invalid(replace({flags:0}));
});

test('限定清单、配套文件和数量，不能用说明文件掩盖未配套的图纸',async()=>{
  for(const items of [['说明.txt'],['示意.dxf','图册.pdf'],set().slice(0,2),
    [...set(),'说明.html'],[...set(),'多余.cmd'],[...set('甲/'),'额外.dxf'],
    [...set('乙/'),'未选/归档.zip'],[...set('乙/'),'旁册/图纸清单.json']])await invalid(items);
  const sets=Array.from({length:32},(_,i)=>set('册'+i+'/')).flat();
  assert.equal((await groups(file(zip(sets).raw))).length,32);
  await invalid([...sets,...set('多出/')]);
  const many=Array.from({length:514},(_,i)=>i+'.dxf');
  await invalid([...set(),...many]);
  await invalid([...set(),...Array.from({length:1022},(_,i)=>i+'.dxf')]);
});

test('不接受加密、描述符、链接、特殊文件或不支持的压缩方法',async()=>{
  for(const flags of [1,8,0x840,0x880,0x2000])await invalid(replace({flags}));
  for(const attr of [16,0x400,0xa1ff0000,0x10000000,0x40000000])await invalid(replace({attr}));
  for(const method of [9,12,99])await invalid(replace({method}));
  await invalid(replace({method:0,size:1}));
  await invalid([...set(),{name:'目录/',body:'额外数据'}]);
});

test('检查本地头、中央目录、跨度和 ZIP 尾部，不接收冲突元数据',async()=>{
  const {raw,offset,end}=zip(set());
  const second=offset+46+Buffer.byteLength('图纸清单.json');
  for(const pos of [0,4,6,8,10,14,18,22,26,28,30,offset,offset+28,offset+30,offset+32,
    offset+34,offset+42,second+42,end,end+4,end+6,end+8,end+10,end+12,end+16,end+20]){
    const changed=Buffer.from(raw);changed[pos]^=1;
    await assert.rejects(groups(file(changed)),/[\u3400-\u9fff]/);
  }
  await assert.rejects(groups(file(raw.subarray(1))));
  await assert.rejects(groups(file(Buffer.concat([raw,Buffer.alloc(1)]))));
  await assert.rejects(groups({size:raw.length,slice(){throw Error('private detail')}}),/读取不完整/);
});

test('声明长度和展开长度均受限，损坏的数据与 CRC 在读取时拒绝',async()=>{
  const M=1024*1024;
  await assert.rejects(groups({size:64*M+1}),/64 MiB/);
  await invalid(replace({size:3*M+1}));
  await invalid(replace({size:0}));
  await invalid([...set(),{name:'大.dxf',size:8*M+1}]);
  await invalid([...set(),{name:'大.dwg',size:64*M+1}]);
  await invalid([...set(),{name:'a.dwg',size:64*M},{name:'b.dwg',size:64*M}]);
  for(const bad of [{crc:0},{method:0,crc:0},{size:1,body:'x'.repeat(M)},
    {size:100},{packed:Buffer.from([255,1])}]){
    const [group]=await groups(file(zip(replace(bad)).raw));
    await assert.rejects(group.files[0].arrayBuffer(),/CRC|展开|解压/);
  }
});

test('分块读取较大的压缩流，旧浏览器保留手动解压提示',async()=>{
  const body=Buffer.alloc(100000);
  let seed=101;
  for(let i=0;i<body.length;i++){seed=(Math.imul(seed,1664525)+1013904223)>>>0;body[i]=seed>>>24}
  const {raw}=zip(replace({body}));
  const [group]=await groups(file(raw));
  assert.deepEqual(Buffer.from(await group.files[0].arrayBuffer()),body);
  const old=runInNewContext('('+archive.toString()+')()',{TextDecoder});
  const [other]=await old.groups(file(raw));
  await assert.rejects(other.files[0].arrayBuffer(),/请先解压/);
});
