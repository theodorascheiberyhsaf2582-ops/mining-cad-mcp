// A single named preset crosses machines. All file reads are checked before a save.
(function(global){
'use strict';
const types={frame:'图框',legend:'图例',layers:'图层'};
const captions={color:'线色',fill:'填充',accent:'强调色',panel:'分栏',textColor:'字色',
  width:'线宽',symbol:'点形',point:'点大小',dash:'线型',weight:'字形',size:'字号',
  border:'外框',heading:'标题',sample:'线样',reference:'编号',banner:'附注',label:'名称',sync:'同步主图'};
const values={circle:'圆形',square:'方形',diamond:'菱形',cross:'十字形',dash:'虚线',dot:'点线',
  axis:'点划线',solid:'实线',regular:'常规',bold:'加粗',single:'单框',double:'双框',corner:'角标框',
  short:'短',normal:'标准',long:'长'};
const letters=new Set(['heading','label','reference','banner']);
const fold=v=>String(v).normalize('NFC').toUpperCase().toLowerCase().normalize('NFC');
const clean=v=>String(v).trim().normalize('NFC');
const color=v=>typeof v==='string'&&/^#[0-9a-f]{6}$/i.test(v);
const bound=58*1024;

function unique(base,items){
  const used=new Set(items.map(x=>fold(x.name)));
  if(!used.has(fold(base)))return base;
  for(let i=2;i<=items.length+2;i++){
    const suffix=' ('+i+')';
    const candidate=Array.from(base).slice(0,40-suffix.length).join('').trimEnd()+suffix;
    if(!used.has(fold(candidate)))return candidate;
  }
  return '';
}

function rowsOf({scope,data}){
  const rows=[];
  if(scope!=='layers'){
    const general=Object.fromEntries(Object.entries(data).filter(([k])=>k!=='items'));
    if(Object.keys(general).length)rows.push([scope==='legend'?'图例整体':'图框',general]);
  }
  if(scope!=='frame')rows.push(...Object.entries(scope==='legend'?data.items||{}:data));
  return rows;
}
function countStyle(item){
  const rows=rowsOf(item);
  const text=[['样式名',item.name]];
  let marks=0,fields=0;
  for(const [id,row] of rows){
    let visible=false;
    for(const [k,v] of Object.entries(row)){
      fields++;
      if(letters.has(k))text.push([id+' · '+captions[k],v]);
      else if(k!=='sync'||v===false)visible=true;
    }
    if(visible)marks++;
  }
  return {text,rows,marks,fields};
}
function format(k,v){
  if(k==='width')return (Number(v)/100).toFixed(2)+' mm';
  if(k==='point'||k==='size')return v+'%';
  if(k==='sync')return v?'开':'关';
  return !letters.has(k)&&Object.hasOwn(values,v)?values[v]:String(v);
}
function el(tag,cls='',txt){
  const node=document.createElement(tag);
  if(cls)node.className=cls;
  if(txt!=null)node.textContent=txt;
  return node;
}
function btn(id,label,cls='framed'){
  const b=el('button',cls,label);
  b.type='button';b.dataset.styleFile=id;
  return b;
}
function mark(row){
  const tag=el('span','ct-preview');
  const stroke=color(row.color)?row.color:'#23565b';
  if(row.dash||!row.symbol&&!row.point&&(row.width||row.color)){
    const line=el('i','ct-line');
    const widths={solid:'',dash:'6 3',dot:'1 3',axis:'8 3 1 3'};
    const d=Object.hasOwn(widths,row.dash)?widths[row.dash]:'';
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    const path=document.createElementNS(svg.namespaceURI,'path');
    svg.setAttribute('viewBox','0 0 44 12');
    path.setAttribute('d','M1 6H43');path.setAttribute('stroke',stroke);
    path.setAttribute('stroke-width',String(Math.max(1,(row.width||20)*.04)));
    if(d)path.setAttribute('stroke-dasharray',d);
    svg.append(path);line.append(svg);tag.append(line);
  }
  if(row.symbol||row.point){
    const dot=el('i','ct-dot',({circle:'●',square:'■',diamond:'◆',cross:'✚'})[row.symbol]||'●');
    dot.style.color=stroke;
    dot.style.fontSize=Math.round(12*(row.point||100)/100)+'px';
    tag.append(dot);
  }
  tag.setAttribute('aria-hidden','true');
  return tag;
}
function card(item,open=false){
  const c=countStyle(item),d=el('details','ct-card'),sum=el('summary');
  const title=el('span','',item.name+' · '+c.fields+' 项');
  sum.append(title);
  const uniqueColors=new Set();
  for(const [,row] of c.rows)for(const [k,v] of Object.entries(row))if(!letters.has(k)&&color(v))uniqueColors.add(v);
  const strip=el('span','ct-strip');
  for(const v of [...uniqueColors].slice(0,5)){
    const sw=el('i','ct-ink');sw.style.backgroundColor=v;sw.title=v;strip.append(sw);
  }
  sum.append(strip);d.append(sum);
  d.append(el('small','','只列出这份'+types[item.scope]+'样式的保存值。彩色保存，灰度出图时再转换。'));
  const part=el('div','ct-list');part.tabIndex=0;
  part.setAttribute('aria-label','样式明细');
  for(const [key,row] of c.rows){
    const entry=el('div','ct-group'),top=el('div','ct-top');
    top.append(el('b','',key),mark(row));entry.append(top);
    for(const [k,v] of Object.entries(row)){
      const pair=el('div','ct-row'),val=el('span','',format(k,v));
      if(color(v)&&!letters.has(k)){
        const sw=el('i','ct-ink');sw.style.backgroundColor=v;val.prepend(sw);
      }
      pair.append(el('span','',captions[k]||k),val);entry.append(pair);
    }
    part.append(entry);
  }
  d.append(part);d.open=open;
  return d;
}

function mount(root,ctx){
  const {scope,library,current,service,alive,imported}=ctx;
  if(!library||!Object.hasOwn(types,scope)||!Array.isArray(library.items)||root.querySelector('.ct-root'))return;
  const list=library.items.filter(row=>row.scope===scope);
  const box=el('div','ct-root'),tools=el('div','ct-tools');
  const show=btn('export','导出样式'),read=btn('import','导入样式');
  const area=el('div','ct-body'),notice=el('div','ct-status');
  notice.setAttribute('role','status');notice.hidden=true;area.hidden=true;
  let mode='',seq=0,writing=false;
  if(current){
    box.append(card(current));
    tools.append(show);
  }
  tools.append(read,el('small','',list.length+' / 24'));
  box.append(tools,area,notice);root.append(box);
  function say(message='',err=false){
    notice.textContent=message;notice.hidden=!message;
    notice.classList.toggle('ca-error',err);
    if(err&&message.includes('另一窗口')){
      const retry=btn('refresh','刷新样式库');
      retry.onclick=()=>{
        if(!writing&&alive())root.querySelector('[data-ink-action=reload]')?.click();
      };
      notice.append(el('small','','刷新后请按新列表重新选择。'),retry);
    }
  }
  function lock(flag){
    writing=flag;
    for(const button of [show,read])button.disabled=flag;
    box.setAttribute('aria-busy',String(flag));
  }
  function output(){
    const {text,marks}=countStyle(current);
    const intro=el('small','','默认只导出本条外观，用「'+types[scope]+'样式」代替样式名。');
    if(scope==='legend'&&current.data.items){
      intro.textContent+='文件中未指定同步的条目沿用目标设置。';
      if(Object.values(current.data.items).some(r=>r.sync===false))
        intro.textContent+='保留明确关闭的同步设置，套用后相应图例不再覆盖主图。';
    }
    const label=el('label','ct-include');
    const keep=el('input');keep.type='checkbox';keep.dataset.fileText='';
    label.append(keep,el('span','','带上原名和以下文字'));
    const texts=el('div','ct-words');
    for(const [key,v] of text){
      const pair=el('div','ct-row');
      pair.append(el('span','',key),el('span','',v));texts.append(pair);
    }
    const result=el('div','ct-result'),save=btn('write','生成 JSON','primary');
    const description=el('small');
    function toggle(){
      say();result.replaceChildren();
      texts.classList.toggle('ct-on',keep.checked);
      save.disabled=!marks&&!keep.checked;
      description.textContent=keep.checked?'文字也会写入文件，分享前请核对。':
        marks?'保留 '+marks+' 组外观。文件写入当前工作区的「工作台导出」。':'这份样式只有文字。勾选保留文字后才能导出。';
    }
    keep.onchange=toggle;toggle();
    save.onclick=async()=>{
      if(writing||!alive()||save.disabled)return;
      const include=keep.checked;
      lock(true);save.disabled=keep.disabled=true;say('正在生成样式文件…');result.replaceChildren();
      try{
        const r=await service({op:'file_save',scope,name:current.name,include_text:include,revision:library.revision});
        if(!alive())return;
        if(!r?.ok||typeof r.file!=='string'||r.include_text!==include)throw Error('未收到文件位置，请先核对导出目录。');
        const field=el('input');
        field.type='text';field.readOnly=true;field.value=r.file;field.setAttribute('aria-label','样式文件路径');
        field.onclick=()=>field.select();
        const copy=btn('select','选中路径');
        copy.onclick=()=>{field.focus();field.select();say('按 Ctrl+C 复制文件路径。')};
        const links=el('div','ct-tools');links.append(copy);
        if(r.desktop){
          const open=btn('open','打开目录');
          open.onclick=async()=>{
            if(!alive()||writing)return;
            try{await service({op:'file_folder'})}catch(err){say(err.message||'请按路径查看。',true)}
          };
          links.append(open);
        }
        result.append(field,links);
        say('已导出一份'+types[scope]+'样式。'+(include?'文件含自定义文字。':'文件不含原名和自定义文字。'));
      }catch(err){if(alive())say(err.message||'样式导出失败。',true)}
      finally{lock(false);save.disabled=keep.disabled=false}
    };
    area.append(intro,label,texts,description,save,result);
  }
  function input(){
    const text=el('textarea'),paste=el('details','ct-paste');
    text.rows=3;text.placeholder='在这里粘贴单份样式的 JSON 内容';text.spellcheck=false;text.maxLength=bound;
    text.setAttribute('aria-label','粘贴样式 JSON');
    const file=el('input'),pick=btn('choose','选择 JSON 文件');
    file.type='file';file.accept='.json,application/json';file.hidden=true;
    const inspect=btn('check','检查内容'),result=el('div','ct-import');
    paste.append(el('summary','','粘贴样式内容'),text,inspect);
    const intro=el('small','','只导入独立的'+types[scope]+'样式。核对后另存，不会更改当前图纸。');
    area.append(intro,pick,file,paste,result);
    const full=list.length>=24;
    if(full){
      say('已保存 24 份'+types[scope]+'样式。先整理这个类别，再导入新样式。',true);
      pick.disabled=true;paste.hidden=true;return;
    }
    const ready=id=>id===seq&&alive()&&mode==='import';
    function reset(){
      ++seq;result.replaceChildren();say();
      return seq;
    }
    text.oninput=reset;
    text.onkeydown=e=>{if(e.key==='Enter'||e.key===' ')e.stopPropagation()};
    pick.onclick=()=>{if(alive()&&!writing){file.value='';file.click()}};
    file.onchange=async()=>{
      const f=file.files?.[0];
      if(!f||writing||!alive())return;
      const id=reset();text.value='';
      try{
        if(f.size>bound||!f.size)throw Error('文件为空或超过 58 KiB。');
        if(!/\.json$/i.test(f.name))throw Error('请选择样式 JSON 文件。');
        const data=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer());
        if(ready(id))await check(data,id);
      }catch(err){
        if(ready(id))say(err instanceof TypeError?'请使用 UTF-8 编码的样式 JSON 文件。':err.message,true);
      }
    };
    inspect.onclick=()=>{if(!writing&&alive())check(text.value,reset())};
    async function check(data,id){
      try{
        if(!data.trim()||new TextEncoder().encode(data).length>bound)
          throw Error('请粘贴完整的样式 JSON 内容，最多 58 KiB。');
        if(new TextEncoder().encode(JSON.stringify(data)).length>60*1024)
          throw Error('文件中的格式字符过多，请使用原始样式文件。');
        say('正在核对格式和可打印文字…');
        const item=await service({op:'file_read',scope,text:data});
        if(!ready(id))return;
        if(!item?.ok||item.scope!==scope||typeof item.name!=='string'||!item.data)throw Error('无法核对样式，请重新导出。');
        const label=el('label','ct-label','另存为'),name=el('input'),commit=btn('commit','确认导入','primary');
        name.type='text';name.autocomplete='off';name.maxLength=80;
        name.value=unique(item.name,list);name.dataset.fileName='';label.append(name);
        const note=el('small');
        const explain=()=>{
          const v=clean(name.value),clash=list.some(x=>fold(x.name)===fold(v));
          const bad=!v||Array.from(v).length>40||/[<>:"/\\|?*\x00-\x1f]/.test(v)||v.startsWith('.')||v.endsWith('.');
          note.textContent=bad?'请填写 1 至 40 个字符的有效名称。':
            clash?'已有同名样式，请换一个名称。':
            v!==item.name?'将保留原样式，按上方名称另存。':'确认后可从本机样式库套用。';
          commit.disabled=bad||clash;
          note.classList.toggle('ca-error',commit.disabled);
        };
        name.oninput=()=>{say();explain()};explain();
        result.replaceChildren(card(item,true),label,note,commit);
        say(name.value===item.name?'检查通过，尚未写入。':'检测到同名样式，已建议新名称。');
        commit.onclick=async()=>{
          if(!ready(id)||writing||commit.disabled)return;
          const target=clean(name.value);
          lock(true);commit.disabled=inspect.disabled=pick.disabled=name.disabled=text.disabled=true;
          try{
            const r=await service({op:'save',scope,name:target,data:item.data,replace:false,revision:library.revision});
            if(!ready(id))return;
            if(!r?.ok||!Array.isArray(r.items)||!r.items.some(row=>row.scope===scope&&row.name===target))
              throw Error('未能确认保存结果，请刷新样式库。');
            imported(r,target);
          }catch(err){
            if(ready(id))say(err.message||'导入未完成，请刷新样式库。',true);
          }finally{
            lock(false);inspect.disabled=pick.disabled=name.disabled=text.disabled=false;explain();
          }
        };
      }catch(err){if(ready(id))say(err.message||'请检查样式文件。',true)}
    }
  }
  function change(to){
    if(writing||!alive())return;
    mode=mode===to?'':to;++seq;
    show.setAttribute('aria-expanded',String(mode==='export'));
    read.setAttribute('aria-expanded',String(mode==='import'));
    say();area.replaceChildren();area.hidden=!mode;
    if(mode==='export')output();
    if(mode==='import')input();
    if(mode)tools.scrollIntoView({block:'nearest'});
  }
  show.onclick=()=>change('export');read.onclick=()=>change('import');
}
global.CadStyleTransfer=Object.freeze({mount,unique,countStyle});
})(window);
