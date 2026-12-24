---
name: paper-to-talk
description: 将论文、图表与指定母版组织成有页级来源、讲稿、演讲时长和真实导出预览的可编辑学术演示稿。
---

# 论文到学术汇报

## 先读工单

读取 /input/case.json、task.md 和实际附件。核对 /input 里的资源与环境清单，保留输入原件。以工单指定的语言、字段、文件名和工具限制为准。下列命令在独立工作目录运行，路径和列名按真实文件替换。先在工作目录准备产物，尽早把已经核实的必交文件复制到 /app/output，随后按需完善。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

逐项查看 worklist.json 的输入摘要、缺失项和必填字段。文件缺失或版本冲突时标明受影响的结果，先做有依据的部分。已有清单请沿用或另取文件名。

## 让每一页都有可指认的证据

先浏览论文全部来源，按问题、方法、结果、限制安排时长。用 paper.py --find 缩小定位范围，再读上下文。对必须原样显示的读数或短句，设置页级 claim_checks，逐一核对原文、实际可编辑对象和真实 PDF 中的对应位置。 参数、依赖、边界与最小示例见 [REFERENCE.md](REFERENCE.md)。

## 从论文到有证据的叙事

按听众需要安排研究问题、关键方法、主要结果和适用边界。每页只推进一个判断。提取原文时同时记录对象、方法、比较方向、条件、分母和不确定性。备注解释读图顺序、推理和过渡，避免朗读投影文字。先做主结论页，再决定哪些细节留给问答。

在 papers 登记 PDF。用实际物理页码、短摘和可选块号填写 evidence。若一段引文必须出现在本页的依据中，在该页 require_quotes 中重复对应的 paper、page、quote 三字段对象。即使其他页已引过该论文，本页缺少该引文仍会被指出。require_quotes 核对出处，不能证明转述合理。图片与扫描件须查看原始图注，精确数字用原生图表或表格绑定来源。

读取工单、material.json、真实论文与附件。在可用时读取 artifacts/slide-workorder.json。先锁定受众、时长、页数、语言、模板和原稿保留要求。用 Python 3.10+、python-pptx 1.x、Pillow、PyMuPDF 和实际字体。渲染需 LibreOffice Impress 或真实 PowerPoint PDF 导出件。按实际文件选择适用的检查命令。

    python "$S/paper.py" paper.pdf paper-index.json
    python "$S/deck.py" inspect target-template.pptx template.json
    python "$S/deck.py" inspect starting-deck.pptx original.json

仅对存在的输入执行。按原件填写 plan.json，模板和附件路径相对计划文件。计划必须含 case_id、audience、seconds、count 和 pages。每页写明 claim、evidence、uncertainty、notes、change、seconds、objects，指定真实的 layout 或编辑对象。详见 REFERENCE.md 中的最小示例与对象字段。

## 生成和逐页回读

    python "$S/deck.py" build plan.json talk
    python "$S/render.py" talk

已有相同版本的真实 PDF 时用 --pdf 指定导出件。检查 presentation.pptx 中的原生标题、表格、图表工作簿和讲稿，保存真实导出的 presentation.pdf 与逐页 PNG。在本地打开 slide-review.html，它与各页 PNG 放在同一目录，按页并列展示实际画面、主张、时间、备注、限制和证据状态。manual_review 与 visual_review_required 需再看原件。核对 content-map.json、evidence.json、speaker-notes.md 和 render-checks.json。遇到溢出、漏字、图片裁切或来源缺失时重建对应页再导出。若缺少渲染器，保留可编辑成品，明确缺项。

## 逐页核对引文里的数值与上下文

每个关键数字都应带上比较对象、单位、正负号、统计口径和原文范围。引用时优先选能唯一定位的短句。仅写数值容易命中同页另一个实验。对扫描件、公式和复合图直接查看原始页面，保留图号、子图标记与框选范围。需要视觉判断的内容继续标为待复核。

## 交付前复核

逐项对照原 output_contract，把已核实的产物用要求的文件名放在 /app/output。需交代码时附上本次使用的脚本、计划、依赖版本及重跑命令。用实际结果填写 draft.json，写明判断所用的来源位置、重算方法、限制和未完成项。仅在工单允许时添加额外字段。执行以下两步。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

第一步只自动填入 case_id 和已存在且名称固定的必填 path，校验通过才替换 result.json。第二步从磁盘重读，检查常用必填字段、约束、路径和部分文件结构。报错时按字段位置修复并重跑，防止误交上次生成的结果。复杂 Schema、实际外观及科学含义还要对照原始材料核验。

需要把计算结果或文件记录填入结构化字段时，可用 --bindings 对照磁盘上的 JSON 值。复核时沿用同一份映射。详见参考文档的“让结果字段直接对应成品”。
