'use strict';
// No browser, DOM library or persistent preferences.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const test=require('node:test'),assert=require('node:assert/strict');
const script=new vm.Script(fs.readFileSync(path.join(__dirname,'../skills/mining-cad/scripts/cad_appearance.js'),'utf8'));
const source={symbol:'circle',point:100,width:35,color:'#314d62',fill:'#c5ddf7'};
function form(initial={},key='SELECTED',bindings,src=source){
  const window={},events={},swatch={},hint={},root={isConnected:true,scrollIntoView(){}};
  script.runInNewContext({window});
  const nodes={'.ca-swatch':swatch,'.ca-inherit':hint,'.ca-library':root};
  const host={isConnected:true,dataset:{},classList:{toggle(){}},setAttribute(){},removeAttribute(){},
    querySelector:s=>nodes[s],querySelectorAll:()=>[],addEventListener:(name,fn)=>{events[name]=fn;}};
  const spec={family:'RD-01',framed:true,widths:[35],layers:[{key,label:key,count:1,source:src,bindings}],
    legend:[{key:'SELECTED',layer:'SELECTED',label:'所选中桩',source:{...source,textColor:'#112233'}}]};
  const editor=window.CadAppearance.create(host,{initial:{'RD-01':initial},active:()=>true,busy:()=>false,
    onDirty(){},remember(){},service:async()=>({ok:true,revision:'a',items:[]})});
  const click=data=>events.click({target:{closest:()=>({dataset:data})}});
  const change=(dataset,value)=>events.change({target:{dataset,value,closest:()=>null}});
  editor.ready(spec,false);
  click({inkTab:'layers'});
  return {window,swatch,hint,host,click,change,editor,field:(key,value)=>change({inkField:key,mode:'item'},value)};
}
test('point-only swatches have no stray horizontal line and use the chosen symbol',()=>{
  const {host,swatch,field,editor,click}=form();
  assert.match(host.innerHTML,/data-ink-field="symbol"/);
  assert.match(swatch.innerHTML,/<circle /);
  assert.doesNotMatch(swatch.innerHTML,/<path /);
  for(const [symbol,n] of [['square',4],['diamond',4],['cross',12]]){
    field('symbol',symbol);
    assert.equal(editor.current()['RD-01'].layers.SELECTED.symbol,symbol);
    const path=swatch.innerHTML.match(/<path d="M([^"]+)Z"/)[1];
    assert.equal(path.split(' ').length,n);
    assert.equal(editor.guard(),true);
  }
  click({inkClear:'symbol',mode:'item'});
  assert.match(swatch.innerHTML,/<circle /);
  assert.equal(editor.guard(),false);
});
test('a separately synchronized point legend overrides its layer and inherits size',()=>{
  const {swatch,hint,click}=form({layers:{SELECTED:{symbol:'square',point:160}},
    legend:{items:{SELECTED:{symbol:'diamond',sync:true}}}});
  assert.match(swatch.innerHTML,/M70,5 80,15 70,25 60,15Z/);assert.match(hint.textContent,/图例同步的点符号/);
  click({inkTab:'legend'});
  assert.match(swatch.innerHTML,/M45,5 55,15 45,25 35,15Z/);
  assert.match(hint.textContent,/沿用图层的点大小/);
});
test('linked alias uses actual override, mixed endpoints explain partial sync and protected circles stay round',()=>{
  const ink={legend:{items:{FOCUS_AXIS:{color:'#bb2222',sync:true}}},layers:{FOCUS_NODE:{color:'#8899aa'}}};
  const node=form(ink,'FOCUS_NODE',{FOCUS_AXIS:['color','width','point','symbol','fill']});
  assert.match(node.swatch.innerHTML,/stroke="#bb2222"/);assert.match(node.hint.textContent,/图例同步的线色/);
  const end=form({legend:{items:{GAP_LINE:{color:'#bb2222',sync:true}}}},'ENDPOINT',{'':['color'],GAP_LINE:['color']});
  assert.match(end.hint.textContent,/部分图元的线色/);
  assert.match(end.swatch.innerHTML,/stroke="#314d62"/);
  const fixed=form({},'CENTER',undefined,{point:100,width:35,color:'#221111'});
  assert.doesNotMatch(fixed.host.innerHTML,/data-ink-field="symbol"/);
  assert.match(fixed.swatch.innerHTML,/<circle /);
});
test('optional transfer mounts when open; importing selects but never auto-applies a symbol preset',async()=>{
  const {window,click,editor,swatch}=form();
  let hooks;
  window.CadStyleTransfer={mount(_root,h){hooks=h;}};
  await click({inkAction:'library'});assert.equal(hooks.scope,'layers');assert.ok(hooks.alive());
  hooks.imported({revision:'n',items:[{scope:'layers',name:'D',data:{SELECTED:{symbol:'diamond'}}}]},'D');
  assert.equal(editor.guard(),false);assert.match(swatch.innerHTML,/<circle /);
  click({inkAction:'load'});assert.equal(editor.current()['RD-01'].layers.SELECTED.symbol,'diamond');
  assert.equal(editor.guard(),true);assert.match(swatch.innerHTML,/<path /);
});
