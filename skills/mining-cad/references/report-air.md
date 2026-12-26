# 报告井巷、通风补充表和原生回件

## 按任务选择入口

| 需求 | 调用 | 交付边界 |
|---|---|---|
| 只看林溪三轮结果 | `open_mining_desk` 带 `example="linxi_air"`，可选 `airway_id=1…17` | 使用固定教学存档，默认 V006，不调原厂程序。 |
| 报告没有可用井巷 | 先执行[报告预检和续建](report-chain.md) | 不能从储量表推定回风井、风机和供风边界。 |
| 当前是报告联用会话 | `sync_status`、`sync_air_preview`、`sync_air_template`、`sync_air_fork` | 输入保持原样。用同一份已核对的表分别另建实体和通风会话。 |
| 当前是闭合通风会话 | `sync_f5_prepare`、实机操作、`sync_f5_check`、`sync_f5_accept` | 工作副本进入新版本。记录的是原厂文件中保存的读数，保留独立试算。 |
| 手里是已核验的原生批次 | [批次复测](../../ventsim-control/references/f5.md)的 `vent_f5_prepare` 和 `vent_f5_check` | 批次号、版本号和两种复测任务不得互换。 |

以上六个 sync_air 和 sync_f5 工具归统一服务或兼容的 mine3d。对话面板、桌面和 MCP 均读当前工作区。桌面切换目录后先核对服务绑定的工作区。默认不启动外部程序或监听。

## 取表与填表

1. 用 `sync_status` 传 `session`、`verify=true`、`include=true`。记下当前 `revision`。存在待接收的保存、冲突或中断时，保留现场并先处理。需要原始轴线与断面能准确转成独立矩形直棱柱，定位统一为断面中心或底板中点。不能用拱形的等效通风宽高推算开挖体积。
2. `sync_air_preview` 首次只传 `session`、`revision`，取得轴线位置、坐标基准、端点及 `linxi_ready`。用 `offset`、`limit` 翻页，直到 `next_offset` 为空。两种预览仅查询。
3. `sync_air_template` 传同一版本。默认输出空表。明确做林溪教学且来源匹配时，加 `example="linxi"`。导出后的 `file` 为工作区相对路径。桌面“选择补充表”可把另存的文件导入工作区。不得用工作副本或历史目录作补充表目录。
4. 在普通 .docx 文件保留六张表。文档可在 Word 或 WPS 编辑。仅用静态文字与阿拉伯数字，按原列序，一格一段。去除修订、删除线、批注、域、嵌入对象、外部关系和合并单元格。全部风路合计最多 250 条。原件留存，另存到独立路径。

| 表 | 填写与核对 |
|---|---|
| 1 | 保留前七行。填方案名与补充依据。地表标高与依据成对填写，不能和原数据冲突。无来源可留空，复测另需核实。 |
| 2 | 只写新增节点，按东、北、高，单位 m。原端点沿用表 6 中的 ID。 |
| 3 | 风路号为不重复正整数。写明名称、用途“实体”或“外部”、起终点、净宽高 m、摩擦系数 kg/m³ 及断面上向三个分量。连接和交叉位置先分段。 |
| 4 | 列出有依据的固定风量和风路号，方向沿起点到终点。林溪 B 的 V017 是教学计算边界，不能套用到现场。 |
| 5、6 | 原井巷和节点对照。禁止改变原位置、参数、表头、行列次序。来源版本变化后重新取表。 |

## 预览和另建

对 `sync_air_preview` 增加 `file`。检查 `state=ready`、`fixed`、`external_ids`、`surface_elevation_m`、`surface_source`、`independent_check`、`warnings` 及两套 `projections`。按页查看 `segments`。比较各页的 `preview_sha256`、文件摘要和来源。单页默认 15 条，最多 50 条。未闭合、轴重叠、未拆分的三维相交和不支持的几何会被拦截。地表缺失时保留警示。

按同一 `session`、`revision`、`file`、`preview_sha256` 调用 `sync_air_fork`，增加没有用过的 `new_session` 和 `variant`。每次只建一个会话。

- `physical` 移除外部边界和指定风量，供实体联用与进尺复核。
- `air` 保留外部边界与指定风量。工作台提供独立试算，支持的 VSM 按零初值生成。风网版本的三端视图会包含外部示意段。工程量统计应单列外部长度，实体清单须核对重叠。
- 两套方案共用经过校验的来源和补充表，可用 `sync_share_preview` 对照几何，再用 `sync_share_fork` 另建。接收方保留本身的摩擦系数和边界。仅传已核对的共用部分。改几何、条件或来源后须重新计算，新方案不能继承旧风量。见[共用几何](workbench.md#把通风改线带回实体再把新断面带回风网)。

## 从工作副本复测

1. 在通风版本查询 `sync_status`，核实清洁状态、通风组件、显式地表、固定支路、独立试算。用 `sync_f5_prepare` 传 `session` 和当前 `revision`。单独留存 `run_id`、`task_sha256`、`entry` 和 `save_as`。不要改封存版本，避免在任务目录外另存。首次打开可能自动计算。
2. 按[实机操作顺序](../../ventsim-control/references/f5.md)在具有对应权限的窗口中核对标题、目录、运行菜单、节点和风路。用本轮 `initial.vsm` 实按 F5。记录按键前后状态。用 F12 另存为本轮 `F5.vsm`。切换到已保存的另一模型后，再从结果路径重开。内部标题可能相同，同时核对任务目录末尾 12 位。不要处理许可、陌生工程或未保存的用户修改。
3. 调用 `sync_f5_check` 传 `session`、`revision`、`run_id` 和 `task_sha256`。默认 `observation="unknown"`，只有本轮确实重开并对照过才用 `reopened`。遇到查看器、未观察到结果、未收敛、不能另存或地表异常，依次使用 `viewer`、`no_result`、`not_converged`、`save_unavailable`、`elevation_review` 中的相应项。这些情况不写新版。
4. 核对 `file_checks_passed`、`return_sha256`、`reversed_airways`、`pressure_review`、`resistance_review`。用 `offset` 和 `limit` 检查每一条 `flows`。存档沿设计轴向，负号表示逆向。差值为存档减独立试算。工作副本、版本、初值、回件任意变化后先重新核对。对不属于本次任务的同名 VSM，不按相近尺寸强行匹配。
5. 已确认接收时，`sync_f5_accept` 沿用上述四项和相同的 `observation`，加本轮 `review_sha256` 及 `reason`，去掉分页。实际项目必填依据。再查 `sync_status` 并传 `audit=true`，核对历史新增一版、工作副本与封存版本相同、几何未变化。相同回件重复提交、预览后替换、版本过期均须拒绝。
6. 输出中分开列出软件窗口观察与文件校验。存档可回读不证明本次已执行 F5、收敛、许可有效或工程符合要求。即使填了观察状态，工具也不会自行声明 `native_solver_verified` 为真。

## 教学记录

林溪原配 A2 的固有段长 150 m。补充后实体 620 m，通风计算轴长 750 m。V006 在 +110 m，由 2 指向 7。B、C、D 宽度为 4、4、4.5 m，高 3 m，k 为 0.012、0.048、0.048 kg/m³。V017 指定 24 m³/s，三轮中文版 DESIGN 6 实按 F5、F12，切换后重开。V006 存档为 4.720704、4.055147、4.238638 m³/s。三轮共 51 条均与独立稳态试算相差小于 0.0000001 m³/s，仅供该版本复核。教学档摘要及逐条数据见 [林溪存档](../scripts/linxi/f5.json)。复现时不能把历史 GUID 复用于另建的模型。
