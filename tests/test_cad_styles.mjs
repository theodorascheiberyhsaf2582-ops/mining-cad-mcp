import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';

const source=readFileSync(new URL('../skills/mining-cad/scripts/cad_tools.js',import.meta.url),'utf8');
function create(send=null,scope=()=>'lab'){
  const window={};
  vm.runInNewContext(source,{window,TextEncoder,btoa});
  const cad=window.MineCAD;
  cad.configure(send,scope);
  return cad;
}
const copy=x=>JSON.parse(JSON.stringify(x));
const ready=async store=>{
  for(let i=0;i<10&&store.status().waiting;i++)await new Promise(resolve=>setImmediate(resolve));
  assert.equal(store.status().waiting,false);
};
function repository(items={}){
  let version=0,writes=0,record={stamp:'',items};
  const commit=rows=>record={stamp:String(++version).padStart(32,'0'),items:copy(rows)};
  const send=async payload=>{
    if('stamp' in payload){
      writes++;
      if(payload.stamp!==record.stamp)throw Error('stale writer');
      commit(payload.items);
    }
    return copy(record);
  };
  return {send,commit,inspect:()=>copy(record),writes:()=>writes};
}

test('workspace, kind and scope are independent, two views of one model share their store',async()=>{
  let scope='lab';
  const repo=repository(),cad=create(repo.send,()=>scope);
  const a=cad.preferences('mine','A');
  await ready(a);
  assert.equal(a,cad.preferences('mine','A'));
  a.change(['v1'],{color:'#123456'});
  assert.equal(cad.preferences('mine','A').get('v1').color,'#123456');
  assert.notEqual(a,cad.preferences('mine','B'));
  assert.notEqual(a,cad.preferences('road','A'));
  scope='other';
  assert.notEqual(a,cad.preferences('mine','A'));
  await a.transfer(true);
  assert.equal(repo.writes(),0);
  assert.equal(a.status().dirty,true);
  assert.match(a.status().message,/工作区/);
  scope='lab';
  await a.transfer(true);
  assert.equal(repo.writes(),1);
  assert.equal(a.status().dirty,false);
});

test('local changes coalesce only within one continuous operation on the same rows',()=>{
  const s=create().preferences('mine','axis');
  assert.equal(s.guard(),'');
  s.change(['a','b'],{opacity:65},'slider-1');
  s.change(['a','b'],{opacity:35},'slider-1');
  s.change(['a'],{opacity:42},'slider-1');
  assert.equal(s.status().undo,2);
  s.reverse(false);
  assert.equal(s.get('a').opacity,35);
  assert.equal(s.get('b').opacity,35);
  s.reverse(false);
  assert.equal(s.status().dirty,false);
  s.reverse(true);
  s.change(['a'],{hidden:true});
  assert.equal(s.status().redo,0);
  s.change(['a','b'],null);
  assert.equal(s.status().dirty,false);
  s.reverse(false);
  assert.deepEqual(copy(s.get('a')),{opacity:35,hidden:true});
  for(let width=1;width<=70;width++)s.change(['a'],{width:width%6+1});
  assert.equal(s.status().undo,50);
});

test('a slow or failed initial read does not allow a lock to be overwritten',async()=>{
  let fail;
  const send=()=>new Promise((_ok,reject)=>{fail=reject;});
  const cad=create(send),s=cad.preferences('mine','A');
  assert.match(s.guard(),/读取/);
  assert.equal(s.change(['v1'],{locked:false}),false);
  fail(Error('read failed'));
  await ready(s);
  assert.equal(s.status().loaded,false);
  assert.match(s.guard(),/未读到/);
  assert.equal(s.change(['v1'],{color:'#123456'}),false);
  const db=repository({v1:{locked:true}});
  cad.configure(db.send,()=>'lab');
  await s.transfer(false);
  assert.equal(s.guard(),'');
  assert.equal(s.get('v1').locked,true);
});

