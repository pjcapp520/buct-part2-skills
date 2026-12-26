# 先确定编码问题能否按字典修复

## 汇总表的复合记数法

只在字典采用乘十幂写法时启用 scientific_product。按实际规则声明 embedded_unit、thousands 和 decimal，不要猜测逗号的含义。对一行键为 A、读数为 2.5×10³ µg 的两列表 id,x，下面的 rules.json 可用于练习。目标结果为 2.5 mg。原串和换算状态同时保留。

    {"keys":["id"],"fields":{"x":{"target":"mg","units":{"µg":["0.001",0]},
     "embedded_unit":true,"scientific_product":true,"thousands":",","missing":{"ND":"unobserved"}}}}

识别带明确尾数、乘号、10 和指数的字面值。仅有上标、单位冲突及分组错误的读数交给人工复核。比较限值保留方向和换算后的界限，不能当成点值。qc.json 中 metric_balance 以裁定前的原表为准，按列、指标和单位记录 total、numeric、without_value、空值来源及键异常记录号。裁定后从 resolved.csv 或 delivery.csv 另数，注明分母变化。修复码表和单元格裁定的适用条件见后文。

## 文件改名和回查

工作目录中准备 files.json，每条 from 相对清单，to 相对输出目录。下面仅示范文件映射。

    [{"from":"run/report.md","to":"analysis/report.md"}]

在 SKILL.md 的最后两条命令上都加 --artifacts files.json。带 --finalize 时先检查来源和目标再逐个复制，复查时只读。工具核对扩展名、文件结构及 SHA-256。重复运行会保留相同文件，遇到旧版本冲突则停止。不要指定 result.json 或越界路径。若改变相对位置，先修正 HTML、脚本和配置中的相对引用，保持预览及依赖的目录关系。对不需改名的文件也可自行复制。映射保留在工作区。

## 换数据时

Python 3.10+。每次在新工作目录中用真实列名、对象和路径重建配置。保存输入摘要、实际调用命令和运行版本。先用下方合成例子在空目录检查环境，再改一个条件验证错误能否定位。仅在任务要求时随结果交重跑所需代码。不得打包来源无关的材料、正式样例答案或自报平台评测成绩。

## 字段级存储修复与指定格式

输入保留原字面值。以长表中的 reading 为例，下面是可加入 rules.json 的字段片段。basis 替换为真实的规则出处，缺乏依据时移除映射。

    "fields":{"reading":{"metric_column":"metric","unit_column":"unit",
      "metric_aliases":{"mis-M":{"to":"M","basis":"字典条目位置"}},
      "metrics":{"M":{"target":"mg","units":{"µg":["0.001",0]},
        "unit_aliases":{"Âµg":{"to":"µg","basis":"编码说明位置"}},
        "thousands":",","missing":{"ND":"unobserved"}}}}},
    "output_columns":{"id":"key","metric":"reading__metric","value":"reading__value",
                      "unit":"reading__unit","status":"reading__qc"}

别名只匹配原拼写并指向已知指标或单位，使用时产生 code-changes.csv。thousands 与 decimal 必须由字典支持并且不同。按三位分组验证，错误分组不强行去掉逗号。原单位、目标单位、数值和状态分列，__unit 是目标单位，不代表该读数有效。像 10³ 这样带上标的记号需人工确认。output_columns 按给定次序映射已有列。默认取 cleaned.csv，显式启用经批准的 resolution 才改取 resolved.csv。交付前用 qc.json 中的 projection、行数、文件摘要以及异常清单交叉核验，不因格式要求隐藏未解决的问题。

## 让结果字段直接对应成品

工单需要从其他 JSON 复制数值或数组时，可为 check_case.py 的 --finalize 和复查命令都追加 --bindings map.json。先用原始工单确定字段含义。映射文件是一个数组，每条给出相对这个文件的来源路径、来源键路径、结果键路径。数组下标从零开始。例如下面把统计文件中的总条数写入草稿已有的 summary 对象。

    [{"file":"analysis.json","source":["records"],"target":["summary","n"]}]

