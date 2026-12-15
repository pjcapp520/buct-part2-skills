"""Inspect real PowerPoint assets and bind a reviewed evidence plan to native slide objects."""
import argparse
import hashlib
import io
import json
from pathlib import Path

import pptx
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Pt
from PIL import Image


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def describe(shape, deck):
    record = {"id": shape.shape_id, "name": shape.name, "kind": str(shape.shape_type)}
    if shape.is_placeholder:
        ph = shape.placeholder_format
        record.update(idx=ph.idx, placeholder=str(ph.type))
    dims = (shape.left, shape.top, shape.width, shape.height)
    if None not in dims:
        record["box"] = [round(val / size, 5) for val, size in zip(dims, (deck.slide_width, deck.slide_height)*2)]
    if shape.has_text_frame:
        record["text"] = shape.text
    if shape.has_table:
        record["table"] = [[cell.text for cell in row.cells] for row in shape.table.rows]
    if shape.has_chart:
        record["chart"] = [{"name": s.name, "values": list(s.values)} for s in shape.chart.series]
    if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
        record["image_sha256"] = digest(shape.image.blob)
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        record["children"] = [describe(s, deck) for s in shape.shapes]
    return record


def inventory(path):
    deck = Presentation(str(path))
    layouts = []
    for m, master in enumerate(deck.slide_masters):
        for i, layout in enumerate(master.slide_layouts):
            layouts.append({"master": m, "layout": i, "name": layout.name,
                            "slots": [describe(s, deck) for s in layout.placeholders]})
    slides = []
    for page, slide in enumerate(deck.slides, 1):
        notes = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
        slides.append({"page": page, "layout": slide.slide_layout.name, "notes": notes.text if notes else "",
                       "objects": [describe(s, deck) for s in slide.shapes]})
    return {"file": path.name, "sha256": digest(path.read_bytes()), "size_emu": [deck.slide_width, deck.slide_height],
            "layouts": layouts, "slides": slides}


def rectangle(box, deck):
    x, y, w, h = box
    if min(x, y) < 0 or min(w, h) <= 0 or max(x+w, y+h) > 1.000001:
        raise ValueError(f"Invalid slide fractions {box}")
    return tuple(round(v*d) for v, d in zip(box, (deck.slide_width, deck.slide_height)*2))


def fill_text(shape, item):
    frame = shape.text_frame
    frame.word_wrap = True
    lines = item["text"].split("\n")
    if item.get("replace_run"):
        before, after = item["replace_run"]
        hits = [r for p in frame.paragraphs for r in p.runs if before in r.text]
        if len(hits) != 1 or hits[0].text.count(before) != 1:
            raise ValueError("Expected exactly one matching text run")
        hits[0].text = hits[0].text.replace(before, after)
        if frame.text != item["text"]:
            raise ValueError("Run edit differs from expected final text")
        return
    frame.clear()
    for index, line in enumerate(lines):
        p = frame.add_paragraph() if index else frame.paragraphs[0]
        p.text = line
        if "pt" in item:
            p.font.size = Pt(item["pt"])
        if "font" in item:
            p.font.name = item["font"]


