#!/usr/bin/env python3
"""Check the durable hospital-finance contract against executable owners."""

from __future__ import annotations

import ast
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parent.parent
CONTRACT = ROOT / "contracts/hospital-finance.yaml"
INVENTORY = ROOT / "contracts/hospital-finance-inventory.json"

EXPECTED_OUTCOMES = {
    "B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08", "B09", "B10", "B10B", "B11", "B12",
    "S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09", "S10", "S11", "S12", "S13", "S14",
    "S15", "S16", "S17", "S18", "S19",
}
EXPECTED_OUTCOME_STATES = {
    "reprove": {"B02", "B10"},
    "implement-and-prove": {"B07", "B08", "B12", "S03", "S08", "S11", "S12", "S17"},
}
EXPECTED_ROLES = {
    "Billing Cashier", "Finance Officer", "Pharmacist", "Storekeeper", "Inventory Manager", "Procurement Officer"
}
EXPECTED_LOCATIONS = {
    "7f65d926-57d6-4402-ae10-a5b3bcbf7986": "PHARM/Stock",
    "19dbe2c0-289d-11ed-bdcb-507b9dea1806": "WAREH/Stock",
    "ba685651-ed3b-4e63-9b35-78893060758a": "WH/Stock/Wards/Inpatient Ward",
    "184ac7d9-225a-41f8-bac7-c87b1327e1b0": "WH/Stock/Wards/Ward 1",
    "5a7f3c53-6bb4-448b-a966-5e65b397b9f3": "WH/Stock/Wards/Ward 2",
    "2272b8cd-b690-4878-a50c-40d22235b3f3": "WH/Stock/Wards/Ward 3",
}
EXPECTED_ORDERING_LOCATIONS = {
    "ff91c17c-9371-4019-ba77-0e1f7c1f956d": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Adult ICU
    "1ce1b7d4-c865-4178-82b0-5932e51503d6": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Community Outreach
    "777f4cee-5f9f-4c03-be6a-024cfb62c716": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Emergency Department
    "9ef82f51-4f01-4788-a1d4-8fc0dec31c25": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Hemodialysis Unit
    "bb3fb87e-9059-4f92-b8cd-f0ddb33c5cac": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Medicine Ward
    "6ac0b415-8241-41e3-9c1e-bbd82f053174": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Newborn Nursery
    "5e6433f6-f75e-41cc-96a7-70f5e431c46b": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Obstetrics and Gynecology Ward
    "44c3efb0-2583-4c80-a79e-1f756a03c0a1": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Outpatient Clinic
    "2edb38e5-0572-48bc-a9d8-8dfc9a8447cc": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Pediatrics Ward
    "b962c31a-a961-480f-a476-ceff228fa17d": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Surgery and Orthopedics Ward
    "3e5a9d64-adf4-4bd7-87ba-75a78a855c09": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Internal Medicine Clinic
    "47320ed7-a824-473e-8ee5-f6f8e76b6b99": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # General Surgery Clinic
    "4748e470-9bb1-41cc-8968-143ab8f3c219": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Pediatrics Clinic
    "93065319-2c6c-47aa-8dfe-6647c4a86ee6": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Obstetrics and Gynecology Clinic
    "929355ba-3cb5-4f5a-90d3-6808ec8b72c5": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Orthopedics Clinic
    "1fdd5d1e-f175-4663-a446-0003e4de6b14": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Cardiology Clinic
    "6d64b86d-0ba8-4355-927f-43b766ce42fa": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # ENT Clinic
    "45897c32-f2db-4410-a806-8b296f010f55": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Ophthalmology Clinic
    "ed9a25fd-7a69-41c9-ba9c-9831607ab6a2": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Dermatology Clinic
    "d57bcdec-8260-41ec-b157-e71c949e2b2e": "7f65d926-57d6-4402-ae10-a5b3bcbf7986",  # Dental Clinic
}
EXPECTED_ROLE_XML_IDS = {
    "group_srx_billing_cashier": "Billing Cashier",
    "group_srx_finance_officer": "Finance Officer",
    "group_srx_pharmacist": "Pharmacist",
    "group_srx_storekeeper": "Storekeeper",
    "group_srx_inventory_manager": "Inventory Manager",
    "group_srx_procurement_officer": "Procurement Officer",
}
EXPECTED_STOCK_LOCATION_READ_RULE = (
    "['|', '|', ('srx_openmrs_location_uuid', '!=', False), "
    "('id', 'child_of', user.groups_id.srx_stock_location_ids.ids), "
    "('id', 'parent_of', user.groups_id.srx_stock_location_ids.ids)]"
)
EXPECTED_STOCK_LOCATION_MUTATION_RULE = (
    "[('id', 'child_of', user.groups_id.srx_stock_location_ids.ids)]"
)
EXPECTED_STOCK_LOCATION_CONTRACT_RULE = (
    "Stock-location reads include assigned descendants, required hierarchy ancestors and existing "
    "mapped clinical locations; ancestor visibility grants no mutation."
)
EXPECTED_CONCEPT_MAPPING_PATH = (
    "ozone/ozone/distro/configs/odoo/initializer_config/product_variant/"
    "zz_drug_concept_mappings_v2.csv"
)
EXPECTED_CONCEPT_MAPPINGS = [
    {
        "id": "init.d63618a1-258b-40e2-b46a-50130d9a4573",
        "x_concept_source": "https://cielterminology.org",
        "x_concept_code": "71137",
        "x_drug_strength": "2.5mg",
    },
    {
        "id": "init.e1a092b6-10f6-438e-aa6d-2b0d1059403e",
        "x_concept_source": "https://cielterminology.org",
        "x_concept_code": "73041",
        "x_drug_strength": "2g",
    },
]
EXPECTED_OCCUPANCY_UPSERT_FIELDS = [
    "operation", "resource_type", "resource_uuid", "revision", "patient_uuid",
    "encounter_uuid", "visit_uuid", "bed_uuid", "bed_type_uuid",
    "ward_location_uuid", "room_location_uuid", "start_datetime", "end_datetime",
    "voided", "company_location_uuid", "company_id", "digest",
]
EXPECTED_OCCUPANCY_RESPONSE_FIELDS = [
    "disposition", "resource_uuid", "received_revision", "received_digest",
    "stored_revision", "stored_digest", "occupancy_id", "sale_line_id",
    "adjustment_id",
]


RELEASE_GATE = ROOT / "deploy/srx-compose.sh"
RELEASE_GATE_TEST = ROOT / "tools/test-release-state.py"
GATE_VERSION_PINS = {
    "finance": "erp/srx-addons/srx_hospital_finance/__manifest__.py",
    "claims": "erp/srx-addons/srx_hospital_claims/__manifest__.py",
}


def manifest_version(relative: str) -> str | None:
    path = ROOT / relative
    if not path.is_file():
        return None
    match = re.search(r'"version"\s*:\s*"([^"]+)"', path.read_text(encoding="utf-8"))
    return match.group(1) if match else None


def release_gate_version_pin_failures() -> list[str]:
    """The odoo-state-readback gate pins each addon version literally.

    A pin that lags its manifest fails the gate after activation, so the
    release is already live and broken before anyone learns the two disagree.
    Comparison here keeps that class of drift out of a deployment cycle.
    """
    failures: list[str] = []
    if not RELEASE_GATE.is_file():
        return [f"release gate is absent: {RELEASE_GATE.relative_to(ROOT)}"]
    sources = {"deploy/srx-compose.sh": RELEASE_GATE.read_text(encoding="utf-8")}
    if RELEASE_GATE_TEST.is_file():
        # The gate's own test mirrors the literal, so it drifts as a third copy.
        sources["tools/test-release-state.py"] = RELEASE_GATE_TEST.read_text(encoding="utf-8")
    for symbol, relative in GATE_VERSION_PINS.items():
        declared = manifest_version(relative)
        if declared is None:
            failures.append(f"addon manifest is absent or has no version: {relative}")
            continue
        for origin, text in sources.items():
            pins = set(re.findall(rf"{symbol}\.latest_version != \\?\"([^\"\\]+)", text))
            if not pins:
                failures.append(
                    f"{origin} no longer pins the {symbol} addon version; "
                    f"the odoo-state-readback gate must keep asserting it"
                )
                continue
            for pin in sorted(pins):
                if pin != declared:
                    failures.append(
                        f"{origin} pins {symbol} addon {pin} but "
                        f"{relative} declares {declared}; odoo-state-readback would fail after activation"
                    )
    return failures


def model_import_order_failures(addon_root):
    """An Odoo model file may extend an addon model only after the file that
    defines it is imported; otherwise the registry fails to load (HIS-0020 D218)."""
    import re
    models = addon_root / "models"
    order = re.findall(r"^from \. import (\w+)$", (models / "__init__.py").read_text(encoding="utf-8"), re.M)
    defined = {}
    for position, module in enumerate(order):
        for name in re.findall(r'^\s+_name = "([\w.]+)"', (models / f"{module}.py").read_text(encoding="utf-8"), re.M):
            defined.setdefault(name, position)
    failures = []
    for position, module in enumerate(order):
        for name in re.findall(r'^\s+_inherit = "([\w.]+)"', (models / f"{module}.py").read_text(encoding="utf-8"), re.M):
            if name in defined and defined[name] > position:
                failures.append(f"models/{module}.py extends {name} before models/{order[defined[name]]}.py defines it")
    return failures


