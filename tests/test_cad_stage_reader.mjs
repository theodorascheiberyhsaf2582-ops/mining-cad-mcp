import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

const url=new URL('../skills/mining-cad/scripts/project_report.js',import.meta.url);
const source=readFileSync(url,'utf8');
function reader(timers=new Set(),window={},document){
  vm.runInNewContext(source,{window,document,
    setTimeout(fn){timers.add(fn);return fn;},clearTimeout(fn){timers.delete(fn);}
  },{filename:'project_report.js'});
  return window.MineReportHome;
}
const {records,same,accept,status,hint,differences,share,twinVertices}=reader();
const workspace='f'.repeat(64);
const ready={key:'a.json',stamp:'a'.repeat(64),stage:'native_ready',reached:'project',teaching:true};
const pending={key:'b.json',stamp:'b'.repeat(64),stage:'needs_inputs',reached:'project'};
const single={name:'甲',report:true,view:'bundle',modelStamp:'101',brief:ready};
const a={name:'甲',key:ready.key,brief:ready,model:true,stamp:'101'};
const b={name:'乙',key:pending.key,brief:pending,model:false,stamp:''};
const group={name:'练习矿',report:true,view:'bundle',reportStages:[a,b],modelStages:['甲']};
const query={workspace_id:workspace,project:group.name,stage:a.name,stamp:ready.stamp};

test('single and grouped reports use separate brief and model versions for each stage',()=>{
  const [one]=records(single),[first,second]=records(group);
  assert.deepEqual({...one},{name:'甲',...ready,model:true,modelStamp:'101',visible:true});
  assert.deepEqual({...first},{...one});
  assert.deepEqual({...second},{name:'乙',...pending,teaching:false,model:false,modelStamp:'',visible:false});
  assert.notEqual(status(first),status(second));
  assert.ok(hint(second).includes(status(second)));
  for(const patch of [{view:'session'},{modelStages:['乙']},{reportStages:[{...a,model:false}]}]){
    const [row]=records({...group,...patch});
    assert.equal(row.model,false);
    assert.equal(row.modelStamp,'');
  }
});

test('an unverified same-name record cannot inherit group credentials or request a preview',()=>{
  for(const brief of [undefined,{...ready,key:'other.json'},{...ready,stamp:'a'.repeat(63)}]){
    const g={...group,brief:ready,reportStages:[{...a,brief}]};
    const [row]=records(g);
    assert.equal(row.key,'');
    assert.equal(row.stamp,'');
    assert.equal(same(row,row),false);
    const p=panel(g);
    assert.doesNotMatch(p.result.innerHTML,/pc-view-stage/);
    assert.equal(p.timers.size,0);
    assert.equal(p.requests.length,0);
  }
});

test('hiding the full model permits a review only and invalidates an earlier selection',()=>{
  const hidden={...group,tabs:{hide:['full']}};
  const [row]=records(hidden),[visible]=records(group);
  assert.equal(row.model,true);
  assert.equal(row.visible,false);
  assert.equal(row.modelStamp,'');
  assert.notEqual(hint(row),hint(visible));
  assert.equal(same(visible,row),false);
  const reply={...query,modelStamp:'',model:null};
  assert.equal(accept(query,row,reply),true);
  assert.equal(accept(query,row,{...reply,model:{layers:[]}}),false);
  assert.match(panel(group).result.innerHTML,/pc-view-stage/);
  assert.doesNotMatch(panel(hidden).result.innerHTML,/pc-view-stage/);
});

test('catalog refresh and preview responses must still identify the selected versions',()=>{
  const [row]=records(group);
  assert.equal(same(row,records(group)[0]),true);
  assert.equal(same(row,undefined),false);
  for(const patch of [{key:'c.json'},{name:'丙'},{stamp:pending.stamp},{modelStamp:'102'}]){
    assert.equal(same(row,{...row,...patch}),false,JSON.stringify(patch));
  }
  const reply={...query,modelStamp:'101',model:{layers:[]}};
  assert.equal(accept(query,row,reply),true);
  assert.equal(accept(query,row,null),false);
  for(const patch of [{workspace_id:'e'.repeat(64)},{project:'别矿'},{stage:'乙'},
    {stamp:pending.stamp},{modelStamp:'102'},{modelStamp:undefined}]){
    assert.equal(accept(query,row,{...reply,...patch}),false,JSON.stringify(patch));
  }
});

