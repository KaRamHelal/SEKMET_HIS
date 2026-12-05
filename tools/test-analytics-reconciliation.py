#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import re
import stat
import subprocess
import tempfile
import unittest
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "analytics_reconciliation", ROOT / "tools/analytics-reconciliation.py"
)
assert SPEC and SPEC.loader
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class AnalyticsReconciliationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="srx-analytics-reconcile-")
        base = pathlib.Path(self.temporary.name)
        self.repo = base / "repo"
        self.state = base / "state"
        self.distro = base / "distro"
        self.environment = base / "application.env"
        (self.repo / "deploy/compose").mkdir(parents=True)
        (self.repo / "deploy/compose/docker-compose-analytics.yml").write_text("analytics-v1\n")
        (self.distro / "srx-runtime/deploy").mkdir(parents=True)
        (self.distro / "srx-runtime/deploy/analytics-one-shot-reconcile.sh").write_text("wrapper-v1\n")
        (self.distro / "srx-runtime/deploy/kafka-topic-reconcile.sh").write_text("kafka-v1\n")
        (self.distro / "configs/analytics/liquibase/analytics").mkdir(parents=True)
        (self.distro / "configs/analytics/liquibase/analytics/changelog.xml").write_text("migration-v1\n")
        (self.distro / "configs/superset/assets").mkdir(parents=True)
        (self.distro / "configs/superset/assets/metadata.yaml").write_text("dashboard-v1\n")
        self.environment.write_text("ANALYTICS_DB_PASSWORD=fixture-secret\n")
        release = self.state / "releases/release-1"
        release.mkdir(parents=True)
        manifest = release / "manifest.json"
        manifest.write_text(
            json.dumps(
                {
                    "buildUnits": {
                        "analytics-connect-setup": {"imageId": "sha256:connect-v1"},
                        "superset": {"imageId": "sha256:superset-v1"},
                    }
                }
            )
        )
        (self.state / "live-stack.json").write_text(
            json.dumps(
                {
                    "activeRelease": "release-1",
                    "sourceRevision": "a" * 40,
                    "manifestPath": str(manifest),
                }
            )
        )
        (self.state / "receipt.key").write_bytes(b"k" * 32)
        os.chmod(self.state / "receipt.key", 0o600)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def digest(self, service: str) -> str:
        with mock.patch.dict(os.environ, {"ANALYTICS_CREATE_TOPICS": "one,two"}, clear=False):
            return module.compute_digest(service, self.repo, self.state, self.distro, self.environment)

    def test_receipt_is_hmac_only_atomic_and_mode_0600(self) -> None:
        digest = self.digest("superset-init")
        module.record_receipt(self.state, "superset-init", digest)
        receipt = module.receipt_path(self.state, "superset-init")
        self.assertEqual(receipt.read_text().strip(), digest)
        self.assertNotIn("fixture-secret", receipt.read_text())
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(receipt.stat().st_mode), 0o600)
        self.assertTrue(module.receipt_matches(self.state, "superset-init", digest))

    def test_source_secret_and_image_changes_invalidate_digest(self) -> None:
        initial = self.digest("superset-init")
        self.environment.write_text("ANALYTICS_DB_PASSWORD=rotated\n")
        self.assertNotEqual(initial, self.digest("superset-init"))
        self.environment.write_text("ANALYTICS_DB_PASSWORD=fixture-secret\n")
        manifest = pathlib.Path(json.loads((self.state / "live-stack.json").read_text())["manifestPath"])
        value = json.loads(manifest.read_text())
        value["buildUnits"]["superset"]["imageId"] = "sha256:superset-v2"
        manifest.write_text(json.dumps(value))
        self.assertNotEqual(initial, self.digest("superset-init"))

    def test_forced_failure_cannot_leave_old_success(self) -> None:
        digest = self.digest("kafka-setup")
        module.record_receipt(self.state, "kafka-setup", digest)
        module.invalidate_receipt(self.state, "kafka-setup")
        result = subprocess.run(
            [
                os.environ.get("SRX_BASH_BIN", "bash"),
                (ROOT / "deploy/analytics-one-shot-reconcile.sh").as_posix(),
                "kafka-setup",
                os.environ.get("SRX_BASH_BIN", "bash"),
                "-c",
                "exit 17",
            ],
            env={**os.environ, "SRX_ANALYTICS_RECONCILE_SKIP": "0"},
            check=False,
        )
        self.assertEqual(result.returncode, 17)
        self.assertFalse(module.receipt_path(self.state, "kafka-setup").exists())

    def test_skip_does_not_execute_native_body(self) -> None:
        marker = pathlib.Path(self.temporary.name) / "native-ran"
        result = subprocess.run(
            [
                os.environ.get("SRX_BASH_BIN", "bash"),
                (ROOT / "deploy/analytics-one-shot-reconcile.sh").as_posix(),
                "analytics-migration",
                os.environ.get("SRX_BASH_BIN", "bash"),
                "-c",
                f"touch {marker.as_posix()}",
            ],
            env={**os.environ, "SRX_ANALYTICS_RECONCILE_SKIP": "1"},
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("ANALYTICS_RECONCILE=SKIP", result.stdout)
        self.assertFalse(marker.exists())

    def test_odoo_connector_starts_after_odoo_loaded_its_registry(self) -> None:
        # The first Odoo snapshot holds read locks far longer than the 15 s
        # Odoo allows its startup module update for schema changes; running
        # both at once left Odoo without a registry (HIS-0020 D213).
        analytics = (ROOT / "deploy/compose/docker-compose-analytics.yml").read_text()
        setup = analytics.split("  analytics-connect-setup:", 1)[1].split("\n  superset-init:", 1)[0]
        self.assertRegex(setup, r"\n      odoo:\n        condition: service_healthy\n")
        odoo = (ROOT / "ozone/ozone-docker-compose/docker-compose-odoo.yml").read_text()
        service = odoo.split("\n  odoo:\n", 1)[1].split("\nvolumes:", 1)[0]
        health = service.split("    healthcheck:", 1)[1].split("\n    image:", 1)[0]
        self.assertIn("/web/login?no_autologin=1", health)
        self.assertNotIn("/web/health", health)

    def test_odoo_connector_captures_consumed_tables_but_not_import_uploads(self) -> None:
        # Odoo's import wizard stores each uploaded file in base_import_import;
        # the 6.2 MB drug catalogue made an 8.3 MB record above Kafka's 1 MB
        # limit and killed the connector (HIS-0020 D212).
        setup = (
            ROOT / "analytics/ozone-flink-jobs/development/setup-connect/setup-connect.sh"
        ).read_text()
        odoo = setup.split("/connectors/odoo-connector/config/", 1)[1].split("}'", 1)[0]
        include = re.search(r'"table.include.list": "([^"]+)"', odoo).group(1)
        pattern = re.compile(include.replace("\\\\", "\\"))
        golden = (ROOT / "deploy/golden.env").read_text()
        topics = next(
            line.split("=", 1)[1]
            for line in golden.splitlines()
            if line.startswith("ANALYTICS_CREATE_TOPICS=")
        ).split(",")
        consumed = sorted(
            "public." + topic.split(".", 2)[2] for topic in topics if topic.startswith("erp.public.")
        )
        self.assertTrue(consumed)
        for table in consumed:
            self.assertTrue(pattern.fullmatch(table), table)
        for table in ("public.base_import_import", "public.base_import_mapping", "public.base_import_module"):
            self.assertIsNone(pattern.fullmatch(table), table)

    def test_repository_wiring_preserves_authorized_boundary(self) -> None:
        compose = (ROOT / "deploy/compose/docker-compose-analytics.yml").read_text()
        postgres_reconcile = (ROOT / "deploy/analytics-postgres-reconcile.sh").read_text()
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text()
        setup = (
            ROOT / "analytics/ozone-flink-jobs/development/setup-connect/setup-connect.sh"
        ).read_text()
        d20 = (ROOT / "tools/verify-d20-runtime.sh").read_text()
        egypt = (ROOT / "tools/verify-egypt-v2-runtime.sh").read_text()
        contract = json.loads((ROOT / "deploy/stack-contract.json").read_text())
        maven_inputs = (ROOT / "tools/maven-input-paths.sh").read_text()
        pom = (ROOT / "analytics/ozone-flink-jobs/pom.xml").read_text()
        for service in module.SERVICES:
            self.assertIn(f'"{service}"', compose)
            self.assertIn(service, wrapper)
        self.assertIn('KAFKA_LOG_RETENTION_MS: "31556736000"', compose)
        db_reconcile = compose.split("  analytics-db-reconcile:", 1)[1].split(
            "\n  analytics-migration:", 1
        )[0]
        connect = compose.split("  analytics-connect:", 1)[1].split(
            "\n  analytics:", 1
        )[0]
        self.assertIn("ODOO_DATABASE: ${ODOO_DATABASE}", db_reconcile)
        self.assertIn(
            "${DISTRO_PATH}/configs/analytics/dsl/flattening/tables/odoo:/analytics/odoo-source-tables:ro",
            db_reconcile,
        )
        self.assertIn("analytics-db-reconcile:", connect)
        self.assertIn("condition: service_completed_successfully", connect)
        for marker in (
            "ODOO_ANALYTICS_TABLES_PATH",
            "REPLICA IDENTITY FULL",
            "relreplident",
            "DELETE FROM public.sale_order_lines",
            "comm -23",
            "ANALYTICS_ODOO_RECONCILE=PASS",
        ):
            self.assertIn(marker, postgres_reconcile)
        self.assertEqual(
            postgres_reconcile.count('--set=table_name="$table"'),
            3,
        )
        self.assertNotRegex(postgres_reconcile, r"-c .*:'table_name'")
        self.assertNotIn("analytics/ozone-flink-jobs/development/connect", contract["buildUnits"]["analytics-connect"]["inputs"])
        self.assertEqual(contract["buildUnits"]["analytics-connect"]["dependsOn"], ["runtime-artifacts"])
        self.assertNotIn("deploy/analytics-one-shot-reconcile.sh", maven_inputs)
        self.assertNotIn("deploy/analytics-postgres-reconcile.sh", maven_inputs)
        self.assertNotIn("deploy/kafka-topic-reconcile.sh", maven_inputs)
        self.assertIn("overlay_analytics_runtime_files", wrapper)
        self.assertIn('cp -a "$REPO_ROOT/deploy/$helper"', wrapper)
        for helper in (
            "analytics-one-shot-reconcile.sh",
            "analytics-postgres-reconcile.sh",
            "kafka-topic-reconcile.sh",
        ):
            self.assertIn(helper, wrapper)
        self.assertIn("<skip>${skipTests}</skip>", pom)
        self.assertLess(wrapper.index("invalidate"), wrapper.index('if [ "$command" = up ]'))
        for marker in (
            "--recover-failed",
            "restart?includeTasks=true&onlyFailed=true",
            'all(.tasks[]; .state == "RUNNING")',
            "ANALYTICS_CONNECTOR_RESTART=RETRY",
        ):
            self.assertIn(marker, setup)
        self.assertIn("run --rm --no-deps", wrapper)
        self.assertIn("/opt/setup-connect.sh --recover-failed", wrapper)
        self.assertLess(
            wrapper.index("run_deploy_release_step compose-convergence"),
            wrapper.index("run_deploy_release_step analytics-connector-reconciliation"),
        )
        self.assertLess(
            wrapper.index("run_deploy_release_step analytics-connector-reconciliation"),
            wrapper.index("run_deploy_release_step d20-runtime"),
        )
        for verifier in (d20, egypt):
            self.assertIn('all(.tasks[]; .state == "RUNNING")', verifier)

    def test_compose_failure_still_finalizes_successful_one_shots(self) -> None:
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text()
        up_block = wrapper.split('if [ "$command" = up ]; then', 1)[1].split(
            'if [ "$command" = release-status ]; then', 1
        )[0]
        compose_call = '"${compose[@]}" "$@" || compose_status=$?'
        finalizer_call = (
            'finalize_analytics_reconciliation "$compose_status" '
            "|| finalize_status=$?"
        )
        original_failure = 'if [ "$compose_status" -ne 0 ]; then\n    exit "$compose_status"'
        finalizer_failure = 'if [ "$finalize_status" -ne 0 ]; then\n    exit "$finalize_status"'
        self.assertIn("compose_status=0", up_block)
        self.assertIn(compose_call, up_block)
        self.assertIn("finalize_status=0", up_block)
        self.assertIn(finalizer_call, up_block)
        self.assertIn(original_failure, up_block)
        self.assertIn(finalizer_failure, up_block)
        self.assertIn(
            "ANALYTICS_RECONCILE_DEFER service=$service "
            "reason=compose-failed-before-start",
            wrapper,
        )
        self.assertIn('if [ "$compose_status" -ne 0 ]; then', wrapper)
        self.assertLess(up_block.index(compose_call), up_block.index(finalizer_call))
        self.assertLess(up_block.index(finalizer_call), up_block.index(original_failure))
        self.assertLess(up_block.index(original_failure), up_block.index("release-state.py"))


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False).result
    if result.wasSuccessful():
        print("ANALYTICS_RECONCILIATION_TEST=PASS")
    else:
        raise SystemExit(1)
