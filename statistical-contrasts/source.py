"""Load an explicit analysis table from a snapshot. Preserve the source and its audit trail."""
import csv
import hashlib
import json
import sqlite3
import sys
from collections import defaultdict
from decimal import Decimal,InvalidOperation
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
        headerless=spec.get("header",True) is False
        if headerless != ("names" in spec):
            raise ValueError("Set header=false together with the complete ordered names from the data dictionary")
        records=[]
        skipped=[]
        with path.open(encoding=spec.get("encoding", "utf-8-sig"), newline="") as file:
            reader=csv.reader(file,delimiter=delim,strict=True)
            names=spec["names"] if headerless else next(reader,[])
            if not isinstance(names,list) or not all(isinstance(x,str) for x in names):
                raise ValueError("Provide an ordered list of column names")
            for index,row in enumerate(reader,1):
                if not row and spec.get("skip_empty_records") is True:
                    skipped.append(index)
                    continue
                if len(row)!=len(names):
                    raise ValueError(f"Malformed record {index}. Check field counts and blank lines")
                records.append(row)
        if not names or len(names) != len(set(names)) or any(not col.strip() for col in names):
            raise ValueError("CSV header must be nonempty and unique before type inference")
        frame = pd.DataFrame.from_records(records,columns=names)
        audit.update(header_present=not headerless,skipped_blank_records=skipped,delimiter=delim)
    if frame.empty or frame.columns.duplicated().any():
        raise ValueError("Empty selection or ambiguous column names")
    audit["columns"] = list(frame)
    audit["rows"] = len(frame)
    if "lookup" in spec:
        ext = spec["lookup"]
        if "lookup" in ext:
            raise ValueError("Stage joins one at a time")
        keys = ext["on"]
        if not isinstance(keys,list) or not keys or len(keys)!=len(set(keys)):
            raise ValueError("Supply distinct shared key columns in lookup.on")
        lookup,info = read_table(ext)
        payload = ext["columns"]
        if (not payload or len(payload)!=len(set(payload)) or set(payload)&set(frame)
                or "_merge" in set(frame)|set(lookup)):
            raise ValueError("Lookup value fields must have distinct, unused names")
        for table in (frame,lookup):
            if table[keys].isna().any().any() or any(table[k].astype(str).str.strip().eq("").any() for k in keys):
                raise ValueError("Resolve incomplete lookup keys before joining")
        if lookup.duplicated(keys).any():
            raise ValueError("Lookup could multiply observations. Resolve repeated keys.")
        pre=frame[keys].drop_duplicates().merge(lookup[keys],on=keys,how="outer",indicator=True,validate="1:1")
        frame=frame.merge(lookup[keys+payload],on=keys,how="left",indicator=True,sort=False,validate="m:1")
        missing=frame["_merge"].eq("left_only")
        audit["lookup"]={"keys":keys,"input":info,"fields":payload,
                         "unmatched_rows":[int(i)+1 for i in frame.index[missing]],
                         "unmatched_keys":int((pre["_merge"]=="left_only").sum()),
                         "unused_lookup_keys":int((pre["_merge"]=="right_only").sum()),
                         "rows_after":len(frame)}
        if len(frame)!=audit["rows"] or (missing.any() and not ext.get("allow_unmatched",False)):
            raise ValueError(f"Unmatched rows at 1-based records {audit['lookup']['unmatched_rows'][:20]}")
        frame=frame.drop(columns="_merge")
        audit["joined_columns"]=list(frame)
    for name in (spec.get("group"),spec.get("pair_id"),spec.get("unit_id"),*spec.get("keys",[]),*spec.get("unique_by",[])):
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


def pairing(frame, spec):
    """One row per unit and condition. Maintain a row index even for missing endpoints."""
    key,group,value=spec["pair_id"],spec["group"],spec["value"]
    if len({key,group,value})!=3:
        raise ValueError("Multiple records per pair cannot be checked. Use three distinct columns.")
    active=frame.loc[frame[group].notna() & frame[group].astype("string").str.strip().ne(""),
                     [key,group,value]].copy()
    active[group]=active[group].astype(str)
    units=active[key].astype("string")
    if units.isna().any() or units.str.strip().eq("").any():
        raise ValueError("Missing pair identifier")
    if (units!=units.str.strip()).any():
        raise ValueError("Resolve whitespace in pair IDs explicitly before matching")
    active[key]=units
    if active.duplicated([key,group]).any():
        raise ValueError("Multiple records per pair and condition, including missing responses")
    if not frame.index.is_unique:
        raise ValueError("Need unique row indices for pairing")
    wide=active.pivot(index=key,columns=group,values=value)
    indices={(k,g):str(i) for i,k,g in active[[key,group]].itertuples(index=True,name=None)}
    return wide,indices


