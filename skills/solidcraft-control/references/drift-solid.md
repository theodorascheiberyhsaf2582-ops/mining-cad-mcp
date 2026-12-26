# 把 3DMine 的井巷段转成 SolidCraft 实体

用已核实的 `3dmine-drifts/2` 成果 `drifts.json`。先查看原项目的坐标基准、轴向锚点、断面依据和交汇警告。每个模型仅含一段直线轴长范围内的开挖轮廓，适合查断面、试调长度和传递局部实体。转换不修改原始井巷成果或已打开的 SolidCraft 文档。

## 运行

在 PowerShell 中将 `$skills` 指向同时包含 `3dmine-control` 和 `solidcraft-control` 的目录，将 `$drifts` 设为已核实的文件全路径。输出目录必须尚不存在，放在原成果包外。样例中的路线和段号仅适用于青岚教学项目。

~~~powershell
$py = Join-Path $skills '3dmine-control\runtime\python.exe'
$tool = Join-Path $skills 'solidcraft-control\scripts\drift_solid.py'
& $py -I -B -X utf8 $tool $drifts --route D1 --segment 1 --out '.\D1段01'
& $py -I -B -X utf8 $tool $drifts --all-segments --out '.\独立分段01'
~~~

段号从 1 起算。可用 `--cli` 明确指定本机核验版的 `solidcraft-cli.exe`。默认查当前用户的 SolidCraft 安装目录，不查 PATH、不下载。全量模式按原段记录顺序创建 `S0001`、`S0002` 等子目录，`batch.json` 记录路线、段号、子目录、预期量、STEP 实测量和各报告摘要。每个模型保留自己的局部原点。多个模型直接叠放在同一原点会丢失矿区定位。

| 退出码 | 报告状态 | 处理 |
|---|---|---|
| 0 | `verified` | 查看 `report.json` 的实测和预期，再打开 `drift.sc` 或传递 `drift.step`。 |
| 2 | `unverified` | 缺少核验版 CLI 或指纹不符。保留命令、截面、变换和报告。未生成或验证 SC、STEP。 |
| 1 | `failed` 或输入错误 | 检查错误信息和已生成的失败报告。残留模型不可交付。处理后换一个新目录重跑。 |

仅执行 Windows SolidCraft 0.72.0，本地启动器 SHA-256 为 `351e71ef71d6e279a89c96316fb3907631198b050a1deb1b3ecd83528d1595f5`，同目录主程序为 `e0909bfc85a7c8f16bf060fdcf2d01525a6b61e4cf5c35402d2cf56e5e0ba98a`。更换版本需重新验证命令结构和几何结果。只向 CLI 传递适配器生成的固定步骤和数值，输入中的脚本、路径和表达式不参与执行。

## 识别文件和坐标

| 文件 | 用法 |
|---|---|
| `drift.sc` | 原生草图 `Section` 和拉伸 `DriftPrism`。参数 `DriftLength` 的单位为毫米。轮廓顶点固定，修改断面优先更新源条件后重新生成。手动改长度后，原报告和里程不再对应。 |
| `drift.step` | 毫米制 STEP 交换实体。无原生草图及参数历史。 |
| `section.dxf` | 局部 XY 平面、`SECTION_MM` 层、闭合轻量多段线，单位毫米。导回矿区米制图前需换算并定位。 |
| `commands.json` | 独立的命令清单，固定点、求解、拉伸、检查的顺序可复查。 |
| `transform.json` | 断面锚点、局部顶点、实长里程、起止点、轴向、基准和 4×4 变换矩阵，以及原输入的设计和条件摘要。 |
| `report.json` | `expected` 是独立几何计算，`measured` 分列建模、导出、重读和长度试调。磁盘报告中的 `files` 为其他文件的 SHA-256，函数返回时另含本报告的指纹。 |

在原断面图上取顶点 `(u,v)`、轴线锚点 `(a,b)`，单位为米。局部 `x=1000(u−a)`、`y=1000(v−b)`、`0≤z≤1000×length_m`。原点为该段起点，+X、+Y 分别采用源段的 `u_axis`、`v_axis`，+Z 沿 `T=U×V` 指向终点。局部 +Z 在竖井中可以指向矿区下方。锚点无需位于断面的形心。

将 `local_mm_to_world_m` 左乘列向量 `[x,y,z,1]ᵀ`，得到 `[东,北,高程,1]ᵀ`，等价于 `start_m + (xU + yV + zT)/1000`。矩阵已经包含毫米到米的换算。核对局部 `(0,0,0)` 和 `(0,0,1000×length_m)` 对应的矿区坐标，再检查底板、拱顶和左右方向。

## 核验范围

- 输入保持米制。检查段号、断面引用、右手正交轴、终点、里程、锚点、面积和体积一致性。断面为 3～128 点逆时针严格凸多边形。三心拱直接读取源 `profiles[].points` 的弦段，采用 `mesh_area_m2`。源圆弧的 `true_area_m2` 仅用于对照。
- 逐段实长范围 0.00001～100000 米，局部顶点的单轴绝对值小于 100000 米。极短边、退化图形或内核无法稳定重建时停止。编号采用汉字、英文字母、数字、下划线，可带内部空格、圆括号、连字符和单点，最多 96 个字符。
- 预期为一个闭合实体、一个壳、一个零自由度草图。N 个轮廓点对应 N+2 个平面、3N 条边和 2N 个顶点。核对包围盒、均质几何形心、表面积、体积和 STEP 两端全部顶点。位置容差 0.0001 毫米，面积与体积相对容差 10⁻⁷。试调长度 +5%（接近上限时 −5%），再重读原件并比对指纹。
- 单段仅比较 `prism_m3 = mesh_area_m2 × length_m`。斜接头差额 `miter_delta_m3` 和拼接毛量 `gross_m3` 在报告中单列。端面垂直于本段轴线，转折段实际切面与相邻段拼接仍需另查。各段分别建模，不计算并集、重叠扣量、道路、衬砌或风网。
- 实际执行 `inspect.interference`，单个实体的候选对数为零，故 `applicable=false`。这项结果不能说明巷道之间不相交，也不能证明设备净空、通行或施工条件。对照原项目的 `contacts.csv`、`joints.csv` 和界内检查。

青岚教学数据的 D1 第 1 段采用 21 点三心拱，长 20 米，重读为闭壳 23 面、187.717879679 立方米。ACCESS 第 1 段沿高程下降 5 米，重读为闭壳 6 面、52.5 立方米。这些数值仅用于回归核对。

## Python 接口

从 `scripts/drift_solid.py` 调用 `build(data, route, segment, out, *, cli=None)`。批量选段用 `build_many(data, [("ACCESS",1), ("D1",1)], out, *, cli=None)`。其中 `data` 为上游已核实的完整 JSON 字典，`out`、`cli` 为 `pathlib.Path`。返回值可直接序列化为 JSON。接入程序应先检查 `verified`，再读取实测值。批次先校验全部选择并拒绝重复，若某段建模失败则保留已完成结果并停止，查 `batch.json` 里的 `failure`。
