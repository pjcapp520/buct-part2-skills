# 把原稿对象、目标版式和来源同时对应起来

## 精简计划与可复跑编辑

brief.py 接收完整工单字段和精简页面。以练习模板 theme.pptx 为例，用 python -c "from pptx import Presentation; Presentation().save('theme.pptx')" 创建空模板。下面为自建练习材料，例中记录 A 的第 1 行只给出了一个读数。将计划存为 brief.json 并执行 python "$S/brief.py" brief.json talk。

    {"case_id":"demo","audience":"组会","count":1,"seconds":20,"template":"theme.pptx",
     "pages":[{"layout":0,"title":"本次读数为 3 mV","body":"单次测量，不估计重复性",
     "claim":"记录 A 只提供了一个观测","seconds":20,"evidence":["记录 A 第 1 行，3 mV"],
     "change":"转写读数，补充样本限制","uncertainty":"无重复测量",
     "notes":"请看读数单位。只有一次观测，无法判断稳定性。下一步需核实是否存在重复记录。"}]}

1. title 和 body 仅匹配唯一标题和正文或副标题占位符。layout 可用真实版式名或从零起的编号。没有唯一匹配时换用 objects 和数值 slot。共享母版、版式、字体与禁放区可放到 defaults。--plan-only 只展开计划，在 review-targets.json 检查每页的时段、目标和锁定对象。通过后执行 python "$S/deck.py" build talk/reviewed-plan.json built 并渲染 built。直接生成则渲染 talk。
2. 实际论文优先用 papers 登记路径，页级 cite 数组可写 {"paper":"main","page":2,"quote":"单位及上下文原句","literal":"单位","slot":"title"}。物理页码从 1 开始，quote 应能在单块中唯一命中。literal 是同时出现在原文及指定可编辑对象的短语，按需添加。转述不强求字面相同，直接检查图表、条件和上下文。
3. 基于练习成品修改时指定 mode=in_place、source=talk/presentation.pptx。保留 count、audience、seconds、case_id 和 pages，页中沿用经核实的 claim、evidence、uncertainty、change 和 seconds，去掉 title、body。写 "replace":[{"old":"本次读数","new":"记录 A 的读数"}]。可加 id 及从零起的 row、col 区分单元格。对原文同时匹配，重叠或多义时停止。省略 notes 沿用非空原备注。若工单要求同步改备注，须显式写出完整新备注。
4. 迁移练习成品时用 mode=transfer，填 source 和实际新 template。按目标版式设置 layout，以 "take":[{"id":2,"slot":"title"},{"id":3,"slot":"body"}] 取代 title、body。核实来源 ID 后再使用。page 默认同页，可设置来源页码。无对应槽位时改用 box 四个页面比例。按计划重写 notes，逐页检查 source-coverage.json 和 template-checks.json。复杂图、裁切图、组合对象、公式及合并表格需原生专项处理。工具不将其悄悄截图替代。
5. 所有路径相对计划。结果包含 presentation.pptx、content-map.json、speaker-notes.md、evidence.json 和 reviewed-plan.json 等。按工单筛选文件，预览要用实际导出的 PDF 及逐页 PNG。检查大字标题中的科学结论是否带对单位和适用条件。PowerPoint 与 LibreOffice 的排版可能不同，以实际交付渲染器复核。

## 文件改名和回查

工作目录中准备 files.json，每条 from 相对清单，to 相对输出目录。下面仅示范文件映射。

    [{"from":"run/report.md","to":"analysis/report.md"}]

在 SKILL.md 的最后两条命令上都加 --artifacts files.json。带 --finalize 时先检查来源和目标再逐个复制，复查时只读。工具核对扩展名、文件结构及 SHA-256。重复运行会保留相同文件，遇到旧版本冲突则停止。不要指定 result.json 或越界路径。若改变相对位置，先修正 HTML、脚本和配置中的相对引用，保持预览及依赖的目录关系。对不需改名的文件也可自行复制。映射保留在工作区。

