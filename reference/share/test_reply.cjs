"use strict";
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const Brief=require("./brief.js"),inspect=require("./reply.js")(Brief);
const page=fs.readFileSync(process.argv[2],"utf8");
const cards=JSON.parse(page.match(/<script type="application\/json" id="data">([^<]+)<\/script>/)[1]).cards;
const stats={targets:0,fields:0,allowed:0,refused:0,linked:0};
function make(id,fields){
 const [scope,k]=id.split("/");
 const data=k?(scope==="legend"?{items:{[k]:fields}}:{[k]:fields}):fields;
 return {schema:"mining-cad-preset/1",scope,name:"项目试用",data};
}
const wrap=(id,k,v)=>JSON.stringify(make(id,{[k]:v}));
function pass(c,id,selected,raw){
 const r=inspect(c,id,selected,raw);
 assert.ok(r.ok,JSON.stringify([c.code,id,selected,r.reason]));
 assert.ok(!r.content.includes("\n"));stats.allowed++;
 return r;
}
function fail(c,id,selected,raw){
 const r=inspect(c,id,selected,raw);
 assert.ok(!r.ok&&r.reason&&!r.content,JSON.stringify([c.code,id,selected,String(raw).slice(0,200)]));
 stats.refused++;return r.reason;
}
function sample(def){
 if(def.enum)return def.enum;
 if(def.type==="boolean")return [false,true];
 if(def.minLength===7)return ["#234567","#abcdef","#000000"];
 assert.ok(def.maxLength>0);
 return ["说明","样".repeat(def.maxLength)];
}
for(const c of cards){
 if(!c.targets)continue;
 const cache=new Map();
 for(const [id,item] of Object.entries(c.targets)){
  const [scope,key]=id.split("/");
  if(!cache.has(scope)){
   const f=path.join(__dirname,"../ai/schemas",c.code+"-"+scope+".schema.json");
   cache.set(scope,JSON.parse(fs.readFileSync(f,"utf8")));
  }
  const schema=cache.get(scope),data=schema.properties.data.properties;
  const props=key?(scope==="layers"?data[key]:data.items.properties[key]).properties:data;
  stats.targets++;
  fail(c,id,[],JSON.stringify(make(id,{})));
  fail(c,id,[],wrap(id,"extra","outside"));
  const all={};
  for(const k of item.fields){
   stats.fields++;
   const prop=props[k],def=schema.$defs[prop.$ref.split("/").at(-1)];
   const values=sample(def);
   all[k]=values[0];
   for(const v of values){
    const raw=wrap(id,k,v),trial=pass(c,id,[k],raw);
    assert.equal(trial.limited,true);
    assert.equal(trial.content,raw);
    assert.deepEqual(trial.rows.map(x=>x.key),[k]);
    assert.deepEqual(trial.list,Brief.relations(c,id,new Set([k])));
    if(trial.list.length)stats.linked++;
   }
   fail(c,id,[k],wrap(id,k,null));
   fail(c,id,[k],wrap(id,k,typeof all[k]==="string"?12:String(all[k])));
   const other=item.fields.find(f=>f!==k);
   if(other)fail(c,id,[other],wrap(id,k,all[k]));
  }
  const raw=JSON.stringify(make(id,all));
  const trial=pass(c,id,[],raw);
  assert.equal(trial.limited,false);
  assert.equal(trial.rows.length,item.fields.length);
  if(key){
   const extra=make(id,all);
   (scope==="layers"?extra.data:extra.data.items).UNEXPECTED={color:"#111111"};
   fail(c,id,[],JSON.stringify(extra));
  }
 }
}
assert.equal(stats.targets,265);assert.equal(stats.fields,1255);
const find=k=>cards.find(c=>c.code===k),wind=find("UG-04"),door="legend/VENT_DOOR";
const raw=wrap(door,"width",70),bad=s=>fail(wind,door,["width"],s);
for(const value of ["70.0","7e1","7E+01","true","{}",'"70"',"null","1.5","[70]","9007199254740993"])bad(raw.replace("70",value));
for(const key of ["width","\\u0077idth","w\\u0069dth"]){
 const r=bad(raw.replace('"width":70','"width":50,"'+key+'":70'));
 assert.match(r,/同一层/);
}
for(const s of ["","[]","null","{}","123","[{}]",raw+" extra",raw+"\n"+raw,"字".repeat(20000),
 raw.replace('"legend"','"frame"'),raw.replace('"data"', '"extra":1,"data"'),
 raw.replace('"items"', '"size":90,"items"'),raw.replace("VENT_DOOR","VENT_ANCHOR"),
 raw.replace("preset/1","preset/2"),raw.replace('"data"', '"data":{},"data"'),
 raw.replace('"width":70','"prototype":{"nested":true}'),raw.replace(',"name":"项目试用"',""),
 raw.replace('"width":70','"__proto__":{}'),raw.replace("70","3".repeat(120)),
 raw.replace("70","0.7"),raw.replace("70","71")])bad(s);
