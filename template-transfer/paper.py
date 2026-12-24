"""Index PDF text blocks on physical pages. Check literal locators independently of claims."""
import hashlib
import json
import re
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


def literal_hits(text,quote):
    """Match through layout spaces but never silently shorten a signed quantity."""
    raw=unicodedata.normalize("NFC",text)
    target=compact(quote)
    if not target:
        return []
    positions=[i for i,c in enumerate(raw) if not c.isspace()]
    flat=compact(raw)
    found=[]
    i=flat.find(target)
    while i>=0:
        j=i+len(target)
        lo,hi=positions[i],positions[j-1]+1
        left,right=raw[:lo].rstrip(),raw[hi:].lstrip()
        partial=(target[0].isnumeric() and
                 (raw[:lo][-1:].isnumeric() or re.search(r"[−+\-±<>≤≥≈]$",left)
                  or re.search(r"(?:\d,|[.])$",raw[:lo])))
        partial=partial or (target[-1].isnumeric() and
                 (raw[hi:hi+1].isnumeric() or re.match(r"(?:[.,]\d|[Ee][−+\-]?\d|[%‰]|×10)",right)))
        # Do not join two adjacent measurements into a new multi-digit number.
        if not partial:
            splits=lambda s:[len(compact(s[:m.start()])) for m in re.finditer(r"(?<=\d)\s+(?=\d)",s)]
            if splits(raw[lo:hi])==splits(quote):
                found.append([lo,hi])
        i=flat.find(target,i+1)
    return found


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
    hits = [(b,interval) for b in entry["blocks"] if ("block" not in ref or ref["block"]==b["block"])
            for interval in literal_hits(b["text"],ref["quote"])]
    if len(hits)!=1:
        raise ValueError(f"Expected one matching block and one occurrence at {key} p.{page}, found {len(hits)}. Recheck the PDF.")
    b,interval=hits[0]
    return {**source,"status":"literal_match","block":b["block"],"bbox_pt":b["bbox_pt"],
            "nfc_char_range":interval}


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


def candidates(index,term):
    """Return literal context for author review without assigning the scientific meaning."""
    rows=[]
    for page in index["pages"]:
        for b in page["blocks"]:
            text=unicodedata.normalize("NFC",b["text"])
            for lo,hi in literal_hits(text,term):
                rows.append(dict(page=page["page"],label=page["label"],block=b["block"],bbox_pt=b["bbox_pt"],
                                 context=text[max(0,lo-75):hi+75],nfc_char_range=[lo,hi]))
    return rows


if __name__=="__main__":
    if sys.argv[1:2]==["--find"]:
        _,_,file,query=sys.argv
        rows=candidates(json.loads(Path(file).read_text(encoding="utf-8-sig")),query)
        print(json.dumps({"count":len(rows),"first_matches":rows[:20]},ensure_ascii=False,indent=2))
        sys.exit(0)
    src,dest = map(Path,sys.argv[1:])
    index = index_pdf(src)
    dest.write_text(json.dumps(index,indent=2,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(len(index["pages"]),"pages, inspect images or OCR on",
          [p["page"] for p in index["pages"] if p["needs_visual_reading"]])
