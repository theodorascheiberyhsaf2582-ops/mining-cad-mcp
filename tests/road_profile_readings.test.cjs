'use strict';
// Real diagram code with synthetic centre/endpoint values and a recording 2D context.
const test=require('node:test'),assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../skills/mining-cad/scripts/desk_view.js'),'utf8');
const host={};
vm.runInNewContext(code,{window:host});
const {draw,hit,reading,formatElevation}=host.MineRoadProfile;
function data(samples){
  const points=[],sections=[];
  for(const [x,z,ground] of samples){
    const c=points.length/3;
    points.push(x,0,z-100,x,-4,z-101,x,4,z-101);
    const line=d=>ground==null?[]:[[0,ground],[d,ground+1]];
    sections.push([x,c,1,1,0,1,line(-8),line(8),-42,67]);
  }
  return {schema:'mining-road-view/1',origin:[100,200,100],sections,points,
    check:{ground_checked:true,station_count:sections.length},gaps:[]};
}
const sample=[[-5,105,108],[-1,103,102.25],[1,102,null],[4,101,101],[97,100,100.125]];
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-6,a+' vs '+b);

function canvas(w=820,h=190){
  let segments=[],dash=[];
  const strokes=[],arcs=[],labels=[];
  const point=(...p)=>{assert.ok(p.every(Number.isFinite),'finite canvas coordinates');return p;};
  const g={
    save(){},restore(){},setTransform(...t){point(...t);},
    clearRect(){arcs.length=labels.length=strokes.length=0;},
    beginPath(){segments=[];},moveTo(x,y){segments.push(['M',...point(x,y)]);},
    lineTo(x,y){segments.push(['L',...point(x,y)]);},closePath(){},fill(){},
    setLineDash(d){dash=Array.from(d);},stroke(){
      strokes.push({segments:segments.slice(),dash:dash.slice(),color:this.strokeStyle});
    },
    arc(x,y,r){point(x,y,r);arcs.push({x,y,r});},
    fillRect(...a){point(...a);},createLinearGradient(){return {addColorStop(){}};},
    measureText(s){return {width:[...s].reduce((a,c)=>a+(c.charCodeAt(0)>127?1:.62),0)*parseFloat(this.font)};},
    fillText(s,x,y,limit=1e6){
      point(x,y,limit);assert.ok(limit>0);
      const width=Math.min(limit,this.measureText(s).width);
      const start=this.textAlign==='right'?x-width:x;
      labels.push({s,y,start,end:start+width});
    }
  };
  return {clientWidth:w,clientHeight:h,getContext:()=>g,strokes,labels,arcs,
    getBoundingClientRect:()=>({width:w,left:0})};
}
const trace=c=>c.strokes.find(t=>t.dash.join(',')==='5,3');
const header=c=>c.labels.filter(t=>t.y===11);
const legend=c=>header(c).map(t=>t.s).join(' ');

test('Card reading is independent of the DOM, preserves source precision and uses absolute ground Z',()=>{
  const d=data(sample),before=JSON.stringify(d);
  assert.deepEqual({...reading(d,1)},{index:1,station:-1,design:103,ground:102.25,difference:-.75});
  assert.equal(reading(d,2).difference,null);
  assert.equal(reading(d,3).difference,0);
  assert.equal(reading(d,4).ground,100.125);
  assert.equal(reading(d,4).difference,.125);
  const sea=data([[0,0,0],[1,3,0]]);
  assert.equal(reading(sea,0).ground,0);assert.equal(reading(sea,1).difference,-3);
  const precise=data([[0,100.123456789,100.12345]]);
  assert.equal(reading(precise,0).difference,100.12345-100.123456789);
  assert.equal(JSON.stringify(d),before);
});

test('RD-03 formatting handles signed zero, missing readings and exact half-millimetre ties',()=>{
  for(const v of [null,undefined,NaN,Infinity,'0',false])assert.equal(formatElevation(v,true),'缺测');
  for(const v of [0,-0,.0004999999,-.0004999999])assert.equal(formatElevation(v,true),'0.000');
  for(const [v,text] of [[.0005,'0.001'],[100.0625,'100.062'],[100.1875,'100.188'],
    [100.3125,'100.312'],[100.06250000000001,'100.063'],[100.06249999999999,'100.062']]){
    assert.equal(formatElevation(v),text);
    assert.equal(formatElevation(v,true),'+'+text);
    assert.equal(formatElevation(-v,true),'-'+text);
  }
  const d=data([[0,100.0625,100.125],[1,100.1,100.1]]),c=canvas();
  draw(c,d,0);
  assert.match(legend(c),/设计 100\.062 m.*原地面 100\.125 m.*地面减设计 \+0\.062 m/);
});

