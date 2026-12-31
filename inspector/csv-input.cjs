'use strict';

module.exports=function csvInput(notes){
  const prefix=notes.csv([]),header=prefix.slice(1,-2);
  const kinds=new Map([['图线','line'],['闭合轮廓','perimeter'],['两点量距','pair']]);
  function fail(n,message){throw new TypeError('第 '+n+' 行，'+message+'。');}

  // Count UTF-8 bytes, including the optional BOM. Never silently replace invalid UTF-16.
  function size(text){
    if(typeof text!=='string')fail(1,'请提供 CSV 文本');
    let bytes=0,n=1;
    for(let i=0;i<text.length;i++){
      const c=text.codePointAt(i);
      if(c>=0xd800&&c<=0xdfff)fail(n,'文本编码无效');
      bytes+=c<128?1:c<2048?2:c<65536?3:4;
      if(bytes>2097152)fail(n,'CSV 超过 2 MiB');
      if(c>65535)i++;
      if(c===10)n++;
    }
  }

  // This exporter quotes every text cell, and no numeric cell.
  function columns(line,n){
    const cells=[];
    let p=0;
    for(let k=0;k<19;k++){
      const start=p;
      if(k<6||k===7||k===8||k===18){
        if(line[p++]!=='"')fail(n,'文本字段缺少双引号');
        for(;;){
          const q=line.indexOf('"',p);
          if(q<0)fail(n,'双引号未闭合或字段跨行');
          p=q+1;
          if(line[p]!=='"')break;
          p++;
        }
      }else{
        while(p<line.length&&line[p]!==','){
          if(p-start>=32)fail(n,'数值字段过长');
          p++;
        }
      }
      cells.push(line.slice(start,p));
      if(k<18&&line[p++]!==',')fail(n,'请核对分隔符及 19 列字段');
    }
    if(p!==line.length)fail(n,'末列后有多余内容');
    return cells;
  }
  const decimal=notes.decimal;
  function record(line,n){
    const cells=columns(line,n);
    // A literal leading apostrophe is indistinguishable from export protection.
    const text=k=>cells[k].slice(1,-1).replace(/""/g,'"');
    function number(k){
      const value=Number(cells[k]);
      if(!Number.isFinite(value)||decimal(value)!==cells[k])fail(n,'第 '+(k+1)+' 列数值格式错误');
      return value;
    }
    const kind=kinds.get(text(4)),pair=kind==='pair';
    if(!kind)fail(n,'记录类型无效');
    if((cells[6]==='')!==pair)fail(n,'图元序号与类型不符');
    if(kind!=='perimeter'&&cells[17]!=='')fail(n,'只有闭合轮廓可填写面积');
    const row={
      project:text(0),code:text(1),title:text(2),sha256:text(3),kind,layer:text(5),
      index:pair?null:number(6)-1,axes:[text(7),text(8)],
      start:[number(9),number(10)],end:[number(11),number(12)],
      vertices:number(15),length:number(16),area:cells[17]===''?null:number(17),reason:text(18)
    };
    if([row.project,row.code,row.title,...row.axes].some(s=>!s.trim()))fail(n,'项目、图号、图名及两轴名称不能为空');
    // Endpoints and deltas were rounded independently. Canonicalize only the two
    // derived cells after checking both the original spelling and the rounding gap.
    for(let i=0;i<2;i++){
      const a=row.start[i],b=row.end[i],delta=b-a;
      const tolerance=2e-9+8*Number.EPSILON*Math.max(1,Math.abs(a),Math.abs(b));
      if(!Number.isFinite(delta)||Math.abs(number(13+i)-delta)>tolerance)fail(n,'坐标增量与起终点不符');
      cells[13+i]=decimal(delta);
    }
    let exported;
    try{exported=notes.csv([row]);}
    catch{fail(n,'请核对图纸摘要、图层、图元序号、顶点数及量测值');}
    if(exported!==prefix+cells.join(',')+'\r\n')fail(n,'记录格式或公式防护与原始导出不符');
    return row;
  }
  function parse(text){
    size(text);
    const rows=[];
    let start=text[0]==='\uFEFF'?1:0,crlf;
    for(let n=1;start<text.length;n++){
      if(n>501)fail(n,'最多可导入 500 条记录');
      const lf=text.indexOf('\n',start),cr=lf>start&&text[lf-1]==='\r';
      if(lf>=0){
        if(n===1)crlf=cr;
        if(cr!==crlf)fail(n,'换行格式不一致');
      }
      const line=text.slice(start,lf<0?text.length:lf-Number(cr));
      if(!line.length)fail(n,'不能有空行');
      if(/[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/u.test(line))fail(n,'含控制字符或异常换行');
      if(n===1){
        if(line!==header)fail(1,'表头与测量记录导出格式不符');
      }else rows.push(record(line,n));
      if(lf<0)break;
      start=lf+1;
    }
    if(!rows.length)fail(1,'没有测量记录');
    return rows;
  }
  return {parse};
};
