/* Diagram in the local section plane, lengths in metres. */
(()=>{
'use strict';
function metrics(values){
  if(!Array.isArray(values)||values.length!==9||!values.every(Number.isFinite))return null;
  const [w,h,k,a,b,c,e,n,z]=values;
  const dz=z-c,run=Math.hypot(e-a,n-b),length=Math.hypot(run,dz);
  if(Math.min(w,h,k)<=0||!Number.isFinite(w*h)||length<.00001||length>1e5)return null;
  return {w,h,area:w*h,dz,length,grade:run===0?null:100*dz/run};
}
function diagram(base,now,anchor){
  if(!base||!now||!['centre','floor_centre'].includes(anchor))return null;
  const k=Math.min(94/Math.max(base.w,now.w),76/Math.max(base.h,now.h));
  if(!Number.isFinite(k)||k<=0)return null;
  const floor=anchor==='floor_centre',axis=floor?88:50;
  const box=({w,h})=>[58-k*w*.5,axis-k*h*(floor?1:.5),k*w,k*h];
  return {axis,base:box(base),next:box(now),changed:base.w!==now.w||base.h!==now.h};
}
function paint($,baseline,values,placement,{editing,previewing,stale}){
  const section=$('rtCross'),m=metrics(values),prior=metrics(baseline);
  section.dataset.issue=String(!m||stale);
  section.dataset.dirty=String(editing);
  const chart=diagram(prior,m,placement);
  section.dataset.chart=String(!!chart&&!stale);
  if(chart&&!stale){
    for(const [id,r] of [['rtRect',chart.next],['rtBaseRect',chart.base]])
      ['x','y','width','height'].forEach((name,i)=>$(id).setAttribute(name,String(r[i])));
    $('rtBaseRect').setAttribute('visibility',chart.changed?'visible':'hidden');
    $('rtAxisMark').setAttribute('transform','translate(58 '+chart.axis+')');
  }
  const label=previewing?'三维预览':editing?'当前输入':'草稿断面';
  const number=(v,n=3)=>Number(v.toFixed(n)).toString();
  const value=(v,n=3)=>(v>0?'+':'')+number(v,n);
  const trouble=stale?'输入基准已变化':!m?'请核对断面、坐标与 k 值':'';
  $('rtCrossTitle').textContent=trouble||label+' · '+number(m.area,4)+' m²';
  $('rtCrossSpan').textContent=trouble?'':'轴长 '+number(m.length)+' m · 高差 '+value(m.dz)+' m';
  $('rtCrossSlope').textContent=trouble?'':m.grade===null?'竖直段 · '+(m.dz>0?'向上':'向下'):'设计纵坡 '+value(m.grade)+'%';
  $('rtCrossAnchor').textContent=trouble||!chart?'':(placement==='floor_centre'?'轴线在底板中点':'轴线在断面中心')+
    (chart.changed?' · 虚线为原断面':'');
}
window.MineLiveProfile=Object.freeze({metrics,diagram,paint});
})();
