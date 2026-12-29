import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const source=readFileSync(new URL('../skills/mining-cad/scripts/cad_move.js',import.meta.url),'utf8');
const window={};
vm.runInNewContext(source,{window});
const {delta,changedRows}=window.MineMove;

const east=[1,0,0],south=[0,-1,0];
const dot=(a,b)=>a.reduce((sum,v,i)=>sum+v*b[i],0);
const close=(actual,expected)=>assert.ok(Math.abs(actual-expected)<1e-10,actual+' != '+expected);

// Project a known ENZ displacement onto an orthonormal, oblique camera.
const right=[.8,.6,0],down=[.36,-.48,-.8],scale=7.5;
function drag(mode,d,shift=false){
  return delta(right,down,scale,scale*dot(right,d),scale*dot(down,d),mode,0,shift);
}

test('an oblique view recovers all three planes and individual axes in metres',()=>{
  for(const [mode,d] of [
    ['EN',[3,-4,0]],['EZ',[-3,0,4]],['NZ',[0,3,-4]],
    ['E',[-2,0,0]],['N',[0,1.25,0]],['Z',[0,0,-3]]
  ])assert.deepEqual([...drag(mode,d)],d,mode);
  // Motion perpendicular to the projected E axis must not contribute.
  const x=scale*2*right[0]-5*down[0],y=scale*2*down[0]+5*right[0];
  assert.deepEqual([...delta(right,down,scale,x,y,'E',0)],[2,0,0]);
});

test('Shift chooses the larger displacement in world coordinates',()=>{
  assert.deepEqual([...drag('EN',[3,-4,0],true)],[0,-4,0]);
  assert.deepEqual([...drag('NZ',[0,-5,4],true)],[0,-5,0]);
  assert.deepEqual([...drag('EZ',[2,0,-3],true)],[0,0,-3]);
  assert.deepEqual([...drag('Z',[0,0,4],true)],[0,0,4]);
});

test('snap rounds positive and negative half steps symmetrically without negative zero',()=>{
  for(const [px,metres] of [[.49,0],[.5,.1],[1.49,.1],[1.5,.2],[2.5,.3]]){
    for(const sign of [-1,1]){
      const d=delta(east,south,10,sign*px,sign*px,'EN',.1);
      assert.deepEqual([...d],[sign*metres||0,-sign*metres||0,0],sign*px+' px');
    }
  }
  assert.deepEqual([...delta(east,south,4,7,-3,'EN',.5)],[2,1,0]);
});

test('edge-on and nearly edge-on constraints refuse a drag',()=>{
  for(const tilt of [0,.04]){
    const v=[0,-Math.sqrt(1-tilt**2),-tilt];
    for(const mode of ['Z','EZ','NZ'])assert.equal(delta(east,v,1,2,3,mode,0),null,mode);
    assert.ok(delta(east,v,1,2,3,'EN',0));
  }
});

test('a usable shallow view still snaps both half steps after projection',()=>{
  const t=.07,c=Math.sqrt(1-t*t),v=[.6*c,-.8*c,-t];
  for(const sign of [-1,1]){
    const p=[sign*.15,0,sign*.15];
    const d=delta(right,v,1,dot(right,p),dot(v,p),'EZ',.1);
    assert.deepEqual([...d],[sign*.2,0,sign*.2]);
  }
});

test('invalid constraints, scale, pointer coordinates and grid steps are rejected',()=>{
  for(const mode of [null,'','EE','ENZ','X'])assert.equal(delta(east,south,1,2,3,mode,0),null);
  for(const s of [0,-1,NaN,Infinity])assert.equal(delta(east,south,s,2,3,'E',0),null);
  for(const step of [-1,NaN,Infinity])assert.equal(delta(east,south,1,2,3,'EN',step),null);
  assert.equal(delta(east,south,1,NaN,3,'EN',0),null);
  assert.equal(delta(east,south,1,2,Infinity,'EN',0),null);
});