## 换数据时

Python 3.10+。每次在新工作目录中用真实列名、对象和路径重建配置。保存输入摘要、实际调用命令和运行版本。先用下方合成例子在空目录检查环境，再改一个条件验证错误能否定位。仅在任务要求时随结果交重跑所需代码。不得打包来源无关的材料、正式样例答案或自报平台评测成绩。

## 从原文字面值追到实际投影

    python "$S/paper.py" --find paper-index.json "5 mg"

先检查候选的页号、块号、文字和上下文。命令最多展示前 20 个位置，并不能理解科学含义。将可唯一定位的引用写入该页的 evidence。需要原样显示的重要短语可另加 claim_checks，例子如下。

    "evidence":[{"paper":"main","page":2,"quote":"Dose was 5 mg"}],
    "claim_checks":[{"ref":{"paper":"main","page":2,"quote":"Dose was 5 mg"},"literal":"5 mg","slot":0}]

引用必须在同页绑定。literal 同时出现于原文引用和一个可编辑文本对象或独立表格单元格中。可用 slot 指定实际占位符或用 id 指定保存后的形状，in_notes=true 可要求备注也保留该原话。打开 claim-trace.json 检查来源摘要、物理页、块和目标框，核对 render-checks.json 里的 claims。导出后只在绑定框内复查字面值。转述、跨单元格数字、图中标注或转曲文本需保留真实依据并直接检查。显示名和单位不同的图表按原始 CSV 绑定，不强行改写原句。

## 可复跑的编辑与迁移计划

slide-plan.json 相对它所在的成品目录重新定位 source、template、papers、tables 和外部图片。保留原有相对目录树，用 python "$S/deck.py" build talk/slide-plan.json rebuilt 重跑。计划记录 input_sha256，原材料变化将停止重跑。确认新版来源后从原始计划重建，避免将旧证据贴到新版演示稿。

跨模板时，可让原生对象同时接受 CSV 校验。表头要与原始表格或图表的系列名逐字一致。下面示意把旧稿第 2 页的形状 4 绑定到 tables.log，并按目标占位框重建。

    {"kind":"native","from_page":2,"from_id":4,"slot":1,
     "cells":{"source":"log","records":[1,2],"columns":["Batch","Reading"]}}

脚本先读取实际类型及内容，再逐项比对 CSV。若工单要求纠错，原稿与 CSV 冲突时改用有旧值和来源约束的定向修改，不能声称是无损迁移。chart_options 记录可读的坐标轴标题、图例和显式范围。支持单一绘图区的簇状或堆积柱条图及折线图。组合图、带复杂标签的图、合并表格、裁切图片和外部关系均须单独处理。核对映射、备注、图例顺序、数据标签、轴范围、原始工作簿和导出件。

## 让结果字段直接对应成品

工单需要从其他 JSON 复制数值或数组时，可为 check_case.py 的 --finalize 和复查命令都追加 --bindings map.json。先用原始工单确定字段含义。映射文件是一个数组，每条给出相对这个文件的来源路径、来源键路径、结果键路径。数组下标从零开始。例如下面把统计文件中的总条数写入草稿已有的 summary 对象。

    [{"file":"analysis.json","source":["records"],"target":["summary","n"]}]

这是接口示例。按实际文件替换，草稿要包含父对象和其余必需字段。值以文件中的 JSON 类型为准。程序拒绝冲突、重复映射或用 result.json 自证，未通过检查时保留旧结果。重新生成上游文件后，应重新执行复查。结论、状态、解释和不确定性只能按实际完成情况填写。工单要求舍入或另作推导的值请显式计算并记录精度，不做直接映射。

## 在真正的导出件中核验字体与行数

例如某模板要求标题保持一行、字号不低于 28 pt，按该页占位符真实编号填写以下片段。

    "slot_typography":[{"slot":0,"min_pt":28,"max_lines":1}]