for(const name of [" constructor","conſtructor","prototype","__PROTO__","Constructor","a.","..",".abc","a/b","a\\b","",
 "边界\n线","风\u200b门","有\u3000空格","字".repeat(41),"\ud815","e\u0301","X<>Y"]){
 const preset=make(door,{width:70});
 preset.name=name;bad(JSON.stringify(preset));
}
const fenced="\x60\x60\x60json\r\n"+JSON.stringify(JSON.parse(raw),null,2)+"\r\n\x60\x60\x60";
const returned=pass(wind,door,["width","sync"],fenced);
assert.deepEqual(returned.missing,["同步主图"]);assert.equal(returned.content,raw);
assert.match(returned.notes.join(""),/沿用/);
for(const s of ["#33AA33","#abc","#000000\n","#3423421","red"])fail(wind,door,[],wrap(door,"color",s));
for(const s of ["\\A","^X","%%U"," <>","<text>","X\u202d","abc\u00a0","", "符".repeat(33)]){
 fail(wind,door,[],wrap(door,"label",s));
}
pass(wind,door,[],wrap(door,"label",'线 "[{,}:]" 70.0 7e1 %'));
fail(wind,"legend",[],raw);
fail(wind,"legend",[],wrap("legend","sample","long"));
fail(find("REPORT"),"frame",[],wrap("frame","border","corner"));
fail(find("UG-03"),"legend",[],raw);
fail(find("review"),"frame",[],raw);
fail(wind,door,["size"],wrap(door,"size",120));
pass(wind,door,["size"],wrap(door,"size",110));
fail(wind,"legend",[],wrap("legend","size",110));
fail(wind,"frame",[],wrap("frame","size",105));
const rd=find("RD-02"),ground="legend/EXISTING_GROUND";
const ink=wrap(ground,"color","#331122");
fail(rd,ground,["color"],ink.replace('"items"','"size":90,"items"'));
assert.ok(pass(rd,ground,["color"],ink).list.length>=2);
const selected=pass(wind,door,["sync"],wrap(door,"sync",false));
assert.ok(selected.list.some(x=>x.layer==="VENT_ANCHOR"));
assert.ok(selected.list.some(x=>x.layer==="VENT_DOOR"&&x.fields.includes("width")));
assert.match(selected.notes.join(""),/解除同步/);
const unavailable=fail(wind,door,["color"],JSON.stringify(make(door,{color:"#123456",sync:true,width:70})));
assert.ok(unavailable.includes("同步主图")&&unavailable.includes("线宽"));
assert.ok(!unavailable.includes("#123456"));
assert.ok(!bad(raw.replace('"width":70','"PERSONAL":false')).includes("PERSONAL"));
console.log(stats);


const cli=require("./cli.cjs");
const {spawnSync}=require("node:child_process");
const cliFile=path.join(__dirname,"cli.cjs");
let objects=0,calls=0;
for(const c of cards.filter(r=>r.targets)){
 const m=cli.card(c.code);
 for(const k of Object.keys(m))assert.deepEqual(m[k],c[k],c.code+" "+k);
 for(const [id,row] of Object.entries(c.targets)){
  const info=cli.prepare(["describe",c.code,id]).result;
  assert.deepEqual(info.fields.map(f=>f.key),Brief.fields(c,id));
  assert.equal(info.path,Brief.targetPath(id));
  const k=row.fields[0],v=k==="sync"?true:c.values[k]?.[0]??(c.limits[k]?"文字":"#005566");
  const item=cli.prepare(["check",c.code,id,k]);
  const ok=cli.review(item,wrap(id,k,v));
  assert.ok(ok.ok);assert.deepEqual(ok.preset,make(id,{[k]:v}));
  const bad=cli.review(item,wrap(id,k,null));
  assert.ok(!bad.ok&&!bad.preset);
  objects++;
 }
}
function run(argv,input,code){
 const p=spawnSync(process.execPath,[cliFile,...argv],{input,encoding:"utf8",windowsHide:true,timeout:15000});
 assert.equal(p.status,code,[p.error,p.stderr,p.stdout.slice(0,190)].join(" "));
 assert.equal(p.stderr,"");assert.equal(p.stdout.trimEnd().split("\n").length,1);
 const result=JSON.parse(p.stdout);
 assert.equal(result.schema,"mining-cad-reply-check/1");
 assert.ok(result.saved===false&&result.applied===false);
 if(code)assert.ok(!result.ok&&!result.preset&&result.reason);
 calls++;
 return result;
}
const args=["check","UG-04",door,"width","sync"];
assert.equal(run(["list"],"",0).sheets.length,10);
assert.equal(run(["describe","UG-04"],"",0).targets.length,36);
assert.ok(run(["describe","UG-04",door],"",0).fields.some(f=>f.key==="sync"));
assert.deepEqual(run(args,raw,0).omitted,["sync"]);
assert.equal(run(args,fenced,0).preset.data.items.VENT_DOOR.width,70);
assert.equal(run(args,wrap(door,"sync",false),0).preset.data.items.VENT_DOOR.sync,false);
run(args,wrap(door,"color","#112233"),1);
run(args,raw.replace("70","70.0"),1);
run(args,raw.replace('"data"','"data":null,"data"'),1);
run(args,raw+raw,1);
run(args,"",1);
run(args,Buffer.from([0xff,0xfe,0x00]),2);
run(args,"样".repeat(20000),2);
run(["describe","../checks"],"",2);
run(["describe","UG-03","legend"],"",2);
run(["describe","REPORT","frame","color"],"",2);
run(["check","UG-03","layers/SECTION_POINT"],"",2);
run(["check","UG-03","layers/SECTION_POINT","point","point"],"",2);
run(["check","UG-04",door,"unknown"],raw,2);
run(["check","UG-04","__proto__","width"],raw,2);
run(["check","__proto__",door,"width"],raw,2);
run(["anything"],"",2);
assert.equal(objects,265);
console.log({objects,calls});
