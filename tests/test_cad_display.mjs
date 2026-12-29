import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {types} from 'node:util';
import vm from 'node:vm';

const window={};
for(const file of ['desk_view.js','cad_tools.js','compare.js','project_cover.js']){
  const path=new URL('../skills/mining-cad/scripts/'+file,import.meta.url);
  vm.runInNewContext(readFileSync(path,'utf8'),{window},{filename:file});
}
const {selectionHull,flowSign,flowMarkers,disjointArrows}=window.MineView;
const {elevationRows}=window.MineCAD;

test('projected rings produce one outline without interior, shared or invalid points',()=>{
  const points=[[4,2],[1,1],[0,2],[0,0,4],[2,0],[4,0],[0,0,-3],[NaN,5],[6,Infinity]];
  const before=structuredClone(points);
  assert.deepEqual(Array.from(selectionHull(points),([x,y])=>[x,y]),[[0,0],[4,0],[4,2],[0,2]]);
  assert.deepEqual(points,before);
});

test('edge-on sections reduce to a line, point or empty outline',()=>{
  assert.deepEqual([...selectionHull([[3,5],[3,1],[3,9],[3,5]])],[[3,1],[3,9]]);
  assert.deepEqual([...selectionHull([[2,1],[2,1]])],[[2,1]]);
  assert.deepEqual([...selectionHull([[NaN,0]])],[]);
});

test('invalid and negligible flows never imply a direction',()=>{
  for(const q of [null,undefined,'3',NaN,Infinity,-Infinity,0,1e-7,-1e-7]){
    assert.equal(flowSign(q),0);
    const {arrow,mark}=flowMarkers([0,0],[100,0],q,null,true);
    assert.equal(arrow,null);
    assert.ok(mark);
  }
});

test('reversing flow reverses the projected unit vector at the same midpoint',()=>{
  for(const sign of [1,-1]){
    assert.equal(flowSign(sign*1.01e-7),sign);
    const {arrow,mark}=flowMarkers([10,90,7],[70,10,-1],sign*3,null,false);
    assert.deepEqual([...arrow.at],[40,50]);
    assert.deepEqual([arrow.ux,arrow.uy],[sign*.6,-sign*.8]);
    assert.equal(mark,null);
  }
});

test('the arrow and selection tick clear the control, endpoints and each other',()=>{
  const {arrow,mark}=flowMarkers([0,0],[100,0],-2,.5,true);
  assert.ok(arrow&&mark);
  for(const [x,y] of [arrow.at,mark]){
    assert.equal(y,0);
    assert.ok(x>10&&x<90);
    assert.ok(Math.abs(x-50)>=22);
  }
  assert.ok(Math.abs(arrow.at[0]-mark[0])>=17);
  assert.equal(arrow.ux,-1);
});

test('short projections drop the tick before the arrow and hide crowded markers',()=>{
  const markers=(size,pos)=>flowMarkers([0,0],[size,0],1,pos,true);
  assert.ok(markers(58).arrow);
  assert.equal(markers(58).mark,null);
  assert.ok(markers(22).arrow);
  for(const {arrow,mark} of [markers(21),markers(Infinity),markers(60,.5)]){
    assert.ok(!arrow&&!mark);
  }
});

const arrow=(x,y,priority=0,depth=0,ux=1)=>({at:[x,y],priority,depth,ux,uy:0});
const visible=(...items)=>[...disjointArrows(items,100,80)];

test('overlapping arrows favour active, then picked, then nearest at equal priority',()=>{
  const front=arrow(50,40,0,100),picked=arrow(50,40,1,5,-1);
  const active=arrow(50,40,2,-100),behind=arrow(50,40,1,-5);
  assert.deepEqual(visible(front,behind,picked,active),[active]);
  assert.deepEqual(visible(front,behind,picked),[picked]);
  assert.deepEqual(visible(picked,behind,front),[picked]);
});

test('neighbouring cells respect the 23 px active and 15 px ordinary clearances',()=>{
  for(const [priority,radius] of [[2,23],[0,15]]){
    const first=arrow(23,23,priority,1),edge=arrow(23+radius,23);
    assert.deepEqual(visible(first,arrow(25,25),arrow(23+radius-1,23),edge),[first,edge]);
  }
  // Both fit in one cell. A neighbour across the boundary only overlaps the second.
  const a=arrow(1,5),b=arrow(21,5);
  assert.deepEqual(visible(a,b,arrow(25,5)),[a,b]);
});

test('off-screen priority arrows cannot suppress visible arrows at the viewport edge',()=>{
  const left=arrow(0,40),bottom=arrow(50,80);
  assert.deepEqual(visible(arrow(-9,40,2),arrow(50,89,2),left,bottom),[left,bottom]);
});

const segment=(a,b)=>({start_m:[0,0,a],end_m:[1,0,b]});

test('elevation includes both boundaries, horizontal rows and crossings in either direction',()=>{
  const rows=[segment(-5,-2),segment(6,4),segment(5,-4),segment(3,7),
    segment(-8,-3),segment(1,1),segment(-4,5)];
  const before=structuredClone(rows);
  const matches=elevationRows(rows,-2,3);
  assert.ok(Array.isArray(matches));
  assert.equal(matches.length,5);
  [0,2,3,5,6].forEach((index,i)=>assert.equal(matches[i],rows[index]));
  assert.deepEqual(rows,before);
});

test('a single elevation matches touching and spanning rows and returns a fresh array',()=>{
  const rows=[segment(1,0),segment(0,0),segment(-1,1)];
  const matches=elevationRows(rows,0,0);
  assert.notEqual(matches,rows);
  assert.deepEqual([...matches],rows);
  assert.deepEqual([...elevationRows(rows,2,2)],[]);
});

test('missing and non-numeric endpoint elevations are skipped even with one valid end',()=>{
  const rows=[{}, {start_m:[0,0,1],end_m:[]}];
  for(const z of [undefined,null,'1',false,NaN,Infinity,-Infinity]){
    rows.push(segment(z,1),segment(1,z));
  }
  const valid=segment(1,2);
  assert.deepEqual([...elevationRows([...rows,valid],0,2)],[valid]);
});

