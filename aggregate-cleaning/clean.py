"""Conservative rule-driven normalization of long or wide transcribed tables."""
import csv
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation, localcontext
from statistics import quantiles
from pathlib import Path


def text(raw):
    return unicodedata.normalize("NFKC", raw).strip().replace("−", "-")


def numeric_text(raw):
    """Fold full-width ASCII only. In particular, 10³ must never be read as 103."""
    return "".join(chr(ord(ch)-0xfee0) if "！"<=ch<="～" else ch
                   for ch in raw.strip()).replace("−","-")


def scientific(value, rule):
    """Only explicit mantissa × 10^exponent notation. Never fold free superscripts."""
    if not rule.get("scientific_product"):
        return value
    m=re.fullmatch(r"([+-]?[0-9.,' \u202f\u00a0]+?)\s*[×x·]\s*10\s*(?:\^\s*([+-]?[0-9]+)|([⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))",value)
    if not m:
        return value
    exp=m[2] or m[3].translate(str.maketrans("⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹","+-0123456789"))
    return m[1].strip()+"e"+exp


def split_measurement(raw, declared, rule):
    value=numeric_text(raw)
    if value in rule.get("missing",{"":"missing"}) or not rule.get("embedded_unit"):
        return value,declared,"",None
    units={text(rule["target"]),*rule.get("units",{})}
    for suffix in sorted(units-{""},key=len,reverse=True):
        # Count actual characters, including micro symbols, without converting exponents.
        if len(value)<=len(suffix) or text(value[-len(suffix):])!=suffix:
            continue
        part=value[:-len(suffix)].strip()
        probe=scientific(re.sub(r"^(?:<=|>=|[<>≤≥])\s*","",part),rule)
        if not re.fullmatch(r"[+-]?[0-9.,' \u202f\u00a0]+(?:[eE][+-]?[0-9]+)?",probe):
            continue
        if declared and declared!=suffix:
            return part,declared,suffix,"unit_conflict"
        return part,suffix,suffix,None
    return value,declared,"",None


def measure(raw, unit, rule):
    value = numeric_text(raw)
    statuses = rule.get("missing", {"": "missing"})
    if value in statuses:
        return "", statuses[value]
    if value.startswith(("<", ">", "≤", "≥")):
        return "", "censored"
    value=scientific(value,rule)
    if "thousands" in rule:
        sep=rule["thousands"]
        dec=rule.get("decimal",".")
        if sep not in (",","."," ","\u202f","\u00a0","'") or dec not in (",",".") or sep==dec:
            raise ValueError("Check dictionary decimal point and thousands separator")
        if sep in value:
            expr=r"[+-]?[0-9]{1,3}(?:"+re.escape(sep)+r"[0-9]{3})+(?:"+re.escape(dec)+r"[0-9]+)?(?:[eE][+-]?[0-9]+)?"
            if not re.fullmatch(expr,value):
                return "","grouping_review"
            value=value.replace(sep,"")
    if rule.get("decimal") == ",":
        if "." in value:
            return "", "decimal_review"
        value = value.replace(",", ".")
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", value):
        return "", "unparsed"
    try:
        number = Decimal(value)
        conversions = rule.get("units", {})
        if unit == text(rule["target"]):
            factor, offset = 1, 0
        elif unit in conversions:
            factor, offset = conversions[unit]
        else:
            return "", "unknown_unit"
        factor = Decimal(str(factor))
        offset = Decimal(str(offset))
        if factor == 0 or not factor.is_finite() or not offset.is_finite():
            raise ValueError("Conversion must be finite and reversible")
        with localcontext() as ctx:
            ctx.prec = max(40, len(number.as_tuple().digits) + len(factor.as_tuple().digits)
                           + len(offset.as_tuple().digits) + abs(number.adjusted() + factor.adjusted() - offset.adjusted()) + 4)
            if ctx.prec > 10000:
                return "", "exponent_review"
            number = number * factor + offset
        if not number.is_finite():
            return "", "nonfinite"
        for key, outside in (("min", Decimal.__lt__), ("max", Decimal.__gt__)):
            if key in rule and outside(number, Decimal(str(rule[key]))):
                return "", "range_review"
        return str(number), "converted" if unit != text(rule["target"]) else "valid"
    except InvalidOperation:
        return "", "unparsed"


