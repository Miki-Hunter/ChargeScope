# ChargeScope

[![License](https://img.shields.io/badge/license-MIT-2ea44f)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%20x64-0078d4)](#下载与安装)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab)](#从源码运行)

**ChargeScope 是面向充电通信日志的中文离线回放、诊断与报表工具。** 它读取 BLF、ASC、CSV、candump LOG 和 TRC 文件，按时间回放帧流，重组多包，区分新旧标准流程，并把结果导出为易读的 CSV、Excel 或可在其他 CAN 工具中打开的原始日志。

项目由 [Miki-Hunter](https://github.com/Miki-Hunter) 开发和维护，采用 [MIT License](LICENSE)。程序完全离线运行，不连接 CAN 硬件、不主动应答、不发送任何报文。

<p align="center">
  <img src="docs/images/new-standard.png" alt="GB/T 27930.2—2024 新标准界面" width="49%">
  <img src="docs/images/legacy-standard.png" alt="GB/T 27930—2015 附录 M 旧标准界面" width="49%">
</p>

左图为蓝色标识的 **GB/T 27930.2—2024** 新标准流程；右图为棕橙色标识的 **GB/T 27930—2015 · 附录 M** 旧版流程。两种流程的阶段、状态字段、曲线分段和测量上下文分别处理。

## 主要能力

- **双标准识别**：同一个文件可同时包含新标准与附录 M 旧标准报文。协议切换时醒目标识当前标准，并显示各自的流程阶段。
- **流程相关状态**：新标准显示 K1、K2、K5、K6、电子锁；旧标准只显示车辆允许充电、充电机允许充电，不混入新标准字段。
- **多包重组**：按通道、方向和传输连接重组长消息及附录 M 多包，保留头帧、分片和来源记录号。
- **六条混合默认曲线**：新标准电压、电流、SOC 在前，旧标准电压、电流、SOC 在后。
- **空档不补线**：每条曲线按自身采样节奏分段。某标准在一段时间没有新报文时，折线中断，游标值显示“—”。
- **可追溯的中文报表**：报文分组、事件、字段含义、物理值、单位、枚举、原码和位位置均可核对。
- **其他报文默认隔离**：不在 MIX V2 数据库内的帧不参与默认解析、曲线和导出，可通过“其他报文”开关恢复。
- **快速离线处理**：运行时使用内置 MIX V2 解析器；常规日志优先写入速度，超大报表自动切换到常量内存模式。

## 两种标准的界面

| 项目 | 新标准 | 旧版附录 M 流程 |
| --- | --- | --- |
| 醒目标识 | 蓝色 **GB/T 27930.2—2024** | 棕橙色 **GB/T 27930—2015 · 附录 M** |
| 流程阶段 | 版本协商、功能协商、参数配置、鉴权、预约、回路检测、供电、预充、能量传输、中止、结束 | 握手、辨识、参数配置、充电准备、充电、中止、结束 |
| 状态区 | K1、K2、K5、K6、电子锁 | 车辆允许充电、充电机允许充电 |
| 状态来源 | 对应接触器、电子锁状态报文 | BSM 车辆允许、CCS 充电机输出控制状态 |
| 未观测时 | 显示“未知 / —” | 显示“未知 / —” |

状态只由实际报文更新。流程图未收到相应报文时不会猜测闭合、锁止或允许状态。旧标准的“禁止/暂停”来自字段原值，不等同于标准符合性结论。

## 下载与安装

### 正式发布包

从 [ChargeScope 最新正式版](https://github.com/Miki-Hunter/ChargeScope/releases/latest) 下载：

压缩包文件名包含本次构建版本，并附带同名 `.sha256` 校验文件。解压后直接运行 `ChargeScope.exe`。发布包包含程序、README、MIT 许可证、使用说明、MIX V2 数据库、演示日志和 `SHA256SUMS.txt`。运行 EXE 不需要安装 Python。

## 快速开始

1. 启动 `ChargeScope.exe`。无参数启动时显示确定性模拟示例，不读取真实车辆数据。
2. 点击“打开日志”或把本地日志拖入窗口。支持 BLF、ASC、原始 CSV、candump LOG；TRC 只读。
3. 点击阶段、时间轴或曲线定位记录；用“下一开始”“下一中止”在多轮流程间跳转。
4. 观察设备卡片左上方的当前标准徽标。新旧标准交替时，阶段栏和状态区会一起切换。
5. 点击“导出”选择 CSV、Excel、原始帧或原样 MIX V2 数据库。

随仓库和发布包提供的 `演示流程.blf` 可用于复测。完整操作、快捷键和字段说明见[使用说明](docs/使用说明.md)。

## 导入规则

### 仅使用 MIX V2

解码、导出数据库和单文件构建只使用 `27930_2024_MIX_V2.dbc`。其 SHA-256 固定为：

```text
6180C91F8E2476A6A32AF765EC2679805DD90E63ED31E37A7CEC787DFE2A4F46
```

程序不再读取 PDF 或第二份 DBC。运行时使用无第三方解析依赖的内置快速解析器，启动时不构造第三方数据库模型。

### “其他报文”开关

默认关闭“其他报文”。以下帧在进入回放、曲线、筛选、报告或导出之前即被排除：

- MIX V2 数据库未定义的 CAN ID；
- 标准帧、远程帧和错误帧；
- 不符合数据库扩展帧定义的记录。

搜索栏右侧的“其他报文”开关会重新解析当前文件。勾选后保留这些原始帧，回放、当前筛选原始帧和报告均同步包含。命令行导出可使用：

```powershell
.\.venv\Scripts\python.exe -X utf8 export_reports.py .\演示流程.blf .\output\复测 --include-other
```

## 曲线规则

- 只含新标准时默认显示新标准电压、电流、SOC。
- 只含附录 M 时默认显示旧标准电压、电流、SOC。
- 同一文件或通道同时存在两种标准时默认显示六条，顺序固定为：

```text
PGI76_OutputVoltage             输出电压 · V2
SPN3081_CCS_MeasuredVoltage     充电机输出电压 · 附录 M
PGI76_ChargeCurrent             充电电流 · V2
SPN3082_CCS_MeasuredCurrent     充电机输出电流 · 附录 M
PGI74_SOC                       荷电状态 · V2
SPN3078_SOC                     电池荷电状态 · 附录 M
```

- 每条曲线独立量程，共用相对时间轴。
- 曲线根据自身采样间隔识别空档；空档两侧分段绘制，不连接跨越旧标准独占区间的直线。
- 游标进入某标准的空档后，该标准左侧值显示“—”。
- 最多选择 20 条曲线。自定义选择按当前文件及通道保留。

当前 `演示流程.blf` 的 V2 电压、电流各形成三个连续区段，SOC 形成三个连续区段；附录 M 的三条曲线只在旧标准报文区间显示。

## 导出格式

| 导出项 | 内容与用途 |
| --- | --- |
| 报文简表 CSV | 每条回放记录一行，17 列。列顺序为记录号、时间、通道、阶段、事件、报文分组、中文名称、解析摘要、电压、电流、SOC、语义方向、形态、报文、PGI、CAN ID、数据 |
| 信号明细 CSV | 每个信号一行，18 列。物理值和单位分列，枚举说明、信号名、原码、位段和 SPN 可追溯 |
| 分表报告 Excel | “回放概览、报文回放、关键事件、信号明细”四张工作表，冻结窗格、筛选、阶段色标、事件色标和自适应行高 |
| 全部原始帧 | 导出 BLF、ASC、原始 CSV 或 candump LOG；“其他报文”关闭时仅导出数据库内帧 |
| 当前筛选原始帧 | 把所选整包还原为实际来源帧并去重，不补造应答 |
| 导出 DBC | 原样复制内嵌 MIX V2，保留原始字节、编码和 VERSION 行 |

### 导出样式示例

**Excel 分表报告 · 报文回放**

![Excel 报表导出样式](docs/images/export-excel.png)

上图为实际导出工作簿的打印预览截图，节选演示日志第 24～33 条记录。可以直接看到标题栏、说明栏、阶段色标、绿色“整包”事件、解析摘要换行和作者页脚样式。数值列、方向、报文等其余列保留在完整工作表中。

**报文简表 CSV · 表格软件查看**

![报文简表 CSV 导出样式](docs/images/export-csv.png)

上图为实际 UTF-8 CSV 在电子表格软件中打开后的阅读效果，节选记录 27～36。CSV 文件本身只保存逗号分隔文本；截图中的列宽、换行、表头底色和边框由查看软件为演示而设置，没有写回 CSV。Excel 工作簿则原生保存完整色标与版式。

CSV 使用带 BOM 的 UTF-8。CSV 不保存颜色或列宽；需要带版式的报表时使用 Excel。解析报告默认遵循当前筛选，记录号仍指向完整回放序列，因此筛选后的记录号可以不连续。解析报告不能作为原始日志重新导入。所有导出拒绝覆盖已有同名文件。

Excel 颜色含义：红色为中止，橙色为待核查，绿色为重组整包，浅蓝色为逻辑 ID 伴随原帧；阶段列另有固定浅色底。关键词、说明和报表归属写入工作簿属性。

## 从源码运行

要求 Windows x64 和 64 位 Python 3.10 或更高版本。数据库和新旧标准演示日志随仓库提供。

```powershell
git clone https://github.com/Miki-Hunter/ChargeScope.git
cd ChargeScope
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-dev.txt
& $py -m pip check
& $py ChargeScope\app.py
```

安装后也可双击 `start.cmd`。运行依赖在 `requirements.txt`，发布构建依赖在 `requirements-dev.txt`。

## 一键编译与 Release

双击 `一键编译.cmd` 时会弹出 Windows 版本输入框，并预填当前默认版本。直接确认可使用默认值；也可输入新的三段式版本号，带或不带 `V` 前缀均可。输入必须是 `MAJOR.MINOR.PATCH`，每段范围为 0 至 65535。

脚本也可在 PowerShell/CMD 中执行：

```cmd
一键编译.cmd --no-open
```

脚本会显示所选版本和仓库地址，并按以下顺序执行：

1. 检查 Windows x64、Python、依赖、图标与 MIX V2 指纹；
2. 生成 Windows 版本资源并构建单文件 EXE；
3. 检查归档中只有一份 MIX V2，确认没有 PDF 或日志；
4. 用隔离目录启动内置示例和临时 BLF；
5. 用本次已验证 EXE 替换 `dist`；
6. 生成带所选版本号的发布归档及外部 SHA-256。

输出：

```text
dist\ChargeScope.exe
release\ChargeScope-V<所选版本>-Windows-x64.zip
release\ChargeScope-V<所选版本>-Windows-x64.zip.sha256
```

源码默认版本定义在 `ChargeScope/__init__.py`。一键脚本读取该值作为弹窗预填值，将确认或转换后的 `VX.Y.Z` 传给构建过程。构建脚本通过运行时钩子把所选版本写入 EXE 界面和报告，并同步写入 Windows 文件属性、dist、release 归档名及包内文档。

自动化环境若需要跳过弹窗，可设置 `CHARGESCOPE_VERSION`。无论来自弹窗还是环境变量，版本都会经过相同格式校验。

## 项目结构

```text
ChargeScopeProject/
├─ ChargeScope/                 应用、解析引擎、界面、报表与版本定义
├─ docs/
│  ├─ 使用说明.md
│  ├─ 发布说明-V*.md            各版本发布说明
│  └─ images/                   标准界面与导出样式截图
├─ 27930_2024_MIX_V2.dbc        唯一数据库
├─ 演示流程.blf                 新旧标准验收日志
├─ export_reports.py            无界面报表导出
├─ samples.py                   确定性模拟日志生成
├─ build_onefile.py             EXE 与 Release 打包
├─ verify_windows.py            归档及隔离启动校验
├─ 一键编译.cmd                  一键构建与发布入口
└─ LICENSE                      MIT License
```

## 边界与说明

- 阶段、能量方向和流程起点根据已观测报文推断。日志截断、缺帧或筛选都会影响推断。
- “待核查”用于定位需要人工回看的记录，不能单独作为标准符合性结论。
- 转换格式时，目标格式可能丢失接口名、绝对时基、厂商对象或注释；请保留原始日志。
- 大文件、大量 BMV 信号或重复诊断帧会增加内存和渲染开销。Excel 单表仍受 1,048,576 行限制。
- MIT License 适用于本项目代码与文档；第三方 Python 包分别遵循其自身许可证。

## 归属

Copyright © 2026 [Miki-Hunter](https://github.com/Miki-Hunter)
