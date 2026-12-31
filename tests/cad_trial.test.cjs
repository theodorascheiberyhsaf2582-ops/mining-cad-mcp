'use strict';
// Run with node --test tests/cad_trial.test.cjs. Only synthetic sheets and in-memory images.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const scripts=['cad_check.js','cad_trial.js'].map(name=>{
  const file=path.join(__dirname,'../skills/mining-cad/scripts',name);
  return new vm.Script(fs.readFileSync(file,'utf8'),{filename:file});
});
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function deferred(){
  let resolve;
  const promise=new Promise(done=>{resolve=done;});
  return {promise,resolve};
}
function sheet(){
  return {schema:'mining-cad-check/1',sheet:'RD-02',label:'道路横断面',page_family:'RD-02',mono:false,
    page:{scope:'family',number:2,total:4,family_count:2},facts:[],rules:[],sources:{},
    reference:{DESIGN_LINE:{width:70,dash:'solid'},GROUND:{width:35}},
    editable:{
      layers:{DESIGN_LINE:{label:'设计线',base:{width:50},style:{width:55}},
        SELECTED:{label:'选点',base:{point:100,symbol:'circle'},style:{symbol:'square'}}},
      legend:{items:{LABEL:{fields:['label']},LINE:{label:'线样',fields:['color','sync'],style:{sync:true}}}},
      frame:{fields:['color','border'],style:{border:'single'}}}};
}
function reply(){
  return {before:'synthetic-current',after:'synthetic-trial',result:{
    scope:'layers',name:'试笔',patch:{DESIGN_LINE:{width:70}},changed:1,changed_pages:[2,4],
    display:{number:2,mono:false,eligible:[2,4],color_pages:[2,4],mono_pages:[]},
    assessment:{applicable:true,warnings:[],changes:[{status:'adjustable',path:'DESIGN_LINE.width'}]},
    printed:[{'DESIGN_LINE.width':.55555},{'DESIGN_LINE.width':.7}],
    layers:[{label:'设计线',count:1,at:[105,40]}]}};
}

// Only model the events the controls use. No HTML parser, visual layout or clipboard.
function fixture(){
  const window={},doc=sheet(),calls=[],adoptions=[];
  const state={alive:true,busy:false,check:reply,decode:async()=>{}};
  class Element extends EventTarget{
    constructor(tag){
      super();this.tag=tag;this.children=[];this.value='';this.dataset={};this.style={};this.attrs={};
      this.classList={add(){},remove(){},toggle(){}};
    }
    get isConnected(){return this===document.body||!!this.parent?.isConnected;}
    get blocked(){return !!(this.hidden||this.inert||this.disabled||this.parent?.blocked);}
    setAttribute(name,value){this.attrs[name]=String(value);}
    append(...children){
      for(const e of children){
        if(e.tag==='fragment'){this.append(...e.children);continue;}
        e.parent=this;this.children.push(e);
      }
    }
    replaceChildren(...children){for(const e of this.children)e.parent=null;this.children=[];this.append(...children);}
    remove(){if(this.parent)this.parent.children=this.parent.children.filter(e=>e!==this);this.parent=null;}
    flat(){return [this,...this.children.flatMap(c=>c.flat())];}
    button(title){return this.flat().find(e=>e.tag==='button'&&e.textContent===title);}
    click(title){
      const b=this.button(title);
      assert.ok(b&&!b.blocked&&b.isConnected,'expected enabled button '+title);
      return b.onclick();
    }
    showModal(){this.open=true;}
    close(){if(this.open){this.open=false;this.dispatchEvent(new Event('close'));}}
    cancel(){if(this.dispatchEvent(new Event('cancel',{cancelable:true})))this.close();}
    decode(){return state.decode(this);}
    focus(){} setSelectionRange(){} scrollIntoView(){}
  }
  const document={body:new Element('body'),createElement:t=>new Element(t),createDocumentFragment:()=>new Element('fragment'),
    getElementById:id=>document.body.flat().find(e=>e.id===id)};
  const context=vm.createContext({window,document,TextEncoder});
  for(const script of scripts)script.runInContext(context);
  const check=window.CadCheck,trial=window.CadTrial;
  const owner=new Element('dialog'),host=new Element('section');
  document.body.append(owner);owner.append(host);owner.showModal();
  const dialog=()=>document.body.children.find(e=>e!==owner&&e.tag==='dialog');
  const api={owner,alive:()=>state.alive,check:(text,display)=>{
    calls.push({text,display:structuredClone(display)});return state.check(text,display);
  },adopt:r=>adoptions.push(r)};
  const view=check.create(host,{busy:()=>state.busy,active:api.alive,trial:data=>trial.open(data,api)});
  const ready=()=>view.ready(doc,doc.page_family,doc.mono);
  const open=()=>{ready();host.click('试用样式');return dialog();};
  const field=()=>dialog().flat().find(e=>e.tag==='textarea');
  function type(value){const f=field();f.value=value;f.oninput();}
  function sample(){
    const box=open();
    box.click(trial.choices(doc)[0].name);
    return box;
  }
  return {doc,trial,check,view,host,owner,dialog,ready,open,field,type,sample,state,calls,adoptions};
}

