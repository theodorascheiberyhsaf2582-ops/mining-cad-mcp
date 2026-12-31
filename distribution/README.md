# 在本机生成 2.9.16-r12 双案例便携包

这个工具把 **Portable 程序、青峰露天矿、云岫铜矿** 放在同一个 ZIP 里。两座矿都是虚构练习。生成和验证全程离线，构建器不会打开工作台窗口。请在可信的完整源码树中使用，保留仓库的原始文件名与换行。

## 准备

- 构建电脑使用 Windows x64、Python 3.12 或更高版本。命令使用 PowerShell，从仓库根目录执行。
- 准备一份未解压的原版 `mining-cad-mcp-2.9.16-Win64-Portable.zip` 或 `mining-cad-mcp-2.9.16-Win64-Complete.zip`。两者的原始摘要都登记在 [SHA256SUMS.txt](../SHA256SUMS.txt)。请保留仓库内的 `checksums.json`、`updates/`、`tools/`、`examples/`、`inspector/` 等原始内容。
- 使用本机可写的短路径。临时目录应位于源码树外。系统临时路径过长时，给构建命令加上 `--scratch-parent`，后接已存在的本机短目录。构建器在其中新建临时子目录，完成后只清理本次生成的内容。输出目录必须尚不存在，可放在源码树外，或直接放在源码根的 `dist/` 下。

## 构建

下面的例子假定原始 ZIP 位于仓库根目录。可把第一行改成实际 ZIP 的本机路径。

```powershell
$release = '.\mining-cad-mcp-2.9.16-Win64-Portable.zip'
python -I -B -X utf8 .\distribution\build.py $release
```

默认生成目录为 `dist/portable-r12/`，其中包含 `矿山工作台-2.9.16-r12-Win64-双案例便携版.zip` 和同名的 `.zip.sha256.txt`。再次构建请保留原目录，用 `--output` 指定新目录。

```powershell
python -I -B -X utf8 .\distribution\build.py $release --output '.\dist\portable-r12-second'
```

无论选择哪份原始 ZIP，最终程序都使用 **Portable 的 1,209 项文件**。它与 Complete 的主程序版本相同，省去课程目录与课程入口。构建器只从临时开发目录复制核定的程序文件。教材、开发测试、历史补丁、备份和其他工作区均不会随包交付。

## 验收

```powershell
$archive = '.\dist\portable-r12\矿山工作台-2.9.16-r12-Win64-双案例便携版.zip'
python -I -B -X utf8 .\distribution\verify.py $archive
Get-FileHash -LiteralPath $archive -Algorithm SHA256
```

验收器默认核对同名摘要文件。交接时请另外保存可信的完整 ZIP 摘要，用 `--sha256` 传入独立保存的 64 位值。同目录摘要可发现传输损坏，单凭它无法证明来源。验收器只读 ZIP，检查文件路径、大小、清单、初始会话和版本回执，不解压或执行其中的程序。

开发者可用以下命令运行独立的合成测试。测试在 `distribution/` 中临时生成模拟文件，结束时清理，运行测试无需原始 ZIP。

```powershell
python -I -B -X utf8 .\distribution\test_distribution.py -v
```

## 成包过程与隐私

1. [build.py](build.py) 调用 [prepare_r12.py](../tools/prepare_r12.py)，在新的临时目录复原经校验的运行库和程序。构建器没有安装目录或个人工程输入参数。
2. 临时程序使用随附的隔离 Python，调用 [双案例生成器](../examples/dual/start.py)。它从公开的教学公式计算青峰的四个模块，并以固定教学模型生成云岫三套初始会话。用户配置、临时文件和 Ventsim 模板目录均指向独立位置。构建时不调用专业软件，包内不附带依赖本机 Ventsim 或 SolidCraft 安装生成的原生文件。
3. 只接受 65 个初始教学文件和 4 个空目录。逐项核对两个项目、三套会话、工作副本、版本回执和入口。出现额外文件、链接、已有输出目录或不匹配的内容会停止。源码树的完整程序清单和生成材料均无需额外提交。
4. 生成压缩包后，构建器在另一处新目录按清单逐项回读，复核六组程序资源、云岫 406 个对象、青峰 OP-02 剖面和西翼 V088 的 5.6 米法向宽度、UG-04 通风图、图框、点选索引和当前制图依据。确认检查前后没有文件变化，才把压缩包和摘要一起移到输出目录。
5. 同一程序版本的教学会话仍有各自的生成时间、耗时、版本标识和几何标识。每次构建都应记录自己的 ZIP 摘要。对比不同构建时，请核对固定程序清单、教学内容及上述检查结果。

接收方应完整解压到新的本机可写目录，双击顶层的「启动矿山工作台.cmd」。运行电脑需要 .NET Framework 4.8 和 WebView2 Runtime。详细说明见包内「使用说明.txt」。开始练习后，工作区可能包含个人进度或另行添加的资料，请另行备份，分发时重新生成干净的教学包。

## 维护版本

[verify.py](verify.py) 开头集中声明 `REVISION`、`BASE`、Portable 目标清单摘要、复核页摘要、使用说明摘要和教学来源摘要。更新版本时先准备对应的 `tools/prepare_<修订号>.py`，核对这些值和教学文件范围，再同步使用说明与验收条件。`USAGE_SHA` 对应 `usage.txt` 使用 UTF-8、LF 换行的模板原文，保留版本占位符。保持构建脚本及其测试在本目录，避免改变开发支持文件清单。
