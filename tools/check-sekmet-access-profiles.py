#!/usr/bin/env python3
"""Static closure for the two canonical SEKMET managed access profiles."""

from __future__ import annotations

import importlib.util
import ast
import csv
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROFILE_LIBRARY = ROOT / "tools/sekmet-access-profiles.sh"

TECHNICAL_ROLES = {
        "sekmet-clinical|System Developer",
        "sekmet-clinical|Prescribing Clinician",
        "sekmet-erp|Administration / Settings",
        "sekmet-erp|Sales / Administrator",
        "sekmet-erp|Inventory / Administrator",
        "sekmet-erp|Invoicing / Billing",
        "sekmet-erp|Purchase / Administrator",
        "sekmet-laboratory|Manager",
        "sekmet-authority|Authority Administrator",
        "sekmet-analytics|Admin",
}

ORTHANC_HOSPITAL_PERMISSIONS = {
    "anonymize",
    "delete",
    "download",
    "modify",
    "q-r-remote-modalities",
    "send",
    "share",
    "upload",
    "view",
    "worklists",
}

ORTHANC_RADIOLOGY_PERMISSIONS = {"download", "upload", "view", "worklists"}
ORTHANC_CLINICAL_VIEWER_PERMISSIONS = {"download", "view"}
ORTHANC_PACS_ADMIN_PERMISSIONS = {"admin-permissions", "settings", "view", "worklists"}

