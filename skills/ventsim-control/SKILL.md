---
name: ventsim-control
description: "通过 ventsim 本地 MCP 操作 Windows Ventsim DESIGN 6 模拟文件，读取和导出 VSM 风路、建立模型、将 3DMine 井巷映射至风网、风门密闭等通风设施试算、原生副本保存同步、F5 风流模拟实测、另存重开、核对回件、独立闭环试算及调用已配置的厂商静态情景。支持按风路号反查同一井巷的 3DMine 图层和 SolidCraft 实体。仅用于模拟和复核。"
---

# Ventsim DESIGN 后台建模与分析 · 2.9

布置风门、密闭、调节风窗或风帘时，读[通风设施](../mining-cad/references/ventilation-controls.md)。使用统一服务或 mine3d 的 `sync_live_controls` 预览、核对并按摘要应用。位置从设计起点量取。阻断单独约束零通流，有限值填写有依据的附加风阻。重核 F5 回件的节点方向、位置和预设，不沿用旧风量。没有设计参数时不套用教学值。V01 四设施、V02 八态和 V03 风门增阻练习使用西翼教学会话，以 `sync_live_controls` 的 lesson 模式检查布局和 199 条风路的风量。V03 从 V02 出发，只改 V064 绑定的 Door064，按 F5 核对后用 Ctrl+S 保存专用副本。若提示新增局部损失，保留副本，核查局损模式并另发新版副本。

核查保存前后风量时，在统一服务或 mine3d 的同一连接调用 `sync_live_files`，先查 `flows` 再记参照。按设计方向核对，区分首尾倒置、带符号差和风量大小变化。V04 用 `grade_flow`。另存与重开比较见[同轮复测](../mining-cad/references/live.md)，第二份可选，文件相符不能证明按过 F5、收敛或重开。

要求自动往返时读[后台同步](../mining-cad/references/background.md)。在 `sync_live_files` 本轮专用 VSM 上应用修改、关闭编辑、取消选择并在原路径保存。检查回执和新组。未保存的共点实读另走 `sync_live_joint`，原生 F5 单独验证。

要在原窗口改宽高，先看[即时联动](../mining-cad/references/realtime.md)。在统一服务或 mine3d 用 `sync_live_guide` 和 `sync_live_selection` 核对一条自定义方形风路，实读唯一编号、端点及应用后的断面，不能用索引替代编号。另存前退出编辑并取消选择。状态多出 0x20000 时不接收，保留文件并在新位置另存核对。选中对象往返不含自动 F5。

用户要求恢复解算时先查当前中文版实例的「关于」、实际运行菜单和官方许可管理器的「激活」入口。已有解算权限时直接复用该进程，不重复激活或释放。认证和授权由许可持有人通过官方界面完成。不能仅凭许可证截图推断当前窗口能解算，不能把查看器归因于汉化。

跨软件保存联动和增阻对照走[工作台](../mining-cad/references/workbench.md)。`open_mining_desk`、`sync_status` 在统一服务或 mine3d。工作副本 `network.vsm` 须保持同一风路标识和拓扑。区分存档读数、独立试算和本次原厂 F5。变更模型参数后旧读数失效。

全套交付可从[矿山设计统一入口](../mining-cad/SKILL.md)开始。单连接模式用 mining-cad 调用下文同名工具，分立模式沿用原连接。

优先使用本地 `ventsim` MCP。服务通过同包 Python 和本机文件适配器执行，未连接现场设备。缺少本会话工具时，使用相邻 3dmine-control 技能的 runtime/python.exe，加 -I -B -X utf8 运行对应脚本，或使用便携包联合建模窗口。旧版单机脚本从本技能目录执行。

存档上图走统一服务或 mine3d 的 [sync_live_files](../mining-cad/references/background.md)。先按已接收的组取 `flows`，核对通过后用 `flow_map`。申请 3DMine 线图用 `export_map`。两者都传同一 `edition` 和 `ticket=flows.flow_sha256`。首尾对调按设计轴换号一次，方向与风量大小分开报告。

## 跨软件联用

位置往返用[设施定位](../mining-cad/references/background.md)的 `start_sites` 专组。Icons 保留 Notes 和阻力，接收同风路的图标位置，存档反向时按设计轴折回。图标批量归中只在有备份的可丢弃教学副本实测。F5 后按 Ctrl+S 并按实际保存组检查 `flows`，另存重开核对与工作台接收分开记录。

