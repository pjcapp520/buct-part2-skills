---
name: template-transfer
description: 把已有学术演示稿和论文证据映射到另一套真实母版及版式，保留可编辑对象、计时和页级变更证据，核对导出文件。
---

# 跨模板迁移与版式核验

## 先确定要交什么

读取 /input/case.json、task.md、附件原件和环境清单。按实际 output_contract 写下必填键、类型、路径和评价所需的证据。以下为工作命令，替换示例文件名和字段。先交付能核实的核心产物，再做增强检查。仅运行与工单有关的分支。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

## 逐页迁移到目标母版

分别检查原稿和真实目标模板。按内容需要选择母版、版式和占位符，避开页脚、标识和禁放区。设 mode=transfer、source、template。每页用 take 将原始 id 映射到目标 slot 或明确的页面比例 box。需要改写的内容用 objects 与 source_objects 标明对应位置。逐项记录获准删改的依据。引用、备注和误差口径必须与实际材料相符。

检查 template-checks.json 中每一页的母版、版式及主题，检查 source-coverage.json 中每个源对象的去向。对齐同类占位符并检查真实导出字号和行数。图表核对工作簿、轴、图例、单位和显示值。图片等比适配。遇到合并、裁切、公式或组合对象时改用原生编辑并保留关系，不用整页截图替代。

用 Python 3.10+、python-pptx 1.x、Pillow、PyMuPDF 及覆盖所需字符的字体。按提供材料选择检查命令。读取工单、页数、受众、时长、语言、原稿、母版及要求保留的来源，记录实际附件版本。最小示例和字段见 REFERENCE.md 首节。

    python "$S/paper.py" paper.pdf index.json
    python "$S/deck.py" inspect template.pptx layouts.json
    python "$S/deck.py" inspect source.pptx original.json
    python "$S/brief.py" brief.json talk
    python "$S/render.py" talk

先核目录中存在的原件。brief.json 写 case_id、audience、count、seconds 和 pages。每页必须明确 claim、evidence 或 cite、change、uncertainty、seconds 及可讲述的 notes 或获准保留的原备注。页时长合计等于工单时长。多图、多栏、单元格与图表按 objects 精确绑定。需预审时用 --plan-only，检查 review-targets.json 再用 deck.py build 执行计划。

用 LibreOffice Impress 实际渲染，或给 render.py 传 --pdf 和同一份演示稿刚导出的 PDF。查看 slide-review.html 和逐页 PNG，核对漏字、遮挡、图表刻度、图注、留白和字体替换。修正问题后重新生成并复查。缺渲染器时明确说明，不能把模拟图当作成品。交付 presentation.pptx、实际 PDF/PNG、content-map.json、evidence.json 和 speaker-notes.md 中的工单所需内容，保持页号和相对路径一致。

## 写入工单要求的交付目录

按工单的路径、语言和精度把实际文件放入 /app/output，用核实过的结果填写 draft.json。先记录关键数字或图件的来源和推导，再写结论、边界及未完成项。没有依据时说明缺口，不把示例值写进结果。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

仅在检查通过后写 result.json，自动带上 case_id 及已存在的固定 path。两条命令都可加 --artifacts files.json 对照工作文件或 --bindings map.json 绑定实际 JSON 值。最后直接打开交付件与原始要求逐项复核。脚本只识别部分约束。缺工具或输入时保留已验证的产物，说明影响及下一步。详见 [REFERENCE.md](REFERENCE.md)。
