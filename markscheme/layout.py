"""Read the page layout of a reference ("model format") PDF.

Extracts page size, body margins, header/footer text + rule lines, body font and size,
and the first page number, so the generated Word file reproduces the same design.
"""
from __future__ import annotations

import collections
import json
import re
from dataclasses import dataclass, field, asdict

import pdfplumber

PT_PER_INCH = 72.0


@dataclass
class Layout:
    page_width: float = 595.3          # points
    page_height: float = 841.9
    margin_left: float = 46.0
    margin_right: float = 42.0
    margin_top: float = 72.0
    margin_bottom: float = 76.0
    header_distance: float = 40.0
    footer_distance: float = 40.0
    body_font: str = "Baamini"         # legacy Tamil font used for Tamil text
    latin_font: str = "Times New Roman"
    body_size: float = 12.0
    header_size: float = 11.0
    footer_size: float = 11.0
    page_number_font: str = "Calibri"
    first_page_number: int = 1
    # header/footer text for odd and even pages. Tamil parts are stored as Unicode.
    header_odd_left: str = ""
    header_odd_right: str = ""
    header_even_left: str = ""
    header_even_right: str = ""
    footer_odd_left: str = ""
    footer_odd_right: str = ""
    footer_even_left: str = ""
    footer_even_right: str = ""
    publisher: str = ""
    footer_subject: str = ""
    header_subject: str = ""           # Unicode Tamil, e.g. "வணிகக் கல்வி"
    header_exam: str = "கல்விப் பொதுத் தராதரப் பத்திர (உயர் தர)ப் பரீட்சை"
    header_rule: bool = True
    footer_double_rule: bool = True
    notes: list = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, s: str) -> "Layout":
        d = json.loads(s)
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})

    def update(self, overrides: dict):
        for k, v in (overrides or {}).items():
            if k in self.__dataclass_fields__ and v not in (None, ""):
                setattr(self, k, v)
        return self


LEGACY_TAMIL_HINTS = ("amini", "theepan", "tam", "vanavil", "kalaham", "stmzh", "tscu", "tab")


def _clean_font(name: str) -> str:
    name = name.split("+", 1)[-1]
    return name.split(",")[0].strip()


def _hlines(page):
    """Horizontal rules (thin rects + lines) as (y, x0, x1, thickness)."""
    out = []
    for r in page.rects:
        h = abs(r["bottom"] - r["top"])
        if h <= 4 and (r["x1"] - r["x0"]) > page.width * 0.5:
            out.append((r["top"], r["x0"], r["x1"], h))
    for l in page.lines:
        if abs(l["top"] - l["bottom"]) < 1 and (l["x1"] - l["x0"]) > page.width * 0.5:
            out.append((l["top"], l["x0"], l["x1"], l.get("linewidth", 0.5)))
    return sorted(out)


def _line_text(words):
    words = sorted(words, key=lambda w: w["x0"])
    return " ".join(w["text"] for w in words)


