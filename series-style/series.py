"""Apply verified SVG roles with a reusable style and an explicit per-panel binding table."""
import copy
import csv
import hashlib
import math
import json
import re
import tempfile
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


def local_styles(root):
    """Expand simple static selectors in cascade order, leaving inheritance in place."""
    allowed=STYLE|{"opacity","fill-opacity","stroke-opacity","stroke-dasharray","text-anchor","color"}
    def declarations(text):
        items={}
        for item in text.split(";"):
            if not item.strip():
                continue
            prop,sep,val=item.partition(":")
            prop,val=prop.strip(),val.strip()
            if (not sep or prop not in allowed or not val or any(c in val for c in "!@{}\\")
                    or "var(" in val.lower() or "url(" in val.lower()):
                raise ValueError("Unsupported CSS property or value. Resolve it in the source editor first.")
            items[prop]=val
        return items
    parents={child:parent for parent in root.iter() for child in parent}
    rules=[]
    for sheet in list(root.iter(SVG+"style")):
        css=re.sub(r"/\*.*?\*/","",sheet.text or "",flags=re.S).strip()
        if sheet.get("media") or sheet.get("type","text/css")!="text/css" or list(sheet):
            raise ValueError("Only unconditional static stylesheets are supported")
        while css:
            match=re.match(r"([^{}]+)\{([^{}]*)\}",css)
            if not match:
                raise ValueError("Malformed CSS or at-rule")
            style=declarations(match[2])
            for raw in match[1].split(","):
                selector=raw.strip()
                if not re.fullmatch(r"(?:[.#])?[A-Za-z_][A-Za-z0-9_-]*",selector):
                    raise ValueError("Use simple tag, .class or #id selectors")
                specificity={"#":3,".":2}.get(selector[0],1)
                rules.append((specificity,selector,style))
            css=css[match.end():].strip()
        parents[sheet].remove(sheet)
    ordered=sorted(rules,key=lambda rule:rule[0])
    for e in root.iter():
        selectors={e.tag.split("}")[-1],"#"+e.get("id","")}
        selectors.update("."+s for s in e.get("class","").split())
        result={}
        for _,sel,decl in ordered:
            if sel in selectors:
                result.update(decl)
        result.update(declarations(e.attrib.pop("style","")))
        for key,value in result.items():
            e.set(key,value)
    return len(rules)


def inspect_svg(source,workcopy,inventory,inline=False):
    """Name selectable parts on an editable copy, without guessing their scientific roles."""
    if len({source.resolve(),workcopy.resolve(),inventory.resolve()})!=3:
        raise ValueError("Choose separate source, working SVG and inventory paths")
    tree=read_svg(source)
    root=tree.getroot()
    resolved=local_styles(root) if inline else None
    taken={e.get("id") for e in root.iter() if e.get("id")}
    parts=[]
    tags={"g","rect","circle","ellipse","image","line","polyline","polygon","path","use","text","tspan"}
    def visit(node,parent=None):
        tag=node.tag.split("}")[-1]
        if tag in ("defs","symbol","clipPath","mask","marker","pattern"):
            return
        if tag in tags:
            key=node.get("id")
            generated=not key
            if generated:
                key=f"part-{len(parts)+1}"
                while key in taken:
                    key+="-local"
                node.set("id",key)
                taken.add(key)
            record={"id":key,"parent":parent,"generated_id":generated,"type":tag,
                    "attributes":{k:v for k,v in node.attrib.items() if not k.endswith("href")},
                    "wording":"".join(node.itertext()) if tag in ("text","tspan") else None}
            parts.append(record)
            parent=key
        for child in node:
            visit(child,parent)
    visit(root)
    if workcopy.exists() or inventory.exists():
        raise FileExistsError("Keep reviewed files. Use new inspection output paths")
    workcopy.parent.mkdir(exist_ok=True,parents=True)
    inventory.parent.mkdir(exist_ok=True,parents=True)
    check={}
    if inline:
        from PIL import Image,ImageChops
        with tempfile.TemporaryDirectory() as d:
            temp=Path(d)
            copyfile=temp/"expanded.svg"
            tree.write(copyfile,encoding="utf-8",xml_declaration=True)
            engine=preview(source,temp/"a.png")
            if engine=="MuPDF" or preview(copyfile,temp/"b.png")!=engine:
                raise ValueError("Use resvg-py or CairoSVG for CSS comparison")
            with Image.open(temp/"a.png") as a,Image.open(temp/"b.png") as b:
                if (a.size!=b.size or any(ch.getbbox() for ch in
                        ImageChops.difference(a.convert("RGBA"),b.convert("RGBA")).split())):
                    raise ValueError("CSS expansion changed rendered pixels. Check unsupported styling.")
                check={"expanded_selectors":resolved,"engine":engine,"equal_rgba":True,"pixels":list(a.size)}
    tree.write(workcopy,encoding="utf-8",xml_declaration=True)
    inventory.write_text(json.dumps({**check,"source":source.name,"original_sha256":hashlib.sha256(source.read_bytes()).hexdigest(),
        "viewBox":root.get("viewBox"),"working_svg":workcopy.name,"parts":parts},
        ensure_ascii=False,indent=2),encoding="utf-8")
    print("Inventory",len(parts),"items. Check inherited styles and group transforms before binding.")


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
                el.set(key, re.sub(r"""url\(\s*['"]?#([^'"\s)]+)['"]?\s*\)""", lambda m: "url(#"+names[m[1]]+")", val))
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
        import resvg_py
    except (ImportError,OSError):
        pass
    else:
        png.write_bytes(resvg_py.svg_to_bytes(svg_path=str(svg),zoom=2.0,dpi=96.0))
        return "resvg-py"
    try:
        import cairosvg
        cairosvg.svg2png(url=str(svg), write_to=str(png), scale=2)
        return "CairoSVG"
    except (ImportError, OSError):
        if any(e.tag in (SVG+"linearGradient",SVG+"radialGradient",SVG+"pattern",SVG+"filter",SVG+"mask")
               for e in read_svg(svg).iter()):
            raise ValueError("Complex paint needs a compatible renderer. Install resvg-py or render in a verified SVG editor")
        try:
            import pymupdf as pdf
        except ImportError:
            import fitz as pdf
        with pdf.open(stream=svg.read_bytes(), filetype="svg") as doc:
            doc[0].get_pixmap(matrix=pdf.Matrix(2,2), alpha=True).save(str(png))
        return "MuPDF"


