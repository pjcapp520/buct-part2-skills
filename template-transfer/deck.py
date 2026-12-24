"""Inspect real PowerPoint assets and bind a reviewed evidence plan to native slide objects."""
import argparse
import hashlib
import io
import os
from copy import deepcopy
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
from paper import index_pdf, locate, crop_figure, literal_hits
from evidence_table import read_sources,bind_cells,audit_saved,check_workbook


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def describe(shape, deck):
    record = {"id": shape.shape_id, "name": shape.name, "kind": str(shape.shape_type)}
    record["object_xml_sha256"]=digest(shape._element.xml.encode("utf-8"))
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
            record["chart_type"]=str(shape.chart.chart_type)
            metadata=chart_fields(shape)
            record["chart_options"]={k:v for k,v in metadata.items() if k not in ("kind","series","categories")}
        except (AttributeError,ValueError,IndexError,NotImplementedError):
            record["chart_review"]="Check chart kind, axes and labels manually before transfer"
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
    if "before" in item and item["before"]!=frame.text:
        raise ValueError("Stale original text. Inspect the current object before editing.")
    if "edits" in item:
        if (not item["edits"] or "replace_run" in item or "before" not in item
                or "text" not in item or any(k in item for k in ("font","pt"))):
            raise ValueError("Run edits need complete before and final text, without restyling")
        jobs={}
        for spec in item["edits"]:
            p=spec["paragraph"]
            if type(p)!=int or not 0<=p<len(frame.paragraphs):
                raise ValueError("Check zero-based paragraph index")
            para=frame.paragraphs[p]
            original=para.text
            old,new=spec["old"],spec["new"]
            if (not old or any(ch in old+new for ch in "\r\n\v") or
                    original.find(old)<0 or original.find(old)!=original.rfind(old) or
                    "".join(r.text for r in para.runs)!=original):
                raise ValueError("Use a unique literal in one plain paragraph without fields or soft breaks")
            start=original.index(old)
            jobs.setdefault(p,[]).append((start,start+len(old),new))
        for p,ranges in jobs.items():
            para=frame.paragraphs[p]
            boundary=len(para.text)
            for start,end,new in sorted(ranges,reverse=True):
                if end>boundary:
                    raise ValueError("Overlapping replacements in one paragraph")
                boundary=start
                offset=0
                for run in para.runs:
                    text=run.text
                    stop=offset+len(text)
                    if stop>start and offset<end and text:
                        run.text=text[:max(start-offset,0)]+(new if offset<=start else "")+text[max(end-offset,0):]
                    offset=stop
        if frame.text!=item["text"]:
            raise ValueError("Paragraph edits differ from expected final text")
        return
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


CHART_TYPES={"column":XL_CHART_TYPE.COLUMN_CLUSTERED,"line":XL_CHART_TYPE.LINE_MARKERS,
             "bar":XL_CHART_TYPE.BAR_CLUSTERED,"plain_line":XL_CHART_TYPE.LINE,
             "stacked_column":XL_CHART_TYPE.COLUMN_STACKED,"stacked_bar":XL_CHART_TYPE.BAR_STACKED}


def chart_fields(shape):
    styles = {code:name for name,code in CHART_TYPES.items()}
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
    if chart.category_axis.has_title:
        fields["x_axis"]=chart.category_axis.axis_title.text_frame.text
    if chart.has_title and chart.chart_title.has_text_frame:
        fields["title"]=chart.chart_title.text_frame.text
    fields["legend"]=bool(chart.has_legend)
    for name in ("minimum_scale","maximum_scale","major_unit"):
        value=getattr(chart.value_axis,name)
        if value is not None:
            fields[name]=value
    labels=chart.value_axis.tick_labels
    if not labels.number_format_is_linked and labels.number_format:
        fields["axis_number_format"]=labels.number_format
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
            if "replace_run" in item or "edits" in item:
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
        shape = slide.shapes.add_chart(CHART_TYPES[item["style"]], *bounds, data)
        shape.chart.has_legend = item.get("legend",len(item["series"])>1)
        if item.get("title"):
            shape.chart.has_title=True
            shape.chart.chart_title.text_frame.text=item["title"]
        if item.get("x_axis"):
            shape.chart.category_axis.has_title=True
            shape.chart.category_axis.axis_title.text_frame.text=item["x_axis"]
        for name in ("minimum_scale","maximum_scale","major_unit"):
            if name in item:
                setattr(shape.chart.value_axis,name,item[name])
        if "axis_number_format" in item:
            shape.chart.value_axis.tick_labels.number_format=item["axis_number_format"]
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


