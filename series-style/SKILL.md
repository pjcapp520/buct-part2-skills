---
name: series-style
description: 依据已有图稿、指定素材与样式参考，统一科研系列图的对象画法、字体、颜色和线型，并保留可复用映射、可编辑 SVG 与真实预览。
---

# 系列图的受控素材复用

## 先读工单

读取 /input/case.json、task.md 和实际附件。核对 /input 里的资源与环境清单，保留输入原件。以工单指定的语言、字段、文件名和工具限制为准。下列命令在独立工作目录运行，路径和列名按真实文件替换。先在工作目录准备产物，尽早把已经核实的必交文件复制到 /app/output，随后按需完善。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

逐项查看 worklist.json 的输入摘要、缺失项和必填字段。文件缺失或版本冲突时标明受影响的结果，先做有依据的部分。已有清单请沿用或另取文件名。

## 让换图后的角色、方向和节点数量保持一致

先按真实语义确认阶段与角色。仅当源文件带有经确认的 data-* 阶段标记时，才启用 stage_attribute 自动绑定。对直线箭头可在 flow 明确起点、终点和箭头标记。新增图用 series_file 复用同一配置，再核对实际方向和预览。 参数、依赖、边界与最小示例见 [REFERENCE.md](REFERENCE.md)。

## 先核实对象，再统一样式

读取全部图稿、参考样式、素材库、术语表和后续增补指令。按工单调用指定的图像模型，限制在批准的素材和区域，保留箭头、科学结构、数量及方向。若缺少指定能力，如实记录。对可编辑 SVG 逐文件清点，使用 Python 3.10+、Pillow 及可用的 SVG 渲染引擎，详见参考文档。

    python "$S/series.py" inspect input.svg work.svg inventory.json
    python "$S/series.py" plan.json series-out

1. 用清点结果将各图中的 id 绑定到同一套 roles。按科学含义核对 stages 和 required_stages，指定素材用原始文件和摘要。核准的文字按文件、节点和字面值对应。对保留区设置 protected_ids 和 protected_boxes，新增图复用同一配置。
2. 群组内部可能有局部字体或颜色覆盖。对普通 SVG 文字组可设角色 "style":{"fill":"#304461","font-size":"15"} 并加 "verify_descendants":["fill","font-size"]。脚本逐个读取成员的展示属性和内联样式，指出覆盖位置。在单独副本中先处理 CSS 和外部引用。多色图标内部应保留的局部样式无需强制统一。
3. 查看 asset-map.json 的绑定、数量、核准术语及 verified_inheritance。逐图对比 PNG 与原图，重点看文字裁切、线宽、箭头连接点和颜色采样。交付实际可编辑 SVG、所需预览、素材对应表、style.json 和工单指定的其他文件。

## 处理样式表覆盖与局部例外

若源 SVG 用内部 CSS 定义配色，先用下面的命令替代 inspect。程序在副本展开简单规则，并按原图与副本渲染的每个 RGBA 通道核对。确认 inventory.json 中 equal_rgba 为真后，使用 work.svg 作为计划输入。若有复杂选择器或像素差异，保留源文件并在矢量编辑器内核对。

## 交付前复核

逐项对照原 output_contract，把已核实的产物用要求的文件名放在 /app/output。需交代码时附上本次使用的脚本、计划、依赖版本及重跑命令。用实际结果填写 draft.json，写明判断所用的来源位置、重算方法、限制和未完成项。仅在工单允许时添加额外字段。执行以下两步。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

第一步只自动填入 case_id 和已存在且名称固定的必填 path，校验通过才替换 result.json。第二步从磁盘重读，检查常用必填字段、约束、路径和部分文件结构。报错时按字段位置修复并重跑，防止误交上次生成的结果。复杂 Schema、实际外观及科学含义还要对照原始材料核验。

需要把计算结果或文件记录填入结构化字段时，可用 --bindings 对照磁盘上的 JSON 值。复核时沿用同一份映射。详见参考文档的“让结果字段直接对应成品”。
