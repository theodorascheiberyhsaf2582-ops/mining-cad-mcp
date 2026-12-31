'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../skills/mining-cad/scripts/desk.js'),'utf8');
const start=source.indexOf('function dualTeaching()');
const script=new vm.Script(source.slice(start,source.indexOf('function history()',start)));
const folder='C:\\模拟\\道路三维\\路01';
const pin='a'.repeat(64);
const token='b'.repeat(64);
function catalog(owners=[]){
  return {workspace:'C:\\模拟',workspace_id:token,
    projects:[...new Set(['A','B',...owners])].map(name=>({
      name,roads:owners.filter(o=>o===name).map(()=> '路01'),sessions:[]
    })),roads:owners.length?[{name:'路01',sha256:pin}]:[]};
}
function setup({native=false,standalone=false,legacy=false}={}){
  const fields={newName:{value:' 路01 ',focus(){}},dialog:{open:true},derror:{},roadNameHint:{}};
  if(!native)fields.projectFile={value:' 输入/测试.PM '};
  const before=catalog(),expected=standalone?'路01':'A';
  const state={owner:standalone?null:'A',fresh:catalog(),after:catalog([expected]),
    result:{folder,sha256:pin,station_count:3,owner:expected,ownership_verified:true,workspace_id:token},
    actions:[],dialogs:[],toasts:[],shown:[],requested:[],loads:0,closed:false};
  if(legacy){
    for(const data of [before,state.fresh,state.after,state.result])delete data.workspace_id;
    delete state.result.ownership_verified;
    delete state.result.owner;
  }
  const ctx={
    $:id=>fields[id],home:before,busy:false,dialogFocus:null,native,
    hub:standalone?null:{current:()=>state.owner,bind:()=>assert.fail('blind bind')},
    note:s=>s,pathRow:s=>s,btn:()=>'',cancel:'',field:s=>s,txt:s=>s,count:String,
    modal:(title,body)=>state.dialogs.push({title,body}),
    toast:(...args)=>state.toasts.push(args),close:()=>{fields.dialog.open=false;state.closed=true;},
    async call(action,args){
      state.actions.push(action);
      if(action==='home'){
        if(state.requested.length&&state.failRefresh)throw Error('目录未更新');
        return state.requested.length?state.after:state.fresh;
      }
      assert.equal(action,native?'choose_road':'build_road');
      state.requested.push(args);
      if(state.failBuild)throw Error('同名项目，请更换名称');
      state.onBuild?.();
      return state.result;
    },
    async loadRoad(item,present){
      state.loads++;
      state.onLoad?.();
      present({...item,folder},{sections:[]});
    },
    showRoad:row=>state.shown.push(row)
  };
  script.runInNewContext(ctx);
  ctx.chooseNew('road');
  return Object.assign(state,{fields,ctx,submit:()=>ctx.saveNew('road')});
}

test('dialog identifies destination and workspace, rejects collisions without losing either input',async()=>{
  const t=setup(),{newName,projectFile,roadNameHint}=t.fields;
  assert.match(t.dialogs[0].body,/拟归属当前项目「A」/);
  assert.ok(t.dialogs[0].body.includes('C:\\模拟'));
  newName.value=' b ';
  newName.oninput();
  assert.match(roadNameHint.textContent,/「B」.*更换/);
  await assert.rejects(t.submit(),/更换/);
  assert.equal(newName.value,' b ');
  assert.equal(projectFile.value,' 输入/测试.PM ');
  assert.equal(t.requested.length,0);
  assert.equal(t.closed,false);
  newName.value='路01';
  newName.oninput();
  assert.equal(roadNameHint.hidden,true);
  await t.submit();
  assert.deepEqual({...t.requested[0]},{name:'路01',owner:'A',project:'输入/测试.PM',workspace_id:token});
  assert.equal(t.shown.length,1);
  assert.equal(t.shown[0].sha256,pin);
  assert.equal(t.closed,true);
  assert.match(t.toasts[0][0],/已加入「A」/);
  assert.deepEqual(t.actions,['home','home','build_road','home','home']);
});