function segment(id,from,to,a,b){
  return {airway_id:id,start_node:from,end_node:to,start_m:[a,0,0],end_m:[b,0,0],
    length_m:b-a,u_axis:[0,1,0],v_axis:[0,0,1],
    section_xy_mm:[[-500,0],[500,0],[500,900],[-500,900]]};
}

function network(){
  const selected=segment(1,'A','B',0,8),next=segment(3,'B','C',8,12);
  next.control={position:.25,point_m:[9,0,0],flow_m3s:-2};
  return {segments:[selected,segment(2,'P','A',-4,0),next,segment(4,'D','F',8,16)]};
}

// Drive the panel through its public events and inspect the actual canvas paths.
function movementPanel(){
  const model=network(),elements=new Map(),noop=()=>{};
  const $=id=>{
    if(!elements.has(id))elements.set(id,{
      id,dataset:{},classList:{add:noop,toggle:noop},setAttribute:noop,append:noop,
      get valueAsNumber(){return Number(this.value);},
      addEventListener(type,fn){this[type]=fn;},querySelector:$,
      replaceChildren(...children){
        this.children=children;
        this.textContent=children.map(child=>child.textContent??child).join('');
      }
    });
    return elements.get(id);
  };
  const select=$('mvPlane'),auto={};
  Object.assign(select,{value:'auto',options:[auto]});
  const win={addEventListener:noop,MineClearance:{monitor:()=>({draw:noop,update:noop})}};
  const document={addEventListener:noop,createElement:()=>$('el'+elements.size)};
  vm.runInNewContext(source,{window:win,document,requestAnimationFrame:noop});
  const cad={explicit:()=>['v1'],hidden:()=>false,locked:()=>false,close:noop};
  const view={canvas:$('canvas'),cad,origin:[0,0,0],eye:[0,0,1],layers:{solid:true},
    at:p=>p.map(x=>10*x),focus:noop,draw:noop,
    previewAxes(rows){this.pieces=rows.map(row=>({row,a:row.start_m,b:row.end_m}));}
  };
  view.previewAxes(model.segments);
  const state=()=>({model,selected:1,kind:'mine',session:{state:'clean',revision:1,session:'test'}});
  win.MineMove.attach({view,$,state,esc:String,guard:noop,mark:noop}).start();
  function draw(arcs=[]){
    const lines=[];
    view.grips({save:noop,restore:noop,beginPath(){this.points=[];},setLineDash:noop,
      moveTo(x,y){this.points.push([x,y]);},lineTo(x,y){this.points.push([x,y]);},
      stroke(){if(this.points.length)lines.push(this.points);},
      arc(x,y,r){arcs.push({x,y,r});},rect:noop,fill:noop,fillText:noop});
    return lines;
  }
  return {$,view,model,draw,select,auto};
}

test('rotation updates the automatic plane in both places and keeps manual constraints fixed',()=>{
  const {view,draw,$,select,auto}=movementPanel();
  for(const [eye,axes] of [[[0,0,1],'EN'],[[0,-1,0],'EZ'],[[1,0,0],'NZ']]){
    view.eye=eye;draw();
    assert.equal(auto.textContent,'自动 '+axes);
    assert.ok($('mvStripText').textContent.includes(auto.textContent));
  }
  select.value='EZ';select.onchange();
  view.eye=[0,0,-1];draw();
  assert.equal(auto.textContent,'自动 EN');
  assert.match($('mvStripText').textContent,/固定 EZ/);
  assert.equal(select.value,'EZ');
  select.value='Z';select.onchange();draw();
  assert.match($('mvStripText').textContent,/固定 Z 轴/);
});

