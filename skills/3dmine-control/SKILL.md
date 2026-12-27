---
name: 3dmine-control
description: "在 Windows 中操作 3DMine / 3DMINE Plus，用地质报告、勘探附表、设计条件完成露天或地下矿山方案建模、比选、工程量、图册、生产计划和复核。适用于矿山初步设计辅助、钻孔建库与估值、地形 DTM、剖面圈连、块体、境界、道路、井巷、排产、DXF/BLK 交换、阿德采矿和 47 讲视频跟做、实机核验与排错。也用于用户提及的 3DMine 插件练习、选题、做题、批改导出件、复习错题和与本机练习助手同步进度，也支持 mine3d 本地 MCP、从地质报告自动建方案、补资料续建、生成及打开 H 版 3DP、3DS、3DM、BLK，按图层剖切或筛选原块，核对并重开另存几何。用同一井巷联用 3DMine、Ventsim 风路和 SolidCraft 参数总装，核查并回传自由末端长度。将成果联动至 SolidCraft、Ventsim DESIGN、纬地、AutoCAD 2026、GIS 与点云。"
---

# 3DMine 操作与矿山方案设计 · 2.9

用户要跨软件自动同步时，先读[后台保存与共点往返](../mining-cad/references/background.md)。`sync_live_files` 创建可编辑的 Axis 3DS 与 Network VSM，合并保存并生成下一组。核实同节点全部端点。带[通风设施](../mining-cad/references/ventilation-controls.md)的 View 3DP 用于核对断面和图层，不接收图层编辑。原窗口的共点两次实读用 `sync_live_joint`。比较风量时在同一连接用 `sync_live_files` 的 `flows` 读取已接收组，按设计方向定位风路。V04 核对两次存档用 `grade_flow`。原生 F5 回件及可选的重开件见[复测步骤](../mining-cad/references/live.md)。

用户希望不重载就调整巷道时，按[即时联动](../mining-cad/references/realtime.md)核对共享草稿。H 版在「工具 → 编辑线条」选中副本轴线，逐格读两端 XYZ，按 `sync_live_guide` 检查同投影中段和共点清单。全部相邻线重选复读后，才可用 `sync_live_selection` 接收一组共点。修改一根线不保证其他线或实体跟随。整模换版仍需重建与重新载入。

用户要在 GPT 中打开井巷或道路面板时，调用 `open_mining_desk`。需要保存联动时查 `sync_status`，再按[工作台指南](../mining-cad/references/workbench.md)处理。接收本会话已映射的 3DP 或 3DS 轴线。H 版 `editp` 只移动了一个可唯一识别的节点标记时，先看 `marker_moves` 的坐标和所有受影响段，再明确接收。标记、轴线或版本不一致时保留双方。在工作副本中修改，保留来源批次和原始报告。

先识别目标成果、阶段、可用资料和当前软件窗口。教学给出输入、菜单、操作、一个可复核结果和排错。用户要求实做时实际生成、打开、执行或核验到所要求的阶段。任务是从地质报告做设计时，优先执行下面的设计流程。只读取当前分支有关的参考。

当用户明确要求在 H 版打开联用副本，确认 `sync_status` 返回当前会话为 clean，再传会话名、当前 revision 及 `open_in_3dmine=true` 给 `sync_open_h`。启动结果只说明已请求打开。观察应用的图形、属性或另存回件后分项说明。已有未保存窗口不得被覆盖。用户要改多段、留备选稿、看差异或出对照表时用[本地 MCP](references/mcp-local.md)的预览与另建流程。

用户要求复核联用井巷的重叠、贯通、几何量或多段交汇时，按[井巷几何量步骤](../mining-cad/references/quantities.md)读取当前或历史 3DMine 断面。先用 `sync_quantities`，必要时传 `node` 或 `airway_id` 找交体，按同版摘要用 `sync_quantity_report` 交付。判断多重覆盖、斜接和排除范围。几何相交不能单独证明现场贯通，通风计算边界须另列。

