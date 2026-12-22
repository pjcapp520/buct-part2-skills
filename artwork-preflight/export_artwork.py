"""Offline figure export. Use the three positional arguments in the contest specification."""
import contextlib
import copy
import importlib.util
import inspect
import io
import json
import math
import re
import sys
from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_pdf import RendererPdf
from matplotlib.backends.backend_ps import RendererPS
from matplotlib.backend_bases import RendererBase
from matplotlib.text import Text
from matplotlib.image import AxesImage
import numpy as np
from PIL import Image

MM = 25.4
MODES = {"RGB":"RGB", "CMYK":"CMYK", "Grayscale":"L"}


def load_figure(script):
    ref=importlib.util.spec_from_file_location("provided_artwork",script)
    module=importlib.util.module_from_spec(ref)
    sys.path.insert(0,str(script.resolve().parent))
    try:
        ref.loader.exec_module(module)
        fig=module.make_figure()
    finally:
        sys.path.pop(0)
    if not isinstance(fig,mpl.figure.Figure):
        raise TypeError("make_figure() must return a matplotlib Figure")
    return fig


def white(rgb, override=None):
    if rgb is None:
        return None
    r,g,b,a=mpl.colors.to_rgba(rgb)
    if a<=0 and override is None:
        return None
    a=a if override is None else override
    if a<=0:
        return None
    return (r*a+1-a,g*a+1-a,b*a+1-a,1.0)


def prepare_vector_call(func, kind, minimum, flatten, outline):
    sig=inspect.signature(func)
    # Matplotlib 3.8's vector backends lack the extra mtext argument.
    accepts_mtext="mtext" in inspect.signature(RendererBase._draw_text_as_path).parameters
    def adapted(*args,**kwargs):
        bound=sig.bind(*args,**kwargs)
        bound.apply_defaults()
        params=bound.arguments
        gc=copy.copy(params["gc"])
        params["gc"]=gc
        original=gc.get_linewidth()
        if original and original>0:
            gc.set_linewidth(max(original,minimum))
        if "linewidths" in params:
            widths=np.asarray(params["linewidths"],dtype=float)
            params["linewidths"]=np.where(widths>0,np.maximum(widths,minimum),widths)
        if flatten:
            alpha=gc.get_alpha() if gc.get_forced_alpha() else None
            stroke=white(gc.get_rgb(),alpha)
            gc.set_alpha(None)
            if stroke is None:
                if kind=="draw_text":
                    return
                gc.set_linewidth(0)
            gc.set_foreground(stroke or (1.,1.,1.,1.),isRGBA=True)
            if "rgbFace" in params and params["rgbFace"] is not None:
                params["rgbFace"]=white(params["rgbFace"],alpha)
            for key in ("facecolors","edgecolors","hatchcolors","colors"):
                if key not in params or params[key] is None:
                    continue
                colors=np.array(params[key],dtype=float,copy=True)
                if not colors.size or colors.ndim<2 or colors.shape[-1]!=4:
                    continue
                a=colors[...,3:4]
                colors[...,:3]=colors[...,:3]*a+(1-a)
                colors[...,3]=np.where(colors[...,3]>0,1.,0.)
                params[key]=colors
            if kind=="draw_image":
                arr=np.asarray(params["im"])
                if arr.shape[-1]==4:
                    im=Image.fromarray(arr)
                    base=Image.new("RGBA",im.size,"white")
                    base.alpha_composite(im)
                    params["im"]=np.asarray(base).copy()
        if kind=="draw_text" and outline:
            return RendererBase._draw_text_as_path(params["self"],gc,params["x"],params["y"],params["s"],
                       params["prop"],params["angle"],params.get("ismath",False),
                       **({"mtext":params.get("mtext")} if accepts_mtext else {}))
        return func(*bound.args,**bound.kwargs)
    return adapted