test('No borrowed ground values from an unchecked, one-sided, shifted or inconsistent section',()=>{
  for(const change of [
    d=>delete d.check,d=>d.check.ground_checked=false,d=>d.check.ground_checked='true',
    d=>d.check.station_count++,d=>d.sections[0][6]=null,d=>d.sections[0][7]=[],
    d=>d.sections[0][6][0][0]=.001,d=>d.sections[0][7][0][1]+=1e-7,
    d=>d.sections[0][7][0].push(0),d=>d.sections[0][6][0][1]=NaN,
    d=>{for(const side of [6,7])d.sections[0][side][0][1]=1e10;}
  ]){
    const d=data(sample);change(d);
    assert.deepEqual({...reading(d,0)},{index:0,station:-5,design:105,ground:null,difference:null});
  }
  for(const id of [null,-1,1.5,'1',5,NaN])assert.equal(reading(data(sample),id),null);
  for(const change of [d=>d.origin[0]=null,d=>d.points[2]=Infinity,d=>d.sections[0][0]=1e10,
    d=>d.sections[0][1]=-1,d=>d.points[1]=NaN,d=>d.points.pop()]){
    const d=data(sample);change(d);assert.equal(reading(d,0),null);
  }
  assert.equal(reading(null,0),null);
});

test('Ground runs break at missing rows, retain the true chainage and match the cursor',()=>{
  const d=data(sample),c=canvas();
  draw(c,d,1);
  const t=trace(c);
  assert.deepEqual(t.segments.map(p=>p[0]),['M','L','M','L']);
  const [first,last]=[t.segments[0],t.segments.at(-1)];
  const x=s=>first[1]+(last[1]-first[1])*(s+5)/102;
  for(const [j,i] of [0,1,3,4].entries()){
    close(t.segments[j][1],x(sample[i][0]));
    assert.equal(hit(c,d,t.segments[j][1]),i);
  }
  const design=c.arcs.at(-1),ground=c.arcs.at(-2);
  close(ground.x,design.x);close(ground.y,t.segments[1][2]);
  assert.ok(ground.y>design.y);
  assert.match(legend(c),/设计 103\.000 m.*原地面 102\.250 m.*地面减设计 -0\.750 m/);
  draw(c,d,2);
  assert.match(legend(c),/原地面缺测/);assert.doesNotMatch(legend(c),/地面减设计/);
  draw(c,d,3);
  assert.match(legend(c),/地面减设计 0\.000 m/);
  assert.ok(c.arcs.at(-2).r>c.arcs.at(-1).r);
});

test('Isolated readings stay visible and invalid selections never display another station',()=>{
  const d=data([[0,10,null],[1,9,0],[2,14,null],[3,12,1]]),c=canvas();
  draw(c,d,0);
  assert.deepEqual(trace(c).segments.map(p=>p[0]),['M','M']);
  assert.equal(c.arcs.filter(p=>p.r===2.4).length,2);
  const unchecked=data(sample);
  unchecked.check.ground_checked=false;
  draw(c,unchecked,0);
  assert.equal(trace(c),undefined);assert.match(legend(c),/原地面未核/);
  const broken=data(sample);
  broken.points[3*broken.sections[1][1]+2]=NaN;
  draw(c,broken,1);
  assert.match(legend(c),/缺少有效高程/);assert.doesNotMatch(legend(c),/K0\+/);
  assert.deepEqual(trace(c).segments.map(p=>p[0]),['M','M','L']);
});

test('Narrow and wide panels retain a legible legend, including extreme and very small ranges',()=>{
  for(const dark of [false,true]){
    host.document={documentElement:{classList:{contains:()=>dark}}};
    for(const w of [120,280,320,390,420,520,1500]){
      const c=canvas(w,100);
      for(const d of [data(sample),data([[-987654.25,-1e8,8e9],[9910,23,0]]),
        data([[0,0,0],[1,.000001,.00001]]),data([[0,2,null],[1,3,null]])]){
        draw(c,d,0);
        assert.match(legend(c),/设计.*原地面.*非等比.*K/);
        let prev=0;
        for(const l of header(c)){
          assert.ok(l.start>=prev-1e-6&&l.end<=w+1e-6,JSON.stringify({w,l,prev}));
          prev=l.end;
        }
        for(const p of c.arcs)assert.ok(p.y>=0&&p.y<=100);
      }
    }
  }
});

test('Dense profiles keep every measured line vertex while limiting dot density',()=>{
  const n=20000,c=canvas(340,126);
  const d=data(Array.from({length:n},(_,i)=>[i/5,i/1000,i===123?null:Math.sin(i/500)]));
  draw(c,d,n-1);
  assert.equal(trace(c).segments.length,n-1);
  assert.equal(trace(c).segments.filter(p=>p[0]==='M').length,2);
  assert.ok(c.arcs.length<100);
  assert.equal(hit(c,d,c.arcs.at(-1).x),n-1);
});
