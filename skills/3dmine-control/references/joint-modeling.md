# 一轮设计交给多个软件

2.9 的[矿山模型工作台](../../mining-cad/references/workbench.md)支持对话内打开、保存联动、版本核对及纬地道路转三维。68 个登记接口包含 1 个仅供面板使用的请求。

想让同一套井巷在 3DMine、Ventsim 与 SolidCraft 间联用，或从 SolidCraft 的另存副本回传长度，请读[三软件联用与练习](shared-model.md)。只要选定部分成果时继续用本页。

先看项目是否已经完成方案计算与矿量收支核对。地下需要井巷专题，露天路线需要道路专题，CAD 和 GIS 需要本轮已核过的原生场景。根据资料决定实际交付。只收到地质报告时先提取和核查，列出缺失的边界、设计条件、专题和依据。不得用下列教学文件或参数替代项目原件。

## 窗口操作

1. 在「我的地质报告」生成一轮后点「联合建模」。也可双击「联合建模.cmd」，再点「选择报告项目」。选有状态.json 的项目目录，别选其中的成果子目录或旁边的 3DMine原生。
2. 查可用目标。出图选场景，需要 DWG 再勾选。井巷实体选真实路线与段号，或勾「逐段生成全部」。风路可以先不选参数查缺项。纬地起桩以米为单位，未知则只能用相对里程。
3. 填新批次名，点「生成所选成果」。打开首页看统计和警告。「复核本批」检查本次文件和来源。「选旧批复核」可重查，须在原工作区保留项目和相关原生件。
4. 工作区下的 项目名、3DMine原生、3DMine运行 和 联合建模 互为同级。请把联动清单的 SHA-256 另行保管。要改动文件，先复制到批次外。例如回件放在工作区的「回导」子目录，避免原件校验失效。

## 对话按这三个步骤

**查来源**　先用 mine3d 的 design_status 和 link_status，记录 project、baseline_sha256、native_sha256、targets、scenes 与 segments。分页看 next_offset。link_environment 只查版本。需要原生件时运行 native_prepare。已有筛选用 native_view 返回的 run_id 复用 CAD 和 GIS 范围。

**生成**　以下项目名、参数、坐标和路线仅演示格式。每行是一次独立调用。每次选新的批次名。能取得可信的外部摘要时，传入 expected_sha256 和 native_sha256。CAD 默认 DXF。需要 DWG 时显式设为 true。

~~~text
link_environment {}
link_status {"project":"地下方案","limit":10}
link_build {"project":"地下方案","batch":"地下01","targets":["solidcraft","ventsim","cad","gis"],"route":"D1","segment":1,"scene":"overview"}
link_build {"project":"露天方案","batch":"道路01","targets":["hintcad","cad","gis"],"scene":"design","dwg":true,"start_station_m":0}
link_verify {"batch":"地下01"}
~~~

全段时去掉 route、segment，改用 all_segments 为 true。一次最多 250 段。参数文件用工作区相对路径，传 vent_settings。未给阻力时先交轴线与缺项。图层选择与剖切只约束 CAD 和 GIS，其他专题读取本轮全量来源。

**复核**　link_verify 的 expected_sha256 要填新批次返回的 sha256。检查 pinned、ok、status、warnings 和每个目标的结果。review 说明还有待核实或缺失项。complete 表示选定输出已按流程生成，仍要核对使用限制。清单相符只证明文件一致。即便有真实软件回读也不能据此签批设计。

## 各软件的边界和入口