test('sample presets contain only fields supported on this page, without modifying the checklist',()=>{
  const {trial,doc}=fixture(),before=structuredClone(doc);
  const samples=()=>structuredClone(trial.choices(doc));
  const options=samples();
  assert.deepEqual(doc,before);
  assert.ok(options.every(v=>v.schema==='mining-cad-preset/1'&&v.name));
  const group=scope=>options.filter(v=>v.scope===scope).map(v=>v.data);
  assert.deepEqual(group('layers'),[{DESIGN_LINE:{width:70}},{SELECTED:{symbol:'diamond',point:140}}]);
  assert.equal(group('frame')[0].border,'corner');
  assert.deepEqual(group('legend'),[]); // Never disconnect an active swatch for a sample.
  delete doc.editable.legend.items.LINE.style.sync;
  assert.deepEqual(samples().find(v=>v.scope==='legend').data,{items:{LINE:{color:'#7941b8'}}});
  const {layers,frame,legend}=doc.editable;
  delete layers.SELECTED.base.point;delete layers.SELECTED.style.symbol;
  frame.fields=['color'];legend.items.LINE.fields=['color'];delete layers.DESIGN_LINE;
  const limited=samples();
  assert.deepEqual(limited.find(v=>v.scope==='layers').data,{SELECTED:{symbol:'square'}});
  assert.deepEqual(Object.keys(limited.find(v=>v.scope==='frame').data),['color']);
  assert.deepEqual(Object.keys(limited.find(v=>v.scope==='legend').data.items.LINE),['color']);
  delete layers.SELECTED;delete legend.items.LINE;
  assert.deepEqual(samples().map(v=>v.scope),['frame']);
});

test('changes use explicit style before base, omit approximate baselines, and flag unsupported paths',()=>{
  const {trial,doc}=fixture();
  const describe=(scope,patch,path,status='adjustable')=>trial.describe(doc,{scope,patch},{path,status,message:'本页无此项'});
  const width=()=>describe('layers',{DESIGN_LINE:{width:70}},'DESIGN_LINE.width');
  assert.match(width().title,/设计线.*线宽/);
  assert.equal(width().change,'0.55 mm → 0.70 mm');
  const row=doc.editable.layers.DESIGN_LINE;
  row.style={};assert.equal(width().change,'0.50 mm → 0.70 mm');
  row.approximate=['width'];assert.equal(width().change,'0.70 mm');
  assert.equal(describe('layers',{SELECTED:{point:140}},'SELECTED.point').change,'100% → 140%');
  assert.equal(describe('legend',{items:{LINE:{sync:false}}},'items.LINE.sync').change,'开启 → 关闭');
  assert.equal(describe('frame',{border:'corner'},'border').change,'单框 → 角标框');
  const unavailable=describe('layers',undefined,'GROUND.width','unavailable');
  assert.ok(unavailable.problem);assert.equal(unavailable.info,'本页无此项');assert.equal(unavailable.change,'');
});

