// Read the layout of the model-format PDF in the browser with pdf.js (port of markscheme/layout.py).
(function (root) {
  const LEGACY = ["amini", "theepan", "tam", "vanavil", "kalaham", "stmzh", "tscu", "tab"];

  function defaults() {
    return {
      page_width: 595.3, page_height: 841.9, margin_left: 49, margin_right: 43, margin_top: 70, margin_bottom: 71,
      header_distance: 46, footer_distance: 48, body_font: "Baamini", latin_font: "Times New Roman", body_size: 12,
      header_size: 11, footer_size: 11, page_number_font: "Calibri", first_page_number: 1, publisher: "", footer_subject: "",
      header_subject: "", header_exam: "கல்விப் பொதுத் தராதரப் பத்திர (உயர் தர)ப் பரீட்சை", header_rule: true, footer_double_rule: true,
    };
  }

  function pct(arr, q) {
    if (!arr.length) return null;
    const a = [...arr].sort((x, y) => x - y);
    return a[Math.min(a.length - 1, Math.max(0, Math.floor(a.length * q)))];
  }

  async function analyzeReference(pdfjsLib, data, maxPages) {
    const lay = defaults();
    const pdf = await pdfjsLib.getDocument({ data }).promise;
    const n = Math.min(pdf.numPages, maxPages || 6);
    const fontChars = {}, sizes = {};
    const lefts = [], rights = [], tops = [], bottoms = [], hfLeft = [], hfRight = [];
    const footTexts = {}, nums = [];
    for (let p = 1; p <= n; p++) {
      const page = await pdf.getPage(p);
      const vp = page.getViewport({ scale: 1 });
      lay.page_width = +vp.width.toFixed(1); lay.page_height = +vp.height.toFixed(1);
      await page.getOperatorList(); // loads fonts so their real names are available
      const tc = await page.getTextContent();
      const H = vp.height, W = vp.width;
      const items = tc.items.filter((it) => it.str && it.str.trim()).map((it) => {
        const size = Math.hypot(it.transform[2], it.transform[3]);
        const x0 = it.transform[4], y = it.transform[5];
        let font = it.fontName;
        try { const fo = page.commonObjs.get(it.fontName); if (fo && fo.name) font = fo.name; } catch (e) { /* not loaded */ }
        font = String(font).split("+").pop().split(",")[0].trim();
        return { str: it.str, x0, x1: x0 + it.width, top: H - y - size, bottom: H - y, size, font };
      });
      const head = items.filter((it) => it.bottom < H * 0.085);
      const foot = items.filter((it) => it.top > H * 0.915);
      const bodyItems = items.filter((it) => !head.includes(it) && !foot.includes(it));
      for (const it of bodyItems) {
        const k = it.str.length;
        fontChars[it.font] = (fontChars[it.font] || 0) + k;
        const s = Math.round(it.size * 2) / 2; sizes[s] = (sizes[s] || 0) + k;
        lefts.push(it.x0); rights.push(it.x1); tops.push(it.top); bottoms.push(it.bottom);
      }
      for (const it of head.concat(foot)) { hfLeft.push(it.x0); hfRight.push(it.x1); }
      // footer pieces
      const lineOf = (arr) => arr.sort((a, b) => a.x0 - b.x0).map((i) => i.str).join(" ").replace(/\s+/g, " ").trim();
      const fl = lineOf(foot.filter((i) => i.x1 < W * 0.4)), fr = lineOf(foot.filter((i) => i.x0 > W * 0.6));
      for (const t of [fl, fr]) if (t) { const k = t.replace(/\)+$/, "").trim(); footTexts[k] = (footTexts[k] || 0) + 1; }
      for (const it of foot) if (it.x0 >= W * 0.4 && it.x1 <= W * 0.6 && /^\d{1,4}$/.test(it.str.trim())) {
        nums.push(+it.str - (p - 1)); lay.page_number_font = it.font;
      }
    }
    if (hfLeft.length) {
      lay.margin_left = +pct(hfLeft, 0).toFixed(1);
      lay.margin_right = +(lay.page_width - pct(hfRight, 1)).toFixed(1);
    } else if (lefts.length) {
      lay.margin_left = +pct(lefts, 0.01).toFixed(1);
      lay.margin_right = +(lay.page_width - pct(rights, 0.995)).toFixed(1);
    }
    if (tops.length) {
      lay.margin_top = +Math.max(36, pct(tops, 0.005) - 4).toFixed(1);
      lay.margin_bottom = +Math.max(36, lay.page_height - pct(bottoms, 0.995) - 2).toFixed(1);
    }
    const fonts = Object.entries(fontChars).sort((a, b) => b[1] - a[1]).map((x) => x[0]);
    const tamil = fonts.filter((f) => LEGACY.some((h) => f.toLowerCase().includes(h)));
    const bam = tamil.filter((f) => f.toLowerCase().includes("amini"));
    if (bam.length || tamil.length) lay.body_font = (bam[0] || tamil[0]);
    const s = Object.entries(sizes).sort((a, b) => b[1] - a[1]);
    if (s.length) lay.body_size = +s[0][0];
    if (nums.length) lay.first_page_number = nums[0];
    const ft = Object.keys(footTexts);
    const hasYear = (t) => /(19|20)\d\d/.test(t);
    lay.publisher = ft.find((t) => !hasYear(t)) || "";
    lay.footer_subject = ft.find(hasYear) || "";
    return lay;
  }

  root.analyzeReference = analyzeReference;
  root.layoutDefaults = defaults;
})(window);
