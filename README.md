# 3DMine 控制技能与本地 MCP

Windows x64 · 2.3.0 · 128 道练习 · 9 个本地 MCP 工具

用自己的地质报告新建一轮项目，核对资料出处、待补条件、图册和年度矿量。练习窗口与 Codex 共用做题进度，可核对 H 版另存的文件。

## 下载与使用

| 下载 | 用途 |
| --- | --- |
| [含 Python 便携包](https://github.com/theodorascheiberyhsaf2582-ops/3dmine-control/releases/download/v2.3.0/3DMine-2.3.0-Win64-Portable.zip) | 完整解压即可打开练习窗口、报告工作台和本地自检。 |
| [教程与插件一体包](https://github.com/theodorascheiberyhsaf2582-ops/3dmine-control/releases/download/v2.3.0/3DMine-2.3.0-Win64-Complete.zip) | 另含合订本、离线资料、教学图件和跟做案例。两包选一。 |
| [SHA-256 文件摘要](SHA256SUMS.txt) | 核对下载文件。 |

1. 在较短的本地路径完整解压。双击 **检查插件.cmd** 检查 2.3.0 版、便携解释器、字体和题库。
2. 双击 **打开练习.cmd** 或 **我的地质报告.cmd**。需要在 Codex 中调用时再运行 **安装到Codex.cmd**，已有版本会先备份。
3. 本机能运行 Codex CLI 时，先运行 **检查MCP.cmd**，再运行 **连接Codex-MCP.cmd**。新开会话输入「用 mine3d 查 P12，不要开始练习」。连接只走本机标准输入输出。移除连接可用 `codex mcp remove mine3d`。

完整安装包已带 Python 3.14.10、Tk 和文档依赖。3DMine Plus H 版及 Codex 需分别自备。无需 MCP 也能使用窗口。

## 能做哪些工作

- **报告和方案**　预检 DOCX、XLSX、文字 PDF 和文本资料。按所提供的开采方式、设计任务及已核实参数，生成核查与补表，或供复核的方案、图册、三维模型、分期和工程量。仅有勘探资料时不补造设计参数。
- **移交检查**　分轮保存输入副本和文件摘要，核对缺件、改动、计划与矿量。回导 TXT 放在项目外，默认精确比较。核实 H 版导出精度后才选择品位四位小数。
- **练习**　80 道主课、47 道补充课、D01 综合练习，共 281 项读数，90 题可交文件。2.3 增加 18 道 DXF 核对。交件更改或丢失会提示待复核。可从窗口或 CLI 导出进度与错题。
- **本地 MCP**　练习查询、开题、交件、进度、D01、报告预检、建项目、项目复查和 H 菜单查询。项目根默认为当前用户的 `Documents\3DMine项目`，练习根为 `Documents\3DMine练习`。只向调用客户端返回所需结果，不在外网开启服务。

[技能入口](skills/3dmine-control/SKILL.md) · [MCP 调用和目录](skills/3dmine-control/references/mcp-local.md) · [个人报告与移交](skills/3dmine-control/references/project-workbench.md) · [练习命令](skills/3dmine-control/references/practice.md) · [原生验证范围](skills/3dmine-control/references/native-status.md)

## 开发与复测

仓库存放技能源码、题库、必要的教学材料和测试。运行库和离线课程随 [Release](https://github.com/theodorascheiberyhsaf2582-ops/3dmine-control/releases/tag/v2.3.0) 分发。GitHub 的 Source code 压缩文件没有内置解释器。已装 Python 3.11 或更高版本的维护者可从同一版本 ZIP 取回运行库，包和文件摘要均须一致。

```powershell
python -B -X utf8 .\tools\restore_runtime.py '.\3DMine-2.3.0-Win64-Portable.zip'
$skill = '.\skills\3dmine-control'
$py = "$skill\runtime\python.exe"
& $py -I -B -X utf8 .\manage.py check
& $py -I -B -X utf8 "$skill\scripts\mcp_setup.py" check
& $py -I -B -X utf8 .\tests\test_mcp.py
```

`checksums.json` 记录便携发行文件。修改源码后原清单会提示差异，测试可直接运行对应脚本。第三方组件的许可、字体来源和版本清单随运行库保留。不要把个人报告、练习记录、配置与工作稿提交到仓库。

文件核对不能证明在 3DMine 中执行了原生操作。MCP 的菜单查询只读本机菜单。设计、模型和计算用于复核，专业结论、原件真实性及原生文件的保存重开仍应分别验收。
