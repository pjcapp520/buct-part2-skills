---
name: aggregate-cleaning
description: 按数据字典和逐指标单位规则清洗科研汇总表，保留原值、异常、重复键和逐格来源。适合存在编码或存储错误的转录表。
---

# 科研汇总表的逐格清洗与追溯

## 先确定要交什么

读取 /input/case.json、task.md、附件原件和环境清单。按实际 output_contract 写下必填键、类型、路径和评价所需的证据。以下为工作命令，替换示例文件名和字段。先交付能核实的核心产物，再做增强检查。仅运行与工单有关的分支。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

## 汇总表先定字典再换算

只处理真实转录行。区分研究、条件、时间、指标和单位，核对业务键及一行代表的对象。先看原始字节、表头和不同拼写，再按工单写 rules.json。保留 ID 的前导零、原值、原单位、文献位置和异常。禁止反推个体数据、填补缺失或把检出限当作测量值。

    python "$S/clean.py" raw.csv rules.json run

标准库即可运行。例见 REFERENCE.md 第一节。长表以 metric_column 和 metrics 明确每个指标的换算、范围和缺失码。宽表按 fields 分列。带单位的读数用 embedded_unit，乘十幂记数法只按字典启用 scientific_product。遇到错误分组、未知单位、异常范围、缺键和冲突记录，保留原行并解释。单独复核同键不同指标与同指标不同条件，不能只按数值去重。

从 cells.csv 抽查有效、换算、受限和失败记录，用原始量纲独立复算各一例。按 qc.json 的 metric_balance 核实每个指标的数值数加无点值数等于原始单元格数。交付 cleaned.csv、质量汇总与异常明细或其工单对应物。若需改名选列用 output_columns。仅有原文证据才使用 resolution 单独裁定并重新计算分母。

## 写入工单要求的交付目录

按工单的路径、语言和精度把实际文件放入 /app/output，用核实过的结果填写 draft.json。先记录关键数字或图件的来源和推导，再写结论、边界及未完成项。没有依据时说明缺口，不把示例值写进结果。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

仅在检查通过后写 result.json，自动带上 case_id 及已存在的固定 path。两条命令都可加 --artifacts files.json 对照工作文件或 --bindings map.json 绑定实际 JSON 值。最后直接打开交付件与原始要求逐项复核。脚本只识别部分约束。缺工具或输入时保留已验证的产物，说明影响及下一步。详见 [REFERENCE.md](REFERENCE.md)。
