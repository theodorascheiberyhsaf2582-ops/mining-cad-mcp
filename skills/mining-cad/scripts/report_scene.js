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
        const item={key,layer:row.layer,points,faces,meta:meta||row.object,closed,num:group.items.length+1,src:row.scene};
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
    this.s=Math.min(this.w,this.h)*.68/Math.max(1,b.diag);
    this.draw();
  }
  toggle(key,on){
    if(!this.groups.has(key))return;
    this.layer(key,on);
    if(!on&&this.chosen?.key===key)this.select(null);
    this.fit();
  }
  select(item){
    this.chosen=item;
    this.onInfo(item);
    this.draw();
  }
  pick(x,y){
    let near=10,pick=null,z=-Infinity,hit=null;
    for(const [key,g] of this.groups)if(this.layers[key])for(const item of g.items){
      const mid=this.at(item.bounds.mid),radius=item.bounds.diag*this.s*.5+10;
      if(Math.hypot(x-mid[0],y-mid[1])>radius)continue;
      const pts=item.p.map(p=>this.at(p));
      if(item.faces){
        for(const [i,j,k] of item.faces){
          const a=pts[i],b=pts[j],c=pts[k],dx=x-a[0],dy=y-a[1],
            u=b[0]-a[0],v=b[1]-a[1],s=c[0]-a[0],t=c[1]-a[1],d=u*t-v*s;
          if(Math.abs(d)<1e-8)continue;
          const h=(dx*t-dy*s)/d,f=(u*dy-v*dx)/d;
          if(!clip(h)||!clip(f)||!clip(h+f))continue;
          const pz=(1-h-f)*a[2]+h*b[2]+f*c[2];
          if(pz>z){hit=item;z=pz;}
        }
      }else{
        for(let i=0;i<pts.length;i++){
          const a=pts[i],b=pts[i+1]||(item.closed?pts[0]:a),u=b[0]-a[0],v=b[1]-a[1];
          const q=limit(((x-a[0])*u+(y-a[1])*v)/(u*u+v*v||1),0,1);
          const d=Math.hypot(a[0]+q*u-x,a[1]+q*v-y);
          if(d<near){near=d;pick=item;}
        }
      }
    }
    this.select(near<3?pick:hit||pick);
  }
  fallback(g){
    const list=[];
    for(const [key,group] of this.groups)if(this.layers[key])for(const item of group.items){
      if(!item.faces)continue;
      const p=item.p.map(v=>this.at(v));
      for(const [i,j,k] of item.faces){
        const a=p[i],b=p[j],c=p[k];
        if(Math.max(a[0],b[0],c[0])<0||Math.min(a[0],b[0],c[0])>this.w||
           Math.max(a[1],b[1],c[1])<0||Math.min(a[1],b[1],c[1])>this.h)continue;
        list.push([(a[2]+b[2]+c[2])/3,a,b,c,group]);
      }
    }
    list.sort((a,b)=>a[0]-b[0]);
    for(const [,a,b,c,q] of list){
      const thin=this.model.scene==='overlay'&&['rock','ore','stope'].includes(q.key);
      g.beginPath();g.moveTo(a[0],a[1]);g.lineTo(b[0],b[1]);g.lineTo(c[0],c[1]);g.closePath();
      g.fillStyle=q.color+(thin?'25':q.key==='stope'?'66':'d5');g.fill();
      g.strokeStyle=q.color+(thin?'82':'cc');g.lineWidth=.6;g.stroke();
    }
  }
  annotate(g){
    const lines=(p,closed)=>{
      g.moveTo(p[0][0],p[0][1]);
      for(let i=1;i<p.length;i++)g.lineTo(p[i][0],p[i][1]);
      if(closed)g.closePath();
    };
    g.save();
    for(const [key,group] of this.groups)if(this.layers[key]){
      g.strokeStyle=group.color;g.fillStyle=group.color;g.lineWidth=key==='axis'?2:1.15;
      for(const item of group.items){
        if(item.faces)continue;
        if(item.p.length===1){
          const p=this.at(item.p[0]);g.beginPath();g.arc(p[0],p[1],2.7,0,2*Math.PI);g.fill();
        }else if(!this.gpu||this.lost||key==='axis'){
          g.beginPath();lines(item.p.map(v=>this.at(v)),item.closed);g.stroke();
        }
      }
    }
    if(this.chosen){
      const item=this.chosen,points=item.p.map(v=>this.at(v));
      g.strokeStyle='#fff7c8';g.lineWidth=1.9;g.beginPath();
      if(item.faces){for(const [a,b,c] of item.faces)lines([points[a],points[b],points[c]],true);}
      else lines(points,item.closed);
      g.stroke();
      const mid=this.at(item.bounds.mid);
      g.font='600 12px "Segoe UI","Microsoft YaHei UI",sans-serif';g.textAlign='center';
      g.fillStyle='#fffad0';g.strokeStyle='#10232d';g.lineWidth=4;
      const label=item.meta?.id||item.layer+'  ·  '+item.num,x=limit(mid[0],75,this.w-75),y=limit(mid[1]-23,38,this.h-20);
      g.strokeText(label,x,y);g.fillText(label,x,y);
    }
    g.restore();
  }
  dispose(){
    this.turn?.bar.remove();this.resize.disconnect();
    this.clear();
    cancelAnimationFrame(this.requested);
    this.gpu?.dispose();this.gpu?.forceContextLoss();
    this.el.replaceChildren();
  }
}
window.MineReportView=ReportView;
})();
