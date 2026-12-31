'use strict';
// Import only the files explicitly selected in a local file picker. No filesystem or network API.
function localReview(c){
  'use strict';
  const {check,sha}=c;
  const HASH=/^[0-9a-f]{64}$/, index='图纸清单.json',M=1024*1024;
  const text=bytes=>new TextDecoder('utf-8',{fatal:true}).decode(bytes);
  const own=(obj,k)=>Object.hasOwn(obj,k);
  const obj=o=>o!==null&&typeof o==='object'&&!Array.isArray(o);
  const integer=(n,a,b)=>Number.isInteger(n)&&a<=n&&n<=b;
  const label=(v,n=150)=>typeof v==='string'&&v.length>0&&v.length<=n&&!/[\u0000-\u001F\u007F\u202A-\u202E\u2066-\u2069]/u.test(v);
  function safe(name){
    check(label(name,120)&&/^[\p{L}\p{N} ().+_-]+$/u.test(name)&&
      !/^\s|^[.]|\.\.|[ .]$/.test(name)&&
      !/^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])\./i.test(name)&&
      (name===index||/\.(?:dxf|dwg|pdf|csv)$/.test(name)),
      '请选择工作台导出的文件，勿混入其他资料或整个项目文件夹。');
    return name;
  }
  function parse(raw){
    const s=text(raw),stack=[];
    let token;
    // JSON.parse accepts repeated names. Reject duplicates at every nesting level.
    const words=/"(?:\\(?:u[0-9a-fA-F]{4}|["\\/bfnrt])|[^"\\])*"|[{}\[\]]/g;
    while((token=words.exec(s))){
      const v=token[0];
      if(v==='{'||v==='['){
        stack.push(v==='{'?new Set():null);check(stack.length<=18,'清单结构过深。');
      }else if(v==='}'||v===']'){
        check(stack.length&&((v==='}')===!!stack.at(-1)),'清单结构错误。');stack.pop();
      }else if(stack.at(-1)){
        let i=words.lastIndex;
        while(s[i]===' '||s[i]==='\r'||s[i]==='\n'||s[i]==='\t')i++;
        if(s[i]!==':')continue;
        const k=JSON.parse(v);
        check(!stack.at(-1).has(k)&&!['__proto__','constructor','prototype'].includes(k),
              '清单含重复字段或不支持的字段。');
        stack.at(-1).add(k);
      }
    }
    check(!stack.length,'清单未结束。');
    return JSON.parse(s);
  }
  function manifest(m){
    check(obj(m)&&m.schema==='workbench-cad/1'&&m.production_approval===false&&label(m.project,255)
      &&obj(m.files)&&obj(m.source)&&HASH.test(m.source_sha256)&&HASH.test(m.source.pin)
      &&Array.isArray(m.sheets)&&integer(m.sheets.length,1,512)&&typeof m.monochrome==='boolean',
          '请使用工作台导出的 A3 复核图清单。');
    const allowed={
      pit:/^OP-0[12]$/,mine:/^UG-0[1234]$/,road:/^(?:RD-0[13]|RD-02(?:-\d{4,8})?)$/,
      report:/^(?:P01|A–A′|[LBM]\d{2,3})$/
    };
    const kind=m.source.type;
    check(own(allowed,kind),'清单的出图来源不受支持。');
    if(own(m.source,'vent')){
      check(kind==='mine'&&m.source.vent===true&&label(m.source.name,255)&&m.sheets.length===1&&
        m.sheets[0]?.code==='UG-04'&&m.pending_book==null&&!own(m.source,'batch'),
        '通风复核图只接受单张井巷出图。');
    }
    const names=new Set(),codes=new Set();
    function accept(k,ext){
      check(safe(k).endsWith('.'+ext)&&!names.has(k)&&own(m.files,k)&&HASH.test(m.files[k]),
        '登记的图纸文件名或对应摘要无效。');names.add(k);
    }
    accept(m.pdf,'pdf');
    const series=!!m.pending_book;
    if(series){
      check(kind==='road'&&m.index_csv==='断面索引.csv'&&m.sheets.length<=50&&
        m.pending_book.batch===m.source.batch&&Number.isSafeInteger(m.source.batch)&&m.source.batch>=0,
        '待核分册编号或断面索引无效。');
      accept(m.index_csv,'csv');
    }else check(m.index_csv==null,'不接受额外的附表。');
    let entities=0,hasDwg=false;
    for(const [i,row] of m.sheets.entries()){
      check(obj(row)&&label(row.code,20)&&allowed[kind].test(row.code)&&!codes.has(row.code)&&
        label(row.title,256)&&obj(row.dxf)&&obj(row.dxf.types)&&integer(row.dxf.entities,1,120001)&&
        integer(row.dxf.layers,1,512)&&Number.isFinite(row.dxf.view_height)&&row.dxf.view_height>0,
        '第 '+(i+1)+' 页的图签、图号或实体信息无效。');
      const profile=row.code==='RD-03',mm=kind==='report'||profile;
      check(mm?row.dxf.units==='mm'&&row.ratio===(profile?'横纵见图内':'按原图签'):
            row.dxf.units==='m'&&typeof row.ratio==='string'&&/^1\s*:\s*\d+(?:\.\d+)?$/.test(row.ratio),
            '图纸单位与图签不一致。');
      check(own(row,'pit_section')===(row.code==='OP-02')&&own(row,'longitudinal')===profile,
        '剖面或纵断面数据与图号不符。');
      check(own(row,'vent')===(row.code==='UG-04')&&(row.code==='UG-04')===(m.source.vent===true),
        '通风图号与来源或复核表不一致。');
      if(row.code==='UG-04')ventRows(row,m.source);
      if(row.code==='OP-02'){
        const q=row.pit_section;
        check(row.coordinate_basis==='剖面 E、Z / m'&&obj(q)&&q.north===1000&&q.layers===14&&
          [q.east_min,q.east_max,q.z_min,q.z_max].every(Number.isFinite)&&q.east_min<q.east_max&&q.z_min<=q.z_max&&
          integer(q.segments,1,550000)&&integer(q.gaps,0,65000)&&integer(q.touches,0,65000),
          '采场剖面的坐标、范围或统计数据无效。');
      }
      if(profile){
        const q=row.longitudinal;
        check(!series&&!own(m.source,'batch')&&!own(row,'world')&&!own(row,'cross')&&
          row.coordinate_basis==='桩号、高程 / m'&&obj(q)&&q.index===m.source.index&&row.station===q.station&&
          integer(q.stations,2,550000)&&integer(q.index,0,q.stations-1)&&integer(q.ground_count,0,q.stations)&&
          [q.start,q.end,q.station,q.design].every(v=>Number.isFinite(v)&&Math.abs(v)<1e10)&&q.start<q.end&&
          (q.index===0?q.station===q.start:q.station>q.start)&&(q.index===q.stations-1?q.station===q.end:q.station<q.end)&&
          [q.horizontal,q.vertical].every(v=>Number.isFinite(v)&&v>=1&&v<=1e12)&&
          (q.ground===null?q.difference===null&&q.ground_count<q.stations:
            Number.isFinite(q.ground)&&Math.abs(q.ground)<1e10&&q.ground_count>0&&q.difference===q.ground-q.design),
          '纵断面的桩号、断面序号、比例或中桩读数无效。');
        const cross=m.sheets.find(t=>t?.code==='RD-02');
        check(!cross||cross.station===q.station&&cross.cross?.index===q.index,'横断面与纵断面的当前中桩不一致。');
      }
      check(series?/^RD-02-\d{4,8}$/.test(row.code)&&Number.isFinite(row.station)&&obj(row.cross)&&
            (i===0||row.station>m.sheets[i-1].station):!/^RD-02-/.test(row.code),
            '图纸顺序或桩号不符。');
      codes.add(row.code);entities+=row.dxf.entities;
      const safeCode=row.code.replace(/[^A-Za-z0-9_-]/g,'');
      const prefix=String(i+1).padStart(2,'0')+'-'+safeCode+'-';
      accept(row.drawing,'dxf');
      check(row.drawing.startsWith(prefix),'图号与文件顺序不一致。');
      if(row.dwg!==undefined){
        hasDwg=true;const a=row.dwg_readback;
        check(m.sheets.length===1&&m.dwg_verified===true&&m.dwg_requested===true&&obj(a)&&
            row.dwg===row.drawing.slice(0,-4)+'.dwg'&&a.units===row.dxf.units&&a.entities===row.dxf.entities&&
            a.layers===row.dxf.layers&&a.view_height===row.dxf.view_height&&Number.isFinite(a.max_delta)&&a.max_delta>=0,
            'DWG 与转换记录不对应。');
        accept(row.dwg,'dwg');
      }
    }
    check((m.dwg_verified===true)===hasDwg&&names.size===Object.keys(m.files).length,
      '清单含未关联的文件或缺少 DWG。');
    check(entities<=65000,'浏览器版最多同时查看 65,000 个图元，请分卷或单张导出。');
    return names;
  }
  const near=(a,b)=>Math.abs(a-b)<1e-5;
  const texts=(m,layer)=>m.items.filter(t=>t.layer===layer&&t.kind==='TEXT');
  const flowSource={saved:'VSM 存档',independent:'独立试算',none:'无风量来源'};
  const ventID=id=>'V'+String(id).padStart(3,'0');
  const controls={
    door:['风门',{open:'开启',closed:'关闭有漏风'}],regulator:['调节风窗',{open:'全开',throttled:'调节中'}],
    stopping:['密闭',{sealed:'完全密闭',leaky:'有漏风'}],curtain:['风帘',{raised:'掀起',lowered:'放下'}]
  };
  const doors={ordinary:'普通风门',automatic:'自动风门',regulating:'调节风门',unknown:'风门（门型待核）'};
  function ventRows(row,source){
    const v=row.vent,invalid='通风复核表的范围、来源或选中风路不符。';
    check(obj(v)&&typeof v.source==='string'&&own(flowSource,v.source)&&row.coordinate_basis==='平面坐标 / m'&&
      !own(row,'normal_section')&&!own(row,'cross')&&integer(row.airway,1,999999999)&&
      (source.airway===null||source.airway===row.airway)&&integer(v.physical_count,1,6000)&&
      integer(v.control_count,0,v.physical_count)&&integer(v.excluded,0,6000-v.physical_count)&&
      Array.isArray(v.rows)&&integer(v.rows.length,1,Math.min(7,v.physical_count))&&v.rows[0]?.id===row.airway,invalid);
    // Older sheets have neither a histogram nor per-door fields. The histogram
    // describes this register only, including doors whose location is unknown.
    const typed=own(v,'door_types'),counts=Object.fromEntries(Object.keys(doors).map(k=>[k,0]));
    const mismatch='通风复核表的风门类型或选列数量不符。';
    check(!own(v,'door_type')&&(!typed||obj(v.door_types)&&Object.keys(v.door_types).length===Object.keys(doors).length),mismatch);
    const ids=new Set(),number=n=>Number.isFinite(n)&&Math.abs(n)<=1e9;
    let count=0;
    for(const r of v.rows){
      check(obj(r)&&integer(r.id,1,999999999)&&!ids.has(r.id)&&typeof r.control==='boolean'&&
        typeof r.arrow==='boolean'&&typeof r.labelled==='boolean'&&
        (r.kind===null?r.state===null:r.control&&typeof r.kind==='string'&&own(controls,r.kind)&&
          (r.state===null||typeof r.state==='string'&&own(controls[r.kind][1],r.state)))&&
        (r.position===null?r.point_m===null:r.kind&&number(r.position)&&r.position>0&&r.position<1&&
          Array.isArray(r.point_m)&&r.point_m.length===3&&r.point_m.every(number))&&
        (r.q===null||v.source!=='none'&&number(r.q)),invalid);
      check(!own(r,'door_types')&&own(r,'door_type')===(typed&&r.kind==='door'),mismatch);
      if(typed&&r.kind==='door'){
        check(typeof r.door_type==='string'&&own(doors,r.door_type),mismatch);
        counts[r.door_type]++;
      }
      ids.add(r.id);if(r.control)count++;
      const q=r.q,dir=q===null?'missing':r.state==='sealed'&&Math.abs(q)>1e-9?'conflict':
        !q?'zero':Math.abs(q)<=1e-7?'near':q>0?'forward':'reverse';
      check(r.direction===dir&&(!r.arrow||dir==='forward'||dir==='reverse'),'通风复核表的风量和风向不符。');
    }
    check(count<=v.control_count&&v.control_count-count<=v.physical_count-v.rows.length&&
      (count||v.rows.some(r=>r.q!==null)),invalid);
    if(typed)check(Object.keys(doors).every(k=>own(v.door_types,k)&&v.door_types[k]===counts[k]),mismatch);
  }
  function ventPosition(r){
    if(r.position===null)return r.control?'位置待核':'—';
    const p=r.position*100;
    const text=(p*8%4===1?Math.trunc(p*100)/100:p).toFixed(2);
    return (text==='0.00'?'<0.01':text==='100.00'?'>99.99':text)+' %';
  }
  function checkVent(model,row){
    const v=row.vent,tag=ventID(row.airway),bad='图面编号、选中风路或风量来源与清单不一致。';
    function cell(layer,x,y){
      const list=texts(model,layer).filter(t=>near(t.points[0][0],x)&&near(t.points[0][1],y));
      check(list.length===1,bad);
      return list[0].value;
    }
    const sub=cell('TITLE',307,26.2),panel=cell('PANEL_TEXT',330,38.7);
    check(cell('TITLE',320,26.6)==='UG-04'&&cell('TITLE',18,26.4)===row.title&&
      [sub,panel].every(t=>t.match(/\bV\d+\b/g)?.join()===tag)&&sub.split('/').at(-1).trim()===flowSource[v.source],bad);
    const axes=model.items.filter(t=>t.layer==='VENT_AXIS'||t.layer==='VENT_FOCUS');
    check(model.box?.join(',')==='34,44,305,168'&&cell('GRID_TEXT',14,39)==='N / m'&&cell('GRID_TEXT',280,39)==='E / m'&&
      axes.length===v.rows.length&&axes.filter(t=>t.layer==='VENT_FOCUS').length===1&&
      axes.every(t=>(c.ventLine(t)||t.kind==='CIRCLE')&&t.points.every(p=>c.inside(p,model.box))),
      '风路轴线或主图坐标框不符。');
    // Read the fixed register, independent of DXF entity order, colours and editable legend text.
    const table=texts(model,'VENT_REGISTER').sort((a,b)=>a.points[0][1]-b.points[0][1]||a.points[0][0]-b.points[0][0]);
    const directions={forward:'正向',reverse:'反向',zero:'零风量',near:'近零',missing:'缺测',conflict:'密闭读数冲突'};
    check(table.length===v.rows.length*6,bad);
    const labels=new Map();
    for(const [i,r] of v.rows.entries()){
      const cells=table.slice(i*6,i*6+6),xs=[18,44,r.kind?116:105,163,246,254];
      const q=r.q,amount=q!==null&&q!==0&&Math.abs(q)<.0005?
        (q>0?'+':'')+q.toExponential(3).replace(/e-(\d)$/,'e-0$1'):reading(q,true);
      const direction=cells[5].value,word=directions[r.direction];
      const typed=own(r,'door_type'),name=typed?doors[r.door_type]:controls[r.kind]?.[0];
      const state=controls[r.kind]?.[1][r.state]||'状态待核';
      const facility=r.kind?name+' · '+state:
        r.control?'类型待核':'无设施记录';
      if(r.labelled){
        // The plan can abbreviate a located door to fit. The register and
        // selected detail always retain the complete type and state.
        const id=ventID(r.id),allowed=[id];
        if(r.point_m){
          allowed.push(id+'   '+facility);
          if(typed){
            const short=id+' '+(r.door_type==='unknown'?'门型待核':name);
            allowed.push(short,short+'·'+state);
          }
        }
        labels.set(id,allowed);
      }
      check(cells.every((t,j)=>near(t.points[0][0],xs[j])&&near(t.points[0][1],196.8+10*i))&&
        cells[0].value===ventID(r.id)&&cells[2].value===facility&&cells[3].value===ventPosition(r)&&cells[4].value===amount&&
        (direction===word||(['forward','reverse'].includes(r.direction)&&[word+' · 上行',word+' · 下行'].includes(direction))),
        '图面风路复核表的编号、设施、位置、风量或方向与清单不符。');
      if(i===0){
        const detail=flowSource[v.source]+'    '+(q===null?'风量缺测':amount+' m³/s    '+direction);
        check(cell('VENT_DETAIL',320,51)===facility&&cell('VENT_DETAIL',320,68)===detail,
          '选中风路详情与复核表不符。');
      }
    }
    for(const {value} of texts(model,'VENT_LABEL')){
      const id=value.split(' ',1)[0];
      check(labels.get(id)?.includes(value),bad);
      labels.delete(id);
    }
    check(!labels.size,bad);
  }
  function checkPit(m,q){
    check(c.pitFrame(m),'采场剖面的坐标框、E/Z 轴或剖切位置不一致。');
    const paths=m.items.filter(t=>t.layer.startsWith('PIT_SEC_'));
    const invalid='采场交线图层、方向或坐标范围与清单不一致。';
    check(paths.length>=q.layers&&new Set(paths.map(t=>t.layer)).size===5,invalid);
    let z0=Infinity,z1=-Infinity,n=0,gaps=0,end;
    for(const path of paths.sort((a,b)=>a.points[0][0]-b.points[0][0])){
      check(c.pitLine(path.layer)&&!path.closed&&['LINE','LWPOLYLINE'].includes(path.kind),invalid);
      n+=path.points.length-1;
      for(const [i,p] of path.points.entries()){
        const xy=c.world(m,p);
        check(xy&&(!end||xy[0]>=end[0]&&(!i||xy[0]>end[0])),invalid);
        if(!end)check(near(xy[0],q.east_min),invalid);
        else if(!i&&(xy[0]!==end[0]||xy[1]!==end[1]))gaps++;
        z0=Math.min(z0,xy[1]);z1=Math.max(z1,xy[1]);end=xy;
      }
    }
    check(near(end[0],q.east_max)&&near(z0,q.z_min)&&near(z1,q.z_max)&&n===q.segments,invalid);
    const table=texts(m,'TABLE_TEXT').map(t=>t.value);
    const ticks=m.items.filter(t=>t.layer==='PIT_SECTION_WARN'&&t.kind==='LINE');
    check(gaps===q.gaps&&ticks.length===2*(gaps+q.touches)&&table.includes(q.layers+' 层')&&
      table.includes(paths.length+' 条 / '+n+' 段')&&table.includes(gaps+' 处 / '+q.touches+' 点'),
      '剖面的图层、线段、缺口或孤立触点统计不一致。');
  }
  // The exporter rounds decimal stations half up, but binary heights to nearest even.
  function stationLabel(s){
    const [a,b='']=String(Math.abs(s)<.0005?0:Math.abs(s)).split('.');
    const mm=String(Number(a+b.padEnd(3,'0').slice(0,3))+Number(b[3]>='5')).padStart(7,'0');
    return (s<0?'-K':'K')+mm.slice(0,-6)+'+'+mm.slice(-6,-3)+'.'+mm.slice(-3);
  }
  function reading(v,signed=false){
    if(v===null)return '缺测';
    if(Math.abs(v)<.0005)return '0.000';
    // Exact binary halfway cases are odd multiples of 1/16 m.
    if(Math.abs(v)*16%4===1)v=Math.trunc(v*1000)/1000;
    return (signed&&v>0?'+':'')+v.toFixed(3);
  }
  function checkProfile(m,q){
    const label=stationLabel(q.station),selected=texts(m,'PROFILE_SELECTED');
    const values=texts(m,'PROFILE_VALUE').sort((a,b)=>a.points[0][1]-b.points[0][1]);
    const expected=[label,String(q.index+1),reading(q.design),reading(q.ground),reading(q.difference,true)];
    check(!m.box&&m.unit==='mm'&&selected.length===1&&selected[0].value===label&&values.length===5&&
      values.every((t,i)=>t.value===expected[i]&&(!i||t.points[0][1]>values[i-1].points[0][1])),
      '纵断面图中的当前桩、序号、高程或高差与清单不一致。');
    const scale=texts(m,'PROFILE_SCALE').map(t=>t.value);
    check(scale.length===2&&scale.includes('横向  1 : '+q.horizontal)&&scale.includes('纵向  1 : '+q.vertical),
      '纵断面横纵比例与清单不一致。');
    const lines=layer=>m.items.filter(t=>t.layer===layer&&['LINE','LWPOLYLINE'].includes(t.kind)&&!t.closed);
    const design=lines('PROFILE_TRACE'),marker=lines('PROFILE_SELECTED');
    const x=s=>170+((s-q.start)-(q.end-q.start)/2)*1000/q.horizontal;
    const xy=design[0]?.points;
    check(design.length===1&&xy.length===q.stations&&near(xy[0][0],x(q.start))&&near(xy.at(-1)[0],x(q.end))&&
      near(xy[q.index][0],x(q.station))&&near(selected[0].points[0][0],x(q.station))&&
      near(selected[0].points[0][1],50)&&marker.length===1&&
      marker[0].points.every(p=>near(p[0],x(q.station)))&&
      m.items.reduce((n,t)=>t.layer==='PROFILE_GROUND'?n+t.points.length:n,0)===q.ground_count,
      '纵断面设计线、中桩标线或地面读数数量不符。');
  }
  function checkedIdentity(model,row,m){
    let airway;
    if(row.code==='OP-02'||row.code==='RD-03'||row.code==='UG-04'){
      const title=texts(model,'TITLE');
      for(const [x,value] of [[365,row.coordinate_basis],[357.8,row.ratio]]){
        const field=title.filter(t=>near(t.points[0][0],x)&&near(t.points[0][1],259.7));
        check(field.length===1&&field[0].value===value,'图签坐标单位或比例与清单不符。');
      }
      if(row.code==='OP-02')checkPit(model,row.pit_section);
      else if(row.code==='RD-03')checkProfile(model,row.longitudinal);
      else checkVent(model,row);
    }
    if(row.code==='UG-04')airway=row.airway;
    else if(m.source.type==='mine'){
      const tag=c.airwayTag(model,row.code);
      airway=tag&&Number(tag.slice(1));
      check(integer(airway,1,Number.MAX_SAFE_INTEGER)&&
        (row.airway==null||row.airway===airway)&&(m.source.airway==null||m.source.airway===airway),
        '清单与图面上的巷段编号不一致。');
    }
    if(row.code==='UG-03'&&row.normal_section!==undefined){
      const q=row.normal_section,profiles=model.items.filter(t=>t.layer==='SECTION_PROFILE'&&t.kind==='LWPOLYLINE');
      check(profiles.length===1&&profiles[0].closed&&obj(q)&&q.unit==='m'&&q.vertices===profiles[0].points.length
        &&Array.isArray(q.axes)&&q.axes.join('|')==='U|V','断面轮廓与清单不一致。');
      const points=profiles[0].points.map(p=>c.world(model,p));
      check(points.every(Boolean)&&points.length>=3,'断面轮廓超出主图。');
      const [u,v]=points[0];let area=0,perimeter=0,x0=u,x1=u,y0=v,y1=v;
      for(let i=0;i<points.length;i++){
        const [x,y]=points[i],[xx,yy]=points[(i+1)%points.length];
        x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y);
        area+=(x-u)*(yy-v)-(xx-u)*(y-v);perimeter+=Math.hypot(xx-x,yy-y);
      }
      const close=(value,expected,tolerance)=>Number.isFinite(value)&&value>0&&Math.abs(value-expected)<=tolerance;
      const error=Math.max(1e-7,model.scale*2e-6);
      check(close(q.width_m,x1-x0,error)&&close(q.height_m,y1-y0,error)&&
        close(q.area_m2,Math.abs(area)/2,error*Math.max(perimeter,1))&&close(q.perimeter_m,perimeter,error*points.length),
        '断面宽高、面积或周长与图面轮廓不一致。');
    }
    if(row.code.startsWith('RD-02')){
      const match=/^(-?)K(\d+)\+(\d{3})\.(\d{3}) /.exec(row.title);
      check(match,'道路桩号格式不符。');
      const station=(match[1]? -1:1)*(Number(match[2])*1000+Number(match[3])+Number(match[4])/1000);
      check(row.station===undefined||Number.isFinite(row.station)&&Math.abs(row.station-station)<=0.000500001,
         '清单桩号与图面不一致。');
      if(row.cross!==undefined){
        const q=row.cross;
        check(obj(q)&&integer(q.index,0,100000000)&&(m.pending_book?
          row.code==='RD-02-'+String(q.index+1).padStart(4,'0'):q.index===m.source.index),
          '断面序号与图面不符。');
        const tag=model.items.find(t=>t.layer==='TITLE'&&/^第 [\d,]+ 断面/.test(t.value));
        check(tag&&Number(tag.value.split(' ')[1].replaceAll(',',''))===q.index+1,'断面图签中的序号不一致。');
      }
    }
    return airway;
  }
  // Reading an older page is still useful without the additional evidence
  // required to compare revisions. Never reconstruct a station from a title.
  function roadIdentity(model,row,m){
    const {name,pin}=m.source;
    if(!label(name,255)||pin!==m.source_sha256)return null;
    const title=texts(model,'TITLE');
    function matches(x,y,expected){
      const cells=title.filter(t=>near(t.points[0][0],x)&&near(t.points[0][1],y));
      return cells.length===1&&cells[0].value===expected;
    }
    // Same abbreviated name and source index as the exported A3 title block.
    // Keep the full source name for comparisons, even if both captions truncate.
    const chars=Array.from(name.trim().replace(/\s+/g,' '));
    const printed=(chars.length>31?chars.slice(0,28).join('')+'...':chars.join(''))
      .replaceAll('%%','％％').replaceAll('^','＾');
    if(!matches(307,18.5,printed)||!matches(358,271.7,pin.slice(0,11)))return null;
    if(row.code==='RD-01')return {name};
    if(!row.code.startsWith('RD-02'))return null;
    const q=row.cross,station=row.station;
    if(!Number.isFinite(station)||Math.abs(station)>=1e10||!row.title.startsWith(stationLabel(station)+' ')||
       !integer(q?.index,0,100000000)||!Array.isArray(q.center)||q.center.length!==3||
       !q.center.every(Number.isFinite))return null;
    return {name,station,index:q.index,east:q.center[0],north:q.center[1]};
  }
  function labels(s,kind){
    const isCross=s.code.startsWith('RD-02');
    const symbol={pit:'pit',mine:s.code==='UG-03'?'box':s.code==='UG-01'?'net':'focus',
      road:isCross?'cross':'road',report:'paper'}[kind];
    const subject={pit:'露天',mine:'地下',road:'道路',report:'报告'}[kind];
    const title=s.title;
    let short=title;
    if(isCross)short=title.replace(' 道路横断面图','');
    if(s.code==='UG-03'&&integer(s.airway,1,999999))short='V'+String(s.airway).padStart(3,'0')+' · 法向断面';
    if(s.code==='UG-04')short=ventID(s.airway)+' · 通风复核';
    if(short.length>16)short=short.slice(0,15)+'…';
    let caption='量距仅适用于主图坐标框，插图采用独立比例。';
    if(kind==='report')caption='封存图按图面毫米显示。模型量距仅适用于带等比米制坐标的图纸。';
    else if(s.code==='RD-01')caption='仅左侧平面可量距，中桩高程图纵横比例不同。';
    else if(isCross)caption='偏距与高程等比显示，端点高差为原地面高程减设计高程。';
    else if(s.code==='UG-03')caption='本图使用局部 U、V 坐标，模型空间按米量距。';
    else if(s.code==='UG-04')caption=ventID(s.airway)+' · '+flowSource[s.vent.source]+' · 可量取风路轴线的平面投影。风量和方向以表中记录为准。';
    else if(s.code==='OP-01')caption='坐标单位为米，主图边界以坐标网外框为准。';
    else if(s.code==='OP-02')caption='N=1000 m，横轴东坐标 E，纵轴高程 Z。仅主图等比，左下位置图供定位。';
    else if(s.code==='RD-03'){
      const q=s.longitudinal,station=stationLabel(q.station);
      const height=v=>reading(v)+(v===null?'':' m');
      caption=station+' · 第 '+(q.index+1)+' 断面 · 设计 '+height(q.design)+' · 地面 '+height(q.ground)+
        ' · 地面减设计 '+reading(q.difference,true)+(q.difference===null?'':' m')+'。横纵分别定标，不支持模型量距和等比叠图。';
      return {subject,short,title,symbol,caption,longitudinal:q,stationLabel:station};
    }
    return {subject,short,title,caption,symbol};
  }
  function verifyCSV(data,m){
    const lines=text(data).trimEnd().split(/\r?\n/);
    check(lines.length===m.sheets.length+1&&lines.shift()==='图册页码,图号,路线断面序号,桩号,里程_m,中桩东坐标_m,中桩北坐标_m,中桩设计高程_m,左侧状态,左侧高差_m,右侧状态,右侧高差_m,DXF文件',
      '断面索引的标题或页数不一致。');
    for(const [i,line] of lines.entries()){
      const r=line.split(','),s=m.sheets[i],q=s.cross,station=s.title.split(' ')[0];
      const number=(v,k)=>typeof v==='string'&&/^[-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?$/i.test(v)&&Number.isFinite(k)&&Number(v)===k;
      check(r.length===13&&r[0]===String(i+1)&&r[1]===s.code&&integer(q.index,0,100000000)&&r[2]===String(q.index+1)&&
        r[3]===(s.station<0?"'":'')+station&&/^[-]?K\d+\+\d{3}\.\d{3}$/.test(station)&&number(r[4],s.station)&&
        Array.isArray(q.center)&&q.center.length===3&&q.center.every((k,j)=>number(r[5+j],k))&&
        Array.isArray(q.gaps)&&q.gaps.length===2&&Array.isArray(q.status)&&q.status.length===2&&q.status.includes('待核')&&
        q.status.every((v,j)=>r[8+2*j]===v&&(['待核','已对照'].includes(v)?number(r[9+2*j],q.gaps[j]):
          v==='缺地面'&&q.gaps[j]===null&&r[9+2*j]===''))&&r[12]===s.drawing,
        '第 '+(i+1)+' 张与断面索引不一致。');
    }
    check(m.sheets[0].title.startsWith(m.pending_book.first+' ')&&m.sheets.at(-1).title.startsWith(m.pending_book.last+' '),
      '断面索引与分册范围不对应。');
  }
  // ReportLab writes direct byte lengths. Examine dictionaries and page objects,
  // never scan compressed streams for names such as "/JS".
  function checkPDF(bytes,pages){
    const raw=new TextDecoder('latin1').decode(bytes);
    const reject='PDF 页数或文件格式不符。';
    check(raw.startsWith('%PDF-')&&raw.trimEnd().endsWith('%%EOF'),reject);
    const start=/^stream\r?\n/gm;
    let hit,pos=0,found=0;
    const inspect=s=>{
      const names=s.replace(/#([0-9a-fA-F]{2})/g,(_,a)=>String.fromCharCode(parseInt(a,16)));
      check(!/\/(?:JavaScript|JS|Launch|OpenAction|EmbeddedFile|URI|ObjStm|AA|RichMedia)\b/.test(names),reject);
      found+=(names.match(/\/Type\s*\/Page\b/g)||[]).length;
    };
    while((hit=start.exec(raw))){
      const head=raw.slice(pos,hit.index);
      inspect(head);
      const d=head.slice(-320),match=/\/Length\s+(\d{1,9})(?:\s+\/Length1\s+\d{1,9})?\s*>>\s*$/.exec(d);
      check(match&&/\/Filter\s*\[\s*(?:\/ASCII85Decode\s+)?\/FlateDecode\s*\]/.test(d),reject);
      const end=start.lastIndex+Number(match[1]);
      check(end<=raw.length&&raw.startsWith('endstream',end)&&/\s/.test(raw[end+9]),reject);
      start.lastIndex=pos=end+9;
    }
    inspect(raw.slice(pos));
    check(found===pages,reject);
  }
  async function parseFiles(files,external='',onProgress=()=>{}){
    const chosen=new Map(),keys=new Set();
    let size=0;
    check(files.length>=3&&files.length<=516,'请选择一个出图文件夹内的整套文件，须有清单、DXF 和 PDF。');
    for(const f of files){
      const nm=safe(f.name),key=nm.normalize('NFKC').toLowerCase();
      check(!keys.has(key),'选中的文件名重复。请只打开一套图纸。');keys.add(key);
      check(integer(f.size,1,nm===index?3*M:nm.endsWith('.dxf')?8*M:64*M),'文件为空或超出浏览器查看范围。');
      size+=f.size;chosen.set(nm,f);
    }
    check(size<=128*M,'文件合计超过 128 MiB，请分册导出。');
    check(chosen.has(index),'缺少图纸清单.json。请在同一个出图文件夹内全选文件。');
    const read=async name=>{
      const f=chosen.get(name);check(!!f,'缺少文件 '+name);
      const raw=new Uint8Array(await f.arrayBuffer());
      check(raw.length===f.size,'读取文件期间长度改变。');return raw;
    };
    const raw=await read(index),seal=await sha(raw),expected=external.trim().toLowerCase();
    check(!expected||(HASH.test(expected)&&seal===expected),'清单摘要与另外留存的 SHA-256 不一致。');
    const m=parse(raw),names=manifest(m),checked=new Map();
    for(const n of names)check(chosen.has(n),'缺少文件 '+n);
    check(names.size+1===chosen.size,'所选文件与图纸清单不符，请只选择这次导出的整套文件。');
    let i=0;
    for(const name of names){
      onProgress('逐项核对 '+(++i)+' / '+names.size);
      const bytes=await read(name);
      check(await sha(bytes)===m.files[name],'文件有变化，已停止打开。'+name);
      checked.set(name,bytes);
    }
    const pdf=checked.get(m.pdf);
    checkPDF(pdf,m.sheets.length);
    if(m.index_csv)verifyCSV(checked.get(m.index_csv),m);
    const sheets=[];
    let totalVertices=0;
    for(const [k,r] of m.sheets.entries()){
      const ratio=r.dxf.units==='m'?Number(r.ratio.split(':')[1]):null;
      const v={title:r.title,code:r.code,project:m.project,ratio,dxf:r.dxf,files:{}};
      const bytes=checked.get(r.drawing);
      onProgress('正在读取矢量图层 '+(k+1)+' / '+m.sheets.length);
      const model=c.geometry(bytes,v);
      const airway=checkedIdentity(model,r,m);
      if(m.source.type==='road'&&r.code!=='RD-03')v.road=roadIdentity(model,r,m);
      Object.assign(v,labels({...r,airway},m.source.type));
      if(r.code.startsWith('RD-02')){
        const hint=v.road?'第 '+(v.road.index+1)+' 断面 · 原始里程 '+v.road.station+' m · '+v.road.name:
          '清单与图面不足以确认断面身份，已停用叠图';
        v.caption=hint+'。'+v.caption;
      }
      totalVertices+=model.items.reduce((a,t)=>a+t.points.length,0);
      check(totalVertices<=550000,'图册顶点数量过多，请分册导出。');
      v.model=model;v.files.dxf={name:r.drawing,bytes,digest:m.files[r.drawing]};
      if(r.dwg){
        const dwg=checked.get(r.dwg);check(text(dwg.subarray(0,6))==='AC1032','DWG 文件头不匹配。');
        v.files.dwg={name:r.dwg,bytes:dwg};
      }
      if(m.sheets.length===1)v.files.pdf={name:m.pdf,bytes:pdf};
      sheets.push(v);
      if(k%4===3)await new Promise(resolve=>setTimeout(resolve,0));
    }
    const bind=k=>k?{name:k,bytes:checked.get(k)}:null;
    return {sheets,seal,pinned:!!expected,imported:true,monochrome:m.monochrome,full:m.sheets.length>1?bind(m.pdf):null,
      csv:bind(m.index_csv),source:m.source_sha256};
  }
  return {parseFiles,parse,manifest,verifyCSV,safe,checkPDF,checkedIdentity};
}
module.exports=localReview;
