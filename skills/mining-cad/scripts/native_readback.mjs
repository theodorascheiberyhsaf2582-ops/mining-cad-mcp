// Pure parsers for observations already obtained by the authorized desktop client.
// No imports, file access, network, clipboard, keystrokes, window lookup or input actions.
function expect(ok, why) {
  if (!ok) throw Error(why);
}
function treeOf(state, app) {
  const w=state?.window,t=state?.accessibility?.tree;
  expect(typeof t==='string'&&t.length<3000000&&Number.isSafeInteger(w?.id)&&
    w.id>0&&w.id<=2**52&&typeof w.app==='string'&&app.test(w.app)&&
    typeof w.title==='string'&&w.title.length<=4096,'目标窗口或读取结果无效。');
  return t;
}
function one(text, pattern, label) {
  const matches=text.matchAll(pattern), first=matches.next();
  expect(!first.done&&matches.next().done,'无法唯一核对'+label+'。');
  return first.value;
}
function numeric(s) {
  expect(typeof s==='string'&&s.length<=32&&/^-?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?$/.test(s),'数值缺失或小数格式不支持。');
  const value=Number(s.replaceAll(',',''));
  expect(Number.isFinite(value)&&Math.abs(value)<=1e9,'原生数值越界。');
  return value;
}

// Chinese Ventsim DESIGN 6.0, applied single airway in a dedicated working copy.
// Check the selected document and the Apply state visually too. Do not persist the tree.
export function readVent(state) {
  const tree=treeOf(state,/(?:^|\\)V?Ventsim\.exe$/i);
  one(tree,/ID: PropertyGridControl_Airway\b/g,'风路属性');
  const edit=one(tree,/编辑 — (\d+) 风路, ([\d,.]+) m ID: EditToolWindow\b/g,'单条风路');
  const filename=one(state.window.title,/ - ([^\\/:*?"<>|\r\n]+?\.vsm)(?=\s|$)/gi,'VSM 文件名')[1];
  expect(edit[1]==='1'&&!state.accessibility.focused_element?.includes('Editing control'),
    '请单选、应用并退出属性编辑。');
  expect(filename.length<=160&&!/[\u0000-\u001f]/.test(filename),'请核对原生文件名。');
  const items=Object.create(null);
  for(const line of tree.split('\n')){
    const m=line.trim().match(/^\d+ data item \(项\) (?:\(settable, string\) )?(.+?) Value: (.*)$/);
    if(!m)continue;
    const key=m[1].replace(/\s*\(.+?\)$/,'');
    expect(!Object.hasOwn(items,key),'属性重复，请关闭其他编辑栏。');
    items[key]=m[2].trim();
  }
  const word=k=>{expect(!!items[k],'未读取到'+k+'。');return items[k];};
  const num=k=>numeric(word(k));
  expect(Number.isSafeInteger(num('唯一编号'))&&num('唯一编号')>0&&
    Number.isSafeInteger(num('编号索引'))&&num('编号索引')>=0,'请核对编号。');
  return {id:state.window.id,leaf:filename,count:1,length:numeric(edit[2]),
    airway_id:num('唯一编号'),index:num('编号索引'),name:word('名称'),
    start:word('入口名称'),end:word('出口名称'),width:num('宽度'),height:num('高度'),
    area:num('面积'),section:word('风路断面形状'),type:word('巷道类型'),blockage:num('阻塞'),
    rotation:num('旋转'),fill:num('充填'),parallel:num('并联风路'),editing:false};
}

// The H grid exposes only its active editor. The caller must check the highlighted
// row and column in the current observation. Never infer an axis from screen pixels.
export function readMineCell(state) {
  const tree=treeOf(state,/(?:^|\\)VisualMine\.exe$/i);
  const filename=one(state.window.title,/\[([^\\/:*?"<>|\r\n]+?\.3d[ps])\]/gi,'工程文件名')[1];
  // H repeats the same modeless dialog at the top and bottom of the tree.
  // Only collapse it with an independently identified, unique MDI child.
  const documents=[...tree.matchAll(/^\s*\d+ window \(窗口\) ([^\r\n]+?\.3d[ps]) Secondary Actions: Raise ID: (\d+)\s*$/gmi)];
  const matching=documents.filter(m=>m[1].toLowerCase()===filename.toLowerCase());
  expect(!documents.length||matching.length===1,'活动图纸不明或存在同名子窗口。');
  const dialogs=[...tree.matchAll(/^\s*(\d+) window \(对话框\) 编辑线对象 Secondary Actions: Raise([\s\S]*?)title bar \(标题栏\).*?编辑线对象/gm)];
  expect(dialogs.length===1||(dialogs.length===2&&matching.length===1&&dialogs[0][1]===dialogs[1][1]&&
    dialogs[0][2].trim()===dialogs[1][2].trim()),'无法唯一核对线对象坐标表。');
  const body=dialogs[0][2];
  expect(body.includes('坐标 ID: 15045'),'未核对到坐标表。');
  const cell=one(body,/text field \(编辑\) \(settable, string\) Value: (-?\d+\.\d{5}) ID: 1\b/g,'五位小数坐标');
  return {id:state.window.id,leaf:filename,value:numeric(cell[1])};
}

// Supply all the actual cell reads in X,Y,Z order. ID is checked against both ends by the MCP.
export function mineNode(node,lines) {
  expect(typeof node==='string'&&node.length<=160&&node&&node.trim()===node&&Array.isArray(lines)&&lines.length>0&&lines.length<=20,'缺少共点信息。');
  const first=lines[0]?.cells?.[0];
  expect(Number.isSafeInteger(first?.id)&&first.id>0&&first.id<=2**52&&typeof first.leaf==='string'&&
    /^[^\\/:*?"<>|\r\n]{1,156}\.3d[ps]$/i.test(first.leaf),'请先读取线条坐标。');
  const seen=new Set();
  const axes=Array.from(lines,line=>{
    const {airway_id,cells}=line||{};
    expect(Number.isSafeInteger(airway_id)&&airway_id>0&&!seen.has(airway_id)&&Array.isArray(cells)&&cells.length===6&&
      Array.from(cells).every(c=>c?.id===first.id&&c.leaf===first.leaf&&Number.isFinite(c.value)&&
        Math.abs(c.value)<=1e9&&Number(c.value.toFixed(5))===c.value),
      '两端坐标不齐或文档已变化。');
    seen.add(airway_id);
    const values=cells.map(c=>c.value);
    return {airway_id,start_m:values.slice(0,3),end_m:values.slice(3)};
  });
  return {id:first.id,leaf:first.leaf,node,axes};
}

// The Move dialog reports the actual picked node in txt[XYZ]0. Its proposed
// destination and offsets are NOT evidence of a committed model change.
export function readVentMove(state) {
  const tree=treeOf(state,/(?:^|\\)V?Ventsim\.exe$/i);
  const leaf=one(state.window.title,/ - ([^\\/:*?"<>|\r\n]+?\.vsm)(?=\s|$)/gi,'VSM 文件名')[1];
  expect(leaf.length<=160&&!/[\u0000-\u001f]/.test(leaf),'请核对原生文件名。');
  one(tree,/编辑 — 0 风路 ID: EditToolWindow\b/g,'空选集。请先清除整段选择并保持编辑栏打开');
  const count=numeric(one(tree,/\btext \(文本\) 风路 ([\d,]+)\s*$/gm,'风网总数')[1]);
  expect(Number.isSafeInteger(count)&&count>0,'风网总数无效。');
  const body=one(tree,/window \(窗口\) 输入移动目标位置或坐标偏移量 Secondary Actions: Raise ID: dlgCoodinates\b([\s\S]*?)title bar \(标题栏\).*?输入移动目标位置或坐标偏移量/g,'移动节点窗口')[1];
  one(body,/原始坐标 ID: LblFrom\b/g,'原始坐标');
  one(body,/新坐标 ID: lblTo\b/g,'新坐标');
  const fields=Object.create(null);
  for (const block of body.split(/\bspinner \(旋转图标\) [^\r\n]*? ID: txt/).slice(1)) {
    const key=block.split(/\s/,1)[0];
    if(!/^(?:[XYZ][01]|d[XYZ])$/.test(key))continue;
    expect(!Object.hasOwn(fields,key),'重复的坐标分量。');
    const value=one(block,/text field \(编辑\) \(settable, string\) [^\r\n]*? Value: ([-\d,.]+) ID: \d+\b/g,'坐标 '+key)[1];
    expect(/\.\d$/.test(value),'此接入方式要求米制且显示一位小数。');
    fields[key]=numeric(value);
  }
  const xyz=f=>Array.from('XYZ',c=>fields[f(c)]);
  const point_m=xyz(c=>c+'0'),target_m=xyz(c=>c+'1'),delta_m=xyz(c=>'d'+c);
  expect([point_m,target_m,delta_m].flat().every(Number.isFinite),'移动窗口缺少坐标。');
  const neutral=point_m.every((n,i)=>n===target_m[i]&&delta_m[i]===0);
  return {id:state.window.id,leaf,count,point_m,target_m,delta_m,neutral};
}

// Independently reselect each branch after committing a move. Match the fixed
// length switch as well as the measured length: a fixed value can hide a split.
export function readVentLeg(state) {
  const v=readVent(state),t=state.accessibility.tree;
  one(t,/data item \(项\) (?:\(settable, string\) )?固定长度 Value: (?:Unchecked|False)\s*$/gm,'未固定长度');
  const l=numeric(one(t,/data item \(项\) (?:\(settable, string\) )?长度 \( m \) Value: ([\d,.]+)\s*$/gm,'风路长度')[1]);
  expect(v.length===l,'选中长度和属性长度不同。');
  const slope=numeric(one(t,/data item \(项\) (?:\(settable, string\) )?坡度 \( % \) Value: ([-\d,.]+)\s*$/gm,'风路坡度')[1]);
  const {id,leaf,airway_id,index,name,start,end,length}=v;
  return {id,leaf,airway_id,index,name,start,end,length,slope,fixed:false};
}

export function ventNode(node,move,legs) {
  expect(typeof node==='string'&&node&&node.trim()===node&&node.length<=160&&
    move?.neutral===true&&move.point_m?.length===3&&
    move.point_m.every((n,i)=>Number.isFinite(n)&&n===move.target_m?.[i]&&move.delta_m?.[i]===0),
    '只读取重新点选的原始坐标，不能用待确定的新坐标。');
  expect(Array.isArray(legs)&&legs.length&&legs.length<=20,'请先复读所有相邻风路。');
  const ids=new Set(),indices=new Set();
  const branches=Array.from(legs,r=>{
    expect(r?.id===move.id&&r.leaf===move.leaf&&r.fixed===false&&
      ((r.start===node)!==(r.end===node))&&!ids.has(r.airway_id)&&!indices.has(r.index),
      '风路不属于此共点、窗口发生变化或选择重复。');
    ids.add(r.airway_id);
    indices.add(r.index);
    const {airway_id,index,name,start,end,length,slope,fixed}=r;
    return {airway_id,index,name,start,end,length,slope,fixed};
  }).sort((a,b)=>a.airway_id-b.airway_id);
  return {id:move.id,leaf:move.leaf,node,total:move.count,point_m:[...move.point_m],branches};
}

// Call before clicking OK, once the numeric editor has lost focus and the
// coordinates have been recomputed. A successful check only covers the preview.
export function checkVentMove(before,preview,plan) {
  const xyz=p=>Array.isArray(p)&&p.length===3&&Array.from(p).every(n=>
    Number.isFinite(n)&&Math.abs(n)<=1e9&&Number(n.toFixed(1))===n);
  const eq=(a,b)=>xyz(a)&&xyz(b)&&a.every((x,i)=>x===b[i]);
  expect(before?.neutral===true&&eq(before.point_m,before.target_m)&&eq(before.delta_m,[0,0,0])&&
    preview?.neutral===false&&Number.isSafeInteger(before.id)&&before.id>0&&preview.id===before.id&&
    typeof before.leaf==='string'&&before.leaf===preview.leaf&&Number.isSafeInteger(before.count)&&
    before.count>0&&preview.count===before.count,'窗口、风路数或起点状态已变，请取消移动。');
  expect(plan?.app==='ventsim'&&eq(before.point_m,plan.from_m)&&eq(preview.point_m,plan.from_m)&&
    eq(preview.target_m,plan.target_m)&&eq(preview.delta_m,plan.delta_m)&&
    !eq(plan.from_m,plan.target_m)&&plan.delta_m.every((n,i)=>
      Math.abs(plan.from_m[i]+n-plan.target_m[i])<1e-7),'移动预览与计划不同，请勿确定。');
  return {preview_verified:true,committed:false,point_m:[...before.point_m],target_m:[...plan.target_m]};
}