test('comparison replies must echo both stage versions including the peer model stamp',()=>{
  const [row]=records(group);
  const peer={stage:b.name,stamp:pending.stamp,modelStamp:''};
  const request={...query,peer};
  const answer={...request,peer:{...peer},modelStamp:'101',model:null};
  assert.equal(accept(request,row,answer),true);
  for(const wrong of [undefined,null,{}, {...peer,stage:'丙'}, {...peer,stamp:ready.stamp},
    {...peer,modelStamp:'102'}, {stage:b.name,stamp:pending.stamp}]){
    assert.equal(accept(request,row,{...answer,peer:wrong}),false,JSON.stringify(wrong));
  }
  assert.equal(accept(request,row,{...answer,modelStamp:'102'}),false);
});

const line=(layer,x,module='ore')=>({module,layer,paths:[[false,[[0,0,0],[x,1,2]]]],solids:[]});
test('layer identity includes module and raw name, and geometry includes paths and mesh faces',()=>{
  const solid=face=>({layer:'网体',paths:[],solids:[[[[0,0,0],[0,1,0],[1,0,0]],[face]]]});
  const left={layers:[line('剖面',1),line('中线',2),solid([0,1,2]),line('边界',3)]};
  const right={layers:[line('剖面',1,'geology'),line('中线',4),solid([0,2,1]),{...line('边界',3),color:'#112233'}]};
  const delta=structuredClone(differences(left,right));
  assert.deepEqual(delta.left,['剖面']);
  assert.deepEqual(delta.right,['剖面']);
  assert.deepEqual(delta.changed.sort(),['中线','网体'].sort());
  assert.deepEqual(delta.same,[[3,3]]);
});

test('duplicates reserve matching geometry before pairing changes and consume each layer once',()=>{
  const layers=xs=>({layers:xs.map(x=>line('重复',x))});
  const left=layers([1,2,3,2]),right=layers([3,2,4]);
  const delta=structuredClone(differences(left,right));
  assert.deepEqual(delta.left,['重复']);
  assert.deepEqual(delta.right,[]);
  assert.deepEqual(delta.changed,['重复']);
  assert.equal(delta.same.length,2);
  assert.deepEqual(delta.same.find(([i])=>i===2),[2,0]);
  assert.ok(delta.same.some(([i,j])=>(i===1||i===3)&&j===1));
  assert.deepEqual([...differences(right,left).right],['重复']);
});

test('shared camera projects the same world point identically across distinct local origins',()=>{
  const window={};
  vm.runInNewContext(readFileSync(new URL('desk_view.js',url),'utf8'),{window},{filename:'desk_view.js'});
  const camera=fields=>Object.assign(Object.create(window.MineView.View.prototype),{w:840,h:560},fields);
  const left=camera({origin:[380000,2800000,420],verts:[4,-2,7],centre:[3,2,-1],
    yaw:-.76,pitch:.37,roll:.25,s:3.5,mode:'free',fitted:false});
  const right=camera({origin:[380100,2799980,400],verts:[-96,18,27,1,2,3]});
  assert.deepEqual(twinVertices(left,right),[4,-2,7,4,-2,7,101,-18,-17]);
  assert.deepEqual(left.verts,[4,-2,7]);
  assert.deepEqual(right.verts,[-96,18,27,1,2,3]);
  share(left,right);
  left.axes();right.axes();
  assert.deepEqual(right.at(right.verts.slice(0,3)),left.at(left.verts));
  assert.deepEqual(right.at([1,2,3]),left.at([101,-18,-17]));
  assert.equal(right.mode,'free');
  assert.equal(right.fitted,false);
  right.centre=[0,0,0];
  share(right,left);
  assert.deepEqual(left.centre,[100,-20,-20]);
});

