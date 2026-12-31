'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {identity,csv}=require('./notebook.cjs')();

function line(changes={}){
  return {
    project:'练习甲',code:'EX-01',title:'示意平面图',sha256:'ab'.repeat(32),
    layer:'PATH_1',index:0,kind:'line',axes:['E','N'],start:[3,4],end:[0,8],
    vertices:2,length:5,area:null,reason:'',...changes
  };
}
function pair(changes={}){
  return line({kind:'pair',index:null,layer:'POINT_PAIR',...changes});
}
function table(rows){
  const data=csv(rows);
  assert.ok(data.startsWith('\uFEFF项目,来源图号,图名,DXF SHA-256,'));
  assert.ok(data.endsWith('\r\n'));
  const lines=data.slice(1,-2).split('\r\n');
  assert.equal(lines.length,rows.length+1);
  return lines.map(s=>{
    assert.doesNotMatch(s,/[\r\n\u2028\u2029]/);
    const parts=Array.from((s+',').matchAll(/(?:"((?:[^"]|"")*)"|([^",]*)),/g));
    assert.equal(parts.map(x=>x[0]).join(''),s+',');
    assert.equal(parts.length,19);
    return parts.map(([,q,t])=>t??q.replace(/""/g,'"'));
  });
}

test('同图同一图元只记一次，图层名和测读方式不影响身份',()=>{
  const a=line(),b=line({kind:'perimeter',layer:'OUTLINE',title:'另一名称'});
  assert.equal(identity(a),identity(b));
  assert.notEqual(identity(a),identity(line({index:1})));
  assert.notEqual(identity(a),identity(line({sha256:'c'.repeat(64)})));
  assert.notEqual(identity(a),identity(pair()));
  assert.equal(identity(a),require('./notebook.cjs')().identity(a));
});

test('两点顺序不影响身份，导出仍按原顺序计算带符号的增量',()=>{
  const a=pair({start:[-0,3],end:[0,1],length:2,axes:['偏距','高程']});
  const b=pair({...a,start:[0,1],end:[0,3]});
  for(const row of [a,b]){
    Object.freeze(row.start);Object.freeze(row.end);Object.freeze(row.axes);
    Object.freeze(row);
  }
  assert.equal(identity(a),identity(b));
  assert.equal(identity(pair()),identity(pair({start:[0,8],end:[3,4]})));
  assert.notEqual(identity(a),identity({...a,sha256:'f'.repeat(64)}));
  assert.notEqual(identity(a),identity({...a,end:[1e-12,1]}));
  const [,x,y]=table(Object.freeze([a,b]));
  assert.deepEqual(x.slice(4,15),['两点量距','POINT_PAIR','','偏距','高程','0','3','0','1','0','-2']);
  assert.deepEqual(y.slice(9,15),['0','1','0','3','0','2']);
});

test('表头写明单位，图元序号从 1 起算，空面积和零面积不同',()=>{
  const [header,a,b,c]=table([
    line({index:11,start:[-0,0.1],end:[-1.234567891,0.3],reason:'仅作示意'}),
    line({kind:'perimeter',axes:['U','V'],vertices:4,length:14,area:12.123456789}),
    line({length:-0,area:0})
  ]);
  assert.deepEqual(table([]),[header]);
  for(const i of [9,10,11,12,13,14,16])assert.match(header[i],/（m）$/);
  assert.match(header[17],/（m²）$/);
  assert.deepEqual(a.slice(0,9),['练习甲','EX-01','示意平面图','ab'.repeat(32),'图线','PATH_1','12','E','N']);
  assert.deepEqual(a.slice(9),['0','0.1','-1.234567891','0.3','-1.234567891','0.2','2','5','','仅作示意']);
  assert.deepEqual(b.slice(4,9),['闭合轮廓','PATH_1','1','U','V']);
  assert.deepEqual(b.slice(15),['4','14','12.123456789','']);
  assert.deepEqual(c.slice(16,18),['0','0']);
  const tiny=table([line({length:1e-12,area:2e-14})])[1];
  assert.equal(Number(tiny[16]),1e-12);
  assert.equal(Number(tiny[17]),2e-14);
});

test('引号、逗号和中文原样保留，控制字符与公式不能生成新行或活动单元格',()=>{
  const normal='汉字,带"引号"';
  const attacks=['=1+1','\t +1','  -2','\r\n@A1','\uFEFF\u200b=0','　＝1','\u0000＠1','＋2','－3'];
  for(const s of attacks){
    const [,r]=table([line({project:s,code:s,title:s,axes:[s,normal],reason:s})]);
    for(const i of [0,1,2,7,18])assert.ok(r[i].startsWith("'"));
    assert.equal(r[8],normal);
  }
  const [,x]=table([line({title:normal,reason:'甲\r\n乙\u2028丙\u2029丁",=1'})]);
  assert.equal(x[2],normal);
  assert.equal(x[18],'甲 乙 丙 丁",=1');
});

test('损坏的记录不能混入结果，报错包含记录位置',()=>{
  for(const change of [
    {start:[null,1]},{end:[1,NaN]},{start:[,1]},{end:[1,Infinity]},
    {start:[-Number.MAX_VALUE,1],end:[Number.MAX_VALUE,2]},
    {vertices:1.5},{vertices:0},{length:null},{length:'0'},{length:-1},{length:NaN},
    {area:-1},{area:Infinity},{area:undefined},{area:''},{sha256:'a'.repeat(63)},
    {sha256:'AB'.repeat(32)},{index:-1},{index:null},{index:Number.MAX_SAFE_INTEGER},
    {kind:'constructor'},{layer:'=1'},{axes:['E']},{axes:['E',undefined]},{project:{}}
  ])assert.throws(()=>csv([line(),line(change)]),/第 2 条记录无法导出/);
  assert.throws(()=>identity(pair({index:0})),/序号/);
  assert.throws(()=>identity(pair({start:[NaN,0]})),/有限坐标/);
  assert.throws(()=>csv([pair({vertices:3})]),/顶点/);
  assert.throws(()=>csv([pair({layer:'LINE'})]),/图层/);
  assert.throws(()=>csv(new Array(1)),/第 1 条记录/);
  assert.throws(()=>csv(null),/列表/);
});
