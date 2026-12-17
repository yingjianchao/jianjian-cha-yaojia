# -*- coding: utf-8 -*-
"""列表页批量采集：抓栏目页里的公告链接，逐篇调用 harvest_prov.py

用法： python scripts/crawl_articles.py <省名> <key> <列表页> <关键词> [页数=1] [每页条数=12]
"""
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

import requests

requests.packages.urllib3.disable_warnings()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}
HERE = Path(__file__).resolve().parent


def anchors(url):
    r = requests.get(url, headers=UA, timeout=60, verify=False)
    r.encoding = r.apparent_encoding or "utf-8"
    out = []
    for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>([\s\S]{0,180}?)</a>', r.text, re.I):
        href, text = m.group(1), re.sub(r"<[^>]+>", "", m.group(2))
        text = re.sub(r"\s+", "", text)
        out.append((urllib.parse.urljoin(r.url, href), text))
    return out, r.text


def page_urls(list_url, page):
    """常见政府站翻页：index.html / index_1.html / index_2.html"""
    if page == 0:
        return list_url
    base = list_url.rsplit("/", 1)[0]
    return f"{base}/index_{page}.html"


def main():
    province, key, list_url, kw = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    pages = int(sys.argv[5]) if len(sys.argv) > 5 else 1
    per = int(sys.argv[6]) if len(sys.argv) > 6 else 12
    todo, seen = [], set()
    for p in range(pages):
        try:
            items, _ = anchors(page_urls(list_url, p))
        except Exception as e:
            print("列表页失败", page_urls(list_url, p), repr(e)[:80])
            continue
        n = 0
        for u, t in items:
            if not u.startswith("http") or u == list_url:
                continue
            if kw not in t or len(t) < 6:
                continue
            if u in seen:
                continue
            seen.add(u)
            todo.append((u, t))
            n += 1
            if n >= per:
                break
    print(f"{province}: 找到 {len(todo)} 篇 -> 逐篇采集")
    for u, t in todo:
        print("·", t[:44], u[:90], flush=True)
        subprocess.run([sys.executable, str(HERE / "harvest_prov.py"), province, key, u,
                        "--type", "挂网价", "--max", "2", "--merge"],
                       cwd=str(HERE.parent))


if __name__ == "__main__":
    main()
