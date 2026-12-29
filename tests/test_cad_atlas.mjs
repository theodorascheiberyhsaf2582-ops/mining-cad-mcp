import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const window={};
const url=new URL('../skills/mining-cad/scripts/project_atlas.js',import.meta.url);
vm.runInNewContext(readFileSync(url,'utf8'),{window},{filename:'project_atlas.js'});
const {valid,usable,diff,book}=window.MineAtlas;

// Derive every parallel column from the airway number, independent of storage order.
function model(ids=[81,9]){
  return {ids,total:ids.length,nodes:ids.length+1,scope:'network-A',
    lines:ids.map(id=>[0,0,0,id%10000,0,0,4,3]),
    profiles:ids.map(id=>'p'+id),frames:ids.map(id=>'f'+id),settings:ids.map(id=>'s'+id)};
}
const counts=d=>[d.axes,d.profiles,d.frames,d.settings];

test('reordering sealed rows preserves geometry and signatures by original ID',()=>{
  const a=model([81,9,507]),b=model([507,81,9]);
  assert.deepEqual(counts(diff(a,b)),[0,0,0,0]);
  assert.equal(diff(a,b).rows.length,0);
  b.lines[0][5]=6;
  b.frames[2]='rotated';
  const before=structuredClone([a,b]);
  const d=diff(a,b);
  assert.deepEqual(Array.from(d.rows,r=>r.id),[507,9]);
  assert.deepEqual(d.rows[0].p,a.lines[2]);
  assert.deepEqual(d.rows[0].q,b.lines[0]);
  assert.equal(d.rows[1].frame,true);
  assert.deepEqual([a,b],before);
});

test('shape, width, height, frame and ventilation edits count independently per airway',()=>{
  const a=model([31,81,9,7,53,61]),b=structuredClone(a);
  b.profiles[0]='arch';
  b.frames[1]='turned';
  b.settings[2]='door';
  b.lines[3][6]+=1;
  b.lines[4][7]+=1;
  b.lines[5]=[3,4,0,61,0,-12,5,6];
  b.profiles[5]='circle';b.frames[5]='turned';b.settings[5]='fan';
  const d=diff(a,b);
  assert.deepEqual(counts(d),[1,4,2,2]);
  const ids=flag=>Array.from(d.rows.filter(r=>r[flag]),r=>r.id);
  assert.deepEqual(ids('axis'),[61]);
  assert.deepEqual(ids('profile'),[61,7,31,53]);
  assert.deepEqual(ids('frame'),[61,81]);
  assert.deepEqual(ids('parameter'),[61,9]);
  assert.equal(d.rows.length,6);
});

test('axis threshold applies to each 3D endpoint and changes sort by maximum travel',()=>{
  const a=model([19,5,8,1]),b=structuredClone(a);
  b.lines[0][0]=1e-7;b.lines[0][5]=-1e-7;
  b.lines[1][0]=8e-8;b.lines[1][1]=-8e-8;
  b.lines[2][5]=-1.01e-7;
  b.lines[3].splice(0,6,0,0,-3,1,3,4);
  const d=diff(a,b);
  assert.deepEqual(counts(d),[3,0,0,0]);
  assert.deepEqual(Array.from(d.rows,r=>r.id),[1,5,8]);
  assert.deepEqual(Array.from(d.rows,r=>[r.da,r.db,r.move]),
    [[3,5,5],[Math.hypot(8e-8,8e-8),0,Math.hypot(8e-8,8e-8)],[0,1.01e-7,1.01e-7]]);
});

test('section dimensions ignore absolute and relative roundoff on both sides',()=>{
  const a=model(),b=model();
  a.lines[0][6]=.01;b.lines[0][6]=.01+9e-12;
  b.lines[1][7]=3-2.9e-10;
  assert.equal(diff(a,b).rows.length,0);
  b.lines[0][6]=.01+1.1e-11;b.lines[1][7]=3-3.1e-10;
  assert.deepEqual(counts(diff(b,a)),[0,2,0,0]);
});

test('scope, node count, complete ID set and total must agree in both directions',()=>{
  const a=model();
  for(const b of [{...a,scope:'network-B'},{...a,nodes:4},model([81,8]),{...model([81]),nodes:a.nodes}]){
    assert.ok(usable(b));
    assert.equal(diff(a,b),null);
    assert.equal(diff(b,a),null);
  }
});

test('samples and missing comparison metadata remain previews only',()=>{
  const a=model();
  const patches=[{total:3},{scope:null},{scope:''},{scope:1}];
  for(const key of ['profiles','frames','settings']){
    for(const value of [null,undefined,[],['one'],['one',''],['one',null],['one',3]]){
      patches.push({[key]:value});
    }
  }
  for(const patch of patches){
    const b={...a,...patch};
    assert.ok(valid(b));
    assert.ok(!usable(b));
    assert.equal(diff(b,b),null);
    assert.equal(diff(a,b),null);
  }
});

