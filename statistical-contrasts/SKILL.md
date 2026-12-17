---
name: statistical-contrasts
description: 对有组别和真实观测单位的科研数据做描述统计、独立组或配对比较、效应与置信区间解释，并审计分析人群。
---

# 可追溯的统计比较与结果解读

先读 /input/case.json、task.md 和实际材料，列出输出合同的原始字段、类型、文件名和核验方式。下文 S 指向 /skills/weekly-skill，命令在 /app/work 下运行。以案例的文件名、单位和提交结构为准。

## 先写明估计目标

读工单，列出独立单位、分组、配对键、终点与单位、目标差异方向、分析人群、置信水平和比较族。先复算任务指定的统计量。观察性关联保留混杂与外推限制。若只要求描述，避免自行筛选显著差异。

## 从真实数据建表

1. 先查数据字典、快照版本、许可来源、测量单位、实验单位、键、重复测量和字段缺失码。核对 CSV 分隔、编码和首行是否为表头。列名两侧空白、科学计数法、前导零、异名映射均须有记录。分别统计空串、未测、低于检出限和真正的 0。比较独立 ID 与行数，重复值可能是独立观察。认真保留明确指定的来源变体。
2. SQLite 先查 sqlite_master 与 PRAGMA table_info，确认字段类型、单位和行粒度。显式 SELECT、表别名、连接键、ORDER BY，参数化过滤。连接前后对比行数、键基数、未匹配键和 NULL。独立 GROUP BY COUNT/AVG 与 Python 对账。快照和数据库若表示相同观测，按键定位差异，禁止拼接双计数。缺表、权限或查询错误要保留错误和受影响范围，仅经任务允许才切换来源。
3. 每行保留源定位。核对缺失前后各组 n，按物理范围和 IQR 标注疑点。先查单位、转录或批次，再按明确规则决定保留或排除，比较包含/排除的敏感性。每个过滤步骤保留原因、前后行数及受影响 ID。ID 一般不作连续变量。清洗规则、运行脚本、输入哈希、版本和命令随结果交付，源快照按授权保存。
4. `source.py` 读取 UTF-8 CSV/TSV、SQLite 只读 SELECT 或有指定 sheet 的 XLSX。配置 file 为实际路径，numeric 列出要转换的数值列，missing 为确证的数值缺失码数组，missing_by_column 提供逐列配置并优先采用，keys 为待核对键数组。SQLite 另给 sql 和可选 params。CSV 可给 encoding、delimiter。脚本遇非法数值或空表会停止。先按原始行号追溯，修复映射后重跑。其余任务特有字段、分组、查询和推断由你据实补写到工作脚本。运行前把下列示例配置改为本次真实合同；命令里的相对路径从当前工作目录解析。

## 分析路径

- 先看各组有效 n、失访、四分位数、中位数、均值、样本标准差（n−1）、极值及分布图。解释偏态和离群影响。配对比较检查一对一及差值分布，报告每个比较实际完整对数。独立性由设计确认。正态图、Shapiro 和中位数中心的 Levene 只能作为诊断，小样本低效能和大样本微小偏差都需说明。
- 运行 `python "$S/contrasts.py" plan.json estimates.json`。Python 3.10+，安装 `python -m pip install "pandas>=2" "numpy>=1.24" "scipy>=1.10"`，XLSX 另需 openpyxl。design 选 describe、independent 或 paired。配对需 pair_id。指定 order、confidence 及预设 contrasts（如 [["B","A"]]）；缺省用出现次序和全对。每项效应为第一组减第二组的原单位均值差，双侧 Welch 或配对 t，Satterthwaite 或配对自由度。区间是单项区间，p_holm 在整个比较族内按升序乘剩余项数、累积取大并截到 1。保留原 p。空组、零标准误、对内重复或不足两单位时记录原因。
- 三组及以上先按设计检验总体差异，按需补做经典方差分析或重复测量分析，报告 F/H、自由度、p 和匹配效应量；重复测量须在单位内处理。分类列联核对期望数，稀疏 2×2 用 Fisher。相关任务先检查非线性和极端点，给 Pearson 或 Spearman 与成对有效 n。偏态小样本若改用秩或置换，写清检验目标和可交换性，固定随机种子，配对按整对抽样。避免将秩差直接称为均值差。回归核查残差、共线、尺度、影响点及训练测试泄漏。
- 交付包含方向、单位、效应估计、区间、统计量/自由度、原始及校正 p、诊断与限制的表。用组内原点加区间图或配对连线，标注区间定义。逐个数字回查全精度表，独立核对一项均值差与标准误。解释不确定性、实际意义阈值和可支持范围，区间跨零不能推导两组等价。脚本内置连续终点均值及秩比较，其他统计量随工单编写并保存。

## 按工单执行与回查

在选检验方法前明确观测单位、比较顺序、估计目标、单位与比较族。独立设计可在计划中指定 "unit_id":"sample_id"，若完整记录中的独立单位重复或缺失，先查重复测量、技术重复或聚类结构，不能把技术重复当成额外样本。配对设计先核对完整对数与差值方向。

