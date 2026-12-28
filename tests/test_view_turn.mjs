import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const source=readFileSync(new URL('../skills/mining-cad/scripts/desk_view.js',import.meta.url),'utf8');

function harness(yaw,pitch){
  const window={},events={};
  const field={addEventListener(){},blur(){},select(){}};
  const root={
    querySelector:q=>q==='input'?field:{classList:{toggle(){}}},
    addEventListener:(k,f)=>events[k]=f
  };
  const bar={style:{},dataset:{},setAttribute(){},attachShadow:()=>root};
  vm.runInNewContext(source,{window,document:{createElement:()=>bar}});
  const {View,mountTurn}=window.MineView;
  const v=Object.assign(Object.create(View.prototype),{
    model:{},yaw,pitch,roll:0,fitted:false,s:4,centre:[5,6,7],w:200,h:100,draw(){}
  });
  v.axes();
  v.turn=mountTurn({append(){}},'main',()=>v.roll,value=>v.setRoll(value));
  const click=(turn,shiftKey=false)=>events.click({
    stopPropagation(){},shiftKey,target:{closest:()=>({dataset:{turn}})}
  });
  const enter=value=>{
    field.valueAsNumber=value;
    events.keydown({target:field,key:'Enter',stopPropagation(){},preventDefault(){}});
  };
  return {v,click,enter};
}

for(const [mode,yaw,pitch] of [
  ['top',-Math.PI/2,Math.PI/2],['side',-Math.PI/2,0],['east',0,0],['iso',-.47,.72]
]){
  test(mode+' rotates clockwise in the image plane and returns after four steps',()=>{
    const {v,click}=harness(yaw,pitch);
    const point=[12,18,9],eye=v.eye.slice(),[x,y,z]=v.at(point);
    click('right');
    const [u,w,depth]=v.at(point);
    assert.equal(v.roll,90);
    assert.ok(Math.abs(u-100+(y-50))<1e-8);
    assert.ok(Math.abs(w-50-(x-100))<1e-8);
    assert.equal(depth,z);
    for(const expected of [180,-90,0]){
      click('right');
      assert.equal(v.roll,expected);
      assert.deepEqual(v.eye,eye);
    }
    assert.deepEqual([...v.at(point)],[x,y,z]);
    assert.equal(v.s,4);
  });
}

test('counterclockwise, fine steps, typed angle, invalid input and reset',()=>{
  const {v,click,enter}=harness(-.47,.72);
  click('left');
  assert.equal(v.roll,-90);
  click('right',true);
  assert.equal(v.roll,-89);
  enter(392.5);
  assert.equal(v.roll,32.5);
  enter(NaN);
  assert.equal(v.roll,32.5);
  click('zero');
  assert.equal(v.roll,0);
});