// Keep the real mount and async branches. Drive the timer and each response independently.
function panel(g,prior){
  const timers=new Set(),requests=[],selected=[],select={};
  const peer={};
  const result={querySelector:s=>s==='#rhPeer'?peer:{}};
  const root={isConnected:true,dataset:{},querySelectorAll:()=>[],
    querySelector:s=>s==='select'?select:result};
  const page={querySelector:()=>root};
  reader(timers).mount(page,{g,workspace,prior,active:()=>true,remember:name=>selected.push(name),
    icon:()=>'',esc:String,btn:id=>'['+id+']',
    fetch:q=>new Promise((resolve,reject)=>requests.push({q:{...q},resolve,reject}))});
  function start(){
    assert.equal(timers.size,1);
    const [run]=timers;
    timers.delete(run);
    const count=requests.length,done=run();
    assert.equal(requests.length,count+1);
    return {...requests[count],done};
  }
  return {page,root,result,timers,requests,selected,start,choose(i){select.value=String(i);select.onchange();},
    compare(i){peer.value=String(i);peer.onchange();}};
}

test('a nonempty review allows comparison and switching stages discards an in-flight comparison',async()=>{
  const p=panel(group),first=p.start();
  first.resolve({...query,modelStamp:'101',model:null,review:{tasks:1,urgent:1,items:[{kind:'核查',title:'井巷'}]}});
  await first.done;
  assert.equal(p.root.dataset.state,'files');
  p.compare(1);
  const other=p.start();
  assert.deepEqual(structuredClone(other.q),{...query,stage:'乙',stamp:pending.stamp,
    peer:{stage:'甲',stamp:ready.stamp,modelStamp:'101'}});
  p.choose(1);
  other.resolve({...other.q,modelStamp:'',model:null});
  await other.done;
  assert.ok(!p.root.dataset.compare);
  assert.equal(p.root.dataset.peer,undefined);
});

test('the installed Windows host can find a visible report action card in empty, single and multi-stage projects',()=>{
  for(const g of [{name:'空项目',report:false},{...group,reportStages:[ready]},group]){
    const {page}=panel(g);
    assert.match(page.innerHTML,/<h1>[^<]+<span>报告建模<\/span><\/h1>/);
    assert.equal((page.innerHTML.match(/\bpc-card\b/g)||[]).length,1);
    assert.match(page.innerHTML,/<div class="rh-act pc-card" role="group" aria-label="报告操作">\[rep-home\]\[rep-blank\]<\/div>/);
  }
});

test('an empty report shelf offers entry actions without selecting or reading a stage',()=>{
  for(const g of [{name:'空项目',report:false},{...group,reportStages:[]}]){
    assert.equal(records(g).length,0);
    const {page,timers,requests,selected}=panel(g);
    assert.match(page.innerHTML,/rep-blank/);
    assert.match(page.innerHTML,/rep-home/);
    assert.deepEqual(selected,[]);
    assert.equal(timers.size,0);
    assert.equal(requests.length,0);
  }
});

test('only the last selection is requested and a stale model version is rejected',async()=>{
  const p=panel(group,'乙');
  p.choose(0);
  assert.deepEqual(p.selected,['乙','甲']);
  const current=p.start();
  assert.deepEqual(current.q,query);
  current.resolve({...query,modelStamp:'102',oversized:true});
  await current.done;
  assert.equal(p.root.dataset.state,'error');
});

test('late success and failure leave the newly selected stage intact',async()=>{
  for(const fail of [false,true]){
    const p=panel(group);
    const old=p.start();
    assert.deepEqual(old.q,query);
    p.choose(1);
    const current=p.start();
    assert.deepEqual(current.q,{...query,stage:'乙',stamp:pending.stamp});
    current.resolve({...current.q,modelStamp:'',model:null});
    await current.done;
    assert.equal(p.root.dataset.state,'files');
    if(fail)old.reject(Error('late'));
    else old.resolve({...old.q,modelStamp:'101',oversized:true});
    await old.done;
    assert.equal(p.root.dataset.state,'files');
  }
});

