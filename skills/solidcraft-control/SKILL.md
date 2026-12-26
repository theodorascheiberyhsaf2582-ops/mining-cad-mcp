---
name: solidcraft-control
description: "使用 SolidCraft 原有 MCP 或本机 CLI，将 3DMine 地下井巷轴线与断面逐段建成可编辑的参数化实体，导出 SC、STEP、DXF 与定位矩阵，核对封闭性、截面积、长度、体积和单位。"
---

# SolidCraft 井巷实体 · 2.5

用户只做零件或希望交互改尺寸时，用已连接的 SolidCraft 官方 MCP，按当前版本返回的工具说明操作。若有已打开的设计，先辨认当前文档，避免覆盖其他工作。编辑前记录参数和单位，编辑后重建、读回拓扑和体积，导出到新文件。

来自 3DMine 的单段与批量任务先读[井巷实体说明](references/drift-solid.md)。`mine3d` 的联合建模调用本地 SolidCraft CLI。无需再登记第二个同名 MCP。

1. `link_environment` 看本地引擎是否匹配，`link_status` 看项目、可用目标、路线和段号。准确使用原路线名。多个页面需读完，不能按显示顺序重编号。
2. `link_build` 传 project、全新 batch、targets 含 solidcraft。单段用 route 与 segment，全段用 all_segments 为 true 并省去 route 和 segment。一次最多 250 段。不要将原生视图的图层筛选当成井巷段筛选。
3. 看 results.solidcraft 的 requested、verified_count 和各段记录。以局部毫米检查截面与轴长，按 transform.json 转回东、北、高程米制坐标。对照离散断面的面积乘以轴长，再分别核对 SC 和 STEP 回读结果。只有断面与命令时列为待实机验证。
4. 以新批次的 SHA-256 调用 `link_verify`。要改某段尺寸时先复制可编辑模型，保存前后参数与体积。需要反馈到矿山方案时，用原井巷参数和依据另建一轮。

各段是直棱柱。未处理交汇扣重、转弯斜接、支护或碰撞时不能按段求和报开挖量。风路等效断面与离散实体的面积口径分开。