@contextlib.contextmanager
def vector_policy(c):
    """Apply the constraints at render time, including ticks and late-created collections."""
    cls=RendererPdf if c["format"]=="PDF" else RendererPS
    saved={}
    try:
        minimum=float(c["min_line_width_pt"] or 0)
        if minimum:
            minimum+=.001
        for method in ("draw_text","draw_image","draw_path","draw_path_collection","draw_markers","draw_gouraud_triangles"):
            saved[method]=getattr(cls,method)
            setattr(cls,method,prepare_vector_call(saved[method],method,minimum,
                      not c["transparency_allowed"] or cls is RendererPS,c["fonts"]=="outline"))
        yield
    finally:
        for name,func in saved.items():
            setattr(cls,name,func)


def fit_figure_text(fig):
    """Keep outer titles, labels and panel letters visible without moving data coordinates."""
    pad=fig.dpi*2/72
    canvas_width,canvas_height=fig.bbox.width,fig.bbox.height
    reserved_top,reserved_bottom=canvas_height,0.
    for label in fig.texts:
        if not label.get_visible() or not label.get_text().strip():
            continue
        renderer=fig.canvas.get_renderer()
        bounds=label.get_window_extent(renderer=renderer)
        factor=min(1.,(canvas_width-2*pad)/max(1,bounds.width),(canvas_height-2*pad)/max(1,bounds.height))
        if factor<1:
            points=label.get_fontsize()*factor*.98
            if points<5:
                raise ValueError("Outer label needs more space or an approved line break")
            label.set_fontsize(points)
            bounds=label.get_window_extent(renderer=renderer)
        dx=max(pad-bounds.x0,min(0.,canvas_width-pad-bounds.x1))
        dy=max(pad-bounds.y0,min(0.,canvas_height-pad-bounds.y1))
        if bounds.y1>canvas_height or bounds.y0>canvas_height*.91:
            reserved_top=min(reserved_top,bounds.y0+dy-2*pad)
        elif bounds.y0<0 or bounds.y1<canvas_height*.09:
            reserved_bottom=max(reserved_bottom,bounds.y1+dy+2*pad)
        if abs(dx)+abs(dy)>.01:
            transform=label.get_transform()
            x,y=transform.transform(label.get_unitless_position())
            label.set_position(transform.inverted().transform((x+dx,y+dy)))
    fig.canvas.draw()
    return reserved_bottom/canvas_height,reserved_top/canvas_height


