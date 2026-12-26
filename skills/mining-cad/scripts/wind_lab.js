/* Immutable, synthetic Linxi archive. No project reads, external requests or inputs to the simulator. */
'use strict';
window.LinxiWind=(root,initial=6)=>{
  const data=JSON.parse(document.getElementById('linxiWindData').textContent);
  const esc=x=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt=(q,d=6)=>q.toFixed(d);
  const label=n=>'V'+String(n).padStart(3,'0');
  const group={retained:'原井巷',added:'补充实体',external:'外部边界'};
  const color={retained:'#6bd5c1',added:'#81b7f0',external:'#e6b57f'};
  const titles=['B　基准','C　增阻','D　增阻加宽'];
  const rows=data.rows, row=n=>rows[n-1], inside=s=>root.querySelector(s);
  const speed=(r,i)=>Math.abs(r.series[i][2])/(r.series[i][0]*r.height);
  const flow=(n,i)=>row(n).series[i][2];
  const quiz=[
    ['增阻后，+110 m 中段 V006 的存档风量为多少？','m³/s',6,false,flow(6,1),'查看 V006 的 C 行。摩擦系数从 0.012 增至 0.048 kg/m³。'],
    ['增阻加宽后，V006 的风量比增阻组增加了多少？','m³/s',6,false,flow(6,2)-flow(6,1),'用 D 的存档风量减 C，保留六位小数再计算。'],
    ['加宽后，V006 的平均风速为多少？','m/s',6,true,speed(row(6),2),'D 的流量除以 4.5 × 3 m²。风量回升，平均风速却低于 C。'],
    ['基准组 +110 m 中段的 V010 与 V006 相差多少风量？填绝对值。','m³/s',10,false,Math.abs(flow(10,0)-flow(6,0)),'V006 和 V010 在节点 7 串联，按显示精度二者相同。'],
    ['把 V017 排除在实体外，16 段实体轴线一共多长？','m',17,false,rows.filter(r=>r.role!=='external').reduce((s,r)=>s+r.length,0),'原井巷 150 m 加新增的 470 m。虚线 130 m 只参与计算。']
  ];
  let axis=Number.isInteger(initial)&&row(initial)?initial:6,velocity=false,studying=false,qno=0;
  const answers=quiz.map(()=>({value:'',ok:null}));
  const score=()=>answers.filter(a=>a.ok).length;
  const pos=id=>{
    const [x,z]=data.nodes[id];
    return [x===-65?66:x===-40?161:312,35+[150,130,120,110,100].indexOf(z)*57];
  };
  function chart(){
    const guides=[150,130,120,110,100].map((z,i)=>{
      const y=35+i*57;
      return '<path d="M45 '+y+' H347" stroke="#325155" stroke-dasharray="2 4"/>'+
        '<text x="6" y="'+(y+4)+'" class="lw-scale">+'+z+'</text>';
    }).join('');
    const nodes=Object.keys(data.nodes).map(id=>{
      const [x,y]=pos(id);
      return '<circle cx="'+x+'" cy="'+y+'" r="4" stroke="#102f34" stroke-width="2" fill="#f2faf8"/>';
    }).join('');
    const links=rows.map(r=>{
      const [x,y]=pos(r.u),[p,q]=pos(r.v),mid=(x+p)/2,center=(y+q)/2;
      const [tx,ty]=y===q?[mid,center-12]:[mid+(x<100?23:-23),center];
      const active=r.id===axis;
      const ink=active?'#f8cc79':color[r.role];
      const sign=x===p?(q>y?90:-90):p>x?0:180;
      const ax=x===p?mid:mid+(p>x?0:-2),ay=center;
      const route='M'+x+' '+y+' L'+p+' '+q;
      return '<g class="lw-route" role="button" tabindex="0" aria-pressed="'+active+'" data-lw-axis="'+r.id+
        '" aria-label="'+label(r.id)+' '+group[r.role]+' '+r.length+' 米"><title>'+label(r.id)+' · '+esc(r.name)+' · '+r.length+' m</title>'+
        '<path d="'+route+'" fill="none" stroke="transparent" stroke-width="20"/>'+
        '<path class="lw-ink" d="'+route+'" stroke="'+ink+'" stroke-linecap="round" stroke-width="'+(active?5:3.2)+'"'+
        (r.role==='external'?' stroke-dasharray="6 7"':'')+'/>'+
        '<path d="M-4 -5 L5 0 L-4 5 Z" fill="'+ink+'" transform="translate('+ax+' '+ay+') rotate('+sign+')"/>'+
        '<rect x="'+(tx-17)+'" y="'+(ty-9)+'" width="34" height="18" rx="4" fill="#102f34"/>'+
        '<text x="'+tx+'" y="'+(ty+4)+'" text-anchor="middle">V'+r.id+'</text></g>';
    }).join('');
    return '<svg viewBox="0 0 352 281" role="group" aria-label="林溪通风网络，点选风路。高程以米计，示意图不按比例。">'+
      guides+links+'<g pointer-events="none">'+nodes+'</g></svg>'+
      '<div class="lw-key">'+Object.keys(group).map(k=>'<span style="--sw:'+color[k]+'">'+group[k]+'</span>').join('')+'</div>';
  }
  function bars(r){
    const values=r.series.map((s,i)=>velocity?speed(r,i):s[2]);
    const max=Math.max(...values.map(Math.abs))||1;
    const cards=values.map((q,i)=>{
      const [w,k,saved,reference]=r.series[i];
      const delta=saved-reference;
      return '<div class="lw-comp"><div><b>'+titles[i]+'</b><strong>'+fmt(q)+'</strong></div>'+
        '<i><b style="width:'+fmt(Math.abs(q)*100/max,2)+'%"></b></i>'+
        '<div><small>'+w+' × '+r.height+' m　k = '+k+'</small><small>'+(velocity?'Q '+fmt(saved)+' m³/s':'v '+fmt(speed(r,i))+' m/s')+'</small></div>'+
        '<div><small>独立 Q '+fmt(reference)+'</small><small>ΔQ '+(Math.abs(delta)<1e-12?'≈ 0':delta.toExponential(2))+'</small></div></div>';
    }).join('');
    const diff=(a,b)=>Math.abs(values[b]-values[a])<5e-7?'不变':(values[b]>values[a]?'+':'−')+fmt(Math.abs(values[b]-values[a]));
    return '<div class="lw-caption"><b>'+label(axis)+' · '+(velocity?'平均风速':'存档风量')+'</b><small>'+(velocity?'m/s':'m³/s')+'</small></div>'+
      '<div>'+cards+'</div><div class="lw-sub">C − B　'+diff(0,1)+'　 ·　D − C　'+diff(1,2)+'</div>';
  }
  function task(){
    if(!studying)return '';
    const curr=answers[qno], [question,unit,,,expected,why]=quiz[qno];
    const feedback=curr.ok===null?'填数字，至少保留三位小数。整值可直接填。':curr.ok?
      '正确。'+why:'再看一次。'+why;
    return '<div class="lw-task"><div class="lw-tabs">'+quiz.map((_,i)=>'<button type="button" data-lw-quiz="'+i+
      '" aria-pressed="'+(i===qno)+'">第 '+(i+1)+' 题'+(answers[i].ok?' ✓':'')+'</button>').join('')+'</div>'+
      '<b>'+esc(question)+'</b><div class="lw-row"><input id="lw-answer" autocomplete="off" inputmode="decimal" aria-label="作答，单位 '+unit+'" maxlength="24" value="'+esc(curr.value)+'">'+
      '<span>'+unit+'</span><button type="button" class="lw-go" data-lw="check">核对</button>'+
      (curr.ok&&score()<quiz.length?'<button type="button" data-lw="next">下一题</button>':'')+'</div>'+
      '<output aria-live="polite" class="'+(curr.ok===true?'ok':curr.ok===false?'fail':'')+'">'+feedback+
      (curr.ok?' 答案为 '+Number(fmt(expected))+' '+unit+'。':'')+'</output></div>';
  }
  function draw(focus=''){
    const r=row(axis);
    const options=rows.map(s=>'<option value="'+s.id+'" '+(s.id===axis?'selected':'')+'>'+label(s.id)+'　'+esc(s.name)+'</option>').join('');
    const note=r.role==='external'?'V017 是 24 m³/s 的指定边界。计算轴长 750 m 中含 130 m 的外部支路，不能把它计入实体。':
      axis===6?'C 只提高 V006 的摩擦系数。D 保留增阻条件，将宽度从 4 m 调至 4.5 m。比较风量和风速时注意断面变化。':
      axis===10?'V010 和 V006 在 +110 m 中段串联。V006 的断面改变后，两段风量仍相同，平均风速不同。':
      '三个工况只改变 V006 的参数。其他支路即使断面没变，风量也可能因各中段重新分配而改变。';
    root.innerHTML='<div class="lw-tab"><button type="button" data-lw="study" aria-pressed="'+!studying+'">三组对照</button>'+
      '<button type="button" data-lw="quiz" aria-pressed="'+studying+'">读图练习　'+score()+'/5</button>'+
      '<small>林溪 A2 派生　·　虚构教学存档</small></div>'+task()+
      '<div class="lw-main"><div><div class="lw-caption"><b>四中段风网</b><small>高程 m　·　示意图</small></div>'+
      '<div class="lw-chart">'+chart()+'</div>'+
      '<div class="lw-controls"><select aria-label="选择风路" id="lw-select">'+options+'</select><button data-lw="units" type="button">'+
      (velocity?'看风量':'看风速')+'</button></div>'+
      '<div class="lw-sub">'+group[r.role]+'　·　'+esc(r.u)+' → '+esc(r.v)+'　·　轴长 '+r.length+' m</div></div>'+
      '<div aria-live="polite">'+bars(r)+'</div></div>'+
      '<div class="lw-info">'+note+'</div>'+
      '<div class="lw-from">图中箭头沿设计轴向。Q 和 ΔQ 的单位为 m³/s，ΔQ 取存档减独立试算，k 的单位为 kg/m³。每条风路的柱长按本组三个数的最大值缩放。</div>'+
      '<details><summary>存档来源与适用范围</summary><div class="lw-from">中文版 Ventsim DESIGN 6，每组实按 F5 后显示 4 次迭代成功，F12 另存，切换后重开。下列摘要对应教学存档，共 51 个风量。打开此页不执行解算，不读取当前工程。五道练习仅在本页计分，与 128 题进度分开。</div>'+
      data.sources.map((s,i)=>'<p><b>'+titles[i]+'</b>　最大 |ΔQ| 为 '+s.max_delta.toExponential(4)+' m³/s</p>'+
        '<code>VSM SHA-256　'+esc(s.vsm_sha256)+'</code>').join('')+'</details>';
    if(focus)inside(focus)?.focus({preventScroll:true});
  }
  function pickQuiz(n){
    qno=n;studying=true;axis=quiz[n][2];velocity=quiz[n][3];draw('#lw-answer');
  }
  function check(){
    const a=answers[qno],answer=a.value.trim();
    a.ok=/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(answer)&&Math.abs(Number(answer)-quiz[qno][4])<=0.0005000001;
    draw(a.ok&&score()<quiz.length?'[data-lw="next"]':'#lw-answer');
  }
  function choose(el){
    if(el.hasAttribute('data-lw-axis')){
      axis=Number(el.dataset.lwAxis);
      draw('[data-lw-axis="'+axis+'"]');return;
    }
    if(el.hasAttribute('data-lw-quiz')){pickQuiz(Number(el.dataset.lwQuiz));return;}
    switch(el.dataset.lw){
      case 'units':velocity=!velocity;draw('[data-lw="units"]');break;
      case 'study':studying=false;draw('[data-lw="study"]');break;
      case 'quiz':pickQuiz(qno);break;
      case 'check':check();break;
      case 'next':{
        for(let d=1;d<=quiz.length;d++){
          const n=(qno+d)%quiz.length;
          if(!answers[n].ok){pickQuiz(n);break;}
        }break;
      }
    }
  }
  root.onclick=e=>{const el=e.target.closest('[data-lw-axis],[data-lw-quiz],[data-lw]');if(el&&root.contains(el))choose(el);};
  root.oninput=e=>{if(e.target.id==='lw-answer'){
    const a=answers[qno];a.value=e.target.value;
    if(a.ok!==null){a.ok=null;inside('output').textContent='读数已更改，请重新核对。';inside('output').className='';
      inside('[data-lw="next"]')?.remove();
      inside('[data-lw-quiz="'+qno+'"]').textContent='第 '+(qno+1)+' 题';
      inside('[data-lw="quiz"]').textContent='读图练习　'+score()+'/5';}
  }};
  root.onchange=e=>{if(e.target.id==='lw-select'){axis=Number(e.target.value);draw('#lw-select');}};
  root.onkeydown=e=>{
    if(e.isComposing)return;
    if(e.target.id==='lw-answer'&&e.key==='Enter'){e.preventDefault();check();return;}
    const pick=e.target.closest('[data-lw-axis]');
    if(pick&&(e.key==='Enter'||e.key===' ')){e.preventDefault();choose(pick);}
  };
  draw();
};
