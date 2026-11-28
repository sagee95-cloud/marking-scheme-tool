"""Build the Word (.docx) marking scheme from content markup + reference layout.

Content markup (one instruction per line, fields separated by '|'):

  TITLE|year|subject paper|விடைகள்     boxed title row (like the reference)
  MCQ|2,4,5,3,...                       MCQ answer grid (5 column-pairs, like the reference)
  NOTE|text                             paragraph (supports **bold**)
  L|qno|sub|item|text                   answer line, e.g. L|1.|(i) (அ)|1.|text
  R|text   /  RN|text                   right-aligned marks line (bold / normal)
  C|text                                centred bold line (e.g. பகுதி I)
  A|text   /  B|text                    arrow (➢) / bullet (•) point under the current answer
  T|text                                paragraph aligned with the answer-text column
  BOXC|text                             small centred boxed word (e.g. அல்லது)
  TABLE|h or n|50,50 … ROW|a|b … ROWB|a|b … ENDTABLE
                                        bordered table; 'h' = first row is a bold header;
                                        ROWB = borderless marks row under the table
  FRAC|label|num|den|label|num|den      formula(s) written as fractions
  IMG|path|width_in                     picture / cleaned diagram
  CHART|path-to-json|width_in           chart redrawn cleanly from a JSON spec (see charts.py)
  GAP                                   blank line
  PAGEBREAK                             new page
Tamil is written in Unicode; it is converted to Bamini encoding at build time.
"""
from __future__ import annotations

import os
import re

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Inches, Emu

from .bamini import to_bamini
from .layout import Layout

TAMIL = re.compile(r"[஀-௿]")
BAMINI_SAFE = set("0123456789 ().:?-,!")


# ---------------------------------------------------------------- low-level helpers
def _set_font(run, name, size=None, bold=None):
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts"); rpr.insert(0, rfonts)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(a), name)
    if size:
        run.font.size = Pt(size)
        szcs = OxmlElement("w:szCs"); szcs.set(qn("w:val"), str(int(size * 2))); rpr.append(szcs)
    if bold is not None:
        run.font.bold = bold


def _classify(ch, prev):
    if TAMIL.match(ch):
        return "ta"
    if ch == " ":
        return prev or "ta"
    if ch in BAMINI_SAFE:
        return "ta"
    return "en"


def add_text(par, text, lay: Layout, bold=False, size=None, italic=False):
    """Add mixed Tamil/English text. Tamil (and Bamini-safe punctuation/digits) -> Bamini font,
    everything else -> Latin font. Supports **bold** markup."""
    size = size or lay.body_size
    parts = re.split(r"(\*\*[^*].*?\*\*)", text)
    for part in parts:
        if not part:
            continue
        b = bold
        if re.fullmatch(r"\*\*[^*].*\*\*", part):
            part, b = part[2:-2], True
        # group characters by font class
        runs, cur, cls = [], "", None
        for ch in part:
            c = _classify(ch, cls)
            if cls is not None and c != cls:
                runs.append((cls, cur)); cur = ""
            cur += ch; cls = c
        if cur:
            runs.append((cls, cur))
        # a run of only digits/punct with no Tamil at all, next to English -> keep Latin
        for i, (c, seg) in enumerate(runs):
            if c == "ta" and not TAMIL.search(seg):
                neighbours = [runs[j][0] for j in (i - 1, i + 1) if 0 <= j < len(runs)]
                if neighbours and all(n == "en" for n in neighbours):
                    runs[i] = ("en", seg)
        for c, seg in runs:
            if c == "ta":
                r = par.add_run(to_bamini(seg)); _set_font(r, lay.body_font, size, b)
            else:
                r = par.add_run(seg); _set_font(r, lay.latin_font, size, b)
            if italic:
                r.font.italic = True
    return par


