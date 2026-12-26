"""Inspect inputs and check supported result constraints. This is not a full JSON Schema validator."""
import argparse
import hashlib
import json
import math
import zlib
import xml.etree.ElementTree as ET
import tempfile
import shutil
import zipfile
from pathlib import Path


def read_json(path):
    def invalid(value):
        raise ValueError(f"Non-finite number {value} in {path.name}")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate key {key} in {path.name}")
            result[key] = value
        return result

    def finite(number):
        x = float(number)
        return x if math.isfinite(x) else invalid(number)

    return json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=invalid,
                      parse_float=finite, object_pairs_hook=unique)


def fields(contract):
    if isinstance(contract, list):
        result = {}
        for item in contract:
            if isinstance(item, str):
                result[item] = {}
            elif isinstance(item, dict) and item.get("required", True):
                key = item.get("name") or item.get("key") or item.get("field")
                if not key:
                    raise ValueError("Inspect the unrecognized contract entry, specify its field name")
                result[key] = item
        return result
    if isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            required = contract.get("required")
            if not isinstance(required, list):
                required = [k for k,v in contract["properties"].items()
                            if isinstance(v,dict) and v.get("required") is True]
            return {key: contract["properties"].get(key, {}) for key in required}
        for key in ("required_fields", "required_root_fields", "required_keys", "fields", "required"):
            if isinstance(contract.get(key), list):
                entries = fields(contract[key])
                definitions = contract.get("fields",{})
                if not isinstance(definitions,dict):
                    definitions={}
                return {k: definitions.get(k,contract.get(k, v)) for k,v in entries.items()}
        if isinstance(contract.get("fields"), dict):
            return fields(contract["fields"])
        return {k: v for k, v in contract.items()
                if not isinstance(v, dict) or v.get("required", True)}
    return {}


def validate_png(path):
    """Check PNG structure and chunk integrity without large decoded images."""
    with path.open("rb") as f:
        f.read(8)
        data_seen=False
        for index in range(100000):
            size=f.read(4)
            tag=f.read(4)
            if len(size)!=4 or len(tag)!=4 or (index==0 and tag!=b"IHDR"):
                raise ValueError(f"Incomplete PNG {path.name}")
            remaining=int.from_bytes(size,"big")
            if tag==b"IHDR" and (index!=0 or remaining!=13):
                raise ValueError("Invalid PNG header")
            checksum=zlib.crc32(tag)
            if tag==b"IDAT" and remaining:
                data_seen=True
            if tag==b"IEND" and remaining:
                raise ValueError("Invalid PNG end marker")
            while remaining:
                block=f.read(min(1024**2,remaining))
                if not block:
                    raise ValueError(f"Truncated PNG {path.name}")
                remaining-=len(block)
                checksum=zlib.crc32(block,checksum)
            if f.read(4)!=checksum.to_bytes(4,"big"):
                raise ValueError(f"PNG checksum failure in {path.name}")
            if tag==b"IEND" and data_seen:
                return
    raise ValueError(f"Check PNG chunk sequence {path.name}")


def inspect_file(path):
    suffix=path.suffix.lower()
    if suffix==".json":
        read_json(path)
    elif suffix==".svg":
        try:
            root=ET.parse(path).getroot()
        except ET.ParseError as error:
            raise ValueError(f"Invalid SVG {path.name}") from error
        if root.tag.split("}")[-1]!="svg" or not len(root):
            raise ValueError(f"Missing SVG content in {path.name}")
    elif suffix in (".pptx",".docx",".xlsx"):
        entry={".pptx":"ppt/presentation.xml",".docx":"word/document.xml",".xlsx":"xl/workbook.xml"}[suffix]
        if not zipfile.is_zipfile(path):
            raise ValueError(f"Unreadable Office document {path.name}")
        with zipfile.ZipFile(path) as archive:
            if entry not in archive.namelist() or archive.testzip():
                raise ValueError(f"Invalid Office package {path.name}")
    elif suffix in (".pdf",".png",".jpg",".jpeg"):
        magic={".pdf":b"%PDF-", ".png":b"\x89PNG\r\n\x1a\n",".jpg":b"\xff\xd8\xff",".jpeg":b"\xff\xd8\xff"}
        with path.open("rb") as stream:
            if not stream.read(12).startswith(magic[suffix]):
                raise ValueError(f"Unexpected header in {path.name}")
            if suffix==".png":
                validate_png(path)
            if suffix==".pdf":
                stream.seek(max(0,path.stat().st_size-4096))
                if b"%%EOF" not in stream.read():
                    raise ValueError(f"Missing PDF trailer in {path.name}")


