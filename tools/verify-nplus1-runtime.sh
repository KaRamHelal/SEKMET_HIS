#!/usr/bin/env bash
# Optional exact-release static N+1 shape gate.
# The historical filename is retained so the existing opt-in entrypoint is strengthened in place.
# This script parses source only: it never imports or executes application code or contacts runtime state.
set -eu
set -o pipefail

ROOT="${SRX_NPLUS1_REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
STATE_ROOT="${SRX_STATE_ROOT:-/opt/srx-his-state}"
EXPECTED_SOURCE=""
EXPECTED_RELEASE=""

usage() {
  echo "usage: $0 --expected-source <sha> --expected-release <release-id>" >&2
}

while (($#)); do
  case "$1" in
    --expected-source) EXPECTED_SOURCE="${2:-}"; shift 2 ;;
    --expected-release) EXPECTED_RELEASE="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) usage; exit 2 ;;
  esac
done

[ -f "$ROOT/deploy/srx-compose.sh" ] || {
  echo "ERROR: N+1 static gate requires a valid repository checkout" >&2
  exit 78
}
[ -n "$EXPECTED_SOURCE" ] && [ -n "$EXPECTED_RELEASE" ] || {
  echo "ERROR: expected source and release are required" >&2
  exit 78
}
case "$EXPECTED_SOURCE" in
  *[!0-9a-f]*|'') echo "ERROR: expected source must be a Git SHA" >&2; exit 78 ;;
esac
case "$EXPECTED_RELEASE" in
  *[!A-Za-z0-9._-]*|'') echo "ERROR: invalid release id" >&2; exit 78 ;;
esac
[ "$(git -C "$ROOT" branch --show-current)" = main ] || {
  echo "ERROR: VPS checkout must be main" >&2
  exit 78
}
[ -z "$(git -C "$ROOT" status --porcelain=v1 --untracked-files=all)" ] || {
  echo "ERROR: VPS checkout is dirty" >&2
  exit 86
}

ACTIVE="$STATE_ROOT/active-release.env"
[ -f "$ACTIVE" ] || {
  echo "ERROR: active release receipt is absent" >&2
  exit 69
}
active_value() { sed -n "s/^$1=//p" "$ACTIVE" | tail -n1; }
[ "$(active_value SRX_SOURCE_REVISION)" = "$EXPECTED_SOURCE" ] || {
  echo "ERROR: active source does not match expected source" >&2
  exit 79
}
[ "$(active_value SRX_RELEASE_TAG)" = "$EXPECTED_RELEASE" ] || {
  echo "ERROR: active release does not match expected release" >&2
  exit 79
}

git -C "$ROOT" cat-file -e "${EXPECTED_SOURCE}^{commit}" 2>/dev/null || {
  echo "ERROR: expected release source commit is not retained in the VPS repository" >&2
  exit 79
}

SOURCE_ROOT="$(mktemp -d /tmp/srx-nplus1-source.XXXXXX)"
report_tmp=""
cleanup() {
  [ -z "$report_tmp" ] || rm -f -- "$report_tmp"
  case "$SOURCE_ROOT" in
    /tmp/srx-nplus1-source.*) rm -r -- "$SOURCE_ROOT" ;;
  esac
}
trap cleanup EXIT

git -C "$ROOT" archive "$EXPECTED_SOURCE" -- \
  platform/sekmet-authority-portal/authority.py \
  erp/srx-addons/srx_hospital_finance/models/approvals.py \
  erp/srx-addons/srx_hospital_finance/models/requisition.py \
  erp/srx-addons/srx_hospital_finance/views/hospital_finance_rc3_views.xml \
  | tar -x -C "$SOURCE_ROOT" || {
    echo "ERROR: exact release source files could not be extracted" >&2
    exit 79
  }

AUTHORITY_SOURCE="$SOURCE_ROOT/platform/sekmet-authority-portal/authority.py"
APPROVALS_SOURCE="$SOURCE_ROOT/erp/srx-addons/srx_hospital_finance/models/approvals.py"
REQUISITION_SOURCE="$SOURCE_ROOT/erp/srx-addons/srx_hospital_finance/models/requisition.py"
FINANCE_VIEWS="$SOURCE_ROOT/erp/srx-addons/srx_hospital_finance/views/hospital_finance_rc3_views.xml"
for required_source in "$AUTHORITY_SOURCE" "$APPROVALS_SOURCE" "$REQUISITION_SOURCE" "$FINANCE_VIEWS"; do
  [ -f "$required_source" ] || {
    echo "ERROR: exact release source is missing $required_source" >&2
    exit 79
  }