test('zoom centers the chosen point and clamps both sheet edges',()=>{
  const {offset}=fixture().trial;
  for(const scale of [1,4,6,8]){
    assert.equal(offset(0,scale),0);assert.equal(offset(1,scale),1-scale);
    assert.equal(offset(.5,scale),(1-scale)/2);
    for(const x of [-1,.1,.3,.9,2])assert.ok(offset(x,scale)>=1-scale&&offset(x,scale)<=0);
  }
});

test('exchange exposes only validated page counters and public tool commands, even in compact form',()=>{
  const {doc,check}=fixture(),page={...doc.page};
  const privateData={project:'SYNTHETIC_SECRET',path:'X:/synthetic/private',ticket:'sample-ticket'};
  Object.assign(doc,privateData);Object.assign(doc.page,privateData);
  for(const compact of [true,false]){
    const s=check.exchange(doc,compact),out=JSON.parse(s);
    assert.doesNotMatch(s,/SYNTHETIC_SECRET|synthetic\/private|sample-ticket/);
    assert.deepEqual(out.page,page);
    assert.deepEqual(out.lookup,{tool:'cad_standards',arguments:{sheet:'RD-02'}});
    assert.equal(out.assess_tool,'cad_style_assess');assert.equal(out.preview_tool,'cad_style_preview');
  }
  for(const bad of [{number:0},{number:5},{total:513},{family_count:0},{family_count:5},{number:'2'},{total:4.5},{scope:'all'}]){
    const invalid={...doc,page:{...page,...bad}};
    assert.equal(check.scopeInfo(invalid),undefined);
    assert.ok(!Object.hasOwn(JSON.parse(check.exchange(invalid)),'page'));
  }
});

test('a stale, dirty, busy or unscoped checklist cannot open a trial',()=>{
  const f=fixture();f.ready();
  const button=f.host.button('试用样式');
  f.state.busy=true;button.onclick();assert.ok(!f.dialog());
  f.state.busy=false;f.view.pending(true);button.onclick();
  assert.ok(!f.host.button('试用样式')&&!f.dialog());
  f.view.pending(false);button.onclick();assert.ok(!f.dialog());
  f.doc.page.number=0;f.ready();assert.ok(!f.host.button('试用样式'));
  f.doc.page.number=2;f.ready();f.state.alive=false;
  f.host.click('试用样式');assert.ok(!f.dialog());
});

test('opening, loading samples, cancelling, and discarding custom text are local and reversible',()=>{
  const f=fixture(),first=f.sample();
  assert.equal(JSON.parse(f.field().value).scope,'layers');
  f.host.click('试用样式');assert.equal(f.dialog(),first);
  first.click('取消');assert.ok(!f.dialog());
  const next=f.open();assert.notEqual(first,next);assert.equal(f.field().value,'');
  f.type('{"custom":true}');next.cancel();
  next.click('保留输入');assert.equal(f.field().value,'{"custom":true}');
  next.click('取消');next.click('放弃并关闭');assert.ok(!f.dialog());
  assert.equal(f.calls.length,0);assert.equal(f.adoptions.length,0);
});

test('empty and oversized UTF-8 inputs never start a check',async()=>{
  const f=fixture(),box=f.open();
  for(const text of ['  ','a'.repeat(58*1024+1),'矿'.repeat(20000)]){
    f.type(text);await box.click('对照图面');
  }
  assert.equal(f.calls.length,0);assert.equal(f.adoptions.length,0);
});

test('only an explicit adoption of a current comparison applies once, after printed values are visible',async()=>{
  const f=fixture(),r=reply();f.state.check=()=>r;
  const box=f.sample(),text=f.field().value;
  await box.click('对照图面');
  assert.deepEqual(f.calls,[{text,display:{number:0,mono:false}}]);
  assert.ok(box.flat().some(e=>/图面 .* mm.*→.*0\.7 mm/.test(e.textContent)));
  assert.equal(f.adoptions.length,0);
  const use=box.button('采用到预览');
  box.click('采用到预览');use.onclick();
  assert.deepEqual(f.adoptions,[r.result]);assert.ok(!f.dialog());
});

