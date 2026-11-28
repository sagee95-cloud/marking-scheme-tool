// Content markup + layout -> Word document (docx.js). Browser port of markscheme/builder.py.
// Works in the browser (window.docx) and in Node (require('docx')) for testing.
(function (root) {
  const TAMIL = /[஀-௿]/;
  const SAFE = new Set("0123456789 ().:?-,!".split(""));
  const IN = 1440; // twips per inch
  const ARROW = "\uF0D8", BULLET = "\u2022";

  function buildDocument(D, markup, lay, opts) {
    opts = opts || {};
    const toBamini = opts.toBamini || root.toBamini;
    const P = D.Paragraph, TR = D.TextRun;
    const NONE = { style: D.BorderStyle.NONE, size: 0, color: "FFFFFF" };
    const LINE = (sz) => ({ style: D.BorderStyle.SINGLE, size: sz || 4, color: "000000" });
    const pt = (v) => Math.round(v * 20);
    const bodySz = Math.round(lay.body_size * 2);
    const textWidth = (lay.page_width - lay.margin_left - lay.margin_right) / 72; // inches

    // ---------- text runs
    function classify(ch, prev) {
      if (TAMIL.test(ch)) return "ta";
      if (ch === " ") return prev || "ta";
      if (SAFE.has(ch)) return "ta";
      return "en";
    }
    function runs(text, o) {
      o = o || {};
      const size = o.size ? Math.round(o.size * 2) : bodySz;
      const out = [];
      for (let part of String(text).split(/(\*\*[^*].*?\*\*)/)) {
        if (!part) continue;
        let bold = !!o.bold;
        if (/^\*\*[^*].*\*\*$/.test(part)) { part = part.slice(2, -2); bold = true; }
        let segs = [], cur = "", cls = null;
        for (const ch of part) {
          const c = classify(ch, cls);
          if (cls !== null && c !== cls) { segs.push([cls, cur]); cur = ""; }
          cur += ch; cls = c;
        }
        if (cur) segs.push([cls, cur]);
        segs = segs.map(([c, s], i) => {
          if (c === "ta" && !TAMIL.test(s)) {
            const nb = [segs[i - 1], segs[i + 1]].filter(Boolean).map((x) => x[0]);
            if (nb.length && nb.every((x) => x === "en")) return ["en", s];
          }
          return [c, s];
        });
        for (const [c, s] of segs) {
          out.push(new TR({ text: c === "ta" ? toBamini(s) : s, font: c === "ta" ? lay.body_font : lay.latin_font, size, bold }));
        }
      }
      return out;
    }
    const tab = () => new TR({ children: [new D.Tab()] });
    const para = (children, o) => new P(Object.assign({ children, spacing: { before: 0, after: 0, line: 240 } }, o || {}));
    const spacer = (h) => new P({ children: [], spacing: { before: 0, after: 0, line: pt(h || 6), lineRule: D.LineRuleType.EXACT } });

    // ---------- header / footer
    const clearTabs = [{ type: D.TabStopType.CLEAR, position: 4680 }, { type: D.TabStopType.CLEAR, position: 9360 }];
    function header(odd) {
      const [l, r] = odd ? [lay.header_exam, lay.header_subject] : [lay.header_subject, lay.header_exam];
      return new D.Header({ children: [new P({
        children: [...runs(l, { size: lay.header_size }), tab(), ...runs(r, { size: lay.header_size })],
        tabStops: [...clearTabs, { type: D.TabStopType.RIGHT, position: Math.round(textWidth * IN) }],
        border: lay.header_rule ? { bottom: { style: D.BorderStyle.SINGLE, size: 6, space: 1, color: "000000" } } : undefined,
      })] });
    }
    function footer(odd) {
      const [l, r] = odd ? [lay.publisher, lay.footer_subject] : [lay.footer_subject, lay.publisher];
      const fs = Math.round(lay.footer_size * 2);
      return new D.Footer({ children: [new P({
        children: [new TR({ text: l, font: lay.latin_font, size: fs, bold: true }), tab(),
          new TR({ children: [D.PageNumber.CURRENT], font: lay.page_number_font, size: fs }), tab(),
          new TR({ text: r, font: lay.latin_font, size: fs, bold: true })],
        tabStops: [...clearTabs, { type: D.TabStopType.CENTER, position: Math.round(textWidth * IN / 2) },
          { type: D.TabStopType.RIGHT, position: Math.round(textWidth * IN) }],
        border: lay.footer_double_rule ? { top: { style: D.BorderStyle.THICK_THIN_SMALL_GAP, size: 18, space: 4, color: "000000" } } : undefined,
      })] });
    }

    // ---------- blocks
    const body = [];
    // columns measured from the model PDF: qno 0", (i) 0.32", item/bullet 0.63", text 0.88"
    const QN = 0, ROMAN = 0.32, LETTER = 0.64, C_ITEM = 0.32, C_TEXT = 0.6;
    let ITEM = 0.64, TEXT = 0.89, qHasSub = false, hasLetter = false;

    function cell(children, o) {
      return new D.TableCell(Object.assign({ children: children.length ? children : [para([])] }, o || {}));
    }
    function table(rows, widthsIn, o) {
      return new D.Table(Object.assign({
        rows, layout: D.TableLayoutType.FIXED,
        columnWidths: widthsIn.map((w) => Math.round(w * IN)),
        width: { size: Math.round(widthsIn.reduce((a, b) => a + b, 0) * IN), type: D.WidthType.DXA },
      }, o || {}));
    }
    const noBorders = { top: NONE, bottom: NONE, left: NONE, right: NONE, insideHorizontal: NONE, insideVertical: NONE };

    function title(year, subject, word) {
      const w = textWidth - 0.15;
      const ws = [w * 0.3, w * 0.4, w * 0.3];
      body.push(table([new D.TableRow({ children: [year, subject, word].map((t, i) => cell(
        [para(runs(t, { bold: true }), { alignment: D.AlignmentType.CENTER })], { width: { size: Math.round(ws[i] * IN), type: D.WidthType.DXA } })) })],
      ws, { borders: { top: LINE(8), bottom: LINE(8), left: LINE(8), right: LINE(8), insideHorizontal: NONE, insideVertical: NONE },
        margins: { top: 60, bottom: 60, left: 80, right: 80 } }));
      body.push(spacer(4));
    }

    function mcq(ans, groups) {
      groups = groups || 5;
      const rows = Math.ceil(ans.length / groups);
      const w = textWidth / (groups * 2);
      const c = (kids) => cell(kids, { width: { size: Math.round(w * IN), type: D.WidthType.DXA } });
      const center = (r) => para(r, { alignment: D.AlignmentType.CENTER });
      const trs = [];
      const hdr = [];
      for (let g = 0; g < groups; g++) {
        for (const lbl of ["வினா இல.", "விடை இல."]) {
          const [a, b] = lbl.split(" ");
          hdr.push(c([center(runs(a, { bold: true, size: lay.body_size - 1 })), center(runs(b, { bold: true, size: lay.body_size - 1 }))]));
        }
      }
      trs.push(new D.TableRow({ children: hdr }));
      for (let r = 0; r < rows; r++) {
        const kids = [];
        for (let g = 0; g < groups; g++) {
          const i = g * rows + r;
          kids.push(c(i < ans.length ? [center([new TR({ text: `(${i + 1})`, font: lay.latin_font, size: bodySz, bold: true })])] : []));
          kids.push(c(i < ans.length ? [center([new TR({ text: String(ans[i]).trim(), font: lay.latin_font, size: bodySz })])] : []));
        }
        trs.push(new D.TableRow({ children: kids }));
      }
      body.push(table(trs, Array(groups * 2).fill(w), { borders: noBorders, margins: { left: 40, right: 40 } }));
      body.push(spacer(4));
    }

    function line(qno, sub, item, text) {
      if (qno) qHasSub = !!sub;
      if (sub) {
        qHasSub = true;
        const m0 = sub.match(/^\s*(\([ivxlIVXL]+\))?\s*(\(.+\))?\s*$/);
        const r0 = m0 ? m0[1] : null, l0 = m0 ? m0[2] : sub;
        if (r0) hasLetter = !!l0; else if (l0) hasLetter = true;
      } else if (qno) hasLetter = false;
      [ITEM, TEXT] = hasLetter ? [0.98, 1.25] : [0.64, 0.89];
      const compact = !qHasSub;
      const itemX = compact ? C_ITEM : ITEM, textX = compact ? C_TEXT : TEXT;
      let roman = "", letter = "";
      if (sub) {
        const m = sub.match(/^\s*(\([ivxlIVXL]+\))?\s*(\(.+\))?\s*$/);
        if (m) { roman = m[1] || ""; letter = m[2] || ""; } else letter = sub;
      }
      let indent = item ? textX : (sub || !compact ? itemX : textX);
      if (!item && !sub && !qno) indent = compact ? textX : itemX;
      const stops = [...new Set([ROMAN, LETTER, itemX, textX, indent])].filter((s) => s > 0).sort((a, b) => a - b);
      const kids = [];
      let pos = 0;
      const tabTo = (x) => { if (x > pos) { for (const s of stops) if (s > pos && s <= x) kids.push(tab()); pos = x; } };
      if (qno) { kids.push(...runs(qno, { bold: true })); pos = 0.01; }
      if (roman) { tabTo(ROMAN); kids.push(...runs(roman, { bold: true })); pos += 0.01; }
      if (letter) { tabTo(roman || !compact ? LETTER : ROMAN); kids.push(...runs(letter, { bold: true })); pos += 0.01; }
      if (item) {
        tabTo(itemX);
        if (item === ARROW) kids.push(new D.SymbolRun({ char: "F0D8", symbolfont: "Wingdings", size: bodySz }));
        else if (item === BULLET) kids.push(new TR({ text: BULLET, font: lay.latin_font, size: bodySz }));
        else kids.push(...runs(item));
        pos += 0.01; tabTo(textX);
      } else tabTo(indent);
      if (text) kids.push(...runs(text));
      body.push(new P({
        children: kids,
        indent: { left: Math.round(indent * IN), hanging: Math.round(indent * IN) },
        spacing: { before: qno ? 120 : sub ? 60 : 0, after: 20, line: 240 },
        tabStops: stops.map((s) => ({ type: D.TabStopType.LEFT, position: Math.round(s * IN) })),
        keepNext: !text,
      }));
    }

    function dataTable(kind, widthsPct, rows, marks) {
      const left = qHasSub ? ITEM : C_ITEM;
      const avail = textWidth - left - 0.05;
      const sum = widthsPct.reduce((a, b) => a + b, 0);
      const ws = widthsPct.map((w) => avail * w / sum);
      const trs = rows.map((row, i) => {
        const hdr = kind === "h" && i === 0;
        return new D.TableRow({ cantSplit: true, tableHeader: hdr, children: ws.map((w, j) => {
          const t = (row[j] || "").trim();
          const m = t.match(/^(\d+\.|\u2022)\s+(.*)$/);
          let p;
          if (m && !hdr) {
            p = new P({ children: [...runs(m[1]), tab(), ...runs(m[2])], indent: { left: 403, hanging: 403 },
              tabStops: [{ type: D.TabStopType.LEFT, position: 403 }], keepNext: i < 2 || (marks.length && i === rows.length - 1) });
          } else {
            const centred = hdr || (t.startsWith("**") && t.endsWith("**"));
            p = new P({ children: runs(t, { bold: hdr }), alignment: centred ? D.AlignmentType.CENTER : undefined,
              keepNext: i < 2 || (marks.length && i === rows.length - 1) });
          }
          return cell([p], { width: { size: Math.round(w * IN), type: D.WidthType.DXA } });
        }) });
      });
      for (const row of marks) {
        trs.push(new D.TableRow({ cantSplit: true, children: ws.map((w, j) => cell(
          [new P({ children: runs(row[j] || "", { bold: true }), alignment: D.AlignmentType.CENTER, spacing: { before: 40 } })],
          { width: { size: Math.round(w * IN), type: D.WidthType.DXA }, borders: { left: NONE, right: NONE, bottom: NONE } })) }));
      }
      body.push(table(trs, ws, { indent: { size: Math.round(left * IN), type: D.WidthType.DXA },
        borders: { top: LINE(4), bottom: LINE(4), left: LINE(4), right: LINE(4), insideHorizontal: LINE(4), insideVertical: LINE(4) },
        margins: { top: 40, bottom: 40, left: 90, right: 90 } }));
      body.push(spacer(4));
    }

    function fractions(parts) {
      const groups = [];
      for (let i = 0; i < parts.length; i += 3) groups.push(parts.slice(i, i + 3));
      const per = (textWidth - C_TEXT) / groups.length;
      const ws = []; groups.forEach(() => ws.push(per * 0.42, per * 0.58));
      const W = (i) => ({ width: { size: Math.round(ws[i] * IN), type: D.WidthType.DXA } });
      const center = (t) => new P({ children: runs(t), alignment: D.AlignmentType.CENTER, keepNext: true });
      const r1 = [], r2 = [];
      groups.forEach(([label, num, den], g) => {
        r1.push(cell([new P({ children: runs(label || ""), keepNext: true })], Object.assign({ rowSpan: 2, verticalAlign: D.VerticalAlign.CENTER }, W(g * 2))));
        r1.push(cell([center(num || "")], Object.assign({ borders: { bottom: LINE(8) } }, W(g * 2 + 1))));
        r2.push(cell([center(den || "")], W(g * 2 + 1)));
      });
      body.push(table([new D.TableRow({ cantSplit: true, children: r1 }), new D.TableRow({ cantSplit: true, children: r2 })], ws,
        { borders: noBorders, indent: { size: Math.round((C_TEXT - 0.08) * IN), type: D.WidthType.DXA }, margins: { top: 10, bottom: 10, left: 40, right: 40 } }));
      body.push(spacer(6));
    }

    function image(png, wIn) {
      if (!png) return;
      const w = Math.round(wIn * 96), h = Math.round(w * png.height / png.width);
      body.push(new P({ alignment: D.AlignmentType.CENTER, spacing: { before: 80, after: 80 },
        children: [new D.ImageRun({ type: "png", data: png.data, transformation: { width: w, height: h } })] }));
    }

    // ---------- interpreter
    const lines = String(markup).split(/\r?\n/);
    let i = 0;
    while (i < lines.length) {
      const raw = lines[i++];
      if (!raw.trim() || raw.trim().startsWith("#")) continue;
      const f = raw.split("|");
      const tag = f[0].trim().toUpperCase();
      const at = (k) => (f[k] || "");
      if (tag === "TITLE") title(at(1), at(2), at(3));
      else if (tag === "MCQ") mcq(at(1).split(",").filter((a) => a.trim()));
      else if (tag === "NOTE") body.push(para(runs(at(1)), { spacing: { after: 40 } }));
      else if (tag === "L") {
        let item = at(3), text = f.slice(4).join("|");
        const nx = i < lines.length ? lines[i].split("|") : [""];
        const nt = nx[0].trim().toUpperCase();
        if (!item && !text.trim() && (at(1) || at(2)) && (nt === "A" || nt === "B") && nx.length > 1) {
          item = nt === "A" ? ARROW : BULLET; text = nx.slice(1).join("|"); i++;
        }
        line(at(1), at(2), item, text);
      }
      else if (tag === "R" || tag === "RN") body.push(para(runs(at(1), { bold: tag === "R" }), { alignment: D.AlignmentType.RIGHT, spacing: { after: 60 } }));
      else if (tag === "C") body.push(para(runs(at(1), { bold: true }), { alignment: D.AlignmentType.CENTER, spacing: { before: 40, after: 80 } }));
      else if (tag === "T") body.push(new P({ children: runs(at(1)), spacing: { after: 40 },
        indent: { left: Math.round((qHasSub ? TEXT : C_TEXT) * IN) } }));
      else if (tag === "B" || tag === "A") {
        const compact = !qHasSub, ix = compact ? C_ITEM : ITEM, tx = compact ? C_TEXT : TEXT;
        const sym = tag === "A" ? new D.SymbolRun({ char: "F0D8", symbolfont: "Wingdings", size: bodySz })
          : new TR({ text: "\u2022", font: lay.latin_font, size: bodySz });
        body.push(new P({ children: [sym, tab(), ...runs(at(1))],
          indent: { left: Math.round(tx * IN), hanging: Math.round((tx - ix) * IN) }, spacing: { after: 40 },
          tabStops: [{ type: D.TabStopType.LEFT, position: Math.round(tx * IN) }] }));
      }
      else if (tag === "BOXC") {
        body.push(table([new D.TableRow({ children: [cell([new P({ children: runs(at(1), { bold: true }), alignment: D.AlignmentType.CENTER })])] })],
          [1.1], { alignment: D.AlignmentType.CENTER, borders: { top: LINE(8), bottom: LINE(8), left: LINE(8), right: LINE(8), insideHorizontal: NONE, insideVertical: NONE } }));
        body.push(spacer(3));
      } else if (tag === "GAP") body.push(spacer(8));
      else if (tag === "PAGEBREAK") body.push(new P({ children: [new D.PageBreak()] }));
      else if (tag === "FRAC") fractions(f.slice(1));
      else if (tag === "CHARTJSON" || tag === "IMG") {
        const rest = raw.slice(raw.indexOf("|") + 1);
        const k = rest.lastIndexOf("|");
        let spec = rest, w = 3.6;
        if (k > 0 && /^\s*[\d.]+\s*$/.test(rest.slice(k + 1))) { spec = rest.slice(0, k); w = parseFloat(rest.slice(k + 1)); }
        const png = tag === "IMG" ? (opts.images || {})[spec.trim()] : (opts.renderChart ? opts.renderChart(spec, w) : null);
        image(png, w);
      } else if (tag === "TABLE") {
        const kind = at(1) || "h";
        const widths = at(2) ? at(2).split(",").map(Number) : null;
        const rows = [], marks = [];
        while (i < lines.length && !lines[i].trim().toUpperCase().startsWith("ENDTABLE")) {
          const rf = lines[i++].split("|");
          const t = rf[0].trim().toUpperCase();
          if (t === "ROW") rows.push(rf.slice(1)); else if (t === "ROWB") marks.push(rf.slice(1));
        }
        i++;
        const n = Math.max(...rows.concat(marks).map((r) => r.length));
        dataTable(kind, widths && widths.length === n ? widths : Array(n).fill(1), rows, marks);
      } else body.push(para(runs(raw)));
    }

    return new D.Document({
      evenAndOddHeaderAndFooters: true,
      styles: { default: { document: { run: { font: lay.latin_font, size: bodySz } } } },
      sections: [{
        properties: { page: {
          size: { width: pt(lay.page_width), height: pt(lay.page_height) },
          margin: { top: pt(lay.margin_top), right: pt(lay.margin_right), bottom: pt(lay.margin_bottom), left: pt(lay.margin_left),
            header: pt(lay.header_distance), footer: pt(lay.footer_distance) },
          pageNumbers: { start: Number(lay.first_page_number) || 1 },
        } },
        headers: { default: header(true), even: header(false) },
        footers: { default: footer(true), even: footer(false) },
        children: body,
      }],
    });
  }

  root.buildDocument = buildDocument;
  if (typeof module !== "undefined") module.exports = { buildDocument };
})(typeof window !== "undefined" ? window : globalThis);
