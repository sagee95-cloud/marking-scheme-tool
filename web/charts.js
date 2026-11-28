// Redraw a graph from a CHARTJSON spec on a canvas (300 dpi-ish) and return PNG bytes for docx.js.
(function (root) {
  function b64ToBytes(b64) {
    const bin = atob(b64), out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  function renderChart(specText, widthIn) {
    let spec;
    try { spec = typeof specText === "string" ? JSON.parse(specText) : specText; } catch (e) { return null; }
    const W = Math.round((widthIn || 3.6) * 300), H = Math.round(W * (spec.aspect || 0.8));
    const c = document.createElement("canvas"); c.width = W; c.height = H;
    const g = c.getContext("2d");
    g.fillStyle = "#fff"; g.fillRect(0, 0, W, H);
    const padL = W * 0.12, padB = H * 0.13, padT = H * 0.06, padR = W * 0.08;
    const [x0, x1] = spec.xlim || [0, 10], [y0, y1] = spec.ylim || [0, 10];
    const X = (x) => padL + (x - x0) / (x1 - x0) * (W - padL - padR);
    const Y = (y) => H - padB - (y - y0) / (y1 - y0) * (H - padB - padT);
    const font = (px) => `${px}px "Latha","Nirmala UI","Noto Sans Tamil",Arial,sans-serif`;
    const fs = Math.round(W / 34);
    g.strokeStyle = "#000"; g.fillStyle = "#000"; g.lineCap = "round"; g.lineJoin = "round";

    for (const f of spec.fills || []) {
      g.fillStyle = "#d9d9d9"; g.beginPath();
      f.points.forEach(([x, y], i) => (i ? g.lineTo(X(x), Y(y)) : g.moveTo(X(x), Y(y))));
      g.closePath(); g.fill(); g.fillStyle = "#000";
      if (f.label) {
        const cx = f.points.reduce((a, p) => a + p[0], 0) / f.points.length, cy = f.points.reduce((a, p) => a + p[1], 0) / f.points.length;
        g.font = font(fs * 0.9); g.textAlign = "center"; g.fillText(f.label, X(cx), Y(cy)); g.textAlign = "left";
      }
    }
    // axes
    g.lineWidth = W / 300 * 1.4;
    g.beginPath(); g.moveTo(X(x0), Y(y1)); g.lineTo(X(x0), Y(y0)); g.lineTo(X(x1), Y(y0)); g.stroke();
    g.font = font(fs);
    if (spec.xlabel) { g.textAlign = "center"; g.fillText(spec.xlabel, (X(x0) + X(x1)) / 2, H - padB * 0.25); }
    if (spec.ylabel) { g.save(); g.translate(padL * 0.4, (Y(y0) + Y(y1)) / 2); g.rotate(-Math.PI / 2); g.textAlign = "center"; g.fillText(spec.ylabel, 0, 0); g.restore(); }
    if (spec.title) { g.textAlign = "center"; g.fillText(spec.title, W / 2, padT * 0.8); }
    g.textAlign = "left";
    for (const ln of spec.lines || []) {
      const pts = ln.points;
      g.lineWidth = W / 300 * 1.6;
      g.setLineDash(ln.style === "--" ? [W / 80, W / 120] : ln.style === ":" ? [W / 300, W / 120] : []);
      g.beginPath();
      if (ln.smooth && pts.length > 2) {
        g.moveTo(X(pts[0][0]), Y(pts[0][1]));
        for (let i = 1; i < pts.length - 1; i++) {
          const mx = (X(pts[i][0]) + X(pts[i + 1][0])) / 2, my = (Y(pts[i][1]) + Y(pts[i + 1][1])) / 2;
          g.quadraticCurveTo(X(pts[i][0]), Y(pts[i][1]), mx, my);
        }
        const L = pts[pts.length - 1]; g.lineTo(X(L[0]), Y(L[1]));
      } else pts.forEach(([x, y], i) => (i ? g.lineTo(X(x), Y(y)) : g.moveTo(X(x), Y(y))));
      g.stroke(); g.setLineDash([]);
      if (ln.label) { const L = pts[pts.length - 1]; g.font = font(fs); g.fillText(ln.label, X(L[0]) + fs * 0.4, Y(L[1]) + fs * 0.35); }
    }
    for (const gd of spec.guides || []) {
      const [x, y] = gd.xy; g.lineWidth = W / 300; g.setLineDash([W / 300, W / 140]);
      g.beginPath(); g.moveTo(X(x), Y(y0)); g.lineTo(X(x), Y(y)); g.lineTo(X(x0), Y(y)); g.stroke(); g.setLineDash([]);
    }
    for (const p of spec.points || []) {
      const [x, y] = p.xy; g.beginPath(); g.arc(X(x), Y(y), W / 180, 0, Math.PI * 2); g.fill();
      if (p.label) { g.font = font(fs); g.fillText(p.label, X(x) + fs * 0.4, Y(y) - fs * 0.4); }
    }
    for (const a of spec.arrows || []) {
      const [fx, fy] = a.from, [tx, ty] = a.to, ang = Math.atan2(Y(ty) - Y(fy), X(tx) - X(fx)), hl = W / 60;
      g.lineWidth = W / 300; g.beginPath(); g.moveTo(X(fx), Y(fy)); g.lineTo(X(tx), Y(ty));
      g.lineTo(X(tx) - hl * Math.cos(ang - 0.4), Y(ty) - hl * Math.sin(ang - 0.4)); g.moveTo(X(tx), Y(ty));
      g.lineTo(X(tx) - hl * Math.cos(ang + 0.4), Y(ty) - hl * Math.sin(ang + 0.4)); g.stroke();
    }
    for (const t of spec.texts || []) { g.font = font(fs * (t.size ? t.size / 9 : 0.9)); g.textAlign = t.ha || "left"; g.fillText(t.text, X(t.xy[0]), Y(t.xy[1])); }
    const url = c.toDataURL("image/png");
    return { data: b64ToBytes(url.split(",")[1]), width: W, height: H, url };
  }

  root.renderChart = renderChart;
  root.b64ToBytes = b64ToBytes;
})(window);
