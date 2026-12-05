#!/usr/bin/env python3
"""Bind the read-only native OpenMRS catalogue validator and role load order."""

from __future__ import annotations

import csv
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "platform/openmrs-module-sekmet-authority"
CUSTOM = {
    "SEKMET: Place Medication Orders",
    "SEKMET: Place Laboratory Orders",
    "SEKMET: Place Procedure Orders",
    "SEKMET: Place Radiology Orders",
    "SEKMET: Place Medical Supply Orders",
    "SEKMET: Place Referral Orders",
}
ORDINARY = {
    "Organizational: Doctor",
    "Organizational: Nurse",
    "Organizational: Registration Clerk",
    "Organizational: Pharmacist",
}
PROTECTED = {"Privilege Level: High", "Privilege Level: Full", "System Developer"}


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def require(condition: bool, message: str, failures: list[str]) -> None:
    if not condition:
        failures.append(message)


def assembled_source_privileges(failures: list[str]) -> set[str]:
    component_lock = json.loads(text(ROOT / "deploy/application-component-lock.json"))
    omods = component_lock.get("assemblies", {}).get("openmrsOmods")
    if not isinstance(omods, list) or not all(isinstance(item, str) for item in omods):
        failures.append("component lock omits the assembled OpenMRS OMOD list")
        return set()

    privileges: set[str] = set()
    for module_id in omods:
        config = (
            ROOT
            / "platform"
            / f"openmrs-module-{module_id}"
            / "omod/src/main/resources/config.xml"
        )
        if not config.is_file():
            continue
        try:
            module = ET.parse(config).getroot()
        except ET.ParseError as exc:
            failures.append(f"cannot parse assembled OMOD config {config.relative_to(ROOT)}: {exc}")
            continue
        privileges.update(
            name.text.strip()
            for name in module.findall("./privilege/name")
            if name.text and name.text.strip()
        )
    return privileges


def main() -> int:
    failures: list[str] = []
    config = text(MODULE / "omod/src/main/resources/config.xml")
    pom = text(MODULE / "pom.xml")
    activator = text(MODULE / "api/src/main/java/org/openmrs/module/sekmetauthority/SekmetAuthorityActivator.java")
    validator = text(MODULE / "api/src/main/java/org/openmrs/module/sekmetauthority/RoleCatalogueValidator.java")
    constants = text(MODULE / "api/src/main/java/org/openmrs/module/sekmetauthority/SekmetAuthorityConstants.java")
    tests = text(MODULE / "api/src/test/java/org/openmrs/module/sekmetauthority/RoleCatalogueValidatorTest.java")
    readme = text(MODULE / "README.md")

    require("<advice>" not in config and "<privilege>" not in config,
            "validator OMOD still changes OpenMRS behavior", failures)
    require("org.openmrs.module.initializer" in config and 'version="${initializerVersion}"' in config,
            "Initializer dependency is not package- and version-bound", failures)
    require("org.openmrs.module.emrapi" in config and 'version="${emrApiVersion}"' in config,
            "EMR API dependency is not package- and version-bound", failures)
    require("<initializerVersion>2.12.0</initializerVersion>" in pom,
            "Initializer compatibility version drift", failures)
    require("<emrApiVersion>3.4.0</emrApiVersion>" in pom,
            "EMR API compatibility version drift", failures)
    require("SEKMET_AUTHORITY_CATALOGUE=PASS" in activator and "behavior=read-only" in activator,
            "startup lacks digest-bound read-only evidence", failures)
    for forbidden in ("saveRole(", "addPrivilege(", "OrderService", "MethodBeforeAdvice"):
        require(forbidden not in activator + validator, f"validator retains mutation/enforcement behavior: {forbidden}", failures)
    for privilege in CUSTOM:
        require(privilege in constants, f"absence assertion omits {privilege}", failures)
        require(privilege not in config, f"OMOD declares invented privilege {privilege}", failures)
    for fragment in ("assertExact", "effectiveRoles", "effectivePrivileges", "Add Orders",
                     "Nurse must not receive", "prohibited invented privilege exists"):
        require(fragment in validator, f"validator omits invariant: {fragment}", failures)
        require(fragment in tests or fragment in validator, f"component test seam omits invariant: {fragment}", failures)

    role_path = ROOT / "ozone/ozone/distro/configs/openmrs/initializer_config/roles/roles.csv"
    with role_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        role_rows = list(reader)
        require(reader.fieldnames is not None and reader.fieldnames[-1] == "_order:2000",
                "SEKMET native role catalogue is not late ordered", failures)
        require(all(None not in row and all(value is not None for value in row.values()) for row in role_rows),
                "SEKMET native role catalogue must remain rectangular", failures)
        rows = {row["Role name"]: row for row in role_rows}
    require(ORDINARY <= set(rows), "native role catalogue omits supplied ordinary roles", failures)
    native = json.loads(text(ROOT / "contracts/sekmet-iam/inventory/openmrs-native.lock.json"))
    native_privileges = {item["nativeId"] for item in native["primitives"]}
    native_privileges.update(assembled_source_privileges(failures))
    native_roles = {item["nativeId"]: item for item in native["containers"]}
    for name in ORDINARY:
        parents = set(filter(None, (item.strip() for item in rows[name]["Inherited roles"].split(";"))))
        privileges = set(filter(None, (item.strip() for item in rows[name]["Privileges"].split(";"))))
        require(not parents & PROTECTED, f"ordinary role inherits protected authority: {name}", failures)
        require(privileges <= native_privileges, f"ordinary role contains non-native privilege: {name}", failures)
        require(not privileges & CUSTOM, f"ordinary role contains invented privilege: {name}", failures)
        require(name in native_roles, f"candidate native catalogue omits role: {name}", failures)
        require(not set(native_roles.get(name, {}).get("effectiveContainers", [])) & PROTECTED,
                f"candidate effective closure is broad: {name}", failures)
    require("Add Orders" in rows["Organizational: Doctor"]["Privileges"].split(";"),
            "Doctor lacks native Add Orders", failures)
    require("Add Orders" not in rows["Organizational: Nurse"]["Privileges"].split(";"),
            "Nurse gained undifferentiated native order authority", failures)

    platform_pom = text(ROOT / "platform/pom.xml")
    distro_pom = text(ROOT / "ozone/ozone/distro/pom.xml")
    require("openmrs-module-sekmet-authority" in platform_pom, "platform reactor omits validator OMOD", failures)
    require("sekmet-authority-omod" in distro_pom, "Ozone distro omits validator OMOD", failures)
    for heading in ("## Supported contract", "## Runtime behavior", "## Build install upgrade and rollback",
                    "## Verification and diagnostics", "## Security and ownership"):
        require(heading in readme, f"module documentation omits {heading}", failures)

    if failures:
        for failure in failures:
            print(f"SEKMET_ORDER_AUTHORITY=FAIL {failure}", file=sys.stderr)
        return 1
    print("SEKMET_ORDER_AUTHORITY=PASS behavior=read-only roles=4 invented-privileges=absent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
