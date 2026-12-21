"""Compose confirmed labels in original pixel coordinates; measure bounds and off-mask differences."""
import hashlib
import json
import sys
import re
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFont


@lru_cache(maxsize=12)
def cmap(path, index):
    from fontTools.ttLib import TTFont
    with TTFont(path,fontNumber=index,lazy=True) as tt:
        return set(tt.getBestCmap() or {})


def wrap_lines(text, draw, font, width, keep=()):
    """Minimize raggedness without changing characters or splitting locked expressions."""
    lines=[]
    for part in text.split("\n"):
        if not part:
            lines.append("")
            continue
        cuts={len(part)}
        for i in range(1,len(part)):
            if part[i].isspace() or part[i] in "，。；、！？：）】％,.;:%)]" or part[i-1] in "（【([":
                continue
            if part[i-1].isspace() or re.search(r"[\u3400-\u9fff]",part[i-1:i+1]):
                cuts.add(i)
        for unit in keep:
            for m in re.finditer(re.escape(unit),part):
                cuts.difference_update(range(m.start()+1,m.end()))
        options={0:(0,0.,[])}
        for j in sorted(cuts):
            candidates=[]
            for i in sorted(options,reverse=True):
                piece=part[i:j]
                occupied=draw.textlength(piece,font=font)
                if occupied>width:
                    break
                n,cost,prior=options[i]
                candidates.append((n+1,cost+(width-occupied)**2,prior+[piece]))
            if candidates:
                options[j]=min(candidates)
        if len(part) not in options:
            return None
        lines.extend(options[len(part)][2])
    return "\n".join(lines)


