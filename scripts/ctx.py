import re, sys

p = sys.argv[1]
kw = sys.argv[2]
h = open(p, encoding="utf-8", errors="ignore").read()
for m in re.finditer(kw, h):
    seg = h[max(0, m.start() - 600):m.start() + 200]
    print("...", re.sub(r"\s+", " ", seg)[-500:])
    print("-" * 60)
