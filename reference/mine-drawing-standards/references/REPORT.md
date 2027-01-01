# REPORT　封存报告图

矿山工作台 2.9.16-r14　·　制图资料 2027.01.01.4　·　仅采矿和井建图件参照采矿制图标准。区分地质、地形底图和原工程图的适用图式。

## 给助手的任务

按用户指定的对象和用途核对。只查依据时，列出适用条款和仍需核实的证据。需要试样式时，按本页可调字段，仅写用户指定的变更。不要把样式用于改工程数据、代替签字或判定工程合规。

[图种规则](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/main/reference/ai/rules/REPORT.json) · [虚构核对表](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/main/reference/ai/checks/REPORT.json) · [图框结构](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/main/reference/ai/schemas/REPORT-frame.schema.json) · [图层结构](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/main/reference/ai/schemas/REPORT-layers.schema.json) · [图例结构](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/main/reference/ai/schemas/REPORT-legend.schema.json)

## 试一份样式

以下 JSON 用同版虚构彩色样页核对过。只展示写法。实际使用时为样式取 1 至 40 字的简短名称，避免路径符号。只修改有依据且用户指定的字段，未改的字段应省略。用户要求直接导入时，每次交回一个完整 JSON 对象，不附带说明文字。

```json
{
  "schema": "mining-cad-preset/1",
  "scope": "frame",
  "name": "图框深灰",
  "data": {
    "color": "#344551"
  }
}
```

在「CAD 出图 → 出图核对 → 试用样式」中比较当前图面和试用图面。分开核对主图、图例、图框及灰度。试用未执行时保留待核说明。用户要求另存时才按已核对的样式保存。

## 选对象

先按当前图页的 `editable` 核实字段。图层、图框和图例各用一份样式。只有示例时可给待试方案，别把示例里的可选字段当作本页实测结果。

| 分组 | 对象键 | 名称 | 虚构样页的可调字段 |
| --- | --- | --- | --- |
| 图框 | `frame` | 直接写入 data | `color dash size textColor weight width` |
| 图例 | `legend` | 直接写入 data | `heading items size textColor weight` |
| 图例项 | `ORE` | 输入矿石块 | 本例未列，查实际页 |
| 图例项 | `WASTE` | 输入废石块 | 本例未列，查实际页 |
| 图例项 | `UNCLASSIFIED` | 未分类块 | 本例未列，查实际页 |
| 图例项 | `SLICE` | 给定标高设计轮廓 | 本例未列，查实际页 |
| 图例项 | `BOUNDARY` | 矿权平面界线 | `color dash label size sync textColor weight width` |
| 图例项 | `SECTION_AXIS` | 剖切位置 | `color dash label size sync textColor weight width` |
| 图例项 | `TOE` | 台阶坡脚 | 本例未列，查实际页 |
| 图例项 | `CREST` | 台阶坡顶 | 本例未列，查实际页 |
| 图例项 | `CONTACT` | 地表交迹片段 | 本例未列，查实际页 |
| 图例项 | `ROAD` | 道路参考中心线 | 本例未列，查实际页 |
| 图例项 | `STOPE` | 采场边界 | `color dash label size sync textColor weight width` |
| 图例项 | `ACCESS` | 主开拓中心线 | `color dash label size sync textColor weight width` |
| 图例项 | `DRIFT` | 巷道中心线 | `color dash label size sync textColor weight width` |
| 图例项 | `LEVEL` | 给定水平 | 本例未列，查实际页 |
| 图例项 | `TERRAIN` | 输入地形 | 本例未列，查实际页 |
| 图例项 | `PIT` | 理想境界 | 本例未列，查实际页 |
| 图例项 | `CAP` | 理想顶界 | 本例未列，查实际页 |
| 图例项 | `CUT` | 地形限高内切方 | 本例未列，查实际页 |
| 图层 | `ACCESS` | 主开拓中心线 | `color dash width` |
| 图层 | `BLOCK_TEXT` | 块体注记 | 本例未列，查实际页 |
| 图层 | `BOUNDARY` | 矿权平面界线 | `color dash width` |
| 图层 | `CAP` | 理想顶界 | 本例未列，查实际页 |
| 图层 | `CONTACT` | 地表交迹片段 | 本例未列，查实际页 |
| 图层 | `CREST` | 台阶坡顶 | 本例未列，查实际页 |
| 图层 | `CUT` | 地形限高内切方 | 本例未列，查实际页 |
| 图层 | `DRIFT` | 巷道中心线 | `color dash width` |
| 图层 | `GRID` | 坐标网 | `color dash width` |
| 图层 | `GRID_TEXT` | 坐标注记 | `size textColor weight` |
| 图层 | `LABEL` | 引注文字 | `size textColor weight` |
| 图层 | `LEADER` | 引线 | `color dash fill point symbol width` |
| 图层 | `LEVEL` | 给定水平 | 本例未列，查实际页 |
| 图层 | `LINEWORK` | 其他图线 | 本例未列，查实际页 |
| 图层 | `NORTH` | 指北针 | `fill size textColor weight` |
| 图层 | `ORE` | 输入矿石块 | 本例未列，查实际页 |
| 图层 | `PIT` | 理想境界 | 本例未列，查实际页 |
| 图层 | `ROAD` | 道路参考中心线 | 本例未列，查实际页 |
| 图层 | `SCALE` | 比例尺 | `color dash fill size textColor weight width` |
| 图层 | `SECTION_AXIS` | 剖切位置 | `color dash size textColor weight width` |
| 图层 | `SECTION_TABLE` | 剖面控制点表 | 本例未列，查实际页 |
| 图层 | `SLICE` | 给定标高设计轮廓 | 本例未列，查实际页 |
| 图层 | `SLOPE` | 坡向短线 | 本例未列，查实际页 |
| 图层 | `STOPE` | 采场边界 | `color dash fill width` |
| 图层 | `SUMMARY` | 图内汇总 | `color dash size textColor weight width` |
| 图层 | `TERRAIN` | 输入地形 | 本例未列，查实际页 |
| 图层 | `TOE` | 台阶坡脚 | 本例未列，查实际页 |
| 图层 | `UNCLASSIFIED` | 未分类块 | 本例未列，查实际页 |
| 图层 | `WASTE` | 输入废石块 | 本例未列，查实际页 |

