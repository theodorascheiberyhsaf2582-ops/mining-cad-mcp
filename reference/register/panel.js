'use strict'

function start(app) {
  const {basis,labels,blank,decode,validate,context,record,ventRecord,isVent,view,inspect,describe,change,summary}=app
  const $=id=>document.getElementById(id)
  function element(tag,cls='',content='') {
    const el=document.createElement(tag)
    if(cls) el.className=cls
    el.textContent=content
    return el
  }
  function link(key,detail=false) {
    const item=basis.sources[key]
    const a=element('a','',item.code+' '+item.clause+(detail?'　'+item.title:''))
    a.href=item.url;a.target='_blank';a.rel='noopener noreferrer';a.title=item.title
    return a
  }
  function options(el,list,value) {
    el.replaceChildren(...Object.entries(list).map(([key,label])=>new Option(label,key)))
    el.value=value
  }
  function field(key,label,value,choices,hint) {
    const box=element('div','field')
    const cap=element('label','',label)
    const input=element(choices?'select':'input')
    if(hint) cap.append(element('span','',hint))
    input.id='edit-'+key;cap.htmlFor=input.id;input.dataset.key=key
    if(choices) options(input,choices,value)
    else {
      input.type=key==='updated'?'date':'text'
      input.autocomplete='off';input.spellcheck=false;input.maxLength=96
      if(key==='updated') {input.min='1000-01-01';input.max=app.today()}
      else input.placeholder=key==='ref'?'图号 / 版本 / 图册索引':'核对图号、位置或记录索引'
      input.value=value
    }
    box.append(cap,input)
    return box
  }
  function choice(key,label,checked) {
    const cap=element('label','choice')
    const input=element('input')
    input.id='edit-'+key;input.type='checkbox';input.checked=checked;input.dataset.key=key
    cap.append(input,element('span','',label))
    return cap
  }
  let state=blank(), selected='O01', dirty=false, generation=0, readNumber=0
  const current=()=>state[state.active]
  function announce(msg='') {$('alert').textContent=msg}
  function markDirty(value=true,note) {
    dirty=value;generation++
    $('state').classList.toggle('dirty',value)
    $('state').textContent=(note||'已修改，尚未保存')+' · 保存清单会包含露天和地下两套本机记录'
  }
  function header() {
    document.querySelectorAll('[data-mine]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mine===state.active)))
    const under=state.active==='underground'
    $('phaseName').textContent=under?'矿山阶段':'井巷作业'
    options($('phase'),under?Object.fromEntries(['unknown','build','production'].map(k=>[k,basis.contexts[k].label])):labels.tunnel,
      under?current().stage:current().tunnel)
    options($('filed'),labels.filing,current().filing)
    $('timing').replaceChildren(document.createTextNode(context(state).timing+' '))
    if(!under) {
      const tip=current().tunnel==='unknown'?'请核实是否有地下井巷作业。':
        current().tunnel==='yes'?'已加通风专项，适用阶段和周期需另核。':''
      if(tip) $('timing').append(element('span','warn',tip+' '))
    }
    $('timing').append(...context(state).refs.filter(k=>['OP','UG','IS'].includes(k)).map(k=>{
      return link(k)
    }))
  }
  const statTypes=['all','pending','short','collected','reviewed']
  function stats() {
    const rows=basis.groups[state.active].map(g=>inspect(state,g.id))
    const count=key=>rows.filter(r=>r.status===key).length
    const counts=[
      ['图件组',rows.length,''],['未盘点',count('pending'),''],['缺图或不全',count('missing')+count('partial'),'warn'],
      ['已收齐',count('collected'),''],['复核已记',rows.filter(r=>r.ready).length,'ok']]
    const last=document.activeElement?.dataset?.stat
    $('counts').replaceChildren(...counts.map(([key,num,tone],i)=>{
      const stat=element('button','stat')
      stat.type='button';stat.dataset.stat=statTypes[i]
      stat.disabled=num===0
      stat.title=i?'定位下一组 · '+key:'回到首组'
      stat.setAttribute('aria-label',key+' '+num+' 组，'+stat.title)
      stat.append(element('strong',tone,num),element('span','',key))
      return stat
    }))
    if(last) document.querySelector('[data-stat="'+last+'"]')?.focus({preventScroll:true})
  }
  $('counts').onclick=e=>{
    const button=e.target.closest('[data-stat]')
    if(!button) return
    const type=button.dataset.stat
    const rows=basis.groups[state.active]
    const idx=rows.findIndex(r=>r.id===selected)
    const order=rows.slice(idx+1).concat(rows.slice(0,idx+1))
    const found=type==='all'?rows[0]:order.find(g=>{
      const r=inspect(state,g.id)
      return type==='reviewed'?r.ready:type==='short'?['missing','partial'].includes(r.status):r.status===type
    })
    if(found) {
      $('filter').checked=false
      choose(found.id,true)
    }
  }
  function list(scroll=false) {
    const box=$('list')
    const prev=box.scrollTop
    box.replaceChildren()
    let last='',sel
    const rows=view(state)
    for(const item of rows) {
      const id=item.id, kind=id[0], mark=kind==='M'
      const r=inspect(state,id)
      if($('filter').checked && r.ready && selected!==id) continue
      if(kind!==last) {
        const noted=mark?basis.groups.marking.filter(g=>inspect(state,g.id).ready).length:0
        const title=mark?'图上标注 · 已核 '+noted+' / 6':kind==='S'?'通风专项 · 另核':'目录 · '+basis.groups[state.active].length+' 组'
        box.append(element('h3','',title));last=kind
      }
      const b=element('button','entry')
      b.type='button';b.dataset.id=id;b.setAttribute('aria-current',String(id===selected))
      const problem=['issue','missing','partial'].includes(r.status)
      const label=r.ready?(mark?'已核对':'复核已记'):mark&&r.status==='checked'?'缺依据':
        r.status==='collected'?'收齐待核':labels[mark?'mark':'receipt'][r.status]
      b.append(element('b','',id),element('span','name',item.name),element('span','tag'+(r.ready?' ok':problem?' warn':''),label))
      if(selected===id) sel=b
      box.append(b)
    }
    if(sel && scroll) box.scrollTop=sel.offsetTop-box.firstElementChild.offsetTop-box.clientHeight/2+sel.offsetHeight
    else box.scrollTop=prev
  }
  function choose(id,move=false) {
    selected=id;announce()
    if(!view(state).some(g=>g.id===selected)) selected=view(state)[0].id
    list(move);detail();update()
    if(move) {
      $('focusTitle').focus({preventScroll:true})
      if(innerWidth<=880||$('detail').getBoundingClientRect().top<0) $('detail').scrollIntoView({block:'start'})
    }
  }
  function detail() {
    const box=$('detailBody')
    const id=selected, group=view(state).find(g=>g.id===id)
    const mark=id.startsWith('M'),special=id==='S01'
    const top=element('div','bar')
    const refs=element('div','row')
    refs.append(...group.refs.map(k=>link(k)))
    top.append(element('span','eyebrow',labels.mine[state.active]+'　/　'+id+'　'+(mark?'图上标注':special?'专项':'图件组')),refs)
    const title=element('h2','',group.name)
    title.id='focusTitle';title.tabIndex=-1
    box.replaceChildren(top,title,element('p','intro',group.hint))
    if(mark) {
      const m=current().marks[id]
      box.append(field('evidence','核对依据',m.evidence),element('p','notes','标注可以分布在多张图上。改动图件收图状态、版本或日期后，需重新复核标注。'),
        field('status','标注状态',m.status,labels.mark))
      return
    }
    const row=record(state,id)
    const receipt=element('div','bar')
    if(group.parts) {
      const total=element('span','tag');total.id='partTotal'
      const parts=element('div','gridchecks parts')
      for(const p of group.parts) parts.append(field(p.id,p.name,row.parts[p.id],labels.receipt))
      receipt.append(element('h3','','分项收图'),total)
      box.append(receipt,parts,element('p','notes',basis.partPolicy+' 以下复核按整组登记，分项只记录收图状态。'))
    } else {
      receipt.append(field('receipt','收图状态',row.receipt,labels.receipt))
      box.append(receipt)
    }
    const fields=element('div','fields')
    fields.append(field('ref','图号 / 版本',row.ref),field('updated','图纸更新日期',row.updated))
    box.append(element('p','notes','更换收图状态、图号或日期会重置本组复核、相关标注及填报状态。图号可填多张图的归档索引。未勾选的证据按待核处理。'),fields)
    const checks=element('div','formgroup'),grid=element('div','gridchecks')
    for(const key of app.flags(special?'underground':state.active)) grid.append(choice(key,labels.flag[key],row[key]))
    checks.append(element('h3','','逐项确认'),grid)
    box.append(checks)
    if(isVent(id)) {
      const v=ventRecord(state)
      const fold=element('div','vent')
      const review=element('span','tag');review.id='reviewedVent'
      fold.append(element('h3','','通风图核对 · 5 项标注'),element('p','notes',special?
        '先核 KA 30 适用范围及全矿图要求，再分项核对。请另查阶段、周期及签字依据。':
        '只看局部风网无法确认全矿范围和现场一致性。'),
        choice('whole','已核对全矿实际风网',v.whole))
      fold.querySelector('h3').append('　',review)
      for(const g of basis.groups.vent) fold.append(field(g.id,g.name,v.items[g.id],labels.mark,g.hint))
      box.append(fold)
    }
    const end=element('div','formgroup')
    end.append(choice('reviewed','已人工复核本组记录',row.reviewed))
    box.append(end)
  }
  function update() {
    const check=inspect(state,selected)
    const others=view(state).filter(g=>g.id!==selected && !inspect(state,g.id).ready)
    $('next').disabled=others.length===0
    const missing=check.gaps.filter(k=>k!=='reviewed')
    if($('partTotal')) {
      $('partTotal').textContent='本组 · '+labels.receipt[check.status]
      $('partTotal').className='tag '+(check.status==='collected'?'ok':check.status==='pending'?'':'warn')
    }
    if(isVent(selected)) {
      const values=Object.values(ventRecord(state).items)
      const count=v=>values.filter(x=>x===v).length
      $('reviewedVent').textContent='已核 '+count('checked')+' · 缺项 '+count('issue')+' · 待核 '+count('pending')
      $('reviewedVent').className='tag '+(count('issue')?'warn':count('checked')===5?'ok':'')
    }
    const confirm=$('edit-reviewed')
    if(confirm) confirm.disabled=missing.length>0&&!confirm.checked
    const label=check.ready?'已记复核，仍需以原件为准':missing.length?
      '待确认 · '+missing.map(describe).join('、'):'请核实后勾选人工复核'
    $('readiness').className=check.ready?'ok':'warn'
    $('readiness').textContent=label
    $('filed').value=current().filing
    stats()
  }
  function repaint() {
    header();list();detail();update()
  }
  function syncFields(from) {
    const row=selected.startsWith('M')?current().marks[selected]:record(state,selected)
    for(const node of $('detailBody').querySelectorAll('[data-key]')) {
      const key=node.dataset.key
      const val=key==='whole'?ventRecord(state).whole:key.startsWith('V')?ventRecord(state).items[key]:row.parts?.[key]??row[key]
      if(node!==from) {
        if(node.type==='checkbox') node.checked=val
        else if(node.value!==val) node.value=val
      }
    }
  }
  $('detailBody').addEventListener('input',e=>{
    const input=e.target,key=input.dataset.key
    if(!key) return
    const val=input.type==='checkbox'?input.checked:input.value
    const copy=structuredClone(state)
    change(copy,selected,key,val)
    try {validate(copy)} catch(err) {syncFields();announce(err.message);return}
    state=copy;syncFields(input);announce();markDirty();list();update()
  })
  for(const b of document.querySelectorAll('[data-mine]')) b.addEventListener('click',()=>{
    if(state.active===b.dataset.mine) return
    change(state,selected,'active',b.dataset.mine)
    $('filter').checked=false
    markDirty();header();choose(view(state)[0].id);$('list').scrollTop=0
  })
  $('phase').onchange=()=>{
    const under=state.active==='underground'
    change(state,selected,under?'stage':'tunnel',$('phase').value)
    markDirty();header();choose(under?selected:current().tunnel==='yes'?'S01':selected)
    if(under) announce('已切换阶段。请重新核对各组更新记录、人工复核及填报状态。')
    else if(current().tunnel==='yes') list(true)
    else announce('专项原记录保留在完整清单中，当前摘要和打印不含隐藏专项。')
  }
  $('filed').onchange=()=>{
    change(state,selected,'filing',$('filed').value)
    markDirty();announce('填报状态只作登记，不会联网报送。')
  }
  $('list').onclick=e=>{
    const b=e.target.closest('[data-id]')
    if(b) choose(b.dataset.id,true)
  }
  $('next').onclick=()=>{
    const rows=view(state),idx=rows.findIndex(g=>g.id===selected)
    const next=rows.slice(idx+1).concat(rows.slice(0,idx)).find(g=>!inspect(state,g.id).ready)
    if(next) choose(next.id,true)
  }
  $('filter').onchange=()=>{
    if($('filter').checked&&inspect(state,selected).ready) {
      const next=view(state).find(g=>!inspect(state,g.id).ready)
      if (next) choose(next.id)
      else announce('全部分组记录已填，仅保留当前项。仍需核实依据、原件及填报状态。')
    } else announce()
    list(true)
  }
  function json(value) {return JSON.stringify(value,null,2)+'\n'}
  function download(name,text) {
    const url=URL.createObjectURL(new Blob([text],{type:'application/json;charset=utf-8'}))
    const a=element('a')
    a.href=url;a.download=name+'.json'
    document.body.append(a);a.click();a.remove()
    setTimeout(()=>URL.revokeObjectURL(url),30000)
  }
  $('guide').onclick=()=>download('现状图清单-依据',json(basis))
  $('save').onclick=()=>{
    try {
      download('现状图清单-本机记录-'+app.today(),json(validate(state)))
      markDirty(false,'已发起下载，请确认文件已保存')
      announce('完整清单含两套记录、图号及核对依据。请留在本机。分享请用「给 AI 看缺项」。')
    } catch(e) {announce(e.message)}
  }
  $('load').onclick=()=>$('picker').click()
  $('picker').onchange=async e=>{
    const file=e.target.files[0],before=generation,num=++readNumber
    e.target.value=''
    if(!file) return
    try {
      if(file.size>65536) throw Error('文件超过 64 KiB')
      const data=await file.arrayBuffer()
      let raw
      try {raw=new TextDecoder('utf-8',{fatal:true}).decode(data)}
      catch {throw Error('清单需要 UTF-8 编码')}
      const next=decode(raw)
      if(num!==readNumber||before!==generation) throw Error('读取期间记录已变化，请重新选择清单')
      if(dirty&&!window.confirm('当前两套记录有未保存内容。打开这份清单会全部替换，是否继续？')) return
      state=next;selected=view(state)[0].id
      $('filter').checked=false
      markDirty(false,'已打开完整清单')
      repaint();$('list').scrollTop=0
      announce('已读取两套记录，需自行核实版本、日期和签字。')
    } catch(err) {announce('打开失败，记录未变。'+err.message)}
  }
  window.addEventListener('beforeunload',e=>{
    if(dirty){e.preventDefault();e.returnValue=true}
  })
  $('copy').onclick=()=>{
    $('privacy').textContent='只分享当前'+labels.mine[state.active]+'清单的分组、状态、缺项和依据。不含手填图号、日期、索引或另一套记录。缺项也可能敏感，请审阅后自行分享。'
    $('preview').value=json(summary(state))
    $('copyNote').textContent='摘要不能作为完整清单导入，也不会自动发送。'
    $('assistant').showModal()
  }
  $('close').onclick=()=>$('assistant').close()
  $('download').onclick=()=>download('现状图缺项-'+labels.mine[state.active]+'-AI摘要',$('preview').value)
  $('clipboard').onclick=async()=>{
    const field=$('preview')
    try {await navigator.clipboard.writeText(field.value);$('copyNote').textContent='摘要已复制。'}
    catch {
      field.focus();field.select()
      $('copyNote').textContent='已选中摘要，按 Ctrl+C 复制，或保存摘要文件。'
    }
  }
  $('scope').textContent=basis.scope
  $('scope2').textContent=basis.ventScope+basis.timingNote+basis.partPolicy
  $('filingNote').textContent=basis.filing
  $('refs').append(...Object.keys(basis.sources).map(key=>link(key,true)))
  $('cautions').append(...basis.cautions.map(t=>element('li','',t)))
  $('version').textContent='索引 '+basis.revision+'　'+basis.limits
  function printRows(root,headings,rows,cls) {
    const table=element('table',cls)
    const head=table.createTHead().insertRow()
    for(const text of headings) head.append(element('th','',text))
    const body=table.createTBody()
    for(const row of rows) {
      const tr=body.insertRow()
      for(const text of row) tr.insertCell().textContent=text||'—'
    }
    root.append(table)
  }
  function printPage() {
    const root=$('printout')
    const brief=summary(state),under=state.active==='underground'
    const phase=under?context(state).label:labels.tunnel[current().tunnel]
    const title=brief.scope+'现状图清单 · '+phase+'　'+app.today()
    root.replaceChildren(element('h2','',title),
      element('p','',brief.timing+'　系统填报 · '+labels.filing[brief.filing]),
      element('p','','内部记录，含手填凭据。图件 '+brief.counts.groups+' 组，收齐 '+brief.counts.collected+' 组，复核已记 '+brief.counts.reviewed+' 组。组数不代表张数。'))
    function printSheets(target,rows,mode) {
      const flagLabels={range:'范围',matches:'现场',history:'更新',paper:'纸图',signed:'签字'}
      const flags=app.flags(mode)
      printRows(target,['图件组','收图','图号 / 版本','更新日期',...flags.map(k=>flagLabels[k]),'复核'],rows.map(item=>{
        const row=record(state,item.id)
        return [item.id+' '+item.name,labels.receipt[item.status],row.ref.trim(),row.updated+(item.logged.updated==='dateToCheck'?' 待核':''),
          ...flags.map(k=>row[k]?'已核':'待核'),item.reviewRecordComplete?'已记':'待核']
      }),'matrix '+mode)
    }
    printSheets(root,brief.items.slice(0,brief.counts.groups),state.active)
    root.append(element('p','','范围指本组覆盖，现场指图件与实况一致，更新指历次更新记录。'+
      (under?'纸图指纸质现状图，签字指主要负责人签字。通风标注另列。':'')+'复核已记仅表示本组复核记录填写完整。'))
    root.append(element('p','','本页依据　'+context(state).refs.map(k=>basis.sources[k].code+' '+basis.sources[k].clause).join('　')))
    for(const item of brief.items.filter(i=>i.components)) {
      root.append(element('p','',item.id+' 分项　'+item.components.map(p=>p.name+'（'+labels.receipt[p.status]+'）').join('　')))
    }
    const extra=brief.items.slice(brief.counts.groups)
    if(extra.length) {
      const section=element('section')
      root.append(section)
      section.append(element('h2','',title+'　/　'+(under?'图上标注及通风专项':'井巷通风专项')))
      if(under) {
        printRows(section,['标注类别','状态','核对依据','核对内容'],extra.map(item=>{
          const m=state.underground.marks[item.id]
          return [item.id+' '+item.name,labels.mark[item.status],m.evidence.trim()||'待补依据',basis.groups.marking.find(g=>g.id===item.id).hint]
        }),'marking')
      } else printSheets(section,extra,'underground')
    }
    if(brief.ventilation) {
      const v=brief.ventilation
      root.append(element('h3','',v.parent+' 全矿风网 · '+(v.whole?'已勾选核对':'仍待核')),
        element('p','',v.checks.map(c=>c.name+'（'+labels.mark[c.status]+'）').join('　')),
        element('p','',basis.ventScope))
    }
    root.append(element('p','','分组依据　'+Object.values(brief.sources).map(s=>s.code+' '+s.clause).join('　')),
      element('p','','索引 '+basis.revision+'　'+basis.limits))
  }
  window.addEventListener('beforeprint',printPage)
  window.addEventListener('afterprint',()=>$('printout').replaceChildren())
  $('print').onclick=()=>window.print()
  repaint()
}