需要时增加 max_pt、fonts 和 colors。fonts 为允许的 PDF 字体名列表，忽略子集前缀，常规体与粗体可能对应不同名称。colors 使用形如 ["#153352"] 的 RGB 字符串数组。仅对有明确框和可读取文本的占位符使用，不套用到图片或图表上。

render-checks.json 逐页记录实际字体、字号、色值、行数和 issues。文字转曲、裁切、可见区域混入别的对象时需人工复核。先纠正字体和真实版式，再压缩措辞或经许可拆页。用 consistent_slots 独立约束跨页位置，另用源稿映射检查迁移覆盖。

# 参数、示例与特殊情况

## 从原稿逐个清点到目标模板

对照 source.json，给每个源页顶层对象分配去向。纯迁移对象优先写 kind=native、from_page 和 from_id。改写或合并文字的目标对象另加 `"source_objects":[[2,7],[2,9]]`，数字分别表示源页和实际对象 ID。拆页时让同一来源指向多个目标。只在工单允许时省略对象，并在计划根层 omissions 中列出 page、id 与非空 reason。

最后一轮在计划根层启用 `"require_coverage":true`。读 source-coverage.json，核对总数等于已映射加已说明省略的数量。exact_fields 表示已按回读值核对指定属性，review_wording 为真时逐字检查改写。核对裁切、旋转、链接、动画、组内子对象及页脚。标题超长先换成同一母版的宽标题版式，再按语义换行。保持示意图纵横比，避免在宽屏上直接拉伸 4∶3 原稿。

## 为固定页眉、标识和页脚预留空间

从实际母版、版式和样稿的渲染件测量不可遮挡区域，按页面分别设置 reserved_boxes。例如 "reserved_boxes":[[0,0.96,1,0.04]] 表示底部 4% 的矩形，数值按目标页宽高归一化，顺序为左、上、宽、高。仅标记必须空出的矩形，模板允许内容进入的占位区按原规则处理。

生成后程序核对保存下来的幻灯片顶层对象边框，跳过空的文字占位符。用 page-checks.json 核对有效区域，用 layout-audit.json 找出具体错位的槽位。失败时移入正确槽位或拆分内容，再核对来源覆盖。旋转、阴影、母版图形及实际溢出须用真实预览检查。

## 先测两套版式，再迁移

分别 inspect 起始稿和目标模板。列出画幅、主题、字体槽、版式名、占位符 idx/类型/矩形、固定元素、页码页脚、安全区和目标模板示例页。用解包后的 ppt/slideMasters、slideLayouts、theme 和关系文件判断真实继承。将来源页的标题、正文、图、表、注释和引用按角色归类，建立“源页/对象 → 目标页/母版/版式/槽 → 内容与变换 → 验收”表。标记不可裁剪区域、公式、注脚和必须原样保留的图元。

用目标文件作为 deck 的母体，计划填写 source 和 template，采用模板建页模式。按必需占位符匹配、可用面积和阅读顺序选择版式。对齐版心、标题锚点、图注基线与页脚保留区。优先继承字体、字号和主题色；缺槽才用对齐母版网格的新增对象，并记录原因。画幅改变时重算可用内容框，图片按 min(容器宽/原宽,容器高/原高) 等比缩放，避免拉伸、切图例与切标尺。大表可分组并重复列头，严守固定总页数。保持原图矢量关系时另做原生复制和关系重建，不能整页截图。

复核每页 slide → slideLayout → slideMaster → theme 均在目标链，核对字体实际替换、颜色对比、边距、章节/页码、源图摘要、可编辑表格和图表底数。按角色统计各页锚点偏差，用原稿页号对照内容覆盖和排除原因；即使布局变化也要核对每项数据、单位与引用。素材缺失或超出原生支持时列明受影响的页与对象。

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

