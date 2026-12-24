---
name: scientific-data-graphics
description: 将科研表格或 SQLite 查询变为可复算的分布图、散点图或有序趋势图，同时交付图注、图元数据、矢量文件和检查记录。
---

# 从观测记录到可复核科研图

## 先读工单

读取 /input/case.json、task.md 和实际附件。核对 /input 里的资源与环境清单，保留输入原件。以工单指定的语言、字段、文件名和工具限制为准。下列命令在独立工作目录运行，路径和列名按真实文件替换。先在工作目录准备产物，尽早把已经核实的必交文件复制到 /app/output，随后按需完善。

    S=/skills/weekly-skill
    mkdir -p /app/work /app/output
    cd /app/work
    python "$S/check_case.py" /input/case.json --plan worklist.json

逐项查看 worklist.json 的输入摘要、缺失项和必填字段。文件缺失或版本冲突时标明受影响的结果，先做有依据的部分。已有清单请沿用或另取文件名。

## 按比较目的选择主图和数据证据

展示多个连续量的关联时用 explore.py，设置 matrix_plot=true，在同一色标下同时标注系数和各格有效 n。只需一个关系时优先用原始点图。工单要求多幅图时保留一致的字段短名、单位和样本定义。 参数、依赖、边界与最小示例见 [REFERENCE.md](REFERENCE.md)。

## 按科研问题生成可复算图件

用 Python 3.10+、Matplotlib 3.7+、NumPy、pandas、Pillow 和覆盖全部标签的字体，均值区间另需 SciPy。先记录数据出处、组别、单位、删失与缺失规则。plan.json 中的 file、numeric、group、value、xlabel、ylabel 对应真实文件和列名，散点与趋势另填 x。脚本默认输出 PDF、SVG 和 PNG。

    python "$S/plot.py" plan.json plot-out

- 两个连续量用 scatter。重叠多或需核查边缘分布时，加入 "marginal_bins":12。主图保留原始坐标。顶部与右侧用统一分箱、颜色和线型显示各组频数。marginals.csv 的末箱包含上端点，逐组按轴求和应等于图中 n。该选项只适用线性数值散点。
- 组间分布用 distribution 展示原始点与中位数、四分位距。独立样本均值可选 summary=mean_ci。重复测量两条件用 paired 加 design=paired、pair_id。趋势用 trend，核对时间间隔和缺测断点。超出支持范围时按相同证据规则另写绘图步骤。
- 以目标栏宽实际查看 figure.png 及矢量稿。检查图例、刻度、遮挡、单位、字号和灰度区分度。按 marks.csv 回查两端极值和重叠点，对照 series.csv 与 plot-audit.json 验证样本量和区间。把 caption.txt 改成适合读者的独立图注，注明来源、组序、误差含义和省略项。

## 重叠数据另做共用刻度的分面图

当多个组在相同坐标上遮挡时，先保留合图，再在数值型线性散点配置中设置 "facet_by_group":true。程序另存 facets.pdf、facets.svg 和 facets.png。查看 plot-audit.json 的 checks.panels 和每组 source_indices，核对组名、点数及坐标轴上下界。未要求的附图可留在工作目录。

## 交付前复核

逐项对照原 output_contract，把已核实的产物用要求的文件名放在 /app/output。需交代码时附上本次使用的脚本、计划、依赖版本及重跑命令。用实际结果填写 draft.json，写明判断所用的来源位置、重算方法、限制和未完成项。仅在工单允许时添加额外字段。执行以下两步。

    python "$S/check_case.py" /input/case.json /app/output --finalize draft.json
    python "$S/check_case.py" /input/case.json /app/output

第一步只自动填入 case_id 和已存在且名称固定的必填 path，校验通过才替换 result.json。第二步从磁盘重读，检查常用必填字段、约束、路径和部分文件结构。报错时按字段位置修复并重跑，防止误交上次生成的结果。复杂 Schema、实际外观及科学含义还要对照原始材料核验。

需要把计算结果或文件记录填入结构化字段时，可用 --bindings 对照磁盘上的 JSON 值。复核时沿用同一份映射。详见参考文档的“让结果字段直接对应成品”。
