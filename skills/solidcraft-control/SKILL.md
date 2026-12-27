---
name: solidcraft-control
description: "使用 SolidCraft 原有 MCP 或本机 CLI，将 3DMine 地下井巷轴线与断面建成单段参数实体与多体总装，查询对应风路、核对总装副本并回传自由末端长度，导出 SC、STEP、DXF 与定位矩阵，核对封闭性、截面积、长度、体积和单位。"
---

# SolidCraft 井巷实体 · 2.9

实时改模先读[即时联动](../mining-cad/references/realtime.md)。使用统一服务或 mine3d 的 `sync_live_state`、`sync_live_solidcraft` 和 `sync_live_edit`。明确要求联动后才启动专用参数文档，走官方本机 MCP。确认标签页、模型身份及原生读回后再汇报。共享节点、宽高可双向传递，以参数显示的单位为准。断开后先查 `solidcraft.can_resume`。在原请求仍需联动且原进程、标签和会话都在时，优先用 `resume` 续接，核对未存修改。原生文档未保存时不要称为已交付。下文自由端限制只适用于旧的文件保存联用。

在 `open_mining_desk` 面板通过 `sync_status` 核对当前的 `mine.sc` 工作副本。只允许符合条件的直线自由端 `Length_Snnnn` 参数回传，SolidCraft 使用毫米，工作台使用米。核对新版实体、端面顶点和 STEP。见[保存监听与冲突](../mining-cad/references/workbench.md)。

跨会话传入宽高或共享节点时使用统一服务或 mine3d 的 [共用几何步骤](../mining-cad/references/workbench.md#把通风改线带回实体再把新断面带回风网)。`sync_share_preview` 核对范围，`sync_share_fork` 根据目标工况重建新总装。另查新 SC、STEP 的实体数和坐标。此步骤不会把任意 SolidCraft 草图改动回写到风网。

复查联用井巷总装的交体和合并体积时，按[几何量复核](../mining-cad/references/quantities.md)经统一服务或 mine3d 使用 `sync_quantities` 并传 `solidcraft=true`。仅在临时副本内检查当前封存总装。核对干涉范围、完整性、闭合、毛量、合并体积和排除对象，只有 `solidcraft.state=matched` 才记录独立匹配。回读断面含斜接而总装是直棱柱时单独列明。

全套交付可从[矿山设计统一入口](../mining-cad/SKILL.md)开始。单连接模式用 mining-cad 调用下文同名工具，分立模式沿用原连接。

用户只做零件或希望交互改尺寸时，用已连接的 SolidCraft 官方 MCP，按当前版本返回的工具说明操作。若有已打开的设计，先辨认当前文档，避免覆盖其他工作。编辑前记录参数和单位，编辑后重建、读回拓扑和体积，导出到新文件。

全矿井巷联用、总装与 SC 改长回件先读[三软件联用](../3dmine-control/references/shared-model.md)。通过 mine3d 使用 link_shared、link_segments。总装的 mine.sc 与 mine.step 共用平移后的毫米坐标，按 assembly.json 的 origin_m 复位。想从回件更新其他模型时，先用 link_solid_check 检查原批次外的副本，只按明确意图和依据用 link_solid_build 另建复核稿。

来自 3DMine 的单段与批量任务先读[井巷实体说明](references/drift-solid.md)。`mine3d` 的联合建模调用本地 SolidCraft CLI。无需再登记第二个同名 MCP。

1. `link_environment` 看本地引擎是否匹配，`link_status` 看项目、可用目标、路线和段号。准确使用原路线名。多个页面需读完，不能按显示顺序重编号。
2. `link_build` 传 project、全新 batch、targets 含 solidcraft。单段用 route 与 segment，全段用 all_segments 为 true 并省去 route 和 segment。一次最多 250 段。不要将原生视图的图层筛选当成井巷段筛选。
3. 看 results.solidcraft 的 requested、verified_count 和各段记录。以局部毫米检查截面与轴长，按 transform.json 转回东、北、高程米制坐标。对照离散断面的面积乘以轴长，再分别核对 SC 和 STEP 回读结果。只有断面与命令时列为待实机验证。
4. 以新批次的 SHA-256 调用 `link_verify`。要改某段尺寸时先复制可编辑模型，保存前后参数与体积。需要反馈到矿山方案时，用原井巷参数和依据另建一轮。

各段是直棱柱。未处理交汇扣重、转弯斜接、支护或碰撞时不能按段求和报开挖量。风路等效断面与离散实体的面积口径分开。