test('elevation rejects reversed or non-finite numeric bounds even on an empty model',()=>{
  assert.equal(typeof elevationRows,'function');
  assert.throws(()=>elevationRows([],1,0),types.isNativeError);
  for(const invalid of [undefined,null,'0',false,NaN,Infinity,-Infinity,new Number(0)]){
    assert.throws(()=>elevationRows([],invalid,1),types.isNativeError);
    assert.throws(()=>elevationRows([],-1,invalid),types.isNativeError);
  }
});

test('paint samples carry rendering fields only and preserve target edit and visibility settings',()=>{
  const {lookOf,paintDelta}=window.MineCAD;
  const source={color:'#11EEBB',width:1,wire:true,opacity:45};
  const current={color:'#fe6735',locked:true,hidden:true,wire:true,width:4,opacity:31};
  const look=lookOf(source,current);
  assert.deepEqual({...look},{color:'#fe6735',width:4,wire:true,opacity:31});
  assert.deepEqual({...paintDelta(source,current,look)},{});
  const target={color:'#333333',width:1,wire:true};
  const changes=paintDelta(target,{hidden:false,locked:true},{...look,hidden:true,locked:false});
  assert.deepEqual({...changes},{color:'#fe6735',width:4,wire:true,opacity:31});
  assert.deepEqual({...target},{color:'#333333',width:1,wire:true});
});
test('a surface and a stroke accept only applicable fields without resetting others',()=>{
  const {lookOf,paintDelta}=window.MineCAD;
  const stroke={color:'#ABCDEF',wire:false,width:3},surface={color:'#abcdef',opacity:78};
  const a=lookOf(stroke,{wire:true}),b=lookOf(surface,{width:2,wire:true});
  assert.deepEqual({...a},{color:'#abcdef',opacity:100,width:3});
  assert.deepEqual({...b},{color:'#abcdef',opacity:78,wire:true});
  assert.deepEqual({...paintDelta(surface,{wire:false},a)},{opacity:100});
  assert.deepEqual({...paintDelta(stroke,{width:2},b)},{opacity:78});
});
test('comparison separates picked, shared-node and downstream changes without changing the report',()=>{
  const input=[{airway_id:1,moved_m:0.25},{airway_id:2,moved_m:0},{airway_id:5,moved_m:0.25}];
  const before=structuredClone(input);
  assert.equal(window.MineCompare.movementGroups(input,[]).size,0);
  assert.deepEqual(Array.from(window.MineCompare.movementGroups(input,[5]),a=>[...a]),[[1,'adjacent'],[2,'other'],[5,'direct']]);
  assert.deepEqual(input,before);
});
test('comparison distinguishes a translation from an endpoint change even with large easting',()=>{
  const row={before_axis:[[36542935,2896000,0],[36542960,2896000,0]],moved_m:0.13,
    after_axis:[[36542935.13,2896000,0],[36542960.13,2896000,0]]};
  const shifted=window.MineCompare.displacement(row);
  assert.match(shifted,/两端/);assert.match(shifted,/\+0\.13/);
  row.after_axis[1][0]=36542960;
  const tilted=window.MineCompare.displacement(row);
  assert.match(tilted,/起点/);assert.match(tilted,/终点/);
  assert.equal(window.MineCompare.displacement(null),'');
  assert.equal(window.MineCompare.displacement({moved_m:0}),'');
});

const {airwayName,branchText,nodeText,secondaryBox}=window.MineView;
test('annotation normalizes a redundant padded identifier and preserves a real route name',()=>{
  const row={airway_id:88,route:'V88',length_m:44.00495};
  for(const title of ['V088','V88','v00088','']){
    assert.equal(airwayName({...row,route:title},true),'V088');
  }
  assert.equal(airwayName({...row,display_route:'西翼回风'},true),'V088 · 西翼回风');
  assert.equal(airwayName({...row,display_route:'V88 井底'},true),'V088 · V88 井底');
  assert.equal(airwayName({...row,route:'V89'},true),'V088 · V89');
  assert.equal(branchText(row,'selected',false),'');
  assert.equal(branchText(row,'selected',true),'V088 · 44.005 m');
  assert.equal(branchText({...row,route:'D1'},'selected',true),'V088 · D1 · 44.005 m');
  assert.equal(branchText(row,'none',true),'');
  assert.equal(branchText(row,'length',false),'44.00 m');
  assert.equal(branchText({...row,role:'external'},'name',false),'V088 · 外部边界');
});

test('flow labels keep the sign, source, units and zero precedence even with long names',()=>{
  const row={route:'北翼',independent_m3s:5.38499,airway_id:82};
  assert.equal(branchText(row,'flow',true),'北翼 · 试算 5.38 m³/s');
  assert.equal(branchText({...row,saved_m3s:-2.346},'flow',false),'V082 · 存档 -2.35 m³/s');
  assert.equal(branchText({...row,saved_m3s:0},'flow',false),'V082 · 存档 0.00 m³/s');
  assert.equal(branchText({...row,saved_m3s:0.0000012},'flow',false),'V082 · 存档 1.20e-6 m³/s');
  assert.equal(branchText({...row,independent_m3s:null},'flow',false),'');
  assert.equal(branchText({...row,independent_m3s:NaN},'flow',true),'北翼 · 暂无风量');
  const message=branchText({...row,display_route:'回风'.repeat(45),role:'external',saved_m3s:-32.37},'flow',true);
  assert.ok(message.length<=30);
  assert.match(message,/存档 -32\.37 m³\/s$/);
});

test('node labels distinguish endpoint-only, point-only and absolute elevation',()=>{
  assert.equal(nodeText('T1',-421.254,'height',false),'-421.25 m');
  assert.equal(nodeText('A2',0,'height',true),'0.00 m');
  assert.equal(nodeText('A2',null,'height',true),'');
  assert.equal(nodeText('T1',124,'ends',true),'T1');
  assert.equal(nodeText('T1',124,'ends',false),'');
  for(const k of ['off','points'])assert.equal(nodeText('T1',124,k,true),'');
  assert.equal(nodeText('0123456789abcdef',124,'auto',false),'0123456789ab…');
});

