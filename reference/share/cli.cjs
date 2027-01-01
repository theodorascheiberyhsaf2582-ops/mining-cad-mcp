"use strict";
// Offline checker for the repository's synthetic drawing cards. No plugins or workspaces.
const fs=require("node:fs"),path=require("node:path");
const Brief=require("./brief.js"),inspect=require("./reply.js")(Brief);
const source=path.join(__dirname,"../ai");
const read=name=>JSON.parse(fs.readFileSync(path.join(source,name),"utf8"));
let index;
function ready(){
 if(!index)index=read("index.json");
}
const own=(v,k)=>Object.hasOwn(v,k);
const usage="node reference/share/cli.cjs list | describe UG-04 [legend/VENT_DOOR] | check UG-04 legend/VENT_DOOR color width";
class InputError extends Error{}
function need(ok,err){if(!ok)throw new InputError(err);}
function card(code){
 ready();
 need(typeof code==="string"&&/^(?:(?:RD|UG|OP)-\d\d|REPORT)$/.test(code)&&own(index.sheets,code),"请先用 list 选择已有图种。");
 const r=read("rules/"+code+".json"),q=read("checks/"+code+".json");
 need(r.sheet===code&&q.sheet===code&&r.version===index.version&&q.version===index.version&&
  index.fixtures==="synthetic"&&r.schema==="mining-cad-standards/1"&&q.schema==="mining-cad-check/1","样例或依据版本不一致。");
 const ed=q.editable,legend=ed.legend,bindings=[];
 const obj=(name,keys)=>({name,fields:keys.filter(k=>k!=="items").sort()});
 const targets={frame:obj("图框",ed.frame.fields)};
 if(legend.fields.length){
  targets.legend=obj("整组图例",legend.fields);
  for(const [key,row] of Object.entries(legend.items)){
   targets["legend/"+key]=obj(r.labels[key],row.fields);
   if(!row.fields.includes("sync"))continue;
   for(const [layer,info] of Object.entries(ed.layers)){
    const fields=row.fields.filter(f=>info.bindings?.[key]?.includes(f)).sort();
    if(fields.length)bindings.push({legend:key,layer,fields});
   }
  }
 }
 for(const [key,row] of Object.entries(ed.layers))targets["layers/"+key]=obj(r.labels[key],Object.keys(row.base));
 return {code,title:r.label,targets,bindings,limits:ed.text_limits,values:ed.values,maxSize:ed.size_max};
}
function prepare(args){
 ready();
 const [cmd,code,id,...keys]=args;
 const meta={schema:"mining-cad-reply-check/1",version:index.version,workbench:index.workbench,
  fixture:"synthetic",applied:false,saved:false};
 if(cmd==="list"&&args.length===1)
  return {result:{...meta,sheets:Object.keys(index.sheets).map(k=>({code:k,title:card(k).title}))}};
 need(cmd==="describe"||cmd==="check",usage);
 const c=card(code),sheet={...meta,sheet:code,title:c.title};
 if(cmd==="describe"&&args.length===2)
  return {result:{...sheet,targets:Object.keys(c.targets).map(target=>({id:target,name:Brief.fullName(c,target)}))}};
 need(typeof id==="string"&&own(c.targets,id),"该图种没有所选对象。请先用 describe 指定图种。");
 const all=Brief.fields(c,id);
 const target={...sheet,id,name:Brief.fullName(c,id),scope:Brief.kind(id),path:Brief.targetPath(id)};
 if(cmd==="describe"){
  need(!keys.length,usage);
  return {result:{...target,fields:all.map(k=>({key:k,name:Brief.names[k],hint:Brief.explain(c,id,k)})),
   bindings:Brief.relations(c,id),limits:"虚构页的关联仅供定位。另核实际字段、已有同步和跨页影响。"}};
 }
 need(keys.length>0&&new Set(keys).size===keys.length&&keys.every(k=>all.includes(k)),
  "check 需要逐项指定允许修改的字段。用空格分隔，不能重复。请先用 describe 查询可用字段。");
 return {c,target:{...target,allowed:keys}};
}
function review(job,raw){
 const {target,c}=job,res=inspect(c,target.id,target.allowed,raw);
 if(!res.ok)return {...target,ok:false,reason:res.reason};
 return {...target,ok:true,rows:res.rows,omitted:target.allowed.filter(k=>!res.rows.some(row=>row.key===k)),
  bindings:res.list,warnings:res.notes.concat("仅核对所选虚构页的对象、字段和取值。请另核原要求、实际图页、字形、同步与逐页影响。"),
  preset:JSON.parse(res.content)};
}
async function stdin(){
 const chunks=[];let total=0;
 need(!process.stdin.isTTY,"请通过标准输入提供 UTF-8 格式的单项样式。");
 for await(const buf of process.stdin){
  total+=buf.length;
  need(total<=57344,"标准输入超过 56 KiB。");
  chunks.push(buf);
 }
 try{return new TextDecoder("utf-8",{fatal:true}).decode(Buffer.concat(chunks));}
 catch{throw new InputError("标准输入须为 UTF-8 文本。");}
}
function emit(result){process.stdout.write(JSON.stringify(result)+"\n");}
async function main(args){
 if(args.length===1&&args[0]==="--help"){console.log(usage);return;}
 const job=prepare(args);
 const result=job.result||review(job,await stdin());
 emit(result);
 if(result.ok===false)process.exitCode=1;
}
if(require.main===module)main(process.argv.slice(2)).catch(err=>{
 emit({schema:"mining-cad-reply-check/1",ok:false,applied:false,saved:false,
  reason:err instanceof InputError?err.message:"未能核对，请检查资料包和输入。"});
 process.exitCode=2;
});
module.exports={card,prepare,review};
