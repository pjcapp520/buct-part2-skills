# 按比较目的选择主图和数据证据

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

## 重叠数据另做共用刻度的分面图

适用于 2 至 6 个组。先确认 x、value 的量纲能跨组比较。各面板沿用合图的颜色、点形、组序和整张图的坐标范围。以下是可合入已有计划的参数片段。

    "plot":"scatter", "group":"arm", "order":["A","B","C"],
    "x":"time", "value":"mass", "numeric":["time","mass"],
    "xlabel":"Time (s)", "ylabel":"Mass (g)", "facet_by_group":true

按 marks.csv 中 source_index 回查原记录，索引从 0 开始。等坐标点可能在同组内继续重叠，面板中的 n 是观测数。需要期刊规定的尺寸时优先按规格交主图，分面附件有自己的画布尺寸。检查印刷大小和灰度辨识。长组名可提供有对照表的短名。对数轴、日期轴、不同量纲或分组过多时停用本选项并另行选图。

# 参数、示例与特殊情况

## 排查读者看不见的数据

查看 plot-audit.json 中的 checks。observations_at_shared_coordinates 统计占用相同坐标的观测条数。明确真实样本数，并根据任务选择透明标记、频数标注或分面。散点图不偏移数值坐标。分布图的横向抖动仅为展示，仍须保留原值。

overlapping_ticks 列出相邻刻度字符串的碰撞。定稿可启用 strict_labels，重叠时增加画布宽度、分面或使用经过核准的简写，在图注注明全称。另看成图中轴标题、图例及注释的遮挡。

## 确保坐标轴包含全部区间

若工单要求多图可比，在配置中显式给出数值轴范围，例如 "ylim":[0,50]。连续数值横轴可用 xlim，日期和类别轴保留自身顺序。脚本检查坐标上下界、对数定义域和图元范围，含误差线端点。发现截断时应调整范围或分面，保留全部观测。按 plot-audit.json 的 checks.axis_limits 对照数据与实际显示区间，边缘的点、端帽和图例须再看导出的 PNG。

先选本机已安装且覆盖轴名、分组、标题及单位的字体。若报 Missing glyphs，按列出的缺字换字体并重新生成。数学公式、刻度负号和跨平台替换字体需另看 PDF。

## 明确图要回答的问题

先把问题改写成一个可被数据支持的比较，列出横纵轴量、单位、组别、独立观测单位、聚合统计和误差含义。核对任务有无指定图型、面板、输出格式和分辨率。

## 从真实数据建表

1. 先查数据字典、快照版本、许可来源、测量单位、实验单位、键、重复测量和字段缺失码。核对 CSV 分隔、编码和首行是否为表头。列名两侧空白、科学计数法、前导零、异名映射均须有记录。分别统计空串、未测、低于检出限和真正的 0。比较独立 ID 与行数，重复值可能是独立观察。认真保留明确指定的来源变体。
2. SQLite 先查 sqlite_master 与 PRAGMA table_info，确认字段类型、单位和行粒度。显式 SELECT、表别名、连接键、ORDER BY，参数化过滤。连接前后对比行数、键基数、未匹配键和 NULL。独立 GROUP BY COUNT/AVG 与 Python 对账。快照和数据库若表示相同观测，按键定位差异，禁止拼接双计数。缺表、权限或查询错误要保留错误和受影响范围，仅经任务允许才切换来源。
3. 每行保留源定位。核对缺失前后各组 n，按物理范围和 IQR 标注疑点。先查单位、转录或批次，再按明确规则决定保留或排除，比较包含/排除的敏感性。每个过滤步骤保留原因、前后行数及受影响 ID。ID 一般不作连续变量。清洗规则、运行脚本、输入哈希、版本和命令随结果交付，源快照按授权保存。
4. `source.py` 读取 UTF-8 CSV/TSV、SQLite 只读 SELECT 或有指定 sheet 的 XLSX。配置 file 为实际路径，numeric 列出要转换的数值列，missing 为确证的数值缺失码数组，missing_by_column 提供逐列配置并优先采用，keys 为待核对键数组。SQLite 另给 sql 和可选 params。CSV 可给 encoding、delimiter。脚本遇非法数值或空表会停止。先按原始行号追溯，修复映射后重跑。其余任务特有字段、分组、查询和推断由你据实补写到工作脚本。运行前把下列示例配置改为本次真实合同；命令里的相对路径从当前工作目录解析。

## 绘制及独立复核

