'use strict'

const {test}=require('node:test')
const assert=require('node:assert/strict')
const {createHash}=require('node:crypto')
const {spawnSync}=require('node:child_process')
const path=require('node:path')
const guide=require('./basis.json')
const app=require('./model.cjs')(guide)
const {blank,summary,change,decode,inspect}=app
const make=require('./build.cjs')
const demo=require('./example.cjs')
const at='2027-01-01'
const parse=s=>decode(JSON.stringify(s))
const ug=()=>({...blank(),active:'underground'})

test('目录、标注和专项分别计数，分组引用限定到本条',()=>{
  assert.deepEqual(['open','underground','marking','vent'].map(k=>guide.groups[k].length),[9,10,6,5])
  const ids=new Set()
  for(const [key,groups] of Object.entries(guide.groups)) {
    for(const g of groups) {
      assert(!ids.has(g.id))
      ids.add(g.id)
      assert.deepEqual(g.refs,key==='open'?['OP']:key==='vent'?['VA']:g.id==='U04'?['UG','FV','VA']:['UG'])
      for(const ref of g.refs) assert.ok(guide.sources[ref])
      for(const p of g.parts||[]) {
        assert(!ids.has(p.id));ids.add(p.id)
      }
    }
  }
  assert.equal(ids.size,40)
  assert.equal(guide.sources.OP.clause,'4.1.9')
  assert.equal(guide.sources.UG.clause,'4.1.10')
  assert.equal(guide.sources.FV.clause,'6.6.2.1')
  assert.equal(guide.sources.VA.clause,'7.4')
  assert.equal(guide.sources.VS.clause,'1')
})

test('露天只有明确选择地下井巷作业才显示专项，不套地下更新周期',()=>{
  const s=blank()
  for(const [tunnel,rows] of [['unknown',9],['yes',10],['no',9]]) {
    change(s,'O01','tunnel',tunnel)
    const b=summary(s,at)
    assert.equal(b.counts.groups,9)
    assert.equal(b.counts.markings,0)
    assert.equal(b.items.length,rows)
    assert.equal(b.ventilation?.parent||null,rows===10?'S01':null)
    assert.equal('FV' in b.sources,false)
    assert.equal(b.cadenceMonths,null)
    assert.equal(b.stage,null)
    assert(!b.timing.includes('个月'))
    assert.equal(b.outstanding.length,tunnel==='no'?1:2)
  }
})

test('地下十组均保留。阶段待核不代填。切换时撤回周期和组复核',()=>{
  const s=ug()
  for(const [stage,cadence] of [['unknown',null],['build',1],['production',3]]) {
    change(s,'U02','stage',stage)
    const b=summary(s,at)
    assert.equal(b.counts.groups,10)
    assert.equal(b.items.length,16)
    assert.equal(b.cadenceMonths,cadence)
    assert.equal(b.ventilation.parent,'U04')
    assert.equal(b.filing,'pending')
    assert.equal(b.items.slice(0,10).every(item=>item.toVerify.includes('核实建设阶段')),stage==='unknown')
    assert(b.items.slice(0,10).every(item=>item.logged.history==='unverified'&&!item.reviewLogged))
    s.underground.filing='checked'
    for (const row of Object.values(s.underground.sheets)) {row.history=true;row.reviewed=true}
  }
})

test('分项组合穷举，不能因收到一份资料而认定收齐',()=>{
  for(const [mine,id] of [['open','O03'],['open','O06'],['underground','U01'],['underground','U06']]) {
    const s={...blank(),active:mine}, parts=app.partsFor(id)
    const keys=Object.keys(app.labels.receipt)
    assert.equal(parts.length,mine==='open'?2:3)
    for(let n=0;n<keys.length**parts.length;n++) {
      const values=parts.map((_,i)=>keys[Math.floor(n/(keys.length**i))%keys.length])
      parts.forEach((part,i)=>change(s,id,part.id,values[i]))
      const r=summary(parse(s),at).items.find(item=>item.id===id)
      assert.equal(r.status==='collected',values.every(v=>v==='collected'))
      assert.equal(r.status==='missing',values.every(v=>v==='missing'))
      assert.equal(r.status==='pending',values.includes('pending')&&!values.includes('partial')&&!values.includes('missing'))
      assert.deepEqual(r.components.map(p=>p.status),values)
      assert.equal(r.reviewRecordComplete,false)
    }
  }
})