test('label leaders are perpendicular and never place text under a reserved control',()=>{
  for(const [dx,dy] of [[11,0],[0,11],[-33,8],[0,-11],[-13,-29]]){
    const p=secondaryBox(160,155,74,330,300,[],dx,dy);
    assert.ok(p);
    assert.ok(Math.abs((p.cx-160)*dx+(p.cy-155)*dy)<1e-8);
    const other=secondaryBox(160,155,74,330,300,[p.box],dx,dy);
    assert.ok(other);
    assert.ok((p.cx-160)*(other.cx-160)+(p.cy-155)*(other.cy-155)<0);
    assert.equal(secondaryBox(160,155,74,330,300,[p.box,other.box],dx,dy),null);
  }
  assert.equal(secondaryBox(-12,55,65,110,180,[]),null);
  assert.equal(secondaryBox(66,70,50,110,180,[],0,0),null);
  assert.equal(secondaryBox(86,70,50,110,180,[[0,0,110,180]]),null);
});

test('several elevations can coincide in projection without confusing a crossing or a shared end',()=>{
  const {sameProjection}=window.MineView;
  const a=[-231,40,841.635],b=[-187,40,842.295];
  for(const z of [920,760,680,600]){
    assert.equal(sameProjection(a,b,[-235,40,z],[-187,40,z]),true);
    assert.equal(sameProjection(b,a,[-187,40,z],[-235,40,z]),true);
  }
  assert.equal(sameProjection(a,b,b,[-100,40,842]),false);
  assert.equal(sameProjection(a,b,[-212,18],[-212,77]),false);
  assert.equal(sameProjection(a,b,[-235,47],[-185,47]),false);
  assert.equal(sameProjection([0,0],[0,10],[0,-4],[0,6]),true);
  assert.equal(sameProjection([4,2],[4,2],[4,2],[4,2]),true);
  assert.equal(sameProjection([4,2],[4,2],[4,2],[4,50]),false);
  assert.equal(sameProjection([12,4],[NaN,0],a,b),false);
});

test('dense flow views retain the selected arrow, remove nearby duplicates and keep the input order',()=>{
  const rows=Array.from({length:120},(_,i)=>arrow(20+i%12*17,18+Math.floor(i/12)*22));
  const selected=arrow(74,38,2,-100,-1);
  rows.push(selected);
  const before=structuredClone(rows);
  const shown=disjointArrows(rows,240,245);
  assert.equal(shown[0],selected);
  assert.ok(shown.length>=10&&shown.length<40);
  assert.deepEqual(rows,before);
  for(const a of shown)for(const b of shown)if(a!==b)
    assert.ok(Math.hypot(a.at[0]-b.at[0],a.at[1]-b.at[1])>=47);
});

test('Alt pick opens distinct visible, unlocked branches, with no implicit geometry selection',()=>{
  const {View}=window.MineView;
  const pieces=[1,2,3,4,5].map(airway_id=>({
    a:[0,50],b:[100,50],
    row:{airway_id,width_m:5,role:airway_id===5?'external':'retained'}
  }));
  pieces[0].row.control={point_m:[50,50,0]};
  const chosen=[],dialogs=[];
  const view=Object.assign(Object.create(View.prototype),{
    pieces,kind:'mine',s:1,origin:[0,0,0],at:p=>p,
    layers:{axis:true,solid:true,external:false},
    cad:{locked:k=>k==='v2',hidden:k=>k==='v4'},onCandidates:ids=>dialogs.push([...ids]),
    onPick:(id,extended)=>chosen.push([id,extended])
  });
  view.pick(50,50,false,true);
  assert.deepEqual(dialogs,[[1,3]]);
  assert.deepEqual(chosen,[]);
  view.pick(50,50,true,false);
  assert.deepEqual(chosen,[[1,true]]);
  view.cadMoving=true;view.pick(50,50,false,true);
  view.cadMoving=false;view.cad.guard=()=>true;view.pick(50,50,false,true);
  assert.equal(dialogs.length,1);assert.equal(chosen.length,1);
  view.cad.guard=()=>false;view.layers.axis=view.layers.solid=false;
  view.pick(50,50,false,true);assert.equal(chosen.length,1);
  view.layers.external=true;
  view.pick(50,50,false,true);assert.deepEqual(chosen,[[1,true],[5,false]]);
});

const {indexProjects,findProjects,verifyResult}=window.MineCover;
function catalog(){
  return {
    workspace_id:'desktop',
    projects:[
      {name:'苍松矿',sessions:['C-1','C-2'],roads:['南线'],view:'bundle',report:true,
        reportStages:[{name:'松矿-详查',stamp:'9',key:'a'}]},
      {name:'溪谷矿',sessions:['苍松矿-C-2'],roads:[],report:true,view:'session'},
      {name:'教学蓝图',sessions:[],roads:[],view:''}
    ],
    sessions:[
      {session:'C-1',no:4,revision:'s'},
      {session:'C-2',no:2,revision:'t'},
      {session:'苍松矿-C-2',no:1,revision:'x'}
    ],
    roads:[{name:'南线',sha256:'r'}]
  };
}

test('switcher leaves one row per project until explicit search or a type filter',()=>{
  const model=catalog(),index=indexProjects(model);
  assert.equal(index.length,9);
  assert.deepEqual(Array.from(findProjects(index,''),r=>r.project),['苍松矿','溪谷矿','教学蓝图']);
  assert.equal(findProjects(index,'','mine').length,3);
  assert.equal(findProjects(index,'','report').length,2);
  assert.equal(findProjects(index,'教学蓝图','road').length,0);
  const [road]=findProjects(index,'苍松 南线');
  assert.equal(road.label,'南线');assert.equal(road.type,'road');assert.equal(road.pin,'r');
  assert.equal(findProjects(index,' Ｃ－２ ','mine')[0].label,'C-2');
  assert.equal(findProjects(index,'溪谷 c-2')[0].label,'苍松矿-C-2');
  assert.equal(findProjects(index,'详查')[0].ref,'a');
  assert.ok(findProjects(index,'苍松矿')[0].type==='project');
  assert.equal(findProjects(index,'[ .* /]').length,0);
});

