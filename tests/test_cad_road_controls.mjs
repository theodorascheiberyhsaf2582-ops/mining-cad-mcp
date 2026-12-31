import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const script=readFileSync(new URL('../skills/mining-cad/scripts/desk_view.js',import.meta.url),'utf8');
let night = false;
const host = {devicePixelRatio:1, document:{documentElement:{classList:{
  contains(name) { return name === 'dark' && night; }
}}}};
vm.runInNewContext(script, {window:host,document:host.document});
const {draw,hit} = host.MineRoadProfile;
const close = (a,b) => assert.ok(Math.abs(a-b)<1e-6, a+' ≠ '+b);
const check = (...args) => args.forEach(n => assert.ok(Number.isFinite(n),String(n)));

function canvas(w=600,h=150,left=13,zoom=1) {
  const texts=[],marks=[],paths=[],images=[],transforms=[],stack=[];
  let current=[];
  const g = {
    save(){stack.push({font:this.font, textAlign:this.textAlign, fillStyle:this.fillStyle});},
    restore(){Object.assign(this,stack.pop());},
    setTransform(...t){check(...t); transforms.push(t);},
    setLineDash(){}, beginPath(){current=[];}, closePath(){}, stroke(){paths.push(current);},fill(){},
    moveTo(x,y){check(x,y);current.push([x,y]);},
    lineTo(x,y){check(x,y);current.push([x,y]);},
    arc(x,y){check(x,y);this.cursor={x,y};},
    clearRect(){texts.length=marks.length=paths.length=0;},
    fillRect(x,y,w,h){check(x,y,w,h); if(h>1)marks.push({x:x+w/2,y:y+h/2});},
    createLinearGradient(...args){check(...args); return {addColorStop(){}};},
    measureText(s) {
      let em=0;
      for (const ch of s) em += /[^\x00-\x7f]/.test(ch)?1:ch===' '?0.3:0.62;
      return {width:em*parseFloat(this.font)};
    },
    fillText(s,x,y,maxWidth=Infinity){
      check(x,y);
      const width=Math.min(maxWidth,this.measureText(s).width);
      assert.ok(width>0,s);
      const min=x-width*({right:1,center:0.5,left:0}[this.textAlign]);
      texts.push({s,min,max:min+width,y,size:parseFloat(this.font),color:this.fillStyle});
    },
    drawImage(image){images.push(image);}
  };
  return {clientWidth:w,clientHeight:h, width:w,height:h, g,texts,marks,paths,images,transforms,stack,
    client:x=>left+zoom*x,
    getContext:()=>g, getBoundingClientRect(){return {left,width:this.clientWidth*zoom};}};
}
function make(samples,gaps=[]) {
  return {schema:'mining-road-view/1', origin:[1,2,100],
    points:samples.flatMap(([,z])=>[0,0,z]), sections:samples.map(([x],i)=>[x,i,0,0]),
    gaps};
}
function validate(c) {
  const {texts,clientWidth:w,clientHeight:h}=c;
  for (let i=0;i<texts.length;i++) {
    const a=texts[i];
    assert.ok(a.min>=-1e-6&&a.max<=w+1e-6&&a.y>=a.size/2&&a.y<=h-a.size/2,a.s);
    for(const b of texts.slice(i+1)){
      if(Math.abs(a.y-b.y)<(a.size+b.size)/2)
        assert.ok(a.max<=b.min||b.max<=a.min,JSON.stringify({w,h,a,b}));
    }
  }
  assert.equal(c.stack.length,0);
}

test('Uneven chainage, negative stations, viewport offset and CSS transforms',()=>{
  const d=make([[-10,0],[0,3],[90,2]],[[-10,'left',1],[89.995,'right',-1]]);
  const c=canvas(693,143,192,1.35);
  assert.equal(hit(c,d,c.client(-10)),0); // hit also works before draw
  draw(c,d,1);
  const [start,end]=c.marks.map(r=>r.x);
  const at=t=>hit(c,d,c.client(start+(end-start)*t));
  close(c.g.cursor.x,start+(end-start)*.1);
  assert.deepEqual([-.1,.04,.06,.54,.56,1.1].map(at),[0,0,1,1,2,2]);
  assert.ok(c.marks[0].y<c.marks[1].y);
  assert.ok(c.texts.some(t=>t.s.includes('103.000 m')));
  draw(c,d,0);
  assert.ok(c.texts.some(t=>t.s.includes('−K0+010.000')));
  validate(c);
});