def _pfmt(par, left=0.0, first=0.0, before=0, after=0, align=None, keep_next=False):
    f = par.paragraph_format
    f.left_indent = Inches(left)
    f.first_line_indent = Inches(first)
    f.space_before = Pt(before)
    f.space_after = Pt(after)
    f.line_spacing = 1.0
    if align is not None:
        par.alignment = align
    if keep_next:
        f.keep_with_next = True
    return par


def _border(el_pr, side, val="single", sz=6, space=1, color="000000"):
    bdr = el_pr.find(qn("w:pBdr"))
    if bdr is None:
        bdr = OxmlElement("w:pBdr"); el_pr.append(bdr)
    e = OxmlElement(f"w:{side}")
    e.set(qn("w:val"), val); e.set(qn("w:sz"), str(sz)); e.set(qn("w:space"), str(space)); e.set(qn("w:color"), color)
    bdr.append(e)


def _cell_borders(cell, **sides):
    tcpr = cell._element.get_or_add_tcPr()
    b = tcpr.find(qn("w:tcBorders"))
    if b is None:
        b = OxmlElement("w:tcBorders"); tcpr.append(b)
    for side, val in sides.items():
        e = OxmlElement(f"w:{side}")
        if val:
            e.set(qn("w:val"), "single"); e.set(qn("w:sz"), str(val)); e.set(qn("w:color"), "000000")
        else:
            e.set(qn("w:val"), "nil")
        b.append(e)


def _table_borders(table, sz=4):
    tblpr = table._element.tblPr
    b = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{side}")
        if sz:
            e.set(qn("w:val"), "single"); e.set(qn("w:sz"), str(sz)); e.set(qn("w:color"), "000000")
        else:
            e.set(qn("w:val"), "nil")
        b.append(e)
    tblpr.append(b)


def _table_indent(table, inches):
    tblpr = table._element.tblPr
    ind = OxmlElement("w:tblInd"); ind.set(qn("w:w"), str(int(inches * 1440))); ind.set(qn("w:type"), "dxa")
    tblpr.append(ind)


def _table_fixed(table, widths_in):
    tblpr = table._element.tblPr
    lay = OxmlElement("w:tblLayout"); lay.set(qn("w:type"), "fixed"); tblpr.append(lay)
    table.autofit = False
    for row in table.rows:
        for i, w in enumerate(widths_in):
            row.cells[i].width = Inches(w)
    grid = table._element.tblGrid
    for i, gc in enumerate(grid.findall(qn("w:gridCol"))):
        gc.set(qn("w:w"), str(int(widths_in[i] * 1440)))


def _cell_margins(table, top=30, bottom=30, left=80, right=80):
    tblpr = table._element.tblPr
    m = OxmlElement("w:tblCellMar")
    for side, v in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        e = OxmlElement(f"w:{side}"); e.set(qn("w:w"), str(v)); e.set(qn("w:type"), "dxa"); m.append(e)
    tblpr.append(m)


def _no_split_rows(table, header_rows=0):
    for i, row in enumerate(table.rows):
        trpr = row._tr.get_or_add_trPr()
        cs = OxmlElement("w:cantSplit"); trpr.append(cs)
        if i < header_rows:
            h = OxmlElement("w:tblHeader"); trpr.append(h)


def _keep_rows_together(table, upto=None):
    rows = table.rows if upto is None else table.rows[:upto]
    for row in rows:
        for c in row.cells:
            for p in c.paragraphs:
                p.paragraph_format.keep_with_next = True


def _add_field(par, instr, font, size):
    r = par.add_run(); _set_font(r, font, size)
    f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin"); r._element.append(f1)
    r2 = par.add_run(); _set_font(r2, font, size)
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = instr; r2._element.append(it)
    r3 = par.add_run(); _set_font(r3, font, size)
    f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "end"); r3._element.append(f2)


# ---------------------------------------------------------------- document builder
ARROW, BULLET = "\uF0D8", "\u2022"