- 图层用 `scope=layers`，修改 `data.图层键.字段`。图框用 `scope=frame`，修改 `data.字段`。
- 图例用 `scope=legend`。整组修改 `data.字段`，单项修改 `data.items.图例键.字段`。
- `sync` 省略时保留原联动。true 让该图例明确设置的画笔接管相应主图，false 会解除接管。只改图例前先查原状态。解除已有联动也可能改变主图。
- 颜色为小写 `#rrggbb`。`width` 单位为 0.01 mm，0.70 mm 写 70。可选 `9 13 15 18 20 25 30 35 40 50 53 60 70 80 90 100 106 120`。
- `dash` 的 `solid dash dot axis` 依次表示实线、虚线、点线、点划线。`weight` 选 `bold regular`。`size` 是字高百分比，可选 `80 85 90 95 100`。
- 只有实际页列出字段的点样可换形。`symbol` 选 `circle square diamond cross`，`point` 是百分比，可选 `60 80 100 120 140 160`。
- 文字长度上限为 `heading` 14 字、`label` 32 字。实际排版仍需看图。

### 本例的图例联动

只改图例又要主图保持原样时，先查原同步状态、已设字段及接管前的画笔。如果维持和解除联动都会改变主图，说明两者的差异，暂不交回会改主图的样式。图层由多个设施共用时，整层补色也可能影响其他设施。

| 图例项 | 可能联动的主图层 | 关联画笔 |
| --- | --- | --- |
| `ACCESS` | `ACCESS` | `color dash width` |
| `BOUNDARY` | `BOUNDARY` | `color dash width` |
| `DRIFT` | `DRIFT` | `color dash width` |
| `SECTION_AXIS` | `SECTION_AXIS` | `color dash width` |
| `STOPE` | `STOPE` | `color dash width` |

表中仅为虚构单页能关联的字段。实际接管查图层的 `overrides` 和图例的 `controls`。用逐页影响检查其他页，尤其留意缺测标注和只出现图例的页面。

## 图纸依据

下表是核对摘要。题录和目录用于定位，不能据此推定图符尺寸或强制数值。条文选读和公示案例要回正式文本核对版本和适用条件。默认值和教学样式属于工作台。

