"""生成 data/drug_caps.json —— 省级药品限价/挂网价/支付标准汇总

来源：
1) data/prices.json 里 price_type 为 集采中选价/中选价/政府指导价 的记录（已核过的省平台数据）
2) data/drug_caps/*.json（本轮新采的挂网价 / 医保支付标准）
3) data/province_sources.md 的逐省公开入口清单
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

KEY_BY_NAME = {
    "浙江": "zhejiang", "江苏": "jiangsu", "上海": "shanghai", "北京": "beijing", "天津": "tianjin",
    "重庆": "chongqing", "河北": "hebei", "山西": "shanxi", "内蒙古": "neimenggu", "辽宁": "liaoning",
    "吉林": "jilin", "黑龙江": "heilongjiang", "安徽": "anhui", "福建": "fujian", "江西": "jiangxi",
    "山东": "shandong", "河南": "henan", "湖北": "hubei", "湖南": "hunan", "广东": "guangdong",
    "广西": "guangxi", "海南": "hainan", "四川": "sichuan", "贵州": "guizhou", "云南": "yunnan",
    "西藏": "xizang", "陕西": "shaanxi", "甘肃": "gansu", "青海": "qinghai", "宁夏": "ningxia",
    "新疆": "xinjiang",
}
TYPE_MAP = {"集采中选价": "集采中选价", "中选价": "集采中选价", "政府指导价": "政府定价",
            "挂网价": "挂网价", "承诺价": "挂网价", "医保支付标准": "医保支付标准", "支付标准": "医保支付标准"}


def load_price_records():
    out = []
    p = DATA / "prices.json"
    if not p.exists():
        return out
    for r in json.loads(p.read_text(encoding="utf-8")):
        t = TYPE_MAP.get(r.get("price_type"))
        if not t:
            continue
        name = r.get("generic_name") or r.get("name")
        prov = r.get("province") or ""
        key = KEY_BY_NAME.get(prov)
        if not key or not name:
            continue
        try:
            price = float(r.get("price"))
        except (TypeError, ValueError):
            continue
        if price <= 0:
            continue
        out.append({"name": name, "spec": r.get("spec") or "", "prov": key, "type": t,
                    "price": price, "src": (r.get("source") or "")[:40]})
    return out


def load_caps():
    out = []
    d = DATA / "drug_caps"
    if not d.exists():
        return out
    for f in sorted(d.glob("*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        key = (o.get("meta") or {}).get("key") or f.stem
        for e in o.get("entries") or []:
            if not e.get("name") or not e.get("price"):
                continue
            out.append({"name": re.sub(r"\s+", "", e["name"]), "spec": e.get("spec") or "",
                        "prov": key, "type": TYPE_MAP.get(e.get("type"), e.get("type")),
                        "price": float(e["price"]), "src": (e.get("src") or "")[:40]})
    return out


def load_sources():
    p = DATA / "province_sources.md"
    rows = []
    if not p.exists():
        return rows
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or line.startswith("|---") or "省份" in line:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4:
            continue
        prov, form, entry, _status = cells[0], cells[1], cells[2], cells[3]
        host = re.search(r"([a-z0-9\-]+\.(?:gov\.cn|com\.cn|cn|com))", entry)
        url = ""
        if host:
            url = "http://" + host.group(1)
        rows.append({"province": prov, "policy": form, "title": entry,
                     "url": url, "note": _status})
    return rows


def main():
    entries = load_price_records() + load_caps()
    # 去重（同药同规格同省同口径保留最低价，代表最严限价）
    best = {}
    for e in entries:
        k = (e["name"], e["spec"], e["prov"], e["type"])
        if k not in best or e["price"] < best[k]["price"]:
            best[k] = e
    entries = list(best.values())
    entries.sort(key=lambda e: (e["prov"], e["type"], -e["price"]))

    by_prov = {}
    for e in entries:
        by_prov.setdefault(e["prov"], set()).add(e["type"])

    cnt_by_prov = {}
    for e in entries:
        cnt_by_prov[e["prov"]] = cnt_by_prov.get(e["prov"], 0) + 1

    sources = load_sources()
    for s in sources:
        key = KEY_BY_NAME.get(s["province"])
        got = sorted(by_prov.get(key, [])) if key else []
        n = cnt_by_prov.get(key, 0)
        s["count"] = n
        s["data"] = "｜".join(got) if got else "无机器可读表格（见左列形态）"
        if n:
            s["note"] = f"✅ 已入库 {n:,} 条"
        elif str(s["note"]).startswith("✅"):
            s["note"] = "🟡 官网可读，但本轮没取到带价格的机器可读表"

    payload = {"meta": {"title": "省级药品限价/挂网价/医保支付标准",
                        "count": len(entries),
                        "policy": "2015 年起取消药品政府定价，省级公开的是挂网价（医院采购不得高于此价）、集采中选价、医保支付标准；仅麻醉药品和一类精神药品仍政府定价",
                        "provinces_with_data": len(by_prov)},
               "provinces": sources,
               "entries": entries}
    out = DATA / "drug_caps.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(entries)} 条，{len(by_prov)} 个省有数据，{out.stat().st_size/1024:.0f} KB")
    for k, v in sorted(by_prov.items()):
        print("  ", k, sorted(v))


if __name__ == "__main__":
    main()
