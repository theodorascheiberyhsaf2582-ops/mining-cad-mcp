# 核对一份 AI 制图回复

供能运行 Node.js 的助手离线自检，也可用于核对其他 AI 的建议。本工具按虚构样图限定对象和字段，不访问项目、剪贴板、网络或样式库。没有安装工作台也能使用。只需可信的 Node.js 和本目录随附的文本。零第三方依赖。

## 先查询，再核对

以下命令从仓库根目录运行。独立包解压后也用相同的相对路径。先列出图种，再选对象、字段。示例用巷道断面的顶点。

```powershell
node reference/share/cli.cjs list
node reference/share/cli.cjs describe UG-03
node reference/share/cli.cjs describe UG-03 layers/SECTION_POINT
```

`describe` 输出对象路径、可用字段和虚构样图的关联。核对时把授权的字段按空格分开。不要从 AI 提议的样式反推允许范围。假定用户只允许改点形和点大小，可用以下示例。

```powershell
'{"schema":"mining-cad-preset/1","scope":"layers","name":"square-140","data":{"SECTION_POINT":{"symbol":"square","point":140}}}' | node reference/share/cli.cjs check UG-03 layers/SECTION_POINT symbol point
```

在命令外生成输入时，用 UTF-8 文本通过标准输入传递。不要把不受信任的回复拼进命令。每次传递一份对象或一段 JSON 代码块，最多 56 KiB。不得重复键名。线宽用 0.01 mm 整数档位，字号和点大小用整数百分比，颜色用小写 `#rrggbb`。例如表示纸面 0.70 mm 应写 `70`，不要写 `70.0`、`7e1` 或 `0.7`。

## 如何处理结果

- 返回的是一行 `mining-cad-reply-check/1`。图种为 `sheet`，目标为 `id`，明确允许的字段为 `allowed`。查询正常结束或单项核对相符返回码为 0。仅核对模式提供 `ok`。
- 核对模式只有 `ok=true` 时才含 `preset`。它是唯一要交给工作台的样式对象。将该对象转为单行 JSON，交给实际页的 `cad_style_assess` 或「CAD 出图 → 出图核对 → 试用样式」。
- `rows` 把返回值换算成纸面线宽或百分比。`omitted` 列出允许却未包含的字段。只改部分字段可能符合要求，请逐项对照原意。
- `bindings` 给出潜在关联。`warnings` 解释联动和复核范围。未指定 `sync` 时沿用原状态，显式开启和解除都有可能影响主图。检查同组其他页、原色和黑白。
- 回复格式、对象、取值或范围不符会返回码 1。无效命令、未勾选字段、输入过大或编码错误会返回码 2。请看 `reason`。这两种情况均不返回可用样式。
- `applied` 和 `saved` 始终为假。样式本身没有绑定实际图页。本工具不会判定工程合规，也无法自动判断建议取值是否符合自然语言要求、字体能否显示或原项目是否已同步。

## 更多例子

| 想要核对的项目 | 放在 `check` 后面的参数 |
| --- | --- |
| 露天采场境界的图例与主图同步 | `OP-01 legend/PIT_RIM color width sync` |
| 局部风网只允许修改风门图例线色 | `UG-04 legend/VENT_DOOR color` |
| 道路横断面图框 | `RD-02 frame border color width` |
| 道路原地面线对应的图例 | `RD-02 legend/EXISTING_GROUND color` |

若仅勾选风门图例线色，回复却附带线宽和同步，工具会指出超出的字段。即使只返回线色，已有同步仍可能把颜色传到主图。请让助手先指出冲突，避免直接切换同步。

## 文件范围

保留 `reference/share/` 下的 [cli.cjs](cli.cjs)、[brief.js](brief.js)、[reply.js](reply.js) 及 `reference/ai/` 目录的 [index.json](../ai/index.json)、`checks` 和 `rules`。独立核对包仅保留这部分资料。索引中的其他样式结构、使用指南和完整资料见[公开仓库](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/tree/main/reference)。
