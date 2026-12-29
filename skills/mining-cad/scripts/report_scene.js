/* Interactive view of the verified report geometry. Keep source ENZ doubles until recentering. */
(()=>{
'use strict';
const T=window.THREE,limit=(x,a,b)=>Math.max(a,Math.min(x,b));
const pair=(p,q,fn)=>p.map((v,i)=>fn(v,q[i]));
function box(list){
  const lo=[Infinity,Infinity,Infinity],hi=lo.map(x=>-x);
  for(const p of list)for(let i=0;i<3;i++){lo[i]=Math.min(lo[i],p[i]);hi[i]=Math.max(hi[i],p[i]);}
  return {lo,hi,mid:pair(lo,hi,(a,b)=>(a+b)/2),diag:Math.hypot(...pair(lo,hi,(a,b)=>a-b))||1};
}
const kinds={
  solid:['井巷实体','#38cbbb'],axis:['中心线','#98f4ec'],node:['节点与断面','#b8c9fe'],
  ore:['矿石块','#f0af52'],rock:['围岩块','#aeb6cd'],stope:['采场','#ec8565'],
  edge:['矿界','#adbec7'],section:['剖面参考','#8fabd4'],other:['其余图层','#8bc1ed']
};
function kind(layer){
  const n=layer.toUpperCase().replace(/^U_/,'');
  if(n.includes('UG_SOL'))return 'solid';
  if(/^(ACCESS|DRIFT_)/.test(n))return 'axis';
  if(/^ST_/.test(n))return 'stope';
  if(/^UG_/.test(n))return 'node';
  if(/WASTE/.test(n))return 'rock';
  if(/ORE/.test(n))return 'ore';
  if(/BOUND/.test(n))return 'edge';
  return /^(SEC|AA_|BB_)/.test(n)?'section':'other';
}
const clip=x=>x>=0&&x<=1;
function visibleLines(g,points,closed,depth){
  if(!points.length)return;
  if(depth){
    const stop=points.length-(closed?0:1);
    for(let i=0;i<stop;i++){
      for(const [a,b] of depth.runs(points[i],points[i+1]||points[0])){
        g.moveTo(a[0],a[1]);g.lineTo(b[0],b[1]);
      }
    }
    return;
  }
  g.moveTo(points[0][0],points[0][1]);
  for(let i=1;i<points.length;i++)g.lineTo(points[i][0],points[i][1]);
  if(closed)g.closePath();
}
function faceColor(a,b,c,rgb,s){
  const u=b[0]-a[0],v=b[1]-a[1],d=(b[2]-a[2])*s;
  const x=c[0]-a[0],y=c[1]-a[1],z=(c[2]-a[2])*s;
  const nx=v*z-d*y,ny=d*x-u*z,nz=u*y-v*x;
  const facing=Math.sign(nz)/(Math.hypot(nx,ny,nz)||1);
  const light=.78+.3*Math.max(-.28,(-.32*nx-.7*ny+.6*nz)*facing);
  return rgb.map(value=>value*light);
}
class ReportView extends window.MineView.View{
  constructor(el,data,onInfo,styles=null){
    super(el,()=>{});
    this.clear();this.kind='report';this.model=data;this.onInfo=onInfo;
    this.canvas.setAttribute('aria-label','报告成果三维核对。拖动旋转，滚轮缩放，点选图元读取范围。');
    const all=[];
    this.groups=new Map();
    for(const row of data.layers){
      const key=styles?row.layer:kind(row.layer),style=(styles||kinds)[key];
      if(!this.groups.has(key))this.groups.set(key,{key,name:style[0],color:style[1],items:[]});
      const group=this.groups.get(key);
      const put=(points,faces,closed,meta=null)=>{
        if(!points.length)return;
        const item={key,layer:row.layer,points,faces,meta:meta||row.object,closed,num:group.items.length+1,src:row.scene,displayName:row.displayName,roadway:!!row.airwayIds?.length};
        all.push(item);group.items.push(item);
      };
      for(const [closed,points] of row.paths)put(points,null,closed);
      row.solids.forEach(([points,faces],i)=>put(points,faces,false,row.properties?.[i]));
    }
    this.origin=box(all.flatMap(q=>[box(q.points).lo,box(q.points).hi])).mid;
    for(const item of all){
      item.world=box(item.points);
      item.p=item.points.map(p=>pair(p,this.origin,(a,b)=>a-b));
      item.bounds=box(item.p);
    }
    this.bounds=box(all.flatMap(o=>[o.bounds.lo,o.bounds.hi]));
    this.layers={};
    for(const [key,group] of this.groups){
      const muted=['section','edge'].includes(key);
      this.layers[key]=!muted||!all.some(o=>!['section','edge'].includes(o.key));
      this.materials(group);
    }
    this.chosen=null;
    this.mode='iso';this.pitch=.44;this.yaw=-1.09;
    this.fit();
  }
  materials(group){
    const {key,color}=group;
    const verts=[],tri=[],line=[];
    for(const item of group.items){
      if(item.faces){
        const offset=verts.length/3;
        for(const p of item.p)verts.push(...p);
        for(const t of item.faces)tri.push(t[0]+offset,t[1]+offset,t[2]+offset);
      }else{
        for(let i=1;i<item.p.length;i++)line.push(...item.p[i-1],...item.p[i]);
        if(item.closed)line.push(...item.p.at(-1),...item.p[0]);
      }
    }
    if(verts.length){
      const obj=this.mesh(verts,tri,color,key);
      if(obj){
        const raw=['rock','ore'].includes(key),stope=key==='stope',layered=this.model.scene==='overlay';
        const alpha=raw && layered ? .23 : stope ? (layered ? .3 : .64) : 1;
        if(alpha<1){
          obj.material.transparent=true;obj.material.opacity=alpha;obj.material.depthWrite=false;
          obj.material.side=T.FrontSide;
        }
        if(tri.length<160000){
          const edges=new T.EdgesGeometry(obj.geometry,16);
          this.track(new T.LineSegments(edges,new T.LineBasicMaterial({color,transparent:true,opacity:raw ? .68 : .79,depthWrite:false})),key);
        }
      }
    }
    this.line(line,color,.92,key);
  }
  fit(){
    if(!this.model)return;
    const pts=[];
    for(const [k,g] of this.groups)if(this.layers[k])for(const item of g.items)for(const v of item.p)pts.push(...v);
    if(!pts.length){this.draw();return;}
    this.verts=pts;super.fit();
  }
  focus(){
    if(!this.chosen)return this.fit();
    const b=this.chosen.bounds;
    this.fitted=false;this.centre=b.mid;
    const inset=this.cad?.inset?.()||0;
    this.s=Math.min(this.w-Math.abs(inset),this.h)*.68/Math.max(1,b.diag);
    if(inset)this.centre=this.centre.map((v,i)=>v+this.right[i]*inset/(2*this.s));
    this.draw();
  }
  toggle(key,on){
    if(!this.groups.has(key))return;
    if(this.cad?.keyFor?.(key))return this.cad.layers([[key,on]]);
    this.layer(key,on);
    if(!on&&this.chosen?.key===key)this.select(null);
    if(this.fitted)this.fit();else this.draw();
  }
  select(item,hits=[],through=false){
    this.chosen=item;this.lensPicked=!!item&&through;this.selectedStack=item?hits.slice():[];
    if(item)this.cad?.selected(this.cad.keyFor(item.key));
    this.onInfo(item,hits);this.onCutSelection?.();
    this.draw();
  }
  part(item){
    if(this.cutPeek)return window.MineCut.visiblePart(item,this.cutPeek.c,this.cutPeek.cache);
    return this.cutPlane?window.MineCut.visiblePart(item,this.cutPlane,this.cutCache):item;
  }
  retains(item){
    return !this.cutPlane||(item.related||[item]).some(o=>!!this.part(o));
  }
  setPlane(c){
    if(this.gpu){
      const normal=[0,0,0];
      if(c)normal[c.axis]=c.sign;
      this.gpu.clippingPlanes=c?[new T.Plane(new T.Vector3(...normal),-c.sign*c.offset)]:[];
    }
  }
  peek(active){
    this.cutPeek=active?this.cutPin:null;
    this.setPlane(this.cutPeek?.c||this.cutPlane);this.draw();
  }
  slice(c){
    this.cutPeek=null;this.cutPlane=c;this.cutCache=new Map();this.setPlane(c);
    if(this.chosen&&!this.retains(this.chosen))this.select(null);
    this.onSlice?.();
    this.draw();
  }
  drawCut(g,except){
    if(!except)this.checkCutFace?.();
    const c=this.cutPeek?.c||this.cutPlane;
    if(c&&!this.cutPeek&&!except)window.MineCut.ghost(this,g);
    if(!c||!this.cutGuide)return;
    const a=(c.axis+1)%3,b=(c.axis+2)%3;
    const {lo,hi}=this.bounds;
    g.save();
    // Never show a rim through the side that is still in front of it.
    if(this.eye[c.axis]*c.sign<-1e-5){
      for(const [id,group] of this.groups)if(this.layers[id]&&!except?.has(id)){
        let marked=false;
        g.beginPath();
        for(const item of group.items){
          if(!item.faces)continue;
          for(const [v,w] of this.part(item)?.cuts||[]){
            const p=this.at(v),q=this.at(w);
            g.moveTo(p[0],p[1]);g.lineTo(q[0],q[1]);marked=true;
          }
        }
        if(marked){
          g.globalAlpha=this.xray?.has(id)?.26:.94;
          g.strokeStyle='#122333';g.lineWidth=2.85;g.stroke();
          g.strokeStyle=group.color;g.lineWidth=1.5;g.stroke();
        }
      }
    }
    g.beginPath();
    for(const [i,j] of [[0,0],[1,0],[1,1],[0,1]]){
      const p=[0,0,0];
      p[c.axis]=c.offset;p[a]=i?hi[a]:lo[a];p[b]=j?hi[b]:lo[b];
      const q=this.at(p);
      if(!i&&!j)g.moveTo(q[0],q[1]);else g.lineTo(q[0],q[1]);
    }
    g.closePath();g.setLineDash([]);g.globalAlpha=.91;
    g.lineWidth=2.6;g.strokeStyle='#0d2836';g.stroke();
    g.lineWidth=1.2;g.strokeStyle=this.cutPeek?'#ded0ff':'#89f5df';g.stroke();g.restore();
  }
  canPick(key){
    return !!this.layers[key]&&!this.xray?.has(key)&&!this.cad?.locked(this.cad.keyFor(key));
  }
  // Keep the nearest triangle per object, never one duplicate per triangle.
  // In the temporary underground view a roadway face takes precedence over
  // reference contours projected across it. A near miss stays a near miss.
  hits(x,y,except){
    const hits=[];
    for(const [key,g] of this.groups)if(!except?.has(key)&&this.canPick(key))for(const item of g.items){
      const mid=this.at(item.bounds.mid),radius=item.bounds.diag*this.s*.5+10;
      if(Math.hypot(x-mid[0],y-mid[1])>radius)continue;
      const piece=this.part(item);
      if(!piece)continue;
      const pts=piece.edges?.length?null:piece.p.map(p=>this.at(p));
      if(piece.faces){
        let z=-Infinity;
        for(const [i,j,k] of piece.faces){
          const a=pts[i],b=pts[j],c=pts[k],dx=x-a[0],dy=y-a[1],
            u=b[0]-a[0],v=b[1]-a[1],s=c[0]-a[0],t=c[1]-a[1],d=u*t-v*s;
          if(Math.abs(d)<1e-8)continue;
          const h=(dx*t-dy*s)/d,f=(u*dy-v*dx)/d;
          if(!clip(h)||!clip(f)||!clip(h+f))continue;
          const pz=(1-h-f)*a[2]+h*b[2]+f*c[2];
          if(pz>z)z=pz;
        }
        if(z>-Infinity)hits.push({item,rank:1,score:-z});
      }else{
        let near=10;
        const test=(a,b)=>{
          const u=b[0]-a[0],v=b[1]-a[1];
          const q=limit(((x-a[0])*u+(y-a[1])*v)/(u*u+v*v||1),0,1);
          const d=Math.hypot(a[0]+q*u-x,a[1]+q*v-y);
          if(d<near)near=d;
        };
        if(piece.edges?.length)for(const [a,b] of piece.edges)test(this.at(a),this.at(b));
        else for(let i=0;i<pts.length;i++)test(pts[i],pts[i+1]||(item.closed?pts[0]:pts[i]));
        if(near<10)hits.push({item,rank:near<3?0:2,score:near});
      }
    }
    if(this.xray||except)for(const h of hits)if(h.item.roadway&&h.rank<2)h.rank-=2;
    return hits.sort((a,b)=>a.rank-b.rank||a.score-b.score).map(h=>h.item);
  }
  pick(x,y,ctrl=false,cycle=false){
    const hits=this.hits(x,y);
    const index=cycle&&hits.length?(hits.indexOf(this.chosen)+1)%hits.length:0;
    this.select(hits[index]||null,hits);
  }
  fallback(g,except){
    // Match WebGL depth ordering in Canvas mode even when an airway crosses
    // the large triangles of a surrounding ore body. Reuse one pixel buffer.
    const {w,h}=this,ratio=limit(Math.max(1,g.getTransform().a),1,2);
    const key=[w,h,ratio].join('/');
    if(key!==this.rasterKey){
      this.depth=window.MineDepth.create(w,h,ratio);
      this.rasterKey=key;
      const raw=this.surface=document.createElement('canvas');
      raw.width=this.depth.width;raw.height=this.depth.height;
      this.image=new ImageData(this.depth.rgba,raw.width,raw.height);
    }else this.depth.reset();
    const depth=this.depth,mixed=[],wires=[];
    for(const [id,group] of this.groups)if(this.layers[id]&&!except?.has(id)){
      const style=this.stageLooks?.get(id)||this.cad?.byLayer?.(id)||{},n=parseInt(group.color.slice(1),16);
      const rgb=[(n>>16)&255,(n>>8)&255,n&255];
      const overlay=this.model.scene==='overlay';
      const alpha=style.opacity===undefined?(id==='stope'?(overlay?.3:.64):overlay&&['rock','ore'].includes(id)?.23:1):style.opacity*.01;
      if(!(alpha>0))continue;
      for(const item of group.items){
        if(!item.faces)continue;
        const part=this.part(item);if(!part)continue;
        const points=part.p.map(v=>this.at(v));
        if(style.wire){wires.push([part,points,group.color,alpha]);continue;}
        for(const [i,j,k] of part.faces){
          const a=points[i],b=points[j],c=points[k];
          if(Math.max(a[0],b[0],c[0])<0||Math.min(a[0],b[0],c[0])>w||
             Math.max(a[1],b[1],c[1])<0||Math.min(a[1],b[1],c[1])>h)continue;
          const color=faceColor(a,b,c,rgb,this.s);
          if(alpha>=1)depth.fill(a,b,c,color);
          else mixed.push([(a[2]+b[2]+c[2])/3,a,b,c,color,alpha]);
        }
      }
    }
    mixed.sort((a,b)=>a[0]-b[0]);
    for(const [,a,b,c,color,alpha] of mixed)depth.fill(a,b,c,color,alpha);
    this.surface.getContext('2d').putImageData(this.image,0,0);
    g.drawImage(this.surface,0,0,w,h);
    g.save();g.lineWidth=.86;
    for(const [part,points,color,alpha] of wires){
      g.strokeStyle=color;g.globalAlpha=alpha;g.beginPath();
      for(const [i,j,k] of part.faces)visibleLines(g,[points[i],points[j],points[k]],true,depth);
      g.stroke();
    }
    g.restore();
  }
  ink(g,except){
    const depth=this.gpu&&!this.lost?null:this.depth;
    const lines=(p,closed)=>visibleLines(g,p,closed,depth);
    g.save();
    for(const [key,group] of this.groups)if(this.layers[key]&&!except?.has(key)){
      const style=this.stageLooks?.get(key)||this.cad?.byLayer?.(key)||{};
      g.globalAlpha=(style.opacity??100)/100;
      g.strokeStyle=group.color;g.fillStyle=group.color;g.lineWidth=style.width||(key==='axis'?2:1.15);
      for(const item of group.items){
        if(item.faces)continue;
        const piece=this.part(item);
        if(!piece)continue;
        if(piece.p.length===1){
          const p=this.at(piece.p[0]);if(depth&&!depth.visible(p))continue;
          g.beginPath();g.arc(p[0],p[1],2.7,0,2*Math.PI);g.fill();
        }else if(!this.gpu||this.lost||key==='axis'||style.width){
          g.beginPath();
          if(piece.edges)for(const edge of piece.edges)lines(edge.map(v=>this.at(v)),false);
          else lines(piece.p.map(v=>this.at(v)),item.closed);
          g.stroke();
        }
      }
    }
    g.globalAlpha=1;this.drawCut(g,except);g.restore();
  }
  outline(g,item,withLabel,color){
    const lines=(p,closed)=>visibleLines(g,p,closed);
    g.save();
    g.lineJoin='round';g.lineCap='round';g.beginPath();
    const clipped=[];
    for(const original of item.related||[item]){
      const part=this.part(original);
      if(!part)continue;
      if(this.cutPlane)for(const v of part.p)clipped.push(v);
      const points=part.p.map(v=>this.at(v));
      if(part.faces){
        const edges=window.MineContour.edges(points,part.faces);
        for(const [a,b] of edges)lines([points[a],points[b]],false);
      }
      else if(part.edges?.length)for(const edge of part.edges)lines(edge.map(v=>this.at(v)),false);
      else if(points.length===1){
        const [x,y]=points[0];g.moveTo(x+5,y);g.arc(x,y,5,0,2*Math.PI);
      }else lines(points,part.closed);
    }
    g.strokeStyle='#132431';g.lineWidth=3.4;g.stroke();
    if(withLabel&&this.lensPicked&&!this.xray)g.setLineDash([6,3]);
    g.strokeStyle=color;g.lineWidth=1.7;g.stroke();g.setLineDash([]);
    if(withLabel){
      const mid=this.at(clipped.length?box(clipped).mid:item.bounds.mid);
      g.font='600 12px "Segoe UI","Microsoft YaHei UI",sans-serif';g.textAlign='center';
      g.fillStyle='#ffe0a5';g.strokeStyle='#10232d';g.lineWidth=4;
      const label=item.displayName||item.meta?.id||item.layer+'  ·  '+item.num;
      const max=Math.max(24,this.w-30),edge=Math.min(max,g.measureText(label).width)*.5+6;
      const x=limit(mid[0],edge,this.w-edge),y=limit(mid[1]-23,48,this.h-22);
      g.strokeText(label,x,y,max);g.fillText(label,x,y,max);
    }
    g.restore();
  }
  annotate(g){
    this.ink(g);
    if(this.chosen&&!this.cutPeek)this.outline(g,this.chosen,!this.lens?.active,'#ffc367');
    this.lens?.redraw();
  }
  dispose(){
    this.marks?.dispose();this.marks=null;
    this.lens?.dispose();this.lens=null;
    this.image=this.surface=this.depth=this.rasterKey=null;
    this.disposeCut?.();this.cutCache=null;this.onSlice=null;
    this.turn?.bar.remove();this.resize.disconnect();
    this.clear();
    cancelAnimationFrame(this.requested);
    this.gpu?.dispose();this.gpu?.forceContextLoss();
    this.el.replaceChildren();
  }
}
window.MineReportView=ReportView;
})();
