'use strict';
// Synthetic projections only. No engineering files, display or WebGL required.
const assert=require('node:assert/strict');
const {test}=require('node:test');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const window={};
const src=path.join(__dirname,'../skills/mining-cad/scripts/desk_view.js');
vm.runInNewContext(fs.readFileSync(fs.existsSync(src)?src:path.join(__dirname,'desk_view.js'),'utf8'),{window});
const {View}=window.MineView;
const kinds=['door','regulator','stopping','curtain'];
const states=['closed','throttled','sealed','lowered'];
const titles=['风门（关闭有漏风）','调节风窗（调节中）','密闭（完全密闭）','风帘（放下）'];
function piece(id,x=230,y=160,k=id-1){
  const row={airway_id:id,start_node:'S'+id,end_node:'T'+id,role:'retained',
    width_m:4,height_m:4.5,length_m:160,independent_m3s:-1.25,
    control:{kind:kinds[k],state:states[k],label:titles[k],position:.5,point_m:[1000+x,2000+y,300]}};
  return {row,a:[x-80,y,0],b:[x+80,y,0]};
}
function make(...pieces){
  return Object.assign(Object.create(View.prototype),{
    w:530,h:340,kind:'mine',id:1,s:1,origin:[1000,2000,300],pieces,at:p=>p,
    layers:{axis:true,solid:false,nodes:true,flow:true},
    cad:{get:()=>({}),locked:()=>false,hidden:()=>false,picked:()=>false}
  });
}
function render(v){
  const queue=[],g={measureText:s=>({width:[...s].reduce((n,c)=>n+(c.charCodeAt(0)<128?7:12),0)})};
  Object.defineProperty(g,'globalAlpha',{set:value=>queue.push(['alpha',value])});
  for(const k of ['lineTo','moveTo','stroke','closePath','fill','fillText','strokeText','arc',
                  'roundRect','beginPath','restore','save','setLineDash']){
    g[k]=(...args)=>queue.push([k,...args]);
  }
  v.drawMine(g);
  return {queue,text:queue.filter(r=>r[0]==='fillText').map(r=>r[1]).join(' '),
          cards:v.facilityHits.filter(o=>o.leader),counts:v.facilityHits.filter(o=>!o.leader)};
}
const centre=([l,t,r,b])=>[(l+r)/2,(t+b)/2];
const intersects=([l,t,r,b],box)=>l<box[2]&&t<box[3]&&r>box[0]&&b>box[1];
const hit=(v,p,all=false)=>[...v.targets(...p,all)];

test('emphasis keeps off-category symbols pickable and retains active signed flow and missing-flow warnings',()=>{
  const v=make(piece(1,120,150),piece(2,385,150),piece(4,250,255));
  v.model={};v.facilityFilter={model:v.model,kind:'regulator'};
  const {queue,text}=render(v);
  assert.ok(queue.some(r=>r[0]==='arc'&&r[1]===385&&r[2]===150&&r[3]===14));
  assert.ok(queue.some(r=>r[0]==='alpha'&&r[1]<1));
  assert.match(text,/T1 → S1.*试算 -1.250 m³\/s/);
  assert.deepEqual(hit(v,[250,255]),[4]);
  v.shade={mode:'flow',values:new Map(),colors:new Map()};
  assert.match(render(v).text,/风量待核对/);
  for(const reset of [()=>{v.trialControls=new Set([1]);},()=>{v.trialControls=null;v.station={reserve:()=>[]};},
    ()=>{v.station=null;v.model={};}]){
    reset();const next=render(v);
    assert.ok(!next.queue.some(r=>r[0]==='arc'&&r[3]===14));
  }
});
test('coincident symbols give the emphasized kind first hit and reset to the selected one after clear',()=>{
  const v=make(piece(1),piece(2),piece(3));v.model={};
  v.facilityFilter={kind:'stopping',model:v.model};
  const {counts,text}=render(v);assert.match(text,/×3/);
  assert.deepEqual(hit(v,[230,160]),[3]);assert.deepEqual(hit(v,centre(counts[0].box),true),[3,1,2]);
  v.facilityFilter=null;render(v);assert.deepEqual(hit(v,[230,160]),[1]);
});

