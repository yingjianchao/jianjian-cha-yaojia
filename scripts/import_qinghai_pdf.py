"""青海：省药械集中采购网《药品价格调整汇总表》PDF -> data/drug_caps/qinghai.json
价格口径：变更后挂网价（挂网价）；另含一期省际联盟集采中选价。
用法：python scripts/import_qinghai_pdf.py
"""
import glob
import json
import os
import re
import sys

import requests

requests.packages.urllib3.disable_warnings()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "_cache", "qinghai")
os.makedirs(CACHE, exist_ok=True)

URLS = [
    "http://ybj.qinghai.gov.cn/20250710/1fe77399d7d643acbdc59bbb4ffd44dc/202507101fe77399d7d643acbdc59bbb4ffd44dc_50ab1352b25f76495f85e9c487fd81c66d.pdf",
    "https://ybj.qinghai.gov.cn/20250717/bee30c28c93f481aa1e26f8e8314614b/20250717bee30c28c93f481aa1e26f8e8314614b_538dc043122a5743ba82edffedfc550892.pdf",
    "http://ybj.qinghai.gov.cn/20250703/cf93db97fa1f4f108ce17384353e0cc7/20250703cf93db97fa1f4f108ce17384353e0cc7_27e554ed0e4bfd4463b39493e02f08b8d4.pdf",
    "http://ybj.qinghai.gov.cn/20250409/d186e04e0ec24092be6681822861ea25/20250409d186e04e0ec24092be6681822861ea25_1015d441fb680a457bb6ae5ea66d1e4adb.pdf",
]


def norm(s):
    return re.sub(r"\s+", "", str(s or ""))


def find_col(hdr, keys):
    for i, h in enumerate(hdr):
        hh = norm(h)
        for k in keys:
            if k in hh:
                return i
    return None


def main():
    import pdfplumber

    S = requests.Session(); S.trust_env = False; S.verify = False
    S.headers.update({"User-Agent": "Mozilla/5.0 Chrome/126"})
    files = []
    for i, u in enumerate(URLS):
        p = os.path.join(CACHE, f"q{i}.pdf")
        if not os.path.exists(p) or os.path.getsize(p) < 5000:
            r = S.get(u, timeout=180)
            if r.status_code == 200 and r.content[:4] == b"%PDF":
                open(p, "wb").write(r.content)
        if os.path.exists(p):
            files.append(p)

    rows = []
    for p in files:
        try:
            with pdfplumber.open(p) as pdf:
                for page in pdf.pages:
                    for tb in page.extract_tables() or []:
                        if not tb or len(tb) < 2:
                            continue
                        hdr = tb[0]
                        if not any("名称" in norm(h) or "通用名" in norm(h) for h in hdr):
                            continue
                        ci_name = find_col(hdr, ["产品名称", "药品通用名", "通用名"])
                        ci_spec = find_col(hdr, ["实际规格", "规格包装", "规格"])
                        ci_pack = find_col(hdr, ["包装单位", "计价单位", "包装"])
                        ci_mfr = find_col(hdr, ["生产企业"])
                        ci_p1 = find_col(hdr, ["变更后挂网价", "挂网价"])
                        ci_p2 = find_col(hdr, ["中选价"])
                        price_i = ci_p1 if ci_p1 is not None else ci_p2
                        if ci_name is None or price_i is None:
                            continue
                        typ = "挂网价" if ci_p1 is not None else "集采中选价"
                        for r in tb[1:]:
                            if not r or len(r) <= price_i:
                                continue
                            name = norm(r[ci_name])
                            if not name or name in ("序号", "产品名称", "药品通用名"):
                                continue
                            spec = norm(r[ci_spec]) if ci_spec is not None and ci_spec < len(r) else ""
                            pack = norm(r[ci_pack]) if ci_pack is not None and ci_pack < len(r) else ""
                            mfr = norm(r[ci_mfr]) if ci_mfr is not None and ci_mfr < len(r) else ""
                            try:
                                price = float(norm(r[price_i]).replace("元", "").replace(",", ""))
                            except Exception:
                                continue
                            if price <= 0 or price > 100000:
                                continue
                            fullspec = spec + (("|" + pack) if pack and pack not in spec else "")
                            rows.append({"name": name, "spec": fullspec.strip("|"), "type": typ,
                                         "price": round(price, 4), "mfr": mfr,
                                         "src": "青海省药械集中采购网 药品价格调整汇总表"})
        except Exception as e:
            print("ERR", p, type(e).__name__, e, file=sys.stderr)

    best = {}
    for r in rows:
        k = (r["name"], r["spec"], r["type"])
        if k not in best or r["price"] < best[k]["price"]:
            best[k] = r
    entries = list(best.values())
    payload = {"meta": {"key": "qinghai", "province": "青海",
                        "source": "青海省药械集中采购网（ybj.qinghai.gov.cn/yaoxiejzcgnet）《药品价格调整汇总表》",
                        "url": "http://ybj.qinghai.gov.cn/yaoxiejzcgnet/index.htm",
                        "policy": "变更后挂网价 / 省际联盟集采中选价，逐期公示"},
               "entries": entries}
    out = os.path.join(ROOT, "data", "drug_caps", "qinghai.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8").write(json.dumps(payload, ensure_ascii=False, indent=0))
    print(f"qinghai {len(entries)} 条 -> {out}")


if __name__ == "__main__":
    main()
