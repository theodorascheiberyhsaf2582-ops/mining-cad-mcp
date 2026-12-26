# 饰面石材的资源量、荒料和采出量对照

在地质报告按体积给出饰面石材块段，且能明确块内分配和回采依据时，使用 `scripts/stone_balance.py`。保留报告原页、表号、单位、阶段和参数出处。资源量、地质荒料量、采出荒料量分别列示。同一批石材的这些数量相互包含，不能相加。脚本只作条件试算，不认定工程储量、采收指标、安全条件或服务年限。

## 先判定能否使用

- 每个原块只有一种石材、一种类别和一个审定状态。非均质块先按有依据的边界细分，给出互不重叠的分块量。若同一张表同时出现分项、分矿种合计和全区总计，只把最低一级明细放入 CSV，合计放到 JSON 的 `checks`。
- 全部量以原岩实方为共同体积基准。地质荒料量指原地资源中的荒料体积，成品栏指采出荒料体积，不含后续锯切、加工或销售折减。必须有依据支持切块按体积均匀分摊、原岩与其中荒料按相同比例回采。两者回采规律不同、源表给的是松方或加工后成品、开采损失已经包含在给定资源中时，先由专业人员明确量的定义和独立处理方法。
- 体积单位可用 `m3`、`m³`、`万m3`、`万m³`，每项独立换算为 m³。年产能字段的单位为对应体积每年。吨、万吨、百分数字符和未注明单位的体积会被拒绝。以质量统计的生产计划见[矿量计算](design-calc.md)。两个模块的产量不能直接相加。
- 原报告只给吨数、只给全区比例、缺少类别依据、没有分组交量或块内均匀性存疑时，列出缺项，保留原数等待复核。不能用虚拟练习值补齐项目。来源编号是追索位置，真实性及审定权限须人工核对。

## 运行

在技能根目录执行，输入文件可换为绝对路径。使用 Python 3.10 及以上版本，仅需标准库。输入为 UTF-8，可带 BOM。输出目录须为新目录。

```powershell
python -B -X utf8 scripts/stone_balance.py --blocks blocks.csv --config stone_config.json --out 体积试算01
```

Python 调用为 `stone_balance.build(blocks, config, out, cutblocks=None)`，参数均为路径。异常信息保留相关字段、原块、行号或来源编号。先完成输入和对照检查，再建输出目录。缺失资料与零值分开填。

## 原块 CSV

表头须完整，每行一个原块。以下是仅供复算的两种虚构石材与一块共用废石。共用废石单列，避免按矿种重复摊入。

```csv
id,material,stone,category,review,volume,unit,area1_m2,area2_m2,spacing_m,rough,rough_unit,yield_rate,recovery,source
A1,ore,虚构青岚花岗石,甲,reviewed,0.1,万m³,,,,300,m³,0.30,0.90,S1
A2,ore,虚构青岚花岗石,甲,pending,100,m3,,,,,,0.50,,S1
B1,ore,虚构云白大理石,甲,reviewed,,,20,30,20,0.02,万m3,,0.80,S2
B2,ore,虚构云白大理石,乙,reviewed,50,m3,,,,10,m3,,,S2
W1,waste,共用剥离,,,250,m³,,,,,,,,S3
```

| 字段 | 填写方法 |
| --- | --- |
| `id,material,stone,source` | 全表唯一原块号，`ore` 或 `waste`，石材名称或废石归属，来源编号。废石行保留类别、审定和产率字段为空。 |
| `category,review` | 原报告资源类别和审定状态。`reviewed` 还须匹配 JSON 允许的矿种与类别组合。`pending` 始终排除出生产量，单列原量和界内量。不得因几何切块提升审定状态。 |
| `volume,unit` | 整个原块的体积和单位。禁止把界内量和整块量放在同一列混用。 |
| `area1_m2,area2_m2,spacing_m` | 仅当来源支持平行断面平均面积法时填两端面积和间距，以两端面积平均值乘间距求 m³。这时 `volume,unit` 同时留空。其他断面算法先独立核算，再给体积和出处。 |
| `rough,rough_unit,yield_rate` | 矿块给地质荒料量和单位，或地质荒料率小数。二者同给时用给定量，按原块体积和荒料率交叉核对。无给定量才按率计算。 |
| `recovery` | 按计入原岩体积计算的回采率小数。若已给每个正计入分组的采出原岩量，可留空。全部率在 0～1 内。 |

