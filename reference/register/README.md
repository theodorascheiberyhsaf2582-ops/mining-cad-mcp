# 现状图清单

供金属非金属矿山图纸盘点使用。与工作台 r14 配套，可单独离线打开。保留两套独立记录，露天按 9 组、地下按 10 组，另查地下图上标注 6 类和通风图标注 5 项。资料分组和工作编号由本工具编排，组数与文件数没有固定换算关系。

**[下载单文件网页](offline.html)**　·　[核对依据](basis.json)　·　[虚构清单](example-form.json)　·　[虚构 AI 摘要](example-brief.json)

从 GitHub 打开网页文件后，选择 Download raw file 下载原始文件，保留 HTML 扩展名并用浏览器打开。页面脚本不需要网络，只有主动点击依据链接才会打开外部网页。使用 Chrome 打印时，可以关闭浏览器的页眉和页脚，避免把文件路径印在纸上。

## 先做一次试查

1. 点「打开清单」选择 example-form.json。示例为虚构的地下基建清单，请勿与实际工程合用。
2. 点「缺图或不全」逐组查看。U02 登记为缺开拓系统图。U06 压风和排水已收，供水图缺失。U06 整组仍为资料不全。点 U04 核对全矿风网范围及每项标注。风量登记有缺项，构筑物及隔离区域尚未核实。
3. 按实际证据登记版本、日期、范围、现场、历次更新及相应纸图签认情况。先清点图件，最后核对跨图标注。变更图件版本、日期或收图记录会撤回相关复核。切换地下阶段后需重新核对更新记录。未勾选仅表示待核。
4. 「打印」包含当前清单的凭据，忽略筛选。完整 JSON 保留两套记录和隐藏的井巷专项，可用来恢复。页面不自动保存。关页或换项目之前，确认下载成功。
5. 「给 AI 看缺项」预览当前一套记录的摘要，手填图号、日期和索引均不进入摘要。盘点状态仍可能敏感，分享前请审阅。不会自动发送，与系统报送也无关联。

## 其他 AI 如何使用

- 无项目记录时读取 [basis.json](basis.json)。按 groups 的 open、underground、marking、vent 查组号和提示，再按 refs 追溯 sources 内的条款及链接。contexts 给出阶段的更新提示，cadenceMonths 为空时不要猜周期。标准全文和图表由相应来源提供。
- 收到 mining-drawing-register-brief/1 摘要后，先读 reportedMissing。只有明确登记为缺图的分组或分项进入此表。分项缺图明细和整组统计不能相加。items 中的 status 区分未盘点、缺图、资料不全和收齐。components 是组内收图状态，不能推断分项图号或签字。
- logged 仅说明记录状态。entered 表示填写过，checked 表示人工勾选，unverified 表示待核，dateToCheck 提醒核实日期。toVerify 供下一步查证，不可作为缺图统计。reviewRecordComplete 只表示本项复核记录填写完整，不能据此确认原始材料有效。另查 ventilation、filing 及 outstanding。
- 建议回复时按明确缺图、资料不全、待查证据、核查依据分段。不要代签、改写原始记录或作合规与事故隐患判定。样式调整另用[工作台制图目录](../ai/README.md)。这里的 U04 是现状图组号，UG-04 是工作台局部风网样图，后者无法证明全矿系统范围。

## 依据和边界

本工具只整理核图相关的事项，不完整复现标准。查阅时请复核现行文本、矿种、阶段、所在地要求及现场变化。组号、汇总规则、额外的记录栏和提示语均为辅助盘点设计。

- [GB 16423-2020 第 4.1.9、4.1.10 条](https://www.chinamine-safety.gov.cn/zfxxgk/fdzdgknr/zcfg/hybz_01/fmks/202012/P020201223408397922917.pdf#page=7)作为图件分组和地下标注的依据。按变化及时修订。通风图对照[第 6.6.2.1 条](https://www.chinamine-safety.gov.cn/zfxxgk/fdzdgknr/zcfg/hybz_01/fmks/202012/P020201223408397922917.pdf#page=49)及 [KA 30-2026 第 7.4 条](https://hbba.sacinfo.org.cn/portal/download/11be8635d6cd3d4eef24220d7863c468d5a0263f95dd8c5ff7bf2b20a7bc2bf6#page=17)。
- [KA 30-2026 第 1 章](https://hbba.sacinfo.org.cn/portal/download/11be8635d6cd3d4eef24220d7863c468d5a0263f95dd8c5ff7bf2b20a7bc2bf6#page=5)还涉及露天矿地下井巷工程作业。选择有井巷作业时另列 S01，供复核通风专项的适用要求。全矿范围、纸图签字及周期另核，不给露天九组强加地下周期。
- 地下按[矿安〔2022〕4 号第十四项](https://www.chinamine-safety.gov.cn/zfxxgk/fdzdgknr/tzgg/202202/t20220216_408015.shtml)查纸质图件和签字，结合[矿安〔2022〕88 号第一部分第四项](https://www.chinamine-safety.gov.cn/zfxxgk/fdzdgknr/tzgg/202207/t20220721_418764.shtml)和[官方解读](https://www.chinamine-safety.gov.cn/zfxxgk/fdzdgknr/tzgg/202301/P020230113737641801078.pdf#page=5)保留完整目录。基建至少每月、生产至少每三个月更新一次。还要关注实际变化，不以一次日期推断历次按期更新。
- [矿安〔2026〕77 号第八项](https://www.chinamine-safety.gov.cn/zfxxgk/fdzdgknr/tzgg/202606/t20260623_608824.shtml)还涉及系统填报。需按适用规定另行办理。

## 在本机核对或调整

使用 Node.js 20 以上版本，在此目录运行。无需额外包。第一行运行测试，第二行生成独立 HTML，第三行使用虚构记录演示摘要。最后一行提供空白结构。

~~~text
node --test register.test.cjs
node build.cjs check.html
node example.cjs --form | node inspect.cjs --brief
node inspect.cjs --blank
~~~

命令行读取标准输入的 UTF-8 完整清单，最大 64 KiB，输出 JSON。Windows PowerShell 5.1 管道可能转码，含中文内容时可在命令提示符中运行上面的命令，或直接使用网页读写。在命令提示符中可用以下方式处理本机记录。

~~~text
node inspect.cjs --brief < form.json > brief.json
~~~

网页和命令行共用 model.cjs。字段不全、意外字段、错误的版本或日期会被拒绝。历史版本请保留配套阅读器。对依据或结构做实质调整时更新 basis.json 的 revision 和引用，编写迁移测试。修改后重新生成网页、虚构样例再跑测试。已有文件不会被构建器覆盖。不要向仓库提交项目图纸、真实清单、用户凭据或现场摘要。