test('states, matching source, signed flow, reversal, missing data and individual symbols',()=>{
  const shapes=new Set();
  for(let i=0;i<kinds.length;i++){
    const p=piece(1,240,160,i),v=make(p);
    const before=structuredClone(p);
    const {text,queue,cards}=render(v);
    assert.ok(text.includes(titles[i])&&text.includes('V001'));
    assert.match(text,/T1 → S1.*试算 -1\.250 m³\/s/);
    assert.equal(cards.length,1);
    const n=queue.findIndex(o=>o[0]==='fillText'&&o[1]==='门窗密帘'[i]);
    assert.ok(n>=0);
    const j=queue.slice(0,n).findLastIndex(o=>o[0]==='beginPath');
    shapes.add(JSON.stringify(queue.slice(j,n)));
    assert.deepEqual(p,before);
    p.row.saved_m3s=0;
    assert.match(render(v).text,/零风量.*存档 0\.000 m³\/s/);
    p.row.saved_m3s=1.4;
    assert.match(render(v).text,/S1 → T1.*存档 1\.400 m³\/s/);
    p.row.saved_m3s=1e-9;
    assert.match(render(v).text,/接近零.*存档/);
    v.shade={mode:'flow',values:new Map(),colors:new Map()};
    assert.match(render(v).text,/风量待核对/);
    assert.doesNotMatch(render(v).text,/m³\/s/);
    v.layers.flow=false;
    assert.doesNotMatch(render(v).text,/风量待核对|m³\/s/);
  }
  assert.equal(shapes.size,4);
});
test('coincident levels keep real stations, selectable labels and a selected-first count',()=>{
  const v=make(piece(4),piece(2),piece(1),piece(3));
  v.id=3;
  const {cards,counts,text}=render(v);
  assert.equal(counts.length,1);
  assert.equal(cards.length,4);
  assert.match(text,/×4/);
  assert.deepEqual(hit(v,[230,160]),[3]);
  assert.deepEqual(hit(v,centre(counts[0].box),true),[3,4,2,1]);
  for(const c of cards){
    const id=c.group[0].row.airway_id;
    assert.deepEqual(hit(v,centre(c.box)),[id]);
    assert.deepEqual(hit(v,centre(c.leader.flat())),[id]);
    for(const other of v.facilityHits)if(other!==c)assert.ok(!intersects(c.box,other.box));
    assert.ok(text.includes(titles[id-1]));
  }
  const choices=[];
  v.onCandidates=ids=>choices.push([...ids]);
  v.onPick=()=>assert.fail('a grouped count should only open the chooser');
  v.pick(...centre(counts[0].box));
  assert.deepEqual(choices,[[3,4,2,1]]);
  const old=centre(cards[0].box);
  v.facilityLabels=false;
  assert.ok(!hit(v,old).length);
  const compact=render(v);
  assert.equal(compact.cards.length,0);
  assert.match(compact.text,/×4/);
  assert.ok(!compact.text.includes(titles[2]));
});
test('stale labels cannot select a filtered, replaced or moved facility',()=>{
  for(const modify of [
    v=>{v.cad.locked=()=>true;},v=>{v.cad.hidden=()=>true;},v=>{v.cad.excluded=()=>true;},
    v=>{v.shade={muted:new Set(['v1']),colors:new Map()};},v=>{v.layers.axis=false;},
    v=>{v.movePair=new Set([2]);},v=>{v.cadMoving=true;},v=>{v.cad.guard=()=>true;},
    v=>{v.pieces[0].row=structuredClone(v.pieces[0].row);},v=>{v.at=p=>[p[0]+20,p[1],p[2]];}
  ]){
    const v=make(piece(1)),p=centre(render(v).cards[0].box);
    assert.deepEqual(hit(v,p),[1]);
    modify(v);
    assert.deepEqual(hit(v,p),[]);
  }
  const v=make(piece(1),piece(2));
  v.cad.locked=k=>k==='v1';
  assert.match(render(v).text,/锁定/);
  assert.deepEqual(hit(v,[230,160]),[2]);
  v.cad.hidden=k=>k==='v1';
  assert.doesNotMatch(render(v).text,/风门|×2/);
  v.layers.axis=false;
  assert.equal(render(v).cards.length,0);
});
test('compact viewport avoids HUD, measuring points, draggable stations and motion tools',()=>{
  const v=make(piece(1,147,120));
  v.w=300;v.h=230;
  const hud=[0,0,300,40],meter=[100,47,172,75],pin=[190,74,245,100];
  v.controlsOnCanvas=()=>[hud];
  v.station={reserve:()=>[pin],dragging:()=>false};
  v.meter={reserve:()=>[meter],picking:()=>false};
  v.trialControls=new Set([1]);
  const {cards,text,queue}=render(v);
  assert.match(text,/预览 V001/);
  assert.ok(queue.some(o=>o[0]==='setLineDash'&&o[1].length));
  assert.equal(cards.length,1);
  const box=cards[0].box;
  for(const rect of [hud,meter,pin])assert.ok(!intersects(box,rect));
  assert.ok(box[0]>=0&&box[1]>=0&&box[2]<=v.w&&box[3]<=v.h);
  const taps=[];
  v.onPick=(...args)=>taps.push(args);
  v.meter.pick=()=>true;
  v.pick(...centre(box));
  assert.deepEqual(taps,[]);
  v.meter.picking=()=>true;
  assert.equal(render(v).cards.length,0);
  v.meter.picking=()=>false;v.station.dragging=()=>true;
  assert.equal(render(v).cards.length,0);
  v.station.dragging=()=>false;v.cadMoving=true;
  assert.equal(render(v).cards.length,0);
});
test('eight coincident facilities keep a count, the selected caption and its direction',()=>{
  for(const width of [255,320,360,460,760,1190]){
    const v=make(...Array.from({length:8},(_,i)=>piece(i+1,width/2,140,i%4)));
    v.w=width;v.h=285;v.id=3;
    const {text,cards,counts}=render(v);
    assert.match(text,/×8/);
    assert.match(text,/V003  密闭（完全密闭）.*T3 → S3/);
    assert.equal(cards[0].group[0].row.airway_id,3);
    assert.equal(hit(v,centre(counts[0].box),true).length,8);
    assert.equal(hit(v,[width/2,140])[0],3);
    for(const card of cards){
      assert.deepEqual(hit(v,centre(card.box)),[card.group[0].row.airway_id]);
      assert.deepEqual(hit(v,centre(card.leader.flat())),[card.group[0].row.airway_id]);
    }
  }
});
test('open, leaky and raised controls use explicit states and no implied flow',()=>{
  const states=['open','open','leaky','raised'];
  for(const [i,title] of ['风门（开启）','调节风窗（全开）','密闭（有漏风）','风帘（掀起）'].entries()){
    const p=piece(1,240,140,i),v=make(p);
    delete p.row.control.label;p.row.control.state=states[i];
    delete p.row.independent_m3s;
    const {text}=render(v);
    assert.ok(text.includes(title));
    assert.match(text,/风量待核对/);
    assert.doesNotMatch(text,/m³\/s| → /);
  }
});
test('no control never draws a phantom symbol',()=>{
  const p=piece(1);delete p.row.control;
  const v=make(p);
  assert.doesNotMatch(render(v).text,/风门|风帘|密闭|风窗|风机/);
  assert.equal(v.facilityHits.length,0);
});