test('switcher rejects stale workspace, session, report, road and moved membership',()=>{
  const model=catalog(),entries=indexProjects(model);
  const hit=(q,type)=>findProjects(entries,q,type)[0];
  const mine=hit('c-2','mine'),report=hit('详查','report'),road=hit('南线','road');
  for(const item of entries)assert.ok(verifyResult(model,item));
  for(const item of entries)assert.ok(!verifyResult({...model,workspace_id:'other'},item));
  model.projects.reverse();
  for(const item of entries)assert.ok(verifyResult(model,item));
  model.roads[0].sha256='changed';assert.equal(verifyResult(model,road),false);
  model.projects[2].reportStages[0].key='changed';
  assert.equal(verifyResult(model,report),false);
  model.sessions[1].revision='changed';assert.equal(verifyResult(model,mine),false);
  model.sessions[1].revision='t';assert.equal(verifyResult(model,mine),true);
  model.projects[2].sessions.pop();model.projects[1].sessions.push('C-2');
  assert.equal(verifyResult(model,mine),false);
});

test('the header preserves project indices, pins first and shows only the current folded project',()=>{
  const {projectBar}=window.MineCover;
  const projects=['新桥','青岚','教学','东坡','西坡'].map(name=>Object.freeze({name}));
  const prefs=Object.freeze({pinned:Object.freeze(['东坡','青岚','暂缺']),hidden:Object.freeze(['教学','新桥'])});
  const visible=projectBar(projects,'教学',prefs);
  assert.deepEqual(Array.from(visible,x=>[x.g.name,x.i,x.pin,x.hidden]),[
    ['东坡',3,true,false],['青岚',1,true,false],['教学',2,false,true],['西坡',4,false,false]
  ]);
  assert.deepEqual(Array.from(projectBar(projects,'西坡',prefs),x=>x.i),[3,1,4]);
  assert.deepEqual(Array.from(projectBar(projects,'西坡',prefs,true),x=>x.i),[3,1,0,2,4]);
  assert.deepEqual(Array.from(projectBar(projects,'',null),x=>x.i),[0,1,2,3,4]);
  assert.deepEqual(projects.map(p=>p.name),['新桥','青岚','教学','东坡','西坡']);
});

test('pin and fold are mutually exclusive, reversible and stable with filtered and unusual names',()=>{
  const {editBar}=window.MineCover;
  const names=['A','B','Z','__proto__','签 & "甲"'];
  const base=Object.freeze({pinned:Object.freeze(['Z','B']),hidden:Object.freeze(['A','签 & "甲"'])});
  let prefs=base;
  const step=(n,op,pin,hide)=>{
    const before=JSON.stringify(prefs);
    const result=editBar(prefs,names,n,op);
    assert.equal(JSON.stringify(prefs),before);
    assert.deepEqual([...result.pinned],pin);assert.deepEqual([...result.hidden],hide);
    prefs=result;
  };
  step('B','up',['B','Z'],['A','签 & "甲"']);
  step('B','up',['B','Z'],['A','签 & "甲"']);
  step('Z','down',['B','Z'],['A','签 & "甲"']);
  step('A','pin',['B','Z','A'],['签 & "甲"']);
  step('B','fold',['Z','A'],['B','签 & "甲"']);
  step('不在名单','pin',['Z','A'],['B','签 & "甲"']);
  step('__proto__','pin',['Z','A','__proto__'],['B','签 & "甲"']);
  step('A','down',['Z','__proto__','A'],['B','签 & "甲"']);
  step('A','pin',['Z','__proto__'],['B','签 & "甲"']);
  step('签 & "甲"','fold',['Z','__proto__'],['B']);
  step('','reset',[],[]);
});

test('folded header projects and their schemes stay reachable through the switcher',()=>{
  const model=catalog(),names=model.projects.map(g=>g.name);
  model.project_bar={pinned:[names[2]],hidden:[names[0],names[1]]};
  const index=indexProjects(model);
  const results=findProjects(index,'');
  assert.deepEqual(Array.from(results,x=>x.project),[names[2],names[0],names[1]]);
  assert.equal(new Set(results.map(x=>x.project)).size,3);
  for(const result of index)assert.ok(verifyResult(model,result));
  assert.ok(findProjects(index,'','mine').some(entry=>model.project_bar.hidden.includes(entry.project)));
});

const {layerNames,layerSearch,sessionLink}=window.MineCover;
test('session names and layer search preserve the original identifiers and grouped segment links',()=>{
  const source=[{layer:'UG_CUT_001',object:{id:'UG_CUT_001'},paths:[],solids:[],
      displayName:'ACCESS · 4 段',displayGroup:'巷道断面',airwayIds:[1,2,3,4]},
    {layer:'UG_NODES_MC_ABCDEF123456789A',paths:[],solids:[],displayName:'全部节点',displayGroup:'井巷节点',airwayIds:[]},
    {layer:'SOL_V5',paths:[],solids:[],displayName:'V005 · 进风斜井',displayGroup:'巷道实体',airwayIds:[5]}];
  const before=structuredClone(source),rows=layerNames(source,true);
  const find=query=>Array.from(rows.filter(r=>layerSearch(query)('专题模型',r.displayGroup,r)),r=>r.layer);
  assert.deepEqual(find('Ｖ００４　断面'),['UG_CUT_001']);
  assert.deepEqual(find('主题模型'),[]);
  assert.deepEqual(find('专题    进风'),['SOL_V5']);
  assert.deepEqual(find('v5'),['SOL_V5']);
  assert.deepEqual(find('nodes_mc_abcdef'),[source[1].layer]);
  assert.deepEqual(find('全部节点'),[source[1].layer]);
  assert.deepEqual(find(' ＵＧ＿ＣＵＴ '),['UG_CUT_001']);
  assert.deepEqual(find(''),source.map(l=>l.layer));
  assert.deepEqual(source,before);
  for(const [i,l] of rows.entries()){
    assert.equal(l.label,source[i].label);assert.equal(l.object,source[i].object);
    assert.equal(l.layer,source[i].layer);assert.equal(l.airwayIds,source[i].airwayIds);
  }
});

