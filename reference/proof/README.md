# A3 试笔图

需要回答“这两支线在黑白图上还有区别吗”，先看[两支风向笔样](example-brief.json)。无需工程文件或插件。要查其他图种，可读[试笔索引](index.json)，其中的相对路径指向本仓库的规则、字段结构和虚构核对表。

## 从一张图开始

1. 在工作台「CAD 出图」切到彩色，进入「出图核对 → 供 AI 复核」，复制整页 JSON。只含一条样式的文件不能作为核对表。
2. 在本地运行 [window.py](window.py)。点「粘贴整页 JSON」或「打开核对表」。没有工程时，可选内置的十个虚构图种。
3. 勾选「只看换档或同组」会筛选笔样。点一行选中，再点取消，可以选多行。Esc 清空选择。换筛选会清空选择。
4. 「复制选中」只复制选中的笔样。没有选择时「复制笔样」复制当前列表。空列表不更改剪贴板。内容在本机生成，是否发送由你决定。
5. 「选择目录并生成」始终导出整张核对表中可分离的笔样，写入新目录。取 `proof.pdf` 试印，`P-*.dxf` 逐页查看，`proof.json` 看跳过项、单位和文件摘要。生成器不写工程或样式库，不转换 DWG。

## 看纸面

打印时选 A3 横向、实际大小或 100%，关闭适应页面。先量 P-01 上水平和竖直两条 100 mm 标尺的刻度中心。若比例有偏差，检查驱动、介质、缩放和不可打印边距。屏幕上的笔画粗细仅供辨识。

| 页码 | 用途 | 核对方法 |
| --- | --- | --- |
| P-01 | 打印校准 | 九档道路图线参考、线间净距和工作台线型。0.50 mm 为不足的对照，0.70 和 1.00 mm 供比较 |
| P-02 | 固定的虚构控制样例 | 对照风门图例、主图和黑白效果，核对点形、图框拐角 |
| P-03 起 | 一张核对表或十个默认图种 | 每页最多 16 项。棕色短线提示从 PDF 纸面值换到其他 DXF 线宽档。同字母只在一个图种内比较 |

P-01 的道路示例按 [GB 50162-92 的适用范围](https://gf.cabr-fire.com/m/article-10953.htm)和[第 2.4.1、2.4.6 条](https://gf.cabr-fire.com/m/article-11510.htm)核对。按用途选取笔宽，检查两条平行实线边缘的净距。第 04 区是软件线型示例。其他专业应另核适用标准、图例、符号和审查要求。参阅[道路横断面规则和来源](../ai/rules/RD-02.json)。

同一组表示原色、填充色或 PDF 宽度不同的笔样，使用工作台黑白映射并换到 CAD 线宽档后，描边、线型和相关点样参数一致。还要看图形、方向、相对位置、图层覆盖和打印样式表。相同笔样不能证明图元看起来相同，也不足以判断工程合规。

默认十个样页有 199 条图层记录，其中能分离出 111 支笔，48 支的 DXF 档位与 PDF 值不同，12 组黑白 CAD 笔样相同。两类可能重叠。默认试笔册 P-08 是 UG-04。使用自己的表时从 P-03 开始，前两页仍用虚构样例。

## 给其他 AI 的数据

读取 [index.json](index.json) 的 `sheets[图号]`。先看 `rules` 的来源和适用条件，再看实际图页可用的 `editable`。虚构资料只用来熟悉字段。仅需要讨论色笔时，可提供 `mining-cad-pen-brief/1` 的一部分笔样。该格式不能当作样式或整页核对表。

| 字段 | 怎样解释 |
| --- | --- |
| `samples[].key`、`label` | 工作台图层键和内置名称，忽略外部文本和标签 |
| `width_mm`、`cad_mm` | PDF 纸面毫米和 DXF 实际线宽档毫米。填写预设时用 `preset.widths` 中的整数，单位为 0.01 mm |
| `color`、`gray`、`dash_mm` | 彩色、工作台黑白输出和纸面节距。点标记另列半径、点形及可用填色 |
| `same_gray_cad` | 标记同组。只选几行时可能看不到其他组员 |
| `layers_fields` | 本页该图层可调整的画笔字段。用相应结构复核具体值 |
| `legend_bindings` | 可能联动的图例和对应字段。一个图例可以影响多个图层 |
| `sync`、`explicit` | null 表示未指定，false 表示明确关闭，true 表示开启。explicit 只列图例自身已设的关联字段 |
| `applies` | 取本页实际接管的字段。all 表示有关图例合起来覆盖该字段，partial 表示部分覆盖。空对象表示本图例未接管列出的字段 |

例如 [UG-04 风向笔样](example-brief.json) 原宽 0.72、0.67 mm，DXF 都落在 0.70 mm。可选的[图例试用样式](wind-widths.json)只改正反风向笔宽为 80、60，明确开启这两个条目联动。原有箭头造型和风量不变。此方案是辨识度练习。UG-04 只展示局部，不能替代全矿通风系统图。样例不表示运行过求解器。

把样式贴入「出图核对 → 试用样式」，分别对照主图、图例和彩色、黑白逐页影响。若仅修改图层或仅修改图例，先核对原有同步状态。省略 sync 保留原设置。只在需要改变联动时传布尔值。详见[样式结构和试用](../ai/README.md)及[出图核对指南](../../docs/drawing-review.md)。

## 在源码目录运行

使用可信的完整 r14 源码树，保留 tests 中的虚构图页生成器、reference/ai 和 skills。Windows 下已用工作台的 Python 3.14 环境、ReportLab 和所需中文字体测试。窗口需要 Tk 及桌面会话，PDF 测试使用 pypdf。下面假定 `python` 指向该环境。先在仓库根目录运行，输出目录名需要尚未使用。

```powershell
python -I -B -X utf8 .\reference\proof\window.py
python -I -B -X utf8 .\reference\proof\sheets.py .\proof-book
python -I -B -X utf8 .\reference\proof\sheets.py .\my-proof --check .\reference\ai\checks\UG-04.json
python -I -B -X utf8 .\reference\proof\wind.py .\wind-trial
```

`wind.py` 生成五页虚构试印图。W-01 为纸面毫米，W-02 到 W-05 的 DXF 使用模型空间米，依次是黑白原样、黑白试用、彩色原样、彩色试用。依照锁定视口和指定视图高度核对比例。P 系列 DXF 统一使用纸面毫米。

```powershell
python -I -B -X utf8 .\reference\proof\brief.py --index
python -I -B -X utf8 .\reference\proof\brief.py .\reference\ai\checks\UG-04.json --key VENT_FORWARD --key VENT_REVERSE
python -I -B -X utf8 .\reference\proof\brief.py .\reference\ai\checks\RD-02.json --focus
python -I -B -X utf8 .\reference\proof\test_sheets.py
python -I -B -X utf8 .\reference\proof\test_window.py
```

`brief.py` 省略输入文件时读取标准输入，输出为 UTF-8 JSON。筛选后没有笔样时返回空列表。选错键、输入错误或超过 2 MiB 返回 2。使用整页核对表时只接收相同规则版本的彩色输入。生成器不会将工程路径、名称、原坐标、自定义图签或文字写入笔样摘要。配色和笔宽本身可能具有项目特征，转发前仍要核对所选内容。

`proof.json` 的 `sections[].skipped` 分别统计无单独描边、多值或复合画笔、过大点样、索引外图层、CAD 多值和精度不符。以核对表的实际 DXF 档位为准。若纸面值修约后无法重现原档位或节距，跳过该笔。文字、面填充、完整图符和特殊交接仍需回原图检查。