test('malformed IDs, counts, null data and non-finite coordinates fail closed',()=>{
  const a=model(),line=a.lines[0];
  const bad=[null,undefined,false,{},model([]),{...a,ids:null},{...a,lines:null},{...a,lines:[line]}];
  for(const id of [0,-1,1.2,81,'9',null,2**53])bad.push({...a,ids:[81,id]});
  for(const n of [null,0,-1,1.5,'2',2**53])bad.push({...a,total:n},{...a,nodes:n});
  bad.push({...a,total:1});
  for(const row of [null,line.slice(1),[...line,1],['0',...line.slice(1)],
    [NaN,...line.slice(1)],[...line.slice(0,7),Infinity],[...line.slice(0,7),null]]){
    bad.push({...a,lines:[line,row]});
  }
  for(const b of bad){
    assert.ok(!valid(b));
    assert.ok(!usable(b));
    assert.equal(diff(a,b),null);
    assert.equal(diff(b,a),null);
  }
});

test('sparse geometry and signature slots cannot produce false matches or changes',()=>{
  const a=model();
  for(const key of ['ids','lines','profiles','frames','settings']){
    const b=structuredClone(a);
    delete b[key][1];
    assert.ok(!usable(b),key);
    assert.equal(diff(b,a),null,key);
  }
  const b=structuredClone(a);
  delete b.lines[0][2];
  assert.ok(!valid(b));
  assert.equal(diff(a,b),null);
});

test('coordinates and positive dimensions stay inside the server numeric bounds',()=>{
  const a=model();
  for(let k=0;k<8;k++){
    const b=structuredClone(a);
    for(const value of [1e9,-1e9,1e308,-1e308,...(k>=6?[0,-1]:[])]){
      b.lines[0][k]=value;
      assert.ok(!valid(b));
      assert.equal(diff(a,b),null);
    }
  }
});

test('the 1400-row limit and largest safe airway number are inclusive',()=>{
  const ids=Array.from({length:1400},(_,i)=>Number.MAX_SAFE_INTEGER-i);
  const a=model(ids),b=model([...ids].reverse());
  b.lines.at(-1)[1]=1e9-1;
  assert.ok(usable(a));
  const d=diff(a,b);
  assert.equal(d.rows.length,1);
  assert.equal(d.rows[0].id,Number.MAX_SAFE_INTEGER);
  assert.equal(d.rows[0].move,1e9-1);
  assert.ok(!valid(model([...ids,1])));
});

function catalog(n){
  return Array.from({length:n},(_,i)=>({session:'方案'+i,no:i+1,revision:'a'.repeat(64),kind:'network'}));
}
function response(atlas){
  return {...atlas,items:Array.from(atlas.items,item=>({...item,...model()}))};
}

test('book ignores nonmembers and absent workspaces without contacting the service',async()=>{
  const [entry]=catalog(1);
  let calls=0;
  const call=()=>{calls++};
  const get=book({workspace_id:'A'},'甲矿',[entry],call);
  assert.equal(await get({...entry}),null);
  assert.equal(await get(null),null);
  assert.equal(await book({},'甲矿',[entry],call)(entry),null);
  assert.equal(calls,0);
});

test('book isolates projects, workspaces, catalog refreshes and each version field',async()=>{
  const home={workspace_id:'A'},[entry]=catalog(1),requests=[];
  const call=async(method,body)=>{
    requests.push(structuredClone({method,body}));
    return response(body.atlas);
  };
  const read=(h,project,e)=>book(h,project,[e],call)(e);
  const item=await read(home,'甲矿',entry);
  assert.equal(await read(home,'甲矿',{...entry}),item);
  const {session,no,revision}=entry;
  const expected=[];
  for(const [project,workspace_id,id] of [
    ['甲矿','A',{session,no,revision}],['乙矿','A',{session,no,revision}],
    ['甲矿','B',{session,no,revision}],['甲矿','B',{session,no,revision:'b'.repeat(64)}],
    ['甲矿','B',{session,no:2,revision}],['甲矿','B',{session:'西翼',no,revision}]
  ]){
    home.workspace_id=workspace_id;
    await read(home,project,id);
    expected.push({method:'desk_nav',body:{atlas:{workspace_id,project,items:[id]}}});
  }
  await read({...home},'甲矿',entry);
  assert.deepEqual(requests,[...expected,expected[2]]);
});