用户要求图上改线、移动中段、拉坡、按端点定高、统一断面或交图评分时，读[图上改线](../mining-cad/references/alignment.md)。先用 `sync_route` 核对点序与版本，再用 `sync_route_preview` 只读预演。`open_mining_desk` 可接收原样的 `open_args`。G01–G08 的核对用 `sync_route_lesson`。几何改变后旧存档风量不沿用。

从 Ventsim 存档画风向时，按[后台同步](../mining-cad/references/background.md)在同一连接核对 `flows`。只读图层数据用 `flow_map`，要出独立线图时用 `export_map`。单独打开 Flow.3dp，按 Q_V 和 CTRL 子层、流向索引核对实际流向及设施。保留设计起终点，不把流向图当编辑副本或实体模型。

## 选择入口

跨软件移动风门、密闭等设施时，按[后台同步](../mining-cad/references/background.md)用 `sync_live_files` 的 `start_sites`。在 Sites 的 POS 线只改第 2 点。首点和 AX 不动。俯视重叠先核对批号、图层、风路号、高程。原路径保存后核对下一组 Icons，View 用于查看。

用户要全矿实时跟随或西翼调坡加宽时，读[全矿跟随](../mining-cad/references/live.md)。对云岫井巷教学会话核对 `sync_status`，用当前完整摘要作为 `follow_revision`，由 `open_mining_desk` 打开。只跟随已发布的版本。工作副本监听、跨会话交接和原生 F5 各自核对。

