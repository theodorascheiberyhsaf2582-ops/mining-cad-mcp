# 矿山制图助手离线包

把十种虚构图纸的文字说明、标准索引、字段结构、交互工具和单项回复核对放进一个目录。适用于工作台 2.9.16-r14 和制图资料 2027.01.01.4。整个包不包含用户工程、现场图纸、桌面程序或个人样式库。打开网页时不需要安装扩展、登录或连接服务器。点开外部标准来源和仓库链接时需要联网。

## 收到 ZIP 后

完整解压，先打开「矿山制图助手」里的「打开制图助手.html」。不要直接在压缩包里打开首页，否则找不到相邻文件。

- 要改图，按图种选「点图」。点一个对象，勾选允许改动的字段，写要求，预览后复制给 AI。在同一个对象上点「核对回复」粘贴返回的样式。联动提示基于虚构样图。
- 只查规则，选「查依据」。查看适用条件、来源和核对深度。试配图层、图框和图例时，按图页实际字段复核。
- 要给普通对话助手发资料，选「说明」。可以只交一份图种说明。支持技能的助手可取完整的 [mine-drawing-standards](../mine-drawing-standards/SKILL.md) 目录。
- 支持文件读取的 AI 可先看包内的 `llms.txt` 和根目录的 `index.json`。按 `sheets` 选择图种，再使用 `card`、`rules`、`schemas` 和 `check`。这里的 `check` 是虚构示例。另有[独立命令行核对](../share/CLI.md)，运行时只需要 Node.js。
- 「现状图清单」用于记录资料和证据状况。不能用局部风网图替代完整通风系统图。正式出图、适用性判定和签审需另行完成。

包里有 102 份文件，根目录的 `sha256.json` 记录另外 101 份的摘要。除三份交互网页外，核对脚本为 `reference/share/` 下的 `cli.cjs`、`reply.js` 和 `brief.js`。静态首页不运行脚本。开发工具、完整试笔窗口及附加文档链接指向公开仓库。

## 从公开源码组装

请使用可信的干净源码。先按[制图参考资料](../README.md)生成「给 AI 的制图说明」和「制图标准速查」两个 HTML 文件。生成图纸时需要该版工作台的依赖。下面的组装和测试只使用 Python 标准库，已用 3.14 验证。在仓库根目录下执行，两个输入参数可按文件实际位置调整。

```powershell
$picker = '.\drawing-guide.html'
$atlas = '.\dist\drawing-reference\制图标准速查.html'
python -I -S -B -X utf8 .\reference\handbook\test_handbook.py $picker $atlas
python -I -S -B -X utf8 .\reference\handbook\build.py $picker $atlas .\drawing-handbook.zip
```

[组装器](build.py)核对两页的版本摘要、[文件清单](../ai/sha256.json)、图种与包内相对链接，只读取指定的资料。只写新的 ZIP，生成后逐文件回读。不要把项目核对表或自填信息加入教学包。保留 UTF-8 和 LF 换行。升级资料时要同时复核样页、链接、用户可修改字段、输入摘要以及[自动测试](test_handbook.py)。

在配置了 Playwright 的环境中，令 `CHROME` 指向 Google Chrome，完整解压自己刚生成的包。用下列命令可选做[离线界面测试](check.cjs)。测试在解压文件夹的上一级生成独立截图目录，检查 16 个窗口尺寸、40 个入口和 10 份图种说明。请勿对来历不明的文件执行测试。

```powershell
node .\reference\handbook\check.cjs .\矿山制图助手
```
