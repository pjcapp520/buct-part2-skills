# 让换图后的角色、方向和节点数量保持一致

## 同一类图稿只写一次选择规则

以两张都有横线的 SVG 为例。每条目标线是带唯一 id 和 class="guide" 的 line 元素，第一张有两条，第二张有一条。确认该类有固定含义后，用这个最小计划。

    {"roles":{"guide":{"style":{"stroke":"#36425a","stroke-width":2}}},
     "selectors":{"edges":{"attribute":"class","tag":"line","value":"guide","role":"guide"}},
     "panels":[{"file":"a.svg","output":"left.svg","counts":{"edges":2}},
               {"file":"b.svg","output":"right.svg","counts":{"edges":1}}]}

运行 python "$S/series.py" plan.json run。检查 asset-map.json 中 matched_selectors 的逐图 ID 和数量、preview_sha256 与实际图。可按元素类型及 class 单词、id 或 data-* 字面值选择。排除 defs 等定义区，目标要有唯一 ID，每图每条规则都声明数量，可为零。同一节点不能重复绑定。非语义类名改用手工 bindings。内嵌 CSS 先执行 python "$S/series.py" inline source.svg copy.svg inventory.json，核实展开后标签和像素。

素材替换时用 stage 代替 role，并用 stages 指向有 asset 的角色。每个无文字独立 g 提供 data-box 或在该图 boxes 中以 id 指定 [x,y,w,h]，坐标使用组内单位。pack_assets=true 时随 series.json 带上 assets 文件夹。后续计划只填 series_file 和新 panels 及核实的 counts，必要时再次打包。保留保护区域、方向和每图例外。出现冲突先查看原图和术语表，不能自动删减多余节点。

## 文件改名和回查

工作目录中准备 files.json，每条 from 相对清单，to 相对输出目录。下面仅示范文件映射。

    [{"from":"run/report.md","to":"analysis/report.md"}]

在 SKILL.md 的最后两条命令上都加 --artifacts files.json。带 --finalize 时先检查来源和目标再逐个复制，复查时只读。工具核对扩展名、文件结构及 SHA-256。重复运行会保留相同文件，遇到旧版本冲突则停止。不要指定 result.json 或越界路径。若改变相对位置，先修正 HTML、脚本和配置中的相对引用，保持预览及依赖的目录关系。对不需改名的文件也可自行复制。映射保留在工作区。

## 换数据时

Python 3.10+。每次在新工作目录中用真实列名、对象和路径重建配置。保存输入摘要、实际调用命令和运行版本。先用下方合成例子在空目录检查环境，再改一个条件验证错误能否定位。仅在任务要求时随结果交重跑所需代码。不得打包来源无关的材料、正式样例答案或自报平台评测成绩。

## 一次确认，跨图复用

在现有计划中使用 pack_assets=true 和经确认的 stages，例如 {"in":"lead","out":"finish"}。面板中若已有 data-step 内容且值与 stages 一致，可用下面的计划片段。普通图仍按 id 手工绑定。元素缺少 id 时先 inspect 生成工作副本。只有图标替换才需额外提供本地坐标的 box 或 data-box。

    {"file":"work.svg","output":"unified.svg","stage_attribute":"data-step",
     "expected_stages":{"in":1,"out":1},
     "flow":[{"id":"edge","from":"a","to":"b","marker":"end","tolerance":1}]}

复用时将 series.json 和 assets 目录一同复制。新计划只需指定 "series_file":"library/series.json"、pack_assets 与新 panels。没有外部图标时也可直接复用 series.json。不要同时传入另一套 roles 或 stages。查看 asset-map.json 中各实例的素材摘要、stage_counts 和 verified_flow。

flow 适用于同一坐标系中的 line、直接声明 marker-end 的箭头，以及 rect 或带核实过 data-box 的组。tolerance 以 SVG 用户单位计。连线两端必须各自落在对应框或容差内且不能混淆。带变换、曲线或复合样式的连接需另行核对。变更后检查文字与节点对应关系、阅读方向、阶段数和保护区像素。颜色相同不能作为同一科学角色的依据。

## 让结果字段直接对应成品

工单需要从其他 JSON 复制数值或数组时，可为 check_case.py 的 --finalize 和复查命令都追加 --bindings map.json。先用原始工单确定字段含义。映射文件是一个数组，每条给出相对这个文件的来源路径、来源键路径、结果键路径。数组下标从零开始。例如下面把统计文件中的总条数写入草稿已有的 summary 对象。

    [{"file":"analysis.json","source":["records"],"target":["summary","n"]}]

