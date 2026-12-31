// Exercise the shared creation dialog against synthetic catalogs only.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const source=readFileSync(new URL('../skills/mining-cad/scripts/desk.js',import.meta.url),'utf8');
const dialog=new vm.Script(source.slice(source.indexOf('function dualTeaching()'),source.indexOf('function history()')));
const pin='a'.repeat(64);
function setup({current='空白项目',owner='云岫铜矿',teaching=true,failed=false}={}){
  const log=[],messages=[],fields={seed:{},batchPin:{},newOwner:{},newName:{value:'试算甲'},pin:{value:pin}};
  const batches=[{name:'批次甲',teaching:true,sha256:pin},{name:'批次乙',teaching:false,sha256:pin}];
  const context={
    $:id=>fields[id],home:{batches},pinBatch:null,
    examples:{known:k=>k.startsWith('yunxiu_'),description:k=>k,locate:async()=>log.push('follow')},
    hub:{current:()=>current,bind:async(...args)=>log.push(args)},
    showState:()=>log.push('show'),close:()=>log.push('close'),toast:(...args)=>messages.push(args),
    pathRow:x=>x,field:x=>x,txt:x=>x,MineLive:{message:()=>''},activeRow:()=>({}),
    selectSegment:n=>log.push(n),view:{focus(){}},
    async call(action,args){
      log.push(action);
      if(action==='new')return {session:args.session,source_sha256:pin,teaching,example:'yunxiu_air'};
      assert.equal(action,'home');
      if(failed)throw Error('刷新失败');
      return {projects:owner?[{name:owner,sessions:['试算甲']}]:[]};
    }
  };
  dialog.runInNewContext(context);
  function select(key){
    fields.seed.value=key;context.loadBatchPin();
    return fields.newOwner.textContent;
  }
  return {select,fields,log,messages,save:()=>context.saveNew('mine')};
}

test('云岫的三种起始模型均提示目标项目，项目名按纯文本显示',async()=>{
  for(const seed of ['yunxiu_physical','yunxiu_air','yunxiu_west']){
    const d=setup({current:'图纸 <b>甲</b>'});
    assert.match(d.select(seed),/云岫铜矿.*图纸 <b>甲<\/b>/);
    assert.equal(d.fields.newOwner.innerHTML,undefined);
    await d.save();
    assert.deepEqual(d.log.filter(x=>x!=='close').slice(0,3),['new','home','show']);
    assert.match(d.messages[0][0],/云岫铜矿.*巷道编辑.*试算甲/);
    if(seed==='yunxiu_west')assert.deepEqual(d.log.slice(-2),[88,'follow']);
  }
  assert.doesNotMatch(setup({current:'云岫铜矿'}).select('yunxiu_physical'),/离开/);
});

test('切换基础模型会替换归属提示，教学批次不请求关联',async()=>{
  const d=setup({owner:'已有教学项目'});
  d.select('yunxiu_air');
  assert.match(d.select('demo'),/星岚.*方案名/);
  assert.match(d.select('1'),/空白项目/);
  assert.match(d.select('0'),/教学批次/);
  await d.save();
  assert.equal(d.log.some(Array.isArray),false);
  assert.match(d.messages[0][0],/已有教学项目.*试算甲/);
});

test('非教学批次保留摘要检查，关联后按新目录提示实际归属',async()=>{
  for(const owner of ['空白项目','原报告项目']){
    const d=setup({teaching:false,owner});
    assert.match(d.select('1'),/空白项目.*原归属/);
    d.fields.pin.value='f'.repeat(64);
    await assert.rejects(d.save(),/摘要/);
    assert.deepEqual(d.log,[]);
    d.fields.pin.value=pin;
    await d.save();
    assert.deepEqual(d.log[1],['mine','试算甲',pin]);
    assert.ok(d.messages[0][0].includes('「'+owner+'」→「巷道编辑」'));
    assert.equal(!!d.messages[0][1],owner!=='空白项目');
  }
});

test('创建后目录失联或未返回会话时不推测归属',async()=>{
  for(const failed of [true,false]){
    const d=setup({owner:null,failed});
    d.select('yunxiu_physical');
    await assert.rejects(d.save(),/试算甲.*已创建.*刷新项目目录/);
    assert.ok(d.log.includes('close'));
    assert.ok(!d.log.includes('show'));
  }
});

// Host navigation can arrive between the directory and model responses.
const navSource=new vm.Script(source.slice(source.indexOf('function windLesson('),source.indexOf('if(native)on(window.chrome.webview')));
const shelfSource=readFileSync(new URL('../skills/mining-cad/scripts/project_shelf.js',import.meta.url),'utf8');
const chooseSource=new vm.Script(shelfSource.slice(shelfSource.indexOf('async function choose(name'),shelfSource.indexOf('function updatePicker()')));
function navigation({busy=false,draft=false,mode='about',dual=true}={}){
  const log=[];
  const c={appReady:true,busy,draft,snapshot:false,target:null,kind:'road',roadItem:{name:'甲路'},
    $:()=>({open:false}),toast:x=>log.push(x),dualTeaching:()=>dual,run:(_,fn)=>fn(),
    loadHome:t=>log.push(t.road),hub:{mode:()=>mode,choose:async(...args)=>log.push(args)},
    fail:x=>{throw x;}};
  navSource.runInNewContext(c);
  return {c,log};
}
test('road notifications reopen the current road only when its view is hidden',()=>{
  const a=navigation();a.c.applyTarget({road:'甲路'});assert.deepEqual(a.log,['甲路']);
  const b=navigation({mode:'road'});b.c.applyTarget({road:'甲路'});assert.deepEqual(b.log,[]);
  b.c.applyTarget({road:'乙路'});assert.deepEqual(b.log,['乙路']);
});
test('a busy view keeps the last cloud request, with guards on draft and legacy lessons',()=>{
  const {c,log}=navigation({busy:true});
  c.applyTarget({example:'yunxiu',airway_id:2});c.applyTarget({example:'yunxiu',airway_id:88});
  assert.equal(c.target.airway_id,88);assert.deepEqual(log,[]);
  c.busy=false;c.applyTarget(c.target);assert.deepEqual(log,[['云岫铜矿','full',88]]);
  c.applyTarget({example:'linxi_air'});assert.match(log.at(-1),/青峰露天矿.*云岫铜矿/);
  c.draft=true;c.applyTarget({example:'yunxiu'});assert.match(log.at(-1),/当前编辑/);
});
test('an explicit project that disappeared cannot silently select another project',async()=>{
  const log=[];
  const c={draftGuard(){},lines:()=>[{name:'保留矿区',sessions:[],roads:[]}],use:n=>log.push(n),
    section:async n=>log.push(n),recallLocation:async()=>{}};
  chooseSource.runInNewContext(c);
  await assert.rejects(c.choose('已移除矿区','full'),/项目/);assert.deepEqual(log,[]);
  await c.choose('');assert.deepEqual(log,['保留矿区','about']);
});
