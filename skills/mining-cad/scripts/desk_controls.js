'use strict';
// Passive controls use the same revision, stale-write guard and undo stack as geometry.
window.MineFacilities=function({$,box,call,el,tag,select,focus,onChange}){
  const panel=box.querySelector('.rt-panel');
  const names={door:'风门',stopping:'密闭',regulator:'调节风窗',curtain:'风帘'};
  const state={door:{closed:'关闭有漏风',open:'开启'},stopping:{sealed:'完全密闭',leaky:'有漏风'},
    regulator:{throttled:'调节中',open:'全开'},curtain:{lowered:'放下',raised:'掀起'}};
  const mark={door:['门','#fbb13f'],stopping:['密','#f35e5c'],regulator:['窗','#35b5fc'],curtain:['帘','#b595ff']};
  const enabled=s=>['closed','leaky','throttled','lowered'].includes(s);
  const num=x=>Number.isFinite(x)?Number(x.toFixed(5)).toString():'待算';
  function caption(c){
    return c?(names[c.kind]+'（'+state[c.kind][c.state]+'） · '+num(c.position*100)+'%'+
              (enabled(c.state)?' · R '+c.resistance_ns2_m8:'')+' · '+c.basis):'无设施';
  }
  let on=false,row,model,head,editing,preview,locked=false,kept='';
  const has=()=>!!row&&row.role!=='external'&&row.fixed_flow_m3s==null;
  function buttons(){
    $('vcActions').hidden=!editing;
    $('vcApply').hidden=!preview;
    $('vcApply').disabled=locked||!preview||editing!==head;
    $('vcPreview').disabled=locked||!has()||!!editing&&editing!==head;
    $('vcRemove').disabled=locked||!!editing;
    $('vcDemo').disabled=locked||!!editing;
    $('vcForm').inert=locked||!!editing&&editing!==head;
    $('vcCancel').textContent=preview?'取消预览':'取消输入';
    for(const b of $('vcList').children)b.disabled=locked||!!editing;
  }
  function invalidate(){
    preview=null;$('vcResult').hidden=true;
    $('vcResult').replaceChildren();
  }
  function change(){
    if(!on||locked||!has())return;
    editing=editing||head;invalidate();buttons();onChange();
  }
  function resistance(){
    const s=$('vcState').value,input=$('vcLoss'),use=enabled(s);
    if(input.disabled&&!use)input.value='0';
    if(input.disabled&&use)input.value=kept;
    if(!input.disabled&&!use){kept=input.value;input.value='0';}
    input.disabled=!use;
    $('vcHelp').textContent=s==='sealed'?'该段按零通流约束计算。若切断其他节点的通路，试算会停止。':
      use?'填写双向等效附加风阻。调节风窗仅模拟当前开度的阻力。':'该状态不附加风阻，保留井巷摩擦损失。';
  }
  function states(value){
    const opts=state[$('vcKind').value];
    $('vcState').replaceChildren(...Object.entries(opts).map(([k,t])=>new Option(t,k)));
    $('vcState').value=value||Object.keys(opts)[0];resistance();
  }
  $('vcKind').addEventListener('change',()=>{
    kept='';$('vcLoss').value='';$('vcBasis').value='';states();change();
  });
  $('vcState').addEventListener('change',()=>{resistance();change();});
  for(const k of ['vcPosition','vcLoss','vcBasis'])$(k).addEventListener('input',change);
  function display(){
    $('rtVent').hidden=!on;$('rtForm').hidden=on;
    panel.dataset.mode=on?'vent':'geometry';
    const toggle=$('rtVentMode');
    toggle.dataset.on=String(on);toggle.setAttribute('aria-pressed',String(on));
    if(!model||!row){toggle.hidden=true;return;}
    const list=model.segments.filter(v=>v.control);
    toggle.hidden=!model.controls_available;
    toggle.textContent=(on?'返回断面':'通风设施')+(list.length?' · '+list.length:'');
    if(!on)return;
    $('vcTitle').textContent=tag(row.airway_id)+' · 通风设施';
    $('vcSelection').textContent=!has()?'该段为计算边界，请选择实际井巷。':
        row.control?caption(row.control):'未布置 · 从 '+row.start_node+' 向 '+row.end_node+' 量取';
    $('vcForm').hidden=!has();
    $('vcDemo').hidden=!model.control_lesson||list.length>0;
    $('vcRemove').hidden=!row.control;
    const dest=$('vcList');
    dest.hidden=!list.length;dest.replaceChildren();
    if(list.length){
      dest.append(el('strong','已布置 '+list.length+' 处 · 点击定位'));
      for(const v of list){
        const c=v.control,[sign,color]=mark[c.kind];
        const b=el('button',''),badge=el('b',sign);
        badge.style.backgroundColor=color;
        b.type='button';b.title=caption(c);
        b.setAttribute('aria-current',String(v.airway_id===row.airway_id));
        b.append(badge,el('span',tag(v.airway_id)+' · '+state[c.kind][c.state]),el('small',num(c.flow_m3s)+' m³/s'));
        b.addEventListener('click',()=>{if(!locked&&!editing){select(v.airway_id);focus();}});
        dest.append(b);
      }
    }
    if(!editing){
      const c=row.control;
      $('vcKind').value=c?.kind||'door';
      $('vcPosition').value=c?String(Number((100*c.position).toPrecision(15))):'50';
      kept='';$('vcLoss').disabled=false;
      $('vcLoss').value=c&&enabled(c.state)?String(c.resistance_ns2_m8):'';
      $('vcBasis').value=c?.basis||'';
      states(c?.state);invalidate();
    }else if(editing!==head){
      invalidate();
      $('vcResult').textContent='草稿已更新。请取消输入，核对当前风网后重新试算。';
      $('vcResult').hidden=false;
    }
    buttons();
  }
  function render(summary,demo){
    const dst=$('vcResult');dst.replaceChildren();dst.hidden=false;
    dst.append(el('b',demo?'西翼四设施 · 教学假设':'全网试算 · 待应用'));
    dst.append(el('p','改前 → 改后 · m³/s · '+summary.airways+' 条风路'));
    for(const v of summary.rows){
      const x=el('div','');x.className='vc-row';
      const c=v.after;
      x.append(el('span',tag(v.airway_id)+'　'+(c?c.label:'拆除'+v.before.label)+
        (c?' · '+num(100*c.position)+'%':'')+(c?.resistance_ns2_m8?' · R '+c.resistance_ns2_m8:'')),
        el('strong',num(v.before_m3s)+' → '+num(v.after_m3s)+(v.direction_changed?'　反向':'')));
      dst.append(x);
    }
    if(summary.largest.length){
      const line=summary.largest.slice(0,3).map(v=>tag(v.airway_id)+' '+(v.delta_m3s>=0?'+':'')+num(v.delta_m3s));
      dst.append(el('p','其他风路变化较大　'+line.join('，')+' m³/s'));
    }
    dst.append(el('p','仅独立试算。应用后原存档风量失效，可撤回。'));
    $('vcApply').textContent='应用 '+summary.rows.length+' 处到草稿';
  }
  function changes(act){
    if(act==='vent_demo'&&model.control_lesson&&!model.segments.some(x=>x.control)){
      return [[64,'door','closed',.08],[74,'stopping','sealed',0],
              [88,'regulator','throttled',.15],[120,'curtain','lowered',.04]]
        .map(([airway_id,kind,state,resistance_ns2_m8])=>({airway_id,kind,state,resistance_ns2_m8,position:.5,basis:'西翼教学假设'}));
    }
    if(!has())throw Error('请选择实际井巷。');
    const airway_id=row.airway_id;
    if(act==='vent_remove'&&row.control)return [{airway_id,kind:'remove'}];
    if(act!=='vent_preview')throw Error('请选择可用的设施操作。');
    const kind=$('vcKind').value,state=$('vcState').value;
    const position=$('vcPosition').valueAsNumber/100,basis=$('vcBasis').value.trim();
    const resistance_ns2_m8=enabled(state)?$('vcLoss').valueAsNumber:0;
    if(!(position>0&&position<1))throw Error('距设计起点应大于 0%、小于 100%。');
    if(enabled(state)&&!(Number.isFinite(resistance_ns2_m8)&&resistance_ns2_m8>0))throw Error('请填写有依据的正附加风阻。');
    if(!basis)throw Error('请注明取值依据或教学假设。');
    return [{airway_id,kind,state,position,resistance_ns2_m8,basis}];
  }
  async function send(act,pin){
    if(act==='vent_toggle'&&!editing){
      on=!on;display();panel.scrollTop=0;
      if(on)$('rtVent').scrollIntoView?.({block:'nearest'});
      return;
    }
    if(act==='vent_cancel'){
      editing=null;invalidate();display();return;
    }
    if(!on||pin.live_revision!==head||editing&&editing!==head)throw Error('请重新核对设施与草稿版本。');
    if(act==='vent_apply'){
      if(!preview)throw Error('请先预览本次设施变化。');
      const out=await call('live_controls',{...pin,mode:'apply',changes:preview.changes,preview_sha256:preview.sha});
      if(!out.applied||out.preview_sha256!==preview.sha)throw Error('预览与返回值不符，请重新核对。');
      editing=null;invalidate();return out;
    }
    const batch=changes(act);
    invalidate();editing=head;
    const p=await call('live_controls',{...pin,mode:'preview',changes:batch});
    if(p.applied||p.live_revision!==head||!p.preview_sha256)throw Error('草稿已有变化，请重新预览。');
    preview={sha:p.preview_sha256,changes:batch};render(p.preview,act==='vent_demo');
    buttons();$('vcActions').scrollIntoView?.({block:'nearest'});
  }
  return {send,caption,dirty:()=>!!editing,active:()=>on,
    reset(){on=false;editing=null;model=row=head=null;invalidate();display();},
    show(m,r,rev){model=m;row=r;head=rev;display();},
    lock(disabled,writing){
      locked=disabled;
      $('rtVentMode').disabled=locked||!!editing;
      $('vcCancel').disabled=writing;buttons();
    }};
};
