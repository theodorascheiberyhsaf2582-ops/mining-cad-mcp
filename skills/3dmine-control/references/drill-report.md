# 报告附表转钻孔建模输入

适用范围为一个 DOCX 的四张正文表，或一个 XLSX 的四个工作表。按核过的表号、列号、原表头、单位与行数，提取钻孔定位、测斜、化验、孔内地质解释。输出三张 CSV、建模配置和逐格追溯。先取得[原件定位](report-source.md)和[建模依据](drill-model.md)，另核矿界、专题与设计条件。只有叙述、截图、化验表或品位指标时，不能据此补造解释或三维域。

## 从教学例开始

青岚教学包的 `资料/映射.json` 有完整示例，`index.html` 给出了在副本复跑的 PowerShell 步骤。以下命令假定脚本目录为 scripts，项目的“提取”和“方案”均为新目录。

```powershell
python -B -X utf8 scripts/report_source.py 资料/01_青岚铜矿地质报告.docx --out 原件索引
python -B -X utf8 scripts/drill_report.py build 资料/映射.json --out 提取
python -B -X utf8 scripts/drill_report.py verify 资料/映射.json --out 提取
python -B -X utf8 scripts/drill_model.py check 提取/建模.json
python -B -X utf8 scripts/design_project.py build 项目.json --out 方案
```

项目的 geo 包含地质报告，basis 指向设计条件，drill 填 `提取/建模.json`。把映射及追溯文件放进 support。附表另为 XLSX 时也列入 support。项目会再做建模，查 `03_方案/drilling`。若独立估值，执行 `python -B -X utf8 scripts/drill_model.py build 提取/建模.json 独立建模`。项目重建与附表重建分别核对，前者不重新解释映射。原件更新须另建版本并先复查四表。

## 映射规则

1. 顶层 schema 为 `3dmine-drill-report/1`。source.file 是映射同目录的原件文件名，source.sha256 为小写原件摘要。先将 review.confirmed 置为 false。逐项核对版本、原件布局、基准、孔深、角度、品位、缺失标记和已批准的建模依据，把位置与复核说明写入 review.basis。确认完毕才改为 true。布尔值只记录声明，不证明审批。
2. model 使用 `3dmine-drill/2` 的全部配置字段，省去由本脚本生成的 files。evidence 的项目名、平面和高程基准、日期、组分和干湿基要与原件一致。units 必须与 drill_model 一致。解释域的三维约束、物料、类别、密度、轨迹方法、网格、组合及搜索参数均须另有依据。程序不以品位阈值推断矿岩。
3. tables 按 collar、survey、assay、geology 各填一个对象。table 用原件索引的 T006 或 S001 等位置，header 是从 1 开始的表头行，rows 是表头以下直至表末的连续数据行数。每个字段的 columns 值为 `[物理列号, "原表头全文"]`，列号从 1 开始。示例如下。

```json
{
  "table": "T006",
  "header": 1,
  "rows": 10,
  "columns": {
    "hole": [1, "孔号"],
    "n": [2, "北坐标（m）"],
    "e": [3, "东坐标（m）"],
    "z": [4, "孔口标高（m）"],
    "end": [5, "终孔深度（m）"]
  }
}
```

| 原表 | 必填键，按实际列序指定 | 可选键 |
| --- | --- | --- |
| collar | hole、e、n、z、end | 无 |
| survey | hole、md、azimuth、dip | 无 |
| assay | hole、start、end、grade | sample 为全表唯一的样号，domain 为须与解释一致的地质域 |
| geology | hole、start、end、domain | 无 |

4. 表头须明确。可用“孔号”“测深（m）”“方位角（°）”“倾角（°）”“自（m）”“至（m）”“Cu（%）”“样品号”“地质域”。单位也可用 /m、/°、/% 后缀。组分对应 evidence.component。单独 X、Y 无法证明轴序，先核对控制点和坐标说明。测深沿孔长，方位自网格北顺时针，倾角从水平向下为负。仅接收指定表头词表，见脚本 ALIAS 和 header_ok。标题和列号必须同时吻合。
5. grade_storage 为 points 时，1.2 表示 1.2%。仅当整列有效品位是 Excel 百分比格式的数值时用 excel_percent，此时原值 0.012 换算为 1.2。blank_grades 明列所有空品位坐标，如 `["T008R025C005"]` 或 `["S003!E25"]`，无空值时填空数组。未报品位、无记录与数值零分开处理，不接受低于检出限的文字替代数值。
6. 只接收结构简单、列完整、无隐藏或合并歧义的明细表。孔号、样号和域号一律用原始文本，保留前导零。拒绝公式、修订、额外列、未声明空白、重号、摘要变化和精度异常。工作表含合并、隐藏列等，或有复杂版式、分表、尾注、公式、数值格式孔号时，留存原件，另做经复核的规范转录表，留好原表行列对照和更改说明。转录表的追溯仅到该表，仍须核对原件、显示格式与版面。

## 查样段与来源

测深最多六位小数。按孔用十进制深度核对，每条化验必须得到同一域完整覆盖。首尾相接的同域解释段可共同覆盖一条化验，仅输出一次，并保留所有解释行。缺口、跨域和重叠一律停止，连空品位记录也要核对。每孔都需有定位、测斜、解释和化验记录。解释仅需覆盖采样段，不推补其余孔深。每个解释段还须全段落在已给的三维域内。经 drill_model.check 复核轨迹、几何与组合样后才发布。

在追溯.json 的 records.assay 中按 sample 或 csv_line 找到原表的 cells 和关联的 geology，再查 records.geology 中同一 location。追溯文件还含表头位置、Excel 数值样式、原件及映射摘要、生成件摘要和提示。以“组合明细.csv”的化验行回查样品，以“未组合段.csv”区分空白、短尾和无样记录。verify 在临时目录从原件重建，逐文件核对五个输出，不覆盖旧包。建模试算和同源重建均不能证明地质解释正确、已获审查或软件实机通过。