def arrange(fig,c):
    source_w,source_h=fig.get_size_inches()
    w=float(c["width_mm"])/MM
    h=min(w*source_h/source_w,float(c["max_height_mm"])/MM)
    dpi=int(c["dpi"])
    if not (0<w and 0<h and dpi>0):
        raise ValueError("Check target dimensions and resolution")
    if c["format"]=="TIFF":
        nx=int(math.floor(w*dpi+.5))
        ny=min(int(math.floor(h*dpi+.5)),math.floor(float(c["max_height_mm"])*dpi/MM+1e-7))
        w,h=(nx+.00001)/dpi,(ny+.00001)/dpi
    else:
        h=min(h,(float(c["max_height_mm"])-.005)/MM)
    FigureCanvasAgg(fig)
    fig.set_dpi(128)
    fig.set_size_inches(w,h,forward=False)
    fig.canvas.draw()
    shrink=max(.64,min(1.,math.sqrt(min(w/source_w,h/source_h))))
    for artist in fig.findobj():
        if isinstance(artist,Text) and shrink<1:
            artist.set_fontsize(min(artist.get_fontsize(),max(5.5,artist.get_fontsize()*shrink)))
        if isinstance(artist,AxesImage) and artist.get_interpolation()=="none":
            artist.set_interpolation("nearest")
        if c["format"]!="TIFF" and artist.get_rasterized() and not isinstance(artist,AxesImage):
            artist.set_rasterized(False)
    for ax in fig.axes:
        if ax.get_rasterization_zorder() is not None:
            ax.set_rasterization_zorder(None)
    try:
        if not fig.get_constrained_layout() and fig.axes and all(
                hasattr(ax,"get_subplotspec") and ax.get_subplotspec() is not None for ax in fig.axes):
            fig.tight_layout(pad=.75)
    except (RuntimeError,ValueError):
        pass
    fig.canvas.draw()
    lower,upper=fit_figure_text(fig)
    # Fit side legends and decorated axes into the fixed canvas without tight-cropping the page.
    for _ in range(6):
        extent=fig.get_tightbbox(fig.canvas.get_renderer())
        if not extent:
            break
        pad=1.8/72
        lx,by=max(0.,pad-extent.x0)/w,max(0.,pad-extent.y0)/h
        rx,ty=max(0.,extent.x1+pad-w)/w,max(0.,extent.y1+pad-h)/h
        if lower or upper<1:
            for axis in fig.axes:
                bounds=axis.get_tightbbox(fig.canvas.get_renderer())
                if bounds is not None:
                    by=max(by,lower-bounds.y0/fig.bbox.height)
                    ty=max(ty,bounds.y1/fig.bbox.height-upper)
        if max(lx,by,rx,ty)<1e-4:
            break
        if lx+rx>.7 or by+ty>.7:
            raise ValueError("Layout cannot fit this size without cutting content")
        if hasattr(fig,"set_layout_engine"):
            fig.set_layout_engine("none")
        for ax in fig.axes:
            x,y,a,b=ax.get_position(original=True).bounds
            ax.set_position((lx+x*(1-lx-rx),by+y*(1-by-ty),a*(1-lx-rx),b*(1-by-ty)))
            ax.set_in_layout(True)
        fig.canvas.draw()
    fit_figure_text(fig)
    return w,h


def save(fig,c,path):
    layout=arrange(fig,c)
    dpi=int(c["dpi"])
    fmt=c["format"]
    if fmt=="TIFF":
        buf=io.BytesIO()
        fig.savefig(buf,format="png",dpi=dpi,facecolor="white",transparent=False)
        buf.seek(0)
        with Image.open(buf) as img:
            if img.size!=tuple(int(side*dpi) for side in layout):
                raise ValueError("Plot renderer produced the wrong raster dimensions")
            white_bg=Image.new("RGB",img.size,"white")
            white_bg.paste(img,mask=img.getchannel("A") if "A" in img.getbands() else None)
            output=white_bg.convert(MODES[c["color_mode"]])
            compression="tiff_lzw" if str(c["compression"]).upper()=="LZW" else "raw"
            output.save(path,format="TIFF",dpi=(dpi,dpi),compression=compression)
            if compression=="raw" and path.stat().st_size>c["max_file_size_mb"]*1024**2:
                output.save(path,format="TIFF",dpi=(dpi,dpi),compression="tiff_lzw")
    else:
        with vector_policy(c):
            fig.savefig(path,format=fmt.lower(),dpi=dpi+2,facecolor="white",transparent=False)


def raster(path):
    with Image.open(path) as img:
        img.load()
        dx,dy=(float(d) for d in img.info["dpi"])
        return dict(format=img.format,one_page=img.n_frames==1,width_mm=img.width*MM/dx,
            height_mm=img.height*MM/dy,dpi=min(dx,dy),resolution_xy=[dx,dy],pixels=list(img.size),
            color_mode="Grayscale" if img.mode=="L" else img.mode,
            compression="LZW" if img.tag_v2.get(259)==5 else img.info.get("compression"),
            transparency="alpha" if "A" in img.getbands() else "none")


