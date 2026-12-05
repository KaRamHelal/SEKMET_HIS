#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sekmet_iam", ROOT / "tools/sekmet-iam.py")
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SekmetIamTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / "contracts/sekmet-iam", self.root / "contracts/sekmet-iam")
        manifest = json.loads((ROOT / "contracts/sekmet-iam/manifest.json").read_text())
        for relative in manifest["documentation"]:
            source = ROOT / relative
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
        for relative in self._source_paths() | self._module_source_paths() | set(MODULE.OPENMRS_SPECIALITY_SOURCES):
            source = ROOT / relative
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target, dirs_exist_ok=True)
            else:
                target.write_bytes(source.read_bytes())

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _source_paths(self) -> set[str]:
        result: set[str] = set()
        application_doc = json.loads((ROOT / "contracts/sekmet-iam/applications.json").read_text())
        for application in application_doc["applications"]:
            inventory = json.loads((ROOT / "contracts/sekmet-iam" / application["inventory"]).read_text())
            result.update(inventory.get("sourcePaths", []))
        return result

    def _module_source_paths(self) -> set[str]:
        result: set[str] = set()
        document = json.loads((ROOT / "contracts/sekmet-iam/module-specialties.json").read_text())
        for surface in document["surfaces"]:
            assembly = surface["assembly"]
            if assembly["kind"] == "component-lock":
                result.add(assembly["source"])
        return result

    def _access(self) -> tuple[Path, dict]:
        path = self.root / "contracts/sekmet-iam/access-models.json"
        return path, json.loads(path.read_text())

    def _internal_services(self) -> tuple[Path, dict]:
        path = self.root / "contracts/sekmet-iam/inventory/internal-services.lock.json"
        return path, json.loads(path.read_text())

    def _module_specialties(self) -> tuple[Path, dict]:
        path = self.root / "contracts/sekmet-iam/module-specialties.json"
        return path, json.loads(path.read_text())

    def test_canonical_manifest_validates(self) -> None:
        result = MODULE.validate_repository(ROOT)
        self.assertEqual(result["collections"], 40)
        self.assertEqual(result["machinePrincipals"], 1)
        self.assertEqual(result["touchpoints"], 19)
        self.assertEqual(result["moduleSpecialtySurfaces"], 4)
        self.assertGreaterEqual(result["assembledModules"], 130)

    def test_department_only_staff_has_no_native_projection(self) -> None:
        access = json.loads((ROOT / "contracts/sekmet-iam/access-models.json").read_text())
        support = next(item for item in access["collections"] if item["id"] == "medical-records-clerk")
        self.assertEqual(support["grants"], [])
        self.assertEqual(support["workplaces"], [{"application": "launcher", "path": "/apps"}])
        self.assertEqual(support["departments"], ["medical-records"])

    def test_unknown_department_is_rejected(self) -> None:
        path, value = self._access()
        value["collections"][0]["departments"] = ["unknown-department"]
        path.write_text(json.dumps(value, ensure_ascii=False))
        with self.assertRaisesRegex(MODULE.ManifestError, "unknown department"):
            MODULE.validate_repository(self.root)

    def test_unprojected_application_access_is_rejected(self) -> None:
        path, value = self._access()
        support = next(item for item in value["collections"] if item["id"] == "medical-records-clerk")
        support["workplaces"] = [{"application": "openmrs", "path": "/openmrs/spa/home/reports"}]
        path.write_text(json.dumps(value, ensure_ascii=False))
        with self.assertRaisesRegex(MODULE.ManifestError, "must use staff home only"):
            MODULE.validate_repository(self.root)

    def test_management_and_administrator_jobs_are_not_clerk_assignable(self) -> None:
        access = json.loads((ROOT / "contracts/sekmet-iam/access-models.json").read_text())
        tiers = {item["id"]: item.get("assignmentTier", "ordinary") for item in access["collections"]}
        for job in ("general-manager", "medical-manager", "financial-manager", "clinical-administrator",
                    "hospital-it-administrator", "hospital-it-clerk", "analytics-author", "finance-officer",
                    "lab-manager", "inventory-manager", "pacs-administrator"):
            self.assertEqual(tiers[job], "administrator", job)

    def test_radiology_jobs_preserve_distinct_native_authority(self) -> None:
        access = json.loads((ROOT / "contracts/sekmet-iam/access-models.json").read_text())
        jobs = {item["id"]: set(item["grants"]) for item in access["collections"]}
        viewer = "orthanc.role.clinical-image-viewer"
        self.assertEqual(jobs["doctor"] & {viewer}, {viewer})
        self.assertEqual(jobs["radiologist"], {"openmrs.role.radiologist", viewer})
        self.assertEqual(jobs["radiology-scheduler"], {"openmrs.role.radiology-scheduler"})
        self.assertEqual(jobs["radiology-manager"], {viewer, "superset.role.hospital-analytics-viewer"})
        self.assertEqual(jobs["pacs-administrator"], {"orthanc.role.pacs-administrator"})
        self.assertEqual(jobs["radiology-technician"], {"orthanc.role.radiology-technician"})

    def test_manifest_missing_file_fails(self) -> None:
        path = self.root / "contracts/sekmet-iam/access-models.json"
        path.unlink()
        with self.assertRaisesRegex(MODULE.ManifestError, "manifest file does not exist"):
            MODULE.validate_repository(self.root)

    def test_manifest_missing_documentation_fails(self) -> None:
        path = self.root / "docs/architecture/sekmet-authority.md"
        path.unlink()
        with self.assertRaisesRegex(MODULE.ManifestError, "required documentation does not exist"):
            MODULE.validate_repository(self.root)

    def test_unlisted_contract_file_fails(self) -> None:
        path = self.root / "contracts/sekmet-iam/unlisted.json"
        path.write_text("{}\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "differs from contract files"):
            MODULE.validate_repository(self.root)

    def test_unknown_grant_fails_semantic_validation(self) -> None:
        path, value = self._access()
        value["collections"][0]["grants"].append("openmrs.role.omitted")
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "unknown model"):
            MODULE.validate_repository(self.root)

    def test_protected_orthanc_admin_grant_fails(self) -> None:
        path, value = self._access()
        value["collections"][0]["grants"].append("orthanc.role.admin")
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "nonassignable model"):
            MODULE.validate_repository(self.root)

    def test_machine_principal_contract_rejects_unsafe_variants(self) -> None:
        path, canonical = self._internal_services()
        cases = (
            ("missing", None, None, "exact eip machine principal"),
            ("wrong client", "clientId", "another-eip", "invalid clientId"),
            ("portal assignable", "assignable", True, "invalid assignable"),
            ("portal visible", "portalVisible", True, "invalid portalVisible"),
            ("wrong claim", "tokenClaim", "roles", "invalid tokenClaim"),
            ("privileged native role", "grants", ["orthanc.role.admin"], "must grant only Orthanc Radiology Technician"),
        )
        for name, field, value, error in cases:
            with self.subTest(name=name):
                document = json.loads(json.dumps(canonical))
                if field is None:
                    document["machinePrincipals"] = []
                else:
                    document["machinePrincipals"][0][field] = value
                path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
                with self.assertRaisesRegex(MODULE.ManifestError, error):
                    MODULE.validate_repository(self.root)

    def test_unknown_touchpoint_fails(self) -> None:
        path, value = self._access()
        value["collections"][0]["touchpoints"].append("TP99")
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "unknown touchpoint"):
            MODULE.validate_repository(self.root)

    def test_active_collection_cannot_use_planned_model(self) -> None:
        inventory = self.root / "contracts/sekmet-iam/inventory/openmrs.lock.json"
        value = json.loads(inventory.read_text())
        next(item for item in value["nativeAccessModels"] if item["id"] == "openmrs.role.doctor")["status"] = "planned"
        inventory.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "non-active model"):
            MODULE.validate_repository(self.root)

    def test_authoritative_odoo_collection_cannot_fall_back_to_generic_group(self) -> None:
        path, value = self._access()
        pharmacist = next(item for item in value["collections"] if item["id"] == "pharmacist")
        pharmacist["grants"] = ["openmrs.role.pharmacist", "odoo.group.inventory-user"]
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "authoritative Odoo collection grant drift"):
            MODULE.validate_repository(self.root)

    def test_all_supplied_collections_must_be_assignable(self) -> None:
        path, value = self._access()
        value["collections"][0]["assignable"] = False
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "must be assignable"):
            MODULE.validate_repository(self.root)

    def test_assignable_model_projection_must_preserve_native_name(self) -> None:
        inventory = self.root / "contracts/sekmet-iam/inventory/openmrs.lock.json"
        value = json.loads(inventory.read_text())
        doctor = next(item for item in value["nativeAccessModels"] if item["id"] == "openmrs.role.doctor")
        doctor["projection"]["roleName"] = "Doctor"
        inventory.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "changes its native name"):
            MODULE.validate_repository(self.root)

    def test_invented_openmrs_order_privilege_fails(self) -> None:
        path = self.root / "contracts/sekmet-iam/inventory/openmrs-native.lock.json"
        value = json.loads(path.read_text())
        value["primitives"].append({"nativeId": "SEKMET: Place Medication Orders"})
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "invented OpenMRS order privileges"):
            MODULE.validate_repository(self.root)

    def test_ordinary_openmrs_role_cannot_inherit_protected_authority(self) -> None:
        path = self.root / "contracts/sekmet-iam/inventory/openmrs-native.lock.json"
        value = json.loads(path.read_text())
        doctor = next(item for item in value["containers"] if item["nativeId"] == "Organizational: Doctor")
        doctor["effectiveContainers"].append("Privilege Level: High")
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "inherits protected roles"):
            MODULE.validate_repository(self.root)

    def test_future_assembled_module_requires_specialty_declaration(self) -> None:
        path = self.root / "deploy/application-component-lock.json"
        document = json.loads(path.read_text())
        document["assemblies"]["openmrsOmods"].append("future-specialty")
        document["assemblies"]["openmrsOmodPolicies"]["future-specialty"] = {"mandatory": False}
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "undeclared assembled modules.*future-specialty"):
            MODULE.validate_repository(self.root)

    def test_required_module_surface_cannot_be_removed(self) -> None:
        path, document = self._module_specialties()
        document["surfaces"] = [item for item in document["surfaces"] if item["id"] != "odoo-enabled-addons"]
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "omit required boundaries.*odoo-enabled-addons"):
            MODULE.validate_repository(self.root)

    def test_future_odoo_addon_requires_specialty_declaration(self) -> None:
        path = self.root / "deploy/application-component-lock.json"
        document = json.loads(path.read_text())
        document["assemblies"]["odoo"] = {
            "configuredAddons": {"future_specialty": {}}
        }
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "undeclared assembled modules.*future_specialty"):
            MODULE.validate_repository(self.root)

    def test_new_native_model_requires_module_classification(self) -> None:
        path = self.root / "contracts/sekmet-iam/inventory/openmrs.lock.json"
        document = json.loads(path.read_text())
        document["nativeAccessModels"].append(
            {"id": "openmrs.role.future-specialty", "kind": "role", "status": "planned"}
        )
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "unclassified native access models.*future-specialty"):
            MODULE.validate_repository(self.root)

    def test_specialty_cannot_claim_another_applications_model(self) -> None:
        path, document = self._module_specialties()
        surface = next(item for item in document["surfaces"] if item["id"] == "openmrs-omods")
        surface["specialtyModules"][0]["models"].append("odoo.group.settings")
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaisesRegex(MODULE.ManifestError, "belongs to odoo, not openmrs"):
            MODULE.validate_repository(self.root)

    def test_reconciliation_plan_is_deterministic_and_read_only(self) -> None:
        first = MODULE._collection_plan(ROOT, ["doctor"])
        second = MODULE._collection_plan(ROOT, ["doctor"])
        self.assertEqual(first["acceptDigest"], second["acceptDigest"])
        self.assertTrue(first["actionable"])
        with self.assertRaises(SystemExit):
            MODULE.main(["--root", str(ROOT), "reconcile", "--apply"])

    def test_runtime_readback_requires_explicit_scope(self) -> None:
        with mock.patch.object(MODULE.subprocess, "run") as run:
            self.assertEqual(MODULE.main(["--root", str(ROOT), "readback", "--runtime"]), 1)
            run.assert_not_called()

    def test_senaite_runtime_catalogue_uses_assembled_permission_map(self) -> None:
        runtime = self.root / "senaite-runtime.tsv"
        source = MODULE._senaite_source_catalogue(ROOT)
        source_roles = sorted(item["nativeId"] for item in source["containers"])
        rows = [*(f"ROLE\t{role}" for role in source_roles)]
        rows.extend((
            "PERMISSION\tSource-declared permission",
            "PERMISSION\tRuntime-only Plone permission",
            "GRANT\tManager\tRuntime-only Plone permission",
        ))
        runtime.write_text("\n".join(rows) + "\n")
        catalogue = MODULE._senaite_runtime_catalogue(
            runtime,
            {"releaseId": "candidate", "sourceRevision": "abc", "capturedAt": "now"},
            source,
        )
        manager = next(
            item for item in catalogue["containers"] if item["nativeId"] == "Manager"
        )
        self.assertEqual(manager["directPrimitives"], ["Runtime-only Plone permission"])
        self.assertEqual(catalogue["counts"]["roles"], len(source_roles))
        self.assertEqual(catalogue["counts"]["permissions"], 2)
        self.assertEqual(catalogue["counts"]["directGrants"], 1)
        self.assertEqual(
            catalogue["runtime"]["mode"], "assembled-runtime-with-source-provenance"
        )

    def test_senaite_runtime_catalogue_rejects_dangling_grant(self) -> None:
        runtime = self.root / "senaite-runtime.tsv"
        runtime.write_text(
            "ROLE\tManager\nPERMISSION\tManage users\nGRANT\tUnknown\tManage users\n"
        )
        with self.assertRaisesRegex(MODULE.ManifestError, "dangling role or permission"):
            MODULE._senaite_runtime_catalogue(
                runtime,
                {"releaseId": "candidate", "sourceRevision": "abc", "capturedAt": "now"},
                {"containers": []},
            )

    def test_runtime_readback_forwards_exact_scope(self) -> None:
        with mock.patch.object(MODULE.subprocess, "run") as run:
            result = MODULE.main(
                ["--root", str(ROOT), "readback", "--runtime", "--scope", "live"]
            )
        self.assertEqual(result, 0)
        run.assert_called_once()
        self.assertEqual(
            run.call_args.args[0],
            ["bash", "tools/verify-sekmet-access-profiles.sh", "--scope", "live"],
        )
        self.assertEqual(run.call_args.kwargs["env"]["SRX_DEPLOYMENT_SCOPE"], "live")

    def test_openmrs_superuser_and_provider_classification_are_native_inventory(self):
        path = self.root / "native.tsv"
        path.write_text("ROLE\tSystem Developer\tuuid\nROLE\tStaff\tuuid2\nPRIV\tManage Users\nPROVIDER_ROLE\tPrescribing Clinician\tprovider-uuid\t0\n")
        catalogue = MODULE._openmrs_runtime_catalogue(path, {})
        roles = {item["nativeId"]: item for item in catalogue["containers"]}
        self.assertEqual(["Manage Users"], roles["System Developer"]["effectivePrimitives"])
        self.assertTrue(roles["System Developer"]["nativeSuperuser"])
        self.assertEqual([], roles["Staff"]["effectivePrimitives"])
        self.assertEqual("provider-uuid", catalogue["providerRoleClassification"]["containers"][0]["uuid"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