def adjudicate(cfg,report,rows,out):
    """Apply only explicit, source-bound housekeeping decisions. Keep the audit tables intact."""
    rule=cfg["resolution"]
    if not isinstance(rule,dict) or rule.get("source_sha256")!=report["source_sha256"]:
        raise ValueError("Resolution needs the exact reviewed source_sha256 from qc.json")
    if set(rule)-{"source_sha256","repeat_basis","decisions","correct"}:
        raise ValueError("Check resolution options")
    def basis(item):
        if not isinstance(item,str) or not item.strip():
            raise ValueError("Document the decision basis")
        return item.strip()
    by_set={tuple(g["records"]):g for g in report["duplicate_details"]}
    dropped,chosen,corrections={},set(),{}
    for item in rule.get("decisions",[]):
        ids=tuple(sorted(item["records"]))
        if (not all(type(i)==int for i in ids) or ids not in by_set or ids in chosen
                or type(item["keep"])!=int or item["keep"] not in ids):
            raise ValueError("Choose one original record for an entire duplicate group, exactly once")
        if "different_metrics" in by_set[ids]["numeric_agreement"].values():
            raise ValueError("Distinct measures require a more specific key")
        chosen.add(ids)
        for i in ids:
            if i!=item["keep"]:
                dropped[i]=(item["keep"],basis(item["basis"]))
    if "repeat_basis" in rule:
        reason=basis(rule["repeat_basis"])
        for ids,entry in by_set.items():
            if entry["type"]=="exact_repeat" and ids not in chosen:
                chosen.add(ids)
                for i in ids[1:]:
                    dropped[i]=(ids[0],reason)
    for fix in rule.get("correct",[]):
        i,col=fix["record"],fix["field"]
        if (type(i)!=int or i in dropped or not 1<=i<=len(rows) or col not in cfg["fields"]
                or (i,col) in corrections or rows[i-1][col]!=fix["before"]):
            raise ValueError("Check correction record, original literal, retained row and field")
        row=rows[i-1]
        spec=cfg["fields"][col]
        if "metrics" in spec:
            code=row.get(col+"__metric",text(row[spec["metric_column"]]))
            if code not in spec["metrics"]:
                raise ValueError("Unknown metric. First supply an approved conversion rule.")
            spec=spec["metrics"][code]
        val,flag=measure(str(fix["value"]),text(fix["unit"]),spec)
        if flag not in ("converted","valid") or not val or row[col+"__qc"]=="censored":
            raise ValueError("Correction must be a verified numeric observation in a compatible unit. Review censored data separately.")
        corrections[i,col]=(val,basis(fix["basis"]))
    resolved=[dict(r) for i,r in enumerate(rows,1) if i not in dropped]
    ledger=[]
    for i,(keep,why) in sorted(dropped.items()):
        ledger.append({"record":i,"action":"excluded_duplicate","retained":keep,
                       "field":"","raw":"","target_value":"","basis":why})
    for row in resolved:
        n=int(row["_source_record"])
        for col in cfg["fields"]:
            if (n,col) in corrections:
                value,why=corrections[n,col]
                row[col+"__value"]=value
                row[col+"__qc"]="source_correction"
                ledger.append({"record":n,"action":"corrected","retained":n,"field":col,
                               "raw":row[col],"target_value":value,"basis":why})
    for name,records,headers in (("resolved.csv",resolved,list(rows[0])),
            ("decisions.csv",ledger,["record","action","retained","field","raw","target_value","basis"])):
        with (out/name).open("w",encoding="utf-8",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=headers)
            writer.writeheader()
            writer.writerows(records)
        with (out/name).open(encoding="utf-8",newline="") as stream:
            if list(csv.DictReader(stream))!=[{k:str(v) for k,v in r.items()} for r in records]:
                raise ValueError("Resolution round-trip mismatch")
        report["table_sha256"][name]=hashlib.sha256((out/name).read_bytes()).hexdigest()
    report["resolution"]={"retained":len(resolved),"excluded":len(dropped),"corrected_cells":len(corrections),
        "uncertain_groups":[list(ids) for ids in by_set if ids not in chosen],
        "basis":"resolved.csv is a separate view. Original QC and summaries are pre-resolution."}


