"use strict";
// The reply has no sheet id. Only check the object and fields on the selected synthetic card.
function createReplyCheck(brief){
 const own=(v,k)=>Object.hasOwn(v,k);
 const object=v=>v!==null&&typeof v==="object"&&!Array.isArray(v);
 const colors=new Set(["color","fill","textColor","panel","accent"]);
 const allowedName=v=>printable(v,40)&&!/^[.]|[.]$|[<>:"/\\|?*]/u.test(v)&&
    !["constructor","prototype","__proto__"].includes(v.toLowerCase().replaceAll("ſ","s"));
 const word=f=>own(brief.names,f)?brief.names[f]+" ("+f+")":"未识别的字段";
 const words=fs=>[...new Set(fs.map(word))].join("、");
 function printable(v,limit){
  return typeof v==="string"&&v.length>0&&[...v].length<=limit&&v===v.trim()&&
    v===v.normalize("NFC")&&!/[\p{C}\p{Z}]/u.test(v.replaceAll(" ",""));
 }
 class ReplyError extends Error{}
 function reject(reason){throw new ReplyError(reason);}
 function parse(raw){
  if(typeof raw!=="string"||raw.length>57344||new TextEncoder().encode(raw).length>57344)
   reject("内容过长。请只粘贴单项样式，最多 56 KiB。");
  const text=raw.trim(),fence=text.match(/^\x60{3}(?:json)?[ \t]*\r?\n([\s\S]*?)\r?\n\x60{3}$/i);
  const s=fence?fence[1]:text;
  let doc;
  try{doc=JSON.parse(s);}catch{reject("需要一份完整的 JSON 对象。请去掉解释、注释和多余逗号。");}
  if(!object(doc))reject("最外层须为一份样式对象。不要使用数组。");
  // JSON.parse has checked the grammar. Scan the original tokens before relying on its
  // last-key-wins or numeric conversions. In particular 70, 70.0 and 7e1 differ in Python.
  const stack=[];
  for(const match of s.matchAll(/"(?:[^"\\]|\\.)*"|[{}\[]|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g)){
   const tok=match[0];
   if(tok==="{"){
    if(stack.length>=4)reject("对象嵌套太深。请核对样式存放路径。");
    stack.push(new Set());
   }else if(tok==="}")stack.pop();
   else if(tok==="[")reject("样式中不应包含数组。");
   else if(tok[0]==='"'){
    let at=match.index+tok.length;
    while(at<s.length&&/\s/.test(s[at]))at++;
    if(s[at]!==":")continue;
    const key=JSON.parse(tok),seen=stack[stack.length-1];
    if(seen.has(key))reject("同一层出现重名字段。每个字段仅写一次。");
    seen.add(key);
   }else if(/[eE.]/.test(tok)||!Number.isSafeInteger(Number(tok))){
    reject("线宽、字号和点大小请使用整数档位，不能带小数点或指数。");
   }
  }
  return doc;
 }
 function single(v,key,where){
  if(!object(v)||Object.keys(v).length!==1||!own(v,key))
   reject(where+" 下只能有 "+key+"。请移除其他对象和同级设置。");
  return v[key];
 }
 function checkValue(card,id,k,v){
  if(colors.has(k))return typeof v==="string"&&v.length===7&&/^#[0-9a-f]{6}$/.test(v);
  if(k==="sync")return typeof v==="boolean";
  if(own(card.limits,k))return printable(v,card.limits[k])&&!/(?:[<>\\^]|%%)/.test(v);
  if(k==="size"&&Number.isInteger(v)&&v>(id.startsWith("legend/")?card.maxSize.legend_item:card.maxSize.default))return false;
  return own(card.values,k)&&card.values[k].includes(v);
 }
 function show(k,v){
  if(k==="width")return (v/100).toFixed(2)+" mm";
  if(k==="size"||k==="point")return v+"%";
  if(k==="sync")return v?"开启同步":"解除同步";
  return String(v);
 }
 function scope(card,id,chosen){
  if(!card?.targets||typeof id!=="string"||!own(card.targets,id))
   reject("请先选择本次要调整的图种和对象。");
  const options=brief.fields(card,id),allowed=new Set(chosen);
  for(const f of allowed)if(!options.includes(f))reject("勾选范围已变化。请重新勾选允许调整的字段。");
  return {options,allowed};
 }
 function risk(card,id,fields){
  const list=brief.relations(card,id,new Set(Object.keys(fields)));
  const notes=[];
  if(id.startsWith("legend/")){
   if(own(fields,"sync")){
    notes.push(fields.sync?"开启同步也可能启用图例之前设置的其他画笔。":"解除同步后，原先被图例接管的主图画笔可能恢复，主图会随之变化。");
   }else if(list.length){
    notes.push("未指定同步，沿用原设置。如原来已同步，本次修改可能传到主图。");
   }else notes.push("未指定同步，沿用原设置。");
   if(!brief.relations(card,id).length)notes.push("虚构页未列关联图层。请核对实际页及同组其他页。");
  }
  if(id.startsWith("layers/")&&list.length)notes.push("主图笔样可能被图例接管，继承主图笔样的图例也可能随之改变。");
  if(list.some(x=>card.bindings.some(y=>y.layer===x.layer&&x.legend!==y.legend)))
   notes.push("多个图例共用主图层。请确认其他对象是否也会变化。");
  return {notes,list};
 }
 function check(card,id,chosen,raw){
  const {options,allowed}=scope(card,id,chosen);
  const doc=parse(raw),top=["schema","scope","name","data"];
  if(!top.every(k=>own(doc,k))||Object.keys(doc).length!==top.length)
   reject("最外层只保留 schema、scope、name、data 四项，缺一不可。");
  if(doc.schema!=="mining-cad-preset/1")reject("schema 需为 mining-cad-preset/1。");
  if(doc.scope!==brief.kind(id))reject("当前对象的 scope 应为 "+brief.kind(id)+"。");
  if(!allowedName(doc.name))reject("样式名需为 1 至 40 个可见字符。去掉路径符号、首尾空格和首尾句点，避开保留名。");
  let fields=doc.data;
  if(id.startsWith("legend/"))fields=single(single(fields,"items","data"),brief.code(id),"data.items");
  if(id.startsWith("layers/"))fields=single(fields,brief.code(id),"data");
  if(!object(fields)||!Object.keys(fields).length)reject(brief.targetPath(id)+" 中至少要有一个样式字段。");
  const keys=Object.keys(fields);
  if(id==="legend"&&own(fields,"items"))reject("当前选的是整组图例。不能同时修改 items 下的单个图例。");
  const extra=keys.filter(k=>!options.includes(k));
  if(extra.length)reject("当前对象未开放"+words(extra)+"。请只使用说明中列出的字段。");
  const outside=keys.filter(k=>allowed.size&&!allowed.has(k));
  if(outside.length)reject("超出已勾选范围，多了"+words(outside)+"。请移除多余字段。");
  const errors=keys.filter(k=>!checkValue(card,id,k,fields[k]));
  if(errors.length)reject(errors.map(k=>word(k)+" 取值不符。"+brief.explain(card,id,k)+
    (own(card.limits,k)?"。请用可见文字，去掉首尾空格、尖括号和 CAD 控制符。":"")).join("\n"));
  const rows=options.filter(k=>own(fields,k)).map(k=>({key:k,label:brief.names[k],value:show(k,fields[k]),color:colors.has(k)}));
  const missing=[...allowed].filter(k=>!own(fields,k)).map(k=>brief.names[k]);
  return {ok:true,limited:!!allowed.size,rows,missing,name:doc.name,content:JSON.stringify(doc),...risk(card,id,fields)};
 }
 return function inspect(card,id,chosen,raw){
  try{return check(card,id,chosen,raw);}
  catch(e){
   if(!(e instanceof ReplyError))throw e;
   return {ok:false,reason:e.message};
  }
 };
}
if(typeof module!=="undefined"&&module.exports)module.exports=createReplyCheck;
