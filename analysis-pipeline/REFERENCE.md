# 先核对数据来源，再决定如何分析

## 一个计划生成多指标表

把示例存为 plan.json，数据路径相对计划。使用 Python、pandas、NumPy、SciPy，制图另需 Matplotlib、Pillow、覆盖标签字符的字体。CSV 有表头 id,arm,m,v，练习行可用 01,A,5,4 与 02,B,7,3。执行 python "$S/study.py" plan.json run。均值按可用记录计算，每组只有一行时不估计样本标准差。

    {"file":"data.csv","numeric":["m","v"],"group":"arm","unit_id":"id",
     "order":["A","B"],"units":{"m":"mg","v":"mL"},"plot_distributions":true,
     "pack_code":true}

- 只选择部分结局用 outcomes 数组。无分组时去掉 group、order。按字典给 missing_by_column、labels、font 和 width_mm。SQLite 填 file、明确列名并稳定排序的 sql 及可选 params，先检查 schema.json。可设 expected_rows 检验行数。记录号是读取或查询次序，从 1 开始。相同记录保留供核实，多表连接另用 source.py 或按工单执行受约束的查询。
- summary.csv 按组及指标给出可用数、缺失数、均值、样本标准差、四分位数和范围，另列所有结局共同完整的样本量及均值。按任务选口径，complete_case=true 才切换到共同完整行。缺失组别单列计数。membership.csv 逐条写纳入或排除原因，study.json 和 report.md 供追溯。偏差方向不能从缺失比例单独推断。
- 仅在设计明确独立、单位 ID 完整且唯一、全组间均值比较确属目标时加 "design":"independent","welch":true。每对按 order 前者减后者，输出 comparison 减 reference 的效应、标准误、自由度及逐项 95% 区间。在全部预定的指标和组对内做 Holm 校正，常量和不足两例只作描述。核查分布、极端值、效应量级和独立性。不适用于配对、复杂抽样和重复测量。
- plot_distributions 开启时按原量纲生成 PNG、PDF 和 SVG。点只在分组方向抖动，空心圆标中位数，横条是四分位距。每图至多四个指标和八组。coordinates.csv 对应原记录号。检查图注、字体、单位、分面尺度及 PDF 实际观感。若任务需要其他图形，选用相应入口或按字典自写代码。
- pack_code 开启时从 run/code 复跑。把同名输入副本放到重跑目录，与代码并列，执行 python study.py plan.json fresh。核对 verified.json 的表格、数据及坐标摘要，另查导出件。输入、顺序或精度变化时查找首处差异。正式复跑包不含输入副本。environment.txt 是运行记录，依赖按当前环境安装。

## 文件改名和回查

工作目录中准备 files.json，每条 from 相对清单，to 相对输出目录。下面仅示范文件映射。

    [{"from":"run/report.md","to":"analysis/report.md"}]

在 SKILL.md 的最后两条命令上都加 --artifacts files.json。带 --finalize 时先检查来源和目标再逐个复制，复查时只读。工具核对扩展名、文件结构及 SHA-256。重复运行会保留相同文件，遇到旧版本冲突则停止。不要指定 result.json 或越界路径。若改变相对位置，先修正 HTML、脚本和配置中的相对引用，保持预览及依赖的目录关系。对不需改名的文件也可自行复制。映射保留在工作区。

## 换数据时

Python 3.10+。每次在新工作目录中用真实列名、对象和路径重建配置。保存输入摘要、实际调用命令和运行版本。先用下方合成例子在空目录检查环境，再改一个条件验证错误能否定位。仅在任务要求时随结果交重跑所需代码。不得打包来源无关的材料、正式样例答案或自报平台评测成绩。

## 复跑代码与原始输入分开保存

先完成 pipeline.py 的分析及带 plan.json 的复核，再在工作目录执行以下命令。第一条导出分析所用的四个脚本、计划摘要、输入文件的名称与摘要、环境版本和预期数值文件摘要，不复制原始数据。第二条要求 data 目录中已有同名的原始快照和关联表。

    python "$S/pipeline.py" --replay-pack plan.json run code
    python code/pipeline.py --replay data rerun

代码和复跑输出都要指定新目录。replay-check.json 列出 CSV 和统计 JSON 的逐字节差异。先核对数据源、脚本、SQL 顺序、操作系统换行和依赖版本再解释差异。主图与实际报告需另做科学和视觉检查。若交付代码需匹配指定文件名，按工单组织并重试实际调用。explore.py 的复跑应单独保留 explore.py、source.py 和实际配置。
## 从快照或数据库开始