test('concurrent requests share pending batches of at most twelve, selected entry first',async()=>{
  const entries=catalog(25),batches=[];
  const get=book({workspace_id:'A'},'甲矿',entries,async(method,{atlas})=>{
    batches.push(Array.from(atlas.items,r=>r.session));
    return response(atlas);
  });
  const last=get(entries[24]);
  const items=await Promise.all(entries.map(get));
  assert.equal(await last,items[24]);
  assert.deepEqual(items.map(r=>r.session),entries.map(r=>r.session));
  await Promise.all(entries.map(get));
  assert.deepEqual(batches.map(b=>b.length),[12,12,1]);
  assert.deepEqual(batches.flat(),[entries[24],...entries.slice(0,24)].map(r=>r.session));
});

test('the 3200-axis budget splits large batches recursively without reassigning versions',async()=>{
  const entries=catalog(5),batches=[];
  const data=model(Array.from({length:1100},(_,i)=>i+1));
  const get=book({workspace_id:'A'},'甲矿',entries,async(_,{atlas})=>{
    batches.push(Array.from(atlas.items,item=>item.session));
    if(atlas.items.length*data.total>3200)throw Error('3200');
    return {...atlas,items:Array.from(atlas.items,item=>({...item,...data}))};
  });
  const first=get(entries[4]);
  const items=await Promise.all(entries.map(get));
  assert.equal(await first,items[4]);
  assert.ok(items.every(usable));
  assert.deepEqual(items.map(r=>r.session),entries.map(r=>r.session));
  await Promise.all(entries.map(get));
  assert.deepEqual(batches.map(b=>b.length),[5,3,2,1,2]);
  assert.deepEqual(batches.slice(2).flat(),batches[0]);
});

test('a single over-budget entry stops splitting and remains retryable',async()=>{
  const entries=catalog(1);
  let calls=0;
  const get=book({workspace_id:'A'},'甲矿',entries,async(_,{atlas})=>{
    if(++calls===1)throw Error('3200');
    return response(atlas);
  });
  assert.equal(await get(entries[0]),null);
  assert.ok(usable(await get(entries[0])));
  assert.equal(calls,2);
});

test('book retries after thrown or rejected calls and releases every pending key',async()=>{
  for(const fail of [()=>{throw Error('offline')},()=>Promise.reject(Error('offline'))]){
    const entries=catalog(2);
    let calls=0;
    const get=book({workspace_id:'A'},'甲矿',entries,(_, {atlas})=>++calls===1?fail():response(atlas));
    assert.deepEqual(await Promise.all(entries.map(get)),[null,null]);
    assert.ok(usable(await get(entries[1])));
    assert.ok(usable(await get(entries[0])));
    assert.equal(calls,2);
  }
});

test('stale, reordered, truncated and foreign responses invalidate the entire batch',async()=>{
  for(const corrupt of [()=>null,r=>({...r,project:'乙矿'}),r=>({...r,workspace_id:'B'}),
    r=>({...r,items:null}),r=>({...r,items:r.items.slice(1)}),r=>({...r,items:r.items.reverse()}),
    ...[{no:99},{revision:'c'.repeat(64)},{session:'西翼'}].map(patch=>r=>{
      Object.assign(r.items[1],patch);
      return r;
    })]){
    const entries=catalog(2);
    let calls=0;
    const get=book({workspace_id:'A'},'甲矿',entries,async(_,{atlas})=>
      ++calls===1?corrupt(response(atlas)):response(atlas));
    assert.deepEqual(await Promise.all(entries.map(get)),[null,null]);
    const items=await Promise.all(entries.map(get));
    assert.deepEqual(items.map(i=>i.session),entries.map(e=>e.session));
    assert.equal(calls,2);
  }
});

test('only invalid geometry is evicted from a correctly identified response',async()=>{
  const entries=catalog(2),requests=[];
  const get=book({workspace_id:'A'},'甲矿',entries,async(_,{atlas})=>{
    requests.push(Array.from(atlas.items,e=>e.session));
    const r=response(atlas);
    if(requests.length===1)r.items[1].ids=[9,9];
    return r;
  });
  const [good,bad]=await Promise.all(entries.map(get));
  assert.ok(usable(good));
  assert.equal(bad,null);
  assert.ok(usable(await get(entries[1])));
  assert.equal(await get(entries[0]),good);
  assert.deepEqual(requests,[[entries[0].session,entries[1].session],[entries[1].session]]);
});

test('an evicted pending request cannot clear its newer replacement when it fails late',async()=>{
  const home={workspace_id:'A'},entries=catalog(49);
  let rejectOld,calls=0;
  const call=(_,{atlas})=>{
    if(++calls===1)return new Promise((resolve,reject)=>{rejectOld=reject});
    return response(atlas);
  };
  const read=e=>book(home,'甲矿',[e],call)(e);
  const old=read(entries[0]);
  await Promise.all(entries.slice(1).map(read));
  const fresh=await read(entries[0]);
  assert.ok(usable(fresh));
  rejectOld(Error('late'));
  assert.equal(await old,null);
  assert.equal(await read(entries[0]),fresh);
  assert.equal(calls,50);
});