test('mixed before and after values do not assert that the printed ink is unchanged',async()=>{
  for(const [before,after,hint] of [[null,null,/前后均有多种值/],[null,.7,/多种 → 0\.7 mm/],
    [.35,.35,/0\.35 mm（不变）/],[.55551,.55552,/0\.55551 mm → 0\.55552 mm/]]){
    const f=fixture(),r=reply(),box=f.sample();
    r.result.printed=[before,after].map(v=>({'DESIGN_LINE.width':v}));
    f.state.check=()=>r;
    await box.click('对照图面');
    const text=box.flat().map(e=>e.textContent).join('\n');
    assert.match(text,hint);assert.doesNotMatch(text,/多种（不变）/);
  }
});

test('editing again, changing input or closing the preview invalidates the old adoption handler',async()=>{
  for(const action of ['返回修改','edit','cancel','close','owner','stale']){
    const f=fixture(),box=f.sample();await box.click('对照图面');
    const use=box.button('采用到预览');assert.ok(!use.blocked);
    if(action==='返回修改')box.click(action);
    if(action==='edit')f.type('{}');
    if(action==='cancel')box.click('取消');
    if(action==='close')box.close();
    if(action==='owner')f.owner.close();
    if(action==='stale')f.state.alive=false;
    use.onclick();assert.equal(f.adoptions.length,0,action);
  }
});

test('unsupported or unchanged pages cannot be adopted even by invoking a retained callback',async()=>{
  for(const which of ['unsupported','other-page','wrong-page']){
    const f=fixture(),box=f.sample(),r=reply();
    if(which==='unsupported')r.result={scope:'layers',assessment:{applicable:false,warnings:[],
      changes:[{status:'unavailable',path:'GROUND.width',message:'本页没有地面线'}]}};
    else{
      r.result.changed_pages=[4];r.result.display.color_pages=[4];
      if(which==='other-page'){r.result.changed=0;r.result.layers=[];}
    }
    f.state.check=()=>r;
    await box.click('对照图面');
    const use=box.button('采用到预览');
    if(which!=='wrong-page')assert.ok(use.blocked);
    use.onclick();assert.equal(f.adoptions.length,0,which);
  }
});

test('cancelling or invalidating during either check or image decode cannot revive a result',async()=>{
  for(const stage of ['check','decode'])for(const action of ['cancel','owner','stale']){
    const f=fixture(),box=f.sample(),gate=deferred(),r=reply();
    let decodes=0;
    f.state.check=()=>stage==='check'?gate.promise:r;
    f.state.decode=()=>{decodes++;return gate.promise;};
    const pending=box.click('对照图面');
    await tick();assert.equal(decodes,stage==='check'?0:2);
    assert.ok(f.field().readOnly);
    const use=box.button('采用到预览');
    use.onclick();assert.equal(f.adoptions.length,0);
    if(action==='cancel')box.click('取消');
    if(action==='owner')f.owner.close();
    if(action==='stale')f.state.alive=false;
    gate.resolve(r);await pending;
    use.onclick();assert.equal(f.adoptions.length,0,stage+' '+action);
    if(action!=='stale')assert.ok(!f.dialog());
    if(stage==='check')assert.equal(decodes,0);
  }
});

test('related clauses match explicit rule IDs only and are optional for earlier responses',async()=>{
  for(const linked of [false,true]){
    const f=fixture(),r=reply();
    f.doc.sources={S:{label:'合成说明'}};
    f.doc.rules=[{id:'width',source:'S',clause:'1.1',text:'线宽的合成说明'},
      {id:'other',source:'S',clause:'2.1',text:'无关的合成说明'}];
    if(linked)Object.assign(r.result.assessment.changes[0],{
      rule_ids:['width','removed-rule'],reference:{value:60,differs:true}});
    f.state.check=()=>r;
    const box=f.sample();await box.click('对照图面');
    const values=box.flat().map(e=>e.textContent);
    assert.equal(values.includes('线宽的合成说明'),linked);
    assert.ok(!values.includes('无关的合成说明'));
    if(linked)assert.ok(values.some(v=>/参考.*0\.60 mm/.test(v)));
    assert.ok(!box.button('采用到预览').blocked);
    assert.equal(f.adoptions.length,0);
  }
});

