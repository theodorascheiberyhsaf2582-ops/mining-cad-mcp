// Run the dialog's real key and click handlers against an in-memory transport.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const read=name=>readFileSync(new URL('../skills/mining-cad/scripts/'+name,import.meta.url),'utf8');
const html=read('realtime.html'),script=new vm.Script(read('desk_realtime.js'));
const fields=['rtW','rtH','rtK','rtSE','rtSN','rtSZ','rtEE','rtEN','rtEZ'];
const settle=()=>new Promise(setImmediate);

async function dialog(){
  const nodes=new Map(),calls=[];
  const $=id=>{assert.ok(nodes.has(id),id);return nodes.get(id);};
  class Element{
    dataset={};events={};open=false;disabled=false;
    constructor(tag=''){this.tagName=tag.toUpperCase();}
    set id(value){this.name=value;nodes.set(value,this);}
    get id(){return this.name;}
    get valueAsNumber(){return Number(this.value);}
    addEventListener(type,fn){this.events[type]=fn;}
    append(){} replaceChildren(){} setAttribute(){}
    querySelector(){return new Element();}
    querySelectorAll(){return [];}
    showModal(){this.open=true;}
    close(){this.open=false;}
    closest(){return this;}
    click(){if(!this.disabled)$('rt').events.click({target:this});}
  }
  for(const [raw,tag,id] of html.matchAll(/<(\w+)\b[^>]*\bid="(\w+)"[^>]*>/g)){
    const node=new Element(tag);
    node.id=id;node.dataset.rt=raw.match(/data-rt="(\w+)"/)?.[1];
  }
  nodes.set('yxCase',new Element());
  const window={MineFacilities:()=>({dirty:()=>false,reset(){},lock(){},show(){}}),MineSavedFlows:()=>({update(){}})};
  script.runInNewContext({window,document:{createElement:t=>new Element(t)},Option:Element,setTimeout(){},clearTimeout(){}});
  const ref={session:'模拟',revision:'a'},state={...ref,live_revision:'b',seq:0,no:1,events:[],affected:[],
    files:{phase:'off'},solidcraft:{phase:'off'},model:{segments:[{airway_id:1,start_node:'A',end_node:'B',
      start_m:[0,0,1],end_m:[10,0,1],width_m:3,height_m:4,k_kg_m3:0.01,length_m:10,vent_area_m2:12}]}};
  class View{mine(){} focus(){} followMine(){return [];}}
  async function call(method,args){
    calls.push(method);
    if(method==='live_preview')return {...state,ok:true,preview:true,affected:[1]};
    if(method==='live_edit')return {...state,seq:1,live_revision:'c'};
    assert.equal(method,'live_state');
    return state;
  }
  await window.MineRealtime({$,call,View,flow:()=>0}).open(ref,1);
  function key(id,options={}){
    const e={key:'Enter',target:$(id),preventDefault(){this.defaultPrevented=true;},...options};
    $('rtForm').events.keydown(e);
    return !!e.defaultPrevented;
  }
  function change(id){$(id).value=String($(id).valueAsNumber+1);$('rtForm').events.input();}
  return {$,calls,key,change};
}

test('Enter in all nine numeric fields only previews and never toggles a shown preview off',async()=>{
  const {$,calls,key,change}=await dialog();
  for(const [i,id] of fields.entries()){
    change(id);
    assert.equal($('rtApply').disabled,false);
    assert.ok(key(id));
    await settle();
    key(id);
    await settle();
    assert.deepEqual(calls,['live_state',...Array(i+1).fill('live_preview')],id);
    assert.equal($('rtView').dataset.preview,'true',id);
  }
});

test('composition, repeat, modified Enter and disabled preview cannot submit',async()=>{
  const {$,calls,key,change}=await dialog();
  key('rtW');
  change('rtW');
  for(const options of [{isComposing:true},{keyCode:229},{key:'Tab'}])assert.equal(key('rtW',options),false);
  for(const flag of ['repeat','altKey','ctrlKey','shiftKey','metaKey','defaultPrevented'])key('rtW',{[flag]:true});
  $('rtPreview').disabled=true;
  key('rtW');
  await settle();
  assert.deepEqual(calls,['live_state']);
});

test('explicit update button retains native keyboard activation and click submission',async()=>{
  const {$,calls,key,change}=await dialog();
  change('rtSZ');
  assert.equal(key('rtApply'),false);
  assert.deepEqual(calls,['live_state']);
  $('rtApply').click();
  await settle();
  assert.deepEqual(calls,['live_state','live_edit']);
});
