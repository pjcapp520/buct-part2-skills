"""Render the actual editable deck. Report missing heading strings, off-page text, fonts and page sizes."""
import argparse
import shutil
import subprocess
import tempfile
import unicodedata
import itertools
import json
from pathlib import Path

try:
    import pymupdf as pdf
except ImportError:
    import fitz as pdf
from deck import digest, inventory, save_json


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


def review(folder, external=None):
    deck = folder / "presentation.pptx"
    objects = inventory(deck)
    ledger = folder / "content-map.json"
    mapping=json.loads(ledger.read_text(encoding="utf-8")) if ledger.is_file() else None
    if mapping and mapping["deck_sha256"]!=objects["sha256"]:
        raise ValueError("Slide file changed after evidence binding. Rebuild the map before rendering.")
    target = folder / "presentation.pdf"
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
            literal=lambda s: "".join(unicodedata.normalize("NFC",s).split())
            plan=mapping["pages"][i] if mapping else {}
            printed=literal(body)
            missing=[s for s in plan.get("must_show",[]) if literal(s) not in printed]
            stale=[s for s in plan.get("must_not_show",[]) if literal(s) in printed]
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
                "small_text_under_12pt":tiny,"text_outside_page":bounds,
                "has_notes":bool(objects["slides"][i]["notes"].strip()),
                "font_names": sorted({f[3] for f in page.get_fonts()}),
                "verify_text_ids": absent, "off_slide_ids": outside,
                "replacement_character": "\ufffd" in body,
                "size_ok": all(abs(a-b/12700) < 1 for a,b in zip((page.rect.width,page.rect.height),expected))})
    save_json(folder / "render-checks.json", report)
    if failures:
        raise ValueError(f"Review required or outdated PDF wording: {failures}")
    print("Actual PDF pages rendered:", len(report["pages"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--pdf", type=Path)
    args = parser.parse_args()
    review(args.folder, args.pdf)
