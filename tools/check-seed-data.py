#!/usr/bin/env python3
"""Fail fast on seed-data drift before a VPS build or runtime import."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ERRORS: list[str] = []


def fail(message: str) -> None:
    ERRORS.append(message)


def text(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


golden = text("deploy/golden.env")
match = re.search(r"^NUMBER_OF_DEMO_PATIENTS=(\d+)$", golden, re.MULTILINE)
if not match or int(match.group(1)) != 25:
    fail("deploy/golden.env must declare exactly 25 Egyptian V2 patients")

compose = text("deploy/compose/docker-compose-d20.yml")
if "OPENMRS_DEMO_PATIENTS: ${NUMBER_OF_DEMO_PATIENTS}" not in compose:
    fail("NUMBER_OF_DEMO_PATIENTS is not passed to Spring as OPENMRS_DEMO_PATIENTS")

demo_compose = text("ozone/ozone-docker-compose/docker-compose-demo.yml")
demo_properties = text("ozone/ozone-demo-data/src/main/resources/application.properties")
if "KEYCLOAK_USER_CREATION_ENABLED=false" not in demo_compose:
    fail("clinical demo-data Compose must disable the separate Keycloak user task")
if "keycloak.user-creation.enabled=false" not in demo_properties:
    fail("Egyptian V2 must not invoke the separate Keycloak demo-user task")

demo_pom = text("platform/openmrs-module-referencedemodata/pom.xml")
if any(
    required_open not in demo_pom
    for required_open in (
        "--add-opens java.base/java.lang=ALL-UNNAMED",
        "--add-opens java.base/java.util=ALL-UNNAMED",
        "--add-opens java.base/java.lang.reflect=ALL-UNNAMED",
        "--add-opens java.base/java.text=ALL-UNNAMED",
        "--add-opens java.desktop/java.awt.font=ALL-UNNAMED",
    )
):
    fail("referencedemodata tests cannot bootstrap legacy Spring/XStream on the pinned Java runtime")

users_path = ROOT / "ozone/ozone-demo-data/src/main/resources/keycloak/users.json"
try:
    users = json.loads(users_path.read_text(encoding="utf-8"))
    if not isinstance(users.get("users"), list):
        fail(f"{users_path.relative_to(ROOT)} must contain a users array")
except (OSError, json.JSONDecodeError) as exc:
    fail(f"{users_path.relative_to(ROOT)}: {exc}")

odoo_root = ROOT / "ozone/ozone/distro/configs/odoo/initializer_config"
for path in sorted(odoo_root.rglob("*.csv")):
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
        if not rows or not any(rows[0]):
            fail(f"{path.relative_to(ROOT)} has no header")
        # Ozone's historical files include optional trailing columns and blank
        # child rows. Extra values are unsafe because DictReader would place
        # them under a None key and the initializer cannot name the field.
        width = len(rows[0]) if rows else 0
        for number, row in enumerate(rows[1:], 2):
            if any(row) and len(row) > width:
                fail(f"{path.relative_to(ROOT)}:{number} has more fields than its header")
    except (OSError, csv.Error) as exc:
        fail(f"{path.relative_to(ROOT)}: {exc}")

for path in sorted(odoo_root.rglob("*.xml")):
    try:
        ET.parse(path)
    except (OSError, ET.ParseError) as exc:
        fail(f"{path.relative_to(ROOT)}: {exc}")

required_odoo_markers = {
    "company/res.company.csv": "base.EGP",
    # Egypt derives the l10n_eg chart, VAT 14% and journals on a cold database.
    "company/res.company.csv#country": "base.eg",
    "currency/res.currency.csv": "base.EGP",
    "setting/default_pricelist.xml": "base.EGP",
    "language/lang.xml": "ar_001",
    "partner/res.partner.csv": "مستشفى سيكمت التجريبي",
}
for relative, marker in required_odoo_markers.items():
    relative = relative.split("#", 1)[0]
    if marker not in (odoo_root / relative).read_text(encoding="utf-8"):
        fail(f"Odoo seed {relative} is missing {marker!r}")
for relative in ("country", "taxes", "journal"):
    # Base data and the l10n_eg chart own Egyptian states, VAT 14% and journals.
    if (odoo_root / relative).exists():
        fail(f"Odoo seed {relative}/ duplicates base or chart-template data")

# Drugs keep their national-catalogue sale price; every service is priced by
# the hospital tariff instead (HIS-0020 D238, checked below).
for relative in ("product_variant/drugs.csv",):
    path = odoo_root / relative
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        fail(f"Odoo seed {relative} has no products")
    for number, row in enumerate(rows, 2):
        try:
            if float(row["lst_price"]) <= 0:
                fail(f"{path.relative_to(ROOT)}:{number} has a non-positive sale price")
        except (KeyError, TypeError, ValueError):
            fail(f"{path.relative_to(ROOT)}:{number} has an invalid sale price")

openmrs_supply_path = (
    ROOT
    / "ozone/ozone/distro/configs/openmrs/initializer_config/concepts/medical-supplies.csv"
)
odoo_supply_path = odoo_root / "product_variant/medical_supplies.csv"
try:
    with openmrs_supply_path.open(encoding="utf-8-sig", newline="") as handle:
        openmrs_supply_rows = list(csv.DictReader(handle))
    supply_set = next(
        row
        for row in openmrs_supply_rows
        if row.get("Uuid") == "4b573f1d-beb1-401a-92c3-b40409694f98"
    )
    expected_supply_ids = {
        value for value in (supply_set.get("Members") or "").split(";") if value
    }
    if not expected_supply_ids:
        fail("OpenMRS Medical Supplies set has no orderable members")
except (OSError, StopIteration, csv.Error) as exc:
    fail(f"{openmrs_supply_path.relative_to(ROOT)}: {exc}")
    expected_supply_ids = set()

try:
    with odoo_supply_path.open(encoding="utf-8-sig", newline="") as handle:
        odoo_supply_rows = list(csv.DictReader(handle))
    actual_supply_ids = {
        (row.get("id") or "").removeprefix("init.") for row in odoo_supply_rows
    }
    if (
        actual_supply_ids != expected_supply_ids
        or len(odoo_supply_rows) != len(actual_supply_ids)
        or any(not (row.get("id") or "").startswith("init.") for row in odoo_supply_rows)
    ):
        fail(
            "Odoo medical-supply products must exactly match the canonical "
            "OpenMRS Medical Supplies set"
        )
    uom_path = odoo_root / "units_of_measure/product.uom.csv"
    with uom_path.open(encoding="utf-8-sig", newline="") as handle:
        known_uom_ids = {row.get("id") for row in csv.DictReader(handle)}
    for number, row in enumerate(odoo_supply_rows, 2):
        if row.get("type") != "product":
            fail(f"{odoo_supply_path.relative_to(ROOT)}:{number} must be a stockable product")
        if row.get("categ_id/id") != "init.categ_products_materials_orders":
            fail(f"{odoo_supply_path.relative_to(ROOT)}:{number} must use the materials category")
        if not row.get("uom_id/id") or row.get("uom_id/id") != row.get("uom_po_id/id"):
            fail(f"{odoo_supply_path.relative_to(ROOT)}:{number} has inconsistent units")
        elif row.get("uom_id/id") not in known_uom_ids:
            fail(f"{odoo_supply_path.relative_to(ROOT)}:{number} references an unknown unit")
        try:
            if float(row["standard_price"]) < 0:
                fail(f"{odoo_supply_path.relative_to(ROOT)}:{number} has invalid pricing")
        except (KeyError, TypeError, ValueError):
            fail(f"{odoo_supply_path.relative_to(ROOT)}:{number} has invalid pricing")
except (OSError, csv.Error) as exc:
    fail(f"{odoo_supply_path.relative_to(ROOT)}: {exc}")

# D229: storable drugs and supplies invoice what left stock, never the ordered
# quantity; services keep ordered-quantity invoicing.
for relative in (
    "product_variant/drugs.csv",
    "product_variant/egyptian_drugs.csv",
    "product_variant/medical_supplies.csv",
):
    path = odoo_root / relative
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for number, row in enumerate(csv.DictReader(handle), 2):
            if row.get("type") == "product" and row.get("invoice_policy") != "Delivered quantities":
                fail(f"{path.relative_to(ROOT)}:{number} storable product must invoice delivered quantities")

person = text(
    "platform/openmrs-module-referencedemodata/api/src/main/java/"
    "org/openmrs/module/referencedemodata/patient/DemoPersonGenerator.java"
)
visit = text(
    "platform/openmrs-module-referencedemodata/api/src/main/java/"
    "org/openmrs/module/referencedemodata/visit/DemoVisitGenerator.java"
)
obs = text(
    "platform/openmrs-module-referencedemodata/api/src/main/java/"
    "org/openmrs/module/referencedemodata/obs/DemoObsGenerator.java"
)
for label, content, marker in (
    ("patient generator", person, "Egyptian V2 profile"),
    ("visit generator", visit, "createProfileVisit"),
    ("observation generator", obs, "createProfileVitals"),
):
    if marker not in content:
        fail(f"Egyptian V2 {label} marker is absent")
if "Lorem ipsum" in visit:
    fail("OpenMRS V2 visit notes still contain Lorem ipsum")
if "createDemoLabObs" in obs or "Lab Results" in visit:
    fail("the demo generator must leave laboratory result authorship with SENAITE")

profile_rows = re.findall(r'^\s*"[^"\n]*\|(OUTPATIENT|INPATIENT|DIALYSIS|LONGITUDINAL)\|', person, re.MULTILINE)
if len(profile_rows) != 25 or {
    journey: profile_rows.count(journey)
    for journey in ("OUTPATIENT", "INPATIENT", "DIALYSIS", "LONGITUDINAL")
} != {"OUTPATIENT": 12, "INPATIENT": 6, "DIALYSIS": 2, "LONGITUDINAL": 5}:
    fail("Egyptian V2 must declare the reviewed 25-case journey mix")
if "TaskStatus.COMPLETED" in text(
    "platform/openmrs-module-referencedemodata/api/src/main/java/"
    "org/openmrs/module/referencedemodata/orders/DemoOrderGenerator.java"
):
    fail("the native seed must not create a terminal SENAITE result Task")

address_root = Path("platform/openmrs-content-referenceapplication-demo/configuration/backend_configuration/addresshierarchy")
address_rows = (ROOT / address_root / "addresshierarchy.csv").read_text(encoding="utf-8").splitlines()
governorates = {row.split(",")[1].split("%")[0] for row in address_rows if row.count(",") == 2}
if len(address_rows) != 365 or len(governorates) != 27 or any(
    not row.startswith("مصر%EG,") or row.count(",") != 2 for row in address_rows
):
    fail("native residence hierarchy must contain Egypt, 27 governorates and 365 districts")
district_pairs = {
    (fields[1].split("%")[0], fields[2].split("%")[0])
    for row in address_rows
    if len(fields := row.split(",")) == 3
}
profile_fields = [
    (first + second).split("|")
    for first, second in re.findall(
        r'^\s*"([^"\n]*)"(?:\s*\+\s*\w+\s*\+\s*"([^"\n]*)")?,?\s*$',
        person,
        re.MULTILINE,
    )
    if (first + second).count("|") == 12
]
if len(profile_fields) != 25 or any(
    (fields[5], fields[6]) not in district_pairs or not fields[1].strip()
    for fields in profile_fields
):
    fail("Egyptian patient names and residence districts must match the native hierarchy")
state_mapper = text(
    "integration/eip-odoo-openmrs/odoo-openmrs/src/main/java/"
    "com/ozonehis/eip/odoo/openmrs/handlers/odoo/CountryStateHandler.java"
)
mapped_governorates = set(re.findall(r'EGYPT_STATE_CODES\.put\("([^"]+)",', state_mapper))
if mapped_governorates != governorates:
    fail("native Egyptian residence governorates differ from Odoo EIP projection mappings")
address_config = (ROOT / address_root / "addressConfiguration.xml").read_text(encoding="utf-8")
if "<wipe>true</wipe>" not in address_config or address_config.count("<addressComponent>") != 3:
    fail("native Egyptian address hierarchy must replace the five-level foreign picker")


def read_inventory(relative: str, required_fields: set[str]) -> list[dict[str, str]]:
    path = ROOT / relative
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = set(reader.fieldnames or [])
            if fields != required_fields:
                fail(
                    f"{relative} fields differ: expected {sorted(required_fields)}, "
                    f"found {sorted(fields)}"
                )
            return list(reader)
    except (OSError, csv.Error) as exc:
        fail(f"{relative}: {exc}")
        return []


def validate_uuids(rows: list[dict[str, str]], relative: str, fields: tuple[str, ...]) -> None:
    seen: set[str] = set()
    for number, row in enumerate(rows, 2):
        for field in fields:
            value = row.get(field, "")
            try:
                if str(uuid.UUID(value)) != value:
                    raise ValueError("UUID is not canonical")
            except ValueError:
                fail(f"{relative}:{number} has invalid {field}: {value!r}")
            if value in seen:
                fail(f"{relative}:{number} duplicates UUID {value}")
            seen.add(value)


clinical_order_relative = (
    "ozone/ozone/distro/configs/openmrs/initializer_config/ordertypes/clinical-orders.csv"
)
clinical_order_fields = {
    "Uuid",
    "Void/Retire",
    "Name",
    "Description",
    "Java class name",
    "Parent",
    "Concept Classes",
    "Display:en",
    "Display:ar",
    "_order:900",
}
clinical_orders = read_inventory(clinical_order_relative, clinical_order_fields)
validate_uuids(clinical_orders, clinical_order_relative, ("Uuid",))
expected_clinical_orders = {
    "4237a01f-29c5-4167-9d8e-96d6e590aa33": {
        "Void/Retire": "",
        "Name": "Procedure Order",
        "Description": "An order for a clinical procedure",
        "Java class name": "org.openmrs.module.orderexpansion.api.model.ProcedureOrder",
        "Parent": "",
        "Concept Classes": "Procedure",
        "Display:en": "Procedure Order",
        "Display:ar": "طلب إجراء",
        "_order:900": "",
    },
    "f1b63696-2b6c-11ec-8d3d-0242ac130003": {
        "Void/Retire": "",
        "Name": "Referral Order",
        "Description": "An order to refer a patient for care",
        "Java class name": "org.openmrs.ReferralOrder",
        "Parent": "",
        "Concept Classes": "Referral",
        "Display:en": "Referral Order",
        "Display:ar": "طلب إحالة",
        "_order:900": "",
    },
    "80a9242f-bf45-4f7d-9654-8b7fd7412532": {
        "Void/Retire": "",
        "Name": "Imaging Order",
        "Description": "An order for diagnostic imaging",
        "Java class name": "org.openmrs.module.orderexpansion.api.model.ProcedureOrder",
        "Parent": "",
        "Concept Classes": "Radiology/Imaging Procedure",
        "Display:en": "Imaging Order",
        "Display:ar": "طلب تصوير طبي",
        "_order:900": "",
    },
}
actual_clinical_orders = {
    row.get("Uuid", ""): {field: row.get(field, "") for field in clinical_order_fields - {"Uuid"}}
    for row in clinical_orders
}
if actual_clinical_orders != expected_clinical_orders:
    fail("OpenMRS clinical order-type metadata differs from the canonical Procedure/Referral/Imaging set")

procedure_type_relative = (
    "platform/openmrs-content-referenceapplication-demo/configuration/"
    "backend_configuration/proceduretypes/proceduretypes.csv"
)
procedure_types = read_inventory(
    procedure_type_relative,
    {"Uuid", "Void/Retire", "Name", "Description"},
)
imaging_procedure_types = [
    row for row in procedure_types
    if row.get("Uuid") == "b8bd2919-21c2-4f44-b5ea-8b40a124e33f"
]
expected_imaging_procedure_type = {
    "Uuid": "b8bd2919-21c2-4f44-b5ea-8b40a124e33f",
    "Void/Retire": "",
    "Name": "Imaging",
    "Description": "Procedures that generate medical images for diagnosis or monitoring.",
}
if imaging_procedure_types != [expected_imaging_procedure_type]:
    fail("OpenMRS Imaging ProcedureType metadata differs from D112")

imaging_concept_relative = (
    "ozone/ozone/distro/configs/openmrs/initializer_config/concepts/imaging-orders.csv"
)
imaging_concept_fields = {
    "Uuid",
    "Void/Retire",
    "Same as mappings",
    "Fully specified name:en",
    "Short name:en",
    "Description:en",
    "Data class",
    "Data type",
    "Answers",
    "Members",
    "_version:1",
    "_order:3200",
}
imaging_concepts = read_inventory(imaging_concept_relative, imaging_concept_fields)
validate_uuids(imaging_concepts, imaging_concept_relative, ("Uuid",))
expected_imaging_concepts = [
    {
        "Uuid": "4193bcaa-7213-4349-bd6a-e230d2625aad",
        "Void/Retire": "",
        "Same as mappings": "",
        "Fully specified name:en": "X-ray imaging",
        "Short name:en": "X-ray imaging",
        "Description:en": "Generic diagnostic X-ray imaging service",
        "Data class": "Radiology/Imaging Procedure",
        "Data type": "N/A",
        "Answers": "",
        "Members": "",
        "_version:1": "",
        "_order:3200": "",
    },
    {
        "Uuid": "32f8bd5e-f8d4-4707-805c-79face17ec5a",
        "Void/Retire": "",
        "Same as mappings": "",
        "Fully specified name:en": "Imaging orderables",
        "Short name:en": "Imaging orderables",
        "Description:en": "Diagnostic imaging services available for clinical ordering",
        "Data class": "ConvSet",
        "Data type": "N/A",
        "Answers": "",
        "Members": "4193bcaa-7213-4349-bd6a-e230d2625aad",
        "_version:1": "",
        "_order:3200": "",
    },
]
if imaging_concepts != expected_imaging_concepts:
    fail("OpenMRS imaging orderable metadata differs from D104")

referral_class_relative = (
    "ozone/ozone/distro/configs/openmrs/initializer_config/conceptclasses/"
    "clinical-order-classes.csv"
)
referral_classes = read_inventory(
    referral_class_relative,
    {"Uuid", "Void/Retire", "Name", "Description", "_order:800"},
)
expected_referral_class = {
    "Uuid": "c081ca28-fb9d-4afd-9d0e-bcfe3038c4b9",
    "Void/Retire": "",
    "Name": "Referral",
    "Description": "Clinical services that can be requested through a native Referral Order",
    "_order:800": "",
}
if referral_classes != [expected_referral_class]:
    fail("OpenMRS native Referral ConceptClass differs from D164")

referral_concept_relative = (
    "ozone/ozone/distro/configs/openmrs/initializer_config/concepts/referral-orders-recovery.csv"
)
retired_referral_concept_relative = (
    ROOT / "ozone/ozone/distro/configs/openmrs/initializer_config/concepts/referral-orders.csv"
)
if retired_referral_concept_relative.exists():
    fail("retired poisoned-checksum Referral concept file must not remain beside its recovery owner")
referral_concept_fields = {
    "Uuid",
    "Void/Retire",
    "Same as mappings",
    "Fully specified name:en",
    "Short name:en",
    "Description:en",
    "Data class",
    "Data type",
    "Answers",
    "Members",
    "Attribute|7c3a3235-1588-413b-90dc-ff31ea97c7c3",
    "_version:1",
    "_order:3300",
}
referral_concepts = read_inventory(referral_concept_relative, referral_concept_fields)
validate_uuids(referral_concepts, referral_concept_relative, ("Uuid",))
expected_referral_concepts = [
    {
        "Uuid": "cdbd81a7-7ba0-400e-99ff-e517657a0fcb",
        "Void/Retire": "",
        "Same as mappings": "",
        "Fully specified name:en": "Clinical referral",
        "Short name:en": "Clinical referral",
        "Description:en": "Referral to another clinical service or provider",
        "Data class": "Referral",
        "Data type": "N/A",
        "Answers": "",
        "Members": "",
        "Attribute|7c3a3235-1588-413b-90dc-ff31ea97c7c3": "internal,external",
        "_version:1": "",
        "_order:3300": "",
    },
    {
        "Uuid": "702a9a63-fbee-48fe-8f57-c9aefd1d4bd4",
        "Void/Retire": "",
        "Same as mappings": "",
        "Fully specified name:en": "Referral orderables",
        "Short name:en": "Referral orderables",
        "Description:en": "Clinical services available for referral",
        "Data class": "ConvSet",
        "Data type": "N/A",
        "Answers": "",
        "Members": "cdbd81a7-7ba0-400e-99ff-e517657a0fcb",
        "Attribute|7c3a3235-1588-413b-90dc-ff31ea97c7c3": "",
        "_version:1": "",
        "_order:3300": "",
    },
]
if referral_concepts != expected_referral_concepts:
    fail("OpenMRS native Referral orderable metadata differs from D164")

expected_general_order_config = [
    {
        "orderTypeUuid": "4237a01f-29c5-4167-9d8e-96d6e590aa33",
        # The hospital's priced procedure list (HIS-0020 D238 amendment 4).
        "orderableConceptSets": ["b7d4e2a9-3c61-4f8e-9a52-6e1d0c7f4b38"],
        "label": "procedureOrders",
        "icon": "omrs-icon-procedure-order",
        "accentColor": "purple",
    },
    {
        "orderTypeUuid": "f1b63696-2b6c-11ec-8d3d-0242ac130003",
        "orderableConceptSets": ["702a9a63-fbee-48fe-8f57-c9aefd1d4bd4"],
        "label": "referralOrders",
        "icon": "omrs-icon-referral-order",
        "accentColor": "green",
    },
    {
        "orderTypeUuid": "80a9242f-bf45-4f7d-9654-8b7fd7412532",
        "orderableConceptSets": ["32f8bd5e-f8d4-4707-805c-79face17ec5a"],
        "label": "imagingOrders",
        "icon": "omrs-icon-image-medical",
        "accentColor": "cyan",
    }
]
for config_name in (
    "ozone-frontend-config.json",
    "ozone-frontend-config-orthanc.json",
    "ozone-frontend-config-sso.json",
    "ozone-frontend-config-sso-orthanc.json",
):
    config_relative = f"ozone/ozone/distro/configs/openmrs/frontend_config/{config_name}"
    try:
        config = json.loads(text(config_relative))
        actual_order_types = config["@openmrs/esm-patient-orders-app"]["orderTypes"]
        if actual_order_types != expected_general_order_config:
            fail(f"{config_relative} native general-order configuration differs from D164 and D238 amendment 4")
    except (KeyError, json.JSONDecodeError) as exc:
        fail(f"{config_relative}: {exc}")

acknowledgement_encounter_relative = (
    "ozone/ozone/distro/configs/openmrs/initializer_config/encountertypes/"
    "clinical-result-acknowledgement.csv"
)
acknowledgement_encounters = read_inventory(
    acknowledgement_encounter_relative,
    {
        "Uuid",
        "Void/Retire",
        "Name",
        "Description",
        "View privilege",
        "Edit privilege",
        "_order:1000",
    },
)
validate_uuids(acknowledgement_encounters, acknowledgement_encounter_relative, ("Uuid",))
expected_acknowledgement_encounter = {
    "Uuid": "b7571b40-4f7b-5226-bfb2-e3008b2f29d9",
    "Void/Retire": "",
    "Name": "Clinical result acknowledgement",
    "Description": "Records a clinician's acknowledgement of the latest result for an exact clinical order",
    "View privilege": "",
    "Edit privilege": "",
    "_order:1000": "",
}
if acknowledgement_encounters != [expected_acknowledgement_encounter]:
    fail("OpenMRS clinical-result acknowledgement encounter type differs from D94")

acknowledgement_concept_relative = (
    "ozone/ozone/distro/configs/openmrs/initializer_config/concepts/"
    "clinical-result-acknowledgement.csv"
)
acknowledgement_concepts = read_inventory(
    acknowledgement_concept_relative,
    {
        "Uuid",
        "Void/Retire",
        "Same as mappings",
        "Fully specified name:en",
        "Short name:en",
        "Description:en",
        "Data class",
        "Data type",
        "Answers",
        "Members",
        "_version:1",
        "_order:3100",
    },
)
validate_uuids(acknowledgement_concepts, acknowledgement_concept_relative, ("Uuid",))
expected_acknowledgement_concept = {
    "Uuid": "8cde306c-9df3-5a90-85f2-e2d03d5d2565",
    "Void/Retire": "",
    "Same as mappings": "",
    "Fully specified name:en": "Clinical result acknowledged",
    "Short name:en": "Result acknowledged",
    "Description:en": "Boolean record that a clinician acknowledged the latest result for the linked order",
    "Data class": "Finding",
    "Data type": "Boolean",
    "Answers": "",
    "Members": "",
    "_version:1": "",
    "_order:3100": "",
}
if acknowledgement_concepts != [expected_acknowledgement_concept]:
    fail("OpenMRS clinical-result acknowledgement concept differs from D94")


# The hospital's physical inventory has native owners (HIS-0020 D238 amendment
# 2): Locations in Initializer `locations/`, bed types and beds in Initializer
# `bedtypes/` and `beds/`, loaded through Bed Management. A location's kind is
# its native tags. No Liquibase changeset may write a bed table: append-only SQL
# beside the loader would be a second bed owner that never re-runs.
initializer_root = "ozone/ozone/distro/configs/openmrs/initializer_config"
hospital_root = f"{initializer_root}/liquibase"
owner_relative = f"{initializer_root}/locations/sekmet-hospital.csv"
bed_type_relative = f"{initializer_root}/bedtypes/sekmet-hospital.csv"
bed_relative = f"{initializer_root}/beds/sekmet-hospital.csv"
arabic_header = "Attribute|1d61cab9-ebec-453f-b825-972098ab4272"
reference_root_uuid = "f47ac10b-58cc-4372-a567-0e02b2c3d479"

with (ROOT / owner_relative).open(encoding="utf-8-sig", newline="") as handle:
    owner_rows = list(csv.DictReader(handle))
owner_by_uuid = {row.get("Uuid"): row for row in owner_rows}
if len(owner_by_uuid) != len(owner_rows):
    fail(f"{owner_relative} declares a Location UUID more than once")


def owner_tags(row: dict[str, str]) -> set[str]:
    return {
        header.removeprefix("Tag|")
        for header, value in row.items()
        if header and header.startswith("Tag|") and (value or "").upper() == "TRUE"
    }


hospital_bed_types = [
    {"uuid": row.get("Uuid"), "name": row.get("Name"), "display_name": row.get("Display name")}
    for row in read_inventory(bed_type_relative, {"Uuid", "Void/Retire", "Name", "Display name", "Description"})
]
hospital_beds = [
    {
        "uuid": row.get("Uuid"),
        "void": row.get("Void/Retire"),
        "bed_number": row.get("Bed number"),
        "bed_type_uuid": row.get("Bed type"),
        "ward_uuid": row.get("Location"),
        "room_uuid": row.get("Room"),
        "row": row.get("Row"),
        "column": row.get("Column"),
    }
    for row in read_inventory(
        bed_relative, {"Uuid", "Void/Retire", "Bed number", "Bed type", "Location", "Room", "Row", "Column"}
    )
]
validate_uuids(hospital_bed_types, bed_type_relative, ("uuid",))
validate_uuids(hospital_beds, bed_relative, ("uuid",))

active_locations = [row for row in owner_rows if not row.get("Void/Retire")]
rooms = [row for row in active_locations if "Inpatient Room" in owner_tags(row)]
stations = [row for row in active_locations if "Dialysis Station" in owner_tags(row)]
if len(rooms) != 87:
    fail(f"Egyptian hospital inventory must contain 87 inpatient rooms, found {len(rooms)}")

ward_specs = {
    "bb3fb87e-9059-4f92-b8cd-f0ddb33c5cac": ("Medicine Ward", 28, 24, 2),
    "b962c31a-a961-480f-a476-ceff228fa17d": ("Surgery and Orthopedics Ward", 28, 24, 2),
    "5e6433f6-f75e-41cc-96a7-70f5e431c46b": ("Obstetrics and Gynecology Ward", 20, 17, 2),
    "2edb38e5-0572-48bc-a9d8-8dfc9a8447cc": ("Pediatrics Ward", 16, 14, 0),
    "ff91c17c-9371-4019-ba77-0e1f7c1f956d": ("Adult ICU", 8, 8, 0),
}
nursery_uuid = "6ac0b415-8241-41e3-9c1e-bbd82f053174"
dialysis_unit_uuid = "9ef82f51-4f01-4788-a1d4-8fc0dec31c25"
mapped_inpatient_location_uuids = (*ward_specs, nursery_uuid)

bed_type_by_name = {row.get("name"): row for row in hospital_bed_types}
if set(bed_type_by_name) != {"Inpatient Bed", "Nursery Cot"} or len(hospital_bed_types) != 2:
    fail("Egyptian hospital inventory must define only the Inpatient Bed and Nursery Cot bed types")
if any(len(row.get("display_name") or "") > 10 for row in hospital_bed_types):
    fail("Egyptian hospital bed-type display names exceed the native ten-character limit")
inpatient_type = bed_type_by_name.get("Inpatient Bed", {}).get("uuid")
cot_type = bed_type_by_name.get("Nursery Cot", {}).get("uuid")

for ward_uuid, (name, expected_beds, expected_rooms, expected_suites) in ward_specs.items():
    ward = owner_by_uuid.get(ward_uuid, {})
    if ward.get("Name") != name or not {"Admission Location", "Login Location", "Transfer Location"} <= owner_tags(ward):
        fail(f"Egyptian hospital ward {name} must be an admission, login and transfer location")
    ward_rooms = [row for row in rooms if row.get("Parent") == ward_uuid]
    suites = [row for row in ward_rooms if "Inpatient Suite" in owner_tags(row)]
    beds = [row for row in hospital_beds if row["bed_type_uuid"] == inpatient_type and row["ward_uuid"] == ward_uuid]
    if (len(beds), len(ward_rooms), len(suites)) != (expected_beds, expected_rooms, expected_suites):
        fail(
            f"Egyptian hospital ward {name} must have "
            f"{expected_beds} beds/{expected_rooms} rooms/{expected_suites} suites, "
            f"found {len(beds)}/{len(ward_rooms)}/{len(suites)}"
        )

nursery = owner_by_uuid.get(nursery_uuid, {})
if not {"Admission Location", "Nursery", "Login Location", "Transfer Location"} <= owner_tags(nursery):
    fail("Egyptian hospital nursery must be an admission, login and transfer Nursery")
dialysis_unit = owner_by_uuid.get(dialysis_unit_uuid, {})
if not {"Appointment Location", "Dialysis Unit"} <= owner_tags(dialysis_unit):
    fail("Egyptian hospital dialysis unit must carry Appointment Location and Dialysis Unit tags")
unit_stations = [row for row in stations if row.get("Parent") == dialysis_unit_uuid]
if len(stations) != 6 or len(unit_stations) != 6 or any(
    "Appointment Location" not in owner_tags(row) for row in unit_stations
):
    fail("Egyptian hospital inventory must contain six schedulable dialysis stations in the unit")

bed_numbers = {row["bed_number"] for row in hospital_beds}
if len(hospital_beds) != 106 or len(bed_numbers) != 106:
    fail(f"Egyptian hospital inventory must contain 106 uniquely numbered bed resources, found {len(hospital_beds)}")
cells = set()
for number, row in enumerate(hospital_beds, 2):
    if row["void"]:
        fail(f"{bed_relative}:{number} voids a bed; the inventory declares only active beds")
    ward = owner_by_uuid.get(row["ward_uuid"], {})
    room = owner_by_uuid.get(row["room_uuid"]) if row["room_uuid"] else None
    try:
        cell = (row["ward_uuid"], int(row["row"] or 0), int(row["column"] or 0))
        if cell[1] < 1 or cell[2] < 1:
            raise ValueError
    except ValueError:
        fail(f"{bed_relative}:{number} has an invalid row/column")
        continue
    if cell in cells:
        fail(f"{bed_relative}:{number} shares its ward layout cell with another bed")
    cells.add(cell)
    if row["bed_type_uuid"] == inpatient_type:
        if row["ward_uuid"] not in ward_specs or not room or room.get("Parent") != row["ward_uuid"] or "Inpatient Room" not in owner_tags(room):
            fail(f"{bed_relative}:{number} does not map an inpatient bed to a room in its ward")
    elif row["bed_type_uuid"] == cot_type:
        if row["ward_uuid"] != nursery_uuid or row["room_uuid"]:
            fail(f"{bed_relative}:{number} does not map a roomless cot to the nursery")
    else:
        fail(f"{bed_relative}:{number} has unknown bed type {row['bed_type_uuid']!r}")
    if not ward or ward.get("Void/Retire"):
        fail(f"{bed_relative}:{number} references an undeclared ward {row['ward_uuid']!r}")

if sum(row["bed_type_uuid"] == inpatient_type for row in hospital_beds) != 100:
    fail("Egyptian hospital inventory must contain exactly 100 inpatient beds")
if sum(row["bed_type_uuid"] == cot_type for row in hospital_beds) != 6:
    fail("Egyptian hospital inventory must contain exactly six nursery cots")

# Liquibase validates changelogs against its XSD, which admits preConditions
# only before every other changeSet child except validCheckSum. One misplaced
# element aborts the whole file (Initializer's aborts the Spring refresh).
LIQUIBASE_NS = "{http://www.liquibase.org/xml/ns/dbchangelog}"
changelog_paths = [
    ROOT / hospital_root / "liquibase.xml",
    *sorted((ROOT / "platform").glob("openmrs-module-*/api/src/main/resources/liquibase*.xml")),
]
for changelog in changelog_paths:
    for changeset in ET.parse(changelog).getroot().iter(f"{LIQUIBASE_NS}changeSet"):
        children = [child.tag.removeprefix(LIQUIBASE_NS) for child in changeset]
        if "preConditions" in children:
            before = [tag for tag in children[: children.index("preConditions")] if tag != "validCheckSum"]
            if before:
                fail(
                    f"{changelog.relative_to(ROOT)} changeSet {changeset.get('id')} "
                    f"places {', '.join(before)} before preConditions"
                )
for changeset in ET.parse(ROOT / hospital_root / "liquibase.xml").getroot().iter(f"{LIQUIBASE_NS}changeSet"):
    body = ET.tostring(changeset, encoding="unicode")
    if re.search(r"\b(INSERT\s+(IGNORE\s+)?INTO|UPDATE|DELETE\s+FROM)\s+(bed|bed_type|bed_location_map)\b", body, re.I) or any(
        load.get("tableName") in {"bed", "bed_type", "bed_location_map"} for load in changeset.iter(f"{LIQUIBASE_NS}loadData")
    ):
        fail(f"{hospital_root}/liquibase.xml changeSet {changeset.get('id')} writes beds; the beds domain owns them")

# Initializer runs its Liquibase domain before its location-tag, attribute-type
# and location domains, and modules run their changelogs before Initializer.
# On an empty database a precondition can therefore only see rows an earlier
# changeset of this changelog or a module changelog created.
module_changelog_text = "\n".join(
    path.read_text(encoding="utf-8")
    for path in sorted((ROOT / "platform").glob("openmrs-module-*/api/src/main/resources/liquibase*.xml"))
)
earlier_text = ""
for changeset in ET.parse(ROOT / hospital_root / "liquibase.xml").getroot().iter(f"{LIQUIBASE_NS}changeSet"):
    preconditions = changeset.find(f"{LIQUIBASE_NS}preConditions")
    checks = [] if preconditions is None else [
        check.text or "" for check in preconditions.iter(f"{LIQUIBASE_NS}sqlCheck")
    ]
    for check in checks:
        table = re.search(r"FROM\s+(location_tag|location_attribute_type|location)\b", check, re.I)
        if not table:
            continue
        for identity in re.findall(r"(?:uuid|name)\s*(?:=|IN\s*\()\s*([^)]*)", check, re.I):
            for literal in re.findall(r"'([^']+)'", identity):
                created = any(
                    f"INSERT INTO {table.group(1)}" in source and literal in source
                    for source in (earlier_text, module_changelog_text)
                ) or (table.group(1) == "location" and literal in earlier_text)
                if not created:
                    fail(
                        f"{hospital_root}/liquibase.xml changeSet {changeset.get('id')} requires "
                        f"{table.group(1)} {literal!r}, which only a later Initializer domain creates"
                    )
    earlier_text += ET.tostring(changeset, encoding="unicode")

# The order form offers only Service Location departments (HIS-0020 D237):
# laboratory and radiology exist, and no room, bed place or station is one.
for department in ("Laboratory", "Radiology"):
    declared = [row for row in owner_rows if row.get("Name") == department and not row.get("Void/Retire")]
    if len(declared) != 1 or "Service Location" not in owner_tags(declared[0]) or not declared[0].get(arabic_header):
        fail(f"{owner_relative} must declare one {department} Service Location with an Arabic name")
for row in owner_rows:
    if "Service Location" in owner_tags(row) and owner_tags(row) & {"Inpatient Room", "Inpatient Suite", "Dialysis Station"}:
        fail(f"{owner_relative} marks room or station {row.get('Uuid')} as a Service Location")

try:
    outpatient = next(
        row
        for row in owner_rows
        if row.get("Uuid") == "44c3efb0-2583-4c80-a79e-1f756a03c0a1"
    )
    expected_outpatient_tags = {
        "Tag|Login Location",
        "Tag|Facility Location",
        "Tag|Queue Location",
        "Tag|Appointment Location",
    }
    active_outpatient_tags = {
        field for field in expected_outpatient_tags if outpatient.get(field) == "TRUE"
    }
    if (
        outpatient.get("Void/Retire")
        or outpatient.get("Name") != "Outpatient Clinic"
        or outpatient.get("Parent") != reference_root_uuid
        or active_outpatient_tags != expected_outpatient_tags
    ):
        fail("native Outpatient Clinic identity, parent or workflow tags differ")
except StopIteration:
    fail(f"{owner_relative} does not declare the Outpatient Clinic")

# Registration records the Egyptian National ID (HIS-0020 D238 amendment 4):
# one shared-base identifier type, 14 digits starting with 2 or 3, unique,
# optional, and offered by every O3 registration configuration.
national_id_uuid = "6d2a8b4f-1e3c-4a7d-9b5e-2f8c0d4e7a61"
identifier_types_path = (
    ROOT / "platform/openmrs-content-referenceapplication-demo/configuration/backend_configuration/"
    "patientidentifiertypes/patientidentifiertypes-core_demo.csv"
)
with identifier_types_path.open(encoding="utf-8-sig", newline="") as handle:
    national_id = next((row for row in csv.DictReader(handle) if row.get("Uuid") == national_id_uuid), None)
if not national_id or (
    national_id.get("Name"), national_id.get("Format"), national_id.get("Required"), national_id.get("Uniqueness behavior")
) != ("National ID", "^[23][0-9]{13}$", "FALSE", "UNIQUE"):
    fail("the shared base must seed the Egyptian National ID identifier type")
for frontend_path in sorted((ROOT / "ozone/ozone/distro/configs/openmrs/frontend_config").glob("ozone-frontend-config*.json")):
    registration = json.loads(frontend_path.read_text(encoding="utf-8")).get("@openmrs/esm-patient-registration-app", {})
    if national_id_uuid not in registration.get("defaultPatientIdentifierTypes", []):
        fail(f"{frontend_path.name}: O3 registration does not offer the National ID")

outpatient_uuid = "44c3efb0-2583-4c80-a79e-1f756a03c0a1"
if any(
    row.get("ward_uuid") == outpatient_uuid or row.get("room_uuid") == outpatient_uuid
    for row in hospital_beds
):
    fail("general Outpatient Clinic must not own an inpatient bed or room mapping")

outpatient_services_relative = (
    "ozone/ozone/distro/configs/openmrs/initializer_config/"
    "appointmentservicedefinitions/outpatient-services.csv"
)
outpatient_services = read_inventory(
    outpatient_services_relative,
    {
        "Uuid",
        "Void/Retire",
        "Name",
        "Description",
        "Duration",
        "Start Time",
        "End Time",
        "Max Load",
        "Speciality",
        "Location",
        "Label Colour",
        "_order:3000",
    },
)
expected_outpatient_services = {
    "7ba3aa21-cc56-47ca-bb4d-a60549f666c0": ("General Medicine service", "#feecae"),
    "1ef43565-9c96-4f58-bfd2-c864c7cedac1": ("Outpatient Department", "#defbe6"),
    "4ec5c4fe-cfe0-48ff-9e4d-2f201078feae": ("Rehabilitation service", "#9ef0f0"),
}
if len(outpatient_services) != len(expected_outpatient_services):
    fail("general outpatient override must contain exactly three retained services")
for row in outpatient_services:
    expected = expected_outpatient_services.get(row.get("Uuid"))
    if expected is None:
        fail(f"general outpatient override contains unknown service {row.get('Uuid')!r}")
        continue
    if (
        row.get("Void/Retire")
        or row.get("Name") != expected[0]
        or row.get("Speciality") != "9f2a8cd0-32c6-4844-8df7-1ac9c4d79943"
        or row.get("Location") != outpatient_uuid
        or row.get("Label Colour") != expected[1]
        or any(row.get(field) for field in ("Description", "Duration", "Start Time", "End Time", "Max Load"))
    ):
        fail(f"general outpatient service override differs for {row.get('Uuid')!r}")

queue_relative = (
    "platform/openmrs-content-referenceapplication-demo/configuration/"
    "backend_configuration/queues/queues-core_demo.csv"
)
try:
    with (ROOT / queue_relative).open(encoding="utf-8-sig", newline="") as handle:
        outpatient_queues = [
            row
            for row in csv.DictReader(handle)
            if row.get("Location") == outpatient_uuid and not row.get("Void/Retire")
        ]
    if {(row.get("UUID"), row.get("Name")) for row in outpatient_queues} != {
        ("d692a223-e140-11ee-bad2-0242ac120002", "Outpatient Triage"),
        ("13b656d3-e141-11ee-bad2-0242ac120002", "Outpatient Consultation"),
    }:
        fail("general Outpatient Clinic queue ownership differs")
except (OSError, csv.Error) as exc:
    fail(f"{queue_relative}: {exc}")

superset = ROOT / "ozone/ozone/distro/configs/superset/assets"
required_superset_markers = {
    "metadata.yaml": "version: 1.0.0",
    "dashboards/Sample_Dashboard_1_General_2.yaml": "SEKMET Clinical Operations",
    "dashboards/Sample_Dashboard_2_Diagnoses_3.yaml": "SEKMET Diagnosis Overview",
    "charts/Total_sales_today_9.yaml": 'symbol: EGP',
}
for relative, marker in required_superset_markers.items():
    if marker not in (superset / relative).read_text(encoding="utf-8"):
        fail(f"Superset seed {relative} is missing {marker!r}")
sales_chart = (superset / "charts/Total_sales_today_9.yaml").read_text(encoding="utf-8")
if '"symbol":"EGP"' not in sales_chart:
    fail("Superset sales chart query_context still uses a non-EGP currency")

archive = ROOT / "source-material/import-history/seed-data-v1"
manifest = archive / "manifest.sha256"
if manifest.is_file():
    for number, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            expected, relative = line.split("  ", 1)
            payload = (archive / relative).read_bytes()
        except (ValueError, OSError) as exc:
            fail(f"V1 seed archive manifest line {number}: {exc}")
            continue
        actual = hashlib.sha256(payload).hexdigest()
        if actual != expected:
            fail(f"V1 seed archive checksum mismatch: {relative}")

runtime_verifier = text("tools/verify-egypt-v2-runtime.sh")
for marker in (
    "EGYPT_V2_RUNTIME=PASS",
    "EIP_QUEUE_OBSERVATION=NONEMPTY",
    "verify-egypt-v2-senaite.py",
    "services_unchanged=true",
):
    if marker not in runtime_verifier:
        fail(f"Egyptian V2 runtime verifier is missing {marker!r}")
seed_snapshot_verifier = runtime_verifier.split("seed_snapshot() {", 1)[-1].split("wait_for_seed()", 1)[0]
completeness_verifier = runtime_verifier.split('completeness="$(mysql_query "', 1)[-1].split("attempts=1", 1)[0]
if "(SELECT COUNT(*) FROM patient WHERE voided=0)" in seed_snapshot_verifier or "(SELECT COUNT(*) FROM patient WHERE voided=0)" in completeness_verifier:
    fail("Egyptian V2 runtime verifier conflates the retained patient population with the demo cohort")
if '[ "$odoo_patients" = "$TARGET" ]' in runtime_verifier:
    fail("Egyptian V2 runtime verifier requires all retained Odoo patients to equal the demo target")
senaite_verifier = text("tools/verify-egypt-v2-senaite.py")
if 'physical["Client"] <= target' in senaite_verifier:
    fail("Egyptian V2 SENAITE verifier treats the demo target as an upper bound on retained clients")
for retired in ("tools/reseed-egypt-v2.sh", "tools/reseed-egypt-v2"):
    if (ROOT / retired).exists():
        fail(f"retired destructive retained-state reseed remains: {retired}")

# HIS-0028: the native emergency department must stay outside outpatient
# pre-payment, rank the three native acuity levels, keep one visit per hospital
# attendance and own exactly one disposition file.
ED_CONFIG = "ozone/ozone/distro/configs/openmrs/initializer_config"
ED_LOCATION = "777f4cee-5f9f-4c03-be6a-024cfb62c716"
ED_SERVICE = "44748e3f-b6cc-4b47-9189-5286cbb89e64"
ED_CONSULTATION = "7458d290-7f96-4441-b347-ab8f38f859ad"
ED_ONLY_DISPOSITIONS = {
    "903856fa-d158-4f96-b5b5-e7a0154a91d7",
    "41ce6529-9a47-45fc-85e8-3edbb81d5b71",
    "158bca45-f270-4c64-8b18-fa9bd5c26892",
    "94d1d6d3-501c-4563-ba49-b4de0596a8ac",
}
NATIVE_DISPOSITIONS = {
    "66de7f60-b73a-11e2-9e96-0800200c9a66": "ADMIT",
    "8297651b-4046-11ef-ba6a-0242ac120002": "TRANSFER",
    "12129630-b698-11e2-9e96-0800200c9a66": "DISCHARGE",
}


def deployed_gp_files() -> list[Path]:
    """Initializer global-property files the Ozone distro actually deploys."""
    distro_pom = text("ozone/ozone/distro/pom.xml")
    excluded = [pattern.split("/")[-1].rstrip("*") for pattern in re.findall(r"<exclude>([^<]+)</exclude>", distro_pom)]
    content = sorted(
        ROOT.glob("platform/openmrs-content-referenceapplication*/configuration/backend_configuration/globalproperties/*.xml")
    )
    deployed = [path for path in content if not any(path.name.startswith(prefix) for prefix in excluded if prefix)]
    return deployed + sorted(ROOT.glob("ozone/ozone/distro/configs/openmrs/initializer_config/globalproperties/*.xml"))


def deployed_gp_values() -> dict[str, list[tuple[str, str]]]:
    values: dict[str, list[tuple[str, str]]] = {}
    for gp_path in deployed_gp_files():
        for prop in ET.parse(gp_path).getroot().iter("globalProperty"):
            values.setdefault(prop.findtext("property") or "", []).append(
                (str(gp_path.relative_to(ROOT)), prop.findtext("value") or "")
            )
    return values


def ed_rows(relative: str) -> list[dict[str, str]]:
    path = ROOT / relative
    if not path.is_file():
        fail(f"HIS-0028 emergency metadata is missing: {relative}")
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


ed_locations = [
    row
    for row in ed_rows(owner_relative)
    if row.get("Uuid") == ED_LOCATION
]
if len(ed_locations) != 1:
    fail("HIS-0028 Emergency Department Location must be declared exactly once")
else:
    ed_location = ed_locations[0]
    if (ed_location.get("Tag|Visit Location") or "").upper() == "TRUE":
        fail("HIS-0028 Emergency Department must not be a Visit Location (one visit per hospital attendance)")
    if (ed_location.get("Tag|Queue Location") or "").upper() != "TRUE":
        fail("HIS-0028 Emergency Department must be a Queue Location")
    if not re.search(r"[\u0600-\u06FF]", ed_location.get("Attribute|1d61cab9-ebec-453f-b825-972098ab4272") or ""):
        fail("HIS-0028 Emergency Department lacks its required Arabic location name")

service_sets = {row.get("Uuid"): row for row in ed_rows(f"{ED_CONFIG}/concepts/outpatient-specialty-consultations.csv")}
queue_services = (service_sets.get("a8f3f64a-11d5-4a09-b0fb-c8118fa349f3") or {}).get("Members", "").split(";")
consultation_services = (service_sets.get("2f4b9a7e-3c1d-4e58-9b6a-8d5c7e1a4f30") or {}).get("Members", "").split(";")
if ED_SERVICE not in queue_services:
    fail("HIS-0028 Emergency care must be a member of the queue Service set")
if ED_SERVICE in consultation_services or ED_CONSULTATION in consultation_services:
    fail("HIS-0028 emergency services must stay outside the D194 pre-paid consultation set")

ed_queues = ed_rows(f"{ED_CONFIG}/queues/emergency-department.csv")
if sorted(row.get("UUID") for row in ed_queues) != sorted(
    ["20a52d21-1e9e-480e-bf37-3c005cb40df0", "9dbfe216-eb62-43dd-9e1f-03f5add97016"]
):
    fail("HIS-0028 must declare exactly the Emergency Triage and Emergency Treatment queues")
for row in ed_queues:
    if row.get("Location") != ED_LOCATION:
        fail(f"HIS-0028 emergency queue is not at the Emergency Department: {row.get('UUID')}")
    if row.get("Priority Concept Set"):
        fail(f"HIS-0028 emergency queue must use the native global priority set: {row.get('UUID')}")

sort_weight = {key: owners[-1][1] for key, owners in deployed_gp_values().items()}
if sort_weight.get("queue.sortWeightGenerator") != "basicPrioritySortWeightGenerator":
    fail("HIS-0028 queue.sortWeightGenerator must rank every native priority level")

# BasicPrioritySortWeightGenerator ranks by the priority set's stored member
# order. The OCL import stores no order for the native Priority set (all
# sort weights tie), so the global set must be an explicitly ordered set,
# least urgent first, named by the single GP owner (HIS-0028 D15).
ED_PRIORITY_ORDER_SET = "e6a6ca09-e43a-416e-80f9-a7c254b81aa1"
NATIVE_PRIORITIES_LEAST_URGENT_FIRST = [
    "f4620bfa-3625-4883-bd3f-84c2cce14470",
    "dc3492ef-24a5-4fd9-b58d-4fd2acf7071f",
    "04f6f7e0-e3cb-4e13-a133-4479f759574e",
]
priority_gp_values = [value for _, value in deployed_gp_values().get("queue.priorityConceptSetName", [])]
if priority_gp_values != [ED_PRIORITY_ORDER_SET]:
    fail(f"HIS-0028 queue.priorityConceptSetName must have one owner naming the ordered set: {priority_gp_values}")
ordered_sets = {
    row.get("Uuid"): row
    for row in ed_rows(f"{ED_CONFIG}/concepts/emergency-department.csv")
}
if (ordered_sets.get(ED_PRIORITY_ORDER_SET) or {}).get("Members", "").split(";") != NATIVE_PRIORITIES_LEAST_URGENT_FIRST:
    fail("HIS-0028 the queue priority order set must list Not Urgent, Urgent, Emergency in that order")

disposition_files = sorted((ROOT / ED_CONFIG / "dispositions").glob("*.json"))
if [path.name for path in disposition_files] != ["sekmet-dispositions.json"]:
    fail("HIS-0028 the SRX content layer must own exactly one sekmet-dispositions.json")
else:
    dispositions = {entry.get("uuid"): entry for entry in json.loads(disposition_files[0].read_text(encoding="utf-8"))}
    for disposition_uuid, disposition_type in NATIVE_DISPOSITIONS.items():
        if (dispositions.get(disposition_uuid) or {}).get("type") != disposition_type:
            fail(f"HIS-0028 native {disposition_type} disposition must be restated unchanged")
    for disposition_uuid in ED_ONLY_DISPOSITIONS:
        if disposition_uuid not in dispositions:
            fail(f"HIS-0028 emergency disposition is missing: {disposition_uuid}")
        elif dispositions[disposition_uuid].get("type") is not None:
            fail(f"HIS-0028 emergency-only disposition must be untyped: {disposition_uuid}")
if "OMRS_EXTRA_INITIALIZER_EXCLUDE_DISPOSITIONS: dispositionConfig.json" not in text(
    "ozone/ozone-docker-compose/docker-compose-openmrs.yml"
):
    fail("HIS-0028 the vendored demo dispositionConfig.json must be excluded through the native Initializer property")

# One Initializer owner per Location row. Initializer re-applies a locations
# file only when its own checksum changes, so a second file overriding the same
# rows is order-dependent: changing the first file re-applies it without the
# override and silently undoes the override (HIS-0028).
location_owner_files = sorted(
    list(ROOT.glob("platform/openmrs-content-referenceapplication*/configuration/backend_configuration/locations/*.csv"))
    + list(ROOT.glob("ozone/ozone/distro/configs/openmrs/initializer_config/locations/*.csv"))
)
location_uuid_owners: dict[str, list[str]] = {}
for owner_path in location_owner_files:
    with owner_path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            location_uuid = (row.get("Uuid") or "").strip()
            if location_uuid:
                location_uuid_owners.setdefault(location_uuid, []).append(str(owner_path.relative_to(ROOT)))
shared_location_rows = {key: value for key, value in location_uuid_owners.items() if len(value) > 1}
if shared_location_rows:
    fail(
        "Initializer Location rows must have one owning file; shared: "
        f"{len(shared_location_rows)} UUIDs, e.g. {sorted(shared_location_rows.items())[0]}"
    )

# One Initializer owner per global property. Initializer re-applies a file only
# when its own checksum changes, so the same key in two files is order-dependent
# and a later edit to one file silently reverts the other (HIS-0028 D15).
# The distro excludes some upstream files (ozone/ozone/distro/pom.xml), so only
# deployed files count: an excluded file owns nothing at runtime.
shared_gp_keys = {key: owners for key, owners in deployed_gp_values().items() if len(owners) > 1}
# The cause-of-death question feeds O3's mark-deceased flow and the deceased
# banner; its coded answers come from the OCL DeathCause content (HIS-0028 D16).
if [value for _, value in deployed_gp_values().get("concept.causeOfDeath", [])] != ["9272a14b-7260-4353-9e5b-5787b5dead9d"]:
    fail("concept.causeOfDeath must be owned by one deployed file naming the OCL Cause of death question")
if shared_gp_keys:
    fail(f"Initializer global properties must have one owning file; shared: {sorted(shared_gp_keys)}")

# One hospital tariff prices every service (HIS-0020 D238). Odoo's native
# pricelist is the only price owner: service products carry no list price, each
# has exactly one positive tariff item, every bed type and imaging orderable is
# billable, and the seed is create-only (NO_UPDATE) so staff price edits made in
# the running system survive later seeds. Each row prices its service's product
# template: Odoo's basic pricelist grid requires the template, so a variant rule
# shows no product and cannot be saved by staff.
odoo_root = ROOT / "ozone/ozone/distro/configs/odoo/initializer_config"
tariff_pricelist = "init.product_pricelist_hospital_tariff"
service_files = ("consultations", "procedures", "lab_tests", "medical_supplies", "bed_days", "imaging", "referrals")
service_products = {}
for name in service_files:
    path = odoo_root / "product_variant" / f"{name}.csv"
    if not path.exists():
        fail(f"service product file is missing: product_variant/{name}.csv")
        continue
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            service_products[row["id"]] = row
            if float(row.get("lst_price") or 0) != 0:
                fail(f"service product {row['id']} carries its own price; the hospital tariff owns it")
tariff_path = odoo_root / "hospital_tariff/hospital-tariff.csv"
tariff_rows = []
if tariff_path.exists():
    with tariff_path.open(encoding="utf-8-sig", newline="") as handle:
        tariff_rows = list(csv.DictReader(handle))
else:
    fail("hospital tariff is missing: hospital_tariff/hospital-tariff.csv")
priced = {}
template_suffix = "_product_template"
for row in tariff_rows:
    template = row.get("product_tmpl_id/id") or ""
    product = template[: -len(template_suffix)] if template.endswith(template_suffix) else template
    if row.get("applied_on") != "Product" or not template.endswith(template_suffix) or row.get("product_id/id"):
        fail(f"tariff row {row.get('id')} must price a product template (applied_on Product, product_tmpl_id/id)")
    if row.get("pricelist_id/id") != tariff_pricelist:
        fail(f"tariff row {row.get('id')} is not on {tariff_pricelist}")
    if float(row.get("fixed_price") or 0) <= 0:
        fail(f"tariff row {row.get('id')} has no positive price")
    priced[product] = priced.get(product, 0) + 1
for product in service_products:
    if priced.get(product) != 1:
        fail(f"service product {product} needs exactly one tariff price, found {priced.get(product, 0)}")
for product in priced:
    if product not in service_products:
        fail(f"tariff prices an unknown service product {product}")
for bed_type in hospital_bed_types:
    product = service_products.get(f"init.{bed_type.get('uuid')}")
    if not product or product.get("uom_id/id") != "uom.product_uom_day":
        fail(f"bed type {bed_type.get('uuid')} needs one Day service product")
# Everything O3 offers for ordering has one tariff price (HIS-0020 D238
# amendment 4). Each order type O3 lists must offer a bounded orderable set,
# because an empty set offers every concept of its class, unpriced. Lab tests
# are the members of the official base "Tests Orderability" set, which names
# its members.
concept_rows = {}
for path in sorted((ROOT / "ozone/ozone/distro/configs/openmrs/initializer_config/concepts").glob("*.csv")):
    if path.name == "concepts-egyptian-drugs.csv":
        continue
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            concept_rows[row.get("Uuid")] = row
for frontend_path in sorted((ROOT / "ozone/ozone/distro/configs/openmrs/frontend_config").glob("ozone-frontend-config*.json")):
    order_types = json.loads(frontend_path.read_text(encoding="utf-8")).get("@openmrs/esm-patient-orders-app", {}).get("orderTypes", [])
    for order_type in order_types:
        label = order_type.get("label")
        sets = order_type.get("orderableConceptSets") or []
        if not sets:
            fail(f"{frontend_path.name}: O3 {label} offers every concept of its class; it needs a priced orderable set")
        for set_uuid in sets:
            members = [m for m in ((concept_rows.get(set_uuid) or {}).get("Members") or "").split(";") if m]
            if not members:
                fail(f"{frontend_path.name}: O3 {label} orderable set {set_uuid} is not seeded with members")
            for member in members:
                if f"init.{member}" not in service_products or priced.get(f"init.{member}") != 1:
                    fail(f"O3 {label} orderable {member} has no priced Odoo product")
lab_set_path = ROOT / "platform/openmrs-content-referenceapplication-demo/configuration/backend_configuration/concepts/convsets-core_demo.csv"
with lab_set_path.open(encoding="utf-8-sig", newline="") as handle:
    lab_set = next((row for row in csv.DictReader(handle) if row.get("Uuid") == "1748a953-d12e-4be1-914c-f6b096c6cdef"), {})
lab_names = {
    (row.get("name") or "").strip().lower()
    for row in service_products.values()
    if row.get("categ_id/id") == "init.categ_services_lab_test_orders"
}
for member in [m.strip() for m in (lab_set.get("Members") or "").split(";") if m.strip()]:
    if member.lower() not in lab_names:
        fail(f"lab orderable {member!r} has no priced Odoo product")
loaders = json.loads((odoo_root / "initializer_config.json").read_text(encoding="utf-8"))["models"]
if not any(
    model.get("model_name") == "product.pricelist.item"
    and model.get("folder") == "hospital_tariff"
    and model.get("field_rules")
    == {"fixed_price": "NO_UPDATE", "percent_price": "NO_UPDATE", "price_surcharge": "NO_UPDATE"}
    for model in loaders
):
    fail("the hospital tariff loader must be create-only for every price field (NO_UPDATE)")
# Patient pricelists derive from the tariff through rules with stable IDs, and
# the pricelist files carry no rules of their own (an import only appends them).
for name in ("discounted", "insured"):
    with (odoo_root / "pricelist" / f"{name}.csv").open(encoding="utf-8-sig", newline="") as handle:
        if any(column.startswith("item_ids") for column in next(csv.reader(handle))):
            fail(f"pricelist/{name}.csv must not define rules; hospital_tariff/derived-pricelists.csv owns them")
derived_path = odoo_root / "hospital_tariff/derived-pricelists.csv"
derived = []
if derived_path.exists():
    with derived_path.open(encoding="utf-8-sig", newline="") as handle:
        derived = list(csv.DictReader(handle))
else:
    fail("derived pricelist rules are missing: hospital_tariff/derived-pricelists.csv")
for row in derived:
    if not row.get("id", "").startswith("init.") or row.get("base") != "Other Pricelist" or row.get("base_pricelist_id/id") != tariff_pricelist:
        fail(f"derived pricelist rule {row.get('id')} must have a stable ID and derive from the hospital tariff")
for pricelist in ("init.product_pricelist_discounted", "init.product_pricelist_insured_patients"):
    if not any(r.get("pricelist_id/id") == pricelist and r.get("applied_on") == "All Products" for r in derived):
        fail(f"{pricelist} needs an All Products rule so no service falls back to a product list price")

if ERRORS:
    for error in ERRORS:
        print(f"SEED_DATA_FAIL: {error}", file=sys.stderr)
    raise SystemExit(1)

print("SEED_DATA=PASS dataset=egypt-v2 archive=verified")
