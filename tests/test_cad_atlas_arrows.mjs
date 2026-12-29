import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const window={};
vm.runInNewContext(readFileSync(new URL('../skills/mining-cad/scripts/project_atlas.js',import.meta.url),'utf8'),{window});
const {vector,callout}=window.MineAtlas;
const identity=xyz=>xyz;
const tolerance=(a,b,eps=1e-8)=>assert.ok(Math.abs(a-b)<eps,a+' / '+b);
function pair(a,b,origin=[0,0,0]){
  const p=[...origin,...origin.map(x=>x+40),4,3];
  const q=p.map((x,i)=>x+(i<3?a[i]:i<6?b[i-3]:0));
  return {p,q,da:Math.hypot(...a),db:Math.hypot(...b),axis:true};
}
test('label chooses the displaced endpoint and reports true ENZ, including submillimetres',()=>{
  const a=vector(pair([0,0,0],[-.008,.845,.44],[438000,5210000,970]),identity);
  assert.equal(a.k,3);assert.equal(a.which,'终点');
  assert.deepEqual([...a.parts],['西 0.008 m','北 0.845 m','升 0.44 m']);
  tolerance(a.length,Math.hypot(.008,.845,.44));
  const b=vector(pair([.0002,-.3,-.7],[0,0,0]),identity);
  assert.equal(b.k,0);assert.equal(b.which,'起点');
  assert.deepEqual([...b.parts],['东 0.2 mm','南 0.3 m','降 0.7 m']);
  const c=vector(pair([-.5,.125,1],[-.5,.125,1]),identity);
  assert.equal(c.which,'两端');
  const d=vector(pair([1,0,0],[-1,0,0]),identity);
  assert.notEqual(d.which,'两端');
});
test('no invented motion for unchanged geometry or width-only edits',()=>{
  const a=pair([0,0,0],[0,0,0]);
  assert.equal(vector(a,identity),null);
  a.axis=false;a.q[6]=6;assert.equal(vector(a,identity),null);
});
test('view-aligned shifts are dots or crosses, never an arbitrary compass bearing',()=>{
  for(const sign of [1,-1]){
    const a=vector(pair([0,0,0],[0,0,sign]),identity);
    assert.equal(a.depth,sign);
    assert.ok(a.tip.every(Number.isFinite));
  }
});
test('glyph follows the projected 3-D vector through a full turn at 11 tilt angles',()=>{
  const a=pair([0,0,0],[-.008,.845,.44]);
  for(let i=0;i<72;i++)for(let k=-5;k<=5;k++){
    const yaw=i*Math.PI/36,lift=k*Math.PI/12;
    const co=Math.cos(yaw),si=Math.sin(yaw),cp=Math.cos(lift),sp=Math.sin(lift);
    const basis=[[co,-si,0],[si*sp,co*sp,-cp],[si*cp,co*cp,sp]];
    const apply=v=>basis.map(r=>r.reduce((s,x,i)=>s+x*v[i],0));
    const arrow=vector(a,apply);
    const [u,v,z]=apply([-.008,.845,.44]);
    const [x,y]=arrow.tip;
    if(arrow.depth)assert.equal(arrow.depth,Math.sign(z));
    else{
      assert.ok(x*u+y*v>0);
      tolerance(x*v-y*u,0);
      assert.ok(Math.hypot(x,y)<=34+1e-7);
      tolerance(arrow.joint[0],x);
    }
    tolerance(arrow.length,Math.hypot(u,v,z));
  }
});
test('callout stays inside the plot and leaves the zoom buttons clear',()=>{
  for(const width of [260,330,360,550,1000])for(const height of [132,200,310]){
    for(const x of [1,width*.5,width-1])for(const y of [1,height*.5,height-1]){
      const w=180,h=44;
      const b=callout(width,height,w,h,[x,y],[x-8,y+20],[[x+12,y+15]]);
      assert.ok(b&&b.l>=5&&b.l+w<=width-(width>330?57:42));
      assert.ok(b.t>=4&&b.t+h<=height-3);
      assert.ok(b.x>=b.l&&b.x<=b.l+w&&b.y>=b.t&&b.y<=b.t+h);
    }
  }
  assert.equal(callout(240,120,250,40,[1,1],[5,3],[]),null);
});
