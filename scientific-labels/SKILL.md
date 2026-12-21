---
name: scientific-labels
description: 按给定正确文本、双语词表和目标语言精确修正科研图标签，在原图坐标内测量换行、保护非目标像素并导出逐标签核对表。
---

# 定点修正与双语图稿排版

## 先读工单

读取 /input/case.json、task.md 和实际附件。核对 /input 里的资源与环境清单，保留输入原件。以工单指定的语言、字段、文件名和工具限制为准。下列命令在独立工作目录运行，路径和列名按真实文件替换。先在工作目录准备产物，尽早把已经核实的必交文件复制到 /app/output，随后按需完善。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

逐项查看 worklist.json 的输入摘要、缺失项和必填字段。文件缺失或版本冲突时标明受影响的结果，先做有依据的部分。已有清单请沿用或另取文件名。

## 按核准文字修改原图

1. 读取原图、task.md、能力范围、字体规则及给定词表。按照明确要求选择中文、英文或双语。逐条建立目标 ID、原文、确认文字、邻接对象、允许擦除区和禁改区。相同词在多个位置出现时逐个消歧。不得自行翻译、改单位或删除限定词。
2. 按工单调用指定的图像编辑模型。输入原图和局部蒙版，要求只复原旧字下的背景，保留图形、箭头和原尺寸。仅取对齐后蒙版内的像素。复杂底纹用 background_image，保护线条和科学符号。若指定工具不可用，记录限制，只使用获准的替代方式。
3. 用 Python 3.10+、Pillow 10+、fontTools 和实际字体文件。plan.json 的 size 是源图宽高，坐标为原图左、上、右开、下开。每项提供 before、text、erase、box、字体及字号范围。删除必须有授权、空文字和 delete=true。确认词表可用 wording_file 独立校对。

    python "$S/labels.py" original.png plan.json revised

4. 需要自动换行时给标签设 "wrap":true 和 "keep_together":["25 °C"]，列表仅放目标文字中的真实片段。程序优先减少行数、平衡行宽，拒绝拆开锁定表达式。双语有固定行序时用 lines，除换行外保留全部字符。若空间不足，先扩展到获准空白处，再按字体规则调整。
5. 设 proof=true 查看逐处原图、改后图和像素差。labels_check.json 中 contrast_on_white 是白底下实心笔画相对原背景的对比度第十百分位。可按工单给 min_contrast，低于要求或采样不足时复查。逐字查看最终 figure.png，记录实际看到的字形和语言、缺字与残留。目标字符串只代表排版输入。确认 outside_changed 为零，手工复查蒙版内的箭头、线条和邻近标签。

打开 [REFERENCE.md](REFERENCE.md) 的最小示例查看输入格式，再按需查阅参数、依赖和边界条件。示例数据只用于理解接口。

## 交付前复核

逐项对照原 output_contract，把已核实的产物用要求的文件名放在 /app/output。需交代码时附上本次使用的脚本、计划、依赖版本及重跑命令。用实际结果填写 draft.json，写明判断所用的来源位置、重算方法、限制和未完成项。仅在工单允许时添加额外字段。执行以下两步。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

第一步只自动填入 case_id 和已存在且名称固定的必填 path，校验通过才替换 result.json。第二步从磁盘重读，检查常用必填字段、约束、路径和部分文件结构。报错时按字段位置修复并重跑，防止误交上次生成的结果。复杂 Schema、实际外观及科学含义还要对照原始材料核验。
