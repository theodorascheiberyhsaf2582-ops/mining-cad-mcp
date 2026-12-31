'use strict';
// Difference records are separate from the measurement ledger. Match only
// comparable model lines. Never infer a correspondence between unmatched lines.
module.exports=function differences(c,meters,notes,compareFactory){
  'use strict';
  const {compareSheets}=compareFactory(c,meters);
  const blank=()=>[Infinity,Infinity,-Infinity,-Infinity];
  function extend(box,[l,b,r,t]){
    box[0]=Math.min(box[0],l);box[1]=Math.min(box[1],b);
    box[2]=Math.max(box[2],r);box[3]=Math.max(box[3],t);
  }
  function build(before,after){
    const check=compareSheets(before,after);
    if(!check.ok)throw new TypeError(check.reason);
    const pages=[before,after],all=blank(),changes=blank();
    const paths=pages.map(s=>new Map(meters.paths(s.model).map(p=>[p.index,p])));
    const entry=(side,index)=>{
      const owner=Number(side===1),sheet=pages[owner];
      const path=paths[owner].get(index),box=blank();
      const points=path.points.map(p=>{
        const [x,y]=c.world(sheet.model,p);
        extend(box,[x,y,x,y]);
        return [x,y];
      });
      extend(all,box);
      if(side!==2)extend(changes,box);
      return {index,side,path,sheet,points,box};
    };
    const groups=[check.beforeOnly.map(i=>entry(0,i)),check.afterOnly.map(i=>entry(1,i)),
      check.pairs.map(([i])=>entry(2,i))];
    const different=groups[0].concat(groups[1]);
    const hashes=pages.map(p=>p.files.dxf.digest);
    return {pages,hashes,groups,different,all,changes:different.length?changes:all,
      axes:c.axes(before.code),grid:check.gridM};
  }
  function info(e){
    if(!e.reading)e.reading=meters.measure(e.sheet.model,e.path);
    return e.reading;
  }
  function section(result){
    if(result.pages[0].code!=='UG-03'||result.groups[2].length||
       !result.groups.slice(0,2).every(g=>g.length===1&&g[0].path.layer==='SECTION_PROFILE'&&g[0].path.closed))
      return null;
    return result.groups.slice(0,2).map(([e])=>{
      const [l,b,r,t]=e.box;
      return {u:r-l,v:t-b,area:info(e).area,perimeter:info(e).length};
    });
  }
  // Serialize only user-requested, unmatched geometry. Use the same text
  // protection and numeric formatting as the measurement exporter.
  const header='\uFEFF项目,图号,图名,本图 DXF SHA-256,对照图 DXF SHA-256,仅见于,图层,图元序号（从1开始）,类型,顶点数,第一轴,第二轴,第一轴最小值（m）,第二轴最小值（m）,第一轴最大值（m）,第二轴最大值（m）,长度或周长（m）,面积（m²）,面积说明,匹配网格（m）\r\n';
  function line(result,e){
    const {text,decimal}=notes,v=info(e),s=e.sheet;
    return [text(s.project),text(s.code),text(s.title),...result.hashes.map(text),
      text(e.side===0?'本图':'对照图'),text(e.path.layer),e.index+1,text(v.closed?'闭合轮廓':'图线'),
      v.vertices,...result.axes.map(text),...e.box.map(decimal),
      v.length===null?'':decimal(v.length),v.area===null?'':decimal(v.area),text(v.reason),decimal(result.grid)
    ].join(',')+'\r\n';
  }
  async function csv(result,progress=async()=>{}){
    if(!result?.different?.length)throw new TypeError('没有需要导出的差异图线。');
    const rows=[header],list=result.different;
    for(let i=0;i<list.length;i++){
      if(i%128===0)await progress(i,list.length);
      rows.push(line(result,list[i]));
    }
    await progress(list.length,list.length);
    return rows;
  }
  return {build,info,section,csv};
};
