# 同一套井巷在 3DMine、Ventsim 和 SolidCraft 中联用

需要不重载、原窗口改模或多窗口同时操作时，先看[即时联动](../../mining-cad/references/realtime.md)。下文说明通过文件交接整套模型。

2.9 的[矿山模型工作台](../../mining-cad/references/workbench.md)支持对话内打开、保存联动、版本核对及纬地道路转三维。92 个登记接口包含 1 个仅供面板使用的请求。

用三软件联用批次把原生图层、风路号、实体和坐标绑在一起。每次生成新目录。软件里编辑副本后，按下面的回件流程核查改动。原报告、原始解算和已封存批次不会随之刷新。

报告会话可通过[通风补充表](../../mining-cad/references/report-air.md)保留原始矩形直段、另建实体和通风两套模型。用共用几何传递断面，接收方保留边界和阻力。核对体积时排除计算边界。原生 F5 复测按独立任务另存，在当前会话接收为新版。

要查交体、开挖几何和历史量时，按[井巷几何量复核](../../mining-cad/references/quantities.md)调用 `sync_quantities`，用同版摘要导出。手工相加所有两段交体会在多重覆盖区重复扣减。

在共用模型中移动节点、调整局部断面、复算纵坡或按图练习时，先按[图上改线](../../mining-cad/references/alignment.md)核对标高和点序。共用几何只传交接范围内的坐标及尺寸。

## 从统一工作台开始

双击「矿山设计.cmd」。新项目先点「报告建模」。已有方案点「选择报告项目」，读取项目文件夹。全套模式按已有专题生成文件并复核，地下优先井巷，露天优先设计图。只需指定几个目标时用「生成所选成果」。独立 CAD 默认 DXF，需要 DWG 再勾选。纬地通过 AutoCAD 2014 使用，未给起桩时仅使用相对里程。

在 Codex 中使用 $mining-cad。单一服务和旧三服务提供相同的 92 个工具。先查 suite_plan 读取可用专题与两项摘要，ready 为真时再生成。完整批次首页可查看 CAD 与 GIS 文件，三软件联用页只展示井巷相关内容。

~~~text
suite_plan {"project":"地下方案"}
suite_build {"project":"地下方案","batch":"方案全套01","expected_sha256":"本轮报告基线","native_sha256":"本轮原生摘要","vent_settings":"输入/本矿风阻依据.json"}
~~~

## 先用五分钟跑一遍

1. 双击包内的「联合建模.cmd」。点「联用练习」，选一个新建的普通工作目录。使用内置矩形风网演示，无需个人报告。不要选已归档项目或软件安装目录。
2. 生成后点「打开首页」。拖动三维图旋转，滚轮缩放，按住 Shift 拖动可平移。用俯视或立面拆开重叠的段。也可以在下方搜索 S0004，点击那一行。
3. 找到第 4 条风路，核对节点、轴层、断面、长度与实体，再点第 2 条。内置教学例的第 4、5 段摩擦系数取基准的四倍。供风 20 m³/s，独立试算的两支分别约 13.33 和 6.67 m³/s。练习没有触发 F5。
4. 装有匹配组件时，打开总装 SC，在实体树找到 S0004。再看 3DMine 的 AX_V4 和风网的 4 号风路。先把要编辑的文件复制到批次之外。双击原件后请勿原地保存。
5. 记下窗口给出的联动清单 SHA-256，点「复核本批」。重启后先粘贴保存的摘要，再点「选旧批复核」。只要复核件或来源被改动，保留旧件并找回正确的一轮。

没有匹配版本的 SolidCraft 命令行时，仍保留定位和生成命令。缺 Ventsim 原厂模板时不出 VSM。练习仍可查看分段、3DMine 交换文件和独立试算。安装包提供 Python，厂商软件及相应许可由使用者另备。

## 从报告进入

新版在“报告建模”中选择新建项目、补件续建或新建联用批次。已有中心线时可按图录入矩形和三心拱断面，按路线核对摩擦条件。对话用 design_chain_preview 和 design_chain_build，详见[从报告到工作副本](../../mining-cad/references/report-chain.md)。以下独立工具继续用于分项操作。

先在报告工作台完成有依据的地下方案、井巷断面和原生井巷场景。只有地质报告而缺少开拓轴线、设计条件或断面时，先列缺项。以米为单位核对东、北和高程，核对图层、原平面坐标系和高程基准。

选择报告项目后，勾选 Ventsim 并点「选参数」，选择工作区内的风阻依据 JSON。点「三软件全段联用」即可同时生成可用成果。此按钮固定选全部井巷、Ventsim 与 SolidCraft，不会启动 DWG 转换。缺参数时允许先产出几何。其他组合仍用「生成所选成果」。

在对话中，先用 mine3d 的 link_status 取得 project、baseline_sha256 和 native_sha256。必须同时有 drifts 场景、ventsim、solidcraft 和 1 到 250 个原段。第一行的摘要要用本次实际值替换。每次选择新批次，工作区下的子路径使用正斜杠。

~~~text
link_shared {"project":"地下方案","batch":"地下联用01","expected_sha256":"报告基线摘要","native_sha256":"原生摘要","vent_settings":"输入/本矿风阻依据.json"}
link_verify {"batch":"地下联用01","expected_sha256":"联用清单摘要"}
link_segments {"batch":"地下联用01","expected_sha256":"联用清单摘要","route":"D1","segment":1}
link_segments {"batch":"地下联用01","expected_sha256":"联用清单摘要","airway_id":6}
link_segments {"batch":"地下联用01","expected_sha256":"联用清单摘要","body":"S0006"}
~~~

