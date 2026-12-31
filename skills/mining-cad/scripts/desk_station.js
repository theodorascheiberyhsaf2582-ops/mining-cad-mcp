/* Positions run from the design start to the design end, independent of airflow. */
(()=>{
'use strict';
const valid=p=>Array.isArray(p)&&(p.length===2||p.length===3)&&
  Number.isFinite(p[0])&&Number.isFinite(p[1])&&(p.length===2||Number.isFinite(p[2]));

function point(row,percent){
  const a=row?.start_m,b=row?.end_m;
  if(!Number.isFinite(percent)||percent<=0||percent>=100||
     !valid(a)||!valid(b)||a.length!==3||b.length!==3||a.every((v,i)=>v===b[i]))return null;
  const p=a.map((v,i)=>v+(b[i]-v)*(percent/100));
  return valid(p)?p:null;
}

function project(a,b,xy,options={}){
  if(!valid(a)||!valid(b)||!valid(xy)||!options||typeof options!=='object'||Array.isArray(options))return null;
  const {minPx=36,maxDistance=22,step=.1}=options;
  if(!Number.isFinite(minPx)||minPx<0||
     !(Number.isFinite(maxDistance)||maxDistance===Infinity)||maxDistance<0||
     !Number.isFinite(step)||step<=0||step>=100)return null;

  const dx=b[0]-a[0],dy=b[1]-a[1],len2=dx*dx+dy*dy;
  if(!Number.isFinite(len2)||!len2||len2<minPx*minPx)return null;
  const x=xy[0]-a[0],y=xy[1]-a[1];
  // Hit-test the finite segment before snapping to an interior station.
  const t=Math.max(0,Math.min(1,(x*dx+y*dy)/len2));
  const distance=Math.hypot(x-t*dx,y-t*dy);
  if(!Number.isFinite(distance)||distance>maxDistance)return null;

  // Avoid counting a rounded-up quotient (e.g. 100 / (100 / 29)) as another tick.
  const last=Math.ceil(Number((100/step).toPrecision(15)))-1;
  if(!Number.isSafeInteger(last))return null;
  const ticks=100*t/step;
  const tick=Math.max(1,Math.min(last,Math.round(ticks+4*Number.EPSILON*ticks)));
  const percent=Number((tick*step).toPrecision(15));
  if(percent>=100)return null;
  const k=percent/100;
  return {percent,xy:[a[0]+k*dx,a[1]+k*dy],distance};
}


// Attach an independent solution only to its original network. Never patch a
// handful of ranked changes onto the published VSM flow map.
function trialModel(model,response,changes){
  const m=response?.trial_map,s=response?.preview;
  if(!m)return null;
  const rows=model?.segments;
  const fail=()=>{throw Error('全网试算与当前风路不匹配，请重新核对。');};
  if(!rows?.length||s?.flow_source!=='independent'||s.airways!==rows.length||
     !Array.isArray(m.rates)||m.rates.length!==rows.length||
     !Array.isArray(m.controls)||m.controls.length!==s.control_count||!Array.isArray(s.rows))fail();
  const fields=['airway_id','kind','state','position','resistance_ns2_m8','basis','door_type'];
  const sameSetting=(a,b)=>!a&&!b||!!a&&!!b&&fields.every(k=>a[k]===b[k]);
  // A second simulation can finish against the same draft revision. Match the
  // request by airway, including removals, even if the server sorted its rows.
  const wanted=changes&&new Map(changes.map(c=>[c.airway_id,c]));
  const prior=wanted&&new Map(rows.map(r=>[r.airway_id,r.control]));
  if(wanted&&(wanted.size!==changes.length||s.rows.length!==wanted.size||!wanted.size))fail();
  const q=new Map(),controls=new Map(),ids=new Set();
  for(const entry of m.rates){
    if(!Array.isArray(entry)||entry.length!==2||!Number.isSafeInteger(entry[0])||
       q.has(entry[0])||!Number.isFinite(entry[1]))fail();
    q.set(...entry);
  }
  const baseline=new Map();
  if(Object.hasOwn(m,'baseline')){
    if(!Array.isArray(m.baseline)||m.baseline.length!==q.size)fail();
    for(const pair of m.baseline){
      if(!Array.isArray(pair)||pair.length!==2||!q.has(pair[0])||baseline.has(pair[0])||
         !Number.isFinite(pair[1]))fail();
      baseline.set(...pair);
    }
    if(s.largest!=null&&!Array.isArray(s.largest))fail();
    for(const r of [...s.rows,...(s.largest||[])]){
      if(!q.has(r?.airway_id)||baseline.get(r.airway_id)!==r.before_m3s||q.get(r.airway_id)!==r.after_m3s)fail();
    }
  }
  for(const c of m.controls){
    const i=c?.airway_id;
    if(!q.has(i)||controls.has(i)||!['door','stopping','regulator','curtain'].includes(c?.kind)||
       ('door_type' in c&&(c.kind!=='door'||!['ordinary','automatic','regulating'].includes(c.door_type)))||
       !valid(c.point_m)||c.point_m.length!==3||c.flow_m3s!==q.get(i))fail();
    controls.set(i,c);
  }
  for(const change of s.rows){
    const id=change?.airway_id;
    if(!q.has(id)||q.get(id)!==change.after_m3s||ids.has(id))fail();
    ids.add(id);
    const c=controls.get(id);
    if(!sameSetting(c,change.after))fail();
    if(wanted){
      let input=wanted.get(id);
      const old=prior.get(id)?.door_type;
      if('before' in change&&change.before?.door_type!==old)fail();
      if(input?.kind==='door'){
        const t=input.door_type??old;
        input={...input,door_type:t==='unknown'?undefined:t};
      }else if(input&&'door_type' in input)fail();
      if(!input||!Number.isFinite(change.before_m3s)||
         (input.kind==='remove'?change.after!==null:!sameSetting(input,c)))fail();
    }
  }
  const seen=new Set();
  const segments=rows.map(row=>{
    const id=row.airway_id,c=controls.get(id);
    if(!q.has(id)||seen.has(id))fail();
    seen.add(id);
    if(wanted&&!ids.has(id)&&!sameSetting(row.control,c))fail();
    const out={...row,saved_m3s:null,independent_m3s:q.get(id)};
    if(baseline.size)out.trial_before_m3s=baseline.get(id);
    if(c){
      const pos=point(row,100*c.position);
      if(!pos||row.role==='external'||row.fixed_flow_m3s!=null||
         pos.some((x,i)=>Math.abs(x-c.point_m[i])>1e-6))fail();
      out.control=c;
    }else delete out.control;
    return out;
  });
  return {...model,segments,flow_source:'independent',independent_check:s.after_check};
}


// Two independent runs only. Magnitude is |Q|, not the signed value along
// the design axis. A reversal takes its own colour even for equal magnitudes.
const impactKey=Object.freeze({
  gain:{label:'增风',color:'#27d2b1'},loss:{label:'减风',color:'#fa8367'},
  reverse:{label:'反向',color:'#c29aff'},near:{label:'近似不变',color:'#71899f'}
});
function flowImpact(before,after){
  const base=before?.segments,next=after?.segments;
  if(!Array.isArray(base)||!base.length||!Array.isArray(next)||base.length!==next.length||
     after.flow_source!=='independent')return null;
  const original=new Map(base.map(s=>[s?.airway_id,s])),colors=new Map(),rows=[];
  const counts={gain:0,loss:0,reverse:0,near:0},threshold=1e-4;
  const explicit=next.some(s=>s&&Object.hasOwn(s,'trial_before_m3s'));
  for(const row of next){
    const id=row?.airway_id,old=original.get(id);
    if(!Number.isSafeInteger(id)||!old||colors.has('v'+id)||old.start_node!==row.start_node||
       old.end_node!==row.end_node||old.role!==row.role||row.saved_m3s!=null)return null;
    const a=explicit?row.trial_before_m3s:old.independent_m3s,b=row.independent_m3s;
    if(!Number.isFinite(a)||!Number.isFinite(b)||!Number.isFinite(b-a))return null;
    const change=Math.abs(b)-Math.abs(a);
    const reverse=a*b<0&&Math.min(Math.abs(a),Math.abs(b))>1e-7;
    const kind=reverse?'reverse':change>threshold?'gain':change< -threshold?'loss':'near';
    counts[kind]++;colors.set('v'+id,impactKey[kind].color);
    rows.push({id,kind,a,b,change,from:row.start_node,to:row.end_node,external:row.role==='external'});
  }
  rows.sort((x,y)=>Number(x.kind==='near')-Number(y.kind==='near')||Math.abs(y.b-y.a)-Math.abs(x.b-x.a)||x.id-y.id);
  return {rows,colors,counts,threshold,mode:'impact'};
}


// A separate inspection cursor keeps the input form and facility pin on the
// original airway. Thematic colours never enter the CAD appearance store.
function impactPanel({$,scene,editing,tag,el}){
  const toggle=$('riToggle'),panel=$('riPanel'),pick=$('riPick');
  const filters=['all',...Object.keys(impactKey)];
  const tab=k=>$('ri'+k[0].toUpperCase()+k.slice(1));
  const format=x=>x===0?'0':Math.abs(x)<.000001?x.toExponential(2):String(+x.toFixed(6));
  const signed=x=>(x>0?'+':'')+format(x);
  let data=null,source=null,bookmark=null,active=false,group='all',shown=[],current=null;
  const draw=()=>{const v=scene();if(v?.cad)v.cad.refresh();else v?.draw?.();};
  function exit(){
    if(!active)return;
    const view=scene();
    active=false;panel.hidden=true;toggle.textContent='全网风量对照';
    toggle.setAttribute('aria-expanded','false');
    $('rtView').dataset.inspection='';
    view.impactId=null;
    if(view.shade?.mode==='impact')view.shade=null;
    draw();view.recall?.(bookmark);bookmark=null;
    shown=[];current=null;pick.replaceChildren();
  }
  function sync(before,after){
    if(source===after)return;
    exit();source=after;data=after?flowImpact(before,after):null;
    toggle.hidden=!data;
    if(!data)return;
    for(const k of filters){
      const chip=tab(k),n=k==='all'?data.rows.length:data.counts[k];
      chip.textContent=(impactKey[k]?.label||'全网')+' '+n;
      if(k!=='all')chip.style.setProperty('--ri-color',impactKey[k].color);
      chip.disabled=!n;
    }
  }
  function inspect(id,locate){
    const r=shown.find(row=>row.id===id);
    if(!r||!active)return;
    const view=scene();
    current=r.id;pick.value=String(r.id);
    const hidden=view.cad?.hidden('v'+r.id)||r.external&&view.layers?.external===false;
    const note=r.id===editing()?' · 当前编辑':'';
    const category=impactKey[r.kind];
    $('riLabel').textContent=tag(id)+' '+category.label+note+(hidden?' · 已隐藏':'');
    $('riLabel').style.setProperty('--ri-color',category.color);
    $('riPair').textContent=format(r.a)+' → '+format(r.b)+' m³/s';
    $('riDelta').textContent='大小变化 '+signed(r.change)+' m³/s';
    const direction=q=>Math.abs(q)<=1e-7?'无风':q>0?r.from+' → '+r.to:r.to+' → '+r.from;
    $('riDirection').textContent=(direction(r.a)!==direction(r.b)?'原 '+direction(r.a)+'，现 ':'风向 ')+direction(r.b);
    $('riLocate').disabled=!!hidden;
    $('rtView').dataset.inspection=String(id);
    view.impactId=hidden?null:id;
    if(locate&&!hidden)view.focus(false,id);
    else view.draw?.();
  }
  function filter(key,id=null,fit=true){
    if(!filters.includes(key)||tab(key).disabled)return;
    group=key;
    for(const k of filters)tab(k).setAttribute('aria-pressed',String(k===key));
    shown=key==='all'?data.rows:data.rows.filter(r=>r.kind===key);
    const view=scene();
    if(key==='all')view.shade=data;
    else{
      const muted=new Set(data.rows.filter(r=>r.kind!==key).map(r=>'v'+r.id));
      const colors=new Map(data.colors);
      for(const k of muted)colors.set(k,'#485e70');
      view.shade={mode:'impact',colors,muted};
    }
    draw();
    if(fit)view.fit();
    pick.replaceChildren(...shown.map(r=>{
      const opt=el('option','');
      opt.value=String(r.id);
      opt.textContent=tag(r.id)+' '+impactKey[r.kind].label+'　'+signed(r.change)+' m³/s';
      return opt;
    }));
    $('riNext').disabled=shown.length<2;
    inspect(shown.some(r=>r.id===id)?id:shown[0].id,false);
  }
  function command(act){
    if(!data)return;
    const v=scene();
    if(act==='impact'){
      if(active){exit();return;}
      v.cad?.close?.();
      bookmark=v.bookmark?.();
      active=true;panel.hidden=false;
      toggle.setAttribute('aria-expanded','true');toggle.textContent='退出风量对照';
      filter('all');
      return;
    }
    if(!active)return;
    if(act==='impact_locate')inspect(current,true);
    else if(act==='impact_next')inspect(shown[(shown.findIndex(r=>r.id===current)+1)%shown.length].id,true);
    else filter(act.slice(7));
  }
  pick.addEventListener('change',()=>inspect(Number(pick.value),true));
  return {sync,exit,command,active:()=>active,pick(id){
    if(!active)return false;
    if(group!=='all'&&!shown.some(r=>r.id===id))filter('all',id,false);
    else inspect(id,false);
    return true;
  }};
}

window.MineStation=Object.freeze({point,project,trialModel,flowImpact,impactPanel});
})();