这是接口示例。按实际文件替换，草稿要包含父对象和其余必需字段。值以文件中的 JSON 类型为准。程序拒绝冲突、重复映射或用 result.json 自证，未通过检查时保留旧结果。重新生成上游文件后，应重新执行复查。结论、状态、解释和不确定性只能按实际完成情况填写。工单要求舍入或另作推导的值请显式计算并记录精度，不做直接映射。

## 有依据时生成独立的裁定表

第一次输出中的 _source_record 从 1 开始，不计表头。复制规则后，在顶层按需加下列对象。把摘要、行号和出处换成核对后的值。无授权的操作连同对应键一起省略。

    "resolution": {
      "source_sha256": "从本次 qc.json 原样复制",
      "decisions": [{"records":[5,6],"keep":6,"basis":"核准的修订记录指向第六行"}],
      "correct": [{"record":3,"field":"m","before":"ND","value":"250","unit":"mg","basis":"原表第三行的勘误单"}]
    }

    python "$S/clean.py" raw.csv approved.json reviewed

仅在全部完全相同行都确认为重复导入时才可另加 repeat_basis 并写入依据。每组默认留最先出现的记录，显式 decisions 优先。技术重复可能含独立信息，不能自动删。取舍必须覆盖完整重复组，不能跨指标。更正要求原字面一致、单位可换算，拒绝替换删失值。更正值写入字段的 __value，__qc 改为 source_correction，源字段不变。人工核实依据本身的可信度。

核对 retained + excluded 等于原始记录数。uncertain_groups 未清空时应注明未解决的组及对后续分析的影响。cleaned.csv、cells.csv、quality.csv 和 by_group.csv 均为裁定前证据。

# 参数、示例与特殊情况

## 判定重复记录前先确认指标相同

长表中的一个样本可以有多个指标。对同一个键的不同指标，哪怕数值与单位完全一致，numeric_agreement 也会写为 different_metrics。先查工单是否要求把指标加入业务键。对被判为同一指标的记录，仍须另核时间点、分组、分母、干预和原始来源，不能仅按数字去重。

回读 qc.json 中的 reread，unchanged_records 应等于原数据记录数，fields_checked 应等于记录数乘本次指定字段数，quality_groups 应等于质量表分层数。程序对照落盘表中的每个原字段、规范值、单位、状态和分类计数。表结构变动后从只读来源重跑。

## 先查缺失的键，再判断哪些行可能重复

键字段按 NFC 和去首尾空白比较，默认保留大小写、前导零、全角形式与上下标。只有字典明确允许时才设 casefold_keys。若样本号中 NA 表示缺失，给规则加 "missing_keys":{"sample":["NA"]}。此设置仅影响该键，不会把其他列里的 NA 一并清空。空白键始终缺失。

在 qc.json 内按 missing_key_fields 定位缺失分量。compatibility_collisions 记录经兼容规范化会混淆的不同键，exceptions.csv 中用 key_compatibility_review 标出。逐条回看原标识，确认 A²、A2 等是否代表同一试样。即使测量值相等也不自动合并。

## 从工单建立可逆规则

先找实际清洗工单、字典、各指标 QC、表注和数据快照。区分已发表汇总行和逐个观察值。汇总行只按工单修复存储或转录问题，禁止还原个体、补造缺失、推算总体或把跨行统计当作实验推断。以可见来源判定，绝不依赖假定存在的金标准文件。