先核对字典、出处、版本、记录粒度与列顺序。用下面的命令列出 SQLite 表的字段、主键位置和行数。随后在配置中填写只读 sql 及 params，并保留确定性排序。若两份材料实际表示同一批记录，用 source.py 的双源比较检查差异。不得直接拼接或为得到预想行数删除重复行。

    python "$S/source.py" --catalog input.sqlite schema.json

无表头文件须明确填写 "header":false 和完整有序的 names。只有确认整条空行不代表缺失观测时才可设 "skip_empty_records":true，跳过的逻辑记录号写入 import.json。数值列与编号列分开，避免丢失前导零。字段包含分隔符时按 CSV 引号规则读取，缺失码按列声明。

## 无分组的连续变量与相关矩阵

用 Python 3.10+、pandas、NumPy 和 SciPy，绘图时再加载 Matplotlib。把下面示例的字段替换成字典中的真实列名。仅在任务确实需要图时开启 matrix_plot。二维主图、组间效应或配对比较应使用各自的专用入口。

    {"file":"measures.csv","numeric":["load","shift","signal"],"association_method":"spearman",
     "labels":{"load":"Load","shift":"Shift","signal":"Signal"},"matrix_plot":true}

    python "$S/explore.py" numeric.json wide

示例输出包括 observations.csv、profile.csv、correlations.csv、analysis.json 和 analysis.md。源记录从 1 开始，profile.csv 报告有效数、缺失数、均值、样本标准差、分位数和范围。矩阵下三角按变量对取完整值，每格写出 n，少于三对或常量记 NA。Pearson 衡量线性关系，Spearman 先对并列值取平均秩。程序以另一种计算方式逐格复算。开启绘图将得到 matrix.png、matrix.pdf、matrix.svg，核对标签、图例与单元格，2 至 16 个变量一幅。标签较长时提供可追溯的短名。不同单元格的样本可不同，合并相关性不能代表各组内关系。

模型仅在研究问题和数据结构需要时启用。计划中另外指定 "predictors":["load","shift"] 与 "value":"signal"。普通线性回归含截距，按共同完整样本计算，在原单位下报告系数。查看 coefficients.csv、residuals.csv 的记录号、拟合值、残差和杠杆值。记录排除数。检查线性、残差与杠杆点，核实同一单位是否被重复测量。样本不足、常量或完全共线时改回描述并说明原因。近乎完美拟合、极端杠杆或病态设计时不报区间。仅在能说明独立性时设 design=independent 并尽可能提供 unit_id，区间为 HC3 稳健标准误的近似逐项 t 区间，未校正多重比较。留一法 RMSE 指按观测逐条剔除的内部检验，不能替代外部验证。聚类、时间依赖、复杂抽样及因果推断另选相应模型。

## 让结果字段直接对应成品

工单需要从其他 JSON 复制数值或数组时，可为 check_case.py 的 --finalize 和复查命令都追加 --bindings map.json。先用原始工单确定字段含义。映射文件是一个数组，每条给出相对这个文件的来源路径、来源键路径、结果键路径。数组下标从零开始。例如下面把统计文件中的总条数写入草稿已有的 summary 对象。

    [{"file":"analysis.json","source":["records"],"target":["summary","n"]}]

这是接口示例。按实际文件替换，草稿要包含父对象和其余必需字段。值以文件中的 JSON 类型为准。程序拒绝冲突、重复映射或用 result.json 自证，未通过检查时保留旧结果。重新生成上游文件后，应重新执行复查。结论、状态、解释和不确定性只能按实际完成情况填写。工单要求舍入或另作推导的值请显式计算并记录精度，不做直接映射。

## 从原始数据复核最终报告

只运行 --verify run 可检查已有产物的摘要及文件间一致性。源文件可访问时务必再运行带计划的命令，检查请求使用的查询、输入文件和处理后每个字段。数据库查询请使用稳定的 ORDER BY 并保留只读快照。检查 verification.json 中的 checked_plan_and_inputs。

散点组间遮挡时可选 "facet_by_group":true，为 2 至 6 组线性数值散点生成同轴分面附件。核对 audit.json 的 export.panels 和 marks.csv。源索引从 0 开始，analysis.csv 与 missing-fields.csv 的 _row 从 1 开始。原数据不要占用 _row、_missing_fields、source_index。

