import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

// Run the viewer's own event handlers with a tiny DOM and deterministic ray hits.
// No timing dependency, WebGL driver, external files or workbench session required.
const src=readFileSync(new URL('../skills/mining-cad/scripts/yunxiu/viewer.js',import.meta.url),'utf8');
function section(from,to){
  const start=src.indexOf(from),end=src.indexOf(to,start+1);
  assert.ok(start>=0&&end>start,from);
  return src.slice(start,end);
}
const handlers=[
  section('const axisID=', '\n'),
  section('function setupLookup()', 'if(!embedded)$(\'full\')'),
  section('function setObject(', 'function unselect('),
  section('function select(id,', 'function frameSelected('),
  section('const pts=new Map();', "cv.addEventListener('wheel'"),
].join('\n');
function viewer(){
  const items=[
    {id:'V011',axis:11,name:'主井北段',nodes:['K1','K2']},
    {id:'V001',axis:1,name:'主井南段',nodes:['K2','K3']},
    {id:'V010',axis:10,name:'主井联络',nodes:['K2','F7']},
    {id:'A01',name:'井口',level:760},
  ];
  const st={id:null},attrs={},query={focus(){},setAttribute(k,v){attrs[k]=v},removeAttribute(k){delete attrs[k]}};
  const coord={},cv={setPointerCapture(){}},search={},lookup={showModal(){}};
  const picked=[],frames=[],get=id=>({visible:true,userData:items.find(m=>m.id===id)});
  let time=0;
  const options={
    set innerHTML(html){
      this.rows=Array.from(html.matchAll(/<button [^>]*id="([^"]+)"[^>]*data-find="([^"]+)"/g),([,id,code])=>({
        id,code,classList:new SetWithRemove(),setAttribute(k,v){this[k]=v},scrollIntoView(){},
        click(){picked.push(code);ctx.select(code,true)},
      }));
    }
  };
  class SetWithRemove extends Set{remove(k){this.delete(k)}}
  const ctx={
    items,st,cv,get,groups:{},meta:id=>get(id).userData,projected:null,comparison:null,
    $:id=>({query,coord,search,options,lookup})[id],all:(_,el)=>el.rows,
    small:()=>false,updateAll(){},frameSelected(){frames.push(st.id)},
    at:e=>[e.x,50],performance:{now:()=>time},unmapped:x=>x,fixed:(n,d)=>n.toFixed(d),
    hit:e=>({object:{userData:get(e.id).userData,worldToLocal:p=>p},point:{clone:()=>[e.x,3,7]}}),
  };
  vm.runInNewContext(handlers,ctx);
  search.onclick();
  function type(value,isComposing=false){query.value=value;query.oninput({isComposing})}
  function press(key,flags={}){query.onkeydown({key,preventDefault(){},stopPropagation(){},...flags})}
  function tap(id,x,t){
    time=t;
    const e={id,x,pointerId:1,button:0};
    cv.onpointerdown(e);cv.onpointerup(e);
  }
  function active(){
    const rows=options.rows.filter(row=>row['aria-selected']==='true');
    assert.ok(rows.length<=1);
    assert.equal(rows[0]?.id,attrs['aria-activedescendant']);
    if(rows[0])assert.ok(rows[0].classList.has('active'));
    return rows[0]?.code;
  }
  return {type,press,tap,active,picked,frames,coord,st,query};
}
test('fullwidth identifiers, exact priority, partial names and multi-term node lookup',()=>{
  const v=viewer();
  for(const q of ['Ｖ００１','ｖ１','V1','001','Ｓ０００１','主井 Ｆ７','井口 ７６０']){
    v.type(q);
    assert.equal(v.active(),q.includes('Ｆ')?'V010':q.includes('井口')?'A01':'V001',q);
  }
});
test('ambiguous results require a choice, arrows wrap and Enter uses the highlighted row',()=>{
  const v=viewer();
  v.type('主井');v.press('Enter');assert.deepEqual(v.picked,[]);
  v.press('ArrowUp');assert.equal(v.active(),'V010');
  v.press('ArrowDown');assert.equal(v.active(),'V011');
  v.press('ArrowDown');assert.equal(v.active(),'V001');
  v.press('Enter');assert.deepEqual(v.picked,['V001']);
  v.type('无此对象');v.press('ArrowDown');v.press('Enter');
  assert.equal(v.active(),undefined);assert.deepEqual(v.picked,['V001']);
});
test('input method and held confirmation keys never commit an unintended object',()=>{
  const v=viewer();
  v.type('V001');v.type('V010',true);
  v.press('ArrowDown',{keyCode:229});assert.equal(v.active(),'V001');
  v.query.oncompositionend();assert.equal(v.active(),'V010');
  for(const flags of [{isComposing:true},{keyCode:229},{repeat:true},{ctrlKey:true},{metaKey:true},{altKey:true}]){
    v.press('Enter',flags);
  }
  assert.deepEqual(v.picked,[]);
  v.press('Enter');assert.deepEqual(v.picked,['V010']);
});
test('a new search target clears coordinates from the previous ray hit',()=>{
  const v=viewer();
  v.tap('A01',100,0);assert.match(v.coord.textContent,/^E 100\.0/);
  v.type('Ｖ００１');v.press('Enter');
  assert.equal(v.st.id,'V001');assert.equal(v.coord.textContent,'ENZ · 米');
});
test('two nearby objects within 420 ms never share a double click or a coordinate',()=>{
  const v=viewer();
  v.tap('V011',100,0);v.tap('V001',105,90);
  assert.equal(v.st.id,'V001');assert.match(v.coord.textContent,/^E 105\.0/);
  assert.deepEqual(v.frames,[]);
  v.tap('V001',106,140);assert.deepEqual(v.frames,['V001']);
  v.tap('V001',106,560);v.tap('V001',119,580);
  assert.deepEqual(v.frames,['V001']);
});