test('V labels trace the preview only while hovered or focused and respect display filters',()=>{
  const {$,draw,view,model}=movementPanel(),before=structuredClone(model),rows=$('mvRows');
  const target=()=>rows.children.find(el=>el.textContent==='V003');
  assert.equal(target().tabIndex,0);
  const base=draw();
  rows.pointerover({target:target()});
  assert.deepEqual(draw().at(-1),[[80,0],[120,0]]);
  rows.pointerout({target:target()});
  assert.deepEqual(draw(),base);
  const input=$('mvD1');input.value='2';input.oninput();
  const preview=draw();
  rows.focusin({target:target()});
  assert.deepEqual(draw().at(-1),[[80,20],[120,0]]);
  function checkFiltered(){
    const filtered=draw();
    rows.focusout({target:target()});
    assert.deepEqual(filtered,draw());
    rows.focusin({target:target()});
  }
  for(const key of ['hidden','locked','excluded']){
    view.cad[key]=k=>k==='v3';
    checkFiltered();
    view.cad[key]=()=>false;
  }
  view.shade={muted:new Set(['v3'])};checkFiltered();view.shade=null;
  view.movePair=new Set([1,2]);checkFiltered();view.movePair=null;
  view.layers.solid=false;checkFiltered();view.layers.solid=true;
  assert.deepEqual(draw().at(-1),[[80,20],[120,0]]);
  rows.focusout({target:target()});assert.deepEqual(draw(),preview);
  view.at=()=>[20,40,0];
  const plain=[],marked=[];
  draw(plain);rows.focusin({target:target()});draw(marked);
  assert.ok(marked.some(p=>p.x===20&&p.y===40&&p.r>Math.max(...plain.map(a=>a.r))));
  assert.deepEqual(model,before);
});

function checkFrame({start_m,end_m,length_m,u_axis:u,v_axis:v}){
  const d=end_m.map((x,i)=>x-start_m[i]);
  close(length_m,Math.hypot(...d));
  close(Math.hypot(...u),1);
  close(Math.hypot(...v),1);
  close(dot(u,v),0);
  const cross=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
  cross.forEach((x,i)=>close(x*length_m,d[i]));
}

test('moving B follows node identity and updates the control along its design direction',()=>{
  const model=network(),before=structuredClone(model);
  const [selected,prev,next,other]=model.segments;
  const {rows,ids}=changedRows(model,selected,[[0,0,0],[8,3,4]]);
  assert.deepEqual([...ids],[1,3]);
  assert.deepEqual(rows[0].end_m,[8,3,4]);
  assert.deepEqual(rows[2].start_m,rows[0].end_m);
  assert.equal(rows[1],prev);
  assert.equal(rows[3],other); // D has the same coordinates as B, but a different node ID.
  assert.notEqual(rows[2].control,next.control);
  assert.deepEqual([...rows[2].control.point_m],[9,2.25,3]);
  assert.equal(rows[2].control.position,.25);
  assert.equal(rows[2].control.flow_m3s,-2);
  rows.forEach(checkFrame);
  assert.deepEqual(model,before);
});

test('translating both ends moves both neighbours and leaves the session reusable',()=>{
  const model=network(),before=structuredClone(model),selected=model.segments[0];
  const {rows,ids}=changedRows(model,selected,[[2,3,4],[10,3,4]]);
  assert.deepEqual([...ids],[1,2,3]);
  assert.deepEqual(rows[1].end_m,[2,3,4]);
  assert.deepEqual(rows[2].start_m,[10,3,4]);
  assert.equal(rows[0].length_m,8);
  assert.deepEqual([...rows[0].u_axis],selected.u_axis);
  assert.deepEqual([...rows[0].v_axis],selected.v_axis);
  rows.forEach(checkFrame);
  const reset=changedRows(model,selected,[[0,0,0],[8,0,0]]);
  assert.deepEqual([...reset.ids],[]);
  reset.rows.forEach((row,i)=>assert.equal(row,model.segments[i]));
  assert.deepEqual(model,before);
});

