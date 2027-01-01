"use strict";
const assert=require("node:assert/strict");
const {chromium}=require("playwright");
const fs=require("node:fs"),path=require("node:path");
const {pathToFileURL}=require("node:url");
const Brief=require("./brief.js");

async function main(){
 const file=path.resolve(process.argv[2]);
 const out=fs.mkdtempSync(path.join(path.dirname(file),"preview-"));
 console.log(path.basename(out));
 const url=pathToFileURL(file).href;
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME,args:[
  "--no-first-run","--disable-background-networking","--disable-default-apps","--disable-component-update",
  "--host-resolver-rules=MAP * ~NOTFOUND","--disable-gpu"]});
 try{
  const ctx=await browser.newContext({offline:true,serviceWorkers:"block",acceptDownloads:true,locale:"zh-CN"});
  await ctx.addInitScript(()=>{
   window.copies=[];
   Object.defineProperty(navigator,"clipboard",{value:{
    writeText:async value=>{
     if(window.refuse)throw Error("mock clipboard");
     window.copies.push(value);
    },
    readText:async()=>{throw Error("Unexpected read");}
   }});
  });
  const p=await ctx.newPage(),errors=[],external=[];
  const info={hash:0,layouts:0,picks:0,compared:0,colors:0,reloaded:0};
  p.on("pageerror",e=>errors.push(e.message));
  p.on("console",e=>{if(e.type()==="error")errors.push(e.text().slice(0,175));});
  p.on("request",req=>{if(req.url().split("#")[0]!==url)external.push(req.url().slice(0,90));});
  p.setDefaultTimeout(5500);
  const el=s=>p.locator(s);
  const click=s=>el(s).click();
  const pick=async id=>el("#target").selectOption(id);
  const step=()=>p.evaluate(()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok()))));
  const shot=async n=>{await step();await p.screenshot({path:path.join(out,n+".png"),fullPage:true});};
  const size=async(w,h)=>{await p.setViewportSize({width:w,height:h});await step();};
  await p.setViewportSize({width:1440,height:900});
  await p.goto(url+"#UG-04");await step();
  assert.deepEqual(errors,[]);
  const data=await p.evaluate(()=>JSON.parse(document.querySelector("#data").textContent));
  assert.equal(data.cards.length,12);
  const selected=()=>el("#target").inputValue();
  const choose=async name=>{
   await p.evaluate(code=>{
    const box=document.getElementById("jump");box.value=code;
    box.dispatchEvent(new Event("change",{bubbles:true}));
   },name);
   await step();
   assert.equal(await el("#code").textContent(),name==="register"?"清单":name==="review"?"核对":name);
  };
  // Use real pointer hits on painted paths and captions. Nothing touches a desktop window.
  async function hit(key){
   const pt=await p.evaluate(ref=>{
    const boxes=[...document.querySelectorAll("#sheet [data-ref]")].filter(x=>x.dataset.ref===ref);
    for(const item of boxes.reverse()){
     const b=item.getBoundingClientRect();
     for(const x of [.5,.2,.8,.01,.99])for(const y of [.5,.2,.8,.01,.99]){
      const a=Math.round(b.x+b.width*x),c=Math.round(b.y+b.height*y);
      const top=document.elementFromPoint(a,c);
      if(top?.dataset?.ref===ref)return [a,c];
     }
    }
    return null;
   },key);
   if(!pt)return false;
   await p.mouse.click(...pt);
   assert.equal(await selected(),key);
   info.picks++;
   return true;
  }
  const measure=async (allowScroll=false)=>{
   const fail=await p.evaluate(allowScroll=>{
    const issues=[];
    if(document.body.scrollWidth>innerWidth+1)issues.push("body");
    for(const n of document.querySelectorAll("button,label,.row,.tools,.actions,#targetKey,#relation,#chips,.toolbar,.mobile-title,.foot,article")){
     if(!n.clientWidth||n.closest("[hidden]")||getComputedStyle(n).clipPath==="inset(50%)")continue;
     if(n.scrollWidth>n.clientWidth+2)issues.push([n.id||n.className||n.textContent.slice(0,19),n.scrollWidth,n.clientWidth]);
    }
    const text=document.getElementById("note"),scroller=document.querySelector(".editor");
    if(innerWidth>860&&!allowScroll&&text.getBoundingClientRect().bottom>scroller.getBoundingClientRect().bottom+1)
     issues.push(["note",innerWidth,innerHeight,Math.round(text.getBoundingClientRect().bottom-scroller.getBoundingClientRect().bottom)]);
    if(!document.getElementById("stage").hidden){
     const svg=document.querySelector("#sheet").getBoundingClientRect(), stage=document.querySelector("#stage").getBoundingClientRect();
     if(Math.abs(svg.width/svg.height-420/297)>.002||svg.width<242||svg.height>stage.height+1||svg.width>stage.width+1)issues.push("paper");
    }
    return issues;
   },allowScroll);
   assert.deepEqual(fail,[]);
   info.layouts++;
  };
  await measure();await shot("wind");
  await click("#help");assert.ok(await el("#guide").isVisible());
  await p.keyboard.press("Escape");
  assert.ok(await hit("legend/VENT_DOOR"));
  await click("[data-field=color]");
  const note="风门图例的线色改为 #4c2474，主图必须保持原样。";
  await el("#note").fill(note);
  await click("#locate");assert.notEqual(await el("#ratio").textContent(),"100%");
  await shot("target");
  await click("#preview");const fromDrawing=await el("#output").inputValue();
  assert.ok(fromDrawing.includes(note)&&fromDrawing.includes("VENT_ANCHOR"));
  assert.ok(!fromDrawing.includes("风量为"));
  await click("#copyAgain");
  assert.equal(await p.evaluate(()=>window.copies.at(-1)),fromDrawing);
  await p.keyboard.press("Escape");
  await pick("layers/VENT_DOOR");
  assert.equal(await el("#note").inputValue(),"");
  await pick("legend/VENT_DOOR");
  assert.equal(await el("#note").inputValue(),note);
  await click("#copy");
  assert.equal(await p.evaluate(()=>window.copies.at(-1)),fromDrawing);
  const [dl]=await Promise.all([p.waitForEvent("download"),click("#save")]);
  assert.equal(dl.suggestedFilename(),"制图说明-UG-04-legend-VENT_DOOR.md");
  assert.equal(fs.readFileSync(await dl.path(),"utf8"),fromDrawing);
  await click("#clear");
  await click("[data-field=label]");
  await click("#copy");
  assert.ok(!(await p.evaluate(()=>window.copies.at(-1))).includes("VENT_ANCHOR"));
  await p.evaluate(()=>{window.refuse=true;});
  await click("#copy");
  assert.equal(await el("#output").evaluate(e=>e.selectionEnd-e.selectionStart===e.value.length),true);
  await p.keyboard.press("Escape");await p.evaluate(()=>{window.refuse=false;});
  await click("#clear");await click("[data-field=color]");
  await click("[data-mode=rules]");assert.equal(await el("#note").inputValue(),"");
  await click("#copy");assert.ok(!(await p.evaluate(()=>window.copies.at(-1))).includes("preset/1"));
  await click("[data-mode=object]");
  await click("#more");const r=await el("#sheet").boundingBox();
  const c=await el("#sheet").getAttribute("viewBox");
  await p.mouse.move(r.x+r.width*.5,r.y+r.height*.5);
  await p.mouse.down();await p.mouse.move(r.x+r.width*.6,r.y+r.height*.65,{steps:5});await p.mouse.up();
  assert.notEqual(c,await el("#sheet").getAttribute("viewBox"));
  assert.equal(await selected(),"legend/VENT_DOOR");await click("#fit");
  const widths=[[320,600],[375,780],[412,915],[568,650],[768,1024],[860,780],
                [861,690],[960,720],[1024,768],[1130,820],[1131,725],[1280,720],
                [1366,768],[1440,900],[1536,864],[1920,1080]];
  for(const [w,h] of widths){
   await size(w,h);await measure();
   if(w===375||w===1280)await shot("w"+w);
  }


  // Reply checks stay on the current synthetic card. No clipboard reads or network.
  const reply=async text=>{await el("#incoming").fill(text);await step();};
  const result=()=>el("#verdict").getAttribute("data-state");
  const proposal=(key,fields)=>JSON.stringify({schema:"mining-cad-preset/1",scope:"legend",
    name:"测试笔样",data:{items:{[key]:fields}}},null,2);
  const good=proposal("VENT_DOOR",{color:"#4c2474"});
  const wide=proposal("VENT_DOOR",{color:"#4c2474",width:70,sync:true});
  const visible=async()=>{
   const extra=await p.evaluate(()=>{
    const nodes=document.querySelectorAll("#answer,#answer .dialog-content,#answer .dialog-bottom,#verdict,#answer .answer-context,#copyReply");
    return [...nodes].filter(n=>n.scrollWidth>n.clientWidth+2).map(n=>n.id||n.className);
   });
   assert.deepEqual(extra,[]);
   assert.equal(await el("#answer").isVisible(),true);
   info.replyLayouts++;
  };
  info.replyLayouts=0;
  await size(1440,900);
  await click("#reviewReply");
  assert.ok(await el("#copyReply").isDisabled());
  await reply(wide);
  assert.equal(await result(),"error");
  assert.match(await el("#verdict").innerText(),/线宽.*同步主图/);
  await shot("excess");await click("#copyReply");
  const revise=await p.evaluate(()=>window.copies.at(-1));
  assert.ok(revise.includes("data.items.VENT_DOOR")&&revise.includes("多了")&&!revise.includes("#4c2474")&&!revise.includes("测试笔样"));
  await reply(good);assert.equal(await result(),"ok");
  assert.match(await el("#verdict").innerText(),/VENT_ANCHOR/);
  assert.match(await el("#verdict").innerText(),/沿用原设置/);
  await click("#copyReply");assert.equal(await p.evaluate(()=>window.copies.at(-1)),JSON.stringify(JSON.parse(good)));
  await shot("scope");
  for(const [w,h] of widths){
   await size(w,h);await visible();
   if(w===320){
    await click("#seeVerdict");await step();
    const box=await el("#verdict").boundingBox();assert.ok(box.y>42&&box.y<h/2);
    await shot("reply320");
   }
   await reply(wide);await visible();
   await reply(good);
  }
  await size(1440,900);
  await p.keyboard.press("Escape");await pick("layers/VENT_DOOR");
  await click("#reviewReply");
  assert.equal(await el("#incoming").inputValue(),"");
  assert.ok(await el("#copyReply").isDisabled());
  await p.keyboard.press("Escape");await pick("legend/VENT_DOOR");
  await click("[data-field=color]");await click("#reviewReply");
  assert.equal(await el("#incoming").inputValue(),good);
  assert.equal(await result(),"available");
  await p.evaluate(()=>{window.refuse=true;});
  await click("#copyReply");
  assert.ok(await el("#outText").evaluate(e=>e.value.length>1&&e.selectionEnd-e.selectionStart===e.value.length));
  await p.evaluate(()=>{window.refuse=false;});
  await click("#clearReply");assert.ok(await el("#copyReply").isDisabled());
  await reply('<div class="bad-ingress">excess</div>');
  assert.equal(await result(),"error");
  assert.equal(await el(".bad-ingress").count(),0);
  await p.keyboard.press("Escape");
  await click("[data-mode=rules]");
  assert.equal(await el("#reviewReply").isVisible(),false);
  await choose("OP-01");await click("[data-mode=object]");await pick("legend/PIT_RIM");
  for(const k of ["color","width","sync"])await click("[data-field="+k+"]");
  await el("#note").fill("把采场境界改成深蓝色 #154776 和 0.70 mm。图例与主图一起变。");
  await click("#reviewReply");
  const pit=proposal("PIT_RIM",{color:"#154776",width:70,sync:true}).replace("测试笔样","OP-01 采场境界深蓝样式");
  await reply(pit);assert.equal(await result(),"ok");
  assert.match(await el("#verdict").innerText(),/0.70 mm/);
  assert.match(await el("#verdict").innerText(),/开启同步/);
  await shot("pit-reply");await click("#copyReply");
  assert.equal(await p.evaluate(()=>window.copies.at(-1)),JSON.stringify(JSON.parse(pit)));
  await p.goto(url+"#UG-03");await step();
  assert.ok(!await el("#answer").isVisible());
  await choose("UG-04");

  await size(1440,900);await p.reload();await step();info.reloaded++;
  assert.equal(await el("#note").inputValue(),"");
  for(const card of data.cards){
   await choose(card.code);await measure();
   await click("#copy");assert.equal(await p.evaluate(()=>window.copies.at(-1)),card.md);
   if(!card.targets){await size(320,600);await measure();await size(1440,900);continue;}
   await click("#gray");
   const diff=await p.evaluate(ops=>{
    const drawn=[...document.getElementById("sheet").children[2].children];
    return ops.filter((o,i)=>{
     const n=drawn[i],c=o.gray??o.color??"none",f=o.grayFill??o.fill??"none";
     return !n||(o.type==="text"?n.getAttribute("fill")!==c:
            n.getAttribute("stroke")!==c||n.getAttribute("fill")!==f);
    }).length;
   },card.ops);
   assert.equal(diff,0);info.colors+=card.ops.length;
   await click("#color");await click("[data-mode=object]");
   const results=await p.evaluate(async()=>{
    const by=id=>document.getElementById(id),target=by("target"),out=[];
    for(const opt of target.options){
     target.value=opt.value;target.dispatchEvent(new Event("change",{bubbles:true}));
     if(by("locate").disabled)throw Error("Missing graphic "+opt.value);
     by("copy").click();await Promise.resolve();
     out.push([opt.value,window.copies.at(-1)]);
    }
    return out;
   });
   assert.equal(results.length,Object.keys(card.targets).length);
   for(const [id,v] of results){
    assert.equal(v,Brief.compose(data,card,"object",id,[],""));info.compared++;
   }
   await click("[data-mode=card]");
   let ok=false;
   for(const id of Object.keys(card.targets).filter(k=>k.startsWith("layers/"))){
    if(await hit(id)){ok=true;break;}
   }
   assert.ok(ok);
   if(card.code==="RD-02"||card.code==="UG-03"){
    await pick(card.code==="UG-03"?"layers/SECTION_POINT":"layers/DESIGN_LINE");
    await click("[data-field=color]");
    await shot(card.code);
   }
  }
  for(const code of ["UG-03","RD-03","REPORT","register","unknown"]){
   await p.goto(url+"#"+code);await step();
   const expected=code==="unknown"?"UG-04":code;
   assert.equal(await el("#jump").inputValue(),expected);info.hash++;
  }
  assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  assert.equal(info.compared,265);assert.equal(info.colors,1764);console.log(JSON.stringify(info));
 }finally{await browser.close();}
}
main().catch(e=>{console.error(e.stack.slice(0,720));process.exitCode=1;});
