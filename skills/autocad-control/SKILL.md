---
name: autocad-control
description: "将 3DMine 矿山设计场景、地形、井巷、道路或剖面在 Windows 上导出 DXF，用 AutoCAD 2026 控制台另存 DWG 并回读图层和坐标。用于矿山 CAD 出图与三维几何复核。纬地道路宿主另用 AutoCAD 2014。"
---

# 矿山 CAD 出图 · 2.9

道路设计图需要三维时先找同版纬地 PM 与 3DR。按[工作台指南](../mining-cad/references/workbench.md)生成带原坐标的 road.dxf 和轻量特征线 axes.dxf。只有二维图时先核高程、桩号、断面与坐标依据，缺项不能臆造。

全套交付可从[矿山设计统一入口](../mining-cad/SKILL.md)开始。单连接模式用 mining-cad 调用下文同名工具，分立模式沿用原连接。

本机独立出图按 AutoCAD 2026 处理。通过本地 MCP `mine3d` 调用。这个适配器只处理已核对过的矿山模型，不接受任意 DWG、SCR、LISP 或外部程序路径。

1. 先查 `link_environment` 的 `autocad`。匹配表示找到已核验的组件，授权和实际运行另行确定。没有匹配控制台时可继续出 DXF。
2. 用 `link_status` 查项目的 `targets` 和场景。无原生件先查 `design_status`，有完成的方案时用 `native_prepare`。全图用 design，概览用 overview，块体外表面用 block_surface。用 `native_inspect` 核对层名与范围。
3. 原生剖面或筛选要保留同项目同场景 `native_view` 的 `run_id`。在 `link_build` 指定 project、全新 batch、targets 数组含 cad、scene 及必要的 run_id。能取得独立摘要时传入 expected_sha256 和 native_sha256。用户要求 DWG 时设 dwg 为 true。
4. 查 `results.cad`。dxf_verified 只通过文件读回。dwg_verified 表示已用固定的 2026 控制台在临时目录另存、再打开并回导 DXF，图层、点线、网格拓扑及坐标在容差内一致。dwg_unverified 需看 failed_stage，只交已验证的文件。传回新批次摘要给 `link_verify`。

[独立出图和复核](references/mine-cad.md)包含参数、图层限制和失败时的处理。展示三维成果时使用点线面统计和坐标误差，图框、标注、布局、打印比例与施工图审查须单列。