def transfer_audit(source,output,links,plan):
    """Map every original top-level drawing to destination objects or an explicit decision."""
    inventory={(s["page"],o["id"]):o for s in source["slides"] for o in s["objects"]}
    mapped={k:[] for k in inventory}
    skipped={}
    for page,shape_id,item in links:
        target=next(o for o in output["slides"][page-1]["objects"] if o["id"]==shape_id)
        refs=item.get("source_objects",[])
        direct="from_page" in item and "from_id" in item
        if direct:
            refs=[(item["from_page"],item["from_id"]),*refs]
        for j,pair in enumerate(refs):
            key=tuple(pair)
            if key not in inventory:
                raise ValueError(f"Check source page/object {key}")
            original=inventory[key]
            fields=[]
            if j==0 and direct and (item.get("kind")=="picture" or item.get("_imported")):
                fields=[k for k in ("text","chart","categories","chart_type","chart_options","table","image_sha256") if k in original]
                if not fields or any(original[k]!=target.get(k) for k in fields):
                    raise ValueError(f"Native object {key} changed at page {page}, id {shape_id}")
            mapped[key].append({"page":page,"id":shape_id,"exact_fields":fields,
                                "review_wording":not fields,"box":target.get("box")})
    for entry in plan.get("omissions",[]):
        key=entry["page"],entry["id"]
        if key not in inventory or mapped[key] or key in skipped or not entry.get("reason","").strip():
            raise ValueError(f"Check conflicting or incomplete omission for {key}")
        skipped[key]=entry["reason"]
    unresolved=[list(k) for k,v in mapped.items() if not v and k not in skipped]
    if unresolved and plan.get("require_coverage"):
        raise ValueError(f"Unmapped source drawings (page, id): {unresolved[:12]}")
    rows=[{"source_page":k[0],"source_id":k[1],"name":inventory[k]["name"],"targets":v,
           "omission_reason":skipped.get(k)} for k,v in mapped.items()]
    return {"source_sha256":source["sha256"],"output_sha256":output["sha256"],"original_count":len(rows),
            "mapped_count":sum(bool(v) for v in mapped.values()),"omitted_count":len(skipped),
            "unresolved":unresolved,"mappings":rows}


def check_page(page,slide,old,deck):
    n=slide["page"]
    def require_strings(name):
        values=page.get(name,[])
        if not isinstance(values,list) or not all(isinstance(s,str) and s.strip() for s in values):
            raise ValueError(f"Page {n} needs nonempty strings for {name}")
        return values
    words=require_strings("notes_include")
    for term in words:
        if term not in slide["notes"]:
            raise ValueError(f"Page {n} missing speaker note phrase {term}")
    yes,no=require_strings("must_show"),require_strings("must_not_show")
    objects={obj["id"]:obj for obj in slide["objects"]}
    protected=page.get("protect_ids",[])
    for key in protected:
        before=next((o for o in old["objects"] if o["id"]==key),None) if old else None
        if not before or before!=objects.get(key):
            raise ValueError(f"Page {n} protected source object changed or missing: {key}")
    checked=[]
    for box in page.get("reserved_boxes",[]):
        rectangle(box,deck)
        a,b,u,v=box
        for key,obj in objects.items():
            if obj.get("placeholder") and not obj.get("text") and not any(
                    k in obj for k in ("image_sha256","chart","table","children")):
                continue
            if not obj.get("box"):
                raise ValueError(f"Page {n} needs manual box verification for {key}")
            x,y,w,h=obj["box"]
            if min(a+u,x+w)>max(a,x)+1e-5 and min(b+v,y+h)>max(b,y)+1e-5:
                raise ValueError(f"Page {n} object {key} enters reserved area {box}")
        checked.append(box)
    return {"page":n,"notes_matched":words,"unchanged_ids":protected,"reserved_boxes":checked,
            "check_in_pdf":{"required":yes,"forbidden":no}}


