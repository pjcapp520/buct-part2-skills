"""Explicit independent/paired contrasts with uncertainty and multiplicity control."""
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
from scipy import stats
from source import read_table, write_json


def describe(x):
    n = len(x)
    q = np.quantile(x, [.25, .5, .75])
    result = dict(n=n, mean=float(x.mean()), sd=float(x.std(ddof=1)) if n > 1 else None,
                  quartiles=q.tolist(), min=float(x.min()), max=float(x.max()))
    result["shapiro_p"] = float(stats.shapiro(x).pvalue) if 3 <= n <= 5000 and np.ptp(x) else None
    return result


def holm(rows):
    ordered = sorted((r for r in rows if r.get("p") is not None), key=lambda r: r["p"])
    previous = 0
    for index, row in enumerate(ordered):
        previous = max(previous, min(1., (len(rows) - index) * row["p"]))
        row["p_holm"] = previous


def compare(a, b, paired, level):
    result = {"n": [len(a), len(b)], "method": "paired t" if paired else "Welch t"}
    if min(len(a), len(b)) < 2:
        return {**result, "reason": "insufficient independent units"}
    if paired:
        difference = a - b
        result["paired_differences"] = describe(difference)
        estimate = difference.mean()
        se = difference.std(ddof=1) / math.sqrt(len(a))
        df = len(a) - 1
    else:
        estimate = a.mean() - b.mean()
        va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
        se = math.sqrt(va + vb)
        if se > 0:
            df = (va + vb)**2 / (va**2/(len(a)-1) + vb**2/(len(b)-1))
    result["mean_difference"] = float(estimate)
    if se == 0:
        return {**result, "reason": "zero estimated standard error"}
    t = estimate / se
    width = se * stats.t.ppf((1 + level) / 2, df)
    result.update(se=float(se), df=float(df), t=float(t),
                  p=float(2 * stats.t.sf(abs(t), df)),
                  pointwise_ci=[float(estimate-width), float(estimate+width)])
    return result


def analyze(df, spec):
    group, value = spec["group"], spec["value"]
    complete = df[group].notna() & df[group].astype(str).str.strip().ne("") & df[value].notna()
    obs = df.loc[complete].copy()
    obs[group] = obs[group].astype(str)
    levels = [str(x) for x in spec.get("order", obs[group].unique())]
    if not levels or len(set(levels)) != len(levels) or set(levels) != set(obs[group]):
        raise ValueError("Group order must cover each observed level exactly once")
    groups = {label: obs.loc[obs[group] == label, value].to_numpy(float) for label in levels}
    level = float(spec.get("confidence", .95))
    if not 0 < level < 1:
        raise ValueError("Invalid confidence")
    report = {"group": group, "endpoint": value, "unit": spec.get("unit"),
              "excluded_missing": int((~complete).sum()), "confidence": level,
              "summaries": {k: describe(x) for k, x in groups.items()}}
    design = spec.get("design", "describe")
    if design == "describe":
        return report
    if design not in ("paired", "independent") or len(groups) < 2:
        raise ValueError("Check design and number of groups")
    if design == "paired":
        key = spec["pair_id"]
        if obs[key].isna().any() or obs[key].astype(str).str.strip().eq("").any():
            raise ValueError("Missing pair identifier")
        wide = obs.pivot(index=key, columns=group, values=value)
    elif min(map(len, groups.values())) >= 2:
        test = stats.levene(*groups.values(), center="median")
        report["brown_forsythe_p"] = float(test.pvalue) if np.isfinite(test.pvalue) else None
    comparisons = []
    pairs = spec.get("contrasts", list(itertools.combinations(levels, 2)))
    for left, right in pairs:
        left, right = str(left), str(right)
        if left == right:
            raise ValueError("A contrast requires distinct groups")
        if design == "paired":
            pairs_df = wide[[left, right]].dropna()
            a, b = pairs_df.to_numpy(float).T
        else:
            a, b = groups[left], groups[right]
        item = compare(a, b, design == "paired", level)
        if design == "paired":
            item["incomplete_observed_pairs"] = len(wide) - len(a)
        comparisons.append({"first_minus_second": [left, right], **item})
    holm(comparisons)
    report["comparisons"] = comparisons
    return report


if __name__ == "__main__":
    config, dest = map(Path, sys.argv[1:])
    cfg = json.loads(config.read_text(encoding="utf-8-sig"))
    frame, provenance = read_table(cfg)
    results = analyze(frame, cfg)
    write_json(dest, {**results, "audit": provenance, "scipy": scipy.__version__, "numpy": np.__version__})
    print("groups", len(results["summaries"]), "contrasts", len(results.get("comparisons", [])))
