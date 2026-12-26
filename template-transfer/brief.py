"""Compile a short reviewed brief into native slides or a replayable plan."""
import argparse
import json
import os
from pathlib import Path
from copy import deepcopy
from collections import defaultdict
import deck


def slots(info, master, layout):
    choices=[l for l in info["layouts"] if l["master"]==master and
             (l["layout"]==layout if type(layout) is int else l["name"]==layout)]
    if len(choices)!=1:
        raise ValueError(f"Choose one layout on master {master}, found {len(choices)} for {layout}")
    item=choices[0]
    usable=[s for s in item["slots"] if s.get("box") and
            s["placeholder"].split()[0] not in ("DATE","FOOTER","SLIDE_NUMBER","HEADER")]
    def resolve(key):
        def target(slot):
            kind=slot["placeholder"].split()[0]
            if type(key) is int:
                return slot["idx"]==key
            if key=="title":
                return kind in ("TITLE","CENTER_TITLE","VERTICAL_TITLE")
            if key=="body":
                return kind in ("BODY","OBJECT","SUBTITLE","VERTICAL_BODY","VERTICAL_OBJECT")
            return slot["name"]==key
        matches=[s for s in usable if target(s)]
        if len(matches)!=1:
            raise ValueError(f"Layout {layout}: {key} matched {len(matches)} slots. Use the actual idx.")
        return matches[0]["idx"]
    return item["layout"],resolve


def find_edits(page,original):
    # Match all requests against the same initial text. Never do a global replacement.
    entries=[]
    for shape in original["objects"]:
        if shape.get("text"):
            entries.append((shape["id"],None,None,shape["text"]))
        for r,row in enumerate(shape.get("table",[])):
            for c,txt in enumerate(row):
                entries.append((shape["id"],r,c,txt))
    grouped=defaultdict(list)
    for change in page.pop("replace",[]):
        if set(change)-{"id","row","col","old","new"}:
            raise ValueError("Unsupported search field. Use id, row, col, old and new.")
        old,new=change["old"],change["new"]
        if not old or old==new or any(x in old+new for x in "\n\r\v"):
            raise ValueError("Use a nonempty old phrase in a single paragraph, with a distinct replacement")
        hits=[]
        for key in entries:
            i,r,c,before=key
            if any(change.get(k,v)!=v for k,v in zip(("id","row","col"),(i,r,c))):
                continue
            start=before.find(old)
            while start>=0:
                hits.append((key,start))
                start=before.find(old,start+1)
        if len(hits)!=1:
            raise ValueError(f"Slide {original['page']}: phrase {old!r} has {len(hits)} targets. Add a shape id or a cell.")
        key,start=hits[0]
        grouped[key].append((start,old,new))
    for (i,r,c,before),jobs in grouped.items():
        item=dict(id=i,before=before,edits=[])
        if r is not None:
            item.update(kind="cell",row=r,col=c)
        stop=len(before)
        final=before
        for pos,old,new in sorted(jobs,reverse=True):
            if pos+len(old)>stop:
                raise ValueError("Overlapping replacements")
            item["edits"].append(dict(paragraph=before[:pos].count("\n"),old=old,new=new))
            final=final[:pos]+new+final[pos+len(old):]
            stop=pos
        page["objects"].append(dict(item,text=final))
    if any("slot" in o for o in page["objects"]):
        raise ValueError("Address in-place changes by original id")
    touched={o["id"] for o in page["objects"] if "id" in o}
    untouched={o["id"] for o in original["objects"]}-touched
    page["protect_ids"]=sorted(untouched|set(page.get("protect_ids",[])))
    if not page.get("notes") and original["notes"].strip():
        page["keep_notes"]=True