test('failed page or tone comparison returns to editable JSON and cannot apply the former picture',async()=>{
  for(const fail of ['request','decode']){
    const f=fixture(),box=f.sample(),text=f.field().value;
    await box.click('对照图面');
    const previous=box.button('采用到预览');
    assert.ok(!previous.blocked);
    if(fail==='request')f.state.check=async()=>{throw Error('请求已失效');};
    else f.state.decode=async()=>{throw Error('模拟解码失败');};
    box.click(fail==='request'?'灰度':'下一张');
    await tick();
    assert.deepEqual(f.calls[1],{text,display:fail==='request'?{number:2,mono:true}:{number:4,mono:false}});
    assert.equal(f.field().value,text);
    assert.ok(!f.field().blocked&&!f.field().readOnly&&!box.button('对照图面').blocked);
    previous.onclick();assert.equal(f.adoptions.length,0);
  }
});

test('changing to a different eligible page is still just a trial until separately adopted',async()=>{
  const f=fixture(),box=f.sample(),first=reply();
  Object.assign(first.result,{changed:0,changed_pages:[4],layers:[]});
  first.result.display.color_pages=[4];
  f.state.check=()=>first;
  await box.click('对照图面');
  assert.ok(box.button('采用到预览').blocked);
  const next=reply(),gate=deferred();
  next.result.display.number=4;next.result.display.color_pages=next.result.changed_pages=[4];
  f.state.check=()=>gate.promise;
  box.click('下一张');
  assert.deepEqual(f.calls[1].display,{number:4,mono:false});
  box.button('采用到预览').onclick();assert.equal(f.adoptions.length,0);
  gate.resolve(next);await tick();
  assert.equal(f.adoptions.length,0);
  box.click('采用到预览');assert.deepEqual(f.adoptions,[next.result]);
});

test('a late reply cannot bypass a pending discard decision or affect a replacement dialog',async()=>{
  for(const discardFirst of [true,false]){
    const f=fixture(),box=f.open(),gate=deferred();
    const custom=JSON.stringify({...f.trial.choices(f.doc)[0],name:'临时样式'});
    f.type(custom);f.state.check=()=>gate.promise;
    const pending=box.click('对照图面'),old=box.button('采用到预览');
    box.click('取消');
    if(discardFirst){
      box.click('放弃并关闭');f.open();
    }
    gate.resolve(reply());await pending;
    old.onclick();assert.equal(f.adoptions.length,0);
    if(discardFirst){
      assert.notEqual(f.dialog(),box);assert.equal(f.field().value,'');
    }else{
      box.click('保留输入');assert.equal(f.field().value,custom);
      box.click('取消');box.click('放弃并关闭');assert.ok(!f.dialog());
    }
    assert.equal(f.adoptions.length,0);
  }
});

// Exercise the public dialog so that readings come through the same path as a real trial.
async function compareInk(configure){
  const f=fixture(),response=reply(),r=response.result;
  configure(r,f.doc);
  const box=f.open();
  f.type(JSON.stringify({schema:'mining-cad-preset/1',scope:r.scope,name:r.name,data:r.patch}));
  f.state.check=()=>response;
  await box.click('对照图面');
  assert.equal(f.calls.length,1);
  assert.equal(f.adoptions.length,0);
  return box.flat().filter(e=>!e.blocked&&e.textContent).map(e=>e.textContent).join('\n');
}
const readings=(path,values)=>values.map(v=>({[path]:v}));

test('PDF and DXF use paper millimetres independent of the hundredths used for settings',async()=>{
  const values=await compareInk(r=>{
    r.dxf=readings('DESIGN_LINE.width',[.53,.7]);
  });
  assert.match(values,/0\.55 mm → 0\.70 mm/);
  assert.match(values,/(图面|PDF) 0\.55555 mm → 0\.7 mm/);
  assert.match(values,/DXF 0\.53 mm → 0\.7 mm/);
  assert.doesNotMatch(values,/DXF 53 mm|DXF 0\.0053 mm/);
  const same=await compareInk(r=>{r.dxf=structuredClone(r.printed);});
  assert.doesNotMatch(same,/DXF 0\.55555 mm/);
});

