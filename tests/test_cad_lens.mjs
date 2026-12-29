import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

const window={};
vm.runInNewContext(readFileSync(new URL('../skills/mining-cad/scripts/desk_lens.js',import.meta.url),'utf8'),{window});
const {radius,place,allow,caption,capture,matches}=window.MineLens;

test('X respects composition, keyboard shortcuts, dialogs and editable elements',()=>{
  const key={key:'X',composedPath:()=>[{},{}]};
  assert.ok(allow(key));assert.ok(allow({...key,key:'x'}));
  for(const param of ['metaKey','ctrlKey','altKey','repeat','isComposing','defaultPrevented'])
    assert.equal(allow({...key,[param]:true}),false);
  assert.equal(allow({...key,key:'y'}),false);
  for(const hit of ['input','select','textarea','dialog[open]','[role="textbox"]']){
    assert.equal(allow({...key,composedPath:()=>[{}, {matches:s=>s.split(',').includes(hit)},{}]}),false);
  }
  assert.equal(allow({...key,composedPath:()=>[{isContentEditable:true}]}),false);
});

test('ring range and label position in narrow and wide workspaces',()=>{
  for(const [w,h] of [[262,160],[514,310],[1200,770]]){
    const large=radius(w,h,1e5),small=radius(w,h,-Infinity);
    assert.ok(large<=w*.45&&large<=h*.45&&large>small&&small>0);
    for(const x of [0,1,w*.5,w-1])for(const y of [0,h*.5,h-1]){
      const tw=Math.min(265,w-10),th=28;
      const p=place(w,h,x,y,large,tw,th,[]);
      assert.ok(p&&p.left>=4&&p.left+tw<=w-4&&p.top>=4&&p.top+th<=h-4);
      assert.ok(x<p.left||y<p.top||x>p.left+tw||y>p.top+th);
    }
  }
  const a=place(740,610,370,305,110,160,26,[[0,0,740,205]]);
  assert.equal(a.cost<1,true);
  assert.ok(a.top>=205);
});

function fixture(fail){
  const first={visible:true},second={visible:false},tunnel={visible:true},vis=()=>[first.visible,second.visible,tunnel.visible];
  const calls=[];
  const scene={w:900,h:630,scene:{},camera:{},layerObjects:{geology:[first,second],mine:[tunnel]},
    gpu:{render(){calls.push(vis());if(fail==='render'&&calls.length===1)throw new Error('gpu');}},
    ink(g,mask){assert.ok(mask.has('geology'));assert.deepEqual(vis(),[true,false,true]);if(fail==='ink')throw new Error('ink');}};
  const ctx={fillRect(){},drawImage(){assert.deepEqual(vis(),[false,false,true]);if(fail==='copy')throw new Error('copy');}};
  return {calls,scene,ctx,vis};
}
test('GPU capture excludes geology for a single pass and restores even invisible objects exactly',()=>{
  for(const fail of [null,'render','copy','ink']){
    const {calls,scene,ctx,vis}=fixture(fail);
    const run=()=>capture(scene,new Set(['geology','absent']),ctx);
    if(fail)assert.throws(run);else run();
    assert.deepEqual(calls,[[false,false,true],[true,false,true]]);
    assert.deepEqual(vis(),[true,false,true]);
  }
});
test('Canvas and lost-context capture take the same mask without touching layer state',()=>{
  const mask=new Set(['geology']);
  for(const lost of [true,false]){
    const {calls,scene,ctx,vis}=fixture();
    scene.lost=lost;if(!lost)scene.gpu=null;
    let n=0;
    scene.fallback=(g,v)=>{assert.equal(g,ctx);assert.equal(v,mask);n++;};
    capture(scene,mask,ctx);
    assert.equal(n,1);assert.deepEqual(calls,[]);
    assert.deepEqual(vis(),[true,false,true]);
  }
});
test('picking stays on roadway objects and a label uses the original elevation range',()=>{
  const mask=new Set(['geology']),segment={displayName:'V042',roadway:true,world:{lo:[0,0,-8.25],hi:[0,0,-7.125]}};
  const scene={hits(x,y,m){assert.equal(m,mask);return [{roadway:false},segment,{roadway:false}];}};
  assert.deepEqual(matches(scene,mask,28,32),[segment]);
  assert.equal(caption(segment,true),'已选 V042');
  assert.match(caption(segment,false),/指向.*V042.*-8\.25.*-7\.13 m/);
  const next={...segment,displayName:'V097 · 主斜井'};
  assert.equal(caption(next,false,segment),'指向 V097 · 已选 V042');
  assert.equal(caption(next,false,null,true),'指向 V097');
  assert.match(caption(null,false,segment,true),/已选 V042/);
  assert.doesNotMatch(caption(segment,false),/已选/);
  assert.match(caption(null,false),/透视/);
});