这是接口示例。按实际文件替换，草稿要包含父对象和其余必需字段。值以文件中的 JSON 类型为准。程序拒绝冲突、重复映射或用 result.json 自证，未通过检查时保留旧结果。重新生成上游文件后，应重新执行复查。结论、状态、解释和不确定性只能按实际完成情况填写。工单要求舍入或另作推导的值请显式计算并记录精度，不做直接映射。

## 处理样式表覆盖与局部例外

    python "$S/series.py" inline input.svg work.svg inventory.json

inline 支持标签、.class、#id 及逗号并列的简单选择器，按优先级和声明顺序展开，再应用原有行内样式。同色图元可能表示不同科学对象，仍需逐个核对角色。局部例外应单独绑定或列为保护区域。保留原始文件与工作副本索引的对应关系。

用 Pillow 与 resvg-py 或 CairoSVG 在同一引擎下比较展开前后的渲染。相等只说明该渲染条件下图像一致。外链、媒体规则、层级选择器、!important、变量和复杂绘制属性应先用合适工具处理。批量修改后再次检查保存的 SVG 及输出 PNG，并复核文字、连接关系、图例、线宽和颜色。

# 参数、示例与特殊情况

## 把素材落实到阶段，再做一次新增图复用

跨图总数相同也可能放错阶段。按工单给根层设置 required_stages，例如在两个输出面板中各有一个概览图标时用 {"overview":{"count":2,"panels":["one.svg","two.svg"],"asset_required":true}}。逐图还要核对 expected_stages。对照 asset-map.json 中的 checked_stages、源素材摘要和每个图标的实际渲染位置。

1. 先读实际 style.json、图册和素材分配表。若无元素 ID，运行 `python "$S/series.py" inspect in.svg work.svg parts.json`。工作副本补齐稳定 ID，清单保留文字、父组、局部属性及原稿摘要。作用域、方向和连接要回看原图。若原稿已有 ID，可直接使用。用工作副本时，术语 CSV 的 file 同步写成工作文件名。
2. 显式写出每一阶段对应的角色。示意计划片段为 `"stages":{"overview":"mark"}`，角色 mark 在 roles 中绑定原素材。对象写 `{"id":"icon-a","stage":"overview","box":[10,12,40,40]}`，box 以所在组的局部坐标表示左上角及宽高。panel 的 expected_stages 可填写逐阶段精确数量。若原表给了摘要，在角色中填写 asset_sha256。保留指定素材的原始轮廓、色值与比例。将 stage_instances 的逐个源图、对象、阶段、角色、素材摘要和目标范围映射到实际交付字段。逐个解释 unused_stages。
3. 生成首批后把 style.json 与 asset-map.json 里的 stages 一起复用到新增或替换图。绑定角色与素材的规则只维护一份，每张图独立确定框和个数。新素材摘要不符先查版本。检查上一批每个同名角色的线宽、字号、方向和图例。
4. 渐变、滤镜及遮罩优先用 resvg-py 或实际支持该效果的编辑器。可在独立环境运行 `python -m pip install resvg-py Pillow`。已验证 resvg-py 0.5.0。没有相容渲染器时保留 SVG 并注明待导出，不能用错误预览充当成品。按实际参考稿在 panel 添加采样，如 `"samples":[{"point":[0.2,0.4],"color":"#387d83","tolerance":2}]`。坐标为画布宽高比例，选内部平坦区域，tolerance 为各通道最大差。核对 color_samples 后仍需目视确认渐变、文字、连接和构图。

## 将样式和源图标一起迁移

若工单允许再分发所给素材，可设 "pack_assets":true。程序把角色所用 SVG 按内容摘要复制到输出的 assets 目录，在 style.json 及 asset-map.json 里记录相对位置和摘要。同一图标只存一次。先核对登记的各阶段、图号和数量，再将 style.json 与 assets 一起放入新目录 library。

在续图计划中设 "roles_file":"library/style.json","relative_to_style":true，沿用经确认的 stages，重新指定 panels 和每个绑定的局部坐标。未打开 relative_to_style 时素材相对计划查找。移动后重跑并比较图标摘要、方向、箭头端点及文字。若摘要不符，回到获准的原素材。输出清单若只准 SVG 和 PNG，则把复用包留在工作目录。

## 先锁定科学结构

打开每张原稿、参考图、style.json、assets_map.json、terms.csv 及任务指定的新图要求，逐张渲染。列出面板方向、阅读顺序、节点 ID、类别、数量、中心与局部坐标、入边出边、箭头端点、文字、单位和必须保留元素。区分同义对象与视觉相似但语义不同的对象。不要推导新过程或增加未指定节点。优先级为任务明确要求、经确认的素材与术语、风格参考、原图默认。冲突写入例外表。

