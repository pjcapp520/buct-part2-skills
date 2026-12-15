"""Inspect inputs and check supported result constraints. This is not a full JSON Schema validator."""
import argparse
import hashlib
import json
import math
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
                required = list(contract["properties"])
            return {key: contract["properties"].get(key, {}) for key in required}
        for key in ("required_fields", "required_root_fields", "required_keys", "fields", "required"):
            if isinstance(contract.get(key), list):
                entries = fields(contract[key])
                return {k: contract.get(k, v) for k,v in entries.items()}
        if isinstance(contract.get("fields"), dict):
            return fields(contract["fields"])
        return {k: v for k, v in contract.items()
                if not isinstance(v, dict) or v.get("required", True)}
    return {}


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
    if "enum" in spec and value not in spec["enum"]:
        problems.append(f"{label}: outside enum")
    if "const" in spec and value != spec["const"]:
        problems.append(f"{label}: const mismatch")
    if isinstance(value, dict):
        nested = spec.get("properties", {})
        mandatory = spec.get("required")
        if not isinstance(mandatory, list):
            mandatory = [k for k,s in nested.items() if isinstance(s,dict) and s.get("required") is True]
        problems.extend(f"{label}.{k}: missing" for k in mandatory if k not in value)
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
        elif path.suffix.lower() == ".json":
            read_json(path)


def check(case, out):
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
        optional = contract.get("properties", contract.get("fields", contract))
        if isinstance(optional, dict):
            for key in (optional.keys() & result.keys()) - required.keys():
                validate(result[key], optional[key], key, out, problems)
    if contract and not required:
        print("No recognized mandatory fields. Check the original contract manually.")
    if problems:
        raise ValueError(" | ".join(problems))
    print("Checked case_id, fields and supported constraints:", list(required), "Review remaining rules separately.")


def inspect(path, case):
    print("case_id", case.get("case_id"), "output_contract", case.get("output_contract"))
    for entry in case.get("input_files", []) or []:
        if not isinstance(entry, dict) or not entry.get("path"):
            continue
        file = path.parent / entry["path"]
        if not file.is_file():
            print("Missing input", file)
            continue
        checksum = hashlib.sha256()
        with file.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                checksum.update(chunk)
        digest = checksum.hexdigest()
        print(file, file.stat().st_size, digest, "HASH MISMATCH" if entry.get("sha256", digest) != digest else "")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("case", type=Path)
    parser.add_argument("out", type=Path, nargs="?")
    args = parser.parse_args()
    data = read_json(args.case)
    if args.out:
        check(data, args.out)
    else:
        inspect(args.case, data)