| 目标 | 调用和材料 | 重点复核 |
|---|---|---|
| 3DMine Plus H | [原生控制](native-control.md) | 视图、层、剖面、块属性和另存回件。运行、解包、显示和另存分项取证。 |
| AutoCAD 2026 | [独立出图](../../autocad-control/references/mine-cad.md) | dwg_verified、模型空间米制坐标、回导拓扑和最大差。 |
| SolidCraft | [井巷实体](../../solidcraft-control/references/drift-solid.md) | CLI 生成和回读 SC、STEP。官方 MCP 用于交互调参。局部毫米须按矩阵回到全局米制。 |
| Ventsim DESIGN 6 | [井巷转风路](../../ventsim-control/references/drift-network.md) | 方向、断面、阻力、回路和边界。初始 VSM、独立试算和厂商保存值分别认定。 |
| 纬地 8.0 | [道路交换](../../hintcad-control/references/road.md) | 2014 宿主。折点、平距、桩号、轴序和横断面。另建副本，进入 2014 的 JDZB_IN 后复查 JD。 |
| QGIS 和 CloudCompare | [三维数据](mine-gis.md) | GeoPackage 与 XYZ 文件。未指定 EPSG 时不能直接叠加底图。 |

## 两个专用服务

默认用单个 mining-cad 服务。使用分立模式时，三个服务共用当前用户 Documents 下的 3DMine项目。由本机管道连接，不开网络端口。切换根目录时让三个进程的 --workspace 指向同一专用目录。不要把源码、技能、个人主目录或已交付的项目本身当作根目录。

- ventsim 的 14 个工具。查程序用 vent_status，读示例用 vent_example，读取指定文件用 vent_inspect，导出存值用 vent_report。按 spec 建初始模型用 vent_build，明确边界后试算用 vent_solve，核对同号风路用 vent_check。教学闭环用 vent_demo。读井巷用 vent_from_mine，回件映射用 vent_reconcile，核对批次用 vent_verify。只有原模型配置静态脚本并有可信工况与两份摘要时才用 vent_static。实测先用 vent_f5_prepare，另存用 vent_f5_check，见[F5 复测](../../ventsim-control/references/f5.md)。
- hintcad 的 10 个工具。模型生成和逐文件复核用 hint_surface_build、hint_surface_check。安装用 hint_status，原厂示例用 hint_example，指定文本用 hint_inspect，露天路线转桩用 hint_from_mine，复核批次用 hint_verify，独立回件对照用 hint_compare。用 hint_native_prepare 建副本，hint_native_check 对照原厂另存 JD。读取 PRJ 引用时不跟随其路径。

~~~text
vent_example {"airway":1}
vent_demo {"batch":"虚拟闭环01"}
vent_from_mine {"project":"地下方案","batch":"井巷初查01"}
vent_from_mine {"project":"地下方案","batch":"风路01","settings":"资料/风阻条件.json"}
vent_reconcile {"previous":"风路01","batch":"回件01","model":"回导/另存风网.vsm"}
hint_example {"sample":"1","format":"prj"}
hint_from_mine {"project":"露天方案","batch":"路一","start_station_m":0}
hint_compare {"batch":"路一","returned":"回导/另存地面线.dmx"}
~~~

## 联合建模窗口的「软件内复测」

新批次生成后，选择「纬地副本」或「F5 副本」。也可先填在别处留存的批次 SHA-256，再点「选旧批复核」。选完后核对输入、目标和任务号，另行留存任务 SHA-256。点击「任务目录」看输入文件。实际在目标软件中操作后，在该目录另存 imported.jd 或 F5.vsm。点「核对回件」。跨会话时填入任务 SHA-256，点「选任务核对」，选择原生联动下的任务目录。

MCP 中准备时使用 batch 与 expected_sha256，复查时使用 run_id 和 task_sha256。先确定原项目基线，再由原生联动工具核对初值和回件。模板、安装信息或独立回放都不能证明原厂实算。只开了窗口、只收到旧文件或未能另存时，逐项记录实际完成程度。

同号回件仍应检查计算方式和原件来源。风网没有闭合回路时只列连通性、缺项和已存数值。存在折点不能唯一确定法向时，查阅纬地警告与放样表，不把被排除的断面报成已导入。需要第三方应用内操作时，只陈述有操作及读回证据的阶段。
