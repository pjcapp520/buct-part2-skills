---
name: revise-deck
description: 按学术汇报工单生成或局部修订真实起始稿，保留未改对象、证据编号、原生图表、讲者备注及逐页差异。
---

# 学术演示稿的生成与定点修订

把每条指令定位到起始稿的页、对象 ID、原值和要保留的属性，先验证旧值再改。区分整稿创建、内容调整和纯格式修复。只改一个数字时查找同一结果在图表、表格、标题和备注中的其他出现，按授权同步，再比较变化清单与工单。

## 局部改稿的复核顺序

先写一份变更清单，逐项列出源页、对象 ID、改前值、依据和新值。一个段落有多处改动时先合并指令，多个表格单元格分别用 row 和 col 定位。相同目标重复写入会停止。若还需调整位置，另用 move。保持已有备注时设置 keep_notes，证据或数字变化需要说明时同步更新备注。

读 changes.json。除核对可见文本外，还要排查 object_xml_sha256 变化，定位纯样式、层级或关系变化。XML 摘要可能因序列化而变化，需回看实际对象。对照原件与新稿的页面导出，重点看相邻两个未改动区域，记录有意变化和剩余风险。

## 把每条修订落实为可复核的对象和可见文字

在 in_place 的 pages 条目中给不可改的原对象填 protect_ids，例如 "protect_ids":[3,6]，编号来自本页 inspect。对改动的页设置 must_show 与 must_not_show 两组短语，分别填写新措辞和必须消失的旧说法。尽量包含相邻词，避免把其他上下文中的合法文字算成错误。需保留的讲稿短语可填 notes_include。

build 逐个比较受保护对象的结构、位置及可读取的内容指纹，并将结果写入 page-checks.json。导出后运行 render.py，按 render-checks.json 的 missing_phrases 与 forbidden_phrases 逐页复查。失败时先确认页码、改动范围和是否误用旧 PDF，重建后再交付。图内文字和动画仍需目视复查。

## 开始工作

以工单的原始字段、语言、文件名和验收标准为准。先读 /input/case.json、任务说明和实际附件，核对资源清单中的工具和限额。输入保留原件，示例只演示调用。以下命令在评测环境使用，其他位置相应调整路径。

```sh
S=/skills/weekly-skill
mkdir -p /app/work /app/output
cd /app/work
python "$S/check_case.py" /input/case.json --plan worklist.json
```

在 worklist.json 逐项补验收依据。字段名中的 [] 表示数组成员，required_here 只描述该层要求。文件缺失或摘要不一致时先复核路径和版本，登记受影响的结论。每轮用独立工作目录，保留前次核验结果。先生成工单指定实物，再核对内容与证据，最后填写结果文件。

## 选择工作模式

先读起始稿和修改工单，生成“指令 → 原页/对象 ID → 原文或原值 → 证据 → 预期变更 → 验收方式”表，标注必须保留对象、术语、页数和引用。每轮以确认版本为基线，保存源稿哈希和可回滚副本。局部修改且模板、页数、页序与工单匹配时首选 in_place；要求换母版或增删页时按目标模板重新绑定内容并保留源页映射。纯生成模式从论文的问题、设计、关键对照、限制、结论构造主线。

按受众重写时，给跨专业听众先交代问题和量纲，给同行突出对照与方法，给评审明确局限和可复核依据。短版把推导细节移入备注，长版补有证据的解释。中英改写先固定术语和符号。数值变化同步更新数据表、图表、图注、标题、备注和引用；无精确源数据时只引原图。对只能修改个别文字的对象用 run 级编辑。未改页保留全部原备注和原始对象，避免无意重排。

完成后对比两次 inspect 清单。逐页比对布局、形状 ID、文字、数表、图片摘要、位置及外部引用；有意变更逐项匹配工单。原稿也实际导出，同尺寸页图差异按变更区域复核。若标题修改引起图表或页脚差异，回到原稿调整，禁止把意外差异合并入已批准的修改。提交逐页差异表、未改项证明及剩余问题。

## 取证与策划

