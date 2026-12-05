#!/usr/bin/env python3
"""Assert the rendered Compose shape before a candidate is activated.

Every fact here is decidable from `compose config --format json` and the
tracked service list. None of it needs a running container, so failing it after
activation only tells us later what was already knowable - and costs a full
deployment to learn. These checks moved out of tools/verify-d20-runtime.sh,
which keeps everything that genuinely requires live state: credentials being
accepted or rejected, readbacks, routing, restart stability and provenance.

This is a single owner, not a second copy. The assertions were removed from the
runtime verifier in the same change.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

EIP_SSO_SERVICES = ("eip-openmrs-senaite", "eip-odoo-openmrs", "eip-openmrs-orthanc")


def fail(reason: str, detail: str = "") -> None:
    suffix = f" {detail}" if detail else ""
    print(f"COMPOSE_SHAPE=FAIL reason={reason}{suffix}", file=sys.stderr)


def check_eip_sso_readiness(config: dict, failures: list[str]) -> None:
    services = config.get("services", {})
    for name in EIP_SSO_SERVICES:
        service = services.get(name)
        if service is None:
            continue
        depends = (service.get("depends_on") or {}).get("keycloak") or {}
        environment = service.get("environment") or {}
        if depends.get("condition") != "service_healthy":
            failures.append("eip-sso-readiness")
            fail("eip-sso-readiness", name)
        if str(environment.get("MANAGEMENT_HEALTH_JMS_ENABLED")) != "false":
            failures.append("eip-jms-health")
            fail("eip-jms-health", name)


def check_analytics_wiring(config: dict, failures: list[str]) -> None:
    services = config.get("services", {})
    for name, prefix in (
        ("superset", "srx-his/superset:"),
        ("analytics", "srx-his/analytics:"),
        ("analytics-connect", "srx-his/analytics-connect:"),
    ):
        service = services.get(name)
        if service is None:
            continue
        if not str(service.get("image", "")).startswith(prefix):
            failures.append("analytics-source-image")
            fail("analytics-source-image", name)
    superset = services.get("superset") or {}
    if ((superset.get("depends_on") or {}).get("keycloak") or {}).get("condition") != "service_healthy":
        if "superset" in services:
            failures.append("analytics-sso-ordering")
            fail("analytics-sso-ordering", "superset")
    migration = services.get("analytics-migration") or {}
    reconcile = (migration.get("depends_on") or {}).get("analytics-db-reconcile") or {}
    if "analytics-migration" in services and reconcile.get("condition") != "service_completed_successfully":
        failures.append("analytics-database-ordering")
        fail("analytics-database-ordering", "analytics-migration")


def check_orthanc_shape(config: dict, pacs_host: str, quota: str, failures: list[str]) -> None:
    services = config.get("services", {})
    if "orthanc" not in services:
        return
    if not re.fullmatch(r"[1-9][0-9]*", quota or ""):
        failures.append("invalid-storage-quota")
        fail("invalid-storage-quota", quota or "unset")
    orthanc = services.get("orthanc") or {}
    auth = services.get("orthanc-auth-service") or {}
    eip = services.get("eip-openmrs-orthanc") or {}
    substitution = (services.get("env-substitution") or {}).get("environment") or {}

    if orthanc.get("ports"):
        failures.append("orthanc-public-port")
        fail("orthanc-public-port")
    if ((orthanc.get("depends_on") or {}).get("orthanc-auth-service") or {}).get("condition") != "service_healthy":
        failures.append("orthanc-auth-ordering")
        fail("orthanc-auth-ordering")
    test = ((orthanc.get("healthcheck") or {}).get("test")) or []
    if not any("/system" in str(part) for part in test):
        failures.append("orthanc-healthcheck")
        fail("orthanc-healthcheck")
    if eip and ((eip.get("depends_on") or {}).get("orthanc") or {}).get("condition") != "service_healthy":
        failures.append("orthanc-eip-ordering")
        fail("orthanc-eip-ordering")
    if auth.get("ports"):
        failures.append("orthanc-auth-public-port")
        fail("orthanc-auth-public-port")

    auth_env = auth.get("environment") or {}
    scheme = substitution.get("SERVER_SCHEME") or "https"
    expected_root = f"{scheme}://{pacs_host}/ohif/"
    if auth_env.get("PUBLIC_OHIF_ROOT") != expected_root:
        failures.append("ohif-publication")
        fail("ohif-publication", str(auth_env.get("PUBLIC_OHIF_ROOT")))
    if auth_env.get("OHIF_DATA_SOURCE") != "dicom-web":
        failures.append("ohif-data-source")
        fail("ohif-data-source")

    for key in ("ORTHANC_HOSTNAME", "ORTHANC_AUTH_SERVICE_PASSWORD"):
        value = substitution.get(key)
        if not value:
            failures.append("substitution-missing")
            fail("substitution-missing", key)
        elif value == "${" + key + "}":
            failures.append("substitution-unresolved")
            fail("substitution-unresolved", key)
    accepted_val = substitution.get("ORTHANC_ACCEPTED_HOSTNAME")
    if accepted_val == "${ORTHANC_ACCEPTED_HOSTNAME}":
        failures.append("substitution-unresolved")
        fail("substitution-unresolved", "ORTHANC_ACCEPTED_HOSTNAME")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compose-json", required=True,
                        help="rendered `compose config --format json`, or - for stdin")
    parser.add_argument("--pacs-host", default="")
    parser.add_argument("--storage-quota", default="")
    args = parser.parse_args()

    raw = sys.stdin.read() if args.compose_json == "-" else Path(args.compose_json).read_text(encoding="utf-8")
    try:
        config = json.loads(raw)
    except ValueError as exc:
        fail("unreadable-compose-json", str(exc))
        return 1

    failures: list[str] = []
    check_eip_sso_readiness(config, failures)
    check_analytics_wiring(config, failures)
    if args.pacs_host:
        check_orthanc_shape(config, args.pacs_host, args.storage_quota, failures)

    if failures:
        print(f"COMPOSE_SHAPE=FAIL failures={len(failures)}", file=sys.stderr)
        return 1
    print(f"COMPOSE_SHAPE=PASS services={len(config.get('services', {}))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
