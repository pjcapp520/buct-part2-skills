"""Execute an auditable analysis from one table and reconcile visible group counts."""
import json
import math
import csv
import hashlib
import io
import importlib.metadata
import shutil
import sys
from pathlib import Path

from source import read_table, write_json, pairing
from contrasts import analyze, export_contrasts
from plot import render


def plan_digest(cfg):
    encoded=json.dumps(cfg,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def verify(out,cfg=None):
    with (out/"audit.json").open(encoding="utf-8") as stream:
        audit=json.load(stream)
    for name,digest in audit["sha256"].items():
        path=out/name
        if Path(name).name!=name or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError(f"Missing or changed artifact {name}. Regenerate from the recorded input.")
    if cfg is not None:
        if plan_digest(cfg)!=audit["plan_sha256"]:
            raise ValueError("Analysis plan changed. Review fields, filters and SQL before regenerating.")
        original=json.loads((out/"import.json").read_text(encoding="utf-8"))
        for key,src,info in [("file",cfg,original)]+(
                [("lookup",cfg["lookup"],original["lookup"]["input"])] if "lookup" in cfg else []):
            if hashlib.sha256(Path(src["file"]).read_bytes()).hexdigest()!=info["sha256"]:
                raise ValueError(f"Source {key} changed since import")
    def read(name):
        with (out/name).open(encoding="utf-8",newline="") as stream:
            return list(csv.DictReader(stream))
    kept_rows,omitted=read("analysis.csv"),read("missing-fields.csv")
    selected={int(r["_row"]):r for r in kept_rows}
    dropped={int(r["_row"]) for r in omitted}
    if (len(kept_rows)!=len(selected) or len(omitted)!=len(dropped)
            or set(selected)&dropped or (set(selected)|dropped)!=set(range(1,audit["raw"]+1))
            or len(selected)!=audit["included"] or len(dropped)!=audit["excluded"]):
        raise ValueError("Source records missing or counted twice across the saved tables")
    group,value=audit["group"],audit["value"]
    if cfg is not None:
        raw,_=read_table(cfg)
        if (group,value)!=(cfg["group"],cfg["value"]) or len(raw)!=audit["raw"]:
            raise ValueError("Analysis fields or row count differ from the source")
        raw.insert(0,"_row",range(1,len(raw)+1))
        required=[group,value]+([cfg["x"]] if cfg["plot"] not in ("paired","distribution") else [])
        missing=raw[required].isna()
        for col in required:
            missing[col] |= raw[col].astype(str).str.strip().eq("")
        exclude=missing.any(axis=1)
        for mask,saved,excluded in [(~exclude,kept_rows,False),(exclude,omitted,True)]:
            subset=raw.loc[mask]
            # Preserve pandas' date, null and numeric formatting for this subset.
            expected=csv.DictReader(io.StringIO(subset.to_csv(index=False),newline=""))
            if len(saved)!=len(subset):
                raise ValueError("Selection does not agree with required fields")
            for row,actual in zip(expected,saved):
                if excluded:
                    pos=int(row["_row"])-1
                    row["_missing_fields"]="|".join(k for k in required if missing.iloc[pos][k])
                if row!=actual:
                    raise ValueError(f"Saved values or exclusions differ from source record {row['_row']}")
    marks=read("marks.csv")
    for mark in marks:
        i=int(mark["source_index"])+1
        if i not in selected or (selected[i][group],selected[i][value])!=(mark["_series"],mark[value]):
            raise ValueError(f"Reconcile plotted label and measurement at record {i}")
        if mark.get(group)!=selected[i][group] or (audit.get("x") and mark.get(audit["x"])!=selected[i][audit["x"]]):
            raise ValueError(f"Plotted coordinates differ at record {i}")
    if sorted(int(mark["source_index"])+1 for mark in marks)!=sorted(selected):
        raise ValueError("Reconcile plotted records")
    stats=json.loads((out/"statistics.json").read_text(encoding="utf-8"))
    if {r[group] for r in kept_rows}!=set(stats["summaries"]) or set(stats["summaries"])!=set(audit["groups"]):
        raise ValueError("Group membership differs")
    for k,s in stats["summaries"].items():
        values=[float(r[value]) for r in kept_rows if r[group]==k]
        if not (len(values)==s["n"]==audit["groups"][k] and math.isclose(
                math.fsum(values)/len(values),s["mean"],rel_tol=1e-10,abs_tol=1e-12)):
            raise ValueError(f"Recomputed group count or mean differs for {k}")
    for panel in audit["export"].get("panels",[]):
        indices=[str(int(r["_row"])-1) for r in kept_rows if r[group]==panel["series"]]
        if indices!=panel["source_indices"]:
            raise ValueError("Incorrect facet membership")
    if audit["export"].get("marginal_bins"):
        for entry in read("marginals.csv"):
            lo,hi=map(float,(entry["low"],entry["high"]))
            actual=[float(m[entry["field"]]) for m in marks if m["_series"]==entry["series"]]
            count=sum(lo<=x<hi or (entry["right_closed"]=="True" and x==hi) for x in actual)
            if count!=int(entry["count"]):
                raise ValueError("Recheck marginal bin counts using plotted records")
    for row in stats.get("associations",{}).get("rows",[]):
        key=row["predictor"]
        complete=[(i,r) for i,r in selected.items() if r[key]!=""]
        if {str(i-1) for i,r in complete}!=set(row["source_indices"]) or len(complete)!=row["paired_rows"]:
            raise ValueError(f"Recheck paired sample for {key}")
        if "coefficient" in row and row["method"]=="pearson":
            from statistics import correlation
            coef=correlation([float(r[key]) for i,r in complete],[float(r[value]) for i,r in complete])
            if not math.isclose(coef,row["coefficient"],abs_tol=1e-10):
                raise ValueError(f"Pearson coefficient mismatch for {key}")
    comparisons=read("contrasts.csv")
    if len(comparisons)!=len(stats.get("comparisons",[])):
        raise ValueError("Saved contrast count differs")
    for row,comp in zip(comparisons,stats.get("comparisons",[])):
        if [row["first"],row["second"]]!=comp["first_minus_second"]:
            raise ValueError("Saved contrast direction differs")
        for field in ("p","p_holm"):
            if row[field]!=(str(comp[field]) if comp.get(field) is not None else ""):
                raise ValueError(f"Saved {field} differs from statistics")
        for field,num in zip(("bonferroni_lo","bonferroni_hi"),comp.get("bonferroni_ci",["",""])):
            if row[field]!=str(num):
                raise ValueError(f"Saved simultaneous interval differs at {field}")
    result={"records":audit["raw"],"plotted":len(marks),"comparisons":len(comparisons),
            "verified_files":len(audit["sha256"])}
    if cfg is not None:
        result["checked_plan_and_inputs"]=True
    return result


def run(cfg, out):
    out.mkdir(parents=True, exist_ok=True)
    data, audit = read_table(cfg)
    if {"_row","_missing_fields","source_index"} & set(data):
        raise ValueError("Rename fields reserved for record tracking")
    write_json(out / "import.json", audit)
    data.insert(0, "_row", range(1, len(data)+1))
    selection = data.copy()
    if cfg.get("unique_by"):
        key_data = selection[cfg["unique_by"]]
        if key_data.isna().any().any() or any(key_data[k].astype(str).str.strip().eq("").any() for k in key_data):
            raise ValueError("Resolve missing keys before deduplication")
        repeated = selection.duplicated(cfg["unique_by"], keep=False)
        if repeated.any():
            selection.loc[repeated].to_csv(out / "key-conflicts.csv", index=False)
            raise ValueError("Resolve key conflicts with the stated precedence rule and rerun")
    fields = [cfg["group"], cfg["value"]]
    if cfg["plot"] not in ("distribution","paired"):
        fields.append(cfg["x"])
    if any(k not in fields for k in cfg.get("complete_on",[])):
        raise ValueError("Analysis and plot fields must agree. Supply a documented common subset for extra selection fields.")
    pair_population=None
    if cfg.get("design")=="paired":
        pair_population,_=pairing(data,cfg)
    keep = selection[fields].notna().all(axis=1) & selection[cfg["group"]].astype(str).str.strip().ne("")
    dropped = selection.loc[~keep].copy()
    dropped["_missing_fields"] = ["|".join(k for k in fields if selection[k].isna()[i]
                                      or not str(selection.at[i,k]).strip()) for i in dropped.index]
    dropped.to_csv(out / "missing-fields.csv", index=False)
    analysis = selection.loc[keep].copy()
    if analysis.empty:
        raise ValueError("No complete observations for selected fields")
    analysis.to_csv(out / "analysis.csv", index=False)
    stats = analyze(analysis, cfg)
    excluded = int((~keep).sum())
    stats["excluded_missing"] += excluded
    stats["population"]["basis"]="analysis.csv after complete-case selection"
    stats["population"]["raw_rows"]=len(data)
    stats["population"]["excluded_records"]=dropped["_row"].tolist()
    population_shift={}
    for k,g in data.dropna(subset=[cfg["group"],cfg["value"]]).groupby(cfg["group"],sort=False):
        if not str(k).strip():
            continue
        used=stats["summaries"].get(str(k),{})
        if len(g)!=used.get("n",0):
            population_shift[str(k)]=dict(endpoint_n=len(g),included_n=used.get("n",0),
                endpoint_mean=float(g[cfg["value"]].mean()),included_mean=used.get("mean"))
    stats["population"]["raw_endpoint_sensitivity"]=population_shift
    stats["population"]["raw_missing_endpoint_by_group"]={str(k):int(v) for k,v in
        data[cfg["value"]].isna().groupby(data[cfg["group"]],dropna=False).sum().items()}
    if pair_population is not None:
        p=stats["pairing"]
        p["raw_ids_with_condition"]=len(pair_population)
        p["raw_missing_all_endpoints"]=int(pair_population.isna().all(axis=1).sum())
        p["ids_without_any_included_row"]=len(pair_population)-p["observed_ids"]
        p["basis"]="analysis.csv except raw_* and ids_without_any_included_row"
        if p["ids_without_any_included_row"]<p["raw_missing_all_endpoints"]:
            raise ValueError("Selected pair counts exceed observed respondents")
    write_json(out / "statistics.json", stats)
    export_contrasts(stats,out/"contrasts.csv")
    plot = render(data, cfg, out)
    if cfg["plot"]=="paired":
        level_order=list(stats["summaries"])
        for comp in stats.get("comparisons",[]):
            first,second=comp["first_minus_second"]
            pairs={tuple(p) for p in comp["complete_row_indices"]}
            if first!=level_order[0]:
                pairs={(b,a) for a,b in pairs}
            if pairs!=set(map(tuple,plot["connected_indices"])):
                raise ValueError(f"Paired plot and {first}/{second} comparison contain different records")
    n = {k: r["n"] for k, r in stats["summaries"].items()}
    if (n != plot["n"] or sum(n.values()) + excluded != len(data)
            or plot["omitted"] != excluded or stats["excluded_missing"] != excluded):
        raise ValueError("Reconcile analysis population, plotted sample and exclusions")
    with (out / "marks.csv").open(encoding="utf-8", newline="") as stream:
        marks = list(csv.DictReader(stream))
    ids = [int(row["source_index"]) for row in marks]
    if sorted(ids) != sorted(analysis.index):
        raise ValueError("Plot source rows differ from analysis")
    means = {}
    for k, summary in stats["summaries"].items():
        values = [float(row[cfg["value"]]) for row in marks if row["_series"] == k]
        means[k] = math.fsum(values) / len(values)
        if len(values) != summary["n"] or not math.isclose(
                means[k],summary["mean"],rel_tol=1e-10,abs_tol=1e-12):
            raise ValueError(f"Recheck plotted data for {k}")
    digests = {p:hashlib.sha256((out / p).read_bytes()).hexdigest()
               for p in ("analysis.csv","marks.csv","statistics.json","missing-fields.csv","contrasts.csv","series.csv")}
    checks = {"input_sha256":audit["sha256"], "sha256":digests, "plotted_means":means,
              "raw": len(data), "excluded": int((~keep).sum()), "included": len(analysis),
              "groups": n, "export": plot}
    checks.update(group=cfg["group"],value=cfg["value"],plan_sha256=plan_digest(cfg))
    if cfg["plot"] not in ("distribution","paired"):
        checks["x"]=cfg["x"]
    lines = [f"# {cfg['ylabel']} by {cfg['group']}", "",
             f"Source {audit['source']} ({len(data)} records). Complete on {fields}: {len(analysis)}.",
             "", "| Group | n | Mean | Sample SD | Median |", "|---|---:|---:|---:|---:|"]
    for label, s in stats["summaries"].items():
        sd = "NA" if s["sd"] is None else f"{s['sd']:.5g}"
        safe = label.replace("|",r"\|").replace("\n"," ")
        lines.append(f"| {safe} | {s['n']} | {s['mean']:.5g} | {sd} | {s['quartiles'][1]:.5g} |")
    if population_shift:
        lines+=["","### Selection due to additional plot fields","",
                "Descriptive check only. Inferential results use the included rows above."]
        for k,diff in population_shift.items():
            current="unavailable" if not diff["included_n"] else f"{diff['included_mean']:.5g}"
            lines.append(f"- {k} with outcome data n={diff['endpoint_n']}, mean {diff['endpoint_mean']:.5g}. "
                         f"With all plot fields n={diff['included_n']}, mean {current}.")
    lines += ["", "![Measurements](figure.png)", (out / "caption.txt").read_text(encoding="utf-8")]
    if plot.get("panels"):
        lines += ["","![Groups on shared axes](facets.png)"]
        for name in ("facets.png","facets.pdf","facets.svg"):
            digests[name]=hashlib.sha256((out/name).read_bytes()).hexdigest()
    if pair_population is not None:
        lines += ["", f"{p['raw_ids_with_condition']} IDs with a condition, "
                     f"{p['raw_missing_all_endpoints']} with no endpoint, "
                     f"{p['observed_ids']} with any included row, "
                     f"{p['complete_all_groups']} complete across all displayed groups. "
                     "Group summaries use available observations. Each contrast uses matched pairs only."]
    if stats.get("omnibus"):
        o = stats["omnibus"]
        if "H" in o:
            lines += ["",f"Kruskal-Wallis H({o['df']}) = {o['H']:.5g}, p = {o['p']:.5g}."]
        else:
            lines += ["",o.get("reason") or f"Welch ANOVA F({o['df1']}, {o['df2']:.5g}) = {o['F']:.5g}, p = {o['p']:.5g}."]
    if stats.get("comparisons"):
        lines += ["","## Rank effects" if stats.get("test")=="rank" else "## Mean differences", "",
                  f"Pointwise {stats['confidence']:.1%} intervals. Holm correction across {len(stats['comparisons'])} planned comparisons."]
    for r in stats.get("comparisons", []):
        a,b = r["first_minus_second"]
        label = f"- {a} − {b} ({r['method']}, n = {r['n'][0]}/{r['n'][1]})"
        if "reason" in r:
            lines.append(label + " unavailable, " + r["reason"] + ".")
            continue
        lo,hi = r["pointwise_ci"]
        if "effect" in r:
            lines.append(f"{label}, {r['effect']} = {r['estimate']:.5g}, percentile bootstrap CI [{lo:.5g}, {hi:.5g}], "
                         f"p = {r['p']:.5g}, Holm p = {r['p_holm']:.5g}.")
            if r["degenerate_interval"]:
                lines.append("  Degenerate resampling interval. Do not infer certainty from this sample.")
            continue
        lines.append(f"{label} = {r['mean_difference']:.5g} {stats.get('unit') or ''}, "
                     f"CI [{lo:.5g}, {hi:.5g}], p = {r['p']:.5g}, Holm p = {r['p_holm']:.5g}.")
        if "bonferroni_ci" in r:
            low,high=r["bonferroni_ci"]
            lines.append(f"  Bonferroni simultaneous {stats['confidence']:.1%} CI [{low:.5g}, {high:.5g}] "
                         f"across {stats['interval_family']['planned']} planned mean contrasts.")
        if "leave_one_out" in r:
            low,high=r["leave_one_out"]["range"]
            lines.append(f"  Descriptive range after omitting one {r['leave_one_out']['unit']} at a time "
                         f"[{low:.5g}, {high:.5g}]. All units remain in the estimate above.")
    if stats.get("practical_margin"):
        m=stats["practical_margin"]
        lines += ["",f"Prespecified margin ±{m['magnitude']} {m['unit']} ({m['source']}). {m['scope']}"]
        for comp in stats["comparisons"]:
            a,b=comp["first_minus_second"]
            lines.append(f"- {a} − {b} — "+comp["pointwise_vs_margin"].replace("_"," "))
    if "associations" in stats:
        lines+=["","## Associations","",stats["associations"]["scope"]+".",
                "These coefficients describe association. Differences between groups can influence the pooled coefficient."]
        for rel in stats["associations"]["rows"]:
            label=f"- {rel['predictor']} vs {rel['outcome']} ({rel['method']}, n = {rel['paired_rows']})"
            if "coefficient" not in rel:
                lines.append(label+" unavailable, "+rel["reason"]+".")
                continue
            line=label+f", coefficient = {rel['coefficient']:.5g}"
            if rel.get("fisher_pointwise_ci"):
                lo,hi=rel["fisher_pointwise_ci"]
                line+=f", pointwise {stats['confidence']:.1%} Fisher CI [{lo:.5g}, {hi:.5g}]"
            if "p_holm" in rel:
                line+=f", p = {rel['p']:.5g}, Holm p within predictors = {rel['p_holm']:.5g}"
            lines.append(line+".")
    lines += ["",f"Excluded {excluded} records. See missing-fields.csv for source record numbers and reasons.",
              f"Input SHA-256 {audit['sha256']}."]
    if "lookup" in audit:
        join=audit["lookup"]
        lines += ["",f"Joined {join['input']['source']} on {join['keys']}. "
                  f"Unmatched rows = {len(join['unmatched_rows'])}. Unused lookup keys = {join['unused_lookup_keys']}.",
                  f"Lookup SHA-256 {join['input']['sha256']}."]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    for name in ("import.json","report.md","figure.png","figure.pdf","figure.svg","caption.txt"):
        digests[name]=hashlib.sha256((out/name).read_bytes()).hexdigest()
    if plot.get("grayscale_preview"):
        digests["grayscale.png"]=hashlib.sha256((out/"grayscale.png").read_bytes()).hexdigest()
    if plot.get("marginal_bins"):
        digests["marginals.csv"]=hashlib.sha256((out/"marginals.csv").read_bytes()).hexdigest()
    write_json(out/"audit.json",checks)
    write_json(out/"verification.json",verify(out,cfg))
    print(checks)


def replay_pack(plan,results,dest):
    """Bundle only the code and verified plan. Inputs remain with the data owner."""
    cfg=json.loads(plan.read_text(encoding="utf-8-sig"))
    verify(results,cfg)
    inputs={}
    for name,item in [("primary",cfg)]+([("lookup",cfg["lookup"])] if "lookup" in cfg else []):
        source=Path(item["file"])
        if any(i["file"]==source.name for i in inputs.values()):
            raise ValueError("Use distinct source basenames before building replay code")
        inputs[name]=dict(file=source.name,sha256=hashlib.sha256(source.read_bytes()).hexdigest())
        item["file"]=source.name
    audit=json.loads((results/"audit.json").read_text(encoding="utf-8"))
    checks={k:v for k,v in audit["sha256"].items() if k.endswith(".csv") or k=="statistics.json"}
    if dest.exists():
        raise ValueError("Choose an unused replay folder")
    dest.mkdir(parents=True)
    modules=("numpy","scipy","pandas","matplotlib","Pillow")
    if any(Path(i["file"]).suffix.lower() in (".xlsx",".xlsm") for i in inputs.values()):
        modules+=("openpyxl",)
    packages=[m+"=="+importlib.metadata.version(m) for m in modules]
    (dest/"requirements.txt").write_text("\n".join(packages)+"\n",encoding="utf-8")
    hashes={}
    for filename in ("source.py","pipeline.py","plot.py","contrasts.py"):
        source=Path(__file__).parent/filename
        shutil.copyfile(source,dest/filename)
        hashes[filename]=hashlib.sha256(source.read_bytes()).hexdigest()
    write_json(dest/"replay.json",dict(inputs=inputs,analysis=cfg,plan_sha256=plan_digest(cfg),
                                      scripts=hashes,expected=checks,python=sys.version.split()[0]))
    print("Run python pipeline.py --replay INPUT_DIRECTORY NEW_OUTPUT from the code directory")


def replay(source,dest):
    root=Path(__file__).resolve().parent
    meta=json.loads((root/"replay.json").read_text(encoding="utf-8"))
    cfg=meta["analysis"]
    if dest.exists() or plan_digest(cfg)!=meta["plan_sha256"]:
        raise ValueError("Check replay plan or choose a fresh destination")
    for file,digest in meta["scripts"].items():
        if hashlib.sha256((root/file).read_bytes()).hexdigest()!=digest:
            raise ValueError(f"Script changed since original run: {file}")
    for name,item in meta["inputs"].items():
        path=source/item["file"]
        if Path(item["file"]).name!=item["file"] or hashlib.sha256(path.read_bytes()).hexdigest()!=item["sha256"]:
            raise ValueError(f"Input snapshot mismatch for {name}")
        (cfg if name=="primary" else cfg["lookup"])["file"]=str(path.resolve())
    run(cfg,dest)
    changes=[k for k,v in meta["expected"].items() if hashlib.sha256((dest/k).read_bytes()).hexdigest()!=v]
    write_json(dest/"replay-check.json",dict(compared=list(meta["expected"]),differences=changes))
    if changes:
        raise ValueError(f"Review differing numeric outputs and library versions: {changes}")
    print("Reproduced",len(meta["expected"]),"record, statistics and mark files")


if __name__ == "__main__":
    if sys.argv[1:2]==["--replay-pack"]:
        replay_pack(*map(Path,sys.argv[2:]))
        sys.exit(0)
    if sys.argv[1:2]==["--replay"]:
        replay(*map(Path,sys.argv[2:]))
        sys.exit(0)
    if len(sys.argv) in (3,4) and sys.argv[1]=="--verify":
        cfg=json.loads(Path(sys.argv[3]).read_text(encoding="utf-8-sig")) if len(sys.argv)==4 else None
        print(verify(Path(sys.argv[2]),cfg))
        sys.exit(0)
    plan, dest = map(Path, sys.argv[1:])
    run(json.loads(plan.read_text(encoding="utf-8-sig")), dest)
