"""Execute an auditable analysis from one table and reconcile visible group counts."""
import json
import math
import csv
import hashlib
import sys
from pathlib import Path

from source import read_table, write_json
from contrasts import analyze, export_contrasts
from plot import render


def run(cfg, out):
    out.mkdir(parents=True, exist_ok=True)
    data, audit = read_table(cfg)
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
    if cfg["plot"] != "distribution":
        fields.append(cfg["x"])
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
    write_json(out / "statistics.json", stats)
    export_contrasts(stats,out/"contrasts.csv")
    plot = render(data, cfg, out)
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
    write_json(out / "audit.json", checks)
    lines = [f"# {cfg['ylabel']} by {cfg['group']}", "",
             f"Source {audit['source']} ({len(data)} records). Complete on {fields}: {len(analysis)}.",
             "", "| Group | n | Mean | Sample SD | Median |", "|---|---:|---:|---:|---:|"]
    for label, s in stats["summaries"].items():
        sd = "NA" if s["sd"] is None else f"{s['sd']:.5g}"
        safe = label.replace("|",r"\|").replace("\n"," ")
        lines.append(f"| {safe} | {s['n']} | {s['mean']:.5g} | {sd} | {s['quartiles'][1]:.5g} |")
    lines += ["", "![Measurements](figure.png)", (out / "caption.txt").read_text(encoding="utf-8")]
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
    lines += ["",f"Excluded {excluded} records. See missing-fields.csv for source record numbers and reasons.",
              f"Input SHA-256 {audit['sha256']}."]
    if "lookup" in audit:
        join=audit["lookup"]
        lines += ["",f"Joined {join['input']['source']} on {join['keys']}. "
                  f"Unmatched rows = {len(join['unmatched_rows'])}. Unused lookup keys = {join['unused_lookup_keys']}.",
                  f"Lookup SHA-256 {join['input']['sha256']}."]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print(checks)


if __name__ == "__main__":
    plan, dest = map(Path, sys.argv[1:])
    run(json.loads(plan.read_text(encoding="utf-8-sig")), dest)
