# 矿界、孔口候选平面核对

地质报告已提取出坐标表，却仍缺正式设计条件时，先在核查包外做平面核对。输入为 [design.py audit 的结果目录](design-workflow.md)，支持 blocked 状态。程序只校验候选文件与清单中该项的大小和 SHA256。另用 design.py verify 检查全包，结合[勘验问题和原表](geo-candidates.md)核实版本与适用范围。

## 选表与试绘

在技能根目录执行。替换目录、序号、原表列序和倍率。下例先按原列原值单看矿界，再展示另一种假设的写法。

~~~powershell
$case = '核查01'
$script = 'scripts/boundary_preview.py'
python -B -X utf8 $script list --case $case
python -B -X utf8 $script build --case $case --boundary 1 --boundary-order XY --boundary-scale 1 --out 矿界核对01
python -B -X utf8 $script build --case $case --boundary 1 --boundary-order XY --boundary-scale 1 --collars 1 --collar-order YX --collar-scale 1000 --out 叠合核对01
~~~

- list 分别按矿界、孔口从 1 编号。用来源号、首个表头索引、单位和记录数核实表次。usable 只表示能用于勘验。遇到 false 时查 candidates/勘验问题.md，回查原件后重新提取。孔口有歧义可先省略全部孔口参数。
- XY 取原表 X 作图横值、原表 Y 作图纵值。YX 交换两列。倍率可选 1、1000 或 0.001，直接乘原值。程序不按表头另作换算，未注明单位保持空缺。图面方向、坐标名称、基准、带号和单位均待独立核对。每次只画一组明确指定的假设。落区点更多不能证明选对了轴向或倍率。
- 矿界顺序沿用勘验结果，双栏先左后右，各栏自上而下，按实际网格列位回查。支持勘验已识别的两行表头，含第二行单位。首末同坐标时勘验表保留末行，闭合线只留首点。跨来源时另查矿区、基准与期次。
- 候选文件上限 64 MiB。矿界最多 1024 行，孔口最多 9999 行，两表行数乘积不超过 400 万。多区、内环、续表或复杂合并表头先核实完整点序。程序不拼表。

## 看图与回查

打开新目录 index.html。B 和 C 分别对应矿界与孔口的表内序号。图上可悬停查看点号，远处孔口压缩图面时展开单独矿界图。界内、边上、界外仅按当前平面假设计算，边线容差为图面数值的 1e-7。图面密集处以分点表为准。

- plan.svg 可独立查看。points.csv 的每行保留原点号、原列值、平面假设、定位和文件摘要。CSV 的非空数据格带单引号文本前缀。preview.json 保存候选文件摘要、表头与逐格定位。核对提取的原记录、公式、修订、高程和隐藏状态。
- candidate.dxf 使用 [R12 点与闭合线](geometry.md)。图层 CAND_BOUNDARY_PLAN_Z0 和 CAND_COLLARS_PLAN_Z0 分开。所有 Z=0 仅为投影占位，即使有孔口高程也只在表内保留原格。禁止据此作地表、孔迹、竖向范围、采场或实测控制。
- 导出时回读 DXF 对照点线坐标、点序和闭合。进入 3DMine 后，在独立新图中核对图层、点数、首末连接及控制点，另存并回导检查。文件回读不能说明实机已导入成功。核对结果不得直接写回 mapping.json 或用作正式设计。