test('independent changes are combined, reviewed and undone against the latest disk version',async()=>{
  const repo=repository({v1:{color:'#345678',width:1},v2:{wire:true}}),s=create(repo.send).preferences('mine','A');
  await ready(s);
  s.change(['v1'],{opacity:60});
  s.change(['v2'],null);
  repo.commit({v1:{width:2,color:'#654321'},v2:{wire:true,locked:true},v7:{hidden:true}});
  await s.transfer(true);
  assert.equal(s.status().count,0);
  assert.equal(s.status().dirty,true);
  assert.equal(repo.writes(),1);
  assert.equal(repo.inspect().items.v1.opacity,undefined);
  assert.deepEqual(copy(s.get('v1')),{color:'#654321',width:2,opacity:60});
  assert.deepEqual(copy(s.get('v2')),{locked:true});
  assert.equal(s.get('v7').hidden,true);
  s.reverse(false);
  assert.equal(s.status().dirty,false);
  assert.deepEqual(copy(s.get('v2')),{wire:true,locked:true});
  s.reverse(true);
  await s.transfer(true);
  assert.equal(s.status().dirty,false);
  assert.deepEqual(repo.inspect().items.v2,{locked:true});
  assert.equal(repo.inspect().items.v7.hidden,true);
});

test('conflicting reset and colour edits require a choice per field and never trigger an implicit write',async()=>{
  const repo=repository({v1:{color:'#000001',opacity:50}}),s=create(repo.send).preferences('mine','A');
  await ready(s);
  s.change(['v1'],{color:'#000002',opacity:undefined});
  repo.commit({v1:{color:'#000003',opacity:42,locked:true}});
  await s.transfer(true);
  assert.equal(s.status().count,2);
  assert.match(s.guard(),/差异/);
  assert.equal(s.change(['v2'],{width:3}),false);
  await s.transfer(false);await s.transfer(true);
  assert.equal(repo.writes(),1);
  assert.equal(s.status().conflict.field,'color');
  s.choose(true);
  assert.equal(s.status().conflict.field,'opacity');
  s.choose(false);
  assert.equal(s.guard(),'');
  assert.deepEqual(copy(s.get('v1')),{color:'#000002',opacity:42,locked:true});
  assert.equal(repo.writes(),1);
  await s.transfer(true);
  assert.deepEqual(repo.inspect().items.v1,{color:'#000002',opacity:42,locked:true});
});

test('use remaining external choices even when the latest owner removed an entire row',async()=>{
  const initial={color:'#000001',opacity:60};
  const repo=repository({v1:initial,v2:initial}),s=create(repo.send).preferences('mine','A');
  await ready(s);
  s.change(['v1','v2'],{color:'#889900',opacity:25});
  repo.commit({});
  await s.transfer(true);
  assert.equal(s.status().count,4);
  s.choose(false,true);
  assert.equal(s.status().count,0);
  assert.equal(s.status().dirty,false);
  assert.equal(s.status().undo,0);
  assert.deepEqual(copy(s.get('v1')),{});
  assert.deepEqual(copy(s.get('v2')),{});
});

test('convergent edits do not create a false conflict',async()=>{
  const repo=repository(),s=create(repo.send).preferences('mine','A');
  await ready(s);
  s.change(['v1'],{opacity:40});
  repo.commit({v1:{opacity:40}});
  await s.transfer(true);
  assert.equal(s.status().count,0);
  assert.equal(s.status().dirty,false);
  assert.equal(s.guard(),'');
  assert.equal(repo.writes(),1);
});

test('a transient write error keeps the draft available for retry',async()=>{
  let first=true;
  const repo=repository(),s=create(async req=>{
    if(first&&'stamp' in req){first=false;throw Error('busy');}
    return repo.send(req);
  }).preferences('mine','A');
  await ready(s);
  s.change(['v1'],{color:'#112233'});
  await s.transfer(true);
  assert.equal(s.status().dirty,true);
  assert.equal(s.status().invalid,true);
  assert.deepEqual(repo.inspect().items,{});
  await s.transfer(true);
  assert.equal(s.status().dirty,false);
  assert.equal(s.status().invalid,false);
  assert.deepEqual(repo.inspect().items,{v1:{color:'#112233'}});
});

