"""Render the actual editable deck. Report missing heading strings, off-page text, fonts and page sizes."""
import argparse
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path

try:
    import pymupdf as pdf
except ImportError:
    import fitz as pdf
from deck import digest, inventory, save_json


def compact(s):
    return "".join(unicodedata.normalize("NFKC", s).split()).casefold()


def review(folder, external=None):
    deck = folder / "presentation.pptx"
    objects = inventory(deck)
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
    with pdf.open(target) as doc:
        if len(doc) != len(objects["slides"]):
            raise ValueError(f"Export has {len(doc)} pages, expected {len(objects['slides'])}")
        for i, page in enumerate(doc):
            preview = folder / f"slide-{i+1:02}.png"
            page.get_pixmap(matrix=pdf.Matrix(1.6, 1.6), alpha=False).save(str(preview))
            body = page.get_text()
            absent, outside = [], []
            for shape in objects["slides"][i]["objects"]:
                if shape.get("text") and compact(shape["text"]) not in compact(body):
                    absent.append(shape["id"])
                if shape.get("box"):
                    x, y, w, h = shape["box"]
                    if min(x, y) < -.001 or max(x+w, y+h) > 1.001:
                        outside.append(shape["id"])
            report["pages"].append({"page": i+1, "preview": preview.name,
                "font_names": sorted({f[3] for f in page.get_fonts()}),
                "verify_text_ids": absent, "off_slide_ids": outside,
                "replacement_character": "\ufffd" in body,
                "size_ok": all(abs(a-b/12700) < 1 for a,b in zip((page.rect.width,page.rect.height),expected))})
    save_json(folder / "render-checks.json", report)
    print("Actual PDF pages rendered:", len(report["pages"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--pdf", type=Path)
    args = parser.parse_args()
    review(args.folder, args.pdf)
