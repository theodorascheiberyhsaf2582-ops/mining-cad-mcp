(()=>{
'use strict';
const $=id=>document.getElementById(id),all=q=>Array.from(document.querySelectorAll(q));
const data=JSON.parse($('payload').textContent),shape=data.scene,tab=data.table;
const fmt=(x,d=3)=>Number(x).toLocaleString('zh-CN',{maximumFractionDigits:d});
const esc=x=>String(x).replace(/[&"<>'`]/g,c=>'&#'+c.charCodeAt(0)+';');
const pair=(k,v)=>'<div class="pair"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>';
const stats=(...s)=>'<div class="kpis">'+s.map(([k,v,u])=>'<div><small>'+esc(k)+'</small><b>'+esc(v)+'<em>'+esc(u)+'</em></b></div>').join('')+'</div>';
const metric=(el,v,u)=>$(el).innerHTML=esc(v)+' <span>'+esc(u)+'</span>';
const named={route:'井巷',block:'原地块',axis:'中心线',stope:'采场'};
const groups={all:['axis','solid','ore','rock','stope'],block:['ore','rock'],route:['axis','solid','node'],stope:['stope','axis']};
let mode='all',current='K313',only=false,level='all',scene,selected,activeTab='card';
const seen=new Map();
for(const l of shape.layers){
  for(const r of [l.object,...(l.properties||[])])if(r){
    const prev=seen.get(r.id);
    if(!prev||r.kind==='route'||(r.kind==='stope'&&r.volume_m3))seen.set(r.id,r);
  }
}
const blocks=Array.from(seen.values()).filter(x=>x.kind==='block').sort((a,b)=>a.row-b.row);
const routes=Array.from(seen.values()).filter(x=>x.kind==='route');
const stopes=Array.from(seen.values()).filter(x=>x.kind==='stope');
const ore=blocks.filter(x=>x.material==='ore');
const sum=(a,f)=>a.reduce((t,j)=>t+f(j),0);
const tons=a=>sum(a,x=>x.in_situ_t);
const grade=a=>sum(a,x=>x.in_situ_t*x.grade_pct)/tons(a);
const heights=Array.from(new Set(blocks.map(x=>+tab[x.row-1][4]))).sort((a,b)=>a-b);
metric('matched',shape.evidence.located,'/ '+shape.evidence.blocks);
metric('ore',fmt(tons(ore)),'t');
metric('length',fmt(sum(routes,r=>r.length_m)),'m');
$('pin').textContent=data.design;
const classify=id=>seen.get(id)?.kind;
const choices=()=>({block:blocks,route:routes,stope:stopes,all:[...blocks,...routes,...stopes]})[mode];
const optionText=r=>r.kind==='block'?r.id+'　'+tab[r.row-1][8]:r.kind==='route'?(r.id==='ACCESS'?'主开拓 · ACCESS':'中段巷道 · '+r.id):'采场 · '+r.id;
function setTab(id){
  activeTab=id;
  all('[data-tab]').forEach(b=>{const on=b.dataset.tab===id;b.classList.toggle('active',on);b.setAttribute('aria-pressed',on);$(b.dataset.tab).hidden=!on;});
}
function table(follow=false){
  const q=$('search').value.trim().toUpperCase(),filter=$('material').value;
  const shown=blocks.filter(b=>b.id.includes(q)&&(!filter||tab[b.row-1][8]===filter));
  $('rows').innerHTML=shown.map(b=>{
    const r=tab[b.row-1],on=b.id===current;
    return '<tr data-id="'+esc(b.id)+'" class="'+(on?'chosen':'')+'" aria-selected="'+on+'"><td>'+b.row+
      '</td><td><button aria-label="查看 '+esc(b.id)+'">'+esc(b.id)+'</button></td>'+
      [r[8],r[2],r[3],r[4],r.slice(5,8).join(' × '),r[9],r[10],fmt(b.in_situ_t),r[11]].map((v,i)=>'<td'+(i===5?' class="grade"':'')+'>'+esc(v)+'</td>').join('')+'</tr>';
  }).join('')||'<tr><td colspan="11">没有匹配的块号。重置筛选后可查看全部 24 块。</td></tr>';
  const list=shown.filter(b=>b.material==='ore');
  $('counts').textContent='显示 '+shown.length+' / '+blocks.length+' 块　·　其中矿石 '+list.length+' 块，'+fmt(tons(list))+' t';
  const bar=$('rows').parentElement.parentElement,row=$('rows').querySelector('.chosen');
  if(row&&follow)bar.scrollTop=Math.max(0,row.offsetTop-$('rows').parentElement.offsetTop-bar.clientHeight*.43);
}
function reveal(){
  $('search').value='';$('material').value='';table(true);
  $('source').scrollIntoView({block:'start'});
  const td=$('rows').querySelector('.chosen .grade');
  if(td)td.scrollIntoView({block:'nearest',inline:'center'});
}
function detail(item){
  let b=item?.meta;
  if(b&&seen.has(b.id))b=seen.get(b.id);
  selected=item||null;
  $('focus').disabled=!item;
  $('isolate').disabled=!b&&!only;
  $('isolate').classList.toggle('lit',only);
  $('isolate').textContent=only?'返回专题':'单独显示';
  if(!item){
    if(only&&current){
      const active=Array.from(scene.groups.values()).filter(g=>scene.layers[g.key]).flatMap(g=>g.items)
        .find(x=>x.meta?.id===current&&x.faces);
      if(active){scene.select(active);return;}
    }
    current='';$('pick').value='';table();
    $('card').innerHTML='<h2>选择一个图元</h2><p>在三维图点选，或从定位列表中选择原块、井巷或采场。</p>';return;
  }
  current=b?.id||'';$('pick').value=current;
  const intro='<div class="item"><div><div class="kicker">'+esc(b?named[b.kind]:'图元')+'</div><h2>'+esc(b?.id||item.layer)+'</h2></div>';
  const z=item.world.lo.map((v,i)=>[v,item.world.hi[i]].map(x=>String(+x.toFixed(3))).join(' – '));
  const pos=pair('东坐标 m',z[0])+pair('北坐标 m',z[1])+pair('高程 m',z[2]);
  if(b?.kind==='block'){
    const r=tab[b.row-1];
    $('card').innerHTML=intro+'<span class="tag '+(b.material==='ore'?'gold':'')+'">'+esc(r[8]+' · '+r[11])+'</span></div>'+
      stats(['全铁品位',fmt(b.grade_pct),'%'],['原地吨数',fmt(b.in_situ_t),'t'])+
      pair('长 × 宽 × 厚',r.slice(5,8).join(' × ')+' m')+pair('原地体积',fmt(b.volume_m3)+' m³')+
      pair('体积质量',r[10]+' t/m³')+pair('块心高程','+'+r[4]+' m')+pair('块心东、北',r[2]+' / '+r[3])+
      '<button class="ref" id="locate"><strong>'+esc(b.grade_pct_source.label)+'　↗</strong>点此看原表品位，密度在同一行的第 11 列</button>'+
      '<p class="small">八角点与原块唯一匹配。'+fmt(b.volume_m3)+' m³ × '+esc(r[10])+' t/m³ = '+fmt(b.in_situ_t)+' t。</p>';
    $('locate').onclick=reveal;
  }else{
    const a=b?.kind==='route',s=b?.kind==='stope';
    $('card').innerHTML=intro+'<span class="tag">'+esc(item.layer)+'</span></div>'+
      (a?stats(['轴长',fmt(b.length_m),'m'],['断面宽 × 高',fmt(b.width_m)+' × '+fmt(b.height_m),'m'])+pair('断面编号',b.profile):
       s?pair('采场几何体积',fmt(b.volume_m3)+' m³'):'')+pos+
      (b?.source?'<div class="ref"><strong>'+esc(b.source.label)+'</strong>'+esc(b.source.file)+'</div>':'')+
      '<p class="small">'+(a?'井巷有 7 对实体重叠。体积尚未扣重，中心线划为 8 段。':s?'采场外壳包含岩块。体积不能直接折算为矿石吨数。':'范围按所选源图元给出。')+'</p>';
  }
  table(true);
}
// Keep each block boundary visible, including coplanar faces in the same grade group.
class LinxiScene extends window.MineReportView{
  materials(g){
    super.materials(g);
    if(!this.gpu||!['ore','rock'].includes(g.key))return;
    const wire=[],edges=new Set();
    for(const item of g.items){
      const pts=item.p;
      for(let a=0;a<pts.length-1;++a){
        for(let b=a+1;b<pts.length;++b){
          if(pts[a].filter((coord,n)=>coord!==pts[b][n]).length!==1)continue;
          const key=[String(pts[a]),String(pts[b])].sort().join('/');
          if(edges.has(key))continue;
          edges.add(key);
          wire.push(...pts[a],...pts[b]);
        }
      }
    }
    this.line(wire,this.model.scene==='overlay'?g.color:'#663f20',this.model.scene==='overlay' ? .4 : .64,g.key);
  }
  compass(g){
    g.save();g.translate(Math.max(0,this.w-98),-50);super.compass(g);g.restore();
  }
}
function assemble(keep=false){
  let camera=null;
  if(scene){
    if(keep)camera=[scene.mode,scene.pitch,scene.yaw];
    scene.dispose();
  }
  const pick=choices();
  if(!pick.some(r=>r.id===current))current=pick[0].id;
  const src=shape.layers.map(l=>{
    if(l.object?.id){
      if(only&&l.object.id!==current)return null;
      return l;
    }
    if(!l.properties)return only?null:l;
    const idx=l.properties.map((b,i)=>(!only||b?.id===current)&&
      (level==='all'||+tab[b.row-1][4]===level)?i:-1).filter(i=>i>=0);
    return idx.length?{...l,solids:idx.map(i=>l.solids[i]),properties:idx.map(i=>l.properties[i])}:null;
  }).filter(Boolean);
  const sceneData={...shape,scene:(only||mode==='block')?'blocks':'overlay',layers:src};
  $('pick').innerHTML='<option value="" disabled>选择图元</option>'+pick.map(x=>'<option value="'+esc(x.id)+'">'+esc(optionText(x))+'</option>').join('');
  scene=new LinxiScene($('view'),sceneData,detail);
  for(const k of scene.groups.keys())scene.layer(k,groups[mode].includes(k));
  if(camera)[scene.mode,scene.pitch,scene.yaw]=camera;
  $('legend').innerHTML=Array.from(scene.groups.values()).filter(g=>scene.layers[g.key]).map(g=>'<span><i style="background:'+g.color+'"></i>'+esc(g.name)+'</span>').join('');
  all('[data-mode]').forEach(b=>b.classList.toggle('active',b.dataset.mode===mode));
  scene.fit();
  choose(current);
}
function choose(id){
  const matches=Array.from(scene.groups.values()).filter(g=>scene.layers[g.key]).flatMap(g=>g.items).filter(x=>x.meta?.id===id);
  const target=matches.find(x=>!!x.faces)||matches[0];
  if(target)scene.select(target);
  else detail(null);
}
function change(id,go=false){
  current=id;
  const scope=classify(id);
  const rebuild=only||level!=='all'||(mode!=='all'&&mode!==scope);
  if(mode!=='all'&&mode!==scope)mode=scope;
  level='all';
  if(rebuild)assemble(true);else{choose(id);scene.fit();}
  if(go){setTab('card');document.querySelector('.board').scrollIntoView({block:'start'});}
}
function switchMode(m){
  mode=m;level='all';only=false;
  if(activeTab==='mass')setTab('card');
  assemble(true);
}
function balances(z){
  level=z;
  const list=blocks.filter(b=>level==='all'||+tab[b.row-1][4]===level);
  const metal=list.filter(b=>b.material==='ore'),waste=list.filter(b=>b.material!=='ore');
  const groups=['all',...heights];
  $('zfilter').innerHTML=groups.map(h=>'<button data-z="'+h+'" class="'+(h===z?'primary':'')+'">'+(h==='all'?'全部':'+'+(h-5)+'–'+(h+5))+'</button>').join('');
  $('massBody').innerHTML=stats(['矿石原地量',fmt(tons(metal)),'t'],['吨位加权品位',fmt(grade(metal)),'%'])+
    pair('矿石块 / 废石块',metal.length+' / '+waste.length)+pair('废石原地量',fmt(tons(waste))+' t')+
    pair('矿石含铁量',fmt(tons(metal)*grade(metal)/100)+' t')+
    '<p class="small">每块按长 × 宽 × 厚 × 体积质量计算。矿石含铁总量除以矿石吨数得加权品位。全矿采出品位 '+fmt(data.metrics['采出品位'][0])+'% 另含采矿损失与贫化影响。</p>';
}
const tasks=[
  ['找到 K313，读出全铁品位。','按百分数填写，不加 %。',seen.get('K313').grade_pct,'点“图元属性”可看报告品位与原表行列。'],
  ['K111 的原地吨数是多少？','单位为 t。',seen.get('K111').in_situ_t,'用长、宽、厚相乘，再乘体积质量。'],
  ['上部 +120 至 +130 m 范围内有几个废石块？','填块数。',blocks.filter(b=>b.material==='waste'&&+tab[b.row-1][4]===125).length,'在“矿量复算”选 +120–130，查看原表分类。'],
  ['主开拓和四条中段巷道的轴长合计多少？','单位为 m。',sum(routes,b=>b.length_m),'切到“井巷”，分别核对 ACCESS 和 D1 至 D4。'],
  ['只统计原表中的矿石，三层的吨位加权平均品位是多少？','按百分数填写，不加 %。',grade(ore),'先排除废石，再用矿石含铁总量除以矿石总吨数。']
];
let task=0;
const answers=tasks.map(()=>({value:'',good:false,msg:''}));
function showQuiz(){
  const [title,units]=tasks[task],s=answers[task];
  $('score').textContent=answers.filter(a=>a.good).length+' / '+tasks.length;
  $('quizBody').innerHTML='<div class="qnum">'+tasks.map((t,i)=>'<button data-question="'+i+'" class="'+(i===task?'active ':'')+(answers[i].good?'done':'')+'">'+(i+1)+(answers[i].good?' ✓':'')+'</button>').join('')+
    '</div><div class="kicker">第 '+(task+1)+' 题　/　共 5 题</div><h3>'+esc(title)+'</h3><label for="ans">'+esc(units)+'</label>'+
    '<input id="ans" type="text" maxlength="24" inputmode="decimal" autocomplete="off" value="'+esc(s.value)+'" '+(s.good?'readonly':'')+'>'+
    '<div class="actions"><button class="primary" id="check" '+(s.good?'disabled':'')+'>核对</button><button id="hint">提示</button><button id="next">'+(task===4?'回到第 1 题':'下一题')+'</button></div>'+
    '<p id="feedback" role="status" class="'+(s.good?'good':'')+'">'+esc(s.msg)+'</p><p class="small">成绩仅保留在当前页。可在“图元属性”和“矿量复算”中查数后继续。</p>';
  $('ans').oninput=e=>s.value=e.target.value;
  $('ans').onkeydown=e=>{if(e.key==='Enter')$('check').click();};
  $('check').onclick=()=>{
    const value=s.value.trim().replace(/，/g,',').replace(/％/g,'%');
    const part=/^(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$/.test(value);
    s.good=part&&Math.abs(Number(value.replace(/,/g,''))-tasks[task][2])<=1e-6;
    s.msg=s.good?'核对相符。'+tasks[task][3]:(part?'数值还不一致。'+tasks[task][3]:'请按题意输入数值，例如 12.5。');
    showQuiz();
  };
  $('hint').onclick=()=>{$('feedback').textContent=tasks[task][3];};
  $('next').onclick=()=>{task=(task+1)%tasks.length;showQuiz();};
}
function openTab(key){
  setTab(key);
  if(key==='mass'){
    balances(level);only=false;mode='block';
    if(level!=='all')current=blocks.find(b=>+tab[b.row-1][4]===level).id;
    assemble(true);
  }
}
all('[data-tab]').forEach(b=>b.onclick=()=>openTab(b.dataset.tab));
all('[data-mode]').forEach(b=>b.onclick=()=>switchMode(b.dataset.mode));
all('[data-report-angle]').forEach(b=>b.onclick=()=>{scene.orientation(b.dataset.reportAngle);scene.fit();});
$('focus').onclick=()=>scene.focus();
$('isolate').onclick=()=>{if(!selected?.meta&&!only)return;only=!only;setTab('card');assemble(true);};
$('fit').onclick=()=>{if(only||level!=='all')switchMode(mode);else scene.fit();};
$('pick').onchange=e=>{if(activeTab==='mass')setTab('card');change(e.target.value);};
$('search').oninput=()=>table();
$('material').onchange=()=>table();
$('reset').onclick=()=>{$('search').value='';$('material').value='';table(true);};
$('rows').onclick=e=>{const row=e.target.closest('tr[data-id]');if(row)change(row.dataset.id,true);};
$('zfilter').onclick=e=>{
  const z=e.target.closest('[data-z]')?.dataset.z;
  if(!z)return;
  level=z==='all'?z:Number(z);openTab('mass');
};
$('quizBody').addEventListener('click',e=>{
  const n=e.target.closest('[data-question]')?.dataset.question;
  if(n!==undefined){task=Number(n);showQuiz();}
});
$('help').onclick=()=>$('guide').showModal();
$('close').onclick=()=>$('guide').close();
try{
  showQuiz();
  assemble();
  document.documentElement.dataset.ready='true';
}catch(e){
  $('fallback').hidden=false;
  document.documentElement.dataset.ready='error';
  throw e;
}
})();