建立两层映射。第一层用语义角色绑定同一个来源文件及摘要、颜色、轮廓宽度、连接端点、字号、字重和字体。第二层逐面板把实际元素 ID 对应到角色、目标框和局部变换。数值色标、状态色和图例保持语义，不能整图批量替色。横版和纵版各自保留阅读方向。共享部件固定宽高比，字体和线宽以最终物理尺寸比较。新增图沿用角色表，换素材只改一次定义并重新生成所有相关面板。

## 执行

1. 查询 capability_scope 与可用的图像生成工具。按工单调用指定模型时提供参考图、已确认素材或锚点图，优先生成单个无文字、透明背景的视觉部件。明确描述视角、轮廓、色值、禁止改变的对象数和连接关系。示例指令“沿用参考剪影和线宽，仅整理选定图标，保留方向、开口位置与轮廓，不含任何字或箭头”。将通过人工对照的部件冻结复用，记录工具、输入、输出和例外。要求指定素材时直接保留原件。模型不可用时记录该项，并在允许范围内完成确定性矢量编辑。
2. 读取 SVG DOM，给需编辑的无 ID 元素在工作副本分配稳定标识，建立原始位置映射。将复合对象拆为图标组、文字、连接边；保留 transform、viewBox、marker、clipPath、渐变和箭头。样式表有优先级时先解析级联样式，只修改目标叶或必要祖先。每个图标单独置于无文字的 g 内，box 使用该组的局部坐标。引用外部资源先内联，复杂滤镜、依赖 CSS 的符号需转成可移植表示。
3. Python 3.10+。用现成 CairoSVG 2.7+ 和 Cairo 或 `python -m pip install "PyMuPDF>=1.23"`。运行 `python "$S/series.py" /app/work/plan.json /app/output`。相对文件名从计划文件所在目录解析。roles 定义 style 和可选 asset，panels 的 bindings 对应唯一元素 id 和 role；asset 需实际 SVG 及 viewBox，box 为 [x,y,w,h]。有明示术语表时用 original 和 replacement 精确替换叶文本。图元样式直接应用，脚本不自行识别图义。工作文件避免同名覆盖。
4. 每张图生成可编辑 SVG 与两倍 PNG，同时输出 asset-map.json 和 style.json。按合同重命名并更新相对引用，把必要素材以合同允许形式附在可复现目录。额外记录对象数、坐标、受保护项与用词的前后对照，核对新图和旧图同角色的摘要或样式。既查 SVG 节点，也看渲染结果：遮挡、缺字、边缘裁切、连接断开、左右颠倒、图例色值和新增节点。若输出图标被文本覆盖，先修局部框再重跑，不能为容纳图标删减内容。
5. 无法可靠解析的图片用锁定几何的分层编辑或允许的局部模型修复，逐项核原稿，明确标记栅格部分。不要把整图嵌在 SVG 当作可编辑重建。

## 按工单执行与回查

先把指定风格转换为角色定义，只改变获准的属性。下一批面板可以用 "roles_file":"previous/style.json" 复用首轮生成的角色表，省略内嵌 roles。角色表中 asset 的相对路径按本次计划文件所在目录解析，复制计划时也要带上已确认的素材，并对照上轮摘要。

术语表按输入文件名和元素 ID 精确定位。在计划中指定 "terms_csv":"terms.csv"，CSV 表头为 file,id,original,replacement。先将案例词表映射为这四列，逐项核对原字词及目标节点。缺少 ID、目标未绑定、原文不同或两套指令冲突时先修正计划。检查 asset-map.json 的各面板 role_counts、汇总数量和 terms_applied，再沿箭头复核流程与空间方向。确认实际渲染后才交付。

## 操作细节与复核

在每张 panel 中可增加 "expected_roles":{"edge":2,"mark":1}，值取自人工核对后的原图对象数。脚本拒绝同一节点绑定多个角色、重复 ID、失效的内部引用和含文字的替换图标。仅对独立图标分组使用 asset，带箭头的连接边必须单独保留。

asset-map.json 记录角色计数、替换范围、产物摘要和几何摘要。几何摘要比较序列化前后的有序节点、路径、变换和非样式属性，排除明确替换的图标内部。它无法证明视觉方向、CSS 级联或语义无误。对照 PNG 沿每条关系从起点走到终点，检查图例和术语。

## 最小示例（合成）

两张工作 SVG 均有独立路径 `id="edge"`。保存以下计划并运行第 3 步。示例输出有 a-out.svg、b-out.svg 及对应预览，线宽统一为 2，原路径 d 和方向保留。
```json
{"roles":{"edge":{"style":{"stroke":"#36425a","stroke-width":2}}},"panels":[{"file":"a.svg","output":"a-out.svg","bindings":[{"id":"edge","role":"edge"}]},{"file":"b.svg","output":"b-out.svg","bindings":[{"id":"edge","role":"edge"}]}]}
```
