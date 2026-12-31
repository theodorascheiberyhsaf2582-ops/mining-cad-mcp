'use strict';
// Independent view. Inputs are unrounded model metres on both axes.
module.exports=function plot(canvas,onPick,cMetres){
  'use strict';
  const g=canvas.getContext('2d'),colors=['#ffad64','#59e8e2','#79979f'];
  let result,shown,active,frame=0,W=0,H=0,cx=0,cy=0,k=1,fitBox;
  let pts=new Map(),drag;
  const xy=p=>[W/2+(p[0]-cx)*k,H/2-(p[1]-cy)*k];
  const world=([x,y])=>[cx+(x-W/2)/k,cy-(y-H/2)/k];
  const level=(s,lo,hi)=>Math.max(lo,Math.min(hi,s));
  function scale(box){
    const pad=Math.min(76,Math.min(W,H)*.16);
    return Math.min((W-2*pad)/Math.max(1e-6,box[2]-box[0]),(H-2*pad)/Math.max(1e-6,box[3]-box[1]));
  }
  function place(box){
    fitBox=box;cx=(box[2]+box[0])/2;cy=(box[3]+box[1])/2;
    k=scale(box);
  }
  function grid(){
    const u=(W<625?52:84)/k,base=10**Math.floor(Math.log10(u));
    const step=[1,2,5,10].find(n=>n*base>=u)*base,dp=Math.min(10,Math.max(0,-Math.floor(Math.log10(step))));
    const name=x=>Number(x.toFixed(dp)).toString();
    g.font='11px Consolas, monospace';g.lineWidth=1;
    const [xl,yt]=world([0,0]),[xr,yb]=world([W,H]);
    for(let i=0;i<2;i++){
      const lo=i?yb:xl,hi=i?yt:xr,start=Math.ceil(lo/step);
      const every=Math.min(5,Math.ceil((g.measureText(name(Math.max(Math.abs(lo),Math.abs(hi)))).width+18)/(step*k)));
      // Bound the loop even at extreme zoom around large coordinates.
      for(let t=0;t<Math.ceil((hi-lo)/step)+2&&t<180;t++){
        const j=start+t,v=j*step;if(v>hi)break;
        const d=Math.floor(xy(i?[cx,v]:[v,cy])[i])+.5;
        g.strokeStyle=j===0?'#416971':'#24444d';
        g.beginPath();g.moveTo(i?0:d,i?d:0);g.lineTo(i?W:d,i?d:H);g.stroke();
        g.fillStyle='#a0c0c5';
        if(i){if(d>26&&d<H-29)g.fillText(name(v),8,d-5)}
        else if(!(j%every)&&d>38&&d+g.measureText(name(v)).width<W-(result.axes[0].length>1?91:67))g.fillText(name(v),d+4,H-10);
      }
    }
    g.font='12px Microsoft YaHei, sans-serif';g.fillStyle='#c0dadc';
    g.fillText(result.axes[1]+' ↑',10,19);
    const right=result.axes[0]+' →  m';g.fillText(right,W-12-g.measureText(right).width,H-10);
  }
  function paint(){
    frame=0;
    if(!result)return;
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(!w||!h)return;
    const ratio=Math.min(2,devicePixelRatio||1,4096/w,4096/h);
    if(W!==w||H!==h||canvas.width!==Math.round(w*ratio)||canvas.height!==Math.round(h*ratio)){
      W=w;H=h;canvas.width=Math.round(W*ratio);canvas.height=Math.round(H*ratio);
      if(fitBox)place(fitBox);
    }
    g.setTransform(ratio,0,0,ratio,0,0);
    g.fillStyle='#122e38';g.fillRect(0,0,W,H);
    g.lineCap='butt';g.setLineDash([]);grid();
    const [l,t]=world([-5,-5]),[r,b]=world([W+5,H+5]);
    const trace=e=>{
      if(e.box[2]<l||e.box[3]<b||e.box[0]>r||e.box[1]>t)return;
      const p=e.points;
      g.moveTo(...xy(p[0]));
      for(let i=1;i<p.length;i++)g.lineTo(...xy(p[i]));
      if(e.path.closed)g.closePath();
    };
    g.lineJoin='round';g.lineCap='round';
    // Tint only non-overlapping regions of two validated normal sections.
    if(result.profile?.every(s=>s.area!==null)&&shown[0]&&shown[1]){
      for(let i=0;i<2;i++){
        g.save();g.beginPath();trace(result.groups[i][0]);g.clip();
        g.beginPath();g.rect(0,0,W,H);trace(result.groups[1-i][0]);
        g.fillStyle=colors[i]+'40';g.fill('evenodd');g.restore();
      }
    }
    if(active){
      g.beginPath();trace(active);g.strokeStyle='#ffffff4a';g.lineWidth=10;g.stroke();
    }
    for(const side of [2,0,1]){
      if(!shown[side])continue;
      g.lineWidth=[3.6,2.6,1.1][side];g.strokeStyle=colors[side];
      g.setLineDash(side===1?[9,7]:[]);g.beginPath();
      for(const e of result.groups[side])trace(e);
      g.stroke();
    }
    if(result.profile){
      for(let i=0;i<2;i++){
        const [l,b,r,t]=result.groups[i][0].box;
        const [x,y]=xy([l,i?b:t]),right=xy([r,b])[0],mid=(x+right)/2;
        const d=y+(i?-24:24);
        if(!shown[i]||x<20||right>W-16||right-x<145||d<62||d>H-27||k*(t-b)<116)continue;
        g.save();g.setLineDash([]);g.strokeStyle=colors[i];g.lineWidth=1;
        g.font='600 13px Consolas, monospace';
        const label='U  '+cMetres(result.profile[i].u)+' m',w=g.measureText(label).width/2+8;
        if(right-x<2*w+30){g.restore();continue}
        g.beginPath();g.moveTo(x,d);g.lineTo(right,d);
        for(const end of [x,right]){
          const dx=end===x?7:-7;
          g.moveTo(end+dx,d-4);g.lineTo(end,d);g.lineTo(end+dx,d+4);
        }
        g.stroke();g.fillStyle='#122e38';g.fillRect(mid-w,d-11,2*w,22);
        g.textAlign='center';g.fillStyle=colors[i];g.fillText(label,mid,d+4);g.restore();
      }
    }
    if(active){
      g.setLineDash([]);g.strokeStyle=colors[active.side];g.fillStyle='#122e38';g.lineWidth=2;
      const p=active.points;
      for(let i=0;i<p.length;i+=Math.ceil(p.length/45)){
        const [x,y]=xy(p[i]);g.beginPath();g.arc(x,y,3.8,0,2*Math.PI);g.fill();g.stroke();
      }
    }
  }
  function draw(){if(result&&!frame)frame=requestAnimationFrame(paint)}
  function zoom(change,p=[W/2,H/2],anchor=world(p),initial=k){
    if(!result||!W||!H)return;
    fitBox=null;k=level(initial*change,scale(result.all)*.45,Math.max(scale(result.all),1e7));
    cx=anchor[0]-(p[0]-W/2)/k;cy=anchor[1]+(p[1]-H/2)/k;draw();
  }
  function hit(at){
    const [x,y]=world(at);let nearest,d=(10/k)**2;
    for(const e of result.different){
      if(!shown[e.side])continue;
      const a=e.points;
      for(let i=1;i<a.length+Number(e.path.closed);i++){
        const [u,v]=a[i-1],[q,r]=a[i%a.length],dx=q-u,dy=r-v;
        const t=level(((x-u)*dx+(y-v)*dy)/(dx*dx+dy*dy||1),0,1);
        const gap=(x-u-t*dx)**2+(y-v-t*dy)**2;
        if(gap<d||gap===d&&active===nearest){d=gap;nearest=e}
      }
    }
    if(nearest)onPick(nearest);
  }
  const point=e=>{const r=canvas.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top]};
  const span=([a,b])=>Math.max(1,Math.hypot(a[0]-b[0],a[1]-b[1]));
  const mid=([a,b])=>[(a[0]+b[0])/2,(a[1]+b[1])/2];
  canvas.onwheel=e=>{
    if(!result)return;
    e.preventDefault();
    zoom(Math.exp(level(-e.deltaY*(e.deltaMode ? .03 : .002),-1,1)),point(e));
  };
  canvas.onpointerdown=e=>{
    if(!result||e.button||pts.size>=2)return;
    const p=point(e);pts.set(e.pointerId,p);canvas.setPointerCapture(e.pointerId);
    if(pts.size===1)drag={anchor:world(p),p,k};
    else{const a=[...pts.values()];drag={span:span(a),anchor:world(mid(a)),k,moved:true}}
  };
  canvas.onpointermove=e=>{
    if(!result||!pts.has(e.pointerId))return;
    const p=point(e);pts.set(e.pointerId,p);
    if(pts.size===2){
      const a=[...pts.values()];zoom(span(a)/drag.span,mid(a),drag.anchor,drag.k);
    }else if(drag.moved||span([drag.p,p])>3){
      drag.moved=true;zoom(1,p,drag.anchor,drag.k);
    }
  };
  canvas.onlostpointercapture=canvas.onpointerup=canvas.onpointercancel=e=>{
    if(!pts.delete(e.pointerId))return;
    if(!drag.moved&&e.type==='pointerup')hit(point(e));
    if(pts.size){const p=[...pts.values()][0];drag={anchor:world(p),p,k,moved:true}}
    else drag=null;
  };
  canvas.onkeydown=e=>{
    const d={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowDown:[0,1],ArrowUp:[0,-1]}[e.key];
    if(!d||!result)return;
    e.preventDefault();fitBox=null;cx+=d[0]*50/k;cy-=d[1]*50/k;draw();
  };
  new ResizeObserver(draw).observe(canvas);
  function display(data,visible,selection,box){
    if(result!==data){
      pts.clear();drag=null;
      if(!data){canvas.height=canvas.width=1;W=H=0;fitBox=null}
    }
    result=data;shown=visible;active=selection;
    if(box){fitBox=box;if(W&&H)place(box)}
    draw();
  }
  return {display,zoom};
};
