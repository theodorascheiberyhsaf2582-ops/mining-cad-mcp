# 视频与工程依据怎样查

## 版本对照

- [阿德采矿的投稿](https://space.bilibili.com/700062602/upload/video)适合按实际问题查找。所选 80 条的片名、课号和链接见[主册索引](courses.md)。按「地形 → 开采境界 → 地质与块体 → 计划」串联时，先看 V06、V07、V13、V18、V30、V36、V41、V42、V55。单项的版本差异另查实际菜单。
- [补充课程 47 讲](https://www.bilibili.com/video/BV15B4y1u7GX/)按基础、钻孔、DTM、实体、块体、露天、地下分组，见[补充目录](supplement.md)。这是较早版本的演示。优先按操作名称、数据对象和结果定位。时间码是抽看位置，不表示已通看每一秒。
- [3DMine 官方云课堂](https://www.3dmine-cn.com/index.php?a=lists&c=index&catid=26&m=content)可交叉查找基础操作、地质建模和采矿设计。适合本机菜单与旧课不一致时对照。实际可用性仍取决于本机程序和模块。
- [3DMine Plus 教程](https://www.bilibili.com/video/BV1Pv41167Up/)和[较早版本演示](https://www.bilibili.com/video/BV1f741157tg/)可用于相同名称、不同窗口的对照。[2016 版另一选集](https://www.bilibili.com/video/BV1HP411c7Y6/)与补充课多有重合，未作为新增 47 项计算。
- 本机标准界面名称用 scripts/find_menu.py 查。命令实际范围查当前版本帮助，复核时保留文件、图层、单位、原生提示及独立结果。不要把找到入口或打开文件等同于完成原命令。

## 项目设计前另查的资料

以下为中国金属非金属矿山项目的查证入口。使用时复核项目类型、阶段、地域、实施日期、标准状态及当地要求。煤矿、尾矿库及其他专项应核准各自的适用依据。

| 事项 | 核对资料和用途 |
|---|---|
| 矿业权与项目范围 | 查[《中华人民共和国矿产资源法》](https://www.mee.gov.cn/ywgz/fgbz/fl/202511/t20251107_1132286.shtml)，结合项目合同、许可证、批复和有效期判断开采范围及适用的审批环节。不得把历史报告中的旧证范围直接当现行许可。 |
| 资源与储量 | 查[GB/T 17766—2020](https://std.samr.gov.cn/gb/search/gbDetailed?id=A24AF19F40E25C2EE05397BE0A0A5E0D)与适用矿种规范、评审和备案资料。原报告类别、设计纳入类别、块模型交量、可采量要分列，程序不自动变更资源级别。 |
| 工程安全 | 查[GB 16423—2020](https://std.samr.gov.cn/gb/search/gbDetailed?id=B187EEDE6C2916D1E05397BE0A0A3342)。坡体稳定、开拓运输、地压、通风、防排水、安全出口和应急等须分别结合现场条件及专项论证复核。 |
| 安全设施设计 | 先看[国家矿山安全监察局公告](https://www.chinamine-safety.gov.cn/zfxxgk/fdzdgknr/tzgg/202404/t20240403_483574.shtml)。金属非金属项目分别查[地下 KA/T 20.1—2024](https://www.chinamine-safety.gov.cn/zfxxgk/fdzdgknr/tzgg/202404/W020240403633033260633.pdf)和[露天 KA/T 20.2—2024](https://www.chinamine-safety.gov.cn/zfxxgk/fdzdgknr/tzgg/202404/W020240403633033308999.pdf)。本工具的方案报告不含全部专题论证、法定附图或签章。 |

本地提取结果和图件含项目原文及坐标信息。公开教学包只使用另编数据。引用真实项目结论时在相应章节给出资料名、版本、页表、字段和审核状态，并同步维护问题清单。
