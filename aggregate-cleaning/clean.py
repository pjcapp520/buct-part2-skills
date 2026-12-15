"""Conservative rule-driven normalization of long or wide transcribed tables."""
import csv
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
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
        if unit == rule["target"]:
            factor, offset = 1, 0
        elif unit in conversions:
            factor, offset = conversions[unit]
        else:
            return "", "unknown_unit"
        number = number * Decimal(str(factor)) + Decimal(str(offset))
        if not number.is_finite():
            return "", "nonfinite"
        for key, outside in (("min", Decimal.__lt__), ("max", Decimal.__gt__)):
            if key in rule and outside(number, Decimal(str(rule[key]))):
                return "", "range_review"
        return str(number), "converted" if unit != rule["target"] else "valid"
    except InvalidOperation:
        return "", "unparsed"


def run(source, rules, out):
    cfg = json.loads(rules.read_text(encoding="utf-8-sig"))
    with source.open(encoding=cfg.get("encoding", "utf-8-sig"), newline="") as stream:
        reader = csv.DictReader(stream, delimiter=cfg.get("delimiter", ","))
        headers = reader.fieldnames or []
        if not headers or len(headers) != len(set(headers)):
            raise ValueError("Check delimiter or repeated header")
        rows = list(reader)
    keys = cfg["keys"]
    if not keys or not rows:
        raise ValueError("Need an explicit business key and a nonempty table")
    groups = defaultdict(list)
    observed = []
    for i, row in enumerate(rows, 1):
        if None in row or None in row.values():
            raise ValueError(f"Malformed record {i}")
        key = [text(row[k]) for k in keys]
        if cfg.get("casefold_keys"):
            key = [k.casefold() for k in key]
        if all(key):
            groups[tuple(key)].append(i)
        for col, spec in cfg["fields"].items():
            metric = text(row[spec["metric_column"]]) if "metric_column" in spec else col
            rule = spec.get("metrics", {}).get(metric) if "metrics" in spec else spec
            unit = text(row[spec["unit_column"]]) if "unit_column" in spec else spec.get("source_unit", "")
            val, flag = measure(row[col], unit, rule) if rule else ("", "unknown_metric")
            observed.append(dict(record=i, key=key, column=col, metric=metric, raw=row[col],
                                 unit=unit, normalized=val, target=rule["target"] if rule else "",
                                 status=flag, key_complete=all(key)))
    duplicates = [v for v in groups.values() if len(v) > 1]
    counts = Counter((x["metric"], x["status"]) for x in observed)
    report = {"source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "rules_sha256": hashlib.sha256(rules.read_bytes()).hexdigest(),
              "rows": len(rows), "headers": headers, "cells": len(observed),
              "incomplete_keys": sorted({x["record"] for x in observed if not x["key_complete"]}),
              "potential_duplicate_groups": duplicates,
              "counts": [{"metric": m, "status": s, "n": n} for (m, s), n in sorted(counts.items())]}
    out.mkdir(parents=True, exist_ok=True)
    with (out / "cells.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=observed[0])
        writer.writeheader()
        for item in observed:
            writer.writerow({**item, "key": json.dumps(item["key"], ensure_ascii=False)})
    (out / "qc.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("records", len(rows), "cells", len(observed), "duplicate groups", len(duplicates))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