test('geometry locks protect incident nodes but still allow friction or an independent endpoint',()=>{
  const {checkGeometry}=create();
  const cad={locked:key=>key==='v1'};
  const model={segments:[
    {airway_id:1,start_node:'a',end_node:'b',start_m:[0,0,0],end_m:[10,0,0],length_m:10},
    {airway_id:2,start_node:'b',end_node:'c',start_m:[10,0,0],end_m:[25,0,0],length_m:15},
    {airway_id:3,start_node:'d',end_node:'a',start_m:[0,0,-5],end_m:[0,0,0],length_m:5},
  ]};
  const apply=(id,field,value,gate=cad)=>checkGeometry(gate,model,[{airway_id:id,field,value}]);
  assert.throws(()=>apply(1,'width_m',9),/V001/);
  assert.throws(()=>apply(1,'height_m',5),/V001/);
  assert.throws(()=>apply(2,'start_m',[12,0,0]),/V001/);
  assert.throws(()=>apply(3,'length_m',7),/V001/);
  apply(1,'k_kg_m3',0.02);
  apply(1,'end_m',[10,0,0]);
  apply(2,'end_m',[30,0,0]);
  apply(2,'width_m',4);
  apply(2,'length_m',16);
  const blocked={...cad,guard:()=>'等待锁定状态'};
  assert.throws(()=>apply(2,'length_m',17,blocked),/等待/);
  apply(1,'k_kg_m3',0.02,blocked);
});

test('style transfer keeps Unicode and stays below all three request ceilings',async()=>{
  const cad=create();
  let direct=0;
  const small={kind:'mine',workspace_id:'b'.repeat(64),scope:'试验区',stamp:'',items:{v1:{hidden:true}}};
  const call=(method,body)=>{
    assert.equal(method,'desk_nav');
    assert.deepEqual(copy(body.appearance),small);direct++;
    return {stamp:'0'.repeat(32),items:small.items};
  };
  await cad.requestStyles(call,small);
  assert.equal(direct,1);
  const key='7'.repeat(32),buffers=[];
  const items=Object.fromEntries(Array.from({length:4600},(_,i)=>['三心拱 · 巷道 № '+i,{color:'#00ff91',wire:false,width:3,opacity:85}]));
  const full={...small,items};
  let offset=0,total=0;
  const server=(method,body)=>{
    assert.equal(method,'desk_nav');
    assert.ok(Buffer.byteLength(JSON.stringify(body))<65536);
    const p=body.appearance_part;
    assert.equal(p.workspace_id,small.workspace_id);
    assert.equal(p.offset,offset);
    if(!offset){
      assert.deepEqual(copy(p.head),{kind:'mine',scope:'试验区',stamp:''});
      total=p.bytes;
      assert.ok(total>262144);
    }else assert.equal(p.key,key);
    const buf=Buffer.from(p.base64,'base64');
    assert.equal(buf.length,Math.min(32768,total-offset));
    buffers.push(buf);offset+=buf.length;
    if(offset<total)return {offset,key};
    const actual=JSON.parse(Buffer.concat(buffers).toString('utf8'));
    assert.deepEqual(actual,items);
    return {stamp:key,items:actual};
  };
  const r=await cad.requestStyles(server,full);
  assert.equal(r.stamp,key);
  assert.ok(buffers.length>8);
  assert.equal(offset,total);
});