done

evidence_dir="$STATE_ROOT/history/nplus1-static"
mkdir -p "$evidence_dir"
report="$evidence_dir/${EXPECTED_RELEASE}.json"
report_tmp="$report.tmp.$$"

detector_revision="$(git -C "$ROOT" rev-parse HEAD)"
detector_sha256="$(sha256sum "$0" | awk '{print $1}')"

if python3 - "$AUTHORITY_SOURCE" "$APPROVALS_SOURCE" "$REQUISITION_SOURCE" "$FINANCE_VIEWS" \
  "$EXPECTED_SOURCE" "$EXPECTED_RELEASE" "$detector_revision" "$detector_sha256" "$report_tmp" <<'PY'
import ast
import datetime as dt
import json
import os
import pathlib
import sys
import xml.etree.ElementTree as ET

(
    authority_path,
    approvals_path,
    requisition_path,
    views_path,
    expected_source,
    expected_release,
    detector_revision,
    detector_sha256,
    report_path,
) = sys.argv[1:]


def parse_python(path):
    return ast.parse(pathlib.Path(path).read_text(encoding="utf-8"), filename=path)


def method(tree, class_name, method_name):
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child.name == method_name:
                    return child
    raise ValueError(f"missing method {class_name}.{method_name}")


def target_names(target):
    if isinstance(target, ast.Name):
        return {target.id}
    names = set()
    for child in ast.iter_child_nodes(target):
        names.update(target_names(child))
    return names


def called_name(call):
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    if isinstance(call.func, ast.Name):
        return call.func.id
    return None


class CallSites(ast.NodeVisitor):
    def __init__(self, names):
        self.names = set(names)
        self.loops = []
        self.sites = []

    def visit_For(self, node):
        self.visit(node.iter)
        self.loops.append(target_names(node.target))
        for child in node.body:
            self.visit(child)
        self.loops.pop()
        for child in node.orelse:
            self.visit(child)

    visit_AsyncFor = visit_For

    def _visit_comprehension(self, node, value_nodes):
        pushed = 0
        for generator in node.generators:
            self.visit(generator.iter)
            self.loops.append(target_names(generator.target))
            pushed += 1
            for condition in generator.ifs:
                self.visit(condition)
        for value in value_nodes:
            self.visit(value)
        for _ in range(pushed):
            self.loops.pop()

    def visit_ListComp(self, node):
        self._visit_comprehension(node, [node.elt])

    def visit_SetComp(self, node):
        self._visit_comprehension(node, [node.elt])

    def visit_GeneratorExp(self, node):
        self._visit_comprehension(node, [node.elt])

    def visit_DictComp(self, node):
        self._visit_comprehension(node, [node.key, node.value])

    def visit_Call(self, node):
        if called_name(node) in self.names:
            self.sites.append(
                {
                    "call": called_name(node),
                    "line": node.lineno,
                    "loopVariables": sorted(set().union(*self.loops) if self.loops else set()),
                }
            )
        self.generic_visit(node)


def calls(tree, class_name, method_name, *names):
    visitor = CallSites(names)
    visitor.visit(method(tree, class_name, method_name))
    return visitor.sites


def count(sites, required=(), excluded=()):
    required = set(required)
    excluded = set(excluded)
    return sum(
        1
        for site in sites
        if required.issubset(site["loopVariables"])
        and excluded.isdisjoint(site["loopVariables"])
    )


def coefficient(name, actual, maximum, repeated_by, sites):
    return {
        "kind": "static-call-site-coefficient",
        "name": name,
        "actual": actual,
        "maximum": maximum,
        "repeatedBy": repeated_by,
        "withinDeclaredShape": actual <= maximum,
        "sites": sites,
    }


def context(name, value):
    return {
        "kind": "use-case-context",
        "name": name,
        "value": value,
        "informational": True,
    }


