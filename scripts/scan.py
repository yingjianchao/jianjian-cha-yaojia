import re, sys, urllib.parse, requests

u = sys.argv[1]
r = requests.get(u, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}, timeout=45, verify=False)
r.encoding = r.apparent_encoding or "utf-8"
seen = set()
for m in re.finditer(r"""(?:href|src)\s*=\s*["']([^"']+)["']""", r.text):
    x = m.group(1)
    low = x.lower()
    if any(k in low for k in ("upload", "file", "attach", ".xls", ".doc", ".pdf", ".zip", "download")):
        a = urllib.parse.urljoin(u, x)
        if a not in seen:
            seen.add(a)
            print(a)
print("---text around 附件---")
txt = re.sub(r"<[^>]+>", " ", r.text)
for m in re.finditer("附件", txt):
    print(txt[m.start():m.start() + 60].replace("\n", " "))
