// Side-by-side inspection is local to the active preview. No library or publish actions.
(function(global){
'use strict';
const groups={layers:'图层',frame:'图框',legend:'图例'};
const labels={color:'线色',width:'线宽',dash:'线型',fill:'填充色',point:'点大小',symbol:'点符号',textColor:'字色',weight:'字形',size:'字号',
  accent:'强调色',panel:'分栏底色',border:'外框',heading:'图例标题',sample:'线样长度',label:'条目名称',
  banner:'图签附注',reference:'图签编号',sync:'同步主图'};
const words={solid:'实线',axis:'点划线',dash:'虚线',dot:'点线',regular:'常规',bold:'加粗',single:'单框',double:'双框',
  corner:'角标框',square:'方形',circle:'圆形',cross:'十字形',diamond:'菱形',normal:'标准',long:'长',short:'短'};
const limit=58*1024;
const add=(p,tag,text,cls)=>{
  const el=document.createElement(tag);
  if(cls)el.className=cls;
  if(text!=null)el.textContent=text;
  p.append(el);return el;
};
function button(p,text,fn,cls='framed'){
  const el=add(p,'button',text,cls);el.type='button';el.onclick=fn;return el;
}
function documentFor(scope,name,data){return {schema:'mining-cad-preset/1',scope,name,data};}
function choices(doc){
  const e=doc.editable,options=[],recommended={};
  // A reference family may name a ground line missing on this particular page.
  for(const [key,style] of Object.entries(doc.reference||{})){
    const available=e.layers[key]?.base||{};
    const rule=Object.fromEntries(Object.entries(style).filter(([k])=>Object.hasOwn(available,k)));
    if(Object.keys(rule).length)recommended[key]=rule;
  }
  if(Object.keys(recommended).length)options.push(documentFor('layers','本页参考笔宽',recommended));
  const point=Object.keys(e.layers).find(k=>Object.hasOwn(e.layers[k].base,'symbol'));
  if(point){
    const rule=e.layers[point];
    const target={symbol:rule.style?.symbol==='square'?'diamond':'square'};
    if(Object.hasOwn(rule.base,'point'))target.point=140;
    options.push(documentFor('layers','点形示例',{[point]:target}));
  }
  const frame={color:'#145582'};
  if(e.frame.fields.includes('border'))frame.border='corner';
  options.push(documentFor('frame','蓝色图框',frame));
  const entry=Object.entries(e.legend.items).find(([name,r])=>
    r.fields.includes('color')&&!r.style?.sync&&!e.legend.family_sync?.includes(name));
  if(entry){
    const [key]=entry;
    options.push(documentFor('legend','图例配色',{items:{[key]:{color:'#7941b8'}}}));
  }
  return options;
}
function valueText(key,val){
  if(val==null)return '';
  if(key==='width'&&typeof val==='number')return (Number.isInteger(val)?(val/100).toFixed(2):Number((val/100).toFixed(6)))+' mm';
  if(key==='point'||key==='size')return val+'%';
  if(key==='sync')return val?'开启':'关闭';
  if(['label','banner','reference','heading'].includes(key))return '「'+val+'」';
  return Object.hasOwn(words,val)?words[val]:String(val);
}
function describe(doc,r,c){
  const keys=c.path.split('.'),k=keys.at(-1),part=keys.length>1?keys.at(-2):'';
  let row=doc.editable[r.scope],name=groups[r.scope];
  if(part){
    row=r.scope==='legend'?row?.items?.[part]:row?.[part];
    name=row?.label||part;
  }
  const next=keys.reduce((o,id)=>o!=null&&Object.hasOwn(o,id)?o[id]:undefined,r.patch);
  // The server applies an item over the layer pen or common lettering. The raw
  // swatch is not the current value when a corresponding setting was inherited.
  const inherited=part&&r.scope==='legend'&&row?
    (['textColor','weight','size'].includes(k)?doc.editable.legend.style?.[k]:
     ['color','width','dash','fill','symbol','point'].includes(k)?doc.editable.layers[row.layer]?.style?.[k]:undefined):undefined;
  const prev=row?.style?.[k]??inherited??(row?.approximate?.includes(k)?undefined:row?.base?.[k]);
  const val=valueText(k,next),note=prev!==undefined?valueText(k,prev)+' → ':'';
  return {title:name+' · '+(labels[k]||k),change:val?note+val:'',path:c.path,
    info:c.status==='adjustable'&&c.message==='本页可调。'?'':c.message,problem:c.status==='unavailable'};
}
function printed(field,value){
  if(value===null)return '多种';
  if(field==='width'||field==='size')return value+' mm';
  if(field==='point')return '半径 '+value+' mm';
  if(field==='dash')return value.length?value.join(' / ')+' mm':'实线';
  return valueText(field,value);
}
function offset(x,scale){return Math.max(1-scale,Math.min(0,.5-x*scale));}
// Only these identifiers and counts can be copied from an actual trial.
// Leave titles, styles, image contents and preview tickets in the workbench.
function impactData(doc,r){
  const x=r.impact,p=doc.page,d=r.display,columns=['drawing','legend','frame'];
  const valid=v=>Number.isSafeInteger(v)&&v>=0&&v<=10000000;
  const need=ok=>{if(!ok)throw Error('逐页统计与当前试图不一致，请重新预览。');};
  need(x?.schema==='mining-cad-impact/1'&&typeof x.scope==='string'&&typeof x.sheet==='string'&&x.scope===r.scope&&Object.hasOwn(groups,r.scope)&&
    x.sheet===doc.sheet&&x.page_family===doc.page_family&&
    (/^(?:RD-0[1-3]|UG-0[1-4]|OP-0[12])$/.test(x.sheet)&&x.page_family===x.sheet||
     x.sheet==='REPORT'&&['PLAN','SECTION','LEVEL','BENCH','BLOCK_PLAN','BLOCK_SECTION','OTHER'].includes(x.page_family))&&
    x.origin===p.number&&x.total===p.total&&x.family_count===p.family_count&&
    Number.isSafeInteger(p.total)&&p.total>0&&p.total<=512&&Array.isArray(x.rows)&&
    Array.isArray(d.eligible)&&x.rows.length===p.family_count&&x.rows.length===d.eligible.length&&
    d.eligible.includes(x.origin)&&d.eligible.includes(d.number)&&JSON.stringify(x.columns)===JSON.stringify(columns));
  const seen={color:[],mono:[]},rows=[];
  for(const row of x.rows){
    const n=row?.number;
    need(Number.isSafeInteger(n)&&n>(rows.at(-1)?.number||0)&&n<=p.total&&n===d.eligible[rows.length]);
    function counts(key){
      const a=row[key];need(Array.isArray(a)&&a.length===3&&a.every(valid));
      const sum=a[0]+a[1]+a[2];
      need(r.scope==='frame'?a[0]+a[1]===0:a[2]===0);
      if(sum)seen[key].push(n);
      if(n===d.number&&d.mono===(key==='mono'))need(sum===r.changed);
      return [a[0],a[1],a[2]];
    }
    rows.push({number:n,color:counts('color'),mono:counts('mono')});
  }
  need(JSON.stringify(seen.color)===JSON.stringify(d.color_pages)&&JSON.stringify(seen.mono)===JSON.stringify(d.mono_pages));
  return {schema:'mining-cad-impact/1',sheet:x.sheet,page_family:x.page_family,scope:r.scope,
    origin:p.number,total:p.total,family_count:p.family_count,columns,rows};
}
// A trial can change the swatch here but change drawing geometry's ink elsewhere.
// Always choose the earliest affected original page, in the same tone if possible.
function impactTip(impact,d){
  const key=d.mono?'mono':'color',other=d.mono?'color':'mono';
  const here=impact.rows.find(x=>x.number===d.number);
  const hit=(k)=>impact.rows.find(x=>x[k][0]>0);
  const tone=d.mono?'彩色':'灰度';
  if(!here[key][0]){
    const there=hit(key);
    if(there)return {text:'本页主图不变，第 '+there.number+' 页主图有变化。',number:there.number,mono:d.mono};
    const alt=hit(other);
    if(alt)return {text:'当前配色的主图不变，'+tone+'主图有变化。',number:alt.number,mono:!d.mono};
  }
  if(!here[key].some(Boolean)&&here[other].some(Boolean))
    return {text:'本页只在'+tone+'下有变化。',number:here.number,mono:!d.mono};
  if(!impact.rows.some(x=>x[key].some(Boolean))){
    const alt=impact.rows.find(x=>x[other].some(Boolean));
    if(alt)return {text:'同组图只在'+tone+'下有变化。',number:alt.number,mono:!d.mono};
  }
}

function open(doc,api){
  if(!api.alive()||document.getElementById('cadTrial'))return;
  const p=doc.page;
  const box=add(document.body,'dialog');box.id='cadTrial';box.setAttribute('aria-labelledby','tryHeading');
  let serial=0,done=false,working=false,prepared=null,chosen='',view='after',unzoom=null;
  const head=add(box,'header',null,'try-head');
  add(head,'strong','试用样式').id='tryHeading';
  add(head,'span',doc.sheet+' · 第 '+p.number+' 页 · '+(doc.mono?'灰度':'彩色'),'try-tag');
  const dismiss=button(head,'取消',leave,'link try-close');
  const content=add(box,'div',null,'try-content');
  const form=add(content,'div',null,'try-form');
  add(form,'strong',doc.label+' · 第 '+p.number+' / '+p.total+' 页','try-title');
  add(form,'p','粘贴一份样式 JSON，也可以载入示例。试用只对照图面，不保存或导出。');
  const samples=add(form,'div',null,'try-samples');
  const sampleList=choices(doc);
  const textarea=add(form,'textarea');textarea.rows=9;textarea.autocomplete='off';
  textarea.setAttribute('aria-label','拟试用的样式 JSON');textarea.spellcheck=false;
  textarea.placeholder=JSON.stringify(sampleList[0],null,2);
  const note=add(form,'small','单份样式最多 58 KiB。图层、图例和图框分别试用，只传要改的字段。');
  const result=add(content,'div',null,'try-result');result.hidden=true;
  const status=add(box,'div',null,'try-status');status.setAttribute('role','status');status.hidden=true;
  const discard=add(box,'div',null,'try-discard');discard.hidden=true;
  add(discard,'div','清除这次输入的样式并关闭？');
  const stay=button(discard,'保留输入',()=>{content.inert=footer.inert=false;discard.hidden=true;dismiss.focus()});
  button(discard,'放弃并关闭',close);
  const footer=add(box,'footer');
  add(footer,'small','本册有 '+p.family_count+' 张同类图。采用仅更新预览，不保存。');
  const edit=button(footer,'返回修改',()=>input());edit.hidden=true;
  const proceed=button(footer,'对照图面',()=>compare(),'primary');
  const use=button(footer,'采用到预览',adopt,'primary');use.hidden=true;
  const live=()=>!done&&box.open&&box.isConnected&&api.alive();
  function message(text,bad=false){
    status.classList.toggle('try-error',bad);status.hidden=!text;status.textContent=text;
  }
  const custom=()=>!!textarea.value.trim()&&!sampleList.some(v=>JSON.stringify(v,null,2)===textarea.value);
  function leave(){
    if(!custom())return close();
    discard.hidden=false;content.inert=footer.inert=true;stay.focus({preventScroll:true});
  }
  function escape(){
    if(!discard.hidden){content.inert=footer.inert=false;discard.hidden=true;dismiss.focus();return;}
    if(working){leave();return;}
    if(unzoom?.())return;
    if(!result.hidden){input();return;}
    leave();
  }
  function close(){
    done=true;++serial;prepared=null;chosen='';
    api.owner.removeEventListener('close',close);
    if(box.open)box.close();
    textarea.value='';result.replaceChildren();box.remove();
  }
  function input(){
    if(working)return;
    ++serial;prepared=null;chosen='';unzoom=null;discard.hidden=true;message('');
    box.classList.remove('try-wide');result.hidden=edit.hidden=use.hidden=true;result.replaceChildren();
    form.hidden=proceed.hidden=false;content.scrollTop=0;
    textarea.focus();
  }
  function update(){
    prepared=null;chosen='';message('');
    const occupied=custom();discard.hidden=true;
    for(const b of samples.children)b.disabled=b===clear?!textarea.value:occupied;
    note.textContent=occupied?'要改用示例，请先清空输入框。不会将所填内容发往外部。':'单份样式最多 58 KiB。只传要改的字段。';
  }
  for(const item of sampleList)button(samples,item.name,()=>{
    if(!live()||working)return;
    textarea.value=JSON.stringify(item,null,2);update();textarea.focus();textarea.setSelectionRange(0,0);textarea.scrollTop=0;
  });
  const clear=button(samples,'清空',()=>{
    if(!live()||working)return;
    textarea.value='';update();textarea.focus();
  },'link try-clear');
  clear.disabled=true;textarea.oninput=update;
  function workingState(v){
    working=v;textarea.readOnly=v;proceed.disabled=edit.disabled=v;
    use.disabled=v||!prepared?.result?.changed;
    result.inert=v;
    box.setAttribute('aria-busy',String(v));
    proceed.textContent=v?'正在核对…':'对照图面';
  }
  function adopt(){
    const r=prepared?.result;
    if(!live()||working||!discard.hidden||!r?.assessment?.applicable||!r.changed||!r.changed_pages?.includes(r.display?.number)||textarea.value!==chosen){
      if(!done)message('当前试图已失效，请重新对照。',true);return;
    }
    close();api.adopt(r);
  }
  function navigate(r,number,mono){
    if(!live()||working||!discard.hidden||prepared?.result!==r||textarea.value!==chosen)return;
    return compare({number,mono});
  }
  function pageImpact(rail,r,impact){
    const d=r.display,key=d.mono?'mono':'color';
    const changed=impact.rows.filter(row=>row[key].some(Boolean));
    const drawings=changed.filter(row=>row[key][0]).length;
    const panel=add(rail,'details',null,'try-impact');
    add(panel,'summary','逐页影响 · '+(d.mono?'灰度':'彩色')+' '+changed.length+'/'+impact.family_count+' 张');
    const line=add(panel,'div',null,'try-counts');
    for(const [k,title] of ['主图','图例','图框'].entries()){
      const group=add(line,'div');
      add(group,'strong',String(changed.reduce((n,row)=>n+row[key][k],0)));
      add(group,'small',title);
    }
    add(panel,'small','按绘图对象计数。主图含注记及其他对象。'+(drawings?'主图涉及 '+drawings+' 页。':''));
    const list=add(panel,'div',null,'try-stats');
    const header=add(list,'div',null,'try-colnames');
    for(const text of ['选页','主图','图例','图框'])add(header,'span',text);
    for(const x of impact.rows){
      const name='第 '+x.number+' 页';
      const current=x.number===d.number;
      const values=x[key],same=!values.some(Boolean),alt=same&&x[d.mono?'color':'mono'].some(Boolean);
      const row=button(list,'',()=>{if(!current)return navigate(r,x.number,d.mono)},'try-stat');
      row.setAttribute('aria-current',current?'page':'false');
      row.setAttribute('aria-label',name+'，主图 '+values[0]+'，图例 '+values[1]+'，图框 '+values[2]+(alt?'，另一配色有变化':''));
      row.title=alt?(d.mono?'彩色':'灰度')+'有变化':current?'正在查看':name;
      add(row,'span',x.number+(alt?' *':''));
      values.forEach(v=>add(row,'span',String(v)));
    }
    if(impact.rows.some(x=>!x[key].some(Boolean)&&x[d.mono?'color':'mono'].some(Boolean)))
      add(panel,'small','* 仅在另一配色下有变化。');
    const actions=add(panel,'div',null,'try-impact-actions');
    const copy=button(actions,'复制影响清单',async()=>{
      const fresh=()=>live()&&!working&&discard.hidden&&prepared?.result===r&&textarea.value===chosen;
      if(!fresh())return;
      copy.disabled=true;
      const value=JSON.stringify(impact);
      let ok=false;
      try{await navigator.clipboard.writeText(value);ok=true;}catch{}
      if(!fresh()||!copy.isConnected)return;
      copy.disabled=false;area.hidden=ok;
      if(!ok){area.value=value;area.focus();area.setSelectionRange(0,value.length);}
      notice.textContent=ok?'已复制':'已选中，请按 Ctrl+C';
    });
    const notice=add(actions,'small');notice.setAttribute('role','status');
    const area=add(panel,'textarea');area.readOnly=true;area.spellcheck=false;area.hidden=true;
    area.setAttribute('aria-label','逐页影响 JSON');
    add(panel,'small','给 AI 的 JSON 仅含图种、分组、页码和彩色及灰度的变化数量。未含图纸、项目名称或样式文字。');
  }
  function summary(r,rail,impact){
    const h=add(rail,'div',null,'try-summary');
    add(h,'strong',groups[r.scope]+' · '+(r.name||'有字段不可用'));
    const n=r.assessment.changes.length,allowed=r.assessment.applicable;
    const switched=allowed&&r.display.number!==p.number;
    const onSource=s=>switched?s.replaceAll('本页','第 '+p.number+' 页'):s;
    add(h,'div',allowed?n+' 个设置项，第 '+r.display.number+' 页 '+r.changed+' 处图元变化。':
      '有 '+r.assessment.changes.filter(c=>c.status==='unavailable').length+' 项本页不支持，未套用任何修改。');
    if(allowed){
      const others=r.changed_pages.filter(v=>v!==r.display.number);
      if(others.length&&!impact)add(h,'div','本册还会改变第 '+others.slice(0,8).join('、')+(others.length>8?' 等 '+others.length+'':'')+' 页。','try-attn');
      if(!r.changed&&!(impact&&impactTip(impact,r.display))){
        const otherTone=(r.display.mono?r.display.color_pages:r.display.mono_pages).includes(r.display.number);
        const message=otherTone?'本页在此配色下没有差异。切到'+(r.display.mono?'彩色':'灰度')+'可查看变化。':
          others.length?'本页没有图元变化。请选择一张有变化的图对照后再采用。':'本页未见图元变化。请核对原画笔或图例同步。';
        add(h,'div',message,'try-attn');
      }
      if(r.display.number!==p.number||r.display.mono!==doc.mono)
        add(h,'small','采用后返回第 '+p.number+' 页的'+(doc.mono?'灰度':'彩色')+'预览。');
    }
    if(impact)pageImpact(rail,r,impact);
    for(const w of r.assessment.warnings){
      if(impact&&w.startsWith('本册同组还有其他页。'))continue;
      if(r.assessment.changes.some(c=>c.message?.includes(w)))continue;
      add(rail,'small',onSource(w),'try-warning');
    }
    const effects=r.assessment.legend_effects;
    if(effects?.length&&allowed){
      const panel=add(rail,'details',null,'try-item try-refs try-linked');
      panel.open=effects.length<=4||effects.some(x=>x.action==='release');
      add(panel,'summary','主图联动 · '+effects.length+' 项');
      add(panel,'small','第 '+p.number+' 页画笔，颜色按转灰前显示。');
      const actions={release:'解除同步',takeover:'开始同步',update:'同步修改'};
      for(const e of effects){
        const caption=(doc.editable.layers[e.layer]?.label||e.layer)+' · '+(labels[e.field]||e.field);
        add(panel,'strong',caption+(e.scope==='partial'?'（部分）':e.scope==='unknown'?'（范围待核）':''));
        const v=x=>x==null?'待核':valueText(e.field,x);
        add(panel,'span',v(e.before)+' → '+v(e.after));
        add(panel,'small',actions[e.action]+' · '+(doc.editable.legend.items[e.legend]?.label||e.legend));
        if(e.effective_reference?.differs)add(panel,'small','主图与参考 '+v(e.effective_reference.reference)+' 不同。','try-attn');
      }
    }
    if(switched)add(rail,'small','设置来自第 '+p.number+' 页，PDF 和 DXF 数值按当前第 '+r.display.number+' 页显示。','try-warning');
    const list=add(rail,'div',null,'try-items');
    for(const c of r.assessment.changes){
      const d=describe(doc,r,c),row=add(list,'div',null,'try-item');
      if(d.problem)row.classList.add('try-bad');
      add(row,'strong',d.title);
      if(d.change)add(row,'span',d.change);
      if(r.printed?.length===2&&r.printed.every(x=>Object.hasOwn(x,c.path))){
        const [a,b]=r.printed.map(x=>printed(c.path.split('.').at(-1),x[c.path]));
        if(r.printed.every(x=>x[c.path]===null))add(row,'small','图面前后均有多种值，请对照具体图元。');
        else if(d.change!==a+' → '+b||r.dxf?.some((x,i)=>Object.hasOwn(x,c.path)&&JSON.stringify(x[c.path])!==JSON.stringify(r.printed[i][c.path])))
          add(row,'small','图面 PDF '+(a===b?a+'（不变）':a+' → '+b));
      }
      if(r.dxf?.length===2&&r.dxf.every(x=>Object.hasOwn(x,c.path))&&r.printed?.length===2){
        const field=c.path.split('.').at(-1),vals=r.dxf.map(x=>x[c.path]);
        if(vals.some((x,i)=>x==null||JSON.stringify(x)!==JSON.stringify(r.printed[i][c.path]))){
          const [a,b]=vals.map(x=>printed(field,x));
          add(row,'small','DXF '+(a===b?a+(vals[0]==null?'，请查图元':'（不变）'):a+' → '+b),'try-attn');
        }
      }
      if(c.reference){
        const v=valueText(c.path.split('.').at(-1),c.reference.value);
        add(row,'small','工作台参考 '+v+(c.reference.differs?' · 拟改值不同':''));
      }
      if(c.width_check)add(row,'small',c.width_check.listed?'拟用档位在 2.4.1 系列内。':'拟用档位超出 2.4.1 系列。',c.width_check.listed?'':'try-attn');
      const eff=c.effective_reference;
      if(eff&&(eff.status!=='known'||c.flags?.includes('overridden')||r.scope==='legend')){
        const t=eff.status==='partial'?'部分接管，逐项核对':eff.status==='known'?valueText(eff.field,eff.value):'待核';
        add(row,'small','主图画笔 '+t+(eff.differs?' · 不同于参考 '+valueText(eff.field,eff.reference):''),eff.differs?'try-attn':'');
      }
      if(d.info)add(row,'div',onSource(d.info));
      add(row,'code',d.path);
      const related=doc.rules.filter(x=>c.rule_ids?.includes(x.id));
      if(related.length){
        const box=add(row,'details',null,'try-refs');
        add(box,'summary','查相关依据 · '+related.length);
        for(const match of related){
          add(box,'b',match.source+' · '+match.clause+(match.evidence?' · '+match.evidence:''));
          add(box,'div',match.text);
        }
        add(box,'small','仅作检查线索。工作台参考值不代表标准的唯一要求。');
      }
    }
  }
  async function picture(r,main,rail,response,impact){
    const d=r.display;
    const top=add(main,'div',null,'try-pages');
    const mode=add(top,'div',null,'try-tones');
    const show=(number,mono)=>navigate(r,number,mono);
    for(const [mono,name] of [[false,'彩色'],[true,'灰度']]){
      const b=button(mode,name,()=>{if(mono!==d.mono)show(d.number,mono)});
      b.dataset.tone=mono?'gray':'color';b.setAttribute('aria-pressed',String(mono===d.mono));
    }
    add(top,'small',(d.mono?'灰度':'彩色')+'有变化 '+r.changed_pages.length+' / '+p.family_count+' 张');
    if(d.eligible.length>1){
      const select=add(top,'select');
      select.setAttribute('aria-label','切换同图种对照页');
      for(const n of d.eligible){
        const item=add(select,'option','第 '+n+' 页'+(n===p.number?' · 起始页':'')+(r.changed_pages.includes(n)?' · 有变化':' · 无变化'));
        item.value=n;item.selected=n===d.number;
      }
      select.onchange=()=>{const n=Number(select.value);select.value=String(d.number);show(n,d.mono)};
      if(r.changed_pages.length>1||r.changed_pages.length===1&&!r.changed){
        const next=r.changed_pages.find(x=>x>d.number)||r.changed_pages[0];
        button(top,'下一张',()=>show(next,d.mono)).title='下一张有变化的图';
      }
    }else add(top,'small','第 '+d.number+' 页');
    const tip=impact&&impactTip(impact,d);
    if(tip){
      const flag=add(main,'div',null,'try-switch');
      add(flag,'small',tip.text);
      const target=(d.mono===tip.mono?'':tip.mono?'灰度 · ':'彩色 · ')+'第 '+tip.number+' 页';
      button(flag,'查看'+target,()=>show(tip.number,tip.mono));
    }
    const tabs=add(main,'div',null,'try-tabs'),modes=add(tabs,'div',null,'try-modes');
    modes.setAttribute('role','group');modes.setAttribute('aria-label','图面版本');
    const home=button(tabs,'全图',()=>zoom(.5,.5,1));
    const stage=add(main,'div',null,'try-stage');
    const paper=add(stage,'div',null,'try-paper');
    const base=add(paper,'div',null,'try-base');
    const left=add(base,'img');left.draggable=false;left.alt='当前图';left.src=response.before;
    const mask=add(paper,'div',null,'try-mask');
    const right=add(mask,'img');right.draggable=false;right.alt='试用图';right.src=response.after;
    const split=add(paper,'div',null,'try-split');
    const caption=add(main,'div',null,'try-pair-label');
    add(caption,'strong','当前');add(caption,'strong','试用');
    const bar=add(main,'div',null,'try-slider');
    add(bar,'small','当前');
    const range=add(bar,'input');range.type='range';range.min='0';range.max='100';range.value='50';
    range.setAttribute('aria-label','当前图和试用图的分界位置');
    add(bar,'small','试用');
    const guide=add(main,'small','点图放大，再点还原。','try-guide');
    const spots=add(rail,'div',null,'try-spots');
    if(r.layers.length)add(spots,'strong','查看变动位置');
    const links=[];
    let scale=1,tx=0,ty=0,drag=null,selected=null,position=0;
    function paint(){
      const transform='translate('+(tx*100).toFixed(5)+'%,'+(ty*100).toFixed(5)+'%) scale('+scale+')';
      for(const img of [left,right])img.style.transform=transform;
    }
    function zoom(x,y,n,link){
      scale=n;tx=offset(x,n);ty=offset(y,n);paint();
      selected=link;home.disabled=n===1;
      guide.textContent=n===1?'点图放大，再点还原。':'放大 '+n+' 倍 · 拖动平移，点图还原。';
      paper.classList.toggle('try-zoom',n>1);
      for(const item of links){
        const on=item.b===link;
        item.b.setAttribute('aria-pressed',String(on));
        item.b.textContent=item.title+(on&&item.size>1?' · '+(item.sample?'示例 ':'')+(position+1)+'/'+item.size:'');
      }
    }
    unzoom=()=>{if(scale<=1)return false;zoom(.5,.5,1);return true;};
    paper.onpointerdown=e=>{
      if(!e.isPrimary||e.button!==0||drag)return;
      drag={id:e.pointerId,x:e.clientX,y:e.clientY,tx,ty,moved:false};
      paper.setPointerCapture?.(e.pointerId);
    };
    paper.onpointermove=e=>{
      if(drag?.id!==e.pointerId)return;
      const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
      if(!drag.moved&&Math.hypot(dx,dy)<4)return;
      drag.moved=true;
      if(scale<=1)return;
      const bounds=base.getBoundingClientRect();
      if(bounds.width&&bounds.height){
        tx=Math.max(1-scale,Math.min(0,drag.tx+dx/bounds.width));
        ty=Math.max(1-scale,Math.min(0,drag.ty+dy/bounds.height));paint();
      }
    };
    paper.onlostpointercapture=paper.onpointercancel=e=>{if(drag?.id===e.pointerId)drag=null};
    paper.onpointerup=e=>{
      if(drag?.id!==e.pointerId)return;
      const moved=drag.moved;drag=null;
      if(moved||unzoom())return;
      const rect=base.getBoundingClientRect();
      if(!rect.width||!rect.height)return;
      let x=(e.clientX-rect.left)/rect.width;
      if(view==='pair'&&x>=1)x-=1;
      zoom(x,(e.clientY-rect.top)/rect.height,view==='pair'?6:4);
    };
    for(const row of r.layers){
      const points=(row.points||[row.at]).filter(at=>Array.isArray(at)&&at.length===2&&at.every(Number.isFinite));
      if(!points.length)continue;
      const title=row.label+' · '+row.count+' 处';
      const b=button(spots,title,()=>{
        position=b===selected?(position+1)%points.length:0;
        choose('pair');
        const [x,y]=points[position];
        zoom(x/420,y/297,8,b);
        if(box.clientWidth<760)content.scrollTop=0;
      });
      b.title='点击定位'+(points.length>1?'，再次点击切换位置。最多列出 64 处。':'。');
      links.push({b,title,size:points.length,sample:points.length<row.count});
    }
    const choose=mode=>{
      view=mode;
      for(const b of modes.children)b.setAttribute('aria-pressed',String(b.dataset.mode===view));
      bar.hidden=split.hidden=view!=='split';caption.hidden=view!=='pair';
      paper.classList.toggle('try-pair',view==='pair');
      const v=view==='before'?100:view==='split'?Number(range.value):0;
      mask.style.clipPath='inset(0 0 0 '+v+'%)';split.style.left=v+'%';
      range.setAttribute('aria-valuetext','左侧当前 '+v+'%，右侧试用 '+(100-v)+'%');
    };
    for(const [mode,label] of [['before','当前'],['after','试用'],['pair','并排'],['split','滑动']]){
      const b=button(modes,label,()=>choose(mode));b.dataset.mode=mode;
    }
    range.oninput=()=>choose('split');
    choose('after');zoom(.5,.5,1);
    await Promise.all([left.decode(),right.decode()]);
  }
  async function compare(display={number:0,mono:doc.mono}){
    if(!live()||working)return;
    const text=textarea.value;
    if(!text.trim()){message('请粘贴单份样式，或先选一个示例。',true);textarea.focus();return;}
    if(text.length>limit||new TextEncoder().encode(text).length>limit){
      message('单份样式超过 58 KiB。请只保留需要调整的字段。',true);return;
    }
    const mark=++serial;
    prepared=null;chosen='';
    workingState(true);message('正在比较本册同图种页面…');
    try{
      const response=await api.check(text,display);
      if(!live()||mark!==serial)return;
      const r=response.result,allowed=r.assessment.applicable;
      const fragment=document.createDocumentFragment();
      const main=add(fragment,'div',null,'try-main');
      const rail=add(fragment,'div',null,'try-rail');
      const impact=allowed&&Object.hasOwn(r,'impact')?impactData(doc,r):null;
      if(allowed)await picture(r,main,rail,response,impact);
      if(!live()||mark!==serial)return;
      summary(r,rail,impact);
      result.replaceChildren(fragment);
      prepared=response;chosen=text;message('');
      result.classList.toggle('try-rejected',!allowed);
      box.classList.toggle('try-wide',allowed);
      form.hidden=proceed.hidden=true;result.hidden=edit.hidden=false;
      use.hidden=!allowed;use.disabled=!allowed||!r.changed;
      content.scrollTop=0;if(discard.hidden)edit.focus({preventScroll:true});
    }catch(e){
      if(!done&&mark===serial){
        if(!result.hidden){
          workingState(false);
          if(!discard.hidden){discard.hidden=true;content.inert=footer.inert=false;}
          input();
        }
        message(e?.message||'试用失败，请核对本页样式。',true);
      }
    }finally{
      if(!done&&mark===serial){
        workingState(false);
        if(!live()){message('原图已变动，请关闭本次试用。',true);proceed.disabled=use.disabled=true;}
      }
    }
  }
  box.addEventListener('cancel',e=>{e.preventDefault();escape();});
  box.addEventListener('close',()=>{if(!done)close();});
  api.owner.addEventListener('close',close);
  try{box.showModal();textarea.focus();}catch(e){close();throw e;}
}
global.CadTrial=Object.freeze({choices,offset,describe,impactData,impactTip,open});
})(window);