读取 /input/case.json、task.md、material.json、artifacts/slide-workorder.json 和实际附件，按工单逐项锁定模式、听众、语言、时长、页数（含封面/备份页的口径）、来源覆盖、不可修改元素、交付名称和不确定性规则。对原始文件算 SHA-256。读取原 PDF 的文本、页图和表格。用 PyMuPDF 逐页 get_text("blocks") 和 get_pixmap；多栏按坐标排序，扫描件转页图再 OCR。对负号、上下标、统计量、脚注和坐标刻度回看页图。加密、缺页、矛盾版本或读不出的值单独登记，不能从文件名或缩略图反推。

为每个证据单元建 ID，字段至少含文件、PDF 物理页和印刷页、章节或图表及分面、原文短摘或表格单元格、对象/分母、数值及单位、实验条件、误差定义、支持的主张与不能支持的外推。不同版本冲突保留双方定位。逐项标记直接摘录、重算（附公式及输入）、作者解释或局限。按页建立反向索引，核查所有要求使用的来源；未用项写原因。数字没有精确来源时只引用原图，保留图例、标尺、图注和原编号。精确数据可使用原生表格或带工作簿的图表。

## 调用与依赖

Python 3.10+，可在独立环境安装 `python -m pip install "python-pptx>=1.0,<2" "Pillow>=9" "PyMuPDF>=1.23"`。渲染需要 LibreOffice Impress 和所需字体，或已有的真实 PowerPoint 导出件。先核对环境清单和可执行文件。S 指向 /skills/weekly-skill，创建输出与工作目录。按实际路径运行。

```sh
S=/skills/weekly-skill
mkdir -p /app/work /app/output
cd /app/work
python "$S/deck.py" inspect /input/artifacts/target-template.pptx template.json
# 编辑或迁移有起始稿时执行
python "$S/deck.py" inspect /input/artifacts/starting-deck.pptx source.json
python "$S/deck.py" build plan.json /app/output
python "$S/render.py" /app/output
python "$S/check_case.py" /input/case.json /app/output
```

先 inspect，读母版、版式、占位符 idx、源对象 ID、Notes、表格和图表，完成下述计划再 build。最后一条命令在自己按工单写好 result.json 后执行。

如需核对 PDF 引文，先用 python "$S/paper.py" 文件.pdf index.json 在工作目录生成物理页与文本块索引。计划根层可用 papers 字典从代号映射到 PDF 路径。证据项含 paper、page、quote 时要求在指定物理页唯一定位，必要时加 block。仅给图号或自由文本时，人工对照证据，勿宣称已核验引文。

build 回读模板结构和证据清单。render-checks.json 另列小于 12 磅的文字、超出页面边缘的文本框、可能缺失的表格单元格、备注状态和对象重叠。重叠提示以交集占较小对象面积超过 2% 为起点，需逐一判断。字号和重叠提示用于定位，正式验收遵循工单。编辑 PPTX 后要同步证据映射和预览，旧摘要不一致时先恢复正确版本。

## 页面计划和对象绑定

plan.json 的 template、source 路径相对于计划文件或使用绝对路径。count、seconds、audience 对应工单。每页记录 role、核心 claim、可复查 evidence、seconds、notes、change、uncertainty。证据可为定位对象数组，绑定到具体对象的 evidence 优先。保留原页号、版本、变更原因、保留项与遗漏解释。复杂约束写入每页的附加字段。正文短于讲稿；备注串联上一页、该页怎么读图、关键数值的边界和下一页问题，逐页填入真实演讲者备注。按内容难度分配秒数，求和核对总时长。