test('project, tab membership, path and token are checked against fresh catalog',async()=>{
  for(const change of [
    t=>t.owner='B',t=>t.fresh.workspace_id='other',t=>t.fresh.workspace='C:\\改',
    t=>t.fresh.projects.shift(),t=>t.fresh.projects.push({name:'a'}),
    t=>t.fresh.projects[1].members=['路01'],t=>t.fresh.projects[1].sessions=['路01'],
    t=>t.fresh.roads=[{name:'路01'}],t=>t.fresh.projects.push({name:'路01'})
  ]){
    const t=setup();
    change(t);
    await assert.rejects(t.submit(),/已变化|切换|更换/);
    assert.equal(t.requested.length,0);
    assert.equal(t.closed,false);
  }
});

test('native cancel and backend rejection preserve input and dialog',async()=>{
  const t=setup({native:true});
  assert.ok(t.dialogs[0].body.includes('C:\\模拟'));
  t.result={cancelled:true};
  await t.submit();
  t.failBuild=true;
  await assert.rejects(t.submit(),/更换/);
  assert.equal(t.fields.newName.value,' 路01 ');
  assert.equal(t.closed,false);
  assert.equal(t.loads,0);
  assert.equal(t.toasts.length,0);
});

test('any incomplete verification leaves visible folder and no success toast or switch',async()=>{
  for(const change of [
    t=>t.after=catalog(['B']),t=>t.after=catalog(['A','B']),t=>t.after=catalog(['A','A']),
    t=>t.after.projects=[],t=>t.after.roads[0].sha256='changed',t=>t.after.roads.push(t.after.roads[0]),
    t=>t.result.ownership_verified=false,t=>t.result.owner='B',t=>delete t.result.ownership_verified,
    t=>t.failRefresh=true,t=>t.after.workspace_id='other',t=>t.result.workspace_id='other'
  ]){
    const t=setup();
    change(t);
    await t.submit();
    assert.equal(t.loads,0);
    assert.equal(t.shown.length,0);
    assert.equal(t.toasts.length,0);
    assert.match(t.dialogs[1].title,/已生成，未自动打开/);
    assert.ok(t.dialogs[1].body.includes(folder));
  }
});

test('late race during model load and bind warning both keep actual location visible',async()=>{
  const t=setup();
  t.onLoad=()=>{t.after=catalog(['B']);};
  await t.submit();
  assert.equal(t.loads,1);
  assert.equal(t.shown.length,0);
  assert.match(t.dialogs[1].body,/「B」.*未加入「A」/);
  assert.equal(t.toasts.length,0);
  const u=setup();
  Object.assign(u.result,{ownership_verified:false,ownership_warning:'归属待确认'});
  await u.submit();
  assert.match(u.dialogs[1].body,/归属待确认/);
  assert.equal(u.toasts.length,0);
});

test('selection changes at publication never overwrite a new dialog',async()=>{
  const t=setup({native:true});
  t.onBuild=()=>{t.owner='B';};
  await assert.rejects(t.submit(),error=>error.message.includes(folder)&&error.message.includes('已生成'));
  assert.equal(t.dialogs.length,1);
  assert.equal(t.shown.length,0);
  assert.equal(t.toasts.length,0);
});

test('a newly claimed standalone group cannot switch to a same-named manual project',async()=>{
  const t=setup({standalone:true});
  t.onLoad=()=>{t.after.projects.at(-1).created=true;};
  await t.submit();
  assert.equal(t.shown.length,0);
  assert.match(t.dialogs[1].body,/同名项目/);
});

test('standalone and legacy clients can open a unique independent result',async()=>{
  for(const legacy of [true,false]){
    const t=setup({standalone:true,legacy});
    assert.match(t.dialogs[0].body,/未指定项目/);
    await t.submit();
    assert.equal(t.shown.length,1);
    assert.equal(t.requested[0].owner,undefined);
    assert.equal(t.requested[0].workspace_id,legacy?undefined:token);
  }
});