def validate(value, spec, label, out, problems):
    if isinstance(spec, str):
        spec = {"type": spec}
    if not isinstance(spec, dict):
        return
    if value is None and spec.get("nullable"):
        return
    kind = spec.get("type")
    allowed = kind if isinstance(kind, list) else [kind]
    types = {"string": str, "path": str, "array": list, "object": dict,
             "integer": int, "boolean": bool, "null": type(None)}
    actual = {name for name, cls in types.items() if type(value) is cls}
    if type(value) in (float, int):
        actual.add("number")
    if all(t in types or t == "number" for t in allowed) and not actual.intersection(allowed):
        problems.append(f"{label}: expected {kind}, got {type(value).__name__}")
        return
    if "enum" in spec and not any(x==value and isinstance(x,bool)==isinstance(value,bool) for x in spec["enum"]):
        problems.append(f"{label}: outside enum")
    if "const" in spec and (value != spec["const"] or isinstance(value,bool)!=isinstance(spec["const"],bool)):
        problems.append(f"{label}: const mismatch")
    if type(value) in (float,int) and (value<spec.get("minimum",value) or value>spec.get("maximum",value)):
        problems.append(f"{label}: outside numeric bounds")
    if isinstance(value,str) and (len(value)<spec.get("minLength",0) or len(value)>spec.get("maxLength",len(value))):
        problems.append(f"{label}: text length {len(value)}")
    if isinstance(value, dict):
        nested = spec.get("properties", {})
        mandatory = spec.get("required")
        if not isinstance(mandatory, list):
            mandatory = [k for k,s in nested.items() if isinstance(s,dict) and s.get("required") is True]
        problems.extend(f"{label}.{k}: missing" for k in mandatory if k not in value)
        if spec.get("additionalProperties") is False:
            problems.extend(f"{label}.{k}: unexpected" for k in value.keys()-nested.keys())
        for key in value.keys() & nested.keys():
            validate(value[key], nested[key], f"{label}.{key}", out, problems)
    if isinstance(value, list):
        if len(value) < spec.get("minItems", 0) or len(value) > spec.get("maxItems", len(value)):
            problems.append(f"{label}: array length {len(value)}")
        for i, element in enumerate(value):
            validate(element, spec.get("items"), f"{label}[{i}]", out, problems)
    if isinstance(value, str) and ("path" in allowed or spec.get("format") == "path"):
        if "value" in spec and value != spec["value"]:
            problems.append(f"{label}: expected {spec['value']}")
        path = (out / value).resolve()
        if not path.is_relative_to(out.resolve()) or not path.is_file() or not path.stat().st_size:
            problems.append(f"{label}: missing, outside output or empty")
        else:
            inspect_file(path)


def check(case, out, result=None):
    if result is None:
        result = read_json(out / "result.json")
    if not isinstance(result, dict):
        raise ValueError("result.json must be an object")
    problems = []
    if "case_id" not in case or case["case_id"] is None or type(result.get("case_id")) is not type(case["case_id"]) or result.get("case_id") != case["case_id"]:
        problems.append("case_id mismatch")
    required = fields(case.get("output_contract"))
    for key, spec in required.items():
        if key not in result:
            problems.append(f"missing field {key}")
            continue
        validate(result[key], spec, key, out, problems)
    contract = case.get("output_contract")
    if isinstance(contract, dict):
        if contract.get("additionalProperties") is False and "properties" in contract:
            problems.extend(f"{k}: unexpected" for k in result.keys()-contract["properties"].keys()-{"case_id"})
        optional = contract.get("properties", contract.get("fields", contract))
        if isinstance(optional, dict):
            for key in (optional.keys() & result.keys()) - required.keys():
                validate(result[key], optional[key], key, out, problems)
    if contract and not required:
        print("No recognized mandatory fields. Check the original contract manually.")
    if problems:
        raise ValueError(" | ".join(problems))
    print("Checked case_id, fields and supported constraints:", list(required), "Review remaining rules separately.")


