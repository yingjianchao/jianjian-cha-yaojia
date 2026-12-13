import re, sys

p = sys.argv[1]
h = open(p, encoding="utf-8", errors="ignore").read()
t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S)
t = re.sub(r"<[^>]+>", " ", t)
t = re.sub(r"\s+", " ", t)
print(t[:1500])
print("=== links ===")
for x in sorted(set(re.findall(r'(?:href|src)="([^"]+)"', h))):
    if "css" in x or x.startswith("data:"):
        continue
    print(x)
