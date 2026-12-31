'use strict';
// Minimal decoder for the five planar entities emitted by this workbench.
// All positions for display are A3 paper millimetres. Measurements use the locked model viewport.
function drawingCore(marks){
  'use strict';
  const {snapPoints,airwayTag}=marks||drawingCore.marks();
  const decoder=new TextDecoder('utf-8',{fatal:true}),decode=v=>decoder.decode(v);
  const check=(ok,why='图纸校验失败')=>{if(!ok)throw Error(why)};
  const sha=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),
    n=>n.toString(16).padStart(2,'0')).join('');
  function geometry(bytes,sheet) {
    const lines=decode(bytes).trimEnd().split(/\r?\n/);
    check(lines.length%2===0 && lines.length<160000 && lines.at(-1)==='EOF','DXF 结构异常');
    const layers=new Map(),patterns=new Map(),items=[],ids=new Set(),used=new Set(),counts={};
    let area='',record=null,view=null,unit=null,scale=null,version=null,layout=false;
    function take(r){
      const {kind,fields}=r;
      const col=(tag,def)=>fields.get(tag)?.[0]??def;
      const num=(tag,def)=>Number(col(tag,def));
      if(kind==='SECTION'){area=col(2);return;}
      if(kind==='ENDSEC'){area='';return;}
      if(area==='TABLES'){
        if(kind==='LAYER') layers.set(col(2),{rgb:num(420),weight:num(370),type:col(6)});
        if(kind==='LTYPE') patterns.set(col(2),(fields.get(49)||[]).map(v=>Math.abs(Number(v))));
      }
      if(area==='OBJECTS' && kind==='LAYOUT' && fields.get(1)?.includes('A3') && num(44)===420 && num(45)===297) layout=true;
      if(area!=='ENTITIES')return;
      const layer=col(8);
      if(kind==='VIEWPORT') {
        if(layer==='VP-NOPLOT'){
          check(!view && (num(90)&16384) && num(40)===420 && num(41)===297 && num(10)===210 && num(20)===148.5,'A3 锁定视口不符');
          view={cx:num(12),cy:num(22),height:num(45)};
        }
        return;
      }
      check(['TEXT','LINE','CIRCLE','LWPOLYLINE','HATCH'].includes(kind) && layers.has(layer) &&
        !ids.has(col(5)) && num(67,0)===0 && num(30,0)===0 && num(31,0)===0 &&
        num(210,0)===0 && num(220,0)===0 && num(230,1)===1,'DXF 出现不受支持的实体');
      check(/^[A-Z][A-Z0-9_]{0,30}$/.test(layer)&&/^[A-F0-9]{1,12}$/.test(col(5))&&ids.size<65000,'图层名或实体编号异常');
      ids.add(col(5));used.add(layer);counts[kind]=(counts[kind]||0)+1;
      const style=layers.get(layer), color=num(420,style.rgb), width=num(370,style.weight)/100;
      const pattern=patterns.get(col(6,style.type));
      check(Number.isInteger(color) && color>=0 && color<=0xffffff && width>0 && width<=3 &&
        pattern && pattern.every(n=>n>0&&n<=20),'DXF 图层样式无效');
      const item={kind,layer,color:'#'+color.toString(16).padStart(6,'0'),width,pattern};
      if(kind==='TEXT'){
        const a=num(72,0);
        check([0,1,2].includes(a) && ['CN','CN-B'].includes(col(7)) && !num(50,0) && num(73,0)===0 &&
          col(1).length<=512 && num(41)===.97,'文字样式不支持');
        item.points=[[num(a?11:10),num(a?21:20)]];
        item.anchor=['start','middle','end'][a];
        item.bold=col(7)==='CN-B';item.value=col(1);item.size=num(40)/.73;
      }else if(kind==='CIRCLE'){
        item.points=[[num(10),num(20)]];
        item.radius=num(40);
      }else if(kind==='LINE'){
        item.points=[[num(10),num(20)],[num(11),num(21)]];
      }else{
        const hatch=kind==='HATCH';
        const xs=fields.get(10),ys=fields.get(20);
        check(xs.length===ys.length && xs.length>=2 && !fields.has(42) &&
          (hatch?col(2)==='SOLID' && num(91)===1 && num(73)===1 && num(72)===0 && num(93)===xs.length-1:
            num(90)===xs.length),'DXF 路径结构不符');
        item.closed=hatch||!!(num(70)&1);
        item.points=xs.map((x,k)=>[Number(x),Number(ys[k])]).slice(hatch?1:0);
      }
      items.push(item);
    }
    for(let i=0;i<lines.length;i+=2){
      const tag=Number(lines[i]),v=tag===1?lines[i+1]:lines[i+1].trim();
      if(tag===0){
        if(record)take(record);
        record={kind:v,fields:new Map()};
      }
      if(tag===9){
        if(v==='$INSUNITS')unit=Number(lines[i+3]);
        if(v==='$LTSCALE')scale=Number(lines[i+3]);
        if(v==='$ACADVER')version=lines[i+3].trim();
      }
      check(record && Number.isInteger(tag),'无效 DXF 组码');
      if(!record.fields.has(tag))record.fields.set(tag,[]);
      record.fields.get(tag).push(v);
    }
    const audit=sheet.dxf;
    check(version==='AC1027' && unit===(audit.units==='m'?6:4) && ['mm','m'].includes(audit.units) &&
      layout && view && scale>0 && view.height===audit.view_height && Math.abs(view.height/297-scale)<1e-7 &&
      (audit.units==='m'?Math.abs(sheet.ratio-scale*1000)<1e-7:scale===1&&sheet.ratio===null),'单位、图幅或比例与核验记录不符');
    check(items.length===audit.entities && used.size===audit.layers &&
      Object.entries(counts).every(([kind,n])=>audit.types[kind]===n) &&
      used.has('FILL_PAPER') && used.has('FRAME') && Object.keys(counts).length===Object.keys(audit.types).length &&
      items.some(t=>t.layer==='TITLE' && t.value===sheet.code) && items.some(t=>t.layer==='TITLE' && t.value===sheet.title),'图纸实体或图号不匹配');
    for(const item of items) {
      item.points=item.points.map(([x,y])=>{
        const a=210+(x-view.cx)/scale,b=148.5-(y-view.cy)/scale;
        check(a>=-.05 && a<=420.05 && b>=-.05 && b<=297.05,'图元超出 A3 图幅');
        // Round the paper border only. Keep the original vertex precision for
        // measuring long paths and reporting coordinates in model space.
        return item.layer==='GRID_BORDER'?[+a.toFixed(6),+b.toFixed(6)]:[a,b];
      });
      if(item.kind==='TEXT'){item.size/=scale;check(item.size>0&&item.size<30);}
      if(item.kind==='CIRCLE'){item.radius/=scale;check(item.radius>0&&item.radius<50);}
    }
    const frames=items.filter(t=>t.layer==='GRID_BORDER');
    let box=null;
    if(audit.units==='m'){
      check(frames.length===1 && frames[0].closed && frames[0].points.length===4,'主图边框异常');
      const [a,b,c,d]=frames[0].points;
      check(a[0]===d[0] && b[0]===c[0] && a[1]===b[1] && c[1]===d[1] && c[0]>a[0] && c[1]>a[1],
            '主图坐标范围异常');
      box=[...a,...c];
    }
    return {items,box,view,scale,unit:audit.units,code:sheet.code};
  }
  const inside=([x,y],box)=>box&&x>=box[0]&&y>=box[1]&&x<=box[2]&&y<=box[3];
  function world(m,p){
    if(!inside(p,m.box)||m.unit!=='m')return null;
    return [m.view.cx+(p[0]-210)*m.scale,m.view.cy+(148.5-p[1])*m.scale];
  }
  function paper(m,xy){
    if(!xy||xy.length!==2||!xy.every(Number.isFinite)||!m.box)return null;
    const p=[210+(xy[0]-m.view.cx)/m.scale,148.5-(xy[1]-m.view.cy)/m.scale];
    return inside(p,m.box)?p:null;
  }
  function distance(m,p,q){
    const a=world(m,p),b=world(m,q);
    if(!a||!b)return null;
    const dx=(q[0]-p[0])*m.scale,dy=(p[1]-q[1])*m.scale;
    return {a,b,dx,dy,length:Math.hypot(dx,dy)};
  }
  function normalize(t){
    return String(t).normalize('NFKC').toUpperCase().replace(/[−‐‑–—]/gu,'-').replace(/[\s·_]+/gu,'')
      .replace(/(UG|OP|RD)-(?=\d)/gu,'$1').replace(/V0*(\d+)/gu,(_,v)=>'V'+v.padStart(3,'0'));
  }
  function term(q){
    if(/^[+-]?(?:\d+\.\d+|\d+)$/.test(q)){
      // Keep signs, and don't confuse 2.350 with 12.350 or 2.3509.
      const n=Number(q);
      return v=>(v.match(/[+-]?\d+(?:\.\d+)?/g)||[]).some(x=>Number(x)===n&&
        (!(q[0]==='-'||q[0]==='+')||x[0]===q[0]||q[0]==='+'&&x[0]!=='-'));
    }
    if(/^V\d+$/.test(q))return v=>(v.match(/V\d+/g)||[]).includes(q);
    if(/^-?K\d+\+\d{1,3}(?:\.\d+)?$/.test(q)){
      const metres=x=>{const [,sign,k,m]=x.match(/^(-?)K(\d+)\+(\d+(?:\.\d+)?)$/);return(sign?-1:1)*(1000*Number(k)+Number(m))};
      return v=>(v.match(/-?K\d+\+\d{1,3}(?:\.\d+)?/g)||[]).some(x=>metres(x)===metres(q));
    }
    return v=>v.includes(q);
  }
  function find(sheets,query){
    const words=String(query).trim().split(/\s+/u).map(normalize).filter(Boolean);
    if(!words.length)return [];
    const byCode=sheets.find(s=>normalize(s.code)===words.join(''));
    if(byCode)return [{code:byCode.code,hits:[]}];
    const result=[],match=words.map(term);
    for(const s of sheets){
      const header=[s.code,s.title,s.short,s.project,s.subject].map(normalize).join(' ');
      const inHeader=match.map(t=>t(header));
      const hits=[];
      s.model.items.forEach((item,k)=>{
        if(!item.value)return;
        const v=normalize(item.value);
        if(match.every((t,j)=>inHeader[j]||t(v))&&match.some(t=>t(v))) hits.push(k);
      });
      if(hits.length||inHeader.every(Boolean)) result.push({code:s.code,hits});
    }
    return result;
  }
  function category(layer,code){
    const s=layer.replace(/^FILL_/,'');
    if(code==='UG-04'&&s.startsWith('VENT_')){
      if(s==='VENT_AXIS')return 'model';
      if(s==='VENT_DETAIL'||s==='VENT_REGISTER')return 'panel';
      if(s==='VENT_LABEL')return 'text';
      return 'focus';
    }
    if(code==='RD-03'){
      if(s==='PROFILE_TRACE'||s==='PROFILE_GROUND')return 'model';
      if(s==='PROFILE_SELECTED')return 'focus';
      if(s==='PROFILE_SCALE')return 'base';
    }
    if(/^(PAPER|FRAME|TITLE|NOTES|SCALE|NORTH|GRID_BORDER|PIT_SECTION_ID)$/.test(s))return 'base';
    if(/^PIT_LOCATOR/.test(s))return 'panel';
    if(/^PIT_(?:DIRECTION|TICK|SECTION_WARN)$/.test(s))return 'text';
    if(/^(LEGEND|TABLE|PANEL|SUMMARY|STATION_|INSET_|PROFILE_|SECTION_TABLE)/.test(s))return 'panel';
    if(/^(GRID|TERRAIN|CONTOUR|SURFACE_LIMIT|EXISTING_GROUND|BOUNDARY)/.test(s))return 'terrain';
    if(/^(DIM|LABEL|LEADER|LEVEL_LABELS|SECTION_LABEL|BLOCK_TEXT|STA_MARK)/.test(s))return 'text';
    if(/^(JUNCTION|FOCUS|ANCHOR|SECTION_REF|SECTION_EDGE|SECTION_POINT|SECTION_ORIGIN|GAP|ENDPOINT|SELECTED|OPEN_END|CENTER$)/.test(s))return 'focus';
    if(/^(BUILDING|CONVEYOR|SILO|PLANT|MINERAL|STOCKPILE|TURNING|ACCESS|ROAD|DESIGN_VERTEX)/.test(s))return 'features';
    return 'model';
  }
  const pitLine=layer=>/^PIT_SEC_(?:TERRAIN|SLOPE|BENCH|ROAD|FLOOR)$/.test(layer);
  // A vertical projection is a dot. Its paper radius is unrelated to airway length.
  const ventLine=t=>t?.kind==='LINE'&&(t.layer==='VENT_AXIS'||t.layer==='VENT_FOCUS');
  // A plan inset uses a separate projection. Only the E/Z frame identifies the cut.
  function pitFrame(m){
    const labels=m.items.filter(t=>t.kind==='TEXT'&&t.layer==='PIT_SECTION_ID');
    const axes=m.items.filter(t=>t.kind==='TEXT'&&t.layer==='GRID_TEXT'&&/\/\s*m$/.test(t.value));
    const at=(t,value,x,y)=>t.value===value&&Math.abs(t.points[0][0]-x)<1e-5&&Math.abs(t.points[0][1]-y)<1e-5;
    return m.unit==='m'&&m.box?.join(',')==='34,42,305,144'&&labels.length===1&&at(labels[0],'N=1000 m',307,26.2)&&
      axes.length===2&&axes.some(t=>at(t,'Z / m',14,39))&&axes.some(t=>at(t,'E / m',305,156));
  }
  function references(model){
    const points=[];
    const eligible=/^(BENCH_CREST|BENCH_TOE|PIT_RIM|SURFACE_LIMIT|ROAD_AXIS|ROAD_EDGE|BUILDING|CONVEYOR|SILO|PLANT_YARD|STOCKPILE|TURNING_PAD|LEVEL_AXIS|RAMP_AXIS|DRIFT_BOUNDARY|FOCUS_AXIS|FOCUS_BOUNDARY|FOCUS_NODE|JUNCTION|VERTICAL|SECTION_PROFILE|SECTION_POINT|SECTION_ORIGIN|ALIGNMENT|PAVEMENT_EDGE|SELECTED|OPEN_END|DESIGN_LINE|DESIGN_VERTEX|CENTER|ENDPOINT|EXISTING_GROUND|GAP_POINT)$/;
    if(model.box)for(const it of model.items){
      if(model.code==='UG-04'?!ventLine(it):model.code==='OP-02'?(!pitLine(it.layer)||it.closed||!['LINE','LWPOLYLINE'].includes(it.kind)):
        (!eligible.test(it.layer)||it.kind==='TEXT'||it.kind==='HATCH'))continue;
      for(const p of snapPoints(it,model.code))if(inside(p,model.box))points.push({p,layer:it.layer});
    }
    const priority=new Set(['FOCUS_NODE','SELECTED','SECTION_POINT','CENTER','VERTICAL','VENT_FOCUS']);
    return points.sort((a,b)=>Number(priority.has(b.layer))-Number(priority.has(a.layer)));
  }
  function snap(p,pts,margin,hidden){
    let best=null,n=margin*margin;
    for(const r of pts){
      if(hidden.has(r.layer))continue;
      const d=(p[0]-r.p[0])**2+(p[1]-r.p[1])**2;
      if(d<n){n=d;best=r;}
    }
    return best;
  }
  function reattach(refs,points,hidden){
    const next=refs.map(r=>!r.layer||!hidden.has(r.layer)?r:snap(r.p,points,.0000011,hidden));
    return next.every(Boolean)?next:[];
  }
  function ratio(s){
    if(s.code==='RD-03')return '横 1 : '+s.longitudinal.horizontal+' · 纵 1 : '+s.longitudinal.vertical;
    return s.ratio?'1 : '+s.ratio:'图面毫米';
  }
  function axes(code){
    if(code==='OP-02')return ['E','Z'];
    if(code==='RD-03')return ['桩号','高程'];
    return code==='UG-03'?['U','V']:code.startsWith('RD-02')?['偏距','高程']:['E','N'];
  }
  const displays=[false,true].map(useGrouping=>new Intl.NumberFormat('en-US',
    {useGrouping,minimumFractionDigits:3,maximumFractionDigits:3}));
  function metres(value,group=false){
    // Stabilize the final millimetre across click, CSV rounding and reprojection.
    const n=Math.abs(value)<1e-6?value:Number(value.toFixed(9));
    if(n!==0&&Math.abs(n)<.0005)return n.toPrecision(3);
    return displays[Number(group)].format(n===0?0:n);
  }
  return {metres,check,sha,geometry,world,paper,distance,normalize,find,category,references,snap,reattach,ratio,axes,inside,pitLine,pitFrame,ventLine,airwayTag,snapPoints};
}
drawingCore.marks=require('../viewer/drawing-marks.cjs');
module.exports=drawingCore;