def dictionary_code(raw,spec,kind,record,col,changes):
    mapping=spec.get(kind+"_aliases",{})
    if raw not in mapping:
        return text(raw)
    entry=mapping[raw]
    value=entry.get("to")
    if not raw.strip() or not isinstance(value,str) or not value.strip() or not entry.get("basis","").strip():
        raise ValueError("Use literal nonempty codes and record the dictionary entry behind each alias")
    if kind=="metric" and text(value) not in spec.get("metrics",{}):
        raise ValueError("Metric alias must point to an approved metric")
    if kind=="unit" and text(value) not in {text(spec["target"]),*spec.get("units",{})}:
        raise ValueError("Unit alias must point to a known conversion")
    changes.append(dict(record=record,field=col,kind=kind,raw=raw,canonical=text(value),basis=entry["basis"]))
    return text(value)


def project(rows,columns,path):
    if (not isinstance(columns,dict) or not columns or not set(columns.values())<=set(rows[0])
            or not all(name.strip() for name in columns)):
        raise ValueError("Map each requested output header to a saved column, without guessed values")
    selected=[{k:r[v] for k,v in columns.items()} for r in rows]
    with path.open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,list(columns))
        writer.writeheader()
        writer.writerows(selected)
    with path.open(encoding="utf-8",newline="") as stream:
        if list(csv.DictReader(stream))!=selected:
            raise ValueError("Recheck projected output rows")