def scenario(identifier, use_case, intended_shape, observations):
    within = all(item.get("withinDeclaredShape", True) for item in observations)
    return {
        "id": identifier,
        "useCase": use_case,
        "intendedShape": intended_shape,
        "classification": "within_declared_shape" if within else "static_shape_exceeded",
        "observations": observations,
    }


def view_facts(path):
    root = ET.parse(path).getroot()
    surfaces = {}
    editors = set()
    for record in root.findall(".//record[@model='ir.ui.view']"):
        model_field = record.find("./field[@name='model']")
        arch = record.find("./field[@name='arch']")
        if model_field is None or arch is None or not model_field.text:
            continue
        model_name = model_field.text.strip()
        for surface in ("form", "tree"):
            for container in arch.findall(f".//{surface}"):
                for button in container.findall(".//button[@name]"):
                    surfaces.setdefault((model_name, button.attrib["name"]), set()).add(surface)
        for field in arch.findall(".//form//field[@name='line_ids']"):
            if any(tree.attrib.get("editable") for tree in field.findall(".//tree")):
                editors.add(model_name)
    return surfaces, editors


authority = parse_python(authority_path)
approvals = parse_python(approvals_path)
requisition = parse_python(requisition_path)
surfaces, editors = view_facts(views_path)

fixture_mode = os.environ.get("SRX_NPLUS1_FIXTURE_MODE") == "1"
try:
    fixture_extra = int(os.environ.get("SRX_NPLUS1_FIXTURE_EXTRA_CALLS", "1")) if fixture_mode else 0
except ValueError as error:
    raise ValueError("SRX_NPLUS1_FIXTURE_EXTRA_CALLS must be an integer") from error
if fixture_extra < 0:
    raise ValueError("SRX_NPLUS1_FIXTURE_EXTRA_CALLS must not be negative")

effective_sites = calls(authority, "Keycloak", "effective_client_roles", "admin")
refund_line_search = calls(approvals, "SrxRefundRequestLine", "_check_available_to_request", "search")
refund_line_check = calls(approvals, "SrxRefundRequestLine", "_check_refund_line", "_check_available_to_request")
refund_lock = calls(approvals, "SrxRefundRequest", "_srx_lock_workflow", "execute")
refund_quantity_search = calls(approvals, "SrxRefundRequest", "_check_requested_quantities", "search")
refund_quantity_execute = calls(approvals, "SrxRefundRequest", "_check_requested_quantities", "execute")
refund_submit = calls(approvals, "SrxRefundRequest", "action_submit", "_check_requested_quantities")
location_search = calls(requisition, "SrxStockRequisition", "_location_is_within", "search_count")
requester_scope = calls(requisition, "SrxStockRequisition", "_check_requester_scope", "_location_is_within")
operator_scope = calls(requisition, "SrxStockRequisition", "_check_operator_scope", "_location_is_within")
requisition_submit = calls(requisition, "SrxStockRequisition", "action_submit", "_check_requester_scope")
requisition_approve = calls(requisition, "SrxStockRequisition", "action_approve", "_check_operator_scope")
requisition_transfer = calls(requisition, "SrxStockRequisition", "action_create_transfer", "_check_operator_scope")