def reconcile(cfg,out):
    """Compare source multisets, preserving duplicate counts, nulls, literal IDs and source row numbers."""
    mapping=cfg["columns"]
    numeric=set(cfg.get("numeric",[]))
    if not mapping or len(mapping)!=len(set(mapping.values())) or not numeric.issubset(mapping):
        raise ValueError("Give an unambiguous map of source to comparison columns")
    def normalized(value,name,index):
        if pd.isna(value) or str(value) in cfg.get("missing_by_column",{}).get(name,[]):
            return None
        if name not in numeric:
            return str(value)
        try:
            v=Decimal(str(value).strip())
            if not v.is_finite():
                raise InvalidOperation
            return v
        except InvalidOperation:
            raise ValueError(f"Invalid numeric comparison field {name} at record {index}") from None
    def load(side,cols):
        spec=cfg[side]
        if any(k in spec for k in ("numeric","lookup","missing_by_column","group","keys","unique_by","unit_id","pair_id")):
            raise ValueError("Use untransformed inputs. Put numeric and missing_by_column at plan root.")
        df,meta=read_table(spec)
        groups=defaultdict(list)
        for i,row in enumerate(df[list(cols)].itertuples(index=False,name=None),1):
            groups[tuple(normalized(v,k,i) for v,k in zip(row,mapping))].append(i)
        return groups,meta
    a,left=load("left",mapping.keys())
    b,right=load("right",mapping.values())
    out.mkdir(exist_ok=True,parents=True)
    matched=0
    with (out/"differences.csv").open("w",encoding="utf-8",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(["normalized_values","left_n","right_n","left_records","right_records"])
        for key in dict.fromkeys([*a,*b]):
            x,y=a.get(key,[]),b.get(key,[])
            matched+=min(len(x),len(y))
            if len(x)!=len(y):
                writer.writerow([json.dumps(key,default=str,ensure_ascii=False),len(x),len(y),
                                 json.dumps(x),json.dumps(y)])
    report={"left":left,"right":right,"columns":mapping,"numeric":sorted(numeric),
            "missing_by_column":cfg.get("missing_by_column",{}),"matched":matched,
            "unmatched_left":left["rows"]-matched,"unmatched_right":right["rows"]-matched,
            "all_match":left["rows"]==matched==right["rows"]}
    write_json(out/"reconciliation.json",report)
    return report


def catalog(path,dest):
    """Read only a database's schema and row counts before writing a query."""
    path=path.resolve()
    if not path.is_file() or dest.resolve()==path or dest.exists():
        raise ValueError("Choose an existing input and unused output file")
    tables=[]
    db=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)
    try:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        for name,kind in db.execute("SELECT name,type FROM sqlite_master WHERE type IN ('table','view') ORDER BY name"):
            if name.startswith("sqlite_"):
                continue
            entry=dict(name=name,kind=kind)
            quoted='"'+name.replace('"','""')+'"'
            if kind=="table":
                entry["columns"]=[dict(index=k,name=c,declared=t,not_null=bool(nn),pk_position=pk)
                    for k,c,t,nn,default,pk in db.execute("PRAGMA table_info("+quoted+")")]
                entry["rows"]=db.execute("SELECT COUNT(*) FROM "+quoted).fetchone()[0]
            tables.append(entry)
    finally:
        db.close()
    write_json(dest,dict(source=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),objects=tables))
    print("Read-only catalog:",len(tables),"tables or views. Check row grain before joins.")


if __name__=="__main__":
    if sys.argv[1:2]==["--catalog"]:
        catalog(*map(Path,sys.argv[2:]))
        sys.exit(0)
    config,out=map(Path,sys.argv[1:])
    report=reconcile(json.loads(config.read_text(encoding="utf-8-sig")),out)
    print("Matched records",report["matched"],"all mapped values agree",report["all_match"])
    if not report["all_match"]:
        raise SystemExit("Compare differences.csv before selecting an analysis source")
