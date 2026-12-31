import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

// Exercise both the rendered search list and the real command table without a browser.
const src=readFileSync(new URL('../skills/mining-cad/scripts/project_shelf.js',import.meta.url),'utf8');
function section(a,b){
  const i=src.indexOf(a),j=src.indexOf(b,i+1);
  assert.ok(i>=0&&j>i,a);
  return src.slice(i,j);
}
const code=[
  section('const catalogGroups=', 'const items=catalogGroups'),
  section('function findTools()', 'async function openFound'),
  section('function searchList(', 'const invoke=k'),
  section('function lessons()', 'async function initial('),
  'this.tabs=catalogGroups.flatMap(g=>g[1]);const byId=new Map(this.tabs.map(r=>[r[0],r]));findTools();',
].join('\n');
function fixture({cad=true,pit=true,cloud=true,narrow=false}={}){
  const project={name:'矿区甲'},view={project:project.name,page:'mine',item:'西翼方案'};
  const home={workspace_id:'A',projects:[project]};
  if(pit)home.projects.push({lesson:'pit',name:'露天示例'});
  if(cloud)home.projects.push({view:'yunxiu',name:'地下示例'});
  const trace={actions:[],opens:[],errors:[],guards:0,closed:0,lessons:[]};
  const input={value:'',focus(){}},rows=[],list={querySelectorAll:q=>q==='section'?[]:rows};
  const ids={pcFindText:input,pcFindHits:list,pcFindEmpty:{},dcontent:{querySelector(){}}};
  const ctx={
    home,busy:false,current:project,lines:()=>home.projects,pick:()=>ctx.current,selectedView:()=>view,
    dualTeaching:()=>home.projects.some(p=>p.lesson==='pit'),
    cadSheets:cad===null?null:{available:p=>cad&&p===project,open:(g,v)=>trace.opens.push({g,v})},
    mode:view.page,session:null,app:{querySelectorAll:()=>narrow?[{dataset:{do:'pc-road'}}]:[]},
    activeTab:()=>view.page,tabsOf:g=>ctx.tabs,lesson:g=>g.name,
    icon:()=>'',esc:String,note:String,btn:(k,t)=>t,$:id=>ids[id],
    manage(){},projectList(){},barSettings(){},newProject(){},draftGuard(){trace.guards++},
    close(){trace.closed++},fail:e=>trace.errors.push(e.message),
    act(el){trace.actions.push(el.dataset.do);ctx.actLocal(el,el.dataset.do)},
    modal(title,html){
      if(title==='教学项目'){trace.lessons.push(html);return;}
      for(const m of html.matchAll(/data-item="(\d+)"><span><b>([^<]+)<\/b>.*?<em>([^<]*)<\/em>/g)){
        const row={dataset:{item:m[1]},label:m[2],status:m[3],scrollIntoView(){},
          classList:{toggle(k,on){row.highlight=on}},closest:()=>row,click(){list.onclick({target:row})}};
        rows.push(row);
      }
    }
  };
  vm.runInNewContext(code,ctx);
  const query=s=>{input.value=s;input.oninput();return rows.filter(r=>!r.hidden).map(r=>r.label)};
  const key=(key='Enter',flags={})=>input.onkeydown({key,preventDefault(){},...flags});
  return {query,key,rows,ctx,home,project,trace,view};
}
for(const narrow of [false,true]){
  test((narrow?'folded':'desktop')+' search accepts aliases and invokes the same CAD action once',()=>{
    const f=fixture({narrow});
    for(const term of ['cad','CAD出图',' 出图  CAD ','DXF','ＤＷＧ','pDf','导出图纸','导出ＤＸＦ','打印','图册']){
      assert.deepEqual(f.query(term),['CAD 出图'],term);
    }
    const row=f.rows.find(r=>r.highlight);assert.equal(row.status,'');
    if(narrow)row.click();else f.key();
    assert.deepEqual(f.trace.actions,['pc-cad-sheet']);
    assert.equal(f.trace.guards,1);assert.equal(f.trace.closed,1);
    assert.equal(f.trace.opens[0].g,f.project);assert.equal(f.trace.opens[0].v,f.view);
    assert.deepEqual(f.trace.errors,[]);
  });
}
test('teaching aliases open the two-card chooser without picking a lesson automatically',()=>{
  const f=fixture();
  for(const q of ['教学项目','双教学','教学案例','云岫','地下教学','露天 教学'])assert.deepEqual(f.query(q),['教学项目'],q);
  f.key();assert.deepEqual(f.trace.actions,['pc-lessons']);
  assert.match(f.trace.lessons[0],/露天示例.*地下示例/);assert.equal(f.trace.opens.length,0);
});
test('missing module, unavailable drawing, and incomplete lesson set are not offered',()=>{
  for(const cad of [false,null]){
    for(const state of [{pit:false},{cloud:false}]){
      const f=fixture({cad,...state});
      for(const q of ['cad','DXF','DWG','PDF','教学项目']){assert.deepEqual(f.query(q),[]);f.key();}
      for(const key of ['风门','风帘','密闭','调节风窗'])assert.deepEqual(f.query(key),['通风设施']);
      assert.deepEqual(f.trace.actions,[]);
    }
  }
});
test('revalidate workspace, project and availability before closing the picker',()=>{
  for(const [q,change] of [
    ['cad',f=>f.home.workspace_id='B'],['cad',f=>f.ctx.current={name:'矿区乙'}],
    ['cad',f=>f.ctx.cadSheets=null],['cad',f=>f.ctx.cadSheets.available=()=>false],
    ['教学项目',f=>f.home.projects.pop()],['教学项目',f=>f.home.projects.splice(1,1)]
  ]){
    const f=fixture();assert.equal(f.query(q).length,1);
    change(f);f.key();
    assert.deepEqual(f.trace.actions,[]);assert.equal(f.trace.closed,0);assert.equal(f.trace.errors.length,1);
  }
});
test('arrow keys preserve the active result, and stale source errors reach the existing error handler',()=>{
  const f=fixture();
  assert.deepEqual(f.query('快捷入口'),['CAD 出图','教学项目']);
  f.key('ArrowDown');f.key();
  assert.deepEqual(f.trace.actions,['pc-lessons']);
  const g=fixture();g.query('cad');
  g.ctx.cadSheets.open=()=>{throw Error('道路版本已变化')};g.key();
  assert.deepEqual(g.trace.errors,['道路版本已变化']);
});
test('IME, repeat, busy and filtered clicks are ignored; selection guards still run',()=>{
  const f=fixture({narrow:true});
  assert.equal(f.rows[0].label,'道路设计');assert.equal(f.rows[0].status,'已收起');
  f.query('cad');
  for(const flags of [{isComposing:true},{keyCode:229},{repeat:true}])f.key('Enter',flags);
  f.ctx.busy=true;f.key();f.ctx.busy=false;
  f.rows[0].click();assert.deepEqual(f.trace.actions,[]);
  f.ctx.draftGuard=()=>{throw Error('未提交输入')};f.key();
  assert.deepEqual(f.trace.errors,['未提交输入']);assert.deepEqual(f.trace.opens,[]);
});
