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
from scipy.special import gammaln
from source import read_table, write_json, pairing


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


def welch_omnibus(groups):
    """Welch's heteroscedastic F statistic, with Satterthwaite denominator df."""
    xs = list(groups.values())
    k = len(xs)
    if min(map(len,xs)) < 2 or any(np.ptp(x) == 0 for x in xs):
        return {"reason":"Welch ANOVA requires two or more observations and positive variance per group"}
    n = np.array([len(x) for x in xs])
    means = np.array([x.mean() for x in xs])
    weights = n / np.array([x.var(ddof=1) for x in xs])
    mean = np.average(means,weights=weights)
    correction = np.sum((1-weights/weights.sum())**2 / (n-1)) / (k*k-1)
    numerator = np.sum(weights * (means-mean)**2) / (k-1)
    f = numerator / (1 + 2*(k-2)*correction)
    denom_df = 1/(3*correction)
    return {"method":"Welch ANOVA","F":float(f),"df1":k-1,"df2":float(denom_df),
            "p":float(stats.f.sf(f,k-1,denom_df))}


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
    if paired:
        sd_delta = difference.std(ddof=1)
        result["cohen_dz"] = float(estimate/sd_delta) if sd_delta else None
    else:
        residual_df = len(a)+len(b)-2
        pooled_sd = math.sqrt(((len(a)-1)*a.var(ddof=1)+(len(b)-1)*b.var(ddof=1))/residual_df)
        correction = math.exp(gammaln(residual_df/2)-gammaln((residual_df-1)/2)-.5*math.log(residual_df/2))
        result["hedges_g_pooled"] = float(correction*estimate/pooled_sd) if pooled_sd else None
    if se == 0:
        return {**result, "reason": "zero estimated standard error"}
    t = estimate / se
    width = se * stats.t.ppf((1 + level) / 2, df)
    result.update(se=float(se), df=float(df), t=float(t),
                  p=float(2 * stats.t.sf(abs(t), df)),
                  pointwise_ci=[float(estimate-width), float(estimate+width)])
    return result


