# 用 mining-cad 连接 Codex

即时草稿工具为 `sync_live_state`、`sync_live_edit`、`sync_live_undo`、`sync_live_publish`、`sync_live_solidcraft`、`sync_live_guide`、`sync_live_selection`、`sync_live_joint`、`sync_live_files` 和 `sync_live_controls`。详见[即时联动](../../mining-cad/references/realtime.md)。

2.9 的[矿山模型工作台](../../mining-cad/references/workbench.md)支持对话内打开、保存联动、版本核对及纬地道路转三维。95 个登记接口中有 94 个可供模型调用，另 1 个仅供面板使用。

新机默认通过一个标准输入输出接口调用 95 个工具。原来的 mine3d、ventsim、hintcad 仍能分别使用，三者工具并集与统一服务相同。不重复登记。见[统一技能](../../mining-cad/SKILL.md)。

MCP 是本地调用入口。练习窗口、对话与本机工具调用同一套校验脚本。选择能满足任务的入口即可。同一提交只记一次，写入后先查现有记录，再决定是否需要重试。

## 连接和自检

1. 在 Windows x64 发行包根目录双击 **检查MCP.cmd**。它会从随包 Python 启动隔离子进程，核对初始化、工具列表、P12 检索、Ventsim 程序状态、纬地宿主和 ping。无需先启动 3DMine。
2. 在使用 Codex CLI 的电脑上先双击 **安装到Codex.cmd**，再运行 **连接Codex-MCP.cmd**。只登记已安装版本。首次登记使用 mining-cad。检测到既有分立配置时沿用原模式，已有不同命令或停用的同名连接保持原状。
3. 新会话先试「用 $mining-cad 查 P12，先不做题」。也可让它根据项目名调用 suite_plan 查看可交付内容。
4. 检查单入口注册可用 codex mcp get mining-cad。分立模式请替换成对应服务名。只移除指定注册使用 codex mcp remove 后跟对应名字，原项目仍会保留。

在本机的 PowerShell 里也可以从技能目录执行以下命令。若设置了 CODEX_HOME，使用其下的 skills 目录。检查命令不修改配置，register 命令将连接写进 Codex。

~~~powershell
$home23 = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { "$HOME\.codex" }
$s = Join-Path $home23 'skills\3dmine-control'
& "$s\runtime\python.exe" -I -B -X utf8 "$s\scripts\mcp_setup.py" check --server all
& "$s\runtime\python.exe" -I -B -X utf8 "$s\scripts\mcp_setup.py" register --server all
~~~

若资源管理器中找不到 Codex CLI，可在能运行 codex 的终端执行上面两条命令。其他支持本机 stdio 的客户端也可直接指定上述解释器，参数依次为 -I、-B、-X、utf8 和 scripts\mine_mcp.py 的绝对路径。无须监听端口、网络转发或密钥。

## 兼容服务 mine3d 的 71 个工具

其他两个服务共享项目目录和解释器。ventsim 的 14 个工具、hintcad 的 10 个工具和参数示例见[联合建模](joint-modeling.md)。只登记一个时，把 all 换为对应服务名。查看现状用 status 代替 check。

