#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成全量项目索引 data/medical_index.json —— 供页面搜索用。

为什么要有这个东西：medical_compare.json 里的 code_baskets / name_baskets 只是「跨省可比」的篮子
（同码 ≥3 省、同名 ≥4 省），搜「维生素」「过敏原」时只能命中篮子里那几十条，看着像数据丢了。
本索引把 31 省全部有价项目按项目名归并（不限省数，1 省也收），搜索走这里，才能看到“某项目在 N 省各收多少”。

输出（精简数组，省体积）：
  {"meta":{...},"items":[["项目名","国码或空",{"zhejiang":12.5,...},{"zhejiang":"次",...},省数],...]}
"""
import json
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "medical_services"
OUT = ROOT / "data" / "medical_index.json"


def norm_name(n):
    s = str(n or "")
    s = s.replace("（", "(").replace("）", ")").replace("　", "").replace(" ", "")
    s = re.sub(r"\([^)]*\)", "", s)
    s = re.sub(r"[\*＊#＃\-—]", "", s)
    s = re.sub(r"(加收|减收|加收项|减收项)$", "", s)
    return s.strip()


def is_addon(name, code):
    n = str(name or "")
    c = str(code or "").upper()
    return ("加收" in n) or ("减收" in n) or c.endswith("JSX01") or "JSX" in c


def clean_name(n):
    """展示名：去换行、压缩空格、去掉汉字之间的多余空格"""
    s = re.sub(r"\s+", " ", str(n or "")).strip()
    s = re.sub(r"(?<=[\u4e00-\u9fa5])\s+(?=[\u4e00-\u9fa5])", "", s)
    s = re.sub(r"(?<=[\u4e00-\u9fa5])\s+(?=\d)|(?<=\d)\s+(?=[\u4e00-\u9fa5])", "", s)
    s = re.sub(r"(?<=[A-Za-z])\s+(?=[\u4e00-\u9fa5])|(?<=[\u4e00-\u9fa5])\s+(?=[A-Za-z])", "", s)
    return s[:40]


def main():
    buckets = {}   # norm -> {"name":,"code":,"p":{},"u":{},"c15":set()}
    prov_cn = {}
    lab = {}       # 省 -> 检验类（含 25 章旧码）记录数
    tot = 0
    for f in sorted(SRC.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        key = f.stem
        meta = d.get("meta") or {}
        prov_cn[key] = meta.get("province") or key
        for it in d.get("items") or []:
            price = it.get("price")
            if price is None or price <= 0:
                continue
            cann = clean_name(it.get("name"))
            if len(cann) < 3:
                continue
            code = str(it.get("code") or "")
            if is_addon(cann, code):
                continue
            if it.get("category") == "检验类" or code.startswith("25"):
                lab[key] = lab.get(key, 0) + 1
            nm = norm_name(cann)
            if len(nm) < 3:
                continue
            tot += 1
            b = buckets.setdefault(nm, {"name": cann, "code": "", "p": {}, "u": {}, "c15": set()})
            if len(cann) > len(b["name"]):
                b["name"] = cann
            if len(code) == 15:
                b["c15"].add(code)
                if not b["code"]:
                    b["code"] = code
            old = b["p"].get(key)
            if old is None or price < old:
                b["p"][key] = round(float(price), 2)
                b["u"][key] = str(it.get("unit") or "")[:8]

    items = []
    for nm, b in buckets.items():
        p = {k: v for k, v in b["p"].items() if v}
        if not p:
            continue
        code = sorted(b["c15"])[0] if b["c15"] else ""
        items.append([b["name"], code, p, {k: b["u"].get(k, "") for k in p}, len(p)])
    # 省数多的排前面；同省数按名称
    items.sort(key=lambda x: (-x[4], x[0]))

    allp = [v for _, _, p, _, _ in items for v in p.values()]
    payload = {
        "meta": {
            "title": "全国医疗服务项目全量索引",
            "records_with_price": tot,
            "names": len(items),
            "provinces": len(prov_cn),
            "median_price": round(statistics.median(allp), 2) if allp else None,
            "lab_coverage": {"provinces": len(lab), "counts": lab},
            "note": "按项目名归并，不限省数；用于页面搜索，不等同于可比篮子",
        },
        "prov": prov_cn,
        "items": items,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    multi = sum(1 for x in items if x[4] >= 3)
    print(f"有价记录 {tot}｜归并后 {len(items)} 个项目名｜其中 ≥3 省 {multi} 个｜{OUT} {OUT.stat().st_size/1e6:.2f} MB")


if __name__ == "__main__":
    main()