对计划内的多项均值差，报告另列 Bonferroni 同时区间。Holm 用于 p 值。组均值按实际观测汇总，配对差值仅用成对数据。不能把可用样本数直接用作有效配对数。交付时同步提供实际使用的查询、运行计划、依赖版本、输入标识和重跑命令。

统计文件的 population.raw_endpoint_sensitivity 单列样本口径发生变化的组。这部分只做描述。若工单要求保留所有结局记录，应分开运行统计与绘图，标出两种口径，不因附加图表改变主要分析。

# 参数、示例与特殊情况

## 独立复核交付物

运行结束后用 `python "$S/pipeline.py" --verify /app/work/run` 复核同一个运行目录。verification.json 记录生成时核对的原始行数、绘图记录数、比较数和文件数。复核会重读清洗表、排除记录、标记、统计结果和比较表，检查原始行号集合是否恰好覆盖一次、图上读数与组别是否匹配、比较方向及原始和校正 p 值是否一致，还会核对成图、图注和报告的文件摘要。

如果调整了说明文字，保留该轮完整输出，把工单要求的汇报版另存并标注依据，重新核读所有引用的数字。若结果发生变化，查清源版本、字段转换和分析选择后重新生成下游文件。核验失败时保留差异，不能只刷新摘要。

## 用初始计划和输入复核一次

保存执行时的 JSON 计划。回到相同的工作目录运行 python pipeline.py --verify OUT config.json，依次核对输出文件、规范化计划、主表及可选关联表，再核对行号、分组、测量值和比较方向。计划按解析后的字段排序取摘要，字段顺序或缩进变化无影响。计划内 SQL、参数、单位、分组顺序、作图设置的变化均需重新确认。SQLite 请用静止的一致快照。

verification.json 的 checked_plan_and_inputs 为真表示生成时已核对输入。后续只拿到交付目录，可用 python pipeline.py --verify OUT 核对内部一致性，明确记录缺少源文件的限制。摘要用于发现意外漂移，审计文件另存一份。任一核验失败，定位变化后从干净目录按计划重新生成，勿覆盖原证据。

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
```json
{"left":{"file":"snapshot.csv"},"right":{"file":"copy.sqlite","sql":"SELECT code, amount FROM measurements ORDER BY code"},"columns":{"id":"code","mass":"amount"},"numeric":["mass"],"missing_by_column":{"mass":["ND"]}}
```
columns 从左列映射到右列，覆盖所有待比较字段。标识符保留前导零。numeric 和确证的缺失码用左列名写在根层。两个来源按映射后的行值与出现次数比对，行序不同可以相等。必须先确认版本、单位、粒度与空值口径，SQL 数值读取遵循驱动实际精度。检查 reconciliation.json 的两份哈希、查询、行数和匹配数。差异会写入 differences.csv 并以非零状态退出，按两侧记录号查证。禁止合并同一份观测的两种副本。若仅有一个来源，按实际工单分析并如实说明无法交叉核对。

## 操作细节与复核

可用 missing_by_column 逐列声明缺失码，缺失行的 _row 从 1 开始，_missing_fields 列明原因。趋势图保留已知横坐标上的缺测断点。每次运行都重新打开 marks.csv，按 source_index 对照分析行，用独立求和复核各组均值。audit.json 保存输入和关键中间件摘要。重跑时比对摘要、分组样本数及均值，发现差异从首次变化的步骤回溯。

test 缺省 mean，三组独立样本额外计算 Welch ANOVA。次序问题可按预先确定的设计用 rank，独立组给 Mann–Whitney U 与 Cliff δ，配对给 Wilcoxon 符号秩与非零差的配对秩二列相关，需先核查差值对称性。bootstrap_reps 缺省 2000，seed 缺省 213。按组或非零整对估计单项百分位区间。退化、小样本或并列较多时优先解释不确定性。report.md 给比较方向、区间和 Holm 校正，最终用真实课题语言解释效应、单位、样本限制及外推边界。

## 最小调用示例（合成）

demo.csv 表头 sample,arm,y，三行分别为 s1,A,2 与 s2,A,4 与 s3,B,6。下列内容保存成 plan.json，执行第 2 步。示例报告 A 组均值 3，B 组 n=1，样本标准差不可估，图与表共 3 行。

```json
{"file":"demo.csv","unique_by":["sample"],"numeric":["y"],"group":"arm","value":"y","plot":"distribution","xlabel":"Arm","ylabel":"Mass (g)","design":"describe"}
```
