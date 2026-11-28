// Page logic: model PDF -> layout, photos -> Claude transcription -> editable markup -> .docx download.
(function () {
  const $ = (id) => document.getElementById(id);
  pdfjsLib.GlobalWorkerOptions.workerSrc = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
  const MODEL = "claude-opus-5-5";

  const MARKUP_HELP = `Markup (one instruction per line, fields separated by '|'):
  TITLE|year|subject paper|விடைகள்     boxed title row, e.g. TITLE|2026|வணிகக் கல்வி I|விடைகள்
  MCQ|2,4,5,3,...                       multiple-choice answers in order (1,2,3,...)
  NOTE|text                             paragraph; **bold** allowed (e.g. marking instructions)
  L|qno|sub|item|text                   answer line, e.g. L|1.|(i) (அ)|1.|text ; continue with L|||2.|text
  R|text                                right-aligned bold marks line, e.g. R|(01 x 2 விடயங்கள் = 02 புள்ளிகள்)
  RN|text                               right-aligned normal note
  C|text                                centred bold line (e.g. C|பகுதி I)
  A|text                                arrow (➢) point
  B|text                                bullet (•) point
  T|text                                paragraph aligned with the answer text (e.g. a quotation under bullets)
  BOXC|text                             small centred boxed word (e.g. BOXC|அல்லது)
  TABLE|h|50,50  then ROW|cell|cell ... ROWB|marks|marks ... ENDTABLE
                                        bordered table; 'h' = first row is a bold header, 'n' = no header row;
                                        ROWB = marks row printed under the table
  FRAC|label|numerator|denominator|label|numerator|denominator   formulas written as fractions
  CHARTJSON|{json}|width_in             a graph/diagram to redraw cleanly
  GAP                                   blank line
  PAGEBREAK                             new page`;

  const SYSTEM = `You transcribe photographed Sri Lankan exam marking schemes (Tamil medium) into a
plain-text markup used to typeset a Word document. Rules:

1. Type ONLY the answers and their marking notes. Some pages also print the question text above
   each answer - SKIP all question text. Skip page headers/footers, logos and department banners.
2. Keep every answer word exactly as printed (Tamil in Unicode, English as printed). Do not paraphrase,
   correct, add or drop content. Keep numbering exactly.
3. Keep the marking introduction / instructions (e.g. "விசேட அறிவுறுத்தல்", total marks) and every
   marks line such as "(01 x 2 விடயங்கள் = 02 புள்ளிகள்)" (use R|...).
4. Output the markup only - no commentary, no code fences.

${MARKUP_HELP}

CHARTJSON keys: xlabel, ylabel, title, xlim [a,b], ylim [a,b],
  lines: [{"points": [[x,y],...], "label": "D", "style": "-" or "--", "smooth": false}],
  points: [{"xy": [x,y], "label": "E"}], texts: [{"xy": [x,y], "text": "..."}],
  arrows: [{"from": [x,y], "to": [x,y]}], fills: [{"points": [[x,y],...], "label": "..."}],
  guides: [{"xy": [x,y]}] (dashed drop lines to both axes).
Use a 0-10 coordinate system that preserves the shape and relative positions of every curve, label and point.
Tables of answers use TABLE ... ENDTABLE, never ASCII art.

Example:
TITLE|2026|வணிகக் கல்வி II|விடைகள்
C|பகுதி I
L|1.|(i) (அ)|1.|உணவு
L|||2.|சுகாதாரம்
R|(01 x 2 விடயங்கள் = 02 புள்ளிகள்)
L||(ஆ)||நுகர்வோருக்கான கவர்ச்சி அதிகரித்து சந்தைப்பங்கு அதிகரிப்பதனால் இலாபம் உயர்வடைதல்.
R|(02 புள்ளிகள்)`;

  let layout = layoutDefaults();
  let pages = []; // {source: HTMLCanvasElement, rot: 0}

  // ---------- settings persistence (this browser only)
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } },
    del(k) { try { localStorage.removeItem(k); } catch (e) { /* ignore */ } },
  };
  const FIELDS = ["header_subject", "header_exam", "publisher", "footer_subject", "first_page_number", "body_font",
    "margin_left", "margin_right", "margin_top", "margin_bottom"];
  function showLayout() { for (const f of FIELDS) $(f).value = layout[f]; }
  function readLayout() {
    for (const f of FIELDS) {
      const v = $(f).value;
      layout[f] = $(f).type === "number" ? parseFloat(v) : v;
    }
    return layout;
  }
  if (store.get("apikey")) { $("apikey").value = store.get("apikey"); $("remember").checked = true; }
  layout.header_subject = "வணிகக் கல்வி";
  layout.footer_subject = "Business Studies / A/L - 2026";
  layout.publisher = "Mesda Publications";
  showLayout();

  function status(id, msg, kind) { const el = $(id); el.textContent = msg; el.className = "status " + (kind || ""); }

  // ---------- 1. model PDF
  $("refFile").addEventListener("change", async (e) => {
    const f = e.target.files[0]; if (!f) return;
    status("refStatus", "Reading layout…");
    try {
      const keep = { header_subject: $("header_subject").value };
      layout = await analyzeReference(pdfjsLib, new Uint8Array(await f.arrayBuffer()));
      if (keep.header_subject) layout.header_subject = keep.header_subject;
      showLayout();
      status("refStatus", `Found: font ${layout.body_font} ${layout.body_size}pt · margins L ${(layout.margin_left / 72).toFixed(2)}" R ${(layout.margin_right / 72).toFixed(2)}" · first page ${layout.first_page_number} · footer “${layout.publisher}”. Check the subject fields below.`, "ok");
    } catch (err) { status("refStatus", "Could not read this PDF: " + err.message, "err"); }
  });

  // ---------- 2. photos
  async function pdfToCanvases(data) {
    const pdf = await pdfjsLib.getDocument({ data }).promise;
    const out = [];
    for (let i = 1; i <= pdf.numPages; i++) {
      const page = await pdf.getPage(i);
      const vp0 = page.getViewport({ scale: 1 });
      const scale = Math.min(3, 2000 / Math.max(vp0.width, vp0.height));
      const vp = page.getViewport({ scale });
      const c = document.createElement("canvas"); c.width = vp.width; c.height = vp.height;
      await page.render({ canvasContext: c.getContext("2d"), viewport: vp }).promise;
      out.push(c);
      status("photoStatus", `Loaded page ${i}/${pdf.numPages}…`);
    }
    return out;
  }
  function imageToCanvas(file) {
    return new Promise((res, rej) => {
      const img = new Image();
      img.onload = () => {
        const s = Math.min(1, 2000 / Math.max(img.width, img.height));
        const c = document.createElement("canvas"); c.width = img.width * s; c.height = img.height * s;
        c.getContext("2d").drawImage(img, 0, 0, c.width, c.height); res(c);
      };
      img.onerror = rej; img.src = URL.createObjectURL(file);
    });
  }
  // rotate + greyscale + contrast stretch
  function cleaned(p) {
    const s = p.source, r = p.rot % 360;
    const c = document.createElement("canvas");
    c.width = r % 180 ? s.height : s.width; c.height = r % 180 ? s.width : s.height;
    const g = c.getContext("2d");
    g.translate(c.width / 2, c.height / 2); g.rotate(r * Math.PI / 180); g.drawImage(s, -s.width / 2, -s.height / 2);
    const im = g.getImageData(0, 0, c.width, c.height), d = im.data;
    const hist = new Array(256).fill(0);
    for (let i = 0; i < d.length; i += 4) { const v = (d[i] * 0.299 + d[i + 1] * 0.587 + d[i + 2] * 0.114) | 0; d[i] = v; hist[v]++; }
    const total = d.length / 4; let lo = 0, hi = 255, acc = 0;
    for (let v = 0; v < 256; v++) { acc += hist[v]; if (acc > total * 0.01) { lo = v; break; } }
    acc = 0; for (let v = 255; v >= 0; v--) { acc += hist[v]; if (acc > total * 0.01) { hi = v; break; } }
    const k = 255 / Math.max(1, hi - lo);
    for (let i = 0; i < d.length; i += 4) { const v = Math.max(0, Math.min(255, (d[i] - lo) * k)); d[i] = d[i + 1] = d[i + 2] = v; }
    g.setTransform(1, 0, 0, 1, 0, 0); g.putImageData(im, 0, 0);
    return c;
  }
  function renderThumbs() {
    const box = $("thumbs"); box.innerHTML = "";
    pages.forEach((p, i) => {
      const fig = document.createElement("figure");
      const c = cleaned(p); const t = document.createElement("img"); t.src = c.toDataURL("image/jpeg", 0.5); t.alt = `Page ${i + 1}`;
      const cap = document.createElement("figcaption");
      cap.innerHTML = `Page ${i + 1} <button type="button" title="Rotate 90°">⟳ Rotate</button>`;
      cap.querySelector("button").onclick = () => { p.rot = (p.rot + 90) % 360; renderThumbs(); };
      fig.append(t, cap); box.append(fig);
    });
  }
  $("photoFiles").addEventListener("change", async (e) => {
    pages = [];
    status("photoStatus", "Loading…");
    try {
      for (const f of e.target.files) {
        const cs = f.type === "application/pdf" || /\.pdf$/i.test(f.name) ? await pdfToCanvases(new Uint8Array(await f.arrayBuffer())) : [await imageToCanvas(f)];
        cs.forEach((c) => pages.push({ source: c, rot: 0 }));
      }
      renderThumbs();
      status("photoStatus", `${pages.length} page(s) loaded. Turn any sideways or upside-down page with ⟳ Rotate.`, "ok");
    } catch (err) { status("photoStatus", "Could not load: " + err.message, "err"); }
  });

  // ---------- 3. Claude transcription
  async function transcribePage(key, jpegB64, n, tail, hint) {
    const res = await fetch("https://api.anthropic.com/v1/messages", {
      method: "POST",
      headers: {
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json",
        "anthropic-dangerous-direct-browser-access": "true",
        "anthropic-beta": "server-side-fallback-2026-07-01",
      },
      body: JSON.stringify({
        model: MODEL, max_tokens: 16000, system: SYSTEM,
        output_config: { effort: "high" }, fallbacks: "default",
        messages: [{ role: "user", content: [
          { type: "image", source: { type: "base64", media_type: "image/jpeg", data: jpegB64 } },
          { type: "text", text: `Page ${n}. If the image is rotated or upside down, read it in the correct orientation.\n`
            + (tail ? `The previous page ended with:\n${tail}\nContinue from there (do not repeat it).\n` : "")
            + (hint ? `Notes from the user: ${hint}\n` : "")
            + "Transcribe the answers on this page into the markup." },
        ] }],
      }),
    });
    const j = await res.json();
    if (!res.ok) throw new Error((j.error && j.error.message) || res.statusText);
    if (j.stop_reason === "refusal") throw new Error(`page ${n}: the model declined this page`);
    let text = j.content.filter((b) => b.type === "text").map((b) => b.text).join("").trim();
    if (text.startsWith("```")) text = text.replace(/^```[a-z]*\n?/, "").replace(/```\s*$/, "");
    return text;
  }

  $("readBtn").addEventListener("click", async () => {
    const key = $("apikey").value.trim();
    if (!key) return status("readStatus", "Enter your Anthropic API key first.", "err");
    if (!pages.length) return status("readStatus", "Upload the marking-scheme pages first.", "err");
    if ($("remember").checked) store.set("apikey", key); else store.del("apikey");
    $("readBtn").disabled = true;
    const out = []; let tail = "";
    try {
      for (let i = 0; i < pages.length; i++) {
        status("readStatus", `Reading page ${i + 1} of ${pages.length}… (about 30–60 s per page)`);
        const jpeg = cleaned(pages[i]).toDataURL("image/jpeg", 0.88).split(",")[1];
        const txt = await transcribePage(key, jpeg, i + 1, tail, $("hint").value.trim());
        out.push(`# --- page ${i + 1} ---\n${txt}`);
        tail = txt.split("\n").slice(-6).join("\n");
        $("markup").value = out.join("\n") + "\n";
      }
      status("readStatus", "Done. Check the typed text below, correct anything, then build the Word file.", "ok");
    } catch (err) {
      status("readStatus", "Stopped: " + err.message + " (pages read so far are kept below)", "err");
    } finally { $("readBtn").disabled = false; }
  });

  $("exampleBtn").addEventListener("click", async () => {
    const r = await fetch("examples/business_studies_2026.txt");
    $("markup").value = await r.text();
    status("readStatus", "Example loaded (Business Studies 2026).", "ok");
  });

  // ---------- 4. build .docx
  $("buildBtn").addEventListener("click", async () => {
    const text = $("markup").value;
    if (!text.trim()) return status("buildStatus", "There is no typed content yet.", "err");
    try {
      const lay = readLayout();
      const doc = buildDocument(docx, text, lay, { toBamini, renderChart });
      const blob = await docx.Packer.toBlob(doc);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = ($("fname").value.trim() || "marking_scheme") + ".docx";
      document.body.append(a); a.click(); a.remove();
      status("buildStatus", "Downloaded. Open it in Word on a computer that has the Bamini font.", "ok");
    } catch (err) { status("buildStatus", "Could not build: " + err.message, "err"); }
  });
})();
