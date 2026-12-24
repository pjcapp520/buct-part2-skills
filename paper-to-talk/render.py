"""Render the actual editable deck. Report missing heading strings, off-page text, fonts and page sizes."""
import argparse
import shutil
import subprocess
import tempfile
import unicodedata
import itertools
import json
import math
import html
from pathlib import Path

try:
    import pymupdf as pdf
except ImportError:
    import fitz as pdf
from deck import digest, inventory, save_json
from paper import literal_hits


def compact(s):
    return "".join(unicodedata.normalize("NFKC", s).split()).casefold()


def overlaps(shapes):
    items = [s for s in shapes if s.get("box") and
             (s.get("text") or "chart" in s or "table" in s or "image_sha256" in s)]
    for a,b in itertools.combinations(items,2):
        x,y,w,h = a["box"]
        l,t,u,v = b["box"]
        area = max(0,min(x+w,l+u)-max(x,l))*max(0,min(y+h,t+v)-max(y,t))
        if area and min(w*h,u*v)>0 and area/min(w*h,u*v)>.02:
            yield {"ids":[a["id"],b["id"]],"fraction_of_smaller":round(area/min(w*h,u*v),4)}


def compare_edit(folder,original,objects,mapping,report):
    from PIL import Image,ImageChops,ImageDraw
    if not mapping or mapping.get("base")!="source":
        raise ValueError("Use --original only for a page-for-page in-place edit")
    changes=json.loads((folder/"changes.json").read_text(encoding="utf-8"))
    pages=[]
    with pdf.open(original) as doc:
        if len(doc)!=len(report["pages"]):
            raise ValueError("Original and revised PDF have different page counts")
        for j,page in enumerate(doc):
            pix=page.get_pixmap(matrix=pdf.Matrix(1.6,1.6),alpha=False)
            old=Image.frombytes("RGB",(pix.width,pix.height),pix.samples)
            with Image.open(folder/report["pages"][j]["preview"]) as saved:
                new=saved.convert("RGB")
            if old.size!=new.size:
                raise ValueError(f"Original page size changed at {j+1}")
            diff=ImageChops.difference(old,new)
            r,g,b=diff.split()
            delta=ImageChops.lighter(r,ImageChops.lighter(g,b))
            mask=Image.new("L",old.size)
            draw=ImageDraw.Draw(mask)
            shapes={o["id"]:o for o in objects["slides"][j]["objects"]}
            boxes=[]
            for edit in changes[j]["changes"]:
                here=shapes.get(edit["id"],{}).get("box")
                before=edit["diff"].get("box",{}).get("before",here)
                for box in (before,here):
                    if not box or box in boxes: continue
                    boxes.append(box)
                    x,y,w,h=box
                    draw.rectangle((math.floor(x*old.width)-2,math.floor(y*old.height)-2,
                                  math.ceil((x+w)*old.width)+2,math.ceil((y+h)*old.height)+2),fill=255)
            outside=ImageChops.subtract(delta,mask)
            pages.append({"page":j+1,"boxes":boxes,"changed_pixels":sum(delta.histogram()[1:]),
                          "outside_changed":sum(outside.histogram()[1:]),"outside_bbox_px":outside.getbbox()})
            if outside.getbbox():
                outside.point(lambda v:255 if v else 0).save(folder/f"review-diff-{j+1:02}.png")
    save_json(folder/"visual-changes.json",{"baseline_pdf_sha256":digest(original.read_bytes()),
              "revised_pdf_sha256":report["pdf_sha256"],"pages":pages})
    return [item["page"] for item in pages if item["outside_changed"]]


def handout(folder,mapping,report):
    def escaped(v): return html.escape(str(v))
    evidence=json.loads((folder/"evidence.json").read_text(encoding="utf-8"))
    body=['<!doctype html><html lang="zh"><meta charset="utf-8"><title>逐页讲稿与证据</title>',
          '<meta name="viewport" content="width=device-width,initial-scale=1">',
          '<style>body{font:16px/1.6 system-ui;color:#152e42;max-width:1100px;margin:auto;padding:2em}'
          'article{border-top:2px solid #285a69;margin:1em 0 3em;break-inside:avoid}img{width:100%;height:auto}'
          'section{display:grid;grid-template-columns:1.35fr 1fr;gap:1.5em}p{white-space:pre-wrap;margin:0 0 1em}'
          'li{overflow-wrap:anywhere;font-size:.9em}b{color:#176353}@media(max-width:780px){section{display:block}}'
          '@media print{article{break-after:page}}</style>',
          f'<h1>{escaped(mapping["audience"])} · {mapping["seconds"]} s</h1>']
    elapsed=0
    for slide,check in zip(mapping["pages"],report["pages"],strict=True):
        n=slide["page"]
        end=elapsed+slide["seconds"]
        body.append(f'<article id="p{n}"><h2>{n}　{escaped(slide["claim"])}</h2>'
                    f'<section><img src="{escaped(check["preview"])}" alt="第 {n} 页实际导出"><div>'
                    f'<b>讲稿　{elapsed}–{end} s</b><p>{escaped(slide["notes"])}</p>'
                    f'<b>适用范围与不确定性</b><p>{escaped(slide["uncertainty"])}</p></div></section>'
                    '<h3>来源与核验状态</h3><ul>')
        elapsed=end
        for ev in [e for e in evidence if e["slide"]==n]:
            location="全页" if ev["shape_id"] is None else "对象 "+str(ev["shape_id"])
            value=ev["source"] if isinstance(ev["source"],str) else json.dumps(ev["source"],ensure_ascii=False)
            body.append(f'<li>{location} · {escaped(ev["status"])} · {escaped(value)}</li>')
        body.append("</ul></article>")
    (folder/"slide-review.html").write_text("\n".join(body)+"</html>",encoding="utf-8")