def sekmet_iam():
    spec = importlib.util.spec_from_file_location("sekmet_iam", ROOT / "tools/sekmet-iam.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def hospital_union(orthanc: bool) -> set[str]:
    """Derived by the contract tool, never re-implemented here.

    An independent copy only catches transcription drift between the copies,
    which is the defect it was meant to prevent and the one it developed.
    """
    return sekmet_iam().hospital_union(ROOT, orthanc)



def fail(message: str) -> None:
    raise AssertionError(message)


def profile_roles(profile: str, orthanc: bool = False) -> set[str]:
    result = subprocess.run(
        [
            "bash",
            "-eu",
            "-c",
            'source "$1"; sekmet_profile_roles "$2" "$3"',
            "bash",
            str(PROFILE_LIBRARY),
            profile,
            "true" if orthanc else "false",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return {line for line in result.stdout.splitlines() if line}


def check_profiles() -> None:
    for orthanc in (False, True):
        hospital = hospital_union(orthanc)
        golden = hospital | TECHNICAL_ROLES | ({"sekmet-pacs|Admin"} if orthanc else set())
        for profile, expected in {"hospital-admin": hospital, "golden-test": golden}.items():
            actual = profile_roles(profile, orthanc)
            if actual != expected:
                fail(f"{profile} generated-union drift: expected={sorted(expected)!r} actual={sorted(actual)!r}")

    seeder = (ROOT / "tools/seed-sekmet-user.sh").read_text()
    if 'source "$ROOT/tools/sekmet-access-profiles.sh"' not in seeder:
        fail("the mutating seeder does not consume the canonical profile declaration")
    if "sekmet-erp|" in seeder or "sekmet-clinical|" in seeder:
        fail("the mutating seeder duplicates managed role declarations")

    verifier = (ROOT / "tools/verify-sekmet-access-profiles.sh").read_text()
    if 'sekmet_profile_roles "$profile" "$orthanc_enabled"' not in verifier:
        fail("the verifier does not require active PACS role readback")
    if 'pacs_enabled=$orthanc_enabled' not in verifier:
        fail("the verifier does not report the active PACS role boundary")
    if "/orthanc_auth_service/permissions.json" not in verifier:
        fail("the verifier does not read back the mounted native Orthanc permission policy")
    inherited_role_read = (
        "SELECT rr.parent_role FROM role_role rr "
        "JOIN effective_roles er ON er.role=rr.child_role"
    )
    if inherited_role_read not in verifier:
        fail("the verifier does not traverse native OpenMRS role inheritance child-to-parent")
    for fragment in (
        "ozone/ozone/distro/configs/openmrs/initializer_config/roles/roles.csv",
        "source_roles =",
        'source_role["Privileges"].split(";")',
    ):
        if fragment not in verifier:
            fail(f"the verifier omits candidate-native managed role privileges: {fragment}")
    if verifier.count("LC_ALL=C sort -u") < 2:
        fail("the verifier does not compare OpenMRS privileges with deterministic ordering")
    if 'odoo_login="$(sekmet_profile_email "$profile")"' not in verifier:
        fail("the verifier does not use the canonical Odoo email login identifier")
    if "SELECT DISTINCT r.name->>'en_US'" in verifier or "SELECT DISTINCT r.name\n" not in verifier:
        fail("the verifier does not read native Odoo varchar record-rule names")
    if "res_groups_implied_rel" not in verifier or "effective-group-drift" not in verifier:
        fail("the verifier does not enforce the exact native Odoo implied-group closure")
    if "grep -Eq '^Administration / |^Technical / '" in verifier:
        fail("the verifier still classifies native Odoo feature groups by name prefix")


def check_openmrs() -> None:
    role_path = ROOT / "ozone/ozone/distro/configs/openmrs/initializer_config/roles/roles.csv"
    # The SEKMET Authority OMOD's RoleCatalogueValidator reads this file with a
    # plain comma split at startup; a quoted comma unloads every module.
    for number, line in enumerate(role_path.read_text(encoding="utf-8").splitlines(), start=1):
        if line and len(line.split(",")) != 6:
            fail(f"roles.csv line {number} is not six plain comma-separated fields")
    with role_path.open(newline="") as handle:
        roles = {row["Role name"]: row for row in csv.DictReader(handle)}
    ordinary = ["Organizational: Doctor", "Organizational: Nurse",
                "Organizational: Registration Clerk", "Organizational: Pharmacist",
                "Organizational: Ward Admitting Clerk", "Organizational: Radiologist",
                "Organizational: Radiology Scheduler", "Organizational: Billing Cashier"]
    for name in ordinary:
        if name not in roles:
            fail(f"managed OpenMRS role is absent: {name}")
        parents = set(filter(None, roles[name]["Inherited roles"].split(";")))
        if parents & {"Privilege Level: High", "Privilege Level: Full", "System Developer"}:
            fail(f"ordinary role inherits protected authority: {name}")
        privileges = [item for item in roles[name]["Privileges"].split(";") if item]
        if len(privileges) != len(set(privileges)):
            fail(f"ordinary role repeats a native privilege: {name}")
        if any(item.startswith("SEKMET: Place ") for item in privileges):
            fail(f"ordinary role contains an invented privilege: {name}")
    doctor_privileges = set(filter(None, roles["Organizational: Doctor"]["Privileges"].split(";")))
    if "Add Orders" not in doctor_privileges:
        fail("Doctor lacks native Add Orders")
    procedure_required = {"Get Procedure Types", "Get Procedures", "Manage Procedures"}
    if not procedure_required <= doctor_privileges:
        fail("Doctor lacks native performed-Procedure authority")
    if {"Manage Procedure Types", "Purge Procedure Types", "Purge Procedures"} & doctor_privileges:
        fail("Doctor gained Procedure metadata or destructive authority")
    # HIS-0025-D-34: the order basket's price and stock hints, and no wider ERP read.
    if not {"Get ChargeItemDefinition", "Get InventoryItem"} <= doctor_privileges:
        fail("Doctor lacks the order-basket price and stock reads")
    if {"Get Invoice", "Get ERP objects"} & doctor_privileges:
        fail("Doctor gained ERP invoice or generic object reads")
    # HIS-0025-D-35: drug-search order templates are read-only for the Doctor.
    if "View OrderTemplates" not in doctor_privileges:
        fail("Doctor lacks the native order-template read")
    if "Manage OrderTemplates" in doctor_privileges:
        fail("Doctor gained order-template management")
    nurse_privileges = set(filter(None, roles["Organizational: Nurse"]["Privileges"].split(";")))
    if "Add Orders" in nurse_privileges:
        fail("Nurse gained undifferentiated native order authority")
    if "Manage Procedures" in nurse_privileges:
        fail("Nurse gained performed-Procedure management authority")
    hospital_admin = roles.get("Hospital Administrator")
    if not hospital_admin:
        fail("native Hospital Administrator role is absent")
    hospital_privileges = set(filter(None, hospital_admin["Privileges"].split(";")))
    if "View Administration Functions" not in hospital_privileges:
        fail("Hospital Administrator lacks the native LegacyUI administration privilege")
    hospital_parents = set(filter(None, hospital_admin["Inherited roles"].split(";")))
    if "Stock Administrator" in hospital_parents:
        fail("Hospital Administrator retains the deprecated OpenMRS Stock role")
    deprecated_billing = hospital_privileges & set(sekmet_iam().DEPRECATED_OPENMRS_BILLING_PRIVILEGES)
    if deprecated_billing:
        fail(f"Hospital Administrator retains deprecated OpenMRS Billing privileges: {sorted(deprecated_billing)!r}")
    financial_reads = {
        "View Patient Financial Status",
        "Get ERP objects",
        "Get ChargeItemDefinition",
        "Get InventoryItem",
        "Get Invoice",
    }
    if not financial_reads <= hospital_privileges:
        fail("Hospital Administrator lost the narrow Odoo/FHIR financial read boundary")
    pharmacist = roles["Organizational: Pharmacist"]
    pharmacist_parents = set(filter(None, pharmacist["Inherited roles"].split(";")))
    if "Inventory Dispensing" in pharmacist_parents:
        fail("Pharmacist retains the deprecated OpenMRS Stock role")
    pharmacist_privileges = set(filter(None, pharmacist["Privileges"].split(";")))
    dispensing_required = {
        "Get Medication Dispense",
        "Edit Medication Dispense",
        "Task: dispensing.create.dispense",
        "Task: dispensing.create.dispense.allowSubstitutions",
        "Task: dispensing.edit.dispense",
    }
    if not dispensing_required <= pharmacist_privileges:
        fail("Pharmacist lacks native clinical medication fulfillment authority")
    if {
        "Task: dispensing.delete.dispense",
        "Task: dispensing.delete.dispense.ifCreator",
    } & pharmacist_privileges:
        fail("Pharmacist gained destructive clinical medication fulfillment authority")
    # FHIR2 translates dispensing concepts through the native concept-source service;
    # without this read the Dispensing prescription search fails with a 500.
    if "Get Concept Sources" not in pharmacist_privileges:
        fail("Pharmacist lacks the native concept-source read Dispensing requires")
    if "Get Diagnoses" not in pharmacist_privileges:
        fail("Pharmacist lacks the native diagnosis read the Dispensing conditions panel requires")
    # HIS-0025-D-35: Dispensing's price and stock hints, and no wider ERP read.
    if not {"Get ChargeItemDefinition", "Get InventoryItem"} <= pharmacist_privileges:
        fail("Pharmacist lacks the Dispensing price and stock reads")
    if {"Get Invoice", "Get ERP objects"} & pharmacist_privileges:
        fail("Pharmacist gained ERP invoice or generic object reads")


def check_native_adapters() -> None:
    odoo = (ROOT / "erp/odoo-sso-user-roles/models/res_users.py").read_text()
    for fragment in (
        "claims.get('resource_access', {})",
        "resource_access.get('sekmet-erp')",
        '("full_name", "=", r)',
        "user_values['groups_id'] = [(6, 0, group_ids)]",
    ):
        if fragment not in odoo:
            fail(f"Odoo native role projection drift: {fragment}")

    senaite = (ROOT / "lab/ftw.oidcauth/ftw/oidcauth/plugin.py").read_text()
    if "frozenset(('Manager', 'LabManager', 'Analyst', 'LabClerk'))" not in senaite:
        fail("SENAITE accepted native role set drift")
    security = (ROOT / "lab/senaite.monkeypatches/src/senaite/monkeypatches/security.py").read_text()
    for permission in ("Manage users", "FTP access"):
        if f'manage_permission("{permission}", ["Manager"], acquire=0)' not in security:
            fail(f"SENAITE Hospital Administrator exclusion drift: {permission}")

    superset_security = (ROOT / "analytics/superset-sso/srx/security.py").read_text()
    allowed_roles = [
        ast.literal_eval(node.value)
        for node in ast.walk(ast.parse(superset_security))
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "allowed_roles" for target in node.targets)
    ]
    if allowed_roles != [{"Admin", "Hospital Administrator", "Hospital Analytics Viewer", "Hospital Analytics Author", "Gamma"}]:
        fail("Superset accepted native role set drift")

    orthanc = json.loads((ROOT / "deploy/config/orthanc/permissions.json").read_text())
    roles = orthanc.get("roles", {})
    if roles.get("Admin") != {"authorized-labels": ["*"], "permissions": ["all"]}:
        fail("Orthanc Admin role drift")
    hospital = roles.get("Hospital Administrator", {})
    if hospital.get("authorized-labels") != ["*"] or set(hospital.get("permissions", [])) != ORTHANC_HOSPITAL_PERMISSIONS:
        fail("Orthanc Hospital Administrator role drift")
    radiology = roles.get("Radiology Technician", {})
    if radiology.get("authorized-labels") != ["*"] or set(radiology.get("permissions", [])) != ORTHANC_RADIOLOGY_PERMISSIONS:
        fail("Orthanc Radiology Technician least-privilege role drift")
    viewer = roles.get("Clinical Image Viewer", {})
    if viewer.get("authorized-labels") != ["*"] or set(viewer.get("permissions", [])) != ORTHANC_CLINICAL_VIEWER_PERMISSIONS:
        fail("Orthanc Clinical Image Viewer least-privilege role drift")
    pacs_admin = roles.get("PACS Administrator", {})
    if pacs_admin.get("authorized-labels") != ["*"] or set(pacs_admin.get("permissions", [])) != ORTHANC_PACS_ADMIN_PERMISSIONS:
        fail("Orthanc PACS Administrator restricted role drift")

    orthanc_config = (ROOT / "ozone/ozone/distro/configs/orthanc/initializer_config/orthanc.json").read_text()
    for required in (
        '"MaximumStorageSize" : ${ORTHANC_MAXIMUM_STORAGE_SIZE_MB}',
        '"MaximumStorageMode" : "Reject"',
        '"Java" : {\n    "Enabled" : false',
        '"OrthancExplorerEnabled" : false',
        '"HttpDescribeErrors" : false',
        '"WebDavEnabled" : false',
        '"WebDavUploadAllowed" : false',
        '"DicomServerEnabled" : false',
        '"DicomAlwaysAllowEcho" : false',
        '"DicomAlwaysAllowStore" : false',
        '"OverwriteInstances" : false',
    ):
        if required not in orthanc_config:
            fail(f"Orthanc production configuration drift: {required}")
    if '"/usr/share/orthanc/plugins-available/libOrthancAuthorization.so"' not in orthanc_config:
        fail("Orthanc Authorization is not retained as the explicit last-loaded plugin")

    # The upstream entrypoint's environment-driven configuration generator
    # would activate plugins implicitly (Authorization before the viewer
    # routes). SEKMET ships no generator: orthanc.json is the only owner.
    entrypoint = (ROOT / "imaging/orthanc-builder/docker/orthanc/docker-entrypoint.sh").read_text()
    orthanc_image = (ROOT / "imaging/orthanc-builder/docker/orthanc/Dockerfile").read_text()
    if "generateConfiguration.py" in entrypoint or "generateConfiguration.py" in orthanc_image:
        fail("Orthanc upstream entrypoint activation drift: the configuration generator is shipped")


def check_documentation() -> None:
    subprocess.run(
        [sys.executable, str(ROOT / "tools/render-sekmet-access-ledger.py"), "--check"],
        check=True,
    )
    document = ROOT / "docs/architecture/sekmet-managed-access-profiles.md"
    if not document.is_file():
        fail("managed access profile ledger is absent")
    text = document.read_text()
    required = hospital_union(True) | TECHNICAL_ROLES | {"sekmet-pacs|Admin"}
    required |= {f"`{permission}`" for permission in ORTHANC_HOSPITAL_PERMISSIONS}
    required |= {f"`{permission}`" for permission in ORTHANC_RADIOLOGY_PERMISSIONS}
    missing = sorted(item for item in required if item not in text)
    if missing:
        fail(f"managed access ledger omits declared native identifiers: {missing!r}")
    for phrase in (
        "Derived inventory, not an assignment authority",
        "O3 Implementer Tools",
        "Manage users",
        "FTP access",
        "SQL Lab",
        "Radiology Technician",
    ):
        if phrase not in text:
            fail(f"managed access ledger omits required boundary: {phrase}")


def main() -> int:
    try:
        check_profiles()
        check_openmrs()
        check_native_adapters()
        check_documentation()
    except (AssertionError, OSError, subprocess.CalledProcessError, csv.Error, json.JSONDecodeError, SyntaxError) as exc:
        print(f"SEKMET_ACCESS_PROFILES=FAIL {exc}", file=sys.stderr)
        return 1
    print("SEKMET_ACCESS_PROFILES=PASS profiles=golden-test,hospital-admin applications=openmrs,odoo,senaite,superset,orthanc")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
