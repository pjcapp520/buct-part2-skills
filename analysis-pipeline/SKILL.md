---
name: analysis-pipeline
description: 把跨表科研数据整理、统计、绘图和汇报串成可重跑工作流，逐阶段核对样本量、数字来源和异常。
---

# 从数据库到报告的分阶段分析

先读 /input/case.json、task.md 和实际材料，列出输出合同的原始字段、类型、文件名和核验方式。下文 S 指向 /skills/weekly-skill，命令在 /app/work 下运行。以案例的文件名、单位和提交结构为准。

## 固定分析问题与执行计划

先列产物清单，将每条工单要求映射到输入、变换、验证量、输出文件和失败后的可用部分。记录真实样本单位、组别、时间与筛选窗口，锁定数据版本和分析口径。明确描述、解释或预测目标。

## 从真实数据建表

1. 先查数据字典、快照版本、许可来源、测量单位、实验单位、键、重复测量和字段缺失码。核对 CSV 分隔、编码和首行是否为表头。列名两侧空白、科学计数法、前导零、异名映射均须有记录。分别统计空串、未测、低于检出限和真正的 0。比较独立 ID 与行数，重复值可能是独立观察。认真保留明确指定的来源变体。
2. SQLite 先查 sqlite_master 与 PRAGMA table_info，确认字段类型、单位和行粒度。显式 SELECT、表别名、连接键、ORDER BY，参数化过滤。连接前后对比行数、键基数、未匹配键和 NULL。独立 GROUP BY COUNT/AVG 与 Python 对账。快照和数据库若表示相同观测，按键定位差异，禁止拼接双计数。缺表、权限或查询错误要保留错误和受影响范围，仅经任务允许才切换来源。
3. 每行保留源定位。核对缺失前后各组 n，按物理范围和 IQR 标注疑点。先查单位、转录或批次，再按明确规则决定保留或排除，比较包含/排除的敏感性。每个过滤步骤保留原因、前后行数及受影响 ID。ID 一般不作连续变量。清洗规则、运行脚本、输入哈希、版本和命令随结果交付，源快照按授权保存。
4. `source.py` 读取 UTF-8 CSV/TSV、SQLite 只读 SELECT 或有指定 sheet 的 XLSX。配置 file 为实际路径，numeric 列出要转换的数值列，missing 为确证的数值缺失码数组，missing_by_column 提供逐列配置并优先采用，keys 为待核对键数组。SQLite 另给 sql 和可选 params。CSV 可给 encoding、delimiter。脚本遇非法数值或空表会停止。先按原始行号追溯，修复映射后重跑。其余任务特有字段、分组、查询和推断由你据实补写到工作脚本。运行前把下列示例配置改为本次真实合同；命令里的相对路径从当前工作目录解析。

## 检查点

1. 读入后核查 import.json。多来源先按键和版本匹配，基数异常或冲突写差异表后停在本步。unique_by 声明预期唯一键，冲突会输出 key-conflicts.csv。按工单另写清洗脚本，逐行标明原值、单位换算、异常证据与动作，保留未处理快照。避免将明显不同的批次强行合并。
2. 基础调用 `python "$S/pipeline.py" plan.json /app/work/run1`。Python 3.10+，安装 `python -m pip install "pandas>=2" "numpy>=1.24" "scipy>=1.10" "matplotlib>=3.7" "Pillow>=9"`，XLSX 另需 openpyxl。脚本按分组、响应及需要的 x 做共同完整行分析，额外导出缺失行和分析表。若各分析分母不同，拆为多个计划，分别标 n 及原因。校正空串键和重复单位后再运行。
3. contrasts.py 复算按组描述、四分位数和诊断。design 缺省 describe，只有契合设计时才用 independent（Welch）或 paired（明确 pair_id 的配对 t），两两比较给出前组减后组的差、单项区间与 Holm p。核查独立性、残差、异方差、离群影响；多组按要求加总体检验。相关、回归或预测另存工作脚本，分训练/验证后再拟合变换，按组切分避免泄漏。固定种子，保留误差与失败模型。
4. plot.py 取同一分析表绘制 distribution、scatter 或 trend。注明测量单位、坐标、样本量、误差定义与图注，复核真实导出图。脚本会比较统计各组 n、绘图各组 n 与原表行数。额外用独立 SQL 或原表重算关键值，记录容差。正文从 statistics.json 回填，解释幅度、不确定性和观察性边界。report.md 是基础报告，按任务合入解释、图注、查询、限制和复跑说明。
5. 从空工作目录重跑，核对主键集合、行数、关键值、图注与摘要。仅保留被授权的快照和合同要求的产物，连同代码、配置、查询、依赖版本、异常账本一起交付。来源或规则有变即重算下游。断点失败要标出最后有效产物与受影响结论。

## 按工单执行与回查

根据键和数据字典区分两种情况。同一批记录的 CSV 和 SQLite 导出应先对账并只选一个来源。给主表补充字段时，在主计划内增加 "lookup":{"file":"groups.csv","on":["code"],"columns":["label"]}。左右键名须一致，标识符先按字典统一类型。查找表必须每键至多一条，新增列名不得覆盖原字段。左连接保留主表行序和数量。发现主表键未匹配默认停止，若工单允许保留未知组，可在 lookup 内显式设 allow_unmatched 为 true。检查 import.json 的 unmatched_rows、unused_lookup_keys 和 rows_after。

