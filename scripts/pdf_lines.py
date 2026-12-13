import re, sys
from pypdf import PdfReader
p = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 40
r = PdfReader(p)
txt = "\n".join((pg.extract_text() or "") for pg in r.pages[:3])
lines = [re.sub(r"\s+", " ", ln).strip() for ln in txt.splitlines() if ln.strip()]
for ln in lines[:n]:
    print(repr(ln[:110]))
