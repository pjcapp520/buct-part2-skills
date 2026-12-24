---
name: statistical-contrasts
description: 对有组别和真实观测单位的科研数据做描述统计、独立组或配对比较、效应与置信区间解释，并审计分析人群。
---

# 可追溯的统计比较与结果解读

## 先读工单

读取 /input/case.json、task.md 和实际附件。核对 /input 里的资源与环境清单，保留输入原件。以工单指定的语言、字段、文件名和工具限制为准。下列命令在独立工作目录运行，路径和列名按真实文件替换。先在工作目录准备产物，尽早把已经核实的必交文件复制到 /app/output，随后按需完善。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

逐项查看 worklist.json 的输入摘要、缺失项和必填字段。文件缺失或版本冲突时标明受影响的结果，先做有依据的部分。已有清单请沿用或另取文件名。

## 先确定估计目标与分析单位

有明确组别和比较方向时走 contrasts.py。若要求连续变量画像、相关矩阵或调整后的线性关系，可直接用 explore.py，不必虚构分组。先按方案锁定协变量和缺失口径，再解释效应、区间及限制。 参数、依赖、边界与最小示例见 [REFERENCE.md](REFERENCE.md)。

## 按实验单位选择统计方法

先把估计目标、组序、独立单位、单位量纲、比较族和区间水平写进 plan.json。使用 Python 3.10+、NumPy、pandas、SciPy 1.11+。若来源是 SQLite，先核对表、键和字段含义。先报告缺失、每组 n、均值、样本标准差与分位数，再按设计选择分析。

    python "$S/contrasts.py" plan.json estimates.json

- 设计不明用 design=describe。独立组用 independent，尽量给 unit_id 检查重复。配对用 paired 和 pair_id，按 ID 匹配并报告完整对数。默认均值差方向为每项第一组减第二组，预先指定的秩分析用 test=rank。检查 estimates.contrasts.csv 与 JSON 中的区间、效应、Holm 校正值及不可估原因。按差值分布、异常点和样本量解释假设，避免按显著性筛选方法。
- 工单询问连续变量关系时，将变量列进 numeric，另设 "associations":["x","z"] 和 "association_method":"pearson" 或 "spearman"。以组和结局完整的记录为基础，逐预测量取成对非缺测值。此处合并组别，分层问题应逐组重算。独立设计的 Pearson 在 n>3 时给 Fisher 点区间。Spearman 采用平均秩，n≤500 仅报告描述系数，需要推断时按设计另做置换。常数列和不足三对的数据单列原因。
- 按原行号抽样复算，关联与组间比较分开控制比较族。报告实际差异大小、区间与单位、缺失影响及局限，切勿从相关性推导因果。

## 区分单项区间与整组比较的结论

先确定需要一起解释的比较，按工单给定的方向写 contrasts。均值比较会同时输出逐项区间、Bonferroni 同时区间与 Holm 校正 p 值。多个比较一起解释时写清总项数、控制方法与单位。结论依据预先选定的量，避免混用不同方法的阈值。 独立组分析默认保留有分组和结局的记录。若方案规定与散点图共用样本，可加 "complete_on":["x"]，将 x 换成实际需要完整的额外列。

## 交付前复核

逐项对照原 output_contract，把已核实的产物用要求的文件名放在 /app/output。需交代码时附上本次使用的脚本、计划、依赖版本及重跑命令。用实际结果填写 draft.json，写明判断所用的来源位置、重算方法、限制和未完成项。仅在工单允许时添加额外字段。执行以下两步。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

第一步只自动填入 case_id 和已存在且名称固定的必填 path，校验通过才替换 result.json。第二步从磁盘重读，检查常用必填字段、约束、路径和部分文件结构。报错时按字段位置修复并重跑，防止误交上次生成的结果。复杂 Schema、实际外观及科学含义还要对照原始材料核验。

需要把计算结果或文件记录填入结构化字段时，可用 --bindings 对照磁盘上的 JSON 值。复核时沿用同一份映射。详见参考文档的“让结果字段直接对应成品”。
