---
name: revise-deck
description: 按学术汇报工单生成或局部修订真实起始稿，保留未改对象、证据编号、原生图表、讲者备注及逐页差异。
---

# 学术演示稿的生成与定点修订

## 先读工单

读取 /input/case.json、task.md 和实际附件。核对 /input 里的资源与环境清单，保留输入原件。以工单指定的语言、字段、文件名和工具限制为准。下列命令在独立工作目录运行，路径和列名按真实文件替换。先在工作目录准备产物，尽早把已经核实的必交文件复制到 /app/output，随后按需完善。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

逐项查看 worklist.json 的输入摘要、缺失项和必填字段。文件缺失或版本冲突时标明受影响的结果，先做有依据的部分。已有清单请沿用或另取文件名。

## 先列允许修改的对象和不应变化的部分

先从原稿读取对象、图表类型和坐标轴单位，局部修订优先使用原位模式。查对讲稿、数据来源和对象新旧值。交付前用成品目录的 slide-plan.json 在新目录重跑，并用同一渲染器比对前后画面。若工单改了输入版本，应重新绑定证据。 参数、依赖、边界与最小示例见 [REFERENCE.md](REFERENCE.md)。

## 限定修改范围并比对改稿

局部编辑使用 mode=in_place，source 指向原稿，按 inspect 的页码和对象 ID 指定变动。先登记要保留的原话、图、表、脚注和备注，再逐条记录修改原因。对象内改词优先用 replace_run，原值不符立即复核。绝不从整页截图重建。若任务另需迁移模板，按参考文档改用迁移模式。

回读 changes.json。用同一程序、同一字体环境导出原稿与新稿，在生成后执行 python "$S/render.py" talk --pdf revised.pdf --original before.pdf。visual-changes.json 记录前后像素变化量。比较仅豁免被修改对象的新旧矩形并向外留两像素。矩形外有差异时检查报告和差异图，核对是否误改或导出环境不同。矩形内其他内容仍需目视核对。

读取工单、material.json、真实论文与附件。在可用时读取 artifacts/slide-workorder.json。先锁定受众、时长、页数、语言、模板和原稿保留要求。用 Python 3.10+、python-pptx 1.x、Pillow、PyMuPDF 和实际字体。渲染需 LibreOffice Impress 或真实 PowerPoint PDF 导出件。按实际文件选择适用的检查命令。

    python "$S/paper.py" paper.pdf paper-index.json
    python "$S/deck.py" inspect target-template.pptx template.json
    python "$S/deck.py" inspect starting-deck.pptx original.json

仅对存在的输入执行。按原件填写 plan.json，模板和附件路径相对计划文件。计划必须含 case_id、audience、seconds、count 和 pages。每页写明 claim、evidence、uncertainty、notes、change、seconds、objects，指定真实的 layout 或编辑对象。详见 REFERENCE.md 中的最小示例与对象字段。

## 生成和逐页回读

    python "$S/deck.py" build plan.json talk
    python "$S/render.py" talk

已有相同版本的真实 PDF 时用 --pdf 指定导出件。检查 presentation.pptx 中的原生标题、表格、图表工作簿和讲稿，保存真实导出的 presentation.pdf 与逐页 PNG。在本地打开 slide-review.html，它与各页 PNG 放在同一目录，按页并列展示实际画面、主张、时间、备注、限制和证据状态。manual_review 与 visual_review_required 需再看原件。核对 content-map.json、evidence.json、speaker-notes.md 和 render-checks.json。遇到溢出、漏字、图片裁切或来源缺失时重建对应页再导出。若缺少渲染器，保留可编辑成品，明确缺项。

## 保留段落格式的多处修订

若同一形状有多个改动，先用 inspect 按页和对象编号读取原文，再在一个对象里同时写入 before、edits 和完整终稿 text。每项写明段落、唯一旧词和新词。旧版内容有变化就先核对当前文件。复核修改记录、正文、备注以及图表工作簿，导出后比对改动范围。

## 交付前复核

逐项对照原 output_contract，把已核实的产物用要求的文件名放在 /app/output。需交代码时附上本次使用的脚本、计划、依赖版本及重跑命令。用实际结果填写 draft.json，写明判断所用的来源位置、重算方法、限制和未完成项。仅在工单允许时添加额外字段。执行以下两步。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

第一步只自动填入 case_id 和已存在且名称固定的必填 path，校验通过才替换 result.json。第二步从磁盘重读，检查常用必填字段、约束、路径和部分文件结构。报错时按字段位置修复并重跑，防止误交上次生成的结果。复杂 Schema、实际外观及科学含义还要对照原始材料核验。

需要把计算结果或文件记录填入结构化字段时，可用 --bindings 对照磁盘上的 JSON 值。复核时沿用同一份映射。详见参考文档的“让结果字段直接对应成品”。
