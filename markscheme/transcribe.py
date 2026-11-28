"""Photographed / scanned marking-scheme pages -> content markup, using Claude vision.

Each page image is cleaned (rotation, contrast, sharpening), then sent to Claude with
instructions to type ONLY the answers (questions are skipped) in the markup that
builder.py understands. Graphs/diagrams come back as CHARTJSON specs that charts.py
redraws cleanly.
"""
from __future__ import annotations

import base64
import io

import anthropic
from PIL import Image, ImageFilter, ImageOps

from .builder import __doc__ as MARKUP_HELP

MODEL = "claude-opus-5-5"

SYSTEM = f"""You transcribe photographed Sri Lankan exam marking schemes (Tamil medium) into a
plain-text markup used to typeset a Word document. Rules:

1. Type ONLY the answers and their marking notes. Some pages also print the question text
   above each answer - SKIP all question text. Skip page headers/footers, logos and
   department banners.
2. Keep every answer word exactly as printed (Tamil in Unicode, English as printed).
   Do not paraphrase, correct, add or drop content. Keep numbering exactly.
3. Keep the marking introduction / instructions (e.g. "விசேட அறிவுறுத்தல்", total marks)
   and every marks line such as "(01 x 2 விடயங்கள் = 02 புள்ளிகள்)" (use R|...).
4. Output the markup only - no commentary, no code fences.

Markup reference:
{MARKUP_HELP}
Additional tag for graphs and diagrams:
  CHARTJSON|{{json}}|width_in   redraw a graph cleanly. JSON keys: xlabel, ylabel, title,
     xlim [a,b], ylim [a,b], lines: [{{"points": [[x,y],...], "label": "D", "style": "-" or "--",
     "smooth": false}}], points: [{{"xy": [x,y], "label": "E"}}],
     texts: [{{"xy": [x,y], "text": "..."}}], arrows: [{{"from": [x,y], "to": [x,y]}}],
     fills: [{{"points": [[x,y],...], "label": "..."}}], guides: [{{"xy":[x,y]}}] (dashed drop
     lines to both axes). Use a 0-10 coordinate system that preserves the shape and the
     relative positions of every curve, label and point. Tamil text in labels is allowed.
  Tables of answers use TABLE ... ENDTABLE, never ASCII art.

Example:
TITLE|2026|வணிகக் கல்வி II|விடைகள்
C|பகுதி I
L|1.|(i) (அ)|1.|உணவு
L|||2.|சுகாதாரம்
R|(01 x 2 விடயங்கள் = 02 புள்ளிகள்)
L||(ஆ)||நுகர்வோருக்கான கவர்ச்சி அதிகரித்து ... இலாபம் உயர்வடைதல்.
R|(02 புள்ளிகள்)
"""


def clean_image(img: Image.Image, rotate: int = 0, max_side: int = 2200) -> Image.Image:
    """Rotate, grey-scale, stretch contrast and sharpen a phone photo of a page."""
    img = ImageOps.exif_transpose(img)
    if rotate:
        img = img.rotate(-rotate, expand=True)
    g = ImageOps.grayscale(img)
    g = ImageOps.autocontrast(g, cutoff=1)
    g = g.filter(ImageFilter.UnsharpMask(radius=2, percent=120, threshold=2))
    g.thumbnail((max_side, max_side), Image.LANCZOS)
    return g


def _b64png(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return base64.standard_b64encode(buf.getvalue()).decode()


def pdf_to_images(pdf_bytes: bytes, dpi: int = 150) -> list[Image.Image]:
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(pdf_bytes)
    return [pdf[i].render(scale=dpi / 72).to_pil() for i in range(len(pdf))]


def transcribe_page(client: anthropic.Anthropic, img: Image.Image, page_no: int,
                    previous_tail: str = "", hint: str = "") -> str:
    content = [
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": _b64png(img)}},
        {"type": "text", "text": (
            f"Page {page_no}. If the image is rotated or upside down, read it in the correct orientation.\n"
            + (f"The previous page ended with:\n{previous_tail}\nContinue from there (do not repeat it).\n" if previous_tail else "")
            + (f"Notes from the user: {hint}\n" if hint else "")
            + "Transcribe the answers on this page into the markup.")},
    ]
    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=32000,
        system=SYSTEM,
        output_config={"effort": "high"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": content}],
    ) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason == "refusal":
        raise RuntimeError(f"Page {page_no}: the model declined to transcribe this page.")
    text = "".join(b.text for b in msg.content if b.type == "text").strip()
    if text.startswith("```"):
        text = text.strip("`\n").split("\n", 1)[-1]
    return text


def transcribe(images: list[Image.Image], rotations: dict[int, int] | None = None,
               hint: str = "", progress=None) -> str:
    """Transcribe all pages in order and return one markup document."""
    client = anthropic.Anthropic()
    rotations = rotations or {}
    out, tail = [], ""
    for i, img in enumerate(images, 1):
        if progress:
            progress(i, len(images))
        page = transcribe_page(client, clean_image(img, rotations.get(i, 0)), i, tail, hint)
        out.append(f"# --- page {i} ---\n{page}")
        tail = "\n".join(page.splitlines()[-6:])
    return "\n".join(out) + "\n"
