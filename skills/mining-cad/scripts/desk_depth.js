/* Orthographic Canvas depth pass. Inputs and returned line segments use CSS pixels. */
(()=>{
'use strict';
const valid=p=>p&&Number.isFinite(p[0])&&Number.isFinite(p[1])&&Number.isFinite(p[2]);
const bound=(v,n)=>Math.max(0,Math.min(v,n));
function create(w,h,ratio=1){
  if(!(w>=1&&h>=1&&Number.isFinite(w+h)))w=h=1;
  const scale=Math.min(Math.max(1,+ratio||1),2,Math.sqrt(3000000/w/h),16384/Math.max(w,h));
  const width=Math.max(1,Math.floor(w*scale)),height=Math.max(1,Math.floor(h*scale));
  const sx=width/w,sy=height/h,n=width*height,rgba=new Uint8ClampedArray(n*4);
  const z=new Float32Array(n).fill(-Infinity),gx=new Float32Array(n),gy=new Float32Array(n);
  function fill(a,b,c,rgb,alpha=1){
    if(!valid(a)||!valid(b)||!valid(c)||!valid(rgb)||!(alpha>0&&alpha<=1))return;
    if(a[1]>b[1])[a,b]=[b,a];
    if(b[1]>c[1])[b,c]=[c,b];
    if(a[1]>b[1])[a,b]=[b,a];
    const x=a[0]*sx,y=a[1]*sy,X=b[0]*sx,Y=b[1]*sy,U=c[0]*sx,V=c[1]*sy;
    const stop=Math.min(height,Math.ceil(V-.5)),start=Math.max(0,Math.ceil(y-.5));
    if(start>=stop||Math.max(x,X,U)<.5||Math.min(x,X,U)>=width)return;
    const det=(X-x)*(V-y)-(Y-y)*(U-x),db=b[2]-a[2],dc=c[2]-a[2];
    const dx=(db*(V-y)-dc*(Y-y))/det,dy=((X-x)*dc-(U-x)*db)/det;
    if(Math.abs(det)<1e-12||!Number.isFinite(det+dx+dy))return;
    // Half-open spans at pixel centers: adjoining transparent faces share no samples.
    const ac=(U-x)/(V-y),ab=(X-x)/(Y-y),bc=(U-X)/(V-Y);
    for(let j=start;j<stop;j++){
      const t=j+.5,l=x+(t-y)*ac,r=t<Y?x+(t-y)*ab:X+(t-Y)*bc;
      const first=Math.max(0,Math.ceil(Math.min(l,r)-.5)),last=Math.min(width,Math.ceil(Math.max(l,r)-.5));
      let depth=a[2]+dx*(first+.5-x)+dy*(t-y);
      for(let i=j*width+first,end=j*width+last;i<end;i++,depth+=dx){
        if(depth<z[i])continue;
        const k=4*i;
        if(alpha===1){
          z[i]=depth;gx[i]=dx;gy[i]=dy;
          rgba[k]=rgb[0];rgba[k+1]=rgb[1];rgba[k+2]=rgb[2];rgba[k+3]=255;
        }else{
          const back=rgba[k+3]*(1-alpha)/255,out=alpha+back;
          for(let m=k;m<k+3;m++)rgba[m]=(alpha*rgb[m-k]+back*rgba[m])/out;
          rgba[k+3]=255*out;
        }
      }
    }
  }
  // Evaluate the winning plane at the line, not the pixel center. Allow Float32 rounding.
  function gap(i,j,x,y,d){
    const k=j*width+i;
    return d-z[k]-gx[k]*(x-i-.5)-gy[k]*(y-j-.5)
      +2e-7*(1+Math.abs(z[k])+Math.abs(gx[k])+Math.abs(gy[k]));
  }
  function visible(p){
    if(!valid(p))return false;
    const x=p[0]*sx,y=p[1]*sy;
    return x>=0&&x<width&&y>=0&&y<height&&gap(Math.floor(x),Math.floor(y),x,y,p[2])>=0;
  }
  function runs(a,b){
    const out=[];
    if(!valid(a)||!valid(b))return out;
    let lo=0,hi=1;
    for(let k=0;k<2;k++){
      const limit=k?h:w,d=b[k]-a[k];
      if(!d){if(a[k]<0||a[k]>=limit)return out;continue;}
      const u=-a[k]/d,v=(limit-a[k])/d;
      lo=Math.max(lo,Math.min(u,v));hi=Math.min(hi,Math.max(u,v));
    }
    if(!(lo<hi))return out;
    const x=bound((a[0]+lo*(b[0]-a[0]))*sx,width),y=bound((a[1]+lo*(b[1]-a[1]))*sy,height);
    const dx=bound((a[0]+hi*(b[0]-a[0]))*sx,width)-x,dy=bound((a[1]+hi*(b[1]-a[1]))*sy,height)-y;
    const d=a[2]+lo*(b[2]-a[2]),dz=(hi-lo)*(b[2]-a[2]);
    if((!dx&&!dy)||!Number.isFinite(x+y+dx+dy+d+dz))return out;
    const point=t=>[(x+t*dx)/sx,(y+t*dy)/sy,d+t*dz];
    let open=null;
    function close(t){
      if(open!==null&&open<t)out.push([point(open),point(t)]);
      open=null;
    }
    // Walk each crossed pixel once. Within it the signed depth difference is linear.
    const ax=Math.sign(dx),ay=Math.sign(dy);
    let i=ax<0?Math.ceil(x)-1:Math.floor(x),j=ay<0?Math.ceil(y)-1:Math.floor(y);
    for(let t=0;t<1&&i>=0&&j>=0&&i<width&&j<height;){
      const tx=ax?(i+(ax>0)-x)/dx:Infinity,ty=ay?(j+(ay>0)-y)/dy:Infinity;
      const u=Math.min(tx,ty,1);
      const p=gap(i,j,x+t*dx,y+t*dy,d+t*dz),q=gap(i,j,x+u*dx,y+u*dy,d+u*dz);
      if(p<0)close(t);else if(open===null)open=t;
      if((p<0)!==(q<0)){
        const cut=t+(u-t)*p/(p-q);
        if(p<0)open=cut;else close(cut);
      }
      if(tx<=ty)i+=ax;
      if(ty<=tx)j+=ay;
      t=u;
    }
    close(1);
    return out;
  }
  function reset(){z.fill(-Infinity);gx.fill(0);gy.fill(0);rgba.fill(0);}
  return {width,height,rgba,fill,runs,visible,reset};
}
window.MineDepth={create};
})();
