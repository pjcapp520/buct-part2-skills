"""One ledger for multiple outcomes, eligible records, figures and contrasts."""
import argparse
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import shutil
import statistics
import sys

import numpy as np
import pandas as pd
from scipy import stats
from source import read_table, write_json


def table(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def effect(a, b):
    # Always B minus A. No inference from a pooled or duplicated observational unit.
    fields = dict(delta=None, se=None, df=None, lower=None, upper=None, p=None,
                  p_holm=None, limitation="")
    if len(a) and len(b):
        fields["delta"] = statistics.fmean(b) - statistics.fmean(a)
    if min(len(a), len(b)) < 2 or min(np.ptp(a), np.ptp(b)) == 0:
        fields["limitation"] = "fewer than two values or constant sample"
        return fields
    v, w = (statistics.variance(x)/len(x) for x in (a,b))
    se = math.sqrt(v+w)
    df = (v+w)**2 / (v*v/(len(a)-1)+w*w/(len(b)-1))
    margin = float(stats.t.ppf(.975, df))*se
    d = fields["delta"]
    p = float(2*stats.t.sf(abs(d/se), df))
    ref = stats.ttest_ind(b, a, equal_var=False)
    if not math.isclose(p, float(ref.pvalue), rel_tol=1e-7, abs_tol=1e-12):
        raise ValueError("Independent Welch calculation disagrees with SciPy. Check precision.")
    fields.update(se=se, df=df, lower=d-margin, upper=d+margin, p=p)
    return fields


def figures(out, features, names, panel, spec):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import warnings
    from PIL import Image
    opts={"font.family":spec.get("font","DejaVu Sans"),"font.size":9,
          "pdf.fonttype":42,"svg.fonttype":"none","axes.spines.top":False,
          "axes.spines.right":False,"svg.hashsalt":"distribution"}
    # Dark outlines and labels carry group identity even in grayscale.
    palette=["#116B83","#AE5026","#564287","#48703D","#A3355F","#855D16"]
    if len(names)>8:
        raise ValueError("Split or facet >8 groups after inspecting the task")
    dots=[]
    pages=[]
    with plt.rc_context(opts), warnings.catch_warnings():
        warnings.filterwarnings("error",message="Glyph .* missing from font.*")
        for offset in range(0,len(features),4):
            cols=features[offset:offset+4]
            inches=float(spec.get("width_mm",178))/25.4
            if not 3.2<=inches<=16:
                raise ValueError("Set width_mm to 82–406 mm or prepare a custom layout")
            nc=1 if inches<6 or len(cols)==1 else 3 if len(cols)==3 and inches>=6.8 else 1 if len(cols)==3 else 2
            nr=math.ceil(len(cols)/nc)
            h=max(1.75,.36*len(names)+.95)
            fig,axes=plt.subplots(nr,nc,figsize=(inches,nr*h+.25),squeeze=False,layout="constrained")
            for ax in axes.flat[len(cols):]:
                ax.axis("off")
            stem="distributions-"+str(1+offset//4)
            for panel_id,(ax,col) in enumerate(zip(axes.flat,cols)):
                tick=[]
                for j,name in enumerate(names):
                    sub=panel[col,name]
                    x=sub.to_numpy(float)
                    tick.append(f"{name}  ({len(x)})")
                    if not len(x):
                        continue
                    # Deterministic vertical jitter; the numeric value is never changed.
                    y=j+np.random.default_rng(2701+j).uniform(-.20,.20,len(x))
                    ax.scatter(x,y,s=9,alpha=max(.10,min(.55,30/len(x))),
                               linewidth=0,c=palette[j%len(palette)],rasterized=False)
                    lo,mid,hi=np.quantile(x,[.25,.5,.75])
                    ax.plot([lo,hi],[j,j],color="#152537",lw=2.5,solid_capstyle="round")
                    ax.scatter(mid,j,c="white",s=26,edgecolors="#152537",linewidths=1.25,zorder=4)
                    dots.extend(dict(figure=stem,feature=col,group=name,record=int(i)+1,value=float(v),y=float(t))
                                for i,v,t in zip(sub.index,x,y))
                ax.set_yticks(range(len(names)),tick)
                ax.set_ylim(len(names)-.52,-.52)
                ax.grid(axis="x",color="#DCE1E5",lw=.6)
                ax.set_axisbelow(True)
                unit=spec.get("units",{}).get(col,"")
                default=f"{col} ({unit})" if unit else col
                ax.set_xlabel(spec.get("labels",{}).get(col,default))
                if len(cols)>1:
                    ax.set_title(chr(65+panel_id),loc="left",weight="bold",fontsize=10)
                ax.spines["left"].set_visible(False)
                ax.tick_params(axis="y",length=0)
            footer="Dots show values     Ring marks median     Bar spans Q1–Q3     (n) gives sample size"
            if inches<6:
                footer=footer.replace("median     Bar","median\nBar")
            fig.supxlabel(footer,fontsize=7)
            fig.canvas.draw()
            for ax in axes.flat[:len(cols)]:
                box=ax.get_tightbbox(fig.canvas.get_renderer())
                if not fig.bbox.contains(box.x0,box.y0) or not fig.bbox.contains(box.x1,box.y1) or ax.get_window_extent().width<100:
                    raise ValueError("Labels need shorter aliases or a wider column")
            for fmt in ["png","svg","pdf"]:
                fig.savefig(out/(stem+"."+fmt),dpi=300)
            plt.close(fig)
            with Image.open(out/(stem+".png")) as im:
                im.load()
                if abs(im.width-inches*300)>2:
                    raise ValueError("Unexpected image width")
                pages.append(dict(figure=stem,columns=cols,pixels=list(im.size),width_mm=inches*25.4))
    if not dots:
        raise ValueError("No available observations to draw")
    table(out/"coordinates.csv",dots)
    return pages


def run(filename, out):
    spec=json.loads(filename.read_text(encoding="utf-8-sig"))
    if out.exists() and any(out.iterdir()):
        raise ValueError("Use an empty working directory for a new run")
    out.mkdir(exist_ok=True,parents=True)
    features=spec.get("outcomes",spec.get("numeric",[]))
    group=spec.get("group")
    unit=spec.get("unit_id")
    if not features or not isinstance(features,list) or len(set(features))!=len(features) or (
            set(features)-set(spec.get("numeric",[])) or set(features)&{group,unit}):
        raise ValueError("Give distinct numeric outcomes. Keep identifiers and grouping variables separate.")
    if "lookup" in spec:
        raise ValueError("Use source.py or pipeline.py for joins. Supply one verified table here.")
    source=dict(spec,file=str((filename.parent/spec["file"]).resolve()))
    data,audit=read_table(source)
    if not data.index.equals(pd.RangeIndex(len(data))):
        raise ValueError("Need sequential row indices")
    if spec.get("expected_rows") is not None and len(data)!=spec["expected_rows"]:
        raise ValueError(f"Unexpected record count {len(data)}. Inspect source version and filtering.")
    g=data[group].astype("string") if group else pd.Series("All",index=data.index)
    if (g.dropna().str.strip()!=g.dropna()).any():
        raise ValueError("Resolve surrounding whitespace in group names explicitly")
    observed=list(dict.fromkeys(g.dropna().astype(str)))
    names=spec.get("order",observed)
    if not names or sorted(names)!=sorted(observed):
        raise ValueError("Supply every observed group exactly once in order as text")
    for key in ("welch","complete_case","plot_distributions","pack_code"):
        if key in spec and type(spec[key]) is not bool:
            raise ValueError(f"{key} requires a JSON boolean")
    family=spec.get("welch",False)
    if family:
        if len(names)<2 or spec.get("design")!="independent" or not unit or spec.get("pair_id"):
            raise ValueError("Welch needs independent units in at least two groups and their unit_id")
        key=data[unit].astype("string")
        if key.isna().any() or key.str.strip().eq("").any() or key.str.strip().duplicated().any():
            raise ValueError("Resolve missing or repeated units. Use paired or clustered methods as appropriate.")
    common=data[features].notna().all(axis=1)&g.notna()
    common_only=spec.get("complete_case",False)
    contexts={}
    estimates=[]
    changes=[]
    assignment=[]
    for col in features:
        for i in data.index:
            state=("missing_group" if pd.isna(g.at[i]) else "missing_outcome" if pd.isna(data.at[i,col])
                   else "not_jointly_complete" if common_only and not common.at[i] else "included")
            assignment.append(dict(record=i+1,feature=col,group=None if pd.isna(g.at[i]) else str(g.at[i]),
                                  status=state,complete=bool(common.at[i]),value=None if pd.isna(data.at[i,col]) else float(data.at[i,col])))
        for name in names:
            mask=g.eq(name).fillna(False)
            available=data.loc[mask,col].dropna()
            joint=data.loc[mask&common,col]
            sample=joint if common_only else available
            contexts[col,name]=sample
            n=len(sample)
            vals=[float(x) for x in sample]
            quant=[float(x) for x in np.quantile(vals,[.25,.5,.75])] if n else [None]*3
            summary=dict(feature=col,group=name,unit=spec.get("units",{}).get(col,""),
                         total=int(mask.sum()),missing=int(mask.sum())-len(available),n=n,
                         mean=statistics.fmean(vals) if n else None,sd=statistics.stdev(vals) if n>1 else None,
                         minimum=min(vals,default=None),q1=quant[0],median=quant[1],q3=quant[2],maximum=max(vals,default=None),
                         available_n=len(available),joint_n=len(joint),available_mean=float(available.mean()) if len(available) else None,
                         joint_mean=float(joint.mean()) if len(joint) else None)
            estimates.append(summary)
        if family:
            for a,b in itertools.combinations(names,2):
                x,y=[list(contexts[col,k].astype(float)) for k in (a,b)]
                # Match contrasts.py: first level minus second in the declared order.
                changes.append(dict(feature=col,reference=b,comparison=a,n_ref=len(y),n_cmp=len(x),**effect(y,x)))
    running=0
    for i,row in enumerate(sorted((r for r in changes if r["p"] is not None),key=lambda r:r["p"])):
        running=max(running,min(1.,(len(changes)-i)*row["p"]))
        row["p_holm"]=running
    table(out/"membership.csv",assignment)
    table(out/"summary.csv",estimates)
    if changes:
        table(out/"contrasts.csv",changes)
    write_json(out/"import.json",audit)
    pages=figures(out,features,names,contexts,spec) if spec.get("plot_distributions") else []
    # Recover counts, coordinates and means from files, independent of pandas groupby.
    def get(file):
        with (out/file).open(encoding="utf-8",newline="") as f:
            return list(csv.DictReader(f))
    included={(r["feature"],r["group"],int(r["record"])):float(r["value"])
              for r in get("membership.csv") if r["status"]=="included"}
    if pages:
        coords=get("coordinates.csv")
        seen={(r["feature"],r["group"],int(r["record"])):float(r["value"]) for r in coords}
        if seen!=included or len(coords)!=len(included):
            raise ValueError("Chart coordinates disagree with membership")
    for r in get("summary.csv"):
        xs=[v for (k,gname,i),v in included.items() if k==r["feature"] and gname==r["group"]]
        if len(xs)!=int(r["n"]) or (xs and not math.isclose(math.fsum(xs)/len(xs),float(r["mean"]),abs_tol=1e-12)):
            raise ValueError("Check saved group counts and means")
    result=dict(records=len(data),missing_group=int(g.isna().sum()),joint_records=int(common.sum()),
                selection="joint" if common_only else "available per outcome",included_measurements=len(included),
                summaries=estimates,contrasts=changes,figures=pages,sha256=audit["sha256"])
    write_json(out/"study.json",result)
    def f(x): return "NA" if x is None else f"{x:.5g}"
    report=["# Measurement summary","",f"{len(data)} input records. Missing group: {result['missing_group']}. Jointly complete: {int(common.sum())}.",
            f"Selection: {result['selection']}. Source: {audit['source']}. Record IDs follow the query or file, starting at 1.",
            "Values are not imputed. Repeated values are retained. Differences in denominators may change comparisons.","",
            "| Outcome | Group | Unit | n | Mean | Sample SD | Median | Q1 to Q3 | Joint n | Joint mean |",
            "|---|---|---|---:|---:|---:|---:|---|---:|---:|"]
    for row in estimates:
        r=[row["feature"],row["group"],row["unit"],row["n"],f(row["mean"]),f(row["sd"]),f(row["median"]),
           f(row["q1"])+" to "+f(row["q3"]),row["joint_n"],f(row["joint_mean"])]
        report.append("| "+" | ".join(str(x).replace("|",r"\|").replace("\n"," ") for x in r)+" |")
    if changes:
        report+=["","## Independent comparisons",
                 "Comparison minus reference. Intervals are pointwise 95% Welch intervals. Holm covers all planned pairs across outcomes. Independent units are assumed, not established by unique IDs."]
        for r in changes:
            report.append(f"- {r['feature']}, {r['comparison']} minus {r['reference']}: {f(r['delta'])} [{f(r['lower'])}, {f(r['upper'])}], Holm p = {f(r['p_holm'])}. {r['limitation']}")
    report+=["","Review units, missingness and study design before interpretation. Group differences alone do not establish causality."]
    (out/"report.md").write_text("\n".join(report)+"\n",encoding="utf-8")
    files=["summary.csv","membership.csv","study.json"]+(["contrasts.csv"] if changes else [])+(["coordinates.csv"] if pages else [])
    checks={x:hashlib.sha256((out/x).read_bytes()).hexdigest() for x in files}
    if spec.get("replay"):
        expected=spec["replay"]
        if expected!=checks:
            raise ValueError("Reproduction differs. Compare source, row order, environment and numeric precision.")
    if spec.get("pack_code"):
        code=out/"code"
        code.mkdir()
        for f in ("study.py","source.py"):
            shutil.copyfile(Path(__file__).parent/f,code/f)
        write_json(code/"plan.json",dict(spec,file=Path(spec["file"]).name,pack_code=False,replay=checks))
        (code/"environment.txt").write_text("\n".join([sys.version.split()[0]]+[f"{k}=={sys.modules[k].__version__}" for k in ["numpy","scipy","pandas","matplotlib","PIL"] if k in sys.modules])+"\n",encoding="utf-8")
    write_json(out/"verified.json",checks)
    print(len(estimates),"summaries,",len(included),"measurements,",len(changes),"planned comparisons,",len(pages),"figures")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    run(args.plan,args.out)
