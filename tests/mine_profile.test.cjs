'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const installed=path.join(__dirname,'../skills/mining-cad/scripts/mine_profile.js');
const filename=fs.existsSync(installed)?installed:path.join(__dirname,'mine_profile.js');
const context={window:{}};
vm.runInNewContext(fs.readFileSync(filename,'utf8'),context,{filename});
const {render}=context.window.MineProfile;
const scene=(floor=false)=>({
  shape:'rectangle',width_m:4,height_m:3,mesh_area_m2:12,
  section_xy_mm:floor?[[-2000,0],[2000,0],[2000,3000],[-2000,3000]]:
    [[-2000,-1500],[2000,-1500],[2000,1500],[-2000,1500]]
});
const edit={editable:true};
function polygon(html,key='shape'){
  const item=html.match(new RegExp('<polygon class="mp-'+key+'" points="([^"]+)"'));
  assert.ok(item,'Missing polygon '+key);
  return item[1].split(' ').map(s=>s.split(',').map(Number));
}
const origin=s=>s.match(/class="mp-origin" cx="([^"]+)" cy="([^"]+)"/).slice(1).map(Number);
const close=(x,y)=>assert.ok(Math.abs(x-y)<=.00025,x+' vs '+y);
function fit(points,coords,k,o){
  assert.equal(points.length,coords.length);
  points.forEach(([x,y],i)=>{
    close(x,o[0]+coords[i][0]*k);
    close(y,o[1]-coords[i][1]*k);
    assert.ok(x>=0&&x<=246&&y>=0&&y<=146);
  });
}
function dim(html,key){
  const s=html.split('class="mp-dim-'+key+'"')[1];
  return s.match(/<line class="mp-dim" x1="([^"]+)" y1="([^"]+)" x2="([^"]+)" y2="([^"]+)"/).slice(1).map(Number);
}
test('U,V millimetres, equal scales, transverse axes and rectangle area',()=>{
  const source=scene(),copy=structuredClone(source);
  const html=render(source,edit);
  assert.match(html,/法向断面/);
  assert.match(html,/12\.000 m²/);
  assert.match(html,/4\.000 m/);
  assert.match(html,/3\.000 m/);
  assert.match(html,/data-profile-field="width_m"/);
  assert.match(html,/data-profile-field="height_m"/);
  assert.doesNotMatch(html,/mp-saved/);
  const points=polygon(html);
  fit(points,[[-2,-1.5],[2,-1.5],[2,1.5],[-2,1.5]],92/3,[111,60]);
  assert.deepEqual(origin(html),[111,60]);
  assert.deepEqual(source,copy);
});
test('centre axis scales symmetrically, old and new share one transform and correct dimensions',()=>{
  const html=render(scene(),{...edit,width:6,height:2});
  const k=92/3,o=origin(html);
  fit(polygon(html),[[-3,-1],[3,-1],[3,1],[-3,1]],k,o);
  fit(polygon(html,'saved'),[[-2,-1.5],[2,-1.5],[2,1.5],[-2,1.5]],k,o);
  const [left,y,right,y2]=dim(html,'u'),[x,top,x2,bottom]=dim(html,'v');
  close(right-left,6*k);close(y,y2);close(x,x2);close(bottom-top,2*k);
  assert.ok(y>106&&x>111+3*k);
  assert.match(html,/\+2\.000 m/);assert.match(html,/−1\.000 m/);
  assert.match(html,/12\.000 m²/);assert.match(html,/本版轮廓/);
});
test('floor-centred profile extends upward, never below the original invert',()=>{
  const row=scene(true);
  row.section_xy_mm.reverse();row.section_xy_mm.push(row.section_xy_mm[0]);
  const html=render(row,{...edit,height:5}),k=92/5,o=origin(html);
  close(o[1],106);
  fit(polygon(html),[[-2,0],[2,0],[2,5],[-2,5]],k,o);
  fit(polygon(html,'saved'),[[-2,3],[2,3],[2,0],[-2,0]],k,o);
  assert.match(html,/20\.000 m²/);assert.match(html,/\+8\.000 m²/);
  assert.equal(row.section_xy_mm.length,5);
});
test('decimal edits preserve area across both anchor conventions without spurious deltas',()=>{
  for(const floor of [false,true])for(let i=1;i<180;i++){
    const width=i/10,height=(i+2)/20,w=width*500,h=height*500;
    const lo=floor?0:-h,hi=floor?2*h:h;
    const row={shape:'rectangle',width_m:width,height_m:height,section_xy_mm:[[-w,lo],[w,lo],[w,hi],[-w,hi]]};
    const a=width*4/5,b=height*5/4,html=render(row,{...edit,width:a,height:b});
    assert.doesNotMatch(html,/<span class="mp-delta">[^<]+ m²/);
    const low=floor?0:-b/2,high=floor?b:b/2;
    fit(polygon(html),[[-a/2,low],[a/2,low],[a/2,high],[-a/2,high]],
      Math.min(193/width,92/b),origin(html));
  }
});
test('narrowing keeps the old outer extents and reports the new dimensions',()=>{
  const html=render(scene(),{...edit,width:2,height:1});
  const k=92/3,o=origin(html);
  fit(polygon(html),[[-1,-.5],[1,-.5],[1,.5],[-1,.5]],k,o);
  assert.match(html,/2\.000 m²/);assert.match(html,/−10\.000 m²/);
  close(dim(html,'u')[2]-dim(html,'u')[0],2*k);
  close(dim(html,'v')[3]-dim(html,'v')[1],k);
});
test('no preview on invalid input or while holding the original; label values remain original',()=>{
  const old=polygon(render(scene()));
  for(const opts of [{invalid:true,width:8},{width:NaN},{height:Infinity},{width:0},{height:-1},
    {width:null},{height:'6'},{width:1e10},{width:1e-7,height:1e-7}]){
    const html=render(scene(),{...edit,...opts});
    assert.deepEqual(polygon(html),old);
    assert.match(html,/请核对宽高/);assert.match(html,/12\.000 m²/);
    assert.doesNotMatch(html,/mp-saved|NaN|Infinity/);
  }
  const held=render(scene(),{...edit,held:true,width:9,height:12});
  assert.deepEqual(polygon(held),old);assert.match(held,/本版原值/);
  assert.doesNotMatch(held,/mp-saved|输入预览/);
  assert.doesNotMatch(render(scene(),{...edit,width:4,height:3}),/mp-saved/);
});
test('actual nonrectangular contour and area take precedence over equivalent ventilation dimensions',()=>{
  const row={shape:'polygon',equivalent:true,width_m:9,height_m:8,mesh_area_m2:72,
    section_xy_mm:[[0,0],[4000,0],[4000,1000],[2000,1000],[2000,3000],[0,3000]]};
  for(const equivalent of [true,false]){
    const html=render({...row,equivalent},{...edit,width:12});
    // A 4 × 1 base and 2 × 2 upper block.
    assert.match(html,/8\.000 m²/);assert.match(html,/4\.000 m/);assert.match(html,/3\.000 m/);
    assert.doesNotMatch(html,/72\.000|<button|mp-saved/);
    assert.equal(polygon(html).length,6);
    if(equivalent)assert.match(html,/等效通风/);
  }
});
test('unknown axes, inconsistent stored sizes, equivalent and read-only rectangles cannot be resized',()=>{
  const row=scene(),offset=row.section_xy_mm.map(([x,y])=>[x+1e10,y+2e10]);
  for(const change of [{section_xy_mm:offset},{width_m:5},{shape:'sealed'},{equivalent:true}]){
    const html=render({...row,...change},{...edit,width:7,height:8});
    assert.doesNotMatch(html,/<button|mp-saved/);
    assert.match(html,/12\.000 m²/);
    if(change.section_xy_mm)assert.doesNotMatch(html,/mp-origin/);
  }
  assert.doesNotMatch(render(row,{width:7}),/<button|mp-saved/);
  assert.doesNotMatch(render({...row,role:'external'},edit),/<svg|m²|<button/);
});
test('missing or non-simple paths never produce a measured area or guessed geometry',()=>{
  for(const points of [null,[],[[0,0],[1,1]],[[0,0],[2,0],[0,1],[2,2]],
    [[0,0],[4,0],[2,0],[2,3]],[[0,0],[4,0],[2,2],[4,3],[2,2],[0,3]],
    [[0,0],[2,2],[0,3],[1,0]],[[0,0],[3,0],[2,2],[1,0],[0,2]],
    [[0,0],[1,0],[2,0]],[[0,0],[1,Infinity],[2,2]],Array(1025).fill([1,1])]){
    const html=render({...scene(),section_xy_mm:points},edit);
    assert.doesNotMatch(html,/<svg|<button|m²/);
  }
});
test('extreme ratios do not distort or obscure geometry; no interpolation of arbitrary text or IDs',()=>{
  const html=render(scene(),{...edit,width:1e5,large:true});
  assert.match(html,/mp-large/);assert.match(html,/比例过于悬殊/);
  assert.doesNotMatch(html,/<svg|Infinity|NaN/);
  const bad='"><script>alert(0)</script>';
  const renderings=[render({...scene(),profile:bad,route:bad},edit),render(scene(),{...edit,width:bad})];
  for(const s of renderings)assert.doesNotMatch(s,/<script|\sid=|\sstyle=|\son[a-z]+=|href=|url\(|<foreignObject/i);
});
