'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const c=require('./core.cjs')(),meters=require('./metrics.cjs')(c);
const factory=require('./compare.cjs'),{compareSheets}=factory(c,meters);
const examples=new Map(require('../viewer/build.cjs').bundle().sheets.map(sheet=>{
  const model=c.geometry(Buffer.from(sheet.files.dxf.content,'base64'),sheet);
  return [sheet.code,{project:sheet.project,title:sheet.title,code:sheet.code,model}];
}));
const text=(layer,value,x=320,y=60)=>({layer,kind:'TEXT',value,points:[[x,y]]});
const line=(points,layer='LEVEL_AXIS',closed=false)=>({
  kind:closed||points.length!==2?'LWPOLYLINE':'LINE',layer,points,closed
});
function sheet(items){
  const model={unit:'m',scale:1,view:{cx:0,cy:0},box:[20,20,300,260],items:[
    text('TITLE','平面坐标 / m'),text('NOTES','平面基准 模拟平面 高程基准 本地高程'),
    text('PANEL_TEXT','V012  选中巷段',330,111.4),...items
  ]};
  return {project:'测试',code:'UG-01',title:'平面图',model};
}
function reframe(before){
  const after=structuredClone(before),m=after.model;
  m.view.cx+=1;m.view.cy-=1;m.scale*=1.53;
  m.view.height=m.scale*297;after.ratio=m.scale*1000;
  m.box=[0,0,420,297];
  for(const item of m.items){
    if(item.kind!=='TEXT')item.points=item.points.map(p=>{
      const xy=c.world(before.model,p);
      return xy?c.paper(m,xy):p;
    });
  }
  return after;
}
function equal(a,b,count){
  const result=compareSheets(a,b);
  assert.ok(result.ok,result.reason);
  assert.equal(result.beforeCount,count);assert.equal(result.afterCount,count);
  assert.equal(result.pairs.length,count);
  assert.deepEqual(result.beforeOnly,[]);assert.deepEqual(result.afterOnly,[]);
  return result;
}
function refused(a,b,reason){
  const r=compareSheets(a,b);
  assert.equal(r.ok,false);assert.match(r.reason,reason);
  for(const field of ['pairs','beforeOnly','afterOnly'])assert.deepEqual(r[field],[]);
}
const a=[80,90],b=[90,90],d=[90,95],e=[80,95];
test('offline factory compares all public main views across viewport changes and reversed entity order',()=>{
  const embedded=require('node:vm').runInNewContext('('+factory.toString()+')')(c,meters);
  for(const s of examples.values()){
    const t=reframe(s);
    t.model.items.reverse();
    for(const o of t.model.items){
      o.width=.1;o.color='#ffffff';
      if(o.kind==='LWPOLYLINE'||o.kind==='LINE'){
        o.points.reverse();
        if(o.closed)o.points.push(o.points.shift());
      }
    }
    const count=meters.paths(s.model).length;
    assert.ok(count>0);
    const r=equal(s,t,count);
    assert.equal(embedded.compareSheets(s,t).pairs.length,count);
    for(const [i,j] of r.pairs)assert.equal(s.model.items[i].layer,t.model.items[j].layer);
  }
});
test('same-layer multiplicity and cross-layer differences preserve original indices',()=>{
  const old=sheet([line([a,b]),line([a,b]),line([a,b]),line([a,b],'RAMP_AXIS'),line([b,d])]);
  const now=sheet([line([b,a]),line([d,b]),line([a,b]),line([b,d]),line([a,b],'FOCUS_AXIS')]);
  const r=compareSheets(old,now);
  assert.equal(r.ok,true);assert.equal(r.gridM,.000001);
  assert.deepEqual(r.pairs,[[3,3],[4,5],[7,4]]);
  assert.deepEqual(r.beforeOnly,[5,6]);assert.deepEqual(r.afterOnly,[6,7]);
  const back=compareSheets(now,old);
  assert.deepEqual(back.beforeOnly,r.afterOnly);assert.deepEqual(back.afterOnly,r.beforeOnly);
});
test('closed rings ignore rotation, reflection of traversal and repeated endpoints, not connectivity or closed bit',()=>{
  const old=sheet([line([a,b,d,e,a],'PIT_RIM',true)]);
  for(const points of [[e,d,b,a],[a,b,b,d,e],[d,e,a,b,d]])equal(old,sheet([line(points,'PIT_RIM',true)]),1);
  for(const item of [line([a,b,d,e,a],'PIT_RIM',false),line([a,d,b,e],'PIT_RIM',true)]){
    const r=compareSheets(old,sheet([item]));assert.deepEqual(r.beforeOnly,[3]);assert.deepEqual(r.afterOnly,[3]);
  }
  const x=sheet([line([a,b,d,a])]),y=sheet([line([b,d,a,b])]);
  assert.deepEqual(compareSheets(x,y).beforeOnly,[3]);
});
test('respects component grid in metres and ignores decorations, fill, symbols and clipped lines',()=>{
  const old=sheet([line([a,b])]);
  const now=sheet([text('LABEL','新文字'),line([d,e],'DIMENSION'),line([a,b],'VERTICAL'),
    {...line([a,b,d]),kind:'HATCH'},line([[0,0],d]),line([a,[90.0000004,90]])]);
  equal(old,now,1);
  now.model.items.at(-1).points[1]=[90.0000007,90];
  const r=compareSheets(old,now);assert.deepEqual(r.beforeOnly,[3]);assert.deepEqual(r.afterOnly,[8]);
  const large=structuredClone(old);
  large.model.view.cx=35000000;large.model.view.cy=3300000;
  equal(large,reframe(large),1);
  const moved=structuredClone(large);moved.model.view.cx+=5;
  assert.deepEqual(compareSheets(large,moved).beforeOnly,[3]);
});
test('reject mismatched project, drawing, coordinate evidence, unsupported paper and empty main views',()=>{
  const old=sheet([line([a,b])]);
  for(const [key,message] of [['project',/项目/],['code',/图号/],['title',/图名/]])
    refused(old,{...old,[key]:'其他'},message);
  const mutate=(f,re)=>{const x=structuredClone(old);f(x.model);refused(old,x,re);};
  mutate(m=>m.unit='mm',/米制/);
  mutate(m=>m.view.cx=NaN,/米制/);
  mutate(m=>m.items.splice(1,1),/平面基准/);
  mutate(m=>m.items[1].value='平面基准 另一原点',/基准/);
  mutate(m=>m.items[2].value='V013  另一段',/巷段/);
  mutate(m=>m.items.pop(),/缺少/);
  const paper={...old,code:'P01',model:{...old.model,box:null,unit:'mm'}};
  refused(paper,paper,/米制/);
  const plan={...sheet([line([a,b],'ALIGNMENT')]),code:'RD-01'};
  const declared=structuredClone(plan);
  refused(declared,declared,/路线名称/);
  declared.road={name:'北线'};
  equal(declared,declared,1);
  refused(declared,{...declared,road:{name:'南线'}},/路线名称/);
  plan.model.items[1].value='左侧平面图保留源文件东、北坐标。';
  refused(plan,plan,/坐标基准/);
});
function annotated(s,...notes){
  const t=structuredClone(s);
  t.model.items.push(...notes.map(v=>text('NOTES',v)));
  return t;
}
test('read origin suffixes separately from general teaching notes on the same line',()=>{
  const op=examples.get('OP-01');
  const withTail=tail=>{
    const t=structuredClone(op);
    const row=t.model.items.find(i=>i.layer==='NOTES'&&i.value.startsWith('使用教学模型'));
    row.value=row.value.split('。')[0]+'。'+tail;
    return t;
  };
  const left=withTail('原点 A。坡顶说明一。');
  const right=withTail('坡顶说明二。原点：A。');
  equal(left,right,meters.paths(op.model).length);
  refused(left,withTail('原点 B。'),/原点/);
  refused(op,left,/原点/);
  refused(left,annotated(left,'坐标原点：B'),/原点.*冲突/);
  const prose=withTail('原点附近可放大查看。请核对坐标系。轴线方向不表示通风方向。基准点符号另见图例。');
  equal(op,prose,meters.paths(op.model).length);
  refused(op,annotated(op,'使用教学模型局部北、东坐标，以米为单位。'),/坐标.*冲突/);
});
test('explicit additional reference fields must agree even for a local section',()=>{
  const s=examples.get('UG-03');
  for(const [first,second,expected] of [
    ['平面基准 A','平面基准 B',/平面基准/],
    ['高程基准：甲','高程基准：乙',/高程基准/],
    ['坐标系=ABC','坐标系统=XYZ',/坐标系/],
    ['断面原点：1,2,3','断面原点：1,2,4',/原点/],
    ['X轴向东，Y轴向北','X轴向东，Y轴向南',/Y轴/],
    ['U 轴方向：正东','U轴正向：正西',/U轴/],
    ['坐标轴方向：东北','坐标轴方向：西北',/方向/]
  ]){
    const a=annotated(s,first),b=annotated(s,second);
    refused(a,b,expected);refused(b,a,expected);refused(a,s,/缺少声明/);
    equal(a,reframe(a),1);
  }
  const a=annotated(s,'平面基准 甲 高程基准 乙。原点 A');
  equal(a,annotated(s,'原点 A','高程基准：乙；平面基准：甲'),1);
  refused(a,annotated(s,'平面基准 甲 高程基准 丙。原点 A'),/高程基准/);
  refused(s,annotated(s,'方向向量 / 北、东、高程'),/方向向量.*冲突/);
  const mm=annotated(s,'模型单位：mm');
  refused(mm,mm,/米制/);
  const wrongTitle=structuredClone(s);
  wrongTitle.model.items.push(text('TITLE','平面坐标 / m'));
  refused(s,wrongTitle,/图签/);
});
test('unknown or contradictory declarations on both copies cannot establish a reference',()=>{
  const plan=sheet([line([a,b])]);
  for(const v of ['原点 未知','坐标原点 N/A','轴向约定：未定义','坐标系待定',
    '原点：','高程基准 未注明','平面基准 另一基准','原点 A，原点 B','基准：未知','X轴向东，X 轴方向向西']){
    const bad=annotated(plan,v);
    refused(bad,bad,/未明确声明|冲突/);
  }
  const t=structuredClone(plan);
  t.model.items[1].value+=' 原点 A';
  refused(plan,t,/原点/);
  t.model.items[1].value='平面基准 模拟平面 高程基准 其他高程';
  refused(plan,t,/高程基准/);
});
test('a local section needs its own airway identity, zero and directed unit vectors',()=>{
  const old=examples.get('UG-03');
  function change(f,re){
    const t=structuredClone(old);f(t.model.items);refused(old,t,re);
  }
  change(items=>items.find(t=>t.layer==='PANEL_TEXT'&&/^V\d+ /.test(t.value)).value='V912  断面轮廓',/巷段/);
  change(items=>items.find(t=>t.layer==='SECTION_ORIGIN').points[0][0]+=1,/原点/);
  change(items=>{
    const i=items.find(t=>t.layer==='NOTES'&&t.value==='U');
    items.find(t=>t.layer==='NOTES'&&t.points[0][1]===i.points[0][1]&&t!==i).value='0 -1 0';
  },/轴方向/);
});
test('road cross sections need equal station, signed offsets, centre coordinates and zero',()=>{
  const x=sheet([line([a,b],'DESIGN_LINE')]);
  x.code='RD-02-0031';x.title='K2+310.000 道路横断面图';
  x.road={name:'北线',station:2310,index:30,east:4999.5,north:351.8};
  const field=(key,value,y)=>[text('TABLE_TEXT',key,310,y),text('TABLE_TEXT',value,370,y)];
  x.model.items=[
    text('TITLE','偏距、高程 / m'),text('NOTES','左侧偏距为负，右侧为正。'),
    ...field('桩号','K2+310.000',100),...field('东坐标 / m','4999.5',108),...field('北坐标 / m','351.8',116),
    {kind:'CIRCLE',layer:'CENTER',points:[[210,130]]},line([a,b],'DESIGN_LINE')
  ];
  const t=reframe(x);t.model.items.reverse();equal(x,t,1);
  refused(x,{...t,title:'K2+311.000 道路横断面图'},/桩号/);
  for(const [i,value,re] of [[3,'K2+311.000',/桩号/],[5,'4998.5',/中桩/],[1,'偏距方向未标明',/左右/]]){
    const v=structuredClone(x);v.model.items[i].value=value;refused(x,v,re);
  }
  const plain={...x,code:'RD-02'};equal(plain,plain,1);
  refused(plain,{...plain,road:null},/完整清单/);
  refused(x,{...t,road:{...x.road,station:2310.0002}},/原始桩号/);
  refused(x,{...t,road:{...x.road,name:'南线'}},/路线名称/);
  refused(plain,{...plain,road:{...plain.road,index:31}},/序号/);
  refused(plain,{...plain,road:{...plain.road,north:351.8001}},/原始中桩/);
  refused(x,annotated(x,'左侧偏距为正，右侧为负。'),/偏距.*冲突/);
  refused(annotated(x,'高程基准 甲'),annotated(x,'高程基准 乙'),/高程基准/);
});
test('linear-time cyclic matching with repeated minima and large duplicate queues, bounded workloads',()=>{
  const ring=Array.from({length:20000},(_,i)=>i%2?a:b);ring[8000]=d;
  const shifted=ring.slice(31).concat(ring.slice(0,31)).reverse();
  equal(sheet([line(ring,'PIT_RIM',true)]),sheet([line(shifted,'PIT_RIM',true)]),1);
  const repeated=sheet(Array(10000).fill(line([a,b])));
  equal(repeated,repeated,10000);
  const huge=sheet([line(Array(250001).fill(a))]);
  refused(huge,huge,/顶点/);
  const tooMany=sheet(Array(65001).fill(line([a,b])));
  refused(tooMany,tooMany,/图元/);
});
