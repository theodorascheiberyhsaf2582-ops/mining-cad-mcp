# 矿山模型工作台 · Mining CAD MCP

**Windows x64　·　2.9.16-r14 源码**　　[构建双案例便携版](distribution/README.md)　·　[从 r13 更新](docs/r14.md#从正式-r13-更新)　　[下载 r4 基础更新](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r4-Win64-Update.zip)　·　[阅读安装步骤](#安装与更新)　·　[查看 A3 样图](qa/workbench-r3/README.md)　·　[下载旧版教学查看器](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/viewer/mining-cad-r3-viewer.zip)

从分层模型查看采场、井巷与运输道路，选择巷段或桩号后，可以在桌面或 Codex 侧栏预览和导出图纸。桌面版可独立运行。　[查看 r4 快捷键、看图技巧与验收说明](qa/workbench-r4/README.md)

**[给其他 AI 的制图目录](reference/ai/README.md)**　[读取 JSON 索引](reference/ai/index.json)　·　[查制图来源](skills/mining-cad/scripts/cad_standards.json)　·　[试两页影响](reference/ai/impact/result.json)。可直接查图种、条款、样式结构和核对示例，无需安装工作台。

**[离线制图助手整包](reference/handbook/README.md)**　按图种打开点图、查依据和文字说明。[核对 AI 回复](reference/share/CLI.md)可识别超出允许范围的对象和字段。附独立组装器及离线交互测试。

**[给 AI 的制图说明](reference/README.md#把说明交给其他-ai)**　[技能入口](reference/mine-drawing-standards/SKILL.md)　·　[风门图例](reference/mine-drawing-standards/references/UG-04.md)　·　[断面点](reference/mine-drawing-standards/references/UG-03.md)　·　[道路横断面](reference/mine-drawing-standards/references/RD-02.md)　·　[点图选对象](reference/README.md#点图准备说明)。每个图种可单独发送一份中文说明。也可以只给出某项允许改的字段和核对依据。

**[A3 试笔](reference/proof/README.md)**　[十个图种](reference/proof/index.json)　·　[两支风向笔样](reference/proof/example-brief.json)　·　[试用样式](reference/proof/wind-widths.json)。用彩色整页核对表试印并核对 PDF 与 DXF 笔宽。可只复制几行笔样给 AI。

**[现状图清单](reference/register/README.md)**　[离线网页](reference/register/offline.html)　·　[核对依据](reference/register/basis.json)　·　[虚构 AI 摘要](reference/register/example-brief.json)。分别盘点露天、地下图件。收图、标注、签认及填报单独记录。

**[r14 逐页影响](docs/r14.md)**　试用一份图层、图框或图例样式，按页查看主图和图例分别改变了多少处。彩色与灰度分开统计。将变化数量复制给其他 AI，核对同组其他页是否受影响。

**[r13 风门分类](docs/r13.md)**　按记录选择普通、自动或调节风门，缺少资料时保留「门型待核」。在风图、UG-04 图纸、风量对照和离线看图器核实门型。给 AI 用的核对表列出当前选列的分类统计。

**[给其他 AI 的样式结构](docs/drawing-review.md#先拿到可以校验的样式结构)**　提供 29 份 JSON Schema。通过 `cad_standards` 的 `schema_scope` 查图层、图框或图例。附上 `check_json` 可按实际图页筛选，传 `object_key` 可只查一个对象。导入前用 `cad_style_assess` 检查本页是否适用，确认图例联动后再决定是否采用。

**[点选提问](docs/r12.md)**　选中线条、图框或图例，直接复制该项的参数和调整要求。查阅 19 项来源与 44 项核对规则，对照 PDF 和 DXF 笔宽，查看图例联动，在图面试用后再决定是否采用。　[AI 调用指南](docs/drawing-review.md)　·　[生成离线速查页和 AI 资料包](reference/README.md)

**[r10 出图核对](docs/r10.md)**　点图定位线、点、文字、图框和图例。核对表区分本图参数、项目样式差异和待核资料。道路 A3 默认主框左留 30 mm，其他边留 10 mm。　[制图依据和 AI 调用示例](docs/drawing-review.md)

**[r9 样式交换](docs/r9.md)**　可为巷道端点、断面特征点和道路标记选择形状。保存图层、图框或图例后，可单独导出这份样式，默认去除原名与图签、图例中的自定义文字。断面编辑区分输入预览和已保存读数，共享草稿在撤回前列出影响范围。

**[r8 上手指南](docs/r8.md)**　用顶部「新建项目」建工程，模块栏的「＋」只给当前项目加模块。在对应设计模块查工程量，改巷道宽高时看原断面叠图，在通风图上按设施类型筛选。CAD 出图支持分别保存图层、图框、图例样式。

**[按桩号核图](docs/r7.md)**　输入里程，核对真实断面。预览时可定位到本桩所在的待核图册，分开查看中桩高差和左右端点高差。桌面和侧栏可以同步断面与定位动作。

**[r6 出图指南](docs/r6.md)**　青峰露天矿增加可量距的 A–A′ 剖面。道路纵断面会跟随当前中桩，保留缺测标记。勾选「同时打包 ZIP」可将本次图纸和清单一起交给离线复核页。

[![青峰露天矿教学工作台](qa/workbench-r3/overview.png)](qa/workbench-r3/overview.png)

**先看图**　[最新复核页](inspector/README.md) 可识别 r9 点符号并按中心量距。　[离线 CAD 图纸查看器](viewer/README.md) 内置三张 A3 教学图。解压后用浏览器打开 HTML，可搜索巷段、开关图层、捕捉端点量距，也能读取自己从工作台导出的整套图纸。

**复核自己的出图**　[获取支持 ZIP 的 CAD 复核页](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/main/inspector/mining-cad-inspector-zip.html) · [读图、记录与比图说明](inspector/README.md)　点 GitHub 文件页的「Download raw file」保存 HTML。可以直接拖入图册 ZIP、一次出图的文件夹或整套文件。一个 ZIP 内有多套图纸时，按图号或目录选图。打开图纸后，按 `I` 点选图元看长度和面积，按 `M` 量距，按 `R` 定位、导出或导入测量记录，按 `D` 对比两版图纸并导出差异。只在本机处理所选文件，关闭前请保存需要的记录。

## 安装与更新

首次使用可按[双案例便携版说明](distribution/README.md)在本机直接生成含两个示例的 r14 程序包，使用一份正式 2.9.16 原始 ZIP 即可。更新现有安装时请按下表逐版操作。到 r4 后还需分别安装 [r5](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/93206f99da955c67bbf1ed65f136c5ec476907fc/docs/r5.md#从正式-r4-更新)、[r6](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/428cc74e1475ef1373faaed3391f86a753f682e8/docs/r6.md#从正式-r5-更新)、[r7](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/2bd1ba46c4b4668546d9ab734e0db9508fe49a29/docs/r7.md#从正式-r6-更新)、[r8](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/45984b1855301fd77f984d358ff25509adb0546d/docs/r8.md#从正式-r7-更新)、[r9](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/e809a75f5e917a800913e50a3d85b58ef9871f36/docs/r9.md#从正式-r8-更新)、[r10](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/8017860db275be151b809d9f5152c9624ec6c440/docs/r10.md#从正式-r9-更新)、[r11](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/644524758dc806426f7a2c0f484a2a529b2fb22e/docs/r11.md#从正式-r10-更新)、[r12](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/eeed873a2a47f542c98d5909fba84f9a49f3f8af/docs/r12.md#从正式-r11-更新)、[r13](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/0b686aaa73340b5cf74346c3ed6685d59da4cefb/docs/r13.md#从正式-r12-更新) 和 [r14](docs/r14.md#从正式-r13-更新)。每版请使用链接所指的源码快照。

| 当前版本 | 操作顺序 |
| --- | --- |
| 首次使用 | 下载 [含 Python 便携包](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/releases/download/v2.9.16/mining-cad-mcp-2.9.16-Win64-Portable.zip) 或 [含课程的一体包](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/releases/download/v2.9.16/mining-cad-mcp-2.9.16-Win64-Complete.zip)，完整解压后依次安装 [r2](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r2-Win64-Update.zip) → [r3](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r3-Win64-Update.zip) → [r4](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r4-Win64-Update.zip) |
| 已有原版 2.9.16 或 r1 | [r2](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r2-Win64-Update.zip) → [r3](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r3-Win64-Update.zip) → [r4](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r4-Win64-Update.zip) |
| 已有正式 r2 | [r3](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r3-Win64-Update.zip) → [r4](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r4-Win64-Update.zip) |
| 已有正式 r3 | [r4](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r4-Win64-Update.zip) |
| 已有正式 r4 | [用 r5 源码生成并安装 r5](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/93206f99da955c67bbf1ed65f136c5ec476907fc/docs/r5.md#从正式-r4-更新)，随后安装 r6、r7、r8、r9、r10、r11、r12、r13、r14 |
| 已有正式 r5 | [用 r6 源码生成并安装 r6](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/428cc74e1475ef1373faaed3391f86a753f682e8/docs/r6.md#从正式-r5-更新)，随后安装 r7、r8、r9、r10、r11、r12、r13、r14 |
| 已有正式 r6 | [用 r7 源码生成并安装 r7](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/2bd1ba46c4b4668546d9ab734e0db9508fe49a29/docs/r7.md#从正式-r6-更新)，随后安装 r8、r9、r10、r11、r12、r13、r14 |
| 已有正式 r7 | [用 r8 源码生成并安装 r8](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/45984b1855301fd77f984d358ff25509adb0546d/docs/r8.md#从正式-r7-更新)，随后安装 r9、r10、r11、r12、r13、r14 |
| 已有正式 r8 | [用 r9 源码生成并安装 r9](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/e809a75f5e917a800913e50a3d85b58ef9871f36/docs/r9.md#从正式-r8-更新)，随后安装 r10、r11、r12、r13、r14 |
| 已有正式 r9 | [用 r10 源码生成并安装 r10](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/8017860db275be151b809d9f5152c9624ec6c440/docs/r10.md#从正式-r9-更新)，随后安装 r11、r12、r13、r14 |
| 已有正式 r10 | [用 r11 源码生成并安装 r11](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/644524758dc806426f7a2c0f484a2a529b2fb22e/docs/r11.md#从正式-r10-更新)，随后安装 r12、r13、r14 |
| 已有正式 r11 | [用 r12 源码生成并安装 r12](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/eeed873a2a47f542c98d5909fba84f9a49f3f8af/docs/r12.md#从正式-r11-更新)，随后安装 r13、r14 |
| 已有正式 r12 | [用 r13 源码生成并安装 r13](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/0b686aaa73340b5cf74346c3ed6685d59da4cefb/docs/r13.md#从正式-r12-更新)，随后安装 r14 |
| 已有正式 r13 | [在本机生成并安装 r14](docs/r14.md#从正式-r13-更新) |

1. 保存编辑，退出工作台并关闭相关服务。将各个更新包分别解压到程序目录以外的新文件夹。请保留原程序目录、更新记录和备份。
2. 将含有 `矿山模型工作台.exe` 和 `manage.py` 的发行文件夹依次拖到该更新包的 `Check.cmd`、`Update.cmd` 上。每次检查通过后再更新。
3. 运行发行目录中的 `检查插件.cmd`。双击 `矿山模型工作台.exe`，打开菜单确认显示所安装的补丁版本。运行 `启动双案例.cmd --check` 可单独核对教学入口。
4. 需要回退时，先用 r14 包的 `Check-Restore.cmd` 和 `Restore.cmd` 回到 r13。再按需逐级还原，每次使用对应版本的还原命令。

桌面需要 .NET Framework 4.8 和 WebView2 Runtime。若独立安装过 Codex 技能，请用更新后的 `安装到Codex.cmd` 同步。保存并关闭旧面板，重新连接 `mine3d` 或重启 Codex 后再打开工作台。首次配置可运行 `检查MCP.cmd` 和 `连接Codex-MCP.cmd`，再让 Codex 打开矿山模型工作台。

## 两个教学项目

双击 `启动双案例.cmd` 进入独立教学工作区，重复启动保留练习记录。继续自己的项目请使用原 EXE 入口。

| 虚构案例 | 可以试什么 | 出图示例 |
| --- | --- | --- |
| 青峰露天矿 | 分层查看台阶、坡道、地质和工业场地，沿 A–A′ 核对剖面 | [OP-01 露天平面](qa/workbench-r3/pit.pdf) · [OP-02 读图](docs/r6.md) |
| 云岫铜矿 | 查看井巷和通风模型，定位 V088 | [UG-02 局部平面](qa/workbench-r3/mine.pdf) · [UG-03 法向断面](qa/workbench-r3/normal.pdf) |

[双案例说明](examples/dual/README.md)　·　[DXF 文件、比例与量距说明](qa/workbench-r3/README.md)　·　[窄屏预览](qa/workbench-r3/narrow.png)　·　[深色模式](qa/workbench-r3/night.png)

## 快捷操作

**[r5 看图与量距指南](docs/r5.md)**　在「看大图」里点「量距」或按 `M`，点选两个模型顶点，查看平面投影或断面距离。可在相邻点之间切换，翻页时清除测量线。导出后可打开配套的离线复核工具。

- 按 `Ctrl+K` 搜索「教学项目」「出图」「DXF」「PDF」等关键词。选择结果后，在当前项目打开相应工具。新建教学方案前可以看到目标项目，完成后可查看它的实际保存位置。
- 在 CAD 预览中点「看大图」，可切换全图、主图、右栏和右下角。放大后拖动看细节，连续检查同卷横断面时，翻页会保留所看的位置。
- 导出完成后，可分别查看文件夹、单张 DXF、PDF 和清单的位置。DWG 和 CSV 只在实际生成时显示。侧栏不支持剪贴板时，可选中路径后手动复制。
- 同一登录会话、同一工作区重复启动普通桌面入口，会唤回已有窗口并保留未提交的编辑。
- 桌面与侧栏连接同一工作区后可联动项目、页面、巷段和桩号。支持独立浏览。未提交的输入只保留在当前窗口。
- 在模型页面或核对后的报告成果页选择「CAD 出图」，可预览彩色或灰度 A3 图纸，输出 DXF 和矢量 PDF。待核道路断面可分卷导出，每卷最多 50 张，附 CSV 索引。
- 单张 DWG 需要本机已授权的 AutoCAD 2026。完成转换后会重新打开核验。其他专业软件及许可须另备。

教学样例仅供学习与复核。所有图纸在完成专业审核前均不得用于施工或安全决策。

## 开发资料

[工作台指南](skills/mining-cad/references/workbench.md)　·　[更新包摘要](SHA256SUMS.txt)　·　[r4 验收](qa/workbench-r4/README.md)　·　[r3 记录](qa/validation-2.9.16-r3.json)　·　[原版下载](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/releases/tag/v2.9.16)　·　[历版功能、课程与完整开发指南](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/0eac12948046bc767c83b22893e0f72615a1870b/README.md)

开发者可在 Windows 上用 Python 3.12 及以上版本准备独立的 r14 开发目录。请在干净的源码目录下运行以下命令，保留 `updates` 下原始的 r3 和 r4 更新包，并备好未解压的原版 Portable 或 Complete ZIP。根目录的 `checksums.json` 保留 r2 基线。准备工具依次重建 r3、r4、r5、r6、r7、r8、r9、r10、r11、r12、r13、r14 清单，遇到已有同名目录会停止。可用 `--output` 另选新目录。

```powershell
python -I -B -X utf8 .\tools\prepare_r14.py '.\mining-cad-mcp-2.9.16-Win64-Portable.zip'
if ($LASTEXITCODE) { throw '请先完成开发目录准备' }
Set-Location -LiteralPath .\dist\workbench-r14
$py = '.\skills\3dmine-control\runtime\python.exe'
& $py -I -B -X utf8 .\manage.py check-mine
& $py -I -B -X utf8 .\tools\test_nonroad.py
$scripts = @(Get-ChildItem -LiteralPath .\tests -File | Where-Object { $_.Extension -in ".mjs", ".js", ".cjs" } | ForEach-Object { $_.FullName })
node --test @scripts
```

非道路回归如有跳过会返回非零退出码。完整运行还需系统允许创建测试链接、可用的 Tk 和匹配的 SolidCraft、Ventsim 示例环境。可先用 `--list` 查看项目。JavaScript 测试需要近期版本的 Node.js。如需复现 r7，请使用[保留 r7 源码的提交](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/tree/2bd1ba46c4b4668546d9ab734e0db9508fe49a29)。如需复现 r5，请使用[保留 r5 源码的提交](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/tree/93206f99da955c67bbf1ed65f136c5ec476907fc)。如需复现 r4，请使用[保留 r4 源码的提交](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/tree/e99b6635e0143020258696085910ebbbcf07536d)。如需复现 r3，请使用[保留 r3 源码的提交](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/tree/2dbe606472ac84ce77b26d1cf0bb2893a3d63b08)。