def add_object(slide, deck, item, source, root):
    kind = item.get("kind", "text")
    if "slot" in item or "id" in item:
        if "slot" in item:
            shape = slide.placeholders[item["slot"]]
        else:
            shape = next((s for s in slide.shapes if s.shape_id == item["id"]), None)
            if shape is None:
                raise KeyError(f"Source shape {item['id']} missing")
        if kind == "text":
            fill_text(shape, item)
            return shape
        if kind == "cell":
            shape.table.cell(item["row"], item["col"]).text = item["text"]
            return shape
        if kind == "move":
            shape.left, shape.top, shape.width, shape.height = rectangle(item["box"], deck)
            return shape
        if "id" in item:
            raise ValueError("For an existing drawing, use a targeted XML or native chart edit")
        bounds = (shape.left, shape.top, shape.width, shape.height)
        shape._element.getparent().remove(shape._element)
    else:
        bounds = rectangle(item["box"], deck)
    if kind == "text":
        shape = slide.shapes.add_textbox(*bounds)
        fill_text(shape, item)
        return shape
    if kind == "picture":
        if "from_page" in item:
            old = source.slides[item["from_page"]-1]
            blob = next(s.image.blob for s in old.shapes if s.shape_id == item["from_id"])
        else:
            blob = (root / item["file"]).read_bytes()
        x, y, w, h = bounds
        with Image.open(io.BytesIO(blob)) as picture:
            scale = min(w/picture.width, h/picture.height)
            fw, fh = round(picture.width*scale), round(picture.height*scale)
        return slide.shapes.add_picture(io.BytesIO(blob), x+(w-fw)//2, y+(h-fh)//2, fw, fh)
    if kind == "table":
        rows = item["rows"]
        if not rows or not rows[0] or any(len(r) != len(rows[0]) for r in rows):
            raise ValueError("Provide a rectangular table including headers")
        shape = slide.shapes.add_table(len(rows), len(rows[0]), *bounds)
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                cell = shape.table.cell(i, j)
                cell.text = str(value)
                if "pt" in item:
                    cell.text_frame.paragraphs[0].font.size = Pt(item["pt"])
        return shape
    if kind == "chart":
        data = CategoryChartData()
        data.categories = item["categories"]
        for name, values in item["series"].items():
            if len(values) != len(data.categories):
                raise ValueError("Series and category lengths differ")
            data.add_series(name, values)
        kind_id = {"column": XL_CHART_TYPE.COLUMN_CLUSTERED, "line": XL_CHART_TYPE.LINE_MARKERS}
        shape = slide.shapes.add_chart(kind_id[item["style"]], *bounds, data)
        shape.chart.has_legend = len(item["series"]) > 1
        if item.get("axis"):
            shape.chart.value_axis.has_title = True
            shape.chart.value_axis.axis_title.text_frame.text = item["axis"]
        return shape
    raise ValueError(f"Unsupported object {kind}")


def build(plan_path, out):
    root = plan_path.parent
    plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
    pages = plan["pages"]
    if not pages or len(pages) != plan["count"]:
        raise ValueError("Planned page count differs from workorder")
    if sum(p["seconds"] for p in pages) != plan["seconds"] or any(p["seconds"] <= 0 for p in pages):
        raise ValueError("Reconcile speaking time")
    source_path = root / plan["source"] if plan.get("source") else None
    source = Presentation(str(source_path)) if source_path else None
    template = root / plan["template"]
    edit = plan.get("mode") == "in_place"
    if edit and (source is None or len(source.slides) != len(pages)):
        raise ValueError("In-place editing requires a page-for-page source")
    deck = source if edit else Presentation(str(template))
    if not edit:
        # Retain the actual masters, themes and layouts; remove only sample slide relationships.
        ids = deck.slides._sldIdLst
        for sid in list(ids):
            deck.part.drop_rel(sid.rId)
            ids.remove(sid)
    records = []
    for i, page in enumerate(pages):
        if not all(page.get(k) for k in ("claim", "evidence", "notes", "change")) or "uncertainty" not in page:
            raise ValueError(f"Missing evidence, note or revision detail at slide {i+1}")
        if edit:
            slide = deck.slides[i]
        else:
            master = deck.slide_masters[page.get("master", 0)]
            slide = deck.slides.add_slide(master.slide_layouts[page["layout"]])
        bindings = []
        for item in page["objects"]:
            shape = add_object(slide, deck, item, source, root)
            if item.get("name"):
                shape.name = item["name"]
            bindings.append({"shape_id": shape.shape_id, "evidence": item.get("evidence", page["evidence"]),
                             "kind": item.get("kind", "text")})
        notes = slide.notes_slide.notes_text_frame
        if notes is None:
            raise ValueError("Template has no notes text frame")
        notes.text = page["notes"]
        records.append({**{k: v for k, v in page.items() if k != "objects"},
                        "page": i+1, "layout_name": slide.slide_layout.name, "objects": bindings})
    out.mkdir(exist_ok=True, parents=True)
    deck_file = out / "presentation.pptx"
    deck.save(str(deck_file))
    reopened = inventory(deck_file)
    if len(reopened["slides"]) != len(pages):
        raise ValueError("Reopen page count mismatch")
    for slide, page in zip(reopened["slides"], pages):
        if slide["notes"].strip() != page["notes"].strip():
            raise ValueError(f"Check speaker notes on slide {slide['page']}")
    ledger = {"case_id": plan["case_id"], "pages": records, "audience": plan["audience"],
              "seconds": plan["seconds"], "python_pptx": pptx.__version__,
              "template_sha256": digest(template.read_bytes()), "base": "source" if edit else "template",
              "source_sha256": digest(source_path.read_bytes()) if source_path else None,
              "deck_sha256": reopened["sha256"]}
    save_json(out / "content-map.json", ledger)
    save_json(out / "objects.json", reopened)
    print("Reopened", len(pages), "slides with speaker notes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["inspect", "build"])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.action == "inspect":
        save_json(args.output, inventory(args.input))
    else:
        build(args.input, args.output)
