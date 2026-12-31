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
  assert.deepEqual(group('legend')[0].items.LINE.sync,false);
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
    box.click(fail==='request'?'灰度':'下一处');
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
  box.click('下一处');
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
