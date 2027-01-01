"use strict";
const fs=require("node:fs"),path=require("node:path");
const {pathToFileURL}=require("node:url");
const assert=require("node:assert/strict"),{chromium}=require("playwright");
const root=path.resolve(process.argv[2]);
const read=k=>fs.readFileSync(path.join(root,k));
const index=JSON.parse(read("index.json"));
const url=pathToFileURL(path.join(root,index.home)).href;
const sizes=[[320,568],[360,660],[390,844],[500,680],[690,850],[691,820],[768,1024],
 [938,730],[976,768],[977,768],[1024,768],[1100,820],[1130,680],[1280,720],[1440,900],[1920,1080]];
async function main(){
 const out=fs.mkdtempSync(path.join(path.dirname(root),"shots-"));
 console.log(path.basename(out));
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME,args:[
  "--no-first-run","--disable-background-networking","--disable-default-apps","--disable-component-update",
  "--host-resolver-rules=MAP * ~NOTFOUND","--disable-gpu"]});
 try{
  const ctx=await browser.newContext({serviceWorkers:"block",offline:true,acceptDownloads:true,locale:"zh-CN"});
  const p=await ctx.newPage(),errors=[];
  p.setDefaultTimeout(5500);
  p.on("pageerror",e=>errors.push(e.message));
  p.on("request",r=>{if(!r.url().startsWith(pathToFileURL(root+path.sep).href))errors.push(r.url().slice(0,60));});
  p.on("console",e=>{if(e.type()==="error")errors.push(e.text().slice(0,155));});
  await p.goto(url);
  const refs=await p.locator("a").evaluateAll(list=>list.map(a=>a.getAttribute("href")));
  assert.equal(refs.length,40);
  for(const ref of refs){
   const file=path.resolve(root,ref.split("#")[0]);
   assert.ok(file.startsWith(root+path.sep)&&fs.statSync(file).isFile());
  }
  for(const [width,height] of sizes){
   await p.setViewportSize({width,height});
   const fail=await p.evaluate(async()=>{
    await document.fonts.ready;
    const bad=[];
    if(document.documentElement.scrollWidth>innerWidth)bad.push("body");
    for(const n of document.querySelectorAll("article,nav,main,.grid,.col,.row,.links,.line,.tools,a,strong,small")){
     if(n.clientWidth&&n.scrollWidth>n.clientWidth+1)bad.push(n.className+" "+n.innerText.slice(0,22));
    }
    return bad;
   });
   assert.deepEqual(fail,[],String(width)+JSON.stringify(fail));
   if([320,691,977,1280,1440].includes(width))
    await p.screenshot({path:path.join(out,"start"+width+".png"),fullPage:true});
  }
  let clicks=0,texts=0;
  async function open(href){
   await p.locator('a[href="'+href+'"]').first().click();
   clicks++;
  }
  const back=async()=>{
   await p.goBack();
   await p.waitForURL(url);
   await p.locator("h1").waitFor();
  };
  await p.setViewportSize({width:1280,height:800});
  for(const [code,row] of Object.entries(index.sheets)){
   const panel=p.locator(".row").filter({hasText:code});
   assert.equal(await panel.count(),1);
   await panel.locator("a").first().click();clicks++;
   await p.waitForFunction(k=>document.querySelector("#jump")?.value===k,code);
   await p.locator("#sheet").waitFor();
   await back();
   await open(row.lookup);
   await p.waitForFunction(k=>document.querySelector("#code")?.textContent.startsWith(k+"　/"),code);
   assert.equal(await p.locator("#name").textContent(),row.label);
   await back();
   await open(row.card);
   await p.waitForURL(pathToFileURL(path.join(root,row.card)).href);
   assert.equal(await p.evaluate(()=>document.characterSet),"UTF-8");
   assert.equal((await p.locator("body").innerText()).trim(),read(row.card).toString("utf8").trim());
   texts++;await back();
  }
  await open("reference/register/offline.html");
  assert.equal(await p.locator("h1").textContent(),"现状图清单");
  await back();
  await p.setViewportSize({width:320,height:640});
  await open("给AI的制图说明.html#UG-04");
  assert.equal(await p.locator("#jump").inputValue(),"UG-04");
  await back();
  await open("制图标准速查.html");
  await p.waitForFunction(()=>document.querySelector("#code")?.textContent.startsWith("RD-02"));
  await back();
  for(const a of await p.locator(".intro .links a,.end a").all()){
   const href=await a.getAttribute("href");
   await a.click();clicks++;
   await p.waitForURL(pathToFileURL(path.join(root,href)).href);
   await back();
  }
  assert.deepEqual(errors,[]);
  assert.equal(clicks,40);
  console.log({sizes:sizes.length,clicks,texts});
 }finally{await browser.close();}
}
main().catch(e=>{console.error(e.stack.slice(0,600));process.exitCode=1;});