def slot_review(page,objects,rules):
    """Measure rendered placeholder typography, including inherited or auto-fitted sizes."""
    measured=[]
    for rule in rules:
        slot=rule["slot"]
        if set(rule)-{"slot","min_pt","max_pt","fonts","colors","max_lines"} or type(slot)!=int:
            raise ValueError("Check slot_typography constraints")
        targets=[s for s in objects if s.get("idx")==slot and s.get("box") and s.get("text","").strip()]
        if len(targets)!=1:
            raise ValueError(f"Page {page.number+1} needs one populated text placeholder {slot}")
        shape=targets[0]
        x,y,w,h=shape["box"]
        clip=pdf.Rect(x*page.rect.width-3,y*page.rect.height-3,
                      (x+w)*page.rect.width+3,(y+h)*page.rect.height+3)
        lines=[line for b in page.get_text("dict",clip=clip,flags=0)["blocks"] for line in b.get("lines",[])
               if any(s["text"].strip() for s in line["spans"])]
        runs=[s for line in lines for s in line["spans"] if s["text"].strip()]
        fonts=sorted({s["font"].split("+")[-1] for s in runs})
        sizes=sorted({round(s["size"],2) for s in runs})
        colors=sorted({f"#{s['color']:06X}" for s in runs})
        normalized=lambda t:"".join(unicodedata.normalize("NFC",t).split())
        issues=[]
        if not runs or normalized("".join(s["text"] for s in runs))!=normalized(shape["text"]):
            issues.append("missing, clipped or additional text")
        if any(sz<rule.get("min_pt",0) or sz>rule.get("max_pt",10000) for sz in sizes):
            issues.append("font size")
        if "fonts" in rule and set(fonts)-set(rule["fonts"]):
            issues.append("font substitution")
        if "colors" in rule and set(colors)-{v.upper() for v in rule["colors"]}:
            issues.append("text color")
        if len(lines)>rule.get("max_lines",len(lines)):
            issues.append("line count")
        measured.append(dict(slot=slot,id=shape["id"],fonts=fonts,sizes_pt=sizes,
                             colors=colors,lines=len(lines),issues=issues))
    return measured