| 核查项 | 依据 | 核对深度 | 怎样核 |
| --- | --- | --- | --- |
| 图纸目录 | [GB/T 50564-2010 · 1.0.4、2.1.1～2.1.4](https://www.bzxz.net/bzxz/152224.html) | 公开节选 | 采矿和井建成果需核对图纸目录、编号顺序、设计阶段及计量单位。复制地质底图时保留原地质图例，新增内容另核符号。 |
| 加长图幅 | [GB/T 50564-2010 · 2.2.1](https://www.bzxz.net/bzxz/152224.html) | 公开节选 | 加长前按图幅核对允许的方向和步长。A0 仅沿长边，A1 至 A3 可沿长边或宽边。以原对应边长的八分之一递增，宽度上限另按 A0 宽边复核。工作台仅导出基本 A3。 |
| 版式 | [GB/T 50564-2010 · 2.2～2.8](https://ebook.chinabuilding.com.cn/zbooklib/book/detail/show?SiteID=1&bookID=56862) | 目录定位 | 针对采矿和井建专业图，按阶段核对规格、标题栏、比例、文字、数字、图线、字母符号和精度。原表尺寸由专业人员核定。 |
| 视图 | [GB/T 50564-2010 · 3.1～3.4](https://ebook.chinabuilding.com.cn/zbooklib/book/detail/show?SiteID=1&bookID=56862) | 目录定位 | 核实投影方向、尺寸单位、标高、坐标与基准。平面图查指北和坐标网，剖面图查剖切位置与视向。 |
| 图例和表格 | [GB/T 50564-2010 · 第 4、5 章](https://ebook.chinabuilding.com.cn/zbooklib/book/detail/show?SiteID=1&bookID=56862) | 目录定位 | 对照正式图例、单位图式和原底图逐项复核。工作台示例中的符号与配色属于可编辑样式。 |
| 采矿图签 | [GB/T 50564-2010 · 2.3](https://ebook.chinabuilding.com.cn/zbooklib/book/detail/show?SiteID=1&bookID=56862) | 目录定位 | 按采矿专业标题栏章节核对项目、阶段、图名、图号、比例、签署与修订。实际格数、尺寸和签署要求须查正式图表。 |
| 采矿尺寸和标高 | [GB/T 50564-2010 · 3.2、3.3](https://ebook.chinabuilding.com.cn/zbooklib/book/detail/show?SiteID=1&bookID=56862) | 目录定位 | 按专业图分别核对标注值、尺寸单位、标高基准及标注位置。断面局部坐标不可直接当成矿区高程。 |
| 图幅 | [GB/T 14689-2008 · 幅面和格式](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=6C3BD0FCD8FFFE7CEC6404FB0180EA96&refer=outter) | 标准题录 | 核对实际纸幅、打印方向、装订边和打印倍率。工作台原生图用 A3 横向，出 PDF 后按 100% 打印。 |
| 图签 | [GB/T 10609.1-2008 · 标题栏](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=0F8577CB9AB82D5819048A87920CABAB) | 标准题录 | 逐项核实项目、图名、图号、专业、阶段、版本、比例、日期及设计校审签字。当前复核模板保留未审签或教学说明。 |
| 图面比例 | [GB/T 14690-1993 · 比例](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=C111329A862219BCCCAAF32E14FF4CD0) | 标准题录 | 核对主图比例与单位。插图、纵横比例、纸面坐标和模型单位逐项确认。显示缩放不改变出图比例。 |
| CAD 交付 | [GB/T 18229-2000 · 工程图表达](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=F1ECC9E7F3CA3C4D075F1B1746DE62B6) | 标准题录 | 检查对应 CAD 图层、模型单位、字形替换和打印样式。现场使用前按同一基点复核模型与图纸。 |
| 笔宽和线型 | [GB/T 18686-2002 · 图线表达](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=F012C10942F9B58CEF1D4DB93D710BE3) | 标准题录 | 查线宽、虚实和灰度可读性，确认打印线型尺度。工作台宽度字段按 0.01 mm 存储。 |
| 字形辨识 | [GB/T 14691-1993 · 字体](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=44F8A8E5B9D37004AB8445B42992B1BC) | 标准题录 | 打印核对汉字、数字、单位和上下标，检查细小文字、缺字、重叠与裁切。程序字号和纸面实测字高需分别核实。 |
| 图线辨识 | [GB/T 17450-1998 · 图线](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=ED5D794A6EFCD039618233C957C058DB) | 标准题录 | 对照原图和灰度样张，检查线型、交接、粗细和白底可见性。白色笔画提示是程序筛查，不能代替打印检查。 |
| 投影方向 | [GB/T 14692-2008 · 投影法](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=1072044E4F129FBC0423C354C2D6FE51) | 标准题录 | 区分平面投影、法向断面、纵断和局部示意。先确认视向、轴向、单位和比例，再对照模型。 |
| 视图定位 | [GB/T 17451-1998 · 视图](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=67A24B951CEF91989FE8DB3D95283155) | 标准题录 | 核对主视图、局部图、定位图之间的对应位置、方向标记和比例。不同视图的量距范围分开确认。 |
| 剖切位置 | [GB/T 17452-1998 · 剖视图和断面图](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=06E5A0FCC09804941A558A9757815E14) | 标准题录 | 核对剖切位置、视向、代号和截面轮廓。巷道断面与平面图按同一巷段定位，道路断面按同一桩号定位。 |
| 剖面填充 | [GB/T 17453-2005 · 剖面区域](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=53CBA855629E05F0ACF4FF2C67184521) | 标准题录 | 图上有剖面填充时核对边界、相邻区域区分、灰度可读性及与图例的一致性。仅绘轮廓时先判断是否适用。 |
| 区域地质底图 | [GB/T 958-2015 · 条件适用](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=2C6718A842C6D8CE39587B60410C3BD8) | 标准题录 | 仅涉及区域地质底图时查相应图例与原图说明。保留原始地质含义，新增工程图层分别核对。 |
| 地形底图 | [GB/T 20257.1-2017 · 条件适用](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=79A910C639883356F324E7A6DCC0C289) | 标准题录 | 仅在使用本分册所列比例尺的地形底图时查相应图式。底图比例与成图比例可能不同。 |

## 黑白试笔

默认虚构试笔册 P-12 有 8 支可分离的笔样，8 支的 PDF 纸面值和 DXF 档位不同。实际出图需复核设备、打印样式和图层覆盖。
- 本例 A 组的 `SUMMARY GRID` 黑白 CAD 笔样相同。还要看完整图符、相对位置及方向。

规则只作定位和核对。当前图纸需核版本、设计阶段、现场记录和适用范围。使用真图时尽量只提供本次必要的字段，不随核对要求发送完整工程。
