#!/usr/bin/env python3
"""Resolve org/clone_url/HEAD-sha/license for every repo in repo-list.txt and
write import-manifest.csv. Uses `gh api` directly per repo (no reliance on the
external inventory CSV, to avoid ambiguous-org / malformed-CSV issues)."""
import csv
import json
import subprocess
import sys
from pathlib import Path

# Derived from this file's own location so the tool works on any checkout.
# It was hardcoded to one developer's absolute path, which meant it could not
# run in a container, in CI, or on a second clone.
ROOT = str(Path(__file__).resolve().parent.parent)
LIST = f"{ROOT}/tools/repo-list.txt"
OUT = f"{ROOT}/import-manifest.csv"
UNRESOLVED = f"{ROOT}/tools/unresolved.txt"

# Explicit org for every repo - resolved from prior research (Ozone pom.xml,
# mekomsolutions/ozone-his GitHub orgs, and known upstream ownership
# module ownership) rather than guessed from a possibly-ambiguous inventory match.
ORG = {
    "openmrs-core": "openmrs",
    "openmrs-module-fhir2": "openmrs",
    "openmrs-module-legacyui": "openmrs",
    "openmrs-module-bedmanagement": "Bahmni",
    "openmrs-module-appointments": "Bahmni",
    "openmrs-module-teleconsultation": "Bahmni",
    "openmrs-module-stockmanagement": "openmrs",
    "openmrs-module-billing": "openmrs",
    "openmrs-module-tasks": "openmrs",
    "openmrs-module-oauth2login": "openmrs",
    "openmrs-esm-core": "openmrs",
    "openmrs-esm-patient-management": "openmrs",
    "openmrs-esm-patient-chart": "openmrs",
    "openmrs-esm-admin-tools": "openmrs",
    "openmrs-esm-form-engine-lib": "openmrs",
    "openmrs-esm-form-builder": "openmrs",
    "openmrs-esm-billing-app": "openmrs",
    "openmrs-esm-stock-management": "openmrs",
    "openmrs-esm-dispensing-app": "openmrs",
    "openmrs-esm-laboratory-app": "openmrs",
    "openmrs-esm-cohortbuilder-app": "openmrs",
    "openmrs-esm-chartsearchai": "openmrs",
    "openmrs-esm-patient-billing-status-app": "mekomsolutions",
    "openmrs-esm-patient-medical-supply-orders-app": "mekomsolutions",
    "openmrs-module-radiologyapp": "openmrs",
    "odoo-initializer": "mekomsolutions",
    "odoo-sale_order_price_recalculation": "mekomsolutions",
    "odoo-auto-rounding": "mekomsolutions",
    "odoo-archive-lot-numbers": "mekomsolutions",
    "odoo-fix-warehouse-creation": "mekomsolutions",
    "bulk-cancel-orders": "mekomsolutions",
    "odoo-sso-user-roles": "ozone-his",
    "eip-client": "ozone-his",
    "eip-odoo-openmrs": "ozone-his",
    "eip-openmrs-senaite": "ozone-his",
    "eip-openmrs-orthanc": "ozone-his",
    "eip-hcwathome-openmrs": "ozone-his",
    "eip-analytics-dhis2": "ozone-his",
    "eip-routes-ris": "mekomsolutions",
    "openmrs-dbsync": "mekomsolutions",
    "fhir-odoo": "ozone-his",
    "odoo-java-client": "mekomsolutions",
    "ozone-analytics": "ozone-his",
    "ozone-flink-jobs": "ozone-his",
    "ozone-analytics-queries": "ozone-his",
    "openmrs-module-reportingui": "openmrs",
    "openmrs-module-reportingcompatibility": "openmrs",
    "openmrs-contrib-android-client": "openmrs",
    "ozone": "ozone-his",
    "ozone-docker-compose": "ozone-his",
    "ozone-docker-embedded": "ozone-his",
    "keycloak-user-migration-helper": "mekomsolutions",
    "ozone-demo-data": "ozone-his",
    "ozone-docs": "ozone-his",
    "ozone-e2e": "ozone-his",
    "ozone-it": "ozone-his",
}


def gh_json(path):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return None


def main():
    rows = []
    unresolved = []
    with open(LIST) as f:
        pairs = [l.strip().split("|") for l in f if l.strip()]

    for target, repo in pairs:
        org = ORG.get(repo)
        if not org:
            unresolved.append(f"{target}|{repo} (no org mapping)")
            print(f"NO-ORG-MAP: {repo}")
            continue

        info = gh_json(f"repos/{org}/{repo}")
        if info is None or "default_branch" not in info:
            unresolved.append(f"{target}|{repo} (org={org}, repo lookup failed)")
            print(f"FAIL: {org}/{repo}")
            continue

        branch = info["default_branch"]
        clone_url = info["clone_url"]
        lic = (info.get("license") or {}).get("spdx_id") or "NOASSERTION"

        commit = gh_json(f"repos/{org}/{repo}/commits/{branch}")
        if commit is None or "sha" not in commit:
            unresolved.append(f"{target}|{repo} (org={org}, sha lookup failed)")
            print(f"NO-SHA: {org}/{repo}")
            continue

        sha = commit["sha"]
        rows.append([target, org, repo, clone_url, sha, f"HEAD:{branch}", lic])
        print(f"OK: {org}/{repo} @ {sha[:8]}")

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["target_path", "org", "repo", "clone_url", "pinned_commit_sha", "pinned_ref_label", "license"])
        w.writerows(rows)

    with open(UNRESOLVED, "w") as f:
        f.write("\n".join(unresolved))

    print("---")
    print(f"{len(rows)} resolved, {len(unresolved)} unresolved")
    print(f"Manifest: {OUT}")


if __name__ == "__main__":
    main()
