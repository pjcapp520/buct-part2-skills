---
name: analysis-pipeline
description: 把跨表科研数据整理、统计、绘图和汇报串成可重跑工作流，逐阶段核对样本量、数字来源和异常。
---

# 从数据库到报告的分阶段分析

## 先读工单

读取 /input/case.json、task.md 和实际附件。核对 /input 里的资源与环境清单，保留输入原件。以工单指定的语言、字段、文件名和工具限制为准。下列命令在独立工作目录运行，路径和列名按真实文件替换。先在工作目录准备产物，尽早把已经核实的必交文件复制到 /app/output，随后按需完善。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

逐项查看 worklist.json 的输入摘要、缺失项和必填字段。文件缺失或版本冲突时标明受影响的结果，先做有依据的部分。已有清单请沿用或另取文件名。

## 先核对数据来源，再决定如何分析

SQLite 先执行 python "$S/source.py" --catalog input.sqlite schema.json。若同时有快照，先按列映射核对重复次数和缺失。分组统计和绘图使用 pipeline.py。无需分组的多变量分析使用 explore.py。工单要求复跑代码时，分组流程可用 --replay-pack 导出经验证的计划与代码。 参数、依赖、边界与最小示例见 [REFERENCE.md](REFERENCE.md)。

## 保持统计、图件与报告使用同一批记录

使用 Python 3.10+、NumPy、pandas、SciPy 1.11+、Matplotlib、Pillow，Excel 另需 openpyxl。先明确产物、输入版本、观测单位和排除口径。只读查询 SQLite 时保留完整 SQL、参数和稳定排序。若同时给出快照，先按参考文档比较行的多重集合，禁止重复拼接。

    python "$S/pipeline.py" plan.json run
    python "$S/pipeline.py" --verify run plan.json

1. 在 plan.json 填 file、numeric、group、value、design、plot、xlabel、ylabel 和适用的 x。逐步检查导入行数、连接基数、重复键及未匹配项。分析集按本次绘图所需字段取完整记录。若统计问题需要更宽的样本集，独立建表并清楚标注各分母。
2. 需要连续变量相关性时，给 associations 列出预测量并在 numeric 声明。默认 Pearson，秩相关可设 association_method=spearman。不同变量缺失会改变配对数。线性散点可加 marginal_bins 生成分组边缘分布。该汇总只描述所选样本，不能单凭相关系数推断因果。
3. 复核程序从 analysis.csv 独立重算 Pearson 系数，逐项核对相关样本行号，从 marks.csv 重数边缘分布。对照 statistics.json、contrasts.csv 和 report.md，抽取一个关键结论从原始表独立重算。确认结果连同代码可以从干净目录复现。出现不一致时先定位输入、计划、输出或选择口径的变化。

## 从原始数据复核最终报告

交付前带上实际 plan.json 执行 --verify。它重读数据和可选关联表，按原列和行号核对纳入值、排除理由、作图坐标、组计数及均值，同时核对比较方向和区间端点。失败时先定位最早差异，再在新目录重算后续产物。对分析结果的解释要写明单位、样本口径及限制。 遇到仅缺横坐标的记录，报告会对照仅要求结局和要求全部作图字段时的样本数和均值，以便判断排除对摘要的影响。

## 交付前复核

逐项对照原 output_contract，把已核实的产物用要求的文件名放在 /app/output。需交代码时附上本次使用的脚本、计划、依赖版本及重跑命令。用实际结果填写 draft.json，写明判断所用的来源位置、重算方法、限制和未完成项。仅在工单允许时添加额外字段。执行以下两步。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

第一步只自动填入 case_id 和已存在且名称固定的必填 path，校验通过才替换 result.json。第二步从磁盘重读，检查常用必填字段、约束、路径和部分文件结构。报错时按字段位置修复并重跑，防止误交上次生成的结果。复杂 Schema、实际外观及科学含义还要对照原始材料核验。

需要把计算结果或文件记录填入结构化字段时，可用 --bindings 对照磁盘上的 JSON 值。复核时沿用同一份映射。详见参考文档的“让结果字段直接对应成品”。