若命令的目标是 estimates.json，存在比较时还会生成 estimates.contrasts.csv。按 first 减 second 读取均值差，秩效应的单位标为 1。direction 只表达估计方向，pointwise_interval 只判断单项区间和零的位置。逐条写明估计、区间、校正后 p、效应适用条件和实际意义阈值。不可用项读取 reason，不能填零。以 population 追溯未纳入的来源索引。

## 同一份数据有两种载体时

运行 python "$S/source.py" compare.json /app/work/compare。示例配置如下。
~~~json
{"left":{"file":"snapshot.csv"},"right":{"file":"copy.sqlite","sql":"SELECT code, amount FROM measurements ORDER BY code"},"columns":{"id":"code","mass":"amount"},"numeric":["mass"],"missing_by_column":{"mass":["ND"]}}
~~~
columns 从左列映射到右列，覆盖所有待比较字段。标识符保留前导零。numeric 和确证的缺失码用左列名写在根层。两个来源按映射后的行值与出现次数比对，行序不同可以相等。必须先确认版本、单位、粒度与空值口径，SQL 数值读取遵循驱动实际精度。检查 reconciliation.json 的两份哈希、查询、行数和匹配数。差异会写入 differences.csv 并以非零状态退出，按两侧记录号查证。禁止合并同一份观测的两种副本。若仅有一个来源，按实际工单分析并如实说明无法交叉核对。

## 操作细节与复核

用 missing_by_column 指定各字段缺失码，例如 {"y":["","ND"],"arm":["","unknown"]}。配对时先检查 pairing 和每个比较的 paired_means、incomplete_observed_pairs。不同对比可能有不同分母，不能用全组均值替代配对子集的均值。正反方向的同一对比只能声明一次。

按研究设计预先设 test。mean 是默认值，独立三组起同时给 Welch ANOVA。独立比较另列以合并样本标准差为分母、经小样本校正的 Hedges g，配对给差值标准差口径的 Cohen dz。原单位均值差是主效应，其单项区间不适用于标准化量。方差差异明显时谨慎解释合并标准差。

当问题指向次序和相对大小，可指定 "test":"rank","bootstrap_reps":2000,"seed":213。独立组给双侧 Mann–Whitney U 和 Cliff δ，三组起另给 Kruskal–Wallis。配对用差值对称假设下的双侧 Wilcoxon 符号秩检验，零差剔除并计数，效应为非零差的配对秩二列相关。效应单项百分位区间分别按组内独立单位或非零整对重采样，比较序号从 0 起加到种子。每项允许 500 至 20000 次。小样本、大量并列或退化区间需解释局限，必要时改用指定的精确或置换方案。秩效应不可读成原单位均值差，区间与 Holm 校正检验的口径不同。

## 最小调用示例（合成）

measure.csv 表头为 arm,y，A 组两行值 1、3，B 组两行值 2、6。将下列 JSON 存为 plan.json 并运行上述命令，示例输出 A 减 B 为 −2 g，两组各 2 个有效值，样本过少，解释以描述为主。

```json
{"file":"measure.csv","numeric":["y"],"group":"arm","value":"y","unit":"g","design":"independent","order":["A","B"]}
```

## 运行与核验

安装目录记作 `S=/skills/weekly-skill`。启动时先建 `/app/work`、`/app/output`，读 `/input/case.json`、任务文件（通常为 `/input/task.md`）、`environment/resources.yaml` 和实际附件。运行 `python "$S/check_case.py" /input/case.json` 核对合同与清单。以任务和源文件为准，逐项记录文件名、类型、规定值及完成证据。清单哈希不符时核对版本，将受影响结果标为待核实。输入只读，中间件放工作目录。以下示例在独立临时目录演示接口。

在 900 秒、64 次请求内先产出可复核的核心文件，再迭代。结果文件放 `/app/output`。按原始 `output_contract` 填写 `result.json` 的每一个顶层字段，保留 `case_id` 原值、规定类型和路径。例子字段不能覆盖正式合同。状态、来源定位、方法、修改记录、假设、未解决项写入合同指定位置，必要时另附记录。区分缺材料、证据不足、执行失败，给具体影响和恢复动作。阶段失败先保存已验证的部分，未测项目标为未知。用严格 JSON，禁止重复键与非有限数。最终运行 `python "$S/check_case.py" /input/case.json /app/output`。检查器核对 case_id、必填项、已识别的嵌套类型、枚举、数组长度和显式 path 文件。按报告中的字段位置逐项修复。复杂 JSON Schema、非标准约定、文件可用性和科研内容仍须人工对照。

## 交付前的最后一次检查

先照原合同制作 /app/work/draft.json，填入真实结论、证据、限制和其余必填项。运行 python "$S/check_case.py" /input/case.json /app/output --finalize /app/work/draft.json。它仅补入原始 case_id 和合同中 type 为 path、value 指向已有成品的必填路径，保留已填字段。验证通过后才替换 result.json。失败时修复草稿或实物，检查遗留旧结果。文件头与 Office 包结构检查只能识别部分损坏，需另做真实读取和内容复核。合同形式不同或未提供时按 task.md 自行编写结果，禁止用示例或猜测填补证据。
