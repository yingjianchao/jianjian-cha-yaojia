import re, sys, requests
u = sys.argv[1]
r = requests.get(u, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}, timeout=45, verify=False)
r.encoding = r.apparent_encoding or "utf-8"
h = r.text
m = re.search(r"<title>(.*?)</title>", h, re.S)
print("TITLE:", m.group(1).strip() if m else "?")
txt = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S)
txt = re.sub(r"<[^>]+>", " ", txt)
txt = re.sub(r"\s+", " ", txt)
print(txt[:1500])
