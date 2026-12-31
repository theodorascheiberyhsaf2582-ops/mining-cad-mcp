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
  items=[...items,text('TITLE',row.code,320,26.6),text('TITLE',row.title,18,26.4),
    text('TITLE',row.coordinate_basis,365,259.7),text('TITLE',row.ratio,357.8,259.7),
    line('FILL_PAPER',[0,0],[1,0]),line('FRAME',[10,10],[410,10])];
  const layers=new Set(items.map(t=>t.layer)),types={};
  const out=[0,'SECTION',2,'HEADER',9,'$INSUNITS',70,mm?4:6,9,'$LTSCALE',40,1,9,'$ACADVER',1,'AC1027',
    0,'ENDSEC',0,'SECTION',2,'TABLES',0,'LTYPE',2,'SOLID'];
  for(const layer of layers)out.push(0,'LAYER',2,layer,420,1,370,25,6,'SOLID');
  out.push(0,'ENDSEC',0,'SECTION',2,'OBJECTS',0,'LAYOUT',1,'A3',44,420,45,297,0,'ENDSEC',
    0,'SECTION',2,'ENTITIES',0,'VIEWPORT',8,'VP-NOPLOT',90,16384,40,420,41,297,10,210,20,148.5,
    12,row.code.startsWith('RD-02')?0:210,22,148.5,45,297);
  for(const [i,t] of items.entries()){
    types[t.kind]=(types[t.kind]||0)+1;
    out.push(0,t.kind,5,(i+1).toString(16).toUpperCase(),8,t.layer);
    if(t.kind==='TEXT')out.push(1,t.value,7,'CN',40,3,41,.97);
    if(t.kind==='CIRCLE')out.push(40,1);
    if(t.kind==='LWPOLYLINE')out.push(90,t.points.length,70,t.closed?1:0);
    t.points.forEach(([x,y],k)=>{const z=t.kind==='LINE'?k:0;
      out.push(10+z,row.code.startsWith('RD-02')?x-210:x,20+z,297-y)});
  }
  row.dxf={units:mm?'mm':'m',types,entities:items.length,layers:layers.size,view_height:297};
  return Buffer.from([...out,0,'ENDSEC',0,'EOF'].join('\n'));
}
async function kit(page){
  const dxf=drawing(page),{row}=page;
  const pdf=Buffer.from('%PDF-1.3\n/Type /Page\n%%EOF\n');
  row.drawing='01-'+row.code+'-test.dxf';
  const m={schema:'workbench-cad/1',source_sha256:pin,source:page.source??(row.longitudinal?{type:'road',pin,index:1}:{type:'pit',pin}),
    production_approval:false,monochrome:false,project:'合成试样',pdf:'test.pdf',sheets:[row],
    files:{[row.drawing]:await c.sha(dxf),'test.pdf':await c.sha(pdf)}};
  if(page.sourceHash)m.source_sha256=page.sourceHash;
  const extra=[];
  if(page.series){
    const label=row.title.split(' ')[0],q=row.cross;
    m.pending_book={batch:m.source.batch,first:label,last:label};
    m.index_csv='断面索引.csv';
    const head='图册页码,图号,路线断面序号,桩号,里程_m,中桩东坐标_m,中桩北坐标_m,中桩设计高程_m,左侧状态,左侧高差_m,右侧状态,右侧高差_m,DXF文件';
    const csv=Buffer.from(head+'\n'+[1,row.code,q.index+1,label,row.station,...q.center,'待核',1,'缺地面','',row.drawing].join(',')+'\n');
    m.files[m.index_csv]=await c.sha(csv);
    extra.push(new File([csv],m.index_csv));
  }
  const files=[new File([JSON.stringify(m)],'图纸清单.json'),new File([dxf],row.drawing),new File([pdf],m.pdf)];
  return {m,doc:await loader.parseFiles(files.concat(extra))};
}

