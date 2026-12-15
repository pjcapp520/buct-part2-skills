"""Execute an auditable analysis from one table and reconcile visible group counts."""
import json
import sys
from pathlib import Path

from source import read_table, write_json
from contrasts import analyze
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
    selection.loc[~keep].to_csv(out / "missing-fields.csv", index=False)
    analysis = selection.loc[keep].copy()
    if analysis.empty:
        raise ValueError("No complete observations for selected fields")
    analysis.to_csv(out / "analysis.csv", index=False)
    stats = analyze(analysis, cfg)
    excluded = int((~keep).sum())
    stats["excluded_missing"] += excluded
    write_json(out / "statistics.json", stats)
    plot = render(analysis, cfg, out, prior_missing=excluded)
    n = {k: r["n"] for k, r in stats["summaries"].items()}
    if (n != plot["n"] or sum(n.values()) + excluded != len(data)
            or plot["omitted"] != excluded or stats["excluded_missing"] != excluded):
        raise ValueError("Reconcile analysis population, plotted sample and exclusions")
    checks = {"raw": len(data), "excluded": int((~keep).sum()), "included": len(analysis),
              "groups": n, "export": plot}
    write_json(out / "audit.json", checks)
    lines = [f"# {cfg['ylabel']} by {cfg['group']}", "",
             f"Source {audit['source']} ({len(data)} records). Complete on {fields}: {len(analysis)}.",
             "", "| Group | n | Mean | Sample SD | Median |", "|---|---:|---:|---:|---:|"]
    for label, s in stats["summaries"].items():
        sd = "NA" if s["sd"] is None else f"{s['sd']:.5g}"
        lines.append(f"| {label} | {s['n']} | {s['mean']:.5g} | {sd} | {s['quartiles'][1]:.5g} |")
    lines += ["", "![Measurements](figure.png)", (out / "caption.txt").read_text(encoding="utf-8")]
    for r in stats.get("comparisons", []):
        lines += ["", json.dumps(r, ensure_ascii=False, allow_nan=False)]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print(checks)


if __name__ == "__main__":
    plan, dest = map(Path, sys.argv[1:])
    run(json.loads(plan.read_text(encoding="utf-8-sig")), dest)