test('bad offset, swapped token and oversized payload stop before publication',async()=>{
  const cad=create();
  const make=n=>({kind:'bundle',workspace_id:'a'.repeat(64),scope:'一号',stamp:'',items:{['a'.repeat(n)]:{color:'#123456'}}});
  let sent=0;
  await assert.rejects(cad.requestStyles(()=>{sent++;return {key:'a'.repeat(32),offset:1};},make(75000)),/传输/);
  assert.equal(sent,1);
  sent=0;
  await assert.rejects(cad.requestStyles(()=>({key:(++sent===1?'a':'b').repeat(32),offset:32768*sent}),make(75000)),/传输/);
  assert.equal(sent,2);
  await assert.rejects(cad.requestStyles(()=>{sent++;},make(1048577)),/1 MB/);
  assert.equal(sent,2);
});

test('window indicator lists only explicit, current-workspace changes and survives disposing the last inspector',async()=>{
  const repos={north:repository(),south:repository()};
  let active='north',signals=0;
  const cad=create();
  cad.configure(req=>repos[req.workspace_id].send(req),()=>active,()=>signals++);
  const north=cad.preferences('mine','模拟一');
  north.remember([{key:'v2',label:'副斜井'}]);
  await ready(north);
  assert.equal(cad.pendingStyles().length,0);
  north.change(['v2'],{opacity:45,color:'#30a080',wire:true,locked:true});
  assert.equal(cad.pendingStyles().length,1);
  assert.equal(cad.pendingStyles()[0],north);
  assert.equal(north.review().title,'巷道 · 模拟一');
  const [item]=copy(north.review().changes);
  assert.deepEqual(item,{name:'副斜井',values:[
    {title:'颜色',was:'默认',now:'#30A080'},
    {title:'显示方式',was:'默认',now:'线框'},
    {title:'透明度',was:'默认',now:'55%'},
    {title:'锁定',was:'默认',now:'已锁定'},
  ]});
  active='south';
  assert.equal(cad.pendingStyles().length,0);
  await north.transfer(true);
  assert.equal(repos.south.writes()+repos.north.writes(),0);
  const south=cad.preferences('mine','模拟一');
  await ready(south);south.change(['v1'],{hidden:true});
  assert.equal(cad.pendingStyles()[0],south);
  assert.equal(south.review().changes[0].name,'v1');
  active='north';
  assert.equal(cad.pendingStyles()[0],north);
  await north.transfer(true);
  assert.equal(cad.pendingStyles().length,0);
  assert.equal(repos.north.writes(),1);
  active='south';
  assert.equal(cad.pendingStyles()[0],south);
  assert.equal(repos.south.writes(),0);
  south.reverse(false);
  assert.equal(cad.pendingStyles().length,0);
  south.reverse(true);
  assert.equal(cad.pendingStyles()[0],south);
  assert.ok(signals>=5);
});

test('appearance review includes changes that restore an inherited value and keeps labels separate from the payload',async()=>{
  const repo=repository({r:{hidden:true,width:6,wire:false},b:{opacity:89}}),cad=create(repo.send);
  const entry=cad.preferences('bundle',JSON.stringify(['教学图层','基础方案']));
  await ready(entry);
  entry.remember([{key:'r',label:'回风平巷'},{key:'b',label:'建筑物 & <图层>'}]);
  entry.change(['r'],null);
  const before=entry.review();
  assert.equal(before.title,'项目图层 · 教学图层 · 基础方案');
  assert.equal(before.changes[0].name,'回风平巷');
  assert.deepEqual(copy(before.changes[0].values),[
    {title:'显示方式',was:'实体',now:'默认'},{title:'线宽',was:'6 px',now:'默认'},{title:'显隐',was:'隐藏',now:'默认'}
  ]);
  entry.change(['b'],{opacity:52});
  await entry.transfer(true);
  assert.deepEqual(repo.inspect().items,{b:{opacity:52}});
  assert.equal(entry.review().changes.length,0);
  assert.equal(cad.pendingStyles().length,0);
});

