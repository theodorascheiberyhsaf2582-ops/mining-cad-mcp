/* Explicit handoff between the immutable whole-mine lesson and a working revision. */
'use strict';
window.MineExamples=({$,btn,esc,field,note,txt,option,pathRow,modal,close,call,run,toast,state,activate,refreshCatalog})=>{
  const cases={
    yunxiu_physical:{name:'云岫-实体井巷',title:'实体井巷 · 238 条轴线',
      note:'含溜井、硐室连接和采场等效通道。用于几何联用，不作为完整通风工况。'},
    yunxiu_air:{name:'云岫-通风教学',title:'通风教学 · 199 条风路',
      note:'196 条共用轴线和 3 条虚拟边界。新副本按零初值建网并独立试算，不继承原生 F5 存档。'}
  };
  const known=key=>typeof key==='string'&&Object.prototype.hasOwnProperty.call(cases,key);
  const code=id=>'V'+String(id).padStart(3,'0');
  const options=()=>Object.keys(cases).map(k=>option(k,'云岫 · '+cases[k].title)).join('');
  const description=key=>known(key)?note(cases[key].note):'';
  let choice=null;
  function available(catalog,base){
    const taken=new Set(catalog.sessions.map(s=>s.session.toLowerCase()));
    if(!taken.has(base.toLowerCase()))return base;
    for(let n=2;n<=999;n++){
      const next=base+'-'+String(n).padStart(2,'0');
      if(!taken.has(next.toLowerCase()))return next;
    }
    return '';
  }
  function start({key,id=null,nodes=null}){
    if(!known(key)||id!==null&&(!Number.isInteger(id)||id<1||id>238||
      !Array.isArray(nodes)||nodes.length!==2||!nodes.every(x=>typeof x==='string')))return '未找到对应的教学轴线。';
    const {busy,draft,ready}=state();
    if(!ready||busy||$('dialog').open)return '请稍候，工作台正在处理请求。';
    if(draft)return '请先回到工作台提交或撤销当前输入。';
    if(!$('yxCase')?.open)return '请从全矿画面选择会话。';
    $('yxCase').close();
    run('检索对应的井巷会话',async()=>{
      const catalog=await refreshCatalog(),picked=cases[key];
      const matches=catalog.sessions.filter(s=>s.example===key&&s.teaching===true&&s.kind==='network');
      choice={key,id,nodes,matches};
      const title=(id?code(id)+'　'+nodes.join(' → ')+'　/　':'')+picked.title;
      const existing=matches.length?field('选择已有会话','<select id="yxExisting">'+
        matches.map((m,i)=>option(i,m.session+' · 第 '+m.no+' 版',m.session===state().session?.session)).join('')+'</select>')+
        btn('yxUse',id?'进入会话并定位':'进入已有会话','aim','primary full'):'';
      modal('云岫 · 井巷联用',note(title)+existing+
        '<h3>新建独立副本</h3>'+note(picked.note)+
        field('新会话名称',txt('yxName','输入未使用的名称'))+pathRow(catalog.workspace)+
        note('内置全矿保留原始参数。新会话独立保存，默认关闭监听。'),
        btn('yunxiu','返回全矿','left','framed')+btn('yxMake',id?'新建并定位':'创建新会话','plus',matches.length?'framed':'primary'));
      $('yxName').value=available(catalog,picked.name);
    });
    return '';
  }
  function connect(action){
    const c=choice;
    if(!c||!$('dialog').open||!$('yxName'))return;
    const create=action==='yxMake';
    const name=$('yxName').value.trim(),item=c.matches[Number($('yxExisting')?.value)];
    if(create&&!name)throw Error('请填写未使用的名称。');
    if(!create&&!item)throw Error('请重新选择会话。');
    return run(create?'生成三端工作副本并回读':'核对会话来源与当前版本',async()=>{
      const data=create?await call('new',{session:name,example:c.key}):
        await call('state',{session:item.session,include:true,verify:true,inspect:true});
      if(data.example!==c.key||data.teaching!==true||data.kind!=='network'||!data.model||
         data.session!==(create?name:item.session))throw Error('来源与当前示范不一致，已停止跳转。');
      if(!create&&item.revision!==data.revision)throw Error('会话版本已变化，请返回全矿后重新选择。');
      const row=c.id?data.model.segments.find(x=>x.airway_id===c.id):null;
      if(c.id&&(!row||row.start_node!==c.nodes[0]||row.end_node!==c.nodes[1]))
        throw Error('节点编号与全矿原图不一致，未自动定位。');
      choice=null;
      close();activate(data,c.id);
      try{await refreshCatalog();}catch{toast('已打开会话，目录刷新未完成。请稍后刷新。',true);return;}
      toast((create?'已创建 ':'已打开 ')+data.session+(c.id?'　·　已选中 '+code(c.id):''));
    });
  }
  function reverse(session,row){
    if(!known(session?.example)||!session.teaching||!Number.isInteger(row?.airway_id))return '';
    if(row.airway_id>238)return note('通风虚拟边界，在全矿中没有实体井巷。');
    return '<div class="gap"></div>'+btn('yxLocate','全矿对照 · '+code(row.airway_id),'aim','framed full');
  }
  function locate(session,row){
    if(!known(session?.example)||!session.teaching||row.airway_id>238)return;
    const rows=session.model?.segments?.filter(x=>x.airway_id<=238).map(x=>({
      id:x.airway_id,from:x.start_node,to:x.end_node,a:x.start_m,b:x.end_m,width:x.width_m,height:x.height_m,
      k:x.k_kg_m3,u:x.u_axis,v:x.v_axis,independent:x.independent_m3s,saved:x.saved_m3s
    }));
    return window.MiningShowcase({key:session.example,id:code(row.airway_id),no:session.no,
      rows:rows?.length===(session.example==='yunxiu_air'?196:238)?rows:null,
      from:row.start_node,to:row.end_node,a:row.start_m,b:row.end_m,width:row.width_m,height:row.height_m,
      length:row.length_m,k:row.k_kg_m3,flow:row.saved_m3s??row.independent_m3s??null,
      saved:Number.isFinite(row.saved_m3s)}).catch(e=>toast(e.message,true));
  }
  return {known,options,description,start,connect,reverse,locate};
};