1. 保存源文件哈希、编码、分隔符、表头、键和行列对照。保留空格、引号、前导零及原始字符串。SQLite 只读检查表结构和行数，显式取键并按稳定主键导出，区分 NULL 和空串。多行表头、脚注、合并单元格先显式转成带源行列的长表。来源补充的单元格要标注来源。
2. 按指标分开定义期望单位、允许的同量纲单位、倍率和偏移、缺失码、物理范围、有效位、方向、分母及判废顺序。百分数与比例、mg 与 µg、SD 与 SE、浓度与总量先看表注；无换算依据留空并记录冲突。标准化仅用于匹配，原文另存。日期先标明地区与时区。小数逗号、千分位、科学计数法、破折号及正负号逐类处理。对小于检出限的数保存限定符和阈值，不能直接用阈值参与求均值。
3. 执行 `python "$S/clean.py" raw.csv rules.json /app/work/audit`。Python 3.10+ 标准库，无安装项。keys 用工单业务键，casefold_keys 仅在大小写无意义时启用，编号永远保留字符串。fields 按列给规则，unit_column 指定原单位列或用 source_unit 常量。units 为源单位到目标单位的 [倍率,偏移]，用十进制字符串。长表可在字段中设 metric_column 及 metrics 字典逐指标选规则。配置中的单位写成 NFKC 标准化后的字符。min/max 为闭区间，decimal 可设为逗号。缺失码清单按指标完整填写。
4. `cells.csv` 输出记录序号、键、字段、原值、规范化单位、目标值和状态。`qc.json` 给出哈希、字段清单、各状态数量和候选重复组。记录序号从第一条数据起算，跨行 CSV 按记录计。对候选键逐列比对，精确重复按明确优先级留主副映射，冲突记录等待裁定。区间外值保留原文；若工单要求仅警告则另列原数及标记。有明确可逆修复依据才回填，记录公式和证据。分布异常只提示复核。
5. 按合同透视为清洗表、异常清单、规则表、字段级质量报告及可重跑代码。核对原记录数等于保留加可解释剔除，各指标有效/无效/缺失分母闭合，按键回查每个转换值及逆算误差。异常率按字段适用范围计。同量纲可画修复前后分布，标注 n 和单位；证据不足只报告差异。用冻结原表重跑比较业务输出。脚本只处理明确字典中的数值列，特殊脚注、复合不等式和来源裁决需在工作脚本中显式实现。

## 按工单执行与回查

按工单先给每个指标定义原始存储形式、换算公式和可保留的数值范围，再处理原始字符串。比如限定值 <3 mg 统一到 g 时，qualifier 存 <，normalized_limit 存 0.003，normalized 留空。无法确认阈值或单位时同时保留原串与问题标记。未检出不等同于缺测或零。对已发表的汇总统计，不据此重建原始个体或做总体推断。

打开 quality.csv，逐列、逐指标、逐单位核对 records = usable_numeric + without_numeric，再按 status_counts 区分缺失、截尾和异常。without_numeric_rate 只表示无可用数值占比。exceptions.csv 按单元格列出全部复核理由，同一格可有多种原因，不能重复累计。工单允许分布检查且各行可比时才在规则根层显式设 "iqr_review":true，至少四个有效值且四分位距为正才按 1.5 倍四分位距提示复核。原有数值保留。用 qc.json 中的摘要检查处理后文件是否变化。

## 操作细节与复核

除逐单元格账本外，cleaned.csv 保留每个原始字段和记录，增加 _source_record、_duplicate_group 以及每个选定列的 __value、__unit、__qc。只有 valid 或 converted 的结果可以在复核后进入下游。__unit 表示目标单位，原单位仍在原列。若某单位不可识别，规范值留空，绝不将空值填零。

按 qc.json 的 duplicate_details 复核 exact_repeat 和 different_raw_values。后者列出原始记录之间有差异的字段，同值异写也要列明。检查 incomplete_keys，禁止把缺失键归成同一个对象。规则字典在 Unicode 规范化后键冲突会停止。清洗表只追加列，如需去重，按工单另存保留行与被排除行的映射。

## 最小调用示例（合成）

`raw.csv` 内容为 `id,mass,u` 表头与 `007,5,mg` 一行。下面存为 rules.json 后执行第 3 步，示例输出的原值为 5，目标为 0.005 g，状态 converted，键仍为 007。

```json
{"keys":["id"],"fields":{"mass":{"unit_column":"u","target":"g","units":{"mg":["0.001","0"]},"missing":{"":"missing","ND":"undetected"},"min":0}}}
```
