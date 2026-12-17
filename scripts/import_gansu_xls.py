#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""甘肃：解析省公共资源交易中心《药品新增阳光挂网形式复核结果公示表》xls。
来源页：https://ylbz.gansu.gov.cn/ylbzj/c107125/ypzbcg_list.shtml（公告通知，站点有瑞数 WAF）
附件直链：https://eos.xb-cloud.com:11443/obs-qsyzw-ggjyzx-02/one-net-prod/<日期>/xls/<uuid>.xls
附件缓存：<repo>/../gs/dl
"""
import os, re, json, glob
import xlrd

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DL = os.environ.get("GS_DL", os.path.join(os.path.dirname(REPO), "gs", "dl"))
OUT = os.path.join(REPO, "data", "drug_caps", "gansu.json")

def norm(v):
    if v is None: return ""
    s = str(v).strip()
    if s.endswith(".0") and s[:-2].isdigit(): s = s[:-2]
    return re.sub(r"\s+", "", s)

def num(v):
    if v in (None, ""): return None
    try: return float(str(v).replace(",", "").strip())
    except Exception:
        m = re.match(r"^(\d+(?:\.\d+)?)", str(v).replace(",", ""))
        return float(m.group(1)) if m else None

def main():
    files = sorted(glob.glob(os.path.join(DL, "*.xls")))
    entries, stat = [], []
    for f in files:
        try:
            wb = xlrd.open_workbook(f)
        except Exception:
            continue
        sh = wb.sheet_by_index(0)
        if sh.nrows < 2: continue
        hdr = [norm(sh.cell_value(0, j)) for j in range(sh.ncols)]
        def col(*keys):
            for k in keys:
                for j, c in enumerate(hdr):
                    if k in c: return j
            return None
        nj = col("通用名", "药品名称"); sj = col("规格"); mj = col("生产企业")
        cj = col("招采药品代码", "药品编码"); pj = col("申报最小包装价格", "价格")
        rj = col("拟挂网结果"); bj = col("批次")
        if nj is None or pj is None: continue
        n = 0
        for i in range(1, sh.nrows):
            name = norm(sh.cell_value(i, nj))
            price = num(sh.cell_value(i, pj))
            if not name or price is None or not (0 < price < 200000): continue
            res = norm(sh.cell_value(i, rj)) if rj is not None else ""
            typ = "挂网价" if ("符合" in res) else "申报价"
            spec = norm(sh.cell_value(i, sj))[:80] if sj is not None else ""
            mfr = norm(sh.cell_value(i, mj))[:60] if mj is not None else ""
            code = norm(sh.cell_value(i, cj))[:40] if cj is not None else ""
            batch = norm(sh.cell_value(i, bj))[:40] if bj is not None else ""
            entries.append({"name": name, "spec": spec, "type": typ, "price": round(price, 2),
                            "mfr": mfr, "code": code, "src": batch or os.path.basename(f)})
            n += 1
        stat.append((os.path.basename(f), sh.nrows, n))
    best = {}
    for e in entries:
        k = (e["name"], e["spec"], e["type"])
        if k not in best or e["price"] < best[k]["price"]:
            best[k] = e
    final = list(best.values())
    meta = {
        "key": "gansu", "province": "甘肃",
        "source": "甘肃省公共资源交易中心《药品新增阳光挂网形式复核结果公示表》（ylbz.gansu.gov.cn 公告通知）",
        "url": "https://ylbz.gansu.gov.cn/ylbzj/c107125/ypzbcg_list.shtml",
        "policy": "企业申报最小包装价格；“符合”挂网规则记挂网价，未通过形式的记申报价",
        "files": len(files),
    }
    json.dump({"meta": meta, "entries": final}, open(OUT, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    for s in stat: print("  ", s)
    print("raw", len(entries), "dedup", len(final))
    from collections import Counter
    print(Counter(e["type"] for e in final))

if __name__ == "__main__":
    main()