def compile_plan(file):
    plan=json.loads(file.read_text(encoding="utf-8-sig"))
    root=file.parent
    if len(plan["pages"])!=plan["count"] or not plan["audience"]:
        raise ValueError("Check audience and exact slide count against the work order")
    source=deck.inventory(root/plan["source"]) if plan.get("source") else None
    mode=plan.get("mode","author")
    if mode not in ("author","in_place","transfer"):
        raise ValueError("Use author, in_place or transfer")
    if mode!="author" and not source:
        raise ValueError("Choose an actual source deck")
    edit=mode=="in_place"
    if edit and len(source["slides"])!=plan["count"]:
        raise ValueError("Use a page-for-page source for in-place editing")
    if mode=="transfer":
        plan["require_coverage"]=True
    template=None if edit else deck.inventory(root/plan["template"])
    defaults=plan.pop("defaults",{})
    if set(defaults)-{"master","layout","slot_typography","reserved_boxes"}:
        raise ValueError("Only share layout and typography rules. Supply science separately per page.")
    elapsed=0
    audit=[]
    for n,page in enumerate(plan["pages"],1):
        for k,v in defaults.items():
            page.setdefault(k,deepcopy(v))
        page.setdefault("objects",[])
        if type(page.get("seconds")) not in (int,float) or not page["seconds"]>0:
            raise ValueError(f"Check speaking time on page {n}")
        for key in ("claim","uncertainty","change"):
            if not isinstance(page.get(key),str) or not page[key].strip():
                raise ValueError(f"Write a specific {key} for page {n}")
        for cite in page.pop("cite",[]):
            ref=dict(paper=cite["paper"],page=cite["page"],quote=cite["quote"])
            if "block" in cite:
                ref.update(block=cite["block"])
            if not ref["quote"].strip():
                raise ValueError("Use evidence instead of cite for visual sources")
            if not isinstance(page.setdefault("evidence",[]),list):
                raise ValueError("Use an array for evidence with cite")
            page["evidence"].append(ref)
            if "literal" in cite:
                page.setdefault("claim_checks",[]).append(dict(ref=ref,**{
                    k:cite[k] for k in ("literal","slot","id","in_notes") if k in cite}))
        if not page.get("evidence"):
            raise ValueError(f"Missing evidence on page {n}")
        if edit:
            if set(page)&{"title","body","take"}:
                raise ValueError("For in_place use replace or addressed objects")
            find_edits(page,source["slides"][n-1])
        else:
            if "replace" in page:
                raise ValueError("replace needs in_place")
            page["layout"],resolve=slots(template,page.get("master",0),page["layout"])
            content=[]
            for k in ("title","body"):
                if k in page:
                    val=page.pop(k)
                    if not isinstance(val,str) or not val.strip():
                        raise ValueError("Provide editable text for title or body")
                    content.append(dict(slot=resolve(k),text=val))
            for binding in page.pop("take",[]):
                if mode!="transfer":
                    raise ValueError("take needs transfer")
                if "slot" in binding and "box" in binding or not set(binding)&{"slot","box"}:
                    raise ValueError("Provide exactly one target slot or box")
                take=deepcopy(binding)
                i=take.pop("page",n)
                key=take.pop("id")
                if set(take)-{"slot","box","pt","cells","evidence","name"}:
                    raise ValueError("Use full objects for other native options")
                content.append(dict(kind="native",from_page=i,from_id=key,**take))
            page["objects"]=content+page["objects"]
            for obj in page["objects"]:
                if "slot" in obj:
                    obj["slot"]=resolve(obj["slot"])
            for check in page.get("claim_checks",[]):
                if "slot" in check:
                    check["slot"]=resolve(check["slot"])
        if not (page.get("notes") or (edit and page.get("keep_notes"))):
            raise ValueError(f"Provide speaker notes on page {n}")
        audit.append(dict(page=n,start=elapsed,end=elapsed+page["seconds"],claim=page["claim"],
                     targets=[{k:o[k] for k in ("id","slot","from_page","from_id","box","kind","row","col","before","text") if k in o}
                              for o in page["objects"]],locked=page.get("protect_ids",[])))
        elapsed+=page["seconds"]
    if elapsed!=plan["seconds"]:
        raise ValueError(f"Page times sum to {elapsed}. Check the declared duration.")
    return plan,audit


def run(file,out,plan_only=False):
    if out.exists() and any(out.iterdir()):
        raise ValueError("Use a fresh working directory")
    plan,audit=compile_plan(file)
    out.mkdir(parents=True,exist_ok=True)
    path=out/"reviewed-plan.json"
    deck.save_json(path,deck.rebase(plan,file.parent,out))
    deck.save_json(out/"review-targets.json",audit)
    if not plan_only:
        deck.build(path,out)
    print("Pages",len(audit),"seconds",audit[-1]["end"],"plan only" if plan_only else "PPTX written, render and review next")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("brief",type=Path)
    p.add_argument("directory",type=Path)
    p.add_argument("--plan-only",action="store_true")
    args=p.parse_args()
    run(args.brief,args.directory,args.plan_only)
