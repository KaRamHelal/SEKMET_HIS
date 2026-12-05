#!/usr/bin/env python3
"""Render the durable, source-derived SEKMET managed-access ledger."""

from __future__ import annotations

import argparse
import ast
import csv
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/architecture/sekmet-managed-access-profiles.md"


def profile_roles(profile: str, orthanc: bool = False) -> list[str]:
    result = subprocess.run(
        [
            "bash",
            "-eu",
            "-c",
            'source "$1"; sekmet_profile_roles "$2" "$3"',
            "bash",
            str(ROOT / "tools/sekmet-access-profiles.sh"),
            profile,
            "true" if orthanc else "false",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return sorted(set(filter(None, result.stdout.splitlines())), key=str.casefold)


def openmrs_roles() -> dict[str, dict[str, str]]:
    path = ROOT / "ozone/ozone/distro/configs/openmrs/initializer_config/roles/roles.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        return {row["Role name"]: row for row in csv.DictReader(handle)}


def senaite_permissions() -> tuple[list[str], list[str]]:
    global_permissions: set[str] = set()
    workflow_permissions: set[str] = set()
    for path in (ROOT / "lab").rglob("rolemap.xml"):
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        for permission in root.findall(".//permission"):
            roles = {item.get("name") for item in permission.findall("./role")}
            if "LabManager" in roles or "Manager" in roles:
                name = permission.get("name")
                if name:
                    global_permissions.add(name)
    for path in (ROOT / "lab").rglob("definition.xml"):
        if "/workflows/" not in str(path):
            continue
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        workflow = root.get("workflow_id") or path.parent.name
        for permission in root.findall(".//permission-map"):
            roles = {item.text.strip() for item in permission.findall("./permission-role") if item.text}
            if "LabManager" in roles or "Manager" in roles:
                name = permission.get("name")
                if name:
                    workflow_permissions.add(f"{workflow} :: {name}")
    return sorted(global_permissions, key=str.casefold), sorted(workflow_permissions, key=str.casefold)


def bullets(items: list[str]) -> list[str]:
    return [f"- `{item}`" for item in items]


def render() -> str:
    profiles = {
        "golden-test": profile_roles("golden-test", True),
        "hospital-admin": profile_roles("hospital-admin", True),
    }
    openmrs = openmrs_roles()
    ordinary_openmrs = {
        name: sorted(filter(None, openmrs[name]["Privileges"].split(";")), key=str.casefold)
        for name in ("Organizational: Doctor", "Organizational: Nurse",
                     "Organizational: Registration Clerk", "Organizational: Pharmacist",
                     "Organizational: Ward Admitting Clerk", "Organizational: Radiologist",
                     "Organizational: Radiology Scheduler", "Organizational: Billing Cashier")
    }
    native_root = ROOT / "contracts/sekmet-iam/inventory"
    senaite_catalogue = json.loads((native_root / "senaite-native.lock.json").read_text(encoding="utf-8"))
    superset_source = ast.parse((ROOT / "analytics/superset-sso/srx/hospital_admin_role.py").read_text(encoding="utf-8"))
    permissions = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in superset_source.body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "VIEWER_PERMISSIONS"
    }
    viewer_permissions = permissions["VIEWER_PERMISSIONS"]
    author_write_permissions = next(
        ast.literal_eval(node.value.right)
        for node in superset_source.body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "AUTHOR_PERMISSIONS"
        and isinstance(node.value, ast.BinOp)
        and isinstance(node.value.op, ast.BitOr)
    )
    orthanc = json.loads((ROOT / "deploy/config/orthanc/permissions.json").read_text(encoding="utf-8"))["roles"]
    ordinary_sections: list[str] = []
    for name, values in ordinary_openmrs.items():
        ordinary_sections.extend([f"### {name} direct native privileges", "", *bullets(values), ""])

    lines = [
        "# SEKMET managed access profiles",
        "",
        "> **Derived inventory, not an assignment authority.** The only managed-account",
        "> assignment owner is `tools/seed-sekmet-user.sh`, consuming",
        "> `tools/sekmet-access-profiles.sh`. Native application sources remain the",
        "> authority for what each assigned role means. Regenerate this ledger with",
        "> `python3 tools/render-sekmet-access-ledger.py --write` and verify it with",
        "> `python3 tools/check-sekmet-access-profiles.py`.",
        "",
        "## Profile boundary",
        "",
        "`sekmettest` (`golden-test`) is the maximum technical diagnostic",
        "identity. `sekmet-50` (`hospital-admin`) administers hospital operations but",
        "does not administer deployments, Keycloak/local identities, modules, global",
        "properties, schedulers, SQL Lab, databases or technical security roles.",
        "",
        "Orthanc is enabled by default. `sekmettest` receives native PACS `Admin`",
        "in addition to the ordinary PACS staff roles; `sekmet-50` receives the union",
        "of ordinary PACS staff roles (`Clinical Image Viewer`, `PACS Administrator`,",
        "and `Radiology Technician`). The ordinary radiology collection projects native",
        "`Radiology Technician`.",
        "",
        "### Keycloak direct client roles: golden-test",
        "",
        *bullets(profiles["golden-test"]),
        "",
        "### Keycloak direct client roles: hospital-admin",
        "",
        *bullets(profiles["hospital-admin"]),
        "",
        "## OpenMRS and O3",
        "",
        "`sekmettest` receives the same eight `Organizational:*` role containers as",
        "`sekmet-50` plus `System Developer`. OpenMRS treats `System Developer` as its",
        "native superuser role, so its effective privilege set is every installed",
        "OpenMRS privilege. It is the only managed profile allowed to see",
        "`O3 Implementer Tools`.",
        "",
        "That superuser closure is granted in OpenMRS code, never as `role_privilege`",
        "rows, so `System Developer` legitimately holds none.",
        "`tools/verify-sekmet-access-profiles.sh` therefore excludes a `nativeSuperuser`",
        "container from the enumerated expectation and asserts the claim directly",
        "instead: the role must claim the complete locked privilege catalogue, and the",
        "live `privilege` table must equal that catalogue. Enumerating it against the",
        "SQL role closure would report permanent drift for every profile holding the",
        "superuser role.",
        "",
        "`sekmet-50` receives all eight `Organizational:*` role containers, the",
        "Prescribing Clinician marker and native Hospital Administrator. The latter",
        "adds the native `View Administration Functions` privilege required by the",
        "LegacyUI administration handoff. It does not receive Privilege Level: High,",
        "Privilege Level: Full or System Developer. Doctor receives native `Add Orders`;",
        "Nurse receives no order",
        "origination because OpenMRS has no native lab-versus-medication primitive.",
        "The same identity receives native Authority Clerk and, through the active",
        "Hospital IT Administrator collection, native Authority Administrator.",
        "",
        *ordinary_sections,
        "",
        "## Odoo",
        "",
        "Keycloak role strings are resolved exactly against Odoo's native English",
        "`res.groups.full_name`; the adapter replaces `groups_id` on login. Odoo does",
        "not assign a flat privilege list: direct groups imply further groups, and the",
        "installed registry derives model read/write/create/unlink ACLs plus record",
        "rules. The read-only runtime verifier records the complete direct/effective",
        "group, ACL and rule result for each deployed account.",
        "",
        "### golden-test direct Odoo groups",
        "",
        *bullets([item.split("|", 1)[1] for item in profiles["golden-test"] if item.startswith("sekmet-erp|")]),
        "",
        "### hospital-admin direct Odoo groups",
        "",
        *bullets([item.split("|", 1)[1] for item in profiles["hospital-admin"] if item.startswith("sekmet-erp|")]),
        "",
        "The `hospital-admin` (`sekmet-50`) identity deliberately receives no direct `Administration /",
        "Settings` or `Technical / ...` group. Odoo's native recursive implied-group",
        "graph legitimately expands its direct business-administrator groups into",
        "feature groups including `Extra Rights / Technical Features` and several",
        "`Technical / ...` groups. Those implications are not direct assignments and",
        "do not grant Settings or Access Rights. The runtime verifier compares the",
        "exact recursive group closure, model ACL projection and applicable record",
        "rules. Unknown claimed direct groups remain failures and must be corrected at",
        "the canonical role name, never aliased.",
        "",
        "The installed native `base_install_request` addon deliberately exposes the",
        "read-only Apps catalogue and `Request Access` to ordinary internal users. That",
        "surface is not module administration: `sekmet-50` cannot see Settings or the",
        "module `Activate`, `Upgrade` and `Uninstall` actions, and cannot review install",
        "requests. Do not hide the native request workflow or mistake Apps visibility",
        "for a system-administrator grant.",
        "",
        "## SENAITE",
        "",
        "The OIDC boundary accepts exactly `Manager`, `LabManager`, `Analyst` and",
        "`LabClerk` and replaces the stored PAS roles on login. `sekmettest` receives",
        "Manager; `sekmet-50` receives the ordinary LabManager, Analyst and LabClerk",
        "collection union. The native catalogue records",
        f"{senaite_catalogue['counts']['roles']} roles, {senaite_catalogue['counts']['permissions']} permissions and",
        f"{senaite_catalogue['counts']['workflows']} workflow consumers. The SEKMET native",
        "startup reconciliation removes `Manage users` and `FTP access`",
        "from `LabManager` while leaving them on `Manager`.",
        "",
        "## Superset",
        "",
        "The OIDC boundary accepts `Admin`, `Hospital Administrator`, `Gamma`,",
        "`Hospital Analytics Viewer` and `Hospital Analytics Author`.",
        "`sekmettest` retains Admin for implementation diagnostics. The protected",
        "`sekmet-50` profile receives the union of ordinary Viewer and Author roles.",
        "",
        "The current source declares the Viewer permission pairs below and the",
        "additional Author pairs separately. Native role and datasource readback",
        "remains required on the exact release.",
        "",
        "### Hospital Analytics Viewer source permission pairs",
        "",
        *bullets(sorted(f"{permission}|{resource}" for permission, resource in viewer_permissions)),
        "",
        "### Additional Hospital Analytics Author source permission pairs",
        "",
        *bullets(sorted(f"{permission}|{resource}" for permission, resource in author_write_permissions)),
        "",
        "## Orthanc",
        "",
        "Orthanc authorization remains owned by the internal authorization service and",
        "its mounted native policy. `sekmettest` receives `Admin` (permission `all`)",
        "plus the ordinary PACS staff roles; `sekmet-50` receives the union of",
        "ordinary PACS staff roles (`Clinical Image Viewer`, `PACS Administrator`,",
        "and `Radiology Technician`). The mounted policy also defines the composite",
        "`Hospital Administrator` PACS role with:",
        "",
        *bullets(sorted(orthanc["Hospital Administrator"]["permissions"], key=str.casefold)),
        "",
        "The assignable `Radiology Technician` collection receives:",
        "",
        *bullets(sorted(orthanc["Radiology Technician"]["permissions"], key=str.casefold)),
        "",
        "The ordering Doctor, Radiologist and Radiology Manager receive the",
        "restricted `Clinical Image Viewer` role:",
        "",
        *bullets(sorted(orthanc["Clinical Image Viewer"]["permissions"], key=str.casefold)),
        "",
        "The separately assignable `PACS Administrator` receives:",
        "",
        *bullets(sorted(orthanc["PACS Administrator"]["permissions"], key=str.casefold)),
        "",
        "The authorization service stays internal. The runtime verifier compares its",
        "mounted policy byte-for-meaning against this source declaration and checks the",
        "two protected users' exact `sekmet-pacs` Keycloak roles.",
        "",
        "## Runtime verification",
        "",
        "Run from the repository root on the deployment host after both users have",
        "completed a fresh login to each enabled application:",
        "",
        "```bash",
        "ENABLE_ORTHANC=true bash tools/verify-sekmet-access-profiles.sh --scope live",
        "```",
        "",
        "The verifier is read-only. It emits role and permission names only, never",
        "credentials, tokens, PHI or application data. A source ledger cannot replace",
        "this deployed native-projection readback against the canonical live deployment.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    group.add_argument("--stdout", action="store_true")
    args = parser.parse_args()
    rendered = render()
    if args.stdout:
        sys.stdout.write(rendered)
        return 0
    if args.write:
        OUTPUT.write_text(rendered, encoding="utf-8")
        print(f"SEKMET_ACCESS_LEDGER=WRITE path={OUTPUT.relative_to(ROOT)}")
        return 0
    if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != rendered:
        print("SEKMET_ACCESS_LEDGER=FAIL regenerate with --write", file=sys.stderr)
        return 1
    print("SEKMET_ACCESS_LEDGER=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