test('disconnect cancels queued work and prevents in-flight results from writing back',async()=>{
  const queued=panel(single);
  queued.root.disconnect();
  assert.equal(queued.timers.size,0);
  const p=panel(single),request=p.start();
  assert.deepEqual(request.q,{...query,project:single.name});
  p.root.disconnect();
  const state=p.root.dataset.state;
  request.resolve({...request.q,modelStamp:'101',oversized:true});
  await request.done;
  assert.equal(p.root.dataset.state,state);
});

test('only verified native records may substitute report scenes for an absent bundle',()=>{
  const brief={...ready,native:true};
  const [copy]=records({...single,view:'session',brief});
  assert.ok(copy.native&&copy.visible);
  assert.equal(copy.modelStamp,'native:'+brief.stamp);
  const q={...query,project:single.name};
  const reply={...q,modelStamp:copy.modelStamp,model:{native:true,layers:[]}};
  assert.ok(accept(q,copy,reply));
  assert.equal(accept(q,copy,{...reply,model:{layers:[]}}),false);
  const [hidden]=records({...single,view:'session',brief,tabs:{hide:['full']}});
  assert.ok(hidden.model&&!hidden.visible&&!hidden.modelStamp);
  assert.equal(accept(q,hidden,reply),false);
  const [physical]=records({...single,brief});
  assert.ok(physical.visible&&!physical.native);
  assert.equal(physical.modelStamp,single.modelStamp);
  const [absent]=records({...single,view:'session',brief:{...pending,native:true}});
  assert.equal(absent.visible,false);
});

test('overlay shares identical records once and retains both changed geometries in their own order',()=>{
  const row=(layer,x)=>({module:'g',layer,paths:[[false,[[x,2,3]]]],solids:[]});
  const a={layers:[row('主运',1),row('风井',2),row('排水',3)]};
  const b={layers:[row('风井',5),row('主运',1),row('新巷',6)]};
  const plan=reader().overlayPlan(a,b,differences(a,b));
  assert.deepEqual(Array.from(plan,p=>[p.side,p.index]),[['shared',0],['a',1],['a',2],['b',0],['b',2]]);
});

test('snapshot and bundle shortcuts require the right side of one visible stage',()=>{
  const R=reader(),link={key:ready.key,sha256:ready.stamp},brief={...ready,native:true,reached:'session'};
  const base={...group,reportStages:[{...a,brief,reportLink:link},b]};
  const raw={...base,reportStages:[{...a,model:false,brief,snapshotLink:link}]};
  for(const catalog of [base,raw]){
    const [stage]=R.records(catalog);
    assert.equal(R.linkFor(catalog,stage),true);
    for(const page of ['report','full','mine'])assert.equal(R.linkFor({...catalog,tabs:{hide:[page]}},stage),false);
    for(const patch of [{visible:false},{name:'乙'},{key:'missing'},{reached:'project'},{stamp:'0'.repeat(64)},{native:!stage.native}]){
      assert.equal(R.linkFor(catalog,{...stage,...patch}),false);
    }
  }
  const layers=[{layer:'UG_SOL_002'},{layer:'地质_UG_SOL_002'},{layer:'ST_001_SHELL'}];
  assert.equal(R.sourceLayer({}, {layers},{layer:'P0'}),'UG_SOL_002');
  for(const layer of ['P1','P2','P3','U_UG_SOL_001'])assert.equal(R.sourceLayer({},{layers},{layer}),'');
  assert.equal(R.sourceLayer({native:true},{layers},{layer:'U_UG_SOL_002'}),'U_UG_SOL_002');
});