def contrast_measure(before,after,ink,bbox):
    def luminance(rgb):
        channels=[v/255 for v in rgb]
        linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in channels]
        return sum(a*b for a,b in zip(linear,(.2126,.7152,.0722)))
    def flatten(im):
        crop=im.crop(bbox)
        back=Image.new("RGB",crop.size,"white")
        back.paste(crop,mask=crop.getchannel("A"))
        return back
    # Sample dense ink rather than the antialiased fringe, on a white viewing surface.
    a,b=flatten(before),flatten(after)
    mask=ink.crop(bbox)
    values=[]
    for y in range(mask.height):
        for x in range(mask.width):
            if mask.getpixel((x,y))<220:
                continue
            v,w=sorted((luminance(a.getpixel((x,y))),luminance(b.getpixel((x,y)))))
            values.append((w+.05)/(v+.05))
    values.sort()
    return {"pixels":len(values),"p10":values[(len(values)-1)//10] if values else None}


def delta(a,b):
    r,g,bl,alpha = ImageChops.difference(a,b).split()
    return ImageChops.lighter(ImageChops.lighter(r,g),ImageChops.lighter(bl,alpha))


def support(mask):
    return mask.point([0]+[255]*255)


def touches(a,b):
    return ImageChops.darker(a,b).getbbox() is not None


def proof(original, final, region, dest):
    """Write the original, saved output and nonzero difference at native resolution."""
    x,y,r,b=region
    bounds=max(0,x-10),max(0,y-10),min(original.width,r+10),min(original.height,b+10)
    a=original.crop(bounds)
    z=final.crop(bounds)
    frame=Image.new("RGBA",(3*a.width+8,a.height),"#d2d9e4")
    frame.alpha_composite(a,(0,0))
    frame.alpha_composite(z,(a.width+4,0))
    frame.paste(support(delta(a,z)).convert("RGBA"),(2*a.width+8,0))
    frame.save(dest)
    return {"file":dest.name,"crop":list(bounds),"order":["before","after","changed"]}


def valid_box(box, size):
    a, b, c, d = box
    if not (0 <= a < c <= size[0] and 0 <= b < d <= size[1]):
        raise ValueError(f"Rectangle outside canvas: {box}")
    return a, b, c-1, d-1


def layout(item, size):
    x, y, right, bottom = item["box"]
    valid_box(item["box"], size)
    label = item["text"]
    if not label:
        if not item.get("delete"):
            raise ValueError("Deletion requires explicit delete=true")
        return None
    display = item.get("lines",label)
    keep=item.get("keep_together",[])
    if not isinstance(keep,list) or any(not isinstance(s,str) or not s.strip() or s not in label or "\n" in s for s in keep):
        raise ValueError(f"Check protected expressions in {item['id']}")
    if display.replace("\n","") != label.replace("\n",""):
        raise ValueError("Only line breaks may be added to confirmed wording")
    if any(display.count(s)!=label.count(s) for s in keep):
        raise ValueError(f"Manual break splits a protected expression in {item['id']}")
    pad = item.get("padding",2)
    if pad < 0 or item["min_px"] < 1:
        raise ValueError("Invalid padding or font size")
    probe = ImageFont.truetype(item["font"],item["min_px"],index=item.get("index",0))
    chars = cmap(probe.path,item.get("index",0))
    missing = [f"U+{ord(c):04X}" for c in sorted(set(label)) if not c.isspace() and ord(c) not in chars]
    if missing:
        raise ValueError(f"Missing glyphs for {item['id']}: {missing}")
    draw = ImageDraw.Draw(Image.new("L",(1,1)))
    align=item.get("align","center")
    if align not in ("left","center","right"):
        raise ValueError("Use left, center or right alignment")
    for pixels in range(item["max_px"],item["min_px"]-1,-1):
        font = ImageFont.truetype(item["font"],pixels,index=item.get("index",0))
        if item.get("wrap") and "lines" not in item:
            display = wrap_lines(label,draw,font,right-x-2*pad,keep)
            if display is None:
                continue
        gap = max(1,round(pixels*.16))
        a,b,c,d = draw.multiline_textbbox((0,0),display,font=font,spacing=gap,align=align)
        if c-a+2*pad <= right-x and d-b+2*pad <= bottom-y:
            left={"left":x+pad-a,"center":(x+right-c+a)//2-a,"right":right-pad-c}[align]
            pos = (left,(y+bottom-d+b)//2-b)
            return font,gap,pos,display,align
    raise ValueError(f"Allow more space or confirm a new line break for {item['id']}")


def compose(original, plan, out):
    spec = json.loads(plan.read_text(encoding="utf-8-sig"))
    digest=hashlib.sha256(original.read_bytes()).hexdigest()
    if spec.get("original_sha256",digest)!=digest:
        raise ValueError("Original image differs from the approved revision")
    wording_hash=None
    if "wording_file" in spec:
        blob=(plan.parent/spec["wording_file"]).read_bytes()
        approved=json.loads(blob.decode("utf-8-sig"))
        wording_hash=hashlib.sha256(blob).hexdigest()
        if approved["language"]!=spec["language"]:
            raise ValueError("Wording revision in a different language")
        expected=approved["labels"]
        if not isinstance(expected,dict) or set(expected)!={v["id"] for v in spec["labels"]}:
            raise ValueError("Wording IDs differ from the correction list")
        for item in spec["labels"]:
            ref=expected[item["id"]]
            if any(ref[k]!=item[k] for k in ("before","text")):
                raise ValueError(f"Check approved wording, symbols and units for {item['id']}")
    with Image.open(original) as source:
        base = source.convert("RGBA")
        metadata = {k:source.info[k] for k in ("icc_profile","dpi") if source.info.get(k)}
    canvas = base.copy()
    allowed = Image.new("L", base.size)
    overlap = Image.new("L", base.size)
    reports = []
    if len({i["id"] for i in spec["labels"]}) != len(spec["labels"]):
        raise ValueError("Use a unique ID per correction")
    if tuple(spec["size"]) != base.size:
        raise ValueError("Map label boxes back to original pixels")
    for item in spec["labels"]:
        patch = Image.new("L", base.size)
        draw = ImageDraw.Draw(patch)
        for box in item["erase"]:
            draw.rectangle(valid_box(box,base.size),fill=255)
        if "mask" in item:
            mask = Image.open(plan.parent/item["mask"]).convert("L")
            if mask.size != base.size:
                raise ValueError("Mask size mismatch")
            patch = ImageChops.multiply(patch,mask)
        if not patch.getbbox():
            raise ValueError("Missing erasure area")
        if touches(patch,ImageChops.lighter(allowed,overlap)):
            raise ValueError("Erasure overlaps a previous correction")
        previous = canvas.copy()
        new = layout(item, base.size)
        if item.get("background_image"):
            fill = Image.open(plan.parent/item["background_image"]).convert("RGBA")
            if fill.size != base.size:
                raise ValueError("Use an aligned, full-size restoration")
        else:
            fill = Image.new("RGBA", base.size, item["background"])
        canvas.paste(fill,(0,0),patch)
        report = {"id":item["id"],"before":item["before"],"expected":item["text"],"erased":item["erase"]}
        if new:
            font,gap,pos,display,align = new
            ink = Image.new("L", base.size)
            ImageDraw.Draw(ink).multiline_text(pos,display,font=font,fill=255,spacing=gap,align=align)
            bbox = ink.getbbox()
            if not bbox:
                raise ValueError("No visible glyphs")
            x,y,r,b=item["box"]
            if bbox[0]<x or bbox[1]<y or bbox[2]>r or bbox[3]>b:
                raise ValueError(f"Ink extends past approved label area for {item['id']}")
            ink_box = Image.new("L",base.size)
            ImageDraw.Draw(ink_box).rectangle(valid_box(bbox,base.size),fill=255)
            if ImageChops.multiply(ImageChops.lighter(allowed,overlap),ink_box).getbbox():
                raise ValueError("Text bounds overlap")
            overlap = ImageChops.lighter(overlap,ink_box)
            before_ink = canvas.copy()
            canvas.paste(Image.new("RGBA",base.size,item["color"]),(0,0),ink)
            visible = sum(delta(before_ink,canvas).histogram()[1:])
            if not visible:
                raise ValueError("Label invisible on restored background")
            contrast=contrast_measure(before_ink,canvas,ink,bbox)
            threshold=item.get("min_contrast",spec.get("min_contrast"))
            if threshold is not None and (not 1<=threshold<=21 or contrast["p10"] is None or contrast["p10"]<threshold):
                raise ValueError(f"Check text contrast on the restored background for {item['id']}")
            report.update(contrast_on_white=contrast,keep_together=item.get("keep_together",[]))
            report.update(glyph_coverage=True, visible_ink_pixels=visible,align=align)
            allowed = ImageChops.lighter(allowed,ink)
            report.update(font=font.getname(),pixel_size=font.size,ink_bounds=bbox,lines=display)
            report["font_sha256"]=hashlib.sha256(Path(font.path).read_bytes()).hexdigest()
            report["font_index"]=item.get("index",0)
            report["wording_preserved"]=display.replace("\n","")==item["text"].replace("\n","")
        allowed = ImageChops.lighter(allowed,patch)
        report["changed_pixels"] = sum(delta(previous,canvas).histogram()[1:])
        report["changed_bbox"]=delta(previous,canvas).getbbox()
        if not report["changed_pixels"] and item.get("require_change"):
            raise ValueError(f"No change to required correction {item['id']}")
        report["review"]=("no pixel change, check target" if report["changed_pixels"]==0
                          else "compare saved pixels with reference wording and protected objects")
        reports.append(report)
    if spec.get("protect"):
        keep = Image.open(plan.parent/spec["protect"]).convert("L")
        if keep.size != base.size or touches(keep,allowed):
            raise ValueError("Correction overlaps a protected region")
    out.mkdir(exist_ok=True,parents=True)
    dest = out / "figure.png"
    if dest.resolve()==original.resolve():
        raise ValueError("Preserve original image and choose a separate output folder")
    canvas.save(dest,**metadata)
    final = Image.open(dest).convert("RGBA")
    if delta(final,canvas).getbbox():
        raise ValueError("Saved PNG differs from the composition")
    difference = delta(base,final)
    outside = ImageChops.subtract(difference,support(allowed))
    if outside.getbbox():
        raise ValueError("Unexpected changes outside the approved area")
    if spec.get("proof"):
        for n,entry in enumerate(reports,1):
            boxes=entry["erased"]+([entry["ink_bounds"]] if "ink_bounds" in entry else [])
            region=[fn(b[j] for b in boxes) for j,fn in enumerate([min,min,max,max])]
            entry["proof"]=proof(base,final,region,out/f"label-{n:03d}.png")
    report = {"language":spec["language"],"original_sha256":digest,"wording_sha256":wording_hash,
              "output_sha256":hashlib.sha256(dest.read_bytes()).hexdigest(),
              "size":list(final.size),"outside_changed":sum(outside.histogram()[1:]),"labels":reports,
              "review":"Layout and pixel checks only. Confirm glyphs, scientific content and surrounding geometry visually."}
    (out/"labels_check.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("labels",len(reports),"outside_changed",report["outside_changed"])


if __name__ == "__main__":
    compose(*map(Path,sys.argv[1:]))