def analyze_reference(pdf_path: str, max_pages: int = 6) -> Layout:
    lay = Layout()
    with pdfplumber.open(pdf_path) as pdf:
        pages = pdf.pages[:max_pages]
        p0 = pages[0]
        lay.page_width, lay.page_height = float(p0.width), float(p0.height)

        fonts = collections.Counter()
        sizes = collections.Counter()
        lefts, rights, tops, bottoms = [], [], [], []
        header_ys, footer_ys, rule_spans = [], [], []
        page_infos = []
        for pg in pages:
            words = pg.extract_words(extra_attrs=["fontname", "size"])
            if not words:
                continue
            rules = _hlines(pg)
            top_rules = [r for r in rules if r[0] < pg.height * 0.2]
            bot_rules = [r for r in rules if r[0] > pg.height * 0.8]
            head_y = top_rules[0][0] if top_rules else None
            foot_y = bot_rules[0][0] if bot_rules else None
            if head_y:
                header_ys.append(head_y)
            if foot_y:
                footer_ys.append(foot_y)
                rule_spans.append((bot_rules[0][1], bot_rules[0][2]))
            body = [w for w in words if (head_y is None or w["top"] > head_y) and (foot_y is None or w["bottom"] < foot_y)]
            head = [w for w in words if head_y is not None and w["bottom"] <= head_y + 1]
            foot = [w for w in words if foot_y is not None and w["top"] >= foot_y]
            for w in body:
                fonts[_clean_font(w["fontname"])] += len(w["text"])
                sizes[round(w["size"], 1)] += len(w["text"])
                lefts.append(w["x0"]); rights.append(w["x1"])
                tops.append(w["top"]); bottoms.append(w["bottom"])
            page_infos.append((head, foot, pg.width, len(foot_rules := bot_rules)))

        # body margins: robust percentiles
        def pct(vals, q):
            vals = sorted(vals)
            return vals[min(len(vals) - 1, max(0, int(len(vals) * q)))] if vals else None

        if lefts:
            lay.margin_left = round(pct(lefts, 0.01), 1)
            lay.margin_right = round(lay.page_width - pct(rights, 0.995), 1)
            lay.margin_top = round(pct(tops, 0.005) - 4, 1)
            lay.margin_bottom = round(lay.page_height - pct(bottoms, 0.995) - 2, 1)
        if rule_spans:
            # Word draws paragraph borders ~4pt outside the text block
            x0 = min(r[0] for r in rule_spans); x1 = max(r[1] for r in rule_spans)
            lay.margin_left = round(x0 + 4, 1)
            lay.margin_right = round(lay.page_width - x1 + 4, 1)
        if header_ys:
            lay.header_distance = round(max(18.0, min(header_ys) - 20), 1)
            lay.header_rule = True
        if footer_ys:
            lay.footer_distance = round(max(18.0, lay.page_height - min(footer_ys) - 24), 1)
            lay.footer_double_rule = True

        tamil_fonts = [f for f, _ in fonts.most_common() if any(h in f.lower() for h in LEGACY_TAMIL_HINTS)]
        if tamil_fonts:
            # Prefer a Bamini-family font when present (body text)
            bam = [f for f in tamil_fonts if "amini" in f.lower()]
            lay.body_font = bam[0] if bam else tamil_fonts[0]
        if sizes:
            lay.body_size = float(sizes.most_common(1)[0][0])

        # header/footer texts: store raw (legacy-encoded) text in notes, plus Latin text directly
        nums = []
        for i, (head, foot, width, _) in enumerate(page_infos):
            hl = [w for w in head if w["x1"] < width / 2]
            hr = [w for w in head if w["x0"] >= width / 2]
            fl = [w for w in foot if w["x1"] < width * 0.4]
            fr = [w for w in foot if w["x0"] > width * 0.6]
            fc = [w for w in foot if w["x0"] >= width * 0.4 and w["x1"] <= width * 0.6]
            for w in fc:
                if re.fullmatch(r"\d{1,4}", w["text"]):
                    nums.append((i, int(w["text"])))
                    lay.page_number_font = _clean_font(w["fontname"])
            lay.notes.append({
                "page_index": i,
                "header_left_raw": _line_text(hl), "header_right_raw": _line_text(hr),
                "footer_left": _line_text(fl), "footer_right": _line_text(fr),
            })
        if nums:
            i, n = nums[0]
            lay.first_page_number = n - i
        # footer texts are usually Latin (publisher, subject/year) -> reuse as-is
        for note in lay.notes:
            num = lay.first_page_number + note["page_index"]
            side = "odd" if num % 2 else "even"
            if not getattr(lay, f"footer_{side}_left"):
                setattr(lay, f"footer_{side}_left", note["footer_left"])
                setattr(lay, f"footer_{side}_right", note["footer_right"])
        # publisher = footer text common to odd and even pages; the other side is the subject line
        texts = collections.Counter()
        for note in lay.notes:
            for k in ("footer_left", "footer_right"):
                if note[k]:
                    texts[note[k].rstrip(")").strip()] += 1
        if texts:
            # the subject line carries a year (e.g. "Economics / A/L - 2025"); the other is the publisher
            ranked = sorted(texts, key=lambda t: (bool(re.search(r"(19|20)\d\d", t)), -texts[t]))
            lay.publisher = ranked[0]
            subj = [t for t in ranked if re.search(r"(19|20)\d\d", t)]
            lay.footer_subject = subj[0] if subj else ""
    return lay


if __name__ == "__main__":
    import sys
    print(analyze_reference(sys.argv[1]).to_json())
