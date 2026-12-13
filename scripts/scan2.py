import re, sys, requests, urllib.parse

u = sys.argv[1]
r = requests.get(u, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}, timeout=45, verify=False)
r.encoding = r.apparent_encoding or "utf-8"
h = r.text
print("LEN", len(h))
print("--- hrefs ---")
seen = set()
for m in re.finditer(r"""href=["']([^"']+)["']""", h):
    x = urllib.parse.urljoin(u, m.group(1))
    if x not in seen and "css" not in x and "javascript" not in x:
        seen.add(x)
        print(x)
print("--- scripts with ajax/url ---")
for m in re.finditer(r"""url\s*:\s*["']([^"']+)["']""", h):
    print("AJAX", m.group(1))
