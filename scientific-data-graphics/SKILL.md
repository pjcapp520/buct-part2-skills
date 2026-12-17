---
name: scientific-data-graphics
description: 将科研表格或 SQLite 查询变为可复算的分布图、散点图或有序趋势图，同时交付图注、图元数据、矢量文件和检查记录。
---

# 从观测记录到可复核科研图

先读 /input/case.json、task.md 和实际材料，列出输出合同的原始字段、类型、文件名和核验方式。下文 S 指向 /skills/weekly-skill，命令在 /app/work 下运行。以案例的文件名、单位和提交结构为准。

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
~~~json
{"left":{"file":"snapshot.csv"},"right":{"file":"copy.sqlite","sql":"SELECT code, amount FROM measurements ORDER BY code"},"columns":{"id":"code","mass":"amount"},"numeric":["mass"],"missing_by_column":{"mass":["ND"]}}
~~~
columns 从左列映射到右列，覆盖所有待比较字段。标识符保留前导零。numeric 和确证的缺失码用左列名写在根层。两个来源按映射后的行值与出现次数比对，行序不同可以相等。必须先确认版本、单位、粒度与空值口径，SQL 数值读取遵循驱动实际精度。检查 reconciliation.json 的两份哈希、查询、行数和匹配数。差异会写入 differences.csv 并以非零状态退出，按两侧记录号查证。禁止合并同一份观测的两种副本。若仅有一个来源，按实际工单分析并如实说明无法交叉核对。

## 操作细节与复核

missing_by_column 可逐列声明缺失码，示例为 {"y":["","ND"]}。趋势图保留横坐标已知但响应缺失的位置，在那里断线并写入 missing_y_at_x。完全未记录的时间点需先按真实采样日程建立缺测行，禁止根据视觉间距猜测。每组相同横坐标重复出现时先核实重复测量设计。横轴应为数值，日期可在工作脚本中显式转成日期类型再调用 render。

marks.csv 的 source_index 从 0 起，对应已读入的记录序号。series.csv 给出每组 n、最小值、四分位及最大值。逐组回查图注与这两张表。对数纵轴若有零或负值，检查单位和变换依据，保留原始值，禁止平移数据来通过检查。

## 最小调用示例（合成）

points.csv 有 x,y 两列和两行 1,2 与 3,5。把下列内容写入 plan.json，执行绘图命令。示例输出是两个点、对应两条 marks 记录和三种格式的同一张图。

```json
{"file":"points.csv","numeric":["x","y"],"x":"x","value":"y","plot":"scatter","xlabel":"Time (s)","ylabel":"Signal (mV)"}
```

## 运行与核验

安装目录记作 `S=/skills/weekly-skill`。启动时先建 `/app/work`、`/app/output`，读 `/input/case.json`、任务文件（通常为 `/input/task.md`）、`environment/resources.yaml` 和实际附件。运行 `python "$S/check_case.py" /input/case.json` 核对合同与清单。以任务和源文件为准，逐项记录文件名、类型、规定值及完成证据。清单哈希不符时核对版本，将受影响结果标为待核实。输入只读，中间件放工作目录。以下示例在独立临时目录演示接口。

在 900 秒、64 次请求内先产出可复核的核心文件，再迭代。结果文件放 `/app/output`。按原始 `output_contract` 填写 `result.json` 的每一个顶层字段，保留 `case_id` 原值、规定类型和路径。例子字段不能覆盖正式合同。状态、来源定位、方法、修改记录、假设、未解决项写入合同指定位置，必要时另附记录。区分缺材料、证据不足、执行失败，给具体影响和恢复动作。阶段失败先保存已验证的部分，未测项目标为未知。用严格 JSON，禁止重复键与非有限数。最终运行 `python "$S/check_case.py" /input/case.json /app/output`。检查器核对 case_id、必填项、已识别的嵌套类型、枚举、数组长度和显式 path 文件。按报告中的字段位置逐项修复。复杂 JSON Schema、非标准约定、文件可用性和科研内容仍须人工对照。

## 交付前的最后一次检查

先照原合同制作 /app/work/draft.json，填入真实结论、证据、限制和其余必填项。运行 python "$S/check_case.py" /input/case.json /app/output --finalize /app/work/draft.json。它仅补入原始 case_id 和合同中 type 为 path、value 指向已有成品的必填路径，保留已填字段。验证通过后才替换 result.json。失败时修复草稿或实物，检查遗留旧结果。文件头与 Office 包结构检查只能识别部分损坏，需另做真实读取和内容复核。合同形式不同或未提供时按 task.md 自行编写结果，禁止用示例或猜测填补证据。