1. 比较连续分布用 distribution（原点、横向抖动、四分位距和中位数）；两连续变量用 scatter，以颜色和点形双重区分组别；有真实顺序的时间序列用 trend，先明确缺测段并断开连线。分类名次用点/条并给有意义顺序，长度编码从零起。组成比核对分母。高密度改六边形计数或透明小点，量纲不同分面，色标注明单位、上下限和截断值。禁止无序类别连线、暗示因果的标题或以面积夸大差异。
2. Python 3.10+，安装 `python -m pip install "pandas>=2" "numpy>=1.24" "matplotlib>=3.7" "Pillow>=9"`，XLSX 另需 openpyxl。运行 `python "$S/plot.py" plan.json /app/work/plot`。指定横轴 x（分布图可略）、value、group、plot、xlabel、ylabel。数值列均列入 numeric。使用 order 固定图例次序，font 指定本机含所需字形的字体，dpi、width_mm、height_mm 控制输出规格。对数轴标明底数并检查非正值。单面板超过 6 系列先分面并固定颜色映射。日期先解析并补刻度格式。扩展模式请复制脚本到工作目录改造。
3. 交付 figure.pdf、figure.svg、figure.png 中要求的格式、marks.csv、绘图脚本与配置、图注、审计记录。图例逐项对回数据。用原表按键重算极值、组样本数、一个点及一个区间，检查丢弃量。误差线若需另加，写明 SD、SE 或何种 CI，显著性注明检验、样本单位和校正，缺信息就省去。caption.txt 是初稿，补研究对象、单位、面板、条件、来源和局限。
4. 按期刊最终尺寸实际渲染 PDF，核对最小字号、负号、上下标、颜色和灰度、图例遮挡、字体嵌入和边界。用 `pdffonts` 或 PyMuPDF 检查字体，用 Pillow 实测像素与 DPI。字体告警或轴项太长时换可用字体、分行或加宽，重导后再查。plot-audit.json 的边界检测无法发现所有重叠。

## 按工单执行与回查

先在计划中写清楚一个点、一条线、一根误差棒各代表什么。分组原始观察用 plot=distribution，x 轴显示组名。核对 xlabel 对应分组变量，ylabel 含测量单位。默认给中位数和四分位距。仅当独立设计、线性纵轴和均值区间符合问题时，可在计划里加入 "summary":"mean_ci","design":"independent","confidence":0.95。此项另需 scipy>=1.10。若有独立单位 ID，指定 unit_id 检查重复。配对或聚类样本改用相应的差值或模型区间。

空心菱形表示均值，线段为各组均值的单项 Student t 区间。series.csv 里有 mean、ci_low、ci_high、ci_level。单记录组和零离散组保留原点及均值，ci_note 说明区间未绘制的原因。区间越过物理边界时先检查模型假设和样本量，禁止手动截断。组均值区间不能直接当作组间差异区间。导出后查看图例、单位、轴和图注，再逐组回算。

## 同一份数据有两种载体时

运行 python "$S/source.py" compare.json /app/work/compare。示例配置如下。
```json
{"left":{"file":"snapshot.csv"},"right":{"file":"copy.sqlite","sql":"SELECT code, amount FROM measurements ORDER BY code"},"columns":{"id":"code","mass":"amount"},"numeric":["mass"],"missing_by_column":{"mass":["ND"]}}
```
columns 从左列映射到右列，覆盖所有待比较字段。标识符保留前导零。numeric 和确证的缺失码用左列名写在根层。两个来源按映射后的行值与出现次数比对，行序不同可以相等。必须先确认版本、单位、粒度与空值口径，SQL 数值读取遵循驱动实际精度。检查 reconciliation.json 的两份哈希、查询、行数和匹配数。差异会写入 differences.csv 并以非零状态退出，按两侧记录号查证。禁止合并同一份观测的两种副本。若仅有一个来源，按实际工单分析并如实说明无法交叉核对。

## 操作细节与复核

missing_by_column 可逐列声明缺失码，示例为 {"y":["","ND"]}。趋势图保留横坐标已知但响应缺失的位置，在那里断线并写入 missing_y_at_x。完全未记录的时间点需先按真实采样日程建立缺测行，禁止根据视觉间距猜测。每组相同横坐标重复出现时先核实重复测量设计。横轴应为数值，日期可在工作脚本中显式转成日期类型再调用 render。

marks.csv 的 source_index 从 0 起，对应已读入的记录序号。series.csv 给出每组 n、最小值、四分位及最大值。逐组回查图注与这两张表。对数纵轴若有零或负值，检查单位和变换依据，保留原始值，禁止平移数据来通过检查。

## 最小调用示例（合成）

points.csv 有 x,y 两列和两行 1,2 与 3,5。把下列内容写入 plan.json，执行绘图命令。示例输出是两个点、对应两条 marks 记录和三种格式的同一张图。

```json
{"file":"points.csv","numeric":["x","y"],"x":"x","value":"y","plot":"scatter","xlabel":"Time (s)","ylabel":"Signal (mV)"}
```