function cross({station=10.0001,index=1,east=910.0001,north=1000,design=100,name='北线',
                printed=name,hash=pin,series=false}={}){
  const code=series?'RD-02-'+String(index+1).padStart(4,'0'):'RD-02';
  const row={code,title:'K0+010.000 道路横断面图',ratio:'1 : 1000',coordinate_basis:'偏距、高程 / m',station,
    cross:{index,center:[east,north,design],status:['待核','缺地面'],gaps:[1,null]}};
  const field=(key,value,y)=>[text('TABLE_TEXT',key,320,y),text('TABLE_TEXT',value,404,y)];
  const items=[
    {...line('GRID_BORDER',[54,42],[305,42],[305,248],[54,248]),closed:true},
    text('TITLE',printed,307,18.5),text('TITLE',hash.slice(0,11),358,271.7),
    text('TITLE','第 '+(index+1)+' 断面   /   共 5 个断面',307,26.2),
    text('NOTES','左侧偏距为负，右侧为正。',56,271.7),
    ...field('桩号','K0+010.000',49),...field('东坐标 / m',east.toFixed(3),56),
    ...field('北坐标 / m',north.toFixed(3),63),{kind:'CIRCLE',layer:'CENTER',points:[[210,297-design]]},
    line('DESIGN_LINE',[206,298-design],[210,297-design],[214,298-design])
  ];
  return {items,row,series,sourceHash:hash,source:{type:'road',name,pin:hash,...(series?{batch:0}:{index})}};
}
const opened=async page=>(await kit(page)).doc.sheets[0];
test('single and series RD-02 compare raw station and coordinates across revisions',async()=>{
  for(const series of [false,true]){
    const x=await opened(cross({series}));
    a.deepEqual(x.road,{name:'北线',station:10.0001,index:1,east:910.0001,north:1000});
    a.match(x.caption,/第 2 断面.*10\.0001 m.*北线/);
    const y=await opened(cross({series,design:102,hash:'b'.repeat(64)}));
    const revised=compareSheets(x,y);
    a.equal(revised.ok,true,revised.reason);
    a.equal(revised.beforeOnly.length,1);
    a.equal(revised.afterOnly.length,1);
    for(const [change,reason] of [[{station:10.0002},/原始桩号/],[{north:1000.0002},/原始中桩/],
      [{east:910.0002},/原始中桩/],[{name:'南线'},/路线名称/]]){
      const other=await opened(cross({...change,series}));
      a.equal(other.title,x.title);
      a.match(compareSheets(x,other).reason,reason);
    }
    a.match(compareSheets(x,{...y,project:'另一矿区'}).reason,/同一项目/);
  }
  const single=await opened(cross());
  a.match(compareSheets(single,await opened(cross({index:2}))).reason,/序号/);
  a.match(compareSheets(single,await opened(cross({series:true}))).reason,/图号/);
});
test('road comparison uses the full route name and requires evidence from the drawing',async()=>{
  const prefix='北'.repeat(28),printed=prefix+'...';
  const first=await opened(cross({name:prefix+'复核道路一',printed}));
  const second=await opened(cross({name:prefix+'复核道路二',printed}));
  a.match(compareSheets(first,second).reason,/路线名称/);
  for(const remove of [p=>delete p.source.name,p=>delete p.row.station,p=>delete p.row.cross,
    p=>delete p.row.cross.center,p=>p.source.name='不同路线',p=>p.sourceHash='d'.repeat(64),
    p=>p.items.find(t=>t.value===pin.slice(0,11)).value='c'.repeat(11)]){
    const page=cross();
    remove(page);
    const old=await opened(page);
    a.equal(old.road,null);
    a.match(old.caption,/停用叠图/);
    a.deepEqual(c.world(old.model,[210,197]),[0,100]);
    a.match(compareSheets(old,old).reason,/完整清单/);
  }
});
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

