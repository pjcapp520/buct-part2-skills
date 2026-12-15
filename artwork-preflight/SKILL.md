---
name: artwork-preflight
description: 从包含 make_figure 的 Matplotlib 脚本按给定 JSON 导出 TIFF、PDF 或 EPS，回读实测物理尺寸、颜色、压缩、字体、线宽与文件大小。
---

# 图稿导出与文件级检查

先读 /input/case.json、task.md 和实际材料。下文 S 指向 /skills/weekly-skill，命令在 /app/work 下运行。以案例的文件名、单位和提交结构为准。

## 将要求映射为可测指标

读取原始工单、案例、技术要求和给定绘图脚本，先列文件名、格式、成品宽高、容差、DPI、颜色、压缩、透明度、线宽、字体、矢量要求、文件大小和每项检验方法。只处理给定图稿和导出规格。核对脚本确实提供 make_figure() 并返回 matplotlib Figure。进入脚本所需资源目录，保留数据和标注，不重做科学分析。

## 运行

```sh
S=/skills/weekly-skill
python "$S/export_artwork.py" requirements.json drawing.py /app/output
```

Python 3.10+，可通过 `python -m pip install "matplotlib>=3.7" "Pillow>=10" "PyMuPDF>=1.23"` 安装依赖。EPS 需系统 Ghostscript（gs 或 gswin64c），PDF 可用 pdffonts、pdfimages 二次核对。缺少解释器先找环境清单中的替代渲染工具，未执行的检查如实保留未测。使用平台提供的可信绘图代码。

脚本内置 file_name、format、width_mm、height_mm、tolerance_mm、dpi、min_dpi、color_mode、compression、min_line_width_pt、max_bytes、max_file_size_mb、fonts_embedded、vector、transparent 等常用字段。文件名和扩展名必须匹配。先核对实际字段、单位和层级；若不同，复制脚本到 /app/work，将别名、比较算子、单位换算与报告字段改为本案例定义，保留原始键值和完整判据。未知要求会显示未测，不能通过删除要求得到通过。默认尺寸容差 0.1 mm，仅在工单未指定且适用时使用，注明依据。容量区分十进制 MB 与 MiB。

## 实测与返修

- 设置 Figure 实际英寸为 mm/25.4。画布固定，避免 tight 边框改变成品尺寸。按目标 DPI 重新渲染原始矢量及文本。检查标题、刻度、图例、注解边界和特殊字形，优先调边距或在允许范围排版。线宽按 pt 校验，检查细刻度、误差线和边框。路径线宽无法直接从位图恢复，若需估计则在实际像素中量已知线段横截面并记录抗锯齿误差。
- TIFF 用 Pillow 重新解码，核对像素、横纵分辨率、单位、色模、压缩及 alpha。物理尺寸按像素/DPI×25.4 回算。RGB、L、CMYK 与 LZW/Deflate 等按要求选择。严格色彩管理需指定 ICC 配置及实际回查；普通模式转换不证明色准。不能靠改元数据或放大低分辨率原图增加真实细节。
- PDF 以真实页面框回算 mm，检查页数、矢量路径、文字与字体程序、图像数、最细描边、透明组与实际渲染。逐图用像素数除以放置英寸求有效 DPI。全矢量图没有整页固有 DPI。检查非 Type 3 要求时核对 pdffonts 与字体子类型，必要时替换缺字字体并重导。路径存在不能独自证明所有元素均为矢量。
- EPS 读 HiResBoundingBox，缺失时再用整数框，检查描边指令、字体资源与实际调用，运算或变换导致线宽不明须借助真实解释器复核。透明效果先按背景预合成并保留其余矢量。用 Ghostscript 实际渲染 `gs -dSAFER -dBATCH -dNOPAUSE -dEPSCrop -sDEVICE=png16m -r144 -sOutputFile=/app/work/check.png 图名.eps`。不能读取或渲染时报告失败。
- 逐项核对输出目录下按 file_name 指定的成品与 preflight.json。每条检查给出 required、measured、pass（布尔），未测用 null、false 及原因。按实际合同组织 checks 字典或列表。打开最终文件检查文字、裁边、图例、连线和原数据，补记录及方法。all_pass 只在全部必测项实测合格时为真。若不满足，先还原问题再重导，复测同一版文件，避免沿用旧报告。按 output_contract 单独写 result.json，附文件和检查路径。切勿把进程退出码当作通过证据。

## 操作细节与复核

TIFF 在原图导出前按目标毫米和 DPI 计算最近整数像素，核对保存文件的尺寸。不要缩放已渲染的低分辨率图片。PDF 按每个嵌入图像的变换矩阵实测两个方向的放置尺寸。min_image_dpi 取所有图像两轴的最小值，纯矢量页保留未测。可给 no_type3 和 min_font_size_pt，回查 text_bounds_outside 及文本抽取结果。向量路径存在不保证图稿每个元素均为向量，PDF 颜色空间线索也不能替代印刷色彩核验。

每项检查附 status。unmeasured 表示缺少可核实的测量值，pass 保持 false。所有声明项均须逐条比对。保存成品文件 SHA-256 与实测报告，返修重导后重新测量。

## 最小示例（合成）

requirements.json 为 `{"file_name":"test.tiff","format":"TIFF","width_mm":100,"height_mm":75,"dpi":300,"color_mode":"CMYK","compression":"lzw"}`，drawing.py 如下。运行上面的命令，示例交付 test.tiff 和 preflight.json，分辨率及像素尺寸取自保存后的文件。

```python
import matplotlib.pyplot as plt

def make_figure():
    fig, ax = plt.subplots(layout="constrained")
    ax.plot([1, 2, 3], [2, 3, 2])
    ax.set(xlabel="Time (s)", ylabel="Signal (mV)")
    return fig
```

## 运行与核验

安装目录记作 `S=/skills/weekly-skill`。启动时先建 `/app/work`、`/app/output`，读 `/input/case.json`、任务文件（通常为 `/input/task.md`）、`environment/resources.yaml` 和实际附件。运行 `python "$S/check_case.py" /input/case.json` 核对合同与清单。以任务和源文件为准，逐项记录文件名、类型、规定值及完成证据。清单哈希不符时核对版本，将受影响结果标为待核实。输入只读，中间件放工作目录。以下示例在独立临时目录演示接口。

在 900 秒、64 次请求内先产出可复核的核心文件，再迭代。结果文件放 `/app/output`。按原始 `output_contract` 填写 `result.json` 的每一个顶层字段，保留 `case_id` 原值、规定类型和路径。例子字段不能覆盖正式合同。状态、来源定位、方法、修改记录、假设、未解决项写入合同指定位置，必要时另附记录。区分缺材料、证据不足、执行失败，给具体影响和恢复动作。阶段失败先保存已验证的部分，未测项目标为未知。用严格 JSON，禁止重复键与非有限数。最终运行 `python "$S/check_case.py" /input/case.json /app/output`。检查器核对 case_id、必填项、已识别的嵌套类型、枚举、数组长度和显式 path 文件。按报告中的字段位置逐项修复。复杂 JSON Schema、非标准约定、文件可用性和科研内容仍须人工对照。
