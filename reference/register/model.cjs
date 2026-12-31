'use strict'

// Single model for the local HTML and the file-free Node CLI.
function createRegister(basis) {
  const version = 'mining-drawing-register/1'
  const labels = {
    mine: {open:'露天', underground:'地下'},
    receipt: {pending:'未盘点', missing:'缺图', partial:'资料不全', collected:'已收齐'},
    tunnel: {unknown:'地下井巷待核', yes:'有地下井巷作业', no:'无地下井巷作业'},
    filing: {pending:'填报待核', issue:'需要补充', checked:'已核对填报记录'},
    mark: {pending:'待核', issue:'有缺项', checked:'已核对'},
    flag: {ref:'图号或版本', updated:'更新日期', future:'日期晚于今天', range:'本组覆盖范围',
      matches:'现场一致性', history:'历次更新记录', paper:'纸质现状图',
      signed:'主要负责人签字', reviewed:'人工复核记录', whole:'全矿实际风网',
      stage:'核实建设阶段', vent:'复核通风标注', evidence:'核对依据'}
  }
  const {groups} = basis
  const slots = (which, init) => Object.fromEntries(groups[which].map(g=>[g.id, init(g)]))
  const flags = mine => mine === 'underground' ? ['range','matches','history','paper','signed'] : ['range','matches','history']
  const partsFor=id=>groups[id.startsWith('O')?'open':'underground'].find(r=>r.id===id)?.parts||[]
  function receiptOf(row) {
    if(!row.parts) return row.receipt
    const values=Object.values(row.parts)
    if(values.every(v=>v==='collected')) return 'collected'
    if(values.every(v=>v==='missing')) return 'missing'
    return values.some(v=>v==='partial'||v==='missing')?'partial':'pending'
  }
  const sheet = (mine,g={}) => ({...(g.parts?
    {parts:Object.fromEntries(g.parts.map(p=>[p.id,'pending']))}:{receipt:'pending'}), ref:'', updated:'', ...Object.fromEntries(flags(mine).map(f=>[f,false])), reviewed:false})
  const vent = () => ({whole:false, items:slots('vent', ()=>'pending')})
  const blank = () => ({
    schema:version, basis:basis.revision, active:'open',
    open:{filing:'pending', sheets:slots('open', g=>sheet('open',g)), tunnel:'unknown',
      special:{...sheet('underground'), ...vent()}},
    underground:{filing:'pending', sheets:slots('underground', g=>sheet('underground',g)), stage:'unknown',
      marks:slots('marking', ()=>({status:'pending', evidence:''})), ventilation:vent()}
  })
  function today() {
    const now=new Date()
    return [now.getFullYear(),String(now.getMonth()+1).padStart(2,'0'),String(now.getDate()).padStart(2,'0')].join('-')
  }
  function isDate(s) {
    if (!/^[1-9]\d{3}-\d\d-\d\d$/.test(s)) return false
    const d=new Date(s+'T00:00:00Z')
    return !isNaN(+d) && d.toISOString().slice(0,10)===s
  }
  function assert(ok, message) {
    if(!ok) throw new Error(message)
  }
  function validate(state) {
    // Exact members for every level. Never merge unknown objects into the model.
    function walk(actual, pattern, k) {
      const error='清单字段缺失或类型不符'
      if (typeof pattern==='object') {
        assert(actual && typeof actual==='object' && !Array.isArray(actual) &&
          Object.getPrototypeOf(actual)===Object.prototype && Object.keys(actual).length===Object.keys(pattern).length,error)
        for (const key of Object.keys(pattern)) {
          assert(Object.hasOwn(actual,key),error)
          walk(actual[key],pattern[key],key)
        }
        return
      }
      assert(typeof pattern===typeof actual,error)
      if (typeof pattern==='boolean') return
      if(k==='schema'||k==='basis') {
        assert(pattern===actual,'清单格式或依据版本不匹配，请用原版本打开')
      } else if(k==='ref'||k==='evidence') {
        assert(actual.length<=96 && !/[\u0000-\u001f\u007f-\u009f\u2028-\u202e\u2066-\u2069\uD800-\uDFFF]/u.test(actual),'备注需为单行文本，最长 96 个字符')
      } else if(k==='updated') {
        assert(!actual||isDate(actual),'更新日期无效')
      } else if(k==='stage') {
        assert(['unknown','build','production'].includes(actual),'无效的矿山阶段')
      } else {
        const list=/^[OU]\d{2}P\d$/.test(k)?labels.receipt:k==='active'?labels.mine:k==='status'||/^V\d{2}$/.test(k)?labels.mark:labels[k]
        assert(list && Object.hasOwn(list,actual),'无效的核对状态')
      }
    }
    walk(state,blank(),'')
    return state
  }
  function decode(json) {
    assert(typeof json==='string' && json.length<=65536,'清单超过 64 KiB')
    let state
    try {state=JSON.parse(json.replace(/^\uFEFF/,''))} catch {throw new Error('未能读取清单，请选择导出的完整 JSON')}
    validate(state)
    const count=s=>(s.match(/"(?:[^"\\]|\\.)*"\s*:/g)||[]).length
    assert(count(json)===count(JSON.stringify(state)),'清单中出现重复字段')
    return state
  }
  const fullId='U04'
  const specialId='S01'
  const isVent=id=>id===fullId||id===specialId
  const record=(s,id)=>id===specialId?s.open.special:s[s.active].sheets[id]
  const ventRecord=s=>s.active==='open'?s.open.special:s.underground.ventilation
  const context=s=>basis.contexts[s.active==='open'?'open':s.underground.stage]
  function view(s) {
    const mine=s.active
    const rows=groups[mine].slice()
    if(mine==='underground') rows.push(...groups.marking)
    if(mine==='open' && s.open.tunnel==='yes') rows.push({
      id:specialId,name:'井巷通风专项',hint:'露天矿地下井巷工程另行核对通风要求、适用边界及更新周期。此项不计入九组。',refs:basis.ventRefs.open
    })
    return rows
  }
  function inspect(s,id,asOf=today()) {
    const mine=s.active
    if (id.startsWith('M')) {
      const m=s.underground.marks[id]
      const gaps=m.status==='checked'?[]:['mark.'+m.status]
      if(!m.evidence.trim()) gaps.push('evidence')
      return {id,status:m.status,gaps,reviewLogged:m.status==='checked',ready:gaps.length===0}
    }
    const obj=record(s,id)
    const gaps=[]
    const receipt=receiptOf(obj)
    if(receipt!=='collected') gaps.push('receipt.'+receipt)
    if(!obj.ref.trim()) gaps.push('ref')
    if(!obj.updated) gaps.push('updated')
    else if(!isDate(obj.updated)||obj.updated>asOf) gaps.push('future')
    for(const f of flags(id===specialId?'underground':mine)) if(!obj[f]) gaps.push(f)
    if(mine==='underground'&&s.underground.stage==='unknown') gaps.push('stage')
    if(isVent(id)) {
      const v=ventRecord(s)
      if(!v.whole) gaps.push('whole')
      if(!Object.values(v.items).every(val=>val==='checked')) gaps.push('vent')
    }
    if(!obj.reviewed) gaps.push('reviewed')
    const components=partsFor(id).map(p=>({...p,status:obj.parts[p.id]}))
    return {id,status:receipt,...(components.length?{components}:{}),gaps,reviewLogged:obj.reviewed,ready:gaps.length===0}
  }
  function describe(code) {
    const [which, val]=code.split('.')
    return val?labels[which][val]:labels.flag[code]
  }
  function change(s,id,key,value) {
    const mine=s.active
    const current=s[mine]
    if (key==='active') {s.active=value;return}
    if (key==='filing') {current.filing=value;return}
    if (key==='tunnel') {
      if(current.tunnel!==value) current.special.reviewed=false
      current.tunnel=value
      return
    }
    if (key==='stage') {
      if(current.stage!==value) {
        for (const obj of Object.values(current.sheets)) {obj.history=false;obj.reviewed=false}
        current.filing='pending'
      }
      current.stage=value
      return
    }
    if (id.startsWith('M')) {
      const row=s.underground.marks[id]
      if(key==='evidence' && row.evidence!==value && row.status==='checked') row.status='pending'
      row[key]=value
      return
    }
    const obj=record(s,id)
    if (key==='whole'||key.startsWith('V')) {
      const row=ventRecord(s)
      if(key==='whole') row.whole=value
      else row.items[key]=value
      obj.reviewed=false
      return
    }
    const isPart=obj.parts&&Object.hasOwn(obj.parts,key)
    if((isPart?obj.parts[key]:obj[key])===value) return
    if(isPart||['receipt','ref','updated'].includes(key)) {
      for(const flag of flags(id===specialId?'underground':mine)) obj[flag]=false
      if(isVent(id)) Object.assign(ventRecord(s),vent())
      current.filing='pending'
      // Diagram changes can affect the cross-drawing marking review.
      if (mine==='underground') for(const m of Object.values(current.marks)) if(m.status==='checked') m.status='pending'
    }
    if(key!=='reviewed') obj.reviewed=false
    if(isPart) obj.parts[key]=value
    else obj[key]=value
  }
  function summary(s,asOf=today()) {
    validate(s)
    assert(isDate(asOf),'核对日格式无效')
    const mine=s.active
    const current=s[mine]
    const mode=mine==='open'?'open':current.stage
    const under=mine==='underground'
    const ctx=context(s)
    const withVent=under||current.tunnel==='yes'
    const groupTotal=groups[mine].length
    // Strict allowlist, no text from evidence, file paths, identifiers or entered dates.
    const items=view(s).map(g=>{
      const check=inspect(s,g.id,asOf)
      const {ready,gaps,...fields}=check
      const marking=g.id.startsWith('M')
      const states=marking?['evidence']:['ref','updated',...flags(g.id===specialId?'underground':mine)]
      const logged=Object.fromEntries(states.map(k=>[k,gaps.includes(k)?'unverified':
        k==='updated'&&gaps.includes('future')?'dateToCheck':['ref','updated','evidence'].includes(k)?'entered':'checked']))
      const toVerify=gaps.filter(k=>!k.includes('.')).map(describe)
      return {...fields,reviewRecordComplete:ready,name:g.name,refs:g.refs,
        recordScope:marking?'标注类':g.id===specialId?'专项':'组级',logged,toVerify}
    })
    const sheetGroups=items.slice(0,groupTotal)
    const vent=ventRecord(s)
    const checks=withVent?groups.vent.map(g=>({id:g.id,name:g.name,status:vent.items[g.id]})):[]
    // Only an explicit 'missing' is a reported missing drawing. Never count empty form fields as missing.
    const reportedMissing=[]
    for(const item of items) {
      const parts=item.components||[item]
      for(const p of parts) if(p.status==='missing') reportedMissing.push({id:p.id,name:p.name,parent:item.id})
    }
    const outstanding=[]
    if (under&&mode==='unknown') outstanding.push('阶段待核，暂不套用周期')
    if (!under&&current.tunnel==='unknown') outstanding.push('确认有无地下井巷工程作业')
    if (!under&&withVent) outstanding.push('单独核对井巷通风专项适用边界和更新周期')
    if(current.filing!=='checked') outstanding.push(labels.filing[current.filing])
    const refs=new Set(['GS',...ctx.refs,...basis.systemRefs,...items.flatMap(i=>i.refs)])
    if(!under) refs.add('VS')
    else refs.add('EX')
    if(withVent) for(const k of basis.ventRefs[mine]) refs.add(k)
    return {
      schema:'mining-drawing-register-brief/1',basis:basis.revision,
      task:'先列明确登记缺图的 reportedMissing。把资料不全、标注有缺项和未盘点分开。单列有待查证的记录，严禁把未核说成缺失、代填或作合规判定。',
      evidencePolicy:'logged 仅表示填表记录。entered 仅有填写，值未共享。checked 为人工勾选。unverified 为未核，dateToCheck 需查日期。toVerify 不是缺失清单，不得将长度当成缺图数量。未勾签字只能说签字待核。组级索引、日期、纸图和签字不对应具体分项，分项仅登记收图状态。',
      scope:labels.mine[mine],mine,stage:under?mode:null,tunnel:under?null:current.tunnel,
      timing:ctx.timing,cadenceMonths:ctx.cadenceMonths,
      counts:{groups:groupTotal,collected:sheetGroups.filter(r=>r.status==='collected').length,
        reviewed:sheetGroups.filter(r=>r.reviewRecordComplete).length,missing:sheetGroups.filter(r=>r.status==='missing').length,
        partial:sheetGroups.filter(r=>r.status==='partial').length,unexamined:sheetGroups.filter(r=>r.status==='pending').length,
        markings:under?groups.marking.length:0,markingsReviewed:items.filter(r=>r.id.startsWith('M')&&r.reviewRecordComplete).length},
      filing:current.filing,reportedMissing,outstanding,partPolicy:basis.partPolicy,items,
      ventilation:withVent?{parent:under?fullId:specialId,whole:vent.whole,checks,...(!under?{timingNote:basis.timingNote}:{}),refs:basis.ventRefs[mine],scope:basis.ventScope}:null,
      interpretation:'状态 pending / missing / partial / collected 依次为未盘点、缺图、资料不全、已收齐。counts.reviewed 只计人工勾选且检查字段齐备的图件组。reviewRecordComplete 只表示该行核对记录齐全。标注、专项及填报分别记录。标注和填报用 pending 待核、issue 有缺项、checked 人工已核。数量按组统计，reportedMissing 按明细列示，二者不可相加。采信前需查原始资料。',
      cautions:basis.cautions.filter((_,i)=>i!==3||under),
      limits:basis.limits,
      sources:Object.fromEntries([...refs].map(k=>[k,basis.sources[k]]))
    }
  }
  return {basis,labels,blank,receiptOf,partsFor,validate,decode,today,flags,context,record,ventRecord,isVent,view,inspect,describe,change,summary}
}
if(typeof module==='object'&&module.exports) module.exports=createRegister
