import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

const window={addEventListener(){}};
const context=vm.createContext({window,AbortController,devicePixelRatio:1,
  ResizeObserver:class {observe(){} disconnect(){}},cancelAnimationFrame(){}});
for(const file of ['project_cover.js','project_landing.js','desk_marks.js']){
  const url=new URL('../skills/mining-cad/scripts/'+file,import.meta.url);
  vm.runInContext(readFileSync(url,'utf8'),context,{filename:file});
}
const {hitPreview,previewId,preview}=window.MineCover;
const {contains,resumeCandidate}=window.MineLanding;
const {storage,recent,camera,present}=window.MineMarks;

test('overlapping airways use depth at the pointer and cycle through original IDs',()=>{
  const path=(id,z0,z1,y=0)=>({id,z0,z1,a:[0,y],b:[100,y],thick:4});
  const paths=[path(93,0,10),path(42,10,0),path(7,100,100,4)];
  const hits=x=>Array.from(hitPreview(paths,x,0));
  assert.deepEqual(hits(20),[42,93,7]);
  assert.deepEqual(hits(50),[42,93,7]);
  const stack=hits(80);
  assert.deepEqual(stack,[93,42,7]);
  assert.equal(previewId(stack,42,false),93);
  assert.equal(previewId(stack,93,true),42);
  assert.equal(previewId(stack,7,true),93);
  assert.equal(previewId(stack,999,true),93);
  assert.equal(previewId([],42,true),null);
});

test('point projections respect stroke width and never invent IDs for invalid rows',()=>{
  const paths=[0,-1,'5',2.5,undefined,2**53,81].map(id=>({
    id,a:[4,5],b:[4,5],thick:16,z0:1,z1:1
  }));
  assert.deepEqual([...hitPreview(paths,4,5)],[81]);
  assert.deepEqual([...hitPreview(paths,4,15)],[81]);
  assert.deepEqual([...hitPreview(paths,4,17)],[]);
});

const entry={session:'东翼 A12',revision:'r2',no:12};
const group={name:'甲矿',sessions:[entry.session],view:'session'};
const outline={workspace_id:'A',revision:entry.revision,total:2,nodes:3,ids:[81,9],
  lines:[[0,0,0,10,0,0,3,3],[10,0,0,20,0,0,3,3]]};

function panel(){
  // A collapsed canvas skips painting while still exercising preview setup and teardown.
  const canvas={clientWidth:0,clientHeight:0,dataset:{},addEventListener(){}};
  const hint={removeAttribute(name){delete this[name];}};
  const controls={canvas,'.hp-caption':hint,'.hp-turn':{addEventListener(){}}};
  const root={isConnected:true,dataset:{},querySelector:s=>controls[s]||null};
  return {root,hint,canvas,home:{workspace_id:'A'}};
}

test('late success and failure cannot replace the newer preview or clear its selection',async()=>{
  for(const fail of [false,true]){
    const {root,hint,canvas,home}=panel();
    let settle;
    const delayed=new Promise((resolve,reject)=>{
      settle=()=>fail?reject(Error('late')):resolve({...outline,total:99});
    });
    const first=preview(root,group.name,entry,()=>delayed,home);
    assert.equal(root.dataset.ready,'loading');
    canvas.dataset.hover='true';
    root.dataset.selected='9';
    await preview(root,group.name,{...entry,session:'西翼'},async()=>outline,home);
    assert.equal(root.dataset.ready,'true');
    assert.equal(canvas.dataset.hover,undefined);
    assert.equal(root.dataset.selected,'');
    const caption=hint.textContent;
    root.dataset.selected='81';
    settle();
    await first;
    assert.equal(root.dataset.ready,'true');
    assert.equal(hint.textContent,caption);
    assert.equal(root.dataset.selected,'81');
  }
});

test('preview rejects missing, malformed, duplicate and mismatched IDs and retries the same key',async()=>{
  for(const ids of [undefined,null,false,0,'','81,9',[],[81],[81,81],[81,0],[81,-1],[81,1.5],[81,'9'],[81,2**53]]){
    const bad={...outline,ids};
    if(ids===undefined)delete bad.ids;
    await checkRetry(bad,'ids='+JSON.stringify(ids));
  }
});

test('a mismatched workspace or revision and an empty preview cannot poison the cache',async()=>{
  for(const patch of [{workspace_id:'B'},{revision:'r1'},{lines:[],ids:[]}]){
    await checkRetry({...outline,...patch},JSON.stringify(patch));
  }
});

test('malformed and oversized centre-line samples are rejected even with matching IDs',async()=>{
  const line=outline.lines[0];
  for(const row of [null,line.slice(1),[...line,0],[NaN,...line.slice(1)],['0',...line.slice(1)]]){
    await checkRetry({...outline,lines:[line,row]},JSON.stringify(row));
  }
  const ids=Array.from({length:1401},(_,i)=>i+1);
  await checkRetry({...outline,ids,total:ids.length,lines:ids.map(()=>line)},'oversized sample');
});