原块号须唯一。常见合计标识会被拒绝，另起编号伪装成普通明细的重复汇总仍需回查原报告。源表有舍入差异时，保留原值查清精度，避免为通过核对随意改数。

## 配置 JSON

下例与上表配套。甲、乙仅为教学标签。所有编号都必须能在 `sources` 找到定位。正式试算应登记文件名、版本、页码、表号、行号及适用范围。

```json
{
  "schema": "stone-balance/1",
  "name": "虚构双石材教学区",
  "sources": {
    "S1": "虚构表 1 花岗石块段、率和审定栏",
    "S2": "虚构表 2 大理石断面与块段、率和审定栏",
    "S3": "虚构表 3 剥离块清单",
    "S4": "虚构方案 4 分期与逐组界内体积",
    "S5": "虚构假设 5 纳入类别、块内均匀分配及按同率回采荒料",
    "S6": "虚构表 6 分组采出量与年产能",
    "S7": "虚构对照表 7 分矿种与全区手算"
  },
  "include": [
    {"stone":"虚构青岚花岗石","category":"甲"},
    {"stone":"虚构云白大理石","category":"甲"}
  ],
  "inclusion_source": "S5",
  "uniform_source": "S5",
  "groups": {
    "B02": "一期",
    "B01": "二期"
  },
  "phase_source": "S4",
  "capacity": {
    "basis": "product",
    "value": 188,
    "unit": "m³",
    "source": "S6"
  },
  "allocations": [
    {"id":"A1","group":"B02","volume":0.06,"unit":"万m³","source":"S4"},
    {"id":"A1","group":"B01","volume":200,"unit":"m3","source":"S4"},
    {"id":"A2","group":"B02","volume":100,"unit":"m3","source":"S4"},
    {"id":"B1","group":"B01","volume":500,"unit":"m3","source":"S4"},
    {"id":"B2","group":"B01","volume":50,"unit":"m3","source":"S4"},
    {"id":"W1","group":"B02","volume":150,"unit":"m3","source":"S4"},
    {"id":"W1","group":"B01","volume":100,"unit":"m3","source":"S4"}
  ],
  "measured": [
    {"id":"A1","group":"B02","recovered":540,"product":162,"unit":"m³","source":"S6"}
  ],
  "checks": [
    {"scope":"stone","key":"虚构青岚花岗石","field":"original_rough_m3","value":350,"unit":"m³","source":"S7"},
    {"scope":"block","key":"B1","field":"original_resource_m3","value":500,"unit":"m³","source":"S7"},
    {"scope":"phase","key":"一期","field":"product_m3","value":162,"unit":"m³","source":"S7"},
    {"scope":"group","key":"B01","field":"cut_m3","value":850,"unit":"m³","source":"S7"},
    {"scope":"total","key":"all","field":"included_m3","value":0.13,"unit":"万m³","source":"S7"},
    {"scope":"total","key":"all","field":"product_m3","value":376,"unit":"m³","source":"S7"}
  ]
}
```

- `include` 按矿种和类别成对指定，`inclusion_source` 记录纳入依据。空列表表示全部暂不纳入。未纳入部分保留为资源，不转为废石。
- `groups` 将每一采矿分组唯一对应到一期，多个组可以对应同一期。期表按期名在映射中首次出现的次序输出。分组和分期依据写入 `phase_source`。脚本不排采掘顺序。
- `uniform_source` 说明同一原块内荒料均匀分配、荒料和原岩按同率回采的依据。缺少此依据时不能外推。
- `allocations` 逐原块、逐组给界内交量。每对原块号和组名仅一行。所有原块都要有记录，纯界外块显式给零。已切好的独立块可把整块体积与交量都填为该块已切体积，保留切块来源，不再乘一次切分率。人工交量只能检查合计上限，空间重叠和漏计须另查。
- `measured` 可给某一原块与某一组已经扣除损失的 `recovered` 采出原岩量、`product` 采出荒料量，或同时给出两项。两者共用该条的单位。给定量直接使用，率只作核对。单给采出荒料时仍须有回采率或采出原岩量以区分损失和未成荒料。未纳入块、废石和零交量不接受给定采出量。
- `capacity.basis` 选 `recovered` 表示采出原岩年产能，选 `product` 表示采出荒料年产能。全区只给一个共用产能。各分项的等效年数表示占用该产能的份额。不能据此判断多个采区能否并行或推算建设、达产、减产期。
- `checks` 为可选独立对照，每项按 `scope,key,field` 唯一。范围依次支持 `block` 原块号、`group` 组名、`phase` 期名、`stone` 矿种名和 `total` 的固定键 `all`。字段用对应结果表的体积列名。重复对照、数量不符、给定荒料超过其母量或给定率不符都会停止输出。数量复核相对容差为 10⁻⁸，零基数需为零。该容差用于计算误差。

