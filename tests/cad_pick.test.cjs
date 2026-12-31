'use strict';
// Synthetic paper coordinates only. No DOM, application session or project files.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const test=require('node:test'),assert=require('node:assert/strict');
const window={};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../skills/mining-cad/scripts/cad_pick.js'),'utf8'),{window});
const {read,hits,outline}=window.CadPick;

const header='<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" '+
  'viewBox="0 0 420 297" preserveAspectRatio="xMidYMid meet" '+
  'stroke-linecap="round" stroke-linejoin="round" fill-rule="evenodd" '+
  'font-family="Microsoft YaHei, Noto Sans CJK SC, SimHei, sans-serif" '+
  'xml:space="preserve"><rect width="420" height="297" fill="#ffffff"/>';
const axis=['layers','DESIGN_LINE','color'],point=['layers','SELECTED','symbol'];
const panel=['frame','','panel'],border=['frame','','border'],caption=['legend','SELECTED','label'];
const line=(d,w=1,dash='',fill='none')=>'<path d="M'+d+'" fill="'+fill+'" stroke="#333333" stroke-width="'+w+'"'+
  (dash?' stroke-dasharray="'+dash+'"':'')+'/>';
const solid=d=>'<path d="M'+d+'" fill="#cccccc"/>';
const ring=(x,y,r,fill='none')=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+fill+'" stroke="#123456" stroke-width="1"/>';
const label=(anchor='start',extra='')=>'<text x="100" y="40" font-size="4" font-weight="700" fill="#345678" '+
  'text-anchor="'+anchor+'" textLength="20" lengthAdjust="spacingAndGlyphs"'+extra+'>&lt;V5&gt; &amp; A</text>';
const describe=([scope,key,field])=>[scope,key,field].join(' · ');
function page(...pairs){
  const targets=[],index=[];
  for(const [,ref] of pairs){
    if(ref===null){index.push(-1);continue;}
    let pos=targets.indexOf(ref);
    if(pos===-1){pos=targets.length;targets.push(ref);}
    index.push(pos);
  }
  return {format:'cad-preview/1',svg:header+pairs.map(p=>p[0]).join('')+'</svg>',pick:{format:'cad-pick/1',targets,index}};
}
function parse(...pairs){
  const s=read(page(...pairs),describe);
  assert.ok(s);assert.equal(s.length,pairs.length);
  return s;
}
const at=(s,x,y,scale=10,touch=false)=>Array.from(hits(s,x,y,scale,touch),h=>h.target?Array.from(h.target.ref):null);

// Exercise the checklist handoff and the subsequent "edit" click with real parsed SVG shapes.
function checklist(shapes){
  const src=fs.readFileSync(path.join(__dirname,'../skills/mining-cad/scripts/cad_sheet.js'),'utf8');
  const start=src.indexOf('function locateCheck('),end=src.indexOf('let copySeq=',start);
  assert.ok(start>=0&&end>start);
  const edits=[];
  const s={window,shapes,current:{},busy:false,active:()=>true,level:0,editor:{describeTarget:describe,holdReason:()=>''},
    pick:{},editPick:{},nextPick:{},askPick:{},wide:false,questions:[],
    checks:{ask(ref){s.questions.push(Array.from(ref));return true;}},pickInk:{removeAttribute(){}},pickText:{},togglePick(){},picking:false,
    $:()=>({setAttribute(k,v){s.highlight=v;}}),pickMode(){s.picking=true;s.candidate=0;},
    editStyle(ref){edits.push(Array.from(ref));return true;},edits,
    clearPick(){s.candidates=[];s.highlight=null;}};
  vm.runInNewContext(src.slice(start,end),s);
  return s;
}

test('a white north caption selects the text even when a longer path shares its layer',()=>{
  const color=['layers','NORTH','color'],text=['layers','NORTH','textColor'];
  const shapes=parse([line('10,20 300,20'),color],[label(),text]);
  const s=checklist(shapes);
  s.locateCheck(text);s.editPick.onclick();
  assert.equal(s.askPick.hidden,false);
  s.askPick.onclick();assert.deepEqual(s.questions,[text]);
  s.busy=true;s.askPick.onclick();assert.equal(s.questions.length,1);s.busy=false;
  assert.equal(s.highlight,outline(shapes[1].o));assert.deepEqual(s.edits,[text,text]);
  s.locateCheck(color);assert.equal(s.highlight,outline(shapes[0].o));
  const missing=checklist(shapes.slice(0,1));
  missing.locateCheck(text);assert.equal(missing.picking,false);assert.deepEqual(missing.edits,[text]);
});

