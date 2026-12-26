---
name: scientific-data-graphics
description: 将科研表格或 SQLite 查询变为可复算的分布图、散点图或有序趋势图，同时交付图注、图元数据、矢量文件和检查记录。
---

# 从观测记录到可复核科研图

## 先确定要交什么

读取 /input/case.json、task.md、附件原件和环境清单。按实际 output_contract 写下必填键、类型、路径和评价所需的证据。以下为工作命令，替换示例文件名和字段。先交付能核实的核心产物，再做增强检查。仅运行与工单有关的分支。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

## 先选读者需要做的比较

对照数据字典和实际表核实分组、单位、缺失码及重复含义。横轴时间有序才考虑连续趋势。分类分布用同一组序、原始点、中位数及四分位距。数值关系用散点图，避免用分类柱图替代。分指标量纲不同应各自标轴。有数据库时先用 source.py --catalog 查看字段，快照与数据库先核对再择一。

    python "$S/study.py" plan.json run

Python、pandas、NumPy、SciPy、Matplotlib、Pillow 和覆盖全部字符的字体。多指标分布设置 plot_distributions=true，填写 units、labels、order 和实际栏宽 width_mm。对照 membership.csv、summary.csv 和 coordinates.csv 核对每个点的值、样本量与缺失，捕捉图中未表达的筛选。横线是四分位距，不能写成置信区间。

散点、时间、误差区间和分面图用 python "$S/plot.py" plan.json run。相关矩阵用 explore.py 和 matrix_plot=true。核实轴变换、分组颜色之外的区分、图例、单位和统计口径。打开 SVG、PDF 及实际尺寸 PNG，检查裁切、灰度、字体和长标签。提交源数据映射、脚本及图注，明确每个分面回答的问题，说明空值和离群点处理。

最小计划使用有表头的 CSV，按字典替换列名。多指标参数详见 REFERENCE.md 第一节。

    {"file":"data.csv","numeric":["m","v"],"group":"arm","units":{"m":"mg","v":"mL"},"plot_distributions":true}

## 写入工单要求的交付目录

按工单的路径、语言和精度把实际文件放入 /app/output，用核实过的结果填写 draft.json。先记录关键数字或图件的来源和推导，再写结论、边界及未完成项。没有依据时说明缺口，不把示例值写进结果。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

仅在检查通过后写 result.json，自动带上 case_id 及已存在的固定 path。两条命令都可加 --artifacts files.json 对照工作文件或 --bindings map.json 绑定实际 JSON 值。最后直接打开交付件与原始要求逐项复核。脚本只识别部分约束。缺工具或输入时保留已验证的产物，说明影响及下一步。详见 [REFERENCE.md](REFERENCE.md)。
