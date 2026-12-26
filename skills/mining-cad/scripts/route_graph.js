/* Coordinates stay in the project frame. The sketch owns copies, never edits a model row. */
'use strict';
window.MineRouteGraph=(model,session)=>{
  const refs=new Map(), origin=new Map(), edges=new Map(), outside=new Set();
  const idName=id=>'V'+String(id).padStart(3,'0');
  const check=(ok,msg)=>{if(!ok)throw Error(msg);};
  const tol=1e-7, close=(x,y)=>Math.abs(x-y)<=Math.max(1e-11,Math.max(Math.abs(x),Math.abs(y))*1e-10);
  const distance=(x,y)=>Math.hypot(...x.map((v,i)=>v-y[i]));
  const valid=x=>Number.isFinite(x)&&Math.abs(x)<=1e9;
  const ids=[...model.segments].sort((a,b)=>a.airway_id-b.airway_id);
  for(const row of ids){
    const id=row.airway_id;
    check(!edges.has(id),'井巷编号重复。');
    edges.set(id,row);
    if(row.role==='external'||(session.example==='yunxiu_air'&&[239,240,241].includes(id)))outside.add(id);
    for(const k of ['start','end']){
      const n=row[k+'_node'],p=row[k+'_m'],other=row[k==='start'?'end_node':'start_node'];
      check(typeof n==='string'&&p?.length===3&&p.every(valid),'缺少节点的三维坐标。');
      if(!origin.has(n)){origin.set(n,p.slice());refs.set(n,[]);}
      check(distance(origin.get(n),p)<=tol,'相连井巷端点不一致，请复核封存工程。');
      refs.get(n).push({other,id,key:k+'_m'});
    }
  }
  const allowed=n=>refs.get(n)?.some(v=>!outside.has(v.id));
  const leg=(u,v)=>{
    const pool=refs.get(u)?.filter(s=>s.other===v)||[];
    check(pool.length===1,'两个节点之间没有唯一的直接连接。');
    return pool[0].id;
  };
  function from(edits){
    const pts=new Map(origin),dim=new Map();
    for(const e of edits){
      const {airway_id:i,field:k,value:x}=e;
      const r=edges.get(i);
      check(r&&!outside.has(i),'外部风路不参与井巷改线。');
      if(k==='start_m'||k==='end_m'){
        check(Array.isArray(x)&&x.length===3&&x.every(valid),'坐标超出可用范围。');
        pts.set(r[k==='start_m'?'start_node':'end_node'],x.slice());
      }else{
        check(['width_m','height_m'].includes(k)&&valid(x)&&x>0,'断面值无效。');
        if(!dim.has(i))dim.set(i,[r.width_m,r.height_m]);
        dim.get(i)[k==='width_m'?0:1]=x;
      }
    }
    return {pts,dim};
  }
  function list(view){
    const edits=[],changed=[],resized=[],affected=new Set();
    for(const [n,x] of view.pts){
      const a=origin.get(n);
      check(a&&x.length===3&&x.every(valid),'请填写有效的东、北和高程数值。');
      if(distance(a,x)<=tol)continue;
      const row=refs.get(n).find(v=>!outside.has(v.id));
      check(row,'仅接入外部风路的节点不可改线。');
      changed.push(n);
      edits.push({airway_id:row.id,field:row.key,value:x.slice()});
      for(const e of refs.get(n))affected.add(e.id);
    }
    for(const [i,wh] of [...view.dim].sort(([a],[b])=>a-b)){
      let touched=false;
      ['width_m','height_m'].forEach((k,j)=>{
        if(!close(wh[j],edges.get(i)[k])){
          edits.push({airway_id:i,field:k,value:wh[j]});touched=true;
        }
      });
      if(touched){affected.add(i);resized.push(i);}
    }
    check(edits.length<=250,'一次只支持 250 项改动，请分次复核。');
    return {edits,changed,resized,affected};
  }
  function move(base,nodes,offset){
    const pts=new Map(base.pts);
    for(const n of nodes){
      check(allowed(n),'不能移动独立的外部边界节点。');
      const p=pts.get(n).map((a,i)=>offset[i]?a+offset[i]:a);
      check(p.every(valid),'坐标超出可用范围。');
      pts.set(n,p);
    }
    return {pts,dim:base.dim};
  }
  function measure(a,b){
    const run=Math.hypot(b[0]-a[0],b[1]-a[1]);
    const dz=b[2]-a[2];
    const az=run<1e-5?null:(Math.atan2(b[0]-a[0],b[1]-a[1])*180/Math.PI+360)%360;
    return {run,dz,len:Math.hypot(run,dz),grade:run<1e-5?null:dz*100/run,az};
  }
  function path(nodes,view){
    const legs=[],stations=new Map([[nodes[0],0]]);
    let chain=0,run=0;
    for(let j=1;j<nodes.length;j++){
      const a=nodes[j-1],b=nodes[j],id=leg(a,b),r=edges.get(id);
      const m=measure(view.pts.get(a),view.pts.get(b));
      legs.push({...m,a,b,id,wh:view.dim.get(id)||[r.width_m,r.height_m]});
      chain+=m.len;run+=m.run;stations.set(b,run);
    }
    const rise=view.pts.get(nodes[nodes.length-1])[2]-view.pts.get(nodes[0])[2];
    const grade=legs.length&&legs.every(s=>s.grade!=null)?rise*100/run:null;
    return {legs,stations,run,chain,rise,grade};
  }
  return {from,list,move,path,check,allowed,valid,leg,measure,refs,origin,edges,outside,idName};
};