test('Unsorted and duplicate stations preserve source indices and original data',()=>{
  const d=make([[1000,3],[-10,1],[0,6],[0,2]],[[0,'left',.4],[0,'left',.4],[0,'right',-.3]]);
  const saved=JSON.stringify(d),c=canvas();
  draw(c,d,3);
  assert.equal(c.marks.length,2);
  close(c.g.cursor.x,c.marks[0].x);
  assert.equal(hit(c,d,c.client(c.g.cursor.x)),2);
  assert.equal(hit(c,d,c.client(0)),1);
  assert.equal(hit(c,d,c.client(660)),0);
  assert.ok(c.texts.some(t=>t.s.includes('102.000 m')));
  assert.equal(JSON.stringify(d),saved);
});

test('Single point, constant elevation, missing points and invalid input',()=>{
  const d=make([[999.9998,0],[3,null],[NaN,8],[5,5]]);
  d.sections[3][1]=20;
  const c=canvas(280,100);
  draw(c,d,0);
  assert.ok(c.texts.some(t=>t.s.includes('K1+000.000')));
  assert.ok(!c.texts.some(t=>t.s.includes('待核')));
  assert.equal(hit(c,d,1),0);
  assert.equal(hit(c,d,3000),0);
  assert.equal(hit(c,d,NaN),null);
  validate(c);
  const flat=make([[0,-101],[2,-101],[5,-101]]);
  draw(c,flat,0);
  const y=c.g.cursor.y;
  draw(c,flat,2);
  close(y,c.g.cursor.y);
  for (const bad of [null,{},make([]),make([[null,3]]),make([[1,NaN]])]) {
    assert.equal(hit(c,bad,13),null);
    draw(c,bad,0);
    assert.equal(c.texts.length,1);
    assert.ok(c.texts[0].s.includes('暂无'));
  }
  c.clientWidth=0;
  assert.equal(hit(c,d,13),null);
  draw(c,d,0);
});

test('Synthetic project 101 sections and 202 endpoint flags',()=>{
  const samples=Array.from({length:101},(_,i)=>[i*.2,i*.02]);
  const d=make(samples,samples.flatMap(([m])=>[[m,'left',1],[m,'right',-1]]));
  const c=canvas(720,145);
  for (let i=0;i<101;i++) {
    draw(c,d,i);
    assert.equal(c.marks.length,202);
    assert.equal(hit(c,d,c.client(c.g.cursor.x)),i);
    close(c.marks[i].x,c.g.cursor.x);
    close(c.marks[i+101].x,c.g.cursor.x);
    assert.ok(c.texts.some(t=>t.s.includes((100+i/50).toFixed(3)+' m')));
  }
  validate(c);
});

test('Label spacing across small and large panels, fractional scales, tiny ranges',()=>{
  for (const w of [280,320,389,390,419,420,500,960,1500]) {
    for (const h of [100,105,126,130,175,220,300]) {
      const c=canvas(w,h);
      for (const d of [
        make([[0,.004],[.001,.005]]),
        make([[-1200.004,100],[0,-200],[323145.45,321.345]],[[0,'right']]),
        make([[-1,-105]]),
        make([[-310.123,0],[-.4,.002],[.3,.005]],[[.3,'left']])
      ]) {
        host.devicePixelRatio=w%2?1.25:2;
        draw(c,d,0);
        assert.equal(c.width,Math.round(w*host.devicePixelRatio));
        assert.equal(c.height,Math.round(h*host.devicePixelRatio));
        assert.ok(c.texts.some(t=>t.s.includes('非等比')));
        validate(c);
      }
    }
  }
});

