# 把勘探报告里的非标准表格接到方案核查

适用于已有 [设计核查包](design-workflow.md) 且有可定位明细表的情形。一次确认一组列和连续行，工具按原行序逐格建立出处。生成的 `mapping.json` 含原有和新增绑定，可直接传给同一批原件的 `design.py audit` 和 `build`。使用技能目录的脚本，Python 3.10 以上，整个教学案例仅用标准库。

## 十分钟练习

以下命令在技能根目录下的同一个 PowerShell 会话执行。输出全部放在新的教学目录。示例使用虚构地下矿，演示 X 为北、Y 为东以及 kg/m³ 到 t/m³ 的换算。其他项目应回原件确认，不能套用本例的轴序或列号。

### 1. 生成七份虚构资料，先核查

~~~powershell
$py = if (Test-Path C:/Python314/python.exe) { "C:/Python314/python.exe" } else { "python" }
$S = (Resolve-Path ./scripts).Path
$W = Join-Path $env:TEMP ("矿表练习-" + [guid]::NewGuid().ToString("N"))
& $py -B -X utf8 "$S/report_bind.py" demo --out "$W/demo"
if ($LASTEXITCODE -ne 0) { throw "未生成练习资料" }

$arglist = @()
Get-ChildItem "$W/demo/*.csv" | Sort-Object Name | ForEach-Object {
    $arglist += @("--combined", $_.FullName)
}
& $py -B -X utf8 "$S/design.py" audit @arglist --out "$W/audit"
if ($LASTEXITCODE -ne 1) { throw "本练习首次应返回 1，检查输出" }
& $py -B -X utf8 "$S/report_bind.py" preview --case "$W/audit" --out "$W/overview"
~~~

首次核查已识别 68 条记录，返回 `blocked`，缺矿权水平多边形和带空间位置的矿岩块体表。对照 `audit/问题清单.csv`、`audit/candidates/勘验问题.md` 和 `overview/表格预览.csv`，再查看原件。表 3-4 第 1 行写着 X 为北、Y 为东。第 2 行写坐标名，第 3 行另列米。第 4 至 7 行是界址点 J1 至 J4。附表 6-1 第二列为北，第三列为东，第十列为干体积质量。

### 2. 选表并核对列

~~~powershell
& $py -B -X utf8 "$S/report_bind.py" preview --case "$W/audit" --out "$W/preview" --select S02/CSV:矿权拐点:2-3:4-7 --select S03/CSV:矿岩块段:2:3-4
if ($LASTEXITCODE -ne 0) { throw "检查来源号、表号和行范围" }
Get-Content "$W/preview/候选列.csv" -Encoding UTF8
~~~

对照 `preview/目标字段.json` 和原始表格。打开 `preview/template.json`，确认附表 6-1 的 11 个字段和单位。模板中每个字段对应 `[物理列号, 原始单位, 单位所在行]`。文本用 `[列号,"文本",null]`。数字须有同列上方的显式单位。模板留空的地方要查原件填写，所有建议均可修正。

本例界址点的 X、Y 两列不会自动指派。以下命令仅演示已核清这两份虚构表后的填写方式。也可编辑模板副本，保留摘要和所有键。

~~~powershell
$config = Get-Content "$W/preview/template.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$boundary = $config.tables[0]
$blocks = $config.tables[1]
$boundary.columns.矿界东 = @(3,"米",3)
$boundary.columns.矿界北 = @(2,"米",3)
$boundary.east_north = @(3,2)
$boundary.axis_basis = "表3-4首行注明 T01 平面 X北 Y东"
$boundary.note = "按表3-4界址点 J1 至 J4 原序，单位取第3行"
$boundary.confirmed = $true
$blocks.east_north = @(3,2)
$blocks.axis_basis = "附表6-1第2行明示中心东、北坐标，T01"
$blocks.note = "附表6-1的 K1 和 K2 为全部原矿，干基 TFe"
$blocks.confirmed = $true
$config | ConvertTo-Json -Depth 10 | Set-Content "$W/confirmed.json" -Encoding utf8
~~~

### 3. 生成映射，回原件复核并生成方案

~~~powershell
& $py -B -X utf8 "$S/report_bind.py" bind --case "$W/audit" --config "$W/confirmed.json" --out "$W/binding"
if ($LASTEXITCODE -ne 0) { throw "检查绑定错误，保留原核查包" }
$M = "$W/binding/mapping.json"
& $py -B -X utf8 "$S/design.py" audit @arglist --mapping $M --out "$W/checked"
if ($LASTEXITCODE -ne 0) { throw "查看 checked/问题清单.csv" }
& $py -B -X utf8 "$S/design.py" build @arglist --mapping $M --out "$W/study"
if ($LASTEXITCODE -ne 0) { throw "查看 study/问题清单.csv" }
& $py -B -X utf8 "$S/design.py" verify "$W/study"
~~~