function ventilation(){
  const sample={id:12,control:true,kind:'door',state:'open',position:.5,point_m:[85,197,8],q:-2.125,
    direction:'reverse',arrow:true,labelled:true};
  const adjacent={id:21,control:false,kind:null,state:null,position:null,point_m:null,q:null,
    direction:'missing',arrow:false,labelled:false};
  const vent={source:'saved',physical_count:4,control_count:1,excluded:1,rows:[sample,adjacent]};
  const source={type:'mine',name:'合成风路',airway:12,pin,vent:true};
  const row={code:'UG-04',title:'合成通风复核图',coordinate_basis:'平面坐标 / m',ratio:'1 : 1000',airway:12,vent};
  const items=[
    {...line('GRID_BORDER',[34,44],[305,44],[305,168],[34,168]),closed:true},
    text('GRID_TEXT','N / m',14,39),text('GRID_TEXT','E / m',280,39),
    text('TITLE','局部选列    V012    /    VSM 存档',307,26.2),text('PANEL_TEXT','选中风路   /   V012',330,38.7),
    text('VENT_LABEL','V012   风门 · 开启',65,80),text('LEGEND_TEXT','V998 自定义',339,109),
    text('PANEL_TEXT','V923 图例',330,97.4),text('TITLE','V999',196,18.3),text('TITLE','V777',365,271.7),
    line('VENT_AXIS',[120,100],[160,125]),line('VENT_FOCUS',[50,100],[120,100]),
    line('VENT_REVERSE',[80,98],[78,100],[80,102]),line('VENT_DOOR',[82,93],[82,98]),
    line('LEADER',[85,100],[85,80]),line('FOCUS_AXIS',[85,100],[110,100]),
    {kind:'CIRCLE',layer:'VENT_ANCHOR',points:[[85,100]]},text('VENT_DETAIL','风门 · 开启',320,51),
    text('VENT_DETAIL','VSM 存档    -2.125 m³/s    反向',320,68)
  ];
  const add=(y,values)=>values.forEach((v,i)=>items.push(text('VENT_REGISTER',v,[18,44,y===196.8?116:105,163,246,254][i],y)));
  add(206.8,['V021','b → c','无设施记录','—','缺测','缺测']);
  add(196.8,['V012','a → b','风门 · 开启','50.00 %','-2.125','反向']);
  return {source,row,items};
}
test('UG-04 verifies focused airway independently of edited legends and restores only design axes',async()=>{
  const {doc}=await kit(ventilation()),p=doc.sheets[0],refs=c.references(p.model),paths=meters.paths(p.model);
  a.equal(p.subject,'地下');a.match(p.short,/V012/);a.match(p.caption,/VSM 存档/);
  a.deepEqual(paths.map(t=>t.layer),['VENT_AXIS','VENT_FOCUS']);
  a.equal(refs.length,4);a.equal(refs[0].layer,'VENT_FOCUS');
  a.equal(meters.nearest(paths,[120,100],1)[0].layer,'VENT_FOCUS');
  const rows=paths.map(t=>records.entity(p,t));
  a.equal(rows[1].length,70);a.match(rows[1].reason,/风路平面投影/);a.deepEqual(rows[1].axes,['E','N']);
  rows.push(records.pair(p,refs[0],refs[1]).row);
  const read=require('./csv-input.cjs')(notes).parse(notes.csv(rows));
  a.equal((await records.prepare(doc,read)).fresh.length,3);
  await a.rejects(records.prepare(doc,[{...read[0],layer:'VENT_DOOR'}]));
  a.match(compareSheets(p,p).reason,/平面基准/);
  const other=ventilation();other.source.airway=null;
  other.items.reverse();await kit(other);
});
test('UG-04 rejects a mixed book, wrong or missing source, ambiguous identity and incorrect counts',async()=>{
  const {m}=await kit(ventilation());
  for(const change of [x=>delete x.source.vent,x=>x.source.vent=false,x=>x.source.vent=1,x=>x.source.type='road',
    x=>x.source.airway=21,x=>delete x.source.airway,x=>x.sheets[0].airway=21,x=>delete x.sheets[0].airway,
    x=>x.sheets[0].coordinate_basis='局部坐标 / m',x=>x.sheets[0].code='UG-03',x=>delete x.sheets[0].vent,
    x=>x.sheets.push({...x.sheets[0],code:'UG-01'}),x=>x.sheets[0].vent.rows[1].id=12,
    x=>x.sheets[0].vent.physical_count=1,x=>x.sheets[0].vent.excluded=6000,x=>x.sheets[0].vent.control_count=0,
    x=>x.sheets[0].vent.source='none',x=>x.sheets[0].vent.rows[0].q=2.125,x=>x.sheets[0].vent.rows[0].position=1]){
    const b=structuredClone(m);change(b);a.throws(()=>loader.manifest(b));
  }
  const plain=(await kit(section())).m;
  plain.sheets[0].vent=m.sheets[0].vent;a.throws(()=>loader.manifest(plain));
});
test('UG-04 rejects contradictions in checked DXF text, main frame or focused geometry even with matching SHA',async()=>{
  for(const change of [p=>p.items[1].value='Z / m',p=>p.items[3].value='V013 / VSM 存档',
    p=>p.items[4].value='选中风路 / V009',p=>p.items[5].value='V033',p=>p.items.push(p.items[4]),
    p=>p.items.find(t=>t.value==='V012').value='V021',p=>p.items.find(t=>t.value==='-2.125').value='+2.125',
    p=>p.items.at(-1).value='正向',p=>p.items.find(t=>t.layer==='VENT_FOCUS').layer='VENT_AXIS',
    p=>p.items.find(t=>t.value==='50.00 %').value='52.00 %',p=>p.items.find(t=>t.layer==='VENT_DETAIL').value='无设施记录',
    p=>p.items.find(t=>t.layer==='VENT_AXIS').points[0][1]=202,p=>p.row.vent.source='independent']){
    const p=ventilation();change(p);await a.rejects(kit(p));
  }
});
test('UG-04 accepts vertical dots and near-zero scientific notation without measuring the markers',async()=>{
  const p=ventilation();
  for(const t of p.items)if(['VENT_FOCUS','VENT_AXIS'].includes(t.layer)){
    t.kind='CIRCLE';t.points=[[85,100]];
  }
  Object.assign(p.row.vent.rows[0],{q:1e-8,direction:'near',arrow:false});
  p.items.find(t=>t.value==='-2.125').value='+1.000e-08';p.items.at(-1).value='近零';
  p.items.find(t=>t.value?.includes('m³/s')).value='VSM 存档    +1.000e-08 m³/s    近零';
  p.items.find(t=>t.layer==='VENT_REVERSE').layer='VENT_ZERO';
  const {doc}=await kit(p),model=doc.sheets[0].model;
  a.deepEqual(meters.paths(model),[]);a.deepEqual(c.references(model),[]);
});

