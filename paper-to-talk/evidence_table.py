"""Build editable tables, categorical charts and literal text from cited CSV/TSV cells."""
import csv
import hashlib
import math
import io
import zipfile
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation
from pathlib import Path


def read_sources(root, specs):
    sources={}
    for key,spec in specs.items():
        path=root/spec["file"]
        sep=spec.get("delimiter","\t" if path.suffix.lower()==".tsv" else ",")
        with path.open(encoding=spec.get("encoding","utf-8-sig"),newline="") as f:
            reader=csv.reader(f,delimiter=sep,strict=True)
            headers=next(reader,[])
            if not headers or not all(h.strip() for h in headers) or len(set(headers))!=len(headers):
                raise ValueError(f"{key} needs non-empty, unique column names")
            rows=[]
            for i,row in enumerate(reader,1):
                if len(row)!=len(headers):
                    raise ValueError(f"Check source {key} record {i}")
                rows.append(dict(zip(headers,row)))
        if not rows:
            raise ValueError(f"Empty source {key}")
        sources[key]={"file":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                      "rows":rows,"headers":headers}
    return sources


def number(value,key,field,record):
    try:
        x=Decimal(value.strip())
        y=float(x)
        if not math.isfinite(y) or Decimal(str(y))!=x:
            raise InvalidOperation
        return y
    except (ValueError,OverflowError,InvalidOperation):
        raise ValueError(f"Check {key} record {record}, column {field}. "
                         "Numbers must be finite and preserve source precision. Use a text table if necessary.") from None


def bind_cells(item,sources):
    spec=item["cells"]
    key=spec["source"]
    src=sources[key]
    indices=spec["records"]
    fields=spec["columns"]
    if (not isinstance(indices,list) or not indices or any(type(i) is not int or not 1<=i<=len(src["rows"]) for i in indices)
            or len(set(indices))!=len(indices)):
        raise ValueError(f"Choose unique one-based record indices for {key}")
    if (not isinstance(fields,list) or not fields or len(set(fields))!=len(fields)
            or not set(fields).issubset(src["headers"])):
        raise ValueError(f"Unknown or repeated column for {key}")
    rows=[[src["rows"][i-1][field] for field in fields] for i in indices]
    cite={"source_table":key,"file":src["file"],"sha256":src["sha256"],"records":indices,"columns":fields}
    kind=item.get("kind","text")
    if kind=="table":
        payload={"rows":[fields,*rows]}
    elif kind in ("chart","chart_values"):
        if len(fields)<2 or len(set(row[0] for row in rows))!=len(rows) or any(not row[0].strip() for row in rows):
            raise ValueError("Chart needs one distinct label per category and a numeric series")
        payload={"categories":[row[0] for row in rows],
                 "series":{name:[number(row[j],key,name,rec) for row,rec in zip(rows,indices)]
                           for j,name in enumerate(fields[1:],1)}}
    elif kind in ("text","cell"):
        if len(fields)!=1 or len(rows)!=1 or not rows[0][0].strip():
            raise ValueError("Inline evidence requires one non-empty source value")
        payload={"text":spec.get("prefix","")+rows[0][0]+spec.get("suffix","")}
    else:
        raise ValueError(f"Cannot bind cells to {kind}")
    for name,data in payload.items():
        if name in item and item[name]!=data:
            raise ValueError(f"Planned {name} disagrees with {key} records {indices}")
    refs=item.get("evidence",[])
    return {**item,**payload,"evidence":[cite,*(refs if isinstance(refs,list) else [refs])]},cite


def audit_saved(slides,bindings):
    """Compare the actual serialized object values with the literal source projection."""
    result=[]
    for page,shape_id,item,ref in bindings:
        shape=next(s for s in slides[page-1]["objects"] if s["id"]==shape_id)
        kind=item.get("kind","text")
        if kind=="table":
            matched=shape["table"]==item["rows"]
        elif kind in ("chart","chart_values"):
            expected=[{"name":name,"values":values} for name,values in item["series"].items()]
            matched=(shape["categories"]==item["categories"] and shape["chart"]==expected and bool(shape["workbooks"]))
        elif kind=="cell":
            matched=shape["table"][item["row"]][item["col"]]==item["text"]
        else:
            matched=shape["text"]==item["text"]
        if not matched:
            raise ValueError(f"Reopened slide {page}, object {shape_id} differs from its cited cells")
        result.append({"page":page,"shape_id":shape_id,"kind":kind,**ref,"matches_saved_fields":True})
    return result


def column_code(k):
    code=""
    while k:
        k,rest=divmod(k-1,26)
        code=chr(65+rest)+code
    return code


def check_workbook(blob,categories,series):
    """Read the actual single-sheet category workbook generated by python-pptx."""
    ns="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    expected={"A"+str(r):str(value) for r,value in enumerate(categories,2)}
    for j,(name,values) in enumerate(series.items(),2):
        col=column_code(j)
        expected[col+"1"]=name
        for r,num in enumerate(values,2):
            if num is not None:
                expected[col+str(r)]=Decimal(str(num))
    actual={}
    with zipfile.ZipFile(io.BytesIO(blob)) as book:
        sheets=[f for f in book.namelist() if f.startswith("xl/worksheets/sheet") and f.endswith(".xml")]
        if sheets!=["xl/worksheets/sheet1.xml"]:
            raise ValueError("Check the sheet mapping in this embedded workbook")
        words=[]
        if "xl/sharedStrings.xml" in book.namelist():
            table=ET.fromstring(book.read("xl/sharedStrings.xml"))
            words=["".join(node.text or "" for node in si.iter(ns+"t")) for si in table.findall(ns+"si")]
        sheet=ET.fromstring(book.read(sheets[0]))
        for cell in sheet.iter(ns+"c"):
            key=cell.attrib["r"]
            k=cell.get("t","n")
            value=cell.findtext(ns+"v")
            if cell.find(ns+"f") is not None or key in actual:
                raise ValueError(f"Review formula or repeated cell {key} in the embedded workbook")
            if k=="inlineStr":
                actual[key]="".join(n.text or "" for n in cell.iter(ns+"t"))
            elif value is None:
                continue
            elif k=="s":
                actual[key]=words[int(value)]
            elif k=="n":
                actual[key]=Decimal(value)
            else:
                raise ValueError(f"Unsupported cell type in embedded workbook at {key}")
    if expected!=actual:
        diff=sorted(k for k in expected.keys() | actual.keys() if k not in actual or k not in expected or expected[k]!=actual[k])
        raise ValueError(f"Embedded workbook differs from planned values at {diff[:10]}")
    return {"checked_cells":len(expected),"workbook_sha256":hashlib.sha256(blob).hexdigest()}
