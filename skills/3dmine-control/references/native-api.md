# 历史插件接口与本机验证范围

2.4 的常规入口见[原生控制](native-control.md)。新入口使用 H 工程文件和核验过的程序，不依赖下列历史 DLL、旧 Python 接口或旧开发环境。下面保留的是历史接口特征，不能据此断言本机存在可加载的接口。

## 文件与证据

便携包的 local-profile.json 仅供核对随包解释器和已知 H 版程序。旧实验档案须在本机以 --profile 显式指定，历史桥接工作区与本次任务目录分开。不要根据旧记录判断当前窗口或插件已加载。

历史项目的重要文件：

- `work/model-api-v1/README.md`：构建/使用说明。
- `work/model-api-v1/increment_acceptance_20261107.json`：总验收。
- `work/model-api-v1/roundtrip_acceptance.json`：几何读回与旧格式问题。
- `work/model-api-v1/native/model_native.h`、`.cpp`、`native_pins.h`：C ABI、线程/版本检查与函数指纹。
- `work/model-api-v1/build_menu.py`：VC10 构建入口。
- `work/plan2-native-plugin/build-live/ModelApiMenuV1.dll`：读取插件副本。
- `work/plan2-native-plugin/build-live/ModelPolyfaceImportV1.dll`：固定夹具实验插件副本。

使用原生插件前运行随附只读检查，核对文件及历史证据。它不验证当前窗口、活动工程、插件状态或线程。旧项目缺失或版本变更时，不能沿用验收结论；文件生成仍可独立完成。

## 图层快照

任务需要时通过普通“工具 → 加载应用程序”加载匹配读取插件，点击 `Model API → Read layer snapshot`。每次新建 `results/layers-*.json`，文件名含时间戳、PID 和序号。序号按 DLL 加载生命周期计数，不是全局编号。

核对 `schema=3dmine-model-layers/1`、`synthetic_host=false`、`status=0`、`native_exception=0x00000000` 及注册/回调线程相等。`model_modified=false` 是该只读命令的声明，不能证明整个工程未被其他操作改变。

数量包含图层表已删除槽位，最多 128 行，超过时 `truncated=true`。flags：erased=1、hidden=2、frozen=4、off=8、locked=16。实测 object_id 均为零，不可作唯一键；HOOPS key 为运行时值，以字符串保存 64 位精度，不承诺跨会话稳定。没有图层名称或实体坐标查询承诺。

底层为 `ModelApiReadLayers(DWORD expected_ui_thread, ModelLayerSnapshot*)`，结构大小 3096 字节，128 个 24 字节行。仅在已验证宿主 UI 线程内借用指针并复制标量，不把 C++ 对象/数据库指针跨进程或线程传递。独立 Python 进程加载 DLL 不能获得真实宿主数据库。

## 固定几何导入实验

精确签名为 `static void AppClient::OpenFile(const CString&, AcDatabase*)`，已用真实 MineApi 转发验证 VC10 x64 CString 调用约定。实机仅测试非空借用活动数据库、固定 DXF 和独立空白图；已有工程替换/合并语义和 null 数据库语义未证明。

`ModelPolyfaceImportV1.dll` 绑定固定 `api_geometry_polyface.dxf`，逐字节校验内容，调用期间持有只读共享句柄，操作前提示确认空白测试图。一层不代表没有工程对象。抑制重复仅覆盖模块实例和当前 PID 记录，不是跨会话/跨模型幂等；没有自动回滚。普通工作不加载此写入入口，复现实验需在用户任务授权范围内确认独立空白图。

`status=0`/`call_returned=true` 只证明返回。原始结果保留 `import_verified=false`，几何验收在独立报告；不改写日志制造成功。样例几何由正常界面导出 DXF 后独立解析验收。

旧 `ModelFixtureImportV1.dll`/`fixture_import.cpp` 使用 3DFACE，仅保留为历史实验，不作为推荐入口。

## 继续开发

任务确需扩展接口时再进入源码，先判断正常界面/文件流程是否已可满足目标。DLL 绑定原工作区绝对路径和函数指纹，移动文件不等于迁移；新路径/核心版本需重新构建并独立验收。

没有通用外部服务、原生实体几何查询、对象增删改或矿体/钻孔/块体接口。`ModelApiPointAdd` 只做坐标算术，不创建数据库实体。静态证据发现迭代器实际分配 40 字节，完整布局/所有权未确证，不使用旧的 32 字节假设构造或遍历。

旧 Python 绑定有三个与当前核心库不匹配的导入，不重新加载，也不只改符号名冒充 ABI 兼容。保持原安装组件、启动清单、许可和安全设置。历史旧探针源码、DLL 和 SEH core 仍有证据价值，不覆盖为新实现。
