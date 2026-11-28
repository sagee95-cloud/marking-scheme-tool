"""Unicode Tamil -> Bamini (legacy ASCII-encoded Tamil font) converter.

Mapping verified against Baamini-encoded text extracted from a real marking-scheme PDF
(e.g. கூடிய=$ba, மூலதனம்=%yjdk;, பூர்த்தி=g+u;j;jp, ரூபா=&gh, comma=>).
"""
import re

CONS = {
    "க": "f", "ங": "q", "ச": "r", "ஞ": "Q", "ட": "l", "ண": "z", "த": "j", "ந": "e",
    "ப": "g", "ம": "k", "ய": "a", "ர": "u", "ல": "y", "வ": "t", "ழ": "o", "ள": "s",
    "ற": "w", "ன": "d", "ஜ": "[", "ஷ": "\\", "ஸ": "]", "ஹ": "`",
}
VOWELS = {
    "அ": "m", "ஆ": "M", "இ": ",", "ஈ": "<", "உ": "c", "ஊ": "C", "எ": "v", "ஏ": "V",
    "ஐ": "I", "ஒ": "x", "ஓ": "X", "ஔ": "xs", "ஃ": "/",
}
U_FORM = {  # consonant + ு
    "க": "F", "ங": "*", "ச": "R", "ஞ": "Q", "ட": "L", "ண": "Z", "த": "J", "ந": "E",
    "ப": "G", "ம": "K", "ய": "A", "ர": "U", "ல": "Y", "வ": "T", "ழ": "O", "ள": "S",
    "ற": "W", "ன": "D",
}
UU_FORM = {  # consonant + ூ
    "க": "$", "ச": "R+", "ட": "_", "ண": "Z}", "த": "J}", "ந": "E}", "ப": "g+",
    "ம": "%", "ய": "A+", "ர": "&", "ல": "Y}", "வ": "T+", "ழ": "O+", "ள": "S}",
    "ற": "W}", "ன": "D}",
}
GRANTHA = set("ஜஷஸஹ")
SIGN = {"ா": "h", "ி": "p", "ீ": "P", "்": ";"}
PREFIX = {"ெ": "n", "ே": "N", "ை": "i"}
TWO_PART = {"ொ": ("n", "h"), "ோ": ("N", "h"), "ௌ": ("n", "s")}
PUNCT = {",": ">"}

TAMIL_RE = re.compile(r"[஀-௿]")


def _cons_code(text, i):
    """Return (code, length) for a consonant cluster starting at i (handles க்ஷ, ஸ்ரீ)."""
    if text.startswith("ஸ்ரீ", i):
        return "=", 4
    if text.startswith("க்ஷ", i):
        return "{", 3
    return CONS[text[i]], 1


def to_bamini(text: str) -> str:
    out = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in VOWELS:
            out.append(VOWELS[ch]); i += 1; continue
        if ch in CONS:
            base_char = ch
            code, ln = _cons_code(text, i)
            if code == "=":
                out.append(code); i += ln; continue
            i += ln
            sign = text[i] if i < n else ""
            if sign == "ு":
                if code == "{":
                    out.append("{" + "{"[:0] + "F")
                elif base_char in U_FORM:
                    out.append(U_FORM[base_char])
                else:  # grantha + u
                    out.append(code + "{")
                i += 1
            elif sign == "ூ":
                if base_char in UU_FORM and code != "{":
                    out.append(UU_FORM[base_char])
                else:
                    out.append(code + "_")
                i += 1
            elif sign in SIGN:
                if base_char == "ட" and sign == "ி":
                    out.append("b")
                elif base_char == "ட" and sign == "ீ":
                    out.append("B")
                else:
                    out.append(code + SIGN[sign])
                i += 1
            elif sign in PREFIX:
                out.append(PREFIX[sign] + code); i += 1
            elif sign in TWO_PART:
                a, b = TWO_PART[sign]
                out.append(a + code + b); i += 1
            else:
                out.append(code)
            continue
        if ch in PUNCT:
            out.append(PUNCT[ch]); i += 1; continue
        out.append(ch); i += 1
    return "".join(out)


def split_runs(text: str):
    """Split mixed text into (kind, segment) where kind is 'ta' (Tamil, incl. surrounding
    spaces/punctuation that sit between Tamil words) or 'en' (Latin letters/digits/symbols)."""
    runs = []
    for m in re.finditer(r"[A-Za-z][A-Za-z0-9&\-/'’.]*(?:\s+[A-Za-z][A-Za-z0-9&\-/'’.]*)*|[^A-Za-z]+", text):
        seg = m.group(0)
        kind = "en" if re.match(r"[A-Za-z]", seg) else "ta"
        if kind == "ta" and not TAMIL_RE.search(seg):
            kind = "sym"  # digits / punctuation only
        runs.append((kind, seg))
    return runs
