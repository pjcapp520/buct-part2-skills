"""Compose confirmed labels in original pixel coordinates; measure bounds and off-mask differences."""
import hashlib
import json
import sys
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFont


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
    if display.replace("\n","") != label.replace("\n",""):
        raise ValueError("Only line breaks may be added to confirmed wording")
    pad = item.get("padding",2)
    draw = ImageDraw.Draw(Image.new("L",(1,1)))
    for pixels in range(item["max_px"],item["min_px"]-1,-1):
        font = ImageFont.truetype(item["font"],pixels,index=item.get("index",0))
        gap = max(1,round(pixels*.16))
        a,b,c,d = draw.multiline_textbbox((0,0),display,font=font,spacing=gap,align="center")
        if c-a+2*pad <= right-x and d-b+2*pad <= bottom-y:
            pos = ((x+right-c+a)//2-a,(y+bottom-d+b)//2-b)
            return font,gap,pos,display
    raise ValueError(f"Allow more space or confirm a new line break for {item['id']}")


def compose(original, plan, out):
    spec = json.loads(plan.read_text(encoding="utf-8-sig"))
    base = Image.open(original).convert("RGBA")
    canvas = base.copy()
    allowed = Image.new("L", base.size)
    overlap = Image.new("L", base.size)
    reports = []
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
        if ImageChops.multiply(patch,overlap).getbbox():
            raise ValueError("Erasure would overwrite a previously typeset label")
        new = layout(item, base.size)
        if item.get("background_image"):
            fill = Image.open(plan.parent/item["background_image"]).convert("RGBA")
            if fill.size != base.size:
                raise ValueError("Use an aligned, full-size restoration")
        else:
            fill = Image.new("RGBA", base.size, item["background"])
        canvas.paste(fill,(0,0),patch)
        allowed = ImageChops.lighter(allowed,patch)
        report = {"id":item["id"],"before":item["before"],"expected":item["text"],"erased":item["erase"]}
        if new:
            font,gap,pos,display = new
            ink = Image.new("L", base.size)
            ImageDraw.Draw(ink).multiline_text(pos,display,font=font,fill=255,spacing=gap,align="center")
            bbox = ink.getbbox()
            if not bbox:
                raise ValueError("No visible glyphs")
            ink_box = Image.new("L",base.size)
            ImageDraw.Draw(ink_box).rectangle(valid_box(bbox,base.size),fill=255)
            if ImageChops.multiply(overlap,ink_box).getbbox():
                raise ValueError("Text bounds overlap")
            overlap = ImageChops.lighter(overlap,ink_box)
            canvas.paste(Image.new("RGBA",base.size,item["color"]),(0,0),ink)
            allowed = ImageChops.lighter(allowed,ink)
            report.update(font=font.getname(),pixel_size=font.size,ink_bounds=bbox,lines=display)
        reports.append(report)
    if spec.get("protect"):
        keep = Image.open(plan.parent/spec["protect"]).convert("L")
        if keep.size != base.size or ImageChops.multiply(keep,allowed).getbbox():
            raise ValueError("Correction overlaps a protected region")
    out.mkdir(exist_ok=True,parents=True)
    dest = out / "figure.png"
    canvas.save(dest)
    final = Image.open(dest).convert("RGBA")
    changed = ImageChops.difference(base,final)
    channels = changed.split()
    difference = ImageChops.lighter(ImageChops.lighter(*channels[:2]),ImageChops.lighter(*channels[2:]))
    outside = ImageChops.subtract(difference,allowed.point(lambda v:255 if v else 0))
    report = {"language":spec["language"],"original_sha256":hashlib.sha256(original.read_bytes()).hexdigest(),
              "size":list(final.size),"outside_changed":sum(outside.histogram()[1:]),"labels":reports,
              "review":"Layout and pixel checks only. Confirm glyphs, scientific content and surrounding geometry visually."}
    (out/"labels_check.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("labels",len(reports),"outside_changed",report["outside_changed"])


if __name__ == "__main__":
    compose(*map(Path,sys.argv[1:]))
