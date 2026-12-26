---
name: hintcad-control
description: "通过 hintcad 本地 MCP 将 PM 和 3DR 转为三维道路、3DMine 与 GLB，读取纬地道路、路线、桩号、地面线、纵断和横断文件，将 3DMine 露天矿运输道路生成纬地交换件、放样表，操作 JDZB_IN 交点坐标导入并对照另存 JD。纬地 8.0 使用 AutoCAD 2014，独立 CAD 出图用 2026。"
---

# 纬地道路和矿山运输 · 2.8

项目转三维优先 `hint_surface_build`，复核用 `hint_surface_check`。`open_mining_desk` 的 `road` 指定成果名，位于统一服务或 mine3d。需要同名 PM、3DR，见[工作台指南](../mining-cad/references/workbench.md)。保留断面端点、曲线里程、坐标基准和未接地清单。曲面、地形和封闭实体分开报告。

全套交付可从[矿山设计统一入口](../mining-cad/SKILL.md)开始。单连接模式用 mining-cad 调用下文同名工具，分立模式沿用原连接。

先读[道路交换说明](references/road.md)。优先用 `hintcad` 的十个工具。先查 `hint_status`，分别报告 2014 宿主、纬地组件和文件能力。切勿将版本匹配写成已启动、已加载、已导入或已通过授权。不要用 AutoCAD 2026 代开纬地。

- 只读原厂示例用 `hint_example`。用户文件用 `hint_inspect`，限定项目工作区内的相对路径，按 next_offset 翻页。PRJ 内文件名只是引用清单，另行指定真实文件。注意断链、编号、坐标轴序与高程基准。
- 读取 `mine3d.link_status` 返回的可用目标。从已复核的道路专题调用 `hint_from_mine`，填写 project、全新 batch 和已知起桩 start_station_m。没有起桩依据时说明相对里程。联合交付可在 `mine3d.link_build` 中一次选择 hintcad、cad 和 gis。
- 用 `hint_verify` 复查批次和原项目。调用 `hint_compare` 时给原批次 batch、包外保存的 expected_sha256 和工作区中单独另存的 returned。支持 JDW 对 JD，以及 JDW、STA、DMX、ZDM、HDM，核对头部、记录数、首处差异和原始字节是否相同。独立文件相符不证明来源。
- 报告平距与空间长度、桩数、断面覆盖、缺测及被排除的折点。未核定圆曲线、缓和曲线、断链、超高和加宽时只能交控制折线。实际导入和重算必须逐项留证。

未载入 MCP 时可用同包「联合建模.cmd」生成交换件。文件适配器不改 CAD 注册信息或启动配置。

## 实机导入

用 `hint_native_prepare` 传 batch 和外部保存的 expected_sha256，记录 run_id、task_sha256 和输入路径。要求实测时用电脑操作技能在纬地 R2014 新项目里执行「数据 → 交点坐标导入/导出」（JDZB_IN），按[导入步骤](references/road.md)核对并另存 imported.jd。调用 `hint_native_check` 传本轮编号、任务摘要和 observation。授权或启动失败时记录提示并停止，不加载未核实组件，不把示例和文件对照作实机结果。