def lock_nodes(root,protected,edited=()):
    """Include parents because inherited paint can change an untouched child."""
    index={el.get("id"):el for el in root.iter() if el.get("id")}
    parents={e:g for g in root.iter() for e in g}
    result={}
    for key in protected:
        if key not in index:
            raise ValueError(f"Protected node missing: {key}")
        node=index[key]
        ancestors=[]
        parent=parents.get(node)
        while parent is not None:
            ancestors.append(parent)
            parent=parents.get(parent)
        if any(e.get("id") in edited for e in [*node.iter(),*ancestors]):
            raise ValueError(f"Binding edits protected node or ancestor: {key}")
        h=hashlib.sha256(ET.tostring(node,encoding="utf-8"))
        h.update(json.dumps([e.attrib for e in ancestors],sort_keys=True).encode())
        result[key]=h.hexdigest()
    return result


def check_inheritance(root,binds,roles):
    """Check presentation attributes and inline styles in static SVG groups."""
    by_id={e.get("id"):e for e in root.iter() if e.get("id")}
    records=[]
    for item in binds:
        role=roles[item["role"]]
        keys=role.get("verify_descendants",[])
        if not keys:
            continue
        if (not isinstance(keys,list) or not set(keys)<=role.get("style",{}).keys()
                or set(keys)&{"rx","ry"} or root.find(".//"+SVG+"style") is not None):
            raise ValueError("Use inherited role properties and inline CSS before verifying descendants")
        expected={k:str(role["style"][k]).strip() for k in keys}
        count=Counter()
        def visit(node,parent):
            tag=node.tag.rsplit("}",1)[-1]
            if tag in ("defs","title","desc","metadata","clipPath","mask","marker","pattern"):
                return
            if tag in ("use","image","symbol"):
                raise ValueError(f"Inspect referenced content in {item['id']} separately")
            inline={key.strip():value.strip() for text in node.get("style","").split(";") if ":" in text
                    for key,value in [text.split(":",1)]}
            current={}
            for key,val in expected.items():
                actual=inline.get(key,node.get(key,"inherit")).strip()
                if actual=="inherit":actual=parent.get(key)
                current[key]=actual
                if tag in ("svg","g","a") or (tag=="text" and not (node.text or "").strip() and len(node)):
                    continue
                if (key.startswith("font-") or key=="letter-spacing") and tag not in ("text","tspan","textPath"):
                    continue
                if key=="fill" and tag=="line":
                    continue
                if actual!=val:
                    raise ValueError(f"Child style override in {item['id']}, {node.get('id',tag)}, {key}={actual}")
                count[key]+=1
            for child in node:
                visit(child,current)
        visit(by_id[item["id"]],{})
        if any(count[k]==0 for k in expected):
            raise ValueError(f"No applicable children for role {item['role']}")
        records.append({"id":item["id"],"role":item["role"],"matched":dict(count),"expected":expected})
    return records


