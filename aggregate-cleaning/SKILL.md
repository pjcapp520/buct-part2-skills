---
name: aggregate-cleaning
description: 按数据字典和逐指标单位规则清洗科研汇总表，保留原值、异常、重复键和逐格来源。适合存在编码或存储错误的转录表。
---

# 科研汇总表的逐格清洗与追溯

## 先读工单

读取 /input/case.json、task.md 和实际附件。核对 /input 里的资源与环境清单，保留输入原件。以工单指定的语言、字段、文件名和工具限制为准。下列命令在独立工作目录运行，路径和列名按真实文件替换。先在工作目录准备产物，尽早把已经核实的必交文件复制到 /app/output，随后按需完善。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

逐项查看 worklist.json 的输入摘要、缺失项和必填字段。文件缺失或版本冲突时标明受影响的结果，先做有依据的部分。已有清单请沿用或另取文件名。

## 先确定编码问题能否按字典修复

转录汇总表时不推算个体数据，不填补缺测结果。仅对有明确字典依据的原始拼写使用 metric_aliases 或 unit_aliases。工单要求固定字段时，通过 output_columns 从回读后的表生成 delivery.csv。保留原字段和异常证据。 参数、依赖、边界与最小示例见 [REFERENCE.md](REFERENCE.md)。

## 从原始单元格追到汇总值

1. 确定一行代表的原始记录、业务键和测量字段。把缺失码、检出限、源单位、换算系数和允许范围写入 rules.json。每条规则标明字典或工单依据。脚本用 Python 3.10+ 标准库读取 CSV 或 TSV，Excel 要先按指定工作表无损转录并留坐标。
2. 执行清洗，保留单元格级记录。先核对原行数与 cleaned.csv，再查 cells.csv 的原值、单位、转换结果和状态。对照 exceptions.csv 逐个判断冲突，禁止把未知单位、未测、低于检出限直接置零。

    python "$S/clean.py" raw.csv rules.json cleaned

3. 若需按批次或站点复盘，在规则中加入 "summarize_by":["site","batch"]。by_group.csv 逐字段、指标和目标单位列出记录号、有效数、删失数、其他无值数和均值。分组保留源文本。mean_all_numeric_rows 是所有保留数值行的均值，含待裁定重复记录。按 review_key_records 确认冲突与缺键，独立样本统计须在裁定后另算。
4. 用质量表重算分母和各状态数量，抽取一个正常值、一个转换值及一个异常值反查原行。以 qc.json、规则和源表摘要说明哪些记录改过、哪些仍待定。

## 有依据时生成独立的裁定表

先运行一次，再按 qc.json 的 source_sha256 和重复组记录号核对原件。只有工单允许且证据足够时才用 resolution 生成 resolved.csv。再跑一次时换用新目录。逐项看 decisions.csv 和仍有疑问的组。报告有效行数时注明采用的版本，在裁定表上按指标和单位重算分母与汇总值。

## 交付前复核

逐项对照原 output_contract，把已核实的产物用要求的文件名放在 /app/output。需交代码时附上本次使用的脚本、计划、依赖版本及重跑命令。用实际结果填写 draft.json，写明判断所用的来源位置、重算方法、限制和未完成项。仅在工单允许时添加额外字段。执行以下两步。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

第一步只自动填入 case_id 和已存在且名称固定的必填 path，校验通过才替换 result.json。第二步从磁盘重读，检查常用必填字段、约束、路径和部分文件结构。报错时按字段位置修复并重跑，防止误交上次生成的结果。复杂 Schema、实际外观及科学含义还要对照原始材料核验。

需要把计算结果或文件记录填入结构化字段时，可用 --bindings 对照磁盘上的 JSON 值。复核时沿用同一份映射。详见参考文档的“让结果字段直接对应成品”。
