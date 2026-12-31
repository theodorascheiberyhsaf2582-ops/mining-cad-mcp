'use strict';
// Exercise the real event handlers with an in-memory host and a manually clocked preview service.
const assert=require('node:assert/strict');
const {test}=require('node:test');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const window={};
const filename=path.join(__dirname,'../skills/mining-cad/scripts/cad_appearance.js');
vm.runInNewContext(fs.readFileSync(filename,'utf8'),{window},{filename});
const copy=obj=>JSON.parse(JSON.stringify(obj));
const decode=str=>str.replace(/&(lt|gt|quot|#39|amp);/g,(_,key)=>({lt:'<',gt:'>',quot:'"','#39':"'",amp:'&'}[key]));
function deferred(){
  let resolve,reject;
  const promise=new Promise((ok,fail)=>{resolve=ok;reject=fail;});
  return {promise,resolve,reject};
}

// Only the controls, attribute selectors and field wrappers used by this editor.
function hostFixture(){
  const handlers={};
  let nodes=[],html='';
  function element(tag,attrs,parent){
    const dataset={},classes=new Set((attrs.class||'').split(' '));
    for(const [name,value] of Object.entries(attrs))if(name.startsWith('data-'))
      dataset[name.slice(5).replace(/-(\w)/g,(_,c)=>c.toUpperCase())]=value;
    const node={tag,attrs,dataset,parent,children:[],type:attrs.type,value:attrs.value??'',
      hidden:'hidden' in attrs,disabled:'disabled' in attrs,checked:'checked' in attrs,
      classList:{contains:c=>classes.has(c),toggle(c,on){if(on)classes.add(c);else classes.delete(c);}},
      setAttribute(k,v){attrs[k]=v;},removeAttribute(k){delete attrs[k];},
      focus(){host.focused=node;},scrollIntoView(){},
      remove(){nodes=nodes.filter(n=>!n.within(node));},
      within(root){for(let n=node;n;n=n.parent)if(n===root)return true;return false;},
      matches(sel){
        if(sel.startsWith('.'))return classes.has(sel.slice(1));
        const m=sel.match(/^(\w*)\[([\w-]+)(?:="?([^"\]]+)"?)?\]$/);
        if(!m)return sel===tag;
        return (!m[1]||m[1]===tag)&&m[2] in attrs&&(m[3]===undefined||m[3]===attrs[m[2]]);
      },
      closest(sel){return node.matches(sel)?node:parent?.closest(sel);},
      querySelectorAll(sel){
        const [first,second]=sel.split(' ');
        return nodes.filter(n=>n!==node&&n.within(node)&&
          (second?n.matches(second)&&n.parent.closest(first):n.matches(first)));
      },
      querySelector(sel){return node.querySelectorAll(sel)[0]||null;},
      click(){if(!node.disabled)return host.fire('click',node);},
      get nextElementSibling(){return parent.children[parent.children.indexOf(node)+1];}
    };
    return node;
  }
  const host=element('div',{},null);
  Object.assign(host,{isConnected:true,addEventListener:(type,fn)=>handlers[type]=fn,
    fire:(type,target,props={})=>handlers[type]({target,preventDefault(){},...props})});
  Object.defineProperty(host,'innerHTML',{get:()=>html,set(value){
    html=value;nodes=[];host.children=[];
    const stack=[host];
    for(const [,close,tag,params] of html.matchAll(/<(\/?)(\w+)\b([^<>]*)>/g)){
      if(close){assert.equal(stack.pop().tag,tag);continue;}
      const attrs={};
      for(const [,k,v] of params.matchAll(/([\w-]+)(?:="([^"]*)")?/g))attrs[k]=decode(v??'');
      const parent=stack.at(-1),n=element(tag,attrs,parent);
      if(tag==='option'&&(!parent.children.length||'selected' in attrs))parent.value=n.value;
      nodes.push(n);parent.children.push(n);
      if(!['input','br','hr'].includes(tag))stack.push(n);
    }
    assert.equal(stack.length,1);
  }});
  return host;
}
function sheet(family='UG-02'){
  return {family,framed:true,widths:[13,25,50,70],
    layers:[{key:'FOCUS_AXIS',label:'选中巷段',count:3,source:{color:'#123456',dash:'solid',width:null}},
      {key:'LABEL',label:'注记',count:8,source:{textColor:'#233445',weight:'regular',size:100}}],
    legend:[{key:'FOCUS_AXIS',layer:'FOCUS_AXIS',label:'选中巷段',source:{color:'#123456',width:25,textColor:'#233445'}},
      {key:'UNLINKED',layer:'',label:'无主图符号',source:{color:'#333333'}}]};
}
const library=(revision='r1',items=[])=>({ok:true,revision,items});
function fixture(initial={},spec=sheet()){
  const host=hostFixture(),requests=[],previews=[],stored=[],guards=[];
  const state={host,spec,requests,previews,stored,guards,busy:false,live:true};
  let ticket={styles:copy(initial)};
  const api={initial,active:()=>state.live,busy:()=>state.busy,
    remember:styles=>stored.push(styles),onDirty:blocked=>guards.push(blocked),
    preview(){
      ticket=null;state.busy=true;
      const styles=editor.current();previews.push(copy(styles));editor.start();
      return styles;
    },
    service(body){const call={body:copy(body),...deferred()};requests.push(call);return call.promise;}
  };
  const editor=window.CadAppearance.create(host,api);
  const get=selector=>{const n=host.querySelector(selector);assert.ok(n,'missing '+selector);return n;};
  const action=op=>get('[data-ink-action='+op+']');
  const field=(key,mode='item')=>get('[data-ink-id='+mode+'-'+key+'] [data-ink-field]');
  function input(node,value){
    if(node.type==='checkbox')node.checked=value;else node.value=value;
    return host.fire(node.tag==='select'||node.type==='checkbox'?'change':'input',node);
  }
  Object.assign(state,{editor,get,action,field,input,click:op=>action(op).click(),tab:k=>get('[data-ink-tab='+k+']').click(),
    edit:(key,value,mode)=>input(field(key,mode),value),name:value=>input(get('[data-ink-name]'),value),
    choose:value=>input(get('[data-ink-user]'),value),target:key=>input(get('[data-ink-target]'),key),
    data:()=>copy(editor.current()),exportable:()=>ticket&&!editor.guard()?copy(ticket.styles):null,
    ready(next=state.spec,mono=false){
      state.spec=next;state.busy=false;
      ticket={styles:editor.current()};editor.ready(next,mono);
    },
    fail(){state.busy=false;editor.fail();},
    async reply(op,result){
      const pending=state.click(op);
      assert.equal(host.attrs['aria-busy'],'true');
      requests.at(-1).resolve(result);await pending;
      assert.equal(host.attrs['aria-busy'],undefined);
    }
  });
  assert.equal(editor.guard(),true);state.ready();
  return state;
}

test('a pending edit invalidates publication until exactly that preview succeeds',()=>{
  const s=fixture();
  assert.deepEqual(s.exportable(),{});
  s.tab('layers');s.edit('width','50');s.edit('color','#CC3344');
  const desired={'UG-02':{layers:{FOCUS_AXIS:{width:50,color:'#cc3344'}}}};
  assert.deepEqual(s.data(),desired);assert.equal(s.exportable(),null);
  assert.equal(s.guards.at(-1),true);assert.equal(s.get('.ca-apply').hidden,false);
  assert.equal(s.action('apply').disabled,false);assert.equal(s.get('.ca-hex').textContent,'#cc3344');
  s.click('apply');assert.deepEqual(s.previews,[desired]);assert.equal(s.editor.guard(),true);
  s.edit('width','70');assert.deepEqual(s.data(),desired);
  s.ready();assert.deepEqual(s.exportable(),desired);assert.equal(s.guards.at(-1),false);
  assert.equal(s.action('apply').disabled,true);assert.equal(s.host.dataset.dirty,'false');
  s.editor.current()['UG-02'].layers.FOCUS_AXIS.width=13;
  s.stored.at(-1)['UG-02'].layers.FOCUS_AXIS.color='#000000';
  assert.deepEqual(s.data(),desired);
  s.edit('width','');s.get('[data-ink-clear=color]').click();
  assert.deepEqual(s.data(),{});assert.equal(s.exportable(),null);
  s.click('undo');assert.deepEqual(s.exportable(),desired);assert.equal(s.previews.length,1);
});

test('failed preview can be corrected or undone, and neither path reuses a failed ticket',()=>{
  const original={'UG-02':{frame:{banner:'A'}}},s=fixture(original);
  s.tab('frame');s.edit('banner','B','base');s.click('apply');s.fail();
  assert.equal(s.exportable(),null);assert.equal(s.action('apply').disabled,false);
  assert.equal(s.get('.ca-message').classList.contains('ca-error'),true);
  assert.equal(s.stored.length,1);
  s.click('undo');assert.deepEqual(s.previews.at(-1),original);assert.equal(s.editor.guard(),true);
  s.ready();assert.deepEqual(s.exportable(),original);
  s.edit('reference','rev 1','base');s.click('apply');s.fail();
  s.edit('reference','rev 2','base');s.click('apply');s.ready();
  assert.deepEqual(s.exportable(),{'UG-02':{frame:{banner:'A',reference:'rev 2'}}});
  s.editor.start();assert.throws(()=>s.editor.ready({family:'UG-04'}),/样式信息不完整/);
  assert.equal(s.editor.guard(),true);
});

test('family, selected row and legend linkage stay separate across native and sealed pages',()=>{
  const s=fixture();
  s.tab('layers');s.target('LABEL');s.edit('weight','bold');
  s.tab('legend');s.edit('label','New');s.edit('heading','Heading','base');
  s.edit('sync','true');s.target('UNLINKED');
  assert.equal(s.host.querySelector('[data-ink-field=sync]'),null);
  s.click('apply');s.ready();
  const first=s.data();
  assert.deepEqual(first['UG-02'],{layers:{LABEL:{weight:'bold'}},legend:{
    heading:'Heading',items:{FOCUS_AXIS:{label:'New',sync:true}}}});
  s.editor.start();s.ready({...sheet('PLAN'),framed:false},true);
  assert.equal(s.get('[data-ink-target]').value,'FOCUS_AXIS');
  assert.equal(s.host.querySelector('[data-ink-field=sample]'),null);
  assert.match(s.host.innerHTML,/灰度预览/);
  s.tab('frame');
  for(const key of ['border','banner','reference','panel','accent'])
    assert.equal(s.host.querySelector('[data-ink-field='+key+']'),null);
  s.edit('color','#223344','base');s.click('apply');s.ready();
  s.editor.start();s.ready(sheet());
  s.tab('legend');assert.equal(s.get('[data-ink-target]').value,'UNLINKED');
  s.click('reset');assert.deepEqual(s.data()['UG-02'],{layers:first['UG-02'].layers});
  s.click('undo');s.tab('layers');assert.equal(s.get('[data-ink-target]').value,'LABEL');
  assert.deepEqual(s.exportable(),{...first,PLAN:{frame:{color:'#223344'}}});
});

test('empty lists, mixed original widths and cleared overrides leave no phantom settings',async()=>{
  const s=fixture();s.tab('layers');
  assert.equal(s.field('width').value,'');assert.match(s.host.innerHTML,/多种/);
  s.edit('width','25');s.edit('width','');s.edit('color','not a colour');
  assert.deepEqual(s.data(),{});assert.equal(s.editor.guard(),false);
  s.ready({...sheet('UG-03'),layers:[],legend:[]});
  assert.match(s.host.innerHTML,/暂无可单独修改的图层/);
  s.tab('legend');assert.equal(s.host.querySelector('[data-ink-target]'),null);
  assert.match(s.host.innerHTML,/暂无可单独修改的图例/);
  await s.reply('library',library());
  assert.equal(s.action('load').disabled,true);assert.equal(s.action('save').disabled,true);
  assert.equal(s.host.querySelector('[data-ink-action=remove]'),null);
  s.click('load');assert.deepEqual(s.data(),{});
});

const frameItem={scope:'frame',name:'同名',data:{banner:'Frame',border:'corner'}};
const legendItem={scope:'legend',name:'同名',data:{heading:'Legend'}};
const applied={'UG-02':{frame:frameItem.data,legend:legendItem.data}};

test('save and load only the visible scope even when frame and legend share a preset name',async()=>{
  const s=fixture(applied);s.tab('frame');await s.reply('library',library());
  s.name('  同名  ');await s.reply('save',library('r2',[frameItem]));
  assert.deepEqual(s.requests.at(-1).body,{op:'save',revision:'r1',replace:false,...frameItem});
  s.tab('legend');assert.equal(s.action('load').disabled,true);
  s.name('同名');await s.reply('save',library('r3',[frameItem,legendItem]));
  assert.deepEqual(s.requests.at(-1).body,{op:'save',revision:'r2',replace:false,...legendItem});
  s.editor.start();s.ready(sheet('RD-02'));
  assert.equal(s.get('[data-ink-name]').value,'');
  s.choose('同名');s.click('load');s.tab('frame');s.choose('同名');s.click('load');
  assert.deepEqual(s.data(),{...applied,'RD-02':applied['UG-02']});
  assert.equal(s.exportable(),null);assert.equal(s.action('save').disabled,true);
  s.click('apply');s.ready();assert.equal(s.action('save').disabled,false);
  s.click('reset');assert.deepEqual(s.data()['RD-02'],{legend:legendItem.data});
  s.choose('');assert.equal(s.action('load').disabled,true);
  s.click('load');assert.deepEqual(s.data()['RD-02'],{legend:legendItem.data});
});

test('save and delete require the actual confirmation control and cancel when the target changes',async()=>{
  for(const op of ['save','remove']){
    const s=fixture(applied);s.tab('frame');await s.reply('library',library('r2',[frameItem]));
    s.choose('同名');s.click(op);assert.ok(s.get('.ca-verify'));
    s.click(op);assert.equal(s.requests.length,1,op+' repeated without confirming');
    s.click('cancel');assert.equal(s.host.querySelector('.ca-verify'),null);
    s.click(op);s.choose('');assert.equal(s.host.querySelector('.ca-verify'),null);
    s.choose('同名');s.click(op);
    await s.reply('yes',library('r3',op==='remove'?[]:[frameItem]));
    const expected={op,scope:'frame',name:'同名',revision:'r2'};
    if(op==='save'){expected.data=frameItem.data;expected.replace=true;}
    assert.deepEqual(s.requests.at(-1).body,expected);
    assert.deepEqual(s.exportable(),applied);
    if(op==='remove')assert.equal(s.host.querySelector('[data-ink-action=remove]'),null);
  }
});

test('stale library revision cannot erase the active preview and reload takes the newer revision',async()=>{
  const s=fixture(applied);s.tab('frame');await s.reply('library',library());
  s.name('New');const pending=s.click('save');
  s.click('reload');s.click('save');assert.equal(s.requests.length,2);
  s.requests.at(-1).reject(Error('另一窗口已修改样式库'));await pending;
  assert.match(s.get('.ca-message').textContent,/另一窗口.*刷新/);
  assert.equal(s.host.attrs['aria-busy'],undefined);assert.deepEqual(s.exportable(),applied);
  assert.equal(s.get('[data-ink-name]').value,'New');
  await s.reply('reload',{ok:true,revision:'broken'});
  assert.match(s.get('.ca-message').textContent,/不完整/);
  await s.reply('reload',library('r5',[frameItem]));
  await s.reply('save',library('r6',[frameItem,{...frameItem,name:'New'}]));
  assert.equal(s.requests.at(-1).body.revision,'r5');
  assert.deepEqual(s.exportable(),applied);
});

test('late library responses cannot replace a newer name, selection or a different sheet',async()=>{
  const other={...frameItem,name:'Other',data:{banner:'Other banner'}};
  for(const op of ['save','remove']){
    const s=fixture(applied);s.tab('frame');
    await s.reply('library',library('r1',[frameItem,other]));s.choose('同名');
    s.click(op);const pending=s.click('yes');
    const unlocked=node=>!node.disabled&&!node.inert&&!s.host.inert;
    const maySelect=unlocked(s.get('[data-ink-user]'));
    if(maySelect)s.choose('Other');
    const mayName=unlocked(s.get('[data-ink-name]'));
    if(mayName)s.name('Typed while waiting');
    s.requests.at(-1).resolve(library('r2',op==='save'?[frameItem,other]:[other]));
    await pending;
    if(maySelect)assert.equal(s.get('[data-ink-user]').value,'Other');
    if(mayName)assert.equal(s.get('[data-ink-name]').value,'Typed while waiting');
    assert.deepEqual(s.exportable(),applied);
    const reload=s.click('reload');s.editor.start();s.ready(sheet('UG-04'));
    s.requests.at(-1).resolve(library('r3',[other]));await reload;
    assert.equal(s.get('[data-ink-user]').value,'');assert.equal(s.get('[data-ink-name]').value,'');
    assert.deepEqual(s.exportable(),applied);
  }
});

test('late errors from a closed editor never overwrite the replacement interface',async()=>{
  const s=fixture();s.tab('layers');const pending=s.click('library');
  s.live=false;s.host.isConnected=false;const html=s.host.innerHTML,n=s.guards.length;
  s.requests[0].reject(Error('Late'));await pending;
  assert.equal(s.host.innerHTML,html);assert.equal(s.guards.length,n);
});

test('keyboard preview ignores IME confirmation, repeats, busy and inactive editors',()=>{
  const s=fixture();s.tab('frame');s.edit('banner','变化','base');
  const enter=extra=>s.host.fire('keydown',s.field('banner','base'),{key:'Enter',...extra});
  enter({repeat:true});enter({isComposing:true});enter({keyCode:229});
  assert.equal(s.previews.length,0);
  s.busy=true;enter();s.busy=false;s.live=false;enter();s.live=true;
  s.host.isConnected=false;enter();s.host.isConnected=true;
  assert.equal(s.previews.length,0);
  let prevented=false;enter({preventDefault(){prevented=true;}});
  assert.equal(prevented,true);assert.equal(s.previews.length,1);
  s.ready();enter();assert.equal(s.previews.length,1);
});

test('captions, preset names and error messages are text in attributes, markup and the swatch',async()=>{
  const hostile='"><img src=x onerror="x">&\'';
  const spec=sheet();spec.layers[0].label=hostile;spec.layers[0].source.color=hostile;
  spec.legend[0].label=hostile;
  const s=fixture({'UG-02':{frame:{banner:hostile}}},spec);
  const safe=()=>{
    assert.doesNotMatch(s.host.innerHTML,/<img\b|<script\b|\sonerror="/i);
    assert.doesNotMatch(s.get('.ca-swatch').innerHTML,/<img\b|<script\b|\sonerror="/i);
  };
  s.tab('layers');safe();s.tab('legend');safe();
  assert.equal(s.field('label').attrs.placeholder,hostile);
  s.tab('frame');safe();assert.equal(s.field('banner','base').value,hostile);
  await s.reply('library',library('r1',[{...frameItem,name:hostile}]));
  s.choose(hostile);s.click('remove');safe();assert.equal(s.get('[data-ink-name]').value,hostile);
  s.click('cancel');const pending=s.click('reload');s.requests.at(-1).reject(Error(hostile));
  await pending;assert.ok(s.get('.ca-message').textContent.includes(hostile));safe();
});

// Keep cad_sheet.js and cad_appearance.js intact. Stub the host RPC and the outer modal only.
async function workbench(enabled=true){
  const calls=[],failures=[],host=hostFixture(),nodes={},pin='a'.repeat(64);
  const state={nodes,host,calls,failures};
  const home={cad_sheets:true,cad_styles:enabled,workspace_id:'demo',roads:[{name:'R',sha256:pin}]};
  const dialog={open:true,addEventListener(){},removeEventListener(){}};
  const env={window,home,busy:false,snapshot:false,native:false,hub:{mode:()=> 'road'},
    roadItem:{name:'R',sha256:pin},index:1,longitudinal:false,
    $:id=>id==='dialog'?dialog:nodes[id],icon:()=>'',esc:String,field:(_,s)=>s,note:String,
    btn:()=>'',option:(v,t)=>'<option value="'+v+'">'+t+'</option>',draftGuard(){},
    modal(_,html,footer){
      for(const [,id] of (html+footer).matchAll(/\bid="(\w+)"/g)){
        nodes[id]=id==='csAppearance'?host:{
          isConnected:true,value:id==='csSource'?'0':'',hidden:true,checked:false,parentElement:{},
          style:{setProperty(){}},classList:{toggle(){},add(){},remove(){}},setAttribute(){},removeAttribute(){},
          focus(){},scrollTo(){},getBoundingClientRect:()=>({left:0,top:0,width:420,height:297}),addEventListener(){},decode:async()=>{},
          set innerHTML(v){this.length=(v.match(/<option /g)||[]).length;}
        };
      }
    },
    run(_,fn){
      env.busy=true;
      return state.pending=fn().catch(err=>failures.push(err.message)).finally(()=>{env.busy=false;});
    },
    async call(type,args){
      assert.equal(type,'export');calls.push(copy(args));
      if(args.kind==='cad_style_library')return library();
      if(args.task==='publish')return {ok:true,ticket:args.ticket,manifest_sha256:pin,folder:'demo',pages:1,
        file:'page.dxf',pdf:'page.pdf',manifest:'info.json'};
      const pages=[{code:'RD-01',title:'plan'},{code:'RD-02',title:'cross'}];
      if(state.failOnce){state.failOnce=false;throw Error('preview failed');}
      const reply={ok:true,page:args.page,mode:'road',mono:args.mono,preview:'iVBORw0KGgoA',pages,
        ticket:String(calls.length).padStart(64,'0')};
      if(enabled)reply.appearance=sheet(pages[args.page].code);
      state.reply=reply;
      return reply;
    }
  };
  vm.runInNewContext(fs.readFileSync(path.join(path.dirname(filename),'cad_sheet.js'),'utf8'),env);
  env.cadSheets.open({name:'demo',roads:['R']});
  await state.pending;assert.deepEqual(failures,[]);
  return state;
}
test('real sheet controller rejects dirty and failed exports and sends the retried styles with the new ticket',async()=>{
  const app=await workbench(),{host,nodes,calls}=app;
  assert.deepEqual(calls[0].styles,{});
  host.querySelector('[data-ink-tab=frame]').click();
  const edit=value=>{
    const field=host.querySelector('[data-ink-field=banner]');field.value=value;
    host.fire('input',field);
  };
  edit('Draft');assert.equal(nodes.csPublish.disabled,true);
  nodes.csPublish.onclick();assert.equal(calls.length,1);
  app.failOnce=true;
  await host.querySelector('[data-ink-action=apply]').click();
  assert.deepEqual(app.failures,['preview failed']);assert.equal(nodes.csPublish.disabled,true);
  nodes.csPublish.onclick();assert.equal(calls.length,2);
  edit('Final');await host.querySelector('[data-ink-action=apply]').click();
  assert.equal(calls[0].page,1);
  const styles={'RD-02':{frame:{banner:'Final'}}};
  assert.deepEqual(calls[2].styles,styles);assert.equal(nodes.csPublish.disabled,false);
  await host.querySelector('[data-ink-action=library]').click();
  assert.deepEqual(calls[3],{kind:'cad_style_library',op:'list'});
  await nodes.csPublish.onclick();
  assert.deepEqual(calls[4],{...calls[2],task:'publish',ticket:app.reply.ticket,book:false,dwg:false});
  assert.deepEqual(app.failures,['preview failed']);
});
test('legacy workbench omits the unsupported styles field and uses its original ticket',async()=>{
  const app=await workbench(false);
  assert.equal(app.nodes.csAppearance,undefined);assert.equal('styles' in app.calls[0],false);
  await app.nodes.csPublish.onclick();
  assert.equal('styles' in app.calls[1],false);assert.equal(app.calls[1].ticket,app.reply.ticket);
  assert.deepEqual(app.failures,[]);
});

test('case-equivalent names recognized by the shared library require overwrite confirmation',async()=>{
  const s=fixture(applied);
  s.tab('frame');await s.reply('library',library('r1',[{...frameItem,name:'Straße'}]));
  s.name('STRASSE');s.click('save');
  assert.equal(s.requests.length,1);
  s.click('cancel');assert.deepEqual(s.exportable(),applied);
});

test('real page changes preserve each family and publish only the latest colour-mode ticket',async()=>{
  const {nodes,host,calls,failures}=await workbench();
  const edit=text=>{
    const field=host.querySelector('[data-ink-field=banner]');
    field.value=text;host.fire('input',field);
  };
  host.querySelector('[data-ink-tab=frame]').click();
  nodes.csPage.value='1';nodes.csPage.selectedIndex=1;nodes.csVolume.value='';
  edit('Cross section');
  for(const id of ['csPage','csPrev','csNext','csSource','csVolume','csRoadBack','csRoadThis','csRoadAhead','csRoadOrigin'])
    assert.equal(nodes[id].disabled,true,id);
  nodes.csPage.value='0';await nodes.csPage.onchange();assert.equal(nodes.csPage.value,'1');
  nodes.csVolume.value='5';await nodes.csVolume.onchange();assert.equal(nodes.csVolume.value,'');
  nodes.csSource.value='6';await nodes.csSource.onchange();assert.equal(nodes.csSource.value,'0');
  await nodes.csPrev.onclick();assert.equal(calls.length,1);
  assert.equal(host.querySelector('[data-ink-field=banner]').value,'Cross section');
  await host.querySelector('[data-ink-action=apply]').click();
  assert.equal(calls[1].page,1);
  assert.deepEqual(calls[1].styles,{'RD-02':{frame:{banner:'Cross section'}}});
  assert.equal(nodes.csPage.disabled,false);assert.equal(nodes.csSource.disabled,true);
  nodes.csPage.value='0';await nodes.csPage.onchange();
  assert.equal(calls[2].page,0);
  assert.equal(host.querySelector('[data-ink-field=banner]').value,'');
  edit('Plan');await nodes.csMono.onclick();
  assert.equal(calls[3].mono,true);
  assert.deepEqual(calls[3].styles,{'RD-02':{frame:{banner:'Cross section'}},'RD-01':{frame:{banner:'Plan'}}});
  nodes.csPage.value='1';await nodes.csPage.onchange();
  assert.equal(host.querySelector('[data-ink-field=banner]').value,'Cross section');
  assert.equal(calls[4].page,1);assert.equal(calls[4].mono,true);
  assert.deepEqual(calls[4].styles,calls[3].styles);
  await nodes.csPublish.onclick();
  assert.deepEqual(calls[5],{...calls[4],ticket:'5'.padStart(64,'0'),task:'publish',book:false,dwg:false});
  assert.deepEqual(failures,[]);
});

test('unmatched, fixed or absent legend and layer presets cannot erase the current sheet',async()=>{
  const input={'UG-02':{layers:{FOCUS_AXIS:{color:'#ff6611'},LABEL:{size:95}}}};
  const s=fixture(input);s.tab('layers');
  await s.reply('library',library('rev5',[
    {name:'Road',scope:'layers',data:{DESIGN_LINE:{width:50}}},
    {name:'Mixed',scope:'layers',data:{DESIGN_LINE:{width:25},FOCUS_AXIS:{color:'#11ff66',fill:'#123abc'}}},
    {name:'No ground',scope:'legend',data:{items:{FOCUS_AXIS:{label:'Survey'}}}},
    {name:'Text',scope:'legend',data:{heading:'Legend'}},
    {name:'Native',scope:'frame',data:{border:'corner',banner:'Q'}}]));
  s.choose('Road');s.click('load');
  assert.deepEqual(s.exportable(),input);assert.match(s.get('.ca-message').textContent,/原设置已保留/);
  s.choose('Mixed');s.click('load');
  assert.match(s.get('.ca-message').textContent,/仅套用/);
  assert.deepEqual(s.data()['UG-02'].layers,{FOCUS_AXIS:{color:'#11ff66'},LABEL:{size:95}});
  s.click('undo');s.tab('legend');
  const fixed=sheet();fixed.legend[0].fixed=true;fixed.legend[0].layer='';
  fixed.heading=false;fixed.sample=false;s.ready(fixed);
  for(const id of ['label','heading','sample','sync','color'])assert.equal(s.host.querySelector('[data-ink-field='+id+']'),null);
  for(const name of ['No ground','Text']){
    s.choose(name);s.click('load');assert.deepEqual(s.exportable(),input);
    assert.match(s.get('.ca-message').textContent,/没有可用项/);
  }
  s.ready({...sheet('UG-03'),legend:[]});s.choose('Text');s.click('load');assert.deepEqual(s.exportable(),input);
  s.ready({...sheet('PLAN'),framed:false});s.tab('frame');s.choose('Native');s.click('load');assert.deepEqual(s.exportable(),input);
});

test('effective colour sample follows the main layer and a separately synced legend',()=>{
  const s=fixture();s.tab('layers');s.edit('color','#bd1001');
  s.tab('legend');assert.equal(s.field('color').value,'#bd1001');
  assert.match(s.get('.ca-inherit').textContent,/沿用图层/);
  assert.match(s.get('.ca-swatch').innerHTML,/#bd1001/);
  s.edit('color','#0eaf54');s.edit('sync','true');s.tab('layers');
  assert.match(s.get('.ca-swatch').innerHTML,/#0eaf54/);
  assert.match(s.get('.ca-inherit').textContent,/图例同步/);
  s.tab('legend');s.edit('sync','false');
  assert.equal(s.data()['UG-02'].legend.items.FOCUS_AXIS.sync,false);
  s.tab('layers');assert.match(s.get('.ca-swatch').innerHTML,/#bd1001/);
  assert.equal(s.get('.ca-inherit').hidden,true);
});

test('normalizes pasted labels, explains saving, and only exits on explicit discard',async()=>{
  const s=fixture();s.tab('frame');await s.reply('library',library());
  const save=()=>s.action('save'),why=()=>s.get('.ca-why').textContent;
  assert.equal(save().disabled,true);assert.match(why(),/先修改/);
  let exits=0;const quit=()=>exits++;
  assert.equal(s.editor.requestLeave(quit),false);
  s.edit('banner','  A\u030a 侧栏　','base');assert.equal(s.data()['UG-02'].frame.banner,'Å 侧栏');
  assert.match(why(),/更新预览/);assert.equal(s.editor.requestLeave(quit),true);
  s.host.fire('change',s.field('banner','base'));assert.equal(s.get('.ca-exit').hidden,false);
  s.click('stay');assert.equal(exits,0);assert.equal(s.get('.ca-exit').hidden,true);
  s.editor.requestLeave(quit);s.click('discard');s.click('discard');assert.equal(exits,1);
  s.click('apply');s.ready();assert.equal(s.field('banner','base').value,'Å 侧栏');
  assert.match(why(),/样式名称/);assert.equal(save().disabled,true);s.name('  ');assert.equal(save().disabled,true);
  s.name('Mine');assert.equal(save().disabled,false);assert.equal(s.get('.ca-why').hidden,true);
  s.tab('legend');s.edit('sync','true');s.edit('sync','false');
  assert.equal(s.exportable(),null);
  s.get('[data-ink-clear=sync]').click();
  assert.ok(s.exportable());assert.equal(s.editor.guard(),false);
});

test('partial presets preserve omitted title, layer, label and sync fields and can explicitly unlink', async()=>{
  const axis={label:'Main',color:'#aabbcc',sync:true};
  const initial={'UG-02':{frame:{banner:'Local',reference:'B-17',border:'corner'},
    layers:{FOCUS_AXIS:{dash:'axis',color:'#112233'}},legend:{heading:'Mine',items:{FOCUS_AXIS:axis}}}};
  const s=fixture(initial);s.tab('frame');
  await s.reply('library',library('rev5',[
    {name:'Frame',scope:'frame',data:{color:'#17566e'}},
    {name:'Line',scope:'layers',data:{FOCUS_AXIS:{width:50}}},
    {name:'Width',scope:'legend',data:{items:{FOCUS_AXIS:{width:50}}}},
    {name:'Unlink',scope:'legend',data:{items:{FOCUS_AXIS:{sync:false}}}},
    {name:'Legacy',scope:'legend',data:{size:110,heading:'Legacy'}}
  ]));
  s.choose('Frame');s.click('load');
  assert.deepEqual(s.data()['UG-02'].frame,{...initial['UG-02'].frame,color:'#17566e'});
  s.tab('layers');s.choose('Line');s.click('load');
  assert.deepEqual(s.data()['UG-02'].layers.FOCUS_AXIS,{dash:'axis',color:'#112233',width:50});
  s.tab('legend');s.choose('Width');s.click('load');
  assert.deepEqual(s.data()['UG-02'].legend,{heading:'Mine',items:{FOCUS_AXIS:{...axis,width:50}}});
  assert.match(s.get('.ca-message').textContent,/同步主图/);
  s.choose('Unlink');s.click('load');
  const expected={label:'Main',color:'#aabbcc',width:50,sync:false};
  assert.deepEqual(s.data()['UG-02'].legend.items.FOCUS_AXIS,expected);
  s.choose('Legacy');s.click('load');
  assert.deepEqual(s.data()['UG-02'].legend,{heading:'Legacy',items:{FOCUS_AXIS:expected}});
  assert.match(s.get('.ca-message').textContent,/仅套用/);
  s.click('undo');assert.deepEqual(s.data(),initial);
});

test('a sync directive has three distinct states and clearing it alone restores the original ticket',()=>{
  const s=fixture();s.tab('legend');
  const clear=()=>s.get('[data-ink-clear=sync]');
  assert.equal(s.field('sync').tag,'select');
  assert.equal(s.field('sync').value,'');assert.ok(clear().disabled);
  assert.deepEqual(s.field('sync').children.map(n=>n.value),['','false','true']);
  assert.match(s.host.innerHTML,/未指定.*明确关闭.*开启同步/);
  s.edit('sync','');assert.deepEqual(s.exportable(),{});
  s.edit('sync','false');
  assert.deepEqual(s.data(),{'UG-02':{legend:{items:{FOCUS_AXIS:{sync:false}}}}});
  assert.equal(clear().disabled,false);assert.equal(s.exportable(),null);
  s.edit('sync','');assert.ok(clear().disabled);assert.deepEqual(s.exportable(),{});
  s.edit('sync','true');assert.equal(s.data()['UG-02'].legend.items.FOCUS_AXIS.sync,true);
  s.edit('sync','false');clear().click();
  assert.deepEqual(s.exportable(),{});assert.equal(s.field('sync').value,'');
  assert.equal(s.host.focused,s.field('sync'));assert.ok(clear().disabled);
  s.edit('label','No change to link');s.target('UNLINKED');s.target('FOCUS_AXIS');
  assert.equal(s.field('sync').value,'');
  assert.deepEqual(s.data()['UG-02'].legend.items.FOCUS_AXIS,{label:'No change to link'});
});

test('manual off and preset off survive preview, local save and reuse over a linked road design line',async()=>{
  const spec=sheet('RD-02'),source={width:35,color:'#123456',dash:'solid'};
  spec.widths.push(35);
  spec.layers=[{key:'DESIGN_LINE',label:'设计横断线',count:2,source}];
  spec.legend=[{key:'DESIGN_LINE',layer:'DESIGN_LINE',label:'设计横断线',source:{...source,weight:'regular',textColor:'#000000'}}];
  const initial={'RD-02':{layers:{DESIGN_LINE:{width:70}},legend:{heading:'Local',items:{
    DESIGN_LINE:{label:'My design',width:35,sync:true},OTHER:{sync:true,color:'#123456'}}}}};
  const preset={name:'解除',scope:'legend',data:{items:{DESIGN_LINE:{weight:'bold',sync:false}}}};
  for(const method of ['load','manual']){
    const s=fixture(initial,spec);
    const chip=()=>s.get('.ca-swatch').innerHTML;
    s.tab('layers');assert.ok(chip().includes('stroke-width="'+35/18+'"'));
    s.tab('legend');await s.reply('library',library('r1',[preset]));
    assert.equal(s.field('sync').value,'true');assert.deepEqual(s.exportable(),initial);
    if(method==='load'){
      s.choose(preset.name);s.click('load');
      assert.match(s.get('.ca-message').textContent,/明确关闭同步/);
    }else{
      s.edit('sync','false');s.edit('weight','bold');
    }
    const expected=copy(initial);Object.assign(expected['RD-02'].legend.items.DESIGN_LINE,{weight:'bold',sync:false});
    assert.equal(s.field('sync').value,'false');assert.deepEqual(s.data(),expected);
    assert.ok(chip().includes('stroke-width="'+35/18+'"'));
    s.tab('layers');assert.ok(chip().includes('stroke-width="'+70/18+'"'));
    s.tab('legend');s.name('副本');assert.ok(s.action('save').disabled);
    s.click('apply');s.ready();assert.equal(s.field('sync').value,'false');
    assert.deepEqual(s.exportable(),expected);
    const saved={name:'副本',scope:'legend',data:expected['RD-02'].legend};
    await s.reply('save',library('r2',[preset,saved]));
    assert.deepEqual(s.requests.at(-1).body,{op:'save',revision:'r1',replace:false,...saved});
    s.edit('sync','true');s.choose(saved.name);s.click('load');
    assert.equal(s.field('sync').value,'false');assert.deepEqual(s.exportable(),expected);
    s.edit('sync','');assert.deepEqual(s.data()['RD-02'].legend.items.DESIGN_LINE,
      {label:'My design',width:35,weight:'bold'});
    s.click('undo');assert.deepEqual(s.exportable(),expected);
  }
});

test('legend cross inherits the layer fill and outline, explicit fields alone override and sync back',()=>{
  const spec=sheet('RD-01'),source={symbol:'circle',point:100,width:25,color:'#001122',fill:'#eeeeee'};
  spec.layers=[{key:'SELECTED',label:'所选中桩',count:2,source}];
  spec.legend=[{key:'SELECTED',layer:'SELECTED',label:'所选中桩',source:{...source,textColor:'#123456'}}];
  const initial={'RD-01':{layers:{SELECTED:{symbol:'cross',fill:'#55aa66',color:'#1234ab',width:50,point:120}}}};
  const s=fixture(initial,spec),chip=()=>s.get('.ca-swatch').innerHTML;
  s.tab('legend');
  assert.equal(s.field('symbol').value,'');assert.equal(s.field('fill').value,'#55aa66');
  assert.equal(s.field('color').value,'#1234ab');assert.match(s.get('.ca-inherit').textContent,/沿用图层.*填充色.*点符号/);
  assert.match(chip(),/<path d="M42.5,7.5 47.5,7.5 [^"]+Z" fill="#55aa66" stroke="#1234ab"/);
  assert.equal(chip().match(/<path/g).length,1);
  s.edit('fill','#ee1122');s.edit('sync','true');s.tab('layers');
  assert.match(chip(),/Z" fill="#ee1122" stroke="#1234ab"/);
  s.tab('legend');s.edit('sync','false');s.tab('layers');
  assert.match(chip(),/Z" fill="#55aa66" stroke="#1234ab"/);
  s.tab('legend');assert.match(chip(),/Z" fill="#ee1122" stroke="#1234ab"/);
  s.get('[data-ink-clear=fill]').click();assert.match(chip(),/Z" fill="#55aa66" stroke="#1234ab"/);
  assert.deepEqual(s.data()['RD-01'].layers,initial['RD-01'].layers);
});

test('inactive family pen fields do not draw a false filled cross for a protected hollow circle',()=>{
  const spec=sheet('RD-01'),source={point:100,color:'#001122',width:35};
  spec.layers=[{key:'SELECTED',label:'point',count:1,source}];
  spec.legend=[{key:'SELECTED',layer:'SELECTED',label:'point',source:{...source,textColor:'#123456'}}];
  const config={symbol:'cross',fill:'#c40a19'};
  const initial={'RD-01':{layers:{SELECTED:config},legend:{items:{SELECTED:config}}}};
  const s=fixture(initial,spec);
  for(const group of ['layers','legend']){
    s.tab(group);const swatch=s.get('.ca-swatch').innerHTML;
    assert.match(swatch,/<circle [^>]*fill="none"/);assert.doesNotMatch(swatch,/#c40a19|<path/);
    assert.deepEqual(s.exportable(),initial);
  }
});
