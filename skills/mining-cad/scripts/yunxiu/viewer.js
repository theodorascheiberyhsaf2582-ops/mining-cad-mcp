/* Yunxiu • a self-contained inspector for the synthetic scene */
function yunxiuViewer(root, embedded) {
"use strict";
root=root||document;
const $=id=>root.getElementById(id),all=(s,el=root)=>Array.from(el.querySelectorAll(s));
const M=embedded?.info||JSON.parse($('data').textContent),T=window.THREE,cv=$('space');
const anchor=embedded?root.host:document.body;
const icons={
 layers:'M2 8l10-5 10 5-10 5L2 8zm0 5 10 5 10-5M2 18l10 5 10-5',
 tag:'M3 4h9l9 9-8 8-10-10zM8 8h.1',slice:'M3 17 12 13 21 17 12 21ZM3 7 12 3 21 7 12 11ZM12 11v2',
 expand:'M5 8l7-5 7 5M12 4v16m-7-4 7 5 7-5',spin:'M5 7C.5 9 .5 15 6 17S21 18 22 12C22 7 14 6 10 7M13 3 9 7l4 4',
 camera:'M3 7h4l2-3h6l2 3h4v13H3zM16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
 full:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0m-2 5 6 6',folder:'M3 5h7l2 3h9v12H3zM3 11h18',
 plus:'M4 12h16M12 4v16',minus:'M4 12h16',x:'M5 5l14 14M5 19 19 5',play:'M6 4 20 12 6 20z',pause:'M8 5v14M16 5v14',
 fit:'M9 3H3v6M15 3h6v6m0 6v6h-6M9 21H3v-6m4-3 5-5 5 5-5 5z',info:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 0 1 19 0M12 16v-5m0-4h.1',
 flip:'M4 8h15l-4-4M20 16H5l4 4',go:'M9 5l7 7-7 7',target:'M4 12H1m22 0h-3M12 1v3m0 16v3m8-11a8 8 0 1 1-16 0 8 8 0 0 1 16 0m-6 0a2 2 0 1 1-4 0 2 2 0 1 1 4 0'};
const ico=k=>'<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[k]+'"/></svg>';
all('[data-i]').forEach(e=>e.insertAdjacentHTML('afterbegin',ico(e.dataset.i)));
const num=(n,d=1)=>(+n).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
const fixed=(n,d=2)=>(+n).toFixed(d),sign=n=>(n>0?'+':'')+fixed(n);
const axisID=n=>'V'+String(n).padStart(3,'0');
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v)),deg=v=>Math.PI*v/180;
const opt=(v,n)=>'<option value="'+v+'">'+n+'</option>';
const pathLink=(p,t,l)=>'<a class="link" href="'+encodeURI(p)+'" target="_blank" rel="noopener"><span>'+t+'</span><em>'+l+' ↗</em></a>';
const dot=c=>'<i class="swatch" style="--t:'+c+'"></i>';
const library=M.library||[];
const links=library.map(block=>'<h3>'+block[0]+'</h3>'+block[1].map(a=>pathLink(...a)).join('')).join('');
$('filesList').innerHTML='<p>从解压目录打开时，相对链接可用。直接复制单个 HTML 仍可看模型，配套文件需另行携带。</p>'+links+'<h3>坐标与用途</h3><p>局部坐标 E 东、N 北、Z 高程，单位 m。全部几何及参数为虚构教学数据，不能用于施工、生产或应急决策。GLB 映射为 E、Z−800、−N。三维绘图使用 Three.js（MIT）。</p>';
$('fallbackList').innerHTML=links;
$('files').onclick=()=>$('library').showModal();
if(embedded){
  $('filesList').innerHTML='<h3>内置只读案例</h3><p>共用井巷、风网与工业广场。查看和筛选不会读写当前工作副本。工作台内置三维场景与读数，源表、详图以及可编辑文件见云岫模型包。</p><h3>查看技巧</h3><p>点选查看参数，双击定位。按 F 聚焦，按 / 查编号。在「通风」中选择带符号的风量。回到工作台继续编辑。</p><h3>使用范围</h3><p>局部东、北、高程坐标，单位 m。虚构教学案例，非实测，禁止用于生产与施工。三维绘图使用 Three.js（MIT）。</p>';
  $('fallbackList').textContent='请使用另附的云岫案例包查看图集和数据表。';
  $('full').innerHTML=ico('x')+'<span>返回工作台</span>';$('full').title='返回工作台';$('full').setAttribute('aria-label','返回工作台');
  $('full').onclick=embedded.close;
  if(embedded.edit)$('filesList').insertAdjacentHTML('afterbegin','<h3>从全矿进入工作台</h3>'+
    '<button class="jump" data-work-case="yunxiu_physical">实体井巷 · 238 条轴线<em>联用 ›</em></button>'+
    '<button class="jump" data-work-case="yunxiu_air">通风教学 · 199 条风路<em>联用 ›</em></button>'+
    '<p>可以进入已有会话或另建副本。在图上选中一段井巷，还可以直接定位到对应编号。</p>');
}
all('[data-close]').forEach(b=>b.onclick=()=>$(b.dataset.close).close());
let timer;
function toast(txt){
  clearTimeout(timer);$('toast').textContent=txt;$('toast').hidden=false;
  timer=setTimeout(()=>$('toast').hidden=true,2300);
}
function fail(msg) {
  $('load').hidden=true;$('fallback').hidden=false;
  if (msg) $('fallback').querySelector('h2').textContent=msg;
  all('.toolrail,.orient,.strip,.left,.right,.navigation,#search,#practice,#labels').forEach(e=>e.hidden=true);
  $('status').textContent='图集与模型资料';
}
if(!T||!cv.getContext('webgl2',{alpha:true,antialias:true,preserveDrawingBuffer:true})){fail();return;}
try { start(); } catch(e) { console.error(e);anchor.dataset.error=String(e);fail('模型未能载入，请从完整解压目录重试'); }
function start(){
const V=(x=0,y=0,z=0)=>new T.Vector3(x,y,z),dirUp=V(0,1,0);
const gpu=new T.WebGLRenderer({canvas:cv,antialias:true,alpha:true,preserveDrawingBuffer:true});
gpu.setPixelRatio(Math.min(2,devicePixelRatio||1));
gpu.localClippingEnabled=true;
const cam=new T.OrthographicCamera(-1,1,1,-1,1,30000);
const scene=new T.Scene(),picker=new T.Raycaster(),sky=new T.HemisphereLight(0xe9f7ff,0xd7dcee,1.48);
const sun=new T.DirectionalLight(0xfff4de,2.05),rim=new T.DirectionalLight(0xc8e8ff,.62);
sun.position.set(-.63,.96,.55);rim.position.set(.65,.4,-.65);scene.add(sky,sun,rim);
const items=[], meshes=[],idx=new Map(),labels=[],conn=[],flows=[],trail=[];
let cad=null;
const PI=Math.PI,AIR=new Set(['ramp','shaft','drift','access','raise','return']);
const UG=['ramp','shaft','drift','access','raise','return','ore','service','stope','chamber','collar'];
const AUX=['water','power','comms','fill'];
const SUR=['terrain','pad','road','tower','building','process','utility','green','groundwork'];
const groups={
  ramp:'斜坡道',shaft:'井筒',drift:'进风运输巷',access:'联络穿脉',raise:'采场等效通道',return:'回风巷',ore:'溜井与装矿',service:'硐室联络',stope:'采场',chamber:'硐室及车场',collar:'井口基准',
  water:'排水',power:'供电',comms:'压风通信',fill:'充填',body:'矿体包络',terrain:'山地地形',pad:'场坪',road:'道路',tower:'井口设施',building:'工业建筑',process:'选矿与输送',utility:'公辅设施',green:'林带与照明',groundwork:'车辆与标线'
};
const modes={
  joint:['井上下','01 / 井上下联合','云岫铜矿','以主井、副井、回风井和斜坡道连通地表与五个生产中段。'],
  ug:['井下','02 / 井下开拓','五中段开拓系统','沿脉运输巷通过出矿穿脉接入采场，上部回风巷连接东侧回风井。'],
  pad:['工业广场','03 / 地面生产','工业广场','沿主井、破碎筛分、磨浮和精矿外运查看物料衔接。'],
  road:['道路','04 / 地面交通','场内外道路','选择一条道路，沿纵断面查看桩号和高程。'],
  air:['通风','05 / 网络分析','通风教学工况','箭头按有符号风量定向。三条虚拟边界只参与网络计算。'],
  geo:['采场','06 / 采场布置','矿体与采场','半透明外壳显示虚构矿体，颜色区分采场状态。'],
  aux:['管线','07 / 辅助系统','井下辅助系统','排水、供电、压风通信、充填干管与分支。仅示意联络关系。']
};
const st={
  mode:'joint',filter:new Set(),level:0,id:null,az:0,el:0,roll:0,autoFrame:false,origin:V(),focus:V(),span:1900,angle:'iso',spin:false,labels:true,split:true,clip:false,reverse:false,
  path:null,progress:0,playing:false,left:true,right:true,flow:true,frame:false,ghost:false,alpha:1,solo:false,width:0,height:0
};
const get=id=>idx.get(id),meta=id=>get(id)?.userData,press=(id,on,attr='pressed')=>$(id).setAttribute('aria-'+attr,String(on));
const xyz=([e,n,z])=>V(e,z-800,-n);
const unmapped=p=>[p.x,-p.z,p.y+800];
const isUG=m=>m.medium==='ug'&&m.id!=='D06';
const zStretch=()=>st.split?1.32:1,gap=()=>st.split?344:0;
function splitPoint(p,ug){
  const a=xyz(p);
  if(ug)a.y=200+(a.y-200)*zStretch()-gap();
  return a;
}
function readGLB(){
  let bytes=embedded?.bytes;
  if(!bytes){
    const raw=atob($('model').textContent.trim());bytes=new Uint8Array(raw.length);
    for(let i=0;i<bytes.length;i++)bytes[i]=raw.charCodeAt(i);
  }
  const dv=new DataView(bytes.buffer);
  if(dv.getUint32(0,true)!==0x46546c67||dv.getUint32(4,true)!==2||dv.getUint32(8,true)!==bytes.byteLength)throw Error('glTF length');
  const jn=dv.getUint32(12,true),g=JSON.parse(new TextDecoder().decode(bytes.subarray(20,20+jn)));
  function attr(n) {
    const a=g.accessors[n],b=g.bufferViews[a.bufferView];
    const count={SCALAR:1,VEC3:3,VEC4:4}[a.type],C={5125:Uint32Array,5123:Uint16Array,5126:Float32Array}[a.componentType];
    if(!C||!count||b.byteStride)throw Error('unexpected accessor');
    return new T.BufferAttribute(new C(bytes.buffer,28+jn+(b.byteOffset||0)+(a.byteOffset||0),count*a.count),count,!!a.normalized);
  }
  for(const n of g.nodes) {
    const m=n.extras,p=g.meshes[n.mesh].primitives[0],geom=new T.BufferGeometry();
    geom.setAttribute('position',attr(p.attributes.POSITION));
    geom.setAttribute('color',attr(p.attributes.COLOR_0));geom.setIndex(attr(p.indices));geom.computeVertexNormals();geom.computeBoundingSphere();
    const mat=new T.MeshStandardMaterial({side:T.DoubleSide,vertexColors:true,flatShading:true,roughness:.88,metalness:.025});
    const o=new T.Mesh(geom,mat);o.userData=m;
    if(idx.has(m.id))throw Error('duplicate id');
    idx.set(m.id,o);items.push(m);meshes.push(o);scene.add(o);
  }
  if(items.length!==M.layout.objects)throw Error('incomplete model');
}
readGLB();
const ref=M.reference;
const qval=m=>projected?.air?(projected.entries.has(m.id)?liveQ(projected.entries.get(m.id)):null):
  (ref&&st.source==='native'&&m.q!=null)?ref.stored_flow[m.axis]:m.q;
const sourceName=()=>projected?.air?(projected.source==='native'?(projected.entry?.editor?'VSM 存档':projected.entry?'会话存档':'Ventsim F5'):'独立试算'):
  st.source==='native'?'Ventsim F5':'独立计算';
st.source=ref?'native':'independent';
const roads=items.filter(a=>a.profile),axis=items.filter(a=>a.axis),levels=M.mine.levels;
const routeIndex=new Map(M.routes.map(a=>[a.id,a]));
const uiWidth=()=>st.width<980,small=()=>st.width<=780;
const timeReduced=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const clipN={E:V(1,0,0),N:V(0,0,-1),Z:V(0,1,0)};
function plane(ug){
  const ax=$('cutAxis').value,s=st.reverse?1:-1,value=+$('cutRange').value;
  let at=ax==='Z'?splitPoint([0,0,value],ug).y:value;
  return new T.Plane(clipN[ax].clone().multiplyScalar(s),-at*s);
}
function highlightMaterial(col,alpha=1){
  return new T.MeshBasicMaterial({color:col,transparent:alpha<1,opacity:alpha,depthWrite:alpha===1,side:T.DoubleSide});
}
function tube(p,q,r,material,group) {
  const d=p.distanceTo(q);
  if(d<.001)return null;
  const a=new T.Mesh(new T.CylinderGeometry(r,r,d,8,1,false),material);
  a.quaternion.setFromUnitVectors(dirUp,q.clone().sub(p).normalize());a.position.lerpVectors(p,q,.5);
  a.frustumCulled=false;scene.add(a);group.push(a);return a;
}
function clearGroup(arr){
  for(const obj of arr){scene.remove(obj);obj.geometry.dispose();obj.material.dispose();}
  arr.length=0;
}
let comparison=null;
// A temporary projection belongs to this viewer only. It never modifies the GLB or a working file.
let projected=null;
const airCases=['base','shift','wide'],caseTitles=['原线','改线','加宽'];
const officialCases=ref&&M.experiments?.shift&&M.experiments?.wide;
const axisName=m=>m.id+'　'+m.name;
function discardProjection(keep=null){
  if(!projected)return;
  clearGroup(flows);
  for(const {object,original,geometry,outline} of projected.rebuilt){
    if(keep?.has(object))continue;
    object.geometry.dispose();
    object.geometry=geometry;
    object.userData=original;
    scene.remove(outline);outline.geometry.dispose();outline.material.dispose();
  }
  projected=null;
  for(const k of ['projection','affected','mapped','readings','comparisonMode','follow','version','edition','modelState',
    'joint','ties','unmatched','lastGeometry','lastReadings','watcher','newer','liveView','selection','draftSeq','draftPin','reused','facilities'])delete anchor.dataset[k];
}
function trial(code){
  const study=M.experiments[code],original=code==='base';
  if(!officialCases||(!original&&!study))throw Error('缺少三工况核对记录。');
  return axis.filter(m=>m.q!=null).map(m=>{
    const shape=study?.geometry[m.axis];
    const [saved,independent]=original?[ref.stored_flow[m.axis],m.q]:study.flow[m.axis];
    return {id:m.axis,from:m.nodes[0],to:m.nodes[1],a:m.a,b:m.b,width:m.width,height:m.height,
      k:m.k,...shape,saved,independent};
  });
}
function sectionPrism(r){
  const {a,b,u,v,width:w,height:h}=r;
  const x=V(...u),y=V(...v),d=V(...b).sub(V(...a)).normalize();
  if(Math.abs(x.length()-1)>1e-5||Math.abs(y.length()-1)>1e-5||Math.abs(x.dot(y))>1e-5||
      Math.abs(d.dot(x))>1e-5||Math.abs(d.dot(y))>1e-5)throw Error('断面坐标轴不完整。');
  const points=[],coords=[];
  for(const p of [a,b])for(const [s,t] of [[-1,-1],[1,-1],[1,1],[-1,1]]){
    const corner=p.map((f,i)=>f+(s*w*u[i]+t*h*v[i])/2);
    points.push(corner);coords.push(...xyz(corner).toArray());
  }
  const geometry=new T.BufferGeometry();
  geometry.setAttribute('position',new T.Float32BufferAttribute(coords,3));
  const indices=[0,2,1,0,3,2,4,5,6,4,6,7];
  for(let j=0;j<4;j++){
    const k=(j+1)%4;
    indices.push(j,k,k+4,j,k+4,j+4);
  }
  geometry.setIndex(indices);geometry.computeVertexNormals();geometry.computeBoundingSphere();
  const bounds=[Math.min,Math.max].map(fn=>[0,1,2].map(i=>fn(...points.map(p=>p[i]))));
  return {geometry,bounds};
}
function projectionPlan(rows,air){
  const domain=axis.filter(m=>!air||m.q!=null);
  const entries=new Map(),nodes=new Map(),edited=[];
  const point=p=>Array.isArray(p)&&p.length===3&&p.every(x=>Number.isFinite(x)&&Math.abs(x)<1e7);
  const close=(a,b)=>a.every((x,i)=>Math.abs(x-b[i])<1e-7);
  if(!Array.isArray(rows)||rows.length!==domain.length)throw Error('轴线数量与全矿不符。');
  for(const r of rows){
    const id=axisID(r.id),m=axis.find(s=>s.id===id);
    if(!m||m.axis!==r.id||air&&m.q==null||entries.has(id)||r.from!==m.nodes[0]||r.to!==m.nodes[1]||
      !point(r.a)||!point(r.b)||![r.width,r.height,r.k].every(x=>Number.isFinite(x)&&x>0)||
      r.saved!=null&&!Number.isFinite(r.saved)||r.independent!=null&&!Number.isFinite(r.independent))throw Error('轴线、风量或端点方向无效。');
    for(const [n,p] of [[r.from,r.a],[r.to,r.b]]){
      if(nodes.has(n)&&!close(nodes.get(n),p))throw Error('同一节点的坐标不一致。');
      nodes.set(n,p);
    }
    const length=Math.hypot(...r.a.map((x,i)=>x-r.b[i]));
    if(length<.00001)throw Error('会话轴线过短。');
    const changed=!close(r.a,m.a)||!close(r.b,m.b)||r.width!==m.width||r.height!==m.height;
    if(changed){
      if(!point(r.u)||!point(r.v))throw Error('缺少改后断面基准。');
      edited.push(id);
    }
    entries.set(id,{...r,length,old:m,changed});
  }
  const values=Array.from(entries.values());
  const saved=air&&values.every(r=>Number.isFinite(r.saved));
  const independent=air&&values.every(r=>Number.isFinite(r.independent));
  if(air&&(!saved&&!independent||!saved&&values.some(r=>r.saved!=null)))throw Error('缺少完整的同一组风量读数。');
  return {entries,edited,saved,independent,air,nodes};
}
// A temporarily missing save must never recolour the scene against a different baseline.
function heatBasis(payload,source){
  if(source!=='native'||!payload?.editor)return source;
  const e=payload.editor;
  return 'save/'+e.token+'/'+(e.referenceHash||'original');
}
function projectCase(code,payload=null,refresh=false){
  const prior=refresh?projected:null;
  const y=prior?$('side').scrollTop:0;
  const plain=airCases.includes(code);
  const air=plain||payload?.key==='yunxiu_air';
  const switchFrom=projected?.code;
  let plan,transition=null,ties=null;
  try{
    plan=projectionPlan(plain?trial(code):payload.rows,air);
    if(payload?.revision){
      transition=MineLive.delta(prior?.entry,payload);
      if(transition&&payload.draft)transition.prevSeq=prior.entry.draft.seq;
      ties=MineLive.anchors(plan,M.nodes,axis);
    }
  }catch(e){toast('未切换模型。'+e.message);return false;}
  const activeId=prior?st.id:plan.entries.has(st.id)?st.id:plan.entries.has('V088')?'V088':plan.edited[0];
  const prefer=payload?.editor||!plan.independent||(prior?.saved?prior.source==='native':payload||(projected?.source??st.source)==='native');
  const preferred=prior?.preferred||'';
  const source=plan.saved&&(preferred?preferred==='native':prefer)?'native':'independent';
  const heatFor=payload?.draft?prior?.heatFor||'':'';
  const heat=!!(code!=='base'&&air&&(payload?.draft?heatFor===heatBasis(payload,source):projected?.heat&&!projected.entry?.draft));
  const outline=projected?.outline??true;
  const temp=[],reused=new Set(),previous=new Map(prior?.rebuilt.map(x=>[x.original.id,x]));
  try{
    for(const id of plan.edited){
      const r=plan.entries.get(id),o=get(id),last=previous.get(id),old=prior?.entries.get(id);
      if(last&&old.width===r.width&&old.height===r.height&&['a','b','u','v'].every(k=>
          old[k]?.length===3&&old[k].every((v,j)=>v===r[k]?.[j]))){
        temp.push(last);reused.add(last);continue;
      }
      const refGeom=projected?.rebuilt.find(g=>g.original.id===id)?.geometry||o.geometry;
      const newPart=sectionPrism(r);
      const edge=new T.LineSegments(new T.EdgesGeometry(refGeom),new T.LineBasicMaterial({
        color:0xffbe72,transparent:true,opacity:.91,depthTest:false,depthWrite:false}));
      edge.renderOrder=27;
      temp.push({object:o,original:r.old,geometry:refGeom,outline:edge,newPart});
    }
  }catch(e){
    for(const obj of temp)if(!reused.has(obj)){obj.newPart.geometry.dispose();obj.outline.geometry.dispose();obj.outline.material.dispose();}
    toast('未切换模型。'+e.message);return;
  }
  if(task){task=null;scoreLabel();}
  discardProjection(new Set([...reused].map(x=>x.object)));
  const targetMode=prior?st.mode:payload?.follow?'joint':air?'air':'ug';
  if(!prior&&(st.mode!==targetMode||st.path))enter(targetMode);
  clearGroup(flows);comparison=null;
  projected={...plan,code,rebuilt:temp,source,preferred,heat,heatFor,outline,entry:payload,follow:!!payload?.follow,
             ties,transition,issue:'',waiting:false,watch:payload?.watch??'off',newer:0,
             lastAxis:prior?.lastAxis||payload?.id||activeId};
  for(const item of temp){
    const {object,original:m,outline:wire,newPart}=item,r=plan.entries.get(m.id);
    object.geometry=newPart.geometry;
    object.userData={...m,a:r.a,b:r.b,length:r.length,width:r.width,height:r.height,k:r.k,bounds:newPart.bounds};
    if(!reused.has(item))scene.add(wire);
  }
  Object.assign(anchor.dataset,{projection:code,affected:plan.edited.length,mapped:plan.entries.size,reused:reused.size,
    facilities:[...plan.entries.values()].filter(x=>x.control).length});
  if(prior){
    // Rebuild the path along the new axes without resetting the camera, layers or chainage fraction.
    if(st.path?.kind==='ug'){
      const fraction=st.progress;
      installPath(st.path.id,st.playing);st.progress=fraction;locate();
    }
    updateAll(false);$('side').scrollTop=y;return true;
  }
  setObject(activeId);st.right=true;st.solo=st.ghost=false;st.clip=false;
  if(small())st.left=false;
  if(st.level&&meta(activeId)?.level!==st.level)st.level=0;
  if(activeId)st.filter.add(meta(activeId).group);
  updateAll();
  if(payload?.follow&&targetMode==='joint')fit();
  else if(!switchFrom&&(!activeId||plan.edited.includes(activeId)||code==='base'&&[84,85,88].includes(meta(activeId)?.axis)))studyFit();
  else if(!switchFrom)frameSelected();
  else if(st.frame)frameSelected();
  return true;
}
function studyFit(){
  if(!projected)return;
  if(projected.entry&&(!['joint','ug','air'].includes(st.mode)||st.path))liveMode(false);
  const defaults=projected.code==='base'?['V084','V085','V088']:[];
  const ids=projected.edited.length?projected.edited:defaults.length?defaults:st.id?[st.id]:[];
  st.clip=st.solo=st.ghost=false;st.level=0;
  if(st.id&&!ids.includes(st.id)&&ids.length)setObject(ids[0]);
  for(const id of ids)st.filter.add(meta(id).group);
  updateAll();fit(ids.flatMap(id=>[meta(id),projected.entries.get(id).old]),1.28);
}
function liveQ(r){
  return projected.source==='native'?r.saved:r.independent;
}
function savedReference(){
  return projected?.source==='native'&&!!projected.entry?.editor?.reference;
}
function changeVisible(n){
  return Number.isFinite(n)&&(savedReference()?Math.abs(n)>projected.entry.editor.threshold:Math.abs(n)>=1e-5);
}
function airDelta(r){
  const old=savedReference()?r.reference:projected.source==='native'?ref?.stored_flow?.[r.id]:r.old.q;
  if(!Number.isFinite(old)||!Number.isFinite(liveQ(r)))return null;
  return Math.abs(liveQ(r))-Math.abs(old);
}
function heatColour(r){
  if(projected.entry?.editor&&r.control?.state==='sealed')return 0xf35e5c;
  const d=airDelta(r);
  return !changeVisible(d)?(projected.entry?.editor?0x5d7d92:0x496877):d>0?0xff9970:0x29c6ff;
}
function studyName(){
  if(!projected)return '';
  const i=airCases.indexOf(projected.code);
  return i>=0?caseTitles[i]:projected.entry?.draft?'即时草稿 · 第 '+projected.entry.draft.seq+' 步':'会话第 '+projected.entry.no+' 版';
}
function caseControl(){
  if(!officialCases||task)return '';
  const items=airCases.map((id,i)=>'<button data-study="'+id+'" aria-pressed="'+(projected?.code===id)+'"'+
    ' class="'+(projected?.code===id?'active':'')+'">'+caseTitles[i]+'</button>').join('');
  return '<div class="block study-switch"><h3>三工况 · 同一套风网</h3><div class="opts">'+items+'</div>'+
    '<p>原线 → T21 东移 4 m → V088 加宽至 5.60 m</p></div>';
}
// Published and draft streams have distinct pins. A held view keeps its last complete geometry.
function heatButton(p){
  return jump('data-op="heat"',p.heat?'还原井巷配色':savedReference()?'较参照风量增减':'较原线风量增减',p.heat?'退出':'对比');
}
function liveCard(p,r){
  const e=p.entry;
  if(!e?.revision||!embedded?.back)return '';
  const safe=s=>String(s).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
  const t=p.transition;
  const d=e.draft;
  const title=p.issue||(d?
    (!p.follow?(p.newer?'已锁定，草稿已到第 '+p.newer+' 步':'已锁定视图'):p.waiting?'正在核对草稿':'跟随即时草稿 · 第 '+d.seq+' 步'):
    (!p.follow?(p.newer?'已锁定，现有第 '+p.newer+' 版':'已锁定视图'):p.waiting?'正在核对新版本':'跟随已发布版本'));
  const saving=e.editor;
  const saved=saving&&p.source==='native';
  const diff=saved&&r&&savedReference()?airDelta(r):null;
  const lead=saved&&r?'<span class="yx-reading">'+safe(r.old.id)+'　'+fixed(r.saved,6)+' m³/s</span>'+
    (diff==null?'':'<span class="yx-change">较参照 Δ|Q|　'+(diff>0?'+':'')+fixed(diff,6)+' m³/s</span>'):'';
  const readings=saving?'<div class="yx-saved"><strong>VSM 第 '+saving.version+' 组 · 接收 '+saving.received+
    ' 次</strong>'+lead+'<span>'+(saved?p.entries.size+' 条实体风路 · '+
    (saving.reference?'参照第 '+saving.reference+' 次':'未标记参照'):'当前选用独立试算。')+'</span>'+
    (st.mode==='air'&&p.heat?'<span class="yx-legend"><span>'+dot('#ff9970')+'增大</span><span>'+dot('#29c6ff')+
      '减小</span><span>'+dot('#5d7d92')+'近似不变</span><span>'+dot('#f35e5c')+'密闭</span></span>':'')+
    (st.mode==='air'&&ref?heatButton(p):'')+'</div>':'';
  const delta=t&&(!d||t.prevSeq!==d.seq)?'<p>'+(d?'草稿第 '+t.prevSeq+' → '+d.seq+' 步':'第 '+t.from+' → '+t.to+' 版')+'　'+t.nodes+' 个节点 · '+t.geometry.length+' 条几何 · '+
    t.materials+' 处摩阻'+(t.controls?' · '+t.controls+' 处设施变化':'')+(t.peak?'。最大位移 '+fixed(t.peak,3)+' m':'')+
    (p.air?'。共用段中 '+t.q+' 条独立试算风量变化':'')+
    (t.reset?'，'+t.reset+' 条存档已失效':t.accepted?'，'+t.accepted+' 条有新存档':'')+'。</p>':'';
  const flags=p.ties;
  let warning=flags.warnings.map(w=>'<p>'+w.name+' 偏离教学位置 '+fixed(w.d,3)+' m。井架、场坪与道路未移动，请复核衔接。</p>').join('');
  if(flags.gap.length)warning+='<p>还有 '+flags.gap.length+' 条实体轴线未接收点位，含 '+flags.gap.slice(0,5).join('、')+'。需先交给实体会话。</p>';
  const inactive=p.issue||p.waiting||p.newer||!r;
  const listening=p.watch==='here';
  const link=p.watch==='elsewhere'?'由其他窗口监听保存':listening?'本窗口监听中':'保存监听已关';
  const control=embedded.watch&&!d?'<div class="yx-watch"><span>'+link+'</span>'+
    (p.watch==='elsewhere'?'':'<button data-live="watch"'+(!listening&&(p.issue||p.waiting||p.newer)?' disabled':'')+'>'+
    (listening?'暂停监听':'开启保存监听')+'</button>')+'</div>':'';
  const joint=st.mode==='joint';
  const facilities=p.air?[...p.entries].filter(([,v])=>v.control):[];
  const index=facilities.length?'<details class="yx-facilities"><summary>通风设施 · '+facilities.length+' 处</summary>'+
    facilities.map(([id,v])=>jump('data-find="'+id+'"',safe(v.control.label),id,v.control.color)).join('')+'</details>':'';
  return '<section class="yx-live" aria-label="'+(d?'草稿联动':'已发布版本联动')+'"><div class="yx-pin"><strong>'+safe(e.session)+
    '</strong><span>发布 #'+e.no+' · '+safe(e.revision.slice(0,8))+(d?'<br>草稿 · '+safe(d.hash.slice(0,8)):'')+'</span></div>'+
    '<div class="yx-led'+(p.issue?' warn':p.follow?'':' hold')+'" role="status">'+safe(title)+'</div>'+
    readings+control+'<div class="yx-pair"><button data-live="toggle">'+(p.follow?(d?'锁定草稿':'锁定版本'):'恢复跟随')+
    '</button><button data-live="context">'+(joint?(p.air?'风流视图':'井下视图'):'井上下同屏')+'</button></div>'+
    (d?(r?'<button class="yx-f5" data-live="select"'+(inactive?' disabled':'')+'>回到联动 · 编辑 '+r.old.id+'</button>':''):
    (r?'<div class="yx-pair"><button data-live="select"'+(inactive?' disabled':'')+'>定位到工作台</button>'+
     '<button data-live="route"'+(inactive?' disabled':'')+'>编辑 '+r.old.id+'</button></div>':''))+
    (r&&e.canTest?'<button class="yx-f5" data-live="f5"'+(inactive?' disabled':'')+'>Ventsim · F5 复测与回件</button>':'')+
    index+(warning?'<div class="yx-alert">'+warning+'</div>':'')+delta+
    (t?.geometry.length?'<details><summary>相对上次显示的改动</summary>'+
      t.geometry.map(id=>goto(id,axisName(meta(id)),fixed(meta(id).length,2)+' m')).join('')+'</details>':'')+
    (joint?'<p>地表、采场、道路和管线保留教学位置。'+(p.air?'风网之外的井巷按原线显示。风流箭头见风流视图。':'')+'</p>':'')+
    '</section>';
}
function liveStamp(){
  const p=projected;
  if(!p?.entry?.revision)return;
  if(p.entries.has(st.id))p.lastAxis=st.id;
  if(p.entry.draft)Object.assign(anchor.dataset,{draftSeq:String(p.entry.draft.seq),draftPin:p.entry.draft.hash});
  Object.assign(anchor.dataset,{follow:p.follow?'yes':'no',edition:String(p.entry.no),
    watcher:p.watch,newer:String(p.newer),liveView:st.mode,selection:st.id||'',
    saveHash:p.entry.editor?.hash||'',saveCount:String(p.entry.editor?.received??0),
    qSource:p.source,saveRef:String(p.entry.editor?.reference??0),heat:p.heat?'yes':'no',
    version:p.entry.revision,modelState:p.issue?'blocked':p.waiting?'waiting':p.follow?'current':'held',
    joint:st.mode==='joint'?'yes':'no',ties:String(p.ties.warnings.length),unmatched:String(p.ties.gap.length),
    lastGeometry:String(p.transition?.geometry.length||0),lastReadings:String(p.transition?.q||0)});
}
function liveNotice(p,issue='',watch=p.watch,newer=0){
  if(projected!==p||p.issue===issue&&!p.waiting&&p.watch===watch&&p.newer===newer)return;
  const y=$('side').scrollTop;
  p.issue=issue;p.waiting=false;p.watch=watch;p.newer=newer;
  showSide();$('side').scrollTop=y;
}
function pulseDraft(next){
  const p=projected;
  if(!embedded?.active()||!p?.entry?.draft)return;
  if(!next)return liveNotice(p,'草稿未通过复核，保留上次显示。');
  const status=MineLive.inspectDraft(p.entry,next);
  if(status.issue)return liveNotice(p,status.issue);
  if(status.same)return liveNotice(p);
  if(!p.follow)return status.readings?
    liveNotice(p,'视图已锁定，存档已更新。点「恢复跟随」查看。'):
    liveNotice(p,'','off',next.draft.seq);
  try{
    if(!projectCase('session',next,true))return liveNotice(p,'草稿几何未通过复核。');
  }catch{return liveNotice(p,'草稿更新未通过检查，保留先前显示。');}
}
function pulse(s){
  if(projected?.entry?.draft)return;
  const p=projected;
  if(!embedded?.active()||!p?.entry?.revision)return;
  if(!s)return liveNotice(p,'连接中断，保留上次显示。');
  const state=MineLive.inspect(p.entry,s);
  const watch=s.session===p.entry.session&&s.source_sha256===p.entry.source?MineLive.watcher(s):p.watch;
  if(state.issue)return liveNotice(p,state.issue,watch);
  if(state.same)return liveNotice(p,'',watch);
  if(!p.follow)return liveNotice(p,'',watch,s.no);
  try{
    const n=p.entries.get(st.id)?.id??p.entries.get(p.lastAxis)?.id??Number(p.entry.id.slice(1));
    const next=MineLive.entry(s,n,true);
    if(!projectCase('session',next,true))return liveNotice(p,'新版本几何核对未通过。');
    toast('全矿已跟随至第 '+next.no+' 版。');
  }catch{return liveNotice(p,'新版本未通过检查，保留先前显示。');}
}
function liveMode(joint,exact=null){
  if(!projected?.entry)return;
  const p=projected;
  const mode=exact||(joint?'joint':p.air?'air':'ug');
  if(!Object.hasOwn(modes,mode))return;
  if(mode==='air'&&!p.air){
    toast('实体会话不含风量。请从通风会话打开全矿跟随。');return;
  }
  st.mode=mode;resetPath();
  st.level=0;st.clip=st.ghost=st.solo=st.spin=st.reverse=st.frame=false;
  st.split=mode==='joint';st.alpha=mode==='road'?.82:1;
  setObject(['joint','ug','air'].includes(mode)?p.lastAxis:null);
  st.filter=selectionDefaults(st.mode);st.right=true;
  if(st.id)st.filter.add(meta(st.id).group);
  if(small())st.left=false;
  clearGroup(flows);
  setAngle('iso');updateAll();fit();
}
function navigate(mode){
  if(projected?.entry)liveMode(false,mode);else enter(mode);
}
function liveAction(action){
  const p=projected;
  if(!p?.entry?.revision||!embedded?.back)return;
  if(p.entry.draft&&!['context','toggle','select'].includes(action))return;
  if(action==='watch'&&embedded.watch){
    if(p.watch==='elsewhere'||p.watch!=='here'&&(p.issue||p.newer||p.waiting))return;
    embedded.watch(p.entry,p.watch).catch(e=>toast(e.message||'请在工作台核对监听状态。'));
    return;
  }
  if(action==='toggle'){
    p.follow=!p.follow;
    const y=$('side').scrollTop;
    if(p.follow){p.issue='';p.newer=0;p.waiting=true;}
    else p.waiting=false;
    showSide();$('side').scrollTop=y;return;
  }
  if(action==='context'){liveMode(st.mode!=='joint');return;}
  const pick=p.entries.get(st.id);
  if(!pick||p.issue||p.waiting||p.newer||!['select','route','f5'].includes(action))return;
  if(p.entry.draft){
    try{window.MiningDraftReturn(p.entry,pick.id);}catch(e){toast(e.message);}
    return;
  }
  if(p.sending)return;
  p.sending=true;
  const valid=()=>projected===p&&pick===p.entries.get(st.id)&&!p.issue&&!p.waiting&&!p.newer;
  embedded.back(p.entry,pick.id,action==='f5'?'f5':action==='route',valid).catch(e=>{
    if(valid())toast(e.message||'请先返回工作台核对当前版。');
  }).finally(()=>{p.sending=false;});
}
function studySide(){
  const p=projected,air=p.air,entry=p.entry;
  const r=p.entries.get(st.id);
  const title=studyName()+(air?' · 风网':' · 实体井巷')+(r?'　'+r.old.id:'');
  const caption=air?'196 条实体风路，另有 3 条虚拟边界参与计算。':'238 条轴线。采场、井口、硐室和管线保留教学位置。';
  const hasRead=air&&p.saved&&p.independent;
  let h='<div class="cap"><strong class="eyebrow">'+title+'</strong><button data-study="close" aria-label="退出工况对照">'+ico('x')+'</button></div>';
  if(!entry)h+=caseControl();
  else h+=liveCard(p,r);
  if(entry&&st.id&&!r&&meta(st.id)){
    const fixedPart=meta(st.id);
    h+=block('教学原图 · '+fixedPart.id,'<p>'+fixedPart.name+' 保留原位置，未随本版改动。</p>'+
       jump('data-op="go"','定位到此处',fixedPart.id));
    if(!fixedPart.axis)h+=detail(fixedPart);
  }else if(entry&&!st.id&&['pad','road','geo','aux'].includes(st.mode)){
    h+='<p>静态教学参照。原有位置和属性保留，井巷仍按当前会话更新。</p>'+overview();
  }
  if(r){
    h+='<h2>'+r.old.name+'</h2>'+hitControls();
    const before=r.old;
    const compare=(a,b)=>fixed(a,2)+(a!==b?' → '+fixed(b,2):'');
    const oldLength=before.length;
    const horizontal=Math.hypot(r.b[0]-r.a[0],r.b[1]-r.a[1]);
    const grade=horizontal>1e-7?sign((r.b[2]-r.a[2])*100/horizontal)+'%':'竖直';
    h+=block('教学原线与本版几何',row('轴长 / m',compare(oldLength,r.length))+
      row('平距 / m',fixed(horizontal,2))+row('沿轴纵坡',grade)+
      row('宽度 / m',compare(before.width,r.width))+row('高度 / m',compare(before.height,r.height))+
      row('断面积 / m²',fixed(r.width*r.height,2))+row('原轴方向',r.from+' → '+r.to));
    if(air){
      const q=liveQ(r),delta=airDelta(r);
      if(r.control){
        const c=r.control;
        const escapeText=s=>String(s).replace(/[&<>"']/g,t=>'&#'+t.charCodeAt(0)+';');
        h+=block('通风设施 · '+escapeText(c.label),
          row('从设计起点 '+r.from+' 起',fixed(c.position*100,2)+'% · '+fixed(r.length*c.position,2)+' m')+
          (c.state==='sealed'?row('约束','零通流'):
          row('附加风阻 / N·s²/m⁸',String(Number(c.resistance_ns2_m8)))+
          row('附加压降绝对值 / Pa',fixed(c.resistance_ns2_m8*q*q,5)))+
          '<p>依据　'+escapeText(c.basis)+'</p>');
      }
      h+=block(sourceName(),row('流向',q===0?'零风量':q<0?r.to+' → '+r.from:r.from+' → '+r.to)+
        row('沿轴风量 / m³/s',fixed(q,7))+row('断面平均风速 / m/s',fixed(Math.abs(q)/(r.width*r.height),5))+
        (savedReference()?row('参照风量 / m³/s',fixed(r.reference,7)):'')+
        (delta!=null?row(savedReference()?'较参照 |Q| 变化':'较原线 |Q| 变化',(delta>0?'+':'')+fixed(delta,7)):'')+
        (hasRead?row('存档减试算 / m³/s',(r.saved-r.independent).toExponential(3)):''));
    }
  }
  h+='<div class="opts study-actions">'+(p.edited.length?optB('studyFit','联动区域'):'')+
       optB('studyAll','全网')+(p.edited.length?optB('wire',p.outline?'隐藏原框':'显示原框'):'')+'</div>';
  if(air&&p.code!=='base'&&ref&&st.mode==='air'){
    if(!entry?.editor)h+=heatButton(p);
    if(p.heat)h+=(entry?.editor?'':'<p>'+dot('#ff9970')+' 增大　'+dot('#29c6ff')+' 减小　'+dot('#496877')+
      ' 接近不变</p>')+'<p>'+(savedReference()?'与参照存档比较风量大小，变化不超过 0.0001 m³/s':'与原线比较风量大小，变化小于 0.00001 m³/s')+
      ' 归为接近不变。箭头只表示方向。</p>';
  }
  if(air&&hasRead)h+='<div class="opts study-actions"><button data-origin="native" class="'+(p.source==='native'?'active':'')+'">'+
    (entry?.editor?'VSM 存档':entry?'会话存档':'原生 F5')+'</button><button data-origin="independent" class="'+(p.source==='independent'?'active':'')+'">独立试算</button></div>';
  if(entry?.draft){
    h+=jump('data-op="session"','返回即时联动','草稿')+
      '<p>跟随共享草稿，保留相机、图层和当前位置。锁定只暂停此处显示。风量以当前草稿标注的来源为准，未自动执行 F5。</p>';
  }else if(entry){
    h+=jump('data-study="overlay"','返回单段对照',r?.old.id||entry.id)+jump('data-op="session"','返回当前会话','工作台');
    h+='<p>跟随仅接收同一会话已核对的发布版本。锁定只固定当前显示，保存监听单独控制。存档读数不能单独证明本次执行过 F5。</p>';
  }else{
    const peak=p.code==='base'?ref.max_abs_delta:M.experiments[p.code].proof.max_diff;
    h+=block('中文 Ventsim · 199 条风路',row('存档与试算最大差',peak.toExponential(3)+' m³/s')+
      '<p>载入 11 次，F5 和重开均为 4 次迭代。读数按原轴向带符号显示。</p>');
  }
  if(p.edited.length){
    h+=block('改变几何的井巷 · '+p.edited.length+' 段',
      p.edited.map(id=>goto(id,axisName(meta(id)),fixed(meta(id).length,2)+' m')).join('')+
      (p.outline?'<p>'+dot('#ffbe72')+' 原线轮廓，实色为本版井巷。</p>':''));
  }
  if(air&&ref&&p.code!=='base'){
    const biggest=Array.from(p.entries.values()).filter(z=>changeVisible(airDelta(z)))
      .sort((a,b)=>Math.abs(airDelta(b))-Math.abs(airDelta(a))).slice(0,5);
    if(biggest.length)h+=block((savedReference()?'较参照':'较原线')+'变化较大的实体段 · Δ|Q| / m³/s',
      biggest.map(z=>goto(z.old.id,z.old.id,(airDelta(z)>0?'+':'')+fixed(airDelta(z),6))).join(''));
  }
  if(r)h+=block('节点 · 东 / 北 / 高（m）',
    row(r.from,r.a.map(v=>fixed(v,3)).join(' / '))+row(r.to,r.b.map(v=>fixed(v,3)).join(' / '))+
    row('摩擦系数 / kg·m⁻³',fixed(r.k,5))+
    Array.from(p.entries.values()).filter(z=>z.id!==r.id&&z.old.nodes.some(n=>r.old.nodes.includes(n)))
      .map(z=>goto(z.old.id,axisName(z.old),fixed(z.length,1)+' m')).join(''));
  return h+'<p>'+caption+' 虚构教学数据，仅作方案比对。</p>'+jump('data-study="close"','回到教学原图','结束对照');
}
function studyClick(d){
  if(d.live){liveAction(d.live);return true;}
  if(d.study==='session'){if(comparison?.rows)projectCase('session',comparison);return true;}
  if(airCases.includes(d.study)){projectCase(d.study);return true;}
  if(!projected)return false;
  if(d.study==='close'){
    if(projected.entry?.draft){embedded.close();return true;}
    const m=st.mode,id=st.id;
    enter(m);if(id)select(id,true);return true;
  }
  if(d.study==='overlay'&&projected.entry){
    const payload=MineLive.single(projected.entry,projected.entries.get(st.id));
    discardProjection();embedded.compare(payload);return true;
  }
  if(d.op==='wire'){projected.outline=!projected.outline;updateAll();return true;}
  if(d.op==='heat'){
    projected.heat=!projected.heat;
    projected.heatFor=projected.heat?heatBasis(projected.entry,projected.source):'';
    updateAll();return true;
  }
  if(d.op==='studyFit'){studyFit();return true;}
  if(d.op==='studyAll'){
    st.level=0;st.clip=st.ghost=st.solo=false;st.filter=selectionDefaults(st.mode);updateAll();fit();return true;
  }
  if(d.origin){
    if(d.origin==='native'?projected.saved:projected.independent){
      if(projected.entry?.draft&&projected.source!==d.origin){projected.heat=false;projected.heatFor='';}
      projected.source=d.origin;projected.preferred=d.origin;clearGroup(flows);updateAll();
    }
    return true;
  }
  return false;
}
const overlay=[];
function selectedReference(){
  return comparison&&comparison.id===st.id&&get(st.id)?.visible?comparison:null;
}
function workingAxis(clip){
  clearGroup(overlay);
  const c=selectedReference();
  if(!c||!c.moved)return;
  const m=meta(c.id);
  const put=(a,b,color,r,order)=>{
    const x=splitPoint(a,true),y=splitPoint(b,true);
    if(x.distanceTo(y)<.001)return;
    const mat=highlightMaterial(color,.96);
    mat.depthWrite=false;mat.depthTest=false;mat.clippingPlanes=clip;
    const line=tube(x,y,r,mat,overlay);line.renderOrder=order;
  };
  put(m.a,m.b,0xffbb67,.78,30);
  put(c.a,c.b,0x5ce9fb,.44,31);
  put(m.a,c.a,0xffecba,.19,29);
  put(m.b,c.b,0xffecba,.19,29);
}
function guides(){
  clearGroup(conn);
  if(!st.split||st.solo||st.clip||!st.filter.has('collar'))return;
  for(const id of ['M0','A0','F0','PORT']){
    const a=M.nodes[id],base=splitPoint(projected?.nodes.get(id)??a,true),top=splitPoint(a,false),color={M0:'#ffcb63',A0:'#77bfff',F0:'#ff8588',PORT:'#edb565'}[id];
    for(let i=0;i<16;i++)tube(base.clone().lerp(top,(i+.2)/16),base.clone().lerp(top,(i+.76)/16),1.3,highlightMaterial(color,.72),conn);
  }
}
function prepareFlows(){
  if(flows.length)return;
  for(const base of axis){
    const m=meta(base.id);
    if(m.q==null||Math.abs(qval(m))<=1e-7)continue;
    const rev=qval(m)<0,a=xyz(rev?m.b:m.a),b=xyz(rev?m.a:m.b);
    const arrow=new T.Mesh(new T.ConeGeometry(4.3,13,6),highlightMaterial(rev?0xffde77:0xdbfffc));
    arrow.quaternion.setFromUnitVectors(dirUp,b.clone().sub(a).normalize());
    arrow.userData={a,b,id:m.id,len:a.distanceTo(b)};scene.add(arrow);flows.push(arrow);
  }
}
function refreshMeshes() {
  const isAir=st.mode==='air',clipA=st.clip?[plane(false)]:[],clipB=st.clip?[plane(true)]:[];
  if(isAir)prepareFlows();
  const pathIds=st.path?.ids;
  const targeted=st.solo&&st.id;
  for(const mesh of meshes){
    const m=mesh.userData,k=m.group,mat=mesh.material,selected=m.id===st.id;
    let on=st.filter.has(k)&&(!st.level||st.level===m.level||(!m.level&&k==='body'));
    if(isAir && m.q==null)on=false;
    if(targeted)on=selected;
    const local=cad?.get(m.id)||{};
    if(cad?.isolated())on=!cad.hidden(m.id)&&(!isAir||m.q!=null);
    if(cad?.hidden(m.id))on=false;
    mesh.visible=on;
    if(!on)continue;
    const ug=isUG(m);
    mesh.scale.y=ug?zStretch():1;
    mesh.position.y=ug?200*(1-zStretch())-gap():0;
    mat.clippingPlanes=ug?clipB:clipA;
    mat.emissive.set(selected?0x7e5618:0x000000);
    mat.color.set(0xffffff);mat.vertexColors=true;
    if(isAir){
      const col=qval(m)<0?0xffab45:({'fan':0xff6967,'return':0xff8070,'upper':0xe0a175,'raise':0x82cd83,'access':0x3bbda9,'cage':0x4bb8ff,'intake':0x26d3df,'ramp':0x47b6e0})[m.kind];
      mat.color.set(projected?.heat?heatColour(projected.entries.get(m.id)):col);mat.vertexColors=false;
      if(projected?.heat)mat.emissive.set(0);
    }
    if(projected?.entries.get(m.id)?.changed&&!(isAir&&projected.heat)){
      mat.color.set(0x45d8d0);mat.vertexColors=false;
    }
    let a=k==='body'?.16:k==='stope'&&st.mode!=='geo'?.46:1;
    if(k==='terrain'||k==='green')a*=st.alpha;
    if(k==='pad'&&st.mode==='joint')a*=Math.max(.23,st.alpha);
    if(st.mode==='aux'&&!AUX.includes(k))a=.16;
    if(st.mode==='road'&&k!=='road')a=Math.min(a,.38);
    if(pathIds&&!pathIds.has(m.id)&&st.path.kind==='ug')a=Math.min(a,.16);
    if(st.ghost&&!selected)a=Math.min(a,.13);
    if(selected)a=k==='body'?.35:1;
    // Airflow heatmaps and change markers retain their engineering meanings.
    const signed=isAir&&projected?.heat||projected?.entries.get(m.id)?.changed;
    if(local.color&&!signed){
      mat.color.set(local.color);mat.vertexColors=false;mat.emissive.set(0);
    }
    if(local.opacity!==undefined)a=local.opacity/100;
    mat.wireframe=!!local.wire;
    const trans=a<.999;
    mat.opacity=a;mat.transparent=trans;mat.depthWrite=!trans;
    mat.forceSinglePass=trans;mesh.renderOrder=k==='body'?3:trans?1:0;
    mat.needsUpdate=true;
  }
  for(const f of flows){
    const ms=get(f.userData.id);
    f.visible=isAir&&ms.visible&&(!st.solo||ms.userData.id===st.id);
    f.material.clippingPlanes=clipB;
  }
  guides();
  if(projected){
    for(const {outline,object} of projected.rebuilt){
      outline.visible=projected.outline&&object.visible;
      outline.position.copy(object.position);outline.scale.copy(object.scale);
      outline.material.clippingPlanes=clipB;
    }
    anchor.dataset.readings=projected.air?projected.source:'geometry';
    anchor.dataset.comparisonMode=projected.heat?'delta':'normal';
  }
  workingAxis(clipB);
  for(const t of trail)t.material.clippingPlanes=st.path?.kind==='ug'?clipB:clipA;
  const n=meshes.filter(a=>a.visible).length;
  $('status').textContent=n+' / '+items.length+' 对象　'+(st.solo?'单独显示':st.level?'+'+st.level+' 中段':modes[st.mode][0]);
  $('displayNote').textContent=st.split?'井上下展开 · 虚线对应井口':st.mode==='air'?sourceName()+' · 箭头表示流向':'原比例 · 局部坐标';
  if(projected){
    $('displayNote').textContent=studyName()+(projected.air?' · '+sourceName():' · 实体')+(projected.heat?' · Δ|Q|':'');
    const draft=projected.entry?.draft;
    $('status').textContent=studyName()+(draft?' · 本版影响 '+draft.affected+' 段':'')+
      ' · 相对教学原线 '+projected.edited.length+' 段几何变化';
  }
}
function rollView(value,drag=false){
  st.roll=window.MineView.normalTurn(value);
  if(st.spin){st.spin=false;syncTools();}
  if(drag)st.autoFrame=false;
  if(st.autoFrame)fit(null,st.frameMargin);else updateCam();
}
const turnBar=window.MineView?.mountTurn?.(root.querySelector('.orient'),'cloud',()=>st.roll,rollView);
function forward(){
  return V(Math.cos(st.el)*Math.sin(st.az),Math.sin(st.el),Math.cos(st.el)*Math.cos(st.az));
}
function basis(){
  const forwardV=forward(),right=V(Math.cos(st.az),0,-Math.sin(st.az));
  const up=V().crossVectors(forwardV,right).normalize(),a=deg(st.roll);
  const c=Math.cos(a),s=Math.sin(a);
  return [right.clone().multiplyScalar(c).addScaledVector(up,s),
     up.clone().multiplyScalar(c).addScaledVector(right,-s),forwardV];
}
function bounds(m){
  let out=[];
  const [a,b]=m.bounds;
  for(const x of [a[0],b[0]])for(const y of [a[1],b[1]])for(const z of [a[2],b[2]])out.push(splitPoint([x,y,z],isUG(m)));
  return out;
}
function edges(){
  const vw=st.width,vh=st.height;
  let l=small()?10:st.left?$('layercard').offsetWidth+28:18,r=small()?10:st.right?$('side').offsetWidth+28:18;
  if(l+r>vw*.6){l=15;r=15;}
  const t=small()?55:67,b=compactCard()?$('side').offsetHeight+74:small()?70:78;
  return {l,r,t,b,w:Math.max(100,vw-l-r),h:Math.max(60,vh-t-b)};
}
function fit(group=null,margin=1.08){
  const [u,v,w]=basis(),vp=edges();
  let pts=[];
  if(group&&group.length)pts=group.flatMap(bounds);
  else if(st.mode==='pad'&&!st.solo){
    pts=items.filter(m=>m.id==='PAD-1'||m.foot&&m.p[1]<-50&&m.id!=='D06').flatMap(bounds);
  }else{
    const visible=meshes.filter(e=>e.visible&&e.material.opacity>.005);
    for(const obj of visible){
      const m=obj.userData;
      if(st.mode==='road'&&m.group!=='road')continue;
      if(st.mode==='aux'&&!AUX.includes(m.group))continue;
      pts.push(...bounds(m));
    }
    if(!pts.length)pts=visible.flatMap(o=>bounds(o.userData));
  }
  const work=selectedReference();
  if(work?.moved)pts.push(splitPoint(work.a,true),splitPoint(work.b,true));
  if(!pts.length)return;
  const span=dir=>{const ar=pts.map(p=>p.dot(dir)),lo=Math.min(...ar),hi=Math.max(...ar);return [(lo+hi)/2,hi-lo];};
  const [cx,dx]=span(u),[cy,dy]=span(v),[cz]=span(w);
  st.origin.copy(u).multiplyScalar(cx).addScaledVector(v,cy).addScaledVector(w,cz);
  st.span=clamp(Math.max(55,dx*st.width/vp.w,dy*st.width/vp.h)*margin,18,12000);
  st.frame=!!group;st.autoFrame=!group;st.frameMargin=margin;
  updateCam();
}
function updateCam(){
  const [u,v,w]=basis(),vp=edges(),q=st.span/st.width,h=st.height*q;
  st.focus.copy(st.origin).addScaledVector(u,(vp.r-vp.l)*q*.5).addScaledVector(v,(vp.t-vp.b)*q*.5);
  cam.left=-st.span/2;cam.right=st.span/2;cam.top=h/2;cam.bottom=-h/2;
  cam.position.copy(st.focus).addScaledVector(w,10000);cam.up.copy(v);cam.lookAt(st.focus);
  cam.updateProjectionMatrix();cam.updateMatrixWorld();
  const target=q*(small()?48:82),mag=10**Math.floor(Math.log10(target)),m=[1,2,5,10].map(k=>mag*k).filter(k=>k<=target).at(-1)||1;
  $('scale').style.width=(m/q)+'px';$('ruler').querySelector('small').textContent=m>=1000?m/1000+' km':+m.toFixed(3)+' m';
  turnBar?.update();
  const ang=st.az*180/PI+st.roll;
  $('compass').innerHTML='<circle r="25" stroke="#426378" fill="#0a2130" fill-opacity=".6"/><g transform="rotate('+ang+')"><path d="M0-21 6 8 0 3-6 8Z" fill="#63e2cc"/><path d="M0 3 6 8 0 19-6 8Z" fill="#aac9d8"/><text x="0" y="-28" fill="#ade8ed" text-anchor="middle" font-size="11" font-weight="bold" transform="rotate('+(-ang)+' 0 -32)">N</text></g>';
  all('[data-angle]').forEach(b=>b.classList.toggle('active',b.dataset.angle===st.angle));
  redraw();
}
function setAngle(k){
  const iso={joint:[22,14],ug:[24,22],air:[24,22],geo:[16,11],aux:[25,19],pad:[-21,33],road:[15,52]}[st.mode];
  const [a,e]=({iso,plan:[0,90],front:[0,0],side:[90,0]})[k];
  st.az=deg(a);st.el=deg(e);st.roll=0;st.angle=k;turnBar?.update(true);
}
function zoom(ratio,x=null,y=null) {
  st.autoFrame=false;
  const vp=edges(),old=st.span;
  st.span=clamp(old*ratio,13,13000);
  if(x!=null){
    const [u,v]=basis(),delta=(old-st.span)/st.width;
    st.origin.addScaledVector(u,(x-vp.l-vp.w/2)*delta).addScaledVector(v,-(y-vp.t-vp.h/2)*delta);
  }
  updateCam();
}
function pan(x,y){
  st.autoFrame=false;
  const [u,v]=basis(),ratio=st.span/st.width;
  st.origin.addScaledVector(u,-x*ratio).addScaledVector(v,y*ratio);updateCam();
}
function sizes(){
  const old=small(),vw=$('view').clientWidth,vh=$('view').clientHeight;
  if(vw<1||vh<1)return;
  st.width=vw;st.height=vh;turnBar?.size(vw);gpu.setSize(vw,vh,false);
  if(old!==small()&&small()){st.left=false;st.right=false;}
  panels();
  if(st.frame&&st.id)fit([meta(st.id)],1.4);else fit();
}
function compactCard(){
  return !!((embedded?.edit||projected)&&small()&&st.height>=342&&st.right&&meta(st.id)?.axis);
}
function panels(){
  $('view').toggleAttribute('data-compact',compactCard());
  $('side').hidden=!st.right;$('layercard').hidden=!st.left;
  press('layers',st.left,'expanded');press('props',st.right,'expanded');
}
function syncTools(){
  press('tags',st.labels);press('spin',st.spin);press('slice',st.clip);press('explode',st.split);
  $('cut').hidden=!st.clip;$('explode').disabled=st.mode!=='joint';
  $('explode').lastChild.textContent=st.split?'展开':'原比';
  $('explode').title=st.split?'切换为原始比例与坐标':'拉开井下与地表层，显示井口对应关系';
  all('[data-mode]',$('modes')).forEach(e=>e.classList.toggle('active',e.dataset.mode===st.mode));
  panels();
}
function tags(){
  labels.length=0;$('labels').replaceChildren();
  function add(id,txt,p=null,tail=14,color=null){
    const ob=get(id);if(!ob||!ob.visible||labels.some(t=>t.id===id))return;
    const m=ob.userData;
    if(!p&&m.profile)p=m.profile[Math.floor(m.profile.length*.55)].slice(1,4);
    if(!p&&m.axis)p=m.a.map((x,i)=>(x+m.b[i])*.5);
    if(!p&&m.path)p=m.path[Math.floor((m.path.length-1)*.5)];
    if(!p){
      const [a,b]=m.bounds;
      p=m.p?m.p.slice():a.map((x,i)=>(x+b[i])/2);
      p[2]=b[2];
    }
    const el=document.createElement('button');el.className='tag'+(st.id===id?' hi':'');
    el.style.setProperty('--t',color||m.color);el.style.setProperty('--tail',tail+'px');
    el.textContent=txt||m.name;el.title=m.name+' · '+id;el.onclick=()=>select(id);
    $('labels').appendChild(el);
    labels.push({id,tail,el,p:splitPoint(p,isUG(m)),width:el.offsetWidth,height:el.offsetHeight,ug:isUG(m)});
  }
  if(projected?.air&&['air','joint','ug'].includes(st.mode)){
    const items=[...projected.entries].filter(([,r])=>r.control);
    items.sort(([a],[b])=>Number(b===st.id)-Number(a===st.id));
    for(const [id,r] of items){
      const c=r.control,at=r.a.map((x,i)=>x+(r.b[i]-x)*c.position);
      add(id,id+' '+c.label,at,12,c.color);
    }
  }
  if(st.id){
    const m=meta(st.id);
    let at=m.profile?m.profile[Math.floor((m.profile.length-1)*.54)].slice(1,4):
      m.path?m.path[Math.floor(m.path.length/2)]:m.axis?m.a.map((x,i)=>(x+m.b[i])*.5):null;
    add(st.id,m.name,at);
  }
  const z=st.level||760;
  const collarNames=[['KY-M0','主井'],['KY-A0','副井进风'],['KY-F0','回风井'],['KY-PORT','斜坡道口']];
  if(st.mode==='joint'||st.mode==='pad'){
    const tags=st.mode==='joint'?[['A01','主井井架'],['D02','回风井场地'],['A02','副井'],['A08','斜坡道口'],['B02','选矿厂'],['C01','生产调度楼'],['R02','风井联络路'],['R01','进矿公路']]:
      [['A01','主井井架'],['A02','副井'],['B02','磨矿与浮选'],['A08','斜坡道口'],['B03','精矿装车'],['C01','调度楼'],['C02','机修车间'],['B04','充填制备站'],['B07','浓密池'],['C06','配电场'],['C07','消防水箱'],['B01','破碎筛分'],['D01','主通风机房'],['D05','回用水池']];
    tags.forEach(([id,title],i)=>add(id,title,null,[32,16,19,12][i%4]));
    if(st.split){add('ST-760-04','采场群');add('V030','螺旋斜坡道');add('CR-1','井下破碎');add('V227','溜井');}
  }else if(st.mode==='road'){
    for(const road of roads)add(road.id,road.id+' '+road.name,road.profile[Math.floor(road.profile.length*.55)].slice(1,4));
  }else if(st.mode==='ug'){
    collarNames.forEach(a=>add(...a));
    if(!st.level){
      levels.forEach((l,i)=>add('ST-'+l+'-05','+'+l+' m',null,7));
      add('V028','螺旋斜坡道');add('CR-1','井下破碎');add('WT2','主副水仓');add('PL760','中段车场');
    }else{
      for(let i=1;i<=5;i++)add('ST-'+z+'-0'+i,i+' 号采场');
      ['PL','DB','SR','PM','OD'].forEach(k=>add(k+z,meta(k+z).name.slice(5)));
      add('V'+String(2+(920-z)/8).padStart(3,'0'),'斜坡道');
    }
  }else if(st.mode==='air'){
    for(const id of ['V052','V053','V001','V117','V175','V125','V168','V088','V146','V110','V111']){
      add(id,(id==='V052'?'副井 ':id==='V053'?'回风井 ':id==='V001'?'斜坡道 ':id+' ')+fixed(qval(meta(id)),2)+' m³/s');
    }
  }else if(st.mode==='geo'){
    for(const l of [z,...levels.filter(k=>k!==z)])for(let i=1;i<=5;i++){
      let id='ST-'+l+'-0'+i;add(id,'+'+l+' / '+i+' · '+meta(id).state,null,8);
    }
  }else{
    for(const id of ['DR-M','PW-M','CF-M','FL-M','FL-'+z,'CF-'+z,'DR-'+z,'PW-'+z,'WT2','WP-1','DB'+z,'PM'+z])add(id);
  }
}
function project(p){
  const u=p.clone().project(cam);
  return [(u.x+1)*st.width/2,(1-u.y)*st.height/2];
}
function updateTags(){
  $('labels').hidden=!st.labels;
  if(!st.labels)return;
  const e=edges(),used=[];
  const a=st.clip?plane(false):null,b=st.clip?plane(true):null;
  for(const t of labels){
    const [cx,cy]=project(t.p),w=t.width,h=t.height;
    const x=Math.round(cx-w/2),y=Math.round(cy-t.tail-h);
    let ok=x>e.l-4&&y>e.t&&x+w<st.width-e.r+4&&cy<st.height-e.b+24;
    if(st.clip&&(t.ug?b:a).distanceToPoint(t.p)<0)ok=false;
    if(ok&&used.some(([i,j,k,l])=>x<i+k+5&&x+w>i-5&&y<j+l+7&&y+h>j-5))ok=false;
    if(ok){used.push([x,y,w,h]);t.el.style.left=x+'px';t.el.style.top=y+'px';}
    t.el.hidden=!ok;
  }
}
let dirty=false,queued=false,stamp=0,phase=0;
function redraw(){
  dirty=true;
  if(!queued){queued=true;requestAnimationFrame(paint);}
}
function paint(time){
  queued=false;
  if(document.hidden||(embedded&&!embedded.active()))return;
  const runFlow=st.mode==='air'&&st.flow,animate=st.playing||st.spin||runFlow;
  const dt=Math.min(.1,(time-stamp)/1000);
  if(animate&&!dirty&&time-stamp<33){queued=true;requestAnimationFrame(paint);return;}
  stamp=time;
  if(runFlow)phase+=dt*.28;
  if(st.spin){st.az+=dt*.14;st.angle='';updateCam();}
  if(st.playing&&st.path){
    st.progress=Math.min(1,st.progress+dt/(st.path.kind==='road'?21:27));
    if(st.progress>=1){st.playing=false;playerIcon();}
    locate();
  }
  if(st.mode==='air'){
    for(const ar of flows)if(ar.visible){
      const {a,b,len,id}=ar.userData;ar.position.lerpVectors(a,b,.12+.76*((phase+meta(id).axis*.612)%1));
      ar.scale.setScalar(Math.min(len/19,clamp(st.span/st.width*.9,1.22,3.3)));
    }
  }
  if(marker.visible)marker.scale.setScalar(clamp(st.span/st.width*6,1,30));
  updateTags();gpu.render(scene,cam);dirty=false;
  if(!anchor.dataset.drawn&&gpu.info.render.triangles>0)anchor.dataset.drawn='true';
  if(animate&&!queued){queued=true;requestAnimationFrame(paint);}
}
document.addEventListener('visibilitychange',()=>{stamp=performance.now();redraw();});
const marker=new T.Mesh(new T.SphereGeometry(1,16,12),highlightMaterial(0xf8ffb0));
marker.material.depthTest=false;marker.material.transparent=true;marker.renderOrder=9;marker.visible=false;scene.add(marker);
function selectionDefaults(mode){
  return new Set(({joint:[...UG,...SUR],ug:UG,air:Array.from(AIR),geo:['body','raise','access','stope','shaft','return','drift'],
    aux:[...AUX,'shaft','chamber','ore','service'],pad:SUR,road:['terrain','road','pad','tower','building','utility','process']})[mode]);
}
function layerTree(){
  const air=st.mode==='air',ground=['pad','road'].includes(st.mode);
  let blocks=ground?[['地表与工业广场',SUR,true]]:
   air?[['风路类型',[...AIR],true]]:
   st.mode==='joint'?[['井下工程',UG,true],['地表与交通',SUR,false],['矿体与管线',['body',...AUX],false]]:
   st.mode==='aux'?[['管线系统',AUX,true],['井下工程',UG,false]]:[['生产系统',[...UG,'body'],true],['辅助管线',AUX,false]];
  $('layertree').innerHTML=blocks.map(([title,keys,show])=>{
    const rows=keys.map(k=>{
      const sub=items.filter(m=>m.group===k&&(!air||m.q!=null));
      return '<label class="check"><input type="checkbox" data-group="'+k+'" '+(st.filter.has(k)?'checked':'')+'>'+dot(sub[0].color)+'<span>'+groups[k]+'</span><em>'+sub.length+'</em></label>';
    }).join('');
    return '<details'+(show?' open':'')+'><summary>'+title+'<small>'+keys.length+' 类</small></summary>'+rows+'</details>';
  }).join('');
  $('levelbox').hidden=ground;
  $('levels').innerHTML=[0,...levels].map(n=>'<button data-z="'+n+'" class="'+(st.level===n?'active':'')+'">'+(n?'+'+n:'全部')+'</button>').join('');
  let key='';
  if(ground||st.mode==='joint')key='<div class="hintrow"><span>地表不透明度</span><output id="alpha">'+Math.round(100*st.alpha)+'%</output></div><input id="fader" aria-label="地表不透明度" type="range" min="0" max="100" value="'+Math.round(st.alpha*100)+'">';
  else if(st.mode==='geo'||st.mode==='ug')key='<div class="legend">'+Object.entries(M.stope_states).map(([k,c])=>'<span>'+dot(c)+k+'</span>').join('')+'</div>';
  else if(air)key='<label class="check"><input type="checkbox" id="anim" '+(st.flow?'checked':'')+'>风向动态演示</label><p>浅色箭头顺轴，黄色箭头逆轴。箭头移动仅示方向。</p>';
  else key='<p>管线按系统着色，井筒和硐室以半透明轮廓对照。</p>';
  if(air&&ref&&!projected)key='<div class="cap"><b>风量来源</b></div><div class="opts" style="margin:4px 0 10px"><button style="padding:5px" data-origin="native" class="'+(st.source==='native'?'active':'')+'">原生 F5</button><button style="padding:5px" data-origin="independent" class="'+(st.source==='independent'?'active':'')+'">独立计算</button></div>'+key;
  $('keyline').innerHTML=key;
  if($('fader'))$('fader').oninput=e=>{
    st.alpha=e.target.value/100;$('alpha').textContent=e.target.value+'%';refreshMeshes();redraw();
  };
  if($('anim'))$('anim').onchange=e=>{st.flow=e.target.checked;redraw();};
}
const block=(title,html)=>'<div class="block">'+(title?'<h3>'+title+'</h3>':'')+html+'</div>';
const row=(k,v)=>'<div class="row"><span>'+k+'</span><b>'+v+'</b></div>';
const stats=arr=>'<div class="stats">'+arr.map(([v,n,u])=>'<div class="stat"><b>'+v+(u?'<small>'+u+'</small>':'')+'</b>'+n+'</div>').join('')+'</div>';
const jump=(attr,text,side='',col=null)=>'<button class="jump" '+attr+'><span>'+(col?dot(col):'')+text+'</span><em>'+side+' ›</em></button>';
const info=(t,n,p='')=>'<div class="eyebrow">'+t+'</div><h2>'+n+'</h2>'+(p?'<p>'+p+'</p>':'');
const goto=(id,txt='',side='')=>jump('data-find="'+id+'"',txt||meta(id).name,side||id,meta(id).color);
const moveto=(id,txt,n)=>jump('data-mode="'+id+'"',txt,n);
const playto=(id,txt)=>jump('data-track="'+id+'"',txt,'演示');
const optB=(k,t)=>'<button data-op="'+k+'">'+t+'</button>';
const hitControls=()=>'<div class="opts">'+optB('go',ico('target')+'定位')+optB('solo',st.solo?'全部':'独显')+optB('back','返回')+'</div>';
function profile(m){
  const p=m.profile,zs=p.map(q=>q[3]),lo=Math.floor(Math.min(...zs)-.5),hi=Math.ceil(Math.max(...zs)+.5);
  const path=p.map(([s,x,y,z])=>fixed(8+186*s/m.length)+','+fixed(93-(z-lo)*62/(hi-lo))).join(' ');
  return '<svg id="profile" aria-label="纵断面，横轴里程，纵轴高程，可点选桩号" viewBox="0 0 202 116"><path d="M8 31h186M8 62h186M8 93h186" stroke="#254556" stroke-dasharray="2 3"/><polygon points="8,93 '+path+' 194,93" fill="#15464c"/><polyline points="'+path+'" fill="none" stroke="#6ceacf" stroke-width="2"/><path d="M0 27v67" id="trackLine" stroke="#ffbd67" stroke-width="1.5"/><text x="8" y="18">'+lo+' – '+hi+' m</text><text x="8" y="108">0</text><text x="194" y="108" text-anchor="end">'+num(m.length,0)+' m</text></svg>';
}
function handoff(m=null,mode=st.mode){
  if(!embedded?.edit)return '';
  const attr=m?' data-axis="'+m.axis+'"':'';
  const phys=jump('data-work-case="yunxiu_physical"'+attr,'实体井巷',m?m.id:'238 段','#5de3bf');
  const air=m&&m.q==null?'':jump('data-work-case="yunxiu_air"'+attr,'通风教学',m?m.id:'199 段','#78caff');
  return block(m?'进入会话并定位':'进入可编辑会话',mode==='air'?air+phys:phys+air);
}
function comparisonCard(m){
  const c=selectedReference();
  if(!c||c.id!==m.id)return '';
  const delta=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
  const label=c.key==='yunxiu_air'?'通风':'实体';
  return block('会话第 '+c.no+' 版 · '+label+'对照',
    row('轴长 / m',num(m.length,2)+' → '+num(c.length,2))+
    row('会话宽 × 高 / m',num(c.width,2)+' × '+num(c.height,2))+
    row('会话摩擦系数',fixed(c.k,5))+
    row('起点移动 / m',num(delta(c.a,m.a),3))+row('终点移动 / m',num(delta(c.b,m.b),3))+
    (Number.isFinite(c.flow)?row(c.saved?'会话存档 / m³/s':'会话试算 / m³/s',fixed(c.flow,6)):'')+
    '<p>'+(c.moved?dot('#ffbb67')+' 原轴　'+dot('#5ce9fb')+' 会话轴。':'两端坐标与原图一致。')+
    '实体、风向箭头及下方参数均保留教学原值。</p>'+
    (c.rows?jump('data-study="session"','查看本版全部井巷',c.key==='yunxiu_air'?'196 段':'238 段'):'')+
    jump('data-op="session"','返回当前会话','继续编辑'));
}
function overview(){
  const mode=st.mode,z=st.level;
  let h=info(...modes[mode].slice(1));
  if(['ug','air','joint'].includes(mode))h+=handoff();
  if(mode==='joint'){
    h+=stats([[M.mine.levels.length,'生产中段','层'],[M.mine.stope_count,'采场','个'],[M.mine.edges,'井巷轴段','条'],[fixed(M.roads.total_m/1000,2),'地面道路','km']]);
    h+=block('从这里开始',moveto('ug','井下开拓','5 中段')+moveto('pad','主副井与选矿厂','工业广场')+moveto('road','进矿与外运','11 条')+moveto('air','查看风向','199 风路'));
    h+=block('空间关系','<p>'+(st.split?'当前为分层展示，虚线对应井口。点「展开」切回原比例。':'地表井口与井筒按原坐标衔接。点「原比」展开井下。')+'</p>');
  }else if(mode==='pad'){
    h+=stats([[items.filter(m=>m.foot).length,'主要设施','项'],[3,'场坪','处'],[num(meta('PAD-1').area/10000,2),'主场坪','ha'],['+1000','主场坪高程','m']]);
    h+=block('生产与公辅',goto('A01','主井提升')+goto('B01','破碎与筛分')+goto('B02','磨矿与浮选')+goto('B07','浓密与回水')+goto('B03','精矿装车')+goto('D01','风机房')+goto('C01','生产调度'));
    h+=block('','<button class="jump" data-op="surface">展开整个地表 '+ico('go')+'</button>');
  }else if(mode==='ug'){
    h+=stats([[z?'+'+z:'5',z?'选定中段':'中段',z?'m':'层'],[M.mine.room_count,'全矿硐室','处'],[num(M.mine.ramp_length_m/1000,2),'斜坡道全长','km'],[num(M.mine.total_axes_m/1000,2),'全网轴线*','km']]);
    h+=block('路线演示',M.routes.map(r=>playto(r.id,r.name)).join(''));
    h+=block('','<p>* 含采场等效通道，不能直接计作掘进工程量。路径仅用于展示几何连通性。</p>');
  }else if(mode==='air'){
    h+=caseControl();
    h+=stats([[fixed(M.boundary,0),'固定风量','m³/s'],[M.mine.shared,'实体风路','条'],[M.mine.shared+3,'含虚拟边界','条'],[axis.filter(m=>m.q<0).length,'逆轴风路','条']]);
    h+=block(sourceName()+' · m³/s',row('副井进风',fixed(qval(meta('V052')),5))+row('斜坡道进风',fixed(qval(meta('V001')),5))+row('风井回风',fixed(qval(meta('V053')),5))+playto('air','沿进回风路径查看'));
    if(ref)h+=block('199 条风路对照',row('最大绝对差',ref.max_abs_delta.toExponential(2)+' m³/s')+'<p>载入 '+ref.automatic_iterations+' 次迭代，实按 F5 和重开均为 '+ref.recalc_iterations+' 次。按原始轴向对齐后比较。</p>');
    h+=block('逆轴风路',axis.filter(m=>m.q<0).map(m=>goto(m.id,m.id+'　'+m.nodes[1]+' → '+m.nodes[0],fixed(qval(m)))).join(''));
    h+=block('','<p>风量为虚构边界下的网络示例。未计生产需风、漏风及风机选型。</p>');
  }else if(mode==='geo'){
    h+=block('采场状态',Object.entries(M.stope_states).map(([k,c])=>row(dot(c)+'　'+k,items.filter(m=>m.state===k&&(!z||m.level===z)).length+' 个')).join(''));
    h+=block('+'+(z||760)+' 中段',items.filter(m=>m.state&&m.level===(z||760)).map(m=>goto(m.id,m.id,m.state)).join(''));
    h+=block('','<p>采场包络不参与储量核算，内侧等效通道用于演示分风。</p>');
  }else if(mode==='aux'){
    h+=block('管线与硐室',['DR-M','PW-M','CF-M','FL-'+(z||760),'PM'+(z||760),'DB'+(z||760),'SR'+(z||760),'WT1'].map(id=>goto(id)).join(''));
  }else{
    h+=stats([[11,'道路','条'],[num(M.roads.total_m/1000,3),'中线平距','km'],[M.roads.samples,'横断面','个'],[M.roads.links.length,'交点','处']]);
    h+=block('选择纵断面',roads.map(m=>jump('data-road="'+m.id+'"',m.id+' '+m.name,fixed(m.length,0)+' m')).join(''));
  }
  return h;
}
function detail(m){
  let h='<div class="cap"><strong class="eyebrow">'+m.id+'　'+groups[m.group]+'</strong><button data-op="back" aria-label="返回概览">'+ico('x')+'</button></div><h2>'+m.name+'</h2>'+hitControls();
  if(m.axis){
    const cmp=comparisonCard(m);
    if(!cmp&&st.mode==='air')h+=caseControl();
    h+=cmp||handoff(m);
    h+=block('轴段参数',row('轴长',num(m.length,2)+' m')+row('模型宽 × 高',m.width+' × '+m.height+' m')+row('装配体','S'+String(m.axis).padStart(4,'0'))+row('方向',m.nodes.join(' → ')));
    if(m.q!=null){
      const q=qval(m);
      h+=block(sourceName()+' · 原始轴向',row('流向','<strong>'+(q<0?[...m.nodes].reverse():m.nodes).join(' → ')+'</strong>')+row('沿轴风量',fixed(q,6)+' m³/s')+row('沿轴风速',fixed(q/(m.width*m.height),3)+' m/s')+row('独立算得压损',fixed(m.loss,4)+' Pa')+'<p>正号表示顺轴，负号表示逆轴。</p>');
      if(ref){
        const y=ref.stored_flow[m.axis],flip=ref.reversed_airways.includes(m.axis);
        h+=block('同工况核对 · m³/s',row('原生 F5',fixed(y,7))+row('独立计算',fixed(m.q,7))+row('原生减独立',(y-m.q).toExponential(3))+
          (flip?'<p>Ventsim 另存时调换了两端。文件中为 '+fixed(-y,6)+'，按原轴取负。</p>':''));
      }
    }else h+=block('','<p>该轴段只存在于实体井巷工况，不属于通风计算网络。</p>');
    const stope=items.find(o=>o.airway===m.axis);
    if(stope)h+=goto(stope.id,'查看对应采场');
    const branches=axis.filter(a=>a!==m&&(!((st.mode==='air')&&a.q==null))&&a.nodes.some(k=>m.nodes.includes(k)));
    h+=block('相邻轴段',branches.map(b=>goto(b.id,b.id+' '+(b.name.length>11?b.name.slice(0,11)+'…':b.name),fixed(b.length,0)+' m')).join(''));
  }else if(m.profile){
    h+=block('道路参数',row('中线平距',num(m.length,2)+' m')+row('路面宽',m.width+' m')+row('最大纵坡绝对值',fixed(m.grade*100,2)+'%')+row('圆曲线半径',m.radius?m.radius+' m':'直线')+row('横断面',m.profile.length+' 个'));
    h+=block('纵断面 · 点选查看桩号',profile(m)+'<div id="sample"></div>');
    const junctions=M.roads.links.filter(l=>l.links.some(a=>a[0]===m.id));
    const others=Array.from(new Set(junctions.flatMap(l=>l.links.map(a=>a[0])).filter(id=>id!==m.id)));
    if(others.length)h+=block('相接道路',others.map(id=>jump('data-road="'+id+'"',meta(id).name,id)).join(''));
    if(M.roadfiles)h+=pathLink(M.roadfiles[m.id],'道路三维交换文件','GLB');
  }else{
    if(m.note)h+=block('','<p>'+m.note+'</p>');
    if(m.state)h+=block('采场信息',row('当前状态',dot(m.color)+' '+m.state)+row('中段','+'+m.level+' m')+goto(axisID(m.airway),'等效通道'));
    if(m.extent)h+=row('示意尺寸',m.extent.join(' × ')+' m');
    if(m.foot&&m.id!=='D06')h+=row('示意包络',m.foot.join(' × ')+' m');
    if(m.length)h+=row('路径长',num(m.length,2)+' m');
    if(m.area)h+=row('平面面积',num(m.area,0)+' m²');
    const pair={A01:'KY-M0',A02:'KY-A0',D02:'KY-F0',A08:'KY-PORT'};
    const link=pair[m.id]||Object.keys(pair).find(k=>pair[k]===m.id);
    if(link)h+=block('井口对应',goto(link));
  }
  if(!m.profile){
    const coord=(p,txt)=>row(txt,'<code>'+p.map(x=>fixed(x,2)).join('　')+'</code>');
    h+=block('坐标 · E / N / Z（m）',m.a&&m.b?coord(m.a,'始')+coord(m.b,'终'):m.p?coord(m.p,'基点'):coord(m.bounds[0],'下限')+coord(m.bounds[1],'上限'));
  }
  h+=block('',row('CAD 图层','<code>'+m.layer+'</code>')+row('三角面',num(m.faces,0)));
  return h;
}
// A short, local exercise set. This never writes to a project or to the 128-course ledger.
const tests=[
  ['pad','找到提升系统','点选地表的主井井架与天轮平台。','A01','沿带廊向西找井口，或搜“天轮”。'],
  ['pad','精矿外运起点','找出负责精矿脱水及装车的地面设施。','B03','在南环场路北侧查找“装车”。'],
  ['road','接入地下','选中通往斜坡道硐口的接线，并读出路面宽。','R06','看主广场西侧，选择以洞口为终点的短路。','路面宽 / m',m=>m.width,0],
  ['ug','找到生产中段','选中 +760 m 中段的 3 号采场。','ST-760-03','按 / 搜索“760”，区分采场实体和通道。',null,null,null,760],
  ['ug','矿石转运','找到井下破碎硐室，填写基点高程 Z。','CR-1','从主井下部向北看，或搜“破碎硐室”。','高程 / m',m=>m.p[2],0],
  ['ug','分层排水','在 +680 m 中段找到排水泵房，读出基点高程 Z。','PM680','搜索“泵房”。泵房标高与中段标高有差别。','高程 / m',m=>m.p[2],0,680],
  ['aux','接入采场','找到 +760 m 中段通往 3 号采场上口的充填分支。','FB-760-3','在管线中查“充填分支”，区分干管和分支。'],
  ['aux','地面配电','选择从地面高压配电场接入副井的电力立缆。','PW-M','搜“立缆”，选择供电干线所在的系统。'],
  ['air','核对反向风路','选中 +840 m 西翼运输巷，按原始轴向填写沿轴风量，保留三位小数。','V088','搜“西翼运输巷”，注意节点顺序及正负号。','风量 / m³/s',m=>ref?.stored_flow?.[m.axis]??m.q,3],
  ['air','核对回风出口','点选回风井通至地表的最上段，读出沿轴风量。','V053','从东侧回风井顶部查找，以 F0 为终点。','风量 / m³/s',m=>ref?.stored_flow?.[m.axis]??m.q,3],
  ['road','跨越地形','选中从工业广场东端通往风井的道路，填横断面总数。','R02','查“风井联络路”，在道路参数中找到横断面。','横断面 / 个',m=>m.profile.length,0],
  ['pad','回水去向','点选回水处理场坪上接入管廊的回用水调节池。','D05','找北面的独立小场坪，或搜索“调节池”。']
];
const exams=tests.map(([mode,title,ask,id,hint,label,answer,places,z],i)=>
  ({i,mode,title,ask,id,hint,label,answer,places,z,done:false,help:false,tries:0}));
const score=()=>exams.filter(x=>x.done).length;
const indexNo=x=>String(x.i+1).padStart(2,'0');
let task=null;
function scoreLabel(){
  const total=score();
  $('practice').setAttribute('aria-pressed',String(!!task));
  $('practice').setAttribute('aria-label','场景练习，已通过 '+total+' / '+tests.length);
  $('quizMark').textContent=task?('第 '+indexNo(task)+' 题'):total?('练习 '+total+'/'+tests.length):'场景练习';
}
function quizMenu(){
  const n=score();
  $('quizMenu').innerHTML='<div class="quizSum"><b>已通过　'+n+' / '+tests.length+'</b><span>核对 '+exams.reduce((a,b)=>a+b.tries,0)+' 次</span></div>'+
    '<progress value="'+n+'" max="'+tests.length+'" aria-label="场景练习进度"></progress>'+
    '<p>'+(n===tests.length?'已完成全部定位练习。可选任意一题复练。':'选题后点模型或按 / 搜索，再在属性栏核对。窄窗口点右上角 ⓘ 可收起或打开题目。')+'</p>'+
    exams.map(x=>'<button data-exam="'+x.i+'" class="link '+(x.done?'done':'')+'"><span><b>'+indexNo(x)+'</b>'+x.title+'</span><em>'+(task===x?'当前':x.done?'已通过':modes[x.mode][0])+' ›</em></button>').join('')+
    '<p class="quizLast">成绩仅在当前页面保留。重新加载后清空。场景题与教程题库分开记录。</p>';
  $('quizList').showModal();
  $('quizList').scrollTop=0;
}
function beginTask(x){
  if(!x)return;
  if($('quizList').open)$('quizList').close();
  task=x;
  enter(task.mode);
  if(x.z)setLevel(x.z);
  revealTask();
}
function revealTask(){
  if(small())st.left=false;
  st.right=true;panels();showSide();scoreLabel();fit();
  $('side').scrollTop=0;
}
function practiceBox(){
  if(!task)return '';
  const m=meta(st.id);
  return '<section class="quizBox" aria-label="当前练习">'+
    '<div class="cap"><b>'+indexNo(task)+' / '+exams.length+' · '+task.title+'</b><button id="endTask" aria-label="结束当前练习" title="结束当前练习">'+ico('x')+'</button></div>'+
    '<p>'+task.ask+'</p><small id="selectedObj">'+(m?'已选　'+m.id+'　'+m.name:'点击目标或用放大镜搜索。')+'</small>'+
    (task.answer?'<label class="quizAnswer"><input type="text" inputmode="text" autocomplete="off" maxlength="25" id="readValue" placeholder="填写读数" aria-label="'+task.label+'">'+task.label+'</label>':'')+
    '<div class="opts"><button id="quizCheck">核对</button><button id="quizHelp">提示</button><button id="quizFind">搜索</button></div>'+
    '<p role="status" aria-live="polite" id="quizResult"></p></section>';
}
function checkTask(){
  const m=meta(st.id),x=task,res=$('quizResult');
  if(!x||!res)return;
  res.className='wrong';
  if(!m){res.textContent='请先在模型中选择目标对象。';return;}
  x.tries++;
  if(m.id!==x.id){
    res.textContent='当前是 '+m.name+'，请重新选取。'+(x.tries>=2?' '+x.hint:'');
    return;
  }
  let expected='';
  if(x.answer){
    const n=x.answer(m);
    const raw=$('readValue').value.trim().normalize('NFKC').replace(/−/g,'-');
    if(!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(raw)||!Number.isFinite(Number(raw))){
      res.textContent='对象正确。请填写纯数字，保留正负号。';return;
    }
    const v=Number(raw);
    if(x.places?Number(v.toFixed(x.places))!==Number(n.toFixed(x.places)):v!==n){
      res.textContent=n<0&&v>=0?'对象正确。再看风向是否与原始轴向一致。':'对象正确。请复查下方属性中的读数和单位。';
      return;
    }
    expected=' · '+n.toFixed(x.places)+' '+x.label.split(' / ')[1];
  }
  x.done=true;scoreLabel();
  res.className='pass';res.textContent='通过　'+m.id+expected+'。'+(score()===exams.length?'全部 12 题已通过。':'');
  const b=$('quizCheck');
  b.textContent=score()===exams.length?'成绩':'下一题';
  b.onclick=()=>{
    const rest=exams.slice(x.i+1).concat(exams.slice(0,x.i)).find(t=>!t.done);
    if(rest)beginTask(rest);else quizMenu();
  };
  if($('readValue'))$('readValue').readOnly=true;
  $('quizHelp').textContent='选题';$('quizHelp').onclick=quizMenu;
}
function bindTask(){
  if(!task)return;
  $('endTask').onclick=()=>{task=null;scoreLabel();showSide();};
  $('quizHelp').onclick=()=>{const r=$('quizResult');r.className='';r.textContent=task.hint;};
  $('quizFind').onclick=()=>$('search').click();
  $('quizCheck').onclick=checkTask;
  if($('readValue'))$('readValue').onkeydown=e=>{
    if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('quizCheck').click();}
  };
}
$('quizMenu').onclick=e=>{
  const b=e.target.closest('[data-exam]');if(b)beginTask(exams[+b.dataset.exam]);
};
$('practice').onclick=()=>{
  if(task&&!st.right){revealTask();return;}
  quizMenu();
};
scoreLabel();
function showSide(){
  liveStamp();
  $('side').innerHTML=projected?studySide():practiceBox()+(st.id?detail(meta(st.id)):overview());$('side').scrollTop=0;bindTask();
  if($('profile'))$('profile').onclick=e=>{
    const b=$('profile').getBoundingClientRect();st.progress=clamp(((e.clientX-b.left)*202/b.width-8)/186,0,1);
    st.playing=false;playerIcon();locate();redraw();
  };
  if(st.path)locate();
}
function playerIcon(){
  $('play').innerHTML=ico(st.playing?'pause':'play');$('play').title=st.playing?'暂停':'播放或继续';
  press('play',st.playing);$('play').disabled=!st.path&&st.mode==='road'&&!$('route').value;
}
function pathMenu(){
  const isRoad=st.mode==='road',r=st.path;
  $('route').innerHTML=opt('',isRoad?'沿道路查看纵断面':'沿井下路径漫游')+
    (isRoad?roads.map(m=>opt(m.id,m.id+' '+m.name)):M.routes.map(m=>opt(m.id,m.name))).join('');
  $('route').value=r?r.id:'';
  for(const id of ['leave','mileage','timeline'])$(id).hidden=!r;
  $('play').hidden=!r;
  if(r)locate();
  playerIcon();
}
function resetPath(){
  if(st.path)$('coord').textContent='ENZ · 米';
  st.path=null;st.progress=0;st.playing=false;marker.visible=false;clearGroup(trail);
  pathMenu();
}
function locate(){
  if(!st.path)return;
  const {pts,s,kind,total,ids,id}=st.path,d=total*st.progress;
  let i=1;
  while(i<s.length-1&&s[i]<d)i++;
  const f=clamp((d-s[i-1])/(s[i]-s[i-1]||1),0,1);
  marker.position.lerpVectors(pts[i-1],pts[i],f);
  marker.material.clippingPlanes=st.clip?[plane(kind==='ug')]:[];
  marker.visible=true;
  $('mileage').textContent=num(d,0)+' m';
  $('timeline').value=Math.round(st.progress*1000);
  if(kind==='road'&&$('sample')){
    const p=unmapped(marker.position),m=meta(id);
    const slope=(m.profile[i][3]-m.profile[i-1][3])/(s[i]-s[i-1]);
    const station=Math.round(d*100);
    $('sample').innerHTML=row('桩号','<strong>K'+Math.floor(station/100000)+'+'+fixed((station%100000)/100).padStart(6,'0')+'</strong>')+
      row('中线高程',fixed(p[2]-1.5)+' m')+row('区间纵坡',sign(slope*100)+'%')+row('东 / 北',fixed(p[0])+' / '+fixed(p[1]));
    $('trackLine').setAttribute('transform','translate('+(8+186*st.progress)+',0)');
  }else if(kind==='ug'){
    const hit=Array.from(ids)[i-1];
    $('coord').textContent=(hit||id)+'　高程 '+fixed(marker.position.y+800,1)+' m';
  }
}
function installPath(id,auto=false){
  resetPath();
  const r=routeIndex.get(id),ug=!!r;
  let pts,s,ids;
  if(ug){
    pts=r.nodes.map(k=>xyz(projected?.nodes.get(k)??M.nodes[k]));s=[0];
    for(let i=1;i<pts.length;i++)s.push(s[i-1]+pts[i-1].distanceTo(pts[i]));
    ids=new Set(r.segments.map(axisID));
  }else{
    const m=meta(id);if(!m?.profile)return;
    pts=m.profile.map(([d,e,n,z])=>xyz([e,n,z+1.5]));s=m.profile.map(p=>p[0]);ids=new Set([id]);
  }
  st.path={id,kind:ug?'ug':'road',pts,s,total:s.at(-1),ids};
  st.playing=auto;
  for(let i=1;i<pts.length;i++){
    const mat=highlightMaterial(ug?0xffe276:0xffbb4f,.98);
    const line=tube(pts[i-1],pts[i],ug?3.45:1.23,mat,trail);
    if(line){line.renderOrder=6;mat.depthWrite=false;if(ug)mat.depthTest=false;}
  }
  pathMenu();
}
function track(id,auto=true){
  if(!id){resetPath();if(st.mode==='road')setObject(null);updateAll();return;}
  if(routeIndex.has(id)){
    const mode=id==='air'&&(!projected?.entry||projected.air)?'air':'ug';
    if(projected?.entry&&routeIndex.get(id).segments.some(i=>!projected.entries.has(axisID(i)))){
      toast('这条路线含风网以外的井巷，请在实体会话查看。');pathMenu();return;
    }
    navigate(mode);st.right=!small();installPath(id,auto);updateAll();fit();
    if(!timeReduced&&auto)toast(routeIndex.get(id).name+'　'+num(st.path.total,0)+' m');
  }else if(meta(id)?.profile){
    if(st.mode!=='road')navigate('road');
    st.filter.add('road');setObject(id);st.right=true;st.solo=false;st.ghost=false;
    if(small())st.left=false;
    installPath(id,auto);updateAll();fit([meta(id)],1.34);
  }
}
function updateAll(tree=true){
  if(st.id)cad?.selected(st.id);
  syncTools();if(tree)layerTree();refreshMeshes();showSide();tags();updateCam();
}
function setObject(id){
  if(!id||id!==st.id)$('coord').textContent='ENZ · 米';
  st.id=id;
}
function unselect(){
  comparison=null;
  st.ghost=false;st.solo=false;setObject(null);st.frame=false;
  if(st.path?.kind==='road')resetPath();
}
function enter(mode){
  if(!(mode in modes))return;
  discardProjection();
  st.mode=mode;st.level=0;st.clip=false;st.reverse=false;st.split=mode==='joint';st.spin=false;
  st.alpha=mode==='road'?.82:1;st.flow=!timeReduced;
  st.filter=selectionDefaults(mode);unselect();resetPath();
  st.left=st.width>1120;st.right=st.width>780;
  setAngle('iso');updateAll();fit();
}
function select(id,focus=false){
  if(projected&&!projected.entry&&!projected.entries.has(id))enter(st.mode);
  if(projected?.entry&&projected.entries.has(id))projected.lastAxis=id;
  const m=meta(id);if(!m)return;
  if(id!==comparison?.id)comparison=null;
  if(m.profile){track(id,false);return;}
  if(st.path)resetPath();
  if(!get(id).visible||st.clip){
    if(st.mode==='air'&&m.q==null||(['pad','road'].includes(st.mode)&&isUG(m))||
       (!isUG(m)&&!['joint','pad','road'].includes(st.mode))||
       (m.group==='body'&&!['joint','geo','ug'].includes(st.mode))||
       (AUX.includes(m.group)&&!['joint','ug','aux'].includes(st.mode))) {
      navigate(isUG(m)?AUX.includes(m.group)?'aux':m.group==='body'?'geo':'ug':m.group==='road'?'road':'pad');
    }
    if(st.level&&m.level!==st.level)st.level=0;
    st.filter.add(m.group);st.clip=false;
  }
  setObject(id);st.solo=false;st.ghost=false;st.right=true;st.frame=false;
  if(small())st.left=false;
  updateAll();
  if(focus)frameSelected();
}
function frameSelected(){
  const m=meta(st.id);if(!m)return;
  if(st.mode==='joint'&&!st.split&&isUG(m))st.ghost=true;
  if(st.mode==='joint'&&m.foot&&st.split)setAngle('iso');
  refreshMeshes();fit([m],1.58);
}
function setLevel(z) {
  if(!levels.includes(z)&&z!==0)return;
  if(st.mode==='joint'&&z){
    if(projected?.entry)liveMode(false);else enter('ug');
  }
  st.level=z;unselect();resetPath();st.clip=false;
  if(z&&st.mode==='ug') {st.roll=0;st.az=deg(18);st.el=deg(42);st.angle='';}
  else setAngle('iso');
  if(small())st.left=false;
  updateAll();fit();
}
function togglePanel(which){
  st[which]=!st[which];
  if(small()&&st[which])st[which==='left'?'right':'left']=false;
  panels();if(st.frame&&st.id)fit([meta(st.id)],1.58);else updateCam();
}
function sliceOptions(){
  const [lo,hi,d]=({E:[-820,820,0],N:[-650,650,0],Z:[500,1200,st.level?st.level+20:st.mode==='pad'||st.mode==='road'?1010:850]})[$('cutAxis').value];
  const r=$('cutRange');r.min=lo;r.max=hi;r.value=d;st.reverse=false;
  sliceUpdate();
}
function sliceUpdate(){
  $('cutRead').textContent=$('cutAxis').value+' '+(st.reverse?'≥ ':'≤ ')+$('cutRange').value+' m';
  refreshMeshes();if(st.path)locate();redraw();
}
$('cutAxis').onchange=sliceOptions;$('cutRange').oninput=sliceUpdate;
$('invert').onclick=()=>{st.reverse=!st.reverse;sliceUpdate();};
$('slice').onclick=()=>{
  st.clip=!st.clip;if(st.clip&&small()){st.left=false;st.right=false;}
  syncTools();if(st.clip)sliceOptions();else sliceUpdate();
};
$('explode').onclick=()=>{
  if(st.mode!=='joint')return;
  st.split=!st.split;st.alpha=st.split?1:.19;
  if(!st.split)st.filter.delete('green');else st.filter.add('green');
  st.ghost=false;updateAll();fit();
};
$('layers').onclick=()=>togglePanel('left');$('props').onclick=()=>togglePanel('right');
$('spin').onclick=()=>{st.spin=!st.spin;syncTools();redraw();};
$('tags').onclick=()=>{st.labels=!st.labels;syncTools();redraw();};
$('plus').onclick=()=>zoom(.75);$('minus').onclick=()=>zoom(1/.75);
$('home').onclick=()=>navigate(st.mode);
$('defaultLayers').onclick=()=>{
  st.filter=selectionDefaults(st.mode);st.alpha=st.mode==='road'?.82:st.mode==='joint'&&!st.split?.19:1;
  unselect();resetPath();updateAll();fit();
};
$('route').onchange=e=>track(e.target.value,!timeReduced);
$('play').onclick=()=>{
  if(!st.path)return;
  if(st.progress>=1)st.progress=0;
  st.playing=!st.playing;playerIcon();redraw();
};
$('timeline').oninput=e=>{st.progress=+e.target.value/1000;st.playing=false;playerIcon();locate();redraw();};
$('leave').onclick=()=>{resetPath();unselect();updateAll();fit();};
$('layertree').onchange=e=>{
  const k=e.target.dataset.group;if(!k)return;
  if(e.target.checked)st.filter.add(k);else st.filter.delete(k);
  if(st.solo||meta(st.id)?.group===k)unselect();
  if(st.path)resetPath();
  updateAll(false);
};
$('modes').innerHTML=Object.entries(modes).map(([k,v])=>'<button data-mode="'+k+'">'+v[0]+'</button>').join('');
root.addEventListener('click',e=>{
  const b=e.target.closest('button');if(!b)return;
  const d=b.dataset;
  if(d.op==='session'&&embedded){embedded.close();return;}
  if(studyClick(d))return;
  if(d.workCase&&embedded?.edit){
    if($('library').open)$('library').close();
    const m=d.axis?meta(st.id):null;
    if(d.axis&&(!m||String(m.axis)!==d.axis||d.workCase==='yunxiu_air'&&m.q==null))return toast('请选择对应的井巷。');
    const problem=embedded.edit({key:d.workCase,id:m?.axis??null,nodes:m?.nodes??null});
    if(problem)toast(problem);
    return;
  }
  if(d.origin){st.source=d.origin;updateAll();}
  if(d.mode)navigate(d.mode);
  if(d.find){if($('lookup').open)$('lookup').close();select(d.find,true);}
  if(d.angle){
    setAngle(d.angle);st.spin=false;syncTools();
    fit(st.frame&&st.id?[meta(st.id)]:null,st.frame?1.52:1.09);
  }
  if(d.z)setLevel(+d.z);
  if(d.road)track(d.road,false);
  if(d.track)track(d.track,true);
  if(d.op==='go')frameSelected();
  if(d.op==='back'){unselect();if(small())st.right=false;updateAll();fit();}
  if(d.op==='surface'){
    st.frame=false;fit(items.filter(m=>!isUG(m)));st.frame=false;
  }
  if(d.op==='solo'){
    st.solo=!st.solo;if(st.solo)st.clip=false;
    updateAll();if(st.solo)frameSelected();else fit();
  }
});
function setupLookup(){
  const input=$('query'),list=$('options'),dialog=$('lookup');
  const key=s=>s.normalize('NFKC').trim().toUpperCase();
  const fields=items.map(m=>key([m.id,m.name,m.caption,m.layer,m.level||'',m.state||'',groups[m.group],m.axis?'S'+String(m.axis).padStart(4,'0'):'',...(m.nodes||[])].join(' ')));
  let rows=[],at=-1;
  input.setAttribute('role','combobox');
  input.setAttribute('aria-controls','yxHits');
  input.setAttribute('aria-autocomplete','list');
  input.setAttribute('aria-expanded','true');
  function point(next){
    const prev=rows[at],row=rows[next];
    if(prev){prev.classList.remove('active');prev.setAttribute('aria-selected','false');}
    at=next;
    if(!row){input.removeAttribute('aria-activedescendant');return;}
    row.classList.add('active');row.setAttribute('aria-selected','true');
    input.setAttribute('aria-activedescendant',row.id);
    row.scrollIntoView({block:'nearest'});
  }
  function results(){
    const q=key(input.value),terms=q.split(/\s+/);
    const exact=/^V?\d{1,3}$/.test(q)?axisID(+q.replace('V','')):q;
    const hits=items.filter((m,i)=>terms.every(t=>/^V\d+$/.test(t)?
      m.id===axisID(+t.slice(1))||m.axis&&String(m.axis).startsWith(t.slice(1))||fields[i].includes(t):fields[i].includes(t)));
    hits.sort((a,b)=>(b.id===exact)-(a.id===exact)||Number(get(b.id).visible)-Number(get(a.id).visible));
    list.innerHTML='<p role="status">'+hits.length+' 个对象'+(hits.length>60?' · 显示前 60 个':'')+
      (hits.length>1?' · ↑ ↓ 选择，Enter 定位':'')+'</p><div role="listbox" id="yxHits" aria-label="矿山对象">'+
      hits.slice(0,60).map((m,i)=>'<button class="link" id="yxHit'+i+'" role="option" aria-selected="false" tabindex="-1" data-find="'+m.id+'"><span><b>'+m.id+'</b>'+m.name+'</span><em>'+groups[m.group]+' ›</em></button>').join('')+'</div>';
    rows=all('[data-find]',list);at=-1;list.scrollTop=0;
    point(q&&(hits.length===1||hits[0]?.id===exact)?0:-1);
  }
  input.oninput=e=>{if(!e.isComposing)results();};
  input.oncompositionend=results;
  input.onkeydown=e=>{
    if(e.isComposing||e.keyCode===229||e.ctrlKey||e.altKey||e.metaKey)return;
    const k=e.key,n=rows.length;
    if(!['Enter','ArrowUp','ArrowDown'].includes(k))return;
    e.preventDefault();e.stopPropagation();
    if(k==='Enter'){if(!e.repeat)rows[at]?.click();return;}
    if(n)point(k==='ArrowDown'?(at+1)%n:at<0?n-1:(at+n-1)%n);
  };
  $('search').onclick=()=>{input.value='';results();dialog.showModal();input.focus();};
}
setupLookup();
if(!embedded)$('full').onclick=async()=>{
  try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen();}
  catch{toast('当前窗口未提供全屏，可试用浏览器的 F11。');}
};
$('photo').onclick=()=>{
  gpu.render(scene,cam);
  const pic=document.createElement('canvas');pic.width=cv.width;pic.height=cv.height;
  const c=pic.getContext('2d'),dpr=pic.width/st.width;
  c.fillStyle='#102533';c.fillRect(0,0,pic.width,pic.height);
  c.drawImage(cv,0,0);c.scale(dpr,dpr);
  if(st.labels)for(const t of labels)if(!t.el.hidden){
    const el=t.el,x=parseInt(el.style.left),y=parseInt(el.style.top);
    c.fillStyle='#0b1b29de';c.fillRect(x,y,t.width,t.height);c.fillStyle='#e4f7ff';c.font='12px Microsoft YaHei';c.fillText(el.textContent,x+9,y+17);
    c.strokeStyle='#c4e2e3';c.beginPath();c.moveTo(x+t.width/2,y+t.height);c.lineTo(x+t.width/2,y+t.height+t.tail);c.stroke();
  }
  c.fillStyle='#78e4ca';c.font='bold 16px Microsoft YaHei';c.fillText('云岫铜矿  /  '+modes[st.mode][0]+(st.level?'  +'+st.level:'')+(st.split?'  ·  井上下展开':''),16,28);
  c.font='12px Microsoft YaHei';c.fillStyle='#c8dae3';c.fillText('虚构教学模型 · 非实测 · 禁用于施工'+(st.clip?'　剖切 '+$('cutRead').textContent:''),16,st.height-16);
  pic.toBlob(b=>{
    if(!b){toast('截图保存失败');return;}
    const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='云岫铜矿-'+modes[st.mode][0]+'.png';a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),15000);
  });
};
function at(e){const b=cv.getBoundingClientRect();return [e.clientX-b.left,e.clientY-b.top];}
function hit(e){
  const [x,y]=at(e);
  picker.setFromCamera({x:2*x/st.width-1,y:1-2*y/st.height},cam);
  const hits=picker.intersectObjects(meshes.filter(o=>o.visible&&o.material.opacity>.005&&!cad?.locked(o.userData.id)),false);
  const accepted=hits.filter(p=>!st.clip||plane(isUG(p.object.userData)).distanceToPoint(p.point)>=-.001);
  return accepted.find(h=>h.object.material.opacity>=.4)||accepted[0];
}
const pts=new Map();let moved=0,lastTap={time:-2000,x:0,y:0};
cv.oncontextmenu=e=>e.preventDefault();
cv.onpointerdown=e=>{
  cv.setPointerCapture(e.pointerId);pts.set(e.pointerId,at(e));moved=pts.size===1?0:20;
  if(st.spin){st.spin=false;syncTools();}
};
cv.onpointermove=e=>{
  if(!pts.has(e.pointerId))return;
  const p=at(e),q=pts.get(e.pointerId),dx=p[0]-q[0],dy=p[1]-q[1];moved+=Math.abs(dx)+Math.abs(dy);
  if(pts.size===2){
    const a=Array.from(pts.entries()).find(([id])=>id!==e.pointerId)[1];
    const d=v=>Math.max(4,Math.hypot(v[0]-a[0],v[1]-a[1]));
    zoom(d(q)/d(p),(p[0]+a[0])/2,(p[1]+a[1])/2);pan(dx/2,dy/2);
  }else if(e.buttons!==1||e.shiftKey)pan(dx,dy);
  else if(moved>3&&turnBar&&(st.angle==='plan'||e.ctrlKey)){
    if(dx)rollView(st.roll+dx*.4,true);
  }else if(moved>3){
    st.az-=dx*.007;st.el=clamp(st.el+dy*.006,-PI*.49,PI*.5);st.angle='';updateCam();
  }
  pts.set(e.pointerId,p);
};
cv.onpointercancel=cv.onlostpointercapture=e=>pts.delete(e.pointerId);
cv.onpointerup=e=>{
  if(!pts.has(e.pointerId))return;
  pts.delete(e.pointerId);
  if(moved>5||e.button!==0)return;
  const h=hit(e),[x,y]=at(e);
  if(h){
    const m=h.object.userData,t=performance.now();
    const again=m.id===lastTap.id&&m.id===st.id&&t-lastTap.time<420&&Math.hypot(x-lastTap.x,y-lastTap.y)<13;
    lastTap={time:t,x,y,id:m.id};
    const a=unmapped(h.object.worldToLocal(h.point.clone()));
    select(m.id,again);
    $('coord').textContent='E '+fixed(a[0],1)+'　N '+fixed(a[1],1)+'　Z '+fixed(a[2],1);
  }else if(st.id){unselect();updateAll();}
};
cv.addEventListener('wheel',e=>{
  e.preventDefault();zoom(Math.exp(clamp(e.deltaY*(e.deltaMode?.045:.0014),-.4,.4)),...at(e));
},{passive:false});
root.addEventListener('keydown',e=>{
  if(root.querySelector('dialog[open]')||e.target.matches('input,select')||e.ctrlKey||e.altKey||e.metaKey||e.isComposing||e.keyCode===229)return;
  if(e.key==='/'&&!e.repeat){e.preventDefault();$('search').click();}
  if(e.key==='Escape'){
    if(st.clip){e.preventDefault();$('slice').click();}else if(st.path){e.preventDefault();$('leave').click();}else if(st.id){e.preventDefault();unselect();updateAll();}
  }
  if(e.key.toLowerCase()==='f'){if(st.id)frameSelected();else $('home').click();}
  if(e.key==='+'||e.key==='=')zoom(.8);if(e.key==='-')zoom(1.25);
  if(e.key==='ArrowLeft'||e.key==='ArrowRight'){st.az+=e.key==='ArrowLeft'?-.11:.11;st.angle='';updateCam();}
  if(e.key==='ArrowUp'||e.key==='ArrowDown'){st.el=clamp(st.el+(e.key==='ArrowUp'?.09:-.09),-PI*.49,PI*.5);st.angle='';updateCam();}
});
cv.addEventListener('webglcontextlost',e=>{e.preventDefault();fail('图形设备已断开，可刷新页面重试');});
const init=new URLSearchParams(embedded?'':location.hash.slice(1));
st.width=$('view').clientWidth;st.height=$('view').clientHeight;turnBar?.size(st.width);
gpu.setSize(st.width,st.height,false);
enter(Object.hasOwn(modes,init.get('mode'))?init.get('mode'):'joint');
if(levels.includes(+init.get('level')))setLevel(+init.get('level'));
if(idx.has(init.get('id')))select(init.get('id'),true);
if(officialCases&&airCases.includes(init.get('study'))){
  projectCase(init.get('study'));
  if(projected&&init.get('heat')==='1'&&projected.code!=='base')studyClick({op:'heat'});
}
if(routeIndex.has(init.get('route')))track(init.get('route'),false);
if(init.get('quiz')==='list')quizMenu();
else if(/^0?([1-9]|1[0-2])$/.test(init.get('quiz')||''))beginTask(exams[Number(init.get('quiz'))-1]);
new ResizeObserver(()=>{if(st.width!==$('view').clientWidth||st.height!==$('view').clientHeight)sizes();}).observe($('view'));
$('load').hidden=true;
if(embedded&&window.MineCAD){
  const rows=items.map(m=>({key:m.id,label:m.id+' · '+m.name,group:groups[m.group]||m.group,
    color:m.color,opacity:m.group==='body'?16:m.group==='stope'?46:100}));
  cad=window.MineCAD.appearance({container:$('view'),kind:'case',scope:'yunxiu',caption:'对象',position:'case',
    rows,selected:st.id||meshes.find(m=>m.visible)?.userData.id,
    onPick:id=>{if(st.id!==id)select(id,false);},focus:id=>select(id,true),
    onPaint:()=>{refreshMeshes();tags();redraw();}});
  const button=document.createElement('button');button.id='yxCadOpen';button.type='button';
  button.title='设置单个对象或同类模型的外观';
  button.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-width="1.8" aria-hidden="true"><path d="M12 3a9 9 0 1 0 0 18h2a2 2 0 0 0 1-3.7 2 2 0 0 1 1-3.7h2A3 3 0 0 0 21 10c0-4-4-7-9-7zM7 12h.01M9 8h.01M14 7h.01M17 10h.01"/></svg><span>外观</span>';
  button.onclick=()=>cad.open(st.id);
  root.querySelector('.toolrail').append(button);
}
anchor.dataset.ready=String(items.length);
if(embedded){
  function leaveQuestion(){
    if($('quizList').open)$('quizList').close();
    if(task){task=null;scoreLabel();}
  }
  embedded.receive=pulse;
  embedded.receiveDraft=pulseDraft;
  embedded.wake=()=>{sizes();redraw();};
  embedded.locate=id=>{if(idx.has(id)){leaveQuestion();select(id,true);}};
  embedded.compare=c=>{
    if(projected)enter(st.mode);
    if(!c){
      if(comparison){comparison=null;updateAll();}
      return;
    }
    const m=meta(c.id),point=p=>Array.isArray(p)&&p.length===3&&p.every(n=>Number.isFinite(n)&&Math.abs(n)<=1e7);
    if(!m?.axis||!['yunxiu_air','yunxiu_physical'].includes(c.key)||c.key==='yunxiu_air'&&m.q==null||
      m.nodes[0]!==c.from||m.nodes[1]!==c.to||!point(c.a)||!point(c.b)||!Number.isInteger(c.no)||
      ![c.length,c.width,c.height,c.k].every(n=>Number.isFinite(n)&&n>0)){
      comparison=null;updateAll();toast('会话与云岫原图的轴线不匹配。');return;
    }
    leaveQuestion();
    enter(c.key==='yunxiu_air'?'air':'ug');
    comparison={...c,moved:c.a.some((v,i)=>Math.abs(v-m.a[i])>1e-6)||c.b.some((v,i)=>Math.abs(v-m.b[i])>1e-6)};
    select(c.id,true);
    if(c.follow&&c.rows)projectCase('session',c);
  };
}
redraw();
// QA_HOOK
}
}
