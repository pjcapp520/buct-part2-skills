"""Apply verified SVG roles with a reusable style and an explicit per-panel binding table."""
import copy
import csv
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

SVG = "{http://www.w3.org/2000/svg}"
ET.register_namespace("", SVG[1:-1])
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
STYLE = {"fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "font-family",
         "font-size", "font-style", "font-weight", "letter-spacing", "rx", "ry"}


def read_svg(file):
    tree = ET.parse(file)
    ids = [e.get("id") for e in tree.iter() if e.get("id")]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate SVG identifiers")
    refs = set()
    for element in tree.iter():
        if element.tag in (SVG+"script", SVG+"foreignObject"):
            raise ValueError("Use a static editable SVG")
        for key, value in element.attrib.items():
            if key.endswith("href") and not value.startswith(("#", "data:image/")):
                raise ValueError("Resolve external assets into verified local vector content first")
            if key.endswith("href") and value.startswith("#"):
                refs.add(value[1:])
        for value in [*element.attrib.values(), element.text if element.tag == SVG+"style" else ""]:
            for url in re.findall(r"url\(\s*['\"]?([^'\")\s]+)",value or ""):
                if not url.startswith("#"):
                    raise ValueError("Resolve external style references into static SVG first")
                refs.add(url[1:])
    if refs - set(ids):
        raise ValueError(f"Dangling SVG references {sorted(refs-set(ids))}")
    return tree


def geometry(root, replaced):
    """Fingerprint ordered nodes outside the explicitly replaced icon interiors."""
    rows = []
    def visit(node):
        keep = {k:v for k,v in node.attrib.items() if k not in STYLE and k != "style"}
        if node.tag != SVG+"rect":
            keep.update({k:v for k,v in node.attrib.items() if k in ("rx","ry")})
        inline = [s.strip() for s in node.get("style","").split(";")
                  if s.strip() and s.split(":",1)[0].strip() not in STYLE]
        rows.append([node.tag,keep,inline])
        if node.get("id") not in replaced:
            for child in node:
                visit(child)
        rows.append(None)
    visit(root)
    return hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()


def apply_style(node, style):
    for name, val in style.items():
        if name in ("rx","ry") and node.tag != SVG+"rect":
            raise ValueError("Do not alter ellipse radii through style")
        if name not in STYLE:
            raise ValueError(f"Unapproved style attribute {name}")
        node.set(name, str(val))
    old = node.get("style", "")
    if old:
        retained = [part for part in old.split(";") if part and part.split(":",1)[0].strip() not in style]
        node.set("style", ";".join(retained))


def symbol(file, box, prefix):
    asset = copy.deepcopy(read_svg(file).getroot())
    if not asset.get("viewBox"):
        raise ValueError("Asset requires a viewBox")
    if asset.find(".//"+SVG+"style") is not None:
        raise ValueError("Inline CSS in the asset before reusing it")
    names = {el.get("id"): prefix+"-"+el.get("id") for el in asset.iter() if el.get("id")}
    for el in asset.iter():
        for key, val in list(el.attrib.items()):
            if key == "id":
                el.set(key, names[val])
            elif key.endswith("href") and val.startswith("#"):
                el.set(key, "#"+names[val[1:]])
            else:
                el.set(key, re.sub(r"url\(#([^)]+)\)", lambda m: "url(#"+names[m[1]]+")", val))
    vx,vy,vw,vh = map(float,re.split(r"[\s,]+",asset.get("viewBox").strip()))
    x,y,w,h = box
    if min(w,h,vw,vh) <= 0:
        raise ValueError("Invalid asset box or viewBox")
    scale = min(w/vw,h/vh)
    dx = x + (w-vw*scale)/2 - vx*scale
    dy = y + (h-vh*scale)/2 - vy*scale
    asset.tag = SVG+"g"
    for key in ("width","height","x","y","viewBox","preserveAspectRatio"):
        asset.attrib.pop(key,None)
    wrapper = ET.Element(SVG+"g",{"transform":f"translate({dx} {dy}) scale({scale})"})
    wrapper.append(asset)
    return wrapper


def preview(svg, png):
    try:
        import cairosvg
        cairosvg.svg2png(url=str(svg), write_to=str(png), scale=2)
        return "CairoSVG"
    except (ImportError, OSError):
        try:
            import pymupdf as pdf
        except ImportError:
            import fitz as pdf
        with pdf.open(stream=svg.read_bytes(), filetype="svg") as doc:
            doc[0].get_pixmap(matrix=pdf.Matrix(2,2), alpha=True).save(str(png))
        return "MuPDF"


