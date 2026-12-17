#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""黑龙江：黑龙江省药品常态挂网结果公示（月度 xlsx/rar 附件）。
栏目：https://ggzyjyw.hlj.gov.cn/jyfwdt/003002/003002005/003002005004/
附件直链：https://ggzyjyw.hlj.gov.cn/hljggzy/<articleId>/<fileId>/<urlencode 文件名>
"""
import os, re, io, json, glob, zipfile, urllib.parse, tempfile, shutil
import requests, pandas as pd, rarfile

requests.packages.urllib3.disable_warnings()
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DL = os.environ.get("HLJ_DL", os.path.join(os.path.dirname(REPO), "hlj", "dl"))
OUT = os.path.join(REPO, "data", "drug_caps", "heilongjiang.json")
BASE = "https://ggzyjyw.hlj.gov.cn"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0 Safari/537.36"
COL = "https://ggzyjyw.hlj.gov.cn/jyfwdt/003002/003002005/003002005004/"

ARTICLES = """
20261217/a2cf398b-915c-49c8-8a2c-b335ca33aa70.html
20261127/fe425a1a-3629-4183-ab0d-91eb405bd5e9.html
20261120/50f5061b-34b6-4c3e-aa9e-9b4b5df9c018.html
20261116/d941edb7-9f55-4c04-ba79-b2277516131a.html
20261113/e2fe0010-5fe3-4035-bc42-53a3853c5a9e.html
20261204/b3bc5eb4-d3cb-4a3b-a516-212f99775ae9.html
20261019/12d579b9-eef0-4c59-80a8-d3861c0fd563.html
20260918/2f0626b3-b516-4bf1-ab88-a79a6935958b.html
20260818/74e6d1e5-d37f-46b6-9e2c-fc45fc171bf5.html
20260629/9ef936bb-5c39-4c2b-86f1-99c9f4ad73e2.html
20260422/f6ba64e6-254b-4960-ad27-5091f507efb3.html
""".split()

S = requests.Session(); S.trust_env = False; S.verify = False
S.headers.update({"User-Agent": UA, "Referer": COL})

os.makedirs(DL, exist_ok=True)

def fetch(url, **kw):
    return S.get(url, timeout=120, **kw)

def art_attachments(rel):
    url = COL + rel
    try:
        t = fetch(url).text
    except Exception as e:
        print("  page err", rel, e); return []
    return [m.group(1) for m in re.finditer(r"ztbfjyz\('([^']+)'\)", t)]

def sheets_from_bytes(name, data, tmp):
    p = os.path.join(tmp, name)
    open(p, "wb").write(data)
    outs = []
    low = name.lower()
    try:
        if low.endswith(".rar"):
            with rarfile.RarFile(p) as rf:
                rf.extractall(tmp)
                for f in rf.namelist():
                    if f.lower().endswith((".xlsx", ".xls")): outs.append(os.path.join(tmp, f))
        elif low.endswith(".zip"):
            with zipfile.ZipFile(p) as z:
                z.extractall(tmp)
                for f in z.namelist():
                    if f.lower().endswith((".xlsx", ".xls")): outs.append(os.path.join(tmp, f))
        elif low.endswith((".xlsx", ".xls")):
            outs.append(p)
    except Exception as e:
        print("  unpack err", name, e)
    return outs

def parse_file(path, src, entries):
    try:
        xl = pd.ExcelFile(path)
    except Exception:
        return 0
    n = 0
    for sh in xl.sheet_names:
        try:
            df = xl.parse(sh, header=None, dtype=str)
        except Exception:
            continue
        hdr_i = None; hdr = None
        for i in range(min(8, len(df))):
            row = [str(v) for v in df.iloc[i].tolist()]
            joined = "".join(row)
            if "申报价格" in joined and ("产品名称" in joined or "通用名" in joined):
                hdr_i, hdr = i, row; break
        if hdr is None: continue
        def col(*keys):
            for k in keys:
                for j, c in enumerate(hdr):
                    if k in c: return j
            return None
        pj = col("申报价格"); nj = col("产品名称", "通用名", "药品名称")
        sj = col("规格"); mj = col("生产企业"); cj = col("药品代码", "医保编码")
        stj = col("状态"); bj = col("批次名称")
        if nj is None or pj is None: continue
        body = df.iloc[hdr_i + 1:]
        for _, r in body.iterrows():
            def g(j):
                if j is None: return ""
                v = r.iloc[j]
                return "" if pd.isna(v) else str(v).strip()
            name = re.sub(r"\s+", "", g(nj))
            price = g(pj).replace(",", "")
            try: price = float(price)
            except Exception: continue
            if not name or not (0 < price < 200000): continue
            status = g(stj)
            typ = "挂网价" if ("挂网" in status or "公示" in status or not status) else "申报价"
            entries.append({"name": name, "spec": g(sj)[:80], "type": typ,
                            "price": round(price, 2), "mfr": g(mj)[:60],
                            "code": g(cj)[:40], "src": (g(bj) or src)[:60]})
            n += 1
    return n

def main():
    entries, stat = [], []
    for rel in ARTICLES:
        atts = art_attachments(rel)
        print(rel, "atts", len(atts), flush=True)
        for path in atts:
            fn = urllib.parse.unquote(path.split("/")[-1])
            cache = os.path.join(DL, fn.replace("/", "_"))
            tmp = tempfile.mkdtemp()
            try:
                if os.path.exists(cache) and os.path.getsize(cache) > 1000:
                    data = open(cache, "rb").read()
                else:
                    url = urllib.parse.quote(BASE + path, safe=":/?&=#%+")
                    r = fetch(url)
                    if r.status_code != 200 or len(r.content) < 1000:
                        print("  dl fail", fn, r.status_code); continue
                    data = r.content
                    open(cache, "wb").write(data)
                files = sheets_from_bytes(fn, data, tmp)
                tot = 0
                for f in files:
                    tot += parse_file(f, fn, entries)
                if tot: stat.append((fn[:44], tot))
            except Exception as e:
                print("  ERR", fn, e)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
    best = {}
    for e in entries:
        k = (e["name"], e["spec"], e["type"])
        if k not in best or e["price"] < best[k]["price"]:
            best[k] = e
    final = list(best.values())
    meta = {"key": "heilongjiang", "province": "黑龙江",
            "source": "黑龙江省公共资源交易网《黑龙江省药品常态挂网结果公示》（月度 rar/xlsx 附件）",
            "url": "https://ggzyjyw.hlj.gov.cn/jyfwdt/003002/003002005/003002005004/",
            "policy": "企业申报价格 + 状态（拟挂网/挂网），逐月公示"}
    json.dump({"meta": meta, "entries": final}, open(OUT, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    for s in stat: print("  ", s)
    print("raw", len(entries), "dedup", len(final))

if __name__ == "__main__":
    main()
