"""Redraw graphs/diagrams cleanly (crisp vector-quality PNG, 300 dpi) from a JSON spec,
and clean up photographed figures when a redraw is not wanted."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageFilter, ImageOps  # noqa: E402

OUT_DIR = os.path.join(tempfile.gettempdir(), "markscheme_charts")


def _smooth(pts):
    pts = np.array(pts, dtype=float)
    if len(pts) < 3:
        return pts
    t = np.linspace(0, 1, len(pts)); tt = np.linspace(0, 1, 200)
    deg = min(3, len(pts) - 1)
    return np.c_[np.polyval(np.polyfit(t, pts[:, 0], deg), tt), np.polyval(np.polyfit(t, pts[:, 1], deg), tt)]


def render_chart(spec_or_path, width_in: float = 3.6) -> str:
    spec = spec_or_path
    if isinstance(spec_or_path, str):
        spec = json.load(open(spec_or_path, encoding="utf-8")) if os.path.exists(spec_or_path) else json.loads(spec_or_path)
    os.makedirs(OUT_DIR, exist_ok=True)
    key = hashlib.md5(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:12]
    out = os.path.join(OUT_DIR, f"chart_{key}.png")

    from matplotlib import font_manager
    have = {f.name for f in font_manager.fontManager.ttflist}
    fams = [f for f in ("Latha", "Nirmala UI", "Noto Sans Tamil", "Lohit Tamil") if f in have] + ["DejaVu Sans"]
    plt.rcParams.update({"font.family": fams, "font.size": 9})
    fig, ax = plt.subplots(figsize=(width_in, width_in * spec.get("aspect", 0.8)), dpi=300)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_linewidth(1.1); ax.spines["bottom"].set_linewidth(1.1)
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_xlim(*spec.get("xlim", [0, 10])); ax.set_ylim(*spec.get("ylim", [0, 10]))
    if spec.get("xlabel"):
        ax.set_xlabel(spec["xlabel"])
    if spec.get("ylabel"):
        ax.set_ylabel(spec["ylabel"])
    if spec.get("title"):
        ax.set_title(spec["title"], fontsize=10)
    for f in spec.get("fills", []):
        p = np.array(f["points"], dtype=float)
        ax.fill(p[:, 0], p[:, 1], color="#d9d9d9", zorder=0)
        if f.get("label"):
            ax.text(p[:, 0].mean(), p[:, 1].mean(), f["label"], ha="center", va="center", fontsize=8)
    for ln in spec.get("lines", []):
        p = _smooth(ln["points"]) if ln.get("smooth") else np.array(ln["points"], dtype=float)
        ax.plot(p[:, 0], p[:, 1], ln.get("style", "-"), color="black", lw=1.4)
        if ln.get("label"):
            ax.text(p[-1, 0] + 0.15, p[-1, 1], ln["label"], va="center", fontsize=9)
    for g in spec.get("guides", []):
        x, y = g["xy"]
        ax.plot([x, x], [ax.get_ylim()[0], y], ":", color="black", lw=0.9)
        ax.plot([ax.get_xlim()[0], x], [y, y], ":", color="black", lw=0.9)
    for pt in spec.get("points", []):
        x, y = pt["xy"]
        ax.plot([x], [y], "o", color="black", ms=3)
        if pt.get("label"):
            ax.text(x + 0.15, y + 0.15, pt["label"], fontsize=9)
    for a in spec.get("arrows", []):
        ax.annotate("", xy=a["to"], xytext=a["from"], arrowprops=dict(arrowstyle="->", lw=1))
    for t in spec.get("texts", []):
        ax.text(*t["xy"], t["text"], fontsize=t.get("size", 8), ha=t.get("ha", "left"))
    fig.tight_layout()
    fig.savefig(out, dpi=300, facecolor="white")
    plt.close(fig)
    return out


def clean_figure(path: str, box=None, out=None) -> str:
    """Crop a photographed figure and turn it into a crisp black-on-white image."""
    img = Image.open(path)
    if box:
        img = img.crop(box)
    g = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=2)
    g = g.resize((g.width * 2, g.height * 2), Image.LANCZOS).filter(ImageFilter.MedianFilter(3))
    bw = g.point(lambda v: 255 if v > 150 else 0, "L")
    out = out or os.path.splitext(path)[0] + "_clean.png"
    bw.save(out, dpi=(300, 300))
    return out
