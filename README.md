# 矿山模型工作台 · Mining CAD MCP

**Windows x64　·　2.9.16-r3**　　[下载 r3 更新](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r3-Win64-Update.zip)　·　[阅读安装步骤](#安装与更新)　·　[查看 A3 样图](qa/workbench-r3/README.md)　·　[下载离线查看器](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/viewer/mining-cad-r3-viewer.zip)

从分层模型查看采场、井巷与运输道路，选择巷段或桩号后，可以在桌面或 Codex 侧栏预览和导出图纸。桌面版可独立运行。

[![青峰露天矿教学工作台](qa/workbench-r3/overview.png)](qa/workbench-r3/overview.png)

**先看图**　[离线 CAD 图纸查看器](viewer/README.md) 内置三张 A3 教学图。解压后用浏览器打开 HTML，可搜索巷段、开关图层、捕捉端点量距，也能读取自己从工作台导出的整套图纸。

**复核自己的出图**　[下载 CAD 复核工具](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/inspector/mining-cad-inspector.zip) · [读图与记录说明](inspector/README.md)　空白页启动，选择工作台出图后，按 `I` 点选图元看长度和面积，按 `M` 量距，按 `R` 定位记录或导出 CSV。只在本机处理所选文件，关闭前请保存需要的记录。

## 安装与更新

| 当前版本 | 操作顺序 |
| --- | --- |
| 首次使用 | 下载 [含 Python 便携包](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/releases/download/v2.9.16/mining-cad-mcp-2.9.16-Win64-Portable.zip) 或 [含课程的一体包](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/releases/download/v2.9.16/mining-cad-mcp-2.9.16-Win64-Complete.zip)，完整解压后依次安装 [r2 累积更新](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r2-Win64-Update.zip) 和 [r3 增量更新](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r3-Win64-Update.zip) |
| 已有原版 2.9.16 或 r1 | 先装 [r2](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r2-Win64-Update.zip)，再装 [r3](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r3-Win64-Update.zip) |
| 已有原版 r2 | 直接安装 [r3](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/raw/main/updates/mining-cad-mcp-2.9.16-r3-Win64-Update.zip) |

1. 保存工作并退出工作台。将每个更新包单独解压到发行目录以外的文件夹。请保留原程序目录和备份。
2. 将含有 `矿山模型工作台.exe` 和 `manage.py` 的发行文件夹依次拖到该更新包的 `Check.cmd`、`Update.cmd` 上。每次检查通过后再更新。
3. 运行发行目录中的 `检查插件.cmd`。双击 `矿山模型工作台.exe`，打开菜单确认版本为 **2.9.16-r3**。回到 r2 时，使用 r3 的 `Check-Restore.cmd` 和 `Restore.cmd`，仅还原程序文件。

桌面需要 .NET Framework 4.8 和 WebView2 Runtime。若独立安装过 Codex 技能，请用更新后的 `安装到Codex.cmd` 同步并重新连接 `mine3d`。首次配置可运行 `检查MCP.cmd` 和 `连接Codex-MCP.cmd`，再让 Codex 打开矿山模型工作台。

## 两个教学项目

双击 `启动双案例.cmd` 进入独立教学工作区，重复启动保留练习记录。继续自己的项目请使用原 EXE 入口。

| 虚构案例 | 可以试什么 | 出图示例 |
| --- | --- | --- |
| 青峰露天矿 | 分层查看台阶、坡道、地质和工业场地 | [OP-01 露天平面](qa/workbench-r3/pit.pdf) |
| 云岫铜矿 | 查看井巷和通风模型，定位 V088 | [UG-02 局部平面](qa/workbench-r3/mine.pdf) · [UG-03 法向断面](qa/workbench-r3/normal.pdf) |

[双案例说明](examples/dual/README.md)　·　[DXF 文件、比例与量距说明](qa/workbench-r3/README.md)　·　[窄屏预览](qa/workbench-r3/narrow.png)　·　[深色模式](qa/workbench-r3/night.png)

## 这一版有哪些变化

- 同一登录会话、同一工作区重复启动普通桌面入口，会唤回已有窗口并保留未提交的编辑。
- 桌面与侧栏连接同一工作区后可联动项目、页面、巷段和桩号。支持独立浏览。未提交的输入只保留在当前窗口。
- 在模型页面或核对后的报告成果页选择「CAD 出图」，可预览彩色或灰度 A3 图纸，输出 DXF 和矢量 PDF。待核道路断面可分卷导出，每卷最多 50 张，附 CSV 索引。
- 单张 DWG 需要本机已授权的 AutoCAD 2026。完成转换后会重新打开核验。其他专业软件及许可须另备。

教学样例仅供学习与复核。所有图纸在完成专业审核前均不得用于施工或安全决策。

## 文档与开发

[工作台指南](skills/mining-cad/references/workbench.md)　·　[更新包摘要](SHA256SUMS.txt)　·　[本次验证](qa/validation-2.9.16-r3.json)　·　[原版下载](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/releases/tag/v2.9.16)　·　[历版功能、课程与完整开发指南](https://github.com/theodorascheiberyhsaf2582-ops/mining-cad-mcp/blob/0eac12948046bc767c83b22893e0f72615a1870b/README.md)

开发者可用 Python 3.12 及以上版本，在干净源码下运行以下命令。保留 `updates/mining-cad-mcp-2.9.16-r3-Win64-Update.zip`，另备解压前的原始 Portable 或 Complete ZIP。根目录的 `checksums.json` 保留 r2 基线。准备工具在本机生成 r3 清单和独立开发目录，遇到已有同名目录会停止，可用 `--output` 另选新目录。

```powershell
python -I -B -X utf8 .\tools\prepare_r3.py '.\mining-cad-mcp-2.9.16-Win64-Portable.zip'
if ($LASTEXITCODE) { throw '请先完成开发目录准备' }
Set-Location -LiteralPath .\dist\workbench-r3
$py = '.\skills\3dmine-control\runtime\python.exe'
& $py -I -B -X utf8 .\manage.py check-mine
& $py -I -B -X utf8 .\tools\test_nonroad.py
node --test "tests/*.mjs"
```

非道路回归如有跳过会返回非零退出码。完整运行还需系统允许创建测试链接、可用的 Tk 和匹配的 SolidCraft、Ventsim 示例环境。可先用 `--list` 查看项目。JavaScript 测试需要近期版本的 Node.js。