归档两份来源的 SHA-256、字段映射和查询。对照 analysis.csv、missing-fields.csv、contrasts.csv、series.csv 和 report.md，检查每个数值的分母。独立设计可指定 unit_id。报告中的排除数以原表为基准，population.used_rows 为实际分析行数，配对比较另看逐对分母。按工单取必要材料，保留核验脚本，交付前用干净目录复跑。

## 同一份数据有两种载体时

运行 python "$S/source.py" compare.json /app/work/compare。示例配置如下。
~~~json
{"left":{"file":"snapshot.csv"},"right":{"file":"copy.sqlite","sql":"SELECT code, amount FROM measurements ORDER BY code"},"columns":{"id":"code","mass":"amount"},"numeric":["mass"],"missing_by_column":{"mass":["ND"]}}
~~~
columns 从左列映射到右列，覆盖所有待比较字段。标识符保留前导零。numeric 和确证的缺失码用左列名写在根层。两个来源按映射后的行值与出现次数比对，行序不同可以相等。必须先确认版本、单位、粒度与空值口径，SQL 数值读取遵循驱动实际精度。检查 reconciliation.json 的两份哈希、查询、行数和匹配数。差异会写入 differences.csv 并以非零状态退出，按两侧记录号查证。禁止合并同一份观测的两种副本。若仅有一个来源，按实际工单分析并如实说明无法交叉核对。

## 操作细节与复核

可用 missing_by_column 逐列声明缺失码，缺失行的 _row 从 1 开始，_missing_fields 列明原因。趋势图保留已知横坐标上的缺测断点。每次运行都重新打开 marks.csv，按 source_index 对照分析行，用独立求和复核各组均值。audit.json 保存输入和关键中间件摘要。重跑时比对摘要、分组样本数及均值，发现差异从首次变化的步骤回溯。

test 缺省 mean，三组独立样本额外计算 Welch ANOVA。次序问题可按预先确定的设计用 rank，独立组给 Mann–Whitney U 与 Cliff δ，配对给 Wilcoxon 符号秩与非零差的配对秩二列相关，需先核查差值对称性。bootstrap_reps 缺省 2000，seed 缺省 213。按组或非零整对估计单项百分位区间。退化、小样本或并列较多时优先解释不确定性。report.md 给比较方向、区间和 Holm 校正，最终用真实课题语言解释效应、单位、样本限制及外推边界。

## 最小调用示例（合成）

demo.csv 表头 sample,arm,y，三行分别为 s1,A,2 与 s2,A,4 与 s3,B,6。下列内容保存成 plan.json，执行第 2 步。示例报告 A 组均值 3，B 组 n=1，样本标准差不可估，图与表共 3 行。

```json
{"file":"demo.csv","unique_by":["sample"],"numeric":["y"],"group":"arm","value":"y","plot":"distribution","xlabel":"Arm","ylabel":"Mass (g)","design":"describe"}
```

## 运行与核验

安装目录记作 `S=/skills/weekly-skill`。启动时先建 `/app/work`、`/app/output`，读 `/input/case.json`、任务文件（通常为 `/input/task.md`）、`environment/resources.yaml` 和实际附件。运行 `python "$S/check_case.py" /input/case.json` 核对合同与清单。以任务和源文件为准，逐项记录文件名、类型、规定值及完成证据。清单哈希不符时核对版本，将受影响结果标为待核实。输入只读，中间件放工作目录。以下示例在独立临时目录演示接口。

在 900 秒、64 次请求内先产出可复核的核心文件，再迭代。结果文件放 `/app/output`。按原始 `output_contract` 填写 `result.json` 的每一个顶层字段，保留 `case_id` 原值、规定类型和路径。例子字段不能覆盖正式合同。状态、来源定位、方法、修改记录、假设、未解决项写入合同指定位置，必要时另附记录。区分缺材料、证据不足、执行失败，给具体影响和恢复动作。阶段失败先保存已验证的部分，未测项目标为未知。用严格 JSON，禁止重复键与非有限数。最终运行 `python "$S/check_case.py" /input/case.json /app/output`。检查器核对 case_id、必填项、已识别的嵌套类型、枚举、数组长度和显式 path 文件。按报告中的字段位置逐项修复。复杂 JSON Schema、非标准约定、文件可用性和科研内容仍须人工对照。

## 交付前的最后一次检查

先照原合同制作 /app/work/draft.json，填入真实结论、证据、限制和其余必填项。运行 python "$S/check_case.py" /input/case.json /app/output --finalize /app/work/draft.json。它仅补入原始 case_id 和合同中 type 为 path、value 指向已有成品的必填路径，保留已填字段。验证通过后才替换 result.json。失败时修复草稿或实物，检查遗留旧结果。文件头与 Office 包结构检查只能识别部分损坏，需另做真实读取和内容复核。合同形式不同或未提供时按 task.md 自行编写结果，禁止用示例或猜测填补证据。