def pdf_info(path):
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    with fitz.open(path) as doc:
        page=doc[0]
        pix=page.get_pixmap(matrix=fitz.Matrix(1,1),alpha=False)
        fonts=page.get_fonts(full=True)
        clipped=[list(span[1]) for span in page.get_bboxlog() if span[0]=="fill-text" and
                 (span[1][0]<-1.1 or span[1][1]<-1.1 or span[1][2]>page.rect.width+1.1 or
                  span[1][3]>page.rect.height+1.1)] if hasattr(page,"get_bboxlog") else []
        text=page.get_text().strip()
        if not fonts and not text:
            style="outline"
        elif text and fonts and all(f[2]!="Type3" and bool(doc.extract_font(f[0])[3]) for f in fonts):
            style="TrueType" if all(f[1]=="ttf" for f in fonts) else "embedded"
        else:
            style="missing, Type 3 or not extractable"
        images=[]
        for img in page.get_image_info():
            a,b,c,d,_,_=img["transform"]
            w,h=math.hypot(a,b),math.hypot(c,d)
            if not w or not h:
                raise ValueError("Invalid embedded raster extent")
            images.append(min(72*img["width"]/w,72*img["height"]/h))
        drawings=page.get_drawings()
        strokes=[float(d["width"]) for d in drawings if d["type"] in ("s","fs") and d.get("width") is not None]
        alpha=any(0<d.get(k,1)<1 for d in drawings for k in ("stroke_opacity","fill_opacity") if d.get(k) is not None)
        for xref in range(1,doc.xref_length()):
            obj=doc.xref_object(xref)
            if re.search(r"/SMask\s+(?!/None)(?:\d|<<)",obj) or any(
                    0<float(a)<1 for a in re.findall(r"/(?:ca|CA)\s+([\d.]+)",obj)):
                alpha=True
        return dict(format="PDF" if doc.is_pdf else None,one_page=len(doc)==1 and pix.width>0,
            width_mm=page.rect.width*MM/72,height_mm=page.rect.height*MM/72,fonts=style,
            min_line_width_pt=min(strokes,default=None),dpi=min(images,default=None),image_dpis=images,
            transparency="present" if alpha else "none",font_names=[f[3] for f in fonts],
            searchable_characters=len(text),paths=len(drawings),edge_text_runs=len(clipped))


def eps_info(path):
    s=path.read_text(encoding="latin-1")
    box=re.search(r"^%%HiResBoundingBox:\s+([-\d. ]+)$",s,re.M) or re.search(r"^%%BoundingBox:\s+([-\d. ]+)$",s,re.M)
    if not box:
        raise ValueError("No EPS bounding box")
    x,y,r,b=map(float,box[1].split())
    body=s.split("%%EndProlog")[-1]
    widths=[float(a) for a in re.findall(r"^\s*([\d.eE+-]+)\s+setlinewidth\b",body,re.M)]
    used=set(re.findall(r"/([^\s/]+)\s+[\d.]+\s+selectfont",body))
    supplied=set(re.findall(r"/FontName\s+/(\S+)\s+def",s))
    # Inspect each definition separately. Older writers supply Type 42 plus a
    # conditional Type 3 fallback for interpreters lacking a TrueType rasterizer.
    embedded=set()
    for block in re.split(r"FontName\s+currentdict\s+end\s+definefont\s+pop",s.split("%%EndProlog")[0])[:-1]:
        names=re.findall(r"/FontName\s+/(\S+)\s+def",block)
        types=re.findall(r"/FontType\s+(\d+)\s+def",block)
        fallback=(types==["42","3"] and re.search(r"42\s+/FontType\s+resourcestatus\b",block)
                  and "no TrueType rasterizer" in block and "TrueDict begin sfnts" in block)
        if (len(names)==1 and (types==["42"] or fallback)
                and re.search(r"/sfnts\s*\[\s*<[A-Fa-f0-9\s]{64,}",block)):
            embedded.add(names[0])
    if not used and not supplied and not re.search(r"\b(?:show|glyphshow|selectfont)\b",body):
        style="outline"
    elif used and used<=embedded and "glyphshow" in body:
        style="Type 42"
    else:
        style="unverified"
    rasters=[]
    for a,b1,xpix,ypix in re.findall(r"([\d.eE+-]+)\s+([\d.eE+-]+)\s+scale\s+/DataString\s+\d+ string def\s+(\d+)\s+(\d+)\s+8\s+\[",body):
        rasters.append(min(72*int(xpix)/float(a),72*int(ypix)/float(b1)))
    return dict(format="EPS" if "EPSF" in s[:80] else None,
        one_page=len(re.findall(r"^showpage\b",body,re.M))==1,
        width_mm=(r-x)*MM/72,height_mm=(b-y)*MM/72,fonts=style,font_names=sorted(used),
        min_line_width_pt=min(widths,default=None),image_dpis=rasters,dpi=min(rasters,default=None),
        transparency="present" if re.search(r"setopacityalpha|setshapealpha|\.setalpha",body) else "none")


