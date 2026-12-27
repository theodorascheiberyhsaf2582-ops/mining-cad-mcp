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
  const body=one(tree,/window \(对话框\) 编辑线对象 Secondary Actions: Raise([\s\S]*?)title bar \(标题栏\).*?编辑线对象/g,'线对象坐标表')[1];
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
