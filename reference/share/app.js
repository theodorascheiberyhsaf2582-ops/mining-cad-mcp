(()=>{
 const $=id=>document.getElementById(id);
 const data=JSON.parse($("data").textContent),cards=new Map(data.cards.map(c=>[c.code,c]));
 const groups=[["露天",["OP-01","OP-02"]],["地下",["UG-01","UG-02","UG-03","UG-04"]],
               ["道路",["RD-01","RD-02","RD-03"]],["其他",["REPORT","register","review"]]];
 const note=$("note"),modes=[...document.querySelectorAll("[data-mode]")];
 const buttons=new Map(),settings=new Map(),drafts=new Map();
 let card,state,content="",generation=0,focusCount=0,mono=false;
 function add(tag,parent,txt,cls){
  const a=document.createElement(tag);
  if(txt!==undefined)a.textContent=txt;
  if(cls)a.className=cls;
  parent.append(a);
  return a;
 }
 function pressed(b,v){b.setAttribute("aria-pressed",String(v));}
 function displayId(c){return c.code==="register"?"清单":c.code==="review"?"核对":c.code;}
 function currentKey(){return card.code+"|"+state.mode+"|"+(state.mode==="object"?state.id:"");}
 function isObject(){return state.mode==="object";}
 function tip(text,good=false){
  $("status").textContent=text;
  $("status").classList.toggle("good",good);
 }
 function hint(ref){
  const show=ref||(isObject()?state.id:"");
  if(show&&card.targets[show]){
   $("hover").textContent=Brief.fullName(card,show)+(ref?"  ·  点选":"  ·  "+focusCount+" 个图元");
  }else $("hover").textContent="点图选对象，滚轮缩放，放大后可拖动";
 }
 const viewer=createViewer($("sheet"),$("stage"),data.shapes,
   ref=>switchMode("object",ref),hint,z=>{
    $("ratio").textContent=Math.round(z*100)+"%";
    $("less").disabled=z<=1;
    $("more").disabled=z>=10;
   });
 for(const [name,keys] of groups){
  const section=add("section",$("navList"));
  add("h2",section,name);
  const options=add("optgroup",$("jump"));options.label=name;
  for(const key of keys){
   const c=cards.get(key);
   const button=add("button",section);
   if(c.targets)add("span",button,displayId(c));
   else{
    const icon=document.createElementNS("http://www.w3.org/2000/svg","svg");
    icon.setAttribute("class","ico");icon.setAttribute("aria-hidden","true");
    const use=document.createElementNS(icon.namespaceURI,"use");
    use.setAttribute("href","#doc-i");icon.append(use);button.append(icon);
   }
   button.append(document.createTextNode(c.title));
   button.addEventListener("click",()=>activate(key,true));
   buttons.set(key,button);
   const opt=add("option",options,(c.targets?key+"　":"")+c.title);opt.value=key;
  }
 }
 $("version").textContent=data.version;
 $("jump").onchange=e=>activate(e.target.value,true);
 $("help").onclick=()=>$("guide").showModal();
 for(const close of document.querySelectorAll("[data-close]"))close.onclick=()=>close.closest("dialog").close();
 function setPickList(){
  const menu=$("target");menu.replaceChildren();
  for(const [label,match] of [["图纸",id=>!id.includes("/")],["图例项",id=>id.startsWith("legend/")],["图层",id=>id.startsWith("layers/")]]){
   const keys=Object.keys(card.targets).filter(match);
   if(!keys.length)continue;
   const group=add("optgroup",menu);group.label=label;
   for(const id of keys){
    const opt=add("option",group,Brief.fullName(card,id)+(id.includes("/")?"  ·  "+Brief.code(id):""));
    opt.value=id;
   }
  }
  menu.value=state.id;
 }
 function plain(t){return t.replace(/\[([^\]]+)\]\(https:\/\/[^)]+\)/g,"$1").replaceAll("`","").replaceAll("**","").trim();}
 function readDoc(){
  const a=$("reader");
  a.replaceChildren();
  const lines=card.md.trim().split("\n");
  let table=null,raw=false,pre=null;
  for(const line of lines){
   if(line.startsWith("```")){raw=!raw;if(raw)pre=add("pre",a);continue;}
   if(raw){pre.append(document.createTextNode(line+"\n"));continue;}
   if(line.startsWith("|")){
    if(line.startsWith("| ---"))continue;
    const heading=!table;
    if(heading){table=add("table",a);}
    const row=add("tr",table);
    for(const col of line.slice(1,-1).split("|"))add(heading?"th":"td",row,plain(col));
    continue;
   }
   table=null;
   if(!line.trim())continue;
   if(line.startsWith("#"))add("h3",a,plain(line.replace(/^#+\s*/,"")));
   else add("p",a,plain(line.replace(/^-\s/,"• ")));
  }
  a.scrollTop=0;
 }
 function activate(id,changeHash=false){
  if(!cards.has(id))return;
  card=cards.get(id);
  if(!settings.has(id))settings.set(id,{id:card.targets?"frame":"",mode:"card"});
  state=settings.get(id);
  if(changeHash&&location.hash!=="#"+id)history.replaceState(null,"","#"+id);
  $("jump").value=id;
  for(const [code,b] of buttons)pressed(b,code===id);
  $("title").textContent=card.title;
  $("code").textContent=displayId(card);
  $("stats").textContent=card.targets?Object.keys(card.targets).length+" 个对象　 /　 "+Object.keys(card.rules).length+" 项核对":"离线说明　 /　 仅含文字";
  for(const key of ["tools","stage","foot","modes"])$(key).hidden=!card.targets;
  $("canvasPanel").classList.toggle("doc",!card.targets);
  $("reader").hidden=!!card.targets;
  if(card.targets){setPickList();viewer.load(card);}
  else readDoc();
  update();
 }
 function switchMode(mode,id){
  if(!card.targets)return;
  if(id&&Object.hasOwn(card.targets,id))state.id=id;
  state.mode=mode;
  update();
 }
 for(const b of modes)b.onclick=()=>switchMode(b.dataset.mode);
 $("target").onchange=e=>{switchMode("object",e.target.value);viewer.reset();};
 function draft(){
  const k=currentKey();
  if(!drafts.has(k))drafts.set(k,{note:"",fields:new Set()});
  return drafts.get(k);
 }
 function makeChips(){
  const box=$("chips"),selected=draft().fields;
  box.replaceChildren();
  for(const f of Brief.fields(card,state.id)){
   const b=add("button",box,Brief.names[f]);b.dataset.field=f;b.title=f+" · "+Brief.explain(card,state.id,f);
   pressed(b,selected.has(f));
   b.onclick=()=>{
    if(!selected.delete(f))selected.add(f);
    pressed(b,selected.has(f));refresh();
   };
  }
 }
 function relation(){
  const rows=Brief.relations(card,state.id,draft().fields);
  const shared=rows.some(x=>card.bindings.some(m=>m.layer===x.layer&&m.legend!==x.legend));
  const a=$("relation");
  a.classList.toggle("shared",shared);
  if(!rows.length){a.textContent=state.id.startsWith("legend/")&&!Brief.relations(card,state.id).length?"此页未见可联动主图层，请另核同组其他页。":"";return;}
  const legend=Brief.kind(state.id)==="legend";
  const names=rows.map(x=>card.targets[legend?"layers/"+x.layer:"legend/"+x.legend].name);
  a.textContent=(legend?"本例可影响":"本例可能受图例")+"「"+names.join("、")+"」"+(legend?"。":"接管。")+
   (shared?"有多个图例共用同一主图层。":"")+"先核对原联动。";
 }
 function refresh(){
  generation++;
  const d=draft();
  if(isObject()){
   relation();
   $("clear").disabled=!d.fields.size;
   $("restriction").textContent=d.fields.size?"仅允许调整已选的 "+d.fields.size+" 个字段。":"未勾选时列出可选字段，按要求修改。";
  }
  $("length").textContent=note.value.length+" / 480";
  content=Brief.compose(data,card,state.mode,state.id,d.fields,d.note);
  $("copy").disabled=!content;
  $("copy").querySelector("span").textContent=state.mode==="object"?"复制对象说明":state.mode==="rules"?"复制核对依据":"复制说明";
  tip("约 "+content.trim().length.toLocaleString("zh-CN")+" 字符 · 仅复制文字，不发送图纸");
 }
 function update(){
  const object=isObject();
  for(const b of modes)pressed(b,b.dataset.mode===state.mode);
  $("objectPanel").hidden=!object;
  document.querySelector(".side").classList.toggle("one",object);
  $("cardHint").hidden=object;
  $("scope").hidden=object;
  $("scope").textContent=card.scope;
  $("resetNote").textContent=object?"单项":"";
  if(card.targets){
   focusCount=viewer.pick(object?state.id:"");
   $("locate").disabled=!object||!focusCount;
   hint("");
  }
  if(object){
   $("target").value=state.id;
   $("targetKey").textContent=Brief.kind(state.id)+"   /   "+Brief.targetPath(state.id);
   makeChips();
  }else{
   const box=$("cardHint");box.replaceChildren();
   const rules=state.mode==="rules";
   add("b",box,rules?"只给核查依据":card.targets?"需要改一个对象？":"完整文字说明");
   box.append(document.createTextNode(rules?"只附适用范围、核对内容和来源链接，不附样式示例。":
    card.targets?"直接点选图上的线、文字、图例或图框。也可以在「改一个对象」中从列表选择。":"左侧或上方为简化阅读版。原文保留资料键、来源链接和完整示例。"));
  }
  note.value=draft().note;
  note.placeholder=object?"写下具体要求，未指定的字段保持原样。":state.mode==="rules"?"例如，请列出需要核实的图签要求。":
   card.code==="register"?"例如，列出基建期要核的图件和更新证据。":card.code==="review"?"例如，解释这组笔样为什么会同组。":"例如，只调整一处标注，其他图元保持原样。";
  refresh();document.querySelector(".editor").scrollTop=0;
 }
 $("clear").onclick=()=>{draft().fields.clear();makeChips();refresh();};
 note.oninput=()=>{draft().note=note.value;refresh();};
 $("more").onclick=()=>viewer.zoom(1.5);$("less").onclick=()=>viewer.zoom(1/1.5);
 $("ratio").onclick=$("fit").onclick=()=>viewer.reset();
 $("locate").onclick=()=>viewer.fit();
 function color(value){
  mono=value;viewer.shade(mono);
  pressed($("gray"),mono);pressed($("color"),!mono);
 }
 $("gray").onclick=()=>color(true);$("color").onclick=()=>color(false);
 const preview=$("textDialog");
 function showText(message,select=false){
  $("output").value=content;
  $("notice").textContent=message;
  if(!preview.open)preview.showModal();
  if(select){$("output").focus();$("output").select();}
 }
 $("preview").onclick=()=>showText("请检查你的要求。仅复制下方文字，不会自动发送。");
 async function copy(){
  const mark=generation,payload=content;
  try{
   await navigator.clipboard.writeText(payload);
   if(mark!==generation)return;
   if(preview.open)$("notice").textContent="已复制，可粘贴给 AI。";
   tip("已复制 "+payload.trim().length.toLocaleString("zh-CN")+" 个字符，可粘贴给 AI。",true);
  }catch{
   if(mark===generation)showText("浏览器未允许写入剪贴板。文字已选中，请按 Ctrl+C 或长按复制。",true);
  }
 }
 $("copy").onclick=$("copyAgain").onclick=copy;
 function save(){
  const name="制图说明-"+card.code+"-"+(isObject()?state.id.replace("/","-"):state.mode)+".md";
  const a=document.createElement("a");
  const url=URL.createObjectURL(new Blob([content],{type:"text/markdown;charset=utf-8"}));
  a.download=name;a.href=url;document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),5000);
  const msg="已请求保存 "+name;
  tip(msg,true);if(preview.open)$("notice").textContent=msg;
 }
 $("save").onclick=$("saveAgain").onclick=save;
 function route(){
  const id=location.hash.slice(1);
  if(preview.open)preview.close();
  activate(cards.has(id)?id:"UG-04");
 }
 window.addEventListener("hashchange",route);
 route();
})();