def bind_saved(result,bindings,fill=False):
    """Read typed facts from an actual JSON artifact. Never infer which fact the case asks for."""
    if not bindings:
        return
    specs=read_json(bindings)
    if not isinstance(specs,list) or not specs:
        raise ValueError("Provide a nonempty array of source-to-result mappings")
    seen=set()
    files={}
    def at(obj,trail):
        for key in trail:
            if isinstance(obj,dict) and isinstance(key,str) and key in obj:
                obj=obj[key]
            elif isinstance(obj,list) and type(key)==int and 0<=key<len(obj):
                obj=obj[key]
            else:
                raise ValueError(f"Missing key or index {key!r} in {trail!r}")
        return obj
    for spec in specs:
        path=(bindings.parent/spec["file"]).resolve()
        if path.suffix.lower()!=".json" or path==bindings.resolve():
            raise ValueError("Bind from a separate JSON artifact")
        if path not in files:
            files[path]=read_json(path)
        src,dest=spec["source"],spec["target"]
        if (not isinstance(src,list) or not isinstance(dest,list) or not dest or dest[0]=="case_id"
                or not isinstance(dest[-1],str) or any(type(x) not in (str,int) for x in dest)):
            raise ValueError("Give arrays of actual source keys and destination keys, ending at a named result field")
        if any(tuple(dest[:len(used)])==used or used[:len(dest)]==tuple(dest) for used in seen):
            raise ValueError(f"Duplicate or overlapping result mapping {dest}")
        seen.add(tuple(dest))
        value=at(files[path],src)
        node=at(result,dest[:-1])
        if not isinstance(node,dict):
            raise ValueError(f"Prepare the parent object for {dest} first")
        if fill:
            node.setdefault(dest[-1],value)
        if dest[-1] not in node or json.dumps(node[dest[-1]],sort_keys=True)!=json.dumps(value,sort_keys=True):
            raise ValueError(f"Result {dest} disagrees with {path.name} at {src}")
    print("Reconciled",len(specs),"declared result values against",len(files),"saved files")


def artifacts(manifest, out, publish):
    """Map reviewed files to exact delivery names. A recheck never repairs changed files."""
    rows=read_json(manifest)
    if not isinstance(rows,list) or not rows:
        raise ValueError("Give a nonempty array of from/to file mappings")
    copies=[]
    seen=set()
    root=out.resolve()
    def sha(path):
        h=hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda:stream.read(1024*1024),b""):
                h.update(block)
        return h.hexdigest()
    for row in rows:
        source=(manifest.parent/row["from"]).resolve()
        relative=Path(row["to"])
        dest=(out/relative).resolve()
        if (relative.is_absolute() or ".." in relative.parts or not dest.is_relative_to(root)
            or dest==root or dest==root/"result.json" or dest in seen or source.is_relative_to(root)
            or source.suffix.lower()!=dest.suffix.lower() or not source.is_file() or not source.stat().st_size):
            raise ValueError(f"Use a distinct working file and a safe matching output name: {relative}")
        if any(k in dest.parents or dest in k.parents for k in seen):
            raise ValueError("Conflicting file and directory destinations")
        seen.add(dest)
        inspect_file(source)
        expected=sha(source)
        if dest.exists() and (not dest.is_file() or sha(dest)!=expected):
            raise ValueError(f"Review stale output at {relative}. No existing file overwritten.")
        if not publish and not dest.is_file():
            raise ValueError(f"Missing delivery {relative}")
        copies.append((source,dest,expected))
    for source,dest,expected in copies:
        if publish and not dest.exists():
            dest.parent.mkdir(parents=True,exist_ok=True)
            with source.open("rb") as a, dest.open("xb") as b:
                shutil.copyfileobj(a,b)
        if sha(dest)!=expected:
            raise ValueError(f"Delivery changed: {dest.name}")
        print(dest.relative_to(root).as_posix(),expected)


def finalize(case, out, draft, bindings=None):
    result=read_json(draft)
    if not isinstance(result,dict) or not case.get("output_contract"):
        raise ValueError("Provide a JSON object and read the original output_contract first")
    result.setdefault("case_id",case["case_id"])
    bind_saved(result,bindings,fill=True)
    for key,spec in fields(case["output_contract"]).items():
        if (isinstance(spec,dict) and spec.get("type")=="path" and
                isinstance(spec.get("value"),str) and (out/spec["value"]).is_file()):
            result.setdefault(key,spec["value"])
    check(case,out,result)
    out.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(dir=out,mode="w",encoding="utf-8",delete=False) as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2,allow_nan=False)
    Path(stream.name).replace(out/"result.json")
    check(case,out)
    bind_saved(read_json(out/"result.json"),bindings)


