"""小工具：抓页面里的附件链接 / 下载文件。

用法：
    python scripts/harvest.py links <url> [关键词]
    python scripts/harvest.py get <url> <输出路径>
"""
import sys, os, re, urllib.parse
import requests

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
EXT = (".zip", ".xls", ".xlsx", ".rar", ".7z", ".pdf", ".csv", ".doc", ".docx")


def links(url, kw=""):
    r = requests.get(url, headers=UA, timeout=45, verify=False)
    r.encoding = r.apparent_encoding or "utf-8"
    html = r.text
    print("status", r.status_code, "len", len(html), "final", r.url)
    found = []
    for m in re.finditer(r'href\s*=\s*["\']([^"\']+)["\']', html, re.I):
        href = m.group(1)
        low = href.lower()
        if not (low.endswith(EXT) or "download" in low or "attach" in low or "filename=" in low):
            continue
        absu = urllib.parse.urljoin(r.url, href)
        if absu in [f[0] for f in found]:
            continue
        # 抓 href 附近文字当标题
        tail = html[m.end():m.end() + 220]
        text = re.sub(r"<[^>]+>", "", tail).strip()[:60]
        found.append((absu, text))
    for u, t in found:
        if kw and kw not in u and kw not in t:
            continue
        print(u, "|", t)
    if not found:
        print("(无附件链接)")


def get(url, out):
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with requests.get(url, headers=UA, timeout=120, stream=True, verify=False) as r:
        r.raise_for_status()
        n = 0
        with open(out, "wb") as f:
            for chunk in r.iter_content(65536):
                f.write(chunk)
                n += len(chunk)
    head = open(out, "rb").read(4)
    print("saved", out, n, "bytes", "head", head)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "links":
        links(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "")
    else:
        get(sys.argv[2], sys.argv[3])