test('adjusting a stroke keeps the requested field on reopen without changing later direct picks',()=>{
  const color=['layers','ALIGNMENT','color'],width=['layers','ALIGNMENT','width'];
  const shapes=parse([line('10,20 70,20'),color],[solid('0,55 400,55 10,95Z'),['layers','ALIGNMENT','fill']]);
  const s=checklist(shapes);
  s.locateCheck(width);s.editPick.onclick();
  assert.deepEqual(s.edits,[width,width]);assert.equal(s.pickText.title,describe(width));
  assert.equal(s.highlight,outline(shapes[0].o));
  assert.deepEqual(at(shapes,45,20),[color]);
});

test('a legend adjustment highlights its sample and does not reopen the label field',()=>{
  const shapes=parse([line('5,20 300,20'),['legend','SELECTED','color']],
    [ring(320,30,2),['legend','SELECTED','symbol']],[label(),caption]);
  const s=checklist(shapes),width=['legend','SELECTED','width'];
  s.locateCheck(width);s.editPick.onclick();
  assert.equal(s.highlight,outline(shapes[1].o));assert.deepEqual(s.edits,[width,width]);
});

test('finite segments, round end caps, isolated corners and closed edges',()=>{
  const a=parse([line('10,20 30,20 30,40'),axis]);
  assert.deepEqual(at(a,22,20),[axis]);
  assert.deepEqual(at(a,9,20),[axis]);
  assert.deepEqual(at(a,8.8,20),[]);
  assert.deepEqual(at(a,20,30),[]);
  assert.deepEqual(at(parse([line('10,20 30,20 30,40Z'),axis]),20,30),[axis]);
  assert.deepEqual(at(a,31,41),[]);
  assert.deepEqual(at(a,30.6,40.6),[axis]);
  assert.equal(outline(a[0].o),'M10 20 30 20 30 40');
  const repeated=parse([line('10,20 10,20 30,20'),axis]);
  assert.deepEqual(at(repeated,16,20),[axis]);
});

test('tolerance stays in CSS pixels with zoom and touch, and stops at A3 edges',()=>{
  const s=parse([line('0,0 420,0'),axis],[line('0,297 420,297'),border]);
  for(const x of [0,420]){
    assert.deepEqual(at(s,x,0),[axis]);
    assert.deepEqual(at(s,x,297),[border]);
  }
  for(const scale of [.7,1,2,6.4,16]){
    assert.deepEqual(at(s,10,.5+5.9/scale,scale),[axis]);
    assert.deepEqual(at(s,10,.5+6.1/scale,scale),[]);
    assert.deepEqual(at(s,10,.5+11.9/scale,scale,true),[axis]);
    assert.deepEqual(at(s,10,.5+12.1/scale,scale,true),[]);
  }
  for(const args of [[-.01,0],[420.01,0],[0,-.01],[0,297.01],[NaN,0],[0,Infinity],[0,0,NaN],[0,0,0],[0,0,-1]]){
    assert.deepEqual(at(s,...args),[]);
  }
  assert.deepEqual(at(null,10,10),[]);
});

test('dashes use cumulative length around a bend and include painted caps only',()=>{
  // 3 mm of the initial 4 mm dash lie on the first segment.
  const s=parse([line('10,10 13,10 13,30',.4,'4 4'),axis]);
  assert.deepEqual(at(s,13,11.1,60),[axis]);
  assert.deepEqual(at(s,13,13,60),[]);
  assert.deepEqual(at(s,13,14.8,60),[axis]);
  assert.deepEqual(at(s,13,16,60),[axis]);
  const odd=parse([line('5,20 30,20',.2,'3'),axis]);
  assert.deepEqual(at(odd,9,12,40),[]);
  assert.deepEqual(at(odd,9,20,40),[]);
  assert.deepEqual(at(odd,12,20,40),[axis]);
});

