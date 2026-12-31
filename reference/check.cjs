'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright'),{pathToFileURL}=require('node:url');
const d=path.resolve(process.argv[2]||path.join(__dirname,'../dist/drawing-reference'));
const out=fs.mkdtempSync(path.join(path.dirname(d),'reference-test-'));console.log(out);
const url=pathToFileURL(path.join(d,'制图标准速查.html')).href;
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME,args:['--no-first-run','--disable-background-networking','--disable-default-apps','--disable-component-update','--host-resolver-rules=MAP * ~NOTFOUND','--disable-gpu']});
 try{
  const ctx=await browser.newContext({offline:true,serviceWorkers:'block',locale:'zh-CN',acceptDownloads:true}),p=await ctx.newPage(),errors=[];
  p.setDefaultTimeout(4700);
  p.on('request',r=>{if(!/^(file:|blob:|data:)/.test(r.url()))errors.push('external request')});
  p.on('pageerror',e=>errors.push(e.message));
  p.on('console',e=>{if(e.type()==='error')errors.push(e.text().slice(0,190))});
  async function shot(name){await p.screenshot({path:path.join(out,name+'.png'),animations:'disabled',fullPage:false})}

  const read=part=>JSON.parse(fs.readFileSync(path.join(d,part),'utf8'));
  const manifest=read('manifest.json');
  const pack={by_sheet:{},index:read('cad_standards.json'),checks:{}};
  for(const [id,row] of Object.entries(manifest.sheets)){
    pack.by_sheet[id]=read(row.rules);
    pack.checks[id]=read(row.synthetic_check);
  }
  assert.equal(Object.keys(pack.by_sheet).length,10);
  const keys=['ALL',...Object.keys(pack.by_sheet)];
  let checked=0,refs=0,clicks=0;
  await p.goto(url);await p.waitForSelector('#feed article');assert.equal(await p.locator('#picker').inputValue(),'RD-02');
  for(let w of [1440,1024,760,420,320]){
    await p.setViewportSize({width:w,height:w<800?812:960});
    for(let k of keys){
      if(w>760)await p.locator('[data-key="'+k+'"]').click();
      else await p.selectOption('#picker',k);
      await p.waitForFunction(k=>document.querySelector('#picker').value===k&&document.querySelector('#code').textContent.startsWith(k),k);
      const d=pack.by_sheet[k];
      for(const part of ['rules','sources','fields','lab','ai']){
        await p.locator('[data-mode="'+part+'"]').click();checked++;
        let v=await p.evaluate(()=>({overflow:document.documentElement.scrollWidth-innerWidth,items:document.querySelectorAll('#feed article').length,links:[...document.querySelectorAll('a')].map(x=>x.href),row:document.querySelector('#summary').textContent,bad:[...document.querySelectorAll('.field,.refs,.intro,.controls,.line,.actions,.bar')].filter(x=>x.scrollWidth>x.clientWidth+1).map(x=>x.className)}));
        assert.ok(v.overflow<=1&&!v.bad.length&&v.items>0,JSON.stringify([k,w,part,v.overflow,v.bad.slice(0,3),v.row]));
        if(part==='rules')assert.equal(v.items,d?d.rules.length:pack.index.rules.length);
        if(part==='sources'){
          assert.equal(v.items,Object.keys((d||pack.index).sources).length);assert.ok(v.links.every(x=>/^https:\/\//.test(x)));refs+=v.links.length;
        }
        if(part==='lab'&&d){
          const editable=p.locator('.l-fields [type=checkbox]:enabled').first();
          await editable.check();
          const value=JSON.parse(await p.locator('.l-result textarea').inputValue());
          assert.equal(value.schema,'mining-cad-preset/1');
          assert.equal(await p.locator('.l-swatch svg').count(),2);
          if(['UG-03','RD-02'].includes(k)&&w>=1024)await shot('style-'+k+'-'+w)
          await p.getByText('重置当前对象').click();
        }
        if(part==='ai'){
          const raw=await p.locator('textarea').nth(1).inputValue();
          const choice=JSON.parse(raw);if(d)assert.deepEqual(choice,d);else assert.deepEqual(choice.by_sheet,pack.by_sheet)
        }
        if([1440,320].includes(w)&&['RD-02','UG-04'].includes(k)&&['rules','ai'].includes(part)){
          await p.evaluate(()=>scrollTo(0,0));await shot(k+'-'+part+'-'+w)
        }
      }
    }
    await p.locator('[data-mode=rules]').click();
    await p.fill('#filter','不存在的测试项');assert.equal(await p.locator('#feed article').count(),0);
    await p.locator('#clear').click();await p.locator('.line button').first().click();assert.equal(await p.locator('#feed article').count(),1);
    await p.locator('#clear').click();await p.locator('#handoff').click();
    const data=await p.locator('textarea').nth(1).inputValue();
    const download=p.waitForEvent('download');await p.locator('article').nth(1).getByText('保存到本机').click();
    const file=await download;assert.equal(fs.readFileSync(await file.path(),'utf8'),data+'\n');clicks++;
  }
  await p.goto(url+'#UG-04');await p.waitForFunction(()=>document.getElementById('code').textContent.startsWith('UG-04'));
  await p.locator('[data-mode=rules]').click();await p.fill('#filter','7.4');assert.ok((await p.locator('#feed').innerText()).includes('全矿通风图更新'));
  const proposals=[],b=p.locator('.lab-card');
  await p.setViewportSize({width:1440,height:960});
  for(const code of keys.slice(1)){
   await p.locator('[data-key="'+code+'"]').click();
   await p.locator('[data-mode=lab]').click();
   await p.getByText('用自己的核对表').click();
   const box=p.getByLabel('本页核对表 JSON');
   await box.fill('{"schema":"mining-cad-check/1","sheet":"mismatch"}');
   await p.getByText('按本页字段配样式').click();
   assert.match(await p.getByRole('alert').innerText(),/请使用本版/);
   const source=structuredClone(pack.checks[code]);
   const extra='secret label <test> file:///secret';
   source.instructions=extra;source.facts[0].value=extra;source.label=extra;
   for(const x of Object.values(source.editable.layers))x.label=extra;
   await box.fill(JSON.stringify(source));
   await p.getByText('按本页字段配样式').click();
   await p.getByText('清除本页数据').waitFor();
   assert.ok(!(await b.textContent()).includes(extra));
   const rows=await p.evaluate(()=>{
    const result=[],q=s=>document.querySelector(s);
    for(const button of document.querySelectorAll('[data-scope]')){
     if(button.disabled)continue;
     button.click();
     const target=q('.l-select select');
     for(const opt of [...target.options]){
      target.value=opt.value;target.dispatchEvent(new Event('change'));
      const count=document.querySelectorAll('.l-value').length;
      if(!count)throw Error('no fields');
      for(const row of document.querySelectorAll('.l-value')){
       const select=row.querySelector('select');
       if(select){
        select.selectedIndex=select.options.length-1;
        select.dispatchEvent(new Event('change'));
       }else{
        const input=row.querySelector('[type=color]');
        input.value='#145677';input.dispatchEvent(new Event('input'));
       }
      }
      const raw=q('.l-result textarea').value,doc=JSON.parse(raw);
      const item=opt.value?(doc.scope==='layers'?doc.data[opt.value]:doc.data.items[opt.value]):doc.data;
      if(Object.keys(item).length!==count||raw.includes('secret label')||raw.includes('secret'))throw Error('bad output');
      result.push(doc);
      [...document.querySelectorAll('.l-bottom button')].find(x=>x.textContent==='重置当前对象').click();
     }
    }
    return result;
   });
   proposals.push(...rows.map(preset=>({sheet:code,preset})));
   await p.getByText('清除本页数据',{exact:true}).click();
   assert.equal(await p.locator('.l-result textarea').count(),0);
  }
  await p.locator('[data-key=UG-03]').click();
  await p.locator('[data-mode=lab]').click();
  await p.getByLabel('点形',{exact:true}).selectOption('square');
  await p.getByLabel('点大小',{exact:true}).selectOption('140');
  await p.getByLabel('线色',{exact:true}).fill('#7342b3');
  assert.match(await p.locator('.l-notes').innerText(),/填充色/);
  await p.getByLabel('填充色',{exact:true}).fill('#7342b3');
  const preset=JSON.parse(await p.getByLabel('可试用样式 JSON').inputValue());
  assert.deepEqual(preset.data,{SECTION_POINT:{color:'#7342b3',fill:'#7342b3',point:140,symbol:'square'}});
  await p.locator('.l-head').evaluate(x=>x.scrollIntoView({block:'start'}));await shot('ug-points');
  const got=p.waitForEvent('download');await p.getByText('保存 JSON').click();
  assert.deepEqual(JSON.parse(fs.readFileSync(await (await got).path(),'utf8')),preset);
  await p.locator('[data-key=RD-02]').click();
  await p.getByLabel('线宽',{exact:true}).selectOption('50');
  await p.getByLabel('线型',{exact:true}).selectOption('dash');
  await p.getByLabel('线色',{exact:true}).fill('#a6360f');
  await p.getByText('查相关依据',{exact:false}).click();
  await p.locator('.l-head').evaluate(x=>x.scrollIntoView({block:'start'}));await shot('rd-width');
  await p.getByRole('button',{name:'图框',exact:true}).click();
  await p.getByLabel('外框',{exact:true}).selectOption('double');await p.getByLabel('线色',{exact:true}).fill('#164262');
  await p.locator('.l-head').evaluate(x=>x.scrollIntoView({block:'start'}));await shot('rd-frame');
  await p.getByRole('button',{name:'图层',exact:true}).click();
  assert.equal(JSON.parse(await p.getByLabel('可试用样式 JSON').inputValue()).data.DESIGN_LINE.width,50);
  const readDoc=async()=>JSON.parse(await p.getByLabel('可试用样式 JSON').inputValue());
  const group=async name=>p.getByRole('button',{name,exact:true}).click();
  const field=async (name)=>p.getByLabel(name,{exact:true});
  await (await field('选择对象')).selectOption('EXISTING_GROUND');
  await (await field('线宽')).selectOption('35');
  assert.deepEqual(Object.keys((await readDoc()).data).sort(),['DESIGN_LINE','EXISTING_GROUND']);
  await p.locator('.l-head').evaluate(x=>x.scrollIntoView({block:'start'}));await shot('rd-multiple');
  await (await field('写入线宽')).uncheck();
  assert.equal(await (await field('线宽')).inputValue(),'18');
  assert.deepEqual(Object.keys((await readDoc()).data),['DESIGN_LINE']);
  await (await field('线宽')).selectOption('35');
  await p.locator('[data-key=UG-03]').click();
  assert.deepEqual(await readDoc(),preset);
  await p.locator('[data-key=RD-02]').click();
  const multi=await readDoc();
  assert.deepEqual(Object.keys(multi.data).sort(),['DESIGN_LINE','EXISTING_GROUND']);
  proposals.push({sheet:'RD-02',preset:multi});
  await group('图例');
  await (await field('选择对象')).selectOption('');
  await (await field('字形')).selectOption('bold');
  await (await field('选择对象')).selectOption('DESIGN_LINE');
  await (await field('线色')).fill('#aa0000');
  await (await field('主图同步')).selectOption('true');
  const combined=await readDoc();proposals.push({sheet:'RD-02',preset:combined});
  assert.deepEqual(combined.data,{weight:'bold',items:{DESIGN_LINE:{color:'#aa0000',sync:true}}});
  await group('清除本组勾选');await group('继续编辑');
  assert.deepEqual(await readDoc(),combined);
  await group('清除本组勾选');await group('确认清除');
  assert.equal(await p.locator('.l-result textarea').count(),0);
  await group('图层');assert.deepEqual(await readDoc(),multi);
  await group('用自己的核对表');
  const source=structuredClone(pack.checks['RD-02']),e=source.editable;
  e.layers.DESIGN_LINE.overrides={color:{scope:'all',keys:['DESIGN_LINE']}};
  e.layers.DESIGN_LINE.paper.color='#226699';
  e.layers.DESIGN_LINE.mixed={color:['#226699','#145454']};
  e.legend.items.DESIGN_LINE.style={sync:true,color:'#226699'};
  await p.getByLabel('本页核对表 JSON').fill(JSON.stringify(source));
  await group('按本页字段配样式');
  await group('继续编辑');
  assert.deepEqual(await readDoc(),multi);
  await group('按本页字段配样式');await group('确认清除');
  await (await field('线色')).fill('#e33810');
  assert.match(await p.locator('.l-notes').innerText(),/图例全部覆盖/);
  assert.equal(await p.locator('.l-swatch svg line').first().getAttribute('stroke'),'#226699');
  const row=p.locator('.l-value[data-field=color]');
  assert.match(await row.innerText(),/图面 #226699.*多种画法/);
  await p.locator('.l-head').evaluate(x=>x.scrollIntoView({block:'start'}));await shot('rd-override');
  await row.locator('.l-owner button').first().click();
  assert.equal(await p.locator('[data-scope=legend]').getAttribute('aria-pressed'),'true');
  assert.equal(await (await field('选择对象')).inputValue(),'DESIGN_LINE');
  await group('图框');assert.equal(await (await field('外框')).inputValue(),'');
  assert.equal(await (await field('写入外框')).isDisabled(),true);
  await (await field('外框')).selectOption('corner');
  await (await field('写入外框')).uncheck();
  assert.equal(await (await field('外框')).inputValue(),'');
  assert.equal(await (await field('线色色值')).getAttribute('placeholder'),'保持原色');
  await (await field('线色色值')).fill('#166a99');
  assert.equal((await readDoc()).data.color,'#166a99');
  await group('清除本页数据');await group('继续编辑');
  assert.equal((await readDoc()).data.color,'#166a99');
  await group('清除本页数据');await group('确认清除');
  assert.equal(await p.locator('.l-result textarea').count(),0);
  fs.writeFileSync(path.join(out,'proposals.json'),JSON.stringify(proposals));
  console.log('objects',proposals.length);
  assert.deepEqual(errors,[]);console.log('PASS',checked,refs,clicks);
  const kit=path.resolve(process.argv[3]||path.join(__dirname,'../dist/workbench-r12'));
  const py=path.join(kit,'skills','3dmine-control','runtime','python.exe');
  const confirm=[
   "import sys,json,pathlib", "p=pathlib.Path(sys.argv[1])",
   "sys.path[:0]=[str(p/'skills/mining-cad/scripts'),str(p/'skills/3dmine-control/scripts')]",
   "import cad_assess", "d=json.load(sys.stdin.buffer)",
   "compact=lambda v:json.dumps(v,ensure_ascii=False,separators=(',',':'))","count=0",
   "for row in d['requests']:",
   "    r=cad_assess.assess(compact(d['checks'][row['sheet']]),compact(row['preset']))",
   "    assert r['ok'] and r['applicable'],row",
   "    count+=len(r['changes'])", "print('Verified properties',count)"
  ].join('\n');
  const verified=require('node:child_process').execFileSync(py,['-I','-B','-X','utf8','-c',confirm,kit],{
   windowsHide:true,input:JSON.stringify({checks:pack.checks,requests:proposals})});
  console.log(verified.toString('utf8').trim());
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});