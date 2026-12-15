"""Export an organizer-provided make_figure and measure the saved artifact."""
import importlib.util
import hashlib
import io
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.collections import Collection
from PIL import Image


ALIASES = {"color_space":"color_mode","mode":"color_mode","resolution_dpi":"dpi",
           "min_linewidth_pt":"min_line_width_pt","max_file_size_bytes":"max_bytes",
           "max_file_bytes":"max_bytes","embed_fonts":"fonts_embedded",
           "require_embedded_fonts":"fonts_embedded","vector_required":"vector",
           "require_vector":"vector","allow_transparency":"transparency_allowed",
           "minimum_dpi":"min_dpi","min_image_dpi":"min_dpi","max_size_mb":"max_file_size_mb",
           "no_type3_fonts":"no_type3","require_no_type3":"no_type3"}
MODES = {"gray":"L","grayscale":"L","grey":"L","greyscale":"L","l":"L",
         "rgb":"RGB","rgba":"RGBA","cmyk":"CMYK"}
COMPRESSION = {"lzw":"tiff_lzw","tiff_lzw":"tiff_lzw","none":"raw","raw":"raw",
               "deflate":"tiff_adobe_deflate","zip":"tiff_adobe_deflate",
               "tiff_adobe_deflate":"tiff_adobe_deflate","packbits":"packbits"}


def parse_spec(file):
    raw = json.loads(file.read_text(encoding="utf-8-sig"))
    opts = {ALIASES.get(k,k): v for k,v in raw.items()}
    if any(opts[ALIASES.get(k,k)] != v for k,v in raw.items()):
        raise ValueError("Contradictory requirements use the same normalized key")
    name = opts["file_name"]
    if Path(name).name != name:
        raise ValueError("Use the contract's basename for file_name")
    suffix = Path(name).suffix[1:].lower()
    fmt = str(opts.get("format",suffix)).lower()
    if fmt == "tif":
        fmt = "tiff"
    if fmt not in {"pdf","eps","tiff"} or fmt != ("tiff" if suffix=="tif" else suffix):
        raise ValueError("File name and format must agree")
    return raw,opts,fmt


def load_figure(file):
    spec = importlib.util.spec_from_file_location("supplied_drawing",file)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0,str(file.resolve().parent))
    try:
        spec.loader.exec_module(module)
        fig = module.make_figure()
    finally:
        sys.path.pop(0)
    if not isinstance(fig,matplotlib.figure.Figure):
        raise TypeError("make_figure() must return a matplotlib Figure")
    return fig


def export(fig, dest, opts, fmt):
    width, height = fig.get_size_inches()
    factor = width/height
    if "width_mm" in opts:
        width = float(opts["width_mm"])/25.4
        height = width/factor
    if "height_mm" in opts:
        height = float(opts["height_mm"])/25.4
        if "width_mm" not in opts:
            width = height*factor
    if min(width,height) <= 0:
        raise ValueError("Nonpositive dimensions")
    dpi = int(opts.get("dpi",opts.get("min_dpi",300)))
    if dpi <= 0:
        raise ValueError("Resolution must be positive")
    if fmt == "tiff":
        pixels = [int(math.floor(side*dpi+.5)) for side in (width,height)]
        if min(pixels)<1:
            raise ValueError("Requested raster has an empty dimension")
        width,height = [(size+1e-6)/dpi for size in pixels]
        fig.set_dpi(dpi)
    fig.set_size_inches(width,height,forward=True)
    fig.canvas.draw()
    minimum = float(opts.get("min_line_width_pt",0))
    for obj in fig.findobj():
        if isinstance(obj,(Line2D,Patch)) and 0 < obj.get_linewidth() < minimum:
            obj.set_linewidth(minimum)
        if isinstance(obj,Collection):
            obj.set_linewidth([max(v,minimum) if v > 0 else 0 for v in obj.get_linewidths()])
    fig.canvas.draw()
    extent = fig.get_tightbbox(fig.canvas.get_renderer())
    if extent and min(extent.x0,extent.y0,width-extent.x1,height-extent.y1) < -.001:
        if not fig.get_constrained_layout():
            fig.tight_layout(pad=.7)
    with plt.rc_context({"pdf.fonttype":42,"ps.fonttype":42,"savefig.bbox":None}):
        if fmt == "tiff":
            buf = io.BytesIO()
            fig.savefig(buf,format="png",dpi=dpi,transparent=opts.get("transparent",False))
            buf.seek(0)
            im = Image.open(buf)
            if list(im.size)!=pixels:
                raise ValueError("Raster canvas and requested pixel dimensions differ")
            mode = MODES[str(opts.get("color_mode","RGB")).lower()]
            if mode != "RGBA":
                bg = Image.new("RGB",im.size,"white")
                bg.paste(im,mask=im.getchannel("A"))
                im = bg.convert(mode)
            codec = COMPRESSION[opts.get("compression","lzw").lower()]
            im.save(dest,format="TIFF",compression=codec,dpi=(dpi,dpi))
        else:
            fig.savefig(dest,format=fmt,dpi=dpi,transparent=opts.get("transparent",False))


