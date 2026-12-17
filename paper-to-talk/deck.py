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
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from PIL import Image
from paper import index_pdf, locate, crop_figure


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
        try:
            record["categories"] = [str(c.label) for c in shape.chart.plots[0].categories]
        except (AttributeError,ValueError,IndexError):
            record["categories"] = None
        record["chart_sha256"] = digest(shape.chart.part.blob)
        record["workbooks"] = [digest(r.target_part.blob) for r in shape.chart.part.rels.values()
                               if not r.is_external and r.reltype == RT.PACKAGE]
    if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
        record["image_sha256"] = digest(shape.image.blob)
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        record["children"] = [describe(s, deck) for s in shape.shapes]
    return record


def template_parts(layout):
    master = layout.slide_master
    themes = [digest(r.target_part.blob) for r in master.part.rels.values()
              if not r.is_external and r.reltype == RT.THEME]
    return {"layout_sha256":digest(layout.part.blob),"master_sha256":digest(master.part.blob),
            "theme_sha256":themes}


def inventory(path):
    deck = Presentation(str(path))
    layouts = []
    for m, master in enumerate(deck.slide_masters):
        for i, layout in enumerate(master.slide_layouts):
            layouts.append({"master": m, "layout": i, "name": layout.name,
                            "parts":template_parts(layout),
                            "slots": [describe(s, deck) for s in layout.placeholders]})
    slides = []
    for page, slide in enumerate(deck.slides, 1):
        notes = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
        slides.append({"page": page, "layout": slide.slide_layout.name, "notes": notes.text if notes else "",
                       "parts":template_parts(slide.slide_layout),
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
    lines = item["text"].split("\n")
    if item.get("replace_run"):
        before, after = item["replace_run"]
        if not before or any(c in before+after for c in "\r\n\v"):
            raise ValueError("Replace nonempty text within one paragraph")
        hits = [p for p in frame.paragraphs if before in p.text]
        if len(hits) != 1 or hits[0].text.find(before) != hits[0].text.rfind(before):
            raise ValueError("Expected exactly one occurrence of the target text")
        paragraph = hits[0]
        if "".join(r.text for r in paragraph.runs)!=paragraph.text:
            raise ValueError("Contains fields or soft breaks. Edit these nodes explicitly.")
        start = paragraph.text.index(before)
        end = start+len(before)
        offset = 0
        for run in paragraph.runs:
            text = run.text
            stop = offset+len(text)
            if stop>start and offset<end and text:
                prefix = text[:max(start-offset,0)]
                suffix = text[max(end-offset,0):]
                run.text = prefix + (after if offset<=start else "") + suffix
            offset = stop
        if frame.text != item["text"]:
            raise ValueError("Run edit differs from expected final text")
        return
    frame.word_wrap = True
    frame.clear()
    for index, line in enumerate(lines):
        p = frame.add_paragraph() if index else frame.paragraphs[0]
        p.text = line
        if "pt" in item:
            p.font.size = Pt(item["pt"])
        if "font" in item:
            p.font.name = item["font"]


def chart_data(item):
    if not item["categories"] or not item["series"]:
        raise ValueError("Supply explicit chart categories and series")
    data = CategoryChartData()
    data.categories = item["categories"]
    for name,values in item["series"].items():
        if len(values)!=len(item["categories"]):
            raise ValueError("Series and category lengths differ")
        data.add_series(name,values)
    return data


def chart_fields(shape):
    styles = {XL_CHART_TYPE.COLUMN_CLUSTERED:"column", XL_CHART_TYPE.LINE_MARKERS:"line"}
    chart = shape.chart
    if len(chart.plots)!=1 or chart.chart_type not in styles:
        raise ValueError("Transfer complex charts with their original relationships")
    categories = chart.plots[0].categories
    if categories.depth!=1:
        raise ValueError("Preserve category levels explicitly")
    series = {s.name:list(s.values) for s in chart.series}
    if len(series)!=len(chart.series):
        raise ValueError("Repeated series names need explicit mapping")
    fields = {"kind":"chart","style":styles[chart.chart_type],
              "categories":[str(c.label) for c in categories],"series":series}
    if chart.value_axis.has_title:
        fields["axis"]=chart.value_axis.axis_title.text_frame.text
    return fields


def import_object(item, source):
    if source is None or not 1 <= item["from_page"] <= len(source.slides):
        raise ValueError("Provide an existing source page for native transfer")
    origin = next((s for s in source.slides[item["from_page"]-1].shapes
                   if s.shape_id==item["from_id"]),None)
    if origin is None:
        raise ValueError("Source object does not exist")
    if origin.has_table:
        if any(c.is_merge_origin or c.is_spanned for c in origin.table.iter_cells()):
            raise ValueError("Preserve merged cells using explicit table edits")
        payload = {"kind":"table","rows":[[c.text for c in row.cells] for row in origin.table.rows]}
    elif origin.has_chart:
        payload = chart_fields(origin)
    elif origin.shape_type==MSO_SHAPE_TYPE.PICTURE:
        if any(abs(x)>1e-6 for x in (origin.crop_left,origin.crop_right,origin.crop_top,origin.crop_bottom)):
            raise ValueError("Source picture has cropping. Confirm the intended visible region.")
        payload = {"kind":"picture"}
    elif origin.has_text_frame:
        payload = {"kind":"text","text":origin.text}
    else:
        raise ValueError("Unrecognized object. Review before migrating it.")
    return {**item,**payload}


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
            if min(item["row"], item["col"]) < 0:
                raise ValueError("Invalid table index")
            cell = shape.table.cell(item["row"],item["col"])
            if cell.is_spanned or ("before" in item and item["before"]!=cell.text):
                raise ValueError("Check the original table cell and merge status")
            if "replace_run" in item:
                fill_text(cell,item)
            else:
                cell.text=item["text"]
            return shape
        if kind == "chart_values":
            fields = chart_fields(shape)
            if (fields["categories"]!=item["categories"] or fields["series"]!=item["before"]
                    or list(fields["series"])!=list(item["series"])):
                raise ValueError("Chart precondition failed. Check categories, series order and prior values")
            shape.chart.replace_data(chart_data(item))
            if chart_fields(shape)["series"]!=item["series"]:
                raise ValueError("Chart data did not round-trip")
            return shape
        if kind == "move":
            shape.left, shape.top, shape.width, shape.height = rectangle(item["box"], deck)
            return shape
        if "id" in item:
            raise ValueError("For an existing drawing, use a targeted XML or native chart edit")
        bounds = (shape.left, shape.top, shape.width, shape.height)
        if any(v is None for v in bounds):
            raise ValueError("Resolve placeholder geometry before replacing it")
        shape._element.getparent().remove(shape._element)
    else:
        bounds = rectangle(item["box"], deck)
    if kind == "text":
        shape = slide.shapes.add_textbox(*bounds)
        fill_text(shape, item)
        return shape
    if kind == "picture":
        if "_crop" in item:
            blob = item["_crop"]
        elif "from_page" in item:
            if source is None or not 1<=item["from_page"]<=len(source.slides):
                raise ValueError("Invalid source picture page")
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
        data = chart_data(item)
        kind_id = {"column": XL_CHART_TYPE.COLUMN_CLUSTERED, "line": XL_CHART_TYPE.LINE_MARKERS}
        shape = slide.shapes.add_chart(kind_id[item["style"]], *bounds, data)
        shape.chart.has_legend = len(item["series"]) > 1
        if item.get("axis"):
            shape.chart.value_axis.has_title = True
            shape.chart.value_axis.axis_title.text_frame.text = item["axis"]
        return shape
    raise ValueError(f"Unsupported object {kind}")


def change_log(before, after, records):
    changes = []
    for old,new,record in zip(before["slides"],after["slides"],records):
        previous = {s["id"]:s for s in old["objects"]}
        current = {s["id"]:s for s in new["objects"]}
        planned = {b["shape_id"] for b in record["objects"]}
        edits = []
        for key in sorted(previous.keys() | current.keys()):
            a,b = previous.get(key,{}),current.get(key,{})
            if a==b:
                continue
            if key not in planned:
                raise ValueError(f"Unplanned change on slide {old['page']}, shape {key}")
            edits.append({"id":key, "diff":{k:{"before":a.get(k),"after":b.get(k)}
                          for k in sorted(a.keys()|b.keys()) if a.get(k)!=b.get(k)}})
        changes.append({"page":old["page"],"changes":edits,"notes_changed":old["notes"]!=new["notes"],
                        "preserved_objects":len(previous.keys() & current.keys() - {e["id"] for e in edits})})
    return changes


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
    edit = plan.get("mode") == "in_place"
    template = source_path if edit else root / plan["template"]
    if edit and (source is None or len(source.slides) != len(pages)):
        raise ValueError("In-place editing requires a page-for-page source")
    deck = source if edit else Presentation(str(template))
    papers = {key:index_pdf(root/value) for key,value in plan.get("papers",{}).items()}
    baseline = inventory(template)
    layout_parts = {(l["master"],l["layout"]):l["parts"] for l in baseline["layouts"]}
    expected = []
    if not edit:
        # Retain the actual masters, themes and layouts; remove only sample slide relationships.
        ids = deck.slides._sldIdLst
        for sid in list(ids):
            deck.part.drop_rel(sid.rId)
            ids.remove(sid)
    records = []
    evidence = []
    for i, page in enumerate(pages):
        if edit and page.get("keep_notes"):
            existing = baseline["slides"][i]["notes"]
            if "notes" in page and page["notes"] != existing:
                raise ValueError("keep_notes conflicts with requested notes")
            page["notes"] = existing
        if not all(page.get(k) for k in ("claim", "evidence", "notes", "change")) or "uncertainty" not in page:
            raise ValueError(f"Missing evidence, note or revision detail at slide {i+1}")
        def bind(refs,shape_id=None):
            if not isinstance(refs,list):
                refs = [refs]
            if not refs or not all(refs):
                raise ValueError(f"Empty evidence at slide {i+1}")
            for ref in refs:
                evidence.append({"slide":i+1,"shape_id":shape_id,**locate(ref,papers)})
        bind(page["evidence"])
        if edit:
            slide = deck.slides[i]
            expected.append(baseline["slides"][i]["parts"])
        else:
            expected.append(layout_parts[(page.get("master",0),page["layout"])])
            master = deck.slide_masters[page.get("master", 0)]
            slide = deck.slides.add_slide(master.slide_layouts[page["layout"]])
        bindings = []
        for item in page["objects"]:
            if item.get("kind")=="native":
                if edit:
                    raise ValueError("Use native transfer in target-template mode")
                item=import_object(item,source)
            if item.get("kind")=="paper_figure":
                key=item["paper"]
                clip={"paper":key,"page":item["page"],"crop_pt":item["crop_pt"],"dpi":item.get("dpi",240)}
                blob=crop_figure(root/plan["papers"][key],papers[key],clip)
                item={**item,"kind":"picture","_crop":blob,"evidence":[clip,*item.get("evidence",[])]}
            shape = add_object(slide, deck, item, source, root)
            if item.get("name"):
                shape.name = item["name"]
            bindings.append({"shape_id": shape.shape_id, "evidence": item.get("evidence", page["evidence"]),
                             "kind": item.get("kind", "text")})
            bind(bindings[-1]["evidence"],shape.shape_id)
            for key in ("slot","from_page","from_id","source_ref"):
                if key in item:
                    bindings[-1][key] = item[key]
            if "_crop" in item:
                bindings[-1]["image_sha256"]=digest(item["_crop"])
        notes = slide.notes_slide.notes_text_frame
        if notes is None:
            raise ValueError("Template has no notes text frame")
        if notes.text != page["notes"]:
            notes.text = page["notes"]
        records.append({**{k: v for k, v in page.items() if k != "objects"},
                        "page": i+1, "layout_name": slide.slide_layout.name, "objects": bindings})
    out.mkdir(exist_ok=True, parents=True)
    deck_file = out / "presentation.pptx"
    if any(p and p.resolve()==deck_file.resolve() for p in (template,source_path)):
        raise ValueError("Preserve the input deck and write to a separate directory")
    deck.save(str(deck_file))
    reopened = inventory(deck_file)
    if len(reopened["slides"]) != len(pages):
        raise ValueError("Reopen page count mismatch")
    if reopened["size_emu"] != baseline["size_emu"]:
        raise ValueError("Page size differs from target")
    for slide, page, parts in zip(reopened["slides"], pages, expected):
        if slide["parts"] != parts:
            raise ValueError(f"Layout, master or theme changed on page {slide['page']}")
        if slide["notes"].strip() != page["notes"].strip():
            raise ValueError(f"Check speaker notes on slide {slide['page']}")
    if edit:
        save_json(out/"changes.json",change_log(baseline,reopened,records))
    save_json(out/"evidence.json",evidence)
    save_json(out/"template-checks.json",{"size_emu":reopened["size_emu"],"base":template.name,
              "pages":[{"page":i+1,"matches":expected[i]==s["parts"],**s["parts"]}
                       for i,s in enumerate(reopened["slides"])]})
    ledger = {"case_id": plan["case_id"], "pages": records, "audience": plan["audience"],
              "seconds": plan["seconds"], "python_pptx": pptx.__version__,
              "template_sha256": digest(template.read_bytes()), "base": "source" if edit else "template",
              "source_sha256": digest(source_path.read_bytes()) if source_path else None,
              "deck_sha256": reopened["sha256"]}
    save_json(out / "content-map.json", ledger)
    notes_lines=["# "+str(plan["audience"]),""]
    elapsed=0
    for rec in records:
        end=elapsed+rec["seconds"]
        notes_lines += [f"## {rec['page']}. {rec['claim']}","",f"{elapsed}–{end} s","",rec["notes"],"",
                        str(rec["uncertainty"]),""]
        elapsed=end
    (out/"speaker-notes.md").write_text("\n".join(notes_lines),encoding="utf-8")
    save_json(out/"slide-plan.json",plan)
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
