# 试笔和影响范围

矿山工作台 2.9.16-r14　·　制图资料 2027.01.01.4。以下均为虚构教学数据。

## 先认输入

| schema | 适合做什么 | 不能据此推断什么 |
| --- | --- | --- |
| mining-cad-check/1 | 读取本页 editable 的对象和字段，核对单份预设 | 其他页也有该对象 |
| mining-cad-pen-brief/1 | 核对选中的纸面笔样、换档和联动 | 真实坐标、完整图符和其他组员 |
| mining-cad-impact/1 | 定位同图种受影响的页码和分区 | 某一图元的位置或资料是否齐备 |
| mining-cad-preset/1 | 在试用样式中导入一组差异 | 已经应用或已保存 |

## 先看笔，再看图

`width_mm` 是 PDF 纸面值，`cad_mm` 是 DXF 线宽档。预设 `width` 用 0.01 mm 的整数档，从 `preset.widths` 中选。`color` 是原色，`gray` 是工作台黑白输出。`dash_mm` 是纸面节距。核对表的 `dxf_mixed` 或 `mixed` 若列出多值，不能选第一项代表整层。控件可能近似原线宽，检查 `original`、`paper` 和 `dxf`。

`same_gray_cad` 同字母仅在同张核对表里比较。相同的笔样仍可能画出不同箭头和线形。筛选、点选或跳过多值记录都会使输入不完整。黑白同组可以提醒试印，不能据此判定工程合规。

## 核图例联动

`legend_bindings` 列出可能接管当前图层的图例和字段。`sync` 为 null 时原设置未指定，false 表示明确关闭，true 表示开启。`explicit` 是图例自己已设置的笔画，`applies` 按字段列出主图接管范围。all 为相关图例合计覆盖该字段，partial 表示部分覆盖。同一图例可能关联多个图层。需要完整范围时回查整页 `overrides` 和图例 `controls`。

用户只改图例时，先核之前是否联动。已开启时，继续改色和关闭联动都可能改变主图。若要求主图保留原貌，应说明冲突并分别比较复原方案，不把 `sync:false` 当作保留当前主图的保证。

例如四类设施共用虚构风图的 `VENT_ANCHOR`。整层补回风门原色可能同时改掉风窗等设施的定位点。若无法满足主图保持原样，先说明影响，不擅自改共享图层。只想保留原同步设置时，省略 `sync`。不要把摘要中的 null 填入样式。需要明确开启或关闭联动时，只给支持该字段的图例项传布尔值。

### 两支风向笔样

| 图层 | PDF 毫米 | CAD 毫米 | 黑白色 |
| --- | --- | --- | --- |
| VENT_FORWARD | 0.72 | 0.70 | #161616 |
| VENT_REVERSE | 0.67 | 0.70 | #161616 |

虚构练习只要求改变正反风向笔宽，并让相应图例与主图联动。回传的试用样式如下。

```json
{
  "schema": "mining-cad-preset/1",
  "scope": "legend",
  "name": "黑白风向笔宽",
  "data": {
    "items": {
      "VENT_FORWARD": {
        "width": 80,
        "sync": true
      },
      "VENT_REVERSE": {
        "width": 60,
        "sync": true
      }
    }
  }
}
```

本例保留原色和箭头。风向、风量和风阻由工程资料决定。局部试印不能替代全矿通风系统图或求解记录。

## 比较相邻图页

按 `columns` 指定的顺序读取每行，`number` 是原册页码。`color` 与 `mono` 分开列出。只覆盖对应图种。不要把数值当成图纸数量或变更的工程量。

```json
{
  "schema": "mining-cad-impact/1",
  "sheet": "RD-02",
  "page_family": "RD-02",
  "scope": "legend",
  "origin": 1,
  "total": 2,
  "family_count": 2,
  "columns": [
    "drawing",
    "legend",
    "frame"
  ],
  "rows": [
    {
      "number": 1,
      "color": [
        0,
        1,
        0
      ],
      "mono": [
        0,
        0,
        0
      ]
    },
    {
      "number": 2,
      "color": [
        2,
        1,
        0
      ],
      "mono": [
        0,
        0,
        0
      ]
    }
  ]
}
```

同一项图例改色在第 1 页只影响一处图例，第 2 页还影响两处主图。两页的灰度均无变化。只看第 1 页或只看灰度都会漏掉主图影响。

## 实际试用

若有同版工具，用 `cad_standards` 查适用范围。传入 `sheet`、`schema_scope` 和本页 `check_json` 可收窄结构，图层或图例可再传 `object_key`。用 `cad_style_assess` 传入字符串格式的 `check_json` 及 `preset_json` 复核。需要看当前样式库差异时可运行 `cad_style_preview`。

没有工具时明确标记为待试。在「试用样式 → 对照图面 → 逐页影响」查看非零页，回到对应页核实际位置。若要送打印，先用 A3 横向实际大小量 100 mm 双向标尺，再看线宽、标注、遮挡和打印样式。