- 模板建页用 master、layout（均从 0 起）。优先用真实 slot（占位符 idx），由母版继承标题、主题色和字体。查看页脚、编号、装饰和主题 XML，避免遮挡；确需新增时将工单要求的页脚或编号放入保留区。不要假定版式名称对应固定序号。模板示例页会在建稿时移除，先提取必须保留的样例元素。检查 build 前后主题和继承关系。
- objects 的 text 用 `{"slot":0,"text":"..."}`，有硬性要求时才设 font、pt。普通对象的 box 是相对幻灯片宽高的 [左,上,宽,高]，0 到 1。以实际占位框为首选。表格用 kind=table、含表头的二维 rows、box；图表用 kind=chart、style=column 或 line、categories、series（名称到等长数组）、axis（含单位）、box。不要用等间隔类别图表示不等间距数值。图片用 kind=picture、file 或 from_page（从 1 起）及 from_id、box，按原比例居中。非文本对象使用 slot 时会占用原槽位的矩形，形成独立原生对象；要求保留特定占位符关系时改用对应占位符插入 API。
- 局部编辑用 mode=in_place 和 source，每页一一对应。现有对象按 id 定位。在同一段落内改动唯一片段时给 replace_run 数组 [旧串,新串] 与完整预期 text。表格单元格用 kind=cell、row 和 col（从 0 起）、text。移动对象用 kind=move 加 box。完整替换文字会重置局部格式，含公式、超链、复杂样式的段落需保留原 runs 定向操作。脚本不自动迁移 SmartArt、动画或外链；碰到需保真对象，解包对照关系和原件，记录实际处理边界。
- 使用科学单位完整的短标题和直达证据的图注。按目标字号测行宽，先去冗余、调整层级或移细节到备注，再换版式。多面板保留顺序和标识，标题、轴、图例和来源都要在安全区内。缺字先查 fc-match、fc-list :lang=zh 及字形覆盖，再选许可的同度量字体，记录替换及重新排版结果。

## 渲染、回读与交付

build 写出 presentation.pptx、content-map.json 和 objects.json，并回读页数和备注。render.py 调用隔离的 LibreOffice 配置实际转换，再将 PDF 每页渲染为 slide-NN.png，保存 render-checks.json。其他引擎已真实导出时用 `--pdf 路径` 并记录引擎及版本。核对 PDF 页数、尺寸、字体、字形替换、越界对象、文本缺失清单，再按原比例看每张预览的溢出、重叠、错位、边缘裁切、图文对应和图表单位。抽查标题能编辑、chart 仍挂数据、table 存单元格、图片可替换，核对备注和源文本；不能以解析通过替代视觉核验。发现问题修改计划重建重渲，旧预览不得沿用。没有可用引擎时保留 PPTX 和失败记录，按 partial 说明缺少哪些实测。

交付时按合同保留真正的源稿、PDF、预览、页序与时长、主张来源、模板/字体版本、核查和变更记录。工单要求独立文件时将台账拆为指定文件。按原始类型填写 result.json，特别核对 case_id、status、editable_source、export_artifact、content_map、compliance_checks、exceptions 及其他必需字段。字段要求内嵌对象时不能只填路径。针对每条限制记录实际证据、结论与尚未确认的风险。所有示例均为合成输入。

## 按工单执行与回查

编辑数值前用 inspect 获取对象 ID，回到原论文或数据表逐值确认。简单原生分组柱图或带标记的折线图可用 {"kind":"chart_values","id":4,"categories":["A","B"],"before":{"Reading":[2,8]},"series":{"Reading":[2,3]}}。示例假设原资料已确认第二个值应为 3。系列顺序、原值或类别不符会停止。替换数据时保留图表对象，并同步内嵌工作簿。表格用 {"kind":"cell","id":5,"row":2,"col":1,"before":"8","text":"3"}，行列从 0 起。两处更正和所有引用数字都要写进 change，回读 changes.json，并用原始资料复核。

复合图、外链数据、多层类目、日期轴和合并表格需逐对象另行处理。对象摘要用于找差异，无法验证版式质量。核对 slide-plan.json、speaker-notes.md、备注、图中标签和渲染页，特别检查未申请修改的内容是否仍然完整。

## 操作细节与复核

replace_run 可以跨同一段落中的多个普通文本片段，要求旧串只出现一次且完整目标 text 一致。新文字继承首个命中片段样式，保留区间外的文字和样式。公式、域、超链接、软换行或需多种样式的替换请逐节点操作。保留原备注时在该页指定 "keep_notes":true 并略去 notes，前提是起始稿已有完整备注。需要改讲稿时给出新 notes。

