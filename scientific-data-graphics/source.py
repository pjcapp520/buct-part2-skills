"""Load an explicit analysis table from a snapshot. Preserve the source and its audit trail."""
import csv
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd


def read_table(spec):
    path = Path(spec["file"]).resolve()
    audit = {"source": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
             "python": sys.version.split()[0], "pandas": pd.__version__}
    if path.suffix.lower() in {".db", ".sqlite", ".sqlite3"}:
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        try:
            db.execute("PRAGMA query_only=ON")
            audit["tables"] = [row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table','view') ORDER BY name")]
            query = spec["sql"]
            audit["sql"] = query
            audit["params"] = spec.get("params", [])
            frame = pd.read_sql_query(query, db, params=audit["params"])
        finally:
            db.close()
    elif path.suffix.lower() in {".xlsx", ".xlsm"}:
        header = pd.read_excel(path, sheet_name=spec["sheet"], header=None, nrows=1,
                               dtype=str, keep_default_na=False)
        if header.empty or header.iloc[0].duplicated().any() or header.iloc[0].str.strip().eq("").any():
            raise ValueError("Excel header must be nonempty and unique")
        frame = pd.read_excel(path, sheet_name=spec["sheet"], dtype=str, keep_default_na=False)
    else:
        delim = spec.get("delimiter", "\t" if path.suffix.lower() == ".tsv" else ",")
        with path.open(encoding=spec.get("encoding", "utf-8-sig"), newline="") as file:
            names = next(csv.reader(file, delimiter=delim), [])
        if not names or len(names) != len(set(names)) or any(not col.strip() for col in names):
            raise ValueError("CSV header must be nonempty and unique before type inference")
        frame = pd.read_csv(path, sep=delim, dtype=str, keep_default_na=False,
                            encoding=spec.get("encoding", "utf-8-sig"), skip_blank_lines=False)
    if frame.empty or frame.columns.duplicated().any():
        raise ValueError("Empty selection or ambiguous column names")
    audit["columns"] = list(frame)
    audit["rows"] = len(frame)
    for name in (spec.get("group"),spec.get("pair_id"),*spec.get("keys",[]),*spec.get("unique_by",[])):
        if name:
            missing = frame[name].astype("string").str.strip().isin(spec.get("missing_by_column",{}).get(name,[""]))
            frame[name] = frame[name].mask(missing)
    audit["exact_duplicate_members"] = int(frame.duplicated(keep=False).sum())
    if spec.get("keys"):
        audit["repeated_key_members"] = int(frame.duplicated(spec["keys"], keep=False).sum())
    for name in spec.get("numeric", []):
        old = frame[name].astype("string").str.strip()
        missing = old.isna() | old.isin(spec.get("missing_by_column",{}).get(name,spec.get("missing", [""])))
        values = pd.to_numeric(old.mask(missing), errors="coerce").astype(float)
        invalid = (~missing & values.isna()) | values.isin([float("inf"), float("-inf")])
        if invalid.any():
            raise ValueError(f"Resolve invalid {name} at zero-based rows {list(frame.index[invalid])[:20]}")
        frame[name] = values
    audit["missing"] = {k: int(v) for k, v in frame.isna().sum().items()}
    return frame, audit


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