## 直接使用三维切块

先按[逐组求交](design-cutblocks.md)生成同一版原块的交量。去掉配置中的 `allocations`，添加 `"cut_source": "S4"`，使该来源指向当次切块记录。更新分组、给定采出量和对照量。示例的人工交量不能直接套到另一个切块结果。

```powershell
python -B -X utf8 scripts/stone_balance.py --blocks blocks.csv --config 切块配置.json --cutblocks 交量复核01 --out 体积试算02
```

读取同目录的 `cutblocks.json` 与 `per_block.csv`。核对全体原块号、原体积、交量、未计体积和正交量组数，检查组名、分组量、目标量、覆盖标志和全区差额。原块号和体积相同仍可能对应不同位置，须按同版模型核对坐标和类别。结果保留几何模式、逐组差额和原警告。缺口不填矿或废石。由三维算法浮点误差造成的原块微量超差，按原块体积 10⁻⁸ 相对限值检查，保留有符号余量并提示。

## 输出和手算复核

`stone.json` 含配置、输入文件 SHA-256、来源、几何对照、汇总、明细和警告。`blocks.csv` 按原块，`parts.csv` 按原块与组，`stones.csv` 按矿种，`groups.csv` 按组，`phases.csv` 按期，`phase_stones.csv` 按期和矿种，`checks.csv` 记录对照值、试算值和差额。不同表是同一数量的不同视图。空对照表表示无独立对照量。CSV 导入表格时将编号列设为文本，防止前导零丢失。

| 数量 | 字段与关系 | 示例 m³ |
| --- | --- | ---: |
| 原块资源、地质荒料、废石 | `original_resource_m3`、`original_rough_m3`、`original_waste_m3` | 1650、560、250 |
| 未分配 | `unallocated_m3` 为原块矿岩总体积减交量，可能在界外 | 200 |
| 界内交量 | `cut_m3` 等于 `resource_m3` 加 `waste_m3` | 1700 = 1450 + 250 |
| 地质荒料 | `geo_rough_m3` 等于 `included_rough_m3` 加 `excluded_rough_m3` | 500 = 440 + 60 |
| 界内资源 | `resource_m3` 等于 `included_m3` 加 `excluded_m3` | 1450 = 1300 + 150 |
| 纳入量 | `included_m3` 等于采出原岩 `recovered_m3` 加未采损失 `loss_m3` | 1300 = 1120 + 180 |
| 采出原岩 | `recovered_m3` 等于荒料 `product_m3` 加未成荒料 `offcut_m3` | 1120 = 376 + 744 |

A1 在一期交量为 600 m³，对应地质荒料 180 m³。已给采出原岩 540 m³、荒料 162 m³，损失 60 m³，未成荒料 378 m³。二期 A1 采出荒料 54 m³，B1 两断面间体积为 (20 + 30) ÷ 2 × 20 = 500 m³，采出荒料为 200 × 0.8 = 160 m³。全区合计 376 m³，以荒料年产能 188 m³ 计算为 2 个等效满产年。综合荒料率 `effective_yield` 取采出荒料合计除以采出原岩合计，分母为零时留空。等效满产年 `equivalent_years` 按所选年产能基准计算，零产出时零份额不代表可以认定服务年限。未成荒料的去向、废石利用和排弃量另由项目资料确定。
