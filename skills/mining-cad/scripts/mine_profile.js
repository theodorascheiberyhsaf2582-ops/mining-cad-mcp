// A local normal section. No model writes, DOM lookups, document IDs or external resources.
(function(){
  'use strict';
  const same=(a,b)=>a[0]===b[0]&&a[1]===b[1];
  const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
  const extent=p=>{
    const u=p.map(a=>a[0]),v=p.map(a=>a[1]);
    return [Math.min(...u),Math.min(...v),Math.max(...u),Math.max(...v)];
  };
  // A single checked loop, in millimetres. As in UG-03, accept one closing vertex.
  function read(raw){
    if(!Array.isArray(raw)||raw.length<3||raw.length>1024)return null;
    const points=[];
    for(const p of raw){
      if(!Array.isArray(p)||p.length!==2||!Number.isFinite(p[0])||!Number.isFinite(p[1]))return null;
      points.push(p);
    }
    if(same(points[0],points.at(-1)))points.pop();
    const n=points.length;
    if(n<3||new Set(points.map(p=>p.join(','))).size!==n)return null;
    const box=extent(points),[l,b,r,t]=box;
    const width=(r-l)/1000,height=(t-b)/1000;
    if(!(width>0&&height>0&&Number.isFinite(width*height)))return null;
    // Shift before summing. Reject self-contacts, crossing edges and backtracking.
    const base=[l,b],edges=[];
    let twice=0;
    for(let i=0;i<n;i++){
      const a=points[i],z=points[(i+1)%n],previous=points[(i+n-1)%n];
      if(!cross(previous,a,z)&&(previous[0]-a[0])*(z[0]-a[0])+(previous[1]-a[1])*(z[1]-a[1])>0)return null;
      twice+=cross(base,a,z);
      const left=Math.min(a[0],z[0]),right=Math.max(a[0],z[0]);
      const bottom=Math.min(a[1],z[1]),top=Math.max(a[1],z[1]);
      for(let j=i===n-1?1:0;j<i-1;j++){
        const e=edges[j];
        if(left>e.right||right<e.left||bottom>e.top||top<e.bottom)continue;
        if(cross(a,z,e.a)*cross(a,z,e.z)<=0&&cross(e.a,e.z,a)*cross(e.a,e.z,z)<=0)return null;
      }
      edges.push({a,z,left,right,bottom,top});
    }
    const area=Math.abs(twice)/2e6;
    return area>0&&Number.isFinite(area)?{points,box,width,height,area}:null;
  }
  const valid=m=>Number.isFinite(m)&&m>0&&m<=1e9;
  function anchor(row,original){
    if(row.shape!=='rectangle'||row.equivalent||original.points.length!==4||
       !valid(row.width_m)||!valid(row.height_m))return '';
    const [l,b,r,t]=original.box;
    const near=(a,v)=>Math.abs(a-v)<=Math.max(Math.abs(v)*1e-10,1e-8);
    if(!original.points.every(([x,y])=>(x===l||x===r)&&(y===b||y===t)))return '';
    const w=row.width_m*500,h=row.height_m*500;
    if(!near(l,-w)||!near(r,w))return '';
    if(b===0&&near(t,h*2))return 'floor';
    return near(b,-h)&&near(t,h)?'centre':'';
  }
  const xy=n=>String(+n.toFixed(4));
  const fmt=n=>Math.abs(n)>=1e5||Math.abs(n)>0&&Math.abs(n)<.001?
    n.toExponential(3):n.toFixed(3);
  const signed=n=>(n>0?'+':'−')+fmt(Math.abs(n));
  // A compensating width/height change may leave the area equal up to roundoff.
  const delta=(a,b)=>Math.abs(a-b)<=12*Number.EPSILON*Math.max(a,b)?0:a-b;
  const line=(cls,x,y,X,Y)=>'<line class="mp-'+cls+'" x1="'+xy(x)+'" y1="'+xy(y)+'" x2="'+xy(X)+'" y2="'+xy(Y)+'"/>';
  function dimension(a,b,offset,vertical,value){
    const point=(x,y)=>vertical?[y,x]:[x,y];
    const mid=(a+b)/2,tips=b-a>=12;
    const shaft=(x,y,X,Y)=>line('dim',...point(x,y),...point(X,Y));
    let out=shaft(a,offset,b,offset);
    for(const [x,d] of [[a,1],[b,-1]]){
      const q=x+(tips?1:-1)*d*5;
      out+=shaft(x,offset-15,x,offset+4);
      if(!tips)out+=shaft(x,offset,q,offset);
      out+='<polygon class="mp-arrow" points="'+[point(x,offset),point(q,offset-1.9),point(q,offset+1.9)]
        .map(p=>p.map(xy).join(',')).join(' ')+'"/>';
    }
    const [x,y]=point(Math.min(vertical?87:194,Math.max(vertical?50:51,mid)),offset+11.5);
    const unit=(vertical?'V':'U')+' '+fmt(value);
    const angle=vertical?' transform="rotate(-90 '+xy(x)+' '+xy(y)+')"':'';
    return '<g class="mp-dim-'+(vertical?'v':'u')+'">'+out+
      '<text class="mp-axis" x="'+xy(x)+'" y="'+xy(y+3.5)+'"'+angle+'>'+unit+'</text></g>';
  }
  function drawing(base,now,changed){
    const [l,b,r,t]=extent(base.points.concat(now.points));
    const k=Math.min(193/(r-l),92/(t-b));
    const cx=l+(r-l)/2,cy=b+(t-b)/2;
    const X=u=>111+(u-cx)*k,Y=v=>60-(v-cy)*k;
    const points=p=>p.points.map(([u,v])=>xy(X(u))+','+xy(Y(v))).join(' ');
    const [x0,y0,x1,y1]=now.box;
    const left=X(x0),right=X(x1),top=Y(y1),bottom=Y(y0);
    let svg='<svg class="mp-plot" viewBox="0 0 246 146" aria-hidden="true" focusable="false">'+
      '<polygon class="mp-shape" points="'+points(now)+'"/>';
    if(changed)svg+='<polygon class="mp-saved" points="'+points(base)+'"/>';
    if(l<=0&&r>=0)svg+=line('guide',X(0),Y(t)-6,X(0),Y(b)+5);
    if(b<=0&&t>=0)svg+=line('guide',X(l)-5,Y(0),X(r)+6,Y(0));
    if(l<=0&&r>=0&&b<=0&&t>=0)
      svg+='<circle class="mp-origin" cx="'+xy(X(0))+'" cy="'+xy(Y(0))+'" r="2.6"/>';
    // Both dimension lines stay outside the union when the new outline shrinks.
    const uLine=Y(b)+19,vLine=X(r)+19;
    for(const x of [left,right])svg+=line('witness',x,bottom+2,x,uLine-14);
    for(const y of [top,bottom])svg+=line('witness',right+2,y,vLine-14,y);
    return svg+dimension(left,right,uLine,false,now.width)+dimension(top,bottom,vLine,true,now.height)+'</svg>';
  }
  function field(key,axis,label,value,diff,edit){
    const labelText=label+' '+fmt(value)+' m';
    const head=edit?'<button type="button" class="mp-field" data-profile-field="'+key+
      '" aria-label="修改'+labelText+'" title="定位到'+label+'输入框">':'<span class="mp-field">';
    return head+'<span class="mp-caption">'+label+' · '+axis+'</span><b>'+fmt(value)+' m</b>'+
      (diff?'<span class="mp-delta">'+signed(diff)+' m</span>':'')+(edit?'</button>':'</span>');
  }
  function render(row,options={}){
    const root='<section class="mp-root'+(options.large?' mp-large':'')+'" aria-label="巷道法向断面">';
    const empty=text=>root+'<div class="mp-notice">'+text+'</div></section>';
    if(row?.role==='external')return empty('外部计算边界，无实体巷道断面。');
    if(!row?.section_xy_mm?.length)return empty('未提供法向轮廓，无法绘制断面。');
    const base=read(row.section_xy_mm);
    if(!base)return empty('断面轮廓无效，请核对顶点及顺序。');
    const position=anchor(row,base);
    // The caller also checks model.kind === 'network' and the live editor state.
    const editable=!!position&&options.editable===true;
    let now=base,warning='';
    if(editable&&!options.held){
      const {width=row.width_m,height=row.height_m}=options;
      if(options.invalid||!valid(width)||!valid(height)||!(width*height>1e-12)){
        warning='请核对宽高输入，当前显示本版断面。';
      }else if(delta(width,row.width_m)||delta(height,row.height_m)){
        const w=width*500,h=height*500,low=position==='floor'?0:-h,high=position==='floor'?h*2:h;
        now=read([[-w,low],[w,low],[w,high],[-w,high]]);
        if(!now){now=base;warning='无法预览该尺寸，当前显示本版断面。';}
      }
    }
    const changed=base!==now;
    const status=options.held?'本版原值':changed?'输入预览':warning?'本版原值':editable?'本版':'只读';
    const dw=changed?delta(now.width,row.width_m):0,dh=changed?delta(now.height,row.height_m):0;
    const da=changed?delta(now.area,base.area):0;
    const scale=Math.min(193/Math.max(now.width,base.width),92/Math.max(now.height,base.height));
    const tiny=scale*Math.min(now.width,base.width,now.height,base.height)<3;
    const note=warning||(row.equivalent?'按原轮廓计算，等效通风宽高不代表开挖尺寸。':
      options.editable&&!position?'仅展示原轮廓，无法确认矩形轴位或尺寸。':'');
    return root+'<div class="mp-head"><strong>法向断面</strong><span class="mp-state">'+status+'</span></div>'+
      '<div class="mp-stage">'+(tiny?'<span class="mp-thin">轮廓比例过于悬殊，仅列尺寸与面积。</span>':drawing(base,now,changed))+'</div>'+
      '<div class="mp-fields">'+field('width_m','U','宽',now.width,dw,editable)+field('height_m','V','高',now.height,dh,editable)+'</div>'+
      '<div class="mp-area"><span>'+(changed?'输入轮廓面积':'轮廓面积')+'</span><b>'+fmt(now.area)+' m²</b>'+
      (da?'<span class="mp-delta">'+signed(da)+' m²</span>':'')+'</div>'+
      (changed?'<div class="'+(tiny?'mp-notice':'mp-key')+'">'+(tiny?'':'<span>输入轮廓</span>')+
        '<span>本版轮廓 '+fmt(base.area)+' m²</span></div>':'')+
      (note?'<div class="mp-notice">'+note+'</div>':'')+'</section>';
  }
  window.MineProfile={render};
})();
