# 3DMine 控制技能与本地 MCP

Windows x64 · 2.6.0 · 128 道练习 · 5 个技能 · 3 个本机 MCP 服务 · 46 个工具

用报告、附表和有依据的设计条件生成可复核的露天或地下方案。Codex 可通过本地 `mine3d` 服务准备 3DMine Plus H 版工程、选择视图与图层、切剖面、筛选块体、启动工作副本并核对另存件。数据不全时先出缺项和补表。

## 下载与使用

| 下载 | 用途 |
| --- | --- |
| [含 Python 便携包](https://github.com/theodorascheiberyhsaf2582-ops/3dmine-control/releases/download/v2.6.0/3DMine-2.6.0-Win64-Portable.zip) | 完整解压即可打开练习窗口、报告工作台、联合建模和本地自检。 |
| [教程与插件一体包](https://github.com/theodorascheiberyhsaf2582-ops/3dmine-control/releases/download/v2.6.0/3DMine-2.6.0-Win64-Complete.zip) | 另含合订本、离线资料、教学图件和跟做案例。两包选一。 |
| [SHA-256 文件摘要](SHA256SUMS.txt) | 核对下载文件。 |

1. 在较短的本地路径完整解压。双击 **检查插件.cmd** 检查 2.6.0 版、便携解释器、字体和题库。
2. 双击 **打开练习.cmd**、**我的地质报告.cmd** 或 **联合建模.cmd**。需要在 Codex 中调用时再运行 **安装到Codex.cmd**，已有版本会先备份。
3. 本机能运行 Codex CLI 时，先运行 **检查MCP.cmd**，再运行 **连接Codex-MCP.cmd**。新开会话输入「用 mine3d 查本机 H 版是否匹配，再查 P12，不要启动程序」。连接只走本机标准输入输出。已有不同配置或已停用的同名连接会保留。每个服务可单独移除，例如 `codex mcp remove hintcad`。退回旧版前先移除其不支持的连接。

完整安装包已带 Python 3.14.10、Tk 和文档依赖。Codex、3DMine、Ventsim、纬地、AutoCAD、SolidCraft 及相应许可与厂商示例需另备。无需 MCP 也能使用窗口。

## 从地质报告开始

1. 在 `Documents\3DMine项目` 下另建资料目录，放入可读取的主报告和相关依据。报告在其他本机目录时可用**我的地质报告.cmd**或[命令行](skills/3dmine-control/references/native-control.md)。请保留原件。
2. 在 Codex 新会话说「用 mine3d 预检资料目录的地质报告和设计条件，核清单位、坐标、来源和附表。建一轮新项目，资料齐时生成原生工程并打开联合场景，缺资料就出补表」。有钻孔四表、道路、井巷和工况资料时一并指明。
3. 先看项目首页与复核任务。再看同级 `3DMine原生/项目名/index.html`。选场景、图层、切面或筛选条件时先查实际范围。每次打开会使用单独的工作副本，`3DMine运行` 内保留请求、回执和运行编号。
4. 复核 H 版显示的对象和读数，另存到移交包和原生目录之外，再按运行编号核对。需要补资料时可保留上一轮文件和摘要，新增一轮。

已验证的 H 版需另行安装并具备有效许可。安装路径有变时，在启动 Codex 前将 `THREEDMINE_HOME` 设为包含 bin 和 common 的目录。核心程序不匹配时仍能离线生成文件。部分客户端断开会结束子进程，长期编辑请在独立启动的 H 版中打开工作副本。

## 联合建模

打开已完成的报告项目，核对目标、场景和段号，填一个新批次名。生成后检查首页的结果与警告。修改前复制到批次外。在新会话可说「查地下方案的井巷段号，把第一段做成实体，导出风路，缺参数先列出来」或「把露天方案的路线转成纬地交换件，再用 2026 出 DWG 并核对」。

| 服务 | 职责 | 使用说明 |
|---|---|---|
| mine3d · 24 | 报告、练习、原生操作和联动。新增 link_environment、link_status、link_build、link_verify。 | [联合建模](skills/3dmine-control/references/joint-modeling.md) |
| ventsim · 14 | 读取 VSM、井巷风路转换、初始模型、闭环试算、F5 副本与回读、回件映射、已配置的静态情景。 | [风路模型](skills/ventsim-control/SKILL.md) |
| hintcad · 8 | 识别 AutoCAD 2014 和纬地组件、读取示例与项目引用、道路交换、JDZB_IN 导入准备与 JD 回件核对。 | [路线与桩号](skills/hintcad-control/SKILL.md) |

独立 DWG 走 [AutoCAD 2026 控制台](skills/autocad-control/SKILL.md)。[SolidCraft](skills/solidcraft-control/SKILL.md) 的本机 CLI 建立分段实体，交互调参可用原有的官方 MCP。另可导出 [GeoPackage 与 XYZ](skills/3dmine-control/references/mine-gis.md)。五个技能共用 3dmine-control 里的解释器。升级前备份受影响技能，恢复旧版按上次安装记录恢复原状态，配置与工程另行保存。

## 能做哪些工作

- **报告和方案**　预检 DOCX、XLSX、文字 PDF 和文本资料。按所提供的开采方式、设计任务及已核实参数，生成核查与补表，或供复核的方案、图册、三维模型、分期和工程量。仅有勘探资料时不补造设计参数。
- **移交检查**　分轮保存输入副本和文件摘要，核对缺件、改动、计划与矿量。回导 TXT 放在项目外，默认精确比较。核实 H 版导出精度后才选择品位四位小数。
- **练习**　80 道主课、47 道补充课、D01 综合练习，共 281 项读数，90 题可交文件。其中 18 道支持 DXF 核对。交件更改或丢失会提示待复核。可从窗口或 CLI 导出进度与错题。
- **本地 MCP**　可启动设计、补资料续建、复查进度、操作原生副本并生成联合批次。项目根默认为当前用户的 `Documents\3DMine项目`，练习根为 `Documents\3DMine练习`。只向调用客户端返回所需结果，不在外网开启服务。

[原生操作说明](skills/3dmine-control/references/native-control.md) · [技能入口](skills/3dmine-control/SKILL.md) · [MCP 调用和目录](skills/3dmine-control/references/mcp-local.md) · [个人报告与移交](skills/3dmine-control/references/project-workbench.md) · [练习命令](skills/3dmine-control/references/practice.md) · [原生验证范围](skills/3dmine-control/references/native-status.md)

## 复测原厂操作

「联合建模」新加软件内复测。生成批次或以外部摘要核对旧批次，再点「纬地副本」或「F5 副本」。在指定软件中操作并另存，回到窗口点「核对回件」。重新进窗口可凭任务 SHA-256 选择任务目录。MCP 共享这套校验。

- [Ventsim F5](skills/ventsim-control/references/f5.md) 使用 `vent_f5_prepare` / `vent_f5_check`。虚拟例题可选 `vent_demo` 的 `equal` 和 `south_x4`。要分别记录打开时自动计算、手动 F5、警告、另存和重新打开。
- [纬地 JDZB_IN](skills/hintcad-control/references/road.md) 使用 `hint_native_prepare` / `hint_native_check`。从 R2014 入口导入控制折线，保留北东坐标顺序，在独立目录对照 JDW 与另存 JD。
- 这些工具不向其他窗口发送快捷键。用户要求实测时，Codex 另用电脑操作技能执行窗口步骤。没有授权或没有回件时，软件操作和文件检查各自报告。

## 开发与复测

仓库存放技能源码、题库、必要的教学材料和测试。运行库和离线课程随 [Release](https://github.com/theodorascheiberyhsaf2582-ops/3dmine-control/releases/tag/v2.6.0) 分发。GitHub 的 Source code 压缩文件没有内置解释器。已装 Python 3.11 或更高版本的维护者可从同一版本 ZIP 取回运行库，包和文件摘要均须一致。

```powershell
python -B -X utf8 .\tools\restore_runtime.py '.\3DMine-2.6.0-Win64-Portable.zip'
$skill = '.\skills\3dmine-control'
$py = "$skill\runtime\python.exe"
& $py -I -B -X utf8 .\manage.py check
& $py -I -B -X utf8 "$skill\scripts\mcp_setup.py" check --server all
& $py -I -B -X utf8 -m unittest discover -s tests -p 'test_*.py' -v
```

`checksums.json` 记录便携发行文件。修改源码后原清单会提示差异，测试可直接运行对应脚本。第三方组件的许可、字体来源和版本清单随运行库保留。不要把个人报告、练习记录、配置与工作稿提交到仓库。

## 本机验证范围

H 版实机抽查了露天联合图、工程另存、切面重开和 BLK 显示读数。MCP 按文件和运行编号控制独立副本，不接管已有活动图。右键显示和另存经软件界面操作。文件相符和启动成功不能单独证明画面正确。支持的 3DP 为本工具生成的点线和三角网，BLK 限零旋转、同尺寸网格及单列品位。方案、计算和图纸供专业复核，仍需按项目条件论证与签审。

教学环境中 Ventsim DESIGN 6.0.1.8 的等阻与增阻两组均实按 F5，分别观察到两支 10.0 / 10.0 和 13.3 / 6.7 m³/s，均报告 4 次迭代成功。等阻组另存、重开及文件核对通过。增阻组在该次计算后另存不可用，重启后为 Viewer。当前仅有这次操作的画面和另一时点的留档。原厂静态脚本求解未验证。

纬地在 AutoCAD 2014 实际执行交点导入时遇到软件锁限制，未取得本轮 JD。已单独比较原厂示例 2 的两份文件，19 个控制点坐标对应，3 个点的曲线参数有差异。GIS 与点云支持文件交换。合订教程沿用前版，新功能见上述说明。