看整矿三维示例时，统一工作台的 `open_mining_desk(example="yunxiu")` 可直接打开五中段、井口、工业广场、场内外道路和风量对照。仅用作离线教学。保存联用按独立的实体井巷、通风教学两份工况核对，虚拟边界不能当作开挖巷道。
传 `airway_id=88` 可在云岫原图或指定 session 中定位 V088。核对单段时调用 `sync_status` 并传 session 和 airway_id，按需加 revision_no 查历史。要新建云岫副本时，`sync_create` 分别支持 `example="yunxiu_physical"` 和 `example="yunxiu_air"`，先核对会话名未被占用。新副本不带旧存档风量。原图和副本的[对照方法](../mining-cad/references/workbench.md#从井巷到会话再回原图)可用于教学。

- 同一封存来源的跨会话改线或云岫实体与通风的几何交接，先 `sync_share_preview`，按[共用几何步骤](../mining-cad/references/workbench.md#把通风改线带回实体再把新断面带回风网)核对冲突、联动段、接收方向和双方版本，再 `sync_share_fork` 另建。原会话和接收方工况保留。核查 3DMine 新工程与外部文件各自的回读结果。
- 同一井巷在三个软件通用、查对应关系或回传 SC 长度时先读[三软件联用](references/shared-model.md)。报告入口用 link_status，独立矩形风网入口用原批次摘要和显式定位。用 link_shared 生成、link_segments 双向查号。总装副本先 link_solid_check，确认需另建长度复核稿且 can_rebuild 为真时再用 link_solid_build。缺数据要区分实体、风路、独立试算与原生解算。
- 由矿山模型联动到其他软件或复查跨软件回件时读[联合建模](references/joint-modeling.md)。先用 `link_environment` 查组件，`link_status` 查已核验项目，再用 `link_build` 新建批次、`link_verify` 复核。独立出图用 AutoCAD 2026，纬地文件按 2014 的宿主处理。井巷可逐段生成 SolidCraft 实体，也可移交 Ventsim 构建初始风网。地理数据与点云见[三维 GIS 交换](references/mine-gis.md)。用户只给报告时，将确需的井巷、道路等原始专题和已确认的设计条件带入首轮计算。
- 实测风量或道路导入时，使用 `vent_f5_prepare` 或 `hint_native_prepare` 建立本轮副本，用对应技能核实软件窗口，完成原厂操作后另存、重开，再以 `vent_f5_check` 或 `hint_native_check` 查回件。分开记录本次计算、旧存档和独立试算。
- 整套交付可从 [mining-cad](../mining-cad/SKILL.md) 进入，先用 suite_plan，再用 suite_build。新机单服务 mining-cad 提供全部工具。原三服务模式继续使用。mine3d 负责编排和原生操作，ventsim 读写模拟文件和试算，hintcad 读写道路交换件。SolidCraft 交互建模沿用已有官方 MCP。没有专用软件时保留可独立核验的成果，逐项报告未完成或未经实机验证的环节。

- 需要从地质报告做设计、在 3DMine 中看原生图或核对另存结果时，先读[原生控制](references/native-control.md)。已连接 mine3d 时先查本次可用工具，使用[本地 MCP](references/mcp-local.md)。查菜单、查练习、交件和建项目均用点名的材料。MCP 未加载或材料在项目根以外时，直接用随包脚本处理指定路径，保留原件。
- 设计任务先 `report_preflight` 确认输入，再 `design_run`。用户要求全流程、原生实操或在软件里看时启用 `open_in_3dmine`，仅生成文件时保持关闭。只有原文可核实设计依据，才用 combined。缺件先完成核查、补表和待办，可补充资料后用 `design_resume` 另建新轮。勿用样例参数填空。
- 再次接手先 `design_status`，核对步骤、待补条件、配套异常和能力缺口。按返回的 next_offset 继续读，处理所有紧要项。已有移交包用 `project_check`。需要新的原生交付用 `native_prepare`。重复前先查状态，避免覆盖或重复启动。原生件已核对不表示工程适用。
- 联合观察优先 overview，算量复核回到设计全图、原始网格与计算表。先 `native_inspect` 取实际层名和范围，再 `native_view` 筛层、切剖面或按品位和高程选块。需要实机时实际打开独立副本。复查运行编号、视口和对象。另存在包外，用 `native_compare` 按相同范围核对，需要重看回件时用 `native_reopen`。报告时分列文件、启动、解包、实际显示、原生另存与重开证据。
- 用户想自己选文件时运行 `scripts/project_workbench.py gui`。原始项目及报告工作台见[我的地质报告](references/project-workbench.md)。两轮资料与任务变化用 compare 核实。矿量复算和专业判断单列。

- 报告井巷进入通风复测时，先读[通风补充表和原生回件](../mining-cad/references/report-air.md)。用 sync_air_preview 核验原段和新条件，按同一版 Word 建实体、通风两套会话。外部计算支路单列。原生复测用 sync_f5_prepare 准备副本，sync_f5_check 核对精确来源，再按意图接收为新版。只读教学对照用 open_mining_desk 的 linxi_air。

## 便携运行环境

Windows x64 发行包和由其安装的技能内置 Python、Tk、报告与图册依赖。仅下载 GitHub 源码时，请用同版本 Release 的便携包补齐 runtime 后运行。即使机器已安装其他 Python，也用本技能所在目录的 runtime\python.exe 调用脚本。以下各参考中的 python、py、C:\Python314 或旧 Python 路径均按这个解释器替换。无需另装依赖。启动练习窗口用同目录 runtime\pythonw.exe 调用 scripts\practice.py gui P12。支持离线选题与生成青岚教学方案。

在 PowerShell 里把 $skillRoot 设为本文件所在文件夹的绝对路径，并使用以下方式。若技能来自已安装插件，请以实际加载的 SKILL.md 位置为准。

~~~powershell
$py = Join-Path $skillRoot 'runtime\python.exe'
& $py -I -B -X utf8 (Join-Path $skillRoot 'scripts\practice.py') verify
~~~

## 一、接到地质报告或设计任务

先读[地质报告到方案](references/design-workflow.md)。不要把教学几何或视频参数混入项目。工作在独立副本，保留原件、版本和坐标控制。脚本相对于技能目录，使用内置的 Python 3.14.10。基础核查和计算使用标准库。PDF 抽取、Word 和 A3 图册分别检查 pypdf、python-docx、reportlab 和中文字库。同一任务需要多个格式时使用可导入这些依赖的本地解释器。

**项目入口**　读[一键生成与重建核验](references/design-project.md)。已有项目文件时优先用 `python -B -X utf8 scripts/design_project.py build 项目.json --out 设计01`，再以相同路径将 build 改为 verify。只有一份原件就从含 geo 的最小项目开始。单份同时含已核实的设计条件及附件时用 combined。按总览状态区分资料不足、部分完成和方案完成。下面列出各阶段的单独用法。

1. 先按项目范围登记主报告、附图附表、许可及设计依据。用 `scripts/design.py audit --geo 地质报告.docx --out 核查01` 初查，按实际资料追加 --geo、--basis、--combined、--support。先核对[原文定位](references/report-source.md)和[界址、孔口及资源量勘验](references/geo-candidates.md)，检查单位、轴序、基准、版本、模型范围和总分量。读取问题清单，不能把任何一个历史数字当成现行设计条件。
2. 有界址或孔口候选时，先核实原表轴序和比例，按[界址与孔口预览](references/boundary-preview.md)保留假设与越界清单。用 `scripts/design_forms.py blank --case 核查01 --mode 露天 --out 补表01` 或地下方式生成针对缺项的空表。已有说明可由助手按原文录入有出处的映射。必要时执行[钻孔到块表](references/drill-model.md)、[石材复算](references/stone-balance.md)或[待选坑底与采场轮廓比选](references/design-options.md)。只为确实无法从资料消解的决定请求补充。缺少参数时完成能核实的章节、图件或清单，明确暂缓计算的部分。
3. 条件齐全后在相同资料上运行 `scripts/design.py build --geo 地质报告.docx --basis 设计条件.docx --out 方案01 --word --sheets --exchange --phases`。单份已含全部条件的报告可改用 --combined。另可指定 --mapping 和 --drill。读 index.html、字段出处、阻断项和专题缺口。复查[几何](references/design-geometry.md)、[切块交量](references/design-cutblocks.md)、[产量、能力和费用](references/design-calc.md)、[分期与年末图](references/design-phases.md)及[原块与裁切块](references/design-exchange.md)。
4. 依条件补做[道路、纵横断与扣重](references/design-road.md)、[井巷断面实体与连通](references/design-drifts.md)、[给排水、供电、物料和风路](references/design-systems.md)。这些输出另存到包外，不改动核验包。执行 `scripts/design.py verify 方案01`，对照原件、原地量与采出量、模型内外边界、未估及年度能力，复查二维图、三维模型、工程量、引用位置和版次。
5. 用[矿量收支核对](references/design-reconcile.md)从原块、分年计划和可追溯资源量单独复算差额。用 `scripts/design_forms.py centroids --case 方案01 --grade GRADE --out 原块01` 生成同尺寸、对齐的原始块质心。真实 H 版用「块体 → 文件 → 导入质心点文件」，核对起始行、类型、单位及编号。分开留存 BLK、主图点线和面、回导质心与 DXF。按[H 版质心核对](references/h-grid.md)逐格验收。需要实机时还要按第三节操作。
6. 核查包状态 blocked 只能用于排错，extracted 表示已取证，study 表示已完成所选方案计算。方案、资源量、工程安全和经济结论须按阶段分别复核。批准、签章、施工和专项评价依[适用依据](references/resources.md)另行完成。

### 桌面和 MCP 连续建模

从一份报告连到 3DMine、SolidCraft 与 Ventsim 时读[报告联用步骤](../mining-cad/references/report-chain.md)。先 design_chain_preview，核对文件与用途，再带对应 input_sha256 调 design_chain_build。用 previous 增补旧轮次，用 existing 沿用已验证的原生工程另建批次。缺断面时用 design_sections_preview 查原始路线、核对逐条条件，再用 design_sections_save 单独生成附件。按返回的 next 补全新名称后再次预检。查看原生场景源文件用 open_mining_desk 传 project。逐项报告不足、实际阶段、版次、未扣重的交叠和原厂复核状态。

### 用户直接给一份文件时

尚未建项目时，CLI 全流程用 `scripts/project_workbench.py design 地质报告.docx --out 本轮`，需要进入实机时加 `--open-in-3dmine`。按实际依据追加 --basis、--tables 等。仅做报告包时用 build。只有原件明确包含设计依据和条件时才用 --combined。该入口复用[报告处理与三种样例](references/from-report.md)，增加输入预检、复核任务和移交基线。阅读 index.html、复核任务.csv、状态.json。移交后以 `scripts/project_workbench.py check 本轮` 只读复查。校验通过与方案完成是两个独立状态。

### 按报告内容选路径

| 手头资料 | 处理步骤 |
|---|---|
| 已有矿量、拐点或块段明细，列名和模板不同 | 按[非标准表格映射](references/report-bind.md)核原单元格与单位，保留审批版本和所在行列，回填 mapping.json。 |
| 报告含定位、测斜、化验和孔内解释四表 | 按[报告附表转钻孔输入](references/drill-report.md)核列、域与缺测，先执行 `python -B -X utf8 scripts/drill_report.py build 资料/映射.json --out 提取`。将项目文件的 drill 指向 提取/建模.json。附表有更动时单独 verify，核数后再重建方案。 |
| 报告含可配对剖面 | 用[剖面实体与块表](references/section-model.md)检查平行直立剖面、同向对应边、解释依据和区间覆盖。对不适配的圈或跨界格保留缺口。 |
| 项目状态为 study | 按[总说明](references/design-volume.md)执行 `python -B -X utf8 scripts/design_volume.py build 项目.json --package 设计01 --out 设计总说明.docx`，用 verify 复核。已有独立计价依据时，另查[建设估算与分年现金流](references/design-cost.md)。 |

交付时先给总说明、图册和成果首页，再附工程量表、逐格模型、条件来源、复算和不足。分别写明由报告取得、由设计任务指定、由计算得到、尚待确认的内容。标出设备缺口、试算工况和重复工程量风险。若源件只支持部分工作，交其可用结果和具体缺项，保留不可计算的量。

## 二、按视频查操作与重建练习

### 选题、做题、核对

从工作台进入“…” → “练习中心”，或直接在对话使用练习工具。两边将同一练习目录、题号和 round_id 视作同一轮。按题卡列出的格式交件。V06 可接收 H 版 3DS，V02 可接收规定图元的 DXF。只核验非道路内容时运行 `矿山非道路自检.cmd` 或工作台“非道路自检”，总数为 118 题，含全部 47 道补充题及 D01。自检的题库读数、文件规则、教学几何往返和独立试算要与实际开窗、操作和交件分别报告。

用户说“插件练习”“开始 P12”“对结果”时，用[练习助手](references/practice.md)。直接运行本技能 scripts/practice.py。未选题先 list 关键词，给出 2–4 题可选。指定课号即 start 课号，发本轮工作目录、材料、做法和待交项目，先隐藏答案。用户交读数用 check 课号 --answers 数值…，交文件用 --file 路径。D01 是从青岚报告生成方案的综合练习，用户要求试算时先 start D01 再 model D01。按逐项反馈纠错，明确读数和文件各自结果。用户要求看解法时提交后用 review 课号 --reveal。status --wrong 查错题，start 课号 --redo 才新开一轮。用户要窗口时 gui 课号。助手与对话共用本机默认进度。128 题共 281 项读数，90 题支持文件核对。文件评分只适用于本套教学资料。出现待复核时检查原文件位置与指纹，重新提交对应结果。使用 `export --out 进度.csv` 导出，按需加 --wrong。


- [主册 27 课对应 80 条视频](references/courses.md)，课号 V01–V80。[补充 47 讲](references/supplement.md)，课号 P01–P47。用 `scripts/run_lessons.py list 关键词` 定位，`scripts/run_lessons.py show P21` 查操作和验算。`scripts/find_menu.py 创建 剖面 切割 --limit 8` 从 H 版标准菜单定位。实际界面不同可指定 --menu。另查[其他教程及规范](references/resources.md)。
- `scripts/run_lessons.py build 练习01` 生成离线目录、127 项讲解、119 组可复算练习、137 份可旋转预览及 DXF 和五组基础材料。在练习目录打开 index.html。用 `scripts/run_lessons.py verify 练习01` 核验生成件。组合练习可能跨多个课号。课程中的爆破及中深孔三节只覆盖已有图件和档案检查，P47 演示风路收支。不能把这些练习当成原功能已经实现的证明。
- 配套书与实机示例在另行提供的合订教程包内。THREEDMINE_TUTORIAL 可指定解压后的教程目录，THREEDMINE_HOME 可指定 H 版程序根目录。没有整本教程时，技能自带练习与回读材料可独立使用。

| 主题 | 说明与配套练习 |
|---|---|
| 地形、标高、等值线、DTM | [主册 01–06](references/terrain.md) · [标志线与地形练习](references/lab-terrain.md) · [网面及有界方量](references/tin-review.md) |
| 露天境界、道路、排土及截水沟 | [主册 07–12](references/pit-road.md) · [几何与工程量算例](references/lab-pit.md) |
| 出图、剖面、矿体 | [主册 13–16](references/sections.md) · [实切与填色](references/cut-review.md) |
| 钻孔与矿段 | [主册 17–19](references/drilling.md) · [原始四表检查](references/drill-check.md) · [H 版四表与估值回读](references/h-samples.md) |
| 块体、矿岩量、估值 | [主册 20–22](references/blocks.md) · [分域、组合样、克里格和距离反比](references/lab-geo.md) · [H 报告复算](references/h-report.md) · [两面约束练习](scripts/lesson_bounds.py) |
| 台阶、年末图、短期计划、井巷 | [主册 23–24](references/planning.md) · [主册 25–27](references/underground-qa.md) · [计划与井巷练习](references/lab-plan.md) |
| 补充实训 | [基础至实体等](references/lab-extra.md) · [贴图、表面、椭球等深入练习](references/lab-detail.md) · [采矿、测量与进度](references/lab-mining.md) |

### 从课程到实机

P07 按[教学钻孔库四表回读](references/h-database.md)检查文本建库及导出差异，P47 有[风网收支与回路练习](references/vent-lab.md)。导出 DXF 后原始图层与网格分别核对，闭线标志变化时只在有原始清单的副本上做[点线恢复](references/restore-lines.md)。

## 三、实机与证据

- 操作桌面前遵守当前 computer-use 技能及工具规则，读[桌面经验](references/desktop.md)与[本机实测范围](references/native-status.md)。先看活动文档、未保存状态、主层、选择集和对话框。避免覆盖原件。需要用户接管时先停止输入，释放按键，等待明确回复再核对界面。
- 生成点线与三角面见[DXF 几何](references/geometry.md)和[样例](assets/example-geometry.json)。[离线预览](references/view-dxf.md)用于检查几何。[拼图与回导](references/bundle-dxf.md)区分闭合位、末点重复、网面分组、坐标精度和文字。H 版中菜单存在、脚本算对、导入、运行命令、原生保存重开和外部复核分别记录。不得笼统标为全部实机通过。
- 本机曾在实体体积调用 Excel 服务器时报错后退出。先保存副本，核对依赖，可以从验证过的闭壳独立算量并说明证据。画布停留在旧图时以新文件、对象查询和命令反馈交叉确认，不能凭残影断言画面效果。
- 普通工作不加载实验插件、不修改软件安装文件、启动项或安全配置。涉及旧接口才读[原生接入边界](references/native-api.md)和[程序版本参考](references/local-profile.json)。用 `scripts/check_environment.py` 只读检查当前安装和旧记录。
