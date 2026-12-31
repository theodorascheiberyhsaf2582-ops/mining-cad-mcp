/* Small immutable handoff to the mine viewer. No timers, file access or save commands. */
'use strict';
window.MineLive=(()=>{
  const cases={yunxiu_air:196,yunxiu_physical:238};
  const digest=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
  const label=n=>'V'+String(n).padStart(3,'0');
  // Keep the physical definition only. Derived coordinates and losses follow the projected geometry and flow.
  const facilities={
    door:['风门','#fbb13f',{closed:'关闭有漏风',open:'开启'}],
    stopping:['密闭','#f35e5c',{sealed:'完全密闭',leaky:'有漏风'}],
    regulator:['调节风窗','#35b5fc',{throttled:'调节中',open:'全开'}],
    curtain:['风帘','#b595ff',{lowered:'放下',raised:'掀起'}]
  };
  // The standalone handoff accepts a missing legacy type, never the UI sentinel.
  const doors={ordinary:'普通风门',automatic:'自动风门',regulating:'调节风门'};
  function facility(x,air){
    const c=x.control;
    if(c==null)return null;
    const {kind,state,position,resistance_ns2_m8:r,basis,door_type}=c;
    const typed=Object.hasOwn(c,'door_type');
    const f=typeof kind==='string'&&Object.hasOwn(facilities,kind)&&facilities[kind];
    const extra=['closed','leaky','throttled','lowered'].includes(state);
    if(!air||!f||typeof state!=='string'||!Object.hasOwn(f[2],state)||
       typed&&(kind!=='door'||typeof door_type!=='string'||!Object.hasOwn(doors,door_type))||
       !Number.isFinite(position)||position<=0||position>=1||!Number.isFinite(r)||
       (extra?r<=0||r>=1e9:r!==0)||typeof basis!=='string'||!basis.trim()||[...basis].length>96||
       state==='sealed'&&[x.independent_m3s,x.saved_m3s].some(q=>q!=null&&Math.abs(q)>1e-9))
      throw Error('设施参数或密闭风量异常，请在工作台复核。');
    const name=typed?doors[door_type]:kind==='door'?'风门 · 门型待核':f[0];
    return {kind,...(typed?{door_type}:{}),state,position,resistance_ns2_m8:r,basis,label:name+' · '+f[2][state],color:f[1]};
  }
  function key(s){
    if(!s||!Object.prototype.hasOwnProperty.call(cases,s.example)||s.kind!=='network'||s.teaching!==true||
        typeof s.session!=='string'||!s.session||!Number.isSafeInteger(s.no)||s.no<1||!digest(s.revision)||!digest(s.source_sha256))
      throw Error('需要有明确来源和版号的云岫教学会话。');
    return {key:s.example,session:s.session,source:s.source_sha256,no:s.no,revision:s.revision};
  }
  function capable(s){try{key(s);return true;}catch{return false;}}
  function message(s){
    if(!s)return '尚未读到已核对的会话。';
    if(s.state==='interrupted')return '上次写入未完成，请先处理恢复。';
    if(s.state==='conflict')return '副本有字段冲突，请先核对来源。';
    if(s.state==='blocked'||s.monitor?.error)return '副本核对未通过，请返回工作台查看。';
    if(s.state==='review')return '有单独移动的标记或需确认的改动，请在工作台复核。';
    if(s.state==='no_change')return '该次保存未改变模型参数，请在工作台核对文件。';
    if(s.monitor?.enabled&&s.monitor.phase==='writing')return '正在重建工作副本，保留上次完整版本。';
    if(s.settling||(s.monitor?.enabled&&s.monitor.phase==='settling'))return '正在等副本保存完毕，保留上次完整版本。';
    if(s.state!=='clean'||s.pending?.length)return '有待接收的保存，仍显示上次完整版本。';
    return '';
  }
  function watcher(s){
    return s?.monitor?.enabled?'here':s?.monitor?.elsewhere?'elsewhere':'off';
  }
  function entry(s,n,follow=false){
    const k=key(s);
    if(!Number.isInteger(n)||n<1||n>238)throw Error('请选择实体井巷，外部计算边界不进入全矿。');
    if(follow&&message(s))throw Error(message(s));
    const segments=s.model?.segments;
    if(!Array.isArray(segments))throw Error('会话数据不完整。');
    const pick=segments.find(x=>x.airway_id===n);
    if(!pick)throw Error('查不到所选井巷。');
    const rows=segments.filter(x=>x.airway_id<=238).map(x=>({
      id:x.airway_id,from:x.start_node,to:x.end_node,a:x.start_m,b:x.end_m,width:x.width_m,height:x.height_m,
      k:x.k_kg_m3,u:x.u_axis,v:x.v_axis,independent:x.independent_m3s,saved:x.saved_m3s,
      control:facility(x,k.key==='yunxiu_air')
    }));
    if(rows.length!==cases[k.key]||new Set(rows.map(r=>r.id)).size!==rows.length||
       segments.some(x=>!Number.isSafeInteger(x.airway_id)||x.airway_id<1))
      throw Error('会话与全矿轴线数量不符，无法对照。');
    if(k.key==='yunxiu_air'){
      const other=segments.filter(x=>x.airway_id>238);
      const ids=other.map(x=>x.airway_id).sort((a,b)=>a-b);
      if(other.some(x=>x.control!=null))throw Error('外部计算边界不得带设施。');
      if(ids.length!==3||ids[0]!==239||ids[1]!==240||ids[2]!==241)
        throw Error('云岫通风计算边界有变化。');
      if(!['saved','independent'].includes(s.flow_source)||!rows.every(x=>Number.isFinite(x.independent)&&
        (s.flow_source==='saved'?Number.isFinite(x.saved):x.saved==null)))throw Error('风量与版本来源不一致。');
    }else if(segments.length!==238||s.flow_source!=='none')throw Error('云岫实体范围有变化。');
    return {...k,id:label(n),follow,watch:watcher(s),canTest:s.components?.ventsim===true&&k.key==='yunxiu_air',
      rows,from:pick.start_node,to:pick.end_node,a:pick.start_m,b:pick.end_m,
      width:pick.width_m,height:pick.height_m,length:pick.length_m,k:pick.k_kg_m3,
      flow:pick.saved_m3s??pick.independent_m3s??null,saved:Number.isFinite(pick.saved_m3s)};
  }
  function inspect(prev,s){
    let now;
    try{now=key(s);}catch{return {issue:'未能核对会话来源，保持原显示。'};}
    if(!prev||prev.session!==now.session||prev.key!==now.key||prev.source!==now.source)
      return {issue:'会话或来源已改变，请从工作台重新定位。'};
    const reason=message(s);
    if(reason)return {issue:reason};
    if(now.no===prev.no&&now.revision===prev.revision)return {same:true};
    if(now.no<=prev.no||now.revision===prev.revision||!Array.isArray(s.history)||
      s.history.some(h=>!h||!Number.isSafeInteger(h.no)||h.no<1||!digest(h.sha256))||
      !s.history.some(h=>h.no===prev.no&&h.sha256===prev.revision)||
      s.history.at(-1)?.no!==now.no||s.history.at(-1)?.sha256!==now.revision)
      return {issue:'版本记录不连续，请返回工作台重新定位。'};
    const index=s.history.findIndex(h=>h.no===prev.no);
    const trail=s.history.slice(index);
    if(trail.length!==now.no-prev.no+1||s.history.some((h,i)=>h.no!==s.history[0].no+i)||
       new Set(s.history.map(h=>h.sha256)).size!==s.history.length)
      return {issue:'版本记录不连续，请返回工作台重新定位。'};
    return {advanced:true};
  }
  const distance=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]));
  function delta(prev,next){
    if(!prev||!next)return null;
    const byId=new Map(prev.rows.map(r=>[r.id,r]));
    let q=0,reset=0,accepted=0,materials=0,controls=0,geometry=[],nodes=new Set();
    const moved=new Map();
    for(const r of next.rows){
      const before=byId.get(r.id);
      if(!before||before.from!==r.from||before.to!==r.to)throw Error('节点方向不一致，已停止更新。');
      let altered=r.width!==before.width||r.height!==before.height;
      for(const [node,p] of [[r.from,'a'],[r.to,'b']]){
        const d=distance(r[p],before[p]);
        if(d>1e-7){nodes.add(node);altered=true;moved.set(node,d);}
      }
      if(altered)geometry.push(label(r.id));
      if(r.k!==before.k)materials++;
      if(['kind','door_type','state','position','resistance_ns2_m8','basis'].some(k=>r.control?.[k]!==before.control?.[k]))controls++;
      if(Number.isFinite(r.independent)&&Number.isFinite(before.independent)&&Math.abs(r.independent-before.independent)>1e-7)q++;
      if(Number.isFinite(before.saved)&&!Number.isFinite(r.saved))reset++;
      if(!Number.isFinite(before.saved)&&Number.isFinite(r.saved))accepted++;
    }
    return {from:prev.no,to:next.no,geometry,nodes:nodes.size,peak:Math.max(0,...moved.values()),materials,q,reset,accepted,...(controls?{controls}:{})};
  }
  function anchors(plan,origin,axes){
    const ties={PORT:'斜坡道口',M0:'主井口',A0:'副井口',F0:'回风井口'};
    const affected=new Map(),warnings=[],gap=[];
    for(const v of plan.entries.values())for(const [node,point] of [[v.from,v.a],[v.to,v.b]]){
      if(!origin[node]||affected.has(node))continue;
      const d=distance(point,origin[node]);
      if(d<=1e-6)continue;
      affected.set(node,d);
      if(Object.hasOwn(ties,node))warnings.push({name:ties[node],id:label(v.id),d});
    }
    if(plan.air)for(const a of axes){
      if(!plan.entries.has(a.id)&&a.nodes.some(n=>affected.has(n)))gap.push(a.id);
    }
    return {warnings,gap};
  }
  // The editor save is a disposable view. Never mutate publication or draft data.
  function mapModel(rt,model,m){
    const f=rt?.files;
    const validGroup=v=>typeof v==='string'&&/^[A-F0-9]{12}$/.test(v);
    if(!m||m.schema!=='mine-saved-flow-map/1'||m.flow_axis!=='design'||
       !f?.active||f.observer||f.phase!=='following'||m.session!==rt.session||m.revision!==rt.revision||
       m.head!==f.latest?.token||!validGroup(m.head)||!validGroup(m.token)||f.latest?.live_revision!==rt.live_revision||
       m.live_revision!==rt.live_revision||model?.live_revision!==rt.live_revision||
       !digest(m.flow_sha256)||!digest(m.sha256)||m.received!==f.received||
       !Number.isSafeInteger(m.received)||m.received<1||!Number.isSafeInteger(m.version)||
       !Number.isSafeInteger(f.latest.version)||!Array.isArray(f.vent_editions)||
       !f.vent_editions.includes(m.version)||m.version<1||m.version>f.latest.version||
       m.version===f.latest.version&&m.head!==m.token||
       m.threshold_m3s!==.0001||m.native_window_write!==false||m.native_solver_verified!==false||m.production_approval!==false||
       !Array.isArray(m.values)||!m.values.length||m.values.length!==model.segments?.length||
       m.values.length>250||m.reference!==null&&(!digest(m.reference?.sha256)||
       !validGroup(m.reference.token)||!Number.isSafeInteger(m.reference.received)||m.reference.received<1||
       m.reference.received>m.received||!f.vent_editions.includes(m.reference.version)||
       !Number.isSafeInteger(m.reference.version)||m.reference.version<1||m.reference.version>f.latest.version||
       m.reference.version===m.version&&m.reference.token!==m.token||
       m.reference.version===f.latest.version&&m.reference.token!==m.head))
      throw Error('存档和当前联动版本不一致，已撤下流向图。');
    const values=new Map();
    for(const item of m.values){
      if(!Array.isArray(item)||item.length!==5||!Number.isSafeInteger(item[0])||item[0]<1||
         values.has(item[0])||!Number.isFinite(item[3])||Math.abs(item[3])>1e9||
         (m.reference?!Number.isFinite(item[4])||Math.abs(item[4])>1e9:item[4]!==null))
        throw Error('风路编号或风量异常，已撤下流向图。');
      values.set(item[0],item);
    }
    const segments=model.segments.map(x=>{
      const item=values.get(x.airway_id);
      if(x.control&&Object.hasOwn(x.control,'door_type'))facility(x,x.role!=='external');
      if(!item||item[1]!==x.start_node||item[2]!==x.end_node||
         !Number.isFinite(x.independent_m3s)||x.control?.state==='sealed'&&item[3]!==0)
        throw Error('风路端点或密闭值不一致，已撤下流向图。');
      values.delete(x.airway_id);
      return {...x,saved_m3s:item[3],reference_m3s:item[4]};
    });
    return {...model,segments,flow_source:'saved'};
  }
  function draft(s,n,rt,model,map=null){
    const k=key(s);
    if(!rt||rt.session!==k.session||rt.revision!==k.revision||rt.no!==k.no||rt.source_sha256!==k.source||
       !Number.isSafeInteger(rt.seq)||rt.seq<0||!digest(rt.live_revision)||model?.live_revision!==rt.live_revision||
       model?.kind!=='network'||model?.teaching!==true||rt.dirty&&model.flow_source==='saved')
      throw Error('草稿来源、版号或风量依据不匹配。');
    const display=map?mapModel(rt,model,map):model;
    const row=entry({...s,model:display,flow_source:display.flow_source},n,true);
    if(map){
      const refs=new Map(display.segments.map(z=>[z.airway_id,z.reference_m3s]));
      for(const x of row.rows)x.reference=refs.get(x.id);
      row.editor={version:map.version,token:map.token,received:map.received,hash:map.flow_sha256,
        reference:map.reference?.received??null,referenceHash:map.reference?.sha256??'',threshold:map.threshold_m3s};
    }
    const affected=Array.isArray(rt.affected)?rt.affected.length:0;
    return {...row,draft:{seq:rt.seq,hash:rt.live_revision,dirty:rt.dirty,affected},canTest:false,watch:'off'};
  }
  function inspectDraft(prev,next){
    const p=prev?.draft,d=next?.draft;
    if(!d||!p||!digest(d.hash)||!Number.isSafeInteger(d.seq)||d.seq<0||
       prev.key!==next.key||prev.source!==next.source||prev.session!==next.session||
       prev.no!==next.no||prev.revision!==next.revision)
      return {issue:'草稿来源变化。保留当前显示，请返回联动核对。'};
    if(p.seq===d.seq&&p.hash===d.hash){
      if(prev.editor?.hash===next.editor?.hash)return {same:true};
      if(next.editor&&(!digest(next.editor.hash)||prev.editor?.token===next.editor.token&&
         next.editor.received<prev.editor.received))return {issue:'副本保存次序异常，已停止跟随。'};
      return {advanced:true,readings:true};
    }
    if(d.seq<=p.seq||d.hash===p.hash)return {issue:'草稿倒退或分叉，保留当前显示。'};
    return {advanced:true};
  }
  function single(entry,pick){
    if(!pick)return {...entry,follow:false};
    return {...entry,follow:false,id:label(pick.id),from:pick.from,to:pick.to,a:pick.a,b:pick.b,
      length:pick.length,width:pick.width,height:pick.height,k:pick.k,
      flow:pick.saved??pick.independent??null,saved:Number.isFinite(pick.saved)};
  }
  return {entry,inspect,capable,delta,message,anchors,watcher,single,draft,inspectDraft,mapModel};
})();
