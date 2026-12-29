/* Selection contours in ReportView.at coordinates. No hidden-line removal. */
(()=>{
'use strict';

// MineCut generates bit-identical intersections on adjacent triangles.
// Hash the doubles without allocating coordinate strings on every redraw.
// Always check all three values, including unscaled eye depth, on a hit.
function weld(points){
  const ids=new Uint32Array(points.length),slots=new Uint32Array(2*points.length+1);
  const value=new Float64Array(1),bits=new Uint32Array(value.buffer);
  function hash(x){
    value[0]=x||0; // normalize signed zero
    return bits[0]^bits[1];
  }
  for(let i=0;i<points.length;i++){
    const p=points[i];
    if(!p||!Number.isFinite(p[0])||!Number.isFinite(p[1])||!Number.isFinite(p[2]))continue;
    const h=Math.imul(hash(p[0]),73856093)^Math.imul(hash(p[1]),19349663)^Math.imul(hash(p[2]),83492791);
    let k=(h>>>0)%slots.length;
    while(slots[k]){
      const q=points[slots[k]-1];
      if(q[0]===p[0]&&q[1]===p[1]&&q[2]===p[2])break;
      k=(k+1)%slots.length;
    }
    ids[i]=slots[k]|| (slots[k]=i+1);
  }
  return ids;
}
function edges(points,faces){
  const n=points?.length;
  if(!n||!faces?.length)return [];
  const ids=weld(points),sides=new Map(),out=[];
  const eps=1e-9; // screen pixels
  // Orient each edge by index. Opposite sides (bits 1 and 2) mean
  // interior, regardless of winding. Bit 4 marks a lone edge-on face.
  function add(i,j,sign){
    if(i>j){const t=i;i=j;j=t;sign=-sign;}
    const a=points[i],b=points[j];
    if(Math.max(Math.abs(a[0]-b[0]),Math.abs(a[1]-b[1]))<=eps)return;
    const key=i*n+j,prior=sides.get(key);
    const side=sign>0?1:sign<0?2:0;
    sides.set(key,prior===undefined?(side||4):(prior&3)|side);
  }
  for(const f of faces){
    if(f?.length!==3)continue;
    const i=ids[f[0]]-1,j=ids[f[1]]-1,k=ids[f[2]]-1;
    if(!(i>=0&&j>=0&&k>=0)||i===j||j===k||k===i)continue;
    const a=points[i],b=points[j],c=points[k];
    const u=b[0]-a[0],v=b[1]-a[1],x=c[0]-a[0],y=c[1]-a[1];
    const area=u*y-v*x;
    const span=Math.max(Math.abs(u),Math.abs(v),Math.abs(x),Math.abs(y),Math.abs(u-x),Math.abs(v-y));
    const sign=Math.abs(area)<=eps*span?0:Math.sign(area);
    add(i,j,sign);add(j,k,sign);add(k,i,sign);
  }
  const emit=key=>out.push([Math.floor(key/n),key%n]);
  sides.forEach((mask,key)=>{if(mask&&mask!==3)emit(key);});
  // A closed mesh seen entirely edge-on has no open edges. Trace its
  // original segments so disconnected pieces never acquire a bridge.
  if(!out.length)sides.forEach((mask,key)=>{if(!mask)emit(key);});
  return out;
}
window.MineContour={edges};
})();
