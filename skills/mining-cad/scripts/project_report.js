/* One project, one stage reader. Only the selected stage requests a read-only preview. */
'use strict';
window.MineReportHome=(()=>{
 const hash=s=>typeof s==='string'&&/^[\da-f]{64}$/.test(s);
 function records(g){
   if(!g?.report)return [];
   const grouped=Array.isArray(g.reportStages);
   return (grouped?g.reportStages:[g]).map(s=>{
     const b=s.brief||{},valid=hash(b.stamp)&&b.key&&(!grouped||b.key===s.key);
     const original=g.view==='bundle'?(grouped?s.model&&g.modelStages?.includes(s.name)&&s.stamp:g.modelStamp):'';
     const native=!original&&valid&&b.native===true&&b.stage==='native_ready';
     const stamp=native?'native:'+b.stamp:original;
     const model=!!stamp,visible=!!valid&&model&&!g.tabs?.hide?.includes('full');
     return {name:s.name,key:valid?b.key:'',stamp:valid?b.stamp:'',teaching:valid&&b.teaching===true,
       stage:valid?b.stage:'',reached:valid?b.reached:'',model,modelStamp:visible?stamp:'',visible,...(native?{native:true}:{})};
   });
 }
 function same(old,now){
   return !!old?.key&&!!now&&['name','key','stamp','modelStamp','visible','model','native'].every(k=>old[k]===now[k]);
 }
 const pending=r=>r.stage==='needs_inputs';
 const status=r=>pending(r)?'待补资料':r.stage==='native_pending'?'待建原生模型':
   r.native?'报告原生场景':r.stage==='native_ready'?'已生成原生文件':'待核实';
 const reach=r=>({session:'工作副本',batch:'联用批次',project:'报告项目'})[r.reached]||'';
 const hint=r=>!r.key?'记录已变化':[r.model?r.visible?'有三维':'三维已隐藏':'仅资料',pending(r)?status(r):reach(r)||status(r)].join(' · ');
 function accept(q,r,d){
   return !!d&&!!r.key&&Object.keys(q).every(k=>k==='peer'?!!d.peer&&Object.keys(q.peer).every(j=>d.peer[j]===q.peer[j]):d[k]===q[k])&&d.modelStamp===r.modelStamp&&(!d.model||r.visible&&!!d.model.native===!!r.native);
 }
 function palette(row,i){
   const colors=['#72ddca','#f4bb7f','#81bcff','#c0a3ec','#91c7a4','#fcc293','#88b6c3'];
   return /^#[\da-f]{6}$/i.test(row.color)?row.color:colors[i%colors.length];
 }
 // Match literal layer identities within their module. Equal names alone do not prove equal geometry.
 function differences(a,b){
   const map=new Map();
   [a,b].forEach((model,side)=>model.layers.forEach((row,i)=>{
     const k=JSON.stringify([row.module||'',row.layer]);
     if(!map.has(k))map.set(k,[[],[]]);
     map.get(k)[side].push({i,raw:row.layer,shape:JSON.stringify([row.paths,row.solids])});
   }));
   const out={left:[],right:[],changed:[],same:[]};
   for(const [x,y] of map.values()){
     const rest=[];
     for(const left of x){
       const j=y.findIndex(row=>row.shape===left.shape);
       if(j<0){rest.push(left);continue;}
       out.same.push([left.i,y.splice(j,1)[0].i]);
     }
     for(const left of rest){
       if(y.length){out.changed.push(left.raw);y.shift();}
       else out.left.push(left.raw);
     }
     for(const row of y)out.right.push(row.raw);
   }
   return out;
 }
 function share(a,b){
   for(const k of ['yaw','pitch','roll','s','mode','fitted'])b[k]=a[k];
   b.centre=a.centre.map((v,i)=>v+(a.origin[i]-b.origin[i]));
 }
 function twinVertices(a,b){
   const result=a.verts.slice();
   for(let i=0;i<b.verts.length;i++)result.push(b.verts[i]+(b.origin[i%3]-a.origin[i%3]));
   return result;
 }
 function createView(el,data,out,primary){
   class Stage extends window.MineReportView{
     fit(){
       if(this.frameKeys){
         this.verts=[];
         for(const k of this.frameKeys)for(const o of this.groups.get(k).items)for(const p of o.p)this.verts.push(...p);
         if(this.verts.length)return window.MineView.View.prototype.fit.call(this);
       }
       if(!this.twin)return super.fit();
       this.verts=this.both;window.MineView.View.prototype.fit.call(this);
     }
     outline(g,item,label,color){
       const active=this.nearPick&&item===this.chosen;
       super.outline(g,item,active?false:label,active?'#9ff5ff':color);
     }
     annotate(g){
       super.annotate(g);
       this.placeCopy?.(g);
       paintAxis(this,g);
       if(this.lit)for(const o of this.groups.get(this.lit).items)this.outline(g,o,false,'#ffda79');
     }
     render(){
       if(this.merged)return;
       if(this.lead){share(this.lead,this);return super.render();}
       super.render();
       if(this.twin&&this.twin.w>1&&this.twin.h>1){
         share(this,this.twin);
         this.twin.renderSecond();
       }
     }
     renderSecond(){super.render();}
     pick(x,y,ctrl,cycle){
       if(!this.twin)return super.pick(x,y,ctrl,cycle);
       if(x*100>=this.split*this.w){
         this.chosen=null;
         this.twin.pick(x,y,ctrl,cycle);
       }else{
         this.twin.chosen=null;
         super.pick(x,y,ctrl,cycle);
       }
       this.draw();
     }
     focus(){
       if(!this.twin?.chosen)return super.focus();
       this.twin.focus();share(this.twin,this);this.draw();
     }
   }
   const styles=Object.create(null);
   const layers=window.MineCover.layerNames(data.layers,false).map((row,i)=>{
     const layer='P'+i;
     styles[layer]=[row.displayName,palette(row,i)];
     return {...row,layer};
   });
   const label=item=>{
     const s=item?(view.lead?'乙 · ':view.twin?'甲 · ':'')+view.groups.get(item.key).name:
       view.lead||view.twin?'拖中线对照 · 拖模型旋转':view.stageLooks?'拖动旋转 · 点选差异图层':'拖动旋转 · 点选图层';
     out.textContent=s;out.title=s;
   };
   const view=data.native?new Stage(el,{...data,scene:'overlay'},label):
     new Stage(el,{...data,layers},label,styles);
   view.guides=data.native?['section','edge'].filter(k=>view.layers[k]===false):[];
   view.reference=on=>{
     for(const k of view.guides)view.layer(k,on);
     if(!on&&view.guides.includes(view.chosen?.key))view.select(null);
     view.wide=on;view.fit();
   };
   if(!primary)label();
   return view;
 }
 function draw(host,data){
   host.innerHTML='<div id="stageV"></div><span id="stageScale"></span><div class="rh-tools">'+
     '<button type="button" data-pose="iso" title="恢复初始轴测视图">轴测</button>'+
     '<button type="button" data-pose="top" title="俯视并全图显示">俯视</button></div>'+
     '<span class="rh-tip"></span>';
   const view=createView(host.querySelector('#stageV'),data,host.querySelector('.rh-tip'));
   if(view.guides.length){
     const toggle=document.createElement('button');toggle.type='button';
     toggle.textContent='全范围';toggle.setAttribute('aria-pressed','false');
     toggle.className='rh-guides';toggle.title='连同矿界和剖面参考显示全图';
     toggle.onclick=()=>{
       view.reference(!view.wide);
       toggle.setAttribute('aria-pressed',String(view.wide));
       toggle.textContent=view.wide?'看主体':'全范围';
     };
     host.querySelector('.rh-tools').prepend(toggle);
   }
   host.querySelectorAll('[data-pose]').forEach(el=>el.onclick=()=>{
     const v=view.merged||view;
     v.lit=v.frameKeys=null;v.roll=0;v.mode=el.dataset.pose;
     if(v.mode==='top')v.orientation('top');
     else {v.yaw=-1.09;v.pitch=.44;}
     v.fit();
   });
   return view;
 }
 function join(host,a,other){
   const curtain=document.createElement('div');
   curtain.className='rh-curtain';
   curtain.innerHTML='<div class="rh-clip"><div id="stagePeer"></div></div>'+
     '<span class="rh-side">甲</span><span class="rh-side rh-right">乙</span>'+
     '<div class="rh-split" tabindex="0" role="slider" aria-label="甲乙模型分隔线" aria-valuemin="0" aria-valuemax="100" aria-orientation="horizontal" title="横拖或按左右键对照，双击居中"><i>‹ ›</i></div>';
   host.append(curtain);
   const slider=curtain.querySelector('.rh-split'),out=host.querySelector('.rh-tip');
   const single=a.verts,save={};
   for(const k of ['yaw','pitch','roll','mode','fitted','centre','s'])save[k]=a[k];
   let b;
   try{b=createView(curtain.querySelector('#stagePeer'),other,out,a);}
   catch(e){curtain.remove();throw e;}
   const left=curtain.querySelector('.rh-side'),right=curtain.querySelector('.rh-right');
   let leftEdge=0,rightEdge=100;
   const sides=()=>{
     left.style.visibility=a.split<leftEdge?'hidden':'';
     right.style.visibility=a.split>rightEdge?'hidden':'';
   };
   const labels=new ResizeObserver(()=>{
     const rect=curtain.getBoundingClientRect();
     if(!rect.width)return;
     leftEdge=(left.getBoundingClientRect().right-rect.left+3)*100/rect.width;
     rightEdge=(right.getBoundingClientRect().left-rect.left-3)*100/rect.width;
     sides();
   });
   labels.observe(curtain);
   const set=x=>{
     const v=a.split=Math.max(0,Math.min(100,Math.round(x*10)/10));
     curtain.style.setProperty('--rh-pos',v+'%');
     slider.querySelector('i').style.left=v<3?'12px':v>97?'-12px':'0';
     slider.setAttribute('aria-valuenow',v);
     slider.setAttribute('aria-valuetext','甲 '+v+'%，乙 '+Number((100-v).toFixed(1))+'%');
     sides();
   };
   set(50);
   const slide=e=>{
     const r=curtain.getBoundingClientRect();
     if(r.width)set((e.clientX-r.left)*100/r.width);
   };
   let drag=null;
   slider.onpointerdown=e=>{
     if(e.button!==0||drag!==null)return;
     drag=e.pointerId;slider.focus({preventScroll:true});slider.setPointerCapture(drag);
     slide(e);
   };
   slider.onpointermove=e=>{if(e.pointerId===drag)slide(e);};
   slider.onpointerup=slider.onpointercancel=slider.onlostpointercapture=e=>{if(e.pointerId===drag)drag=null;};
   slider.ondblclick=()=>set(50);
   slider.onkeydown=e=>{
     const step=e.shiftKey?1:5;
     const v={ArrowLeft:a.split-step,ArrowRight:a.split+step,ArrowDown:a.split-step,ArrowUp:a.split+step,
       Home:0,End:100,Enter:50}[e.key];
     if(v===undefined||e.altKey||e.ctrlKey||e.metaKey)return;
     e.preventDefault();e.stopPropagation();set(v);
   };
   const wasWide=!!a.wide;
   if(a.guides.length)a.reference(true);
   if(b.guides.length)b.reference(true);
   host.dataset.paint='split';
   a.twin=b;b.lead=a;a.both=twinVertices(a,b);
   a.select(null);a.fit();
   return ()=>{
     a.twin=null;b.lead=null;a.both=null;a.verts=single;
     labels.disconnect();b.dispose();curtain.remove();
     delete host.dataset.paint;
     if(a.guides.length)a.reference(wasWide);
     Object.assign(a,save);
     a.select(null);
     if(save.fitted)a.fit();
   };
 }
 // Keep the original coordinates. Identical records are drawn once as a transparent reference.
 function overlayPlan(a,b,delta){
   const commonA=new Set(delta.same.map(pair=>pair[0])),commonB=new Set(delta.same.map(pair=>pair[1]));
   const plan=[];
   for(let i=0;i<a.layers.length;i++)plan.push({side:commonA.has(i)?'shared':'a',index:i});
   for(let i=0;i<b.layers.length;i++)if(!commonB.has(i))plan.push({side:'b',index:i});
   return plan;
 }
 function blend(host,view,layers,common,hidden){
   const el=document.createElement('div');el.id='stageOverlay';
   host.prepend(el);
   const out=host.querySelector('.rh-tip');
   let v;
   try{v=createView(el,{layers},out,view);}
   catch(e){el.remove();throw e;}
   const key=document.createElement('div');key.className='rh-key';
   key.innerHTML='<span>甲</span><span>乙</span><span>相同</span>';
   host.append(key);
   view.merged=v;view.el.style.visibility='hidden';
   v.pitch=view.pitch;v.yaw=view.yaw;v.roll=view.roll;v.mode=view.mode;
   v.stageLooks=new Map();v.xray=new Set();
   for(const k of common){
     v.xray.add(k);
     v.stageLooks.set(k,{opacity:14});
     for(const o of v.layerObjects[k]||[]){
       const m=o.material;
       m.opacity=o.isMesh?.14:.28;m.transparent=true;m.depthWrite=false;
       if(o.isMesh)m.side=0;
       m.needsUpdate=true;
     }
     if(hidden)v.layer(k,false);
   }
   v.fit();v.onInfo(null);
   return ()=>{
     view.merged=null;key.remove();v.dispose();el.remove();view.el.style.visibility='';
     view.onInfo(view.chosen);view.draw();
   };
 }
 function presentation(host,tools,details,a,b,delta,view,esc){
   const items=overlayPlan(a,b,delta),common=[],targets=[],titles={a:'甲',b:'乙',shared:'相同'};
   const ab=[a,b].map(d=>window.MineCover.layerNames(d.layers,false));
   const layers=items.map(({side,index},i)=>{
     (side==='shared'?common:targets).push('P'+i);
     const row=ab[side==='b'?1:0][index];
     return {...row,displayName:titles[side]+' · '+row.displayName,
       color:({a:'#50dfc7',b:'#c29afa',shared:'#93aec3'})[side]};
   });
   if(!targets.length)return join(host,view,b);
   const t=document.createElement('div');t.className='rh-visual';
   t.innerHTML='<button type="button" data-paint="overlay">差异叠显</button><button type="button" data-paint="split">卷帘对照</button>';
   tools.prepend(t);
   const mask=details.querySelector('.rh-mask input'),list=details.querySelector('.rh-changes');
   const spot=document.createElement('div');spot.className='rh-spot';
   spot.innerHTML='<button type="button" class="rh-aim">定位全部差异</button>'+targets.slice(0,150).map(k=>{
     const row=layers[Number(k.slice(1))];
     return '<button type="button" data-aim="'+k+'" title="'+esc(row.displayName+' · '+row.layer)+'">'+esc(row.displayName)+'</button>';
   }).join('')+(targets.length>150?'<small>列出前 150 个差异图层，可定位全部差异。</small>':'');
   list.querySelector('summary').after(spot);
   function point(k){
     const v=view.merged;
     if(!v)return;
     v.lit=k;
     v.onInfo(k?v.groups.get(k)?.items[0]:v.chosen);v.draw();
   }
   let detach;
   function mode(overlay){
     if(detach&&!!view.merged===overlay)return;
     const prev=detach&&(view.merged||view);
     const pose=prev&&{centre:prev.centre.slice(),origin:prev.origin,yaw:prev.yaw,pitch:prev.pitch,roll:prev.roll,
       s:prev.s,mode:prev.mode,fitted:prev.fitted&&!prev.frameKeys};
     detach?.();
     detach=overlay?blend(host,view,layers,common,mask?.checked):join(host,view,b);
     const next=view.merged||view;
     if(pose){
       share(pose,next);
       if(pose.fitted)next.fit();else next.draw();
     }
     for(const el of t.children)el.setAttribute('aria-pressed',String((el.dataset.paint==='overlay')===overlay));
     host.dataset.paint=overlay?'overlay':'split';
     if(mask)mask.parentElement.hidden=!overlay;
   }
   function aim(k){
     mode(true);
     const v=view.merged;
     v.lit=null;v.select(k?v.groups.get(k).items[0]:null);v.frameKeys=k?[k]:targets;
     v.fit();
     if(host.getBoundingClientRect().bottom<80)host.scrollIntoView({block:'center'});
   }
   for(const el of spot.querySelectorAll('button')){
     const k=el.dataset.aim;
     el.onclick=()=>aim(k);
     if(k){
       el.onpointerenter=el.onfocus=()=>point(k);
       el.onpointerleave=el.onblur=()=>{if(view.merged?.lit===k)point(null);};
     }
   }
   list.ontoggle=()=>{if(!list.open)point(null);};
   if(mask)mask.onchange=()=>{
     const v=view.merged;
     if(v)for(const k of common)v.layer(k,!mask.checked);
   };
   for(const el of t.children)el.onclick=()=>mode(el.dataset.paint==='overlay');
   try{mode(true);}
   catch{detach?.();t.remove();throw Error('无法建立模型对照。');}
   return ()=>{detach();t.remove();delete host.dataset.paint;};
 }
 function peerTools(rows,i,esc){
   if(rows.length<2)return '';
   return '<div class="rh-peer" hidden><label>阶段对照<select id="rhPeer" aria-label="选择乙阶段与当前阶段对照">'+
     '<option value="">选择另一阶段</option>'+rows.map((r,k)=>k===i||!r.key?'':
       '<option value="'+k+'">'+esc(r.name+(r.model?'':' · 仅资料'))+'</option>').join('')+
     '</select></label><button type="button" class="rh-stop" hidden>退出对照</button></div>';
 }
 function facts(data,r,side,esc){
   const m=data.model,t=data.review;
   const layers=m?m.layers.length+' 层':data.oversized?'模型过大':r.model?(r.visible?'无图元':'已隐藏'):'仅资料';
   return '<div class="rh-fact"><span><i>'+side+'</i>'+esc(r.name)+'</span><span>'+layers+'</span>'+
     '<span>'+(m?m.meshes+' 网体':'—')+'</span>'+
     '<span>'+(t?'复核 '+t.tasks+' 项'+(t.urgent?' <em>优先 '+t.urgent+'</em>':''):'清单未核对')+'</span></div>';
 }
 function summary(delta,esc,both){
   const tags=[['仅甲',delta.left],['仅乙',delta.right],['同名图元记录有别',delta.changed]];
   const count=tags.reduce((n,[k,v])=>n+v.length,0);
   if(!count)return '<p>两侧的 '+delta.same.length+' 个图层名称与图元记录一致。未比较材质和属性。</p>';
   const change=tags.filter(([,v])=>v.length);
   return '<details class="rh-changes"><summary>'+change.map(([k,v])=>k+' '+v.length+' 层').join('　·　')+
     (both?'　·　定位图层':'')+'</summary>'+(both?'':change.map(([k,v])=>'<p><strong>'+k+'</strong>　'+
       v.slice(0,120).map(esc).join('、')+'</p>').join(''))+
     '<p>按模块和原图层名配对，逐项比较坐标、连线和网面记录。排列顺序变化也会计入。</p></details>'+
     (both&&delta.same.length?'<label class="rh-mask"><input type="checkbox">隐藏 '+delta.same.length+' 个同名且图元记录相同的图层</label>':'');
 }
 function compareUI(ctx){
   const {root,result,rows,host,meta,box,view,r,i,query,d,fetch,esc,valid}=ctx;
   const holder=result.querySelector('.rh-peer');
   if(!holder)return;
   const choice=result.querySelector('#rhPeer'),details=result.querySelector('.rh-delta'),exit=result.querySelector('.rh-stop');
   if(!choice||!exit)return;
   holder.hidden=false;
   let seq=0,clear=null,timer;
   function reset(){
     ++seq;clearTimeout(timer);clear?.();clear=null;
     root.dataset.compare='';delete root.dataset.peer;view?.syncCopy?.();view?.draw();
     details.innerHTML='';details.hidden=true;exit.hidden=true;box.hidden=false;meta.hidden=!view;
   }
   function change(){
     reset();
     if(!valid()||choice.value==='')return;
     const j=Number(choice.value),b=rows[j];if(!b?.key||j===i)return;
     details.hidden=false;exit.hidden=false;
     details.textContent='正在读取 '+b.name+'…';
     root.dataset.compare='loading';view?.syncCopy?.();view?.draw();
     const n=seq,q={...query,stage:b.name,stamp:b.stamp,peer:{stage:r.name,stamp:r.stamp,modelStamp:r.modelStamp}};
     timer=setTimeout(async()=>{
       try{
         const other=await fetch(q);
         if(!valid()||n!==seq)return;
         if(!accept(q,b,other))throw Error('changed');
         const both=!!(view&&other.model?.layers?.length);
         const delta=d.model&&other.model?differences(d.model,other.model):null;
         const label=both?'按文件原坐标对照，未转换坐标系。':view?'仅预览甲侧模型，对照可读取的清单。':'当前阶段无三维预览，仅对照可读取的清单。';
         details.innerHTML=facts(d,r,'甲',esc)+facts(other,b,'乙',esc)+
           (delta?summary(delta,esc,both):'')+'<small>'+label+'</small>';
         if(both)clear=presentation(host,result.querySelector('.rh-tape'),details,d.model,other.model,delta,view,esc);
         box.hidden=true;meta.hidden=true;
         root.dataset.compare=both?'models':'facts';root.dataset.peer=j;
       }catch{
         if(valid()&&n===seq){
           reset();exit.hidden=false;details.hidden=false;root.dataset.compare='error';
           details.textContent='无法对照，阶段记录或模型可能已更新。请刷新项目后重试。';
         }
       }
     },120);
   }
   choice.onchange=change;
   exit.onclick=()=>{choice.value='';reset();choice.focus({preventScroll:true});};
   return reset;
 }
 function linkFor(g,r){
   const stage=(g.reportStages||[g]).find(s=>s.name===r.name);
   const link=r.native?stage?.snapshotLink:stage?.reportLink;
   return !!r.key&&r.visible&&r.reached==='session'&&link?.key===r.key&&link.sha256===r.stamp&&
     !g.tabs?.hide?.some(k=>['report','full','mine'].includes(k));
 }
 function editionMatch(e,d){
   return !!e&&hash(e.first)&&hash(e.revision)&&e.first!==e.revision&&
     Number.isSafeInteger(e.no)&&e.no>1&&typeof e.session==='string'&&!!e.session&&
     ['first','revision','session','no'].every(k=>e[k]===d?.[k]);
 }
 function editionReport(e,d){
   const a=d?.base,b=d?.target;
   return editionMatch(e,e)&&d?.mode==='versions'&&a?.no===1&&b?.no===e.no&&a.revision===e.first&&
     b.revision===e.revision&&hash(a.source_sha256)&&a.source_sha256===b.source_sha256&&
     [a,b].every(x=>x.session===e.session&&x.head===e.revision);
 }
 function exactAxis(model,s){
   if(!s||!Number.isSafeInteger(s.airway_id)||s.airway_id<1||!s.axis_layer||
      ![s.start_m,s.end_m].every(p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite)))return;
   const match=model.layers.filter(x=>x.layer===s.axis_layer&&(!x.module||x.module==='other'));
   if(match.length!==1||match[0].solids?.length||match[0].paths?.length!==1)return;
   const [,path]=match[0].paths[0],j=s.segment;
   const equal=(a,b)=>a?.length===3&&a.every((v,i)=>v===b[i]);
   if(!Number.isSafeInteger(j)||j<=0||!equal(path[j-1],s.start_m)||!equal(path[j],s.end_m))return;
   return {a:s.start_m,b:s.end_m,id:s.airway_id};
 }
 function paintAxis(v,g){
   if(!v.fromCopy||v.chosen||v.lead||v.twin||v.merged||v.el.closest('[data-compare]:not([data-compare=""])'))return;
   const {a,b,id}=v.fromCopy;
   const [[x,y],[u,w]]=[a,b].map(p=>v.at(p.map((c,i)=>c-v.origin[i])));
   g.save();g.lineCap='round';
   g.beginPath();g.moveTo(x,y);g.lineTo(u,w);
   g.strokeStyle='#102536';g.lineWidth=6;g.stroke();
   g.strokeStyle='#9ff5ff';g.lineWidth=3;g.stroke();
   for(const [a,b] of [[x,y],[u,w]]){
     g.beginPath();g.arc(a,b,4,0,2*Math.PI);
     g.fillStyle='#effdff';g.fill();g.lineWidth=1.5;g.strokeStyle='#102536';g.stroke();
   }
   const room=[[0,0,v.w,46],[0,v.h-43,v.w,v.h]];
   if(!v.nearBack)v.chip(g,(x+u)/2,(y+w)/2-19,'V'+String(id).padStart(3,'0'),true,room);
   g.restore();
 }
 function friendly(layer){
   const match=/^(?:U_)?(UG_CUT|UG_SOL|DRIFT)_(\d+)$/.exec(layer);
   if(match)return ({UG_CUT:'断面组',UG_SOL:'井巷实体',DRIFT:'巷道中心线'})[match[1]]+' '+match[2];
   return layer==='ACCESS'?'主开拓中心线':layer;
 }
 function sourceLayer(r,model,item){
   const code=r.native?item?.layer:/^P\d+$/.test(item?.layer||'')?model.layers[Number(item.layer.slice(1))]?.layer:'';
   return /^(?:ACCESS|DRIFT_\d+|(?:U_)?UG_(?:SOL|CUT)_\d+)$/.test(code||'')?code:'';
 }
 function sameLink(query,link){
   const ids=link?.airwayIds;
   return !!link&&Object.keys(query).every(k=>link[k]===query[k])&&
     link.sourceLayer===(query.layer.startsWith('U_UG_')?query.layer.slice(2):query.layer)&&
     ['巷道实体','巷道断面','巷道中心线'].includes(link.displayGroup)&&
     !!link.sessionName&&hash(link.sessionRevision)&&Array.isArray(ids)&&ids.length>0&&ids.length<=250&&
     new Set(ids).size===ids.length&&ids.every(n=>Number.isSafeInteger(n)&&n>0);
 }
 const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
 function nearby(w,h,x,y,width,v,button={},ends=[]){
   // Compare the same screen directions each frame. Keep a clear slot through small rotations.
   const slots=[],height=button.offsetHeight||30,scale=w>400?116:80;
   for(const gap of [21,44,72,108])for(const j of [-1,1,0])for(const i of [0,-1,1]){
     if(!i&&!j)continue;
     const inset=j===1&&!i&&gap===108&&w-width-7>=scale?scale:7;
     const l=Math.round(clamp(x-width/2+i*(width/2+gap),inset,w-width-7));
     const t=Math.round(clamp(y-height/2+j*(height/2+gap),w>440&&l<80?86:45,h-height-(l<scale?39:7)));
     const r=l+width,b=t+height,d=Math.hypot(x-clamp(x,l,r),y-clamp(y,t,b));
     const id=slots.length;
     slots.push({l,t,r,b,id,score:d+(d<15?1e10:0)+(id===button.slotId?-16:0)});
   }
   function avoid(x,y,u,z,cost,edge=false){
     const l=Math.min(x,u)-8,t=Math.min(y,z)-8,r=Math.max(x,u)+8,b=Math.max(y,z)+8;
     const dx=u-x,dy=z-y,span=(width+16)*Math.abs(dy)+(height+16)*Math.abs(dx);
     for(const s of slots)if(s.r>l&&s.l<r&&s.b>t&&s.t<b){
       // A sloped edge can pass outside the label even if their bounding boxes overlap.
       const d=edge?Math.abs((s.l+s.r-2*x)*dy-(s.t+s.b-2*y)*dx):0;
       if(d>span)continue;
       const clear=s.r<=l+8||s.l>=r-8||s.b<=t+8||s.t>=b-8||d>span-16*(Math.abs(dx)+Math.abs(dy));
       s.score+=clear?cost:4*cost;
     }
   }
   for(const [u,z] of ends)avoid(u-4,z-4,u+4,z+4,1e8);
   if(ends.length===2)avoid(ends[0][0],ends[0][1],ends[1][0],ends[1][1],1e7,true);
   // Always reserve the selection first. Bound projection work for large models.
   let budget=6000;
   function reserve(o){
     const p=o.p,n=p.length;
     if(!n)return;
     const cost=o===v.chosen?1e7:o.faces?180:400,step=Math.ceil(n/64);
     let [l,t]=v.at(p[0]),r=l,b=t;
     budget--;
     for(let k=0;k<n-1;){
       k=Math.min(k+step,n-1);
       const [u,z]=v.at(p[k]);
       budget--;
       if(o.faces){
         l=Math.min(l,u);r=Math.max(r,u);t=Math.min(t,z);b=Math.max(b,z);
       }else{
         avoid(l,t,u,z,cost,true);l=u;t=z;
       }
     }
     if(o.faces||n===1)avoid(l,t,r,b,cost);
     else if(o.closed)avoid(l,t,r,b,cost,true);
   }
   if(v?.chosen)reserve(v.chosen);
   groups:for(const [key,group] of v?.groups||[])if(v.layers[key])for(const o of group.items){
     if(budget<=0)break groups;
     if(o!==v.chosen)reserve(o);
   }
   const best=slots.reduce((a,b)=>a.score<=b.score?a:b);
   button.slotId=best.id;
   return [best.l,best.t];
 }
 function position(v,g,b,p,ends){
   const [x,y]=v.at(p),width=b.offsetWidth,height=b.offsetHeight;
   const [left,top]=nearby(v.w,v.h,x,y,width,v,b,ends);
   b.style.transform='translate('+left+'px,'+top+'px)';
   if(x<0||x>v.w||y<0||y>v.h)return;
   g.save();g.lineCap='round';g.beginPath();g.moveTo(x,y);
   g.lineTo(clamp(x,left+7,left+width-7),clamp(y,top+7,top+height-7));
   g.strokeStyle='#102536';g.lineWidth=3.5;g.stroke();
   g.strokeStyle='#c5f8ff';g.lineWidth=1.5;g.stroke();g.restore();
 }
 function bindCopy(host,root,view,r,query,review,locate,valid,model,lookup,marker){
   const go=document.createElement('button');
   go.type='button';go.className='rh-locate rh-near';go.hidden=true;
   const tip=host.querySelector('.rh-tip'),info=view.onInfo;
   const back=root.querySelector('.rh-resume'),meta=back?.parentElement;
   if(back&&view.fromCopy){
     back.title=marker.axis_layer+' · '+back.textContent+' · '+back.title;
     back.setAttribute('aria-label',back.title);
   }
   let timer,task=null,generation=0;
   host.append(go);
   const ready=()=>valid()&&!root.dataset.compare&&!view.merged&&!view.twin;
   const code=()=>ready()&&sourceLayer(r,model,view.chosen);
   const request=layer=>({...query,modelStamp:r.modelStamp,layer});
   const fit=g=>{
     if(!ready())return;
     if(!go.hidden&&view.chosen)position(view,g,go,view.chosen.bounds.mid);
     if(back&&back.parentElement===host){
       const {a,b}=view.fromCopy;
       const ends=[a,b].map(p=>view.at(p.map((x,i)=>x-view.origin[i])));
       position(view,g,back,a.map((x,i)=>(x+b[i])/2-view.origin[i]),ends);
     }
   };
   const describe=()=>{
     clearTimeout(timer);++generation;
     const layer=code();
     go.hidden=!layer;
     view.nearPick=!!layer;
     if(back){
       const send=!!view.fromCopy&&!view.chosen&&ready(),target=send?host:meta;
       if(back.parentElement!==target)target.append(back);
       back.classList.toggle('rh-near',send);
       if(!send)back.style.transform='';
       back.hidden=!ready();view.nearBack=send;
     }
     if(!ready())return;
     if(!view.chosen)tip.textContent=tip.title='双击巷道定位副本 · 拖动旋转';
     if(!layer)return;
     const name=friendly(layer);
     const show=(text,title)=>{
       go.textContent=text+' ↗';
       go.title=name+' · '+layer+' · '+title;go.setAttribute('aria-label',go.title);
       view.draw();
     };
     show('定位副本','核对原始来源与工作副本，保留报告原件');
     if(!lookup)return;
     // Looking up a label is read-only. A finished label is never authority
     // to navigate. Only an in-flight check may be shared with the same click.
     const key=generation;
     timer=setTimeout(async()=>{
       if(!ready()||key!==generation)return;
       if(task&&task.layer!==layer){
         try{await task.promise;}catch{}
         if(!ready()||key!==generation)return;
       }
       const body=request(layer);
       const local=task?.layer===layer?task:{layer,promise:lookup(body)};
       task=local;
       try{
         const link=await local.promise;
         if(key!==generation||layer!==code()||!sameLink(body,link))return;
         const ids=link.airwayIds;
         const codes=ids.map(n=>'V'+String(n).padStart(3,'0'));
         show(ids.length===1?codes[0]+' · 进副本':ids.length+' 段 · 选段',
           '定位到「'+link.sessionName+'」 · '+codes.join('、'));
       }catch{
         if(key===generation&&layer===code())show('重新核对','同源首版未通过核对，点按可重试');
       }finally{
         if(task===local)task=null;
       }
     },350);
   };
   view.onInfo=(...args)=>{info(...args);describe();};
   function visit(){
     const layer=code(),picked=view.chosen;
     if(!layer)return;
     clearTimeout(timer);
     locate({query:request(layer),stage:r,review,pending:task?.layer===layer?task.promise:null,
       live:()=>code()===layer&&view.chosen===picked&&go.isConnected});
   }
   go.onclick=visit;
   view.canvas.addEventListener('dblclick',e=>{
     if(!code()||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
     const b=view.canvas.getBoundingClientRect();
     if(b.width<=0||b.height<=0||!view.hits((e.clientX-b.left)*view.w/b.width,(e.clientY-b.top)*view.h/b.height).includes(view.chosen))return;
     e.stopImmediatePropagation();visit();
   },true);
   view.syncCopy=describe;
   view.placeCopy=fit;
   describe();
 }
 function mount(page,{g,workspace,prior,remember,active,fetch,btn,icon,esc,locate,resume,lookup,compare}){
   const rows=records(g),many=rows.length>1;
   let pick=rows.findIndex(r=>r.name===prior);
   if(pick<0)pick=0;
   // The 2.9.16 Windows host identifies project pages by their title and first visible action card.
   const tools='<div class="rh-act pc-card" role="group" aria-label="报告操作">'+
     btn('rep-home','报告记录','history','framed','查看建模记录或按名称复查')+
     btn('rep-blank',rows.length?'新报告项目':'从报告建模','plus','primary','选择 Word 报告与工程附件')+'</div>';
   const index=many?'<aside class="rh-index" aria-label="报告阶段">'+
     '<div class="rh-top"><b>报告阶段</b><span>'+rows.length+' 份</span></div><div class="rh-list">'+rows.map((r,i)=>
     '<button type="button" class="pc-stage" data-rank="'+i+'" aria-controls="rhResult" title="'+esc(r.name+' · '+hint(r))+'">'+
     '<span class="rh-sign'+(pending(r)?' rh-amber':'')+'">'+icon(r.model?'cube':'doc')+'</span>'+
     '<span><strong>'+esc(r.name)+'</strong><small>'+esc(hint(r))+'</small></span>'+icon('right')+'</button>').join('')+
     '</div></aside><label class="rh-select">报告阶段<select aria-controls="rhResult">'+rows.map((r,i)=>
       '<option value="'+i+'">'+esc(r.name+' · '+hint(r))+'</option>').join('')+'</select></label>':'';
   const empty=!rows.length;
   page.innerHTML='<div class="rh-wrap'+(many?'':' rh-single')+'" id="rhStage">'+
     '<div class="rh-head"><div><h1>'+esc(g.name)+'<span>报告建模</span></h1></div>'+
       (empty?'':tools)+'</div>'+
     (empty?'<div class="rh-empty">'+icon('doc')+'<h2>选择一份地质报告</h2>'+
       '<p>导入 Word 报告、井巷断面和附件。核对输入后再生成项目成果。</p>'+
       tools+'</div>':
       '<div class="rh-grid">'+index+'<div class="rh-result" id="rhResult"></div></div>')+'</div>';
   if(empty)return;
   const root=page.querySelector('#rhStage'),result=root.querySelector('#rhResult');
   const tabs=[...root.querySelectorAll('[data-rank]')],select=root.querySelector('select');
   let view=null,seq=0,timer,unpair=null;
   function stop(){
     ++seq;clearTimeout(timer);unpair?.();unpair=null;view?.dispose();view=null;
   }
   root.disconnect=stop;
   function show(i){
     if(!rows[i]||!active())return;
     stop();pick=i;
     const n=seq,r=rows[i],attr='data-stage="'+i+'" data-stamp="'+esc(r.stamp)+'"';
     if(select)select.value=i;
     tabs.forEach((t,k)=>{t.setAttribute('aria-current',String(k===i));t.tabIndex=k===i?0:-1;});
     remember(r.name);
     const reviewButton=(name,text,ico,cls='framed')=>btn('pc-review-stage',text,ico,cls,text+' · '+r.name,
       attr+' data-intent="'+name+'"'+(!r.key?' disabled':''));
     const viewBtn=r.visible?btn('pc-view-stage',r.native?'查看原生三维':'打开三维','cube','primary','查看'+r.name+(r.native?'原生专题':'全矿图层'),attr):'';
     const add=reviewButton('add','补件续建','plus',pending(r)?'primary':'framed');
     const file=pending(r)?'当前报告缺少建模依据':'此阶段未关联全矿三维';
     const text=!r.key?'请刷新项目并重新选择。':r.model&&!r.visible?'「全矿总览」已隐藏，可在工具设置里开启。':
       pending(r)?'先查看缺项，再补充报告附件或工程资料。':'复查报告，查看已生成的文件和下一步。';
     result.innerHTML='<div class="rh-title"><div><h2>'+esc(r.name)+'</h2><div class="rh-meta">'+
       '<span>'+(r.teaching?'虚构教学':r.key?'本机资料':'记录待核实')+'</span>'+
       '<span'+(pending(r)?' class="rh-amber"':'')+'>'+esc(status(r))+'</span>'+
       (r.model?'<span>只读快照</span>':reach(r)?'<span>'+esc(reach(r))+'</span>':'')+'</div></div>'+
       '<div class="rh-act">'+reviewButton('read','复查报告','doc') +add+viewBtn+'</div></div>'+
       '<div class="rh-frame'+(r.visible?'':' rh-files')+'">'+(r.visible?'正在读取阶段模型…':
          '<div>'+icon(r.model?'hide':'doc')+'<strong>'+esc(!r.key?'记录已变化':r.model?'已隐藏模型':file)+'</strong><p>'+esc(text)+'</p></div>')+'</div>'+
       '<div class="rh-tape"><div class="rh-count" hidden></div>'+peerTools(rows,i,esc)+'</div>'+
       '<div class="rh-delta" hidden aria-live="polite"></div><div class="rh-items" role="status">正在读取复核清单…</div>';
     const host=result.querySelector('.rh-frame'),meta=result.querySelector('.rh-count'),box=result.querySelector('.rh-items');
     const valid=()=>n===seq&&active()&&root.isConnected;
     const marker=resume?.(r,result.querySelector('.rh-meta'),valid);
     const fallback=()=>{
       if(r.visible)host.textContent='无法预览，阶段或模型可能已更新。请刷新项目。';
       box.textContent='复核清单未能读取，请刷新或复查报告。';root.dataset.state='error';
     };
     if(!r.key){fallback();return;}
     root.dataset.state='loading';
     const query={workspace_id:workspace,project:g.name,stage:r.name,stamp:r.stamp};
     timer=setTimeout(async()=>{
       try{
         const d=await fetch(query);
         if(!valid())return;
         if(!accept(query,r,d)){fallback();return;}
         const review=d.review;
         if(!review)box.textContent='此记录缺少可核对的清单，请复查报告。';
         else{
           const flag=review.urgent?' <span class="rh-amber">优先 '+review.urgent+' 项</span>':'';
           box.innerHTML='<div class="rh-summary"><b>复核清单</b><span>共 '+review.tasks+' 项</span>'+flag+
             (review.tasks?reviewButton('issues','逐项查看','right','rh-detail'):'')+'</div>'+
             (review.items||[]).map(x=>'<div class="rh-line"><span'+(x.urgent?' class="rh-amber"':'')+'>'+
             esc(x.kind)+'</span><b>'+esc(x.title)+'</b></div>').join('');
         }
         if(d.model?.layers?.length){
           const m=d.model;
           meta.innerHTML=[['图层',m.layers.length],['点',m.points],['线',m.lines],['网体',m.meshes]]
             .map(([t,k])=>'<span>'+t+' <b>'+k.toLocaleString('zh-CN')+'</b></span>').join('');
           meta.hidden=false;
           try{
             view=draw(host,m);root.dataset.state='model';
             const e=d.edition;
             if(compare&&editionMatch(e,e)&&linkFor(g,r)){
               const b=document.createElement('button');
               b.type='button';b.id='rhEdition';b.className='rh-resume';b.textContent='副本对照 · 首版 → 第 '+e.no+' 版';
               b.title=e.session+' · 查看修改前后差异，快照保持原样';
               b.onclick=()=>compare({valid,stage:r,query,e,review});
               const box=result.querySelector('.rh-meta');
               box.querySelector('.rh-resume')?.remove();box.append(b);
             }else if(locate&&linkFor(g,r)){
               view.fromCopy=exactAxis(m,marker);
               bindCopy(host,root,view,r,query,review,locate,valid,m,lookup,marker);
               if(view.fromCopy)view.draw();
             }
           }
           catch{host.textContent='预览暂不可用，请打开三维查看。';root.dataset.state='error';}
         }else{
           if(r.visible)host.textContent=d.unavailable?'原生文件未通过核对，请复查报告。':d.oversized?'模型较大，请打开三维查看。':'没有可预览的图元。';
           if(d.unavailable){
             const action=result.querySelector('[data-do=pc-view-stage]');
             if(action)action.hidden=true;
           }
           root.dataset.state=d.unavailable?'unavailable':d.oversized?'large':'files';
         }
         if(many)unpair=compareUI({root,result,rows,host,meta,box,view,r,i,query,d,fetch,esc,valid});
       }catch{if(valid())fallback();}
     },90);
   }
   if(select)select.onchange=()=>show(Number(select.value));
   tabs.forEach((tab,i)=>{
     tab.onclick=()=>{if(i!==pick)show(i);};
     tab.onkeydown=e=>{
       const j={ArrowUp:Math.max(0,i-1),ArrowDown:Math.min(rows.length-1,i+1),Home:0,End:rows.length-1}[e.key];
       if(j===undefined||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey)return;
       e.preventDefault();e.stopPropagation();
       if(i!==j){show(j);tabs[j].focus({preventScroll:true});tabs[j].scrollIntoView({block:'nearest'});}
     };
   });
   show(pick);
   if(tabs[pick])tabs[pick].parentElement.scrollTop=Math.max(0,tabs[pick].offsetTop-42);
 }
 return {editionMatch,editionReport,records,same,accept,hint,status,mount,share,differences,twinVertices,overlayPlan,sameLink,sourceLayer,linkFor,exactAxis,nearby};
})();