def rank_comparison(a,b,paired,level,seed,reps):
    result = {"n":[len(a),len(b)],"method":"Wilcoxon signed-rank" if paired else "Mann-Whitney U",
              "effect":"matched rank biserial" if paired else "Cliff delta"}
    if min(len(a),len(b))<2:
        return {**result,"reason":"insufficient independent units"}
    if paired:
        d = a-b
        result["zero_differences"] = int((d==0).sum())
        d = d[d!=0]
        if len(d)<2:
            return {**result,"reason":"fewer than two nonzero differences"}
        result["zero_method"] = "wilcox, conditional on nonzero differences"
        tst = stats.wilcoxon(d,alternative="two-sided",method="auto")
        def effect(x):
            ranks = stats.rankdata(np.abs(x),axis=-1)
            return (ranks*np.sign(x)).sum(axis=-1)/ranks.sum(axis=-1)
        estimate = effect(d)
    else:
        if np.ptp(np.r_[a,b]) == 0:
            return {**result,"reason":"all observations tied"}
        tst = stats.mannwhitneyu(a,b,alternative="two-sided",method="auto")
        def effect(x):
            r = stats.rankdata(x,axis=-1)[...,:len(a)].sum(axis=-1)
            return 2*(r-len(a)*(len(a)+1)/2)/(len(a)*len(b))-1
        estimate = effect(np.r_[a,b])
    if not 500<=reps<=20000:
        raise ValueError("Set bootstrap_reps between 500 and 20000")
    rng = np.random.default_rng(seed)
    samples = []
    batch = max(1,min(128,200000//(len(a)+len(b))))
    for start in range(0,reps,batch):
        n = min(batch,reps-start)
        if paired:
            x = rng.choice(d,size=(n,len(d)))
        else:
            x = np.column_stack((rng.choice(a,size=(n,len(a))),rng.choice(b,size=(n,len(b)))))
        samples.extend(effect(x))
    low,high = np.quantile(samples,[(1-level)/2,(1+level)/2])
    return {**result,"estimate":float(estimate),"statistic":float(tst.statistic),"p":float(tst.pvalue),
            "pointwise_ci":[float(low),float(high)],"degenerate_interval":bool(low==high),
            "ci_method":"percentile bootstrap","seed":seed,"reps":reps}


def influence(a,b,paired,rows):
    """Descriptive leave-one-unit-out range for the original signed mean contrast."""
    if paired:
        d=a-b
        shifts=(d.mean()-d)/(len(d)-1)
        base=d.mean()
    else:
        shifts=np.r_[(a.mean()-a)/(len(a)-1),(b-b.mean())/(len(b)-1)]
        base=a.mean()-b.mean()
    estimates=base+shifts
    i=int(np.argmax(np.abs(shifts)))
    return {"units":len(rows),"unit":"pair" if paired else "row",
            "range":[float(estimates.min()),float(estimates.max())],
            "largest_abs_shift":float(abs(shifts[i])),"omitted_indices":rows[i],
            "estimate_without_unit":float(estimates[i]),
            "both_signs":bool(estimates.min()<0<estimates.max())}


def associations(df,spec):
    """Reconcile complete pairs per predictor with a centered-sum calculation."""
    requested=spec["associations"]
    outcome=spec["value"]
    if (not isinstance(requested,list) or not requested or outcome in requested
            or len(set(requested))!=len(requested)):
        raise ValueError("List distinct numeric predictors other than the outcome")
    if spec.get("design")=="paired":
        raise ValueError("Use independent units for correlations or first derive a per-unit endpoint")
    order=spec.get("association_method","pearson")
    if order not in ("pearson","spearman"):
        raise ValueError("Choose pearson or spearman")
    rows=[]
    for key in requested:
        if not pd.api.types.is_numeric_dtype(df[key]):
            raise ValueError(f"Declare {key} numeric first")
        pair=df[[key,outcome]].dropna()
        x,y=pair.to_numpy(float).T
        n=len(pair)
        row={"predictor":key,"outcome":outcome,"method":order,"paired_rows":n,
             "source_indices":[str(j) for j in pair.index],"excluded":len(df)-n}
        rows.append(row)
        if n<3 or np.ptp(x)==0 or np.ptp(y)==0:
            row["reason"]="fewer than three pairs or constant variable"
            continue
        a,b=(stats.rankdata(x),stats.rankdata(y)) if order=="spearman" else (x,y)
        a,b=a-a.mean(),b-b.mean()
        r=float(np.dot(a,b)/math.sqrt(float(a@a)*float(b@b)))
        calc=stats.spearmanr(x,y) if order=="spearman" else stats.pearsonr(x,y)
        if not math.isclose(r,float(calc.statistic),abs_tol=1e-10):
            raise ValueError("Recheck precision of centered and library correlations")
        row["coefficient"]=float(calc.statistic)
        if spec.get("design")=="independent":
            if order=="pearson":
                row["p"]=float(calc.pvalue)
                if n>3:
                    ci=calc.confidence_interval(confidence_level=spec.get("confidence",.95))
                    row["fisher_pointwise_ci"]=[float(ci.low),float(ci.high)]
            elif n>500:
                row["p"]=float(calc.pvalue)
                row["p_method"]="asymptotic two-sided"
            else:
                row["p_note"]="Descriptive rank correlation only. Small-sample inference needs a prespecified valid method."
    holm(rows)
    return {"scope":"Pooled available cases per predictor, distinct from group contrasts",
            "planned":len(rows),"rows":rows}


def analyze(df, spec):
    group, value = spec["group"], spec["value"]
    complete = df[group].notna() & df[group].astype(str).str.strip().ne("") & df[value].notna()
    available=complete.copy()
    extra=spec.get("complete_on",[])
    if (not isinstance(extra,list) or any(not isinstance(c,str) or c not in df or c in (group,value) for c in extra)
            or len(extra)!=len(set(extra)) or (extra and spec.get("design")=="paired")):
        raise ValueError("Specify distinct additional complete_on columns for independent or descriptive analysis")
    for c in extra:
        complete &= df[c].notna() & df[c].astype(str).str.strip().ne("")
    obs = df.loc[complete].copy()
    if not pd.api.types.is_numeric_dtype(df[value]):
        raise ValueError("List the endpoint in numeric and verify its unit")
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
    report["population"]={"input_rows":len(df),"used_rows":len(obs),
                          "excluded_indices":[str(i) for i in df.index[~complete]],
                          "missing_endpoint_by_group":{str(k):int(v) for k,v in
                             df[value].isna().groupby(df[group],dropna=False).sum().items()}}
    design = spec.get("design", "describe")
    if extra:
        sensitivity={}
        for key,part in df.loc[available].groupby(group,sort=False):
            subset=part.loc[complete.loc[part.index],value]
            sensitivity[str(key)]=dict(endpoint_n=len(part),included_n=len(subset),
                endpoint_mean=float(part[value].mean()),included_mean=float(subset.mean()) if len(subset) else None)
        report["population"].update(complete_on=extra,additional_exclusions=[
            str(i) for i in df.index[available & ~complete]],endpoint_sensitivity=sensitivity)
    if design=="independent" and spec.get("unit_id"):
        units=obs[spec["unit_id"]].astype("string").str.strip()
        if units.isna().any() or units.eq("").any() or units.duplicated().any():
            raise ValueError("An independent unit is missing or repeated. Inspect clustering or pairing.")
        report["unit_id"]=spec["unit_id"]
    if "associations" in spec:
        report["associations"]=associations(obs,spec)
    if design == "describe":
        return report
    if design not in ("paired", "independent") or len(groups) < 2:
        raise ValueError("Check design and number of groups")
    if design == "paired":
        key = spec["pair_id"]
        full,indices=pairing(df,spec)
        wide=full[levels].dropna(how="all")
        report["pairing"] = {"observed_ids":len(wide),"complete_all_groups":len(wide.dropna()),
                             "missing_all_endpoints":len(full)-len(wide)}
    elif min(map(len, groups.values())) >= 2:
        test = stats.levene(*groups.values(), center="median")
        report["brown_forsythe_p"] = float(test.pvalue) if np.isfinite(test.pvalue) else None
    method = spec.get("test","mean")
    if method not in ("mean","rank"):
        raise ValueError("Set test to mean or rank for the prespecified estimand")
    report["test"] = method
    if design == "independent" and len(groups) >= 3:
        if method=="mean":
            report["omnibus"] = welch_omnibus(groups)
        elif obs[value].nunique()>1:
            h,p = stats.kruskal(*groups.values())
            report["omnibus"] = {"method":"Kruskal-Wallis","H":float(h),"df":len(groups)-1,"p":float(p)}
        else:
            report["omnibus"] = {"reason":"all observations tied"}
    comparisons = []
    if "contrasts" not in spec and len(levels) > 30:
        raise ValueError("Provide a prespecified contrast family for high-cardinality labels")
    pairs = spec["contrasts"] if "contrasts" in spec else itertools.combinations(levels, 2)
    seen = set()
    for left, right in pairs:
        left, right = str(left), str(right)
        pair_key = frozenset((left,right))
        if len(pair_key) != 2 or not pair_key.issubset(groups) or pair_key in seen:
            raise ValueError("Each contrast must use distinct observed groups and occur only once")
        seen.add(pair_key)
        if design == "paired":
            pairs_df = wide[[left, right]].dropna()
            a, b = pairs_df.to_numpy(float).T
        else:
            a, b = groups[left], groups[right]
        if method=="rank":
            item = rank_comparison(a,b,design=="paired",level,int(spec.get("seed",213))+len(comparisons),
                                   int(spec.get("bootstrap_reps",2000)))
        else:
            item = compare(a, b, design == "paired", level)
        if design == "paired":
            item["incomplete_observed_pairs"] = len(wide) - len(a)
            item["paired_means"] = [float(a.mean()),float(b.mean())] if len(a) else None
            item["complete_row_indices"]=[[indices[k,left],indices[k,right]] for k in pairs_df.index]
            item["difference_sum"] = float(math.fsum(a-b))
            if len(a) and method=="mean" and "mean_difference" in item:
                if not math.isclose(item["difference_sum"]/len(a),item["mean_difference"],abs_tol=1e-12,rel_tol=1e-10):
                    raise ValueError("Recheck paired differences and numeric precision")
        if method=="mean" and min(len(a),len(b))>=2:
            rows=(item["complete_row_indices"] if design=="paired" else
                  [[str(i)] for k in (left,right) for i in obs.index[obs[group]==k]])
            item["leave_one_out"]=influence(a,b,design=="paired",rows)
        comparisons.append({"first_minus_second": [left, right], **item})
    holm(comparisons)
    if method=="mean" and comparisons:
        m=len(comparisons)
        report["interval_family"]={"planned":m,"confidence":level,
            "method":"Bonferroni simultaneous t intervals. Holm adjustment applies to p-values separately."}
        for comp in comparisons:
            if "pointwise_ci" not in comp:
                continue
            critical=float(stats.t.isf((1-level)/(2*m),comp["df"]))
            half=critical*comp["se"]
            center=comp["mean_difference"]
            if not math.isfinite(half):
                raise ValueError("Check the planned family size and interval confidence")
            comp["bonferroni_ci"]=[center-half,center+half]
            comp["direction_at_family_confidence"]=("positive" if center-half>0 else
                                                    "negative" if center+half<0 else "undetermined")
    if "practical_margin" in spec:
        margin=spec["practical_margin"]
        if (method!="mean" or not spec.get("unit") or type(margin) not in (float,int)
                or not math.isfinite(margin) or margin<=0 or not isinstance(spec.get("margin_source"),str)
                or not spec["margin_source"].strip()):
            raise ValueError("A positive prespecified margin needs mean differences, units and a margin_source")
        report["practical_margin"]={"magnitude":margin,"unit":spec["unit"],"source":spec["margin_source"],
            "scope":"Compare pointwise confidence bounds with a prespecified threshold. No equivalence test."}
        for row in comparisons:
            label="unavailable"
            if row.get("pointwise_ci"):
                lo,hi=row["pointwise_ci"]
                if lo>margin:
                    label="entirely_above_positive_margin"
                elif hi< -margin:
                    label="entirely_below_negative_margin"
                elif lo> -margin and hi<margin:
                    label="entirely_between_margins"
                else:
                    label="touches_or_crosses_margin"
            row["pointwise_vs_margin"]=label
    report["comparisons"] = comparisons
    return report


def export_contrasts(report,path):
    import csv
    names=["first","second","method","n1","n2","effect","estimate","unit","ci_level",
           "lo","hi","statistic","df","p","p_holm","direction","pointwise_interval","reason",
           "margin","pointwise_vs_margin","standardized_effect","standardized_estimate",
           "bonferroni_lo","bonferroni_hi","family_direction"]
    with path.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=names)
        writer.writeheader()
        for row in report.get("comparisons",[]):
            first,second=row["first_minus_second"]
            lo,hi=row.get("pointwise_ci",(None,None))
            est=row.get("estimate",row.get("mean_difference"))
            direction="" if est is None else ("positive" if est>0 else "negative" if est<0 else "zero")
            meaning="unavailable" if lo is None else ("above_zero" if lo>0 else "below_zero" if hi<0 else "includes_zero")
            writer.writerow(dict(first=first,second=second,method=row["method"],n1=row["n"][0],n2=row["n"][1],
                effect=row.get("effect","mean difference"),estimate=est,unit="1" if "effect" in row else report["unit"],
                ci_level=report["confidence"],lo=lo,hi=hi,statistic=row.get("statistic",row.get("t")),df=row.get("df"),
                p=row.get("p"),p_holm=row.get("p_holm"),direction=direction,pointwise_interval=meaning,reason=row.get("reason"),
                margin=report.get("practical_margin",{}).get("magnitude"),pointwise_vs_margin=row.get("pointwise_vs_margin"),
                standardized_effect=next((k for k in ("cohen_dz","hedges_g_pooled") if k in row),None),
                standardized_estimate=row.get("cohen_dz",row.get("hedges_g_pooled")),
                bonferroni_lo=row.get("bonferroni_ci",[None,None])[0],
                bonferroni_hi=row.get("bonferroni_ci",[None,None])[1],
                family_direction=row.get("direction_at_family_confidence")))


if __name__ == "__main__":
    config, dest = map(Path, sys.argv[1:])
    cfg = json.loads(config.read_text(encoding="utf-8-sig"))
    frame, provenance = read_table(cfg)
    results = analyze(frame, cfg)
    dest.parent.mkdir(parents=True,exist_ok=True)
    write_json(dest, {**results, "audit": provenance, "scipy": scipy.__version__, "numpy": np.__version__})
    if results.get("comparisons"):
        export_contrasts(results,dest.with_suffix(".contrasts.csv"))
    print("groups", len(results["summaries"]), "contrasts", len(results.get("comparisons", [])))
