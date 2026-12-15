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
from source import read_table, write_json

PALETTE = ["#0072B2", "#D55E00", "#008462", "#894799", "#9A6700", "#333333"]
MARKERS = ["o", "^", "s", "D", "v", "X"]


def render(frame, cfg, out, prior_missing=0):
    group, x, y = cfg.get("group"), cfg.get("x"), cfg["value"]
    mode = cfg["plot"]
    if mode not in ("scatter", "distribution", "trend"):
        raise ValueError("Use scatter, distribution or trend")
    required = [y] + ([x] if mode != "distribution" else []) + ([group] if group else [])
    if not pd.api.types.is_numeric_dtype(frame[y]):
        raise ValueError("Declare the y field in numeric and verify the measurement unit")
    if mode != "distribution" and not (pd.api.types.is_numeric_dtype(frame[x]) or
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
    out.mkdir(exist_ok=True, parents=True)
    font = cfg.get("font", "DejaVu Sans")
    font_manager.findfont(font, fallback_to_default=False)
    plt.rcParams.update({"font.family": font, "font.size": 9, "pdf.fonttype": 42, "svg.fonttype": "none",
                         "axes.spines.top": False, "axes.spines.right": False})
    fig, ax = plt.subplots(figsize=(cfg.get("width_mm", 140)/25.4, cfg.get("height_mm", 95)/25.4),
                           layout="constrained")
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#DADFE3", linewidth=.5)
    log = cfg.get("log_y", False)
    if log:
        if (obs[y] <= 0).any():
            raise ValueError("Nonpositive observations cannot use a log axis")
        ax.set_yscale("log")
    counts = {}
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
        if mode == "distribution":
            xpos = i + rng.uniform(-.18, .18, size=len(part))
            obs.loc[part.index, "_mark_x"] = xpos
            ax.scatter(xpos, part[y], s=10, marker=MARKERS[i], c=color, alpha=.62, linewidths=0)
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
    if mode == "distribution":
        ax.set_xticks(range(len(levels)), labels=levels)
    elif group:
        ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1, 1))
    ax.set_xlabel(cfg["xlabel"])
    ax.set_ylabel(cfg["ylabel"])
    if cfg.get("title"):
        ax.set_title(cfg["title"], loc="left", pad=10, fontsize=11)
    fig.canvas.draw()
    bounds = fig.get_tightbbox(fig.canvas.get_renderer())
    w, h = fig.get_size_inches()
    clipped = bounds.xmin < 0 or bounds.ymin < 0 or bounds.xmax > w or bounds.ymax > h
    for ext in ("pdf", "svg", "png"):
        fig.savefig(out / f"figure.{ext}", dpi=cfg.get("dpi", 360), facecolor="white")
    plt.close(fig)
    pd.DataFrame(summaries).to_csv(out / "series.csv", index=False)
    obs[required + ["_series"] + (["_mark_x"] if mode == "distribution" else [])].to_csv(
        out / "marks.csv", index=True, index_label="source_index")
    with Image.open(out / "figure.png") as im:
        im.load()
        verified = {"pixels": list(im.size), "dpi": im.info.get("dpi")}
    encoding = {"distribution": "Horizontal jitter only. Dark bars show median and interquartile range.",
                "trend": "Lines break at recorded x values with missing responses. Unrecorded times are unknown.",
                "scatter": "One mark per included observation. Coincident marks can overlap."}
    caption = f"{cfg['ylabel']} by {cfg['xlabel']}. {encoding[mode]} "
    caption += " ".join(f"{k} (n={n})." for k, n in counts.items())
    omitted = prior_missing + len(frame) - len(obs)
    caption += f" Omitted for missing fields: {omitted}."
    if log:
        caption += " Vertical axis uses a logarithmic scale."
    (out / "caption.txt").write_text(caption, encoding="utf-8")
    return {"n": counts, "omitted": omitted, "possible_clipping": bool(clipped),
            "missing_y_at_x": gaps, "font": font, "matplotlib": matplotlib.__version__, **verified}


if __name__ == "__main__":
    config, output = map(Path, sys.argv[1:])
    spec = json.loads(config.read_text(encoding="utf-8-sig"))
    frame, audit = read_table(spec)
    checks = render(frame, spec, output)
    write_json(output / "plot-audit.json", {"input": audit, "checks": checks})
    print(checks)