def build(plan, out):
    spec = json.loads(plan.read_text(encoding="utf-8-sig"))
    base = plan.parent
    out.mkdir(parents=True, exist_ok=True)
    records, written = [], set()
    terms = {}
    if spec.get("terms_csv"):
        with (base/spec["terms_csv"]).open(encoding="utf-8-sig",newline="") as stream:
            for row in csv.DictReader(stream):
                key=(row["file"],row["id"])
                if key in terms or not row["original"] or not row["replacement"]:
                    raise ValueError("Ambiguous term replacement. Check file, id and literal text")
                terms[key]={k:row[k] for k in ("original","replacement")}
    if spec.get("roles_file"):
        if "roles" in spec:
            raise ValueError("Choose a single source of role definitions")
        spec["roles"]=json.loads((base/spec["roles_file"]).read_text(encoding="utf-8-sig"))
    used_terms=set()
    plans = {str((base/p["file"]).resolve()) for p in spec["panels"]}
    for panel in spec["panels"]:
        source = base/panel["file"]
        name = panel["output"]
        if Path(name).name != name or not name.endswith(".svg") or name in written:
            raise ValueError(f"Use a unique simple SVG filename: {name}")
        written.add(name)
        tree = read_svg(source)
        root = tree.getroot()
        binding = []
        keys = [item["id"] for item in panel["bindings"]]
        if len(keys) != len(set(keys)):
            raise ValueError("A node may have only one role per panel")
        replaced = {b["id"] for b in panel["bindings"] if "asset" in spec["roles"][b["role"]]}
        fingerprint = geometry(root,replaced)
        usage = Counter(b["role"] for b in panel["bindings"])
        for role,n in panel.get("expected_roles",{}).items():
            if usage[role] != n:
                raise ValueError(f"Check count for role {role} in {name}")
        before = [s.text for s in tree.iter() if s.tag in (SVG+"text", SVG+"tspan")]
        for item in panel["bindings"]:
            key=(panel["file"],item["id"])
            if key in terms:
                if "replacement" in item and (item["replacement"]!=terms[key]["replacement"] or
                                               item.get("original")!=terms[key]["original"]):
                    raise ValueError("Inconsistent inline and CSV wording")
                item={**item,**terms[key]}
                used_terms.add(key)
            matches = [s for s in root.iter() if s.get("id") == item["id"]]
            if len(matches) != 1:
                raise ValueError(f"Expected a single node for {item['id']}")
            node = matches[0]
            role = spec["roles"][item["role"]]
            apply_style(node, role.get("style", {}))
            record = dict(item)
            if "asset" in role:
                if node.tag != SVG+"g" or any(c.tag in (SVG+"text",SVG+"tspan")
                       or any(k.startswith("marker-") for k in c.attrib)
                       or (c is not node and c.get("id") in keys) for c in node.iter()):
                    raise ValueError("Only replace an isolated, unlabeled icon group")
                path = base/role["asset"]
                if any(e.tag in (SVG+"text",SVG+"tspan") for e in read_svg(path).iter()):
                    raise ValueError("Use a label-free symbol and bind wording separately")
                for child in list(node):
                    node.remove(child)
                node.append(symbol(path, item["box"], "asset-"+item["id"]))
                record["asset_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            if "replacement" in item:
                if len(node) or node.tag not in (SVG+"text",SVG+"tspan") or node.text != item["original"]:
                    raise ValueError("Check literal term and select a leaf text or tspan")
                node.text = item["replacement"]
            binding.append(record)
        ids = [s.get("id") for s in root.iter() if s.get("id")]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate SVG identifiers")
        target = out/name
        if str(target.resolve()) in plans:
            raise ValueError("Choose a separate output directory")
        tree.write(target,encoding="utf-8",xml_declaration=True)
        saved = read_svg(target)
        if geometry(saved.getroot(),replaced) != fingerprint:
            raise ValueError("Geometry outside the approved icons changed")
        after = [s.text for s in saved.iter() if s.tag in (SVG+"text",SVG+"tspan")]
        engine = preview(target, target.with_suffix(".png"))
        records.append({"panel":name,"source":panel["file"],"source_sha256":hashlib.sha256(source.read_bytes()).hexdigest(),
                        "renderer":engine,"original_text":before,"output_text":after,"bindings":binding,
                        "role_counts":dict(usage), "geometry_sha256":fingerprint,
                        "excluded_icon_interiors":sorted(replaced), "output_sha256":hashlib.sha256(target.read_bytes()).hexdigest()})
    if used_terms!=set(terms):
        raise ValueError(f"Term targets missing from bindings: {sorted(set(terms)-used_terms)}")
    result = {"roles":spec["roles"], "panels":records,"terms_applied":len(used_terms),
              "role_counts":dict(sum((Counter(r["role_counts"]) for r in records),Counter()))}
    (out/"asset-map.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    (out/"style.json").write_text(json.dumps(spec["roles"],ensure_ascii=False,indent=2),encoding="utf-8")
    print("Rendered panels",list(sorted(written)))


if __name__ == "__main__":
    build(*map(Path,sys.argv[1:]))