def review(folder, external=None, original=None):
    deck = folder / "presentation.pptx"
    objects = inventory(deck)
    ledger = folder / "content-map.json"
    mapping=json.loads(ledger.read_text(encoding="utf-8")) if ledger.is_file() else None
    if mapping and mapping["deck_sha256"]!=objects["sha256"]:
        raise ValueError("Slide file changed after evidence binding. Rebuild the map before rendering.")
    target = folder / "presentation.pdf"
    if original and original.resolve()==target.resolve():
        raise ValueError("Supply the original export separately")
    if external:
        if not external.is_file():
            raise FileNotFoundError(external)
        if external.resolve() != target.resolve():
            shutil.copyfile(external, target)
        engine = "external export supplied by caller; verify provenance"
    else:
        binary = shutil.which("soffice") or shutil.which("libreoffice")
        if not binary:
            raise FileNotFoundError("LibreOffice unavailable. Supply an actual export via --pdf.")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            engine = subprocess.check_output([binary, "--version"], text=True, timeout=15).strip()
            subprocess.run([binary, f"-env:UserInstallation={(path / 'profile').as_uri()}",
                            "--headless", "--convert-to", "pdf", "--outdir", tmp, str(deck.resolve())],
                           check=True, timeout=140, capture_output=True)
            shutil.copyfile(path / "presentation.pdf", target)
    report = {"engine": engine, "deck_sha256": objects["sha256"], "pdf_sha256": digest(target.read_bytes()),
              "pages": []}
    expected = objects["size_emu"]
    failures=[]
    titles=[]
    for slide in objects["slides"]:
        titles.append(next((compact(s["text"]) for s in slide["objects"]
                       if "TITLE" in s.get("placeholder","") and "SUBTITLE" not in s.get("placeholder","")
                       and s.get("text")),""))
    with pdf.open(target) as doc:
        if len(doc) != len(objects["slides"]):
            raise ValueError(f"Export has {len(doc)} pages, expected {len(objects['slides'])}")
        for i, page in enumerate(doc):
            preview = folder / f"slide-{i+1:02}.png"
            page.get_pixmap(matrix=pdf.Matrix(1.6, 1.6), alpha=False).save(str(preview))
            body = page.get_text()
            normalized=compact(body)
            title=titles[i]
            misplaced=[j+1 for j,h in enumerate(titles) if j!=i and h!=title and len(h)>=8 and h in normalized]
            if title and title not in normalized and misplaced:
                raise ValueError(f"Check PDF page order at page {i+1}. Possible source slides {misplaced}")
            # NFC preserves case, sub/superscripts and units. Ignore only layout whitespace.
            plan=mapping["pages"][i] if mapping else {}
            missing=[s for s in plan.get("must_show",[]) if not literal_hits(body,s)]
            stale=[s for s in plan.get("must_not_show",[]) if literal_hits(body,s)]
            slots=slot_review(page,objects["slides"][i]["objects"],plan.get("slot_typography",[]))
            proofs=[]
            for proof in (mapping or {}).get("claim_trace",[]):
                if proof["page"]!=i+1:
                    continue
                x,y,w,h=proof["box"]
                region=pdf.Rect(x*page.rect.width-3,y*page.rect.height-3,
                                (x+w)*page.rect.width+3,(y+h)*page.rect.height+3)
                visible=bool(literal_hits(page.get_text(clip=region),proof["literal"]))
                proofs.append(dict(shape_id=proof["shape_id"],literal=proof["literal"],visible=visible))
                if not visible:
                    failures.append(dict(page=i+1,missing_in_target=proof["literal"],shape_id=proof["shape_id"]))
            for measurement in slots:
                if measurement["issues"]:
                    failures.append({"page":i+1,"slot_typography":measurement})
            if missing or stale:
                failures.append({"page":i+1,"missing":missing,"stale":stale})
            spans = [s for block in page.get_text("dict",flags=0)["blocks"]
                     for line in block.get("lines",[]) for s in line["spans"] if s["text"].strip()]
            tiny = [list(s["bbox"]) for s in spans if s["size"]<12]
            bounds = [list(s["bbox"]) for s in spans if not page.rect.contains(pdf.Rect(s["bbox"]))]
            absent, outside = [], []
            missing_cells = []
            position_checks=[]
            for shape in objects["slides"][i]["objects"]:
                if shape.get("text") and compact(shape["text"]) not in compact(body):
                    absent.append(shape["id"])
                if shape.get("box"):
                    x, y, w, h = shape["box"]
                    if shape.get("text") and shape.get("text").strip():
                        clip=pdf.Rect(x*page.rect.width-3,y*page.rect.height-3,
                                      (x+w)*page.rect.width+3,(y+h)*page.rect.height+3)
                        if compact(shape["text"]) not in compact(page.get_text(clip=clip)):
                            position_checks.append(shape["id"])
                    if min(x, y) < -.001 or max(x+w, y+h) > 1.001:
                        outside.append(shape["id"])
                for r,row in enumerate(shape.get("table",[])):
                    for c,cell in enumerate(row):
                        if cell and compact(cell) not in compact(body):
                            missing_cells.append([shape["id"],r,c])
            report["pages"].append({"page": i+1, "preview": preview.name,
                "missing_phrases":missing,"forbidden_phrases":stale,
                "check_text_position_ids":position_checks,
                "title_matches_pdf":title in normalized if title else None,
                "preview_sha256":digest(preview.read_bytes()),"verify_table_cells":missing_cells,
                "review_overlaps":list(overlaps(objects["slides"][i]["objects"])),
                "small_text_under_12pt":tiny,"text_outside_page":bounds,"slot_typography":slots,"claims":proofs,
                "has_notes":bool(objects["slides"][i]["notes"].strip()),
                "font_names": sorted({f[3] for f in page.get_fonts()}),
                "verify_text_ids": absent, "off_slide_ids": outside,
                "replacement_character": "\ufffd" in body,
                "size_ok": all(abs(a-b/12700) < 1 for a,b in zip((page.rect.width,page.rect.height),expected))})
    save_json(folder / "render-checks.json", report)
    if mapping and (folder/"evidence.json").is_file():
        handout(folder,mapping,report)
    if original:
        changed=compare_edit(folder,original,objects,mapping,report)
        if changed:
            raise ValueError(f"Review pixels outside edited shapes on pages {changed}. See visual-changes.json")
    if failures:
        raise ValueError(f"Review required or outdated PDF wording or typography: {failures}")
    print("Actual PDF pages rendered:", len(report["pages"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--pdf", type=Path)
    parser.add_argument("--original",type=Path,help="Original PDF exported using the same renderer for an in-place edit")
    args = parser.parse_args()
    review(args.folder, args.pdf, args.original)