test('batch review retains a failed save and a field conflict, without resubmitting successful drafts',async()=>{
  const a=repository(),b=repository(),c=repository();
  let blocked=true;
  const cad=create(async spec=>{
    if(blocked&&spec.kind==='report'&&'stamp' in spec)throw Error('模拟文件忙');
    return ({mine:a,road:b,report:c})[spec.kind].send(spec);
  });
  const north=cad.preferences('mine','教学'),road=cad.preferences('road','教学'),
    ore=cad.preferences('report','旧格式项目名');
  await Promise.all([north,road,ore].map(ready));
  north.remember([{key:'n',label:'1 号风路'}]);
  north.change(['n'],{color:'#e45163',opacity:57});
  road.change(['r'],{width:3});ore.change(['o'],{hidden:true});
  a.commit({n:{color:'#427db7'}});
  for(const store of cad.pendingStyles())await store.transfer(true);
  assert.equal(cad.pendingStyles().length,2);
  assert.equal(cad.pendingStyles().includes(road),false);
  assert.equal(ore.status().invalid,true);
  assert.equal(ore.review().title,'报告模型 · 旧格式项目名');
  assert.equal(b.writes(),1);assert.equal(c.writes(),0);
  assert.deepEqual(copy(north.review().difference),
    {name:'1 号风路',field:'颜色',mine:'#E45163',theirs:'#427DB7',was:'默认'});
  north.choose(false);
  assert.equal(north.review().difference,undefined);
  assert.equal(a.writes(),1);
  blocked=false;
  for(const store of cad.pendingStyles())await store.transfer(true);
  assert.equal(cad.pendingStyles().length,0);
  assert.equal(a.writes(),2);assert.equal(b.writes(),1);assert.equal(c.writes(),1);
  assert.deepEqual(a.inspect().items,{n:{color:'#427db7',opacity:57}});
});

test('offline, in-memory viewing never offers to save an appearance',()=>{
  const cad=create(),store=cad.preferences('case','yunxiu');
  assert.ok(store.change(['a'],{opacity:11}));
  assert.equal(store.review().title,'云岫铜矿 · 全矿示例');
  assert.equal(cad.pendingStyles().length,0);
});

test('returning to the original visibility or lock clears only the temporary override',async()=>{
  const repo=repository({a:{color:'#123abc'},b:{hidden:false},c:{locked:false},d:{hidden:true}});
  const cad=create(repo.send),store=cad.preferences('bundle','visible');
  await ready(store);
  for(const [id,field,initial] of [['a','hidden',false],['b','hidden',false],['c','locked',false],['d','hidden',true],['e','hidden',true],['f','locked',false]]){
    const flip=value=>store.change([id],{[field]:store.override(id,field,value,initial)});
    assert.equal(flip(initial),false);
    flip(!initial);assert.equal(store.status().dirty,true);
    flip(initial);assert.equal(store.status().dirty,false);
    assert.equal(cad.pendingStyles().length,0);
    assert.deepEqual(copy(store.get(id)),repo.inspect().items[id]||{});
  }
  store.reverse(false);assert.equal(store.status().dirty,true);
  store.reverse(true);assert.equal(store.status().dirty,false);
});

test('level shades use both endpoint elevations, keep zero and exclude external boundaries',()=>{
  const {shadeScale}=create();
  const rows=[
    {airway_id:1,start_m:[1,2,-20],end_m:[3,4,10]},
    {airway_id:2,start_m:[1,2,-10],end_m:[3,4,10]},
    {airway_id:3,start_m:[1,2,11],end_m:[3,4,10]},
    {airway_id:4,start_m:[1,2,null],end_m:[3,4,10]},
    {airway_id:5,start_m:[1,2,5]},
    {airway_id:6,role:'external',start_m:[1,2,70],end_m:[3,4,90]}
  ];
  const s=shadeScale(rows,'level');
  assert.deepEqual([s.mode,s.source,s.title,s.unit,s.missing,s.external],['level','','中点标高','m',2,1]);
  assert.deepEqual(Object.fromEntries(s.values),{v1:-5,v2:0,v3:10.5});
  assert.deepEqual(Object.fromEntries(s.colors),{v1:'#9075de',v2:'#35b9cf',v3:'#c9e673',v4:'#8794a3',v5:'#8794a3'});
  assert.throws(()=>shadeScale(rows,'height'),/分色/);
});

