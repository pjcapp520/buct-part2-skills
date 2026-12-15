"""Conservative rule-driven normalization of long or wide transcribed tables."""
import csv
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path


def text(raw):
    return unicodedata.normalize("NFKC", raw).strip().replace("−", "-")


def measure(raw, unit, rule):
    value = text(raw)
    statuses = rule.get("missing", {"": "missing"})
    if value in statuses:
        return "", statuses[value]
    if value.startswith(("<", ">", "≤", "≥")):
        return "", "censored"
    if rule.get("decimal") == "," and "." not in value:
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


def run(source, rules, out):
    cfg = json.loads(rules.read_text(encoding="utf-8-sig"))
    if not cfg.get("fields"):
        raise ValueError("Select fields explicitly")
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
                    rule[section] = {text(k):v for k,v in mapping.items()}
                    if len(mapping) != len(rule[section]):
                        raise ValueError(f"Ambiguous {section} after normalization")
    with source.open(encoding=cfg.get("encoding", "utf-8-sig"), newline="") as stream:
        reader = csv.DictReader(stream, delimiter=cfg.get("delimiter", ","))
        headers = reader.fieldnames or []
        if not headers or len(headers) != len(set(headers)):
            raise ValueError("Check delimiter or repeated header")
        rows = list(reader)
    keys = cfg["keys"]
    if not keys or not rows or not all(k in headers for k in keys):
        raise ValueError("Need an explicit business key and a nonempty table")
    groups = defaultdict(list)
    observed = []
    added = [f"{col}__{tag}" for col in cfg["fields"] for tag in ("value","unit","qc")]
    added += ["_source_record","_duplicate_group"]
    if set(added).intersection(headers):
        raise ValueError("Generated field name collides with source")
    cleaned = []
    for i, row in enumerate(rows, 1):
        if None in row or None in row.values():
            raise ValueError(f"Malformed record {i}")
        key = [text(row[k]) for k in keys]
        if cfg.get("casefold_keys"):
            key = [k.casefold() for k in key]
        if all(key):
            groups[tuple(key)].append(i)
        retained = {**row, "_source_record":i, "_duplicate_group":""}
        for col, spec in cfg["fields"].items():
            metric = text(row[spec["metric_column"]]) if "metric_column" in spec else col
            rule = spec.get("metrics", {}).get(metric) if "metrics" in spec else spec
            raw_unit = row[spec["unit_column"]] if "unit_column" in spec else spec.get("source_unit", "")
            unit = text(raw_unit)
            val, flag = measure(row[col], unit, rule) if rule else ("", "unknown_metric")
            retained[col+"__value"] = val
            retained[col+"__unit"] = rule["target"] if rule else ""
            retained[col+"__qc"] = flag
            observed.append(dict(record=i, key=key, column=col, metric=metric, raw=row[col],
                                 raw_unit=raw_unit, unit=unit, normalized=val, target=rule["target"] if rule else "",
                                 status=flag, key_complete=all(key)))
        cleaned.append(retained)
    duplicates = [v for v in groups.values() if len(v) > 1]
    conflict_log = []
    for group_id, ids in enumerate(duplicates, 1):
        variants = [rows[i-1] for i in ids]
        differences = [col for col in headers if len({r[col] for r in variants}) > 1]
        conflict_log.append({"group":group_id, "records":ids, "varying_fields":differences,
                             "type":"different_raw_values" if differences else "exact_repeat"})
        for i in ids:
            cleaned[i-1]["_duplicate_group"] = group_id
    counts = Counter((x["metric"], x["status"]) for x in observed)
    report = {"source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "rules_sha256": hashlib.sha256(rules.read_bytes()).hexdigest(),
              "rows": len(rows), "headers": headers, "cells": len(observed),
              "incomplete_keys": sorted({x["record"] for x in observed if not x["key_complete"]}),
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
    (out / "qc.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("records", len(rows), "cells", len(observed), "duplicate groups", len(duplicates))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
