'use strict';

module.exports=function notes(){
  const kinds=new Map([['line','图线'],['perimeter','闭合轮廓'],['pair','两点量距']]);
  const header=[
    '项目','来源图号','图名','DXF SHA-256','类型','图层','图元序号（从1开始）',
    '第一轴','第二轴','起点第一轴（m）','起点第二轴（m）','终点第一轴（m）','终点第二轴（m）',
    '第一轴增量（m）','第二轴增量（m）','顶点数','二维长度或周长（m）','面积（m²）','备注'
  ].join(',');

  function check(ok,message){
    if(!ok)throw new TypeError(message);
  }
  function point(p){
    // Check both positions explicitly. Array.every skips holes.
    check(Array.isArray(p)&&p.length===2&&Number.isFinite(p[0])&&Number.isFinite(p[1]),
      '起点和终点均须包含两个有限坐标。');
    return [p[0],p[1]];
  }
  function identity(row){
    check(row&&typeof row.sha256==='string'&&/^[0-9a-f]{64}$/.test(row.sha256),
      'DXF 摘要应为 64 位小写十六进制字符。');
    check(kinds.has(row.kind),'记录类型无效。');
    if(row.kind==='pair'){
      check(row.index===null,'两点量距应留空图元序号。');
      const a=point(row.start),b=point(row.end);
      const reverse=a[0]>b[0]||(a[0]===b[0]&&a[1]>b[1]);
      return JSON.stringify([row.sha256,'pair',reverse?b:a,reverse?a:b]);
    }
    check(Number.isSafeInteger(row.index)&&row.index>=0&&Number.isSafeInteger(row.index+1),
      '图元下标应为从 0 开始的有效整数。');
    return JSON.stringify([row.sha256,'entity',row.index]);
  }
  function text(value){
    check(typeof value==='string','项目、图号、图名、轴名和备注应为文本。');
    // Quoting alone cannot prevent a spreadsheet from interpreting a formula.
    let s=value.replace(/[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]+/gu,' ');
    if(/^[=+@−-]/u.test(s.normalize('NFKC').trimStart()))s="'"+s;
    return '"'+s.replace(/"/g,'""')+'"';
  }
  function decimal(n){
    check(Number.isFinite(n),'坐标、增量及量测结果须为有限数值。');
    // Keep nine decimal places at model scale without erasing tiny nonzero results.
    return String(Math.abs(n)<1e-6?n:Number(n.toFixed(9)));
  }
  function record(r){
    identity(r);
    const pair=r.kind==='pair';
    check(typeof r.layer==='string'&&/^[A-Z][A-Z0-9_]*$/.test(r.layer)&&
      (r.layer==='POINT_PAIR')===pair,'图层与记录类型不符。');
    check(Array.isArray(r.axes)&&r.axes.length===2,'缺少两轴名称。');
    const a=point(r.start),b=point(r.end);
    check(Number.isSafeInteger(r.vertices)&&r.vertices>=2&&(!pair||r.vertices===2),
      '图线须有至少两个顶点，两点量距须有两个顶点。');
    check(Number.isFinite(r.length)&&r.length>=0,'二维长度或周长须为非负有限数。');
    check(r.area===null||(Number.isFinite(r.area)&&r.area>=0),'面积须为非负有限数或空值。');
    return [
      text(r.project),text(r.code),text(r.title),text(r.sha256),text(kinds.get(r.kind)),
      text(r.layer),pair?'':r.index+1,text(r.axes[0]),text(r.axes[1]),
      decimal(a[0]),decimal(a[1]),decimal(b[0]),decimal(b[1]),
      decimal(b[0]-a[0]),decimal(b[1]-a[1]),r.vertices,decimal(r.length),
      r.area===null?'':decimal(r.area),text(r.reason??'')
    ].join(',');
  }
  function csv(rows){
    check(Array.isArray(rows),'请提供读图记录列表。');
    const lines=[header];
    for(let i=0;i<rows.length;i++){
      try{lines.push(record(rows[i]));}
      catch(error){throw new TypeError('第 '+(i+1)+' 条记录无法导出。'+error.message);}
    }
    return '\uFEFF'+lines.join('\r\n')+'\r\n';
  }
  return {identity,csv,decimal,text};
};
