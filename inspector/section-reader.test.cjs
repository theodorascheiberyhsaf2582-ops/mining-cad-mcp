'use strict';
const test=require('node:test'),a=require('node:assert/strict');
const c=require('./core.cjs')(),loader=require('./review-loader.cjs')(c),meters=require('./metrics.cjs')(c);
const notes=require('./notebook.cjs')(),records=require('./records.cjs')(c,meters,notes,s=>s);
const {compareSheets}=require('./compare.cjs')(c,meters);
const pin='a'.repeat(64),pitLayers=['TERRAIN','SLOPE','BENCH','ROAD','FLOOR'].map(s=>'PIT_SEC_'+s);

// Tiny synthetic A3 vector pages. No specimen files or external libraries.
const text=(layer,value,x,y)=>({kind:'TEXT',layer,value,points:[[x,y]]});
const line=(layer,...points)=>({kind:points.length===2?'LINE':'LWPOLYLINE',layer,points});
function section(){
  const items=[
    {...line('GRID_BORDER',[34,42],[305,42],[305,144],[34,144]),closed:true},
    text('GRID_TEXT','Z / m',14,39),text('GRID_TEXT','E / m',305,156),text('PIT_SECTION_ID','N=1000 m',307,26.2),
    text('NOTES','局部教学坐标，单位为米。',20,240),text('TABLE_TEXT','14 层',404,140.5),
    text('TABLE_TEXT','14 条 / 15 段',404,150),text('TABLE_TEXT','0 处 / 1 点',404,159.5),
    line('PIT_LOCATOR',[110,180],[120,190]),line('PIT_SECTION_WARN',[50,50],[52,52]),
    line('PIT_SECTION_WARN',[50,52],[52,50]),line('ROAD_AXIS',[53,53],[54,54])
  ];
  for(let i=0;i<14;i++){
    const x=40+10*i;
    items.push(line(pitLayers[i%5],[x,80],...(!i?[[x+5,75]]:[]),[x+10,80]));
  }
  const pit_section={north:1000,east_min:40,east_max:180,z_min:217,z_max:222,layers:14,segments:15,gaps:0,touches:1};
  return {items,row:{code:'OP-02',title:'合成剖面',coordinate_basis:'剖面 E、Z / m',ratio:'1 : 1000',pit_section}};
}
function profile(missing=false){
  const q={index:1,station:-12.3455,design:100.0625,ground:missing?null:100.5625,difference:missing?null:.5,
    start:-22.3455,end:-2.3455,stations:3,ground_count:missing?0:3,horizontal:100,vertical:50};
  const values=['-K0+012.346','2','100.062',missing?'缺测':'100.562',missing?'缺测':'+0.500'];
  const items=[
    line('PROFILE_TRACE',[70,105],[170,110],[270,115]),line('PROFILE_SELECTED',[170,53],[170,170]),
    text('PROFILE_SELECTED',values[0],170,50),text('PROFILE_SCALE','横向  1 : 100',99,40),
    text('PROFILE_SCALE','纵向  1 : 50',165,40),
    ...values.map((v,i)=>text('PROFILE_VALUE',v,404,51+i*9.2)).reverse()
  ];
  if(!missing)items.push(line('PROFILE_GROUND',[70,95],[170,100],[270,105]));
  return {items,row:{code:'RD-03',title:'合成纵断面',station:q.station,longitudinal:q,
    coordinate_basis:'桩号、高程 / m',ratio:'横纵见图内'}};
}
function drawing({items,row}){
  const mm=row.code==='RD-03';
  items=[...items,text('TITLE',row.code,15,22),text('TITLE',row.title,30,22),
    text('TITLE',row.coordinate_basis,365,259.7),text('TITLE',row.ratio,357.8,259.7),
    line('FILL_PAPER',[0,0],[1,0]),line('FRAME',[10,10],[410,10])];
  const layers=new Set(items.map(t=>t.layer)),types={};
  const out=[0,'SECTION',2,'HEADER',9,'$INSUNITS',70,mm?4:6,9,'$LTSCALE',40,1,9,'$ACADVER',1,'AC1027',
    0,'ENDSEC',0,'SECTION',2,'TABLES',0,'LTYPE',2,'SOLID'];
  for(const layer of layers)out.push(0,'LAYER',2,layer,420,1,370,25,6,'SOLID');
  out.push(0,'ENDSEC',0,'SECTION',2,'OBJECTS',0,'LAYOUT',1,'A3',44,420,45,297,0,'ENDSEC',
    0,'SECTION',2,'ENTITIES',0,'VIEWPORT',8,'VP-NOPLOT',90,16384,40,420,41,297,10,210,20,148.5,12,210,22,148.5,45,297);
  for(const [i,t] of items.entries()){
    types[t.kind]=(types[t.kind]||0)+1;
    out.push(0,t.kind,5,(i+1).toString(16).toUpperCase(),8,t.layer);
    if(t.kind==='TEXT')out.push(1,t.value,7,'CN',40,3,41,.97);
    if(t.kind==='LWPOLYLINE')out.push(90,t.points.length,70,t.closed?1:0);
    t.points.forEach(([x,y],k)=>{const z=t.kind==='LINE'?k:0;out.push(10+z,x,20+z,297-y)});
  }
  row.dxf={units:mm?'mm':'m',types,entities:items.length,layers:layers.size,view_height:297};
  return Buffer.from([...out,0,'ENDSEC',0,'EOF'].join('\n'));
}
async function kit(page){
  const dxf=drawing(page),{row}=page;
  const pdf=Buffer.from('%PDF-1.3\n/Type /Page\n%%EOF\n');
  row.drawing='01-'+row.code+'-test.dxf';
  const m={schema:'workbench-cad/1',source_sha256:pin,source:row.longitudinal?{type:'road',pin,index:1}:{type:'pit',pin},
    production_approval:false,monochrome:false,project:'合成试样',pdf:'test.pdf',sheets:[row],
    files:{[row.drawing]:await c.sha(dxf),'test.pdf':await c.sha(pdf)}};
  const files=[new File([JSON.stringify(m)],'图纸清单.json'),new File([dxf],row.drawing),new File([pdf],m.pdf)];
  return {m,doc:await loader.parseFiles(files)};
}
test('OP-02 supports E/Z measurements, CSV round trips and comparison only on section strokes',async()=>{
  const {doc}=await kit(section()),p=doc.sheets[0],model=p.model;
  const refs=c.references(model),paths=meters.paths(model);
  a.equal(paths.length,14);a.deepEqual([...new Set(refs.map(r=>r.layer))],pitLayers);
  a.equal(refs.length,29);a.equal(c.world(model,[110,180]),null);
  const row=records.entity(p,paths[0]),pair=records.pair(p,refs[0],refs[1]).row;
  a.deepEqual(row.axes,['E','Z']);a.deepEqual(row.start,[40,217]);a.deepEqual(pair.end,[45,222]);
  a.match(row.reason,/剖面/);a.equal(row.area,null);a.equal(row.length,2*Math.hypot(5,5));
  const csv=notes.csv([row,pair]),read=require('./csv-input.cjs')(notes).parse(csv);
  a.equal((await records.prepare(doc,read)).fresh.length,2);
  await a.rejects(records.prepare(doc,[{...row,axes:['E','N']}]));
  const next=structuredClone(p);
  next.model.items.find(t=>t.layer==='PIT_LOCATOR').points[0][0]++;
  a.equal(compareSheets(p,next).pairs.length,14);
  next.model.items[paths[0].index].points[1][1]++;
  a.deepEqual(compareSheets(p,next).beforeOnly,[paths[0].index]);
  next.model.items.find(t=>t.layer==='PIT_SECTION_ID').value='N=1200 m';
  a.equal(compareSheets(p,next).ok,false);
});
test('OP-02 rejects altered geometry, metadata, axis labels, warning counts and source',async()=>{
  const {m}=await kit(section());
  for(const [k,v] of Object.entries({north:999,layers:13,segments:14,z_min:216,east_max:179,touches:0,gaps:1})){
    const p=section();p.row.pit_section[k]=v;await a.rejects(kit(p));
  }
  for(const change of [p=>p.items[1].value='N / m',p=>p.items[2].points[0][1]++,
    p=>p.items.push(p.items[3]),p=>p.items.at(-1).points.reverse(),p=>p.items.at(-1).layer='PIT_SEC_UNKNOWN']){
    const p=section();change(p);await a.rejects(kit(p));
  }
  m.source.type='road';a.throws(()=>loader.manifest(m));
});
test('RD-03 with or without ground readings is a paper road page with separate scales',async()=>{
  for(const missing of [false,true]){
    const {doc}=await kit(profile(missing)),p=doc.sheets[0];
    a.equal(p.subject,'道路');a.equal(p.model.box,null);a.equal(p.ratio,null);
    a.equal(p.stationLabel,'-K0+012.346');a.match(p.caption,missing?/地面 缺测/:/地面减设计 \+0.500 m/);
    a.equal(c.category('PROFILE_TRACE',p.code),'model');a.equal(c.category('PROFILE_TRACE','RD-01'),'panel');
    a.match(c.ratio(p),/横 1 : 100 .*纵 1 : 50/);
    a.deepEqual(meters.paths(p.model),[]);a.deepEqual(c.references(p.model),[]);
    a.equal(c.distance(p.model,[1,1],[2,2]),null);
    a.match(compareSheets(p,p).reason,/纵断面/);
  }
  const p=profile();Object.assign(p.row.longitudinal,{ground:100.0625,difference:0});
  p.items[5].value='0.000';p.items[6].value='100.062';
  p.items.at(-1).points[1][1]=110;
  await kit(p);
});
test('RD-03 requires matching source, current station, paper labels and scales',async()=>{
  const {m}=await kit(profile());
  for(const change of [p=>p.row.station++,p=>p.row.coordinate_basis='平面坐标 / m',p=>p.row.world=[],
    p=>p.items[2].value='K0+012.346',p=>p.items[3].value='横向  1 : 50',p=>p.items[5].value='0.500',
    p=>p.items[6].points[0][1]=42,p=>p.items[7].value='100.063',p=>p.items[8].value='02',
    p=>p.items.push(p.items[2]),p=>p.items[1].points[0][0]++,p=>p.items.pop()]){
    const p=profile();change(p);await a.rejects(kit(p));
  }
  for(const [k,v] of Object.entries({index:0,stations:2,ground_count:0,horizontal:0,vertical:100,difference:null,ground:null,start:0})){
    const p=profile();p.row.longitudinal[k]=v;await a.rejects(kit(p));
  }
  m.source.batch=0;a.throws(()=>loader.manifest(m));
  delete m.source.batch;m.pending_book={batch:0};a.throws(()=>loader.manifest(m));
});
