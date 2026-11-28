"""Command line:  python -m markscheme.cli --reference format.pdf --photos scheme.pdf -o out.docx"""
import argparse
import json
import os
import sys

from .builder import build_docx
from .layout import analyze_reference


def main(argv=None):
    ap = argparse.ArgumentParser(description="Re-type a marking scheme in the layout of a reference PDF (Bamini Word output).")
    ap.add_argument("--reference", required=True, help="model-format PDF (gives margins, header/footer, fonts)")
    ap.add_argument("--photos", help="PDF or images of the new marking scheme (needs ANTHROPIC_API_KEY)", nargs="*")
    ap.add_argument("--content", help="already-typed content markup (.txt); skips AI transcription")
    ap.add_argument("--save-content", help="write the transcribed markup here so you can review/edit it")
    ap.add_argument("--subject-ta", help="header subject in Tamil, e.g. வணிகக் கல்வி")
    ap.add_argument("--footer-subject", help='e.g. "Business Studies / A/L - 2026"')
    ap.add_argument("--first-page", type=int, help="first page number")
    ap.add_argument("--font", help="Tamil font name to use (default: detected, e.g. Baamini)")
    ap.add_argument("--rotate", default="", help='per-page rotation, e.g. "5:180,6:180,24:90"')
    ap.add_argument("-o", "--out", default="marking_scheme.docx")
    a = ap.parse_args(argv)

    lay = analyze_reference(a.reference)
    lay.update({"header_subject": a.subject_ta, "footer_subject": a.footer_subject,
                "first_page_number": a.first_page, "body_font": a.font})

    if a.content:
        markup = open(a.content, encoding="utf-8").read()
    elif a.photos:
        from PIL import Image
        from .transcribe import pdf_to_images, transcribe
        images = []
        for p in a.photos:
            if p.lower().endswith(".pdf"):
                images += pdf_to_images(open(p, "rb").read())
            else:
                images.append(Image.open(p))
        rot = {int(k): int(v) for k, v in (x.split(":") for x in a.rotate.split(",") if x)}
        markup = transcribe(images, rot, progress=lambda i, n: print(f"transcribing page {i}/{n}", file=sys.stderr))
        if a.save_content:
            open(a.save_content, "w", encoding="utf-8").write(markup)
    else:
        ap.error("give --photos or --content")

    build_docx(markup, lay, a.out, base_dir=os.path.dirname(os.path.abspath(a.content or ".")))
    print(json.dumps({"output": a.out, "font": lay.body_font,
                      "margins_pt": [lay.margin_top, lay.margin_right, lay.margin_bottom, lay.margin_left]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
