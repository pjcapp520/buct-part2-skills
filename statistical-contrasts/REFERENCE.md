# 先确定估计目标与分析单位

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

## 区分单项区间与整组比较的结论

在原分析配置中按问题设置有序对。例如 A、B 都和同一个对照 C 比较时，可用 "contrasts":[["A","C"],["B","C"]],"confidence":0.95。差值采用每对第一组减第二组。配对设计的 n 采用该对的完整配对数。缺失原因和无效项要保留。

用 estimates.json 中的 interval_family.planned 读取预定比较总数 m。对可估的均值差，每端留出 (1−confidence)/(2m) 的尾概率，按该比较的自由度查 t 分位数，乘以 se 得半宽。逐项区间见 pointwise_ci，同时区间见 bonferroni_ci。CSV 中两套上下界分别为 lo/hi 和 bonferroni_lo/bonferroni_hi。不要删除不可估的比较后缩小 m。

direction 仅描述点估计，family_direction 的 undetermined 表示同时区间触及或跨过零。Holm 使用逐步检验，结论可以和 Bonferroni 区间不同。秩效应使用单项重采样区间，不做 t 区间转换。

先按计划选择数据口径。complete_on 仅供独立或描述分析使用。population.additional_exclusions 列出额外排除的索引，endpoint_sensitivity 对比各组仅需结局与需全部指定字段时的样本数和均值。避免按结果临时改动纳入规则。

# 参数、示例与特殊情况

## 从效应和不确定性写出结论

逐个比较核对 first、second、estimate、单位、lo、hi、原始 p 和 p_holm。同一方向读数。独立组均值差另报 Hedges g，配对差值另报 Cohen dz。区分原量纲差值、标准化效应和秩效应，不能将显著性当作效果大小。

只有在任务或研究方案预先给出对称的实际意义界值时，均值比较才设置 practical_margin 和 margin_source。前者为与 unit 一致的正数，后者为可回查的出处。pointwise_vs_margin 比较单项区间与正负界值，触碰或跨越界值要说明不确定性。区间完全位于两界值内也不能代替预先设计的等效性检验。无预设界值时仅解释量纲与精度。

## 查看单个观测对结论的影响

对每个样本量足够的均值比较，读 comparisons 中的 leave_one_out。独立设计每次移去一个独立观测，配对设计每次移去一整对。range 是重算的第一组减第二组均值差范围，both_signs 表示重算结果同时出现正负方向。按 omitted_indices 回查最大绝对变化的那次省略，索引沿用读表时的零基行号，配对时列出两个行号。并列时记录首个。

把敏感性范围与原估计、单位、置信区间分开陈述。跨越零时说明方向对个别样本敏感，检查录入、单位和独立性。保留所有符合条件的观测，切勿据此删点或重新选择检验。小样本、秩检验、聚类和重复观测须按设计另作判断。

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
```json
{"left":{"file":"snapshot.csv"},"right":{"file":"copy.sqlite","sql":"SELECT code, amount FROM measurements ORDER BY code"},"columns":{"id":"code","mass":"amount"},"numeric":["mass"],"missing_by_column":{"mass":["ND"]}}
```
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