读[同一井巷联用三个软件](../3dmine-control/references/shared-model.md)。通过 mine3d 的 link_shared 和 link_segments 核对风路与井巷。独立矩形风网须给出坐标基准、断面方向和轴线位置。使用既有回件时须核对任务与源批次，不能把独立解算值标为原厂结果。几何变更后重新审查工况。

由其他会话接收改线或宽高时，通过统一服务或 mine3d 的 `sync_share_preview` 确认双方版本、端点、断面与联动边界。按[共用几何步骤](../mining-cad/references/workbench.md#把通风改线带回实体再把新断面带回风网)另建。风阻参数与固定风量取接收方。先验证初始 VSM 未混入旧读数，再核对本次另存、换端方向和重开结果。云岫三轮实算是固定教学记录，不能充当当前项目的重算。

若涉及掘进量或改宽对邻段的影响，按[几何量复核](../mining-cad/references/quantities.md)使用统一服务或 mine3d 的 `sync_compare` 与 `sync_quantities`。按来源分离外部计算边界，不能用通风等效面积代替开挖断面。不要按固定风量自行剔除风路。

当前输入是工作台会话时读[补充表与会话复测](../mining-cad/references/report-air.md)。由统一服务或 mine3d 执行 sync_f5_prepare、sync_f5_check 和 sync_f5_accept。原厂操作与接收文件分开记录。若为原始联用批次则用下文的 vent_f5 工具。只读林溪增阻练习用 open_mining_desk 传 example="linxi_air"。

## MCP 操作顺序

1. `vent_status` 查程序和模板指纹。只读原厂样例用 `vent_example`。用户指定模型用 `vent_inspect`，以 airway 指定 Unique No，按 next_offset 翻页。用 `vent_report` 将已存字段写到新批次。绝不把已存值报告成刚重算的值。
2. 有 3DMine 井巷专题时读[井巷转风路](references/drift-network.md)。先用 `vent_from_mine` 传 project 和新 batch 核实轴线、断面、连通和缺项。仅在有依据时传工作区内的 settings 文件。联合建模的同一参数叫 vent_settings。零回路或缺边界时不得补造风机、回风井或定风量。
3. 独立网络有节点、矩形断面与阻力参数时可用 `vent_build`。闭环且有约束时再用 `vent_solve`。仅学习时用 `vent_demo` 的虚拟案例。核实结果中的初始模型、独立试算、连续性和闭合压差。已知网络用 `vent_check` 配 spec 和 model，按需要设置 flows。
4. 回件须另存到原批次外。用 `vent_reconcile` 传原批次 previous、原摘要 expected_sha256、工作区相对 model 和新 batch，按编号、方向、断面、阻力和支路状态检查并映射保存值。再用 `vent_verify` 核对新批次及其摘要。导出的 balances.csv 只列节点净流量。
5. `vent_static` 只在明确要求厂商操作、模型已配置静态脚本、输入工况可核实时使用。须有 model、scenario、二者独立的 model_sha256 与 scenario_sha256、新 batch。只调用已核对的本机程序，检查输出文件、单位和收敛信息。独立算法不会调用 F5。风网模拟结果均需专业复核。

6. 要求实测 F5 时，按[F5 重算与回件核对](references/f5.md)操作。用 `vent_f5_prepare` 从校验过的初始批次建立副本，核实当前会话的 Run → Airflows 和 File → Save As。用电脑操作技能在目标绘图区实按 F5，留存按键前、后及重开记录。初次打开可能自动解算，另存命令还可能在运行中消失。回件用 `vent_f5_check` 逐条核对。未能保存则明确记为 save_unavailable。教学练习选 `vent_demo` 的 equal 或 south_x4。矿区地表按已核实的 `surface_elevation_m` 处理。

## 定位当前程序

用 PowerShell 执行 scripts/status.ps1，返回桌面快捷方式当前目标、VVentsim.exe 版本、可见进程的 PID 和窗口标题、随程序提供的示例路径。若已知用户选定的程序，传入 -Executable 的绝对路径。快捷方式指向启动器时先核实真正使用的模拟程序路径。此命令只读，不切换焦点。窗口标题仅用于识别窗口，不能证明模型已保存。

常规建模、独立解算、读取已保存风量及 CSV 导出均在后台处理，不启动 Ventsim 窗口。用户明确要求“用原厂程序打开一次并核对模型标题”时，才使用下列可选核验。用户要求保证不打扰前台时，仅进行文件和独立计算核验。

在交互用户会话运行 `scripts/verify-open.ps1 -Executable EXE -Model MODEL.vsm -RunDir NEW_DIRECTORY`。默认请求 SW_SHOWMINNOACTIVE，可指定 `-InitialDisplay Hidden` 测试 SW_HIDE。Windows 只把启动显示方式交给新进程，应用之后可能自行显示或激活。脚本不更改全局前台权限，不发送输入，不尝试把焦点切回原窗口。已有本会话 Ventsim 实例时跳过，以免模型被转交给正在使用的窗口。脚本会创建唯一命名的测试副本，并仅通过本次创建的进程句柄清理该实例。

核对 trace.json 的 status、pid、title、window、host、foreground_log、samples 和 max_sample_gap_ms。成功只表示观察到属于本次 PID 的模型标题稳定匹配，且采样期间未观察到它进入前台；不证明 3D 渲染成功、完成求解、写盘或前台从未短暂变化。检测到目标自行激活则立即停止，仅记录事实。无可观测的交互前台、已有实例、超时及无法确认模型标题均单独报告。无需反复重试。

本机 6.0.1.8 的旧版 SW_SHOWNOACTIVATE 核验曾观察到等阻模型标题且采样时前台 PID 未变；另一次增阻模型启动时，自行进入前台并触发停止。单次成功不代表应用具备强制后台显示能力。修订版在普通会话中分别用独立管道进程和未重定向的伪终端验证了已有实例保护，两次均报告 skipped_existing_instance，未创建子进程。关闭原实例后，又在正常 Session 1 的独立 ConPTY 中分别对同一南支路增阻模型发出 Minimized 与 Hidden 请求。两次均观察到 Ventsim 自行成为前台（约 2.47 秒、2.48 秒），随后只清理本次实例。两种方式都未完成标题核验。仅需后台结果时不运行此脚本；需要亲眼看界面时由用户正常打开已生成的 VSM，或在其明确允许使用前台后验收。微软接口说明见 [STARTUPINFO](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/ns-processthreadsapi-startupinfow) 和 [ShowWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-showwindow)。

## 读取模型和保存结果

Ventsim 另存后可能对调无源风路两端并保存正风量。若有同轮零初值，优先按任务调用 `vent_f5_check`。已有三份文件时也可调用 `vent_check`，传工作区内 spec、model、initial 三个相对路径以及 flows=true。只有风路号与 GUID 对应、名称一致、节点名和两端坐标成对交换且无额外动力条件，才按初值轴向读取反向值。继续检查流量守恒、被动回路和压力。固定边界翻转、端点偏移、回放或混用文件不能据此通过。

`reversed_airways` 为换端编号。`flows[].file_quantity_m3s` 是存档原值，`saved_m3s` 是还原到原始轴向的带符号风量。`branch_pressure_pa` 沿用文件原字段。没有同源初值时保持原方向的严格检查。文件通过不代表已观察本次按键、收敛或工程适用性。

- python scripts/ventsim.py inspect MODEL.vsm 返回模型标题、SHA-256、风路数及可用字段。加 --airway 1 返回该唯一编号的风路。用“Unique No”引用风路，索引在编辑后可能变化。
- python scripts/ventsim.py report MODEL.vsm NEW.csv 输出 UTF-8 BOM 的逐风路报告。保留原列名与符号，输出包括断面、长度、Quantity、风机压力、分支压力、自然风压、风阻、干空气质量流量和风机功率（取决于源文件实际字段）。报告反映文件上次保存的状态。不能仅凭数值非零就判定模型已成功重新求解；热和自然风压未参与的方案需单独说明。
- 支持经验证的 GZip 或纯文本、UTF-8、表头以 MAIN 开头且以 END［制表符］MAIN 结束的 VSM。遇到其他版本或文件结构，应报告具体不兼容处。不要猜字段位置或单位。

## 创建小型教学模型

python scripts/build-model.py SPEC.json NEW.vsm --template DEMOMINE.vsm --dxf NEW.dxf

- JSON 顶层包含 name、nodes、airways。节点为 {"id":"A","x":0,"y":0,"z":100}，坐标单位 m。风路为 {"id":1,"name":"Supply","from":"A","to":"B","width":4,"height":3,"k":0.012,"fixed_flow_m3s":20}。断面为矩形，宽高单位 m，k 为按 1.2 kg/m³ 空气密度定义的阿特金森摩擦阻力系数，单位 kg/m³。需要固定风量的支路才填写 fixed_flow_m3s，正向从 from 指向 to。不要将风机实际性能曲线简化为固定风量来宣称设备选型完成。
- 生成器限定本次核验过的官方 DemoMine.vsm 模板指纹，保留文件布局和基础预设，重建风路、几何、节点、指定风量和项目摩擦系数。此教学模板的局损系数取零，设施风阻单独计入。带设施的新版专用副本显式使用手动零局损。全部计算风量从零开始。生成的 DXF 是三维中心线，可作独立几何检查，不承载通风参数。
- 需要闭环均分示例时，可复制 [assets/loop.json](assets/loop.json)。供风与回风风路连接分流点和汇流点，两条并联路线各有独立的中间节点，避免线段重合。条件对称且无其他动力时，若总风量为 20 m³/s，各支路解析值为 10 m³/s。把计算器预测和原厂求解结果分开记录。
- 独立检查源文件和新模型的 SHA-256、风路条数、断面及唯一编号。求解验证时在 Ventsim DESIGN 打开副本，运行风流模拟 F5，检查警告和收敛，再另存为新模型，使用 report 从新保存文件中读取实际结果。

对独立保存的闭环教学模型，可运行 python scripts/check-solution.py SPEC.json SAVED.vsm --out CHECK.json。工具逐一核对风路唯一编号、端点、断面、固定风量、节点风量连续性，并列出每条风路的参考风阻与无动力闭环的压差残差。核查实际结果时应同时查看压差残差和程序收敛提示。空白模型的固定风量设定本身不会通过核验。

## 独立后台稳态分析

运行 python scripts/solve-network.py SPEC.json NEW_OUTPUT_DIRECTORY，输入与建模命令相同。默认使用官方 DemoMine 模板；其他位置可传 --template。它从节点几何和风路参数独立建立模型，用固定风量支路作为边界，先在无动力风路的生成树上满足节点风量连续性，再逐环求解压差平衡。采用恒密度 1.2 kg/m³、不可压缩、等温、矩形断面、零局部损失，按 R=kLP/A³ 和 Δp=RQ|Q| 计算。正方向从 from 指向 to；固定风量支路所需压升包括本支路摩擦损失。各节点压力是相对同一参考节点的表压。去掉固定风量支路后，各节点仍须由无动力风路连通。

新目录内的 initial.vsm 是初始状态；model.vsm 标注独立解算来源，只将本次从零建立的示范模型填入风量、表压、风阻等有依据的结果字段。results.csv 和 solution.json 分别给出所有风路和数值收敛证据，geometry.dxf 可核对几何。软件不会写入用户已有模型。需要原厂求解或热、湿、自然风压、真实风机选型等功能时，使用原厂相应流程并验证输出。该算法不能替代完整矿井通风设计验算。

旧版独立算法例题为 6 节点、7 条风路、供风 24 m³/s。两支路等阻时分别为 12 和 12 m³/s；南支路风阻增至四倍时，北、南分别为 16 和 8 m³/s。两案均通过独立回读和节点连续性验证。check-solution.py 另用树势差校验无动力闭环压力。固定风量边界缺失、非正风阻、不连通网络会报错，不发布不完整结果。

## 官方静态情景命令

仅当基础模型在 Ventsim 的 Connect → Static Script 配置过模拟与输出选项、用户已有相应许可时采用。按手册 PDF 第 305–307 页，CSV、制表符 TXT、XLSX 均可；使用公制，首列 Script 为工况号，Unique No 为风路唯一编号，其余列由 Create Base 导出，例如 Width 和 Height。相同工况号的多行共同描述该工况。

python scripts/ventsim.py static BASE.vsm --exe PATH/TO/VVentsim.exe --input scenarios.csv --work NEW_DIRECTORY --result-ext csv --timeout 90

命令复制模型和脚本，在独立且不切换的 Windows 桌面调用 VVentsim.exe MODEL /staticin INPUT /staticout OUTPUT。超时只终止本次持有句柄的子进程。查看 run.json、输出文件、工况数量及数据列，再判断能否使用这些计算结果。若基础模型未配置，回到正常软件中的静态脚本窗口生成正确模板，再用相同工况复查。不要把退出码 0 或离线读取视为原生重算成功。

## 已验证范围

本机测试版本 6.0.1.8。原厂 DemoMine.vsm 的 SOURCE SHA-256 为 e5ab534843deaeacdd9a94f503f1e13b1214e4acce23d50da73749712230b322。示例工作副本导出了 250 条风路，ID 1 为 M39 Shaft，保存的 Quantity 为 258.192199707031。该示例的 STATICSCRIPT 和 STATICSCRIPTDATA 均为空；在本机调用厂商静态参数返回 0 但未产出文件，该次后台静态情景未取得结果。另有前台 F5 实测，见上文。教学模型创建、读回和三维中心线生成可独立执行。

本技能用于本机文件和 Ventsim DESIGN 模拟；不向 Ventsim CONTROL、传感器或实际通风设备发送命令。