def inspect_tiff(path):
    with Image.open(path) as im:
        im.load()
        dx,dy = [float(v) if v else None for v in im.info.get("dpi",(None,None))]
        measured = {"format":im.format.lower(),"color_mode":im.mode,
                    "compression":im.info.get("compression"),"pixels":[im.width,im.height],
                    "dpi":dx if dx==dy else [dx,dy], "readable": True,
                    "transparent":"A" in im.getbands() and im.getchannel("A").getextrema()[0] < 255}
        if dx and dy:
            measured.update(width_mm=25.4*im.width/dx,height_mm=25.4*im.height/dy)
        return measured


def inspect_pdf(path):
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    with fitz.open(path) as doc:
        page = doc[0]
        pix = page.get_pixmap(matrix=fitz.Matrix(1.5,1.5))
        drawings = page.get_drawings()
        fonts = page.get_fonts()
        images = []
        for im in page.get_image_info():
            a,b,c,d,_,_ = im["transform"]
            w,h = math.hypot(a,b), math.hypot(c,d)
            images.append({"pixels":[im["width"],im["height"]],"bbox":list(im["bbox"]),
                           "color_space":im["cs-name"],
                           "dpi_xy":[72*im["width"]/w,72*im["height"]/h] if w and h else None})
        image_dpi = [min(i["dpi_xy"]) for i in images if i["dpi_xy"]]
        spans = [s for b in page.get_text("dict",flags=0)["blocks"] for l in b.get("lines",[])
                 for s in l["spans"] if s["text"].strip()]
        escaped = [list(s["bbox"]) for s in spans if not page.rect.contains(fitz.Rect(s["bbox"]))]
        visible_vectors = [d for d in drawings if d["type"] in ("s","fs") or
                           (d["type"]=="f" and not d["rect"].contains(page.rect))]
        spaces = {i["color_space"] for i in images}
        vector_spaces = {len(d[k]) for d in drawings for k in ("color","fill") if d.get(k)}
        widths = [d["width"] for d in drawings if d.get("color") is not None and d.get("width") is not None]
        checks = {"format":"pdf" if doc.is_pdf else None,"readable":pix.width>0 and len(doc)==1,
                  "width_mm":page.rect.width*25.4/72,"height_mm":page.rect.height*25.4/72,
                  "vector":bool(visible_vectors),"vector_paths":len(visible_vectors),
                  "images":images,"raster_images":len(images),"font_names":[f[3] for f in fonts],
                  "image_color_spaces":sorted(spaces,key=str),"drawing_color_components":sorted(vector_spaces),
                  "min_dpi":min(image_dpi) if image_dpi and len(image_dpi)==len(images) else None,
                  "no_type3":all(f[2]!="Type3" for f in fonts) if fonts else None,
                  "min_font_size_pt":min((s["size"] for s in spans),default=None),
                  "text_bounds_outside":escaped,"text_span_count":len(spans),
                  "font_types":[f[2] for f in fonts],
                  "fonts_embedded":all(bool(doc.extract_font(f[0])[3]) for f in fonts) if fonts else None,
                  "min_line_width_pt":min(widths) if widths else None}
        opacity = (d.get(k) for d in drawings for k in ("fill_opacity","stroke_opacity"))
        if any(alpha is not None and alpha < 1 for alpha in opacity):
            checks["transparent"] = True
        else:
            states = [doc.xref_object(i) for i in range(1,doc.xref_length())]
            if not any(re.search(r"/(?:ca|CA)\s+0?\.|/SMask\b|/Transparency\b",s) for s in states):
                checks["transparent"] = False
        return checks


