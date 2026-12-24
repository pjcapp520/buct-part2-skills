---
name: template-transfer
description: 把已有学术演示稿和论文证据映射到另一套真实母版及版式，保留可编辑对象、计时和页级变更证据，核对导出文件。
---

# 跨模板迁移与版式核验

## 先读工单

读取 /input/case.json、task.md 和实际附件。核对 /input 里的资源与环境清单，保留输入原件。以工单指定的语言、字段、文件名和工具限制为准。下列命令在独立工作目录运行，路径和列名按真实文件替换。先在工作目录准备产物，尽早把已经核实的必交文件复制到 /app/output，随后按需完善。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

逐项查看 worklist.json 的输入摘要、缺失项和必填字段。文件缺失或版本冲突时标明受影响的结果，先做有依据的部分。已有清单请沿用或另取文件名。

## 把原稿对象、目标版式和来源同时对应起来

先用 inspect 查看原稿及目标模板的真实母版、占位符和 chart_options。保留原始数值时，native 对象可同时指定 cells 核对 CSV。不一致时先解决来源冲突，再决定是否按更正工单重建。切换长宽比后必须检查真实 PDF 中标题、轴单位、图例和页脚。 参数、依赖、边界与最小示例见 [REFERENCE.md](REFERENCE.md)。

## 按目标母版迁移并检验跨页对齐

source 使用起始稿，template 指向目标模板。先列每页保留对象和来源，再按目标母版选择 layout、slot。优先原生迁移文本、图表和表格，手动确认组合对象和裁切图片，固定页眉页脚用 reserved_boxes 避让。开启 require_coverage 并核对 source-coverage.json 中每一项去向，避免遗漏图注、数据说明和致谢。

同类页面可在计划顶层设 "consistent_slots":[{"slot":0,"pages":[2,3],"tolerance":0.003}]。编号按实际模板修改。程序重新读取占位符，按目标页宽高计算左、上、宽、高四项的最大跨度，写入 slot-consistency.json。标题页与正文页通常不应混为一组。与 layout-audit.json 及 template-checks.json 交叉检查字体、主题和实际预览。

读取工单、material.json、真实论文与附件。在可用时读取 artifacts/slide-workorder.json。先锁定受众、时长、页数、语言、模板和原稿保留要求。用 Python 3.10+、python-pptx 1.x、Pillow、PyMuPDF 和实际字体。渲染需 LibreOffice Impress 或真实 PowerPoint PDF 导出件。按实际文件选择适用的检查命令。

    python "$S/paper.py" paper.pdf paper-index.json
    python "$S/deck.py" inspect target-template.pptx template.json
    python "$S/deck.py" inspect starting-deck.pptx original.json

仅对存在的输入执行。按原件填写 plan.json，模板和附件路径相对计划文件。计划必须含 case_id、audience、seconds、count 和 pages。每页写明 claim、evidence、uncertainty、notes、change、seconds、objects，指定真实的 layout 或编辑对象。详见 REFERENCE.md 中的最小示例与对象字段。

## 生成和逐页回读

    python "$S/deck.py" build plan.json talk
    python "$S/render.py" talk

已有相同版本的真实 PDF 时用 --pdf 指定导出件。检查 presentation.pptx 中的原生标题、表格、图表工作簿和讲稿，保存真实导出的 presentation.pdf 与逐页 PNG。在本地打开 slide-review.html，它与各页 PNG 放在同一目录，按页并列展示实际画面、主张、时间、备注、限制和证据状态。manual_review 与 visual_review_required 需再看原件。核对 content-map.json、evidence.json、speaker-notes.md 和 render-checks.json。遇到溢出、漏字、图片裁切或来源缺失时重建对应页再导出。若缺少渲染器，保留可编辑成品，明确缺项。

## 在真正的导出件中核验字体与行数

先检查原模板及字体可用性，在每页计划的 slot_typography 中只填写确有依据的限制。适配后既看占位框位置，也看 PDF 中实际使用的字体、字号、色值和行数。注意自动缩放、替代字体和换行。保留源稿中每个对象的去向，迁移后的图表和表格要能继续编辑。

## 交付前复核

逐项对照原 output_contract，把已核实的产物用要求的文件名放在 /app/output。需交代码时附上本次使用的脚本、计划、依赖版本及重跑命令。用实际结果填写 draft.json，写明判断所用的来源位置、重算方法、限制和未完成项。仅在工单允许时添加额外字段。执行以下两步。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

第一步只自动填入 case_id 和已存在且名称固定的必填 path，校验通过才替换 result.json。第二步从磁盘重读，检查常用必填字段、约束、路径和部分文件结构。报错时按字段位置修复并重跑，防止误交上次生成的结果。复杂 Schema、实际外观及科学含义还要对照原始材料核验。

需要把计算结果或文件记录填入结构化字段时，可用 --bindings 对照磁盘上的 JSON 值。复核时沿用同一份映射。详见参考文档的“让结果字段直接对应成品”。