def check_swatches(png, samples):
    if not samples:
        return []
    from PIL import Image,ImageColor
    result=[]
    with Image.open(png) as image:
        rgba=image.convert("RGBA")
        for sample in samples:
            x,y=sample["point"]
            tolerance=sample.get("tolerance",0)
            if not (0<=x<1 and 0<=y<1 and 0<=tolerance<=255):
                raise ValueError("Use normalized sample points and an 8-bit channel tolerance")
            actual=rgba.getpixel((int(x*rgba.width),int(y*rgba.height)))
            expected=ImageColor.getcolor(sample["color"],"RGBA")
            if max(abs(a-b) for a,b in zip(actual,expected))>tolerance:
                raise ValueError(f"Verify visible color at {x},{y} in {png.name}: {actual} vs {expected}")
            result.append({**sample,"observed_rgba":actual})
    return result


def compare_pixels(source, png, boxes):
    if not boxes:
        return []
    import tempfile,math
    from PIL import Image,ImageChops
    with tempfile.TemporaryDirectory() as tmp:
        original=Path(tmp)/"before.png"
        preview(source,original)
        with Image.open(original) as x, Image.open(png) as y:
            if x.size!=y.size:
                raise ValueError("Rendered canvas size changed")
            checks=[]
            for box in boxes:
                l,t,r,b=box
                if not (0<=l<r<=1 and 0<=t<b<=1):
                    raise ValueError("Use normalized left, top, right, bottom for protected areas")
                crop=math.floor(l*x.width),math.floor(t*x.height),math.ceil(r*x.width),math.ceil(b*x.height)
                a=x.crop(crop).convert("RGBA")
                z=y.crop(crop).convert("RGBA")
                if any(band.getbbox() for band in ImageChops.difference(a,z).split()):
                    raise ValueError(f"Changed protected pixels at {box}")
                checks.append({"box":box,"pixel_box":crop,"rgba_sha256":hashlib.sha256(a.tobytes()).hexdigest()})
    return checks


def plan_stages(root,panel,stages):
    """Only use explicit stage codes on the source. Never infer semantics from color."""
    items=panel.setdefault("bindings",[])
    if not panel.get("stage_attribute"):
        return
    attr=panel["stage_attribute"]
    if not re.fullmatch(r"data-[\w-]+",attr):
        raise ValueError("Specify an approved data-* stage attribute")
    manual={item['id']:item for item in items}
    def visit(node):
        if node.tag in (SVG+'defs',SVG+'marker',SVG+'clipPath',SVG+'symbol',SVG+'mask',SVG+'pattern'):
            return
        if attr in node.attrib:
            key=node.get("id")
            code=node.get(attr)
            if not key or code not in stages:
                raise ValueError(f"Inspect missing id or unknown stage {code} before reuse")
            if key in manual:
                item=manual[key]
                if item.get('stage',code)!=code:
                    raise ValueError(f"Stage attribution conflicts with approved binding for {key}")
            else:
                item={"id":key}
                items.append(item)
            item["stage"]=code
            if "data-box" in node.attrib:
                box=[float(t) for t in re.split(r"[\s,]+",node.get("data-box").strip())]
                if (len(box)!=4 or not all(map(math.isfinite,box)) or min(box[2:])<=0 or item.get("box",box)!=box):
                    raise ValueError(f"Check {key} icon bounds")
                item["box"]=box
        for child in node:
            visit(child)
    visit(root)
    if not items:
        raise ValueError("No stage annotations found")


