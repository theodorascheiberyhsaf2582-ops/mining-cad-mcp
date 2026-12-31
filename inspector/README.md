# 矿山工作台 · CAD 复核工具

[下载空白复核工具](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/inspector/mining-cad-inspector.zip)　·　[三张虚构教学图](../viewer/README.md)　·　[工作台安装说明](../README.md)

解压后用近期版本的 Chrome 或 Edge 打开 **矿山工作台-CAD复核工具.html**。压缩包里只有一个离线网页。网页从空白页开始，没有图纸或记录。用户选择的文件在本机处理，不写回原图。

## 从工作台出图

1. 在工作台 2.9.16-r3 或后续兼容版本打开「CAD 出图」。选择要复核的图号和版本，导出一套文件。
2. 在复核工具中点「选择整套文件」。进入刚生成的目录，按 `Ctrl+A` 全选，也可以将目录中的文件一起拖入。
3. 每套包含图纸清单、DXF、PDF 及随附的 DWG 或 CSV。每次打开一套，分卷输出时按卷打开。预览依据 DXF 绘制。需要打印请打开原始 PDF，按 A3 横向和实际大小输出。
4. 切换文件时点「换图册」。如果所选内容不完整或校验失败，原图册仍可用。工具不支持直接读取单张第三方 DWG 或其他来源的散装 DXF。

每个文件按清单中的 SHA-256 核对。可将导出时另存的清单摘要粘贴到输入框，另行核对清单本身。文件与同一目录的清单一致，不能证明文件来源。请仅打开可信图纸。单套上限为 128 MiB 和 65,000 个图元，单张 DXF 上限为 8 MiB。

## 测量与复核

| 操作 | 用法 |
| --- | --- |
| 找图与文字 | 按 `/` 搜索图号、桩号或标注。用 `Page Up`、`Page Down` 翻页 |
| 图元读数 | 按 `I`，点主图可见的图线。相邻有多条时点选择框中的切换按钮 |
| 两点量距 | 按 `M`，依次选两个端点。保留「捕捉」可对齐可见图元顶点 |
| 记录 | 点结果旁的「记录」。按 `R` 复核清单，点「定位」回到对应图页和位置 |
| 视图 | `F` 全图、`G` 主图、`H` 平移、`L` 图层、`B` 灰度、`Esc` 退出工具 |

举例时可使用工作台出厂的云岫铜矿教学方案。选择西翼调坡加宽风网与 V088，导出 UG-03 法向断面。量两侧顶角可读到 **5.600 m**。点选轮廓可核对周长 **20.600 m** 与面积 **26.320 m²**。

- 读数为主图内的二维长度或面积。平面投影不含高差，路线中线折线长与首尾桩号差应分开理解。断面按局部坐标读数。附图和报告纸面不能按主图比例量取。
- 只对简单闭合轮廓计算面积。遇到自交、重叠、退化或超过 16,384 个顶点、500,000 对候选边时，保留可计算的长度并提示原因。
- 每套最多 500 条记录。按清单摘要区分图册，切回相同原文件可继续复核。清空须另行确认。新增记录前可以撤销之前的移除操作。
- **刷新或关闭前请逐册导出 CSV**。记录只在当前页面内存中保存，CSV 供表格软件读取，含工程名称、图纸摘要与坐标。请按原图权限保管。

图纸和读数供学习与专业复核，未经审核不得用于施工。

## 构建与核对

| 文件 | SHA-256 |
| --- | --- |
| `mining-cad-inspector.zip` | `b816f6f76474a3415606cf4943e342d9206b7331511f439ee65f0deb4910fb46` |
| `矿山工作台-CAD复核工具.html` | `d5140416d492ae62a2431ee14ffc5e615af101e7583708b1fa21d169c676eb0e` |

使用 Node.js 24 与 Python 3.12 或更高版本，保留仓库的原始文件结构。在仓库根目录用 PowerShell 运行以下命令。测试会用仓库内虚构的教学图作对照。构建器只取原版查看器中已固定版本的样式、图标和工具栏等静态控件，新页面没有内嵌文件入口。

```powershell
node --test .\inspector\reader.test.cjs .\inspector\metrics.test.cjs .\inspector\notebook.test.cjs
if ($LASTEXITCODE) { throw '测试失败' }
$target = New-Item -ItemType Directory -Path .\inspector-output -ErrorAction Stop
Push-Location -LiteralPath $target.FullName
try {
    node ..\inspector\build.cjs
    if ($LASTEXITCODE) { throw '构建失败' }
    python -I -B -X utf8 ..\inspector\package.py
    if ($LASTEXITCODE) { throw '生成压缩包失败' }
} finally {
    Pop-Location
}
```

脚本仅在输出文件尚不存在时创建文件。不同的压缩库可能生成不同的 ZIP 摘要。
