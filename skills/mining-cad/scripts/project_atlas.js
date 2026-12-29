/* A quick, read-only comparison of sealed physical axes. The full comparison
   still owns quantities, cut planes, solver outputs and working-copy checks. */
(()=>{
'use strict';
const books=new WeakMap();
const v=id=>'V'+String(id).padStart(3,'0');
const tag=r=>JSON.stringify([r.session,r.no,r.revision]);
function identity(r){
  return {session:r.session,no:r.no,revision:r.revision};
}
function valid(item){
  const ids=item?.ids,n=ids?.length;
  return item&&Array.isArray(ids)&&n>0&&n<=1400&&new Set(ids).size===n&&Array.from(ids).every(x=>Number.isSafeInteger(x)&&x>0)&&
    Number.isSafeInteger(item.total)&&n<=item.total&&Number.isSafeInteger(item.nodes)&&item.nodes>0&&
    Array.isArray(item.lines)&&item.lines.length===n&&Array.from(item.lines).every(a=>Array.isArray(a)&&a.length===8&&a[6]>0&&a[7]>0&&
      Array.from(a).every(v=>Number.isFinite(v)&&Math.abs(v)<1e9));
}
function usable(item){
  return valid(item)&&item.total===item.ids.length&&typeof item.scope==='string'&&!!item.scope&&
    [item.profiles,item.frames,item.settings].every(values=>Array.isArray(values)&&values.length===item.ids.length&&Array.from(values).every(s=>typeof s==='string'&&!!s));
}
function book(home,project,entries,call){
  if(!books.has(home))books.set(home,new Map());
  const cache=books.get(home),workspace_id=home.workspace_id;
  const key=row=>JSON.stringify([workspace_id,project,tag(row)]);
  async function fetch(items){
    let result;
    try{result=await call('desk_nav',{atlas:{workspace_id,project,items:items.map(identity)}});}
    catch(error){
      // The 3,200-axis service limit applies to the entire batch. Retry
      // smaller batches only for that limit, keeping the requested order.
      if(items.length<2||!String(error?.message||error).includes('3200'))throw error;
      const mid=Math.ceil(items.length/2);
      return [...await fetch(items.slice(0,mid)),...await fetch(items.slice(mid))];
    }
    if(result?.workspace_id!==workspace_id||result?.project!==project||!Array.isArray(result.items)||result.items.length!==items.length||
       items.some((item,i)=>!result.items[i]||tag(item)!==tag(result.items[i])))throw Error('概况版本已变化');
    return result.items.map(m=>valid(m)?m:null);
  }
  function get(entry){
    if(!entries.includes(entry)||!workspace_id)return Promise.resolve(null);
    const k=key(entry);
    if(cache.has(k))return cache.get(k);
    const group=[entry,...entries.filter(r=>r!==entry&&!cache.has(key(r))).slice(0,11)];
    const req=fetch(group).catch(()=>[]);
    group.forEach((r,i)=>{
      const id=key(r);
      const p=req.then(data=>{
        const item=data[i]||null;
        if(!item&&cache.get(id)===p)cache.delete(id);
        return item;
      });
      if(cache.size>=48)cache.delete(cache.keys().next().value);
      cache.set(id,p);
    });
    return cache.get(k);
  }
  return get;
}
const distance=(a,b,k)=>Math.hypot(b[k]-a[k],b[k+1]-a[k+1],b[k+2]-a[k+2]);
const changed=(a,b)=>Math.abs(a-b)>Math.max(1e-11,Math.max(Math.abs(a),Math.abs(b))*1e-10);
function diff(a,b){
  if(!usable(a)||!usable(b)||a.scope!==b.scope||a.total!==b.total||a.nodes!==b.nodes)return null;
  const match=new Map(b.ids.map((id,i)=>[id,i])),rows=[];
  let axes=0,profiles=0,frames=0,settings=0;
  for(const [i,id] of a.ids.entries()){
    if(!match.has(id))return null;
    const j=match.get(id),p=a.lines[i],q=b.lines[j];
    const da=distance(p,q,0),db=distance(p,q,3),move=Math.max(da,db);
    const axis=move>1e-7,profile=changed(p[6],q[6])||changed(p[7],q[7])||a.profiles[i]!==b.profiles[j];
    const frame=a.frames[i]!==b.frames[j],parameter=a.settings[i]!==b.settings[j];
    if(!axis&&!profile&&!frame&&!parameter)continue;
    if(axis)axes++;
    if(profile)profiles++;
    if(frame)frames++;
    if(parameter)settings++;
    rows.push({id,p,q,move,da,db,axis,profile,frame,parameter});
  }
  rows.sort((x,y)=>Number(y.axis)-Number(x.axis)||y.move-x.move||Number(y.profile)-Number(x.profile)||x.id-y.id);
  return {rows,axes,profiles,frames,settings};
}
const metres=x=>x<.001?Number((x*1000).toPrecision(3))+' mm':Number(x.toFixed(3))+' m';
function describe(d){
  const labels=[];
  if(d.axis)labels.push((Math.abs(d.da-d.db)<=1e-7?'两端':d.da>d.db?'起点':'终点')+'移 '+metres(d.move));
  if(d.profile)labels.push(changed(d.p[6],d.q[6])?'宽 '+Number(d.p[6].toFixed(4))+' → '+Number(d.q[6].toFixed(4))+' m':
    changed(d.p[7],d.q[7])?'高 '+Number(d.p[7].toFixed(4))+' → '+Number(d.q[7].toFixed(4))+' m':'断面变化');
  if(d.frame)labels.push('断面转向');
  if(d.parameter)labels.push('通风参数变动');
  return labels.join(' · ');
}
// The vector glyph indicates direction only. Its screen length is independent
// of model scale. Lengths in the legend always come from the original ENZ pair.
function vector(r,project){
  if(!r.axis)return null;
  const k=r.da>r.db?0:3;
  const xyz=[0,1,2].map(i=>r.q[k+i]-r.p[k+i]);
  const [x,y,z]=project(xyz),length=Math.hypot(...xyz),span=Math.hypot(x,y);
  if(!Number.isFinite(length)||length<=1e-7)return null;
  const [a,b]=project([xyz[0],xyz[1],0]);
  const factor=34/Math.max(span,.57*length),near=span<.19*length;
  const parts=xyz.map((d,i)=>Math.abs(d)>1e-7?['西东','南北','降升'][i][+(d>0)]+' '+metres(Math.abs(d)):'').filter(Boolean);
  const which=(r.da>1e-7&&r.db>1e-7&&[0,1,2].every(i=>Math.abs(r.q[i]-r.p[i]-r.q[i+3]+r.p[i+3])<=1e-7))?'两端':k?'终点':'起点';
  return {k,xyz,parts,which,length,tip:[x*factor,y*factor],joint:[a*factor,b*factor],depth:near?(z>0?1:-1):0};
}
function callout(w,h,width,height,anchor,tip,avoid){
  const x=tip[0],y=tip[1],safe=w-(w>330?57:42),top=4;
  if(width>safe-6||height>h-6)return null;
  let best=Infinity,box;
  const vertical=[-height-12,12,-height/2],lateral=[-width/2,12,-width-12];
  for(const dy of vertical)for(const dx of lateral){
    const l=Math.min(safe-width,Math.max(5,x+dx)),t=Math.min(h-height-3,Math.max(top,y+dy));
    const gap=([u,v])=>Math.hypot(Math.max(l-u,0,u-l-width),Math.max(t-v,0,v-t-height));
    const cost=gap(tip)+Math.max(14-gap(tip),0)*40+Math.max(14-gap(anchor),0)*60+
      avoid.reduce((m,p)=>m+Math.max(6-gap(p),0)*4,0)+Math.abs(l+width/2-x)*.045;
    if(cost<best){
      best=cost;
      box={l,t,x:Math.min(l+width,Math.max(l,x)),y:Math.min(t+height,Math.max(t,y))};
    }
  }
  return box;
}
function annotate(g,row,a,b,c,d,line,project,w,h){
  const arrow=vector(row,project);
  const anchor=arrow?(arrow.k?b:a):[(c[0]+d[0])/2,(c[1]+d[1])/2];
  const [x,y]=anchor;
  if(x<0||x>w||y<0||y>h)return;
  const tip=arrow&&!arrow.depth?[x+arrow.tip[0],y+arrow.tip[1]]:anchor;
  const lemon='#ffcd75',ink='#0d212f',detail=arrow?.parts.join('  ');
  const title=v(row.id)+(arrow?'  '+arrow.which+' · '+(arrow.depth?(arrow.depth>0?'朝向视点':'远离视点'):'方向示意'):'');
  g.save();g.lineCap='round';
  g.font='600 12px "Segoe UI","Microsoft YaHei UI",sans-serif';
  const width=Math.ceil(Math.max(g.measureText(title).width,detail?g.measureText(detail).width:0)+18),height=detail?44:24;
  const obstacles=[a,b,c,d];
  for(const r of [.25,.5,.75])obstacles.push([c[0]+(d[0]-c[0])*r,c[1]+(d[1]-c[1])*r]);
  const box=callout(w,h,width,height,anchor,tip,obstacles);
  if(box){
    line(tip,[box.x,box.y],'#ffca72b8',1.2,[2,3]);
    g.beginPath();g.roundRect(box.l,box.t,width,height,6);
    g.fillStyle='#0e2433fa';g.fill();g.strokeStyle='#ddbd7c';g.lineWidth=1;g.setLineDash([]);g.stroke();
    g.fillStyle=lemon;g.textAlign='left';g.textBaseline='middle';
    g.fillText(title,box.l+9,box.t+12);
    if(detail){g.fillStyle='#f0f8ff';g.fillText(detail,box.l+9,box.t+31);}
  }
  if(arrow){
    const circle=(r,col,t)=>{
      g.beginPath();g.arc(x,y,r,0,Math.PI*2);g.fillStyle=col;g.fill();
      g.setLineDash([]);g.strokeStyle=t;g.lineWidth=1.5;g.stroke();
    };
    if(arrow.depth){
      circle(7,ink,lemon);
      if(arrow.depth>0)circle(2,lemon,lemon);
      else{line([x-3,y-3],[x+3,y+3],lemon,1.8);line([x+3,y-3],[x-3,y+3],lemon,1.8);}
    }else{
      const [u,t]=arrow.tip,len=Math.hypot(u,t),co=u/len,si=t/len;
      const joint=[x+arrow.joint[0],y+arrow.joint[1]];
      if(Math.abs(arrow.joint[0]*t-arrow.joint[1]*u)>len*5){
        line(anchor,joint,'#f5edd7be',1,[2,3]);line(joint,tip,'#f5edd7be',1,[2,3]);
      }
      line(anchor,tip,ink,5.2);line(anchor,tip,lemon,2.25);
      for(const sign of [-1,1]){
        const end=[tip[0]-co*7+sign*si*4,tip[1]-si*7-sign*co*4];
        line(tip,end,lemon,2.25);
      }
      circle(3.7,lemon,ink);
    }
  }
  g.restore();
}
function paint(g,world,compare,ratio,project,w,h){
  const {rows,focus}=compare,hits=[];
  const line=(p,q,c,size,dash=[])=>{
    g.strokeStyle=c;g.lineWidth=size;g.setLineDash(dash);
    g.beginPath();g.moveTo(p[0],p[1]);g.lineTo(q[0],q[1]);g.stroke();
  };
  g.save();g.lineCap='round';g.lineJoin='round';
  const sorted=focus?[...rows.filter(r=>r!==focus),focus]:rows;
  for(const r of sorted){
    const a=world(r.p.slice(0,3)),b=world(r.p.slice(3,6)),c=world(r.q.slice(0,3)),d=world(r.q.slice(3,6));
    const primary=focus===r,thick=Math.min(primary?5:3.4,Math.max(primary?3.6:2.4,Math.max(r.q[6],r.q[7])*ratio*.35));
    g.globalAlpha=focus&&!primary ? .54 : 1;
    if(r.axis){
      line(a,c,'#b7c8de',1.3,[3,3]);line(b,d,'#b7c8de',1.3,[3,3]);
      // White dashes protrude from behind B when the two projections coincide.
      line(a,b,'#102636',thick+5);
      line(a,b,'#e3f1ff',thick+3,[5,6]);
    }
    line(c,d,'#061e2e',thick+1.2);line(c,d,'#67f4d8',thick);
    if(primary){
      for(const [x,y] of [c,d]){
        g.beginPath();g.arc(x,y,3.5,0,2*Math.PI);g.fillStyle='#c8fff5';g.fill();g.strokeStyle='#173143';g.lineWidth=1.5;g.stroke();
      }
      annotate(g,r,a,b,c,d,line,project,w,h);
    }
    hits.push({id:r.id,a:c,b:d,thick,z0:c[2],z1:d[2]});
  }
  g.restore();return hits;
}
function attach({page,root,rows,entries,get,icon,bind}){
  const $=s=>page.querySelector(s);
  const panel=$('.hp-dashboard'),toggle=$('#hpMatch');
  if(!toggle)return {};
  const top=$('.hp-cover-top'),bottom=$('.hp-cover-bottom');
  top.insertAdjacentHTML('afterbegin','<div class="hp-ab"><div><i>A</i><b></b></div><div><i>B</i><b></b></div></div>');
  $('.hp-orbit').insertAdjacentHTML('beforeend','<button type="button" class="hp-end" title="退出对照 (Esc)" aria-label="退出对照">'+icon('x')+'</button>');
  bottom.insertAdjacentHTML('beforeend','<div class="hp-delta" aria-live="polite"><strong></strong><small></small></div>'+
    '<div class="hp-steps"><button type="button" class="hp-prev" title="上一处变化" aria-label="上一处变化">'+icon('right')+'</button>'+
    '<span></span><button type="button" class="hp-next" title="下一处变化" aria-label="下一处变化">'+icon('right')+'</button>'+
    '<button type="button" data-do="pc-resume" id="hpVisit"></button></div>');
  const [titleA,titleB]=top.querySelectorAll('.hp-ab b'),summary=$('.hp-delta strong'),detail=$('.hp-delta small');
  const steps=$('.hp-steps'),visit=$('#hpVisit'),cycle=$('.hp-steps span');
  const states=rows.map((r,i)=>({r,entry:entries[i],button:r.querySelector('.hp-activity'),look:r.querySelector('.hp-look')}));
  const pane=$('.hp-recents'),memo=new Map(),tests=new Map();
  let scroll=0;
  let ready=null,base=null,b=null,pinned=null,armed=false;
  let reading=0,timer=0,delta=null,index=0;
  function reset(next){
    leave();
    base=next;ready=null;tests.clear();toggle.disabled=true;toggle.title='读取封存轴线';
  }
  const name=e=>e.session+' · 第 '+e.no+' 版';
  function put(el,s){el.textContent=s;el.title=s;}
  function compatible(row){
    if(row===base)return false;
    const a=ready?.data,candidate=memo.get(row);
    if(!usable(a)||row.kind!==base.kind||row.teaching!==base.teaching)return false;
    if(!memo.has(row))return true;
    return usable(candidate)&&candidate.scope===a.scope;
  }
  const clear=()=>{clearTimeout(timer);timer=0;reading++;};
  function labels(){
    for(const s of states){
      const {r,entry:e,button,look}=s;
      const current=e===base,other=e===b,ok=compatible(e);
      if(armed)r.style.order=current?'-1':ok?'0':'1';else r.style.removeProperty('order');
      r.classList.toggle('is-pair',armed&&other);
      r.classList.toggle('hp-incompatible',armed&&!ok&&!current);
      const text=armed?(current?'A 基准':!ok?'不可比':e===pinned?'B 固定':other?'对照中':'对照'):(current?'预览中':'预览');
      look.querySelector('span').textContent=text;
      look.setAttribute('aria-pressed',String(armed?e===pinned:current));
      look.disabled=armed&&!ok;
      look.title=armed?(current?'本次对照的基准方案':!ok?'类型、坐标基准或分段映射不同，或缺少完整轴线':
        e===pinned?'解除固定 '+name(e):'固定对照 '+name(e)): (current?'正在预览 ':'预览 ')+name(e);
      look.setAttribute('aria-label',look.title);
      if(armed)delete button.dataset.do;else button.dataset.do='pc-resume';
      button.title=armed?look.title:'打开 '+name(e);
      button.setAttribute('aria-label',button.title);
      if(armed&&!ok)button.setAttribute('aria-disabled','true');else button.removeAttribute('aria-disabled');
    }
    toggle.setAttribute('aria-pressed',String(armed));
    toggle.querySelector('span').textContent=armed?'退出对照':'方案对照';
    panel.toggleAttribute('data-matching',armed);
    toggle.title=armed?'退出对照，恢复原来的预览':'以正在预览的方案为基准，查看封存版实体巷段变化';
  }
  function render(){
    if(!armed||!root.isConnected)return;
    clear();
    labels();
    put(titleA,name(base));
    put(titleB,b?name(b):'选择另一方案');
    const n=delta?.rows.length||0;
    const hit=pinned&&n?delta.rows[index]:null;
    steps.hidden=!pinned||!delta;
    for(const el of [cycle,$('.hp-next'),$('.hp-prev')])el.hidden=n<=1;
    if(!steps.hidden){
      cycle.textContent=(index+1)+' / '+n;
      visit.textContent=hit?'定位 B · '+v(hit.id):'打开 B';
      visit.title=(hit?'定位 '+v(hit.id)+' · ':'打开 ')+name(pinned);
      bind(visit,pinned,hit?.id);
    }
    const different=b&&base.source_sha256&&b.source_sha256&&base.source_sha256!==b.source_sha256;
    const risk=different?'来源不同 · ':'';
    $('.hp-delta').classList.toggle('hp-different',!!different);
    if(!b){
      put(summary,'选一个方案作为 B');
      put(detail,'悬停看变化，单击固定。仅对照封存的实体巷段。');
    }else if(!delta){
      put(summary,'正在核对版本…');put(detail,'只读封存记录');
    }else{
      const counts=[['轴线',delta.axes],['断面',delta.profiles],['转向',delta.frames],['通风参数',delta.settings]]
        .filter(([,v])=>v).map(([name,v])=>name+' '+v).join(' · ')||'仅核对封存的实体轴线、断面和通风参数';
      put(summary,risk+(hit?v(hit.id)+' · '+describe(hit):n?n+' 段有变化':'所查项目均无变化'));
      put(detail,counts+(hit?'':n?'　单击固定':''));
      summary.title+=(different?'。两份来源不同，请在方案对比中核实。':'。')+'仅对照实体段轴线、断面与朝向、通风参数（含面积和设施）。不含接头、工程量或风量。';
    }
    ready.compare(true,delta?{rows:delta.rows,focus:hit}:null);
  }
  async function show(e,freeze){
    if(!armed||!compatible(e)||(!freeze&&pinned))return;
    clear();
    if(freeze&&pinned===e){pinned=b=delta=null;render();return;}
    b=e;pinned=freeze?e:null;index=0;
    if(!memo.has(e)){
      delta=null;render();
      const turn=reading,result=await get(e);
      if(turn!==reading||!root.isConnected||!armed||e!==b)return;
      memo.set(e,result);
    }
    if(!tests.has(e))tests.set(e,diff(ready.data,memo.get(e)));
    delta=tests.get(e);
    if(!delta){
      pinned=b=null;render();
      put(summary,'当前记录无法对照');
      put(detail,'请刷新项目，并核实两份方案的坐标基准与分段。');
      return;
    }
    render();
    if(freeze&&root.getBoundingClientRect().top<page.getBoundingClientRect().top)
      root.scrollIntoView({block:'nearest'});
  }
  function over(e){
    if(!armed||pinned||!compatible(e)||e===b)return;
    clear();
    timer=setTimeout(()=>{if(root.isConnected&&armed&&!pinned)show(e,false);},180);
  }
  function out(e){
    if(!armed||pinned)return;
    clear();
    if(e===b){b=delta=null;render();}
  }
  function step(dir){
    const n=delta?.rows.length;
    if(!armed||!pinned||!n)return;
    index=(index+dir+n)%n;
    render();
  }
  steps.hidden=true;
  function escape(e){
    if(armed&&e.key==='Escape'&&!e.isComposing&&!e.defaultPrevented&&!e.target.closest?.('input,dialog')){
      e.preventDefault();e.stopPropagation();leave();toggle.focus({preventScroll:true});
    }
  }
  function leave(){
    clear();
    if(!armed)return;
    armed=false;b=pinned=delta=null;index=0;
    panel.removeEventListener('keydown',escape,true);
    steps.hidden=true;visit.removeAttribute('data-id');visit.removeAttribute('data-revision');
    visit.removeAttribute('data-airway');visit.removeAttribute('data-workspace');
    labels();pane.scrollTop=scroll;ready?.compare(false);
  }
  function enter(){
    if(!ready||toggle.disabled)return;
    if(armed){leave();return;}
    scroll=pane.scrollTop;armed=true;
    panel.addEventListener('keydown',escape,true);
    render();pane.scrollTop=0;
    if(root.getBoundingClientRect().top<page.getBoundingClientRect().top)
      root.scrollIntoView({block:'nearest'});
  }
  for(const {r,entry} of states){
    r.addEventListener('pointerenter',e=>{if(e.pointerType==='mouse')over(entry);});
    r.addEventListener('pointerleave',()=>out(entry));
    r.addEventListener('focusin',e=>{if(e.target.matches(':focus-visible'))over(entry);});
    r.addEventListener('focusout',e=>{if(!r.contains(e.relatedTarget))out(entry);});
    r.addEventListener('click',e=>{
      if(!armed)return;
      e.preventDefault();e.stopImmediatePropagation();
      if(compatible(entry))show(entry,true);
    },true);
  }
  $('.hp-end').onclick=leave;
  toggle.onclick=enter;
  $('.hp-next').onclick=()=>step(1);$('.hp-prev').onclick=()=>step(-1);
  return {reset,exit:leave,filtered:()=>{
      if(!armed||!b)return;
      if(states.find(s=>s.entry===b)?.r.hidden){b=pinned=delta=null;render();}
    },
    pin:id=>{
      if(!delta||!pinned)return;
      const i=delta.rows.findIndex(r=>r.id===id);
      if(i>=0){index=i;render();}
    },
    locate:()=>{if(pinned&&delta)visit.click();},
    async ready(control){
      ready=control;
      const first=base;
      memo.set(first,control.data);
      toggle.title='没有可核对的完整封存记录';
      if(!usable(control.data))return;
      const candidates=entries.filter(r=>compatible(r));
      const subset=candidates.slice(0,11);
      await Promise.all(subset.map(async r=>memo.set(r,await get(r))));
      if(!root.isConnected||base!==first||ready!==control)return;
      toggle.disabled=!entries.some(compatible);
      if(!toggle.disabled)labels();
      else toggle.title='没有同类型且坐标基准及分段映射相符的版本';
    }
  };
}
window.MineAtlas={attach,book,diff,describe,valid,usable,paint,vector,callout};
})();