test('a single saved zero selects saved flows throughout and never fills gaps with trial values',()=>{
  const {shadeScale}=create();
  const rows=[
    {airway_id:1,saved_m3s:null,independent_m3s:7},
    {airway_id:2,saved_m3s:0,independent_m3s:8},
    {airway_id:3,saved_m3s:Infinity,independent_m3s:-6},
    {airway_id:4,saved_m3s:'9',independent_m3s:4}
  ];
  const s=shadeScale(rows,'flow');
  assert.deepEqual([s.source,s.title,s.unit,s.missing],['saved','存档风量','m³/s',3]);
  assert.deepEqual(Object.fromEntries(s.values),{v2:0});
  assert.deepEqual(copy(s.bins),[{low:0,high:0,count:1,color:'#35b9cf'}]);
  assert.deepEqual(Object.fromEntries(s.colors),{v1:'#8794a3',v2:'#35b9cf',v3:'#8794a3',v4:'#8794a3'});
  rows.push({airway_id:5,saved_m3s:-6},{airway_id:6,saved_m3s:6});
  assert.deepEqual(copy(shadeScale(rows,'flow').bins),[
    {low:0,high:0,count:1,color:'#9075de'},{low:6,high:6,count:2,color:'#c9e673'}
  ]);
});

test('external saved data cannot override trial magnitudes and missing flows never become zero',()=>{
  const {shadeScale}=create();
  const rows=[
    {airway_id:1,role:'external',saved_m3s:99,independent_m3s:4},
    {airway_id:2,saved_m3s:NaN,independent_m3s:null},
    {airway_id:3,saved_m3s:null,independent_m3s:-Infinity}
  ];
  const none=shadeScale(rows,'flow');
  assert.deepEqual([none.source,none.title,none.external,none.missing],['independent','试算风量',1,2]);
  assert.deepEqual(copy(none.bins),[]);
  assert.equal(none.values.size,0);
  assert.deepEqual(Object.fromEntries(none.colors),{v2:'#8794a3',v3:'#8794a3'});
  rows.push({airway_id:4,independent_m3s:-3.5},{airway_id:5,independent_m3s:3.5});
  const s=shadeScale(rows,'flow');
  assert.deepEqual(Object.fromEntries(s.values),{v4:3.5,v5:3.5});
  assert.deepEqual(copy(s.bins),[{low:3.5,high:3.5,count:2,color:'#35b9cf'}]);
  assert.deepEqual(copy(shadeScale([],'width').bins),[]);
});

test('width bins balance repeated values, survive reordering and leave the model and style drafts untouched',()=>{
  const cad=create(repository().send),store=cad.preferences('mine','demo');
  const rows=Object.freeze([0,0,0,0,0,0,0,0,1,2,3,4,5,6,7,8,null].map((width_m,airway_id)=>
    Object.freeze({airway_id,width_m,height_m:9,role:airway_id===16?'external':'airway'})));
  const before=copy(store.status()),s=cad.shadeScale(rows,'width');
  assert.deepEqual([s.source,s.title,s.unit,s.external,s.missing],['','模型宽度','m',1,0]);
  assert.deepEqual(copy(s.bins),[
    {low:0,high:0,count:8,color:'#9075de'},
    {low:1,high:2,count:2,color:'#568eee'},
    {low:3,high:4,count:2,color:'#35b9cf'},
    {low:5,high:6,count:2,color:'#51d3a4'},
    {low:7,high:8,count:2,color:'#c9e673'}
  ]);
  const shuffled=cad.shadeScale(rows.map((_,i)=>rows[i*7%rows.length]),'width');
  assert.deepEqual(s,shuffled);
  assert.equal(s.colors.has('v16'),false);
  assert.deepEqual(copy(store.status()),before);
  assert.equal(cad.pendingStyles().length,0);
  const four=cad.shadeScale(rows.slice(8,12),'width');
  assert.deepEqual(copy(four.bins.map(b=>b.color)),['#9075de','#568eee','#51d3a4','#c9e673']);
});