def run(source, rules, out):
    cfg = json.loads(rules.read_text(encoding="utf-8-sig"))
    if not cfg.get("fields"):
        raise ValueError("Select fields explicitly")
    if any((out/n).resolve() in (source.resolve(),rules.resolve())
           for n in ["cells.csv","qc.json","quality.csv","exceptions.csv","cleaned.csv","by_group.csv","resolved.csv","decisions.csv","code-changes.csv","delivery.csv"]):
        raise ValueError("Use an output directory separate from the inputs")
    for spec in cfg["fields"].values():
        ruleset = spec["metrics"].values() if "metrics" in spec else [spec]
        if "metrics" in spec:
            original = spec["metrics"]
            spec["metrics"] = {text(k):v for k,v in original.items()}
            if len(original) != len(spec["metrics"]):
                raise ValueError("Ambiguous metric names after normalization")
        for rule in ruleset:
            for section in ("units", "missing"):
                if section in rule:
                    mapping = rule[section]
                    normalize = numeric_text if section=="missing" else text
                    rule[section] = {normalize(k):v for k,v in mapping.items()}
                    if len(mapping) != len(rule[section]):
                        raise ValueError(f"Ambiguous {section} after normalization")
    with source.open(encoding=cfg.get("encoding", "utf-8-sig"), newline="") as stream:
        reader = csv.DictReader(stream, delimiter=cfg.get("delimiter", ","))
        headers = reader.fieldnames or []
        if not headers or len(headers) != len(set(headers)) or not all(k.strip() for k in headers):
            raise ValueError("Check delimiter or repeated header")
        rows = list(reader)
    keys = cfg["keys"]
    if not isinstance(keys,list) or not keys or len(set(keys))!=len(keys) or not rows or not all(k in headers for k in keys):
        raise ValueError("Need an explicit business key and a nonempty table")
    markers=cfg.get("missing_keys",{})
    if not isinstance(markers,dict) or set(markers)-set(keys) or any(
            not isinstance(v,list) or not all(isinstance(s,str) for s in v) for v in markers.values()):
        raise ValueError("missing_keys maps business key fields to lists of literal missing codes")
    def key_token(s):
        # Compatibility folding would merge distinct identifiers such as H₂ and H2.
        s=unicodedata.normalize("NFC",s.strip())
        return s.casefold() if cfg.get("casefold_keys") else s
    missing={k:{""}|{key_token(s) for s in markers.get(k,[])} for k in keys}
    missing_fields={}
    compatibility=defaultdict(lambda:defaultdict(list))
    groups = defaultdict(list)
    observed = []
    added = [f"{col}__{tag}" for col in cfg["fields"] for tag in ("value","unit","qc")]
    added.extend(col+"__metric" for col,spec in cfg["fields"].items() if "metric_column" in spec)
    added += ["_source_record","_duplicate_group"]
    if set(added).intersection(headers):
        raise ValueError("Generated field name collides with source")
    cleaned = []
    code_changes=[]
    for i, row in enumerate(rows, 1):
        if None in row or None in row.values():
            raise ValueError(f"Malformed record {i}")
        key = [s if (s:=key_token(row[k])) not in missing[k] else "" for k in keys]
        if all(key):
            groups[tuple(key)].append(i)
            compatibility[tuple(text(v) for v in key)][tuple(key)].append(i)
        else:
            missing_fields[i]=[k for k,s in zip(keys,key) if not s]
        retained = {**row, "_source_record":i, "_duplicate_group":""}
        for col, spec in cfg["fields"].items():
            metric = dictionary_code(row[spec["metric_column"]],spec,"metric",i,col,code_changes) if "metric_column" in spec else col
            rule = spec.get("metrics", {}).get(metric) if "metrics" in spec else spec
            if "metric_column" in spec:
                retained[col+"__metric"]=metric
            raw_unit = row[spec["unit_column"]] if "unit_column" in spec else spec.get("source_unit", "")
            unit = text(raw_unit)
            val,flag,embedded,part="","unknown_metric","",row[col]
            if rule:
                unit=dictionary_code(raw_unit,rule,"unit",i,col,code_changes)
                part,unit,embedded,error=split_measurement(row[col],unit,rule)
                val,flag=("",error) if error else measure(part,unit,rule)
            retained[col+"__value"] = val
            retained[col+"__unit"] = rule["target"] if rule else ""
            retained[col+"__qc"] = flag
            qualifier,limit="",""
            if flag=="censored" and re.match(r"(?:<=|>=|[<>≤≥])",part):
                qualifier=re.match(r"(?:<=|>=|[<>≤≥])",part)[0]
                threshold=part[len(qualifier):].strip()
                if threshold:
                    bound,quality=measure(threshold,unit,rule)
                    if quality in ("converted","valid"):
                        if unit in rule.get("units",{}) and Decimal(str(rule["units"][unit][0]))<0:
                            qualifier=qualifier.translate(str.maketrans("<>≤≥","><≥≤"))
                        limit=bound
            observed.append(dict(record=i, key=key, column=col, metric=metric, raw=row[col],
                                 raw_unit=raw_unit, unit=unit, normalized=val, target=rule["target"] if rule else "",
                                 status=flag, key_complete=all(key),qualifier=qualifier,
                                 normalized_limit=limit,embedded_unit=embedded,iqr_review=False))
        cleaned.append(retained)
    duplicates = [v for v in groups.values() if len(v) > 1]
    collisions=[{"review_only":[{"key":list(key),"records":ids} for key,ids in forms.items()]}
                for forms in compatibility.values() if len(forms)>1]
    flagged={n for g in collisions for form in g["review_only"] for n in form["records"]}
    conflict_log = []
    for group_id, ids in enumerate(duplicates, 1):
        variants = [rows[i-1] for i in ids]
        differences = [col for col in headers if len({r[col] for r in variants}) > 1]
        agreement={}
        for col in cfg["fields"]:
            vals=[cleaned[i-1][col+"__value"] for i in ids]
            units={cleaned[i-1][col+"__unit"] for i in ids}
            key_field=cfg["fields"][col].get("metric_column")
            if key_field and len({cleaned[i-1][col+"__metric"] for i in ids})>1:
                agreement[col]="different_metrics"
            elif len(units)!=1 or "" in vals:
                agreement[col]="unresolved"
            else:
                agreement[col]="equivalent" if len(set(map(Decimal,vals)))==1 else "conflicting"
        conflict_log.append({"group":group_id, "records":ids, "varying_fields":differences,
                             "type":"different_raw_values" if differences else "exact_repeat",
                             "numeric_agreement":agreement})
        for i in ids:
            cleaned[i-1]["_duplicate_group"] = group_id
    strata=defaultdict(list)
    for cell in observed:
        strata[(cell["column"],cell["metric"],cell["target"])].append(cell)
    summaries=[]
    for (field,metric,unit),cells in sorted(strata.items()):
        valid = [item for item in cells if item["normalized"]!=""]
        if cfg.get("iqr_review") and len(valid)>=4:
            q1,_,q3=quantiles([Decimal(item["normalized"]) for item in valid],n=4,method="inclusive")
            span=Decimal("1.5")*(q3-q1)
            if span>0:
                for item in valid:
                    item["iqr_review"]=not q1-span<=Decimal(item["normalized"])<=q3+span
        by_status=Counter(item["status"] for item in cells)
        summaries.append({"column":field,"metric":metric,"unit":unit,"records":len(cells),
             "usable_numeric":len(valid),"without_numeric":len(cells)-len(valid),
             "without_numeric_rate":(len(cells)-len(valid))/len(cells),
             "converted":by_status["converted"],"censored":by_status["censored"],
             "iqr_review":sum(item["iqr_review"] for item in cells),
             "status_counts":json.dumps(dict(by_status),ensure_ascii=False,sort_keys=True)})
    if sum(s["records"] for s in summaries)!=len(rows)*len(cfg["fields"]):
        raise ValueError("Reconcile cell counts with the source")
    counts = Counter((x["metric"], x["status"]) for x in observed)
    report = {"source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "rules_sha256": hashlib.sha256(rules.read_bytes()).hexdigest(),
              "rows": len(rows), "headers": headers, "cells": len(observed),
              "incomplete_keys": sorted({x["record"] for x in observed if not x["key_complete"]}),
              "missing_key_fields":missing_fields,"compatibility_collisions":collisions,
              "potential_duplicate_groups": duplicates,
              "duplicate_details":conflict_log,
              "counts": [{"metric": m, "status": s, "n": n} for (m, s), n in sorted(counts.items())]}
    out.mkdir(parents=True, exist_ok=True)
    with (out / "cleaned.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers+added)
        writer.writeheader()
        writer.writerows(cleaned)
    with (out / "cells.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=observed[0])
        writer.writeheader()
        for item in observed:
            writer.writerow({**item, "key": json.dumps(item["key"], ensure_ascii=False)})
    with (out/"quality.csv").open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=summaries[0])
        writer.writeheader()
        writer.writerows(summaries)
    exceptions=0
    with (out/"exceptions.csv").open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=[*observed[0],"duplicate_group","reasons"])
        writer.writeheader()
        for item in observed:
            dup=cleaned[item["record"]-1]["_duplicate_group"]
            reasons=[]
            if item["normalized"]=="": reasons.append(item["status"])
            if item["iqr_review"]: reasons.append("iqr_review")
            if not item["key_complete"]: reasons.append("incomplete_key")
            if item["record"] in flagged: reasons.append("key_compatibility_review")
            if dup: reasons.append("duplicate_key")
            if reasons:
                writer.writerow({**item,"key":json.dumps(item["key"],ensure_ascii=False),
                                 "duplicate_group":dup,"reasons":"|".join(reasons)})
                exceptions+=1
    report["review_cells"]=exceptions
    if "summarize_by" in cfg:
        strata=cfg["summarize_by"]
        if not isinstance(strata,list) or len(set(strata))!=len(strata) or any(k not in headers for k in strata):
            raise ValueError("summarize_by must be a list of distinct original column names")
        buckets=defaultdict(list)
        for cell in observed:
            row=rows[cell["record"]-1]
            group=tuple(row[k] for k in strata)
            buckets[group,cell["column"],cell["metric"],cell["target"]].append(cell)
        grouped=[]
        for (group,col,metric,unit),items in sorted(buckets.items()):
            nums=[Decimal(t["normalized"]) for t in items if t["normalized"]!=""]
            pending=[t["record"] for t in items if not t["key_complete"] or
                     cleaned[t["record"]-1]["_duplicate_group"] or t["record"] in flagged]
            with localcontext() as ctx:
                ctx.prec=40
                avg=str(sum(nums)/len(nums)) if nums else ""
            grouped.append({"stratum":json.dumps(dict(zip(strata,group)),ensure_ascii=False),
                "column":col,"metric":metric,"unit":unit,"rows":len(items),"usable":len(nums),
                "censored":sum(t["status"]=="censored" for t in items),
                "other_without_value":sum(t["normalized"]=="" and t["status"]!="censored" for t in items),
                "min":min(nums,default=""),"max":max(nums,default=""),"mean_all_numeric_rows":avg,
                "review_key_records":json.dumps(pending),"input_records":json.dumps([t["record"] for t in items])})
        with (out/"by_group.csv").open("w",newline="",encoding="utf-8") as stream:
            writer=csv.DictWriter(stream,fieldnames=grouped[0])
            writer.writeheader()
            writer.writerows(grouped)
        report["strata"]={"columns":strata,"groups":len(grouped),
            "basis":"All retained numeric rows per field, metric and unit. Resolve key flags before subject-level use."}
    def reread(name):
        with (out/name).open("r",newline="",encoding="utf-8") as f:
            return list(csv.DictReader(f,strict=True))
    saved=reread("cleaned.csv")
    ledger=reread("cells.csv")
    if "summarize_by" in cfg:
        recovered=[]
        for g in reread("by_group.csv"):
            ids=json.loads(g["input_records"])
            if len(ids)!=int(g["rows"]) or len(ids)!=sum(int(g[k]) for k in ("usable","censored","other_without_value")):
                raise ValueError("Reconcile stratum denominators")
            if any({k:saved[i-1][k] for k in strata}!=json.loads(g["stratum"]) for i in ids):
                raise ValueError("Recheck stratum membership")
            recovered.extend((i,g["column"]) for i in ids)
        if sorted(recovered)!=sorted((t["record"],t["column"]) for t in observed):
            raise ValueError("Stratified output lost or duplicated cells")
    if len(saved)!=len(rows) or len(ledger)!=len(observed):
        raise ValueError("Saved table lost records")
    for number,(raw,after) in enumerate(zip(rows,saved),1):
        if after["_source_record"]!=str(number) or any(raw[k]!=after[k] for k in headers):
            raise ValueError(f"Source record {number} changed")
    recomputed=defaultdict(Counter)
    for item in ledger:
        i=int(item["record"])-1
        col=item["column"]
        row=saved[i]
        if ((item["raw"],item["normalized"],item["target"],item["status"])!=
                (row[col],row[col+"__value"],row[col+"__unit"],row[col+"__qc"])):
            raise ValueError(f"Saved field mismatch at record {i+1}, {col}")
        recomputed[col,item["metric"],item["target"]][item["status"]]+=1
    for quality in reread("quality.csv"):
        totals=recomputed.pop((quality["column"],quality["metric"],quality["unit"]))
        if dict(totals)!=json.loads(quality["status_counts"]) or sum(totals.values())!=int(quality["records"]):
            raise ValueError("Quality count mismatch")
    if recomputed or len(reread("exceptions.csv"))!=exceptions:
        raise ValueError("Check quality and exception records")
    # Recount only saved cells. Separate numeric yield from subject or population counts.
    by_measure=defaultdict(list)
    for cell in ledger:
        by_measure[cell["column"],cell["metric"],cell["target"]].append(cell)
    details=[]
    for (col,metric,unit),items in sorted(by_measure.items()):
        blank=defaultdict(list)
        numeric=[]
        for cell in items:
            rec=int(cell["record"])
            if cell["normalized"]=="":
                blank[cell["status"]].append(rec)
            else:
                numeric.append(rec)
        if len(numeric)+sum(map(len,blank.values()))!=len(items):
            raise ValueError("Incomplete metric reconciliation")
        details.append(dict(column=col,metric=metric,unit=unit,total=len(items),numeric=len(numeric),
                       without_value=len(items)-len(numeric),reasons=dict(blank),
                       with_numeric_and_key_warning=[i for i in numeric if i in missing_fields or saved[i-1]["_duplicate_group"]]))
    report["metric_balance"]=details
    report["balance_scope"]="Before decisions, all source cells. Row indices are one-based, and are not participant counts."
    report["reread"]={"unchanged_records":len(saved),"fields_checked":len(ledger),"quality_groups":len(summaries)}
    report["table_sha256"]={n:hashlib.sha256((out/n).read_bytes()).hexdigest()
                       for n in ("cells.csv","cleaned.csv","quality.csv","exceptions.csv")}
    if "summarize_by" in cfg:
        report["table_sha256"]["by_group.csv"]=hashlib.sha256((out/"by_group.csv").read_bytes()).hexdigest()
    if "resolution" in cfg:
        adjudicate(cfg,report,saved,out)
    if code_changes:
        with (out/"code-changes.csv").open("w",encoding="utf-8",newline="") as stream:
            writer=csv.DictWriter(stream,list(code_changes[0]))
            writer.writeheader()
            writer.writerows(code_changes)
        if len(reread("code-changes.csv"))!=len(code_changes):
            raise ValueError("Code change log mismatch")
        report["code_changes"]=len(code_changes)
        report["table_sha256"]["code-changes.csv"]=hashlib.sha256((out/"code-changes.csv").read_bytes()).hexdigest()
    if "output_columns" in cfg:
        selected=reread("resolved.csv") if "resolution" in cfg else saved
        project(selected,cfg["output_columns"],out/"delivery.csv")
        report["projection"]=dict(rows=len(selected),columns=cfg["output_columns"],
                                  source="resolved.csv" if "resolution" in cfg else "cleaned.csv")
        report["table_sha256"]["delivery.csv"]=hashlib.sha256((out/"delivery.csv").read_bytes()).hexdigest()
    (out / "qc.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("records", len(rows), "cells", len(observed), "duplicate groups", len(duplicates))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