test('raw display annotations are restricted to known report geometry and cannot create session links',()=>{
  const p=[0,0,0],ring=[p,[0,1,0],[1,1,0],p];
  const row=(layer,paths=[],solids=[])=>({layer,paths:paths.map(x=>[false,x]),solids});
  const bare=[row('UG_NODES',[[p],[p]]),row('UG_CUT_001',[ring,ring]),row('UG_SOL_001',[],[{}]),row('DRIFT_004',[ring]),
    row('ST_013_TOP',[ring]),row('ST_013_SIDE',[ring]),row('ST_014_BASE',[[p,p]]),row('USER_TEXT'),
    {...row('ST_013_TOP',[ring]),label:'原有地层称呼',module:'geology'}];
  const result=layerNames(bare,false);
  assert.deepEqual(Array.from(result,r=>r.displayName),['全部节点','断面组 001','实体 001','巷道 004',
    '采场 013 · 顶面轮廓','ST_013_SIDE','ST_014_BASE','USER_TEXT','原有地层称呼']);
  assert.ok(result.every(l=>!l.airwayIds));
  assert.ok(layerNames(bare,true).every(l=>!l.displayGroup));
  assert.ok(layerNames(bare.slice(1),false).every(l=>!l.displayGroup));
  assert.equal(layerNames([{...bare[1],module:'pit'},...bare],false)[0].displayName,'UG_CUT_001');
});

test('jump to a drift checks the session, native role, revision, segment and uniqueness again',()=>{
  const target={type:'mine',label:'教学样例',pin:'a'.repeat(64)};
  const row={displayGroup:'巷道中心线',airwayIds:[1,2],originalLayer:'ACCESS'};
  const a={airway_id:1,axis_layer:'ACCESS',section_layer:'UG_CUT_001'};
  const b={airway_id:2,axis_layer:'ACCESS',section_layer:'UG_CUT_001'};
  const model={segments:[a,b]},data={session:target.label,revision:target.pin,model};
  assert.ok(sessionLink(data,target,row,2));
  assert.ok(sessionLink(data,target,{...row,displayGroup:'巷道断面',originalLayer:'UG_CUT_001'},1));
  for(const id of ['2',0,-1,3,NaN,1.1])assert.equal(sessionLink(data,target,row,id),false);
  for(const d of [{...data,session:'新项目'},{...data,revision:'b'},null,{...data,model:{segments:[b,b]}}])
    assert.equal(sessionLink(d,target,row,2),false);
  for(const patch of [{airwayIds:[]},{displayGroup:'巷道断面'},{displayGroup:'井巷节点'},{originalLayer:'OLD'}])
    assert.equal(sessionLink(data,target,{...row,...patch},2),false);
});

test('a multi-segment layer requires a choice unless the search specifies one exact airway',()=>{
  const {segmentHint}=window.MineCover;
  const ids=[1,11,12,17];
  assert.equal(segmentHint([2],''),2);
  assert.equal(segmentHint(ids,'Ｖ０１１ 断面'),11);
  assert.equal(segmentHint(ids,'中心线 v1'),1);
  for(const term of ['','ACCESS','V002','V11 V12','V1号','0','V0','1','AX_V11'])
    assert.equal(segmentHint(ids,term),null);
});

const {airwayMatches,airwaySubtitle}=window.MineView;
test('mixed segment search handles IME fullwidth IDs, node pairs, controls and original layers',()=>{
  const sample=[
    {airway_id:1,route:'V1',airway_name:'YX001 斜坡道洞口段',start_node:'PORT',end_node:'R1',mesh_layer:'SOL_V1'},
    {airway_id:11,route:'V11',airway_name:'通风斜坡道',body:'S0011',control:{label:'风门 · 关闭'}},
    {airway_id:88,route:'V88',airway_name:'YX088 +840 西翼运输巷',start_node:'T21',end_node:'J2',axis_layer:'AX_V88',section_layer:'CUT_V88'},
    {airway_id:101,role:'external',airway_name:'大气'},
    {airway_id:138,route:'D3',source_route:'D3',airway_name:'D3 / 1 / 138',role:'retained'}];
  const before=structuredClone(sample);
  const lookup=q=>Array.from(airwayMatches(sample,q),s=>s.airway_id);
  assert.deepEqual(lookup('  '),[1,11,88,101,138]);
  assert.deepEqual(lookup('Ｖ１'),[1]);assert.deepEqual(lookup('v011'),[11]);
  assert.deepEqual(lookup('通风  风门'),[11]);assert.deepEqual(lookup('设施'),[11]);
  assert.deepEqual(lookup('s0011'),[11]);assert.deepEqual(lookup('Ｖ８８  运输'),[88]);
  assert.deepEqual(lookup('Ｊ２　Ｔ２１ 西翼'),[88]);assert.deepEqual(lookup('T21 -> J2'),[88]);
  assert.deepEqual(lookup('Ｔ２１→Ｊ２'),[88]);assert.deepEqual(lookup('外部 边界'),[101]);
  assert.deepEqual(lookup('CUT_V88'),[88]);assert.deepEqual(lookup('D3 源井巷'),[138]);
  assert.deepEqual(lookup('V1 v11'),[]);assert.deepEqual(lookup('[.*'),[]);
  assert.deepEqual(lookup('斜坡道'),[1,11]);
  assert.equal(airwaySubtitle(sample[4]),'');
  assert.equal(airwaySubtitle(sample[0]),'YX001 斜坡道洞口段');
  assert.equal(airwaySubtitle(sample[1]),'风门 · 关闭 · 通风斜坡道');
  assert.equal(airwaySubtitle({route:'ACCESS',airway_name:'ACCESS / 1 / 1'}),'');
  assert.deepEqual(sample,before);
});