def checklist(spec, field, required):
    """Keep the original field names, including optional parents and array contexts."""
    if not isinstance(spec,dict):
        spec={"type":spec} if isinstance(spec,str) else {}
    entry={"field":field,"required_here":required,
           "constraints":{k:v for k,v in spec.items() if k not in ("properties","items","required")},
           "evidence":None,"reviewed":False}
    yield entry
    if isinstance(spec.get("properties"),dict):
        needed=fields(spec)
        for name,child in spec["properties"].items():
            yield from checklist(child,field+"."+name,name in needed)
    if isinstance(spec.get("items"),dict):
        yield from checklist(spec["items"],field+"[]",True)


def inspect(path, case, plan=None):
    print("case_id", case.get("case_id"), "output_contract", case.get("output_contract"))
    files=[]
    inputs=case.get("input_files", []) or []
    if isinstance(inputs,dict):
        inputs=list(inputs.values())
    for entry in inputs:
        if isinstance(entry,str):
            entry={"path":entry}
        if not isinstance(entry, dict) or not entry.get("path"):
            files.append({"status":"read_original_entry","entry":entry})
            continue
        file = path.parent / entry["path"]
        if not file.is_file():
            print("Missing input", file)
            files.append({"path":entry["path"],"status":"missing"})
            continue
        checksum = hashlib.sha256()
        with file.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                checksum.update(chunk)
        digest = checksum.hexdigest()
        expected=entry.get("sha256")
        status=("no_reference_hash" if not expected else
                ("match" if str(expected).lower()==digest else "HASH MISMATCH"))
        files.append({"path":entry["path"],"bytes":file.stat().st_size,"sha256":digest,"status":status})
        print(file, file.stat().st_size, digest, status)
    if plan:
        contract=case.get("output_contract")
        required=fields(contract)
        specs=dict(required)
        if isinstance(contract,dict):
            all_specs=contract.get("properties",contract.get("fields"))
            if isinstance(all_specs,dict):
                specs.update(all_specs)
            elif isinstance(all_specs,list):
                for field in all_specs:
                    if isinstance(field,dict):
                        key=field.get("name") or field.get("key") or field.get("field")
                        if key:
                            specs[key]=field
        items=[item for k,v in specs.items() for item in checklist(v,k,k in required)]
        payload={"case_id":case.get("case_id"),"inputs":files,"fields":items,
                 "notice":"Working checklist only. Verify original instructions, required deliverables and methods separately."}
        plan.parent.mkdir(parents=True,exist_ok=True)
        with plan.open("x",encoding="utf-8") as f:
            json.dump(payload,f,ensure_ascii=False,indent=2,allow_nan=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("case", type=Path)
    parser.add_argument("out", type=Path, nargs="?")
    parser.add_argument("--finalize",type=Path,metavar="DRAFT")
    parser.add_argument("--plan",type=Path,metavar="CHECKLIST")
    parser.add_argument("--bindings",type=Path,metavar="MAP")
    parser.add_argument("--artifacts",type=Path,metavar="FILES")
    args = parser.parse_args()
    data = read_json(args.case)
    if args.artifacts:
        if not args.out or args.plan:
            parser.error("Use --artifacts with an output directory")
        artifacts(args.artifacts,args.out,bool(args.finalize))
    if args.bindings and (not args.out or args.plan):
        parser.error("Use --bindings with a result directory")
    if args.bindings:
        target=(args.out/"result.json").resolve()
        if any((args.bindings.parent/item["file"]).resolve()==target for item in read_json(args.bindings)):
            parser.error("Use independent source artifacts, not the result being validated")
    if args.plan:
        if args.finalize or args.out:
            parser.error("Use --plan before creating outputs, with no output directory")
        inspect(args.case,data,args.plan)
    elif args.finalize:
        if not args.out:
            parser.error("Provide an output directory before --finalize")
        finalize(data,args.out,args.finalize,args.bindings)
    elif args.out:
        check(data, args.out)
        bind_saved(read_json(args.out/"result.json"),args.bindings)
    else:
        inspect(args.case, data)