用 inspect 对照源稿对象 ID 和目标模板的版式、槽位。迁移简单对象可用 {"kind":"native","from_page":2,"from_id":4,"box":[0.08,0.26,0.43,0.42]}。页号从 1 起，ID 使用源页实际值。支持原生文本内容、未合并的表格、单绘图区分组柱图及带标记的折线图、未裁切图片。图表从原始类别和系列值重建为可编辑对象，表格保留单元格文本，样式由目标模板决定。逐项复核原格式、单位、误差线、特殊数据标签、数值精度及轴范围，必要时使用原生关系复制。合并表格、多层类目和已有裁切需单独审阅。

按页把 source_ref、from_page、from_id 对回对象清单。用 template-checks.json 检查真实关联，以 speaker-notes.md 和 slide-plan.json 回查时间与备注，再逐页确认视觉结果。

## 操作细节与复核

计划中给图片写 from_page 和 from_id，其他对象可附 source_ref 指向原页和对象。content-map.json 保留这些定位与目标对象 ID。先用 inspect 输出选定 master、layout 及槽，再从真实目标模板建页。脚本核对每一页实际关联的版式、母版与主题摘要以及画幅。template-checks.json 记录核对结果。若主题为空或模板使用异常关系，需解包复查后标为部分完成。

在 objects.json 检查图片摘要、表格内容、图表 XML 和内嵌工作簿。对照源图确认裁剪状态、缩放比例、图例及注脚。图表重建后内部文件摘要可能不同，核对类别、系列、底数和单位，不能仅凭摘要判断数值变更。

## 最小示例

在临时目录运行 `python -c "from pptx import Presentation; Presentation().save('theme.pptx')"` 制作仅供练习的空模板。以下源材料为假设的记录 A 第 1 行“示例读数为 3 mV，未做重复”。将下列内容存为 plan.json。执行 `python "$S/deck.py" build plan.json demo` 与 `python "$S/render.py" demo`。示例产物为一页原生标题、说明和备注的 demo/presentation.pptx、对应台账及实际导出的 PDF/PNG。

```json
{"case_id":"demo","template":"theme.pptx","count":1,"seconds":25,"audience":"组会","pages":[{"layout":0,"role":"观察","claim":"示例读数为 3 mV","evidence":["记录 A 第 1 行"],"uncertainty":"无重复测量","change":"从记录提取现场观察","seconds":25,"notes":"先说明仪表单位，再指出仅有一次记录，无法估计重复性。","objects":[{"slot":0,"text":"示例读数为 3 mV"},{"slot":1,"text":"单次测量  ·  记录 A 第 1 行"}]}]}
```

迁移练习在示例计划增加 `"source":"demo/presentation.pptx"`，以另一份真实目标模板替换 template，重新 inspect 后调整 layout 和 slot 并输出到 demo2。示例预期为来源主张一致、版式链指向目标母版，按页核对实际结果。

## 数值和布局如何复核

若材料含可靠的 CSV 或 TSV，计划根层可加入 "tables":{"obs":{"file":"readings.csv"}}。图表或表格对象加入 "cells":{"source":"obs","records":[1,2],"columns":["Batch","Reading"]}。数据记录从表头后第 1 条起，列按指定顺序排列。图表首列作为类别，其他列需为能保留精度的有限数。表格原样保留数字字串。文本或单格修改只选一格，prefix 和 suffix 可补充获准的文字与单位。修改图表时用 chart_values 保留 before 条件。已写入的文字或数据与选中值冲突时先回查输入。

核对 cell-sources.json 与 evidence.json。saved_value_match 表示保存后回读的目标字段与选取的源值相符。对新建、替换数据和原生迁入的类别图，workbook-checks.json 还核对了嵌入式单表 XLSX 的类别、系列名称与值。遇到外部链接、复杂公式或多层类别时，保留源件并另做针对性处理。指标含义、单位和论断需另行核实。

layout-audit.json 中的 delta_xywh 对照原版式框，within_slot 为空表示没有可比较的框。按实际工单和预览判断偏移。真实 PDF 导出后检查 title_matches_pdf 和 check_text_position_ids，页序、缺字、裁切和跨框要逐项回看。
