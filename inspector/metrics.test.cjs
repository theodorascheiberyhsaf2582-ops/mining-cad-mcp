'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const c=require('./core.cjs')(),factory=require('./metrics.cjs');
const {paths,nearest,measure}=factory(c);
const model={unit:'m',box:[20,30,300,250],view:{cx:0,cy:0},scale:2,items:[]};
const poly=(points,closed=true,layer='PIT_RIM')=>({kind:'LWPOLYLINE',layer,points,closed});
const line=(layer,points=[[80,80],[100,80]])=>({kind:'LINE',layer,points});
const close=(a,b,eps=1e-8)=>assert.ok(Math.abs(a-b)<=eps,[a,b]);

test('serializable factory and original indices, metric viewport and layer restrictions',()=>{
  const embedded=require('node:vm').runInNewContext('('+factory.toString()+')')(c);
  const items=['FRAME','GRID_BORDER','DIM','LEGEND','LEADER','VERTICAL','SLOPE_TICK',
    'SECTION_CENTER','PROFILE_TRACE','GAP_LINE','FILL_BUILDING'].map(k=>line(k));
  items.push({...line('FOCUS_AXIS'),kind:'HATCH'},line('RAMP_AXIS',[[15,35],[100,70]]),
    line('DESIGN_LINE',[[90,90],[90,90]]),line('FOCUS_AXIS',[[20,30],[300,250]]));
  const sample={...model,items};
  const found=embedded.paths(sample);
  assert.equal(found.length,1);
  assert.equal(found[0].index,items.length-1);
  assert.equal(found[0].closed,false);
  assert.equal(paths({...sample,unit:'mm'}).length,0);
  assert.equal(paths({...sample,box:null}).length,0);
  assert.equal(measure({...sample,box:null},found[0]).length,null);
});

test('closest point on an edge, end clamping and closing segment, never the filled interior',()=>{
  const rows=paths({...model,items:[poly([[40,40],[70,40],[70,70],[40,70]])]});
  assert.deepEqual(nearest(rows,[55,55],3),[]);
  const [hit]=nearest(rows,[38,50],2);
  assert.deepEqual(hit.at,[40,50]);
  assert.equal(hit.distance,2);
  assert.deepEqual(nearest(rows,[38,38],3)[0].at,[40,40]);
  assert.equal(nearest(rows,[40,40],0).length,1);
  assert.equal(nearest(rows,[38,38],2).length,0);
});

test('different coincident entities remain selectable, duplicate edges yield one hit per index',()=>{
  const rows=paths({...model,items:[
    poly([[80,80],[100,80],[80,80]],false,'ROAD_EDGE'),line('LEVEL_AXIS'),
    line('FOCUS_AXIS'),line('ALIGNMENT'),line('RAMP_AXIS',[[80,81],[100,81]])
  ]});
  assert.deepEqual(nearest([...rows,rows[2]],[91,81],2).map(h=>h.index),[4,2,3,0,1]);
  assert.deepEqual(nearest(rows,[91,80],0,new Set(['FOCUS_AXIS'])).map(h=>h.index),[3,0,1]);
  const m=measure(model,rows[0]);
  assert.equal(m.length,80);assert.equal(m.closed,false);
  assert.equal(m.area,null);assert.ok(m.reason);
});

test('2D perimeter and absolute area are invariant under reversal and large model translations',()=>{
  const shifted={...model,scale:.01,view:{cx:1e12,cy:-1e12}};
  const points=[[60,60],[60,60],[76,60],[76,68],[60,68],[60,60],[60,60]];
  for(const ring of [points,points.slice().reverse()]){
    const [p]=paths({...shifted,items:[poly(ring)]});
    assert.equal(p.points.length,4);
    const m=measure(shifted,p);
    assert.equal(m.vertices,4);
    assert.deepEqual(m.start,c.world(shifted,ring[0]));
    assert.deepEqual(m.end,m.start);
    close(m.area,.0128,1e-12);close(m.length,.48,1e-12);
    assert.equal(m.reason,'');
  }
  assert.equal(points.length,7);
  const concave=poly([[40,40],[50,40],[60,40],[60,50],[50,50],[50,60],[40,60]]);
  close(measure(model,concave).area,1200);
});

test('reject non-simple, folded, touching, repeated and degenerate rings while retaining length',()=>{
  for(const points of [
    [[40,40],[64,60],[40,60],[60,40]],
    [[40,40],[60,40],[48,40],[48,60],[40,60]],
    [[40,40],[60,40],[60,60],[50,40],[40,60]],
    [[40,40],[60,40],[60,60],[40,60],[40,40],[60,40],[60,60],[40,60]],
    [[40,40],[60,40],[60,60],[40,60],[40,50],[55,50],[55,40],[45,40]],
    [[40,40],[55,40],[60,40]],[[40,40],[50,50]],[[40,40],[40,40]]
  ]){
    const m=measure(model,poly(points));
    assert.ok(Number.isFinite(m.length));assert.equal(m.area,null);assert.ok(m.reason);
  }
  const ring=poly(Array.from({length:17000},(_,i)=>{
    const t=2*Math.PI*i/17000;return [90+30*Math.cos(t),90+30*Math.sin(t)];
  }));
  const m=measure(model,ring);
  close(m.length,120*Math.PI,.00001);
  assert.equal(m.area,null);assert.match(m.reason,/过多/);
});

test('published teaching sheets agree with independent edge sums and printed values',()=>{
  // The published fictitious drawings are test fixtures only.
  const data=require('../viewer/build.cjs').bundle();
  assert.equal(data.sheets.length,3);
  const expected=new Set(['PIT_RIM','FOCUS_AXIS','SECTION_PROFILE']);
  for(const sheet of data.sheets){
    const m=c.geometry(Buffer.from(sheet.files.dxf.content,'base64'),sheet);
    const rows=paths(m),path=rows.find(p=>expected.has(p.layer));
    assert.ok(path);expected.delete(path.layer);
    const raw=m.items[path.index],value=measure(m,path);
    assert.equal(raw.layer,path.layer);
    assert.ok(rows.every(p=>p.points.every(q=>c.inside(q,m.box))));
    assert.ok(rows.every(p=>!['DIMENSION','VERTICAL','GRID_BORDER','LEADER','SLOPE_TICK'].includes(p.layer)));
    const q=raw.points.map(p=>c.world(m,p));
    if(raw.closed)q.push(q[0]);
    let total=0,area=0;
    for(let i=1;i<q.length;i++){
      const [x,y]=q[i-1],[u,v]=q[i];
      total+=Math.hypot(u-x,v-y);area+=(x+u)*(v-y)/2;
    }
    close(value.length,total,.00001);
    assert.deepEqual(value.start,q[0]);assert.deepEqual(value.end,q.at(-1));
    if(raw.closed){assert.ok(value.area>0);close(value.area,Math.abs(area),.00001);}
    else assert.equal(value.area,null);
    const fields=m.items.filter(t=>t.value).map(t=>t.value);
    function printed(label){
      const i=fields.indexOf(label);assert.ok(i>=0);return parseFloat(fields[i+1]);
    }
    if(path.layer==='FOCUS_AXIS'){
      assert.equal(nearest(rows,path.points[0],.001)[0].index,path.index);
      close(value.length,printed('水平投影长'),.0005);
    }
    if(path.layer==='SECTION_PROFILE'){
      close(value.length,printed('轮廓周长'),.0005);close(value.area,printed('轮廓面积'),.0005);
    }
  }
  assert.equal(expected.size,0);
});
