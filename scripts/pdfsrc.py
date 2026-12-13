import re, sys

p = sys.argv[1]
h = open(p, encoding="utf-8", errors="ignore").read()
for m in re.finditer(r'src="([^"]*(?:attach|pdf|filemanager)[^"]*)"', h):
    print(m.group(1))
