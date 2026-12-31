'use strict';
// Shared by the two offline readers. Both builders embed this factory in the page.
module.exports=function drawingMarks(){
  'use strict';
  const sheets=new Map([
    ['FOCUS_NODE',/^UG-0[12]$/],['JUNCTION',/^UG-0[12]$/],['SECTION_POINT',/^UG-03$/],
    ['SELECTED',/^RD-01$/],['OPEN_END',/^RD-01$/],
    ...['DESIGN_VERTEX','ENDPOINT','GAP_POINT'].map(k=>[k,/^RD-02(?:-\d{4,8})?$/])
  ]);
  const t=1/3;
  // cad_plot.SYMBOLS, in A3 paper coordinates after reversing the DXF Y axis.
  const shapes=[
    [[-1,-1],[1,-1],[1,1],[-1,1]],
    [[0,-1],[1,0],[0,1],[-1,0]],
    [[-t,-1],[t,-1],[t,-t],[1,-t],[1,t],[t,t],[t,1],[-t,1],[-t,t],[-1,t],[-1,-t],[-t,-t]]
  ];
  function snapPoints(item,code){
    const {layer,kind,points:p}=item;
    // Ignore crosshairs and other strokes on reserved circle-only layers.
    if(layer==='VERTICAL'||layer==='SECTION_ORIGIN'||layer==='CENTER')return kind==='CIRCLE'?p:[];
    const allowed=sheets.get(layer);
    if(!allowed)return p; // Ordinary contours and paths retain every source vertex.
    if(!allowed.test(code))return [];
    if(kind==='CIRCLE')return p;
    if(kind!=='LWPOLYLINE'||!item.closed||(p.length!==4&&p.length!==12))return [];
    const half=p.length/2,x=(p[0][0]+p[half][0])/2,y=(p[0][1]+p[half][1])/2;
    const r=y-p[0][1];
    // Workbench point radii run from 0.46 to 1.5 mm, scaled by 60–160%.
    if(!(r>=.276-1e-5&&r<=2.4+1e-5))return [];
    const match=shapes.some(shape=>shape.length===p.length&&shape.every(([a,b],i)=>
      Math.abs(x+a*r-p[i][0])<1e-5&&Math.abs(y+b*r-p[i][1])<1e-5));
    return match?[[x,y]]:[];
  }
  function airwayTag(model,code=model.code){
    if(!/^UG-0[123]$/.test(code))return null;
    const panel=model.items.filter(o=>o.kind==='TEXT'&&o.layer==='PANEL_TEXT');
    const at=(o,x,y)=>Math.abs(o.points[0][0]-x)<1e-5&&Math.abs(o.points[0][1]-y)<1e-5;
    const plan=code!=='UG-03';
    const focus=panel.filter(o=>at(o,330,plan?111.4:38.7));
    const read=o=>/^(V\d+)\s/.exec(o.value)?.[1];
    const tag=focus.length===1&&read(focus[0]);
    if(!tag||!Number.isSafeInteger(+tag.slice(1))||+tag.slice(1)<1)return null;
    // Older styled plans wrote the user legend heading in the numbered third
    // panel. Only that single caption can be ignored, never the actual focus.
    const heading=panel.filter(o=>at(o,330,185.4));
    const legacy=plan&&heading.length===1&&panel.some(o=>o.value==='03'&&at(o,320,185.25));
    for(const o of panel){
      const id=read(o);
      if(id&&!(legacy&&o===heading[0])&&+id.slice(1)!==+tag.slice(1))return null;
    }
    return tag;
  }
  return {snapPoints,airwayTag};
};