test('turning north, vertical or back preserves the outline and a right-handed section',()=>{
  const s=segment(1,'A','B',0,8);
  for(const end of [[0,8,0],[0,0,8],[-8,0,0],[-8,1e-8,0]]){
    const {rows:[row]}=changedRows({segments:[s]},s,[s.start_m,end]);
    checkFrame(row);
    assert.deepEqual(row.section_xy_mm,s.section_xy_mm);
    if(end[1]===8)close(row.u_axis[0],-1);
  }
});

test('invalid ends and collapsed or oversized neighbouring axes cannot partially update a model',()=>{
  const model=network(),before=structuredClone(model),s=model.segments[0];
  for(const ends of [[],[s.start_m],[s.start_m,[1,2]],[[1,,3],s.end_m]])
    assert.throws(()=>changedRows(model,s,ends));
  for(const x of [NaN,Infinity,0,.000001])assert.throws(()=>changedRows(model,s,[s.start_m,[x,0,0]]));
  // The selected axis remains legal in both cases. Only B-C is out of range.
  for(const x of [12,-99999])assert.throws(()=>changedRows(model,s,[s.start_m,[x,0,0]]),/V003/);
  assert.deepEqual(model,before);
});

const {measureNodes,measurePair,measureHits}=window.MineMove;

test('measurement merges shared IDs, preserves distinct IDs and ignores external boundaries',()=>{
  const rows=[
    segment(1,'井口',1,0,8),segment(2,'1','001',8,8),segment(3,'井口','井口',0,0),
    {...segment(4,'井口','外部',9,10),role:'external'}
  ];
  const before=structuredClone(rows),{nodes,conflicts}=measureNodes(rows);
  assert.equal(conflicts,0);
  assert.deepEqual([...nodes.keys()],['井口','1','001']);
  assert.deepEqual(structuredClone(nodes.get('1')),{id:'1',point:[8,0,0],airways:[1,2]});
  assert.deepEqual([...nodes.get('井口').airways],[1,3]);
  nodes.get('1').point[0]=999;
  assert.deepEqual(rows,before);
});

test('each conflicting ID is excluded exactly once even after later matches',()=>{
  const rows=[segment(1,'A',0,0,10),segment(2,'A','0',1e-12,11),segment(3,'A',0,0,10),segment(4,'B','A',5,4)];
  for(const list of [rows,[...rows].reverse()]){
    const {nodes,conflicts}=measureNodes(list);
    assert.equal(conflicts,2);
    assert.deepEqual([...nodes.keys()],['B']);
  }
});

test('malformed IDs and coordinates cannot supply measurement points',()=>{
  const rows=[null,{},...['','  ',null,undefined,false,{},1.5,2**53].map(key=>segment(1,key,0,0,1))];
  for(const p of [null,[],[0,1],[0,1,2,3],[1,,3],[1,'2',3],[1,2,NaN],[1,Infinity,3],[1e10,0,0]]){
    rows.push({airway_id:2,start_node:'bad',start_m:p});
    assert.throws(()=>measurePair(p,[0,0,0]));
    assert.throws(()=>measurePair([0,0,0],p));
  }
  const {nodes,conflicts}=measureNodes(rows);
  assert.equal(conflicts,0);
  assert.deepEqual([...nodes.keys()],['0']);
});

test('measurement uses signed ENZ differences at survey scale and handles vertical or coincident points',()=>{
  const a=Object.freeze([36542123.125,2987654.625,721.25]),b=Object.freeze([36542126.125,2987650.625,733.25]);
  assert.deepEqual({...measurePair(a,b)},{east:3,north:-4,rise:12,plan:5,distance:13});
  assert.deepEqual({...measurePair(b,a)},{east:-3,north:4,rise:-12,plan:5,distance:13});
  assert.deepEqual({...measurePair(a,[a[0],a[1],-10])},{east:0,north:0,rise:-731.25,plan:0,distance:731.25});
  assert.deepEqual({...measurePair(a,a)},{east:0,north:0,rise:0,plan:0,distance:0});
});

