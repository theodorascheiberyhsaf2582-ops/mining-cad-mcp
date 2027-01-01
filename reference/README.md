# 离线制图参考资料

适合查制图依据、试配一个对象的样式，或给离线助手提供可解析的示例。资料包使用 10 个虚构样页，包含 19 项来源和 44 项核对规则。每项来源标明核对深度和适用条件。查正式条文和原图表时应核实版本。

需要一次打包转交时，请参考[离线制图助手整包](handbook/README.md)。统一首页按图种连接三份交互网页、文字技能、命令行、可解析的标准目录和虚构样页。收到整包后先完整解压，直接打开「打开制图助手.html」。

另有独立的[现状图清单](register/README.md)，可[下载单文件网页](register/offline.html)清点图件，或直接读取[图件分组及依据](register/basis.json)。这项工具有单独的虚构练习和校验程序，不需要准备开发目录。

用独立的 [A3 试笔工具](proof/README.md)核对彩色、黑白和 CAD 档位，或只选择两支笔复制给 AI。[试笔目录](proof/index.json)按图种链接回本仓库的实际规则和字段，附有[风向笔样](proof/example-brief.json)。该工具使用完整源码树运行，单独分发的制图参考包不含窗口程序。

## 把说明交给其他 AI

只用文字的入口在 [mine-drawing-standards](mine-drawing-standards/SKILL.md)。目录内有 10 份按图种编写的 Markdown，另有[现状图盘点](mine-drawing-standards/references/register.md)和[笔样及逐页影响](mine-drawing-standards/references/review.md)。普通对话可直接附一份文件。支持读取技能目录的助手可使用完整文件夹。此目录不含可执行程序、工程文件或登录信息。没有启用外部连接的要求。

| 要改什么 | 可单独发送的图种说明 |
| --- | --- |
| 露天采场 | [平面](mine-drawing-standards/references/OP-01.md) · [剖面](mine-drawing-standards/references/OP-02.md) |
| 井巷 | [总平面](mine-drawing-standards/references/UG-01.md) · [局部平面](mine-drawing-standards/references/UG-02.md) · [法向断面](mine-drawing-standards/references/UG-03.md) |
| 通风图 | [局部风网](mine-drawing-standards/references/UG-04.md) |
| 道路 | [路线平面](mine-drawing-standards/references/RD-01.md) · [横断面](mine-drawing-standards/references/RD-02.md) · [纵断面](mine-drawing-standards/references/RD-03.md) |
| 封存图件 | [报告图](mine-drawing-standards/references/REPORT.md) |

