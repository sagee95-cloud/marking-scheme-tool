// Unicode Tamil -> Bamini (legacy ASCII-encoded Tamil font). Same mapping as markscheme/bamini.py,
// verified against Baamini text extracted from a real marking-scheme PDF.
(function (root) {
  const CONS = { "க": "f", "ங": "q", "ச": "r", "ஞ": "Q", "ட": "l", "ண": "z", "த": "j", "ந": "e", "ப": "g", "ம": "k",
    "ய": "a", "ர": "u", "ல": "y", "வ": "t", "ழ": "o", "ள": "s", "ற": "w", "ன": "d", "ஜ": "[", "ஷ": "\\", "ஸ": "]", "ஹ": "`" };
  const VOWELS = { "அ": "m", "ஆ": "M", "இ": ",", "ஈ": "<", "உ": "c", "ஊ": "C", "எ": "v", "ஏ": "V", "ஐ": "I", "ஒ": "x",
    "ஓ": "X", "ஔ": "xs", "ஃ": "/" };
  const U = { "க": "F", "ங": "*", "ச": "R", "ஞ": "Q", "ட": "L", "ண": "Z", "த": "J", "ந": "E", "ப": "G", "ம": "K", "ய": "A",
    "ர": "U", "ல": "Y", "வ": "T", "ழ": "O", "ள": "S", "ற": "W", "ன": "D" };
  const UU = { "க": "$", "ச": "R+", "ட": "_", "ண": "Z}", "த": "J}", "ந": "E}", "ப": "g+", "ம": "%", "ய": "A+", "ர": "&",
    "ல": "Y}", "வ": "T+", "ழ": "O+", "ள": "S}", "ற": "W}", "ன": "D}" };
  const SIGN = { "ா": "h", "ி": "p", "ீ": "P", "்": ";" };
  const PREFIX = { "ெ": "n", "ே": "N", "ை": "i" };
  const TWO = { "ொ": ["n", "h"], "ோ": ["N", "h"], "ௌ": ["n", "s"] };

  function toBamini(text) {
    const out = [];
    let i = 0;
    const n = text.length;
    while (i < n) {
      const ch = text[i];
      if (VOWELS[ch]) { out.push(VOWELS[ch]); i++; continue; }
      if (CONS[ch]) {
        if (text.startsWith("ஸ்ரீ", i)) { out.push("="); i += 4; continue; }
        let code = CONS[ch], base = ch, len = 1;
        if (text.startsWith("க்ஷ", i)) { code = "{"; len = 3; }
        i += len;
        const s = i < n ? text[i] : "";
        if (s === "ு") { out.push(code !== "{" && U[base] ? U[base] : code + "{"); i++; }
        else if (s === "ூ") { out.push(code !== "{" && UU[base] ? UU[base] : code + "_"); i++; }
        else if (SIGN[s]) {
          if (base === "ட" && s === "ி" && code !== "{") out.push("b");
          else if (base === "ட" && s === "ீ" && code !== "{") out.push("B");
          else out.push(code + SIGN[s]);
          i++;
        } else if (PREFIX[s]) { out.push(PREFIX[s] + code); i++; }
        else if (TWO[s]) { out.push(TWO[s][0] + code + TWO[s][1]); i++; }
        else out.push(code);
        continue;
      }
      out.push(ch === "," ? ">" : ch);
      i++;
    }
    return out.join("");
  }
  root.toBamini = toBamini;
  if (typeof module !== "undefined") module.exports = { toBamini };
})(typeof window !== "undefined" ? window : globalThis);
