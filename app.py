"""Web app: upload the model-format PDF + the photographed marking scheme -> download the Word file.
Run locally:  streamlit run app.py      (deploy free on Streamlit Community Cloud from GitHub)"""
import io
import os
import tempfile

import streamlit as st
from PIL import Image

from markscheme.builder import build_docx
from markscheme.layout import analyze_reference
from markscheme.transcribe import clean_image, pdf_to_images, transcribe

st.set_page_config(page_title="Marking Scheme Re-typer", page_icon="📄", layout="wide")
st.title("Marking Scheme Re-typer")
st.caption("Model format PDF  +  photos of the new marking scheme  →  Word (.docx) in Bamini, same layout")

with st.sidebar:
    st.subheader("Settings")
    key = st.text_input("Anthropic API key", type="password", value=os.environ.get("ANTHROPIC_API_KEY", ""),
                        help="Used only to read the photographed pages. Not stored.")
    subject_ta = st.text_input("Header subject (Tamil, Unicode)", "வணிகக் கல்வி")
    footer_subject = st.text_input("Footer subject line", "Business Studies / A/L - 2026")
    first_page = st.number_input("First page number", 1, 999, 1)
    font = st.text_input("Tamil font name", "", help="Blank = use the font found in the model PDF (e.g. Baamini)")
    hint = st.text_area("Notes for the reader (optional)", "", help="e.g. 'Paper I MCQ answers are on page 1'")

c1, c2 = st.columns(2)
ref = c1.file_uploader("1. Model format PDF", type=["pdf"])
photos = c2.file_uploader("2. New marking scheme (PDF or photos)", type=["pdf", "jpg", "jpeg", "png"],
                          accept_multiple_files=True)

if ref:
    tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False); tmp.write(ref.getvalue()); tmp.close()
    lay = analyze_reference(tmp.name)
    st.success(f"Layout read: font **{lay.body_font} {lay.body_size:g}pt**, margins L {lay.margin_left/72:.2f}\" "
               f"R {lay.margin_right/72:.2f}\" T {lay.margin_top/72:.2f}\" B {lay.margin_bottom/72:.2f}\", "
               f"footer “{lay.publisher}”")

images = []
for f in photos or []:
    images += pdf_to_images(f.getvalue()) if f.name.lower().endswith(".pdf") else [Image.open(io.BytesIO(f.getvalue()))]

rotations = {}
if images:
    st.subheader("3. Check page orientation")
    cols = st.columns(6)
    for i, img in enumerate(images, 1):
        with cols[(i - 1) % 6]:
            rot = st.selectbox(f"Page {i}", [0, 90, 180, 270], key=f"r{i}", format_func=lambda d: f"rotate {d}°")
            rotations[i] = rot
            st.image(clean_image(img, rot, 400))

if "markup" not in st.session_state:
    st.session_state.markup = ""

if st.button("4. Read pages and type the answers", disabled=not (ref and images and key)):
    os.environ["ANTHROPIC_API_KEY"] = key
    bar = st.progress(0.0)
    st.session_state.markup = transcribe(images, rotations, hint,
                                         progress=lambda i, n: bar.progress(i / n, f"Page {i}/{n}"))

st.subheader("5. Review the typed content (edit anything, then build)")
st.session_state.markup = st.text_area("Content markup", st.session_state.markup, height=420)

if st.button("6. Build Word file", type="primary", disabled=not (ref and st.session_state.markup.strip())):
    lay.update({"header_subject": subject_ta, "footer_subject": footer_subject,
                "first_page_number": int(first_page), "body_font": font})
    out = tempfile.NamedTemporaryFile(suffix=".docx", delete=False).name
    build_docx(st.session_state.markup, lay, out)
    st.download_button("Download .docx", open(out, "rb").read(), file_name="marking_scheme.docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
