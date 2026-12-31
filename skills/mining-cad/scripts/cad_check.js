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
function exchange(doc){
  // No drawing, names, geometry, user text, ticket or library is included.
  return JSON.stringify({schema:doc.schema,sheet:doc.sheet,label:doc.label,version:doc.version,mono:doc.mono,
    verified_on:doc.verified_on,scope:doc.scope,page_family:doc.page_family,
    limits:doc.limits,reference:doc.reference,width_unit:doc.width_unit,
    facts:doc.facts,rules:doc.rules,sources:doc.sources,editable:doc.editable,
    lookup:{tool:'cad_standards',arguments:{sheet:doc.sheet}},preview_tool:'cad_style_preview',
    instructions:'核对适用范围和可调字段。输出拟改样式、变动及人工待核项。无 MCP 时，按 editable.example 结构生成单条样式 JSON 供工作台检查。未经确认不保存。'},null,2);
}
function create(host,api){
  if(!host)return null;
  let data=null,dirty=false,mode='facts',expanded=false,subject='',revision=0;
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
    const first=r=>r.id.startsWith('road-')||r.id.startsWith('vent')||r.id.startsWith('mine')||r.id==='pit';
    for(const r of data.rules.slice().sort((a,b)=>Number(first(b))-Number(first(a)))){
      const row=add(body,'div','','cc-row');
      add(row,'strong',r.title);
      add(row,'small',r.source+' · '+r.clause);
      add(row,'div',r.text);
    }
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
    const token=++revision;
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
    add(box,'small',data.scope,'cc-scope');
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
    add(wrap,'small','含比例、图层、颜色、图面参数、数量及核对结果。隐去工程名及自填文字。先查看，再按需复制。不会自动发送。');
    wrap.ontoggle=()=>{if(wrap.open&&token===revision&&api.active())wrap.scrollIntoView({block:'nearest'});};
    const area=add(wrap,'textarea');area.readOnly=true;area.value=exchange(data);area.rows=6;
    area.setAttribute('aria-label','本页核对 JSON');
    const copy=button(wrap,'复制核对表',async()=>{
      if(token!==revision||dirty||!api.active()||api.busy())return;
      try{
        await navigator.clipboard.writeText(area.value);
        if(revision===token)copy.textContent='已复制';
      }catch{
        if(token!==revision||!api.active())return;
        area.focus();area.select();copy.textContent='已选中，请按 Ctrl+C';
      }
    });
  }
  return {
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
global.CadCheck=Object.freeze({create,match,summary,exchange});
})(window);
