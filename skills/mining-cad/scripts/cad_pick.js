// Match the checked, passive A3 preview to its exact editor targets.
// Never insert source XML into the document or reuse a measurement snap as a style key.
(function(global){
'use strict';
const fields=new Set(['color','width','dash','fill','point','symbol','textColor','weight','size',
  'accent','panel','border','heading','sample','label','banner','reference','sync','']);
const allowed=new Set(['fill','stroke','stroke-width','stroke-dasharray','d','cx','cy','r',
  'x','y','font-size','font-weight','text-anchor','textLength','lengthAdjust']);
function check(ok){if(!ok)throw Error('无法识别图元');}
function number(value,min,max){
  check(typeof value==='string'&&value.length<=24&&/^-?\d+(?:\.\d+)?$/.test(value));
  const v=Number(value);check(Number.isFinite(v)&&v>=min&&v<=max);return v;
}
const xval=v=>number(v,-.051,420.051),yval=v=>number(v,-.051,297.051);
function geometry(tag,raw){
  const a=Object.create(null);
  // Only accept the fixed attribute layout used by the vector writer.
  let offset=0;
  for(const m of raw.matchAll(/ ([A-Za-z-]+)="([^"<>]*)"/g)){
    check(m.index===offset&&allowed.has(m[1])&&!Object.hasOwn(a,m[1]));
    a[m[1]]=m[2];offset+=m[0].length;
  }
  check(raw.length===offset);
  const color=s=>/^#[0-9a-fA-F]{6}$/.test(s);
  const fill=a.fill!=='none';
  check(!fill||color(a.fill));
  const stroke=!!a.stroke;
  check((!stroke||color(a.stroke))&&(stroke||fill));
  const half=stroke?number(a['stroke-width'],.001,4)*.5:0;
  if(tag==='text'){
    const x=xval(a.x),y=yval(a.y),h=number(a['font-size'],.001,25),w=number(a.textLength,0,800);
    check(['start','middle','end'].includes(a['text-anchor']));
    const l=x-(a['text-anchor']==='middle'?w/2:a['text-anchor']==='end'?w:0);
    return {kind:tag,l,r:l+w,t:y-h*.89,b:y+h*.17,half:0,fill:true};
  }
  if(tag==='circle'){
    const x=xval(a.cx),y=yval(a.cy),r=number(a.r,.001,160);
    return {kind:tag,l:x-r,r:x+r,t:y-r,b:y+r,x,y,radius:r,half,fill};
  }
  check(tag==='path'&&a.d?.[0]==='M');
  const closed=a.d.endsWith('Z'),parts=a.d.slice(1,closed?-1:undefined).split(' ');
  check(parts.length>=2&&parts.length<=300000);
  const xy=new Float64Array(parts.length*2);
  let l=Infinity,t=Infinity,r=-Infinity,b=-Infinity,j=0;
  for(const part of parts){
    const pair=part.split(',');check(pair.length===2);
    const x=xval(pair[0]),y=yval(pair[1]);
    xy[j++]=x;xy[j++]=y;l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y);
  }
  let dash=null;
  if(a['stroke-dasharray']){
    dash=a['stroke-dasharray'].split(' ').map(s=>number(s,.001,1e6));
    check(dash.length<=12&&stroke);
    if(dash.length%2)dash=dash.concat(dash);
  }
  return {kind:tag,l,r,t,b,closed,xy,half,fill,dash};
}
function outline(o){
  // Only numeric coordinates produced by our parser can reach the highlight.
  if(o.kind==='circle'){
    const r=o.radius;
    return 'M'+o.l+' '+o.y+'A'+r+' '+r+' 0 1 0 '+o.r+' '+o.y+'A'+r+' '+r+' 0 1 0 '+o.l+' '+o.y+'Z';
  }
  if(o.kind==='path'&&o.xy.length<10000)return 'M'+o.xy.join(' ')+(o.closed?'Z':'');
  return 'M'+o.l+' '+o.t+'H'+o.r+'V'+o.b+'H'+o.l+'Z';
}
function read(view,describe){
  try{
    const {format,svg,pick}=view||{};
    check(format==='cad-preview/1'&&pick?.format==='cad-pick/1'&&typeof svg==='string'&&svg.length<=2097152);
    const {targets,index}=pick;
    check(Array.isArray(index)&&index.length>0&&index.length<=120000&&
          Array.isArray(targets)&&targets.length>0&&targets.length<=Math.min(index.length,4096));
    const descriptions=[],seen=new Set();
    for(const ref of targets){
      check(Array.isArray(ref)&&ref.length===3&&ref.every(v=>typeof v==='string'&&v.length<=128));
      const [scope,key,field]=ref;
      check(['layers','frame','legend'].includes(scope)&&fields.has(field));
      const id=JSON.stringify(ref);check(!seen.has(id));seen.add(id);
      const label=describe(ref);
      check(typeof label==='string'&&label.length>0&&label.length<=256);
      descriptions.push({ref:ref.slice(),label});
    }
    const paper='<rect width="420" height="297" fill="#ffffff"/>';
    const prefix='<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" '+
          'viewBox="0 0 420 297" preserveAspectRatio="xMidYMid meet" '+
          'stroke-linecap="round" stroke-linejoin="round" fill-rule="evenodd" '+
          'font-family="Microsoft YaHei, Noto Sans CJK SC, SimHei, sans-serif" xml:space="preserve">';
    const start=prefix.length;
    check(svg.startsWith(prefix+paper)&&svg.endsWith('</svg>'));
    let at=start+paper.length,vertices=0;
    const shapes=[],used=new Set(),nodes=/<(path|circle|text)( [^<>]*?)(?:\/>|>[^<>]*<\/text>)/y;
    for(const id of index){
      check(Number.isInteger(id)&&id>=-1&&id<descriptions.length);
      nodes.lastIndex=at;
      const m=nodes.exec(svg);
      check(m&&(m[1]==='text')===m[0].endsWith('</text>'));
      at=nodes.lastIndex;
      const o=geometry(m[1],m[2]);
      vertices+=(o.xy?.length||0)/2;check(vertices<=300000);
      if(id>=0)used.add(id);
      shapes.push({o,target:id===-1?null:descriptions[id]});
    }
    check(at===svg.length-6&&used.size===targets.length);
    return shapes;
  }catch{return null;}
}
// Distance to the painted part of an SVG path with round caps and even-odd fill.
// No sampling step is needed, even at 640% zoom.
function pathDistance(o,x,y){
  const {xy,closed,fill,half,dash}=o,n=xy.length;
  let dist=Infinity,edge=Infinity,inside=false,walk=0;
  const period=dash?.reduce((a,b)=>a+b,0);
  for(let i=0;i<n;i+=2){
    const j=(i+2)%n,ax=xy[i],ay=xy[i+1],bx=xy[j],by=xy[j+1],dx=bx-ax,dy=by-ay;
    if(fill&&(ay>y)!==(by>y)&&x<ax+(y-ay)*dx/dy)inside=!inside;
    if(!fill&&(!closed&&!j))continue;
    const length=Math.hypot(dx,dy);
    const fraction=length?Math.max(0,Math.min(1,((x-ax)*dx+(y-ay)*dy)/(length*length))):0;
    const u=length*fraction;
    const px=ax+dx*fraction,py=ay+dy*fraction;
    let d=Math.hypot(px-x,py-y);
    if(fill)edge=Math.min(edge,d);
    if(!half||(!closed&&!j))continue;
    if(dash){
      let phase=(walk+u)%period,k=0;
      while(k<dash.length-1&&phase>=dash[k])phase-=dash[k++];
      if(k%2){
        // A neighbouring end cap can still be closest when the cursor is in a gap.
        const before=u-phase,after=u+dash[k]-phase;
        const at=t=>Math.hypot(ax+dx*t/length-x,ay+dy*t/length-y);
        d=length?Math.min(before>=0?at(before):Infinity,after<=length?at(after):Infinity):Infinity;
      }
      walk+=length;
    }
    dist=Math.min(dist,d);
  }
  return {distance:Math.min(edge,Math.max(0,dist-half)),inside};
}
function distance(o,x,y){
  if(o.kind==='path')return pathDistance(o,x,y);
  if(o.kind==='circle'){
    const d=Math.hypot(x-o.x,y-o.y);
    return {distance:Math.max(0,Math.abs(d-o.radius)-o.half),inside:o.fill&&d<=o.radius};
  }
  const d=Math.hypot(Math.max(o.l-x,x-o.r,0),Math.max(o.t-y,y-o.b,0));
  return {distance:d,inside:!d};
}
function hits(shapes,x,y,scale,touch=false){
  if(!shapes||![x,y,scale].every(Number.isFinite)||scale<=0||x<0||x>420||y<0||y>297)return [];
  const tolerance=(touch?12:6)/scale,candidates=[];
  for(let i=shapes.length-1;i>=0;i--){
    const {o,target}=shapes[i],pad=tolerance+o.half;
    if(o.l-x>pad||x-o.r>pad||o.t-y>pad||y-o.b>pad)continue;
    const {distance:d,inside}=distance(o,x,y);
    if(!inside&&d>tolerance)continue;
    // Do not pick through a visible protected label, mask, title or solid panel.
    if(!target){
      if((inside||d===0)&&!candidates.some(c=>!c.rank))return [{target:null,o}];
      if(inside)break;
      continue;
    }
    const spot=o.kind!=='path'||Math.max(o.r-o.l,o.b-o.t)<6;
    const rank=inside&&spot?0:inside?Math.min(d,tolerance+.01):d;
    candidates.push({target,o,rank});
    if(inside)break;
  }
  // A leader can start at the exact centre of a small vertex marker. Let
  // the visible point win a direct hit, retaining the leader in the cycle.
  const marker=c=>Number(!c.rank&&c.target.ref[2]==='symbol'&&
    (c.o.kind==='circle'||c.o.closed));
  candidates.sort((a,b)=>a.rank-b.rank||marker(b)-marker(a));
  const keys=new Set(),out=[];
  for(const c of candidates){
    const [scope,key,field]=c.target.ref;
    const id=JSON.stringify([scope,key,scope==='frame'?field:'']);
    if(!keys.has(id)){keys.add(id);out.push(c);}
    if(out.length>=32)break;
  }
  return out;
}
global.CadPick=Object.freeze({read,hits,outline});
})(window);
