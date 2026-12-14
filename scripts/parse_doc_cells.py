"""Word COM 导出的 .doc 文本（单元格以 \\r\\x07 结尾）→ 医疗服务价格 JSON

用法：python scripts/parse_doc_cells.py <省名> <key> <txt路径> <来源URL> [--cat 类别]
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "medical_services"
UNITS = {"次", "日", "小时", "项", "部位", "每个", "每侧", "每牙", "每人", "每疗程", "每支", "每例",
         "每张", "每片", "每孔", "每区", "每野", "每10分钟", "每分钟", "每日", "每24小时", "每夜",
         "每瓶", "每袋", "每只", "每套", "每件", "人次", "天", "每根", "每管", "每点", "每次",
         "每毫升", "每床位日", "每床日", "每病区", "每例次", "每侧次", "每功能单位", "每基因", "每靶点"}
NUM = re.compile(r"^\d+(?:\.\d{1,2})?$")
CODE = re.compile(r"^[0-9A-Z]{6,15}$")


def main():
    province, key, path, url = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    cat = sys.argv[sys.argv.index("--cat") + 1] if "--cat" in sys.argv else "医疗服务价格项目"
    raw = Path(path).read_text(encoding="utf-8")
    cells = [c.replace("\r", "").replace("\n", "").strip() for c in raw.split("\x07")]
    items = {}
    i = 0
    n = len(cells)
    while i < n - 2:
        c = cells[i]
        if CODE.match(c) and re.fullmatch(r"\d{1,4}", cells[i - 1] or "-") is not None:
            name = cells[i + 1] if i + 1 < n else ""
            if 2 <= len(name) <= 40 and not name.isdigit():
                # 往后 10 个单元格内找单位与价格
                unit, price, note = "", None, ""
                for j in range(i + 2, min(i + 9, n)):
                    v = cells[j]
                    if not unit and v in UNITS:
                        unit = v
                        continue
                    if unit and NUM.match(v) and float(v) > 0:
                        price = float(v)
                        note = cells[j + 1] if j + 1 < n else ""
                        break
                    if v in UNITS:
                        continue
                if price is not None:
                    items[c] = {"code": c, "name": name, "unit": unit, "price": price,
                                "note": note[:80], "category": cat}
        i += 1
    payload = {"meta": {"province": province, "source": f"{province}医疗保障局 医疗服务价格项目表（Word 表格）",
                        "url": url, "scope": "医疗服务价格：诊疗/检查/手术/护理等项目收费，不是药品价格",
                        "count": len(items), "priced": sum(1 for x in items.values() if x["price"]),
                        "files": [{"file": Path(path).name, "url": url, "rows": len(items), "priced": len(items)}]},
               "items": list(items.values())}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{key}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"== {province}: {len(items)} 项 -> {key}.json")
    for x in list(items.values())[:5]:
        print("   ", x["code"], x["name"], x["unit"], x["price"])


if __name__ == "__main__":
    main()