test('point and text settings stay percentages while the printed radius and text height stay millimetres',async()=>{
  const text=await compareInk((r,doc)=>{
    doc.editable.layers.CAPTION={label:'桩号',base:{size:100},style:{}};
    r.patch={SELECTED:{point:140},CAPTION:{size:80}};
    r.assessment.changes=['SELECTED.point','CAPTION.size'].map(path=>({path,status:'adjustable'}));
    r.printed=[{'SELECTED.point':1.25,'CAPTION.size':3.5},{'SELECTED.point':1.75,'CAPTION.size':2.8}];
    r.dxf=[{},{}];
  });
  assert.match(text,/100% → 140%/);assert.match(text,/100% → 80%/);
  assert.match(text,/半径 1\.25 mm → 半径 1\.75 mm/);
  assert.match(text,/3\.5 mm → 2\.8 mm/);
  assert.doesNotMatch(text,/DXF (半径|3\.5)|140 mm|80 mm/);
});

test('mixed DXF values remain uncertain, while equal single pens and dash arrays compare by value',async()=>{
  for(const [values,expected] of [
    [[null,null],/DXF 多种.*查图元/],
    [[null,.7],/DXF 多种 → 0\.7 mm/],
    [[.53,.53],/DXF 0\.53 mm（不变）/]
  ]){
    const text=await compareInk(r=>{r.dxf=readings('DESIGN_LINE.width',values);});
    assert.match(text,expected);
    assert.doesNotMatch(text,/DXF 多种（不变）/);
  }
  for(const same of [true,false]){
    const text=await compareInk((r,doc)=>{
      doc.editable.layers.DESIGN_LINE.base.dash='solid';
      r.patch={DESIGN_LINE:{dash:'dash'}};
      const key=r.assessment.changes[0].path='DESIGN_LINE.dash';
      r.printed=readings(key,[[],[3,1.5]]);
      r.dxf=readings(key,[[],same?[3,1.5]:[2,1]]);
    });
    assert.match(text,/实线 → 3 \/ 1\.5 mm/);
    if(same)assert.doesNotMatch(text,/DXF 实线/);
    else assert.match(text,/DXF 实线 → 2 \/ 1 mm/);
  }
});

test('matching a reference in settings does not imply the actual controlled pen matches',async()=>{
  for(const [status,expectation] of [['known',/主图画笔 0\.53 mm.*不同于参考 0\.70 mm/],
    ['partial',/主图画笔 部分接管/],['unknown',/主图画笔 待核/]]){
    const text=await compareInk(r=>{
      const flag=status==='partial'?'partial':'overridden';
      Object.assign(r.assessment.changes[0],{
        status:flag,flags:[flag],reference:{value:70,differs:false,unit:'0.01 mm'},width_check:{listed:true},
        effective_reference:{status,field:'width',value:status==='known'?53:null,reference:70,differs:status==='known'?true:null}
      });
    });
    assert.match(text,/工作台参考 0\.70 mm/);
    assert.doesNotMatch(text,/拟改值不同/);
    assert.match(text,expectation);
    assert.match(text,/2\.4\.1 系列内/);
    if(status!=='known')assert.doesNotMatch(text,/不同于参考|主图画笔 0\.70 mm/);
  }
  const outside=await compareInk(r=>{
    r.patch.DESIGN_LINE.width=53;
    r.printed=readings('DESIGN_LINE.width',[.55,.53]);
    Object.assign(r.assessment.changes[0],{reference:{value:70,differs:true},width_check:{listed:false}});
  });
  assert.match(outside,/工作台参考 0\.70 mm.*拟改值不同/);
  assert.match(outside,/超出 2\.4\.1 系列/);
});

