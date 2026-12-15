"""Inspect the case, or verify a finished result against its original top-level contract."""
import argparse
import hashlib
import json
from pathlib import Path


def read_json(path):
    def invalid(value):
        raise ValueError(f"Non-finite number {value} in {path.name}")
    return json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=invalid)


def fields(contract):
    if isinstance(contract, list):
        return {item if isinstance(item, str) else item["name"]:
                item if isinstance(item, dict) else {} for item in contract}
    if isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            required = contract.get("required", list(contract["properties"]))
            return {key: contract["properties"].get(key, {}) for key in required}
        for key in ("required_fields", "required_root_fields", "required_keys", "fields", "required"):
            if isinstance(contract.get(key), list):
                return fields(contract[key])
        return {k: v for k, v in contract.items()
                if not isinstance(v, dict) or v.get("required", True)}
    return {}


def check(case, out):
    result = read_json(out / "result.json")
    if not isinstance(result, dict):
        raise ValueError("result.json must be an object")
    problems = []
    if not case.get("case_id") or result.get("case_id") != case["case_id"]:
        problems.append("case_id mismatch")
    required = fields(case.get("output_contract"))
    for key, spec in required.items():
        if key not in result:
            problems.append(f"missing field {key}")
            continue
        if not isinstance(spec, dict) or spec.get("type") != "path":
            continue
        value = result[key]
        if not isinstance(value, str) or not value:
            problems.append(f"{key} needs a path")
            continue
        if spec.get("value") and value != spec["value"]:
            problems.append(f"{key} expected {spec['value']}")
        path = (out / value).resolve()
        if not path.is_relative_to(out.resolve()) or not path.is_file() or not path.stat().st_size:
            problems.append(f"{key} missing, outside output, or empty")
        elif path.suffix.lower() == ".json":
            read_json(path)
    if problems:
        raise ValueError(" | ".join(problems))
    print("Verified case_id and root keys:", list(required), "Review types and scientific content separately.")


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
