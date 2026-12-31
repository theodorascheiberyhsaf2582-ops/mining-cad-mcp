'use strict';
// Run the real live facility controller against an in-memory versioned draft.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {test}=require('node:test'),assert=require('node:assert/strict');
const read=f=>fs.readFileSync(path.join(__dirname,'../skills/mining-cad/scripts',f),'utf8');
const original={kind:'door',state:'closed',position:.2375,resistance_ns2_m8:.081,basis:'教学假设',flow_m3s:-2};
async function draft({withEditor=true,type}={}){
  const nodes=new Map(),window={},requests=[];
  class Element{
    children=[];events={};style={};dataset={};value='';disabled=false;hidden=false;
    get ownerDocument(){return doc;}
    set id(k){nodes.set(k,this);}
    get valueAsNumber(){return this.value===''?NaN:Number(this.value);}
    setAttribute(k,v){this[k]=v;}
    append(...args){this.children.push(...args);}
    prepend(...args){this.children.unshift(...args);}
    replaceChildren(...args){this.children=args;}
    querySelector(){return {dataset:{}};}
    addEventListener(k,f){this.events[k]=f;}
    dispatchEvent(e){this.events[e.type]?.(e);}
    click(){if(!this.disabled)this.events.click?.();}
  }
  const doc={createElement:()=>new Element()};
  for(const [,id] of read('realtime.html').matchAll(/ id="([^"]+)"/g))nodes.set(id,new Element());
  const $=id=>{assert.ok(nodes.has(id),id);return nodes.get(id);};
  const pair=new Element();
  $('vcState').parentElement={after:label=>pair.append(label)};
  const el=(tag,textContent)=>Object.assign(new Element(),{textContent});
  class Option{constructor(text,value){Object.assign(this,{text,value});}}
  for(const file of [...withEditor?['wind_controls.js']:[],'desk_controls.js'])
    vm.runInNewContext(read(file),{window,Option,Event},{filename:file});
  const row={airway_id:3,start_node:'甲',end_node:'乙',control:{...original}};
  if(type)row.control.door_type=type;
  const model={controls_available:true,segments:[row,{airway_id:4,start_node:'丙',end_node:'丁'}]};
  const pin={session:'trial',revision:'a',live_revision:'b'};
  async function call(method,args){
    requests.push(structuredClone({method,...args}));
    if(args.mode==='apply')return {applied:true,preview_sha256:args.preview_sha256};
    assert.equal(args.mode,'preview');
    const rows=args.changes.map(c=>{
      const after=c.kind==='remove'?null:{...c,label:'设施'};
      if(after?.door_type==='unknown')delete after.door_type;
      return {airway_id:c.airway_id,before:row.control,after,before_m3s:-2,after_m3s:-2};
    });
    return {...pin,applied:false,preview_sha256:'trial-check',preview:{rows,largest:[],airways:2}};
  }
  const ui=window.MineFacilities({$,el,call,box:$('rt'),tag:String,onChange(){}});
  ui.show(model,row,pin.live_revision);
  await ui.send('vent_toggle',pin);
  const group=$('vcForm').children[0],chart=$('vcStation').children[0];
  function input(id,value){$(id).value=value;$(id).dispatchEvent(new Event(['vcKind','vcState','vcDoorType'].includes(id)?'change':'input'));}
  const button=key=>group.children.find(b=>b.dataset.wcKind===key);
  const send=op=>ui.send('vent_'+op,pin);
  return {$,window,ui,pin,model,row,input,button,send,requests,chart,group,pair,
    label:chart?.children[0],marker:chart?.children[1].children[1].children[0]};
}
test('a saved draft opens without resetting resistance or evidence and same-kind clicks are inert',async()=>{
  const {$,ui,button,group,chart,label,marker,requests}=await draft();
  assert.deepEqual(group.children.map(b=>b.dataset.wcKind),['door','stopping','regulator','curtain']);
  assert.ok(group.children.every(b=>b.type==='button'));
  assert.equal(button('door')['aria-pressed'],'true');button('door').click();
  assert.equal(ui.dirty(),false);assert.equal($('vcLoss').value,'0.081');assert.equal($('vcBasis').value,'教学假设');
  assert.equal(marker.style.left,'23.75%');assert.match(label.textContent,/原稿 · 风门 · 门型待核 · 关闭有漏风 · 23.75%/);
  assert.match(chart['aria-label'],/设计起点 甲，终点 乙/);assert.deepEqual(requests,[]);
});
test('directly modify a saved position and resistance, preview then explicitly apply that exact draft',async()=>{
  const {$,ui,marker,label,input,send,requests,row}=await draft();
  input('vcPosition','72.5');input('vcLoss','0.125');
  assert.equal(marker.style.left,'72.5%');assert.match(label.textContent,/拟改/);
  assert.equal(requests.length,0);assert.ok(ui.dirty());
  await send('preview');assert.match(label.textContent,/试算/);
  assert.deepEqual(requests[0].changes,[{airway_id:3,kind:'door',state:'closed',position:.725,resistance_ns2_m8:.125,basis:'教学假设'}]);
  assert.equal(requests.length,1);assert.equal($('vcApply').hidden,false);
  await send('apply');assert.equal(requests[1].preview_sha256,'trial-check');
  assert.deepEqual(requests[1].changes,requests[0].changes);
  assert.deepEqual(row.control,original);
});
test('tiles and native inputs share one change handler, zero-loss states, validation and cancel',async()=>{
  const {$,button,marker,input,send,requests,label}=await draft();
  button('stopping').click();assert.equal($('vcKind').value,'stopping');
  assert.equal($('vcState').value,'sealed');assert.equal($('vcLoss').value,'0');
  assert.equal($('vcLoss').disabled,true);assert.equal($('vcBasis').value,'');
  assert.match(label.textContent,/完全密闭/);
  input('vcKind','regulator');assert.equal(button('regulator')['aria-pressed'],'true');
  assert.equal($('vcLoss').value,'');assert.equal($('vcLoss').disabled,false);
  assert.equal(marker.textContent,'窗');assert.equal(marker.style.left,'23.75%');
  await assert.rejects(send('preview'),/附加风阻/);
  input('vcLoss','0.2');input('vcState','open');assert.equal($('vcLoss').value,'0');
  input('vcState','throttled');assert.equal($('vcLoss').value,'0.2');
  await assert.rejects(send('preview'),/依据/);
  assert.equal(requests.length,0);
  await send('cancel');assert.equal(button('door')['aria-pressed'],'true');
  assert.equal($('vcLoss').value,'0.081');assert.equal($('vcBasis').value,'教学假设');
});
test('valid percentages follow the number field; invalid, stale or removal states never show a false marker',async()=>{
  const {ui,pin,model,row,marker,input,button,send,label,requests}=await draft();
  for(const v of ['','0','-1','100','101']){
    input('vcPosition',v);assert.equal(marker.hidden,true);
    await assert.rejects(send('preview'),/距设计起点/);
  }
  assert.equal(requests.length,0);
  input('vcPosition','0.001');assert.equal(marker.hidden,false);assert.equal(marker.style.left,'0.001%');
  ui.show(model,row,'c');assert.equal(marker.hidden,true);assert.ok(button('curtain').disabled);
  await send('cancel');ui.show(model,row,pin.live_revision);
  await send('remove');assert.equal(marker.hidden,true);assert.match(label.textContent,/预览拆除/);
  await send('cancel');assert.equal(marker.hidden,false);
});
test('selection, locks and boundaries preserve the native editing restrictions',async()=>{
  const {$,ui,model,button,requests,label,marker}=await draft();
  ui.show(model,model.segments[1],'b');assert.equal(marker.style.left,'50%');assert.match(label.textContent,/待设置/);
  ui.lock(true,true);button('curtain').click();assert.equal($('vcKind').value,'door');
  assert.ok($('vcDoorType').disabled);
  ui.lock(false,false);button('curtain').click();assert.equal($('vcKind').value,'curtain');
  await ui.send('vent_cancel',{});ui.show(model,{...model.segments[1],fixed_flow_m3s:0},'b');
  assert.equal($('vcForm').hidden,true);button('curtain').click();assert.equal(ui.dirty(),false);
  assert.deepEqual(requests,[]);
});
test('the original slider and keyboard pin update the same position and invalidate a pending trial',async()=>{
  const {$,window,ui,row,input,marker,label,send,requests}=await draft();
  window.addEventListener=()=>{};
  for(const file of ['desk_station.js','desk_facility_map.js'])
    vm.runInNewContext(read(file),{window,Event},{filename:file});
  Object.assign(row,{start_m:[0,0,0],end_m:[0,100,0]});
  window.MineFacilityMap({$,view:{draw(){}},read:()=>ui.station()});
  input('vcTrack','35.2');
  assert.equal($('vcPosition').value,'35.2');assert.equal(marker.style.left,'35.2%');
  await send('preview');assert.ok(ui.trial());
  $('vcPin').events.keydown({key:'ArrowRight',preventDefault(){},stopPropagation(){}});
  assert.equal(marker.style.left,'35.3%');assert.match(label.textContent,/拟改/);
  assert.equal(ui.trial(),null);assert.equal($('vcApply').hidden,true);assert.equal(requests.length,1);
});
test('legacy standalone controller runs without the wind enhancements',async()=>{
  const {$,input,ui,requests,send}=await draft({withEditor:false});
  assert.equal($('vcForm').children.length,0);assert.equal($('vcKind').value,'door');
  input('vcPosition','80');assert.equal(ui.dirty(),true);assert.deepEqual(requests,[]);
  input('vcDoorType','automatic');await send('preview');
  assert.equal(requests[0].changes[0].door_type,'automatic');
  assert.match($('vcResult').children[2].children[0].textContent,/自动风门/);
});
test('each type keeps its own state, hidden resistance and evidence with one shared position',async()=>{
  const {$,button,input,requests,ui}=await draft();
  input('vcLoss','0.124');input('vcBasis','原稿修改');input('vcState','open');
  button('regulator').click();
  assert.equal($('vcState').value,'throttled');assert.equal($('vcLoss').value,'');
  assert.equal($('vcBasis').value,'');
  input('vcPosition','35.5');input('vcLoss','0.78');input('vcBasis','调节依据');
  input('vcKind','curtain');assert.equal($('vcLoss').value,'');assert.equal($('vcBasis').value,'');
  input('vcState','raised');input('vcBasis','风帘假设');
  button('stopping').click();input('vcState','leaky');input('vcLoss','8');input('vcBasis','漏风条件');
  for(const [kind,status,loss,basis] of [
    ['door','open','0','原稿修改'],['stopping','leaky','8','漏风条件'],
    ['regulator','throttled','0.78','调节依据'],['curtain','raised','0','风帘假设']
  ]){
    button(kind).click();
    assert.equal($('vcState').value,status);assert.equal($('vcLoss').value,loss);
    assert.equal($('vcBasis').value,basis);assert.equal($('vcPosition').value,'35.5');
  }
  input('vcKind','door');input('vcState','closed');assert.equal($('vcLoss').value,'0.124');
  assert.equal(ui.dirty(),true);assert.match($('vcSelection').textContent,/取消输入.*切换风路/);
  assert.equal(requests.length,0);
});
test('returning to the original type unlocks navigation and keeps alternatives until the next context',async()=>{
  const {$,ui,input,button,send,requests}=await draft();
  button('regulator').click();input('vcLoss','0.5');input('vcBasis','测试风窗');
  await send('preview');assert.match($('vcSelection').textContent,/取消预览/);
  button('door').click();assert.equal(ui.dirty(),false);assert.equal(ui.trial(),null);
  assert.equal($('vcApply').hidden,true);assert.equal($('vcActions').hidden,true);
  assert.equal($('vcLoss').value,'0.081');assert.equal($('vcBasis').value,'教学假设');
  await assert.rejects(send('apply'),/预览/);
  button('regulator').click();assert.equal($('vcBasis').value,'测试风窗');assert.equal(ui.trial(),null);
  button('door').click();input('vcPosition','40');input('vcLoss','2');
  input('vcLoss','0.0810');assert.ok(ui.dirty());
  input('vcPosition','23.750');assert.equal(ui.dirty(),false);
  assert.equal(requests.length,1);
});
test('alternative drafts are discarded on cancel, airway change, applied edit and revision change',async()=>{
  for(const action of ['cancel','switch','revision','apply']){
    const {$,ui,button,input,send,model,row}=await draft();
    button('curtain').click();input('vcLoss','0.4');input('vcBasis','风帘依据');
    if(action==='cancel')await send('cancel');
    if(action==='switch'){button('door').click();ui.show(model,model.segments[1],'b');}
    if(action==='revision'){button('door').click();ui.show(model,row,'c');}
    if(action==='apply'){
      button('door').click();input('vcLoss','0.12');await send('preview');await send('apply');
      ui.show(model,row,'b');
    }
    button('curtain').click();
    assert.equal($('vcLoss').value,'',action);assert.equal($('vcBasis').value,'',action);
  }
});
test('a preview returning after a manual undo cannot resurrect the old ticket',async()=>{
  const {ui,input,send,requests}=await draft();
  input('vcLoss','0.6');const pending=send('preview');input('vcLoss','0.081');
  await assert.rejects(pending,/重新预览/);assert.equal(ui.dirty(),false);assert.equal(ui.trial(),null);
  await assert.rejects(send('apply'),/预览/);assert.equal(requests.length,1);
});
test('a door annotation alone is an edit, independently of state, resistance and evidence',async()=>{
  const {$,ui,pair,label,input,send,requests,row}=await draft();
  const field=$('vcDoorType'),box=pair.children[0];
  assert.equal(box.children[0],field);assert.equal(box.style.gridColumn,'1 / -1');
  assert.equal(box.hidden,false);assert.match(box.textContent,/仅标注/);
  assert.deepEqual(field.children.map(o=>o.value),['unknown','ordinary','automatic','regulating']);
  assert.equal(field.value,'unknown');assert.match($('vcSelection').textContent,/门型待核/);
  input('vcDoorType','ordinary');assert.ok(ui.dirty());assert.match(label.textContent,/普通风门/);
  await send('preview');assert.match($('vcResult').children[2].children[0].textContent,/普通风门 · 关闭有漏风/);
  input('vcDoorType','automatic');assert.equal(ui.trial(),null);assert.equal($('vcApply').hidden,true);
  await assert.rejects(send('apply'),/预览/);
  await send('preview');await send('apply');
  assert.deepEqual(requests[1].changes,[{airway_id:3,kind:'door',door_type:'automatic',state:'closed',
    resistance_ns2_m8:.081,position:.2375,basis:'教学假设'}]);
  assert.deepEqual(requests[2].changes,requests[1].changes);assert.deepEqual(row.control,original);
});
test('explicit clearing, cancellation and removal keep an existing annotation unambiguous',async()=>{
  const {$,ui,input,send,label,requests}=await draft({type:'automatic'});
  assert.equal($('vcDoorType').value,'automatic');assert.equal(ui.dirty(),false);
  assert.match($('vcSelection').textContent,/自动风门/);
  assert.match($('vcList').children[1].children[1].textContent,/自动风门/);
  input('vcDoorType','unknown');await send('preview');
  assert.equal(requests[0].changes[0].door_type,'unknown');
  assert.match($('vcResult').children[2].children[0].textContent,/门型待核/);
  await send('cancel');assert.match(label.textContent,/原稿 · 自动风门/);
  await send('remove');assert.deepEqual(requests[1].changes,[{airway_id:3,kind:'remove'}]);
  assert.match($('vcResult').children[2].children[0].textContent,/拆除自动风门/);
});
test('regulating doors and regulator windows keep separate drafts across state and kind switches',async()=>{
  const {$,pair,ui,input,button,send,label,requests}=await draft({type:'ordinary'});
  input('vcDoorType','regulating');input('vcState','open');
  assert.match(label.textContent,/调节风门 · 开启/);assert.equal($('vcLoss').value,'0');
  button('regulator').click();assert.equal(pair.children[0].hidden,true);assert.ok($('vcDoorType').disabled);
  assert.match(label.textContent,/调节风窗 · 调节中/);
  input('vcLoss','1.3');input('vcBasis','风窗试验');await send('preview');
  assert.ok(!('door_type' in requests[0].changes[0]));
  button('door').click();assert.equal(pair.children[0].hidden,false);assert.equal($('vcDoorType').disabled,false);
  assert.match(label.textContent,/调节风门 · 开启/);assert.equal(ui.trial(),null);
  input('vcState','closed');assert.equal($('vcLoss').value,'0.081');
  input('vcDoorType','ordinary');assert.equal(ui.dirty(),false);
});
test('stale or reversed annotation changes invalidate tickets and reset when moving to a fresh airway',async()=>{
  const {$,ui,row,model,input,send,requests}=await draft({type:'automatic'});
  input('vcDoorType','regulating');const pending=send('preview');input('vcDoorType','automatic');
  await assert.rejects(pending,/重新预览/);assert.equal(ui.dirty(),false);
  input('vcDoorType','ordinary');await send('preview');ui.show(model,row,'changed');
  assert.ok($('vcDoorType').disabled);assert.equal($('vcDoorType').value,'ordinary');
  assert.equal(ui.trial(),null);await assert.rejects(send('apply'),/版本/);
  await send('cancel');assert.equal($('vcDoorType').value,'automatic');
  ui.reset();ui.show(model,model.segments[1],'b');await send('toggle');
  assert.equal($('vcDoorType').value,'unknown');assert.equal(ui.dirty(),false);
  input('vcState','open');input('vcBasis','新门');await send('preview');
  assert.ok(!('door_type' in requests.at(-1).changes[0]));
});