def check_claims(page,slide,evidence):
    """Connect a required literal in the paper to the actual editable text it supports."""
    trace=[]
    n=slide["page"]
    for rule in page.get("claim_checks",[]):
        ref=rule["ref"]
        hits=[e for e in evidence if e["slide"]==n and e["status"]=="literal_match" and
              all(e["source"].get(k)==v for k,v in ref.items())]
        if not ref.get("quote") or not ref.get("paper") or not ref.get("page") or not hits:
            raise ValueError(f"Slide {n} requires a literal paper citation on the same page")
        literal=rule["literal"]
        if not literal_hits(ref["quote"],literal):
            raise ValueError(f"Slide {n} number or wording differs from its citation")
        matches=[]
        for obj in slide["objects"]:
            if "id" in rule and obj["id"]!=rule["id"]:
                continue
            if "slot" in rule and obj.get("idx")!=rule["slot"]:
                continue
            text=[obj.get("text","")]+[cell for row in obj.get("table",[]) for cell in row]
            if any(literal_hits(s,literal) for s in text):
                matches.append(obj)
        if len(matches)!=1 or not matches[0].get("box"):
            raise ValueError(f"Slide {n} needs one editable text or table target for {literal!r}, found {len(matches)}")
        if rule.get("in_notes") and not literal_hits(slide["notes"],literal):
            raise ValueError(f"Slide {n} needs the supported literal in the speaker notes")
        hit=hits[0]
        trace.append(dict(page=n,shape_id=matches[0]["id"],box=matches[0]["box"],literal=literal,
                          paper=ref["paper"],source_page=ref["page"],source_sha256=hit["sha256"],
                          block=hit["block"],bbox_pt=hit["bbox_pt"],quote=ref["quote"],
                          in_notes=bool(rule.get("in_notes"))))
    return trace


def dependencies(plan):
    for field in ("source","template"):
        if plan.get(field):
            yield field,plan,field
    for key in plan.get("papers",{}):
        yield "papers/"+key,plan["papers"],key
    for key,spec in plan.get("tables",{}).items():
        yield "tables/"+key,spec,"file"
    for p,page in enumerate(plan["pages"],1):
        for j,obj in enumerate(page["objects"],1):
            if obj.get("file"):
                yield f"page{p}/object{j}",obj,"file"


def rebase(plan,origin,destination):
    """Keep a rerunnable plan beside the deck, with paths relative to that copy."""
    result=deepcopy(plan)
    hashes={}
    for label,owner,field in dependencies(result):
        path=(origin/owner[field]).resolve()
        hashes[label]=digest(path.read_bytes())
        try:
            owner[field]=Path(os.path.relpath(path,destination.resolve())).as_posix()
        except ValueError:
            owner[field]=path.as_posix()
    if "input_sha256" in plan and hashes!=plan["input_sha256"]:
        raise ValueError("A reviewed input changed. Recheck the original paper, source, table and template before rebuilding.")
    result["input_sha256"]=hashes
    return result


