// Run the regular inspector and the shared draft dialog with synthetic data only.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const read=name=>readFileSync(new URL('../skills/mining-cad/scripts/'+name,import.meta.url),'utf8');
const desk=read('desk.js');
function part(start,end){
  const a=desk.indexOf(start),b=desk.indexOf(end,a);
  assert.ok(a>=0&&b>a,start);
  return desk.slice(a,b);
}
const detailScript=new vm.Script([
  read('mine_profile.js'),read('project_segments.js'),
  part('const esc=',"for(const el of document.querySelectorAll('i[data-i]')"),
  part('function drawMineProfile()', 'function mountWindInspector('),
  part('function mineDetails()', 'function bindOriginal('),
  part('function draftGuard()', 'async function loadSession('),
  part('function quantities(', 'function pageMode('),
  part('function act(el)',"on(document,'click'"),
  part("on(document,'input'","on(document,'change'")
].join('\n'));

function inspector(){
  const s={airway_id:1,shape:'rectangle',width_m:4,height_m:3,length_m:10,k_kg_m3:.01,
    mesh_area_m2:12,prism_m3:120,independent_m3s:2,saved_m3s:3,
    section_xy_mm:[[-2000,0],[2000,0],[2000,3000],[-2000,3000]]};
  const width={dataset:{edit:'width_m'},value:'4',get valueAsNumber(){return Number(this.value);},
    parentElement:{classList:{toggle(){}}}};
  const labels=[],inputs={width_m:width,height_m:{valueAsNumber:3},mineProfile:{},
    editValues:{classList:{contains:()=>false},querySelectorAll:()=>[width]},
    detail:{querySelectorAll:q=>q==='.mp-basis'?labels:[width]},
    draftDiff:{append(){},replaceChildren(){}},editControls:{querySelectorAll:()=>[]},editHint:{},
    dialog:{classList:{add(){}}},reason:{value:''}};
  const ctx={
    window:{MineView:{airwayName:()=>'段一',airwaySubtitle:()=>'',segmentReading:()=>({source:'存档'})},
      MineMove:{lineSurvey:()=>({distance:10,rise:0})},MineQuantities:{mount(_,data,hooks){ctx.hooks=hooks;}}},
    document:{createElement:()=>({dataset:{},setAttribute(){}})},on(_,key,fn){ctx[key]=fn;},
    $:id=>inputs[id],activeRow:()=>s,session:{session:'合成',revision:'head',state:'clean',no:3},
    model:{kind:'network'},kind:'mine',selected:1,snapshot:false,latest:false,busy:false,draft:false,
    examples:{reverse:()=>''},home:null,hub:null,windInspector:true,view:{draw(){}},
    flow:()=>s.saved_m3s,number:(v,n)=>v.toFixed(n),tint:()=>'red',mayTest:()=>false,adjacent:()=>'',
    bindOriginal(){},mountWindInspector(){},cadList(){},revealMineDimensions(){},
    mover:{current:()=>false},run:(_,fn)=>fn(),modal:(title,html)=>{ctx.modalText=title+html;},
    call:(method,args)=>{ctx.request={method,...args};return {source:{head:'head',no:3}};}
  };
  detailScript.runInNewContext(ctx);
  ctx.mineDetails();
  for(const m of inputs.detail.innerHTML.matchAll(/<span class="mp-basis" hidden>([^<]+)<\/span>/g))
    labels.push({hidden:true,text:m[1]});
  const change=value=>{width.value=value;ctx.input({target:width});};
  return {ctx,inputs,s,labels,change};
}

test('profile uses input area while wind and quantities stay visibly pinned to the saved version',()=>{
  const {s,inputs,change,labels}=inspector();
  const base=structuredClone(s);
  assert.ok(labels.length&&labels.every(x=>x.hidden));
  change('5');
  assert.match(inputs.mineProfile.innerHTML,/输入轮廓面积.*15\.000 m².*本版轮廓 12\.000 m²/);
  assert.match(inputs.detail.innerHTML,/VSM 存档.*3\.000000 m³\/s.*独立试算.*2\.000000 m³\/s/);
  assert.match(inputs.detail.innerHTML,/断面积.*12\.00 m².*直棱柱体积.*120\.00 m³/);
  assert.equal(labels.filter(x=>x.text.includes('风量未按当前输入重算')).length,3);
  assert.ok(labels.some(x=>x.text.includes('按已保存断面计量')));
  assert.ok(labels.every(x=>!x.hidden&&x.text.includes('第 3 版')));
  change('');
  assert.match(inputs.mineProfile.innerHTML,/本版原值.*12\.000 m²/);
  assert.ok(labels.every(x=>!x.hidden));
  change('4');
  assert.ok(labels.every(x=>x.hidden));
  assert.deepEqual(s,base);
});

test('the detail button inspects only the saved quantity version and preserves draft inputs',async()=>{
  const {ctx,inputs,change}=inspector(),open=()=>ctx.act({dataset:{do:'quantities'}});
  change('5');
  await open();
  assert.deepEqual(ctx.request,{method:'quantities',session:'合成',revision:'head',revision_no:3,solidcraft:false});
  assert.match(ctx.modalText,/第 3 版.*只读复核已保存版本.*尚未计入/);
  const node={};
  ctx.hooks.actions(node);
  assert.equal(node.textContent,'已保存版 · 只读');
  assert.equal(ctx.hooks.jump,undefined);
  assert.equal(inputs.width_m.value,'5');
  assert.equal(ctx.draft,true);
  assert.throws(()=>ctx.quantities(2,false,true),/仅可查看/);
  assert.throws(()=>ctx.quantities(null,true,true),/仅可查看/);
  ctx.mover.current=()=>true;
  assert.throws(open,/退出移动/);
  ctx.mover.current=()=>false;
  ctx.call=()=>({source:{head:'new',no:3}});
  await assert.rejects(open(),/计量版本发生变化/);
});
