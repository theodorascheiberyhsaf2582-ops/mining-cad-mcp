# 3DMine 几何交给 QGIS 与 CloudCompare

用 [mine_gis.py](../scripts/mine_gis.py) 把已核对的米制几何导出为三件套。适合检查图层、轴线、孔口、三角网顶点、坐标顺序和范围。先选完整的分项场景。联合总览可能隐藏地表、封盖或重复参考线，不能代替分项原图。

| 文件 | 用途 |
| --- | --- |
| `mine.gpkg` | 用 QGIS 检查带 Z 的点、线和网格三角面。通过 `layer` 字段筛选原图层。 |
| `points.xyz` | 用 CloudCompare 检查原点、折线顶点和网格顶点的空间分布。 |
| `coordinates.json` | 记录场景、原坐标系、高程基准、轴序、单位、范围、统计和点云列、图层及色值映射。 |

## 坐标与高程

坐标按东、北、高顺序写入，单位为米，全程保留源模型数值。没有翻转东、北轴，没有套用投影、平移或高程变换。原平面坐标系和高程基准作为文本保留，不能凭名称推断 EPSG 编号。三个文件应一并保留。

按 [OGC GeoPackage 1.3 要求 11](https://www.geopackage.org/spec130/) 建立坐标系目录，包含标准要求的 −1、0、4326 三条记录。所有要素及几何头均使用 `srs_id = -1`，即未定义笛卡尔坐标系。目录中的 4326 不参与要素定位。遇到坐标系选择提示，先核对原图和控制点。需要与底图或其他工程叠加时，须另取得已确认的投影与高程转换依据，在工作副本上处理。

## 用 QGIS 核对几何

按 [QGIS 载入数据说明](https://docs.qgis.org/3.44/en/docs/user_manual/managing_data_source/opening_data.html) 在浏览器中展开 `mine.gpkg`，选择所需图层。只创建有记录的图层。先读属性表和范围，再看三维视图。二维投影下，竖井或上下重合的线可能显示为点或被遮挡。

| 要素表 | 几何类型 | 复核方式 |
| --- | --- | --- |
| `points` | POINT Z | `source_id` 是原点线列表中的对象序号。 |
| `lines` | LINESTRING Z | 按 `source_id` 核对每条折线。原闭合标志为 `closed_flag`，三维首尾坐标是否相同另记为 `closed_xyz`。`vertical=1` 表示全部点平面坐标相同。 |
| `faces` | POLYGON Z | 平面投影有面积的三角面，按原顶点顺序写入并闭合。 |
| `vertical_faces` | LINESTRING Z | 竖直三角面的 XY 投影面积为零。用三维闭合边线保留三个顶点和顺序，防止生成零面积平面多边形。 |

每表的 `fid` 为该表内编号。`layer_id` 对照坐标说明中的图层表。两类三角面均用 `source_id` 表示网格编号，`face_id` 为网内面号，`v1`、`v2`、`v3` 为网内顶点号。以上编号均从 1 起。原三角面总数等于后两表之和。竖直线按三维顶点保留，二维几何检查可能提示零长。不要据此删线。二维面积、长度及底图重合情况不能代替三维量算和坐标复核。

## 用 CloudCompare 核对顶点

选择 [ASCII 点云格式](https://www.cloudcompare.org/doc/wiki/index.php/FILE_I/O) 打开 `points.xyz`，按空格分隔，无表头，不跳过首行。第 1 至 3 列选 X、Y、Z，第 4 至 6 列选 0 至 255 的 R、G、B。后四列可按标量字段读取。

| 列号 | 含义 |
| --- | --- |
| 7 | `layer_id`，按坐标说明查原图层名。 |
| 8 | `kind`，1 表示独立点，2 表示折线顶点，3 表示网格顶点。 |
| 9 | `object_id`，对应点线对象序号或网格编号。 |
| 10 | `vertex_id`，对应对象内顶点序号。 |

颜色来自当前模型的图层色表，不代表品位或分类结果。每个网格顶点按原索引输出一次。闭线的重复终点、不同对象间的重合点照常保留。没有补点、插值、栅格化或去重。点云行数不等于独立点数，点云文件也不单独保存三角面连接关系。

工程坐标较大时，按 [CloudCompare 全局平移与缩放说明](https://www.cloudcompare.org/doc/wiki/index.php/Global_Shift_and_Scale) 使用一致的工作平移，记录偏移和比例。复核全局坐标与 `bounds_xyz` 一致后再比较云间距离。两份教学场景使用不同坐标基准，不能直接叠合。

## 离线函数与回读

在调用端先按项目流程核验几何原件、米制轴序及其出处。以下调用的 `model` 为 [native_geometry.Model](../scripts/native_geometry.py)，`out` 为全新目录路径，`crs`、`z_datum`、`scene` 分别为可追溯的平面坐标系、高程基准和场景名称。脚本使用随包 Python 3.14 和标准库，无需在导出机安装 GIS 软件。

```python
from pathlib import Path
import mine_gis

context = dict(crs=crs, z_datum=z_datum, scene=scene)
report = mine_gis.build(model, Path(out), **context)
check = mine_gis.verify(model, Path(out), **context)
assert report == check
```

函数返回 `ok`、`files` 和 `summary`。其中 `files` 为相对文件名至 SHA-256 的映射。将报告和原件摘要保存在交付目录之外。按源格式限制，顶点与三角面合计最多 300000 条，最多 1000 个图层。已有目录、链接、异常几何、缺件或新增文件会报错。

`build` 在临时目录中写入并回读，成功后才发布新目录。`verify` 使用同一个模型、原环境和记录的时间在内存重建 GeoPackage，先逐字节比较，仅对一致的数据进行 SQLite 只读检查、WKB 坐标和属性核对，再核点云及说明文件。它只验本导出器的原始结果。其他 SQLite 版本、外部软件重新保存、添加索引或旁文件都可能导致严格核验不通过。用副本打开、编辑和另存，保留初次报告供比对。

## 教学读数

| 原图 | 独立点 | 折线 | 三角面总数 | 其中竖直面 | 点云行数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 青屿露天方案 design.dxf | 2 | 18 | 48 | 0 | 103 |
| 青岚钻孔建模 drifts.dxf | 11 | 46 | 444 | 250 | 583 |

以上读数来自指定教学原图的脚本导出与独立回读。目标软件中的显示、原生另存及工程适用性须分别验证。