test('rings leave a hollow centre and circular fills cover it',()=>{
  const s=parse([line('10,40 90,40'),axis],[ring(50,40,6),point]);
  assert.deepEqual(at(s,50,40),[axis]);
  assert.deepEqual(at(s,50,46.45),[point]);
  assert.deepEqual(at(s,50,47.2),[]);
  assert.deepEqual(at(s,50,43),[]);
  const filled=parse([line('10,40 90,40'),axis],[ring(50,40,6,'#ffffff'),point]);
  assert.deepEqual(at(filled,50,40),[point]);
  assert.match(outline(s[1].o),/^M44 40A6 6 .*56 40A6 6 .*44 40Z$/);
});

test('fill-only circles and paths keep a pickable boundary and an outside pixel tolerance',()=>{
  const s=parse(['<circle cx="11" cy="18" r="0.5" fill="#112233"/>',point],
                [solid('2,5 7,5 7,10 2,10Z'),panel]);
  assert.deepEqual(at(s,11.6,18,3),[point]);
  assert.deepEqual(at(s,13.6,18,3),[]);
  assert.deepEqual(at(s,7,6),[panel]);
  assert.deepEqual(at(s,7.4,6),[panel]);
  assert.deepEqual(at(s,7.8,6),[]);
  assert.deepEqual(at(s,4,8),[panel]);
});

test('even-odd holes and concave cross symbols are not bounding-box hits',()=>{
  const hole=parse([solid('10,10 40,10 40,40 10,40 10,10 20,20 30,20 30,30 20,30 20,20 10,10Z'),panel]);
  assert.deepEqual(at(hole,25,25),[]);
  assert.deepEqual(at(hole,25,14),[panel]);
  const cross=parse([line('47,31 53,31 53,37 59,37 59,43 53,43 53,49 47,49 47,43 41,43 41,37 47,37Z',.2,'','#996644'),point]);
  assert.deepEqual(at(cross,50,40),[point]);
  assert.deepEqual(at(cross,58,33),[]);
  assert.ok(outline(cross[0].o).endsWith('Z'));
});

test('textLength, alignment, baseline and numeric highlight work without decoding markup',()=>{
  for(const [align,l] of [['start',100],['middle',90],['end',80]]){
    const s=parse([label(align),caption]);
    assert.deepEqual(at(s,l+.2,37),[caption]);
    assert.deepEqual(at(s,l+19.9,40.4),[caption]);
    assert.deepEqual(at(s,l+21,40),[]);
    assert.deepEqual(at(s,l-1,40),[]);
    assert.deepEqual(at(s,l+2,34),[]);
    assert.deepEqual(at(s,l+2,42),[]);
    assert.match(outline(s[0].o),/^M[0-9. ]+H[0-9.]+V[0-9.]+H[0-9.]+Z$/);
  }
});

test('unsupported rotations fail closed instead of assigning an unrotated text box',()=>{
  for(const attrs of [' transform="rotate(90 100 40)"',' rotate="-30"',' transform="matrix(0 1 -1 0 140 -60)"']){
    const v=page([line('1,2 3,4'),axis],[label('end',attrs),caption]);
    assert.equal(read(v,describe),null);
  }
});

test('protected ink blocks stale underlying targets but keeps foreground annotations reachable',()=>{
  const base=[line('40,40 200,40'),axis],mask=[solid('70,20 130,20 130,60 70,60Z'),null];
  const s=parse(base,mask,[label(),caption]);
  assert.deepEqual(at(s,60,40),[axis]);
  assert.deepEqual(at(s,80,40),[null]);
  assert.deepEqual(at(s,110,40),[caption]);
  assert.deepEqual(at(s,90,5),[]);
  assert.deepEqual(at(parse(base,[label(),null]),111,39),[null]);
  assert.deepEqual(at(parse(base,[line('60,30 60,50'),null]),60,40),[null]);
});

test('overlap follows distance then topmost paint, deduplicates layers and retains distinct frame fields',()=>{
  const a=line('20,80 130,80',.2),b=line('20,81 130,81',.2);
  const s=parse([a,axis],[a,axis],[a,border],[b,panel]);
  assert.deepEqual(at(s,60,80,4),[border,axis,panel]);
  assert.deepEqual(at(s,60,81,4),[panel,border,axis]);
  assert.deepEqual(at(s,60,80,12),[border,axis]);
  const repeated=parse([a,point],[a,['layers','SELECTED','color']],[a,caption]);
  assert.deepEqual(at(repeated,60,80),[caption,['layers','SELECTED','color']]);
  const many=parse(...Array.from({length:45},(_,i)=>[a,['layers','L'+i,'color']]));
  const refs=at(many,60,80);
  assert.equal(refs.length,32);
  assert.equal(refs[0][1],'L44');
});