test('虚构示例分开统计缺图、不全、已收、标注、复核及填报',()=>{
  const b=summary(demo(),at)
  assert.deepEqual(b.counts,{groups:10,collected:1,reviewed:0,missing:1,partial:2,unexamined:6,markings:6,markingsReviewed:1})
  assert.equal(b.items[5].components[1].name,'供水系统')
  assert.equal(b.items[5].components[1].status,'missing')
  assert.equal(b.ventilation.checks[1].status,'issue')
  assert.equal(b.ventilation.whole,false)
  assert.equal(b.filing,'pending')
  assert.deepEqual(b.items[3].refs,['UG','FV','VA'])
  assert(!b.items.some(i=>Object.hasOwn(i,'ready')))
})

function recorded() {
  const s=demo(), u=s.underground
  Object.assign(u.sheets.U04,{receipt:'collected',range:true,matches:true,paper:true,signed:true,history:true,reviewed:true})
  u.ventilation.whole=true
  for(const g of guide.groups.vent) u.ventilation.items[g.id]='checked'
  u.filing='checked'
  return s
}

test('通风图复核需全矿范围、五项标注、纸质记录和本组核对',()=>{
  const s=recorded()
  assert.equal(summary(s,at).counts.reviewed,1)
  for(const key of ['whole','V01','V02','V03','V04','V05','receipt','ref','updated','range','matches','history','paper','signed','reviewed']){
    const sample=recorded()
    const val=key.startsWith('V')?'issue':key==='receipt'?'partial':['ref','updated'].includes(key)?'':false
    change(sample,'U04',key,val)
    assert.equal(summary(sample,at).counts.reviewed,0,key)
    assert.equal(inspect(sample,'U04',at).reviewLogged,false,key)
  }
  for(const [key,val] of [['receipt','missing'],['ref','新索引'],['updated','2026-11-06']]){
    const sample=recorded()
    change(sample,'U04',key,val)
    assert.equal(sample.underground.filing,'pending')
    assert.equal(sample.underground.ventilation.whole,false)
    assert.equal(sample.underground.marks.M01.status,'pending')
    assert(Object.values(sample.underground.ventilation.items).every(v=>v==='pending'))
  }
})

test('仅勾选、缺日期、缺依据或未来日期均不算记录齐全',()=>{
  const s=demo(), u=s.underground
  u.marks.M01.evidence='  '
  u.sheets.U04.reviewed=true
  assert.equal(summary(s,at).counts.reviewed,0)
  assert.equal(summary(s,at).counts.markingsReviewed,0)
  const r=recorded()
  r.underground.sheets.U04.updated='2027-01-02'
  assert(inspect(r,'U04',at).gaps.includes('future'))
  assert.equal(summary(r,at).counts.reviewed,0)
})

test('缺图清单只采信明确的登记，未勾选不代表实物缺失',()=>{
  const b=summary(demo(),at)
  assert.deepEqual(b.reportedMissing.map(i=>i.id),['U02','U06P2'])
  assert.equal(b.items[5].logged.signed,'unverified')
  assert.equal(b.items[5].recordScope,'组级')
  assert.equal(b.items[3].logged.updated,'entered')
  assert.equal(b.items[3].logged.ref,'entered')
  assert.equal(b.items[5].components[2].logged,undefined)
  assert.deepEqual(summary(blank(),at).reportedMissing,[])
  const x=recorded()
  assert.equal(summary(x,at).items[3].logged.signed,'checked')
  assert.equal(summary(x,at).items[3].reviewRecordComplete,true)
})

test('摘要不能带出任何手填文本、更新日期或非当前清单',()=>{
  for(const active of ['open','underground']) {
    const s=demo()
    s.active=active
    for(const k of ['open','underground']) for(const r of Object.values(s[k].sheets)) {
      r.ref='PRIVATE_"test": "语义" <img src=x> 👷'; r.updated='2024-02-29'
    }
    for(const m of Object.values(s.underground.marks)) m.evidence='PRIVATE_marking'
    s.open.special.ref='PRIVATE_special'
    s.open.special.updated='2024-02-29'
    assert.deepEqual(parse(s),s)
    const b=summary(s,at)
    const j=JSON.stringify(b)
    assert(!/PRIVATE|2024-02-29|2026-11-05|img src|虚构巷道标注|语义/.test(j))
    assert(!j.includes(active==='open'?'U04':'O03'))
    assert(!j.includes('S01'))
    assert(!j.includes('://localhost'))
    assert.throws(()=>parse(b))
    assert.deepEqual(Object.keys(JSON.parse(j).sources).sort(),Object.keys(b.sources).sort())
  }
})