test('layer answer must echo scope, selected stage, source, revision and unique airway ids',()=>{
  const {sameLink}=reader();
  const request={...query,modelStamp:'native:'+query.stamp,layer:'U_UG_SOL_002'};
  const response={...request,sourceLayer:'UG_SOL_002',displayGroup:'巷道实体',airwayIds:[5,6],
                  sessionName:'副本',sessionRevision:'e'.repeat(64)};
  assert.equal(sameLink(request,response),true);
  for(const k of Object.keys(request))assert.equal(sameLink(request,{...response,[k]:'other'}),false);
  for(const patch of [{sessionName:''},{sessionRevision:''},{displayGroup:'采场'},{sourceLayer:'U_UG_SOL_002'},
    ...[[],[2,2],['2'],[-2],[1.1],[0],[null],[1,Number.MAX_VALUE],Array.from({length:251},(_,i)=>i+1)].map(airwayIds=>({airwayIds}))]){
    assert.equal(sameLink(request,{...response,...patch}),false);
  }
});

test('a return marker is one original ENZ edge, never an inferred point or another segment on the same shaft',()=>{
  const {exactAxis}=reader();
  const u=[36542934,2896012,140],v=[36542934,2896012,130],w=[36542934,2896012,120];
  const row={layer:'ACCESS',paths:[[false,[u,v,w]]],solids:[]};
  const model={layers:[row]},s={airway_id:4,axis_layer:'ACCESS',segment:2,start_m:v,end_m:w};
  assert.deepEqual({...exactAxis(model,s)},{a:v,b:w,id:4});
  for(const patch of [{airway_id:0},{axis_layer:''},{segment:1},{segment:3},{segment:true},{start_m:w,end_m:v},
     {start_m:[v[0]+.001,...v.slice(1)]},{end_m:[...w,NaN]}])assert.equal(exactAxis(model,{...s,...patch}),undefined);
  for(const layers of [[row,row],[{...row,module:'geology'}],[{...row,paths:[...row.paths,...row.paths]}]])
    assert.equal(exactAxis({layers},s),undefined);
});

test('short leaders use clear space beside adjacent shafts, reserve controls, and stay in one slot while moving',()=>{
  const {nearby}=reader(),button={offsetHeight:30},width=112;
  const picked={p:[[237,192],[310,207]]};
  const v={chosen:picked,at:p=>p,layers:{drift:true,shaft:true,rock:true},groups:new Map([
    ['drift',{items:[picked,{p:[[237,166],[310,181]]}]}],
    ['shaft',{items:[{p:[[237,48],[237,192]]}]}],
    ['rock',{items:[{faces:[],p:[[286,99],[580,283]]}]}]
  ])};
  const [l,t]=nearby(810,320,274,200,width,v,button);
  assert.ok(l+width<=278&&t>=45&&t+30<=313);
  assert.ok(l+width<=229||t>=215);
  assert.ok(Math.hypot(l+width-274,t+15-200)<115);
  const id=button.slotId;
  assert.deepEqual([...nearby(810,320,275,201,width,v,button)],[l+1,t+1]);
  assert.equal(button.slotId,id);
  v.layers.rock=v.layers.shaft=v.layers.drift=false;v.chosen=null;
  assert.deepEqual([...nearby(810,320,274,200,width,v)],[218,149]);
  for(const x of [-50,15,156,310,700])for(const y of [-4,18,116,200,270]){
    const [left,top]=nearby(332,230,x,y,width);
    assert.ok(left>=7&&left+width<=325&&top>=45&&top+30<=223);
    if(left<80)assert.ok(top+30<=191);
  }
});

test('return endpoints take priority over the projection budget and hidden geometry',()=>{
  const {nearby}=reader(),ends=[[157,88],[157,146]];
  let projections=0;
  const v={at:p=>{projections++;return p;},layers:{dense:true},groups:new Map([
    ['dense',{items:Array(10000).fill({p:[[900,0],[950,1]]})}]
  ])};
  const [l,t]=nearby(332,230,157,117,100,v,{},ends);
  assert.ok(l+100<=145||l>=169||t+30<=76||t>=158);
  assert.ok(projections<=6100);
});

