'use strict';
// No host, accounts or network. Model a checklist and a clipboard local to each test.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const file=path.join(__dirname,'../skills/mining-cad/scripts/cad_check.js');
const source=fs.readFileSync(file,'utf8');
const fixture=()=>{
  const window={},copies=[],edits=[];
  class Element{
    constructor(tag){this.tag=tag;this.children=[];this.dataset={};this.cls={};this.hidden=false;}
    setAttribute(k,v){this.cls[k]=v;}
    append(...items){this.children.push(...items);}
    replaceChildren(...items){this.children=items;}
    scrollIntoView(){this.scrolled=true;}
    focus(){this.focused=true;}
    select(){this.selected=true;}
    flat(){return [this,...this.children.flatMap(e=>e.flat())];}
    find(fn){return this.flat().find(fn);}
  }
  let enabled=true,alive=true;
  const document={createElement:tag=>new Element(tag)};
  const navigator={clipboard:{writeText:async text=>{copies.push(text);}}};
  vm.runInNewContext(source,{document,navigator,window},{filename:file});
  const host=new Element('section'),check=window.CadCheck;
  const view=check.create(host,{busy:()=>!enabled,active:()=>alive,edit:r=>edits.push(r)});
  const select=k=>host.find(e=>e.textContent===k);
  const data={schema:'mining-cad-check/1',sheet:'RD-02',label:'道路横断面',page_family:'RD-02',mono:false,
    scope:'核对范围',version:'2',verified_on:'2027-01-01',width_unit:'0.01 mm',limits:'需人工复核',
    reference:{DESIGN_LINE:{width:70}},editable:{layers:{DESIGN_LINE:{style:{width:50}}}},
    rules:[{id:'road-cross',source:'GB 50162-92',text:'横断面画法',clause:'3.3.1',title:'横断面'}],
    sources:{'GB 50162-92':{label:'道路',scope:'道路工程',level:'公开',url:'https://example.invalid/'}},
    facts:[{label:'线宽',rule:'road-cross',ref:['layers','DESIGN_LINE','width'],state:'difference',value:'0.50 mm'}]};
  const open=()=>view.ready(data,'RD-02',false);
  return {check,view,host,copies,navigator,edits,select,data,open,pause:()=>enabled=false,leave:()=>alive=false};
};

test('wrong page, tone, malformed rule or stale report cannot be reused',()=>{
  const {data,check}=fixture();
  assert.ok(check.match(data,'RD-02',false));
  assert.ok(!check.match(data,'RD-03',false));
  assert.ok(!check.match(data,'RD-02',true));
  assert.ok(!check.match({...data,sources:{}},'RD-02',false));
  assert.ok(!check.match({...data,schema:'old'},'RD-02',false));
  assert.ok(!check.match({...data,facts:[{rule:'old',state:'observed'}]},'RD-02',false));
  assert.ok(!check.match({...data,facts:[{rule:'road-cross',state:'certified'}]},'RD-02',false));
  assert.ok(check.match({...data,sheet:'REPORT',page_family:'BLOCK_PLAN'},'BLOCK_PLAN',false));
  assert.ok(!check.match({...data,sheet:'REPORT',page_family:'BLOCK_PLAN'},'PLAN',false));
});

test('references remain available while dirty and only current results can be copied',async()=>{
  const {open,select,view,host,copies}=fixture();open();
  const old=select('复制核对表');
  assert.ok(select('1 项样式差异'));assert.ok(select('0.50 mm'));
  view.pending(true);
  assert.ok(select('需更新预览'));assert.ok(!select('0.50 mm'));
  assert.ok(!select('复制核对表'));await old.onclick();assert.equal(copies.length,0);
  select('条款').onclick();assert.ok(select('横断面画法'));
  select('来源').onclick();assert.ok(select('GB 50162-92'));
  view.pending(false);select('本页').onclick();
  assert.ok(select('0.50 mm'));await select('复制核对表').onclick();assert.equal(copies.length,1);
  view.reset();assert.ok(host.hidden);assert.ok(!select('复制核对表'));
});

test('external JSON is allowlisted and a paper status cannot turn into a compliance assertion',()=>{
  const {check,data}=fixture();
  const out=JSON.parse(check.exchange({...data,project:'secret',geometry:[[4,2]],ticket:'private',library:'private'}));
  assert.ok(!JSON.stringify(out).includes('private'));assert.ok(!('project' in out||'geometry' in out));
  assert.equal(out.editable.layers.DESIGN_LINE.style.width,50);
  assert.equal(out.lookup.tool,'cad_standards');assert.equal(out.lookup.arguments.sheet,'RD-02');
  assert.match(check.summary(data),/差异/);
  data.facts.push({rule:'road-cross',state:'attention',value:'待核',label:'端点'});
  assert.equal(check.summary(data),'1 项待核');
  data.facts=[];assert.match(check.summary(data),/人工/);
});

test('adjust jumps to the selected field and stops when the view is busy',()=>{
  const {open,pause,select,edits}=fixture();open();select('调整').onclick();
  assert.deepEqual(edits,[['layers','DESIGN_LINE','width']]);
  pause();select('调整').onclick();assert.equal(edits.length,1);
});

test('copy failure only selects a read-only local field, preserving user control',async()=>{
  const {open,host,select,navigator,leave}=fixture();open();
  const area=host.find(e=>e.tag==='textarea');assert.ok(area.readOnly);
  let calls=0;
  navigator.clipboard.writeText=async()=>{calls++;throw Error('unavailable')};
  const copy=select('复制核对表');await copy.onclick();assert.ok(area.selected&&area.focused);
  leave();await copy.onclick();assert.equal(calls,1);
});

test('an unresolvable page resets the previous checklist instead of reusing it',async()=>{
  const {view,open,select,host,copies}=fixture();open();
  const old=select('复制核对表'),was=select('调整');view.ready(null,'UG-04',false);
  assert.ok(!select('复制核对表')&&!select('调整'));was.onclick();
  assert.match(host.textContent,/核对表不可用/);
  await old.onclick();assert.equal(copies.length,0);
});