test('拒绝不完整、异版、冗余、越界、非法日期等输入',()=>{
  const j=JSON.stringify(blank())
  assert.deepEqual(decode('\uFEFF'+j),blank())
  for(const bad of ['',null,'[]','true','0','{',j.replace('"open"', '"other"'),
    '{"active":"open",'+j.slice(1),'{"acti\\u0076e":"open",'+j.slice(1),
    '{"__proto__":{},'+j.slice(1),j+' '.repeat(65536)]) assert.throws(()=>decode(bad))
  for(const alter of [
    s=>s.schema='invalid',s=>s.basis='old',s=>s.underground.stage='open',
    s=>s.open.sheets.O01.extra=42,s=>s.open.special.items.V01='invalid',
    s=>delete s.underground.marks.M04,s=>s.open.sheets.O01.paper=true,
    s=>s.open.sheets.O01.range='false',s=>s.underground.ventilation.items.V04='__proto__',
    s=>s.underground.sheets.U06.parts.U06P2='checked',s=>s.underground.sheets.U06.receipt='collected',
    s=>s.open.sheets.O01.ref='明\n暗',s=>s.open.sheets.O01.ref='X'.repeat(97),
    s=>s.underground.marks.M01.evidence='\u202ebad',s=>s.open.sheets.O01.ref='\ud800',
    s=>s.open.sheets.O01.updated='2026-02-29',s=>s.open.sheets.O01.updated='2026-13-30',
    s=>s.open.sheets.O01.updated='2024-02-29T00:00:00Z'
  ]) {
    const s=blank();alter(s);assert.throws(()=>parse(s))
  }
  assert.throws(()=>summary(blank(),'2024-02-30'))
  assert.equal({}.polluted,undefined)
})

test('离线页面嵌入同一依据及限定的脚本样式摘要',()=>{
  const html=make()
  assert.equal(html,make())
  assert(html.includes(JSON.stringify(guide)))
  for(const tag of ['script','style']) {
    const block=html.split('<'+tag+'>')[1].split('</'+tag+'>')[0]
    const hash=createHash('sha256').update(block).digest('base64')
    assert(html.includes(tag+"-src 'sha256-"+hash+"'"))
  }
  assert(html.includes("connect-src 'none'"))
  assert(!/innerHTML|localStorage|sessionStorage|XMLHttpRequest|WebSocket|fetch\(/.test(html))
  assert.equal((html.match(/<script>/g)||[]).length,1)
  assert.equal((html.match(/<style>/g)||[]).length,1)
})

test('标准输入输出与浏览器共用核对逻辑，非法输入不回显内容',()=>{
  const run=(arg,input='',script='inspect.cjs')=>spawnSync(process.execPath,[path.join(__dirname,script),arg],{input,encoding:'utf8'})
  const blankFile=run('--blank')
  assert.equal(blankFile.status,0)
  assert.deepEqual(decode(blankFile.stdout),blank())
  const sample=run('--form','','example.cjs')
  assert.deepEqual(decode(sample.stdout),demo())
  const result=run('--brief',sample.stdout)
  assert.equal(result.status,0)
  assert.deepEqual(JSON.parse(result.stdout),summary(demo()))
  assert.equal(result.stdout,run('--brief','','example.cjs').stdout)
  for(const bad of [result.stdout,'PRIVATE-input',Buffer.from([0xff]),'X'.repeat(65537)]) {
    const err=run('--brief',bad)
    assert.notEqual(err.status,0)
    assert.equal(err.stdout,'')
    assert(!err.stderr.includes('PRIVATE-input'))
  }
})

test('仓库单文件和虚构例子与当前代码一致',()=>{
  const fs=require('node:fs')
  const read=file=>fs.readFileSync(path.join(__dirname,file),'utf8').replace(/\r\n/g,'\n')
  assert.equal(read('offline.html'),make())
  assert.deepEqual(decode(read('example-form.json')),demo())
  assert.deepEqual(JSON.parse(read('example-brief.json')),summary(demo(),at))
})
