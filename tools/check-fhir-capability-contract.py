#!/usr/bin/env python3
"""Static guard for the published FHIR R4 capability surface.

The runtime consumer (tools/fhir-validator/fhir-validate.sh) compares the live
CapabilityStatement with this contract. This guard only checks what can be
known without a server: the contract is in the canonical normalized shape the
consumer produces, and its supported scope is a real, readable subset of it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "contracts/fhir-clinical-exchange-capability.json"
INTERACTIONS = {"read", "vread", "update", "patch", "delete", "history-instance",
                "history-type", "create", "search-type"}
RESOURCE_KEYS = {"type", "interactions", "searchParams", "searchIncludes",
                 "searchRevIncludes", "operations"}


def failures() -> list[str]:
    found: list[str] = []
    try:
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"contract unreadable: {exc}"]
    if contract.get("schemaVersion") != 1:
        found.append("schemaVersion must be 1")
    for key in ("profile", "normalizer"):
        path = contract.get(key)
        if not isinstance(path, str) or not (ROOT / path).is_file():
            found.append(f"{key} does not name an existing file: {path!r}")
    profile = contract.get("profile")
    if isinstance(profile, str) and (ROOT / profile).is_file():
        if "contracts/fhir-clinical-exchange-capability.json" not in (ROOT / profile).read_text(encoding="utf-8"):
            found.append("profile does not cite the machine-readable contract")
    surface = contract.get("surface", {})
    if surface.get("fhirVersion") != "4.0.1":
        found.append("surface.fhirVersion must be 4.0.1")
    resources = surface.get("resources", [])
    types = [r.get("type") for r in resources]
    if not types or types != sorted(types) or len(types) != len(set(types)):
        found.append("surface.resources must be non-empty, sorted by type and unique")
    by_type = {}
    for resource in resources:
        name = resource.get("type")
        by_type[name] = resource
        if set(resource) != RESOURCE_KEYS:
            found.append(f"{name}: keys must be exactly {sorted(RESOURCE_KEYS)}")
            continue
        for key in ("interactions", "searchIncludes", "searchRevIncludes", "operations"):
            values = resource[key]
            if values != sorted(values) or len(values) != len(set(values)):
                found.append(f"{name}.{key} must be sorted and unique")
        unknown = set(resource["interactions"]) - INTERACTIONS
        if unknown:
            found.append(f"{name}: unknown interactions {sorted(unknown)}")
        names = [p.get("name") for p in resource["searchParams"]]
        if names != sorted(names) or len(names) != len(set(names)):
            found.append(f"{name}.searchParams must be sorted by name and unique")
    scope = contract.get("supportedScope", {})
    required = set(scope.get("interactions", []))
    for name in scope.get("resources", []):
        if name not in by_type:
            found.append(f"supported resource {name} is absent from the surface")
        elif not required <= set(by_type[name]["interactions"]):
            found.append(f"supported resource {name} lacks {sorted(required - set(by_type[name]['interactions']))}")
    return found


def main() -> int:
    found = failures()
    for failure in found:
        print(f"FHIR_CAPABILITY_CONTRACT=FAIL {failure}", file=sys.stderr)
    if found:
        return 1
    print("FHIR_CAPABILITY_CONTRACT=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