test('typed doors keep actual position, state and signed reading in a narrow view',()=>{
  const {airwaySubtitle,airwayMatches}=window.MineView;
  const p=piece(1,115,125),v=make(p);
  v.w=230;v.h=250;
  for(const [type,name] of [['ordinary','普通'],['automatic','自动'],['regulating','调节']]){
    for(const [state,status] of [['open','开启'],['closed','关闭有漏风']]){
      Object.assign(p.row.control,{door_type:type,state,label:'旧标签'});
      const before=structuredClone(p),s=render(v);
      const title=name+'风门（'+status+'）';
      assert.ok(s.text.includes(title));
      assert.equal(airwaySubtitle(p.row),title);
      assert.equal(airwayMatches([p.row],name+'风门 V001').length,1);
      assert.ok(s.queue.some(([op,text,x,y])=>op==='fillText'&&text===name&&x===115&&y===125.5));
      assert.match(s.text,/T1 → S1.*试算 -1\.250 m³\/s/);
      assert.deepEqual(hit(v,centre(s.cards[0].box)),[1]);
      assert.deepEqual(hit(v,[115,125]),[1]);
      assert.deepEqual(p,before);
    }
  }
});
test('unknown door types never use state, stale labels or loss to guess a type',()=>{
  const {facilityCaption}=window.MineView,p=piece(1,115,130),v=make(p);
  v.w=230;v.h=260;
  for(const t of [undefined,'unknown',null,'toString','__proto__',{},['automatic']]){
    p.row.control.door_type=t;
    p.row.control.label='自动风门';
    p.row.control.resistance_ns2_m8=0.08;
    const {text}=render(v);
    assert.match(text,/风门.*关闭有漏风.*门型待核/);
    assert.doesNotMatch(text,/普通风门|自动风门|调节风门/);
  }
  assert.equal(facilityCaption({kind:'regulator',state:'open',door_type:'automatic',label:'自动风门'}),
    '调节风窗（全开）');
});
test('the position handle tracks proposed type, does not shift, and cancels a stale drag',()=>{
  window.addEventListener=()=>{};
  window.MineStation={point:(r,v)=>[v,0,0]};
  vm.runInNewContext(fs.readFileSync(path.join(path.dirname(src),'desk_facility_map.js'),'utf8'),{window});
  const fields={};
  const $=k=>fields[k]??={dataset:{},style:{setProperty(){}},offsetWidth:175,offsetHeight:24,
    matches:()=>false,events:{},focus(){},setPointerCapture(){},
    addEventListener(e,f){this.events[e]=f;},setAttribute(k,v){this[k]=v;}};
  const row={airway_id:1,start_node:'A',end_node:'B',start_m:[0,100,0],end_m:[150,100,0],
    control:{kind:'door',door_type:'ordinary',position:.25}};
  const v={at:p=>p,origin:[0,0,0],w:202,h:210,draw(){}};
  $('vcKind').value='door';$('vcDoorType').value='ordinary';
  Object.assign($('vcPosition'),{value:'25',valueAsNumber:25});
  const m=window.MineFacilityMap({$,view:v,read:()=>({row,enabled:true})});
  const pin=$('vcPin'),label=$('vcPinText');
  assert.equal(m.reserve([]).length,2);
  assert.match(label.textContent,/现有普通风门.*25%/);
  pin.events.pointerdown({button:0,pointerId:3,preventDefault(){},stopPropagation(){}});
  assert.equal(m.dragging(),true);
  $('vcDoorType').value='automatic';
  m.reserve([]);
  assert.equal(m.dragging(),false);
  assert.match(label.textContent,/拟改自动风门.*25%/);
  assert.equal(label.style.left,'5px');
  assert.equal(pin.style.left,'37.5px');
  assert.equal(row.control.door_type,'ordinary');
  $('vcDoorType').value='unknown';
  m.reserve([]);
  assert.match(pin['aria-valuetext'],/风门.*门型待核/);
  $('vcKind').value='regulator';
  m.reserve([]);
  assert.match(label.textContent,/调节风窗/);
  assert.doesNotMatch(label.textContent,/风门|门型/);
});
