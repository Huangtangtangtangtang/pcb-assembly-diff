# PCB 改版贴片差异检查

同一块 PCB 改版后，按位号比较应复核的物料、封装和贴片坐标变化。输入为嘉立创 EDA 专业版两版工程或两组导出文件。

#嘉立创EDA AI生态热身赛

[下载 51 秒功能演示（MP4）](https://github.com/Huangtangtangtangtang/pcb-assembly-diff/releases/tag/v0.1.0)

## 快速运行

需要 Python 3.10 或以上，无需安装第三方 Python 包。在此目录打开 PowerShell。

```powershell
python -X utf8 examples/check_examples.py
```

这会用合成样例验证三种情况。最后应显示三行通过。

| 案例 | 输入变化 | 预期结果 |
| --- | --- | --- |
| 1 | R1 从 359.5° 变为 0°，圆周差为 0.5° | 容差内，退出码 0 |
| 2 | R1 换料，向 X 方向移动 0.2 mm，从顶面移到底面并旋转 | R1 的料号、X、板面和角度共四条差异，退出码 1 |
| 3 | R2 在新 BOM 中保留，但从新坐标表移除 | 一条记录移除，R2 列为新版新增待复核项，退出码 1 |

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

## 使用边界

位号是两版器件的对应键。位号重编号会显示为移除和新增。对比读取使用相同模板的非空 CSV，支持 UTF-8、带 BOM 的 UTF-16 和 GB18030，以及制表符、逗号和分号分隔。表格需要保留位号、料号及坐标字段。

“仅在 BOM”或“仅在坐标”都属于待复核项。DNP、通孔、定位点和板厂装配规则仍以实际生产资料为准。此工具只用于检查改版差异，DRC、极性与可制造性需另行确认。

## 参赛演示提纲

1. 说明使用场景。两版交付资料都能正常导出，但改版后需要逐项复核哪些器件的位置、板面或料号变了。
2. 录屏展示两个实际工程副本及 `projects` 的运行结果，打开 EDA 核对输出中列出的位号。
3. 跑三个样例并展示预期结果，说明缺失坐标怎么报告以及 DNP 为什么需要人工复核。
4. 用上面的验收表说明功能和限制。赛事演示视频发布时，简介填写本页顶部的参赛话题。

[赛事官网](https://oshwhub.com/activities/ai-hardware-tool-ecosystem) · [嘉立创 EDA CLI 官方文档](https://prodocs.lceda.cn/cn/api/guide/cli.html)
