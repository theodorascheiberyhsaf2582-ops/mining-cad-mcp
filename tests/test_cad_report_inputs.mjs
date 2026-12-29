import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const script=new vm.Script(readFileSync(new URL('../skills/mining-cad/scripts/desk_studies.js',import.meta.url),'utf8'));
const baseline='a'.repeat(64),digest='b'.repeat(64);

// Use the public report actions. Only the form elements and study transport are simulated.
function desk({scope='',locked={},files=[]}={}){
  let fields,html,pending;
  const calls=[];
  function element(){
    const children=[],slots={},attrs={},listeners={};
    return {children,attrs,value:'',checked:false,
      classList:{add(){}},focus(){},querySelectorAll:()=>[],
      querySelector:key=>slots[key]??=element(),closest:key=>slots[key]??=element(),
      setAttribute:(k,v)=>attrs[k]=v,addEventListener:(k,f)=>listeners[k]=f,
      change(){this.onchange?.();listeners.change?.();},
      append(...items){children.push(...items);},replaceChildren(){children.length=0;}};
  }
  function modal(title,body){
    html=body;
    fields={dialog:element(),dcontent:element(),derror:element()};
    for(const [,tag,id,rest,value] of body.matchAll(/<(\w+)\b[^>]*?\bid="(rp-[^"]+)"([^>]*)>([^<]*)/g)){
      const e=fields[id]=element();
      e.parentElement=element();
      e.checked=/\bchecked\b/.test(rest);
      e.disabled=/\bdisabled\b/.test(rest);
      e.value=tag==='textarea'?value:rest.match(/\bvalue="([^"]*)"/)?.[1]||'';
    }
  }
  const window={MineSections:()=>({})};
  script.runInNewContext({window,document:{createElement:element},requestAnimationFrame(){},setTimeout(){}});
  const text=x=>String(x??'');
  const api=window.MineStudies({
    $:id=>fields[id],modal,esc:text,note:text,tag:text,pathRow:text,field:(_,v)=>'<label>'+v+'</label>',btn:()=>'',
    project:()=>scope,home:()=>({projects:scope?[{name:scope}]:[]}),run:(_,fn)=>pending=fn(),
    call(channel,{task,args}){
      assert.equal(channel,'study');
      calls.push({task,args:structuredClone(args)});
      if(task==='review')return {project:'旧案',report:{baseline_sha256:baseline,input_counts:locked,native:{}}};
      if(task==='preview')return {...args,files,notes:[],input_sha256:digest,prior_sha256:args.expected_sha256};
      if(task==='start')return {ticket:'ticket',project:args.project};
      assert.fail(task);
    }
  });
  const get=k=>fields['rp-'+k];
  function action(k,name){
    pending=undefined;
    api.handle({dataset:{name}},'rep-'+k);
    return pending;
  }
  function set(k,v){
    const e=get(k);
    if(typeof v==='boolean')e.checked=v;else e.value=v;
    e.change();
  }
  function level(k){
    for(const id of ['solo','link','connect'])if(get(id))get(id).checked=id===k;
    get(k).change();
  }
  function invalid(k,reason){
    const n=calls.length;
    assert.throws(()=>action('preview'),reason);
    assert.equal(calls.length,n);
    assert.equal(get(k).attrs['aria-invalid'],'true');
  }
  async function preview(args){
    await action('preview');
    assert.deepEqual(calls.at(-1),{task:'preview',args});
  }
  return {get,set,action,level,invalid,preview,calls,html:()=>html};
}

test('switching goals preserves edits but sends only the selected outputs',async()=>{
  const {action,get,set,level,preview,calls}=desk();
  action('blank');
  set('project',' A ');set('report',' r.docx ');set('grade',' au ');
  set('combined',true);set('basic',true);
  level('connect');
  set('drifts','d.json');set('vent_settings','v.json');set('batch',' B ');set('session',' S ');
  const base={project:'A',report:'r.docx',grade:'AU',basic:true,combined:true,drifts:'d.json'};
  level('solo');
  assert.equal(get('branch').hidden,true);
  await preview(base);
  action('back');level('link');
  assert.equal(get('session').disabled,true);
  const linked={...base,batch:'B',vent_settings:'v.json'};
  await preview(linked);
  action('back');level('connect');
  await preview({...linked,session:'S'});
  await action('build');
  assert.deepEqual(calls.at(-1),{task:'start',args:{...linked,session:'S',input_sha256:digest}});
});

