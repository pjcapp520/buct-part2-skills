"""Index PDF text blocks on physical pages. Check literal locators independently of claims."""
import hashlib
import json
import sys
import unicodedata
from pathlib import Path


def compact(text):
    # NFC keeps superscripts and unit glyphs distinct. Never normalize signs or case.
    return "".join(unicodedata.normalize("NFC", text).split())


def index_pdf(path):
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    pages = []
    with fitz.open(path) as doc:
        if not doc.is_pdf or doc.needs_pass:
            raise ValueError("Need a readable, unlocked source PDF")
        for number, page in enumerate(doc, 1):
            blocks = []
            for x0,y0,x1,y1,text,idx,kind in page.get_text("blocks",sort=True):
                if kind == 0 and text.strip():
                    blocks.append({"block":idx,"bbox_pt":[x0,y0,x1,y1],"text":text.strip()})
            pages.append({"page":number,"label":page.get_label(),"rotation":page.rotation,
                          "size_pt":[page.rect.width,page.rect.height],"blocks":blocks,
                          "needs_visual_reading":not bool(blocks)})
    return {"file":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"pages":pages}


def locate(ref, papers):
    if not isinstance(ref,dict) or "paper" not in ref:
        return {"status":"manual_review","source":ref}
    key = ref["paper"]
    if key not in papers:
        raise ValueError(f"Unknown paper {key}")
    paper = papers[key]
    page = ref["page"]
    if type(page) is not int or not 1 <= page <= len(paper["pages"]):
        raise ValueError(f"Invalid physical page {page} in {key}")
    entry = paper["pages"][page-1]
    source = {"source":ref,"file":paper["file"],"sha256":paper["sha256"],"page_label":entry["label"]}
    if not ref.get("quote"):
        return {**source,"status":"visual_review_required"}
    quote = compact(ref["quote"])
    hits = [b for b in entry["blocks"] if ("block" not in ref or ref["block"]==b["block"])
            and quote and quote in compact(b["text"])]
    if len(hits)!=1:
        raise ValueError(f"Expected one matching block at {key} p.{page}, found {len(hits)}. Recheck the PDF.")
    return {**source,"status":"literal_match","block":hits[0]["block"],"bbox_pt":hits[0]["bbox_pt"]}


def crop_figure(path, meta, ref):
    """Rasterize only a requested region in visible page coordinates, in points."""
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    page = ref["page"]
    if type(page) is not int or not 1 <= page <= len(meta["pages"]):
        raise ValueError("Source figure page outside document")
    dpi = int(ref.get("dpi",240))
    if not 72 <= dpi <= 600:
        raise ValueError("Check figure dpi in the range 72 to 600")
    with fitz.open(path) as doc:
        source = doc[page-1]
        box = fitz.Rect(ref["crop_pt"])
        if box.is_empty or box.is_infinite or not source.rect.contains(box):
            raise ValueError("Figure box must lie inside the visible PDF page")
        if box.get_area() * (dpi/72)**2 > 36000000:
            raise ValueError("Reduce figure crop or dpi before rendering")
        pix = source.get_pixmap(clip=box,dpi=dpi,alpha=False,annots=False)
        if pix.is_unicolor:
            raise ValueError("Empty or solid-colour crop. Inspect the original page.")
        return pix.tobytes("png")


if __name__=="__main__":
    src,dest = map(Path,sys.argv[1:])
    index = index_pdf(src)
    dest.write_text(json.dumps(index,indent=2,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(len(index["pages"]),"pages, inspect images or OCR on",
          [p["page"] for p in index["pages"] if p["needs_visual_reading"]])
