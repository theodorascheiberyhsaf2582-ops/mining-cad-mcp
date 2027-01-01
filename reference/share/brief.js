const Brief=(()=>{
 const names=Object.freeze({color:"线色",fill:"填充色",width:"线宽",dash:"线型",point:"点大小",symbol:"点符号",
  size:"字号",textColor:"字色",weight:"字形",sync:"同步主图",border:"外框",panel:"分栏底色",accent:"强调色",
  banner:"图签附注",reference:"图签编号",label:"条目名称",sample:"线样长度",heading:"图例标题"});
 const order=Object.keys(names);
 const kind=target=>target.split("/")[0];
 const code=target=>target.split("/")[1]||"";
 const family=target=>({frame:"图框",layers:"图层",legend:code(target)?"图例项":"图例"})[kind(target)];
 const q=x=>"`"+String(x)+"`";
 function fullName(card,id){
  const k=card.targets?.[id];
  if(!k)return "";
  return code(id)?family(id)+" · "+k.name:k.name;
 }
 function targetPath(id){
  return id==="frame"||id==="legend"?"data":"data."+(kind(id)==="legend"?"items.":"")+code(id);
 }
 function relations(card,id,selected=new Set()){
  const key=code(id);
  const pick=kind(id)==="legend"?"legend":"layer";
  const base=key?card.bindings.filter(x=>x[pick]===key):[];
  if(!selected.size||selected.has("sync"))return base;
  return base.map(x=>({...x,fields:x.fields.filter(k=>selected.has(k))})).filter(x=>x.fields.length);
 }
 function fields(card,id){
  const choices=card.targets[id].fields;
  if(!choices.every(k=>Object.hasOwn(names,k)))throw Error("字段名称未收录");
  return order.filter(f=>choices.includes(f));
 }
 function explain(card,id,key){
  if(["fill","color","textColor","panel","accent"].includes(key))return "小写 #rrggbb";
  if(key==="sync")return "true 开启，false 解除。省略字段保留当前联动。";
  if(Object.hasOwn(card.limits,key))return "最多 "+card.limits[key]+" 字，核对排版";
  if(!Object.hasOwn(card.values,key))throw Error("缺少字段取值");
  let choices=card.values[key];
  if(key==="size")choices=choices.filter(x=>x<=(id.startsWith("legend/")?card.maxSize.legend_item:card.maxSize.default));
  const unit={width:"按 0.01 mm 取整数，例如 70 表示纸面 0.70 mm。可选 ",
   size:"字高百分比，可选 ",point:"点大小百分比，可选 ",dash:"实线、虚线、点线、点划线对应 ",
   border:"单框、双框、角标框对应 ",symbol:"圆、方、菱形、十字对应 ",weight:"加粗、常规对应 ",sample:"短、标准、长对应 "};
  return (unit[key]||"可选 ")+choices.join(" ");
 }
 function ruleList(card,ids){
  const lines=["## 核对依据","",
    "以下为核对摘要。题录与目录仅用于定位，未核实的图表应回查正式文本。软件预设只供参考。",""];
  for(const id of [...new Set(ids)]){
   const r=card.rules[id];
   if(!r)continue;
   lines.push("- **"+r.title+"**　"+r.source+"　"+r.evidence+"。"+r.text);
  }
  return lines;
 }
 function requestLines(note){
  const v=String(note||"").replace(/\r\n?/g,"\n").trim();
  return v?["## 我的要求","",...v.split("\n").map(l=>"> "+l), ""]:[];
 }
 function objectLines(card,id,chosen){
  if(!Object.hasOwn(card.targets,id))throw Error("当前图种没有此项");
  const obj=card.targets[id];
  const selected=new Set(chosen);
  const all=fields(card,id);
  const keys=selected.size?all.filter(k=>selected.has(k)):all;
  if(!keys.length||selected.size&&keys.length!==selected.size)throw Error("字段选择与图种不一致");
  const scope=kind(id);
  const lines=["## 选中的对象","",
   "只核对 "+q(card.code)+" 的"+family(id)+"「"+obj.name+"」"+(code(id)?" "+q(code(id)):"")+"。",
   "如需返回样式，格式用 "+q("mining-cad-preset/1")+"，"+q("scope")+" 为 "+q(scope)+"，字段放在 "+q(targetPath(id))+"。显式提供简短的 "+q("name")+"，1 至 40 字，不用路径符号。",
   "以下字段取自内置虚构示例。实际使用以同页核对表的 "+q("editable")+" 为准。",
   selected.size?"只可建议下面勾选的字段，其他字段全部保留。":"可用字段如下。只修改用户明确提出的字段。","",
   ...keys.map(f=>"- "+q(f)+" "+names[f]+"　"+explain(card,id,f)),""];
  const links=relations(card,id,selected);
  if(links.length){
   lines.push("### 可能的联动","","下面仅列虚构单页关联。核实际图层的 overrides、图例的 controls 和已有 sync。");
   for(const link of links)lines.push("- 图例 "+q(link.legend)+" → 图层 "+q(link.layer)+"，可关联 "+q(link.fields.join(" "))+"。");
   const shared=links.some(x=>card.bindings.some(m=>m.layer===x.layer&&m.legend!==x.legend));
   if(shared)lines.push("相关主图层由多个图例共用，整层改色可能波及其他对象。");
   lines.push("省略 sync 会保留原联动。图例已接管主图时，改图例和解除联动都可能改变主图。若与用户范围冲突，先说明原因和需核实的记录。","");
  }else if(id.startsWith("legend/")&&!relations(card,id).length){
   lines.push("虚构页没有列出此项的关联图层。请另核实际页和同组其他页。","");
  }
  lines.push("有明确目标值且能满足范围时，仅返回一份 JSON 对象。字段或取值不明确时先说明待核条件，不擅自增加变更。",
   "在工作台试用前，请勿声称已采用或保存。样式不改变原始工程参数。分别查看彩色与灰度逐页变化。","");
  const ids=[...card.review.sheet,...(card.review.scope[scope]||[]),...keys.flatMap(k=>card.review.field[k]||[])];
  return [...lines,...ruleList(card,ids)];
 }
 function compose(data,card,mode,id,chosen,note){
  if(!card.targets||mode==="card"){
   if(!note.trim())return card.md;
   return [...requestLines(note),card.md.trimEnd(),""].join("\n");
  }
  const head=["# "+card.code+"　"+card.title,"","矿山工作台 "+data.release+"　·　制图资料 "+data.version,"",card.scope,"",...requestLines(note)];
  if(mode==="rules"){
   return [...head,"请说明适用范围、依据和待核证据。按现行正式文本、实际阶段及现场资料复核。不要改图或自动判定工程合规。","",
           ...ruleList(card,Object.keys(card.rules)),""].join("\n");
  }
  if(mode!=="object")throw Error("选择复制范围");
  return [...head,...objectLines(card,id,chosen),""].join("\n");
 }
 return {names,kind,code,family,fullName,targetPath,fields,explain,relations,compose};
})();
if(typeof module!=="undefined"&&module.exports)module.exports=Brief;
