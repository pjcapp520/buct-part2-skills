"""Draw observations and export the underlying mark table, caption and export checks."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
import pandas as pd
from PIL import Image
from source import read_table, write_json, pairing

PALETTE = ["#0072B2", "#D55E00", "#008462", "#894799", "#9A6700", "#333333"]
MARKERS = ["o", "^", "s", "D", "v", "X"]


def draw_panels(obs,levels,cfg,limits,out):
    """Separate overlapping groups without silently rescaling the axes."""
    x,y=cfg["x"],cfg["value"]
    ncol=2 if len(levels) in (2,4) else 3
    nrow=(len(levels)+ncol-1)//ncol
    f,axes=plt.subplots(nrow,ncol,figsize=(ncol*2.85+.35,nrow*2.45+.35),
                        layout="constrained",squeeze=False)
    panels=[]
    titles=[]
    try:
        f.supxlabel(cfg["xlabel"],fontsize=10)
        f.supylabel(cfg["ylabel"],fontsize=10)
        for i,axis in enumerate(axes.flat):
            if i>=len(levels):
                axis.set_axis_off()
                continue
            name=levels[i]
            part=obs.loc[obs["_series"]==name]
            pts=axis.scatter(part[x],part[y],s=22,marker=MARKERS[i],c=PALETTE[i],alpha=.76,
                             edgecolors="none")
            if not np.array_equal(pts.get_offsets(),part[[x,y]].to_numpy(float)):
                raise ValueError(f"Scatter observations differ in panel {name}")
            title=f"({chr(97+i)})  {name}   (n={len(part)})"
            titles.append(axis.set_title(title,loc="left",fontsize=9.5,pad=8,color="#202F3C",fontweight="bold"))
            axis.set(xlim=limits["x"]["displayed"],ylim=limits["y"]["displayed"])
            axis.set_axisbelow(True)
            axis.grid(axis="y",color="#DADFE3",linewidth=.5)
            axis.tick_params(labelsize=8)
            axis.locator_params(axis="both",nbins=5)
            panels.append(dict(series=name,panel=chr(97+i),n=len(part),
                               source_indices=list(map(str,part.index))))
        f.canvas.draw()
        renderer=f.canvas.get_renderer()
        for ax,record,label in zip(axes.flat,panels,titles):
            for key,bounds in (("x",ax.get_xlim()),("y",ax.get_ylim())):
                if list(bounds)!=limits[key]["displayed"]:
                    raise ValueError("Shared axis limits changed")
                record[key+"lim"]=list(map(float,bounds))
            for ticks in (ax.get_xticklabels(),ax.get_yticklabels()):
                boxes=[t.get_window_extent(renderer) for t in ticks if t.get_visible() and t.get_text()]
                if any(a.overlaps(b) for a,b in zip(boxes,boxes[1:])):
                    raise ValueError("Panel ticks overlap. Rescale the input and document its new units.")
            if label.get_window_extent(renderer).width>ax.get_window_extent(renderer).width:
                raise ValueError("Panel name too long. Supply a documented shorter series name.")
        bbox=f.get_tightbbox(renderer)
        if (bbox.xmin<0 or bbox.ymin<0 or bbox.xmax>f.get_figwidth() or bbox.ymax>f.get_figheight()):
            raise ValueError("Panel labels outside canvas. Shorten labels or split the comparison.")
        for ext in ("pdf","png","svg"):
            f.savefig(out/f"facets.{ext}",facecolor="white",dpi=cfg.get("dpi",360))
        with Image.open(out/"facets.png") as image:
            image.verify()
        return panels
    finally:
        plt.close(f)


def render(frame, cfg, out, prior_missing=0):
    group, x, y = cfg.get("group"), cfg.get("x"), cfg["value"]
    mode = cfg["plot"]
    if mode not in ("scatter", "distribution", "trend", "paired"):
        raise ValueError("Use scatter, distribution, trend or paired")
    categorical=mode in ("paired","distribution")
    required = [y] + ([x] if not categorical else []) + ([group] if group else [])
    if not pd.api.types.is_numeric_dtype(frame[y]):
        raise ValueError("Declare the y field in numeric and verify the measurement unit")
    if not categorical and not (pd.api.types.is_numeric_dtype(frame[x]) or
            pd.api.types.is_datetime64_any_dtype(frame[x])):
        raise ValueError("Provide a numeric or dated horizontal axis, not lexicographically sorted strings")
    if not frame.index.is_unique or {"_series","_mark_x"} & set(frame):
        raise ValueError("Need unique source indices and unambiguous mark columns")
    obs = frame.dropna(subset=required).copy()
    if group:
        obs = obs.loc[obs[group].astype(str).str.strip().ne("")].copy()
    obs["_series"] = obs[group].astype(str) if group else "All"
    levels = [str(k) for k in cfg.get("order", obs["_series"].unique())]
    if not 1 <= len(levels) <= 6 or len(set(levels)) != len(levels) or set(obs["_series"]) != set(levels):
        raise ValueError("Use 1–6 explicit series per panel, with a complete unique order")
    connections=[]
    facets=cfg.get("facet_by_group",False)
    if facets and (mode!="scatter" or not group or len(levels)<2 or cfg.get("log_y")
                   or not pd.api.types.is_numeric_dtype(frame[x])):
        raise ValueError("Use facets for a linear numeric scatter comparison of 2–6 groups")
    if mode=="paired":
        if len(levels)!=2 or cfg.get("design")!="paired" or not group or not cfg.get("pair_id"):
            raise ValueError("Use two conditions, paired design and a pair_id column")
        wide,locations=pairing(frame,cfg)
        pairs=wide[levels].dropna()
        if pairs.empty:
            raise ValueError("No complete pairs. Show the two sets separately and report missingness.")
        connections=[[locations[k,levels[0]],locations[k,levels[1]]] for k in pairs.index]
    summary = cfg.get("summary","median_iqr")
    if summary not in ("median_iqr","mean_ci"):
        raise ValueError("Unknown summary type")
    if summary=="mean_ci":
        if mode!="distribution" or cfg.get("design")!="independent" or cfg.get("log_y"):
            raise ValueError("Mean t intervals require independent groups on a linear distribution plot")
        if cfg.get("unit_id"):
            ids=obs[cfg["unit_id"]].astype("string").str.strip()
            if ids.isna().any() or ids.eq("").any() or ids.duplicated().any():
                raise ValueError("Independent units missing or repeated")
        level=float(cfg.get("confidence",.95))
        if not 0<level<1:
            raise ValueError("Invalid confidence")
        from scipy.stats import t
    out.mkdir(exist_ok=True, parents=True)
    font = cfg.get("font", "DejaVu Sans")
    font_path=font_manager.findfont(font, fallback_to_default=False)
    from matplotlib.ft2font import FT2Font
    literals=[cfg["xlabel"],cfg["ylabel"],cfg.get("title") or ""]
    if group or categorical:
        literals.extend(levels)
    glyphs=FT2Font(font_path).get_charmap()
    missing=sorted({ch for label in literals for ch in str(label) if not ch.isspace() and ord(ch) not in glyphs})
    if missing:
        raise ValueError(f"Missing glyphs in {font}: {''.join(missing[:20])}. Specify a font covering all labels")
    plt.rcParams.update({"font.family": font, "font.size": 9, "pdf.fonttype": 42, "svg.fonttype": "none",
                         "axes.spines.top": False, "axes.spines.right": False})
    size=(cfg.get("width_mm", 140)/25.4,cfg.get("height_mm", 95)/25.4)
    margins=cfg.get("marginal_bins")
    marginal_rows=[]
    if margins is not None:
        if (type(margins) is not int or not 2<=margins<=100 or mode!="scatter" or cfg.get("log_y")
                or not pd.api.types.is_numeric_dtype(frame[x])):
            raise ValueError("marginal_bins requires 2–100 bins and a linear numeric scatter plot")
        fig=plt.figure(figsize=size,layout="constrained")
        grid=fig.add_gridspec(2,2,width_ratios=(4,1),height_ratios=(1,4),wspace=.03,hspace=.03)
        ax=fig.add_subplot(grid[1,0])
        top=fig.add_subplot(grid[0,0],sharex=ax)
        side=fig.add_subplot(grid[1,1],sharey=ax)
        key_ax=fig.add_subplot(grid[0,1])
        key_ax.set_axis_off()
        top.tick_params(axis="x",bottom=False,labelbottom=False)
        side.tick_params(axis="y",left=False,labelleft=False)
        top.set_ylabel("n")
        side.set_xlabel("n")
        top.yaxis.get_major_locator().set_params(nbins=3,integer=True)
        side.xaxis.get_major_locator().set_params(nbins=3,integer=True)
        x_edges=np.histogram_bin_edges(obs[x].to_numpy(float),bins=margins)
        y_edges=np.histogram_bin_edges(obs[y].to_numpy(float),bins=margins)
    else:
        fig,ax=plt.subplots(figsize=size,layout="constrained")
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#DADFE3", linewidth=.5)
    log = cfg.get("log_y", False)
    if log:
        if (obs[y] <= 0).any():
            raise ValueError("Nonpositive observations cannot use a log axis")
        ax.set_yscale("log")
    counts = {}
    if mode=="paired":
        ax.plot([0,1],pairs.to_numpy(float).T,color="#667584",linewidth=.8,alpha=.56,zorder=1)
        ax.set_xlim(-.22,1.22)
        obs["_paired"]=obs.index.to_series().astype(str).isin({i for pair in connections for i in pair})
    summaries = []
    gaps = {}
    rng = np.random.default_rng(213)
    for i, name in enumerate(levels):
        part = obs[obs["_series"] == name]
        counts[name] = len(part)
        q1, median, q3 = np.quantile(part[y], [.25, .5, .75])
        summaries.append({"series":name, "n":len(part), "q1":q1, "median":median, "q3":q3,
                          "min":part[y].min(), "max":part[y].max()})
        color = PALETTE[i]
        if mode=="paired":
            for flag in (True,False):
                values=part.loc[part["_paired"].eq(flag),y]
                if len(values):
                    ax.scatter(np.full(len(values),i),values,marker=MARKERS[i],s=22,
                               facecolor=color if flag else "white",edgecolor=color,zorder=3)
        elif mode == "distribution":
            xpos = i + rng.uniform(-.18, .18, size=len(part))
            obs.loc[part.index, "_mark_x"] = xpos
            ax.scatter(xpos, part[y], s=10, marker=MARKERS[i], c=color, alpha=.62, linewidths=0)
            if summary=="mean_ci":
                n=len(part)
                mean=part[y].mean()
                sd=part[y].std(ddof=1)
                width=t.ppf((1+level)/2,n-1)*sd/np.sqrt(n) if n>1 and sd>0 else None
                summaries[-1].update(mean=mean,ci_level=level,
                    ci_low=mean-width if width is not None else None,ci_high=mean+width if width is not None else None,
                    ci_note="" if width is not None else "insufficient units or zero spread")
                ax.errorbar(i,mean,yerr=width,fmt="D",color="#202327",ecolor="#202327",
                            ms=5,mfc="white",capsize=4,zorder=4)
            else:
                ax.vlines(i, q1, q3, linewidth=2, color="#202327")
                ax.hlines(median, i-.22, i+.22, linewidth=1.5, color="#202327")
        elif mode == "trend":
            path = frame if not group else frame[frame[group].astype("string").eq(name)]
            path = path.dropna(subset=[x]).sort_values(x)
            if path[x].duplicated().any():
                raise ValueError("Aggregate to one point per time and series before joining")
            gaps[name] = [str(v) for v in path.loc[path[y].isna(),x]]
            ax.plot(path[x], path[y].to_numpy(dtype=float,na_value=np.nan),
                    marker=MARKERS[i], ms=4, color=color, label=name)
        else:
            ax.scatter(part[x], part[y], s=15, marker=MARKERS[i], c=color, alpha=.72,
                       edgecolors="none", label=name)
            if margins:
                for axis,column,edges,where,orientation in (
                    ("x",x,x_edges,top,"vertical"),("y",y,y_edges,side,"horizontal")):
                    values,_=np.histogram(part[column].to_numpy(float),bins=edges)
                    if int(values.sum())!=len(part):
                        raise ValueError(f"Unreconciled histogram for {name} on {axis}")
                    where.stairs(values,edges,orientation=orientation,color=color,linewidth=1.3,
                                 linestyle=["-","--","-.",":",(0,(4,1,1,1)),(0,(2,2,1,2))][i])
                    for j,n in enumerate(values):
                        marginal_rows.append(dict(series=name,axis=axis,field=column,low=edges[j],
                            high=edges[j+1],right_closed=j==len(values)-1,count=int(n)))
    if categorical:
        ax.set_xticks(range(len(levels)), labels=levels)
    elif group and margins:
        from matplotlib.lines import Line2D
        styles=["-","--","-.",":",(0,(4,1,1,1)),(0,(2,2,1,2))]
        handles=[Line2D([],[],color=PALETTE[i],marker=MARKERS[i],markersize=4,linewidth=1.2,
                        linestyle=styles[i],label=name) for i,name in enumerate(levels)]
        key_ax.legend(handles=handles,frameon=False,loc="center",fontsize=8,
                      handlelength=2.3,handletextpad=.4,borderaxespad=0)
    elif group:
        ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1, 1))
    ax.set_xlabel(cfg["xlabel"])
    ax.set_ylabel(cfg["ylabel"])
    if cfg.get("title"):
        (top if margins else ax).set_title(cfg["title"], loc="left", pad=10, fontsize=11)
    # dataLim includes the ends of error bars, unlike a min/max check of raw points.
    limits={}
    for axis,interval,setter,getter in (("x",ax.dataLim.intervalx,ax.set_xlim,ax.get_xlim),
                                       ("y",ax.dataLim.intervaly,ax.set_ylim,ax.get_ylim)):
        key=axis+"lim"
        if key in cfg:
            if axis=="x" and (categorical or pd.api.types.is_datetime64_any_dtype(frame[x])):
                plt.close(fig)
                raise ValueError("Specify xlim only for numeric x. Keep all categories and dates.")
            lo,hi=map(float,cfg[key])
            if (not np.isfinite([lo,hi]).all() or lo>=hi or lo>interval[0] or hi<interval[1]
                    or (axis=="y" and log and lo<=0)):
                plt.close(fig)
                raise ValueError(f"{key} invalid or clips data or uncertainty {list(interval)}")
            setter(lo,hi)
        limits[axis]={"data_and_intervals":list(map(float,interval)),"displayed":list(map(float,getter()))}
    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    collisions=[]
    for axis,ticks in [("x",ax.get_xticklabels()),("y",ax.get_yticklabels())]:
        ticks=[t for t in ticks if t.get_visible() and t.get_text().strip()]
        for left,right in zip(ticks,ticks[1:]):
            if left.get_window_extent(renderer).overlaps(right.get_window_extent(renderer)):
                collisions.append([axis,left.get_text(),right.get_text()])
    coords=["_series",y] if categorical else [x,y]
    repeats=int(obs.duplicated(coords,keep=False).sum()) if mode!="distribution" else 0
    if cfg.get("strict_labels") and collisions:
        plt.close(fig)
        raise ValueError(f"Overlapping tick labels. Widen or split the figure and recheck {collisions[:3]}")
    bounds = fig.get_tightbbox(fig.canvas.get_renderer())
    w, h = fig.get_size_inches()
    clipped = bounds.xmin < 0 or bounds.ymin < 0 or bounds.xmax > w or bounds.ymax > h
    for ext in ("pdf", "svg", "png"):
        fig.savefig(out / f"figure.{ext}", dpi=cfg.get("dpi", 360), facecolor="white")
    plt.close(fig)
    pd.DataFrame(summaries).to_csv(out / "series.csv", index=False)
    if margins:
        pd.DataFrame(marginal_rows).to_csv(out/"marginals.csv",index=False)
    extra=["_paired"] if mode=="paired" else (["_mark_x"] if mode=="distribution" else [])
    obs[required + ["_series"] + extra].to_csv(
        out / "marks.csv", index=True, index_label="source_index")
    with Image.open(out / "figure.png") as im:
        im.load()
        verified = {"pixels": list(im.size), "dpi": im.info.get("dpi")}
        if cfg.get("grayscale_preview"):
            im.convert("L").save(out/"grayscale.png")
            verified["grayscale_preview"]="grayscale.png"
    encoding = {"distribution": "Horizontal jitter only. Dark bars show median and interquartile range.",
                "trend": "Lines break at recorded x values with missing responses. Unrecorded times are unknown.",
                "scatter": "One mark per included observation. Coincident marks can overlap."}
    if mode=="paired":
        encoding["paired"]=(f"Lines link {len(connections)} complete pairs. "
                            f"Open markers indicate {len(obs)-2*len(connections)} unpaired observations. "
                            "Coincident points may overlap.")
    if summary=="mean_ci":
        encoding["distribution"]=(f"Jittered observations. Open diamonds mark group means. "
                                  f"Bars show pointwise {level:.1%} Student t intervals around each mean.")
        undefined=[r["series"] for r in summaries if r["ci_note"]]
        if undefined:
            encoding["distribution"]+=" Intervals unavailable for " + ", ".join(undefined)+"."
    caption = f"{cfg['ylabel']} by {cfg['xlabel']}. {encoding[mode]} "
    caption += " ".join(f"{k} (n={n})." for k, n in counts.items())
    omitted = prior_missing + len(frame) - len(obs)
    caption += f" Omitted for missing fields: {omitted}."
    if log:
        caption += " Vertical axis uses a logarithmic scale."
    if repeats:
        caption+=f" {repeats} observations share coordinates with another point."
    if margins:
        caption+=f" Top and right show group counts per bin ({margins} common bins per axis). The last bin includes the upper endpoint."
        verified["marginal_bins"]=margins
    if facets:
        verified["panels"]=draw_panels(obs,levels,cfg,limits,out)
        caption+=" The companion panels separate groups on identical axes using the same observations."
    (out / "caption.txt").write_text(caption, encoding="utf-8")
    return {"n": counts, "omitted": omitted,"connected_indices":connections,"possible_clipping": bool(clipped),
            "axis_limits":limits,"glyphs_checked":True,
            "overlapping_ticks":collisions,"observations_at_shared_coordinates":repeats,
            "missing_y_at_x": gaps, "font": font, "matplotlib": matplotlib.__version__, **verified}


if __name__ == "__main__":
    config, output = map(Path, sys.argv[1:])
    spec = json.loads(config.read_text(encoding="utf-8-sig"))
    frame, audit = read_table(spec)
    checks = render(frame, spec, output)
    write_json(output / "plot-audit.json", {"input": audit, "checks": checks})
    print(checks)