test('a secondary click only returns visible, unlocked hits and never changes the active airway',()=>{
  const {View}=window.MineView;
  const rows=[1,2,3,4].map((airway_id,i)=>({
    a:[0,16+i],b:[100,16+i],row:{airway_id,width_m:3}
  }));
  rows[0].row.control={point_m:[50,10,0]};
  const events=[];
  const v=Object.assign(Object.create(View.prototype),{
    pieces:rows,kind:'mine',origin:[0,0,0],layers:{axis:true},s:2,at:p=>p,
    onPick:()=>assert.fail('should not act on open'),onCandidates:()=>assert.fail('not Alt+click'),
    cad:{locked:k=>k==='v2',hidden:k=>k==='v4'}
  });
  const menu=(x,y)=>v.pick(x,y,false,true,ids=>events.push(Array.from(ids)));
  menu(50,18);menu(50,10);menu(200,200);
  assert.deepEqual(events,[[3,1],[1,3]]);
  v.cadMoving=true;menu(50,10);
  v.cadMoving=false;v.cad.guard=()=>true;menu(50,10);
  v.cad.guard=()=>false;v.layers.axis=false;menu(50,10);
  assert.equal(events.length,2);
  v.layers.solid=true;menu(50,17);
  assert.deepEqual(events[2],[1,3]);
});

test('project tabs resume only an available page in the same workspace and group',()=>{
  const {revisit}=window.MineCover;
  const home={workspace_id:'A',sessions:[{session:'北翼',revision:'rev1'}]};
  const group={name:'示例',sessions:['北翼'],tabs:{}},visible=['mine','network'];
  const place={project:'示例',workspace:'A',page:'mine',type:'sessions',item:'北翼',
    selection:12,camera:{s:3},revision:'rev1'};
  const go=patch=>revisit(home,group,visible,{...place,...patch});
  assert.equal(go({}).selection,12);
  assert.equal(go({revision:'old'}).selection,null);
  assert.equal(go({revision:'old'}).camera,null);
  assert.equal(go({revision:'old'}).page,'mine');
  assert.equal(go({page:'network',type:'',item:''}).page,'network');
  for(const bad of [{project:'示例2'},{page:'roads'},{workspace:'B'},{item:'未知'},{type:'roads'}])assert.equal(go(bad),null);
  group.tabs.hide=['mine'];
  assert.equal(go({}),null);
});
test('camera bookmarks copy view state only and reject malformed or out-of-mode restores',()=>{
  const {View}=window.MineView;
  const v=Object.assign(Object.create(View.prototype),{
    kind:'mine',model:{},s:4,yaw:1,pitch:.34,roll:56,mode:'free',fitted:false,centre:[1,2,3],
    draw(){this.draws=(this.draws||0)+1;},fit(){this.fitted=true;this.draw();}
  });
  const m=v.bookmark();
  v.centre[0]=5;v.s=12;v.yaw=0;v.pitch=0;v.roll=0;
  assert.equal(v.recall(m),true);
  assert.equal(v.draws,1);
  assert.equal(v.s,4);
  assert.equal(v.roll,56);
  assert.equal(v.yaw,1);
  assert.ok(v.centre.every((x,i)=>x===i+1));
  assert.ok(v.right.every(Number.isFinite));
  v.centre[2]=77;
  assert.equal(m.centre[2],3);
  assert.ok(v.recall({...m,fitted:true}));
  assert.ok(v.fitted);
  for(const bad of [null,{...m,s:0},{...m,yaw:NaN},{...m,centre:[1,2]},{...m,mode:'stale'}])assert.equal(v.recall(bad),false);
  v.cadMoving=true;
  assert.equal(v.bookmark(),null);
  assert.equal(v.recall(m),false);
  assert.equal(v.draws,2);
});

test('reverse flow stays on its own axis when a facility label covers the midpoint',()=>{
  const box=[341,313,489,349],layout={w:958,h:667,blocked:[box]};
  const a=[314,237],b=[643,430];
  const {arrow}=flowMarkers(a,b,-.478589,.31,false,layout);
  assert.ok(arrow&&arrow.ux<0&&arrow.uy<0);
  assert.ok(arrow.at[0]>box[2]+10&&arrow.at[1]>box[3]+10);
  assert.ok(Math.abs((arrow.at[0]-a[0])*193-(arrow.at[1]-a[1])*329)<1e-7);
  const sealed=flowMarkers(a,b,0,.31,false,layout);
  assert.equal(sealed.arrow,null);
  const crowded=flowMarkers(a,b,4,.31,false,{...layout,blocked:[[0,0,958,667]]});
  assert.equal(crowded.arrow,null);
});
test('a magnified branch with both endpoints off-screen can still carry an arrow',()=>{
  const {arrow}=flowMarkers([-12000,100],[40,100],7,null,false,{w:300,h:224,blocked:[]});
  assert.ok(arrow&&arrow.at[0]>=10&&arrow.at[0]<30);
  assert.equal(arrow.ux,1);
  assert.equal(arrow.uy,0);
});