async function checkRetry(bad,label){
  const {root,home}=panel();
  let calls=0;
  const call=async()=>++calls===1?bad:outline;
  await preview(root,group.name,entry,call,home);
  assert.equal(root.dataset.ready,'error',label);
  await preview(root,group.name,entry,call,home);
  assert.equal(root.dataset.ready,'true',label);
  assert.equal(calls,2,label);
}

test('preview requests preserve project ownership and revalidate after refreshing the catalog',async()=>{
  const {root,home}=panel(),requests=[];
  const call=async(method,{outline:request})=>{
    requests.push({method,...request});
    return outline;
  };
  await preview(root,group.name,entry,call,home);
  await preview(root,group.name,entry,call,home);
  await preview(root,'乙矿',entry,call,home);
  await preview(root,group.name,entry,call,{...home});
  const spec={method:'desk_nav',workspace_id:'A',project:group.name,...entry};
  assert.deepEqual(requests,[spec,{...spec,project:'乙矿'},spec]);
  assert.equal(root.dataset.ready,'true');
});

test('search folds full-width input and requires every term across session, type and version',()=>{
  const match=query=>contains(entry,query,'通风网络');
  assert.ok(match(' 第１２版　ａ１２  通风  东翼 '));
  assert.ok(match('　 '));
  assert.ok(contains({...entry,session:'Ａ１２'},'a12','通风网络'));
  assert.equal(match('东翼 第１３版'),false);
  assert.equal(match('Ａ１２ 西翼'),false);
});

test('resume requires a current project member, exact revision and safe airway number',()=>{
  const ref={project:group.name,workspace:'A',item:entry.session,revision:entry.revision,selection:81};
  const foreign={...entry,session:'西翼'};
  const candidate=patch=>resumeCandidate('A',group,[foreign,entry],{...ref,...patch});
  assert.equal(candidate({}),entry);
  for(const patch of [{workspace:'B'},{project:'乙矿'},{item:foreign.session},{revision:'r1'},
    {selection:0},{selection:2**53},{selection:'81'},{selection:1.2}]){
    assert.equal(candidate(patch),null,JSON.stringify(patch));
  }
  assert.equal(resumeCandidate('A',group,[],ref),null);
  assert.equal(resumeCandidate('',group,[entry],{...ref,workspace:''}),null);
});

function save(bank,name,{work='A',project=group.name,stage=project,session=entry.session,
                         revision=entry.revision,module=null,slot=0}={}){
  const scope=[work,project,JSON.stringify([stage,session]),module];
  const scene={model:{sessionRevision:revision,version:name,layers:[]},bounds:{lo:[0,0,0],hi:[1,1,1]}};
  storage(bank,scope,scene)[slot]={name};
}

test('recent marks keep the newest visible slot per module within the current session revision',()=>{
  const bank=new Map();
  save(bank,'old');save(bank,'second',{slot:1});save(bank,'new');
  save(bank,'ore',{module:'ore'});save(bank,'hidden',{module:'geology'});
  save(bank,'elsewhere',{work:'B'});save(bank,'foreign',{project:'乙矿',stage:group.name});
  save(bank,'stale',{revision:'r1'});save(bank,'wrong stage',{stage:'一期'});
  save(bank,'other session',{session:'西翼'});save(bank,'bundle',{session:''});
  const names=(...tabs)=>Array.from(recent(bank,'A',group,new Set(tabs),[entry]),m=>m.frame.name);
  assert.deepEqual(names('full','m-ore'),['ore','new','second']);
  assert.deepEqual(names('m-ore'),['ore']);
  assert.deepEqual(names(),[]);
});

test('bundle marks stay within available model stages and exclude session marks',()=>{
  const bank=new Map(),bundle={...group,view:'bundle',modelStages:['一期','二期']};
  save(bank,'first',{stage:'一期',session:''});save(bank,'second',{stage:'二期',session:''});
  save(bank,'removed',{stage:'三期',session:''});save(bank,'session',{stage:'一期'});
  const marks=recent(bank,'A',bundle,new Set(['full']),[entry]);
  assert.deepEqual(Array.from(marks,m=>m.frame.name),['second','first']);
});

test('current mark follows resized camera, cut, pin, X-ray and selected object',()=>{
  const pose={w:800,h:600,yaw:1,pitch:.5,roll:0,s:4,mode:'free',centre:[2,3,4],fitted:false};
  const frame={camera:camera(pose),xray:true,pick:{key:'ore',num:2,all:false},
    cut:{axis:2,world:120,high:true,guide:true,pin:{world:100}}};
  const scene={...pose,w:600,h:300,s:2,xray:true,chosen:{key:'ore',num:2},
    cutPlane:{axis:2,world:120,keepHigh:true},cutGuide:true,cutPin:{c:{world:100}}};
  assert.equal(present(frame,scene),true);
  for(const change of [{s:4},{centre:[2,3,5]},{pitch:0},{xray:false},{chosen:null},
    {chosen:{...scene.chosen,related:true}},{chosen:{...scene.chosen,num:1}},
    {cutPlane:null},{cutPlane:{...scene.cutPlane,keepHigh:false}},{cutPin:null},{cutGuide:false}]){
    assert.equal(present(frame,{...scene,...change}),false,JSON.stringify(change));
  }
});