test('required fields follow the goal, including ventilation with linked geometry',async()=>{
  const {action,get,set,invalid,level,preview}=desk();
  action('blank');
  invalid('project',/名/);set('project','A');
  invalid('report',/报告/);set('report','r.pdf');
  level('link');
  assert.equal(get('drifts').attrs['aria-required'],'false');
  set('vent_settings','v.json');
  assert.equal(get('drifts').attrs['aria-required'],'true');
  assert.match(get('guide').textContent,/断面/);
  invalid('drifts',/断面/);
  level('solo');
  assert.equal(get('drifts').attrs['aria-required'],'false');
  await preview({project:'A',report:'r.pdf',grade:'GRADE'});
  action('back');level('link');set('vent_settings','');
  await preview({project:'A',report:'r.pdf',grade:'GRADE',batch:'A'});
  action('back');level('connect');
  invalid('drifts',/断面/);set('drifts','d.json');
  assert.match(get('guide').textContent,/风路/);
  invalid('vent_settings',/风路/);set('vent_settings','v.json');
  await preview({project:'A',report:'r.pdf',grade:'GRADE',drifts:'d.json',vent_settings:'v.json',batch:'A',session:'A'});
});

test('separate project requires a distinct name and restores its draft',async()=>{
  const {action,set,get,invalid,preview}=desk({scope:'本矿'});
  action('blank');set('report','r.pdf');
  set('separate',true);set('project',' 本矿 ');
  invalid('project',/名称|项目/);
  set('project','另案');set('separate',false);
  await preview({project:'本矿',report:'r.pdf',grade:'GRADE'});
  action('back');set('separate',true);
  assert.equal(get('project').value,'另案');
  await preview({project:'另案',report:'r.pdf',grade:'GRADE'});
});

test('continuation retains pinned subjects, sends only additions and labels them by filename',async()=>{
  const files=['r.pdf','old.csv','D.JSON','new.csv','v.json','extra.csv'].map(name=>({name,label:'附件',bytes:20,sha256:digest}));
  const {action,get,set,level,invalid,preview,html}=desk({locked:{report:1,drifts:1,basis:1,systems:1},files});
  await action('review','旧案');action('add');
  for(const k of ['report','drifts','systems','combined','grade','basic'])assert.equal(get(k),undefined);
  set('project','补件');level('connect');set('vent_settings','风路/v.json');
  assert.doesNotMatch(get('guide').textContent,/断面/);
  invalid('basis',/新增|添加|补充/);
  set('basis',' 忽略.csv \r\n 资料\\new.csv \n\n 资料/extra.csv ');
  const box=get('basis').parentElement.querySelector('.rp-attachments');
  assert.equal(box.children[1].children[0].textContent,'new.csv');
  box.children[0].children[1].onclick();
  assert.equal(box.children.length,2);
  await preview({project:'补件',previous:'旧案',expected_sha256:baseline,basis:['资料\\new.csv','资料/extra.csv'],
    batch:'补件',session:'补件',vent_settings:'风路/v.json'});
  const visible=html().replace(/<[^>]+>/g,' ').replace(/\s+/g,' ');
  for(const name of ['r.pdf','old.csv','D.JSON'])assert.ok(visible.includes(name+' 沿用'));
  for(const name of ['new.csv','v.json','extra.csv'])assert.ok(visible.includes(name+' 本轮新增'));
});

test('an inherited drift rejects a new road before preview',async()=>{
  const {action,get,set,calls}=desk({locked:{drifts:1}});
  await action('review','旧案');action('add');
  set('project','补件');set('road','x.json');
  assert.match(get('guide').textContent,/道路/);
  assert.throws(()=>action('preview'),/道路|井巷/);
  assert.deepEqual(calls.map(c=>c.task),['review']);
});

test('a locked road permits linked files but blocks a forced copy in both modes',async()=>{
  for(const mode of ['add','reuse']){
    const {action,get,set,level,calls,preview}=desk({locked:{road:1}});
    await action('review','旧案');action(mode);
    for(const k of ['road','drifts','vent_settings'])assert.equal(get(k),undefined);
    assert.equal(get('connect').disabled,true);
    if(mode==='add'){set('project','补件');set('basis','b.csv');}
    set('batch','B');
    level('connect'); // Force the disabled radio to exercise request validation too.
    assert.throws(()=>action('preview'),/道路|井巷/);
    assert.deepEqual(calls.map(c=>c.task),['review']);
    level('link');
    const source=mode==='add'?{project:'补件',previous:'旧案',basis:['b.csv']}:{project:'旧案',existing:true};
    await preview({...source,batch:'B',expected_sha256:baseline});
  }
});

test('reuse requires a fresh batch, never resubmits report fields and defaults session to batch',async()=>{
  const {action,get,set,level,invalid,preview}=desk();
  await action('review','旧案');action('reuse');
  for(const k of ['solo','report','project','drifts','basis'])assert.equal(get(k),undefined);
  invalid('batch',/批次/);set('batch','新批次');
  const args={project:'旧案',existing:true,expected_sha256:baseline,batch:'新批次'};
  await preview(args);
  action('back');level('connect');
  invalid('vent_settings',/风路/);set('vent_settings','v.json');
  await preview({...args,session:'新批次',vent_settings:'v.json'});
});
