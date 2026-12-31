# 其他 AI 怎样调整图纸

从 [index.json](index.json) 选图种。只读 JSON 时无需安装矿山工作台，也无需提供项目目录、图纸或完整标准文本。示例全部来自虚构数据。资料版本为 `2027.01.01.4`，对应矿山工作台 `2.9.16-r14`。

| 想做的事 | 取哪些资料 |
|---|---|
| 先查适用条款 | `sheets[图号].rules` 和对应的 `sources`。核对编号、范围、版本、条款及资料核对深度 |
| 改对象 | `schemas.layers` 列出图层、字段和可选值。拿到真实核对表时再根据 `editable` 收窄 |
| 改图框 | `schemas.frame` 限定外框、图签等字段 |
| 改图例 | `schemas.legend` 限定条目和同步关系。缺少该键的图种没有独立图例 |
| 做一次自测 | 读取 `examples` 中同一项的 `check`、`preset`、`expected` |
| 查其他页 | `impact` 关联两张横断面的单页预估和一份全册变化清单 |

路径相对 [index.json](index.json)。`source_commit` 指向生成这些样例的程序版本。下载时将本目录各文件固定在同一次仓库提交，避免混用后续版本。需要原文、完整图例和设计依据时，请核对正式版本及工程资料。

## 先取小范围

| 图号 | 核对项 | 可试用的结构 |
|---|---|---|
| OP-01 | [露天采场平面](rules/OP-01.json) | [图层](schemas/OP-01-layers.schema.json) · [图框](schemas/OP-01-frame.schema.json) · [图例](schemas/OP-01-legend.schema.json) |
| OP-02 | [露天采场剖面](rules/OP-02.json) | [图层](schemas/OP-02-layers.schema.json) · [图框](schemas/OP-02-frame.schema.json) · [图例](schemas/OP-02-legend.schema.json) |
| UG-01 | [井巷总平面](rules/UG-01.json) | [图层](schemas/UG-01-layers.schema.json) · [图框](schemas/UG-01-frame.schema.json) · [图例](schemas/UG-01-legend.schema.json) |
| UG-02 | [井巷局部平面](rules/UG-02.json) | [图层](schemas/UG-02-layers.schema.json) · [图框](schemas/UG-02-frame.schema.json) · [图例](schemas/UG-02-legend.schema.json) |
| UG-03 | [巷道法向断面](rules/UG-03.json) | [图层](schemas/UG-03-layers.schema.json) · [图框](schemas/UG-03-frame.schema.json) |
| UG-04 | [局部通风复核](rules/UG-04.json) | [图层](schemas/UG-04-layers.schema.json) · [图框](schemas/UG-04-frame.schema.json) · [图例](schemas/UG-04-legend.schema.json) |
| RD-01 | [道路平面](rules/RD-01.json) | [图层](schemas/RD-01-layers.schema.json) · [图框](schemas/RD-01-frame.schema.json) · [图例](schemas/RD-01-legend.schema.json) |
| RD-02 | [道路横断面](rules/RD-02.json) | [图层](schemas/RD-02-layers.schema.json) · [图框](schemas/RD-02-frame.schema.json) · [图例](schemas/RD-02-legend.schema.json) |
| RD-03 | [道路纵断面](rules/RD-03.json) | [图层](schemas/RD-03-layers.schema.json) · [图框](schemas/RD-03-frame.schema.json) · [图例](schemas/RD-03-legend.schema.json) |
| REPORT | [封存报告图](rules/REPORT.json) | [图层](schemas/REPORT-layers.schema.json) · [图框](schemas/REPORT-frame.schema.json) · [图例](schemas/REPORT-legend.schema.json) |

## 从一份样式开始

在 [UG-04 图例结构](schemas/UG-04-legend.schema.json) 中查 `data.items.VENT_DOOR`，或者按单项查询。复制下方一行作为 `cad_ai.py` 的标准输入，MCP 客户端可以使用同名工具和参数。

```json
{"tool":"cad_standards","arguments":{"sheet":"UG-04","schema_scope":"legend","object_key":"VENT_DOOR"}}
```

仅查关键词时另发 `{"tool":"cad_standards","arguments":{"sheet":"UG-04","query":"风门"}}`。单项结构与关键词检索分别使用。有本页核对表时，可为结构请求加上 `check_json`，值是核对表的单行 JSON 字符串，不能传文件路径。