| 调用 | 适用范围 |
|---|---|
| open_mining_desk | 默认打开或传 project 看报告、session 看工作副本、example 看云岫全矿或林溪风量存档、road 看道路，四选一。 |
| design_chain_preview、design_chain_build | 先核对来源与目标，再以相同输入和 input_sha256 生成报告、可选批次和会话。[示例](../../mining-cad/references/report-chain.md) |
| design_sections_preview、design_sections_save | 先按 project 查路线，再按 expected_sha256 和 routes 预演，最后带 preview_sha256 另存附件。 |
| sync_air_template、sync_air_preview、sync_air_fork | 按当前报告会话取表、查补充条件、另建实体或通风方案。[字段与核对](../../mining-cad/references/report-air.md) |
| sync_f5_prepare、sync_f5_check、sync_f5_accept | 按会话准备独立零初值、核对存档，明确接收时另存一版。程序不执行原生按键。 |
| mining_desk_request | 仅限应用内部使用。 |
| sync_status、sync_create、sync_watch | 查目录、查差异、新建会话和启停监听。 |
| sync_edit、sync_apply、sync_restore | 提交参数、核对回件或取回历史几何，均检查版本。 |
| sync_open_h | 仅在明确要求时，用当前 revision 与 open_in_3dmine=true 打开校验过的 H 版工作副本。 |
| sync_preview、sync_batch | 预览一组 changes，核对后以相同改动和 preview_sha256 另存一个版本。 |
| sync_fork | 用 new_session 从当前版、from_no 指定的历史版，或已预览的改动另建独立方案。 |
| sync_share_preview | 按双方最新版本核对共用节点、矩形断面和受影响井巷，逐项处理冲突。 |
| sync_share_fork | 沿用准确预览参数、选择和摘要，另建新会话，保留接收方通风条件。[联用步骤](../../mining-cad/references/workbench.md#把通风改线带回实体再把新断面带回风网) |
| sync_route、sync_route_preview | 按点序查询平距、方向与坡度，预演平移、连续调坡、固定两端或调整断面。把 open_args 直接传给 open_mining_desk。[图上改线](../../mining-cad/references/alignment.md) |
| sync_route_lesson | 列出 G01–G08，读题、用 changes 核对草案，或省略 changes 复核已存版本。评分不写入工程。 |
| sync_quantities、sync_quantity_report | 按版号复核井巷合并体积，用 node 或 airway_id 筛选明细。导出全量报告时去掉筛选和分页，带上 quantity_sha256。[井巷几何量](../../mining-cad/references/quantities.md) |
| sync_compare、sync_report | 核对两版或两个相容的会话，按 B 减 A 展示差异。导出时传原比较参数及 comparison_sha256。 |
| mine_menu | 在已安装的 H 版菜单中按关键词查命令。只读，不执行菜单。 |
| practice_search | 按关键词、编号或类别检索。file_only 为真时仅列支持交文件的题。 |
| practice_start | 指定 code 开始或继续。返回 round_id、材料和提交目录。明确要求重做才设 redo。 |
| practice_submit | 同一 code 和 round_id，answers 按题目次序，submission 相对于该轮「提交」目录。可交其中之一或同时交。四张表直接在提交目录时传一个点号。 |
| practice_progress | 看最新一轮的进度与待复核项。未交到本轮提交目录的旧文件，不会通过 MCP 到任意路径取证。 |
| practice_d01 | 先开始 D01，再带其 round_id 从已校验的青岚教学材料生成方案。 |
| report_preflight | 只读预检报告、角色和映射，返回文本项数、主题线索及提示，不返回报告正文。 |
| project_build | 在项目工作区下新建单层目录。状态 blocked 时先查补表，partial 查未完成项。study 仍是复核稿。 |
| project_check | 复查已登记的项目。可提供包外 H 文件及包外留存的基线摘要。 |
| design_run | 从点名报告新建一轮，按已知条件计算方案、复核移交、建原生工程。open_in_3dmine 可请求打开。 |
| design_resume | 复查 previous 对应的上轮副本，追加依据和专题资料后，另建新的 project。 |
| design_status | 核对项目和已有原生件。分页查看进度、待补事项、能力缺口。 |
| native_status | 查询安装版本。加 run_id 后看本次副本、解包记录、同一进程是否还在运行。 |
| native_prepare | 从已完成的报告项目建原生包。再次调用仅核验，不覆盖。 |
| native_check | 对照原始图和质心逐项复核几何、属性、场景清单。 |
| native_inspect | 从已核对的项目查场景图层、模型范围或原始块体属性分布。 |
| native_open | 在已识别的 H 版中打开本轮场景的独立工作副本。 |
| native_view | 从核验件生成选层、定向、剖面、筛选块体或外表面副本。可直接用 H 版看。 |
| native_compare | 对照原场景或本次 run_id 核对独立工程、几何、块体、质心或显示读数。 |
| native_reopen | 按回件摘要复核后重开其几何或一致的 BLK。源工程保留。 |
| suite_plan | 按项目核查可用专题、场景和条件，返回两项基线。 |
| suite_build | 按同一轮基线生成适用的整套成果并复核。 |
| link_environment | 查看本机 3DMine、AutoCAD 2026、SolidCraft、Ventsim、纬地宿主和数据交换能力。 |
| link_status | 查询项目、成果类型、可用场景和真实井巷段号。 |
| link_build | 从已核对项目向所选目标生成联合建模批次。 |
| link_shared | 同一井巷生成 3DMine、Ventsim 和 SolidCraft 总装。[参数和步骤](shared-model.md) |
| link_segments | 按路线、段号、风路号、总装体反查。 |
| link_solid_check | 核对工作区内另存的 SC 总装副本，识别毫米长度调整与节点冲突。 |
| link_solid_build | 对已核过的自由末端长度另建三软件复核稿。 |
| link_verify | 复核批次摘要、文件清单及移交基线。 |

- [后台读写与原窗口共点](../../mining-cad/references/background.md) 使用 sync_live_files 和 sync_live_joint。
- [设施试算](../../mining-cad/references/ventilation-controls.md) 使用 sync_live_controls。

## 联用副本与方案

1. 先从 `sync_status` 拿到会话的 `revision`。要查待交接副本，给 `verify=true` 与 `include=true`。保留 `ticket`，任何文件变化都要重新核对。恢复中断前保全副本。
2. 例如在星岚第 1 版预览 `changes=[{"airway_id":11,"field":"length_m","value":29}]`。坐标字段为 start_m 或 end_m，顺序为东、北、高。宽高只用于适用的矩形风网。一组最多 250 项。预览不会改项目。
3. 要保留原会话，用新的 new_session 调 sync_fork。要更新本会话，用 sync_batch。传相同会话、revision、changes 与 preview_sha256。真实项目必须给 reason。预览不通过、收到外部变更、版本摘要有误时停止写入并说明差异。
4. 比较同会话传 from_no 与 to_no。跨会话传 other_session 与 other_revision，两个 revision 都取各自的最新值。使用 offset、limit 分页阅读差异。导出 sync_report 时去掉分页，沿用比较范围和 comparison_sha256。输出为工作区下的新文件夹。
5. 原生软件中只改工作副本。H 版编辑点只移动一个节点标记时，`state=review`，核对 marker_moves 中的节点及相连风路后用 `sync_apply` 和当前票据接收。旧标记、重排或冲突会被拦截。使用 reset 归档回件并恢复副本时即使几何不变，也会留下新历史记录。

## 设计与原生操作

详见[原生控制与证据](native-control.md)。下面是按调用顺序的参数示例，文件名和坐标只供演示，真实项目须从已核对的来源和场景取得。每个对象单独调用相应工具，不能整段作为 JSON 发送。

~~~text
report_preflight  {"report":"资料/地质报告.docx","basis":["资料/设计条件.docx"]}
design_run        {"project":"第一轮","report":"资料/地质报告.docx","basis":["资料/设计条件.docx"],"open_in_3dmine":true}
design_status     {"project":"第一轮","limit":12}
native_check      {"project":"第一轮"}
native_inspect    {"project":"第一轮","scene":"design"}
native_view       {"project":"第一轮","scene":"design","layers":["PIT_SHELL","DTM"],"section_axis":"x","coordinate":482000,"open_in_3dmine":true}
native_inspect    {"project":"第一轮","scene":"model"}
native_view       {"project":"第一轮","scene":"model","material":1,"category":[2],"min_z":125}
native_view       {"project":"第一轮","scene":"block_surface","material":1,"category":[2],"min_z":125,"open_in_3dmine":true}
~~~

第一轮若只有报告且缺依据，先取缺项清单。得到真实条件后，追加资料时使用 `design_resume`，例如 `{"previous":"第一轮","project":"第二轮","basis":["资料/新增条件.docx"],"road":"资料/道路条件.json"}`。资料不足时保留核查结果，禁止把演示条件当作依据。

核验另存件时，请将下方的运行编号和摘要换成本轮实值。另存路径需位于原生目录和移交包之外。

~~~text
native_status     {"run_id":"运行编号"}
native_compare    {"project":"第一轮","scene":"design","run_id":"运行编号","saved_project":"回导/剖面.3dp"}
native_reopen     {"project":"第一轮","scene":"design","run_id":"运行编号","returned":"回导/剖面.3dp","return_sha256":"上一步的project_sha256"}
~~~

原生件有两份摘要。expected_sha256 对应移交基线，native_sha256 对应原生清单。生成时应独立留存复核。在实机启动后保留 copy_path 和 run_id。只有实际观察到软件内命令或结果时才写明实机测试。

## 文件范围与交接

- 默认项目根为用户目录下的 Documents\3DMine项目。把选用资料放进该目录的「资料」子目录，例如 资料/勘探报告.docx。预检传 report，另有设计任务书传 basis 数组。生成时再传 project，例如 第一轮。只列明确选用的资料。MCP 可使用的源文件类型和总字节数有限制，其他受支持的本机文件可用报告窗口操作。
- 地质附表、仅索引附件、经核对的列映射及各专业条件按[报告工作台](project-workbench.md)选择。H 版回导文件放在根目录下单独的「回导」子目录，例如 回导/原块.txt。核对时传 project 和 h_export，默认精确匹配。只有明确核实导出品位为四位小数时传 grade_decimals 为 4。
- 默认练习根为 Documents\3DMine练习。服务可用 --workspace 和 --practice-root 分别指定本机专用目录，必须使用彼此独立的绝对路径。不要设置成磁盘根、个人资料根、源码目录或装有无关文件的位置。
- 原生控制通过已核验的 H 程序、独立原生文件与回件复查实现。普通命令不会在任意活动窗口代替用户点击或修改旧图。先读版本和运行状态，避免重复开窗。工具与客户端使用本机标准输入输出。客户端会收到题号、工作路径、计量与任务摘要等结果，按保密要求选用。勿将私有原件、成绩和回导放进 Git 仓库。

[Codex 官方 MCP 指南](https://developers.openai.com/codex/mcp/) · [MCP 连接生命周期](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle) · [工具调用规范](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)