class SchemeBuilder:
    # horizontal positions (inches from left margin)
    # columns measured from the model PDF: qno 0", (i) 0.32", item/bullet 0.63", text 0.88"
    QN, ROMAN, LETTER = 0.0, 0.32, 0.64
    ITEM, TEXT = 0.64, 0.89             # sub-question without (அ)/(ஆ)
    L_ITEM, L_TEXT = 0.98, 1.25         # sub-question that has (அ)/(ஆ) labels
    C_ITEM, C_TEXT = 0.32, 0.6          # compact (question has no sub-labels)

    def __init__(self, lay: Layout, base_dir="."):
        self.lay = lay
        self.base_dir = base_dir
        self.doc = Document()
        self._setup_page()
        self._q_has_sub = False
        self.text_width = (lay.page_width - lay.margin_left - lay.margin_right) / 72.0

    # ---- page / header / footer
    def _setup_page(self):
        lay, doc = self.lay, self.doc
        st = doc.styles["Normal"]
        st.font.name = lay.latin_font; st.font.size = Pt(lay.body_size)
        st.paragraph_format.space_after = Pt(0); st.paragraph_format.line_spacing = 1.0
        s = doc.sections[0]
        s.page_width = Emu(int(lay.page_width * 12700)); s.page_height = Emu(int(lay.page_height * 12700))
        s.left_margin = Pt(lay.margin_left); s.right_margin = Pt(lay.margin_right)
        s.top_margin = Pt(lay.margin_top); s.bottom_margin = Pt(lay.margin_bottom)
        s.header_distance = Pt(lay.header_distance); s.footer_distance = Pt(lay.footer_distance)
        # odd/even headers + start page number
        settings = doc.settings.element
        eo = OxmlElement("w:evenAndOddHeaders"); settings.append(eo)
        pg = OxmlElement("w:pgNumType"); pg.set(qn("w:start"), str(int(lay.first_page_number)))
        s._sectPr.append(pg)
        width_in = (lay.page_width - lay.margin_left - lay.margin_right) / 72.0
        self._header(s.header, odd=True, width=width_in)
        self._header(s.even_page_header, odd=False, width=width_in)
        self._footer(s.footer, odd=True, width=width_in)
        self._footer(s.even_page_footer, odd=False, width=width_in)

    @staticmethod
    def _clear_style_tabs(p):
        # the default Header/Footer styles carry tabs at 3.25" and 6.5"; clear them
        for pos in (3.25, 6.5):
            p.paragraph_format.tab_stops.add_tab_stop(Inches(pos), WD_TAB_ALIGNMENT.CLEAR)

    def _header(self, hdr, odd, width):
        lay = self.lay
        p = hdr.paragraphs[0]
        self._clear_style_tabs(p)
        p.paragraph_format.tab_stops.add_tab_stop(Inches(width), WD_TAB_ALIGNMENT.RIGHT)
        left, right = (lay.header_exam, lay.header_subject) if odd else (lay.header_subject, lay.header_exam)
        add_text(p, left, lay, size=lay.header_size)
        p.add_run("\t")
        add_text(p, right, lay, size=lay.header_size)
        if lay.header_rule:
            _border(p._p.get_or_add_pPr(), "bottom", "single", 6, 1)

    def _footer(self, ftr, odd, width):
        lay = self.lay
        p = ftr.paragraphs[0]
        self._clear_style_tabs(p)
        p.paragraph_format.tab_stops.add_tab_stop(Inches(width / 2), WD_TAB_ALIGNMENT.CENTER)
        p.paragraph_format.tab_stops.add_tab_stop(Inches(width), WD_TAB_ALIGNMENT.RIGHT)
        left, right = (lay.publisher, lay.footer_subject) if odd else (lay.footer_subject, lay.publisher)
        r = p.add_run(left); _set_font(r, lay.latin_font, lay.footer_size, True)
        p.add_run("\t")
        _add_field(p, "PAGE", lay.page_number_font, lay.footer_size)
        p.add_run("\t")
        r = p.add_run(right); _set_font(r, lay.latin_font, lay.footer_size, True)
        if lay.footer_double_rule:
            _border(p._p.get_or_add_pPr(), "top", "thickThinSmallGap", 18, 4)

    # ---- blocks
    def title(self, year, subject, word):
        lay = self.lay
        t = self.doc.add_table(rows=1, cols=3)
        _table_borders(t, 0)
        w = self.text_width - 0.15
        _table_fixed(t, [w * 0.3, w * 0.4, w * 0.3])
        tblpr = t._element.tblPr
        b = OxmlElement("w:tblBorders")
        for side in ("top", "left", "bottom", "right"):
            e = OxmlElement(f"w:{side}"); e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "8"); e.set(qn("w:color"), "000000"); b.append(e)
        for side in ("insideH", "insideV"):
            e = OxmlElement(f"w:{side}"); e.set(qn("w:val"), "nil"); b.append(e)
        tblpr.remove(tblpr.find(qn("w:tblBorders"))); tblpr.append(b)
        _cell_margins(t, 60, 60)
        for cell, txt in zip(t.rows[0].cells, (year, subject, word)):
            p = cell.paragraphs[0]; _pfmt(p, align=WD_ALIGN_PARAGRAPH.CENTER)
            add_text(p, txt, lay, bold=True)
        self._spacer(4)

    def mcq(self, answers, groups=5):
        lay = self.lay
        n = len(answers)
        rows = -(-n // groups)
        t = self.doc.add_table(rows=rows + 1, cols=groups * 2)
        _table_borders(t, 0)
        w = self.text_width / (groups * 2)
        _table_fixed(t, [w] * (groups * 2))
        _cell_margins(t, 0, 0, 40, 40)
        for g in range(groups):
            for k, label in enumerate(("வினா இல.", "விடை இல.")):
                c = t.rows[0].cells[g * 2 + k]
                p = c.paragraphs[0]; _pfmt(p, align=WD_ALIGN_PARAGRAPH.CENTER)
                add_text(p, label.split()[0], lay, bold=True, size=lay.body_size - 1)
                p2 = c.add_paragraph(); _pfmt(p2, align=WD_ALIGN_PARAGRAPH.CENTER)
                add_text(p2, label.split()[1], lay, bold=True, size=lay.body_size - 1)
        for i, a in enumerate(answers):
            g, r = divmod(i, rows)
            qc, ac = t.rows[r + 1].cells[g * 2], t.rows[r + 1].cells[g * 2 + 1]
            p = qc.paragraphs[0]; _pfmt(p, align=WD_ALIGN_PARAGRAPH.CENTER)
            rr = p.add_run(f"({i + 1})"); _set_font(rr, lay.latin_font, lay.body_size, True)
            p = ac.paragraphs[0]; _pfmt(p, align=WD_ALIGN_PARAGRAPH.CENTER)
            rr = p.add_run(str(a).strip()); _set_font(rr, lay.latin_font, lay.body_size)
        self._spacer(4)

    def _spacer(self, pts=6):
        p = self.doc.add_paragraph(); _pfmt(p)
        r = p.add_run(""); _set_font(r, self.lay.latin_font, pts / 2)
        p.paragraph_format.line_spacing = Pt(pts)

    def gap(self):
        p = self.doc.add_paragraph(); _pfmt(p)
        p.paragraph_format.line_spacing = Pt(8)

    def note(self, text):
        p = self.doc.add_paragraph(); _pfmt(p, after=2)
        add_text(p, text, self.lay)

    def right(self, text, bold=True):
        p = self.doc.add_paragraph(); _pfmt(p, align=WD_ALIGN_PARAGRAPH.RIGHT, after=3)
        add_text(p, text, self.lay, bold=bold)

    def center(self, text):
        p = self.doc.add_paragraph(); _pfmt(p, align=WD_ALIGN_PARAGRAPH.CENTER, before=2, after=4)
        add_text(p, text, self.lay, bold=True)

    def bullet(self, text, arrow=False):
        """Bullet under the current answer: '•' (B) or Wingdings arrow '➢' (A), aligned with item/text columns."""
        compact = not self._q_has_sub
        item_x = self.C_ITEM if compact else self.ITEM
        text_x = self.C_TEXT if compact else self.TEXT
        p = self.doc.add_paragraph()
        _pfmt(p, left=text_x, first=-(text_x - item_x), after=2)
        p.paragraph_format.tab_stops.add_tab_stop(Inches(text_x))
        if arrow:
            r = p.add_run("\uF0D8"); _set_font(r, "Wingdings", self.lay.body_size)
        else:
            r = p.add_run("\u2022"); _set_font(r, self.lay.latin_font, self.lay.body_size)
        p.add_run("\t")
        add_text(p, text, self.lay)

    def boxed_center(self, text):
        t = self.doc.add_table(rows=1, cols=1)
        _table_borders(t, 8)
        _table_fixed(t, [1.1])
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        p = t.rows[0].cells[0].paragraphs[0]; _pfmt(p, align=WD_ALIGN_PARAGRAPH.CENTER)
        add_text(p, text, self.lay, bold=True)
        self._spacer(3)

    def line(self, qno, sub, item, text):
        lay = self.lay
        if qno:
            self._q_has_sub = bool(sub)
        if sub:
            self._q_has_sub = True
            m0 = re.match(r"\s*(\([ivxlIVXL]+\))?\s*(\(.+\))?\s*$", sub)
            r0, l0 = (m0.group(1), m0.group(2)) if m0 else (None, sub)
            if r0:
                self._has_letter = bool(l0)
            elif l0:
                self._has_letter = True
        elif qno:
            self._has_letter = False
        self.ITEM, self.TEXT = (self.L_ITEM, self.L_TEXT) if getattr(self, "_has_letter", False) else (SchemeBuilder.ITEM, SchemeBuilder.TEXT)
        compact = not self._q_has_sub
        item_x = self.C_ITEM if compact else self.ITEM
        text_x = self.C_TEXT if compact else self.TEXT
        # split sub label into roman part and Tamil letter part
        roman, letter = "", ""
        if sub:
            m = re.match(r"\s*(\([ivxlIVXL]+\))?\s*(\(.+\))?\s*$", sub)
            if m:
                roman, letter = (m.group(1) or ""), (m.group(2) or "")
            else:
                letter = sub
            if roman and not letter and not item and not text:
                pass
        indent = text_x if item else (item_x if (sub or not compact) else text_x)
        if not item and not sub and not qno:
            indent = item_x if not compact else text_x
        p = self.doc.add_paragraph()
        before = 6 if qno else (3 if sub else 0)
        _pfmt(p, left=indent, first=-indent, before=before, after=1)
        ts = p.paragraph_format.tab_stops
        stops = sorted({self.ROMAN, self.LETTER, item_x, text_x, indent} - {0.0})
        for s in stops:
            ts.add_tab_stop(Inches(s))
        pos = 0.0

        def tab_to(x):
            nonlocal pos
            if x > pos:
                p.add_run("\t" * len([s for s in stops if pos < s <= x]))
                pos = x

        if qno:
            add_text(p, qno, lay, bold=True)
            pos = 0.01
        if roman:
            tab_to(self.ROMAN); add_text(p, roman, lay, bold=True); pos += 0.01
        if letter:
            tab_to(self.LETTER if (roman or not compact) else self.ROMAN); add_text(p, letter, lay, bold=True); pos += 0.01
        if item:
            tab_to(item_x)
            if item == ARROW:
                r = p.add_run(ARROW); _set_font(r, "Wingdings", lay.body_size)
            elif item == BULLET:
                r = p.add_run(BULLET); _set_font(r, lay.latin_font, lay.body_size)
            else:
                add_text(p, item, lay)
            pos += 0.01
            tab_to(text_x)
        else:
            tab_to(indent)
        if text:
            add_text(p, text, lay)
        else:
            p.paragraph_format.keep_with_next = True

    def table(self, kind, widths_pct, rows, marks_rows):
        lay = self.lay
        cols = len(widths_pct)
        left = self.ITEM if self._q_has_sub else self.C_ITEM
        avail = self.text_width - left - 0.05
        widths = [avail * w / sum(widths_pct) for w in widths_pct]
        t = self.doc.add_table(rows=len(rows) + len(marks_rows), cols=cols)
        _table_borders(t, 4)
        _table_fixed(t, widths)
        _table_indent(t, left)
        _cell_margins(t, 40, 40, 90, 90)
        for i, row in enumerate(rows):
            hdr = kind == "h" and i == 0
            for j in range(cols):
                txt = row[j] if j < len(row) else ""
                p = t.rows[i].cells[j].paragraphs[0]
                _pfmt(p, align=WD_ALIGN_PARAGRAPH.CENTER if hdr else None)
                m = re.match(r"^(\d+\.|\u2022)\s+(.*)$", txt)
                if m and not hdr:
                    p.paragraph_format.left_indent = Inches(0.28)
                    p.paragraph_format.first_line_indent = Inches(-0.28)
                    p.paragraph_format.tab_stops.add_tab_stop(Inches(0.28))
                    add_text(p, m.group(1) + "\t", lay); add_text(p, m.group(2), lay)
                else:
                    if txt.startswith("**") and txt.endswith("**"):
                        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    add_text(p, txt, lay, bold=hdr)
        _no_split_rows(t, 1 if kind == "h" else 0)
        # keep the header + first row and the last row + marks row together
        _keep_rows_together(t, min(2, len(rows)))
        if marks_rows:
            for c in t.rows[len(rows) - 1].cells:
                for p in c.paragraphs:
                    p.paragraph_format.keep_with_next = True
        for k, row in enumerate(marks_rows):
            r = t.rows[len(rows) + k]
            for j in range(cols):
                c = r.cells[j]
                _cell_borders(c, left=0, right=0, bottom=0)
                p = c.paragraphs[0]; _pfmt(p, align=WD_ALIGN_PARAGRAPH.CENTER, before=2)
                add_text(p, row[j] if j < len(row) else "", lay, bold=True)
        self._spacer(4)

    def fractions(self, parts):
        """parts: [label, num, den, label, num, den, ...] -> neat fraction layout."""
        lay = self.lay
        groups = [parts[i:i + 3] for i in range(0, len(parts), 3)]
        cols = len(groups) * 2
        t = self.doc.add_table(rows=2, cols=cols)
        _table_borders(t, 0)
        avail = self.text_width - self.C_TEXT
        per = avail / len(groups)
        widths = []
        for _ in groups:
            widths += [per * 0.42, per * 0.58]
        _table_fixed(t, widths)
        _table_indent(t, self.C_TEXT - 0.08)
        _cell_margins(t, 10, 10, 40, 40)
        for g, (label, num, den) in enumerate(groups):
            lc = t.rows[0].cells[g * 2].merge(t.rows[1].cells[g * 2])
            p = lc.paragraphs[0]; _pfmt(p)
            lc.vertical_alignment = 1  # center
            add_text(p, label, lay)
            nc, dc = t.rows[0].cells[g * 2 + 1], t.rows[1].cells[g * 2 + 1]
            _cell_borders(nc, bottom=8)
            p = nc.paragraphs[0]; _pfmt(p, align=WD_ALIGN_PARAGRAPH.CENTER); add_text(p, num, lay)
            p = dc.paragraphs[0]; _pfmt(p, align=WD_ALIGN_PARAGRAPH.CENTER); add_text(p, den, lay)
        _no_split_rows(t)
        _keep_rows_together(t, 1)
        self._spacer(6)

    def image(self, path, width_in):
        path = path if os.path.isabs(path) else os.path.join(self.base_dir, path)
        p = self.doc.add_paragraph(); _pfmt(p, align=WD_ALIGN_PARAGRAPH.CENTER, before=4, after=4)
        p.add_run().add_picture(path, width=Inches(float(width_in)))

    def chart(self, spec_path, width_in):
        from .charts import render_chart
        spec_path = spec_path if os.path.isabs(spec_path) else os.path.join(self.base_dir, spec_path)
        png = render_chart(spec_path)
        self.image(png, width_in)

    def page_break(self):
        p = self.doc.add_paragraph(); _pfmt(p)
        p.add_run().add_break(WD_BREAK.PAGE)

    # ---- markup interpreter
    def build(self, markup: str):
        lines = markup.splitlines()
        i = 0
        while i < len(lines):
            raw = lines[i].rstrip("\n")
            i += 1
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            f = raw.split("|")
            tag = f[0].strip().upper()
            if tag == "TITLE":
                self.title(*(f[1:4] + [""] * 3)[:3])
            elif tag == "MCQ":
                self.mcq([a for a in f[1].split(",") if a.strip()])
            elif tag == "NOTE":
                self.note(f[1])
            elif tag == "L":
                g = (f[1:] + [""] * 4)[:4]
                g = g[:3] + ["|".join(f[4:])] if len(f) > 5 else g
                # a label with no text followed by a bullet: put the first bullet on the label's line
                nxt = lines[i].split("|", 1) if i < len(lines) else [""]
                if not g[2] and not g[3].strip() and (g[0] or g[1]) and nxt[0].strip().upper() in ("A", "B") and len(nxt) > 1:
                    g[2] = ARROW if nxt[0].strip().upper() == "A" else BULLET
                    g[3] = nxt[1]
                    i += 1
                self.line(*g)
            elif tag == "R":
                self.right(f[1])
            elif tag == "RN":
                self.right(f[1], bold=False)
            elif tag == "C":
                self.center(f[1])
            elif tag == "T":
                compact = not self._q_has_sub
                par = self.doc.add_paragraph()
                _pfmt(par, left=self.C_TEXT if compact else self.TEXT, after=2)
                add_text(par, f[1], self.lay)
            elif tag == "A":
                self.bullet(f[1], arrow=True)
            elif tag == "B":
                self.bullet(f[1])
            elif tag == "BOXC":
                self.boxed_center(f[1])
            elif tag == "GAP":
                self.gap()
            elif tag == "PAGEBREAK":
                self.page_break()
            elif tag == "FRAC":
                self.fractions(f[1:])
            elif tag == "IMG":
                self.image(f[1], f[2] if len(f) > 2 else 3.5)
            elif tag == "CHARTJSON":
                from .charts import render_chart
                j, _, w = raw.split("|", 1)[1].rpartition("|")
                if not j:
                    j, w = w, "3.6"
                self.image(render_chart(j, float(w or 3.6)), float(w or 3.6))
            elif tag == "CHART":
                self.chart(f[1], f[2] if len(f) > 2 else 3.5)
            elif tag == "TABLE":
                kind = f[1] if len(f) > 1 else "h"
                widths = [float(x) for x in f[2].split(",")] if len(f) > 2 and f[2] else None
                rows, marks = [], []
                while i < len(lines) and not lines[i].strip().upper().startswith("ENDTABLE"):
                    rf = lines[i].split("|"); i += 1
                    if rf[0].strip().upper() == "ROW":
                        rows.append(rf[1:])
                    elif rf[0].strip().upper() == "ROWB":
                        marks.append(rf[1:])
                i += 1
                ncols = max(len(r) for r in rows + marks)
                self.table(kind, widths or [1] * ncols, rows, marks)
            else:
                self.note(raw)
        return self.doc


def build_docx(markup: str, lay: Layout, out_path: str, base_dir="."):
    b = SchemeBuilder(lay, base_dir)
    doc = b.build(markup)
    doc.save(out_path)
    return out_path