test('a narrow return beside a shaft uses a small free margin before covering a solid',()=>{
  const ends=[[69,100],[112,110]];
  const v={at:p=>p,layers:{model:true},groups:new Map([['model',{items:[
    {p:[[69,48],[69,137]]},{p:[[69,82],[112,92]]},{p:[[69,119],[112,129]]},
    {faces:[],p:[[94,72],[269,190]]}
  ]}]])};
  const [l,t]=reader().nearby(332,230,91,105,96,v,{},ends);
  assert.ok(l>=80&&t>=191&&t+30<=223,`left ${l}, top ${t}`);
});

// Exercise mount, the delayed label lookup and return marker together, without a WebGL dependency.
async function copyPanel({exact=true}={}){
  const timers=new Set(),lookups=[],visits=[],strokes=[],starts=[];
  const element=()=>({style:{},dataset:{},isConnected:true,offsetHeight:30,offsetWidth:110,
    classList:{toggle(){}},setAttribute(k,v){this[k]=v;},append(child){child.parentElement=this;}});
  const meta=element(),back=Object.assign(element(),{textContent:'回副本 · V007 ↗',title:'返回「练习副本」，恢复巷段和视角'});
  const host={...element(),querySelector:()=>element(),querySelectorAll:()=>[]};
  const result={querySelector:s=>s==='.rh-frame'?host:s==='.rh-meta'?meta:element()};
  const root={...element(),querySelectorAll:()=>[],querySelector:s=>s==='#rhResult'?result:s==='.rh-resume'?back:null};
  const start_m=[1200,2130,10],end_m=[1260,2140,10];
  const model={layers:[{layer:'ACCESS',paths:[[false,[start_m,end_m]]]}, {layer:'UG_SOL_002'}],points:2,lines:1,meshes:0};
  let view,go;
  const ctx={save(){},restore(){},beginPath(){},lineTo(){},arc(){},fill(){},
    moveTo(x,y){starts.push([x,y]);},stroke(){strokes.push([this.lineWidth,this.strokeStyle]);}};
  class Preview{
    constructor(el,m,onInfo){
      view=this;
      Object.assign(this,{w:500,h:300,origin:[1000,2000,0],at:p=>p,onInfo,canvas:{addEventListener(){}},
        groups:new Map([['P0',{name:'中心线',items:[]}],['P1',{name:'实体',items:[]}]]),layers:{},el:{closest:()=>null}});
    }
    annotate(){}
    draw(){this.annotate(ctx);}
    pickLayer(layer){
      this.chosen=layer?{key:layer,layer,p:[[200,130],[260,140]],bounds:{mid:[230,135]}}:null;
      this.onInfo(this.chosen);this.draw();
    }
    dispose(){}
  }
  const R=reader(timers,{MineCover:{layerNames:rows=>rows},MineReportView:Preview},{createElement:()=>go=element()});
  const g={...single,brief:{...ready,reached:'session'},reportLink:{key:ready.key,sha256:ready.stamp}};
  const run=()=>{assert.equal(timers.size,1);const [f]=timers;timers.delete(f);return f();};
  R.mount({querySelector:()=>root},{g,workspace,active:()=>true,remember(){},icon:()=>'',esc:String,btn:()=>'',locate:q=>visits.push(q),
    fetch:async q=>({...q,modelStamp:g.modelStamp,model}),
    resume(r,el){el.append(back);return {airway_id:7,axis_layer:'ACCESS',segment:exact?1:2,start_m,end_m};},
    lookup:q=>new Promise(resolve=>lookups.push((airwayIds,patch={})=>resolve({...q,sourceLayer:q.layer,
      displayGroup:'巷道实体',sessionName:'练习副本',sessionRevision:'e'.repeat(64),airwayIds,...patch})))});
  await run();
  assert.equal(root.dataset.state,'model');
  return {root,view,host,meta,back,go,lookups,visits,run,strokes,starts};
}