核对 `binding/新增出处.csv` 中新增的 30 条绑定。第一点东坐标应来自 S02 的 R004C003，单位来自 R003C003。K2 密度应来自 S03 的 R004C010，单位来自 R002C010，2700 kg/m³ 折成 2.7 t/m³。两块各为 40 × 40 × 10 m，合计 86,400 t，加权平均品位 40%。第二次核查应为 `extracted`，共 98 条，构建应为 `study`。核验通过后仍须查看方案的缺项和提示。该练习省略了多项工程专题。

## 换成项目资料

先按 [原件索引](report-source.md) 和 [报告勘验](geo-candidates.md) 核对版本、冲突和取证局限。项目首次用原件实际角色调用 `design.py audit`。已有手工标量映射时同样附上 `--mapping`。初次 `preview` 不给 `--select` 可浏览全包所有支持的物理表，每表取首 8 行及末 2 行，最多显示前 24 列，每格 80 字。按范围选表后，`候选列.csv` 会列出选中表头和首行的列、可能的字段及单位、前两行样本。文本摘录可能截断，请以原件与 `sources/sources.json` 为准。

- `--select S01/T006:矿岩块段:2:3-170` 指第一个来源的第六张 Word 正文表，第 2 行表头，第 3 至 170 行为完整明细。表号使用抽取编号，印刷表号写进 `note`。Excel 示例为 `S03/S001:地表顶点:4-5:6-205`，CSV 和 TSV 为 `S02/CSV`。资料号按原 `mapping.json` 为准，使用从 1 起的物理列号和逻辑行号。多行表头紧邻数据，最多 16 行。
- 可重复给出 `--select`，每类目标只选一段连续明细。同批地质表可选矿权拐点、矿岩块段、地表顶点、地表面片。方案条件表可选坑底拐点、路中控制点、中段清单、开拓中心线、巷道中心线、采场轮廓。综合资料可含两类，辅助索引资料不能绑定。
- 逐列核对坐标系、分带、基准面、成分、矿岩分类、块心和三向全尺寸。按原序填完整明细范围，排除表题、合计和脚注，在 `note` 中注明范围和取值理由。数值须为单一数字。单位可单独占表头一行，或使用例如“高程（米）”“体积质量（kg/m³）”的列名。单位不清、缺项、页间断表或同表两组口径时先核清，不能通过缩短取值范围绕过问题。
- 坐标表另填 `east_north` 为东、北物理列号，`axis_basis` 写明确依据和位置。出现独立 X、Y 列时写清“X北 Y东”或“X东 Y北”。没有依据时停在预览。工具只能检查部分明示矛盾，无法判断人填的方向是否真实。地表顶点的 `index_col` 须指向从 0 连续递增的独立序号列，三角形索引须在表头明示零基。巷道、采场逐点重复编号，同一对象连续排列，采场顶底标高应一致。重复属性另存 `repeated.json`。
- 确定无误后逐表将 `confirmed` 改为 `true`。模板与核查包清单摘要绑定。保留 `confirmation.json`、`review.json` 和对应版本原件，查 `新增出处.csv` 中各字段完整位置。原核查中已识别字段及冲突保留。其他必需字段缺失时仍能导出补充映射，查看 `missing` 并继续补证。按原件相同次序、角色和内容重新核查。若更换文件、角色或顺序，重新制作模板并核对。
- 每次只写全新独立目录，禁止把预览、确认件或输出放入原核查包。命令返回 2 时本次未成功。映射写出只表示列绑定通过，后续须检查 `design.py audit`、`build` 和 `verify` 各阶段状态。

## 不支持的输入

原始钻孔、测斜、化验请走 [钻孔试算](drill-model.md)，不能把孔口或块段汇总表当作空间矿岩块。PDF、图像和叙述段落缺少可直接定位的物理列，需另作经复核的转录表并保留原文件摘要、页码、表格和逐行对应关系。Word 嵌套表、合并或错位列、含公式的取值、标记为隐藏的行或工作表、未决修订、模糊量纲和一基面片不能直接批量绑定。Excel 隐藏列、Word 域和隐藏文字、未选列及范围以外的冲突仍要人工检查。程序不会执行公式、补零、换轴、拼接同类表或覆盖已有数组。