核对 changes.json 的对象 ID、变更前后文本或数据、备注是否变化和保留对象数。未授权对象的清单发生差异时停止。清单能比较对象内容、图表 XML、嵌入工作簿、图片摘要和几何，纯格式变化需再对照源稿预览。

## 最小示例

在临时目录运行 `python -c "from pptx import Presentation; Presentation().save('theme.pptx')"` 制作仅供练习的空模板。以下源材料为假设的记录 A 第 1 行“示例读数为 3 mV，未做重复”。将下列内容存为 plan.json。执行 `python "$S/deck.py" build plan.json demo` 与 `python "$S/render.py" demo`。示例产物为一页原生标题、说明和备注的 demo/presentation.pptx、对应台账及实际导出的 PDF/PNG。

```json
{"case_id":"demo","template":"theme.pptx","count":1,"seconds":25,"audience":"组会","pages":[{"layout":0,"role":"观察","claim":"示例读数为 3 mV","evidence":["记录 A 第 1 行"],"uncertainty":"无重复测量","change":"从记录提取现场观察","seconds":25,"notes":"先说明仪表单位，再指出仅有一次记录，无法估计重复性。","objects":[{"slot":0,"text":"示例读数为 3 mV"},{"slot":1,"text":"单次测量  ·  记录 A 第 1 行"}]}]}
```

继续在示例计划加入 `"mode":"in_place","source":"demo/presentation.pptx"`，将首页 objects 改为 `[{"slot":0,"replace_run":["示例读数","单次读数"],"text":"单次读数为 3 mV"}]`，更新 change 后输出到 demo2。对比两次 objects.json，检查数值、单位和副标题保持一致。

## 数值和布局如何复核

若材料含可靠的 CSV 或 TSV，计划根层可加入 "tables":{"obs":{"file":"readings.csv"}}。图表或表格对象加入 "cells":{"source":"obs","records":[1,2],"columns":["Batch","Reading"]}。数据记录从表头后第 1 条起，列按指定顺序排列。图表首列作为类别，其他列需为能保留精度的有限数。表格原样保留数字字串。文本或单格修改只选一格，prefix 和 suffix 可补充获准的文字与单位。修改图表时用 chart_values 保留 before 条件。已写入的文字或数据与选中值冲突时先回查输入。

核对 cell-sources.json 与 evidence.json。saved_value_match 表示保存后回读的目标字段与选取的源值相符。对新建、替换数据和原生迁入的类别图，workbook-checks.json 还核对了嵌入式单表 XLSX 的类别、系列名称与值。遇到外部链接、复杂公式或多层类别时，保留源件并另做针对性处理。指标含义、单位和论断需另行核实。

layout-audit.json 中的 delta_xywh 对照原版式框，within_slot 为空表示没有可比较的框。按实际工单和预览判断偏移。真实 PDF 导出后检查 title_matches_pdf 和 check_text_position_ids，页序、缺字、裁切和跨框要逐项回看。

## 回读与交付

把工单要求的成品放入 /app/output。中间结果按需留在工作目录。核对每个路径在交付目录内存在且能重新打开，按原始 output_contract 在 /app/work/draft.json 写入实际观察、定位信息、完成状态、限制和其他必填值。没有依据的字段采用工单规定的缺失表示并说明影响。区分缺素材、证据矛盾和工具失败，保留已经核实的部分及恢复步骤。

```sh
python "$S/check_case.py" /input/case.json /app/output --finalize /app/work/draft.json
python "$S/check_case.py" /input/case.json /app/output
```

第一条命令只补原 case_id 及有明确规定且文件已存在的必填 path 值，检查通过才替换 result.json。第二条重读落盘结果。修正报告中的字段位置后重试，留意旧结果。检查器覆盖常用字段、嵌套类型、枚举、路径、部分文件头及 Office 包结构。另行核实自定义约定、复杂 Schema、内容语义和交付目录。若无 output_contract，直接按任务说明组织结果并逐项回读。
