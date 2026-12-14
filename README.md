# PCB 改版贴片差异检查

同一块 PCB 改版后，按位号比较应复核的物料、封装和贴片坐标变化。输入为嘉立创 EDA 专业版两版工程或两组导出文件。

#嘉立创EDA AI生态热身赛

[查看旧版 CLI 功能演示（MP4）](https://github.com/Huangtangtangtangtang/pcb-assembly-diff/releases/tag/v0.1.0)

## 快速运行

需要 Python 3.10 或以上，无需安装第三方 Python 包。在此目录打开 PowerShell。

### 可视化工作台

```powershell
python -X utf8 review_web.py
```

浏览器打开后点「运行内置示例」，预期显示 **2 个变更器件、5 条差异、1 个新增待复核位号**。点 R1 可在坐标图里核对改版前后的板面、位置和角度。R2 保留在新版 BOM 中，坐标缺失，显示在新增待复核区。

差异明细支持位号搜索和按类型筛选。每项差异可标记为「待确认」「已确认」「允许变更」，并填写复核备注。「下载 JSON」保存报告、输入哈希、容差、EDA 版本、生成时间和逐项复核状态。「导出审计报告」生成可打印的 HTML 文件。

「同版自检」会读取同一输入两次，预期显示零差异，用于验证导出和比较流程没有凭空制造变更。工程方式下会通过嘉立创 EDA CLI 两次读取同一工程。

正式复核时，选择两版 BOM 和贴片坐标 CSV，或者切换到「嘉立创 EDA 工程」并粘贴两份完整工程副本的 `.eprj3` 路径。如果 CLI 未加入 PATH，可用：

```powershell
python -X utf8 review_web.py --cli "D:/lceda-pro/lceda-pro.exe"
```

工作台仅监听本机回环地址，关闭服务终端即可停止。坐标图按两个版本的共同原点显示贴片中心，底面使用导出坐标。图中展示坐标点，板框、焊盘和走线需在嘉立创 EDA 中核对。

### 三个命令行验收案例

```powershell
python -X utf8 examples/check_examples.py
```

这会用合成样例验证三种情况。最后应显示三行通过。

| 案例 | 输入变化 | 预期结果 |
| --- | --- | --- |
| 1 | R1 从 359.5° 变为 0°，圆周差为 0.5° | 容差内，退出码 0 |
| 2 | R1 换料，向 X 方向移动 0.2 mm，从顶面移到底面并旋转 | R1 的料号、X、板面和角度共四条差异，退出码 1 |
| 3 | R2 在新 BOM 中保留，但从新坐标表移除 | 一条记录移除，R2 列为新版新增待复核项，退出码 1 |

工作台回归测试：

```powershell
python -X utf8 examples/check_web.py
```

这会验证内置示例、同版零差异和 CSV 上传，最后显示三行通过。

## 比较实际工程

准备同一块板的两个完整工程目录副本，保留各自的 `.eprj3` 及配套文件。嘉立创 EDA 打开工程时可能更新工程元数据，所以请对副本运行。关闭 EDA 中已经打开的这两个副本，保持 EDA 专业版客户端可用。

```powershell
lceda-pro doctor
python -X utf8 assembly_diff.py projects "D:/pcb/rev-a/board.eprj3" "D:/pcb/rev-b/board.eprj3"
```

命令通过嘉立创 EDA CLI 打开两版 PCB，调用生产资料 API 获取 BOM 和坐标，再按位号比较。实测 EDA 版本为 4.1.126。一个工程中有多块 PCB 时，用 `--old-board` 和 `--new-board` 指定对应 PCB 名称或 UUID。CLI 不在 PATH 时添加 `--cli` 和可执行文件路径。

已有导出文件时可直接比较，两版请使用一致的模板、位号、坐标原点和坐标基准。带单位的 mm、mil 坐标会统一转为毫米，无单位数值按毫米解读。

```powershell
python -X utf8 assembly_diff.py files --old-bom rev-a-bom.csv --old-pnp rev-a-pnp.csv --new-bom rev-b-bom.csv --new-pnp rev-b-pnp.csv
```

默认逐轴位置容差为 0.05 mm，角度容差为 1°，可用 `--xy-tolerance`、`--angle-tolerance` 修改。加 `--json` 可输出结构化报告。退出码 0 表示没有检测到改版差异或新增待复核项，1 表示有差异或新增待复核项，2 表示输入或 CLI 调用出错。

### 实际工程验证

使用 [EasyEDA 官方徽章示例](https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai/tree/84560a02a06ae3804fc7fb548f816f890463e947/board/rev3-4layer) 作为输入。复制整个 `rev3-4layer` 目录，在副本 PCB 中将 C1 旋转 90°，保存并关闭。对原始样例和副本执行上面的 `projects` 命令。本次实测输出如下。

```text
BOM 295 → 295，坐标 295 → 295
差异 1 条
C1 [坐标] 角度 (°) 270.0 → 0.0
```

两次读取同版工程时为零差异。官方徽章用于实测，参赛工具源码包仅提供自写的对比工具和合成案例。

## 目标验收表

| 目标 | 验证 |
| --- | --- |
| 从嘉立创 EDA 工程获取生产资料 | 使用 `projects` 在本地对两份工程副本调用官方 CLI |
| 按位号拆分合并 BOM 行，核对料号、封装和贴片参数 | 样例 1、2 |
| 找出改版新增的 BOM 与坐标不一致 | 样例 3 |
| 错误输入有明确提示，结果可供复核 | `files` 支持退出状态、逐位号报告和 JSON |
| 在工作台逐项核对并形成审计记录 | 运行内置示例，核对 R1 四项变更、R2 一条坐标记录移除，下载 JSON 和 HTML 审计报告 |
| 同版输入不应产生虚假变更 | 使用工作台「同版自检」，预期零差异 |

## 使用边界

位号是两版器件的对应键。位号重编号会显示为移除和新增。对比读取使用相同模板的非空 CSV，支持 UTF-8、带 BOM 的 UTF-16 和 GB18030，以及制表符、逗号和分号分隔。表格需要保留位号、料号及坐标字段。

“仅在 BOM”或“仅在坐标”都属于待复核项。DNP、通孔、定位点和板厂装配规则仍以实际生产资料为准。此工具只用于检查改版差异，DRC、极性与可制造性需另行确认。

## 参赛演示提纲

1. 说明使用场景。PCB 改版后，工程师需要核对贴片料号、位置、板面和角度。
2. 在工作台选择「嘉立创 EDA 工程」，输入两个实际徽章工程副本的路径并点击「开始比较」。选中 C1，核对两版各 295 个 BOM 和坐标位号，以及 C1 从 270° 变为 0°。
3. 点击「运行内置示例」，查看 R2 缺坐标如何进入新增待复核。填写复核状态和备注，导出 HTML 审计报告。
4. 展示同版自检、命令行验收表、复现命令及使用边界。发布演示视频时，在简介中原样填写本页顶部的参赛话题。

[赛事官网](https://oshwhub.com/activities/ai-hardware-tool-ecosystem) · [嘉立创 EDA CLI 官方文档](https://prodocs.lceda.cn/cn/api/guide/cli.html)

## 许可证

本项目使用 MIT License，详见 [LICENSE](LICENSE)。
