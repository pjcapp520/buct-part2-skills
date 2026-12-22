---
name: artwork-preflight
description: 按期刊技术参数将平台提供的 Matplotlib 图稿离线导出为单页 TIFF、PDF 或 EPS，并回读成品生成逐项实测的 preflight.json。
---

# 期刊图稿导出与回读

## 入口与环境

在包根目录用 Python 3 和预装的 Matplotlib、NumPy、Pillow、PyMuPDF 执行。入口为 export_artwork.py，直接接受三个位置参数，无须网络、外部转换器或运行时生成代码。只执行平台提供或已经审查的作图脚本，单个案例须在 120 秒内完成。

    python -X utf8 export_artwork.py 要求.json 作图脚本.py 输出目录

每个工单使用独立的空目录。确认输入脚本提供 make_figure()，返回一张 Figure。读取 journal、file_name、format、width_mm、max_height_mm、dpi、color_mode、compression、transparency_allowed、fonts、min_line_width_pt、max_file_size_mb。文件名应与格式一致，所有不适用的字段依约用 null。按文件名交付图和 preflight.json。仅当另有通用案例工单要求 result.json 时才使用 check_case.py 校对相应字段，直接导出入口不依赖它。

## 最小自测

把以下自造参数存为 要求.json。

    {"journal":"Demo","file_name":"plot.pdf","format":"PDF","width_mm":90,"max_height_mm":140,"dpi":300,"color_mode":"RGB","compression":null,"transparency_allowed":false,"fonts":"embed","min_line_width_pt":0.5,"max_file_size_mb":5}

作图脚本.py 的最小内容如下。使用上面的入口后，查看输出目录中的 plot.pdf 与 preflight.json。

    import matplotlib.pyplot as plt
    def make_figure():
        fig, ax = plt.subplots()
        ax.plot([1,2,3],[2,4,3],linewidth=0.3)
        ax.set_xlabel("Time (s)")
        return fig

## 文件与证据

1. 保持数据和系列顺序。按目标宽度与高度上限布置画布，保留边缘留白，检查图例和轴名。TIFF 在目标 dpi 绘制并写入双轴分辨率，按要求转 RGB、CMYK 或灰度并应用 LZW。CMYK 为 Pillow 模式转换，特殊印刷色彩配置须另行核对。
2. PDF 和 EPS 保留矢量路径与原有位图类型，按要求嵌字或转曲。渲染时处理过细的描边，禁止透明时按白底合成颜色。逐一查看叠色、色条、误差棒、边框和图例。特殊后端或外置字体效果须另核。
3. 重新打开目标文件。TIFF 读取像素、标签、模式和压缩。PDF 读取页面、路径、字体、可提取文字、透明资源和位图分辨率。EPS 解析输出中的边界、线宽、字体与位图指令，仅用于本脚本生成的 PostScript。
4. 在报告中对照 file 和 checks，各项给出 required、measured 和布尔 pass，all_pass 是各项的合取。宽度容差 0.5 mm，文件大小以 1048576 字节为 1 MB。仅当实测全部通过且外观复核完成时确认交付。

## 检查画布边缘

图外标题、图号和底部来源说明可能在缩放时被切掉。脚本将越界的图级文字移回画布，为上下方文字预留空间。对 PDF 另查文字边界警告，打开导出件检查外侧文字与轴线、图例、数据点是否相交。转曲后须看真实图形，无法从文字层判断。

## 核对嵌字和转曲的区别

要求 embed 时，PDF 回读字体和可提取文字，EPS 检查每个使用字体的定义及嵌入字形程序。旧版后端可能同时写入 Type 42 和针对缺少 TrueType 解释器的条件分支。只在对应声明、条件及数据均存在时识别这种形式。要求 outline 时逐个绘制文字轮廓，再回读确认。字体未确认要保留失败状态。

本地离线入口无需 Ghostscript。对需要独立软件兼容性证明的场合另行记录软件、版本、指令和实测文件。仅检查 EPS 指令不能证明跨软件显示一致。

## 异常处理

先核实返回码、文件是否存在和 all_pass。若加载失败，查看脚本接口、字体或依赖版本。画布无法容纳内容时检查长标签或图外注释。容量不足时在原规范允许范围内调整无损压缩，禁止私自降低 dpi、改指标或把整张矢量图转成位图。保留实测失败项，说明哪条限制仍未满足。使用能处理相应格式的独立查看器复核外观，未做的检查如实标明。
