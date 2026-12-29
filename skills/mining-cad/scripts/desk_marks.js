/* Three working viewpoints for each verified model and stage, in memory
   only. No file writes, layer edits, geometry snapshots or native actions. */
(()=>{
'use strict';
const named={iso:'轴测',top:'俯视',side:'正视',east:'侧视',section:'正看切面',free:'自由视角'};
function camera(scene){
  const {yaw,pitch,roll,mode,fitted,centre,s,w,h}=scene;
  if(!Array.isArray(centre)||centre.length!==3||![w,h,s,yaw,pitch,roll,...centre].every(Number.isFinite)||
     w<=0||h<=0||s<=0||!Object.hasOwn(named,mode))return null;
  return {yaw,pitch,roll,mode,fitted:!!fitted,centre:centre.slice(),s,w,h};
}
function restore(scene,pos){
  const clean=camera(pos);
  if(!clean||!scene.w||!scene.h)return false;
  const {w,h,s,...pose}=clean;
  Object.assign(scene,pose);
  scene.s=s*Math.min(scene.w/w,scene.h/h);
  scene.turn?.update(true);scene.axes();
  if(clean.fitted&&(w!==scene.w||h!==scene.h))scene.fit();else scene.draw();
  return true;
}
function keyIndex(e){
  if(e.defaultPrevented||e.repeat||e.isComposing||e.keyCode===229||e.altKey||e.ctrlKey||e.metaKey||
    e.composedPath().some(t=>t.isContentEditable||t.matches?.('input,textarea,select,dialog[open],[role="textbox"],[role="slider"],[data-cad]')))return -1;
  const match=/^(?:Digit|Numpad)([123])$/.exec(e.code)||/^([123])$/.exec(e.key);
  return match?Number(match[1])-1:-1;
}
function storage(bank,scope,scene){
  const d=scene.model;
  const key=JSON.stringify([scope,d.sessionRevision,d.version,d.points,d.lines,d.meshes,scene.origin,scene.bounds.lo,scene.bounds.hi,
    d.layers.map(l=>[l.originalLayer,l.airwayIds,l.solids.length,l.paths.length])]);
  const slots=bank.get(key)||[null,null,null];
  bank.delete(key);bank.set(key,slots);
  if(bank.size>16)bank.delete(bank.keys().next().value);
  return slots;
}
function preview(scene){
  const stamp=document.createElement('canvas');stamp.width=184;stamp.height=110;
  stamp.setAttribute('aria-hidden','true');
  const g=stamp.getContext('2d'),w=scene.w,h=scene.h,s=Math.min(stamp.width/w,stamp.height/h);
  g.fillStyle='#112634';g.fillRect(0,0,stamp.width,stamp.height);
  const x=(stamp.width-w*s)/2,y=(stamp.height-h*s)/2;
  if(scene.gpu&&!scene.lost)g.drawImage(scene.canvas,x,y,w*s,h*s);
  g.drawImage(scene.labels,x,y,w*s,h*s);
  // A stored <canvas> would keep its old menu and scene alive across projects.
  return g.getImageData(0,0,stamp.width,stamp.height);
}
function thumbnail(image){
  const stamp=document.createElement('canvas');
  stamp.width=image.width;stamp.height=image.height;stamp.setAttribute('aria-hidden','true');
  stamp.getContext('2d').putImageData(image,0,0);
  return stamp;
}
function describe(frame){
  const c=frame.cut,view=named[frame.camera.mode];
  const slice=c?'ENZ'[c.axis]+' '+Number(c.world.toFixed(6))+' m · '+[['西','东'],['南','北'],['下','上']][c.axis][+c.high]+'侧':'';
  const first=slice||[frame.pick?.name?.split(' · ')[0],view].filter(Boolean).join(' · ');
  const sub=[c?frame.pick?.name?.split(' · ')[0]:'',c?view:'',frame.xray?'穿透地质':''].filter(Boolean);
  return [first,sub.join(' · ')||frame.pick?.name?.split(' · ').slice(1).join(' · ')||'完整视图'];
}
function present(frame,scene){
  if(!frame)return false;
  const c=scene.cutPlane,m=frame.camera,p=frame.pick,item=scene.chosen;
  if(!!c!==!!frame.cut||!!scene.xray!==frame.xray||!!p!==!!item)return false;
  if(c&&(frame.cut.axis!==c.axis||frame.cut.high!==c.keepHigh||frame.cut.world!==c.world||
     frame.cut.guide!==scene.cutGuide||frame.cut.pin?.world!==scene.cutPin?.c.world))return false;
  if(p&&(p.key!==item.key||p.num!==item.num||!!item.related!==p.all))return false;
  if(m.mode!==scene.mode||m.fitted!==scene.fitted||['yaw','roll','pitch'].some(k=>Math.abs(m[k]-scene[k])>1e-8))return false;
  const scale=m.s*Math.min(scene.w/m.w,scene.h/m.h);
  return m.fitted||(Math.abs(scale-scene.s)<1e-7&&m.centre.every((x,i)=>Math.abs(x-scene.centre[i])<1e-7));
}
function recent(bank,work,g,enabled,entries){
  const result=[],byNumber=new Set();
  for(const [key,slots] of Array.from(bank.entries()).reverse()){
    const [[workspace,project,style,module],revision]=JSON.parse(key);
    if(workspace!==work||project!==g.name||!enabled.has(module?'m-'+module:'full'))continue;
    const [stage,session]=JSON.parse(style);
    if(g.modelStages?.length?!g.modelStages.includes(stage):stage!==g.name)continue;
    if(g.view==='session'?(!session||!entries.some(e=>e.session===session&&e.revision===revision)):!!session)continue;
    for(const [i,frame] of slots.entries()){
      const token=JSON.stringify([style,module,i]);
      if(!frame||byNumber.has(token))continue;
      result.push({frame,i,stage,session,module,workspace,project});
      byNumber.add(token);
    }
  }
  return result;
}
function mount(scene,{bank,scope,panel,toggleVeil,toggle,busy,icon,toast,dismiss}){
  const $=id=>panel.querySelector('#'+id),slots=storage(bank,scope,scene);
  const box=$('bundleCanvas'),closeKey=$('bundleAngles');
  const open=document.createElement('button');
  open.id='viewMarks';open.type='button';
  open.innerHTML=icon('pin')+'视点';
  open.setAttribute('aria-controls','viewMarkPanel');open.setAttribute('aria-expanded','false');
  $('bundleFit').after(open);
  const menu=document.createElement('section');
  menu.id='viewMarkPanel';menu.hidden=true;menu.setAttribute('aria-label','常用视点');
  menu.innerHTML='<div class="bm-head"><b>常用视点</b><button type="button" aria-label="关闭常用视点">'+icon('x')+'</button></div>'+
    '<div id="viewSlots"></div><p>Shift + 1～3 记住视点，按 1～3 返回。<br>当前模型阶段内可用，关闭工作台后清空。</p>';
  box.append(menu);
  const controller=new AbortController();
  const listen=(target,type,fn)=>target.addEventListener(type,fn,{capture:true,signal:controller.signal});
  function close(focus=false){
    if(menu.hidden)return;
    menu.hidden=true;open.setAttribute('aria-expanded','false');
    if(focus)(open.offsetWidth?open:closeKey).focus({preventScroll:true});
  }
  function blocked(){
    return busy()||scene.lens?.active||scene.drag.size||scene.cutMarks?.busy()||
      panel.querySelector('[data-cad][data-open=true]')||!scene.model||!box.offsetWidth;
  }
  function render(){
    const count=slots.filter(Boolean).length;
    open.title='常用视点 · 已记住 '+count+'/3，Shift + 数字键记住当前视图，数字键返回';
    open.setAttribute('aria-label','常用视点，已记住 '+count+' 个');
    open.dataset.count=String(count);
    if(menu.hidden)return;
    const list=$('viewSlots');list.replaceChildren();
    for(const [i,frame] of slots.entries()){
      const row=document.createElement('div');
      row.className='bm-shot';row.dataset.filled=String(!!frame);
      const n=String(i+1);
      const [title,note]=frame?describe(frame):['记住当前视点','Shift + '+n];
      const view=document.createElement('button');
      view.type='button';view.dataset.shot=n;
      view.innerHTML='<kbd>'+n+'</kbd><span><b></b><small></small></span>';
      if(frame)view.querySelector('span').before(thumbnail(frame.image));
      view.querySelector('b').textContent=title;view.querySelector('small').textContent=note;
      if(present(frame,scene))view.setAttribute('aria-current','true');
      view.title=frame?'返回视点 '+n+' · '+title+' · '+note:'记住当前视角、剖切位置和穿透状态';
      view.setAttribute('aria-label',view.title);
      view.onclick=()=>frame?recall(i):save(i);
      row.append(view);
      if(frame){
        const add=(what,title,graphic,fn)=>{
          const b=document.createElement('button');
          b.type='button';b.dataset[what]=n;b.title=title;b.setAttribute('aria-label',title);
          if(what==='writeShot')b.textContent='覆盖';else b.innerHTML=icon(graphic);
          b.onclick=fn;row.append(b);
        };
        add('writeShot','用当前视图覆盖视点 '+n,'sync',()=>save(i));
        add('clearShot','清空视点 '+n,'x',()=>{slots[i]=null;render();focusSlot(i);});
      }
      list.append(row);
    }
  }
  function focusSlot(i){
    if(!menu.hidden)menu.querySelector('[data-shot="'+(i+1)+'"]').focus({preventScroll:true});
  }
  function save(i){
    if(blocked())return toast('请先结束当前操作并确认剖切坐标。');
    const pos=camera(scene);
    if(!pos)return toast('当前视图尚未就绪。');
    const item=scene.chosen;
    const pick=item?{key:item.key,num:item.num,all:!!item.related,viaLens:!!scene.lensPicked,
      stack:(scene.selectedStack||[]).map(o=>[o.key,o.num]),
      name:String(item.displayName||item.meta?.id||item.layer)}:null;
    if(scene.requested)scene.render();
    slots[i]={camera:pos,cut:scene.cutMarks?.read()||null,xray:!!scene.xray,pick,image:preview(scene)};
    render();focusSlot(i);toast('已记住视点 '+(i+1)+' · '+describe(slots[i])[0]);
  }
  function recall(i){
    if(blocked())return toast('请先结束当前操作并确认剖切坐标。');
    const shot=slots[i],n=i+1;
    if(!shot)return toast('视点 '+n+' 为空。按 Shift + '+n+' 记住当前视图。');
    if((shot.cut&&!scene.cutMarks)||(shot.xray&&(!toggle||toggle.disabled)))
      return toast('当前图层无法还原这个视点。请先检查地质与井巷是否可见。');
    if(scene.cutMarks&&!scene.cutMarks.apply(shot.cut))return toast('剖切范围已变，请重新记住视点。');
    if(!!scene.xray!==shot.xray)toggleVeil(shot.xray);
    scene.select(null);
    const p=shot.pick;
    if(p&&scene.canPick(p.key)){
      if(p.all){
        const control=Array.from(panel.querySelectorAll('[data-layer-pick]')).find(b=>b.dataset.layerPick===p.key);
        control?.click();
      }else{
        const it=scene.groups.get(p.key)?.items[p.num-1];
        if(it&&scene.retains(it)){
          // The layer list computes the currently valid hits on every cut.
          // Keep the complete stack so removing a cut can restore the rest.
          const hits=p.stack.map(([key,num])=>scene.groups.get(key)?.items[num-1]).filter(Boolean);
          scene.select(it,hits,p.viaLens);
        }
      }
    }
    restore(scene,shot.camera);
    scene.cutMarks?.bind(shot.cut);
    close(true);
    toast('已返回视点 '+n+(p&&!scene.chosen?' · 原选对象已隐藏或锁定':''));
  }

  menu.querySelector('.bm-head button').onclick=()=>close(true);
  open.onclick=()=>{
    if(!menu.hidden)return close(true);
    const tip=document.getElementById('toast');if(tip&&!tip.classList.contains('error'))tip.hidden=true;
    if(blocked())return toast('请先结束当前操作并确认剖切坐标。');
    dismiss();
    menu.hidden=false;open.setAttribute('aria-expanded','true');render();focusSlot(0);
  };
  listen(document,'pointerdown',e=>{if(!e.composedPath().includes(menu)&&!e.composedPath().includes(open))close();});
  listen(document,'focusin',e=>{if(!e.composedPath().includes(menu)&&!e.composedPath().includes(open))close();});
  listen(window,'keydown',e=>{
    if(e.key==='Escape'&&!menu.hidden){
      e.preventDefault();e.stopImmediatePropagation();return close(true);
    }
    const i=keyIndex(e);
    if(i<0||blocked()||document.querySelector('dialog[open]'))return;
    if(!panel.contains(document.activeElement)&&document.activeElement!==document.body&&!box.matches(':hover'))return;
    e.preventDefault();e.stopImmediatePropagation();
    if(e.shiftKey)save(i);else recall(i);
  });
  render();
  return {close,
    resume(i,frame){
      if(!frame||slots[i]!==frame||blocked())return false;
      recall(i);return true;
    },
    dispose(){controller.abort();menu.remove();open.remove();}};
}
window.MineMarks={mount,camera,restore,keyIndex,storage,describe,present,thumbnail,recent};
})();