def main() -> int:
    failures: list[str] = []
    try:
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(f"HOSPITAL_FINANCE_CONTRACT=FAIL unable to read contract: {error}", file=sys.stderr)
        return 1

    try:
        inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(f"HOSPITAL_FINANCE_CONTRACT=FAIL unable to read inventory: {error}", file=sys.stderr)
        return 1

    if inventory.get("schemaVersion") != 1:
        failures.append("inventory schemaVersion must be 1")
    if inventory.get("contract") != "srx-hospital-finance-inventory":
        failures.append("inventory must declare the srx-hospital-finance-inventory contract")
    if inventory.get("boundaryContract") != "contracts/hospital-finance.yaml":
        failures.append("inventory must bind the protected hospital finance contract")

    if contract.get("schemaVersion") != 2:
        failures.append("schemaVersion must be 2")
    if contract.get("status") != "rc3-source-complete-runtime-proof-pending":
        failures.append("status must remain source-complete and runtime-proof-pending until exact-release proof exists")

    authority = contract.get("authority", {})
    if authority.get("authorization") != "HIS-0018-PCA-001":
        failures.append("the contract must bind HIS-0018-PCA-001")
    if authority.get("decisions") != ["D9", "D10", "D11", "D12", "D13", "D14"]:
        failures.append("the contract must bind decisions D9 through D14 in order")

    authorities = contract.get("authorities", {})
    if authorities.get("financialTruth") != "Odoo":
        failures.append("Odoo must remain the financial authority")
    if authorities.get("inventoryTruth") != "Odoo":
        failures.append("Odoo must remain the inventory authority")
    if authorities.get("clinicalFacts") != "OpenMRS":
        failures.append("OpenMRS must remain the clinical-fact authority")
    if authorities.get("automaticCrossApplicationWrite") != "eip-odoo-openmrs":
        failures.append("eip-odoo-openmrs must be the sole automatic cross-application writer")
    if authorities.get("synchronousO3Read") != "OpenMRS FHIR Proxy to fhir-odoo":
        failures.append("the FHIR Proxy to fhir-odoo path must remain the synchronous O3 read owner")

    transition = contract.get("releaseTransition", {})
    if transition.get("correctedPredecessor") != {
        "omods": 37, "o3Modules": 48, "legacyAccess": "no routes, writers or grants"
    }:
        failures.append("the corrected predecessor must be exact 37/48 with no legacy access")
    if transition.get("finalCandidate") != {"omods": 35, "o3Modules": 46}:
        failures.append("the final candidate must be exact 35/46")
    if "Golden v2" not in transition.get("excludedRollbackTargets", []):
        failures.append("Golden v2 must be explicitly excluded as a rollback target")

    deprecated = contract.get("deprecatedRuntime", {})
    components = deprecated.get("components", [])
    component_names = {item.get("name") for item in components if isinstance(item, dict)}
    if component_names != {
        "OpenMRS Billing", "OpenMRS Stock Management", "@openmrs/esm-billing-app", "@openmrs/esm-stock-management-app"
    }:
        failures.append("deprecatedRuntime must identify exactly the two OMODs and two O3 modules")
    if any(item.get("finalDisposition") != "not-assembled" for item in components if isinstance(item, dict)):
        failures.append("all four deprecated runtime components must target not-assembled")
    if set(deprecated.get("forbiddenDataActions", [])) != {
        "migration", "backfill", "reconciliation into Odoo", "deletion", "reset", "reseed"
    }:
        failures.append("the complete legacy-data mutation prohibition must remain explicit")

    equivalence = contract.get("capabilityEquivalence", {})
    outcomes = equivalence.get("outcomes", [])
    if not isinstance(outcomes, list):
        failures.append("capabilityEquivalence.outcomes must be a list")
        outcomes = []
    outcome_ids = [item.get("id") for item in outcomes if isinstance(item, dict)]
    if len(outcome_ids) != len(set(outcome_ids)):
        failures.append("capability outcome IDs must be unique")
    if set(outcome_ids) != EXPECTED_OUTCOMES or equivalence.get("requiredCount") != 32:
        failures.append("capability equivalence must contain the exact 32 B01-B12/B10B and S01-S19 outcomes")
    outcome_states = {item.get("id"): item.get("state") for item in outcomes if isinstance(item, dict)}
    if {identifier for identifier, state in outcome_states.items() if state == "reprove"} != EXPECTED_OUTCOME_STATES["reprove"]:
        failures.append("only B02 and B10 may be classified reprove")
    if {
        identifier for identifier, state in outcome_states.items() if state == "implement-and-prove"
    } != EXPECTED_OUTCOME_STATES["implement-and-prove"]:
        failures.append("the exact eight missing outcomes must be classified implement-and-prove")
    state_counts = Counter(outcome_states.values())
    expected_state_counts = equivalence.get("stateCounts", {})
    if state_counts != Counter(expected_state_counts):
        failures.append("outcome state counts must equal the declared 2/22/8 partition")
    if expected_state_counts != {"reprove": 2, "configure-and-prove": 22, "implement-and-prove": 8}:
        failures.append("declared outcome state counts must remain 2 reprove, 22 configure, 8 implement")
    for outcome in outcomes:
        if not isinstance(outcome, dict) or not all(outcome.get(field) for field in ("id", "name", "owner", "state")):
            failures.append("every capability outcome must declare id, name, owner and state")

    roles = contract.get("ordinaryRoles", {}).get("roles", [])
    if len(roles) != len(set(roles)) or set(roles) != EXPECTED_ROLES:
        failures.append("the six ordinary roles must be exact, separate and unique")
    role_rules = contract.get("ordinaryRoles", {}).get("rules", [])
    if EXPECTED_STOCK_LOCATION_CONTRACT_RULE not in role_rules:
        failures.append("ordinary role rules must declare bounded stock-location hierarchy reads")

    locations = contract.get("locationMap", [])
    location_map = {
        item.get("openmrsUuid"): item.get("odooCompleteName") for item in locations if isinstance(item, dict)
    }
    if location_map != EXPECTED_LOCATIONS or len(locations) != len(EXPECTED_LOCATIONS):
        failures.append("the OpenMRS-to-Odoo location map must contain the exact six approved mappings")
    ordering = contract.get("orderingLocationMap", [])
    ordering_map = {
        item.get("openmrsUuid"): item.get("servedByOpenmrsUuid") for item in ordering if isinstance(item, dict)
    }
    if ordering_map != EXPECTED_ORDERING_LOCATIONS or len(ordering) != len(EXPECTED_ORDERING_LOCATIONS):
        failures.append("every ordering location must be served by its approved stock location")

    fulfillment = contract.get("clinicalFulfillment", {})
    if fulfillment.get("status") != "source-complete-runtime-proof-pending":
        failures.append("clinical fulfillment must remain source-complete and runtime-proof-pending")
    if fulfillment.get("eventId") != "<resource-type>:<uuid>:<numeric-source-version>":
        failures.append("clinical fulfillment event identity is not canonical")
    if fulfillment.get("idempotency") != {
        "sameVersionSameDigest": "no-op",
        "olderVersion": "no-op",
        "sameVersionDifferentDigest": "terminal-poison",
        "immutableMappingNotFound": "terminal-poison",
        "immutableLocationMismatch": "terminal-poison",
        "correctableCondition": "visible-blocked-retried",
    }:
        failures.append("clinical fulfillment retry and collision semantics are not canonical")
    if fulfillment.get("blockedReasons") != [
        "insufficient-stock",
        "unit-not-product-unit",
        "item-not-mapped",
        "mixed-product-dispense",
        "exceeds-prescribed-quantity",
    ]:
        failures.append("clinical fulfillment blocked reasons are not canonical (D229)")
    if fulfillment.get("dispensedItem") != "orderable_uuid":
        failures.append("clinical fulfillment must carry the dispensed item as orderable_uuid (D229)")
    if fulfillment.get("odooMethod") != "stock.picking.srx_apply_clinical_fulfillment(payload)":
        failures.append("clinical fulfillment must use the one narrow Odoo entrypoint")

    hints = contract.get("orderHints", {})
    if hints.get("status") != "source-complete-runtime-proof-pending" or hints.get("writer") is not False:
        failures.append("order hints must be source-complete, runtime-proof-pending read-only projections")
    expected_hints = {
        "price": (
            "/ws/fhir2/R4/ChargeItemDefinition/_search",
            ["code", "subject", "location"],
            "product.product.srx_get_patient_order_price(orderable_uuid, patient_uuid, order_location_uuid)",
        ),
        "availability": (
            "/ws/fhir2/R4/InventoryItem/_search",
            ["code", "location"],
            "product.product.srx_get_available_to_dispense(orderable_uuid, order_location_uuid)",
        ),
    }
    for name, (path, fields, method) in expected_hints.items():
        hint = hints.get(name, {})
        request = hint.get("request", {})
        if request.get("method") != "POST" or request.get("path") != path or request.get("formFields") != fields:
            failures.append(f"{name} hint request is not the exact POST search contract")
        if hint.get("odooMethod") != method:
            failures.append(f"{name} hint Odoo method is not canonical")
    if hints.get("o3MemoryTtlSeconds") != {"price": 300, "availability": 30}:
        failures.append("O3 price and availability TTLs must be 300 and 30 seconds")
    if hints.get("limits") != {"maxConcurrent": 4, "requestsPerMinute": 60, "burst": 10, "polling": False}:
        failures.append("order-hint concurrency, rate and polling limits are not canonical")

    invoice = contract.get("invoiceReadFacade", {})
    if invoice.get("status") != "source-complete-runtime-proof-pending" or invoice.get("writer") is not False:
        failures.append("FHIR Invoice must remain a source-complete, runtime-proof-pending read facade")
    if invoice.get("sourceModel") != "account.move" or invoice.get("sourceTypes") != ["out_invoice", "out_refund"]:
        failures.append("FHIR Invoice must read only Odoo customer invoices and credit notes")
    if set(invoice.get("filters", [])) != {"_id", "identifier", "patient", "subject", "status", "date"}:
        failures.append("FHIR Invoice search filters are incomplete")
    if invoice.get("maxPageSize") != 50:
        failures.append("FHIR Invoice maximum page size must be 50")

    protected_read = contract.get("protectedReadBoundary", {})
    expected_protected_read = {
        "publicContract": "authenticated form-encoded POST _search through OpenMRS FHIR Proxy",
        "resources": ["ChargeItemDefinition", "InventoryItem", "Invoice"],
        "privileges": ["Get ChargeItemDefinition", "Get InventoryItem", "Get Invoice"],
        "connectTimeoutMilliseconds": 10000,
        "requestTimeoutMilliseconds": 30000,
        "maxConcurrentRequests": 4,
        "fhirOdooMaxConcurrentRequests": 4,
        "fhirOdooExposure": "internal-only",
        "requestsPerMinute": 60,
        "requestBurst": 10,
        "maxRequestBytes": 8192,
        "safeResponseHeaders": ["Cache-Control", "Content-Type", "Pragma", "X-Request-ID"],
        "downstreamOdooTransport": {
            "source": "integration/odoo-java-client",
            "upstream": "odoo-java/odoo-java-api",
            "version": "3.3.5",
            "commit": "a99e107602f983ab2e6adbe5e4b7c22679f7043b",
            "connectTimeoutMilliseconds": 10000,
            "requestTimeoutMilliseconds": 30000,
        },
        "failurePolicy": "Fail closed with a non-PHI FHIR OperationOutcome; never forward cookies, server disclosure, upstream exception text or an unbounded request.",
    }
    if protected_read != expected_protected_read:
        failures.append("protected FHIR-to-Odoo read admission and transport policy is not canonical")

    reports = contract.get("requiredReports", {})
    if len(reports.get("warehouse", [])) != 10 or len(reports.get("clinical", [])) != 4:
        failures.append("all ten warehouse and four clinical report outcomes are required")

    if contract.get("odooAddons", {}).get("srx_hospital_claims", {}).get("networkTransport") != "none":
        failures.append("claims network transport must be none")
    expected_claim_validation = {
        "coverage": (
            "active exact patient and service-date interval on an active plan in claim currency"
        ),
        "eligibility": (
            "latest recorded eligible or partial outcome for exact coverage and OpenMRS visit when required"
        ),
        "authorization": (
            "approved or partial unexpired exact coverage and visit with positive amount "
            "covering expected payer share when required"
        ),
        "copay": "claim-currency-rounded claimed line amount multiplied by configured patient percentage",
        "annualLimit": (
            "zero is unlimited; positive amount reserves or consumes payer share per exact "
            "coverage and Gregorian service year under row lock"
        ),
        "adjudication": "nonnegative approved, paid and patient amounts bounded by submitted claimed amount",
        "fhir": "full submitted Claim with focal Coverage and selected authorization preAuthRef",
        "transport": "none",
    }
    if (
        contract.get("odooAddons", {})
        .get("srx_hospital_claims", {})
        .get("manualValidation")
        != expected_claim_validation
    ):
        failures.append("manual claims validation, copay and annual-limit policy is not canonical")
    occupancy = (
        contract.get("odooAddons", {})
        .get("srx_hospital_claims", {})
        .get("occupancyCommerce", {})
    )
    if occupancy.get("authority") != "HIS-0020 D91":
        failures.append("bed occupancy commerce must bind the approved HIS-0020 D91 decision")
    if occupancy.get("clinicalOwner") != "OpenMRS BedPatientAssignment":
        failures.append("OpenMRS BedPatientAssignment must remain the occupancy clinical owner")
    if occupancy.get("boundaryOwner") != "eip-odoo-openmrs":
        failures.append("the existing Odoo/OpenMRS EIP pair must remain the occupancy boundary owner")
    if occupancy.get("odooMethod") != "srx.bed.occupancy.srx_apply_bed_occupancy(payload)":
        failures.append("bed occupancy must use its one canonical Odoo RPC")
    if occupancy.get("upsertFields") != EXPECTED_OCCUPANCY_UPSERT_FIELDS:
        failures.append("bed occupancy upsert fields and insertion order are not canonical")
    if occupancy.get("tombstoneFields") != [
        "operation", "resource_type", "resource_uuid", "digest"
    ]:
        failures.append("bed occupancy tombstone fields are not canonical")
    if occupancy.get("responseFields") != EXPECTED_OCCUPANCY_RESPONSE_FIELDS:
        failures.append("bed occupancy response fields and insertion order are not canonical")
    if occupancy.get("dispositions") != [
        "applied", "noop", "noop_older", "open", "mapping_pending",
        "coverage_pending", "unpriced", "poisoned", "reconciliation_required",
        "cancelled", "reversed",
    ]:
        failures.append("bed occupancy dispositions are not the finite D91 set")
    if occupancy.get("access") != {
        "rpc": "SRX Clinical Fulfillment Integration",
        "read": ["Billing Cashier", "Finance Officer"],
        "reconcile": "Finance Officer",
        "unlink": False,
    }:
        failures.append("bed occupancy role and unlink policy is not canonical")
    if occupancy.get("cutoverParameter") != "srx.bed.occupancy.cutover_at":
        failures.append("bed occupancy must use its one set-once cutover parameter")
    if occupancy.get("noParallelSurface") != [
        "addon", "controller", "route", "wizard", "cron", "queue", "poller",
        "adapter", "FHIR resource", "role", "accounting ledger",
    ]:
        failures.append("bed occupancy no-parallel-surface boundary is incomplete")
    if contract.get("odooAddons", {}).get("srx_l10n_eg_ereceipt", {}).get("networkTransport") != "disabled":
        failures.append("ETA network transport must be disabled")

    finance_source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted((ROOT / "erp/srx-addons/srx_hospital_finance/models").glob("*.py"))
    )
    finance_models = inventory.get("odooAddons", {}).get("srx_hospital_finance", {}).get("models", {})
    if not finance_models:
        failures.append("inventory carries no srx_hospital_finance model inventory")
    for model, fields in finance_models.items():
        if not isinstance(fields, list) or not fields:
            failures.append(f"{model}: fields must be a non-empty list")
            continue
        for field in fields:
            if field not in finance_source:
                failures.append(f"{model}: contracted field is absent from finance addon source: {field}")

    finance_root = ROOT / "erp/srx-addons/srx_hospital_finance"
    failures.extend(model_import_order_failures(finance_root))
    required_implementation = {
        "models/approvals.py": [
            "class SrxDiscountRequest",
            "class SrxRefundRequest",
            "invoice_line_id",
            "_DISCOUNT_APPROVAL_SENTINEL",
            "_DISCOUNT_INVOICE_SENTINEL",
            "_DISCOUNT_WORKFLOW_SENTINEL",
            "_REFUND_WORKFLOW_SENTINEL",
            "srx_refund_request_id",
            "srx_discount_approval_id",
            "srx_discount_request_id",
            "srx_refund_approval_id",
            "SELECT id FROM srx_discount_request",
            "SELECT id FROM srx_refund_request",
            "A requester cannot approve their own discount request.",
            "A requester cannot approve their own refund request.",
            "Fully reconcile the linked credit note before completing the refund.",
        ],
        "models/requisition.py": [
            "class SrxStockRequisition",
            "action_approve",
            "action_return",
            "action_create_transfer",
            "_check_completed_transfer",
            "_REQUISITION_WORKFLOW_SENTINEL",
            "SELECT id FROM srx_stock_requisition",
            '"stock.picking"',
        ],
        "models/stock_scope.py": [
            "srx_openmrs_location_uuid",
            "srx_stock_location_ids",
            "srx_stock_picking_type_ids",
            "product_expiry.removal_fefo",
            "_LOCATION_MAPPING_SENTINEL",
            "srx_mapping_location_unique",
        ],
        "models/fulfillment.py": [
            "def srx_apply_clinical_fulfillment",
            "_FulfillmentBlocked",
            "blocked_reason",
            "_srx_mapped_orderable",
            "pg_advisory_xact_lock",
            "same-version-different-digest",
            "srx_source_version = fields.Char",
            "source_version = fields.Char",
            "_srx_numeric_source_version",
            "current_resource_quantity",
            "current_aggregate_quantity",
            "srx_requested_quantity",
            "SELECT id FROM sale_order_line",
            "origin_returned_move_id",
            '"sale_line_id": line.id',
            "skip_backorder=True",
            "srx_parent_sale_order_line_id",
            "srx_clinical_location_id",
            "A post-invoice clinical return requires an active Finance Officer assignee.",
        ],
        "models/product.py": [
            "def srx_get_patient_order_price",
            "def srx_get_available_to_dispense",
            "quantity - quant.reserved_quantity",
            "srx_dispense_excluded",
            "_require_canonical_uuid",
            "group_srx_financial_read_facade",
        ],
        "views/hospital_finance_rc3_views.xml": [
            "Discount Requests",
            "Refund Requests",
            "Stock Requisitions",
            "Dispensing Logs",
            "Prescribed Drugs",
            "Fulfilled Prescriptions",
            "Non-Fulfilled Prescriptions",
        ],
        "security/hospital_finance_security.xml": [
            "group_srx_clinical_fulfillment_integration",
            "group_srx_financial_read_facade",
            "rule_srx_stock_picking_read_scope",
            "rule_srx_stock_picking_mutation_scope",
            "rule_srx_clinical_picking_hospital_read",
            "rule_srx_clinical_move_hospital_read",
            "rule_srx_clinical_move_line_hospital_read",
            "rule_srx_clinical_sale_line_read",
        ],
        "tests/test_approvals.py": [
            "test_discount_requires_separate_approval",
            "test_draft_invoice_discount_requires_separate_approval",
            "test_partial_refund_approval_creates_linked_native_credit_note",
            "test_refund_requester_cannot_self_approve",
        ],
        "tests/test_inventory.py": [
            "test_bounded_price_and_availability_reads",
            "test_clinical_fulfillment_replay_correction_and_poison",
            "test_clinical_fulfillment_preserves_epoch_millisecond_versions",
            "test_requisition_is_approved_then_fulfilled_by_native_transfer",
            "test_pharmacist_cannot_mutate_an_unassigned_location",
        ],
    }
    for relative, needles in required_implementation.items():
        path = finance_root / relative
        if not path.is_file():
            failures.append(f"finance implementation path is absent: {relative}")
            continue
        source = path.read_text(encoding="utf-8")
        for needle in needles:
            if needle not in source:
                failures.append(f"{relative}: required implementation marker is absent: {needle}")

    for path in sorted(finance_root.rglob("*.py")):
        try:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path.relative_to(ROOT)))
        except SyntaxError as error:
            failures.append(f"{path.relative_to(ROOT)}: Python syntax error: {error}")
    for path in sorted(finance_root.rglob("*.xml")):
        try:
            ElementTree.parse(path)
        except ElementTree.ParseError as error:
            failures.append(f"{path.relative_to(ROOT)}: XML syntax error: {error}")

    security_path = finance_root / "security/hospital_finance_security.xml"
    if security_path.is_file():
        security_root = ElementTree.parse(security_path).getroot()
        role_records = {
            record.get("id"): record
            for record in security_root.findall(".//record[@model='res.groups']")
            if record.get("id") in EXPECTED_ROLE_XML_IDS
        }
        if set(role_records) != set(EXPECTED_ROLE_XML_IDS):
            failures.append("the six exact Odoo role group records are incomplete")
        for xml_id, expected_name in EXPECTED_ROLE_XML_IDS.items():
            record = role_records.get(xml_id)
            if record is None:
                continue
            names = [field.text for field in record.findall("field[@name='name']")]
            if names != [expected_name]:
                failures.append(f"{xml_id}: role name must be exact: {expected_name}")
            if record.find("field[@name='category_id']") is not None:
                failures.append(f"{xml_id}: category_id would change the canonical SSO full_name")
        stock_location_rules = {
            record.get("id"): record.findtext("field[@name='domain_force']")
            for record in security_root.findall(".//record[@model='ir.rule']")
            if record.get("id")
            in {
                "rule_srx_stock_location_read_scope",
                "rule_srx_stock_location_mutation_scope",
            }
        }
        if stock_location_rules.get("rule_srx_stock_location_read_scope") != (
            EXPECTED_STOCK_LOCATION_READ_RULE
        ):
            failures.append(
                "stock location reads must include only mapped locations, assigned descendants and hierarchy ancestors"
            )
        if stock_location_rules.get("rule_srx_stock_location_mutation_scope") != (
            EXPECTED_STOCK_LOCATION_MUTATION_RULE
        ):
            failures.append("stock location mutation must remain limited to assigned descendants")

    mapping_path = (
        ROOT
        / "ozone/ozone/distro/configs/odoo/initializer_config/hospital_stock_location/srx.stock.location.mapping.csv"
    )
    try:
        with mapping_path.open(encoding="utf-8", newline="") as stream:
            mapping_rows = list(csv.DictReader(stream))
    except OSError as error:
        failures.append(f"location mapping initializer is unreadable: {error}")
        mapping_rows = []
    stock_rows = [row for row in mapping_rows if row.get("kind") == "stock"]
    ordering_rows = [row for row in mapping_rows if row.get("kind") == "ordering"]
    executable_location_map = {
        row.get("openmrs_uuid"): f"{row.get('warehouse_code')}/{row.get('relative_path')}"
        for row in stock_rows
    }
    if executable_location_map != EXPECTED_LOCATIONS or len(stock_rows) != len(EXPECTED_LOCATIONS):
        failures.append("the executable Odoo initializer must contain the exact six approved location mappings")
    stock_xml_ids = {row.get("id"): row.get("openmrs_uuid") for row in stock_rows}
    executable_ordering_map = {
        row.get("openmrs_uuid"): stock_xml_ids.get(row.get("serving_mapping_id/id"))
        for row in ordering_rows
        if not row.get("warehouse_code") and not row.get("relative_path")
    }
    if (
        executable_ordering_map != EXPECTED_ORDERING_LOCATIONS
        or len(ordering_rows) != len(EXPECTED_ORDERING_LOCATIONS)
        or len(stock_rows) + len(ordering_rows) != len(mapping_rows)
    ):
        failures.append("the executable Odoo initializer must serve every ordering location from its approved stock row")

    catalogue = contract.get("productCataloguePropagation", {})
    initializer = catalogue.get("initializerImport", {})
    if initializer.get("resultShape") != (
        "execute_import must return a dictionary with a messages list; a message-free success must "
        "also contain an ids list."
    ):
        failures.append("the Initializer import result shape must remain fail-closed")
    if initializer.get("messagePolicy") != (
        "Any returned import message fails the file; warnings cannot be checksum-marked as "
        "successful Golden convergence."
    ):
        failures.append("the Initializer must reject every returned import message")
    if initializer.get("checksumPolicy") != (
        "Write the file checksum only after every import batch succeeds; any failed batch raises "
        "and aborts initialization."
    ):
        failures.append("the Initializer checksum policy must remain all-batches-or-fail")
    if initializer.get("ruleLookupShape") != (
        "Resolve every module-qualified external ID used by field rules with one parameterized "
        "composite (module, name) query per preprocessed file, then apply the rules from the "
        "in-memory result."
    ):
        failures.append("the Initializer rule lookup must remain one module-qualified batch")
    if initializer.get("prohibitedRuleLookupShape") != (
        "Never issue one ir_model_data query per initializer row or match an external ID by name "
        "without its module."
    ):
        failures.append("the Initializer must prohibit per-row and unqualified external-ID reads")
    if initializer.get("releaseFailurePolicy") != (
        "Release-owned Odoo module reconciliation must fail on fatal registry or database "
        "initialization markers even when the one-shot Odoo process returns zero."
    ):
        failures.append("release-owned Odoo module reconciliation must detect fatal zero exits")
    if initializer.get("versionedConceptMappingPath") != EXPECTED_CONCEPT_MAPPING_PATH:
        failures.append("the product concept mapping must use the exact ordered v2 initializer path")
    if initializer.get("conceptMappings") != EXPECTED_CONCEPT_MAPPINGS:
        failures.append("the product concept mapping contract must contain the exact two approved rows")
    concept_mapping_path = ROOT / EXPECTED_CONCEPT_MAPPING_PATH
    try:
        with concept_mapping_path.open(encoding="utf-8", newline="") as stream:
            concept_mapping_rows = list(csv.DictReader(stream))
    except OSError as error:
        failures.append(f"product concept mapping initializer is unreadable: {error}")
        concept_mapping_rows = []
    if concept_mapping_rows != EXPECTED_CONCEPT_MAPPINGS:
        failures.append("the executable product concept mapping must contain the exact two approved rows")
    if (concept_mapping_path.parent / "drug_concept_mappings.csv").exists():
        failures.append("the superseded pre-order concept mapping input must not remain assembled")
    for prerequisite in ("drugs.csv", "lab_tests.csv"):
        prerequisite_path = concept_mapping_path.parent / prerequisite
        if not prerequisite_path.is_file() or prerequisite_path.name >= concept_mapping_path.name:
            failures.append(
                f"the versioned concept mapping must sort after product prerequisite {prerequisite}"
            )

    facade = contract.get("currentFinancialReadFacade", {})
    if facade.get("writer") is not False:
        failures.append("the financial read facade must declare writer false")

    inventory_facade = inventory.get("currentFinancialReadFacade", {})
    endpoints = inventory_facade.get("endpoints")
    if not isinstance(endpoints, list) or not endpoints:
        failures.append("inventory endpoints must be a non-empty list")
        endpoints = []
    for endpoint in endpoints:
        if not isinstance(endpoint, str) or not endpoint.startswith("/ws/rest/v1/erp/"):
            failures.append(f"facade endpoint is not an ERP OMOD route: {endpoint}")

    # Every route descriptor is enforced by invariant, never by a mirrored literal,
    # so an unforeseen route cannot enter the inventory without meeting the boundary.
    for name, descriptor in sorted(inventory_facade.items()):
        if name == "endpoints":
            continue
        if not isinstance(descriptor, dict):
            failures.append(f"{name}: route descriptor must be an object")
            continue
        route = descriptor.get("endpoint")
        if not isinstance(route, str) or not route.startswith("/ws/rest/v1/erp/"):
            failures.append(f"{name}: endpoint is not an ERP OMOD route")
        if descriptor.get("financialWriter") != "Odoo":
            failures.append(f"{name}: financialWriter must be Odoo")
        if descriptor.get("browserCallsOdoo") is not False:
            failures.append(f"{name}: browserCallsOdoo must be false")
        if not isinstance(descriptor.get("odooModel"), str) or not descriptor["odooModel"]:
            failures.append(f"{name}: odooModel must be declared")
        if "mutates" in descriptor and not isinstance(descriptor["mutates"], bool):
            failures.append(f"{name}: mutates must be a boolean when declared")
        methods = descriptor.get("odooMethods")
        method = descriptor.get("odooMethod")
        if methods is None and method is None:
            failures.append(f"{name}: an Odoo method must be declared")
        if methods is not None and (
            not isinstance(methods, list) or not all(isinstance(m, str) and m for m in methods)
        ):
            failures.append(f"{name}: odooMethods must be a list of method names")

    target_extensions = (
        inventory.get("odooAddons", {}).get("srx_hospital_finance", {}).get("targetExtensions")
    )
    if not isinstance(target_extensions, list) or not all(
        isinstance(item, str) and item for item in target_extensions
    ):
        failures.append("finance targetExtensions must be a list of non-empty names")

    claim_models = inventory.get("odooAddons", {}).get("srx_hospital_claims", {}).get("models")
    if not isinstance(claim_models, list) or not claim_models:
        failures.append("inventory carries no srx_hospital_claims model inventory")
        claim_models = []
    claims_source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted((ROOT / "erp/srx-addons/srx_hospital_claims/models").glob("*.py"))
    )
    for model in claim_models:
        if not isinstance(model, str) or f'_name = "{model}"' not in claims_source:
            failures.append(f"contracted claims model is absent from claims addon source: {model}")


    access_path = finance_root / "security/ir.model.access.csv"
    try:
        with access_path.open(encoding="utf-8", newline="") as stream:
            access_rows = {
                row["id"]: row for row in csv.DictReader(stream)
            }
    except OSError as error:
        failures.append(f"hospital-finance ACLs are unreadable: {error}")
        access_rows = {}
    integration_event_access = access_rows.get(
        "access_srx_clinical_fulfillment_event_integration", {}
    )
    if {
        field: integration_event_access.get(field)
        for field in ("perm_read", "perm_write", "perm_create", "perm_unlink")
    } != {
        "perm_read": "1",
        "perm_write": "0",
        "perm_create": "0",
        "perm_unlink": "0",
    }:
        failures.append(
            "the fulfillment integration identity must not write event metadata outside the canonical method"
        )

    fulfillment_source = (finance_root / "models/fulfillment.py").read_text(encoding="utf-8")
    for prohibited in (
        '["stock.quant"].create',
        '["stock.quant"].write',
        "_update_available_quantity(",
        "quantity_done",
    ):
        if prohibited in fulfillment_source:
            failures.append(f"clinical fulfillment contains a prohibited parallel stock write: {prohibited}")

    claim_source = (ROOT / "erp/srx-addons/srx_hospital_claims/models/claim.py").read_text(encoding="utf-8")
    for state in contract.get("odooAddons", {}).get("srx_hospital_claims", {}).get("claimLifecycle", []):
        if f'(\"{state}\",' not in claim_source:
            failures.append(f"claim lifecycle state is absent from source: {state}")
    eip_source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted(
            (ROOT / "integration/eip-odoo-openmrs/odoo-openmrs/src/main/java").rglob("*.java")
        )
    )
    for identity in contract.get("currentFinanceEip", {}).get("identities", []):
        if identity not in eip_source:
            failures.append(f"EIP identity is absent from source: {identity}")

    propagation_implementation = {
        "integration/eip-odoo-openmrs/odoo-openmrs/src/main/java/com/ozonehis/eip/odoo/openmrs/client/OdooClient.java": [
            "applyClinicalFulfillment",
            "Constants.APPLY_CLINICAL_FULFILLMENT_METHOD",
            "Constants.STOCK_PICKING_MODEL",
            "Odoo retained terminal clinical fulfillment poison",
            "Odoo retained blocked clinical fulfillment",
            "setConnectionTimeout(connectTimeoutMillis)",
            "setReplyTimeout(requestTimeoutMillis)",
        ],
        "integration/eip-odoo-openmrs/odoo-openmrs/src/main/java/com/ozonehis/eip/odoo/openmrs/Constants.java": [
            'STOCK_PICKING_MODEL = "stock.picking"',
            'APPLY_CLINICAL_FULFILLMENT_METHOD = "srx_apply_clinical_fulfillment"',
        ],
        "integration/eip-odoo-openmrs/odoo-openmrs/src/main/java/com/ozonehis/eip/odoo/openmrs/model/ClinicalFulfillment.java": [
            "source_version",
            "SHA-256",
            "uom_external_id",
            "orderable_uuid",
            "init.",
        ],
        "integration/eip-odoo-openmrs/odoo-openmrs/src/main/java/com/ozonehis/eip/odoo/openmrs/processors/MedicationDispenseProcessor.java": [
            "MedicationDispense",
            'TABLE = "medication_dispense"',
            "openmrsFhirClient",
            "requireSourceVersion",
            "applyClinicalFulfillment",
            "entered-in-error",
        ],
        "integration/eip-odoo-openmrs/odoo-openmrs/src/main/java/com/ozonehis/eip/odoo/openmrs/processors/MedicalSupplyDispenseProcessor.java": [
            "medical_supply_dispense",
            "medicalsupplydispense",
            "requires a non-negative persisted revision",
            "applyClinicalFulfillment",
        ],
        "integration/eip-odoo-openmrs/odoo-openmrs/src/main/java/com/ozonehis/eip/odoo/openmrs/routes/ClinicalFulfillmentRouting.java": [
            'from("direct:clinical-fulfillment-db-event")',
            'routeId("clinical-fulfillment-to-odoo-stock-router")',
            ".errorHandler(noErrorHandler())",
            'MEDICATION_DISPENSE_TABLE = "medication_dispense"',
            'MEDICAL_SUPPLY_DISPENSE_TABLE = "medical_supply_dispense"',
            ".process(medicationDispenseProcessor)",
            ".process(medicalSupplyDispenseProcessor)",
        ],
        "integration/eip-odoo-openmrs/odoo-openmrs/src/main/resources/config/application.properties": [
            "eip.watchedTables=${EIP_WATCHED_TABLES:medication_dispense,medical_supply_dispense,bed_patient_assignment_map}",
            "db-event.destinations=${DB_EVENT_DESTINATIONS:direct:clinical-fulfillment-db-event}",
            "db-event.retry.interval=${DB_EVENT_RETRY_INTERVAL:30000}",
            "db-event.retry.initial.delay=${DB_EVENT_RETRY_INITIAL_DELAY:30000}",
            "debezium-event-reader.repeat.interval=${DEBEZIUM_EVENT_READER_REPEAT_INTERVAL:1000}",
            "debezium.reader.maxBatchSize=${DEBEZIUM_READER_MAX_BATCH_SIZE:2048}",
            "eip.crossApplication.connectTimeoutMillis=${EIP_CROSS_APPLICATION_CONNECT_TIMEOUT_MILLIS:10000}",
            "eip.crossApplication.requestTimeoutMillis=${EIP_CROSS_APPLICATION_REQUEST_TIMEOUT_MILLIS:30000}",
        ],
        "integration/eip-odoo-openmrs/odoo-openmrs/src/test/resources/application-test.properties": [
            "eip.watchedTables=medication_dispense,medical_supply_dispense,bed_patient_assignment_map",
            "db-event.destinations=direct:clinical-fulfillment-db-event",
            "eip.fhir.resources=Patient,Encounter,ServiceRequest,Procedure,MedicationRequest,SupplyRequest",
        ],
        "integration/eip-odoo-openmrs/odoo-openmrs/src/main/java/com/ozonehis/eip/odoo/openmrs/client/OpenmrsRestClient.java": [
            ".connectTimeout(Duration.ofMillis(connectTimeoutMillis))",
            ".timeout(Duration.ofMillis(requestTimeoutMillis))",
        ],
        "integration/openmrs-eip/camel-openmrs-fhir/src/main/java/org/openmrs/eip/fhir/spring/OpenmrsFhirConfiguration.java": [
            "canonical 10000/30000 ms policy",
            "setConnectTimeout(connectTimeoutMillis)",
            "setConnectionRequestTimeout(requestTimeoutMillis)",
            "setSocketTimeout(requestTimeoutMillis)",
        ],
        "integration/openmrs-eip/camel-openmrs-fhir/src/main/java/org/openmrs/eip/fhir/spring/OpenmrsRestConfiguration.java": [
            "canonical 10000/30000 ms policy",
            ".setConnectionRequestTimeout(Timeout.ofMilliseconds(requestTimeoutMillis))",
            ".setConnectTimeout(Timeout.ofMilliseconds(connectTimeoutMillis))",
            ".setResponseTimeout(Timeout.ofMilliseconds(requestTimeoutMillis))",
        ],
        "integration/eip-odoo-openmrs/odoo-openmrs/src/test/java/com/ozonehis/eip/odoo/openmrs/model/ClinicalFulfillmentTest.java": [
            "shouldProduceTheExactOdooPayloadAndLosslessLargeVersion",
            "1735689600123L",
        ],
        "integration/eip-odoo-openmrs/odoo-openmrs/src/test/java/com/ozonehis/eip/odoo/openmrs/processors/MedicationDispenseProcessorTest.java": [
            "shouldRehydrateAndApplyTheNewestCommittedFhirVersionWithoutTransientRowState",
            "shouldRejectPhysicalDeletionWithoutInventingAReversal",
            "shouldMapEnteredInErrorToTheDesiredZeroState",
            "shouldRejectAResourceWithoutItsMonotonicVersion",
        ],
        "ozone/ozone/distro/configs/openmrs/initializer_config/liquibase/liquibase.xml": [
            '<changeSet id="his0018-stop-deprecated-stock-schedulers-after-deassembly-20260905" author="srx" dbms="mysql,mariadb" runAlways="true">',
            "schedulable_class LIKE 'org.openmrs.module.stockmanagement.api.jobs.%'",
            "his0018-medication-dispense-millisecond-version-20260903",
            "MODIFY date_created DATETIME(3) NOT NULL",
            "MODIFY date_changed DATETIME(3) NULL",
        ],
        "tools/verify-d20-runtime.sh": [
            "date_changed=datetime(3),date_created=datetime(3)",
            "D20_OPENMRS_SCHEMA=PASS medication_dispense_audit_precision=datetime(3)",
            "D20_OPENMRS_DEPRECATED=PASS module_flags=false schedulers_active=0",
        ],
        "platform/openmrs-core/api/src/main/java/org/openmrs/module/ModuleFactory.java": [
            "complete startup-candidate set before resolving edges",
            "graph.getNode(getModuleByPackage(key))",
        ],
        "platform/openmrs-core/api/src/test/java/org/openmrs/module/ModuleFactoryTest.java": [
            "getModulesInStartupOrder_shouldIgnoreAwareOfModulesThatAreNotStartupCandidates",
            "Collections.singletonList(startupCandidate)",
        ],
        "platform/openmrs-core/CHANGELOG-SRX.md": [
            "Disabled optional modules do not poison startup ordering",
            "Initializer remains aware of Billing",
        ],
        "platform/openmrs-module-initializer/omod/src/main/resources/config.xml": [
            '<aware_of_module version="${billingVersion}">',
            "org.openmrs.module.billing",
        ],
        "tools/wait-openmrs-initialization.sh": [
            "Could not start some modules",
            "Error while (trying to )?start module:",
            "OPENMRS_INITIALIZATION=FAIL reason=module-startup-error",
        ],
        "docs/architecture/hospital-finance-interoperability.md": [
            "loaded-but-stopped optional module",
            "does not activate either deprecated module",
        ],
        "docs/operations/hospital-finance.md": [
            "module-startup-error",
            "billing.started=false",
            "stockmanagement.started=false",
        ],
        "integration/eip-odoo-openmrs/odoo-openmrs/src/test/java/com/ozonehis/eip/odoo/openmrs/processors/MedicalSupplyDispenseProcessorTest.java": [
            "shouldRehydrateAndApplyTheNewestCommittedRevisionWithoutTransientRowState",
            "shouldRejectHydrationWithoutItsMonotonicRevision",
            "shouldRejectPhysicalDeletionWithoutInventingAReversal",
        ],
        "platform/openmrs-module-orderexpansion/api/src/main/java/org/openmrs/module/orderexpansion/api/model/MedicalSupplyDispense.java": [
            "@Version",
            "private Long revision",
        ],
        "platform/openmrs-module-orderexpansion/api/src/main/resources/liquibase.xml": [
            "add-medical-supply-dispense-revision",
            'name="revision" type="bigint"',
            "20260916-seed-native-test-drug-fulfillment-policy",
            "FROM concept_class cc",
            "FROM drug d",
            "20260916-seed-o3-test-set-fulfillment-policy",
            "1748a953-d12e-4be1-914c-f6b096c6cdef",
            "20260917-consultation-context-attribute",
            "20260917-consultation-fulfillment-policy",
            "5461e57d-f7cd-4b1e-b7e3-8acee1145441",
        ],
        "platform/openmrs-module-orderexpansion/omod/src/main/java/org/openmrs/module/orderexpansion/web/resources/MedicalSupplyDispenseResource.java": [
            'description.addProperty("revision")',
            "throw new ResourceDoesNotSupportOperationException()",
        ],
        "platform/openmrs-module-orderexpansion/api/src/test/java/org/openmrs/module/orderexpansion/api/model/MedicalSupplyDispenseTest.java": [
            "shouldExposeThePersistedRevisionAsTheHibernateVersion",
        ],
        "platform/openmrs-module-orderexpansion/omod/src/test/java/org/openmrs/module/orderexpansion/web/resources/MedicalSupplyDispenseResourceTest.java": [
            "shouldExposeRevisionWithoutAllowingClientsToWriteIt",
        ],
        "platform/openmrs-module-orderexpansion/omod/src/main/resources/config.xml": [
            "<id>${project.parent.artifactId}</id>",
            "<package>org.openmrs.module.orderexpansion</package>",
            "org.openmrs.module.webservices.rest",
        ],
        "platform/pom.xml": [
            "<module>openmrs-module-orderexpansion</module>",
        ],
        "ozone/ozone/distro/pom.xml": [
            "<artifactId>orderexpansion-omod</artifactId>",
        ],
        "deploy/application-component-lock.json": [
            '"target": "platform/openmrs-module-orderexpansion"',
            '"target": "integration/openmrs-eip"',
            '"commit": "403fd1baa3015e69643496f81aef758a7f47a150"',
            '"pinRule": "C-eip-runtime"',
            '"target": "integration/odoo-java-client"',
            '"repository": "odoo-java/odoo-java-api"',
            '"commit": "a99e107602f983ab2e6adbe5e4b7c22679f7043b"',
            '"pinRule": "C-fhir-read-runtime"',
        ],
        "integration/pom.xml": [
            "<module>openmrs-eip</module>",
        ],
        "integration/openmrs-eip/pom.xml": [
            "<artifactId>openmrs-eip</artifactId>",
            "<version>4.3.0-SNAPSHOT</version>",
            "<module>openmrs-watcher</module>",
            "<module>camel-openmrs-fhir</module>",
        ],
        "integration/openmrs-eip/PROVENANCE.md": [
            "403fd1baa3015e69643496f81aef758a7f47a150",
        ],
        "integration/odoo-java-client/PROVENANCE.md": [
            "odoo-java/odoo-java-api",
            "a99e107602f983ab2e6adbe5e4b7c22679f7043b",
            "C-fhir-read-runtime",
        ],
        "ozone/ozone-docker-compose/docker-compose-eip-odoo-openmrs.yml": [
            "EIP_FHIR_RESOURCES=Patient,Encounter,ServiceRequest,Procedure,MedicationRequest,SupplyRequest",
            "DEBEZIUM_OFFSET_FILENAME=/eip-home/.offsets.txt",
            "DEBEZIUM_HISTORY_FILENAME=/eip-home/.history.txt",
            "EIP_CROSS_APPLICATION_CONNECT_TIMEOUT_MILLIS=${EIP_CROSS_APPLICATION_CONNECT_TIMEOUT_MILLIS:-10000}",
            "EIP_CROSS_APPLICATION_REQUEST_TIMEOUT_MILLIS=${EIP_CROSS_APPLICATION_REQUEST_TIMEOUT_MILLIS:-30000}",
        ],
        "contracts/sekmet-iam/module-specialties.json": [
            '"orderexpansion"',
        ],
        "platform/openmrs-module-orderexpansion/README.md": [
            "RC3 medical-supply fulfillment contract",
            "docs/architecture/srx-openmrs-module-standard.md",
        ],
        "platform/openmrs-module-orderexpansion/CHANGELOG.md": [
            "MedicalSupplyDispense",
            "monotonic `bigint` revision",
        ],
    }
    for relative, needles in propagation_implementation.items():
        path = ROOT / relative
        if not path.is_file():
            failures.append(f"clinical propagation implementation path is absent: {relative}")
            continue
        source = path.read_text(encoding="utf-8")
        for needle in needles:
            if needle not in source:
                failures.append(f"{relative}: clinical propagation marker is absent: {needle}")
    orderexpansion_liquibase = (
        ROOT / "platform/openmrs-module-orderexpansion/api/src/main/resources/liquibase.xml"
    ).read_text(encoding="utf-8")
    if "<sql dbms=" in orderexpansion_liquibase:
        failures.append(
            "OrderExpansion uses a sql-level dbms attribute unsupported by its pinned Liquibase 2.0 schema"
        )
    legacy_dispense_handler = (
        ROOT
        / "integration/eip-odoo-openmrs/odoo-openmrs/src/main/java/com/ozonehis/eip/odoo/openmrs/handlers/odoo/SaleOrderLineHandler.java"
    ).read_text(encoding="utf-8")
    if "applyMedicationDispense" in legacy_dispense_handler:
        failures.append("the superseded charge-line-only MedicationDispense handler remains active")
    for obsolete_route in (
        "MedicationDispenseRouting.java",
        "MedicalSupplyDispenseRouting.java",
    ):
        if (
            ROOT
            / "integration/eip-odoo-openmrs/odoo-openmrs/src/main/java/com/ozonehis/eip/odoo/openmrs/routes"
            / obsolete_route
        ).exists():
            failures.append(f"the superseded split clinical-fulfillment route remains: {obsolete_route}")

    eip_compose = (
        ROOT / "ozone/ozone-docker-compose/docker-compose-eip-odoo-openmrs.yml"
    ).read_text(encoding="utf-8")
    if "EIP_FHIR_RESOURCES=" in eip_compose and "MedicationDispense" in next(
        line for line in eip_compose.splitlines() if "EIP_FHIR_RESOURCES=" in line
    ):
        failures.append(
            "EIP Compose declares unsupported upstream MedicationDispense FHIR watching instead of the retained CDC path"
        )
    # The route JAR configuration owns the admitted order types; a Compose
    # variable, even an empty one, overrides it (an empty test type dropped
    # every laboratory charge, HIS-0020 D237).
    for line in eip_compose.splitlines():
        if re.search(r"EIP_[A-Z]+_ORDER_TYPE_UUID", line):
            failures.append(
                "EIP Compose overrides the route-owned admitted order types: " + line.strip()
            )
    for retry_setting in (
        "DB_EVENT_RETRY_INITIAL_DELAY=30000",
        "DB_EVENT_RETRY_INTERVAL=30000",
    ):
        if retry_setting not in eip_compose:
            failures.append(
                f"EIP Compose does not pin the prompt ordered Odoo retry policy: {retry_setting}"
            )

    transport = contract.get("clinicalFulfillment", {}).get("transportTopology", {})
    expected_transport = {
        "service": "eip-odoo-openmrs",
        "host": "source-built eip-client",
        "routeJar": "eip-odoo-openmrs",
        "watcherSource": "integration/openmrs-eip at 403fd1baa3015e69643496f81aef758a7f47a150, built in the same Maven reactor as the route JAR",
        "clinicalDestination": "direct:clinical-fulfillment-db-event",
        "failureOwner": "The clinical child route propagates failures without a local handler; the OpenMRS watcher error handler alone persists the original event in sender_retry_queue before ingress acknowledgement.",
        "watchedTables": ["medication_dispense", "medical_supply_dispense", "bed_patient_assignment_map"],
        "debeziumMaxBatchSize": 2048,
        "primaryQueueReadMaximum": 1000,
        "primaryQueuePollMilliseconds": 1000,
        "retryInitialDelayMilliseconds": 30000,
        "retryPollMilliseconds": 30000,
        "processing": "single-consumer-sequential",
        "capacityStatus": "configured-bounds-recorded-saturation-unproven",
        "callTimeouts": {
            "connectMilliseconds": 10000,
            "requestMilliseconds": 30000,
            "scope": ["OpenMRS FHIR hydration", "OpenMRS REST hydration", "Odoo XML-RPC"],
        },
    }
    for key, value in expected_transport.items():
        if transport.get(key) != value:
            failures.append(f"clinical fulfillment transport topology is not canonical: {key}")

    fhir_read_implementation = {
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/api/ProductService.java": [
            "getPatientOrderPrice",
            "getAvailableToDispense",
            "executeCommandKw",
            "METHOD_PATIENT_ORDER_PRICE",
            "METHOD_AVAILABLE_TO_DISPENSE",
            'Set.of("status", "orderable", "location", "reason")',
            '"productUomCode"',
            '"computedAt"',
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/chargeItemDefinition/ChargeItemDefinitionResourceProvider.java": [
            "@Search(allowUnknownParams = true)",
            'Set.of("code", "subject", "location")',
            "requirePostFormSearch",
            'orderableUuid(single(parameters, "code", 36)',
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/chargeItemDefinition/impl/ChargeItemDefinitionServiceImpl.java": [
            "getPatientOrderPrice",
            "getQuantityBasis",
            "OrderHintSupport.single",
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/inventoryItem/InventoryItemResourceProvider.java": [
            "@Search(allowUnknownParams = true)",
            'Set.of("code", "location")',
            "requirePostFormSearch",
            'canonicalUuid(single(parameters, "location", 36)',
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/inventoryItem/impl/InventoryItemServiceImpl.java": [
            "getAvailableToDispense",
            "OrderHintSupport.nonStockable",
            "contextDigest",
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/invoice/InvoiceResourceProvider.java": [
            "@Search(allowUnknownParams = true)",
            "MAX_PAGE_SIZE = 50",
            'Set.of("_id", "identifier", "patient", "subject", "status", "date")',
            "SRX_INVOICE_BOUNDED_FILTER_REQUIRED",
            "FHIR_SRX_ODOO_INVOICE_NUMBER",
            "FHIR_SRX_OPENMRS_VISIT",
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/api/InvoiceOdooService.java": [
            'new String[] {"out_invoice", "out_refund"}',
            "getObjectCount",
            '"invoice_date desc, id desc"',
            "Read-only account.move access",
        ],
        "integration/fhir-odoo/fhir-odoo-mapper/src/main/java/com/ozonehis/fhir/odoo/mappers/InvoiceMapper.java": [
            "FHIR_SRX_OPENMRS_PATIENT",
            "Invoice.InvoiceStatus.BALANCED",
            "sourceResourceUuid",
            "setTotalNet",
            "setTotalGross",
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/security/BasicAuthenticationInterceptor.java": [
            '"private, no-store, max-age=0"',
            '"Pragma", "no-cache"',
            "SAFE_CORRELATION_ID",
            "AUTH_OUTCOME",
            "clearRequestSession",
            "getOdooConnectTimeoutMillis",
            "getOdooRequestTimeoutMillis",
            "new Semaphore(4, true)",
            "SRX_FHIR_ODOO_CONCURRENCY_LIMIT",
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/FhirOdooConfig.java": [
            "@PostConstruct",
            "canonical 10000/30000 ms transport policy",
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/resources/fhir-odoo.properties": [
            "fhir.odoo.connect.timeout.millis=${FHIR_ODOO_CONNECT_TIMEOUT_MILLIS:10000}",
            "fhir.odoo.request.timeout.millis=${FHIR_ODOO_REQUEST_TIMEOUT_MILLIS:30000}",
        ],
        "integration/odoo-java-client/src/main/java/com/odoojava/api/OdooXmlRpcProxy.java": [
            "DEFAULT_CONNECT_TIMEOUT_MILLIS = 10000",
            "DEFAULT_REPLY_TIMEOUT_MILLIS = 30000",
            "setConnectionTimeout(connectTimeoutMillis)",
            "setReplyTimeout(replyTimeoutMillis)",
        ],
        "integration/odoo-java-client/src/main/java/com/odoojava/api/Session.java": [
            "setConnectionTimeoutMillis(connectTimeoutMillis)",
            "setReadTimeoutMillis(replyTimeoutMillis)",
            "connectTimeoutMillis, replyTimeoutMillis",
        ],
        "ozone/ozone-docker-compose/docker-compose-odoo.yml": [
            'FHIR_ODOO_CONNECT_TIMEOUT_MILLIS=${FHIR_ODOO_CONNECT_TIMEOUT_MILLIS:-10000}',
            'FHIR_ODOO_REQUEST_TIMEOUT_MILLIS=${FHIR_ODOO_REQUEST_TIMEOUT_MILLIS:-30000}',
            'traefik.enable: "false"',
            "odoo-fhir-facade",
        ],
        "integration/fhir-odoo/fhir-odoo/src/test/java/com/ozonehis/fhir/odoo/chargeItemDefinition/ChargeItemDefinitionResourceProviderTest.java": [
            "search_shouldRejectTheFormerCodeOnlyGetContract",
            "search_shouldRejectRepeatedContextValues",
        ],
        "integration/fhir-odoo/fhir-odoo/src/test/java/com/ozonehis/fhir/odoo/inventoryItem/impl/InventoryItemServiceImplTest.java": [
            "search_shouldMapLocationAwareAvailabilityAndPreserveZero",
            "search_shouldReturnNotApplicableForAService",
        ],
        "integration/fhir-odoo/fhir-odoo/src/test/java/com/ozonehis/fhir/odoo/invoice/InvoiceResourceProviderTest.java": [
            "read_shouldAcceptOnlyTheIntegerOdooLogicalId",
            "search_shouldRejectAnUnboundedRequest",
            "search_shouldRejectACompatibilityIdentifierSystem",
        ],
    }
    for relative, needles in fhir_read_implementation.items():
        path = ROOT / relative
        if not path.is_file():
            failures.append(f"FHIR Odoo read implementation path is absent: {relative}")
            continue
        source = path.read_text(encoding="utf-8")
        for needle in needles:
            if needle not in source:
                failures.append(f"{relative}: FHIR Odoo read marker is absent: {needle}")

    compose_source = (ROOT / "ozone/ozone-docker-compose/docker-compose-odoo.yml").read_text(encoding="utf-8")
    fhir_odoo_compose = compose_source.partition("  fhir-odoo:\n")[2].partition("\n  postgresql:\n")[0]
    if not fhir_odoo_compose:
        failures.append("fhir-odoo compose service is absent")
    for needle in ["traefik.http.routers.fhir-erp", "traefik.http.services.fhir-erp", "      web:"]:
        if needle in fhir_odoo_compose:
            failures.append(f"fhir-odoo retains prohibited direct public exposure: {needle}")

    fhir_proxy_implementation = {
        "platform/openmrs-module-fhirproxy/pom.xml": [
            "<initializerVersion>2.12.0</initializerVersion>",
            "<phase>validate</phase>",
            "<goal>validate</goal>",
        ],
        "platform/pom.xml": [
            "<module>openmrs-module-fhirproxy</module>",
        ],
        "ozone/ozone/distro/pom.xml": [
            "<fhirproxyVersion>1.1.0.0.4-SNAPSHOT</fhirproxyVersion>",
            "<artifactId>fhirproxy-omod</artifactId>",
        ],
        "deploy/application-component-lock.json": [
            '"authentication": {',
            '"fhirproxy": {',
        ],
        "contracts/sekmet-iam/module-specialties.json": [
            '"authentication",',
            '"fhirproxy",',
        ],
        "platform/openmrs-module-fhirproxy/README.md": [
            "declares awareness of FHIR Proxy",
            "OAuth bearer",
        ],
        "platform/openmrs-module-fhirproxy/CHANGELOG.md": [
            "Authenticate before FHIR Proxy interception",
            "OpenMRS context",
        ],
        "platform/openmrs-module-authentication/README.md": [
            "org.openmrs.module.fhirproxy",
            "prepends filters from later-loaded modules",
        ],
        "platform/openmrs-module-authentication/CHANGELOG.md": [
            "Authenticate before FHIR Proxy interception",
            "org.openmrs.module.fhirproxy",
        ],
        "platform/openmrs-module-authentication/omod/src/main/resources/config.xml": [
            "<aware_of_module>org.openmrs.module.fhirproxy</aware_of_module>",
        ],
        "platform/openmrs-module-fhirproxy/api/src/main/java/org/openmrs/module/fhirproxy/FhirProxyActivator.java": [
            "requires invoice privileges",
            "canonical 10000/30000 ms transport policy",
            "canonical 4 concurrent, 60 rpm, burst 10 policy",
        ],
        "platform/openmrs-module-fhirproxy/omod/src/main/java/org/openmrs/module/fhirproxy/web/filter/FhirProxyFilter.java": [
            '"POST".equals(request.getMethod())',
            '"_search".equals(resourcePath[1])',
            "MediaType.APPLICATION_FORM_URLENCODED_VALUE",
            "HttpServletResponse.SC_METHOD_NOT_ALLOWED",
            "HttpServletResponse.SC_UNSUPPORTED_MEDIA_TYPE",
            "Constants.RES_INVOICE",
            "getInvoicePrivileges",
        ],
        "platform/openmrs-module-fhirproxy/omod/src/main/java/org/openmrs/module/fhirproxy/web/controller/DelegatingController.java": [
            "@PostMapping(ProxyWebConstants.PATH_DELEGATE)",
            'url = cfg.getBaseUrl() + "/" + resource + "/_search"',
            "readBoundedForm(request)",
            "request.getParameterMap()",
            "request.getHeader(HttpHeaders.ACCEPT)",
            "HttpMethod.POST",
            "setConnectTimeout(cfg.getConnectTimeoutMillis())",
            "setReadTimeout(cfg.getRequestTimeoutMillis())",
            "SAFE_RESPONSE_HEADERS",
            "SRX_FHIR_PROXY_RATE_LIMIT",
            "SRX_FHIR_PROXY_CONCURRENCY_LIMIT",
            "MAX_REQUEST_BYTES = 8192",
            "RestClientException",
        ],
        "platform/openmrs-module-fhirproxy/omod/src/main/resources/config.xml": [
            "org.openmrs.module.initializer",
            "/ws/fhir2/R4/Invoice/*",
            "${project.parent.artifactId}.invoice.privileges",
        ],
        "ozone/ozone/distro/configs/openmrs/properties/fhirproxy.properties": [
            "connect.timeout.millis=10000",
            "request.timeout.millis=30000",
            "max.concurrent.requests=4",
            "requests.per.minute=60",
            "request.burst=10",
        ],
        "ozone/ozone/distro/configs/openmrs/initializer_config/globalproperties/fhirproxy-privileges-props.xml": [
            "fhirproxy.invoice.privileges",
            "Get Invoice",
        ],
        "ozone/ozone/distro/configs/openmrs/initializer_config/privileges/privileges_stock-and-price.csv": [
            "Get Invoice",
        ],
        "platform/openmrs-module-fhirproxy/omod/src/test/java/org/openmrs/module/fhirproxy/web/filter/FhirProxyFilterTest.java": [
            "doFilter_shouldForwardOnlyTheCanonicalPostSearch",
            "doFilter_shouldRejectGetSearch",
            "doFilter_shouldRejectNonFormPost",
            "doFilter_shouldForwardInvoiceSearchWithItsOwnPrivilege",
            "doFilter_shouldFailIfInvoicePrivilegesIsEmpty",
        ],
        "platform/openmrs-module-fhirproxy/omod/src/test/java/org/openmrs/module/fhirproxy/web/controller/DelegatingControllerTest.java": [
            "delegate_shouldPostTheFormBodyAndSafeHeadersToTheExternalApi",
            "delegate_shouldRemoveHopByHopResponseHeaders",
            "delegate_shouldRejectAnOversizedSearchBeforeCallingTheExternalApi",
        ],
    }
    for relative, needles in fhir_proxy_implementation.items():
        path = ROOT / relative
        if not path.is_file():
            failures.append(f"FHIR Proxy implementation path is absent: {relative}")
            continue
        source = path.read_text(encoding="utf-8")
        for needle in needles:
            if needle not in source:
                failures.append(f"{relative}: canonical POST proxy marker is absent: {needle}")

    legacy_fhir_proxy_source = (
        ROOT
        / "platform/openmrs-module-fhirproxy/omod/src/main/java/org/openmrs/module/fhirproxy/web/controller/DelegatingController.java"
    ).read_text(encoding="utf-8")
    for needle in ["@GetMapping", "HttpMethod.GET", "ATTRIB_RESOURCE_ID", "ATTRIB_QUERY_STR"]:
        if needle in legacy_fhir_proxy_source:
            failures.append(f"FHIR Proxy retains prohibited legacy GET delegation: {needle}")

    fhir_proxy_pom = (ROOT / "platform/openmrs-module-fhirproxy/pom.xml").read_text(encoding="utf-8")
    if "<goal>format</goal>" in fhir_proxy_pom:
        failures.append("FHIR Proxy Maven lifecycle mutates source formatting instead of validating it")

    fhir_proxy_config = (
        ROOT / "platform/openmrs-module-fhirproxy/omod/src/main/resources/config.xml"
    ).read_text(encoding="utf-8")
    if "org.openmrs.module.authentication</require_module>" in fhir_proxy_config:
        failures.append(
            "FHIR Proxy incorrectly requires Authentication and therefore runs before its authentication filter"
        )

    unsafe_hint_sources = {
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/chargeItemDefinition/impl/ChargeItemDefinitionServiceImpl.java": [
            "getStandardPrice",
            "getListPrice",
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/inventoryItem/impl/InventoryItemServiceImpl.java": [
            "getQuantityAvailable",
            "getVirtualAvailable",
        ],
        "integration/fhir-odoo/fhir-odoo-mapper/src/main/java/com/ozonehis/fhir/odoo/mappers/ChargeItemDefinitionMapper.java": [
            "getStandardPrice",
            "standard_price",
            "getListPrice",
        ],
        "integration/fhir-odoo/fhir-odoo-mapper/src/main/java/com/ozonehis/fhir/odoo/mappers/InventoryItemMapper.java": [
            "getQuantityAvailable",
            "qty_available",
            "getVirtualAvailable",
        ],
        "integration/fhir-odoo/fhir-odoo-mapper/src/main/java/com/ozonehis/fhir/odoo/model/Product.java": [
            'JsonProperty("standard_price")',
            'JsonProperty("qty_available")',
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/chargeItemDefinition/ChargeItemDefinitionResourceProvider.java": [
            "@Read",
            "@OptionalParam",
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/inventoryItem/InventoryItemResourceProvider.java": [
            "@Read",
            "@OptionalParam",
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/invoice/InvoiceResourceProvider.java": [
            "@Create",
            "@Update",
            "@Delete",
            "legacy",
        ],
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/security/BasicAuthenticationInterceptor.java": [
            "sendError(",
            'log.debug("Odoo rejected the supplied credentials",',
        ],
    }
    for relative, needles in unsafe_hint_sources.items():
        source = (ROOT / relative).read_text(encoding="utf-8")
        for needle in needles:
            if needle in source:
                failures.append(f"{relative}: prohibited FHIR Odoo compatibility path remains: {needle}")

    for relative in [
        "integration/fhir-odoo/fhir-odoo/src/main/java/com/ozonehis/fhir/odoo/api/CurrencyService.java",
        "integration/fhir-odoo/fhir-odoo-mapper/src/main/java/com/ozonehis/fhir/odoo/model/Currency.java",
    ]:
        if (ROOT / relative).exists():
            failures.append(f"obsolete secondary FHIR Odoo lookup owner remains: {relative}")

    assertions = contract.get("sourceAssertions")
    if not isinstance(assertions, list) or not assertions:
        failures.append("sourceAssertions must be a non-empty list")
        assertions = []
    for assertion in assertions:
        relative = assertion.get("path")
        if not isinstance(relative, str) or not relative:
            failures.append("source assertion has no path")
            continue
        path = (ROOT / relative).resolve()
        try:
            path.relative_to(ROOT)
        except ValueError:
            failures.append(f"source assertion escapes repository: {relative}")
            continue
        if not path.is_file():
            failures.append(f"source assertion path is absent: {relative}")
            continue
        text = path.read_text(encoding="utf-8")
        for value in assertion.get("contains", []):
            if value not in text:
                failures.append(f"{relative}: required value is absent: {value}")
        for value in assertion.get("absent", []):
            if value in text:
                failures.append(f"{relative}: prohibited value remains: {value}")

    failures.extend(release_gate_version_pin_failures())

    if failures:
        for failure in failures:
            print(f"HOSPITAL_FINANCE_CONTRACT=FAIL {failure}", file=sys.stderr)
        return 1
    print(
        "HOSPITAL_FINANCE_CONTRACT=PASS "
        f"outcomes={len(outcomes)} locations={len(locations)} roles={len(roles)} "
        f"addons={len(contract['odooAddons'])} assertions={len(assertions)} "
        f"facadeRoutes={len([k for k in inventory.get('currentFinancialReadFacade', {}) if k != 'endpoints'])} "
        f"claimModels={len(claim_models)} "
        f"implementationFiles={len(required_implementation)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