test('hit testing keeps overlapping nodes ordered by proximity, elevation then ID, including the radius edge',()=>{
  const nodes=new Map([['L',0,0,-5],['B',0,0,5],['A',0,0,5],['near',1,0,12],['edge',3,4,15],['far',3,4.01,30]]
    .map(([id,e,n,z])=>[id,{id,point:[36542000+e,2987000+n,z],airways:[]}]));
  const before=structuredClone(nodes);
  const project=([e,n,z])=>[(e-36542000)*2+100,(n-2987000)*2+200,-z];
  assert.deepEqual([...measureHits(nodes,project,100,200)],['A','B','L','near','edge']);
  assert.deepEqual([...measureHits(nodes,project,100,200,0)],['A','B','L']);
  assert.deepEqual([...measureHits(nodes,project,106,208,.01)],['edge']);
  assert.deepEqual(nodes,before);
});

test('hit testing rejects invalid coordinates, projections and pointer arguments',()=>{
  const nodes=new Map([['bad',{point:[0,0,NaN]}],['ok',{point:[0,0,0]}]]);
  for(const p of [null,[0,0],[0,0,NaN],[0,,1],[0,'0',1],[Infinity,0,1]])
    assert.deepEqual([...measureHits(nodes,()=>p,0,0)],[]);
  assert.deepEqual([...measureHits(nodes,()=>[0,0,1],0,0)],['ok']);
  for(const args of [[NaN,0],[0,Infinity],[0,0,-1],[0,0,Infinity],[0,0,'10']])
    assert.deepEqual([...measureHits(nodes,p=>p,...args)],[]);
});

const {lineSurvey,surveyEndpoints}=window.MineMove;
const coords=points=>points.map(p=>Array.from(p));
const axis=[[100,200,30],[125,200,30]];
const survey=(options,ends=axis)=>surveyEndpoints(ends,{fixed:'A',distance:25,azimuth:90,mode:'percent',value:0,...options});
test('grid azimuth is clockwise from north; gradients always follow A to B',()=>{
  for(const [azimuth,x,y] of [[0,0,25],[90,25,0],[180,0,-25],[270,-25,0],[360,0,25]]){
    for(const fixed of ['A','B']){
      const moved=survey({azimuth,fixed,value:-4});
      const base=fixed==='A'?0:1;
      assert.deepEqual([...moved[base]],axis[base]);
      assert.deepEqual([...moved[1]].map((v,i)=>v-moved[0][i]),[x,y,-1]);
      const s=lineSurvey(moved);
      assert.equal(s.azimuth,azimuth%360);
      assert.equal(s.distance,25);
      assert.equal(s.rise,-1);assert.equal(s.percent,-4);assert.equal(s.permille,-40);
      close(s.length,Math.sqrt(626));
    }
  }
  assert.deepEqual(axis,[[100,200,30],[125,200,30]]);
});
test('grade, permille and height modes agree; a vertical segment has no azimuth or grade',()=>{
  const reference=survey({value:1.5});
  for(const opts of [{mode:'rise',value:.375},{mode:'permille',value:15}]){
    const moved=survey(opts);
    assert.deepEqual(moved,reference);
  }
  const shaft=survey({fixed:'B',mode:'rise',azimuth:null,distance:0,value:35});
  assert.deepEqual(coords(shaft),[[125,200,-5],[125,200,30]]);
  const v=lineSurvey(shaft);
  assert.equal(v.azimuth,null);assert.equal(v.percent,null);assert.equal(v.permille,null);
  assert.equal(v.rise,35);assert.equal(v.length,35);
  assert.deepEqual(coords(survey({fixed:'B'},shaft)),axis);
});
test('editing only slope in an oblique survey preserves full precision coordinates',()=>{
  const ends=[[36542935.0012345,2896000.70000013,100.47],[36542933.9900197,2896023.1100367,72.43]];
  const before=structuredClone(ends),s=lineSurvey(ends);
  for(const fixed of ['A','B']){
    const moved=survey({...s,value:6,fixed},ends);
    for(let i=0;i<2;i++)assert.deepEqual(moved[i].slice(0,2),ends[i].slice(0,2));
    close(lineSurvey(moved).percent,6);
    for(const mode of ['percent','rise','permille']){
      const same=survey({...s,mode,value:s[mode],fixed},ends);
      assert.deepEqual(same,ends);assert.notEqual(same[0],ends[0]);
    }
    const changed=survey({...s,fixed,azimuth:34.5,value:s.percent},ends);
    assert.equal(changed[0][2],ends[0][2]);assert.equal(changed[1][2],ends[1][2]);
    assert.ok(Math.abs(lineSurvey(changed).azimuth-34.5)<2e-8);
  }
  assert.deepEqual(ends,before);
});
test('incomplete numerics, invalid modes and coincident survey endpoints fail closed',()=>{
  for(const options of [{fixed:'middle'},{distance:0},{distance:0,mode:'rise',value:0},
     {distance:-1},{distance:NaN},{distance:100001},{distance:'20'},{mode:'toString'},
     {value:Infinity},{azimuth:NaN},{azimuth:361},{azimuth:-1},{azimuth:null},{value:null}])
    assert.throws(()=>survey(options));
  assert.throws(()=>lineSurvey([[1,1,0],[2,2,Infinity]]));
});

