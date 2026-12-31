// Real dialog handlers, a polling clock and an in-memory shared draft.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const read=name=>readFileSync(new URL('../skills/mining-cad/scripts/'+name,import.meta.url),'utf8');
const html=read('realtime.html'),script=new vm.Script(read('desk_realtime.js'));
const ref={session:'模拟风网',revision:'published'};
async function dialog(){
  const nodes=new Map(),buttons=new Map(),writes=[];
  const $=k=>{assert.ok(nodes.has(k),k);return nodes.get(k);};
  class Element{
    dataset={};events={};open=false;disabled=false;
    addEventListener(k,f){this.events[k]=f;}
    append(){} replaceChildren(){} setAttribute(){} focus(){}
    querySelector(q){return buttons.get(q.match(/^\[data-rt=(\w+)\]$/)?.[1])||new Element();}
    querySelectorAll(){return [];}
    showModal(){this.open=true;}
    close(){this.open=false;}
    get valueAsNumber(){return Number(this.value);}
    set id(key){nodes.set(key,this);}
    closest(){return this;}
  }
  for(const [raw] of html.matchAll(/<[a-z][^>]*>/gi)){
    const n=new Element(),id=raw.match(/\bid="(\w+)"/)?.[1],act=raw.match(/data-rt="(\w+)"/)?.[1];
    if(id)nodes.set(id,n);
    if(act){n.dataset.rt=act;buttons.set(act,n);}
    n.hidden=/\bhidden\b/.test(raw);
  }
  nodes.set('yxCase',new Element());
  const state={...ref,no:2,live_revision:'step0',seq:0,events:[],dirty:true,can_undo:true,affected:[1],
    solidcraft:{phase:'off'},files:{phase:'off'},model:{segments:[{airway_id:1,start_node:'A',end_node:'B',
      start_m:[0,0,1],end_m:[10,0,1],width_m:4,height_m:3,k_kg_m3:.01,length_m:10,vent_area_m2:12}]}};
  function change(source,axis=1){
    state.live_revision='step'+(++state.seq);
    state.events.push({seq:state.seq,source,count:1,changed:[axis],values:[],time:'2026-01-01T00:00:00Z'});
    state.events=state.events.slice(-6);
  }
  change('desk');
  let tick;
  const window={MineSavedFlows:()=>({update(){}}),MineFacilities:()=>({
    dirty:()=>false,reset(){},lock(){},show(){},
    async send(action,pin){
      assert.equal(action,'vent_apply');
      assert.equal(pin.live_revision,state.live_revision);
      change('facilities');
      return {...structuredClone(state),preview:{rows:[{}]}};
    }
  })};
  script.runInNewContext({window,document:{createElement:()=>new Element()},Option:Element,
    setTimeout:f=>tick=f,clearTimeout:()=>{tick=null;}});
  class View{mine(){} focus(){} followMine(){return [];}}
  async function call(method,args){
    if(method==='live_state')return {...structuredClone(state),same:args.since===state.live_revision};
    writes.push({method,...args});
    if(args.live_revision!==state.live_revision)throw Error('草稿已更新，本次未覆盖。');
    if(method==='live_publish')return {session:args.new_session};
    assert.equal(method,'live_undo');
    change('undo');
    return structuredClone(state);
  }
  await window.MineRealtime({$,call,View,flow:()=>0}).open(ref,1);
  async function press(act){
    const target=buttons.get(act);
    assert.ok(!target.disabled,act);
    $('rt').events.click({target});
    await new Promise(setImmediate);
  }
  return {$,press,writes,change,poll:()=>tick(),buttons,state};
}

test('cancelled branch text survives on the same draft only, including after a facility change',async()=>{
  const {$,press,writes}=await dialog();
  await press('branch');
  $('rtName').value='方案甲';$('rtReason').value='修改宽度';
  await press('cancel');
  await press('branch');
  assert.equal($('rtReason').value,'修改宽度');
  await press('cancel');
  await press('vent_apply');
  assert.match($('rtFlash').textContent,/第 2 步已应用/);
  await press('branch');
  assert.equal($('rtName').value,'');assert.equal($('rtReason').value,'');
  $('rtName').value='方案乙';$('rtReason').value='调整风门';
  await press('publish');
  assert.deepEqual(writes,[{method:'live_publish',...ref,live_revision:'step2',new_session:'方案乙',reason:'调整风门'}]);
});

test('remote changes lock the open branch form and invalidate its text on reopening',async()=>{
  const {$,press,writes,change,poll,buttons}=await dialog();
  await press('branch');
  $('rtName').value='旧方案';$('rtReason').value='原依据';
  change('mcp');await poll();
  assert.equal(buttons.get('publish').disabled,true);
  assert.match($('rtFlash').textContent,/草稿已更新/);
  await press('cancel');await press('branch');
  assert.equal($('rtName').value,'');assert.equal($('rtReason').value,'');
  assert.deepEqual(writes,[]);
});

test('a shared undo targets the displayed step, clears obsolete feedback and rechecks the head',async()=>{
  const {$,press,writes,change,poll}=await dialog();
  await press('vent_apply');
  assert.match($('rtUndo').title,/第 2 步.*通风设施/);
  change('solidcraft',2);await poll();
  assert.equal($('rtFlash').hidden,true);
  await press('undo');
  assert.match($('rtQuestion').textContent,/共享草稿.*第 3 步.*SolidCraft.*V002.*所有跟随窗口/);
  assert.deepEqual(writes,[]);
  change('mcp',3);await poll();
  assert.equal($('rtConfirm').hidden,true);
  assert.match($('rtFlash').textContent,/取消本次确认/);
  await press('yes'); // a delayed event from the dismissed confirmation
  assert.deepEqual(writes,[]);
  await press('undo');
  assert.match($('rtQuestion').textContent,/第 4 步.*MCP.*V003/);
  await press('yes');
  assert.deepEqual(writes,[{method:'live_undo',...ref,live_revision:'step4'}]);
  await press('undo');
  assert.match($('rtQuestion').textContent,/第 3 步.*SolidCraft.*V002/);
  await press('cancel');
  assert.equal(writes.length,1);
});

test('a change before polling cannot silently retarget the pending undo',async()=>{
  const {$,press,writes,change}=await dialog();
  await press('undo');
  change('ventsim');
  await press('yes');
  assert.deepEqual(writes,[{method:'live_undo',...ref,live_revision:'step1'}]);
  assert.match($('rtFlash').textContent,/未覆盖/);
});

test('a truncated undo history never misidentifies a previous undo as its next target',async()=>{
  const {$,press,change,poll,state}=await dialog();
  for(let i=0;i<6;i++)change('facilities');
  for(let i=0;i<6;i++)change('undo');
  await poll();await press('undo');
  assert.match($('rtQuestion').textContent,/超出最近记录/);
  assert.doesNotMatch($('rtQuestion').textContent,/V001/);
  state.files={phase:'conflict',active:true};
  await poll();
  assert.equal($('rtYes').disabled,true);
});
