# -*- coding: utf-8 -*-
"""Validate data/prices.json against the project schema."""
import json
import sys
from pathlib import Path

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/prices.json")
data = json.loads(path.read_text(encoding="utf-8"))
required = ["name", "generic_name", "province", "channel", "price_type", "price", "unit", "source", "source_url", "captured_at"]
errors = []
for i, row in enumerate(data):
    for field in required:
        if row.get(field) in (None, ""):
            errors.append(f"row {i}: missing {field}")
    if not isinstance(row.get("price"), (int, float)) or row["price"] <= 0:
        errors.append(f"row {i}: invalid price")
if errors:
    print("VALIDATION FAILED")
    print("\n".join(errors[:50]))
    sys.exit(1)
print(f"VALIDATION OK: {len(data)} records")
