---
name: scientific-data-graphics
description: 将科研表格或 SQLite 查询变为可复算的分布图、散点图或有序趋势图，同时交付图注、图元数据、矢量文件和检查记录。
---

# 从观测记录到可复核科研图

## 明确图要回答的问题

先把问题改写成一个可被数据支持的比较，列出横纵轴量、单位、组别、独立观测单位、聚合统计和误差含义。核对任务有无指定图型、面板、输出格式和分辨率。

## 从真实数据建表

1. 先查数据字典、快照版本、许可来源、测量单位、实验单位、键、重复测量和字段缺失码。核对 CSV 分隔、编码和首行是否为表头。列名两侧空白、科学计数法、前导零、异名映射均须有记录。分别统计空串、未测、低于检出限和真正的 0。比较独立 ID 与行数，重复值可能是独立观察。认真保留明确指定的来源变体。
2. SQLite 先查 sqlite_master 与 PRAGMA table_info，确认字段类型、单位和行粒度。显式 SELECT、表别名、连接键、ORDER BY，参数化过滤。连接前后对比行数、键基数、未匹配键和 NULL。独立 GROUP BY COUNT/AVG 与 Python 对账。快照和数据库若表示相同观测，按键定位差异，禁止拼接双计数。缺表、权限或查询错误要保留错误和受影响范围，仅经任务允许才切换来源。
3. 每行保留源定位。核对缺失前后各组 n，按物理范围和 IQR 标注疑点。先查单位、转录或批次，再按明确规则决定保留或排除，比较包含/排除的敏感性。每个过滤步骤保留原因、前后行数及受影响 ID。ID 一般不作连续变量。清洗规则、运行脚本、输入哈希、版本和命令随结果交付，源快照按授权保存。
4. `source.py` 读取 UTF-8 CSV/TSV、SQLite 只读 SELECT 或有指定 sheet 的 XLSX。配置 file 为实际路径，numeric 列出要转换的数值列，missing 为确证的缺失码数组，keys 为待核对键数组。SQLite 另给 sql 和可选 params。CSV 可给 encoding、delimiter。脚本遇非法数值或空表会停止。先按原始行号追溯，修复映射后重跑。其余任务特有字段、分组、查询和推断由你据实补写到工作脚本。运行前把下列示例配置改为本次真实合同；命令里的相对路径从当前工作目录解析。

## 绘制及独立复核

1. 比较连续分布用 distribution（原点、横向抖动、四分位距和中位数）；两连续变量用 scatter，以颜色和点形双重区分组别；有真实顺序的时间序列用 trend，先明确缺测段并断开连线。分类名次用点/条并给有意义顺序，长度编码从零起。组成比核对分母。高密度改六边形计数或透明小点，量纲不同分面，色标注明单位、上下限和截断值。禁止无序类别连线、暗示因果的标题或以面积夸大差异。
2. Python 3.10+，安装 `python -m pip install "pandas>=2" "numpy>=1.24" "matplotlib>=3.7" "Pillow>=9"`，XLSX 另需 openpyxl。运行 `python "$S/plot.py" plan.json /app/work/plot`。指定横轴 x（分布图可略）、value、group、plot、xlabel、ylabel。数值列均列入 numeric。使用 order 固定图例次序，font 指定本机含所需字形的字体，dpi、width_mm、height_mm 控制输出规格。对数轴标明底数并检查非正值。单面板超过 6 系列先分面并固定颜色映射。日期先解析并补刻度格式。扩展模式请复制脚本到工作目录改造。
3. 交付 figure.pdf、figure.svg、figure.png 中要求的格式、marks.csv、绘图脚本与配置、图注、审计记录。图例逐项对回数据。用原表按键重算极值、组样本数、一个点及一个区间，检查丢弃量。误差线若需另加，写明 SD、SE 或何种 CI，显著性注明检验、样本单位和校正，缺信息就省去。caption.txt 是初稿，补研究对象、单位、面板、条件、来源和局限。
4. 按期刊最终尺寸实际渲染 PDF，核对最小字号、负号、上下标、颜色和灰度、图例遮挡、字体嵌入和边界。用 `pdffonts` 或 PyMuPDF 检查字体，用 Pillow 实测像素与 DPI。字体告警或轴项太长时换可用字体、分行或加宽，重导后再查。plot-audit.json 的边界检测无法发现所有重叠。

## 最小调用示例（合成）

points.csv 有 x,y 两列和两行 1,2 与 3,5。把下列内容写入 plan.json，执行绘图命令。示例输出是两个点、对应两条 marks 记录和三种格式的同一张图。

```json
{"file":"points.csv","numeric":["x","y"],"x":"x","value":"y","plot":"scatter","xlabel":"Time (s)","ylabel":"Signal (mV)"}
```

## 运行与核验

安装目录记作 `S=/skills/weekly-skill`。启动时先建 `/app/work`、`/app/output`，读 `/input/case.json`、任务文件（通常为 `/input/task.md`）、`environment/resources.yaml` 和实际附件。运行 `python "$S/check_case.py" /input/case.json` 核对合同与清单。以任务和源文件为准，逐项记录文件名、类型、规定值及完成证据。清单哈希不符时核对版本，将受影响结果标为待核实。输入只读，中间件放工作目录。以下示例在独立临时目录演示接口。

在 900 秒、64 次请求内先产出可复核的核心文件，再迭代。结果文件放 `/app/output`。按原始 `output_contract` 填写 `result.json` 的每一个顶层字段，保留 `case_id` 原值、规定类型和路径。例子字段不能覆盖正式合同。状态、来源定位、方法、修改记录、假设、未解决项写入合同指定位置，必要时另附记录。区分缺材料、证据不足、执行失败，给具体影响和恢复动作。阶段失败先保存已验证的部分，未测项目标为未知。用严格 JSON，禁止 NaN/Infinity。最终运行 `python "$S/check_case.py" /input/case.json /app/output`，随后人工对照嵌套字段、非标准合同及内容。检查器只核根键、case_id 和显式 path 产物，不能代替专业复核。