test('a report-stage target survives unrelated preferences but never a changed record, layer or workspace',()=>{
  const {verifyLayer,layerTarget}=window.MineCover;
  const h=catalog(),g=h.projects[0],s=g.reportStages[0];
  g.modelStages=[s.name];
  Object.assign(s,{model:true,reportLink:{key:'stage.json',sha256:'abc'}});
  const data={sessionName:'C-2',sessionRevision:'t'};
  const row={displayGroup:'巷道断面',originalLayer:'UG_CUT_001',airwayIds:[1,2,3,4]};
  const target=layerTarget(h,g.name,s.name,null,data),link={...data,displayGroup:row.displayGroup,
    layer:row.originalLayer,airwayIds:[1,2,3,4]};
  assert.ok(target);
  assert.equal(target.label,'C-2');
  assert.ok(verifyLayer(h,target,row,2,link));
  assert.equal(layerTarget(h,g.name,s.name,null,{...data,sessionName:'C-1'}),null);
  assert.equal(layerTarget(h,g.name,s.name+'旧',null,data),null);
  assert.ok(!verifyLayer(h,target,row,5,link));
  for(const edit of [
    h=>h.workspace_id='changed',h=>h.projects[0].name='elsewhere',h=>h.projects[0].sessions.pop(),
    h=>h.sessions[1].revision='a',h=>h.projects[0].modelStages=[],h=>h.projects[0].reportStages=[],
    h=>h.projects[0].reportStages.push(s),h=>h.projects[0].reportStages[0].model=false,
    h=>h.projects[0].reportStages[0].reportLink.key='a',h=>h.projects[0].reportStages[0].reportLink.sha256='b'
  ]){
    const next=structuredClone(h);edit(next);
    assert.equal(verifyLayer(next,target,row,2,link),false);
  }
  for(const patch of [{layer:'foo'},{sessionRevision:'b'},{sessionName:'C-1'},{displayGroup:'巷道实体'},
      {airwayIds:[1,2,3]},{airwayIds:[2,2,3,4]},{airwayIds:[2,1,3,4]},{airwayIds:[1,2,3,'4']}])
    assert.equal(verifyLayer(h,target,row,2,{...link,...patch}),false);
  assert.equal(verifyLayer(h,target,row,2,null),false);
  const stand=structuredClone(h);
  delete stand.projects[0].reportStages;
  stand.projects[0].reportLink=s.reportLink;
  assert.ok(layerTarget(stand,g.name,g.name,null,data));
  const legacy=layerTarget(h,h.projects[1].name,h.projects[1].name,'苍松矿-C-2',{sessionRevision:'x'});
  assert.ok(verifyLayer(h,legacy,row,3,null));
});
test('a verified report label survives display aliasing and still searches by raw layer name',()=>{
  const r={layer:'UG_SOL_001',module:'other',paths:[],solids:[[]],
    displayName:'ACCESS · 4 段',displayGroup:'巷道实体',airwayIds:[1,2,3,4]};
  const layers=layerNames([r,{layer:'UG_CUT_001',paths:[],solids:[]},{layer:'UG_NODES',paths:[],solids:[]}],false);
  assert.equal(layers[0].displayName,r.displayName);
  assert.ok(layerSearch('UG_SOL_001 Ｖ００２')('井巷与采场','巷道实体',layers[0]));
});


// A transparent geological layer is a viewport aid only. It cannot change
// the user's saved layer color, transparency, history or future hit tests.
test('geology preview needs mixed geometry and only attenuates geological solids',()=>{
  const {geologyMask}=window.MineCover;
  const {layerLook}=window.MineCAD;
  const ore={module:'geology',layer:'ore',solids:[[1]]};
  const path={module:'geology',layer:'horizon',paths:[[2]]};
  const drift={module:'other',layer:'drift',paths:[[3]]};
  assert.equal(geologyMask([ore,path]),null);
  assert.equal(geologyMask([path,drift]),null);
  assert.equal(geologyMask([ore,{module:'other',solids:[],paths:[]}]),null);
  const view={xray:geologyMask([ore,path,drift])};
  assert.deepEqual([...view.xray],['ore']);
  const source=Object.freeze({opacity:38,wire:true,color:'#005599',locked:true});
  assert.deepEqual({...layerLook(view,'ore',source)},{...source,opacity:8});
  assert.equal(layerLook(view,'ore',{opacity:3}).opacity,3);
  assert.equal(layerLook(view,'ore',{}).opacity,8);
  assert.equal(layerLook(view,'horizon',source),source);
  assert.equal(layerLook(view,'drift',source),source);
  view.xray=null;
  assert.equal(layerLook(view,'ore',source),source);
});

function modelHitTest(){
  const w={MineView:{View:class{}}};
  vm.runInNewContext(readFileSync(new URL('../skills/mining-cad/scripts/report_scene.js',import.meta.url),'utf8'),{window:w});
  const view=Object.create(w.MineReportView.prototype);
  const face=(key,z,roadway=false)=>({key,roadway,bounds:{mid:[4,4,z],diag:16},
    p:[[0,0,z],[10,0,z],[10,10,z],[0,10,z]],faces:[[0,1,2],[0,2,3],[3,3,3]]});
  const line=(key,dy,roadway=false)=>({key,roadway,bounds:{mid:[5,dy,0],diag:10},p:[[0,dy,0],[10,dy,0]]});
  const list=[face('drift',0,true),face('ore',20),face('rock',12),line('outline',5),line('reference',8.5),line('axis',12,true)];
  const locked=new Set();
  Object.assign(view,{s:1,at:p=>p,groups:new Map(list.map(item=>[item.key,{items:[item]}])),
    layers:Object.fromEntries(list.map(x=>[x.key,true])),cad:{locked:k=>locked.has(k),keyFor:k=>k,selected:()=>{}},
    draw(){},onInfo(item,hits){this.active=hits;}});
  return {view,locked,names:(x=5,y=5)=>Array.from(view.hits(x,y),h=>h.key)};
}
test('a click returns front-to-back objects once per mesh and respects visibility and locks',()=>{
  const {view,locked,names}=modelHitTest();
  assert.deepEqual(names(),['outline','ore','rock','drift','reference','axis']);
  assert.deepEqual(names(5,0),['ore','rock','drift','outline','reference']);
  assert.deepEqual(names(900,9),[]);
  view.xray=new Set(['ore','rock']);
  assert.deepEqual(names(),['drift','outline','reference','axis']);
  locked.add('drift');
  assert.deepEqual(names(),['outline','reference','axis']);
  locked.clear();view.layers.drift=false;
  assert.deepEqual(names(),['outline','reference','axis']);
  assert.deepEqual(names(4,10),['axis','reference','outline']);
  view.xray=null;
  assert.deepEqual(names(),['outline','ore','rock','reference','axis']);
});
test('Alt click cycles only actual hits, restarts on plain click and clears on empty space',()=>{
  const {view,locked}=modelHitTest();
  view.xray=new Set(['ore','rock']);
  const tap=(alt=true)=>{view.pick(5,5,false,alt);return view.chosen?.key;};
  assert.equal(tap(false),'drift');
  assert.equal(tap(),'outline');
  locked.add('reference');
  assert.equal(tap(),'axis');
  assert.equal(view.active.length,3);
  assert.equal(tap(),'drift');
  assert.equal(tap(),'outline');
  assert.equal(tap(false),'drift');
  view.pick(100,50,false,true);
  assert.equal(view.chosen,null);
  assert.equal(view.active.length,0);
});