test('late labels never cross a selection or comparison and verified labels never authorize a later click',async()=>{
  const {view,root,go,lookups,visits,run,strokes}=await copyPanel();
  view.pickLayer('P0');
  const stale=run();
  view.pickLayer('P1');
  lookups[0]([7]);await stale;
  assert.doesNotMatch(go.textContent,/V007/);
  const current=run();lookups[1]([5]);await current;
  assert.equal(go.textContent,'V005 · 进副本 ↗');
  assert.match(go.title,/井巷实体 002.*UG_SOL_002.*练习副本.*V005/);
  assert.equal(go['aria-label'],go.title);
  assert.match(go.style.transform,/^translate\(/);
  assert.deepEqual(strokes.slice(-2),[[3.5,'#102536'],[1.5,'#c5f8ff']]);
  go.onclick();
  assert.equal(visits[0].pending,null);
  assert.equal(visits[0].live(),true);
  view.pickLayer('P0');
  assert.equal(visits[0].live(),false);
  const multi=run();lookups[2]([5,6,7,8]);await multi;
  assert.equal(go.textContent,'4 段 · 选段 ↗');
  assert.match(go['aria-label'],/ACCESS.*练习副本.*V005、V006、V007、V008/);
  view.pickLayer('P1');
  const changed=run();lookups[3]([1],{stage:'其他阶段'});await changed;
  assert.doesNotMatch(go.textContent,/V001/);
  view.pickLayer('P0');
  const late=run();
  root.dataset.compare='loading';view.syncCopy();
  const n=strokes.length;
  lookups[4]([3]);await late;
  view.draw();go.onclick();
  assert.equal(go.hidden,true);
  assert.doesNotMatch(go.textContent,/V003/);
  assert.equal(strokes.length,n);
  assert.equal(visits.length,1);
});

test('return button and leader track the exact local midpoint, withdraw on selection and restore on deselection',async()=>{
  const {view,host,meta,back,go,starts,root}=await copyPanel();
  assert.equal(back.parentElement,host);
  assert.match(back['aria-label'],/ACCESS.*V007.*练习副本/);
  assert.equal(back['aria-label'],back.title);
  assert.deepEqual(starts[0],[230,135]);
  const initial=back.style.transform;
  view.at=([x,y])=>[x+12,y+5];view.draw();
  assert.deepEqual(starts.at(-2),[242,140]);
  assert.notEqual(back.style.transform,initial);
  view.pickLayer('P1');
  assert.equal(back.parentElement,meta);
  assert.equal(back.style.transform,'');
  view.pickLayer(null);
  assert.equal(go.hidden,true);
  assert.equal(back.parentElement,host);
  root.dataset.compare='models';view.syncCopy();
  assert.ok(back.hidden&&go.hidden);
  const missing=await copyPanel({exact:false});
  assert.equal(missing.back.parentElement,missing.meta);
  assert.equal(missing.starts.length,0);
});

test('a subsequent edition binds the first receipt and both current heads without claiming identical axes',()=>{
  const R=reader(),e={first:'a'.repeat(64),revision:'c'.repeat(64),no:2,session:'副本'};
  const a={session:e.session,no:1,head:e.revision,source_sha256:'b'.repeat(64),revision:e.first};
  const b={...a,revision:e.revision,no:e.no},data={mode:'versions',base:a,target:b};
  assert.equal(R.editionReport(e,data),true);
  for(const x of [null,{},...['session','first','revision','no'].map(k=>({...e,[k]:null})),{...e,no:1},{...e,no:'2'},{...e,first:e.revision}]){
    assert.equal(R.editionMatch(e,x),false);assert.equal(R.editionMatch(x,e),false);
    assert.equal(R.editionReport(x,data),false);
  }
  for(const key of ['no','session','head','source_sha256','revision']){
    for(const row of ['base','target'])assert.equal(R.editionReport(e,{...data,[row]:{...data[row],[key]:'other'}}),false);
  }
  for(const patch of [{mode:'draft'},{base:null},{target:null},{mode:'sessions'}])
    assert.equal(R.editionReport(e,{...data,...patch}),false);
});