scenarios = [
    scenario(
        "authority-effective-client-roles",
        "Read effective roles for one user across managed clients",
        "one client-list call plus at most one role-read call per client",
        [
            coefficient("fixed admin calls", count(effective_sites, excluded=("client",)), 1, "invocation", effective_sites),
            coefficient(
                "per-client admin calls",
                count(effective_sites, required=("client",)) + fixture_extra,
                1,
                "client",
                effective_sites,
            ),
        ],
    ),
    scenario(
        "odoo-refund-draft-line-validation",
        "Validate an interactively edited draft refund line against other active requests",
        "at most one active-refund lookup per edited line; this form constraint is intentionally line-shaped",
        [
            coefficient("per-line search calls", count(refund_line_search, required=("line",)), 1, "edited refund line", refund_line_search),
            coefficient("per-line availability checks", count(refund_line_check, required=("line",)), 1, "edited refund line", refund_line_check),
            context("editable refund line form", "srx.refund.request" in editors),
        ],
    ),
    scenario(
        "odoo-refund-submit",
        "Submit one or more refund requests with distinct invoice lines",
        "one workflow lock, one invoice-line lock per request, and at most one active-refund lookup per distinct invoice line",
        [
            coefficient("workflow lock execute calls", count(refund_lock), 1, "action invocation", refund_lock),
            coefficient("per-request invoice lock execute calls", count(refund_quantity_execute, required=("request",), excluded=("invoice_line",)), 1, "request", refund_quantity_execute),
            coefficient("per-invoice-line searches", count(refund_quantity_search, required=("request", "invoice_line")), 1, "request and distinct invoice line", refund_quantity_search),
            coefficient("per-request validation calls", count(refund_submit, required=("request",)), 1, "request", refund_submit),
            context("submit button surfaces", sorted(surfaces.get(("srx.refund.request", "action_submit"), set()))),
        ],
    ),
    scenario(
        "odoo-requisition-requester-scope",
        "Submit a requisition after checking destination and configured source scope",
        "two location-hierarchy checks per requisition; product-line count does not multiply scope queries",
        [
            coefficient("hierarchy query implementation sites", count(location_search), 1, "scope check", location_search),
            coefficient("per-requisition hierarchy checks", count(requester_scope, required=("requisition",)), 2, "requisition", requester_scope),
            coefficient("per-requisition requester-scope calls", count(requisition_submit, required=("requisition",)), 1, "requisition", requisition_submit),
            context("submit button surfaces", sorted(surfaces.get(("srx.stock.requisition", "action_submit"), set()))),
            context("editable requisition line form", "srx.stock.requisition" in editors),
        ],
    ),
    scenario(
        "odoo-requisition-operator-scope",
        "Approve or create a transfer after checking both route locations",
        "two location-hierarchy checks per requisition, invoked once by each form action",
        [
            coefficient("per-requisition hierarchy checks", count(operator_scope, required=("requisition",)), 2, "requisition", operator_scope),
            coefficient("approve scope calls", count(requisition_approve, required=("requisition",)), 1, "requisition", requisition_approve),
            coefficient("transfer scope calls", count(requisition_transfer, required=("requisition",)), 1, "requisition", requisition_transfer),
            context("approve button surfaces", sorted(surfaces.get(("srx.stock.requisition", "action_approve"), set()))),
            context("transfer button surfaces", sorted(surfaces.get(("srx.stock.requisition", "action_create_transfer"), set()))),
        ],
    ),
]

review = any(item["classification"] != "within_declared_shape" for item in scenarios)
report = {
    "schemaVersion": 2,
    "evidenceClass": "advisory-opt-in-static",
    "sourceRevision": expected_source,
    "releaseId": expected_release,
    "detectorRevision": detector_revision,
    "detectorSha256": detector_sha256,
    "observedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
    "analysisMethod": "Python AST and Odoo view XML structure; no application code imported or executed",
    "fixtureMode": fixture_mode,
    "result": "REVIEW" if review else "PASS",
    "interpretation": (
        "A REVIEW result proves only that an enrolled static call-site shape exceeded its declared use-case shape; "
        "it does not establish an N+1 query bug or authorize a production change."
    ),
    "scenarios": scenarios,
    "notEvaluated": [
        {
            "scope": "synthetic direct calls to private Odoo helpers on multi-record recordsets",
            "reason": "not an established public use case and therefore excluded to avoid a false positive",
        },
        {
            "scope": "Odoo FHIR hydration",
            "reason": "already owned by existing behavioral guards; this optional gate does not duplicate them",
        },
        {
            "scope": "product synchronization, SENAITE result ingestion, and Orthanc study handling",
            "reason": "their current per-product, per-analysis, and per-study work is intentional use-case shape",
        },
    ],
}
pathlib.Path(report_path).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
sys.exit(1 if review else 0)
PY
then
  mv -f -- "$report_tmp" "$report"
  report_tmp=""
  echo "NPLUS1_STATIC_SCENARIO=PASS"
  echo "NPLUS1_STATIC=PASS"
  echo "NPLUS1_STATIC_REPORT=$report"
  exit 0
else
  status=$?
  if [ -f "$report_tmp" ]; then
    mv -f -- "$report_tmp" "$report"
    report_tmp=""
    echo "NPLUS1_STATIC_SCENARIO=REVIEW"
    echo "NPLUS1_STATIC=REVIEW"
    echo "NPLUS1_STATIC_REPORT=$report"
  fi
  exit "$status"
fi
