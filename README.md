# Marking Scheme Re-typer

Turns photographed marking-scheme pages into a clean **Word (.docx)** file typed in **Bamini**,
using the **same layout as a model-format PDF** (margins, header, footer, title box, MCQ grid,
fonts, page numbering). No database: everything happens per run.

## How it works

```
 model-format PDF ──► layout.py      reads page size, margins, header/footer, font (e.g. Baamini 12pt), page numbers
 photos / scan PDF ─► transcribe.py  fixes rotation + contrast, Claude reads each page and types ONLY the answers
                                     (questions skipped, marking notes kept) into simple markup
 markup (editable) ─► builder.py     converts Tamil Unicode → Bamini, builds tables, fractions, bullets,
                                     marks lines; charts.py redraws graphs cleanly at 300 dpi
                   ──► marking_scheme.docx
```

1. Upload the **model format PDF** (last year's typed scheme).
2. Upload the **new scheme photos** (PDF or JPG/PNG). Fix any page rotation in the preview.
3. Click **Read pages** – the answers are typed for you.
4. **Review/edit** the typed text (nothing is changed silently – the markup is plain text).
5. Click **Build Word file** and download.

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

Command line:

```bash
python -m markscheme.cli --reference format.pdf --photos new_scheme.pdf \
  --subject-ta "வணிகக் கல்வி" --footer-subject "Business Studies / A/L - 2026" \
  --rotate "5:180,6:180" --save-content typed.txt -o out.docx
# after editing typed.txt:
python -m markscheme.cli --reference format.pdf --content typed.txt -o out.docx
```

Reading photos needs an Anthropic API key (`ANTHROPIC_API_KEY`, or paste it in the app sidebar).
Building from already-typed markup needs no key.

## Deploy (free) from GitHub

1. Push this repo to GitHub.
2. Go to share.streamlit.io → **New app** → pick the repo, branch `main`, file `app.py` → Deploy.
3. Optional: add `ANTHROPIC_API_KEY` under the app's **Secrets** so users don't paste it.

## Content markup

See the docstring at the top of `markscheme/builder.py`. Example:

```
TITLE|2026|வணிகக் கல்வி II|விடைகள்
C|பகுதி I
L|1.|(i) (அ)|1.|உணவு
L|||2.|சுகாதாரம்
R|(01 x 2 விடயங்கள் = 02 புள்ளிகள்)
TABLE|h|50,50
ROW|அனுகூலங்கள்|பிரதிகூலங்கள்
ROW|1. ...|1. ...
ROWB|(01 புள்ளி)|(01 புள்ளி)
ENDTABLE
CHARTJSON|{"xlabel":"Quantity","ylabel":"Price","lines":[{"points":[[1,9],[9,1]],"label":"D"}]}|3.5
```

`examples/business_studies_2026.txt` is a complete real example (A/L Business Studies 2026).

## Notes
- The computer opening the .docx needs the Bamini font installed (the font name is read from the
  model PDF – e.g. `Baamini` – and can be changed in the sidebar).
- Tamil is converted to Bamini encoding (`markscheme/bamini.py`, checked against real Baamini text);
  English words, `x`, `/`, `;` etc. are kept in Times New Roman so they are not garbled by the font.
