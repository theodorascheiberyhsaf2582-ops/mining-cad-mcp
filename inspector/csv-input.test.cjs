'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const notes=require('./notebook.cjs')();
const csvInput=require('./csv-input.cjs');
const {parse}=csvInput(notes);
const base={
  project:'模拟甲',code:'EX-01',title:'示意图',sha256:'ef'.repeat(32),
  layer:'ROAD_1',index:0,kind:'line',axes:['E','N'],
  start:[3,4],end:[0,8],vertices:2,length:5,area:null,reason:''
};
const pair={...base,kind:'pair',layer:'POINT_PAIR',index:null,axes:['偏距','高程']};
const loop={...base,kind:'perimeter',vertices:4,index:4,end:base.start,length:14,area:12};
const header=notes.csv([]);
const csv=(row=base)=>notes.csv([row]);
// Only for the simple comma-free fixture above.
function change(k,raw,row=base){
  const cells=csv(row).slice(header.length,-2).split(',');
  assert.equal(cells.length,19);
  cells[k]=raw;
  return header+cells.join(',')+'\r\n';
}
function reject(text,line=2){
  assert.throws(()=>parse(text),e=>e instanceof TypeError&&
    e.message.includes('第 '+line+' 行')&&!e.message.includes('敏感测试串'));
}

test('19 列导出可有或无 BOM、末尾换行，支持 CRLF 和 LF',()=>{
  const rows=[{...base,title:'中,"西",侧',project:'工区""甲',reason:'示意,坐标"一"'},
    pair,loop,{...loop,reason:'轮廓相交',area:null},{...loop,area:0}];
  const raw=notes.csv(rows);
  for(const eol of ['\r\n','\n'])for(const bom of [0,1])for(const end of [0,2]){
    const text=raw.slice(bom,raw.length-end).replaceAll('\r\n',eol);
    assert.deepEqual(parse(text),rows);
    assert.equal(notes.csv(parse(text)),raw);
  }
  const embed=vm.runInNewContext('('+csvInput.toString()+')(notes)',{notes});
  assert.equal(notes.csv(embed.parse(raw)),raw);
});

test('保留原有单引号和导出防护，不解释公式，不接受删去防护的文本',()=>{
  for(const value of ['=敏感测试串',' +2','-3','@A1','　＝1','＋1','−1','＠1','－3']){
    const raw=csv({...base,reason:value});
    assert.equal(raw,csv({...base,reason:"'"+value}));
    assert.equal(parse(raw)[0].reason,"'"+value);
    assert.equal(notes.csv(parse(raw)),raw);
    for(const k of [0,1,2,7,8,18])reject(change(k,'"'+value+'"'));
  }
  const original={...base,title:"'文本",reason:"''=1"};
  assert.deepEqual(parse(csv(original)),[original]);
});

test('错误行号对应文件行，不回显内容，不容许空行或伪装成单行的控制字符',()=>{
  for(const input of [undefined,null,[],{},'',header,header.slice(0,-2),'\uFEFF',csv().replace('来源图号','图号'),
    '\uFEFF'+csv(),csv().replaceAll('\r\n','\r'),csv().replace('项目','"项目"')])reject(input,1);
  for(const v of ['敏感测试串','"A"B"','"A" ','"""','"a\nb"','"a\r\nb"','"a\rb"','"a\u2028b"',
    '"a\u2029b"','"\t=1"','"a\u0000b"','"a\uFEFFb"','"a\ud800"','"a\udc00"'])reject(change(18,v));
  for(const v of [csv().replace(',""\r\n','\r\n'),csv().replace(',""\r\n',',"",\r\n'),
    csv().slice(0,-3),csv().slice(0,-2)+'\n',header+'\r\n',header+','.repeat(18)])reject(v);
  reject(csv()+'\r\n',3);
  reject(csv()+change(0,'敏感测试串').slice(header.length),3);
  reject(header+'"'.repeat(200001));
});

test('摘要、图层、序号、类型、顶点数与空面积约定',()=>{
  for(const [col,value] of [[0,'""'],[1,'" "'],[2,'""'],[3,'"a"'],[3,'"'+base.sha256.toUpperCase()+'"'],
    [4,'"constructor"'],[5,'"POINT_PAIR"'],[5,'"lower"'],[5,'"A-B"'],[6,'0'],[6,'-1'],[6,''],
    [6,'1.1'],[6,'9007199254740992'],[7,'""'],[8,'""'],[15,'1'],[15,'2.5'],[15,'9007199254740992'],
    [16,'-2'],[17,'0']])reject(change(col,value));
  for(const [k,v] of [[5,'"PATH"'],[6,'1'],[15,'3'],[17,'1']])reject(change(k,v,pair));
  reject(change(17,'-1',loop));
  assert.equal(parse(change(6,String(Number.MAX_SAFE_INTEGER)))[0].index,Number.MAX_SAFE_INTEGER-1);
});

test('只接受原生十进制拼写，极小数可往返，空白和非有限值不能当作零',()=>{
  for(const k of [6,9,10,11,12,13,14,15,16,17]){
    for(const text of ['0x1','+1','01','-0','1.','1.0',' 1','"1"','1e0','1E-9','NaN','Infinity',
      '1e999','1e-9999','0.00000001','0.1234567899','0'.repeat(100),'=1'])reject(change(k,text,loop));
    if(k!==17)reject(change(k,'',loop));
  }
  const tiny={...loop,start:[0,-1e-10],end:[0,-1e-10],length:1.5e-14,area:Number.MIN_VALUE};
  assert.deepEqual(parse(csv(tiny)),[tiny]);
  assert.equal(parse(csv({...pair,length:0}))[0].length,0);
});

test('允许独立舍入差，但不宽松解析其他字段或接受超差增量',()=>{
  const raw=csv({...pair,start:[1.0000000004,-1.0000000004],end:[2.0000000006,-2.0000000006]});
  const [row]=parse(raw);
  assert.deepEqual(row.start,[1,-1]);
  assert.deepEqual(row.end,[2.000000001,-2.000000001]);
  assert.notEqual(csv(row),raw);
  parse(change(13,'-2.999999998'));
  reject(change(13,'-2.999999997'));
  reject(change(14,'3.999999997'));
  const large={...pair,start:[1e8,0],end:[1e8+1,0]};
  parse(change(13,'1.0000001',large));
  reject(change(13,'1.0000002',large));
  reject(change(14,'1e-7',large));
});

test('UTF-8 字节上限包括 BOM，500 条上限不去重',()=>{
  const fill='图📐'.repeat(100000);
  const bytes=2097152-Buffer.byteLength(csv({...base,reason:fill}));
  const full=csv({...base,reason:fill+'x'.repeat(bytes)});
  assert.equal(Buffer.byteLength(full),2097152);
  assert.equal(parse(full).length,1);
  reject(full.replace('示意图','示意图x'));
  const many=Array(500).fill(pair);
  assert.equal(parse(notes.csv(many)).length,500);
  reject(notes.csv([...many,pair]),502);
});
