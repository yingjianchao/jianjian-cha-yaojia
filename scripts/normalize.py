# -*- coding: utf-8 -*-
"""Normalize generic names, specs and pack sizes, then compute unit prices.
This is a template: extend the mapping tables as more sources are added.
"""
import json
from pathlib import Path

SRC = Path("data/prices.json")
rows = json.loads(SRC.read_text(encoding="utf-8"))
for row in rows:
    name = row.get("name", "")
    if "阿托伐他汀" in name:
        row["generic_name"] = "阿托伐他汀钙片"
    elif "阿莫西林" in name:
        row["generic_name"] = "阿莫西林"
    unit = row.get("unit", "")
    if "盒装" in unit and isinstance(row.get("price"), (int, float)):
        try:
            packs = int("".join(c for c in unit if c.isdigit()) or 1)
            row["unit_price"] = round(row["price"] / packs, 4)
        except ValueError:
            pass
SRC.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"normalized {len(rows)} records")