看返回的 shared_index 或批次下的 shared/index.html。link_segments 支持交叉筛选，条件同时生效。没有符合项时 total_matches 为 0。大批次按 next_offset 翻页。不要按表格排序重新编号。S0006 等名称限本批次，跨批先比对路线、原段号、位置、断面、几何摘要和基准。

## 从已有风网进入

只支持这套 MCP 用 vent_build、vent_solve 或 vent_demo 生成并核对过的独立矩形直段风网。独立来源需要明确矩形轮廓适用性。含等效矩形的报告风网要回到原井巷，不能把风流等效面积当成开挖断面。任意外来的 VSM、DXF 或 STEP 不能直接无损还原为报告工程。

选择独立风网批次前先留存其清单摘要。工作区中另存定位依据，以下为内置教学格式。up 是断面向上的参照向量。与轴线平行时没有方向解，例如竖井须在 up_by_id 中给出可信的水平朝向，键为实际风路号。centre 表示断面中心，floor_centre 表示底板中点。

~~~json
{
  "schema": "mine-vent-placement/1",
  "units": "m",
  "axes": "ENZ",
  "crs": "内置教学局部坐标系",
  "z_datum": "内置教学相对高程",
  "axis_position": "centre",
  "up": [0, 0, 1],
  "source": "教学用矩形风路，轴线置于断面中心",
  "teaching": true
}
~~~

窗口中凭摘要选旧批复核。需要带回件时先用对应任务的独立摘要点「选任务核对」，再点「风网转总装」选择定位文件。回件必须与原风网批次、原始零初值和任务一致。MCP 可按下列格式操作。没有原生回件时去掉 run_id 和 task_sha256 两项。

~~~text
link_shared {"batch":"回件联用01","source_batch":"增阻练习","expected_sha256":"原风网清单摘要","placement":"输入/教学定位.json","run_id":"原生任务号","task_sha256":"原生任务摘要"}
~~~

## 从 SolidCraft 回传长度

只接受从报告直接生成、三端均核过的 mine.sc 总装副本。保留毫米单位、原草图、特征、参数名和定位。可改的对象是单段直线巷道的自由终点。其他巷道共用的节点、多折线、增加交点或更换断面都需要回到源设计另起一轮。不能把多次复核稿连成原始资料。

1. 把 shared/assembly/mine.sc 复制到同工作区的「回件」目录。用 SolidCraft 将某个 Length_Sxxxx 改为正数毫米，另存为 SC。不要改动分段副本来替代总装。
2. 在原报告联用批次中点「核对 SC」，选择副本，核查新旧轴长、对应风路和终点。参数核对只读取文件，不运行其中的命令。
3. 符合条件时点「另建复核稿」，填调整依据。新 3DP、VSM、SC 和 STEP 将分别重建并读回。更换批次或再改副本须重查。新稿只含井巷几何，沿用原断面和风阻参数作对照，未重算采场、矿量、越界、碰撞或通风。原报告和历史风量保持原样。

~~~text
link_solid_check {"batch":"地下联用01","expected_sha256":"原联用清单摘要","model":"回件/轴长调整.sc"}
link_solid_build {"previous":"地下联用01","batch":"轴长复核01","expected_sha256":"原联用清单摘要","model":"回件/轴长调整.sc","model_sha256":"核对返回的副本摘要","basis":"记录本次调整的实际依据与用途"}
~~~

## 文件与判读

| 文件 | 要看什么 |
| --- | --- |
| shared/index.html、model.json、segments.csv | 选段、查看定位与分支读数。空白风量表示缺少结果。 |
| shared/mine/geometry.3dp、geometry.3ds、geometry.3dm | 同名井巷场景的点线与实体。报告联用保留原文件字节。风网反建或 SC 复核仅包含井巷几何。 |
| shared/assembly/mine.sc、mine.step、assembly.json | 总装保留各段独立实体。总装 XYZ 毫米除以 1000 后加 origin_m，得到东、北、高程米制坐标。 |
| solidcraft/S0001/transform.json | 单段使用独立局部坐标。用 local_mm_to_world_m 变换，不能重复加总装偏移。 |
| ventsim/ 下的 initial.vsm 或 model/initial.vsm | 零初值仅供后续核查。独立试算、回放模型和 F5.vsm 分开保存。 |
| shared/revision.json | 仅长度复核稿保存回件摘要、变更列表和依据。 |
| 联动清单.json | 文件清单和来源。摘要应另存于批次外。 |

报告联用中的 verified_count 要与 requested 对比。总装独立直棱柱按原轮廓离散，原工程交接处可以有斜切，核对时投影到本段法平面。断面形状和参数查 [井巷实体](../../solidcraft-control/references/drift-solid.md) 与 [风路转换](../../ventsim-control/references/drift-network.md)。独立总装体积之和不能直接作为开挖量。

三端文件通过仍需检查回路、边界和动力。节点相接不能单独证明现场贯通。没有闭合回路的树形案例保留初值。只有受支持的完整离线闭环才按 [F5 复测](../../ventsim-control/references/f5.md) 继续。表中的另存值来自核过的任务文件，无法单独证明本次实际按键、授权模式或收敛。
