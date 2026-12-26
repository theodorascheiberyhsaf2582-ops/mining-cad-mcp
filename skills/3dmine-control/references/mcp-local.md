# 用 mine3d 连接 Codex

MCP 是本地调用入口。练习窗口、对话与本机工具调用同一套校验脚本。选择能满足任务的入口即可。同一提交只记一次，写入后先查现有记录，再决定是否需要重试。

## 连接和自检

1. 在 Windows x64 发行包根目录双击 **检查MCP.cmd**。它会从随包 Python 启动隔离子进程，核对初始化、工具列表、P12 检索和 ping。无需先启动 3DMine。
2. 使用已有 Codex CLI 的电脑，双击 **安装到Codex.cmd**。确认已安装的是这一版，再双击 **连接Codex-MCP.cmd**。命令只登记安装目录中的服务。它会保留其他连接与已存在的不同配置。
3. 新会话先试「用 mine3d 查 P12，不要开始练习」。需要做题时再说「开始这道题，只显示题目和材料」。若工具在当前会话未加载，使用已安装技能的 CLI 完成同一任务。
4. 检查注册用 `codex mcp get mine3d`。只移除本连接用 `codex mcp remove mine3d`，不会删除技能或作业。切换到不含 MCP 的旧版前先移除此连接。换机请在新电脑重新登记，别复制旧机器的绝对路径。

在本机的 PowerShell 里也可以从技能目录执行以下命令。若设置了 CODEX_HOME，使用其下的 skills 目录。检查命令不修改配置，register 命令将连接写进 Codex。

~~~powershell
$home23 = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { "$HOME\.codex" }
$s = Join-Path $home23 'skills\3dmine-control'
& "$s\runtime\python.exe" -I -B -X utf8 "$s\scripts\mcp_setup.py" check
& "$s\runtime\python.exe" -I -B -X utf8 "$s\scripts\mcp_setup.py" register
~~~

若资源管理器中找不到 Codex CLI，可在能运行 codex 的终端执行上面两条命令。其他支持本机 stdio 的客户端也可直接指定上述解释器，参数依次为 -I、-B、-X、utf8 和 scripts\mine_mcp.py 的绝对路径。无须监听端口、网络转发或密钥。

## 九个工具

| 调用 | 适用范围 |
|---|---|
| mine_menu | 在已安装的 H 版菜单中按关键词查命令。只读，不执行菜单。 |
| practice_search | 按关键词、编号或类别检索。file_only 为真时仅列支持交文件的题。 |
| practice_start | 指定 code 开始或继续。返回 round_id、材料和提交目录。明确要求重做才设 redo。 |
| practice_submit | 同一 code 和 round_id，answers 按题目次序，submission 相对于该轮「提交」目录。可交其中之一或同时交。四张表直接在提交目录时传一个点号。 |
| practice_progress | 看最新一轮的进度与待复核项。未交到本轮提交目录的旧文件，不会通过 MCP 到任意路径取证。 |
| practice_d01 | 先开始 D01，再带其 round_id 从已校验的青岚教学材料生成方案。 |
| report_preflight | 只读预检报告、角色和映射，返回文本项数、主题线索及提示，不返回报告正文。 |
| project_build | 在项目工作区下新建单层目录。状态 blocked 时先查补表，partial 查未完成项。study 仍是复核稿。 |
| project_check | 复查已登记的项目。可提供包外 H 文件及包外留存的基线摘要。 |

## 文件范围与交接

- 默认项目根为用户目录下的 Documents\3DMine项目。把选用资料放进该目录的「资料」子目录，例如 资料/勘探报告.docx。预检传 report，另有设计任务书传 basis 数组。生成时再传 project，例如 第一轮。只列明确选用的资料。MCP 可使用的源文件类型和总字节数有限制，其他受支持的本机文件可用报告窗口操作。
- 地质附表、仅索引附件、经核对的列映射及各专业条件按[报告工作台](project-workbench.md)选择。H 版回导文件放在根目录下单独的「回导」子目录，例如 回导/原块.txt。核对时传 project 和 h_export，默认精确匹配。只有明确核实导出品位为四位小数时传 grade_decimals 为 4。
- 默认练习根为 Documents\3DMine练习。服务可用 --workspace 和 --practice-root 分别指定本机专用目录，必须使用彼此独立的绝对路径。不要设置成磁盘根、个人资料根、源码目录或装有无关文件的位置。
- 不通过此接口控制 H 版窗口。导入、保存、重开和回导各自记录实机证据。工具只经本机管道与发起调用的客户端交换消息。客户端会收到题号、文件名、工作路径、核查数量和状态等结果，按项目保密要求选用。勿将私有原件、成绩和回导放进 Git 仓库。

[Codex 官方 MCP 指南](https://developers.openai.com/codex/mcp/) · [MCP 连接生命周期](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle) · [工具调用规范](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)