test('M cannot move a previous selection while a different search result has focus',()=>{
  const desk=readFileSync(new URL('../skills/mining-cad/scripts/desk.js',import.meta.url),'utf8');
  const elements={},$=id=>elements[id]??={id},alerts=[],moves=[];
  let focused,keydown;
  const rows=[12,13].map(n=>({tagName:'BUTTON',dataset:{segment:String(n)},
    focus(){focused=this;},closest(selector){return selector==='#segments [data-segment]'?this:null;}}));
  $('segments').querySelectorAll=()=>rows;
  const ctx={document:{},on:(_,type,callback)=>{if(type==='keydown')keydown=callback;},$,
    kind:'mine',model:{},selected:11,busy:false,draft:false,snapshot:false,hub:null,
    toast:msg=>alerts.push(msg)};
  $('cadModeMove').click=()=>moves.push(ctx.selected);
  vm.runInNewContext(desk.slice(desk.indexOf('function listKey('),desk.indexOf('function selectSegment('))+
    desk.slice(desk.lastIndexOf("on(document,'keydown',e=>{"),desk.indexOf('function resizePanel()')),ctx);
  const key=(target,key)=>({target,key,preventDefault(){this.defaultPrevented=true;},stopPropagation(){}});
  ctx.listKey(key($('filter'),'ArrowDown'));
  assert.equal(focused,rows[0]);
  for(const flags of [{isComposing:true},{keyCode:229},{ctrlKey:true},{repeat:true}])
    keydown({...key(focused,'m'),...flags});
  assert.deepEqual(alerts,[]);assert.deepEqual(moves,[]);
  const attempt=key(focused,'m');
  keydown(attempt);
  assert.ok(attempt.defaultPrevented);assert.match(alerts[0],/Enter/);
  assert.deepEqual(moves,[]);assert.equal(ctx.selected,11);
  ctx.selected=12;
  keydown(key(focused,'m'));
  keydown(key($('viewport'),'m'));
  assert.deepEqual(moves,[12,12]);
});