const none={ordinary:0,automatic:0,regulating:0,unknown:0};
function typedDoor(type='ordinary',state='open',facility='普通风门 · 开启'){
  const p=ventilation(),v=p.row.vent;
  v.door_types={...none,[type]:1};
  Object.assign(v.rows[0],{door_type:type,state});
  for(const t of p.items)if(t.value==='风门 · 开启')t.value=facility;
  p.items.find(t=>t.layer==='VENT_LABEL').value='V012   '+facility;
  return p;
}
function twoDoors(){
  const p=typedDoor(),v=p.row.vent;
  // One more control lies outside the local register. V021 is unlocated.
  v.control_count=3;v.door_types.automatic++;
  Object.assign(v.rows[1],{control:true,kind:'door',door_type:'automatic',state:'closed',labelled:true});
  const row=p.items.find(t=>t.value==='无设施记录');
  row.points[0][0]=116;row.value='自动风门 · 关闭有漏风';
  p.items.find(t=>t.value==='—').value='位置待核';
  p.items.push(text('VENT_LABEL','V021',130,116));
  return p;
}

test('UG-04 accepts the old generic door and the complete, compact and ID-only plan labels for each door type',async()=>{
  const old=ventilation();
  old.items.find(t=>t.layer==='VENT_LABEL').value='V012';
  await kit(old);
  for(const [type,state,full,short] of [
    ['ordinary','open','普通风门 · 开启','普通风门·开启'],
    ['automatic','closed','自动风门 · 关闭有漏风','自动风门·关闭有漏风'],
    ['regulating',null,'调节风门 · 状态待核','调节风门·状态待核'],
    ['unknown','open','风门（门型待核） · 开启','门型待核·开启'],
    ['unknown','closed','风门（门型待核） · 关闭有漏风','门型待核·关闭有漏风']
  ]){
    for(const label of ['V012   '+full,'V012 '+short,'V012 '+short.split('·')[0],'V012']){
      const p=typedDoor(type,state,full);
      p.items.find(t=>t.layer==='VENT_LABEL').value=label;
      p.items.reverse();
      const {doc}=await kit(p);
      a.deepEqual(meters.paths(doc.sheets[0].model).map(t=>t.layer).sort(),['VENT_AXIS','VENT_FOCUS']);
    }
  }
});

