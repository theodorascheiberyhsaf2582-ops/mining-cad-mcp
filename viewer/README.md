# 矿山工作台 · 离线 CAD 图纸查看器

[下载 r3 教学查看器](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/viewer/mining-cad-r3-viewer.zip)　·　[查看 A3 原图](../qa/workbench-r3/README.md)　·　[返回工作台](../README.md)

解压后用近期版本的 Chrome 或 Edge 打开 **矿山工作台-CAD图纸查看器.html**。查看器无需安装，断网也能用。内置青峰露天矿的采场平面图、云岫铜矿的西翼井巷平面图与 V088 法向断面图。两个案例均为虚构。

如需核对新点符号，请使用 [r9 复核页](../inspector/README.md) 或按文末步骤从源码生成当前查看器。新版对工作台生成的方形、菱形和十字形测点捕捉中心。顶部 r3 下载保留原始的三个教学图示例。

## 先试着量一段

1. 在左侧搜索 `V88`，点开 UG-03。窄屏可用左上角的目录按钮打开搜索。
2. 按 `M` 或点「量距」，保持「捕捉」开启。点断面顶部的两个角，应读到 **5.600 m**。再选同侧上下两角，应为 **4.700 m**。
3. 在左侧读数区点「轮廓面积」，图面会定位到标注 **26.320 m²**。用「全图」回到整张 A3。
4. 在「图层」里切换轴线、轮廓或文字，用「下载原图」保存原始 DXF 或 PDF。屏幕上的灰度、缩放和显隐设置不会改写文件。

## 打开自己的出图

在工作台 2.9.16-r3 完成一次「CAD 出图」。回到查看器，点「打开图册」和「选择整套文件」，进入这次的输出文件夹，按 `Ctrl+A` 全选。也可把同一个文件夹内的文件一起拖到页面上。

- 每次打开一套，包含 `图纸清单.json`、所有 DXF、合并或单张 PDF 和随附的 DWG、CSV。多卷道路图册需分卷打开。
- 查看器只在本机读取所选文件。切换图册会清除当前读图状态。要回到示例，请点「打开图册」里的「返回内置教学图纸」。
- 每个文件都按清单核对 SHA-256。若有另外保存的清单摘要，可以粘贴到输入框。仅核对同一目录的文件和清单无法确认文件来源，请使用可信的工作台导出文件。
- 画面依据工作台 DXF 绘制。DWG、PDF 和 CSV 可按原字节下载。普通第三方 CAD 文件和单独的 DWG 不在支持范围内。
- 目前一套最多 128 MiB、65,000 个图元，单张 DXF 最多 8 MiB。过大的工程请在工作台内分批导出。

## 读图与快捷键

| 操作 | 按键 |
| --- | --- |
| 搜索图号、桩号或文字 | `/`，输入后按 `Enter` |
| 前后翻页 | `Page Up`、`Page Down` |
| 适合全图、放大主图 | `F`、`G` |
| 放大、缩小 | `+`、`-` 或滚轮 |
| 平移、量距 | `H`、`M` |
| 图层、灰度 | `L`、`B` |
| 关闭浮层或退出量距 | `Esc` |

量距只适用于图内的主坐标框。井巷平面上量得的是水平投影，断面图使用局部坐标。道路平面旁的高程图和井巷插图有独立比例，报告原幅按图面毫米显示。正式打印请用原 PDF，选择 A3 横向、实际大小。图纸用于学习和复核，不能直接作为施工依据。

## 文件核对和构建

| 文件 | SHA-256 |
| --- | --- |
| `mining-cad-r3-viewer.zip`（原始下载） | `e6e08a3f14a4de528f31ec84883f0c75fc32bf14b316472b6a54949ee56f755b` |
| 当前源码构建的 HTML | `8e37e05df7d2a4d3001f5d9457d673dfc87cc10673082cceedfceaee6cb294a2` |
| r3 ZIP 内的 HTML | `37e7341f2b9a37faf70c465268197742202f261ca433069317d05889a10dedbd` |

使用 Node.js 24 和 Python 3.12 以上版本，无需下载依赖。在仓库根目录任选一个空输出目录，运行下面的命令。构建器只读取仓库中已固定摘要的三组教学图纸和界面源码。不同运行库的压缩结果可能有差异。

```powershell
node --test .\viewer\viewer.test.cjs
if ($LASTEXITCODE) { throw '查看器测试失败' }
$out = New-Item -ItemType Directory -Path .\viewer-build -ErrorAction Stop
Push-Location -LiteralPath $out.FullName
try {
    node ..\viewer\build.cjs
    if ($LASTEXITCODE) { throw '生成 HTML 失败' }
    python -I -B -X utf8 ..\viewer\package.py
    if ($LASTEXITCODE) { throw '生成 ZIP 失败' }
} finally {
    Pop-Location
}
```