如果只改 RD-02 的双线图框颜色和笔宽，可返回下面这一份 JSON。它可直接在工作台「试用样式」中粘贴。先看第 1 页和第 2 页图框，再确认主图和文字保持原样。

```json
{"schema":"mining-cad-preset/1","scope":"frame","name":"深青双框","data":{"border":"double","color":"#156c69","width":50}}
```

合成示例中，两个图页分别改变 10 个图框对象。输入只包含 `border`、`color`、`width`。该颜色和 0.50 mm 笔宽是本次示例选择。

- `width` 以 0.01 mm 表示。字段取值以样式结构为准。PDF 的纸面笔宽与 DXF 实际采用的线宽档需分别看待。项目配色、推荐笔宽和图例外观不能替代正式标准。
- `sync` 留空表示保留目标的同步关系。明确的 `false` 使用主图原有的图层画笔，主图笔色仍可能变化。条目必须支持该设置。
- 一份样式只写一个分组和允许变更的字段。模型参数、实际风量和图纸审批不属于样式调整。上传前核对材料能否分享，真实核对表可能包含自定义文字或数量信息。

## 为什么要查两页

[示例样式](impact/preset.json) 只改原地面线图例的颜色。第 1 页缺少原地面线，但同组已开启同步。分别比较 [第 1 页](impact/assessment-1.json) 和 [第 2 页](impact/assessment-2.json) 的预估，再看 [工作台逐页结果](impact/result.json)。

| 工作台页码 | 彩色主图 | 彩色图例 | 彩色图框 | 灰度变化 |
|---|---:|---:|---:|---:|
| 1 | 0 | 1 | 0 | 0 |
| 2 | 2 | 1 | 0 | 0 |

`cad_style_assess` 每次只看一页。`review_scope.includes_all` 为假时，不能根据本页的零变化判断整组主图不变。若任务只允许改第一页，示例不应直接采用。数量不说明颜色、线型、图面位置或清晰度。需要实际核图时在「CAD 出图 → 出图核对 → 试用样式」加载样式，再看逐页影响。

## 无需安装工作台的只读自测

在仓库根目录使用 Python 3.12 或更高版本。下例只读仓库中的合成数据，不连接外部软件。

```powershell
python -I -S -B -X utf8 .\reference\verify_ai.py
```

也可在仓库根目录直接运行以下 Python 示例。传给 `cad_style_assess` 的两个参数均为 UTF-8 单行 JSON 字符串。预估不会渲染整套图，也不会打开用户项目。

```python
import json
import subprocess
import sys
from pathlib import Path

folder = Path("reference/ai")

def load(name):
    return json.loads((folder / name).read_text(encoding="utf-8"))

def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

case = load("index.json")["examples"][0]
args = {"check_json": compact(load(case["check"])),
        "preset_json": compact(load(case["preset"]))}
request = {"tool": "cad_style_assess", "arguments": args}
run = subprocess.run(
    [sys.executable, "-I", "-S", "-B", "-X", "utf8", "skills/mining-cad/scripts/cad_ai.py"],
    input=compact(request).encode("utf-8"), capture_output=True, check=True)
result = json.loads(run.stdout)
if result != load(case["expected"]):
    raise ValueError("核对结果与示例不一致，请核对程序版本。")
print(result["sheet"], result["changes"])
```

只需按图号看规则时，可直接读取对应 JSON。需要另存时用正式工作台先预览，再在用户明确确认后调用 `cad_style_save_as`。保存时沿用本次预览的参数、版本和摘要。不会自动套用到项目。

## 维护目录

[核验脚本](../verify_ai.py) 检查内置来源、图种、样式结构、可调字段、示例结果和 [文件摘要](sha256.json)。[构建离线包](../README.md) 后可再检查 64 份内容文件、目录和摘要文件能否逐字节复现。

```powershell
$package = '.\dist\drawing-reference\矿山工作台-制图参考-AI资料包.zip'
python -I -S -B -X utf8 .\reference\verify_ai.py --bundle $package
```

维护时可添加 `--output` 指定一个不存在的新目录。脚本仅接受对应版本的合成资料包。请在更新制图索引、发布版本或生成器时同时重建并复核本目录。

[核对指南](../../docs/drawing-review.md)　·　[核对来源](../../skills/mining-cad/scripts/cad_standards.json)　·　[返回工作台](../../README.md)