test('legend takeover, release and update show the relevant layer, limits of control and exact recovered width',async()=>{
  for(const [action,scope,before,after,heading] of [
    ['takeover','all',55,53,'开始同步'],
    ['release','all',53,55.555,'解除同步'],
    ['update','partial',53,70,'同步修改'],
    ['release','unknown',53,null,'解除同步']
  ]){
    const text=await compareInk((r,doc)=>{
      const old=action!=='takeover',item=doc.editable.legend.items.LINE;
      item.fields=['width','sync'];item.style={width:53,sync:old};
      const update=action==='update',field=update?'width':'sync';
      r.scope='legend';r.patch={items:{LINE:update?{width:70}:{sync:!old}}};
      r.printed=[{},{}];r.dxf=[{},{}];
      r.assessment.changes=[{path:'items.LINE.'+field,status:'adjustable',message:'本页可调。'}];
      r.assessment.legend_effects=[{legend:'LINE',layer:'DESIGN_LINE',field:'width',action,scope,before,after,
        effective_reference:{value:scope==='all'?after:null,reference:70,differs:scope==='all'?after!==70:null}}];
    });
    assert.match(text,/主图联动.*1 项/);
    assert.ok(text.includes(heading+' · 线样'));
    assert.match(text,/设计线 · 线宽/);
    if(scope==='all')assert.match(text,/主图与参考 0\.70 mm 不同/);
    else assert.doesNotMatch(text,/主图与参考 .*不同/);
    if(action==='takeover')assert.match(text,/0\.55 mm → 0\.53 mm/);
    if(after===55.555)assert.match(text,/0\.53 mm → 0\.55555 mm/);
    if(scope==='partial')assert.match(text,/设计线 · 线宽（部分）/);
    if(scope==='unknown'){
      assert.match(text,/范围待核/);
      assert.match(text,/0\.53 mm → 待核/);
    }
  }
});

test('a rejected preset cannot present speculative ownership changes as applied',async()=>{
  const text=await compareInk(r=>{
    r.assessment.applicable=false;
    r.assessment.changes=[{status:'unavailable',path:'GROUND.width',message:'不适用'}];
    r.assessment.legend_effects=[{action:'release',legend:'LINE',layer:'DESIGN_LINE',field:'width',scope:'all',before:53,after:55}];
  });
  assert.match(text,/未套用/);
  assert.doesNotMatch(text,/主图联动|解除同步/);
});


// The impact list describes changed objects, never the contents of those objects.
function withImpact(){
  const r=reply().result;
  r.impact={schema:'mining-cad-impact/1',sheet:'RD-02',page_family:'RD-02',scope:'layers',
    origin:2,total:4,family_count:2,columns:['drawing','legend','frame'],
    rows:[{number:2,color:[0,1,0],mono:[0,0,0]},{number:4,color:[2,1,0],mono:[0,0,0]}]};
  return r;
}
test('a sample-only page explicitly points to a sibling with changed drawing ink, even in unchanged gray',()=>{
  const f=fixture(),r=withImpact(),impact=f.trial.impactData(f.doc,r);
  const tip=f.trial.impactTip(impact,r.display);
  assert.match(tip.text,/本页主图不变/);assert.equal(tip.number,4);assert.equal(tip.mono,false);
  r.display.mono=true;r.changed=0;
  const other=f.trial.impactTip(f.trial.impactData(f.doc,r),r.display);
  assert.match(other.text,/彩色/);assert.equal(other.number,4);assert.equal(other.mono,false);
  r.display.number=4;r.display.mono=false;r.changed=3;
  assert.equal(f.trial.impactTip(f.trial.impactData(f.doc,r),r.display),undefined);
});
test('summary is reconstructed from known keys, same sheet, scope, page list, vectors and both tone sets',()=>{
  const {trial,doc}=fixture(),r=withImpact();
  const safe=JSON.stringify(r.impact);
  r.impact.rows[0].name='私有';r.impact.path='私有';r.impact.rows[1].coordinates=[99,111];
  assert.equal(JSON.stringify(trial.impactData(doc,r)),safe);
  for(const alter of [
    x=>x.sheet='REPORT',x=>x.scope='frame',x=>x.page_family='REPORT',x=>x.total=5,x=>x.origin=4,
    x=>x.family_count=3,x=>x.rows.pop(),x=>x.rows.reverse(),x=>x.rows[1].number=3,
    x=>x.columns.reverse(),x=>x.rows[1].color.pop(),x=>x.rows[0].color[0]=1,
    x=>x.rows[1].mono[1]=1,x=>x.rows[1].color[2]=2,x=>x.rows[1].color[1]=false,
    x=>x.rows[1].color[0]=1.5,x=>x.rows[1].color[0]=-1,x=>x.rows[1].color[1]='1',
    x=>x.rows[1].color[0]=NaN,x=>x.rows[1].color[0]=Number.MAX_SAFE_INTEGER
  ]){
    const item=withImpact();alter(item.impact);
    assert.throws(()=>trial.impactData(doc,item),/逐页统计/);
  }
});
test('copy uses only the validated count list, handles blocked clipboard and cannot revive an old trial',async()=>{
  const f=fixture(),r=withImpact();
  r.impact.rows[1].path='私有';f.state.check=()=>({...reply(),result:r});
  const box=f.sample();await box.click('对照图面');
  const b=box.button('复制影响清单'),getArea=()=>box.flat().find(e=>e.attrs['aria-label']==='逐页影响 JSON');
  const field=getArea();assert.ok(field.hidden);
  await box.click('复制影响清单');
  assert.ok(field.readOnly&&!field.hidden);
  assert.deepEqual(JSON.parse(field.value),withImpact().impact);
  assert.ok(!field.value.includes('私有'));
  assert.equal(f.adoptions.length,0);
  box.click('返回修改');field.value='';await b.onclick();
  assert.equal(field.value,'');assert.equal(f.adoptions.length,0);
});
test('jump from the affected-drawing message reloads another page without adopting',async()=>{
  const f=fixture(),box=f.sample();
  f.state.check=(_s,d)=>{
    const r=withImpact();if(d.number===4){r.display.number=4;r.changed=3;}
    return {...reply(),result:r};
  };
  await box.click('对照图面');
  await box.click('查看第 4 页');
  assert.deepEqual(f.calls[1].display,{number:4,mono:false});
  assert.equal(f.calls.length,2);assert.equal(f.adoptions.length,0);
  assert.ok(!box.button('查看第 4 页'));
});
test('a bad page count offers neither adoption nor copy, legacy previews remain compatible',async()=>{
  const f=fixture(),box=f.sample(),r=withImpact();r.impact.rows[0].color=[2,1,0];
  f.state.check=()=>({...reply(),result:r});
  await box.click('对照图面');
  assert.ok(box.flat().some(e=>/逐页统计/.test(e.textContent)));
  assert.ok(!box.button('复制影响清单'));assert.ok(box.button('采用到预览').blocked);
  f.state.check=reply;
  await box.click('对照图面');assert.ok(!box.button('采用到预览').blocked);
});