def report(c,path):
    fmt=c["format"]
    m={"TIFF":raster,"PDF":pdf_info,"EPS":eps_info}[fmt](path)
    if m.get("edge_text_runs"):
        print("Check PDF text at page edge, potentially clipped runs",m["edge_text_runs"],file=sys.stderr)
    m["file_size_mb"]=path.stat().st_size/(1024*1024)
    tests={}
    def test(k,expect,predicate):
        actual=m.get(k)
        tests[k]={"required":expect,"measured":actual,"pass":bool(actual is not None and predicate(actual))}
    test("format",fmt,lambda v:v==fmt and m["one_page"])
    test("width_mm",c["width_mm"],lambda v:abs(v-c["width_mm"])<=.5)
    test("height_mm","<= "+str(c["max_height_mm"]),lambda v:v<=c["max_height_mm"]+1e-6)
    test("file_size_mb","<= "+str(c["max_file_size_mb"]),lambda v:v<=c["max_file_size_mb"])
    if fmt=="TIFF":
        test("dpi",c["dpi"],lambda v:all(abs(d-c["dpi"])<.01 for d in m["resolution_xy"]))
        test("color_mode",c["color_mode"],lambda v:v==c["color_mode"])
        if c.get("compression"):
            test("compression",c["compression"],lambda v:v==c["compression"])
    else:
        test("fonts",c["fonts"],lambda v:v=="outline" if c["fonts"]=="outline" else v in ("TrueType","embedded","Type 42"))
        test("min_line_width_pt",">= "+str(c["min_line_width_pt"]),lambda v:v+1e-6>=c["min_line_width_pt"])
        if m["image_dpis"]:
            test("dpi",">= "+str(c["dpi"]),lambda v:v>=c["dpi"])
    if not c["transparency_allowed"]:
        test("transparency","none",lambda v:v=="none")
    return {"file":path.name,"checks":tests,"all_pass":all(t["pass"] for t in tests.values())}


def run(requirements,script,out):
    config=json.loads(requirements.read_text(encoding="utf-8-sig"))
    name=config["file_name"]
    if name!=Path(name).name or name in (".","..","") or Path(name).suffix.lower() not in {
            "TIFF":(".tif",".tiff"),"PDF":(".pdf",),"EPS":(".eps",)}[config["format"]]:
        raise ValueError("Check file_name and format")
    out.mkdir(exist_ok=True,parents=True)
    target=out/name
    if target.resolve() in (requirements.resolve(),script.resolve()):
        raise ValueError("Choose a new output directory")
    with mpl.rc_context():
        fig=load_figure(script)
        try:
            with mpl.rc_context({"savefig.bbox":None,"savefig.transparent":False,"pdf.fonttype":42,
                 "pdf.use14corefonts":False,"ps.fonttype":42,"ps.useafm":False,"ps.usedistiller":None,
                 "text.usetex":False,"pdf.compression":9,"image.composite_image":False}):
                save(fig,config,target)
        finally:
            plt.close(fig)
    result=report(config,target)
    (out/"preflight.json").write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(name,"checked",len(result["checks"]),"fields. Failing:",[k for k,v in result["checks"].items() if not v["pass"]])


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
