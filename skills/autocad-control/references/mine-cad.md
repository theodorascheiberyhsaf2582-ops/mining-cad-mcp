# 从 3DMine 出独立 CAD 图

运行前记录项目、坐标系、高程基准、原生清单摘要、所需场景和输出格式。图层与工程的选择互相独立。使用 mine3d 时，项目名称是项目工作区里的单层目录名。

~~~text
link_environment {}
link_status {"project":"露天方案"}
native_inspect {"project":"露天方案","scene":"design"}
link_build {"project":"露天方案","batch":"全图01","targets":["cad","gis"],"scene":"design","dwg":true}
link_verify {"batch":"全图01"}
~~~

有独立留存的摘要时，给 link_build 加 expected_sha256 和 native_sha256，给 link_verify 加本批次清单的 expected_sha256。剖面先执行 native_view，将其 run_id 和同一个 scene 带入 link_build，避免按主图重新全量导出。

## 文件和读回

| 文件 | 检查 |
|---|---|
| mine.dxf | 米制绝对坐标，DXF AC1009。点、三维折线和多面网格。用独立解析器逐项比对。 |
| mine.dwg | 指定 dwg 且 2026 控制台保存、重开、回导核对后才发布。AC1032 表示储存格式，运行版本仍为 2026。 |
| reopened.dxf | 由本次 DWG 重开回导得到，用于检查图层、点线面和坐标差。 |

保留重复首点表达闭合线。DXF 图层为受控短 ASCII 名称。单个多面网格超过有符号 16 位索引能力时需要拆分场景。联合概览可能省略遮挡面。不得从概览量算完整实体。图框、尺寸标注、布局和比例需另行处理。

## 程序匹配

默认检查本机安装的 AutoCAD 2026，位置变更可在启动服务前设置 AUTOCAD2026_HOME。只调用版本和摘要匹配的 [AutoCAD Core Console](https://help.autodesk.com/cloudhelp/2026/ENU/AutoCAD-Core-Console/files/AUTOCAD_CORE_CONSOLE.html)。脚本与输入图由适配器在独立目录生成。禁止为导出 CAD 修改现有图纸、加载任意扩展或改动纬地宿主。遇到 engine、save、reopen、compare 等失败阶段，保留已经回读的 DXF，查明实际授权和版本，换新批次处理。