test('a legend sample inherits an explicit layer pen and group lettering but local item values take priority',()=>{
  const {trial,doc}=fixture(),entry=doc.editable.legend.items.LINE;
  entry.layer='DESIGN_LINE';entry.base={width:70,weight:'regular'};entry.style={};
  doc.editable.legend.style={weight:'bold'};
  const text=key=>trial.describe(doc,{scope:'legend',patch:{items:{LINE:{width:25,weight:'regular'}}}},
    {path:'items.LINE.'+key,status:'adjustable'}).change;
  assert.equal(text('width'),'0.55 mm → 0.25 mm');assert.equal(text('weight'),'加粗 → 常规');
  entry.style={width:35,weight:'regular'};
  assert.equal(text('width'),'0.35 mm → 0.25 mm');assert.equal(text('weight'),'常规 → 常规');
  entry.fields=['width','color'];doc.editable.legend.family_sync=['LINE'];
  assert.ok(!trial.choices(doc).some(x=>x.scope==='legend'));
});

test('a sibling preview says which page the assessment came from and does not duplicate field notes',async()=>{
  const f=fixture(),box=f.sample(),r=withImpact();
  r.display.number=4;r.changed=3;
  r.assessment.warnings=['本册同组还有其他页。请查逐页影响。','本页缺少相应笔画。','独立提示。'];
  Object.assign(r.assessment.changes[0],{message:'本页缺少相应笔画。',status:'family_link'});
  f.state.check=()=>({...reply(),result:r});await box.click('对照图面');
  const words=box.flat().map(x=>x.textContent).filter(Boolean).join(' ');
  assert.match(words,/第 4 页 3 处图元变化/);
  assert.equal(words.match(/缺少相应笔画/g)?.length,1);assert.match(words,/第 2 页缺少/);
  assert.doesNotMatch(words,/本册同组还有其他页。/);assert.match(words,/独立提示。/);
});

