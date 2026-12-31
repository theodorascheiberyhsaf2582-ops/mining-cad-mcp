'use strict';
// No host, accounts or network. Model a checklist and a clipboard local to each test.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const file=path.join(__dirname,'../skills/mining-cad/scripts/cad_check.js');
const source=fs.readFileSync(file,'utf8');
const fixture=(selection=()=>null)=>{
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
  const view=check.create(host,{selection,busy:()=>!enabled,active:()=>alive,edit:r=>edits.push(r)});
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

// Synthetic sanitized preview. The layer and swatch intentionally share a key.
function drawing(selection){
  const f=fixture(selection),d=f.data;
  d.page={scope:'family',number:3,total:5,family_count:2};
  d.road_metrics={series:[18,25,35,50,70,100],unit:'0.01 mm'};
  d.rules[0].keywords=['挖方','中心线'];
  d.rules.push({id:'road-pens',source:'GB 50162-92',title:'笔宽系列',clause:'2.4.1',text:'测试图线粗细',evidence:'合成依据'});
  d.style_reviews={sheet:['road-cross'],scope:{layers:['road-cross']},field:{width:['road-pens']}};
  d.editable={preset_schema:'mining-cad-preset/1',
    values:{width:[25,35,50,70,90],size:[80,100,105,110],point:[80,100,140],border:['single','corner']},
    size_max:{default:100,legend_item:110},text_limits:{label:32,banner:32,heading:14},
    layers:{
      DESIGN_LINE:{label:'设计线',base:{width:35,color:'#112233'},style:{width:50},
        paper:{width_mm:null},mixed:{width_mm:[.53,.535]},dxf:{width_mm:.53},dxf_delta:['width'],
        approximate:['width'],overrides:{width:{scope:'all',keys:['DESIGN_LINE']},color:{scope:'partial',keys:['DESIGN_LINE']}}},
      STATION:{label:'中桩',base:{point:100},style:{}}
    },
    frame:{fields:['color','border','size','banner'],style:{border:'single'}},
    legend:{fields:['heading','size','items'],items:{
      DESIGN_LINE:{label:'设计线样',fields:['color','width','label','size','sync'],style:{width:70,sync:true},
        controls:{DESIGN_LINE:['width','color']}},
      DOT:{label:'点样',fields:['color','sync'],style:{sync:false}}
    }}};
  const area=()=>f.host.find(e=>e.tag==='textarea');
  const copy=()=>f.host.find(e=>e.tag==='button'&&e.textContent.startsWith('复制'));
  return {...f,area,copy};
}
const template=text=>JSON.parse(text.split('\n').at(-1));
function options(text){
  const line=text.split('\n').find(s=>s.startsWith('仅可选用'));
  assert.ok(line,'the brief must give an explicit field allowlist');
  return JSON.parse(line.slice(line.indexOf('{')));
}

test('each selected scope ends in one preset template and offers only fields available for that object',()=>{
  const {check,data}=drawing(),before=structuredClone(data);
  const rows=check.targets(data);
  const width=data.editable.values.width,color='#rrggbb',size=[80,100];
  const cases=[
    ['layers','DESIGN_LINE',{DESIGN_LINE:{}},{width,color}],
    ['layers','STATION',{STATION:{}},{point:[80,100,140]}],
    ['frame','',{},{color,border:['single','corner'],size,banner:'文字最多 32 字'}],
    ['legend','',{},{heading:'文字最多 14 字',size}],
    ['legend','DESIGN_LINE',{items:{DESIGN_LINE:{}}},{color,width,label:'文字最多 32 字',size:[80,100,105,110],sync:[false,true]}],
    ['legend','DOT',{items:{DOT:{}}},{color,sync:[false,true]}]
  ];
  assert.equal(rows.length,cases.length);
  for(const [scope,key,patch,allowed] of cases){
    const item=rows.find(t=>t.scope===scope&&t.key===key);
    const text=check.brief(data,item),out=template(text);
    assert.ok(out.name);
    assert.deepEqual(out,{schema:'mining-cad-preset/1',scope,name:out.name,data:patch});
    assert.deepEqual(options(text),allowed);
    if('width' in allowed){
      assert.match(text,/width.*0\.01 mm.*0\.35 mm.*35/);
      assert.match(text,/2\.4\.1.*\[18,25,35,50,70,100\]/);
    }else assert.doesNotMatch(text,/width 单位|测试图线粗细/);
    if('size' in allowed||'point' in allowed)assert.match(text,/百分比/);
  }
  assert.deepEqual(data,before);
  assert.deepEqual(JSON.parse(check.exchange(data)).road_metrics,data.road_metrics);
});

test('object brief distinguishes explicit, PDF, DXF, mixed, approximate and legend-controlled ink',()=>{
  const {check,data}=drawing();
  Object.assign(data,{project:'PRIVATE_NAME',ticket:'PRIVATE_KEY',path:'X:/PRIVATE_FILE'});
  const row=check.targets(data).find(v=>v.scope==='layers'&&v.key==='DESIGN_LINE');
  const text=check.brief(data,row);
  assert.match(text,/第 3 页.*同类图 2 页/);
  assert.match(text,/明确设置.*"width":50/);
  assert.match(text,/PDF.*"width_mm":null/);
  assert.match(text,/DXF.*"width_mm":0\.53/);
  assert.match(text,/差异.*width/);assert.match(text,/null.*多种/);
  assert.match(text,/近似值/);assert.match(text,/完全接管.*部分.*勿擅自解除同步/);
  assert.match(text,/"width":\{"scope":"all"/);assert.match(text,/"color":\{"scope":"partial"/);
  assert.equal(text.split('横断面画法').length,2,'one rule shared by two review links appears once');
  assert.match(text,/合成依据.*测试图线粗细/);
  assert.doesNotMatch(text,/PRIVATE_|点样|设计线样/);
  delete row.row.mixed;row.row.dxf_mixed={width_mm:[.5,.53]};row.row.dxf.width_mm=null;
  assert.match(check.brief(data,row),/null.*多种/);
});

test('switching from a picked layer to its owner, frame, legend and whole page never copies automatically',async()=>{
  const f=drawing(()=>['layers','DESIGN_LINE']);f.open();
  const wrap=f.host.find(e=>e.tag==='details'&&e.children.some(v=>v.tag==='select'));
  wrap.open=true;wrap.ontoggle();
  assert.deepEqual(template(f.area().value).data,{DESIGN_LINE:{}});
  const links=f.host.flat().filter(e=>e.textContent==='改问图例 · 设计线样');
  assert.equal(links.length,1);links[0].onclick();
  assert.deepEqual(template(f.area().value).data,{items:{DESIGN_LINE:{}}});
  assert.match(f.area().value,/已同步.*画笔.*主图.*关闭同步.*确认/);
  assert.match(f.area().value,/当前接管.*DESIGN_LINE/);
  assert.match(f.area().value,/工作台参考.*"width":70/);
  const picker=f.host.find(e=>e.tag==='select');
  picker.value=picker.find(e=>e.textContent?.includes('点样')).value;picker.onchange();
  assert.match(f.area().value,/未同步.*请勿开启同步/);
  assert.doesNotMatch(f.area().value,/当前接管|工作台参考/);
  assert.ok(f.view.ask(['legend','']));assert.deepEqual(template(f.area().value).data,{});
  assert.ok(f.view.ask(['frame','']));assert.equal(template(f.area().value).scope,'frame');
  assert.equal(f.view.ask(['layers','MISSING']),false);
  assert.equal(f.copies.length,0);
  const brief=f.area().value;await f.copy().onclick();assert.deepEqual(f.copies,[brief]);
  f.select('整页 JSON').onclick();
  assert.equal(JSON.parse(f.area().value).schema,'mining-cad-check/1');
  await f.copy().onclick();assert.equal(f.copies[1],f.check.exchange(f.data,true));
});

test('unpreviewed edits, a busy editor, a closed view or an invalid page cannot copy a previous question',async()=>{
  for(const action of ['dirty','busy','closed','invalid','reset']){
    const f=drawing();
    assert.equal(f.view.ask(['frame','']),false);assert.ok(!f.copy());
    f.open();assert.ok(f.view.ask(['layers','DESIGN_LINE']));
    const copy=f.copy();
    if(action==='dirty')f.view.pending(true);
    if(action==='busy')f.pause();
    if(action==='closed')f.leave();
    if(action==='invalid')f.view.ready(null,'RD-02',false);
    if(action==='reset')f.view.reset();
    assert.equal(f.view.ask(['legend','DOT']),false,action);
    await copy.onclick();assert.deepEqual(f.copies,[],action);
    if(action==='dirty'){
      assert.ok(!f.copy()&&!f.area());
      f.view.pending(false);await copy.onclick();assert.equal(f.copies.length,0);
      assert.equal(JSON.parse(f.area().value).schema,'mining-cad-check/1');
    }
  }
});

test('clipboard failure selects the current read-only brief, stale completions never replace a later selection',async()=>{
  for(const outcome of ['current','switch','success-after-switch','other-preview','closed']){
    const f=drawing();f.open();f.view.ask(['frame','']);
    const area=f.area(),original=area.value,copy=f.copy();
    let finish;
    f.navigator.clipboard.writeText=value=>{
      assert.equal(value,original);
      return new Promise((resolve,reject)=>{finish=()=>outcome==='success-after-switch'?resolve():reject(Error('blocked'));});
    };
    const pending=copy.onclick();
    if(outcome.includes('switch'))f.view.ask(['legend','DOT']);
    if(outcome==='other-preview')f.open();
    if(outcome==='closed')f.leave();
    const label=copy.textContent,expected=f.area().value;
    finish();await pending;
    assert.equal(f.area().value,expected);
    if(outcome==='current'){
      assert.ok(area.readOnly&&area.focused&&area.selected);
      assert.equal(template(area.value).scope,'frame');
    }else{
      assert.ok(!area.selected&&!area.focused);
      assert.equal(copy.textContent,label);
    }
  }
});

test('local rule search combines terms across standard, clause and keywords, including full-width input',()=>{
  const f=drawing();f.open();f.view.pending(true);f.select('条款').onclick();
  const search=f.host.find(e=>e.type==='search');
  const results=term=>{
    search.value=term;search.oninput();
    return ['横断面画法','测试图线粗细'].filter(t=>!f.host.find(e=>e.children.includes(f.select(t))).hidden);
  };
  assert.deepEqual(results('ｇｂ５０１６２—９２  ３．３．１ 挖方'),['横断面画法']);
  assert.deepEqual(results('道路 2.4 笔宽'),['测试图线粗细']);
  assert.deepEqual(results('挖方 2.4'),[]);
  assert.ok(f.host.find(e=>e.textContent?.includes('没有匹配项')));
  assert.deepEqual(results(''),['横断面画法','测试图线粗细']);
  assert.equal(f.copies.length,0);
});

test('a family setting informs a brief without offering sync on a page that only has the sample',()=>{
  const {check,data}=drawing();
  const key='EXISTING_GROUND',legend=data.editable.legend;
  legend.items[key]={fields:['width','label'],label:'原地面线',style:{width:35}};
  const target=check.targets(data).find(r=>r.scope==='legend'&&r.key===key);
  const before=check.brief(data,target);
  assert.match(before,/其他页是否联动待核/);
  legend.family_sync=[key];
  const after=check.brief(data,target);
  assert.match(after,/同组图例已开启同步/);assert.match(after,/逐页影响/);
  assert.equal(options(after).sync,undefined);
  assert.deepEqual(JSON.parse(check.exchange(data,true)).editable.legend.family_sync,[key]);
  legend.family_sync=[];
  assert.doesNotMatch(check.brief(data,target),/同组图例已开启同步|其他页是否联动待核/);
});
