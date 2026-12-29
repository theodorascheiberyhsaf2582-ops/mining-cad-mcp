// All project controls live in the full-mine dialog, independent of the network editor.
(() => {
'use strict';
const dialog=document.getElementById('overlayCase'),host=document.getElementById('overlayHost');
const root=host.attachShadow({mode:'open'});
let panel=null;
function build(DATA,link,go,project){
const $=id=>root.getElementById(id),all=s=>[...root.querySelectorAll(s)],T=window.THREE;
const safe=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const palette=Object.assign(Object.create(null),{belt:['主、分支胶带斜井','#ff9963'],adit:['辅助平硐','#6eeadf'],return:['回风斜井','#ef91b1'],air:['沿脉及边界回风巷','#d07eae'],ramp:['斜坡道','#ffe788'],pass:['中段溜井','#ebf5fd'],walk:['措施行人斜巷','#c9acd3'],raise:['人行通风天井','#b6c4db'],old:['原巷利用段','#849cae'],site:['工业场地参考面','#f9ce86'],floor:['矿层底板网面','#b28758'],fc:['底板等高线','#eeb267'],topo:['原地形网面','#659c96'],iso:['地形计曲线','#9ad4be'],bnd:['矿权上下界','#7798a8']});
const rows=DATA.rows,meta=new Map(rows.map(x=>[x.key,x]));
const present=new Set(rows.map(x=>x.g));
const L=[...present].filter(g=>g.startsWith('L')).sort((a,b)=>Number(b.slice(1))-Number(a.slice(1)));
const shades=['#f5c369','#b6df83','#53dfbc','#66cafc','#a59afa','#f09ee6'];
L.forEach((k,i)=>palette[k]=[k.slice(1)+' m',shades[i%shades.length]]);
const others=[...present].filter(k=>!palette[k]);
for(const k of others)palette[k]=[k,'#b8c9fe'];
const layerStyles=Object.fromEntries(rows.map(x=>[x.key,[x.name,palette[x.g][1]]]));
const drifts=['belt','adit','return','ramp','air','pass','walk','raise','old'];
const surface=['site','topo','iso','floor','fc','bnd'];
const mine=[...L,...drifts,'site'];
const sets={full:[...mine,'topo','bnd','floor',...others],turn:['ramp'],mine,
 slope:[...L,'ramp'],belt:['belt','pass','raise'],geo:['bnd','floor','fc',...L,'ramp','belt'],land:['topo','iso','site','bnd','adit','belt','return']};
for(const k of ['iso','fc'])if(present.has(k)&&!present.has(k==='iso'?'topo':'floor'))sets.full.push(k);
const ramp=rows.find(x=>x.g==='ramp'&&x.paths.length);
const enabled={slope:present.has('ramp'),turn:!!ramp,belt:present.has('belt'),mine:mine.some(x=>present.has(x)),
 geo:present.has('floor')||present.has('fc'),land:['site','topo','iso','bnd'].some(x=>present.has(x))};
for(const el of all('[data-p]'))el.hidden=enabled[el.dataset.p]===false;
let active='full',checked=new Set(sets.full);
$('status').textContent=rows.length+' 个图层　'+rows.reduce((n,r)=>n+r.meshes.length,0)+' 个网体　'+rows.reduce((n,r)=>n+r.paths.length,0)+' 条线';
for(const [name,keys] of [['运输中段',L],['开拓与通风',drifts],['地表与地质',surface],['其他',others]]){
 if(!keys.some(k=>present.has(k)))continue;
 $('tree').insertAdjacentHTML('beforeend','<h3>'+name+'</h3>');
 for(const k of keys){if(!present.has(k))continue;const [txt,c]=palette[k],n=rows.filter(x=>x.g===k).length;
 $('tree').insertAdjacentHTML('beforeend','<label><input type="checkbox" data-k="'+k+'"><i style="background:'+c+';--ink:'+c+'2b"></i>'+txt+(n>1?'<b>'+n+'</b>':'')+'</label>')}
}
for(const r of rows)if(r.g!=='fc'&&r.g!=='iso')$('search').add(new Option(r.name,r.key));
const opt=r=>['floor','topo'].includes(r.g);
function colors(vs,lo,hi){
 const colors=[],a=new T.Color(lo),b=new T.Color(hi);
 let min=Infinity,max=-Infinity;
 for(let i=2;i<vs.length;i+=3){min=Math.min(min,vs[i]);max=Math.max(max,vs[i]);}
 for(let i=2;i<vs.length;i+=3){const t=Math.max(0,Math.min(1,(vs[i]-min)/(max-min||1)));const c=a.clone().lerp(b,t);colors.push(c.r,c.g,c.b)}return new T.Float32BufferAttribute(colors,3)
}

class OverlayView extends MineReportView{
 pick(x,y){
  this.clickPt=[x,y];
  try{super.pick(x,y)}finally{this.clickPt=null}
 }
 select(item){
  if(this.clickPt&&item&&meta.get(item.key)?.links){
   const [x,y]=this.clickPt;
   let best=Infinity;
   const axis=this.groups.get(item.key).items[0].p.map(p=>this.at(p));
   for(let i=1;i<axis.length;i++){
     const [a,b]=axis[i-1],u=axis[i][0]-a,v=axis[i][1]-b;
     const offset=Math.min(1,Math.max(0,((x-a)*u+(y-b)*v)/(u*u+v*v||1)));
     const d=Math.hypot(x-a-u*offset,y-b-v*offset);
     if(d<best){best=d;this.which=i;}
   }
  }
  super.select(item);
 }

 materials(group){
  const r=meta.get(group.key);this.layers[r.key]=checked.has(r.g);
  for(const it of group.items){
   if(!it.faces)continue;
   const p=it.p.flat(),obj=this.mesh(p,it.faces.flat(),group.color,group.key);if(!obj)continue;
   if(opt(r)){
     obj.geometry.setAttribute('color',colors(p,...(r.g==='topo'?['#164b56','#bac795']:['#926046','#e3b561'])));
     obj.material.vertexColors=true;obj.material.color.set(0xffffff);obj.material.flatShading=false;obj.material.transparent=true;obj.material.depthWrite=false;obj.material.opacity=.26;obj.renderOrder=-2;
   }else if(r.g!=='site'){obj.material.emissive.set(group.color).multiplyScalar(.065);obj.material.color.multiplyScalar(.69);obj.material.flatShading=false}
  }
 }
 orientation(key){
  this.mode=key;this.roll=0;this.turn?.update(true);[this.yaw,this.pitch]=({iso:[-.47,.72],top:[-Math.PI/2,Math.PI/2],side:[-Math.PI/2,0],east:[0,0]})[key];
  this.fit()
 }
 focus(){
  if(!this.chosen)return this.fit();const item=this.chosen;
  this.verts=item.p.flat();MineView.View.prototype.fit.call(this);this.fitted=false;this.s=Math.min(this.s,23);this.draw()
 }
 annotate(g){
  const labels=[],boxes=[[0,0,Math.min(this.w,380),58],[this.w-305,0,this.w,60],[0,this.h-90,115,this.h]];
  if(!$('info').hidden)boxes.push([this.w-325,this.h-285,this.w,this.h]);
  const line=(p,col,width,pattern=[])=>{g.strokeStyle=col;g.lineWidth=width;g.beginPath();g.setLineDash(pattern);for(let i=0;i<p.length;i++)i?g.lineTo(p[i][0],p[i][1]):g.moveTo(p[i][0],p[i][1]);g.stroke();g.setLineDash([])};
  const foreground=[];g.save();g.lineJoin='round';g.lineCap='round';
  for(const [key,q] of this.groups)if(this.layers[key]){
   const style=this.cad?.get(key)||{};
   const r=meta.get(key),selected=this.chosen?.key===key,color=style.color||(selected?'#fff6be':q.color);
   for(const item of q.items){
    if(item.faces)continue;const p=item.p.map(x=>this.at(x));
    if(['fc','iso','bnd','site'].includes(r.g)){line(p,color+(style.opacity!==undefined?Math.round(style.opacity*2.55).toString(16).padStart(2,'0'):r.g==='fc'?'8a':r.g==='site'?'ff':r.g==='bnd'?'ab':'65'),style.width||(selected?2.6:r.g==='bnd'?1.15:.85),r.g==='bnd'?[6,4]:[]);continue}
    if($('axis').checked||!$('skin').checked||!r.meshes.length||selected||!this.gpu){
     const w=style.width||(selected?4.8:r.g==='ramp'?3.4:r.g==='belt'?3.3:r.g==='air'?1.95:2.5);
     foreground.push([selected?8:r.g==='ramp'?5:r.g==='belt'?4:r.g==='air'?0:2,p,color,w,['old','raise'].includes(r.g)?[4,3]:[]])
    }
    if(L.includes(r.g)){
     let f=.5+.08*(L.indexOf(r.g)%5);
     if(active==='slope')f-=.12;
     let i=Math.min(p.length-1,Math.round(f*(p.length-1)));labels.push([3,p[i],palette[r.g][0],color]);
    }
    if(['BELT_M','ADIT','RETURN'].includes(key))labels.push([1,p[0],r.name+'  '+Math.round(r.paths[0][0][2]),color]);
    if(active==='belt'&&['BELT_W','BELT_E'].includes(key))labels.push([1,p.at(-1),r.name+'  '+r.paths[0].at(-1)[2],color]);
    if(active==='belt'&&r.g==='pass')labels.push([2,p[0],r.name,color]);
    if(active==='slope'&&r.g==='ramp')labels.push([2,p[Math.floor(p.length/2)],r.name.split(' ')[0],color]);
    if(selected)labels.push([0,p[Math.floor(p.length/2)],r.name,'#fff6be']);
   }
  }
  for(const [n,p,c,w,d] of foreground.sort((a,b)=>a[0]-b[0])){if(this.s<1.1||n===8)line(p,'#071622ac',w+1.8,d);line(p,c,w,d)}
  if(this.chosen&&this.which&&meta.get(this.chosen.key)?.links){
    const pts=this.groups.get(this.chosen.key).items[0].p,n=this.which;
    if(pts[n]){
      const pair=[this.at(pts[n-1]),this.at(pts[n])];
      line(pair,'#151e26',7);line(pair,'#ffad48',4);
      for(const [x,y] of pair){g.fillStyle='#ffe09a';g.beginPath();g.arc(x,y,4,0,Math.PI*2);g.fill();}
    }
  }
  if($('lab').checked){g.font='500 12px "Microsoft YaHei UI",sans-serif';g.textBaseline='middle';g.textAlign='left';
   for(const [n,pos,s,c] of labels.sort((a,b)=>a[0]-b[0])){
    const [x,y]=pos;if(x<3||x>this.w-3||y<0||y>this.h-31)continue;const w=g.measureText(s).width+17;
    const positions=n===1?[[-w-25,13],[-w-35,-24],[22,17],[17,-37],[-w-22,52],[28,56],[12,-64],[45,-95],[-w-26,-76],[37,-55]]:[[20,-35],[24,12],[-w-21,-27],[-w-17,17],[22,42],[-w-20,-54]];
    for(const [dx,dy] of positions){
     const u=x+dx,v=y+dy;if(u<5||u+w>this.w-5||v<5||v>this.h-64||boxes.some(([a,b,c,d])=>u<c+5&&u+w+5>a&&v<d+5&&v+28>b))continue;
     boxes.push([u,v,u+w,v+23]);let tx=dx>0?u:u+w;
     line([[x,y],[tx,v+11]],c+'de',1.05);g.fillStyle=c;g.beginPath();g.arc(x,y,n===1?4:2.5,0,Math.PI*2);g.fill();
     g.fillStyle='#0a1725ed';g.strokeStyle=c+'7f';g.lineWidth=.9;g.beginPath();g.roundRect(u,v,w,23,4);g.fill();g.stroke();g.fillStyle=c;g.fillText(s,u+8,v+12);break;
    }
   }
  }g.restore()
 }
 fallback(g){
  for(const {key:k} of rows)if(this.layers[k]){
   const q=this.groups.get(k);if(!q)continue;
   for(const item of q.items){if(!item.faces)continue;const p=item.p.map(x=>this.at(x));g.save();g.globalAlpha=1-$('fade').value/100;g.fillStyle=q.color;
    for(const [i,j,k] of item.faces){g.beginPath();g.moveTo(...p[i].slice(0,2));g.lineTo(...p[j].slice(0,2));g.lineTo(...p[k].slice(0,2));g.fill()}g.restore()}
  }
 }
}
function detail(o){
 $('info').hidden=!o;
 if(!o){$('search').value='';V.which=null;return}
 const r=meta.get(o.key);$('search').value=r.key;
 let h='<button id="close" aria-label="关闭对象信息">×</button><h4>'+safe(r.name)+'</h4>';
 if(r.length){const p=r.paths[0];h+='<p>标高　'+p[0][2].toFixed(2)+' → '+p.at(-1)[2].toFixed(2)+' m<br>轴线长　'+r.length.toFixed(2)+' m'+(r.rep?'　图注 '+r.rep.toFixed(2)+' m':'')+'</p>'}
 const i=['BELT_M','ADIT','RETURN'].indexOf(r.key);
 if(i!==-1&&DATA.portal?.[i]){const [e,n,z]=DATA.portal[i];h+='<small>井口　Y '+e.toFixed(3)+'　X '+n.toFixed(3)+'<br>插值地面 '+DATA.h[i].toFixed(2)+' m　口底 '+z+' m</small>'}
 const items=V.groups.get(o.key).items; if(!r.length)h+='<p>标高范围　'+Math.min(...items.map(item=>item.world.lo[2])).toFixed(2)+' ～ '+Math.max(...items.map(item=>item.world.hi[2])).toFixed(2)+' m</p>';
 h+='<p>'+safe(r.note)+'</p><small>附图 '+safe(r.tag)+'</small>';
 h+='<p class="action"><button id="focus">定位</button><button id="solo">单独查看</button><button id="allback">全矿总览</button></p>';
 if(r.links&&link){
   const n=V.which>0&&V.which<=r.links.length?V.which:1;
   V.which=n;
   h+='<div class="jump"><select id="part" aria-label="井巷分段">'+r.links.map((id,j)=>'<option value="'+(j+1)+'" '+(n===j+1?'selected':'')+'>第 '+(j+1)+' 段 · '+Math.hypot(...r.paths[0][j].map((x,i)=>x-r.paths[0][j+1][i])).toFixed(1)+' m</option>').join('')+'</select><button id="jump">井巷联动 ↗</button></div>';
 }
 $('info').innerHTML=h;
 $('close').onclick=()=>V.select(null);
 $('focus').onclick=()=>V.focus();
 $('allback').onclick=()=>preset('full');
 $('solo').onclick=()=>{checked=new Set([r.g]);active='solo';update(r.key);V.select(o);V.focus()};
 if($('jump')){
   $('part').onchange=e=>framePart(r,+e.target.value);
   $('jump').onclick=()=>{const n=+$('part').value;go(r.key,n,r.links[n-1])};
 }
}

const V=new OverlayView($('v'),{scene:'overlay',layers:rows.map(r=>({layer:r.key,paths:r.paths.map(x=>[false,x]),solids:r.meshes,object:{id:r.name},scene:'overlay'}))},detail,layerStyles);
let solo=null;
function update(only){
 solo=only||null;
 $('frame').dataset.preset=active;
 $('legendNote').hidden=!(active==='geo'||active==='land');
 $('legendNote').textContent=active==='geo'?'底板网面和等高线仅表示底板位置':'地表与井口 · 单击图层查看来源';
 $('cut').hidden=active!=='turn';for(const el of all('[data-k]'))el.checked=checked.has(el.dataset.k);
 for(const el of all('[data-p]'))el.classList.toggle('on',active===el.dataset.p);
 for(const r of rows){
  const local=V.cad?.get(r.key)||{};
  const enabled=V.cad?.isolated()|| (only?r.key===only:checked.has(r.g));
  const on=!!enabled&&!V.cad?.hidden(r.key);V.layer(r.key,on);
  V.groups.get(r.key).color=local.color||layerStyles[r.key][1];
  for(const obj of V.layerObjects[r.key]||[]){
   const show=on&&(opt(r)||r.g==='site'||$('skin').checked);
   if(V.cad)window.MineCAD.painted(obj,local.color,local,show);
   else obj.visible=show;
   if(opt(r)&&local.opacity===undefined){
     obj.material.opacity=1-$('fade').value/100;
     obj.material.transparent=true;obj.material.depthWrite=false;
   }
  }
 }
 if(V.chosen&&!V.layers[V.chosen.key])V.select(null);
 V.draw()
}
function preset(p){
 active=p;checked=new Set(sets[p]);V.select(null);$('fade').value=p==='land'?22:p==='geo'?55:p==='full'?78:72;
 $('skin').checked=true;$('axis').checked=true;$('lab').checked=true;update();V.orientation('iso');
 if(p==='turn'&&ramp){
  $('lab').checked=false;$('axis').checked=!ramp.meshes.length;update(ramp.key);
  V.yaw=-1.92;V.pitch=.62;
  const pts=V.groups.get(ramp.key).items[0].p,mid=Math.floor(pts.length/2);
  V.verts=pts.slice(Math.max(0,mid-2),mid+3).flat();MineView.View.prototype.fit.call(V);V.fitted=false;V.draw();
 }
 if(p==='slope'){V.yaw=-1.08;V.pitch=.8;V.fit()}
 if(p==='belt'){V.yaw=-.8;V.pitch=.6;V.fit()}
}
for(const el of all('[data-p]'))el.onclick=()=>preset(el.dataset.p);
for(const el of all('[data-k]'))el.onchange=()=>{active='custom';el.checked?checked.add(el.dataset.k):checked.delete(el.dataset.k);update();if(el.checked)V.fit()};
for(const el of all('[data-report-angle]'))el.onclick=()=>V.orientation(el.dataset.reportAngle);
for(const k of ['lab','axis','skin','fade'])$(k).oninput=()=>{if(!$('axis').checked&&!$('skin').checked)$(k==='axis'?'skin':'axis').checked=true;const only=active==='turn'?ramp.key:active==='solo'&&V.chosen?V.chosen.key:null;update(only)};
$('search').onchange=e=>{V.which=null;const r=meta.get(e.target.value);if(!r){V.select(null);return}if(!V.layers[r.key]){active='custom';checked.add(r.g);update()}V.select(V.groups.get(r.key).items[0]);V.focus()};
$('fit').onclick=()=>{if(active==='turn')preset('slope');else V.fit()};$('plus').onclick=()=>V.zoom(1.35);$('minus').onclick=()=>V.zoom(.74);
$('none').onclick=()=>{active='custom';checked.clear();V.select(null);update()};
if(ramp)$('cut').textContent=ramp.name+'　'+(ramp.note||'');

const keyFor=segment=>segment.axis_layer.replace(/^AX_/,'');
function locate(segment){
 const key=keyFor(segment),row=meta.get(key),n=segment.segment;
 if(!row||row.links?.[n-1]!==segment.airway_id)throw Error('当前井巷编号与全矿图层不匹配。');
 preset('full');
 if(!checked.has(row.g)){checked.add(row.g);update();}
 V.which=n;
 V.select(V.groups.get(key).items[0]);
 framePart(row,n);
}
function framePart(row,n){
 const points=V.groups.get(row.key).items[0].p;
 const a=points[n-1],b=points[n];
 V.which=n;
 V.verts=[...a,...b];
 MineView.View.prototype.fit.call(V);
 V.s=Math.min(11,V.s*.67);
 V.fitted=false;
 V.centre=a.map((p,i)=>(p+b[i])*.5);
 V.draw();
}
const holder=document.getElementById('app');
function expand(){
 const max=holder.classList.toggle('pcMax');
 $('back').textContent=max?'退出全屏':'全屏查看';
}
$('back').textContent='全屏查看';$('back').title='切换全屏显示';
$('back').onclick=expand;
$('v').querySelector('canvas').setAttribute('aria-label','项目全矿模型，拖动旋转，滚轮缩放，点选查看图纸来源。');
$('loading').remove();
V.w=$('v').clientWidth;V.h=$('v').clientHeight;
V.gpu?.setSize(V.w,V.h,false);
preset('full');
if(window.MineCAD){
 const list=rows.map(r=>({key:r.key,label:r.name,group:palette[r.g][0],color:layerStyles[r.key][1],
    wire:!!r.meshes.length,opacity:opt(r)?22:100,width:r.paths.length?2:0}));
 V.cad=window.MineCAD.appearance({container:$('frame'),kind:'overlay',scope:project,rows:list,caption:'图层',
   selected:rows.find(r=>V.layers[r.key])?.key,
   focus:k=>{const r=meta.get(k);checked.add(r.g);active='custom';update();window.MineCAD.focusBounds(V,V.groups.get(k).items);},
   onPaint:()=>update(solo)});
 if(V.cad)V.cad.keyFor=key=>key;
}
return {V,locate,preset};
}
dialog.addEventListener('close',()=>{
  if(dialog.open)return;
  if(panel){panel.V.dispose();panel=null;}
  root.replaceChildren();host.removeAttribute('data-ready');
});
dialog.addEventListener('keydown',e=>{
  e.stopPropagation();
  if(!panel||e.ctrlKey||e.altKey||e.metaKey||e.composedPath()[0].matches('select,input'))return;
  if(e.key==='Escape'&&document.getElementById('app').classList.contains('pcMax')){
    e.preventDefault();root.getElementById('back').click();return;
  }
  if(e.key==='Escape'&&panel.V.chosen){e.preventDefault();panel.V.select(null);}
  if(e.key.toLowerCase()==='f')panel.V.fit();
  if(['1','2','3','4'].includes(e.key))panel.V.orientation(['iso','top','side','east'][+e.key-1]);
});
window.MineScene={
 match:(s,g)=>g?.view==='overlay'&&!!g.session_revision&&g.sessions.includes(g.name)&&
   s?.session===g.name&&s.revision===g.session_revision&&s.state==='clean'&&!s.pending?.length,
 async open({call,project,segment,available,jump}){
   const {scene,info}=await call('project_scene',{project:project.name,manifest_sha256:project.manifest_sha256});
   if(dialog.open)return;
   const ready=available(info);
   if(segment&&!ready)throw Error('会话版本变化，请刷新后重新定位。');
   root.replaceChildren(document.getElementById('overlayShell').content.cloneNode(true));
   root.getElementById('overlayTitle').textContent=info.project;
   dialog.show();
   try{
     panel=build(scene,ready,(key,n,id)=>{
       dialog.close();
       jump(info,key,n,id);
     },info.project);
     if(segment)panel.locate(segment);
     host.dataset.ready=String(panel.V.groups.size);
     root.getElementById('frame').focus({preventScroll:true});
   }catch(e){dialog.close();throw e;}
 }
};
})();