def flow_check(root,panel):
    """Verify each specified directed connector in a common SVG coordinate system."""
    nodes={el.get("id"):el for el in root.iter() if el.get("id")}
    parent={el:p for p in root.iter() for el in p}
    evidence=[]
    seen=set()
    def find(key):
        if key not in nodes:
            raise ValueError(f"Missing flow element {key}")
        n=nodes[key]
        while n is not root:
            if n.get("transform") or "transform" in n.get("style","") or n.tag==SVG+"svg":
                raise ValueError("Compare flow with untransformed elements only")
            n=parent[n]
        return nodes[key]
    def box(key):
        n=find(key)
        if n.tag==SVG+"rect":
            bounds=[float(n.get(k,"0")) for k in ("x","y","width","height")]
        elif n.tag==SVG+"g" and n.get("data-box"):
            bounds=list(map(float,re.split(r"[\s,]+",n.get("data-box").strip())))
        else:
            raise ValueError("Flow nodes require rect or a group with verified data-box")
        if len(bounds)!=4 or not all(map(math.isfinite,bounds)) or min(bounds[2:])<=0:
            raise ValueError("Invalid flow node geometry")
        return bounds
    def gap(a,b,bb):
        x,y,w,h=bb
        return math.hypot(max(x-a,0,a-x-w),max(y-b,0,b-y-h))
    for rule in panel.get("flow",[]):
        line=find(rule["id"])
        if line in seen or line.tag!=SVG+"line" or rule["from"]==rule["to"]:
            raise ValueError("Use each straight connector once, between distinct nodes")
        seen.add(line)
        values=[float(line.get(k,"0")) for k in ("x1","y1","x2","y2")]
        x1,y1,x2,y2=values
        pad=float(rule.get("tolerance",1))
        a,b=box(rule["from"]),box(rule["to"])
        marker=line.get("marker-end")
        if not all(map(math.isfinite,values+[pad])) or pad<0 or not marker or line.get('marker-start') or (
                "marker" in line.get("style","") or marker!="url(#"+rule["marker"]+")" or
                find(rule["marker"]).tag!=SVG+"marker" or max(gap(x1,y1,a),gap(x2,y2,b))>pad
                or gap(x1,y1,b)<=pad or gap(x2,y2,a)<=pad):
            raise ValueError(f"Check flow direction, attachment or arrowhead at {rule['id']}")
        evidence.append(dict(rule,coordinates=values,start_box=a,end_box=b))
    return evidence


