---
name: series-style
description: 依据已有图稿、指定素材与样式参考，统一科研系列图的对象画法、字体、颜色和线型，并保留可复用映射、可编辑 SVG 与真实预览。
---

# 系列图的受控素材复用

## 先确定要交什么

读取 /input/case.json、task.md、附件原件和环境清单。按实际 output_contract 写下必填键、类型、路径和评价所需的证据。以下为工作命令，替换示例文件名和字段。先交付能核实的核心产物，再做增强检查。仅运行与工单有关的分支。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

## 先认清每张图的科学结构

读取实际图稿、参考样式、指定素材及增补指令，逐图列出方向、节点、文字、保护区、阶段与数量。按工单调用指定图像工具，只处理获准区域，保留可编辑结构。若工具不可用如实说明。对于可编辑 SVG，使用 Python、Pillow 及 resvg-py、CairoSVG 或适用的 MuPDF 渲染。

    python "$S/series.py" inspect source.svg copy.svg inventory.json
    python "$S/series.py" plan.json run

按图重复第一步。内嵌 CSS 改用 inline 并核对 equal_rgba。打开实际副本，确认稳定的 class 或 data 属性，再按 REFERENCE.md 首节将这些标记映射到角色或素材阶段。无共同标记时逐图按 id 写 bindings。图中每条选择规则都写 counts，核准每图节点数。图标绑定独立无文字组，标签保持可编辑。保护区、术语、箭头方向和原有局部例外须逐项检查。

对照 asset-map.json、style.json、series.json、SVG 和真正渲染的 PNG。检查样式覆盖、图标来源、替换范围、文字裁切、流向、节点数和颜色。新图用 series_file 复用经核实的规则和素材，单独核对新图数量。若无法可靠判定某类对象，停在原图并记录待确认的节点，不能任意猜测。

## 写入工单要求的交付目录

按工单的路径、语言和精度把实际文件放入 /app/output，用核实过的结果填写 draft.json。先记录关键数字或图件的来源和推导，再写结论、边界及未完成项。没有依据时说明缺口，不把示例值写进结果。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

仅在检查通过后写 result.json，自动带上 case_id 及已存在的固定 path。两条命令都可加 --artifacts files.json 对照工作文件或 --bindings map.json 绑定实际 JSON 值。最后直接打开交付件与原始要求逐项复核。脚本只识别部分约束。缺工具或输入时保留已验证的产物，说明影响及下一步。详见 [REFERENCE.md](REFERENCE.md)。
