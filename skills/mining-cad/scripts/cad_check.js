// The checklist is passive. Sources are copyable text, never auto-opened in the host.
(function(global){
'use strict';
const names={attention:'待核',manual:'人工',difference:'差异',observed:'图面'};
const modes={facts:'本页',rules:'条款',sources:'来源'};
function summary(doc){
  const n=doc.facts.filter(x=>x.state==='attention').length;
  const different=doc.facts.filter(x=>x.state==='difference').length;
  return n?n+' 项待核':different?different+' 项样式差异':'需人工复核';
}
function match(doc,family,mono){
  return doc?.schema==='mining-cad-check/1'&&doc.mono===mono&&doc.page_family===family&&
    (doc.sheet===family||doc.sheet==='REPORT'&&['OTHER','PLAN','SECTION','LEVEL','BENCH','BLOCK_PLAN','BLOCK_SECTION'].includes(family))&&
    Array.isArray(doc.facts)&&Array.isArray(doc.rules)&&typeof doc.sources==='object'&&doc.sources!==null&&
    doc.rules.every(r=>r?.id&&Object.hasOwn(doc.sources,r.source))&&
    doc.facts.every(f=>Object.hasOwn(names,f?.state)&&doc.rules.some(r=>r.id===f.rule));
}
function scopeInfo(doc){
  const p=doc?.page;
  if(!p||p.scope!=='family'||![p.number,p.total,p.family_count].every(v=>Number.isSafeInteger(v)&&v>=1&&v<=p.total)||p.total>512)return;
  return {number:p.number,total:p.total,family_count:p.family_count,scope:'family'};
}
function exchange(doc,compact=false){
  // No drawing, names, geometry, user text, ticket or library is included.
  return JSON.stringify({schema:doc.schema,sheet:doc.sheet,label:doc.label,version:doc.version,mono:doc.mono,
    verified_on:doc.verified_on,scope:doc.scope,page_family:doc.page_family,page:scopeInfo(doc),
    limits:doc.limits,reference:doc.reference,width_unit:doc.width_unit,
    facts:doc.facts,rules:doc.rules,sources:doc.sources,editable:doc.editable,road_metrics:doc.road_metrics,vent_metrics:doc.vent_metrics,
    lookup:{tool:'cad_standards',arguments:{sheet:doc.sheet}},preview_tool:'cad_style_preview',
    assess_tool:'cad_style_assess',
    instructions:'核对本页可调项、原笔画及同步覆盖。按 editable.example 提交单组 JSON，只写拟改字段。看 editable.legend.family_sync。表中只含本页参数，其他同组页请查试用中的逐页影响。标出人工待核项。可调用 cad_style_assess，最终效果在工作台试用。未经确认不保存。'},null,compact?0:2);
}
// The object brief is a small self-contained request for a chat assistant.
// Use only the server's sanitized checklist, never editor names or drawing text.
function targets(doc){
  const e=doc.editable,rows=[];
  if(!e?.values||!e.frame?.fields||!e.legend?.items)return rows;
  function put(scope,key,title,row){
    const fields=row.fields||Object.keys(row.base||{});
    if(fields.length)rows.push({scope,key,title,row,fields});
  }
  for(const [key,row] of Object.entries(e.layers))put('layers',key,'图层 · '+row.label,row);
  put('frame','','图框',e.frame);
  put('legend','','图例 · 通用',e.legend);
  for(const [key,row] of Object.entries(e.legend.items))put('legend',key,'图例 · '+row.label,row);
  return rows;
}
function brief(doc,item){
  const {key,scope,title,row:r,fields}=item,e=doc.editable,p=scopeInfo(doc),body=[],json=JSON.stringify;
  const data=!key?{}:scope==='legend'?{items:{[key]:{}}}:{[key]:{}};
  const max=key&&scope==='legend'?e.size_max.legend_item:e.size_max.default;
  const options={};
  for(const k of fields){
    if(k==='items')continue;
    const v=e.values[k];
    options[k]=k==='sync'?[false,true]:e.text_limits[k]?'文字最多 '+e.text_limits[k]+' 字':
      k==='size'?v.filter(x=>x<=max):v||'#rrggbb';
  }
  body.push('请按我附上的要求调整矿山工作台样式。没写具体改动时请先问我。',
    doc.sheet+' '+doc.label+' | '+title+(key?' '+key:'')+' | '+(doc.mono?'灰度':'彩色')+
      (p?' | 第 '+p.number+' 页，涉及同类图 '+p.family_count+' 页':'')+'。');
  if(scope==='layers')body.push('按图层修改，可能影响多个图元。');
  if(!p||p.family_count>1)body.push('核对表只说明本页。要知道其他页的实际变化，请先试用并复制「逐页影响」。');
  if(doc.sheet==='REPORT')body.push('当前报告图分组 '+doc.page_family+'。');
  const note=(label,x)=>{if(x&&Object.keys(x).length)body.push(label+' '+json(x));};
  note('当前明确设置（隐去文字）',r.style);
  note('预览及 PDF 纸面',r.paper);note('DXF 纸面',r.dxf);
  if(r.dxf_delta?.length)body.push('PDF 和 DXF 有差异的字段 '+r.dxf_delta.join('、')+'。');
  if(r.mixed||r.dxf_mixed)body.push('null 表示多种画法，统一前先确认。');
  if(r.approximate?.length)body.push('原始笔画可能不在可选档位中。不要把近似值写回。');
  if(r.overrides){
    note('由图例接管的字段',r.overrides);
    body.push('all 表示完全接管，partial 表示部分。涉及这些字段时请先提醒我切换到对应图例，勿擅自解除同步。');
  }
  if(scope==='legend'&&key&&fields.includes('sync')){
    body.push(r.style?.sync?'已同步。改画笔会改主图，关闭同步也可能改变主图，请先确认。':'当前未同步。未经要求请勿开启同步。');
    note('当前接管',r.controls);
  }
  if(scope==='legend'&&key&&!fields.includes('sync')&&(!p||p.family_count>1)&&
      fields.some(k=>['color','width','dash','symbol','point','fill'].includes(k))){
    const linked=e.legend.family_sync;
    if(!Array.isArray(linked))body.push('本页未开放同步，其他页是否联动待核。');
    else if(linked.includes(key))body.push('同组图例已开启同步。本页缺少相应主图笔画。仅改图例画笔也可能改变其他页的主图。');
  }
  const ref=key&&(scope==='layers'||r.style?.sync)&&doc.reference?.[key];
  if(ref)note('工作台参考，可按项目调整',ref);
  const links=doc.style_reviews;
  if(links){
    const ids=[...links.sheet,...(links.scope[scope]||[]),...fields.flatMap(k=>links.field[k]||[])];
    const rules=[...new Set(ids)].map(id=>doc.rules.find(v=>v.id===id)).filter(Boolean);
    for(const rule of rules.slice(0,4))body.push(rule.source+' '+rule.clause+' · '+rule.title+(rule.evidence?'（'+rule.evidence+'）':'')+'。'+rule.text);
  }
  body.push('按项目核实适用条款，保留缺测及安全提示，不作合规结论。');
  note('仅可选用',options);
  if('width' in options){
    body.push('width 单位 0.01 mm，例如 0.35 mm 填 35。');
    if(doc.road_metrics?.series)note('GB 50162-92 第 2.4.1 条线宽系列（同单位，须另查可选范围）',doc.road_metrics.series);
  }
  if('size' in options||'point' in options)body.push('size 和 point 以百分比计。');
  body.push('请仅返回一份可粘贴到「试用样式」的 JSON，只填要改的字段，不保存或导出。格式如下',
    json({schema:e.preset_schema,scope,name:doc.sheet+' 样式建议',data}));
  return body.join('\n');
}
function create(host,api){
  if(!host)return null;
  let data=null,dirty=false,mode='facts',expanded=false,subject='',revision=0,openBrief=null;
  function add(parent,tag,text,cls){
    const e=document.createElement(tag);
    if(text)e.textContent=text;
    if(cls)e.className=cls;
    parent.append(e);return e;
  }
  function button(parent,text,fn,cls){
    const b=add(parent,'button',text,cls||'framed');b.type='button';b.onclick=fn;return b;
  }
  function field(parent,url,label){
    const i=add(parent,'input');i.type='text';i.setAttribute('aria-label',label);
    i.value=url;i.readOnly=true;i.onclick=()=>i.select();
  }
  function facts(body){
    const token=revision;
    if(dirty){
      add(body,'div','样式已变更。更新预览或还原修改后，再查本页结果。','cc-intro');
      return;
    }
    for(const level of ['attention','difference','manual','observed']){
      for(const f of data.facts){
        if(f.state!==level)continue;
        const row=add(body,'div','','cc-row cc-'+level),head=add(row,'div','','cc-head');
        add(head,'span',names[level],'cc-state');
        add(head,'strong',f.label);
        if(f.ref)button(head,'调整',()=>{if(token===revision&&!dirty&&api.active()&&!api.busy())api.edit(f.ref);},'link cc-adjust')
          .setAttribute('aria-label','调整'+f.label);
        add(row,'div',f.value);
      }
    }
  }
  function rules(body){
    const field=add(body,'input',null,'cc-filter');
    field.type='search';field.maxLength=64;field.placeholder='查本页条款、标准号、关键词';
    field.setAttribute('aria-label',field.placeholder);
    const clean=x=>x.normalize('NFKC').toLowerCase().replaceAll(' ','').replaceAll('—','-');
    const entries=[];
    const count=add(body,'small');count.setAttribute('aria-live','polite');
    const first=r=>r.id.startsWith('road-')||r.id.startsWith('vent')||r.id.startsWith('mine')||r.id==='pit';
    for(const r of data.rules.slice().sort((a,b)=>Number(first(b))-Number(first(a)))){
      const row=add(body,'div','','cc-row');
      add(row,'strong',r.title);
      add(row,'small',r.source+' · '+r.clause+(r.evidence?' · '+r.evidence:''));
      add(row,'div',r.text);
      const values=[r.source,data.sources[r.source]?.label,r.id,r.title,r.clause,r.text,...(r.keywords||[])];
      entries.push([row,clean(values.join(' | '))]);
    }
    field.oninput=()=>{
      const terms=field.value.trim().split(/\s+/).map(clean);
      let n=0;
      for(const [node,text] of entries){
        node.hidden=!terms.every(t=>!/(?:^|[^非])煤矿|煤炭矿井|50593/.test(t)&&text.includes(t));
        if(!node.hidden)n++;
      }
      count.textContent=n?n+' 项 · 仅查当前图种':'没有匹配项，请缩短搜索词。';
    };
    field.value='';field.oninput();
  }
  function sources(body){
    for(const [id,s] of Object.entries(data.sources)){
      const row=add(body,'details','','cc-doc');
      add(row,'summary',id);
      add(row,'strong',s.label);
      add(row,'div',s.scope);
      add(row,'small',s.level);
      field(row,s.url,id+' 来源地址');
      for(const ref of s.references||[]){
        add(row,'small',ref.clause);field(row,ref.url,id+' '+ref.clause);
      }
    }
    add(body,'small','点击地址即可选中，复制到浏览器查阅。');
  }
  function render(){
    const token=++revision;openBrief=null;
    host.replaceChildren();
    if(!data){host.hidden=true;return;}
    host.hidden=false;
    const box=add(host,'details','','cc-box');
    const title=add(box,'summary');
    add(title,'strong','出图核对');
    add(title,'span',dirty?'需更新预览':summary(data),dirty||data.facts.some(f=>f.state==='attention')?'cc-alert':'');
    box.open=expanded;
    box.ontoggle=()=>{
      if(revision!==token)return;
      if(!expanded&&box.open&&api.active())box.scrollIntoView({block:'start',inline:'nearest'});
      expanded=box.open;
    };
    add(box,'div',data.sheet+' · '+data.label+' · '+(data.mono?'灰度':'彩色'),'cc-intro');
    const p=scopeInfo(data);
    if(p)add(box,'small','第 '+p.number+' / '+p.total+' 页 · 本组样式按图种套用，本册有 '+p.family_count+' 张同类图。','cc-pages');
    add(box,'small',data.scope,'cc-scope');
    if(api.trial&&p&&!dirty){
      const row=add(box,'div','','cc-try');
      button(row,'试用样式',()=>{
        if(token===revision&&!dirty&&api.active()&&!api.busy())api.trial(data);
      },'framed cc-open-trial');
      add(row,'small','粘贴单份 JSON，对照修改前后');
    }
    const tabs=add(box,'div','','cc-tabs'),body=add(box,'div','','cc-body');
    const paint=()=>{
      body.replaceChildren();
      for(const b of tabs.children)b.setAttribute('aria-pressed',String(b.dataset.mode===mode));
      ({facts,rules,sources})[mode](body);
    };
    for(const [k,name] of Object.entries(modes))button(tabs,name,()=>{mode=k;paint();},'cc-tab').dataset.mode=k;
    paint();
    add(box,'small','资料核对日 '+data.verified_on+'。样式参考值不作合规结论，按项目核对适用版本。','cc-note');
    if(dirty)return;
    const wrap=add(box,'details','','cc-share');
    add(wrap,'summary','供 AI 复核');
    const options=targets(data);
    let chosen=null,serial=0;
    const select=add(wrap,'select',null,'cc-choose');
    select.setAttribute('aria-label','选择给 AI 复核的内容');
    add(select,'option','整页 · 核对 JSON').value='';
    options.forEach((o,i)=>{add(select,'option',o.title+(o.key?' · '+o.key:'')).value=String(i);});
    select.hidden=!options.length;
    const links=add(wrap,'div','','cc-links');
    const area=add(wrap,'textarea');area.readOnly=true;area.rows=6;
    const current=()=>token===revision&&!dirty&&api.active();
    const ask=ref=>{
      if(!ref||!current())return false;
      const index=options.findIndex(x=>x.scope===ref[0]&&x.key===ref[1]);
      if(index<0)return false;
      select.value=String(index);change();
      return true;
    };
    const copy=button(wrap,'复制核对表',async()=>{
      if(!current()||api.busy())return;
      const stamp=++serial,content=chosen?brief(data,chosen):exchange(data,true);
      try{
        await navigator.clipboard.writeText(content);
        if(current()&&stamp===serial)copy.textContent='已复制'+(chosen?'本项提问':'核对表');
      }catch{
        if(!current()||stamp!==serial)return;
        area.value=content;area.focus();area.select();copy.textContent='已选中，请按 Ctrl+C';
      }
    });
    const all=button(wrap,'整页 JSON',()=>{if(current()){select.value='';change();}},'link');
    function change(){
      ++serial;
      chosen=select.value?options[Number(select.value)]:null;
      links.replaceChildren();all.hidden=!chosen;
      copy.textContent=chosen?'复制「'+(chosen.row.label||chosen.title)+'」提问':'复制核对表';
      area.setAttribute('aria-label',chosen?'本项 AI 提问':'本页核对 JSON');
      area.value=chosen?brief(data,chosen):exchange(data);
      if(!chosen)return;
      const r=chosen.row;
      if(r.overrides){
        add(links,'small','部分画笔由图例控制，直接改图层可能不生效。');
        for(const k of new Set(Object.values(r.overrides).flatMap(x=>x.keys))){
          const label=data.editable.legend.items[k]?.label;
          if(label)button(links,'改问图例 · '+label,()=>ask(['legend',k]),'link');
        }
      }
      if(r.style?.sync)add(links,'small','图例已同步。调整画笔或关闭同步均可能改变主图。');
      add(links,'small','复制后附上改动要求。返回的单组 JSON 可在「试用样式」里对照。');
    }
    select.onchange=()=>{if(current())change();};
    change();
    wrap.ontoggle=()=>{
      if(!wrap.open||!current())return;
      if(!chosen)ask(api.selection?.());
      wrap.scrollIntoView({block:'nearest'});
    };
    openBrief=ref=>{
      if(!current()||api.busy()||!ask(ref))return false;
      expanded=box.open=wrap.open=true;
      select.focus({preventScroll:true});
      wrap.scrollIntoView({block:'nearest'});
      return true;
    };
  }
  return {
    ask:ref=>!!openBrief?.(ref),
    reset(){data=null;dirty=false;render();},
    pending(v){if(data&&dirty!==v){dirty=v;render();}},
    ready(doc,family,mono){
      try{
        if(!match(doc,family,mono))throw Error();
        if(subject!==doc.sheet){mode='facts';subject=doc.sheet;}
        data=doc;dirty=false;render();
      }catch{
        ++revision;data=null;host.replaceChildren();host.hidden=false;host.textContent='本页核对表不可用，请核对工作台和规则库版本。';
      }
    }
  };
}
global.CadCheck=Object.freeze({create,match,summary,exchange,scopeInfo,targets,brief});
})(window);
