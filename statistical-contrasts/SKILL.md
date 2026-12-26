---
name: statistical-contrasts
description: 对有组别和真实观测单位的科研数据做描述统计、独立组或配对比较、效应与置信区间解释，并审计分析人群。
---

# 可追溯的统计比较与结果解读

## 先确定要交什么

读取 /input/case.json、task.md、附件原件和环境清单。按实际 output_contract 写下必填键、类型、路径和评价所需的证据。以下为工作命令，替换示例文件名和字段。先交付能核实的核心产物，再做增强检查。仅运行与工单有关的分支。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

## 先定研究问题与分析单位

核实字段字典、具体样本版本、分组含义、重复测量和缺失码。有 SQLite 时用 python "$S/source.py" --catalog data.sqlite schema.json 查实际列。快照和库可能是同一份记录，先按 REFERENCE.md 中的双源核对方法确认。不要把分类代码当连续结局。

    python "$S/study.py" plan.json run

用 Python、pandas、NumPy、SciPy。多指标描述按下方示例填 plan.json，先读 summary.csv 和 membership.csv。报告 n、缺失、分布、单位和研究对象。若问题明确要求所有独立组对比较，且观测单位可核实，添加 design=independent、unit_id 和 welch=true。给出有方向的均值差、逐项区间、跨指标 Holm 校正值及实际量级。样本小、方差极端或异常值敏感时记录限制。统计显著不能代替实际意义。

配对、单一结局、事先指定的对比或秩检验改用 python "$S/contrasts.py" plan.json estimates.json。检查配对完整性和不同组对的实际分母。相关性或多元线性模型改用 python "$S/explore.py" plan.json run。按工单选择方法并记录假设，不按显著性择优。独立重算最重要的一项差值和分母。

最小计划使用有表头的 CSV，按字典替换列名。多指标参数详见 REFERENCE.md 第一节。

    {"file":"data.csv","numeric":["m","v"],"group":"arm","units":{"m":"mg","v":"mL"}}

## 写入工单要求的交付目录

按工单的路径、语言和精度把实际文件放入 /app/output，用核实过的结果填写 draft.json。先记录关键数字或图件的来源和推导，再写结论、边界及未完成项。没有依据时说明缺口，不把示例值写进结果。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

仅在检查通过后写 result.json，自动带上 case_id 及已存在的固定 path。两条命令都可加 --artifacts files.json 对照工作文件或 --bindings map.json 绑定实际 JSON 值。最后直接打开交付件与原始要求逐项复核。脚本只识别部分约束。缺工具或输入时保留已验证的产物，说明影响及下一步。详见 [REFERENCE.md](REFERENCE.md)。
