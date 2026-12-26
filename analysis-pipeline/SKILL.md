---
name: analysis-pipeline
description: 把跨表科研数据整理、统计、绘图和汇报串成可重跑工作流，逐阶段核对样本量、数字来源和异常。
---

# 从数据库到报告的分阶段分析

## 先确定要交什么

读取 /input/case.json、task.md、附件原件和环境清单。按实际 output_contract 写下必填键、类型、路径和评价所需的证据。以下为工作命令，替换示例文件名和字段。先交付能核实的核心产物，再做增强检查。仅运行与工单有关的分支。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

## 从数据源跑到可复查报告

列出每条问题、需要的列和交付物。SQLite 用 python "$S/source.py" --catalog input.sqlite schema.json 核对表、键和行数。读取数据字典，确认粒度、版本和缺失。若有同源快照，先用 source.py 双源比对，禁止重复拼接。按实际表名写只读参数化 SQL 和确定性排序，保存原查询与分析单位。

    python "$S/study.py" plan.json run

多指标汇总、组别分布和可选独立比较在一个计划中完成。Python、pandas、NumPy、SciPy，出图另需 Matplotlib 和 Pillow。启用 pack_code，按需启用 plot_distributions。对照 import.json、membership.csv、summary.csv、study.json 和 report.md 解释纳入数与口径变化。任选一项从原表用独立 SQL 重算。用 run/code 及相同输入从空目录复跑，对照 verified.json。

单结局多表、关联和定制绘图用 python "$S/pipeline.py" plan.json run，再执行 python "$S/pipeline.py" --verify run plan.json。只做连续变量关联或回归时选 explore.py。连接前查重复键和未匹配项，记录前后行数。失败时保留上一个通过的产物，修复最早出错的步骤并重跑后续。报告逐项引用证据、样本、单位和限制。

最小计划使用有表头的 CSV，按字典替换列名。多指标参数详见 REFERENCE.md 第一节。

    {"file":"data.csv","numeric":["m","v"],"group":"arm","units":{"m":"mg","v":"mL"},"pack_code":true}

## 写入工单要求的交付目录

按工单的路径、语言和精度把实际文件放入 /app/output，用核实过的结果填写 draft.json。先记录关键数字或图件的来源和推导，再写结论、边界及未完成项。没有依据时说明缺口，不把示例值写进结果。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

仅在检查通过后写 result.json，自动带上 case_id 及已存在的固定 path。两条命令都可加 --artifacts files.json 对照工作文件或 --bindings map.json 绑定实际 JSON 值。最后直接打开交付件与原始要求逐项复核。脚本只识别部分约束。缺工具或输入时保留已验证的产物，说明影响及下一步。详见 [REFERENCE.md](REFERENCE.md)。