每张说明标明适用范围、核对深度、字段举例、图例可能影响的图层及样式 JSON。十个样页的 44 条规则实际引用 18 项来源。总索引的第 19 项为[煤炭矿井制图标准](https://www.chinabuilding.com.cn/article-1068.html)，仅提示另行选标。标准原表未核实的内容请查正式版本。

要复核这一纯文字目录，使用可信的完整源码树。在仓库根目录用兼容的 Python（已测 3.14）运行以下命令。导出时给一个尚不存在的 ZIP 文件名。维护者可用 `--cards` 和一个新目录名重新生成 12 份说明后对照。

```powershell
python -I -S -B -X utf8 .\reference\build_skill.py
python -I -S -B -X utf8 .\reference\test_build_skill.py
python -I -S -B -X utf8 .\reference\build_skill.py --zip .\mine-drawing-standards.zip
```

## 点图准备说明

[选择器](share/)生成独立的「给 AI 的制图说明」网页。页面只加载工作台的 10 张虚构图，以纸面毫米绘制简化矢量预览。替换示例图签的长摘要及提及未附文件的提示。图片不能作为工程资料使用。

1. 打开生成的 HTML，选择图种。可用 `#UG-04` 这样的片段先定位通风图。
2. 选「整张说明」或「只查依据」。要限定对象，直接点图或选「改一个对象」。重叠位置重复点选，点「定位」放大所选区域。图例和主图层有各自的入口。
3. 选定对象后勾选允许变化的字段，填写要求。没勾选时列出可选字段，仍以输入的要求为准。图种和对象分别保留本次打开期间的输入。切换画面颜色只影响预览。
4. 「预览文字」查看要交给 AI 的内容。「复制说明」写入剪贴板，受限时可以手动复制。「保存文件」下载 Markdown。生成的说明默认不含图面坐标。自填内容会出现在输出里，分享前请复查。网页不会读取工程、上传文件或把要求发给任何服务。
5. 输入真实图页时仍以正式工作台的「供 AI 复核」为准。收到样式后，先在「试用样式」对照主图、图例和跨页影响。若联动同一图例会涉及多个图层，按实际字段检查。保存和应用是独立操作。

6. 在「改一个对象」里点「核对回复」。粘贴一份样式 JSON 或单个 JSON 代码块。窗口按当前图种、对象和勾选字段重算结果。未勾选时仅报告样页可用范围。输入由当前页面按对象暂存，刷新后清除。
7. 如果回复多改了线宽、同步或另一个对象，可用「复制纠正说明」反馈给原助手。纠正说明仅拼接内置提示和本次所选字段，不带原始回复和自填要求。允许的字段可只用一部分，未返回的勾选项单独列出。确认值和要求一致后，用「复制试用样式」取得一行 JSON。页面不会访问本机样式库。
8. 样式没有绑定图号。程序可核对结构和已选字段，无法判断自然语言要求、实际页面效果或标准合规性。尤其注意图例原本就已同步的情形。省略同步字段会沿用之前的选择，解除同步也可能改变主图。

### 给能运行命令的助手

[单项回复核对工具](share/CLI.md)只用 Node.js 和仓库里的虚构资料。可查询图种、字段和关联，再用标准输入核对一份拟议样式。支持程序直接读取的单行 JSON，核对成功后提取 `preset` 试用。实际工程请另用 `cad_style_assess` 和逐页影响复核。

生成时需完整源树、虚构样例、工作台 Python 的 ReportLab 和中文字体。以下以配好环境的 Python 为例。Node.js 静态测试读取生成的文件。额外的界面验证需要可用的 Playwright 与 Chrome，`CHROME` 指向 Chrome 可执行文件，使用隔离的离线会话和模拟剪贴板。可视测试只用于本地构建的可信文件，截图放在页面旁的新目录。

```powershell
python -I -B -X utf8 .\reference\test_share_models.py
python -I -B -X utf8 .\reference\share\build.py .\drawing-guide.html
node .\reference\share\test.cjs .\drawing-guide.html
node .\reference\share\test_reply.cjs .\drawing-guide.html
node .\reference\share\check.cjs .\drawing-guide.html
```

## 怎么用

打开 `制图标准速查.html`，左侧选择图种。小屏幕在顶部选择。

- 「核对清单」按关键词过滤本图种的检查项。点单项的来源按钮可核对适用范围、查阅位置和链接。点击站外链接才会上网。
- 「配样式」可用虚构样页练习。选中图层、图框或图例，再选一个对象，勾选要改的字段。要用当前工程的实际字段，可在工作台「CAD 出图 → 出图核对 → 供 AI 复核」选择「整页 JSON」并复制核对表，再点「用自己的核对表」。仅在本页内存处理，已选字段按图种临时保留，清除或关闭后重新选择。
- 右侧并排显示彩色和灰度的属性示意。核对线色、填充和图例同步，比较 PDF 纸面值与 DXF 的实际线宽档。工作台推荐值与规范系列分开提示。线色只改轮廓。同组的多个对象合并为一条样式。点击「查看图例」可定位接管该字段的图例。用「复制样式」或「保存 JSON」取出本组勾选的值，粘贴到工作台「试用样式」，检查实际图纸后再采用。离线示意无法检验排版、实测依据或图面碰撞。
- 「AI 调用」可直接复制核对要求、按图种的规则 JSON 和示例请求。第一步先核适用图纸，第二步查看本页字段，第三步对照图面后决定是否另存。按项目分享资料前确认授权范围。

## 给其他 AI

在线协作可直接从 [仓库内的 JSON 目录](ai/index.json) 或 [使用说明](ai/README.md) 开始，无需下载 Windows 运行库。这里的 64 份 JSON 内容文件与本版离线资料相同。另有面向仓库的目录和校验摘要。

离线资料包含 71 份文件。解压后先读 `manifest.json`。其中 `sheets` 关联图种目录与虚构核对表，`styles` 关联单组样式、预期复核结果和 `请求示例.jsonl` 的行号。每行都是独立的只读请求。工作台的 `cad_ai.py` 从标准输入接收一个请求，详细参数见[制图核对指南](../docs/drawing-review.md)。

`sheets[图号].schemas` 指向「样式结构」中的 29 份 JSON Schema，可离线校验图层、图框和图例的交换格式。UG-03 无独立图例。要收窄到本页实际可调字段，用 `cad_standards` 传 `sheet`、`schema_scope` 和 `check_json`。图层或图例可加 `object_key` 指向一项。之后调用 `cad_style_assess`，在工作台对照实际图面。

| 工具 | 可执行的工作 |
|---|---|
| `cad_standards` | 查专业范围、规则、来源、参考值和可选字段 |
| `cad_style_preview` | 拟定单组参数，读取预览差异和可试用的 `import_json` |
| `cad_style_assess` | 只读核对该页是否有这些字段、谁控制画笔、有哪些参考条目 |
| `cad_style_save_as` | 仅 MCP 支持。先向用户展示，明确同意且摘要和库版本仍有效时才新增一份本机样式 |

### 同一份样式会影响哪些页

用 `manifest.json` 的 `impact_example` 查虚构的两张道路横断面。`pages` 给出每一页的核对表和单页预估，`preset` 是共同的颜色改动。`impact` 是试用后从整组得到的统计，`schema` 列出允许的格式。彩色第一页只改图例，第二页还改了主图。两色转灰后相同。先按页核对，再看同组实际变化，不用一页预估代替整册。

在「配样式」载入各页时，可核对原页号、同组总数和图例当前沿用的画笔。配样式只输出当前分组勾选的项。用工作台「试用样式 → 逐页影响」取得自己图册的统计。详见[操作示例](../docs/drawing-review.md#核对其他页)。

## 在 Windows 上生成

先在本版源码根目录准备[独立开发目录](../README.md)，保留原始换行。以下命令需要 Node.js 和正式 2.9.16 原始发行 ZIP。开发目录必须来自可信来源，构建会运行其中的示例和本地程序。

```powershell
$release = '.\mining-cad-mcp-2.9.16-Win64-Portable.zip'
python -I -B -X utf8 .\tools\prepare_r14.py $release
if ($LASTEXITCODE) { throw '请先检查开发目录' }
$py = '.\dist\workbench-r14\skills\3dmine-control\runtime\python.exe'
& $py -I -B -X utf8 .\reference\build.py
```

已有同版独立开发目录时，从 `$py` 开始即可。输出位于 `dist/drawing-reference`，包括单文件网页、按图号的 JSON、资料 ZIP 和成员摘要。重复构建请用 `--output` 指定新目录。自定义开发目录用 `--kit` 指定，并用该目录内的 Python 运行。

如需离线交互测试，请在配置了 Node.js、Playwright 和本机 Chrome 的开发环境中设置 `CHROME` 为可执行程序路径。执行 `node .\reference\check.cjs`。可在命令后按顺序指定资料目录和开发目录。它检查五种视口、筛选、导出、粘贴本页、字段覆盖，并将生成的候选样式交还本地评估器核对。测试输出写入资料目录旁的新文件夹。

[返回仓库](../README.md)　·　[工作台用法](../docs/r14.md)
