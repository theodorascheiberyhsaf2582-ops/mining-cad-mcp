'use strict';
// Rebuild every reading from a checked DXF. File I/O and the active ledger stay with the caller.
module.exports=function checkedRecords(c,meters,notes,layerTitle){
  'use strict';
  const ensure=(ok,msg)=>{if(!ok)throw new TypeError(msg)};
  const describe=r=>r.layer?'捕捉 '+layerTitle(r.layer):'自由选点';
  function context(page,item){
    if(page.code==='UG-04')return '风路平面投影，不含高差';
    if(page.code==='OP-02')return '采场剖面 E、Z 坐标 · N=1000 m';
    if(item.layer==='ALIGNMENT')return '路线中线二维折线长，与首尾桩号差分开读取';
    if(page.code.startsWith('RD-02'))return '偏距与高程断面内的二维读数';
    if(page.code==='UG-03')return '巷道局部 U、V 坐标';
    if(page.code.startsWith('UG-'))return '平面投影，不含高差';
    return '平面投影';
  }
  function entity(page,item){
    if(page.code==='UG-04'&&(!c.ventLine(page.model.items[item.index])||item.layer!==page.model.items[item.index].layer))return null;
    if(page.code==='OP-02'&&(!c.pitLine(item.layer)||item.closed))return null;
    const a=meters.measure(page.model,item);
    if(!a.start||!a.end||a.vertices<2||!Number.isFinite(a.length)||a.length<=0)return null;
    const kind=a.closed?'perimeter':'line';
    return {...base(page),index:item.index,kind,layer:item.layer,
      start:a.start,end:a.end,vertices:a.vertices,length:a.length,area:a.area,
      reason:[context(page,item),a.closed&&a.area===null?a.reason:''].filter(Boolean).join(' · ')};
  }
  function base(page){
    return {project:page.project,code:page.code,title:page.title,axes:c.axes(page.code),sha256:page.files.dxf.digest};
  }
  function pair(page,a,b){
    const v=c.distance(page.model,a.p,b.p);
    if(!v||!Number.isFinite(v.length))return null;
    const reason=context(page,{})+' · '+describe(a)+' 至 '+describe(b);
    return {row:{...base(page),kind:'pair',index:null,layer:'POINT_PAIR',start:v.a,end:v.b,
      length:v.length,area:null,vertices:2,reason},
      marks:[a,b].map(m=>({p:m.p.slice(),layer:m.layer}))};
  }
  // CSV deltas and endpoints were rounded independently. The parser checks
  // the two supplied deltas. Recompute both sides from the same precision here.
  function canonical(r){
    const rounded=x=>Number(notes.decimal(x));
    return {...r,start:r.start.map(rounded),end:r.end.map(rounded)};
  }
  const same=(a,b)=>notes.csv([canonical(a)])===notes.csv([canonical(b)]);
  const key=(p)=>notes.decimal(p[0])+','+notes.decimal(p[1]);
  function id(row,marks){
    if(row.kind!=='pair')return notes.identity(row);
    const r=canonical(row),identity=notes.identity(r);
    // A free click and two snap layers can all meet at the very same vertex.
    // Keep each provenance attached to its endpoint when reversing direction.
    const endpoints=[r.start,r.end].map((p,i)=>JSON.stringify([...p,marks?.[i]?.layer??null]));
    return JSON.stringify([identity,...endpoints.sort()]);
  }
  function paperPoint(m,p,tol){
    let q=c.paper(m,p);
    if(!q){
      // Independent decimal rounding can put a point just outside a border.
      const [l,t,r,b]=m.box;
      q=[Math.min(r,Math.max(l,210+(p[0]-m.view.cx)/m.scale)),
        Math.min(b,Math.max(t,148.5-(p[1]-m.view.cy)/m.scale))];
    }
    const back=c.world(m,q);
    ensure(back&&back.every((n,i)=>Math.abs(n-p[i])<=tol),'选点超出原图的米制主图区。');
    return {p:q,layer:null};
  }
  function endpoints(page,points){
    const refs=new Map();
    for(const t of c.references(page.model)){
      const xy=c.world(page.model,t.p);
      if(!xy)continue;
      const k=key(xy);
      if(!points.has(k))continue;
      if(!refs.has(k))refs.set(k,new Map());
      const layers=refs.get(k);
      if(!layers.has(t.layer))layers.set(t.layer,t);
    }
    return refs;
  }
  function checkPair(page,refs,r){
    const m=page.model;
    const tol=2e-9+8*Number.EPSILON*Math.max(1,...r.start.map(Math.abs),...r.end.map(Math.abs));
    const choices=p=>[paperPoint(m,p,tol),...(refs.get(key(p))?.values()||[])];
    const start=choices(r.start),end=choices(r.end);
    let result;
    for(const a of start)for(const b of end){
      if(context(page,{})+' · '+describe(a)+' 至 '+describe(b)!==r.reason)continue;
      const candidate=pair(page,a,b);
      if(!candidate)continue;
      ensure(!result,'指定坐标处有重名图层，无法唯一定位。');
      result=candidate;
    }
    ensure(result,'捕捉点、图层或坐标说明与原图不符。');
    ensure(Math.abs(result.row.length-r.length)<=tol,'两点距离与坐标不符。');
    // CSV contains decimal positions, not the original unrounded click. Use
    // their projection for display and the DXF vertex for snapped points.
    ensure(same({...result.row,start:r.start,end:r.end,length:r.length},r),'记录说明或图纸信息不符。');
    return result;
  }
  async function prepare(doc,inputs,existing=[],checkpoint=async()=>{}){
    ensure(doc?.sheets?.length&&Array.isArray(inputs)&&inputs.length>0&&inputs.length<=500,'请选择一套原图和 1 至 500 条记录。');
    const incoming=new Map(),sets=new Map(),seen=new Set(existing.map(t=>id(t.row,t.marks)));
    const fresh=[];
    let skipped=0;
    for(const row of inputs)if(row.kind==='pair'){
      if(!incoming.has(row.sha256))incoming.set(row.sha256,new Set());
      const pts=incoming.get(row.sha256);pts.add(key(row.start));pts.add(key(row.end));
    }
    for(let i=0;i<inputs.length;i++){
      if(i%16===0)await checkpoint(i,inputs.length);
      try{
        const row=inputs[i];
        const matches=doc.sheets.filter(s=>s.code===row.code&&s.files.dxf.digest===row.sha256);
        ensure(matches.length===1,'图号或 DXF 摘要不匹配，请打开导出记录时的原图册。');
        const s=matches[0];
        ensure(s.model?.box&&s.model.unit==='m'&&s.model.scale>0,'本页没有可量取的米制主图。');
        let cache=sets.get(s),candidate;
        if(!cache){cache={records:new Map()};sets.set(s,cache)}
        if(row.kind==='pair'){
          if(!cache.refs)cache.refs=endpoints(s,incoming.get(row.sha256));
          candidate=checkPair(s,cache.refs,row);
        }else{
          if(!cache.items)cache.items=new Map(meters.paths(s.model).map(p=>[p.index,p]));
          const item=cache.items.get(row.index);
          ensure(item&&item.layer===row.layer,'图元序号或图层与原图不符。');
          if(!cache.records.has(row.index))cache.records.set(row.index,entity(s,item));
          const regenerated=cache.records.get(row.index);
          ensure(regenerated&&same(regenerated,row),'图元、图名或原图重算结果与记录不符。');
          candidate={row:regenerated};
        }
        // Validate before deduplication, even for repeats within the file.
        const token=id(candidate.row,candidate.marks);
        if(seen.has(token)){skipped++;continue}
        ensure(existing.length+fresh.length<500,'合并后超过 500 条，请先导出并整理当前记录。');
        seen.add(token);fresh.push(candidate);
      }catch(err){throw new TypeError('第 '+(i+1)+' 条记录未通过。'+err.message)}
    }
    await checkpoint(inputs.length,inputs.length);
    return {fresh,skipped};
  }
  return {prepare,entity,pair,id};
};
