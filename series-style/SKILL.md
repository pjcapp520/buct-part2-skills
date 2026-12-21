---
name: series-style
description: 依据已有图稿、指定素材与样式参考，统一科研系列图的对象画法、字体、颜色和线型，并保留可复用映射、可编辑 SVG 与真实预览。
---

# 系列图的受控素材复用

先在最复杂的一张图上确认同类对象、科学含义和原稿中不可变的区域。冻结获准的素材、角色表和术语后，处理其余图并尝试复用到新增图。对照各图的对象数、朝向、图例和边的起止，独立检查缩小后的版面。

保护项写进 panel。protected_ids 为不能变更的元素 ID，父组样式与子节点也一并锁定。expected_viewbox 为原稿的四个数。可加 "protected_boxes":[[0.05,0.8,0.3,0.98]]，按渲染画布宽高比例给出左、上、右、下，需有 Pillow。对照原稿和成品的 RGBA 像素，检查 asset-map.json 的 protected_nodes 与 protected_pixels。遇到冲突应先调整绑定和素材框，保留原来的保护范围。

## 把素材落实到阶段，再做一次新增图复用

跨图总数相同也可能放错阶段。按工单给根层设置 required_stages，例如在两个输出面板中各有一个概览图标时用 {"overview":{"count":2,"panels":["one.svg","two.svg"],"asset_required":true}}。逐图还要核对 expected_stages。对照 asset-map.json 中的 checked_stages、源素材摘要和每个图标的实际渲染位置。

1. 先读实际 style.json、图册和素材分配表。若无元素 ID，运行 `python "$S/series.py" inspect in.svg work.svg parts.json`。工作副本补齐稳定 ID，清单保留文字、父组、局部属性及原稿摘要。作用域、方向和连接要回看原图。若原稿已有 ID，可直接使用。用工作副本时，术语 CSV 的 file 同步写成工作文件名。
2. 显式写出每一阶段对应的角色。示意计划片段为 `"stages":{"overview":"mark"}`，角色 mark 在 roles 中绑定原素材。对象写 `{"id":"icon-a","stage":"overview","box":[10,12,40,40]}`，box 以所在组的局部坐标表示左上角及宽高。panel 的 expected_stages 可填写逐阶段精确数量。若原表给了摘要，在角色中填写 asset_sha256。保留指定素材的原始轮廓、色值与比例。将 stage_instances 的逐个源图、对象、阶段、角色、素材摘要和目标范围映射到实际交付字段。逐个解释 unused_stages。
3. 生成首批后把 style.json 与 asset-map.json 里的 stages 一起复用到新增或替换图。绑定角色与素材的规则只维护一份，每张图独立确定框和个数。新素材摘要不符先查版本。检查上一批每个同名角色的线宽、字号、方向和图例。
4. 渐变、滤镜及遮罩优先用 resvg-py 或实际支持该效果的编辑器。可在独立环境运行 `python -m pip install resvg-py Pillow`。已验证 resvg-py 0.5.0。没有相容渲染器时保留 SVG 并注明待导出，不能用错误预览充当成品。按实际参考稿在 panel 添加采样，如 `"samples":[{"point":[0.2,0.4],"color":"#387d83","tolerance":2}]`。坐标为画布宽高比例，选内部平坦区域，tolerance 为各通道最大差。核对 color_samples 后仍需目视确认渐变、文字、连接和构图。

## 将样式和源图标一起迁移

若工单允许再分发所给素材，可设 "pack_assets":true。程序把角色所用 SVG 按内容摘要复制到输出的 assets 目录，在 style.json 及 asset-map.json 里记录相对位置和摘要。同一图标只存一次。先核对登记的各阶段、图号和数量，再将 style.json 与 assets 一起放入新目录 library。

在续图计划中设 "roles_file":"library/style.json","relative_to_style":true，沿用经确认的 stages，重新指定 panels 和每个绑定的局部坐标。未打开 relative_to_style 时素材相对计划查找。移动后重跑并比较图标摘要、方向、箭头端点及文字。若摘要不符，回到获准的原素材。输出清单若只准 SVG 和 PNG，则把复用包留在工作目录。

## 开始工作

以工单的原始字段、语言、文件名和验收标准为准。先读 /input/case.json、任务说明和实际附件，核对资源清单中的工具和限额。输入保留原件，示例只演示调用。以下命令在评测环境使用，其他位置相应调整路径。

```sh
S=/skills/weekly-skill
mkdir -p /app/work /app/output
cd /app/work
python "$S/check_case.py" /input/case.json --plan worklist.json
```

在 worklist.json 逐项补验收依据。字段名中的 [] 表示数组成员，required_here 只描述该层要求。文件缺失或摘要不一致时先复核路径和版本，登记受影响的结论。每轮用独立工作目录，保留前次核验结果。先生成工单指定实物，再核对内容与证据，最后填写结果文件。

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

## 回读与交付

把工单要求的成品放入 /app/output。中间结果按需留在工作目录。核对每个路径在交付目录内存在且能重新打开，按原始 output_contract 在 /app/work/draft.json 写入实际观察、定位信息、完成状态、限制和其他必填值。没有依据的字段采用工单规定的缺失表示并说明影响。区分缺素材、证据矛盾和工具失败，保留已经核实的部分及恢复步骤。

```sh
python "$S/check_case.py" /input/case.json /app/output --finalize /app/work/draft.json
python "$S/check_case.py" /input/case.json /app/output
```

第一条命令只补原 case_id 及有明确规定且文件已存在的必填 path 值，检查通过才替换 result.json。第二条重读落盘结果。修正报告中的字段位置后重试，留意旧结果。检查器覆盖常用字段、嵌套类型、枚举、路径、部分文件头及 Office 包结构。另行核实自定义约定、复杂 Schema、内容语义和交付目录。若无 output_contract，直接按任务说明组织结果并逐项回读。