def inspect_eps(path):
    text = path.read_text(encoding="latin-1")
    box = re.search(r"^%%(?:HiResBoundingBox|BoundingBox):\s+([-\d. ]+)$",text,re.M)
    precise = re.search(r"^%%HiResBoundingBox:\s+([-\d. ]+)$",text,re.M)
    result = {"format":"eps" if "EPSF" in text[:80] else None}
    if box:
        x,y,x1,y1 = map(float,(precise or box).group(1).split())
        result.update(width_mm=(x1-x)*25.4/72,height_mm=(y1-y)*25.4/72)
    fonts = set(re.findall(r"^%%BeginFont:\s*(\S+)",text,re.M))
    if "/sfnts" in text and "definefont" in text:
        fonts.update(re.findall(r"/FontName\s+/([^\s/]+)\s+def",text))
    used = set(re.findall(r"/([^\s/]+)\s+[\d.]+\s+selectfont",text))
    result["font_names"] = sorted(fonts)
    result["fonts_embedded"] = used.issubset(fonts) if used else None
    widths = [float(v) for v in re.findall(r"^([\d.]+) setlinewidth\s*$",text,re.M)]
    result["min_line_width_pt"] = min(widths) if widths else None
    result["vector"] = True if re.search(r"^\s*(?:stroke|fill)\s*$",text,re.M) else None
    gs = shutil.which("gs") or shutil.which("gswin64c")
    if gs:
        check = subprocess.run([gs,"-dSAFER","-dBATCH","-dNOPAUSE","-dEPSCrop","-sDEVICE=nullpage",
                                str(path)],capture_output=True,timeout=60)
        result["readable"] = check.returncode == 0
    return result


def compare(key, expected, got, opts):
    if got is None:
        return False
    if key in {"width_mm","height_mm"}:
        return math.isclose(float(got),float(expected),abs_tol=float(opts.get("tolerance_mm",.1)))
    if key in {"min_line_width_pt","min_dpi","min_font_size_pt"}:
        return float(got)+1e-6 >= float(expected)
    if key.startswith("max_"):
        return float(got) <= float(expected)
    if key == "compression":
        return COMPRESSION.get(str(expected).lower()) == got
    if key == "color_mode":
        return MODES.get(str(expected).lower()) == got
    if key == "format":
        return ("tiff" if str(expected).lower()=="tif" else str(expected).lower()) == got
    if key == "transparency_allowed":
        return bool(expected) or got is False
    return got == expected


def run(requirements, script, out):
    raw,opts,fmt = parse_spec(requirements)
    out.mkdir(exist_ok=True,parents=True)
    target = out/opts["file_name"]
    fig = load_figure(script)
    try:
        export(fig,target,opts,fmt)
    finally:
        plt.close(fig)
    metrics = {"file_name":target.name,"max_bytes":target.stat().st_size,
               "max_file_size_mb":target.stat().st_size/1_000_000}
    metrics.update({"tiff":inspect_tiff,"pdf":inspect_pdf,"eps":inspect_eps}[fmt](target))
    if fmt == "tiff":
        dpi = metrics.get("dpi")
        metrics["min_dpi"] = min(dpi) if isinstance(dpi,list) and all(dpi) else dpi
    metrics["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
    metrics["transparency_allowed"] = metrics.get("transparent")
    checks = {}
    requests = {"format":fmt,"readable":True,**raw}
    for key, expected in requests.items():
        canonical = ALIASES.get(key,key)
        if canonical in {"tolerance_mm","case_id","description","notes"}:
            continue
        got = metrics.get(canonical)
        passed = compare(canonical,expected,got,opts)
        checks[key] = {"required":expected,"measured":got,"pass":bool(passed),
                       "status":"unmeasured" if got is None else ("pass" if passed else "fail")}
        if got is None:
            checks[key]["reason"] = "Unmeasured. Map this requirement or add a file-level test."
    report = {"file_name":target.name,"checks":checks,"all_pass":all(c["pass"] for c in checks.values()),
              "measurements":metrics,"matplotlib":matplotlib.__version__}
    (out/"preflight.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    print(target.name,"all_pass",report["all_pass"],"review",[k for k,c in checks.items() if not c["pass"]])


if __name__ == "__main__":
    run(*map(Path,sys.argv[1:]))