test('cover and editor share the same right-handed world with Y pointing up on a top view',()=>{
  const {frameAxes,View}=window.MineView;
  const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-12);
  const {right,down,eye}=frameAxes(-Math.PI/2,Math.PI/2);
  near(right[0],1);near(down[1],-1);near(eye[2],1);
  const dot=(a,b)=>a.reduce((k,v,i)=>k+v*b[i],0);
  const v=Object.assign(Object.create(View.prototype),{model:{},kind:'mine',centre:[4,2,1],s:1,w:100,h:360});
  for(const yaw of [-6,-.98,0,1.57,4])for(const pitch of [-1.5,-.3,0,.42,1.55]){
    v.roll=90;
    assert.equal(v.align({yaw,pitch}),true);
    assert.equal(v.mode,'free');assert.equal(v.roll,0);
    for(const roll of [-180,-31,0,90,170]){
      const {right:a,down:b,eye:c}=frameAxes(yaw,pitch,roll);
      near(dot(a,b),0);near(dot(b,c),0);near(dot(a,c),0);near(dot(a,a),1);near(dot(b,b),1);near(dot(c,c),1);
      near(a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])+a[2]*(b[0]*c[1]-b[1]*c[0]),-1);
      if(!roll){
        const p=v.at([10,4,6]);
        near(p[0]-50,dot([6,2,5],a));near(p[1]-180,dot([6,2,5],b));near(p[2],dot([6,2,5],c));
      }
    }
  }
  for(const pose of [null,{}, {pitch:2,yaw:1},{pitch:0,yaw:NaN},{yaw:1,pitch:null}]){
    const prev=v.bookmark();assert.equal(v.align(pose),false);assert.deepEqual(v.bookmark(),prev);
  }
  v.cadMoving=true;assert.equal(v.align({yaw:0,pitch:0}),false);
});

test('direction separates the route from measured or calculated airflow and honours a stored zero',()=>{
  const {segmentReading}=window.MineView;
  const row={start_node:'T21',end_node:'J2',independent_m3s:3.22};
  const r=segmentReading({...row,saved_m3s:-1.945031});
  assert.equal(r.axis,'T21 → J2');assert.equal(r.wind,'J2 → T21');
  assert.equal(r.value,'-1.945 m³/s');assert.equal(r.source,'存档');
  assert.equal(segmentReading(row).source,'试算');
  assert.equal(segmentReading(row).wind,r.axis);
  assert.equal(segmentReading({...row,saved_m3s:0}).wind,'零风量');
  assert.equal(segmentReading({...row,saved_m3s:0}).source,'存档');
  assert.equal(segmentReading({...row,saved_m3s:1e-8}).wind,'接近零');
  assert.equal(segmentReading({...row,saved_m3s:-4e-6}).value,'-4.00e-6 m³/s');
  assert.equal(segmentReading({...row,saved_m3s:-4e-6}).wind,'J2 → T21');
  assert.equal(segmentReading({}).wind,'待核对');
  assert.equal(segmentReading({saved_m3s:3}).wind,'方向未知');
  assert.equal(segmentReading({start_node:0,end_node:1}).axis,'0 → 1');
});

test('length ghost uses the saved 3-D free-end axis and keeps the loaded coordinates',()=>{
  const {proposedAxis}=window.MineView;
  const x=Object.freeze({length_editable:true,airway_id:5,length_m:25,
    start_m:Object.freeze([26146231,2943263,-330]),end_m:Object.freeze([26146246,2943263,-350])});
  const p=proposedAxis(x,27.35);
  assert.deepEqual([...p.end],[26146231+15*27.35/25,2943263,-330-20*27.35/25]);
  assert.equal(p.text,'草稿 V005 · 25.000 → 27.350 m');
  assert.deepEqual([...proposedAxis(x,15).end],[26146240,2943263,-342]);
  assert.match(proposedAxis(x,25.00001).text,/Δ/);
  for(const n of [0,1e-7,-5,25,NaN,Infinity,100000.1,'19',false])assert.equal(proposedAxis(x,n),null);
  for(const q of [{length_editable:false},{end_m:[0,NaN,1]},{length_m:0},{start_m:[]}])
    assert.equal(proposedAxis({...x,...q},10),null);
});
test('draft axis stroke clips to the viewport and never visits remote dashed pixels',()=>{
  const {ghostAxis}=window.MineView;
  const v={w:500,h:300,at:p=>p,origin:[0,0,0]};
  const ops=[];
  const g=new Proxy({},{get:(_,k)=>(...a)=>ops.push([k,...a])});
  for(const b of [[-5e7,50],[-5e7,350]])ghostAxis(v,g,b,{end:[1e8,b[1],11]},[]);
  assert.deepEqual(ops.filter(x=>x[0]==='moveTo'),[['moveTo',0,50]]);
  assert.deepEqual(ops.filter(x=>x[0]==='lineTo'),[['lineTo',500,50]]);
  assert.equal(ops.some(x=>x[0]==='strokeRect'),false);
  const reserved=[];
  ghostAxis(v,g,[80,50],{end:[65,50,0]},reserved);
  assert.deepEqual([...reserved[0]],[57,42,73,58]);
});
