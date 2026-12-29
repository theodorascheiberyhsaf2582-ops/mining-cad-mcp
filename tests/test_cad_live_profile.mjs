import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const window={};
vm.runInNewContext(readFileSync(new URL('../skills/mining-cad/scripts/desk_live_profile.js',import.meta.url),'utf8'),{window});
const {metrics,diagram}=window.MineLiveProfile;
const values=[4,3,.013,36900000,2200000,100,36900003,2200004,88];

test('the grade is the signed design rise over horizontal distance',()=>{
  const m=metrics(values);
  assert.equal(m.grade,-240);
  assert.equal(m.dz,-12);
  assert.equal(m.area,12);
  assert.equal(m.length,13);
  assert.equal(metrics([...values.slice(0,6),...values.slice(3,5),120]).grade,null);
  assert.equal(metrics([...values.slice(0,8),100]).grade,0);
});
test('cross sections share one drawing scale and the same reference axis',()=>{
  const a=metrics(values),b={...a,w:7,h:4.25};
  for(const mode of ['centre','floor_centre']){
    const r=diagram(a,b,mode);
    assert.equal(r.changed,true);
    for(const [rect,m] of [[r.next,b],[r.base,a]]){
      const [x,y,w,h]=rect;
      assert.equal(x+w/2,58);
      assert.equal(y+(mode==='centre'?h/2:h),r.axis);
      assert.ok(Math.abs(w/h-m.w/m.h)<1e-10);
      assert.ok(x>0&&y>0&&x+w<=116&&y+h<=100);
    }
    assert.equal(diagram(a,a,mode).changed,false);
  }
  assert.equal(diagram(a,b,null),null);
});
test('empty, nonphysical and nonfinite fields do not leave an old diagram',()=>{
  assert.equal(metrics(values.slice(1)),null);
  assert.equal(metrics([...values.slice(0,6),...values.slice(3,6)]),null);
  for(const x of [null,0,-1,true,NaN,Infinity,'4',1e308]){
    assert.equal(metrics([x,...values.slice(1)]),null);
  }
  const fake=new Map(),$=name=>{
    if(!fake.has(name))fake.set(name,{dataset:{},setAttribute(k,v){this[k]=v;}});
    return fake.get(name);
  };
  const paint=(v,o={})=>window.MineLiveProfile.paint($,values,v,'floor_centre',o);
  paint(values);
  assert.equal($('rtCross').dataset.chart,'true');
  assert.match($('rtCrossAnchor').textContent,/底板/);
  paint([0,...values.slice(1)]);
  assert.equal($('rtCross').dataset.chart,'false');
  assert.equal($('rtCrossSlope').textContent,'');
  paint(values,{stale:true});
  assert.equal($('rtCross').dataset.chart,'false');
  assert.match($('rtCrossTitle').textContent,/基准/);
});
