"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {createHash}=require("node:crypto");
const Brief=require("./brief.js");
const src=path.resolve(process.argv[2]);
const read=p=>fs.readFileSync(p,"utf8");
const html=read(src),z=html.match(/<script type="application\/json" id="data">([^<]+)<\/script>/);
assert.ok(z);
const code=html.match(/<script>([\s\S]+)<\/script>/)[1];
const digest=createHash("sha256").update(code).digest("base64");
assert.ok(html.includes("script-src 'sha256-"+digest+"'"));
assert.ok(!/<(?:img|iframe|link|script)\b[^>]+\b(?:src|href)=/i.test(html));
const data=JSON.parse(z[1]);
const library=path.resolve(__dirname,"../mine-drawing-standards/references");
const stats={docs:0,charts:0,objects:0,fields:0,trigger:0,relations:0,pages:0};
const marker="<tag> & 只调这项。\n临时输入 END";
for(const c of data.cards){
 const full=Brief.compose(data,c,"card","",new Set(),"");
 const raw=read(path.join(library,c.code+".md")).replaceAll("\r\n","\n");
 assert.equal(full,raw);
 const noted=Brief.compose(data,c,"card","",new Set(),marker);
 assert.ok(noted.endsWith(full)&&noted.includes("> 临时输入 END"));
 if(!c.targets){stats.docs++;continue;}
 const base=JSON.parse(read(path.join(__dirname,"../ai/checks",c.code+".json")));
 const rules=Brief.compose(data,c,"rules","","","");
 assert.ok(rules.includes(c.scope)&&!rules.includes("mining-cad-preset/1"));
 for(const r of Object.values(c.rules))assert.ok(rules.includes(r.text)&&rules.includes(r.source));
 stats.charts++;
 stats.trigger+=c.ops.filter(o=>o.target).length;
 stats.pages+=c.ops.length;
 assert.deepEqual(new Set(c.ops.map(v=>v.target).filter(Boolean)),new Set(Object.keys(c.targets)));
 for(const [id,obj] of Object.entries(c.targets)){
  stats.objects++;
  const ed=base.editable;
  const scope=Brief.kind(id),key=Brief.code(id);
  const expected=scope==="layers"?Object.keys(ed.layers[key].base):key?
   ed.legend.items[key].fields:ed[scope].fields.filter(f=>f!=="items");
  assert.deepEqual(Brief.fields(c,id).sort(),expected.sort());
  const all=Brief.compose(data,c,"object",id,[],marker);
  assert.ok(all.includes("mining-cad-preset/1")&&all.includes(Brief.targetPath(id)));
  assert.ok(all.includes(obj.name)&&all.includes("> 临时输入 END"));
  assert.ok(!all.includes("undefined")&&!all.includes("NaN"));
  assert.throws(()=>Brief.compose(data,c,"object",id,["not_a_field"],""));
  const links=Brief.relations(c,id);
  if(id.startsWith("legend/"))stats.relations+=links.length;
  for(const k of obj.fields){
   const s=Brief.compose(data,c,"object",id,[k],"");
   assert.ok(s.includes(Brief.explain(c,id,k))&&!s.includes("undefined"));
   assert.equal(s.includes("临时输入"),false);
   for(const field of obj.fields)
    assert.equal(s.includes("- `"+field+"` "+Brief.names[field]+"　"),field===k,[c.code,id,k,field].join("/"));
   const hints=Brief.relations(c,id,new Set([k]));
   assert.equal(hints.length,links.filter(x=>k==="sync"||x.fields.includes(k)).length);
   if(k!=="sync")assert.ok(hints.every(h=>h.fields.length===1&&h.fields[0]===k));
   assert.equal(s.includes("### 可能的联动"),hints.length>0);
   stats.fields++;
  }
 }
 assert.throws(()=>Brief.compose(data,c,"object","layers/NOT_A_LAYER",[],""));
}
assert.equal(stats.charts,10);assert.equal(stats.docs,2);assert.equal(stats.objects,265);
assert.equal(stats.pages,1764);assert.equal(stats.trigger,1673);
assert.equal(stats.relations,57);
console.log(stats);