test('a fork remembers its name, but its note follows the preview digest and review reason',async()=>{
  const src=readFileSync(new URL('../skills/mining-cad/scripts/desk_plans.js',import.meta.url),'utf8');
  const noop=()=>{},tools=()=>({handle:noop}),win={MineRouteLessons:tools,MineShare:tools,
    MineCompare:{mount:(_,result,selection)=>assert.deepEqual(selection,[11,12])}};
  vm.runInNewContext(src,{window:win});
  const elements={},$=id=>elements[id]??={id,focus:noop,select:noop};
  $('dialog').classList={add:noop};
  const session={session:'基准',revision:'rev',state:'clean',no:1};
  const state=()=>({session,kind:'mine',selected:11,home:{sessions:[session]}});
  const sent=[];
  let done;
  const plans=win.MinePlans({$,btn:noop,field:noop,txt:noop,note:noop,state,modal:noop,close:noop,
    toast:noop,opened:noop,run:(_,fn)=>{done=fn();},call:async(action,args)=>{
      if(action==='plan')return {mode:'draft',layout:args.layout,preview_sha256:'pin'+args.changes[0].value[0]};
      assert.equal(action,'fork');sent.push(args);return {session:args.new_session};
    }});
  const input=(id,value)=>{const el=$(id);el.value=value;el.oninput({target:el});};
  const act=action=>plans.handle({},action),memo={selection:[11,12]};
  const preview=x=>plans.move([{airway_id:11,field:'end_m',value:[x,0,0]}],'原依据',true,memo);
  await preview(1);act('forkDraft');
  input('forkName','独立设计');input('forkReason','专用依据');
  act('returnDiff');act('forkDraft');
  assert.equal($('forkReason').value,'专用依据');
  act('returnDiff');act('planReturn');
  await preview(1);act('forkDraft');
  assert.equal($('forkReason').value,'专用依据');
  act('returnDiff');act('planReturn');
  await preview(2);act('forkDraft');
  assert.equal($('forkName').value,'独立设计');assert.equal($('forkReason').value,'原依据');
  input('forkReason','第二次专用依据');act('returnDiff');
  input('reviewReason','新依据');act('forkDraft');
  assert.equal($('forkReason').value,'新依据');
  act('makeAlternative');await done;
  assert.equal(sent.length,1);assert.equal(sent[0].preview_sha256,'pin2');
  assert.equal(sent[0].new_session,'独立设计');assert.equal(sent[0].reason,'新依据');
});

test('move status clears the middle grip and both ends without drifting on redraw',()=>{
  const {barLift}=window.MineMove;
  const pts=[[220,563],[400,563],[580,563]];
  const lift=barLift(pts,300,555,200,29);
  assert.ok(lift>0&&555-lift+29<563-14);
  assert.equal(barLift(pts,300,555-lift+lift,200,29),lift);
  assert.equal(barLift([[220,563],[580,563]],300,555,200,29),0);
  assert.equal(barLift([[400,42]],300,49,200,29),null);
  for(const x of [186,248,300,392,450])for(let h=104;h<700;h+=7){
    const grips=[[200,h-10],[310,h-46],[420,h-98]];
    const y=h-48,offset=barLift(grips,x,y,190,26);
    if(offset===null)continue;
    assert.ok(offset>=0&&y-offset>=44);
    for(const [u,v] of grips)assert.ok(u<x-14||u>x+204||v<y-offset-14||v>y-offset+40);
  }
});

test('first entry enables toolbar undo immediately and successive digits form one edit',()=>{
  const {$}=movementPanel(),host=$('detail').children[0],field=$('mvD1');
  const state=k=>$('[data-move='+k+']').disabled;
  const click=move=>host.click({target:{closest:()=>({dataset:{move}})}});
  assert.equal(state('undo'),true);
  field.onfocus();
  for(const value of ['1','1.2','1.25']){
    field.value=value;field.oninput();
    assert.equal(state('undo'),false);assert.equal(state('redo'),true);
  }
  click('undo');field.onblur();
  assert.equal(+field.value,0);assert.equal(state('undo'),true);
  assert.equal(state('redo'),false);
  click('redo');assert.equal(+field.value,1.25);
  field.onfocus();field.value='2';field.oninput();field.onblur();
  click('undo');assert.equal(+field.value,1.25);
  field.onfocus();field.value='2.5';field.oninput();
  assert.equal(state('redo'),true);
  field.value='1.25';field.oninput();field.onblur();
  assert.equal(state('redo'),false);
});