def build(plan_path, out):
    root = plan_path.parent
    plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
    replay=rebase(plan,root,out)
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
    tables=read_sources(root,plan.get("tables",{}))
    bound_cells=[]
    charts=[]
    links=[]
    claimed=set()
    baseline = inventory(template)
    layout_parts = {(l["master"],l["layout"]):l["parts"] for l in baseline["layouts"]}
    expected = []
    page_layouts=[]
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
        layout=slide.slide_layout
        slots={s.placeholder_format.idx:describe(s,deck) for s in layout.placeholders}
        page_layouts.append(slots)
        used_slots=set()
        bindings = []
        for item in page["objects"]:
            if "slot" in item:
                if not edit and item["slot"] in used_slots:
                    raise ValueError(f"Slide {i+1}: repeated assignment to slot {item['slot']}")
                used_slots.add(item["slot"])
            cell_ref=None
            if item.get("kind")=="native":
                if edit:
                    raise ValueError("Use native transfer in target-template mode")
                item=import_object(item,source)
                item["_imported"]=True
            if "cells" in item:
                item,cell_ref=bind_cells(item,tables)
            if item.get("kind")=="paper_figure":
                key=item["paper"]
                clip={"paper":key,"page":item["page"],"crop_pt":item["crop_pt"],"dpi":item.get("dpi",240)}
                blob=crop_figure(root/plan["papers"][key],papers[key],clip)
                extra=item.get("evidence",[])
                item={**item,"kind":"picture","_crop":blob,"evidence":[clip,*(extra if isinstance(extra,list) else [extra])]}
            shape = add_object(slide, deck, item, source, root)
            links.append((i+1,shape.shape_id,item))
            if edit and item.get("kind")!="move":
                field=(i+1,shape.shape_id,item.get("row"),item.get("col"))
                if field in claimed:
                    raise ValueError(f"Repeated content edit at {field}. Consolidate edits to the same target")
                claimed.add(field)
            if item.get("kind") in ("chart","chart_values"):
                charts.append((i+1,shape.shape_id,item))
            if cell_ref:
                bound_cells.append((i+1,shape.shape_id,item,cell_ref))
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
    constraints=[]
    for slide, page, parts in zip(reopened["slides"], pages, expected):
        if slide["parts"] != parts:
            raise ValueError(f"Layout, master or theme changed on page {slide['page']}")
        if slide["notes"].strip() != page["notes"].strip():
            raise ValueError(f"Check speaker notes on slide {slide['page']}")
        old=baseline["slides"][slide["page"]-1] if edit else None
        constraints.append(check_page(page,slide,old,deck))
    proof=[entry for page,slide in zip(pages,reopened["slides"]) for entry in check_claims(page,slide,evidence)]
    if proof:
        save_json(out/"claim-trace.json",proof)
    save_json(out/"page-checks.json",constraints)
    if edit:
        save_json(out/"changes.json",change_log(baseline,reopened,records))
    elif source_path:
        save_json(out/"source-coverage.json",transfer_audit(inventory(source_path),reopened,links,plan))
    bindings_verified=audit_saved(reopened["slides"],bound_cells)
    if charts:
        stored=Presentation(str(deck_file))
        workbook_checks=[]
        for page,shape_id,item in charts:
            target=next(s for s in stored.slides[page-1].shapes if s.shape_id==shape_id)
            books=[r.target_part.blob for r in target.chart.part.rels.values() if not r.is_external and r.reltype==RT.PACKAGE]
            if len(books)!=1:
                raise ValueError(f"Review workbook relationship for slide {page} shape {shape_id}")
            try:
                data=check_workbook(books[0],item["categories"],item["series"])
            except ValueError as e:
                raise ValueError(f"Slide {page} shape {shape_id}. {e}") from e
            workbook_checks.append({"page":page,"shape_id":shape_id,**data})
        save_json(out/"workbook-checks.json",workbook_checks)
    if bindings_verified:
        save_json(out/"cell-sources.json",bindings_verified)
        by_shape={(page,shape_id,id(ref)) for page,shape_id,item,ref in bound_cells}
        for entry in evidence:
            ref=entry["source"]
            if isinstance(ref,dict) and "source_table" in ref and (
                    entry["slide"],entry["shape_id"],id(ref)) in by_shape:
                entry["status"]="saved_value_match"
    save_json(out/"evidence.json",evidence)
    coverage={}
    for kind,entries,tag in (("papers",papers,"paper"),("tables",tables,"source_table")):
        for key,meta in entries.items():
            hits=[e for e in evidence if isinstance(e["source"],dict) and e["source"].get(tag)==key
                  and (tag=="paper" or e["status"]=="saved_value_match")]
            coverage[kind+"/"+key]={"file":meta["file"],"sha256":meta["sha256"],
                "slides":sorted({e["slide"] for e in hits}),
                "references":[{"page":e["slide"],"id":e["shape_id"],"status":e["status"],
                               "locator":e["source"]} for e in hits]}
    required=plan.get("required_sources",[])
    if not isinstance(required,list):
        raise ValueError("List required_sources as papers/<id> or tables/<id>")
    uncovered=[key for key in required if not coverage.get(key,{}).get("slides")]
    save_json(out/"source-index.json",{"sources":coverage,"uncovered":uncovered,
              "unreferenced":[k for k,v in coverage.items() if not v["slides"]]})
    if uncovered:
        raise ValueError(f"Unreferenced required material: {uncovered}")
    geometry=[]
    for record,slide,slots in zip(records,reopened["slides"],page_layouts):
        objects={o["id"]:o for o in slide["objects"]}
        alignments=[]
        for item in record["objects"]:
            shape=objects[item["shape_id"]]
            slot=item.get("slot",shape.get("idx"))
            target=slots.get(slot,{}).get("box")
            box=shape.get("box")
            delta=None
            inside=None
            if box and target:
                delta=[round(a-b,5) for a,b in zip(box,target)]
                x,y,w,h=box
                l,t,u,v=target
                inside=(x>=l-.001 and y>=t-.001 and x+w<=l+u+.001 and y+h<=t+v+.001)
            alignments.append({"id":shape["id"],"slot":slot,"role":item["kind"],"box":box,
                               "layout_box":target,"delta_xywh":delta,"within_slot":inside})
        geometry.append({"page":slide["page"],"layout":slide["layout"],"objects":alignments})
    save_json(out/"layout-audit.json",geometry)
    # Compare homologous content boxes after reopening, in fractions of the target page.
    consistent=[]
    for rule in plan.get("consistent_slots",[]):
        ids=rule["pages"]
        tolerance=rule.get("tolerance",.003)
        slot=rule["slot"]
        if (not isinstance(ids,list) or len(set(ids))<2 or len(ids)!=len(set(ids))
                or any(type(j)!=int or not 1<=j<=len(pages) for j in ids)
                or type(slot)!=int or not 0<=tolerance<1):
            raise ValueError("Specify a slot, two or more distinct page numbers and a fractional tolerance")
        boxes=[]
        for number in ids:
            matches=[o for o in reopened["slides"][number-1]["objects"] if o.get("idx")==slot]
            if len(matches)!=1 or not matches[0].get("box"):
                raise ValueError(f"Check placeholder {slot} on page {number}")
            boxes.append(matches[0]["box"])
        deviations=[round(max(axis)-min(axis),6) for axis in zip(*boxes)]
        if max(deviations)>tolerance:
            raise ValueError(f"Placeholder {slot} drift on pages {ids}, x/y/width/height spans {deviations}")
        consistent.append({"pages":ids,"slot":slot,"boxes":boxes,"spans":deviations,"tolerance":tolerance})
    if consistent:
        save_json(out/"slot-consistency.json",consistent)
    for record in records:
        for ref in record.get("require_quotes",[]):
            hits=[ev for ev in evidence if ev["slide"]==record["page"] and ev["status"]=="literal_match"
                  and all(ev["source"].get(k)==ref[k] for k in ("paper","page","quote"))]
            if not hits:
                raise ValueError(f"Missing matched quote on slide {record['page']} for paper page {ref['page']}")
    save_json(out/"template-checks.json",{"size_emu":reopened["size_emu"],"base":template.name,
              "pages":[{"page":i+1,"matches":expected[i]==s["parts"],**s["parts"]}
                       for i,s in enumerate(reopened["slides"])]})
    ledger = {"case_id": plan["case_id"], "pages": records, "audience": plan["audience"],
              "claim_trace":proof,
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
    save_json(out/"slide-plan.json",replay)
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