test('UG-04 only counts local doors, including unlocated ones, and keeps a regulator distinct from a regulating door',async()=>{
  await kit(twoDoors());
  const p=ventilation(),v=p.row.vent;
  Object.assign(v.rows[0],{kind:'regulator',state:'throttled'});
  for(const t of p.items){
    if(t.layer==='VENT_DOOR')t.layer='VENT_REGULATOR';
    if(t.value)t.value=t.value.replace('风门 · 开启','调节风窗 · 调节中');
  }
  await kit(p); // A non-door-only register is valid in both editions.
  v.door_types={...none};await kit(p);
  v.door_types.regulating=1;await a.rejects(kit(p));
  v.door_types.regulating=0;v.rows[0].door_type='regulating';await a.rejects(kit(p));
});

test('UG-04 requires an exact four-key histogram and exactly one explicit type per door in the new edition',async()=>{
  const {m}=await kit(twoDoors());
  for(const corrupt of [
    v=>delete v.door_types,v=>delete v.rows[0].door_type,v=>delete v.rows[1].door_type,
    v=>v.door_types=null,v=>v.door_types=[1,1,0,0],v=>v.door_types='ordinary',
    v=>delete v.door_types.unknown,v=>v.door_types.other=0,v=>v.door_types.unknown=false,
    v=>v.door_types.ordinary=true,v=>v.door_types.automatic='1',v=>v.door_types.unknown=-1,
    v=>v.door_types.regulating=.5,v=>v.door_types.ordinary=2,
    v=>v.door_types={...none,ordinary:1,unknown:1},
    v=>v.door_type='ordinary',v=>v.rows[1].door_types={...none},
    ...[null,1,true,['ordinary'],'','other','constructor','__proto__'].map(x=>v=>v.rows[0].door_type=x)
  ]){
    const copy=structuredClone(m);corrupt(copy.sheets[0].vent);
    a.throws(()=>loader.manifest(copy),/风门/,String(corrupt));
  }
  for(const p of [ventilation(),typedDoor()]){
    p.row.vent.rows[1].door_type=null;
    await a.rejects(kit(p));
  }
});

test('UG-04 rejects mixed editions, swapped types, state conflicts and false local labels even with fresh DXF digests',async()=>{
  for(const corrupt of [
    p=>{delete p.row.vent.door_types;for(const r of p.row.vent.rows)delete r.door_type;},
    p=>{const [a,b]=p.row.vent.rows;a.door_type='automatic';b.door_type='ordinary';},
    p=>p.items.find(t=>t.layer==='VENT_DETAIL').value='风门 · 开启',
    p=>p.items.find(t=>t.value==='自动风门 · 关闭有漏风').value='普通风门 · 关闭有漏风',
    p=>p.items.find(t=>t.layer==='VENT_REGISTER'&&t.value==='普通风门 · 开启').value='普通风门 · 关闭有漏风',
    p=>p.items.find(t=>t.value==='V021'&&t.layer==='VENT_LABEL').value='V021 自动风门',
    p=>p.items.find(t=>t.layer==='VENT_LABEL').value='V012   风门 · 开启',
    p=>p.items.find(t=>t.layer==='VENT_LABEL').value='V012 自动风门',
    p=>p.items.find(t=>t.layer==='VENT_LABEL').value='V012 普通风门·状态待核',
    p=>p.items.find(t=>t.layer==='VENT_LABEL').value='V021',
    p=>p.items.pop()
  ]){
    const p=twoDoors();corrupt(p);await a.rejects(kit(p));
  }
  const old=ventilation();
  old.items.find(t=>t.layer==='VENT_LABEL').value='V012 普通风门';
  await a.rejects(kit(old));
  const mislabeled=ventilation(),v=mislabeled.row.vent;
  v.door_types={...none,unknown:1};v.rows[0].door_type='unknown';
  await a.rejects(kit(mislabeled));
});