test('the A3 paper and root cannot introduce a hidden transform or change fill semantics',()=>{
  const base=page([line('4,4 50,50'),axis]);
  for(const [from,to] of [['viewBox="0 0 420 297"','viewBox="0 0 420 297" transform="translate(50)"'],
                         ['preserveAspectRatio="xMidYMid meet"','preserveAspectRatio="none"'],
                         ['fill-rule="evenodd"','fill-rule="nonzero"'],['height="297mm"','height="270mm"'],
                         ['<rect width="420"','<rect width="419"']]){
    assert.equal(read({...base,svg:base.svg.replace(from,to)},describe),null);
  }
});

test('stale, missing, malformed and mismatched target catalogs disable the entire index',()=>{
  const v=page([line('10,10 70,10'),axis],[label(),caption]);
  const mutate=patch=>({...v,pick:{...v.pick,...patch}});
  for(const bad of [undefined,null,{}, {...v,format:'cad-preview/2'}, {...v,pick:null},
    mutate({format:'cad-pick/2'}),mutate({targets:[axis,axis]}),mutate({targets:[]}),
    mutate({index:[0]}),mutate({index:[0,1,0]}),mutate({index:[0,-2]}),mutate({index:[0,2]}),
    mutate({index:[0,'1']}),mutate({index:[0,.5]}),mutate({index:[0,0]}),mutate({index:Array(120001).fill(0)}),
    mutate({targets:[axis,['unknown','KEY','color']]}),mutate({targets:[axis,['frame','','unknown']]}),
    mutate({targets:[axis,['layers','K'.repeat(129),'color']]}),mutate({targets:[axis,[null,'K','color']]})]){
    assert.equal(read(bad,describe),null);
  }
  for(const fn of [undefined,()=>null,()=>'',()=>'x'.repeat(257),()=>{throw Error('stale catalog');}]){
    assert.equal(read(v,fn),null);
  }
  const shapes=read(v,describe);
  assert.deepEqual(at(shapes,55,10),[axis]);
  assert.deepEqual(at(shapes,107,39),[caption]);
});

test('unknown XML, invalid geometry and oversized previews cannot leave partial targets',()=>{
  for(const node of [
    '<g></g>',label('bad'),label().replace('font-size="4"','font-size="0"'),
    label().replace('textLength="20"','textLength="1000"'),label().replace('&amp;','<tspan>A</tspan>'),
    line('10,3 11,4').replace(' fill=', ' onclick="noop()" fill='),line('10,3 11,4').replace(' fill=', ' fill="#000000" fill='),
    line('10,3 11,4').replace(' fill=', ' href="local" fill='),line('4,5'),line('0,0 421,8'),line('100,-1 100,20'),
    line('0,0 NaN,33'),line('0,0 5e2,35'),line('10,10 30,10',5),line('10,10 30,10',1,'2 0'),
    ring(4,5,-1),ring(4,5,161),solid('2,3 4,5 2,4Z').replace('#cccccc','none'),
  ]){
    assert.equal(read(page([line('1,2 5,6'),border],[node,axis]),describe),null,node);
  }
  const oversized=page([label().replace('&amp;','x'.repeat(2097152)),caption]);
  assert.equal(read(oversized,describe),null);
});

test('large paths keep exact hit geometry but bounded highlight output',()=>{
  const vertices=Array.from({length:5001},(_,i)=>((i/20)+20)+','+(20+(i%2)*5)).join(' ');
  const s=parse([line(vertices,.2),axis]);
  assert.deepEqual(at(s,20,20),[axis]);
  assert.deepEqual(at(s,270,20),[axis]);
  assert.deepEqual(at(s,180,40),[]);
  assert.ok(outline(s[0].o).length<80);
});

test('a leader starting on a filled vertex still leaves the vertex first and the leader reachable',()=>{
  const s=parse([ring(72,30,1,'#b54323'),point],[line('72,30 60,16',.2),axis]);
  assert.deepEqual(at(s,72,30),[point,axis]);
  assert.deepEqual(at(s,60,16),[axis]);
});