test('Offscreen static layer is reused and refreshed on model, theme, DPR or size changes',()=>{
  host.OffscreenCanvas=canvas;
  const c=canvas(),d=make([[0,1],[500,3]]);
  draw(c,d,0);
  const color=c.texts[0].color;
  draw(c,d,1);
  assert.equal(c.images[0],c.images[1]);
  night=true;
  draw(c,d,1);
  assert.notEqual(c.texts[0].color,color);
  assert.notEqual(c.images[2],c.images[1]);
  host.devicePixelRatio=1.5;
  draw(c,d,1);
  assert.notEqual(c.images[3],c.images[2]);
  c.clientWidth=850;
  draw(c,d,0);
  assert.notEqual(c.images[4],c.images[3]);
  draw(c,make([[3,2],[4,1]]),0);
  assert.notEqual(c.images[5],c.images[4]);
});

test('Round trip positive, negative, full-width and bare chainage',()=>{
  const {chainage}=host.MineRoadReview;
  for(const n of [0,1000.123,-1938.22,.11,9.998,-.001,999999.999])
    assert.equal(chainage(host.MineView.station(n)),n);
  for(const [text,v] of [[' Ｋ１＋００１．５ ',1001.5],['k-1+002',-1002],['-0.09',-.09],['K0 + 012.1',12.1]])
    assert.equal(chainage(text),v);
  for(const text of ['','k1+1234.5','one','−K-1+002.1','Infinity','0x01','1.3e8'])
    assert.ok(Number.isNaN(chainage(text)),text);
});
test('Filter by side and sign, absolute magnitude, deterministic ties, missing values',()=>{
  const rows=[[2,'left',-3],[1,'right',4],[1,'left',3],[4,'right',null],[5,'left',0]],indices=[1,0,0,2,3];
  const ids=(side='all',sign='all',order='station')=>Array.from(host.MineRoadReview.rows(rows,indices,{side,sign,order}),r=>r.id);
  assert.deepEqual(ids(),[1,2,0,3,4]);
  assert.deepEqual(ids('all','all','magnitude'),[1,2,0,4,3]);
  assert.deepEqual(ids('left','low'),[0]);
  assert.deepEqual(ids('right','high'),[1]);
  assert.deepEqual(ids('right','unknown'),[3]);
  assert.deepEqual(ids('left','unknown'),[]);
  assert.equal(rows[0][0],2);
});
test('Review loops once per matching station, including between indices',()=>{
  const {adjacent}=host.MineRoadReview;
  const jumps=[4,6,13];
  assert.equal(adjacent([],1,1),null);
  assert.equal(adjacent(jumps,6,1),13);
  assert.equal(adjacent(jumps,13,1),4);
  assert.equal(adjacent(jumps,4,-1),13);
  assert.equal(adjacent(jumps,11,-1),6);
  assert.equal(adjacent(jumps,11,1),13);
  assert.equal(adjacent([5],5,1),5);
});


test('Station labels in both diagrams agree with decimal half-up CSV at millimetre ties',()=>{
 const {station}=host.MineView;
 for(const [value,expected] of [[.5005,'K0+000.501'],[-.5005,'−K0+000.501'],[999.9995,'K1+000.000'],
   [.000499999,'K0+000.000'],[.0005,'K0+000.001'],[-2e-8,'−K0+000.000'],[1234.5678,'K1+234.568']]){
   assert.equal(station(value),expected);
   const c=canvas();draw(c,make([[value,0],[value+1,1]]),0);assert.ok(c.texts.some(t=>t.s.includes(expected)));
 }
 assert.equal(station(null),'—');
});
test('Cross section shows verified small gaps and missing ground without extra threshold',()=>{
 const row={centreWorld:[0,0,40],design:[[-2,39],[0,40],[2,39]],ground:[[-2,39.003],[0,40]],dl:.003,dr:null,endFlags:3};
 const c=canvas();host.MineView.profile(c,row);
 assert.ok(c.texts.some(t=>t.s==='Δ 0.003'));
 assert.ok(c.texts.some(t=>t.s==='缺地面'));
 row.endFlags=0;host.MineView.profile(c,row);
 assert.ok(!c.texts.some(t=>t.s.startsWith('Δ ')||t.s==='缺地面'));
});
