# 从地质报告到三端工作副本

在已登记的本机工作区操作。先确定主报告与设计依据的版次、范围、坐标次序、高程基准和单位。实矿只用有出处的项目资料。下文“林溪”全部是虚构教学值，不能借用到其他项目。界面跟做见[工作台操作指南](workbench.md#从报告查缺到林溪联用)。

## 先定目标

| 要做什么 | 调用方式 | 看哪一项 |
| --- | --- | --- |
| 核对新资料 | design_chain_preview，带 project 和 report | 文件名、角色、摘要、notes 和 warning_count |
| 只做报告与原生方案 | 同参数加 input_sha256，调 design_chain_build | report.stage、report.index、report.issues |
| 顺带交付交换文件 | 第一次预检就加未用的 batch | linked.status、linked.index、linked.sha256 |
| 同时建立三端会话 | 第一次预检再加 session 与 vent_settings，需要有井巷断面 | session.working、session.revision、session.state |
| 给既有中心线配断面 | design_sections_preview 查路线，再填参数，核对后 design_sections_save | profiles、metrics、overlaps、attachments、next |
| 查看已生成的结果 | open_mining_desk 只传 project | 查看三维、逐项查看、成果位置与版本 |
| 查工作副本或回件 | sync_status 传 session，必要时加 audit | 当前版、来源、差异和冲突 |

面板“报告建模”可建立林溪练习资料。它会另建目录，请把示例中的“输入”改成实际相对路径。MCP 只读登记工作区内的常规文件。桌面“选文件”可以复制外部文件到“工作台资料”。不要用父目录、绝对路径、链接或临时锁文件。不要在项目输出目录中修改输入。普通读图无需启动任何原生程序。

## 一、从一份报告查缺

~~~json
{"project":"林溪01","report":"输入/林溪地质报告.docx"}
~~~

1. 调 design_chain_preview，核对文件、备注和目标。input_sha256 同时绑定本次工作区、路径、字节、角色、选项及目标名。文字 PDF 对照原页查跨栏和表格。没有提取到文字时请先处理扫描件。
2. 原参数增加 input_sha256 后调用 design_chain_build。只预检时停在上一步。输入文件变更、改目标、换工作区或改选项后都要重做预检。不要沿用示例摘要。
3. 林溪单份地质报告应停在 needs_inputs。按 report.urgent 和 issues 核对缺项，保留 report.baseline_sha256 到项目以外。用 design_status 查看后续任务。native_pending 表示原生步骤仍要处理，native_ready 表示生成了 H 版文件，不能代替原生打开验证。
4. 文字用主报告，附加勘查表用 geo，设计条件用 basis，仅索引用 support，三者均为相对路径数组。显式字段映射、钻孔映射、井巷断面、配套工况分别用 mapping、tables、drifts、systems。扫描图形或未解释的工程假设不能直接作为数值输入。基础版 basic 会略过部分文档输出。

## 二、补件续建或从合并报告开始

前一轮仅有地质报告，下一轮可这样预检。将尖括号内容换成前一轮完整的 64 位摘要。

~~~json
{
  "project":"林溪02",
  "previous":"林溪01",
  "expected_sha256":"<林溪01 的 report.baseline_sha256>",
  "basis":["输入/林溪设计条件.docx"],
  "drifts":"输入/井巷断面.json",
  "systems":"输入/工况.json",
  "batch":"林溪批次02",
  "session":"林溪方案02",
  "vent_settings":"输入/摩擦系数.json"
}
~~~

previous 继承原报告、已登记的附件、combined、grade 和 basic，只增补资料。前轮来源变化或替换已有专题时另建新项目。vent_settings 单独绑定本批次，不属于继承的专题。若主报告本身完整包含本轮条件，则可从下面的参数开始新项目。

~~~json
{
  "project":"林溪03","report":"输入/林溪地质报告含设计条件.docx","combined":true,
  "drifts":"输入/井巷断面.json","systems":"输入/工况.json",
  "batch":"林溪批次03","session":"林溪方案03","vent_settings":"输入/摩擦系数.json"
}
~~~

以上两种输入都先 preview，再用完全相同的参数和 input_sha256 调 build。资料齐全时可生成 H 版、CAD DXF 和 GIS 交换文件。全段工作副本还需要通过核对的 1–250 段井巷、可用组件与初始 VSM。没有摩擦依据时可不指定 session 和 vent_settings，单独核对几何。道路和风路用不同资料。

已有原生件、仅需另建批次时请改用下式。原项目名保留。不再给出 report、previous 或原专题文件。

~~~json
{"existing":true,"project":"林溪03","expected_sha256":"<林溪03 的报告基线>","batch":"林溪复核04","vent_settings":"输入/摩擦系数.json"}
~~~

## 三、没有井巷附件时如何补齐

1. 用含设计条件的报告先生成地下中心线，暂不传 drifts、vent_settings 或 session。调用 design_sections_preview，只传 project，核对返回的 expected_sha256 和独立保存的报告基线。查 routes、existing_drifts、crs 和 z_datum。
2. 再调同一工具，带上报告基线及全部路线。下面是林溪表单版 A3。up 按东、北、上排列，不能与首段平行。anchor 是轴线在断面局部坐标中的 U、V 值，单位为米，底边中点为零点。确认尺寸、锚点、方向和依据各自适用。只做井巷时同时省略所有 k_kg_m3、vent_source 和 section_policy。
3. 旧项目已有断面时只交每条路线的 id、k_kg_m3 及全网统一依据。处理参数按原断面核对，不能借此替换已封存的几何。

~~~json
{
  "project":"林溪中心线","expected_sha256":"<中心线项目的报告基线>",
  "routes":[
    {"id":"ACCESS","shape":"rectangle","width":4,"height":3,"anchor":[0,1.5],"up":[0,1,0],"source":"林溪练习A1 竖轴居中指北","k_kg_m3":0.014},
    {"id":"D1","shape":"rectangle","width":4,"height":3,"anchor":[0,1.5],"up":[0,0,1],"source":"林溪练习A1 平巷居中向上","k_kg_m3":0.012},
    {"id":"D2","shape":"rectangle","width":4,"height":3,"anchor":[0,1.5],"up":[0,0,1],"source":"林溪练习A1 平巷居中向上","k_kg_m3":0.012},
    {"id":"D3","shape":"rectangle","width":4,"height":3,"anchor":[0,1.5],"up":[0,0,1],"source":"林溪练习A1 平巷居中向上","k_kg_m3":0.012},
    {"id":"D4","shape":"rectangle","width":4,"height":3,"anchor":[0,1.5],"up":[0,0,1],"source":"林溪练习A1 平巷居中向上","k_kg_m3":0.012}
  ],
  "vent_source":"林溪表单教学 A3，各路线内一致，仅用于练习","section_policy":"exact"
}
~~~

对称三心拱的行用 shape=three_center。保留 width，去掉 height，改为 spring_height、rise、side_radius、segments_per_arc。最后一项是每弧 1–40 的整数。核对 area_m2 和 mesh_area_m2 的离散差。exact 仅按原矩形处理，有相应依据才能选 area_perimeter 或 area_resistance。表单按路线给 k，逐段例外要走独立条件文件。林溪整套示例 A2 的首段有单独系数。

4. 核对 segments、overlaps、profiles、notes、missing 和 metrics。以原参数加 preview_sha256 调 design_sections_save，生成工作区内独立附件。它不会写入旧报告。核对 attachments 和 sha256。拿 next 作为下一次 design_chain_preview 的一组参数。含 previous 时补新的 project，含 existing 时沿用返回的 project，联用需新 batch，条件合适再给新 session。预检后再建。
5. 林溪共 5 条路线、150 m、8 段，7 对有正体积重叠，工程量未扣重。9 个节点、8 条风路、0 个独立环路，无本案例的原生解算结果。应报告风路条件和网络缺口，不得套用其他案例风量。

## 四、复核和恢复

- 对比 requested、reached、ok、complete 和 notes。reached 可为 project、batch、session。保留成功阶段的路径。即使 complete 为真，也要看 report.tasks、urgent、balance、step_status 与各专题缺口。文件完成不代表工程审查通过。
- 报告页“查看三维”读取核对过的原生场景源文件。八角点唯一对应才显示块号与字段位置。林溪合并报告 K313 对应表 4 第 20 行第 10 列，品位 42%。原地矿量、采出量、入选量分开复核。
- 复查联用用 link_verify 和独立保存的 linked.sha256，工作副本用 sync_status。按项目名只核对本项目，按“最近生成”记录还会核对相应批次和会话。记录保存在“工作台导出/报告联用”。超时或部分失败时先查目录和记录，避免重复建同名成果。
- 没有初始 VSM 时核对 vent_settings 和组件。已有批次不能用新参数覆盖。核对通过后可另建新批次。原厂 F5、另存、重开和设计审查各自需要独立证据。查看闭合风网实算可按[云岫三工况](workbench.md#把通风改线带回实体再把新断面带回风网)复查相应存档。
