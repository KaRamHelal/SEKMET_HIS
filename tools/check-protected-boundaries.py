#!/usr/bin/env python3
"""Validate the protected EIP and persistent-data boundary contract."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("contracts/ozone-protected-boundaries.yaml")
REQUIRED_STORES = {
    "openmrs-mysql",
    "eip-management-and-home",
    "odoo-postgresql",
    "senaite-zodb",
    "identity-and-analytics-postgresql",
    "stream-and-cache-state",
    "default-off-families",
}


def main() -> int:
    value = json.loads((ROOT / CONTRACT).read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("schema_version") != 1:
        raise SystemExit("protected-boundary contract schema_version must be 1")
    classes = value.get("protected_classes")
    if not isinstance(classes, dict) or not classes:
        raise SystemExit("protected-boundary contract has no protected classes")
    for name, entry in classes.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("patterns"), list) or not entry["patterns"]:
            raise SystemExit(f"protected class {name} has no path patterns")
    stores = value.get("assembled_stores")
    if not isinstance(stores, dict) or set(stores) != REQUIRED_STORES:
        raise SystemExit("protected-boundary assembled-store inventory is incomplete")
    required = value.get("required_analysis")
    if not isinstance(required, list) or len(required) < 8:
        raise SystemExit("protected-boundary analysis requirements are incomplete")
    print(
        "PROTECTED_BOUNDARIES=PASS "
        f"contract={CONTRACT} classes={len(classes)} "
        f"stores={len(stores)} authorizations={len(value.get('authorizations', {}))}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