def bind_selectors(root, panel, selectors):
    """Match stable semantic annotations, not colors or visual guesses."""
    if not selectors:
        return []
    if not isinstance(selectors,dict) or set(panel.get("counts",{}))!=set(selectors):
        raise ValueError("For every selector supply an expected count, including absent roles")
    if panel.get("stage_attribute"):
        raise ValueError("Use selectors or stage_attribute, not both")
    nodes=[]
    def visible(e):
        if e.tag in {SVG+t for t in ("defs","marker","clipPath","mask","pattern","symbol")}:
            return
        if e is not root:
            nodes.append(e)
        for child in e:
            visible(child)
    visible(root)
    bindings=panel.setdefault("bindings",[])
    assigned={b["id"] for b in bindings}
    matched=[]
    for name,s in selectors.items():
        attr=s["attribute"]
        if not (attr in ("class","id") or re.fullmatch(r"data-[a-zA-Z0-9_-]+",attr)):
            raise ValueError("Use an approved class, ID or data attribute")
        if len({"role","stage"}&set(s))!=1 or not s.get("value") or not s.get("tag"):
            raise ValueError("Selector needs a tag, literal value and exactly one role or stage")
        ids=[]
        for e in nodes:
            value=e.get(attr,"")
            matches=s["value"] in value.split() if attr=="class" else s["value"]==value
            if not matches or e.tag!=SVG+s["tag"]:
                continue
            key=e.get("id")
            if not key or key in assigned:
                raise ValueError(f"Missing or double-bound ID in selector {name}. Inspect a named working copy.")
            item={k:s[k] for k in ("role","stage") if k in s}
            item["id"]=key
            if key in panel.get("boxes",{}):
                item["box"]=panel["boxes"][key]
            elif e.get("data-box"):
                item["box"]=[float(v) for v in re.split(r"[\s,]+",e.get("data-box").strip())]
            if "box" in item:
                box=item["box"]
                if len(box)!=4 or not all(map(math.isfinite,box)) or min(box[2:])<=0:
                    raise ValueError(f"Check asset bounds for {key}")
            assigned.add(key)
            ids.append(key)
            bindings.append(item)
        wanted=panel["counts"][name]
        if type(wanted)!=int or len(ids)!=wanted:
            raise ValueError(f"Selector {name} in {panel['file']} matched {ids}, expected {wanted}")
        matched.append({"selector":name,"ids":ids,"count":len(ids)})
    if set(panel.get("boxes",{}))-{k for r in matched for k in r["ids"]}:
        raise ValueError("Review unmatched boxes")
    return matched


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
    asset_base=base
    if "series_file" in spec:
        if set(spec)&{"roles","roles_file","stages","selectors"}:
            raise ValueError("Do not override approved series definitions")
        file=base/spec["series_file"]
        bundle=json.loads(file.read_text(encoding="utf-8-sig"))
        spec["roles"],spec["stages"]=bundle["roles"],bundle["stages"]
        spec["selectors"]=bundle.get("selectors",{})
        asset_base=file.parent
    if spec.get("roles_file"):
        if "roles" in spec:
            raise ValueError("Choose a single source of role definitions")
        spec["roles"]=json.loads((base/spec["roles_file"]).read_text(encoding="utf-8-sig"))
        if spec.get("relative_to_style"):
            asset_base=(base/spec["roles_file"]).parent
    if spec.get("pack_assets"):
        for role in spec["roles"].values():
            if "asset" not in role:
                continue
            src=asset_base/role["asset"]
            read_svg(src)
            blob=src.read_bytes()
            sha=hashlib.sha256(blob).hexdigest()
            if role.get("asset_sha256",sha)!=sha:
                raise ValueError("Source asset changed before packing")
            rel="assets/"+sha+".svg"
            target=out/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists() and target.read_bytes()!=blob:
                raise ValueError("Pack destination contains a conflicting icon")
            if not target.exists():
                target.write_bytes(blob)
            role.update(asset=rel,asset_sha256=sha)
        asset_base=out
    used_terms=set()
    plans = {str((base/p["file"]).resolve()) for p in spec["panels"]}
    stages=spec.get("stages",{})
    if not isinstance(stages,dict) or any(v not in spec["roles"] for v in stages.values()):
        raise ValueError("Map each confirmed stage to one existing role")
    used_stages=set()
    instances=[]
    for panel in spec["panels"]:
        source = base/panel["file"]
        name = panel["output"]
        if Path(name).name != name or not name.endswith(".svg") or name in written:
            raise ValueError(f"Use a unique simple SVG filename: {name}")
        written.add(name)
        tree = read_svg(source)
        root = tree.getroot()
        selected=bind_selectors(root,panel,spec.get("selectors"))
        plan_stages(root,panel,stages)
        flow=flow_check(root,panel)
        binding = []
        for item in panel["bindings"]:
            if "stage" in item:
                stage=item["stage"]
                if stage not in stages or ("role" in item and stages[stage]!=item["role"]):
                    raise ValueError(f"Review stage and role for {item['id']}")
                item["role"]=stages[stage]
                used_stages.add(stage)
        counts=Counter(b["stage"] for b in panel["bindings"] if "stage" in b)
        if "expected_stages" in panel and dict(counts)!=panel["expected_stages"]:
            raise ValueError(f"Stage counts differ in {name}")
        keys = [item["id"] for item in panel["bindings"]]
        if len(keys) != len(set(keys)):
            raise ValueError("A node may have only one role per panel")
        protected=lock_nodes(root,panel.get("protected_ids",[]),keys)
        if "expected_viewbox" in panel:
            actual=[float(x) for x in re.split(r"[\s,]+",root.get("viewBox","").strip()) if x]
            if panel["expected_viewbox"]!=actual:
                raise ValueError(f"Unexpected viewBox in {name}")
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
                if "box" not in item:
                    raise ValueError(f"Supply the confirmed icon box for {item['id']}")
                if node.tag != SVG+"g" or any(c.tag in (SVG+"text",SVG+"tspan")
                       or any(k.startswith("marker-") for k in c.attrib)
                       or (c is not node and c.get("id") in keys) for c in node.iter()):
                    raise ValueError("Only replace an isolated, unlabeled icon group")
                path = asset_base/role["asset"]
                digest=hashlib.sha256(path.read_bytes()).hexdigest()
                if role.get("asset_sha256",digest)!=digest:
                    raise ValueError(f"Source asset changed for role {item['role']}")
                role["asset_sha256"]=digest
                if any(e.tag in (SVG+"text",SVG+"tspan") for e in read_svg(path).iter()):
                    raise ValueError("Use a label-free symbol and bind wording separately")
                for child in list(node):
                    node.remove(child)
                node.append(symbol(path, item["box"], "asset-"+item["id"]))
                record["asset_sha256"] = digest
            if "replacement" in item:
                if len(node) or node.tag not in (SVG+"text",SVG+"tspan") or node.text != item["original"]:
                    raise ValueError("Check literal term and select a leaf text or tspan")
                node.text = item["replacement"]
            binding.append(record)
            if "stage" in item:
                instances.append({"input":panel["file"],"output":name,"stage":item["stage"],"id":item["id"],
                    "role":item["role"],"asset":role.get("asset"),"asset_sha256":record.get("asset_sha256"),
                    "box":item.get("box")})
        ids = [s.get("id") for s in root.iter() if s.get("id")]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate SVG identifiers")
        target = out/name
        if str(target.resolve()) in plans:
            raise ValueError("Choose a separate output directory")
        tree.write(target,encoding="utf-8",xml_declaration=True)
        saved = read_svg(target)
        if flow_check(saved.getroot(),panel)!=flow:
            raise ValueError("Connector mapping changed after styling")
        inheritance=check_inheritance(saved.getroot(),binding,spec["roles"])
        if geometry(saved.getroot(),replaced) != fingerprint:
            raise ValueError("Geometry outside the approved icons changed")
        if lock_nodes(saved.getroot(),protected)!=protected:
            raise ValueError(f"Protected nodes changed in {name}")
        after = [s.text for s in saved.iter() if s.tag in (SVG+"text",SVG+"tspan")]
        engine = preview(target, target.with_suffix(".png"))
        checked=compare_pixels(source,target.with_suffix(".png"),panel.get("protected_boxes",[]))
        swatches=check_swatches(target.with_suffix(".png"),panel.get("samples",[]))
        records.append({"panel":name,"source":panel["file"],"source_sha256":hashlib.sha256(source.read_bytes()).hexdigest(),
                        "protected_nodes":protected,"protected_pixels":checked,"viewBox":root.get("viewBox"),"color_samples":swatches,
                        "renderer":engine,"original_text":before,"output_text":after,"bindings":binding,
                        "verified_inheritance":inheritance,"verified_flow":flow,"matched_selectors":selected,
                        "preview_sha256":hashlib.sha256(target.with_suffix(".png").read_bytes()).hexdigest(),
                        "role_counts":dict(usage),"stage_counts":dict(counts), "geometry_sha256":fingerprint,
                        "excluded_icon_interiors":sorted(replaced), "output_sha256":hashlib.sha256(target.read_bytes()).hexdigest()})
    if used_terms!=set(terms):
        raise ValueError(f"Term targets missing from bindings: {sorted(set(terms)-used_terms)}")
    coverage=[]
    for key,rule in spec.get("required_stages",{}).items():
        if key not in stages:
            raise ValueError(f"Required stage {key} has no assigned role")
        matches=[r for r in instances if r["stage"]==key]
        panels=sorted(set(m["output"] for m in matches))
        n=rule.get("count")
        if not matches or (n is not None and n!=len(matches)) or (
                "panels" in rule and panels!=sorted(rule["panels"])):
            raise ValueError(f"Review stage coverage for {key}: {len(matches)} instances in {panels}")
        if rule.get("asset_required") and any(not m["asset_sha256"] for m in matches):
            raise ValueError(f"Original asset required for {key}")
        coverage.append({"stage":key,"instances":len(matches),"panels":panels,"role":stages[key]})
    result = {"roles":spec["roles"], "panels":records,"terms_applied":len(used_terms),"selectors":spec.get("selectors",{}),
              "checked_stages":coverage,
              "stages":stages,"stage_instances":instances,"unused_stages":sorted(set(stages)-used_stages),
              "role_counts":dict(sum((Counter(r["role_counts"]) for r in records),Counter()))}
    (out/"asset-map.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    (out/"style.json").write_text(json.dumps(spec["roles"],ensure_ascii=False,indent=2),encoding="utf-8")
    if spec.get("pack_assets") or not any("asset" in r for r in spec["roles"].values()):
        (out/"series.json").write_text(json.dumps(dict(roles=spec["roles"],stages=stages,selectors=spec.get("selectors",{})),
            ensure_ascii=False,indent=2),encoding="utf-8")
    print("Rendered panels",list(sorted(written)))


if __name__ == "__main__":
    if sys.argv[1:2] in (["inspect"],["inline"]):
        inspect_svg(*map(Path,sys.argv[2:]),inline=sys.argv[1]=="inline")
    else:
        build(*map(Path,sys.argv[1:]))
