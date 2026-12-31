'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright'),{pathToFileURL}=require('node:url');
const d=path.resolve(process.argv[2]||path.join(__dirname,'../dist/drawing-reference'));
const out=fs.mkdtempSync(path.join(path.dirname(d),'reference-test-'));console.log(out);
const url=pathToFileURL(path.join(d,'制图标准速查.html')).href;
function checkPack(files){
 const {createHash}=require('node:crypto');
 assert.equal(files.size,71);
 const names=[...files.keys()].filter(x=>x!=='SHA256SUMS.txt').sort();
 const checksums=names.map(name=>createHash('sha256').update(files.get(name)).digest('hex')+'  '+name+'\n').join('');
 assert.equal(files.get('SHA256SUMS.txt').toString('utf8'),checksums);
 const read=part=>JSON.parse(files.get(part).toString('utf8'));
 const manifest=read('manifest.json');
 const pack={by_sheet:{},index:read('cad_standards.json'),checks:{},schemas:{}};
 assert.equal(manifest.workbench,'2.9.16-r14');
 assert.equal(manifest.version,pack.index.version);
 assert.equal(manifest.version,'2027.01.01.4');
 assert.equal(pack.index.rules.length,44);
 assert.equal(Object.keys(pack.index.sources).length,19);
 assert.equal(Object.keys(manifest.sheets).length,10);
 let count=0;
 for(const [id,row] of Object.entries(manifest.sheets)){
  const spec=pack.by_sheet[id]=read(row.rules);
  pack.checks[id]=read(row.synthetic_check);
  assert.equal(spec.sheet,id);assert.equal(pack.checks[id].sheet,id);
  const scopes=id==='UG-03'?['layers','frame']:['layers','frame','legend'];
  assert.deepEqual(Object.keys(row.schemas).sort(),[...scopes].sort());
  pack.schemas[id]={};
  for(const scope of scopes){
   const name=id+'-'+scope+'.schema.json';
   assert.equal(row.schemas[scope],'样式结构/'+name);
   const schema=pack.schemas[id][scope]=read(row.schemas[scope]);count++;
   assert.equal(schema.$schema,'https://json-schema.org/draft/2020-12/schema');
   assert.equal(schema.properties.scope.const,scope);
   assert.equal(schema.properties.schema.const,'mining-cad-preset/1');
  }
 }
 assert.equal(count,29);
 const requests=files.get(manifest.examples).toString('utf8').trimEnd().split('\n').map(line=>JSON.parse(line));
 assert.equal(requests.length,14);
 assert.equal(manifest.styles.length,4);
 for(const {request_line,preset} of manifest.styles){
  const request=requests[request_line-1];
  assert.equal(request.tool,'cad_style_assess');
  assert.deepEqual(JSON.parse(request.arguments.preset_json),read(preset));
 }
 pack.focus=requests[13];
 assert.deepEqual(pack.focus,{tool:'cad_standards',arguments:{sheet:'UG-03',schema_scope:'layers',object_key:'SECTION_POINT'}});
 assert.equal(names.filter(name=>name.startsWith('逐页影响/')).length,7);
 pack.impact=checkImpact(manifest.impact_example,read,pack.by_sheet);
 return pack;
}
function checkImpact(example,read,sheets){
 const columns=['drawing','legend','frame'],linked='EXISTING_GROUND',field='items.EXISTING_GROUND.color';
 assert.equal(example.synthetic,true);
 assert.deepEqual([example.sheet,example.scope,example.origin],['RD-02','legend',1]);
 assert.deepEqual(Object.keys(example.columns),columns);
 assert.equal(example.pages.length,2);
 function data(path,name){
  assert.equal(path,'逐页影响/'+name+'.json');
  return read(path);
 }
 const preset=data(example.preset,'图例-仅改地面线颜色');
 assert.equal(preset.schema,'mining-cad-preset/1');assert.equal(preset.scope,'legend');
 assert.deepEqual(preset.data,{items:{EXISTING_GROUND:{color:'#331122'}}});
 const impact=data(example.impact,'逐页影响'),schema=data(example.schema,'逐页影响.schema');
 assert.deepEqual(impact,{schema:'mining-cad-impact/1',sheet:'RD-02',page_family:'RD-02',scope:'legend',
  origin:1,total:2,family_count:2,columns,rows:[
   {number:1,color:[0,1,0],mono:[0,0,0]},{number:2,color:[2,1,0],mono:[0,0,0]}]});
 assert.equal(schema.$schema,'https://json-schema.org/draft/2020-12/schema');
 for(const [record,doc] of [[schema,impact],[schema.properties.rows.items,impact.rows[0]]]){
  assert.equal(record.additionalProperties,false);
  assert.deepEqual([...record.required].sort(),Object.keys(doc).sort());
  assert.deepEqual(Object.keys(record.properties).sort(),Object.keys(doc).sort());
 }
 const fields=schema.properties;
 assert.equal(fields.schema.const,impact.schema);
 assert.deepEqual([...fields.sheet.enum].sort(),Object.keys(sheets).sort());
 assert.deepEqual([...fields.scope.enum].sort(),['frame','layers','legend']);
 assert.deepEqual(fields.columns.const,columns);
 for(const key of ['color','mono']){
  const counts=fields.rows.items.properties[key];
  assert.deepEqual([counts.minItems,counts.maxItems],[3,3]);
  assert.deepEqual(counts.items,{type:'integer',minimum:0,maximum:10000000});
 }
 const pages=example.pages.map((item,index)=>{
  const n=index+1;
  assert.equal(item.number,n);
  const check=data(item.check,'第'+n+'页-核对'),assessment=data(item.assessment,'第'+n+'页-预估');
  assert.deepEqual(check.page,{number:n,total:2,family_count:2,scope:'family'});
  assert.equal(check.sheet,impact.sheet);assert.equal(check.page_family,impact.page_family);
  assert.equal(check.version,sheets['RD-02'].version);
  assert.deepEqual(check.rules,sheets['RD-02'].rules);
  assert.deepEqual(check.editable.legend.family_sync,[linked]);
  assert.equal(Object.hasOwn(check.editable.layers,linked),n===2);
  assert.equal(check.editable.legend.items[linked].fields.includes('sync'),n===2);
  assert.ok(assessment.ok&&assessment.applicable);
  assert.deepEqual(assessment.review_scope,{checked_page:n,total:2,family_count:2,includes_all:false,
   family_sync:[linked],possible_links:n===1?[field]:[]});
  assert.equal(assessment.changes.length,1);
  assert.equal(assessment.changes[0].path,field);
  assert.ok(assessment.changes[0].flags.includes(n===1?'family_link':'sync'));
  if(n===1)assert.ok(assessment.warnings.some(w=>w.includes('其他页的主图')));
  const layers=assessment.legend_effects.map(x=>x.layer).sort();
  assert.deepEqual(layers,n===1?[]:['CENTER_GROUND',linked]);
  assert.equal(layers.length,impact.rows[index].color[0]);
  return {check,assessment};
 });
 return {preset,pages};
}
function readPack(){
 const files=new Map();
 for(const part of fs.readdirSync(d,{recursive:true})){
  if(part==='矿山工作台-制图参考-AI资料包.zip')continue;
  const file=path.join(d,part),stat=fs.lstatSync(file);
  if(stat.isDirectory())continue;
  assert.ok(stat.isFile(),part);
  files.set(part.split(path.sep).join('/'),fs.readFileSync(file));
 }
 return checkPack(files);
}
(async()=>{
 const pack=readPack();
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME,args:['--no-first-run','--disable-background-networking','--disable-default-apps','--disable-component-update','--host-resolver-rules=MAP * ~NOTFOUND','--disable-gpu']});
 try{
  const ctx=await browser.newContext({offline:true,serviceWorkers:'block',locale:'zh-CN',acceptDownloads:true}),p=await ctx.newPage(),errors=[];
  p.setDefaultTimeout(4700);
  p.on('request',r=>{if(!/^(file:|blob:|data:)/.test(r.url()))errors.push('external request')});
  p.on('pageerror',e=>errors.push(e.message));
  p.on('console',e=>{if(e.type()==='error')errors.push(e.text().slice(0,190))});
  await p.addInitScript(()=>{
   Object.defineProperty(navigator,'clipboard',{value:{writeText:async value=>{
    if(window.denyCopy)throw Error('Test clipboard unavailable');
    window.copied=value;
   }}});
  });
  async function shot(name){await p.screenshot({path:path.join(out,name+'.png'),animations:'disabled',fullPage:false})}

  const keys=['ALL',...Object.keys(pack.by_sheet)];
  let checked=0,refs=0,clicks=0,structures=0;
  async function checkStructures(k,w){
   const card=p.locator('.schema-card'),picker=card.locator('#schemaScope');
   const jump=p.getByRole('button',{name:'查看样式结构',exact:true});
   if(k==='ALL'){
    assert.equal(await card.count(),0);assert.equal(await jump.count(),0);return;
   }
   const scopes=Object.keys(pack.schemas[k]);
   assert.deepEqual(await picker.locator('option').evaluateAll(options=>options.map(x=>x.value)),scopes);
   assert.equal(await picker.inputValue(),'layers');
   if(w!==320&&w!==1440)return;
   await jump.click();assert.ok(await picker.evaluate(el=>document.activeElement===el));
   for(const scope of scopes){
    await picker.selectOption(scope);
    const input=card.locator('textarea'),raw=await input.inputValue();
    assert.ok(await input.evaluate(el=>el.readOnly));
    assert.deepEqual(JSON.parse(raw),pack.schemas[k][scope]);
    assert.deepEqual(JSON.parse(await card.locator('code').innerText()),{tool:'cad_standards',arguments:{sheet:k,schema_scope:scope}});
    const info=await card.innerText();
    assert.ok(info.includes('图种通用结构')&&info.includes('check_json'));
    assert.equal(info.includes('object_key'),scope!=='frame');
    assert.ok(await card.evaluate(el=>el.scrollWidth<=el.clientWidth+1));
    await p.evaluate(()=>{window.copied=null});
    const copy=card.getByRole('button',{name:'复制样式结构',exact:true});
    await copy.click();
    assert.equal(await p.evaluate(()=>window.copied),raw);structures++;
    if(k==='UG-03'&&scope==='layers'&&w===320){
     await p.evaluate(()=>{window.denyCopy=true});
     await copy.click();
     assert.match(await card.getByRole('status').innerText(),/Ctrl\+C/);
     assert.ok(await input.evaluate(t=>t.selectionStart===0&&t.selectionEnd===t.value.length));
     await p.evaluate(()=>{window.denyCopy=false});
     const download=p.waitForEvent('download');
     await card.getByText('保存到本机',{exact:true}).click();
     const file=await download;
     assert.equal(file.suggestedFilename(),'UG-03-layers.schema.json');
     assert.equal(fs.readFileSync(await file.path(),'utf8'),raw+'\n');
    }
   }
  }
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
          await checkStructures(k,w);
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
   const scopeText=await b.locator('.l-scope').innerText();
   assert.ok(scopeText.includes(source.page_family));
   assert.match(scopeText,/第 1 \/ 1 页.*本册同组共 1 页/);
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
  await p.getByLabel('点形',{exact:true}).selectOption('cross');
  await p.getByLabel('填充色',{exact:true}).fill('#12ee43');
  for(const [i,fill] of ['#12ee43','#b3b3b3'].entries()){
   const paths=p.locator('.l-swatch svg').nth(i).locator('path');
   assert.equal(await paths.count(),3);
   const outline=await paths.first().getAttribute('d');
   assert.ok(outline.endsWith('Z')&&outline.split('L').length===12);
   assert.equal(await paths.first().getAttribute('fill'),fill);
  }
  await p.getByLabel('点形',{exact:true}).selectOption('square');
  await p.getByLabel('填充色',{exact:true}).fill('#7342b3');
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
  e.legend.family_sync=['DESIGN_LINE'];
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
  // Only the layer and the legend's common typography are explicitly set.
  // A detached swatch inherits neither layer fields nor pending local edits.
  const real=structuredClone(pack.checks['RD-02']);
  real.page={number:2,total:7,family_count:4,scope:'family'};
  const {layers,legend}=real.editable;
  const design=legend.items.DESIGN_LINE,ground=legend.items.EXISTING_GROUND;
  layers.DESIGN_LINE.style={width:35,color:'#ca4213',dash:'dash'};
  legend.style={weight:'bold',size:90};
  for(const r of [layers.DESIGN_LINE,design]){
   Object.assign(r.paper,{width_mm:.35,color:'#ca4213',dash_mm:[3,1.5]});
   r.dxf.width_mm=.35;
  }
  design.style={dash:'dot'};design.paper.dash_mm=[.5,1.2];design.paper.weight='bold';
  delete layers.EXISTING_GROUND;
  ground.layer='';ground.fields=ground.fields.filter(k=>k!=='sync');
  legend.family_sync=['EXISTING_GROUND'];
  const paste=async doc=>{
   await group('用自己的核对表');
   await (await field('本页核对表 JSON')).fill(JSON.stringify(doc));
   await group('按本页字段配样式');
   await p.getByText('清除本页数据',{exact:true}).waitFor();
  };
  await paste(real);
  assert.match(await b.locator('.l-scope').innerText(),/第 2 \/ 7 页.*彩色.*本册同组共 4 页/);
  await (await field('线宽')).selectOption('50');
  assert.match(await b.locator('.l-notes').innerText(),/图例符号也会跟随/);
  await group('图例');await (await field('选择对象')).selectOption('DESIGN_LINE');
  for(const [name,value] of Object.entries({'线宽':'35','线色色值':'#ca4213','线型':'dot','字形':'bold','字号':'90'})){
   assert.equal(await (await field(name)).inputValue(),value);
  }
  assert.match(await b.locator('[data-field=width]').innerText(),/继承图层设置/);
  assert.equal(await b.locator('.l-result textarea').count(),0);
  await (await field('写入线宽')).check();
  assert.deepEqual((await readDoc()).data,{items:{DESIGN_LINE:{width:35}}});
  await (await field('写入线宽')).uncheck();
  await (await field('选择对象')).selectOption('EXISTING_GROUND');
  assert.equal(await (await field('主图同步')).count(),0);
  assert.match(await b.locator('.l-family-note').innerText(),/已开启同组同步/);
  await (await field('线色')).fill('#ee0000');
  assert.match(await b.locator('.l-notes').innerText(),/其他同组页的主图/);
  assert.deepEqual((await readDoc()).data,{items:{EXISTING_GROUND:{color:'#ee0000'}}});
  await group('清除本页数据');await group('确认清除');
  for(const state of [[],undefined]){
   legend.family_sync=state;
   real.mono=true;
   await paste(real);
   assert.match(await b.locator('.l-scope').innerText(),/灰度/);
   await group('图例');await (await field('选择对象')).selectOption('EXISTING_GROUND');
   if(state)assert.equal(await b.locator('.l-family-note').count(),0);
   else assert.match(await b.locator('.l-family-note').innerText(),/未提供同组同步状态/);
   assert.equal(await (await field('主图同步')).count(),0);
   await group('清除本页数据');
  }
  fs.writeFileSync(path.join(out,'proposals.json'),JSON.stringify(proposals));
  console.log('objects',proposals.length);
  assert.equal(structures,58);
  assert.deepEqual(errors,[]);console.log('PASS',checked,refs,clicks,structures);
  const kit=path.resolve(process.argv[3]||path.join(__dirname,'../dist/workbench-r14'));
  const py=path.join(kit,'skills','3dmine-control','runtime','python.exe');
  const confirm=[
   "import sys,json,pathlib", "p=pathlib.Path(sys.argv[1])",
   "sys.path[:0]=[str(p/'skills/mining-cad/scripts'),str(p/'skills/3dmine-control/scripts')]",
   "import cad_ai,cad_assess", "d=json.load(sys.stdin.buffer)",
   "for sheet, groups in d['schemas'].items():",
   "    for scope, schema in groups.items():",
   "        assert cad_ai.process('cad_standards',dict(sheet=sheet,schema_scope=scope))==schema,(sheet,scope)",
   "focused=cad_ai.process(d['focus']['tool'],d['focus']['arguments'])",
   "assert list(focused['properties']['data']['properties'])==['SECTION_POINT']",
   "compact=lambda v:json.dumps(v,ensure_ascii=False,separators=(',',':'))","count=0",
   "for page in d['impact']['pages']:",
   "    request=dict(check_json=compact(page['check']),preset_json=compact(d['impact']['preset']))",
   "    assert cad_ai.process('cad_style_assess',request)==page['assessment']",
   "for row in d['requests']:",
   "    r=cad_assess.assess(compact(d['checks'][row['sheet']]),compact(row['preset']))",
   "    assert r['ok'] and r['applicable'],row",
   "    count+=len(r['changes'])", "print('Verified properties',count)"
  ].join('\n');
  const verified=require('node:child_process').execFileSync(py,['-I','-B','-X','utf8','-c',confirm,kit],{
   windowsHide:true,input:JSON.stringify({checks:pack.checks,requests:proposals,schemas:pack.schemas,focus:pack.focus,impact:pack.impact})});
  console.log(verified.toString('utf8').trim());
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