test('six thousand distinct widths produce five ordered, equally populated ranges',()=>{
  const rows=Array.from({length:6000},(_,airway_id)=>({airway_id,width_m:airway_id*337%6000}));
  const s=create().shadeScale(rows,'width');
  assert.equal(s.bins.length,5);
  s.bins.forEach(({low,high,count},i)=>assert.deepEqual([low,high,count],[1200*i,1200*i+1199,1200]));
  for(const row of rows)assert.equal(s.colors.get('v'+row.airway_id),s.bins[Math.floor(row.width_m/1200)].color);
});

test('a cached window must see saved lock and unlock before it reuses the same scheme',async()=>{
  const repo=repository(),a=create(repo.send).preferences('mine','lab'),b=create(repo.send).preferences('mine','lab');
  await Promise.all([ready(a),ready(b)]);
  a.change(['v1'],{width:2});a.change(['v1'],{opacity:53});
  await a.recheck();
  assert.equal(a.status().undo,2);
  b.change(['v1'],{locked:true});
  await b.transfer(true);
  const sync=a.recheck();
  assert.ok(a.guard());
  assert.ok(!a.change(['v2'],{wire:true}));
  await sync;
  assert.deepEqual(copy(a.get('v1')),{width:2,opacity:53,locked:true});
  assert.ok(!a.guard()&&a.status().dirty);
  a.reverse(false);
  assert.deepEqual(copy(a.get('v1')),{locked:true});
  assert.ok(!a.status().dirty);
  b.change(['v1'],{locked:undefined});
  await b.transfer(true);
  await a.recheck();
  assert.deepEqual(copy(a.get('v1')),{});
  assert.equal(repo.writes(),2);
});
test('refreshing preserves both options for a conflict and never autosaves local paint',async()=>{
  const repo=repository(),a=create(repo.send).preferences('mine','lab'),b=create(repo.send).preferences('mine','lab');
  await Promise.all([ready(a),ready(b)]);
  a.change(['v1'],{color:'#334455'});
  b.change(['v1'],{color:'#55ff11',locked:true});
  await b.transfer(true);
  await a.recheck();
  assert.ok(a.guard().includes('差异'));
  assert.equal(a.get('v1').locked,true);
  assert.equal(a.review().difference.mine,'#334455');
  assert.equal(a.review().difference.theirs,'#55FF11');
  await a.recheck();
  await a.transfer(true);
  assert.equal(repo.writes(),1);
  a.choose(true);
  assert.ok(!a.guard()&&a.status().dirty);
  await a.transfer(true);
  assert.deepEqual(repo.inspect().items.v1,{color:'#334455',locked:true});
});
test('failed recheck blocks geometry but retry leaves the unsaved draft intact',async()=>{
  let offline=false;
  const repo=repository({v1:{width:2}});
  const cad=create(payload=>{if(offline)throw Error('offline');return repo.send(payload);});
  const s=cad.preferences('mine','lab');
  await ready(s);
  s.change(['v1'],{color:'#aa1122'});
  offline=true;
  await s.recheck();
  assert.match(s.guard(),/未读到/);
  assert.equal(s.status().loaded,false);
  assert.equal(s.get('v1').color,'#aa1122');
  await s.transfer(true);
  assert.equal(repo.writes(),0);
  assert.equal(cad.pendingStyles()[0],s);
  offline=false;
  repo.commit({v1:{width:2,locked:true}});
  await s.recheck();
  assert.deepEqual(copy(s.get('v1')),{width:2,locked:true,color:'#aa1122'});
  assert.ok(!s.guard()&&s.status().dirty);
  assert.equal(repo.writes(),0);
});
