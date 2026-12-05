#!/usr/bin/env python3
"""Validate the single-owner Arabic localization architecture and coverage index."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CONTRACT = ROOT / "contracts/arabic-localization-coverage.yaml"
ASSEMBLY = ROOT / "deploy/application-component-lock.json"
ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff]")
PLACEHOLDER = re.compile(
    r"{{\s*[^{}]+?\s*}}|\$\{[^{}]+}|%\([^)]+\)[#0 +\-]?[0-9.]*(?:[diouxXeEfFgGcrs%])|"
    r"(?<!%)%(?:[#0 +\-]?[0-9.]*)?[diouxXeEfFgGcrs%]|\{[A-Za-z_][A-Za-z0-9_.-]*\}"
)


def load_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path.relative_to(ROOT)} is not valid JSON-compatible YAML: {exc}") from exc


def placeholders(value: object) -> list[str]:
    return sorted(PLACEHOLDER.findall(value)) if isinstance(value, str) else []


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_sha256(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def active_property_assignments(path: Path) -> int:
    assignments = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.lstrip()
        if not stripped or stripped.startswith(("#", "!")):
            continue
        if re.match(r"^[^#!\s:=]+\s*[=:]", stripped):
            assignments += 1
    return assignments


def check_senaite_native_language(failures: list[str]) -> None:
    """Bind SENAITE to Plone's one native request-language owner."""
    path = ROOT / "lab/senaite.core/src/senaite/core/profiles/default/registry.xml"
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as exc:
        failures.append(f"SENAITE native registry profile is unreadable: {exc}")
        return

    owners = [
        node
        for node in root.findall("records")
        if node.get("interface") == "plone.i18n.interfaces.ILanguageSchema"
        and node.get("prefix") == "plone"
    ]
    if len(owners) != 1:
        failures.append("SENAITE must have exactly one native Plone language registry owner")
        return

    values = {node.get("key"): node for node in owners[0].findall("value")}
    available_node = values.get("available_languages")
    available = (
        [element.text for element in available_node.findall("element")]
        if available_node is not None
        else []
    )
    if available != ["en", "ar"]:
        failures.append(f"SENAITE native available languages must be exactly en/ar: {available}")
    request_negotiation = values.get("use_request_negotiation")
    if request_negotiation is None or request_negotiation.text != "True":
        failures.append(
            "SENAITE must consume the ingress language through native request negotiation"
        )
    cookie_negotiation = values.get("use_cookie_negotiation")
    if cookie_negotiation is None or cookie_negotiation.text != "False":
        failures.append(
            "SENAITE independent native language-cookie negotiation must remain disabled"
        )

    reconciler = ROOT / "tools/reconcile-senaite-profile.sh"
    try:
        reconcile_source = reconciler.read_text(encoding="utf-8")
    except OSError as exc:
        failures.append(f"SENAITE retained-profile reconciler is unreadable: {exc}")
    else:
        required_reconcile_markers = [
            '"profile-senaite.core:default", "plone.app.registry"',
            "runImportStepFromProfile(",
            "transaction.abort()",
            "transaction.commit()",
            "list(settings.available_languages)",
            'COMPOSE=(bash "$ROOT/deploy/srx-compose.sh")',
            'expected_registered_version = "1002"',
            'expected_installed_version = ("1002",)',
            "registered_version != expected_registered_version",
            "installed_version != expected_installed_version",
            "portal_setup.upgradeProfile(profile_id, expected_registered_version)",
            "schema.get(field_name)",
            "getGlobalSiteManager().adapters.lookup(",
        ]
        missing = [
            marker for marker in required_reconcile_markers if marker not in reconcile_source
        ]
        if missing:
            failures.append(
                "SENAITE retained state must use the native registry-profile reconciler: "
                f"{missing}"
            )
        forbidden = [
            "docker compose",
            " mysql ",
            " mariadb ",
            " psql ",
            "schema.getfield(",
            "getglobalsitemanager().registered(",
        ]
        used = [marker for marker in forbidden if marker in reconcile_source.lower()]
        if used:
            failures.append(
                "SENAITE retained-profile reconciliation must not bypass the wrapper or "
                f"edit databases directly: {used}"
            )

    templates = [
        ROOT
        / "lab/senaite.core/src/senaite/core/browser/main_template/templates/main_template.pt",
        ROOT
        / "lab/senaite.core/src/senaite/core/browser/main_template/templates/ajax_main_template.pt",
    ]
    root_direction = re.compile(
        r"<html\b(?:(?!>).)*tal:attributes=\"lang lang;\s*"
        r"dir python:portal_state\.is_rtl\(\) and 'rtl' or 'ltr';\"",
        re.DOTALL,
    )
    for template in templates:
        try:
            source = template.read_text(encoding="utf-8")
        except OSError as exc:
            failures.append(
                f"SENAITE native document template is unreadable: "
                f"{template.relative_to(ROOT)}: {exc}"
            )
            continue
        if not root_direction.search(source):
            failures.append(
                "SENAITE native document root must expose Plone's resolved RTL direction: "
                f"{template.relative_to(ROOT)}"
            )


def check_superset_json_generator(failures: list[str]) -> None:
    generator = ROOT / "analytics/apache-superset/scripts/po2json.sh"
    try:
        with tempfile.TemporaryDirectory(prefix="srx-superset-po2json-") as raw_tmp:
            work = Path(raw_tmp)
            catalog = work / "superset/translations/ar/LC_MESSAGES/messages.po"
            prettier = work / "superset-frontend/node_modules/.bin/prettier"
            po2json = work / "bin/po2json"
            script = work / "scripts/po2json.sh"
            catalog.parent.mkdir(parents=True)
            prettier.parent.mkdir(parents=True)
            po2json.parent.mkdir(parents=True)
            script.parent.mkdir(parents=True)
            catalog.write_text('msgid "hello"\nmsgstr "مرحبا"\n', encoding="utf-8")
            po2json.write_text(
                "#!/bin/sh\n"
                "test \"$1\" = --domain && test \"$2\" = superset\n"
                "test \"$3\" = --format && test \"$4\" = jed1.x\n"
                "test -f \"$5\"\n"
                "printf '{}\\n' > \"$6\"\n",
                encoding="utf-8",
            )
            prettier.write_text(
                "#!/bin/sh\n"
                "test \"$1\" = --write && test -f \"$2\"\n",
                encoding="utf-8",
            )
            po2json.chmod(0o755)
            prettier.chmod(0o755)
            shutil.copy2(generator, script)
            env = os.environ.copy()
            env["PATH"] = str(po2json.parent) + os.pathsep + env.get("PATH", "")
            shell = env.get("SRX_BASH_BIN") or shutil.which("bash") or "/bin/sh"
            completed = subprocess.run(
                [shell, script.relative_to(work).as_posix()],
                cwd=work,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            generated = catalog.with_suffix(".json")
            if completed.returncode != 0 or not generated.is_file():
                detail = (completed.stderr or completed.stdout).strip()
                failures.append(
                    "Superset Arabic JSON generator failed its static fixture"
                    + (f": {detail}" if detail else "")
                )
    except OSError as exc:
        failures.append(f"Superset Arabic JSON generator fixture could not run: {exc}")


def check_superset_native_language(failures: list[str]) -> None:
    """Bind ingress negotiation to Superset/FAB's one native locale session."""
    path = ROOT / "analytics/superset-sso/srx/superset_config.py"
    try:
        source = path.read_text(encoding="utf-8")
    except OSError as exc:
        failures.append(f"Superset native runtime configuration is unreadable: {exc}")
        return

    required = [
        'LANGUAGES = {\n    "en":',
        '"ar": {"flag": "sa", "name": "العربية"}',
        "request.accept_languages.best_match(LANGUAGES)",
        'session.get("locale") != language',
        'session["locale"] = language',
        "app.before_request(sync_shared_language)",
        "FLASK_APP_MUTATOR = configure_shared_language",
    ]
    missing = [value for value in required if value not in source]
    if missing:
        failures.append(
            "Superset must map canonical ingress negotiation into its native FAB "
            f"locale session through FLASK_APP_MUTATOR; missing={missing}"
        )


def check_consultation_service_names(config: object, path: Path, failures: list[str]) -> None:
    """Admit Arabic in one concept file only as the one Arabic name of each billable consultation service (HIS-0027 D7)."""
    if not isinstance(config, dict) or not path.is_file():
        failures.append("consultation service Arabic names must name an existing concept file")
        return
    column = config.get("arabic_column")
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    members = {
        member
        for row in rows
        if row.get("Uuid") == config.get("concept_set_uuid")
        for member in (row.get("Members") or "").split(";")
        if member
    }
    if not members:
        failures.append("consultation service concept set has no members")
    for row in rows:
        uuid = row.get("Uuid") or ""
        outside = [key for key, value in row.items() if key != column and ARABIC.search(value or "")]
        if outside:
            failures.append(f"consultation concept {uuid} carries Arabic outside {column}: {outside}")
        arabic = (row.get(column) or "").strip()
        if uuid in members and not ARABIC.search(arabic):
            failures.append(f"consultation service {uuid} lacks its Arabic name")
        if uuid not in members and arabic:
            failures.append(f"concept {uuid} is not a consultation service but carries an Arabic name")


def check_openmrs_location_names(contract: dict[str, object], failures: list[str]) -> None:
    """Bind localized location display to one required native OpenMRS attribute."""
    config = contract.get("openmrs_location_names", {})
    if not isinstance(config, dict):
        failures.append("openmrs_location_names must be an object")
        return

    attribute_uuid = config.get("arabic_attribute_type_uuid")
    attribute_name = config.get("arabic_attribute_type_name")
    expected_locations = config.get("seeded_locations")
    expected_login_locations = config.get("login_locations")
    stock_locations = config.get("stock_module_locations")
    if not isinstance(attribute_uuid, str) or not isinstance(attribute_name, str):
        failures.append("OpenMRS Arabic location attribute identity is invalid")
        return
    if not isinstance(stock_locations, dict) or len(stock_locations) != 2:
        failures.append("OpenMRS stock-module Location inventory must contain exactly two rows")
        stock_locations = {}

    attribute_types_path = ROOT / str(config.get("initializer_attribute_types", ""))
    locations_path = ROOT / str(config.get("initializer_locations", ""))
    properties_path = ROOT / str(config.get("fhir_global_properties", ""))
    projection_path = ROOT / str(config.get("fhir_projection", ""))
    legacy_tag_path = ROOT / str(config.get("legacy_attribute_tag", ""))

    try:
        with attribute_types_path.open(encoding="utf-8-sig", newline="") as source:
            attribute_types = list(csv.DictReader(source))
        with locations_path.open(encoding="utf-8-sig", newline="") as source:
            location_rows = list(csv.reader(source))
    except (OSError, csv.Error) as exc:
        failures.append(f"OpenMRS location metadata is unreadable: {exc}")
        return

    if not location_rows:
        failures.append("OpenMRS locations CSV is empty")
        return
    location_headers = location_rows[0]
    ragged_rows = [
        f"{line_number}:{len(row)}"
        for line_number, row in enumerate(location_rows[1:], start=2)
        if len(row) != len(location_headers)
    ]
    if ragged_rows:
        failures.append(
            "OpenMRS locations CSV rows must match the header width "
            f"{len(location_headers)}: {ragged_rows}"
        )
        return
    locations = [dict(zip(location_headers, row)) for row in location_rows[1:]]

    matching_types = [row for row in attribute_types if row.get("Uuid") == attribute_uuid]
    if len(matching_types) != 1:
        failures.append("OpenMRS must define exactly one Arabic location attribute type")
    else:
        attribute_type = matching_types[0]
        expected_type = {
            "Entity name": "Location",
            "Name": attribute_name,
            "Min occurs": "1",
            "Max occurs": "1",
            "Datatype classname": "org.openmrs.customdatatype.datatype.FreeTextDatatype",
            "Display:en": attribute_name,
        }
        drift = {
            key: attribute_type.get(key)
            for key, value in expected_type.items()
            if attribute_type.get(key) != value
        }
        if drift:
            failures.append(f"OpenMRS Arabic location attribute type drifted: {drift}")
        if not ARABIC.search(attribute_type.get("Display:ar") or ""):
            failures.append("OpenMRS Arabic location attribute type lacks its native Arabic display")

    attribute_header = f"Attribute|{attribute_uuid}"
    if location_headers.count(attribute_header) != 1:
        failures.append("OpenMRS locations must have exactly one Arabic attribute column")
        return
    if len(locations) != expected_locations:
        failures.append(f"OpenMRS seeded location count drifted: {len(locations)} != {expected_locations}")

    uuids: set[str] = set()
    names: set[str] = set()
    login_locations = 0
    for row in locations:
        uuid = (row.get("Uuid") or "").strip()
        name = (row.get("Name") or "").strip()
        description = (row.get("Description") or "").strip()
        arabic_name = (row.get(attribute_header) or "").strip()
        if not uuid or uuid in uuids:
            failures.append(f"OpenMRS location has a missing or duplicate UUID: {uuid}")
        if not name or name in names:
            failures.append(f"OpenMRS location has a missing or duplicate canonical name: {name}")
        if ARABIC.search(name) or ARABIC.search(description):
            failures.append(f"OpenMRS canonical location fields contain Arabic: {uuid}")
        if not ARABIC.search(arabic_name):
            failures.append(f"OpenMRS location lacks a native Arabic display name: {uuid}")
        uuids.add(uuid)
        names.add(name)
        if (row.get("Tag|Login Location") or "").upper() == "TRUE":
            login_locations += 1
    if login_locations != expected_login_locations:
        failures.append(
            f"OpenMRS login location count drifted: {login_locations} != {expected_login_locations}"
        )

    for uuid, expected in stock_locations.items():
        if not isinstance(expected, dict):
            failures.append(f"OpenMRS stock-module Location contract is invalid: {uuid}")
            continue
        canonical_name = expected.get("canonical_name")
        native_tag = expected.get("native_tag")
        tag_header = f"Tag|{native_tag}"
        if (
            not isinstance(canonical_name, str)
            or not canonical_name
            or not isinstance(native_tag, str)
            or not native_tag
        ):
            failures.append(f"OpenMRS stock-module Location identity is invalid: {uuid}")
            continue
        if location_headers.count(tag_header) != 1:
            failures.append(f"OpenMRS stock-module native tag column drifted: {tag_header}")
            continue
        matching_rows = [row for row in locations if (row.get("Uuid") or "").strip() == uuid]
        if len(matching_rows) != 1:
            failures.append(f"OpenMRS stock-module Location row count drifted: {uuid}")
            continue
        row = matching_rows[0]
        if (row.get("Name") or "").strip() != canonical_name:
            failures.append(f"OpenMRS stock-module canonical Location name drifted: {uuid}")
        if (row.get(tag_header) or "").upper() != "TRUE":
            failures.append(f"OpenMRS stock-module native Location tag is missing: {uuid}")
        tagged_uuids = [
            (candidate.get("Uuid") or "").strip()
            for candidate in locations
            if (candidate.get(tag_header) or "").upper() == "TRUE"
        ]
        if tagged_uuids != [uuid]:
            failures.append(
                f"OpenMRS stock-module native Location tag ownership drifted: "
                f"{tag_header}={tagged_uuids}"
            )

    owners = []
    for path in ROOT.glob("**/*.csv"):
        try:
            if attribute_header in path.read_text(encoding="utf-8", errors="strict"):
                owners.append(path.relative_to(ROOT).as_posix())
        except (OSError, UnicodeDecodeError):
            continue
    if owners != [locations_path.relative_to(ROOT).as_posix()]:
        failures.append(f"OpenMRS Arabic location values have parallel CSV owners: {owners}")

    try:
        properties = {
            node.findtext("property"): node.findtext("value")
            for node in ET.parse(properties_path).getroot().findall("./globalProperties/globalProperty")
        }
    except (OSError, ET.ParseError) as exc:
        failures.append(f"FHIR global properties are unreadable: {exc}")
        properties = {}
    if properties.get("fhir2.locationArabicDisplayAttributeTypeUuid") != attribute_uuid:
        failures.append("FHIR Arabic location attribute global property drifted")

    try:
        projection = projection_path.read_text(encoding="utf-8")
    except OSError as exc:
        failures.append(f"FHIR Location projection is unreadable: {exc}")
        projection = ""
    required_projection_markers = [
        "LOCATION_ARABIC_DISPLAY_ATTRIBUTE_TYPE",
        "getActiveAttributesByLocationsAndAttributeTypeUuid",
        '"ar".equals(locale.getLanguage())',
        "locationAttributes.size() != 1",
        "has a blank Arabic display name",
        "FHIR Location writes require the canonical English locale",
    ]
    missing_markers = [marker for marker in required_projection_markers if marker not in projection]
    if missing_markers:
        failures.append(f"FHIR Arabic Location projection is not fail-closed: {missing_markers}")

    try:
        legacy_tag = legacy_tag_path.read_text(encoding="utf-8")
    except OSError as exc:
        failures.append(f"LegacyUI generic attribute tag is unreadable: {exc}")
        legacy_tag = ""
    required_tag_markers = [
        'var="attributeTypeDisplay"',
        'code="org.openmrs.${attributeType[\'class\'].simpleName}.${attributeType.uuid}"',
        'text="${attributeType.name}"',
        'value="${ attributeTypeDisplay }"',
    ]
    missing_tag_markers = [marker for marker in required_tag_markers if marker not in legacy_tag]
    if missing_tag_markers:
        failures.append(
            "LegacyUI generic attribute tag does not consume native metadata display: "
            f"{missing_tag_markers}"
        )
    if 'value="${ attributeType.name }"' in legacy_tag:
        failures.append("LegacyUI generic attribute tag still renders the raw type name directly")


def main() -> int:
    failures: list[str] = []
    warnings: list[str] = []
    try:
        raw = CONTRACT.read_text(encoding="utf-8")
        contract = load_json(CONTRACT)
        assembly = load_json(ASSEMBLY)
    except (OSError, ValueError) as exc:
        print(f"ARABIC_LOCALIZATION=FAIL {exc}", file=sys.stderr)
        return 1

    if not isinstance(contract, dict) or contract.get("schema_version") != 1:
        failures.append("coverage contract schema_version must be 1")
        contract = {}
    if ARABIC.search(raw):
        failures.append("coverage contract duplicates Arabic text; it must contain references only")
    if contract.get("locale") != "ar":
        failures.append("canonical Arabic locale must be ar")
    if contract.get("status") not in {"in_progress", "complete"}:
        failures.append("coverage status must be in_progress or complete")

    selection = contract.get("canonical_selection", {})
    if selection != {
        "key": "sekmet-language",
        "values": ["en", "ar"],
        "selector_path": "/login",
        "authenticated_change": "coordinated_logout_then_login",
    }:
        failures.append("canonical selection contract drifted from login-only en/ar ownership")

    domains = contract.get("native_domains")
    expected_domains = {"portal", "keycloak", "openmrs_legacy", "odoo", "senaite", "superset"}
    if not isinstance(domains, dict) or set(domains) != expected_domains:
        failures.append("native_domains must enumerate exactly the six non-O3 active owners")
        domains = {}

    generated: set[str] = set()
    referenced: set[str] = set()
    for name, domain in domains.items():
        if not isinstance(domain, dict) or not isinstance(domain.get("loader"), str):
            failures.append(f"native domain {name} has no native loader identity")
            continue
        for value in domain.get("editable_sources", []):
            if not isinstance(value, str) or not value:
                failures.append(f"native domain {name} has an invalid editable source")
                continue
            if value in referenced:
                failures.append(f"editable Arabic source is owned twice: {value}")
            referenced.add(value)
        for value in domain.get("generated_artifacts", []):
            if isinstance(value, str):
                generated.add(value)

    for value in sorted(generated):
        if (ROOT / value).exists():
            failures.append(f"generated Arabic artifact is committed as a second source: {value}")

    legacy = domains.get("openmrs_legacy", {}) if isinstance(domains, dict) else {}
    message_chain = legacy.get("message_source_chain", {}) if isinstance(legacy, dict) else {}
    activator_value = (
        message_chain.get("initializer_activator") if isinstance(message_chain, dict) else None
    )
    expected_activator = (
        "platform/openmrs-module-initializer/api/src/main/java/org/openmrs/module/initializer/"
        "InitializerActivator.java"
    )
    if (
        activator_value != expected_activator
        or message_chain.get("fallback") != "existing-active-openmrs-message-source"
    ):
        failures.append("LegacyUI must preserve the existing OpenMRS message source under Initializer")
    else:
        activator_source = (ROOT / activator_value).read_text(encoding="utf-8")
        required_chain_markers = [
            "getActiveMessageSource()",
            "messageSource.setParentMessageSource(activeMessageSource)",
            "messageSourceService.setActiveMessageSource(messageSource)",
        ]
        if any(marker not in activator_source for marker in required_chain_markers):
            failures.append("Initializer native OpenMRS message-source fallback implementation drifted")

    expected_shells = [
        "platform/openmrs-module-legacyui/omod/src/main/webapp/template/headerFull.jsp",
        "platform/openmrs-module-legacyui/omod/src/main/webapp/template/headerMinimal.jsp",
    ]
    if legacy.get("document_shells") != expected_shells:
        failures.append("LegacyUI native document-shell inventory drifted")
    for shell_value in expected_shells:
        shell = ROOT / shell_value
        source = shell.read_text(encoding="utf-8") if shell.is_file() else ""
        if (
            'lang="${htmlLanguage}" xml:lang="${htmlLanguage}" dir="${htmlDirection}"' not in source
            or '"ar".equals(htmlLanguage) ? "rtl" : "ltr"' not in source
        ):
            failures.append(f"LegacyUI shell lacks native language direction: {shell_value}")
    rtl_value = legacy.get("rtl_stylesheet")
    if rtl_value != "platform/openmrs-module-legacyui/omod/src/main/webapp/resources/css/style.css":
        failures.append("LegacyUI RTL stylesheet owner drifted")
    else:
        rtl_source = (ROOT / rtl_value).read_text(encoding="utf-8")
        if 'html[dir="rtl"]' not in rtl_source:
            failures.append("LegacyUI RTL stylesheet does not follow the native document direction")
        if "max-width: 100%" not in rtl_source or "box-sizing: border-box" not in rtl_source:
            failures.append("LegacyUI RTL shell does not constrain its native page boxes")

    legacy_footer = ROOT / "platform/openmrs-module-legacyui/omod/src/main/webapp/template/footerFull.jsp"
    footer_source = legacy_footer.read_text(encoding="utf-8") if legacy_footer.is_file() else ""
    if 'id="localeOptions"' in footer_source or "getPresentationLocales()" in footer_source:
        failures.append("LegacyUI footer exposes a second language selector")

    core_arabic = ROOT / "platform/openmrs-core/api/src/main/resources/messages_ar.properties"
    core_arabic_source = core_arabic.read_text(encoding="utf-8") if core_arabic.is_file() else ""
    if "User.password.forgot=نسيت كلمة المرور" not in core_arabic_source:
        failures.append("LegacyUI forgot-password label is not Arabic in the native core catalog")

    # The launcher renders its cards from the application registry, so the
    # approved wording is checked where it now lives.
    registry = json.loads(
        (ROOT / "contracts/sekmet-iam/applications.json").read_text(encoding="utf-8")
    )
    laboratory = next(
        (app for app in registry["applications"] if app["id"] == "senaite"), {}
    )
    laboratory_card_source = json.dumps(laboratory.get("launcher", {}), ensure_ascii=False)
    if "طلبات المختبر عبر معمل سيكمت." not in laboratory_card_source:
        failures.append("portal laboratory card does not use the approved Arabic wording")
    if "سينايت" in laboratory_card_source:
        failures.append("portal Arabic laboratory card exposes the SENAITE implementation brand")

    appointments_root = ROOT / (
        "frontend-o3/openmrs-esm-patient-management/packages/esm-appointments-app"
    )
    appointments_source = (
        appointments_root
        / "src/appointments/common-components/appointments-table.component.tsx"
    ).read_text(encoding="utf-8")
    appointments_ar = json.loads(
        (appointments_root / "translations/ar.json").read_text(encoding="utf-8")
    )
    if (
        "ariaLabel={t('selectAllRows', 'Select all rows')}" not in appointments_source
        or "ariaLabel={t('selectRow', 'Select row')}" not in appointments_source
        or appointments_ar.get("selectAllRows") != "تحديد جميع الصفوف"
        or appointments_ar.get("selectRow") != "تحديد الصف"
    ):
        failures.append("O3 appointment row selectors are not owned by the native translation catalog")

    senaite_dashboard = ROOT / "lab/senaite.core/src/senaite/core/browser/dashboard/dashboard.py"
    senaite_dashboard_source = senaite_dashboard.read_text(encoding="utf-8")
    if "t(_('of'), to_utf8=False)" not in senaite_dashboard_source:
        failures.append("SENAITE dashboard concatenates the untranslated native 'of' message id")

    superset_menu = ROOT / "analytics/apache-superset/superset-frontend/src/features/home/Menu.tsx"
    superset_empty = ROOT / "analytics/apache-superset/superset-frontend/src/features/home/EmptyState.tsx"
    menu_source = superset_menu.read_text(encoding="utf-8")
    empty_source = superset_empty.read_text(encoding="utf-8")
    if "{t(label)}" not in menu_source or "{t(child.label)}" not in menu_source:
        failures.append("Superset native menu labels bypass its translation loader")
    if "welcomeTableCreateLabel(tableName)" not in empty_source or ".slice(0, tableName.length - 1)" in empty_source:
        failures.append("Superset empty-state buttons derive untranslated enum labels")

    for relative in (
        "erp/odoo-core/addons/mail/i18n/ar.po",
        "erp/odoo-core/addons/mrp/i18n/ar.po",
        "erp/odoo-core/addons/purchase/i18n/ar.po",
        "erp/odoo-core/addons/stock/i18n/ar.po",
    ):
        source = (ROOT / relative).read_text(encoding="utf-8")
        if 'msgid "Starred"\nmsgstr "المميزة بنجمة"' not in source:
            failures.append(f"Odoo native Starred wording is not normalized: {relative}")

    required_validation = legacy.get("required_attribute_validation", {})
    expected_required_validation = {
        "validator": (
            "platform/openmrs-core/api/src/main/java/org/openmrs/validator/"
            "BaseCustomizableValidator.java"
        ),
        "error_summary": (
            "platform/openmrs-module-legacyui/omod/src/main/webapp/tags/errorNotify.tag"
        ),
        "metadata_message_pattern": "org.openmrs.<AttributeType>.<uuid>",
    }
    if required_validation != expected_required_validation:
        failures.append("LegacyUI required-attribute localization ownership drifted")
    else:
        validator_source = (ROOT / required_validation["validator"]).read_text(encoding="utf-8")
        summary_source = (ROOT / required_validation["error_summary"]).read_text(encoding="utf-8")
        required_validator_markers = [
            "DefaultMessageSourceResolvable",
            '"org.openmrs." + Hibernate.getClass(at).getSimpleName() + "." + at.getUuid()',
            'new Object[] { attributeTypeDisplay }',
        ]
        if any(marker not in validator_source for marker in required_validator_markers):
            failures.append("OpenMRS required-attribute error no longer uses native metadata display")
        if 'arguments="${error.arguments}"' not in summary_source:
            failures.append("LegacyUI shared error summary drops native validation arguments")

    legacy_receipts = legacy.get("catalog_receipts", []) if isinstance(legacy, dict) else []
    if not isinstance(legacy_receipts, list):
        failures.append("OpenMRS LegacyUI catalog_receipts must be a list")
        legacy_receipts = []
    receipt_catalogs: set[str] = set()
    reachable_total = 0
    for receipt in legacy_receipts:
        if not isinstance(receipt, dict):
            failures.append("OpenMRS LegacyUI catalog receipt is not an object")
            continue
        catalog_value = receipt.get("catalog")
        if not isinstance(catalog_value, str) or catalog_value in receipt_catalogs:
            failures.append(f"duplicate or invalid LegacyUI catalog receipt: {catalog_value}")
            continue
        receipt_catalogs.add(catalog_value)
        catalog = ROOT / catalog_value
        english_value = receipt.get("english")
        if not catalog.is_file():
            failures.append(f"LegacyUI native Arabic catalog is missing: {catalog_value}")
            continue
        if not isinstance(english_value, str) or not (ROOT / english_value).is_file():
            failures.append(f"LegacyUI English owner is missing for {catalog_value}: {english_value}")
        expected_digest = receipt.get("sha256")
        if not isinstance(expected_digest, str) or sha256(catalog) != expected_digest:
            failures.append(f"LegacyUI reviewed catalog digest drifted: {catalog_value}")
        expected_assignments = receipt.get("active_assignments")
        actual_assignments = active_property_assignments(catalog)
        if actual_assignments != expected_assignments:
            failures.append(
                f"LegacyUI active assignment count drifted for {catalog_value}: "
                f"{actual_assignments} != {expected_assignments}"
            )
        required = receipt.get("required_reachable_keys")
        if not isinstance(required, int) or required < 0:
            failures.append(f"LegacyUI reachable-key count is invalid for {catalog_value}")
        else:
            reachable_total += required
        variants = sorted(catalog.parent.glob("messages_ar*.properties"))
        unexpected = [path.relative_to(ROOT).as_posix() for path in variants if path != catalog]
        if unexpected:
            failures.append(f"parallel LegacyUI Arabic catalogs exist beside {catalog_value}: {unexpected}")

    editable_legacy = legacy.get("editable_sources", []) if isinstance(legacy, dict) else []
    if set(editable_legacy) != receipt_catalogs:
        failures.append(
            "LegacyUI editable sources differ from reviewed catalog receipts: "
            f"missing={sorted(receipt_catalogs - set(editable_legacy))} "
            f"extra={sorted(set(editable_legacy) - receipt_catalogs)}"
        )
    if reachable_total != legacy.get("reachable_keys"):
        failures.append(
            f"LegacyUI reachable-key total drifted: {reachable_total} != {legacy.get('reachable_keys')}"
        )
    for source_value in legacy.get("zero_reachable_message_sources", []):
        source = ROOT / source_value
        if not source.is_file():
            failures.append(f"zero-reachable LegacyUI message owner is missing: {source_value}")
            continue
        invented = source.with_name("messages_ar.properties")
        if invented.exists():
            failures.append(
                "zero-reachable LegacyUI owner gained an unreviewed Arabic catalog: "
                f"{invented.relative_to(ROOT)}"
            )
    locked_omods = assembly.get("assemblies", {}).get("openmrsOmods", []) if isinstance(assembly, dict) else []
    expected_assembly_digest = legacy.get("openmrs_omods_sha256")
    if (
        not isinstance(expected_assembly_digest, str)
        or json_sha256(locked_omods) != expected_assembly_digest
    ):
        failures.append("LegacyUI OpenMRS OMOD assembly drifted from its reachability review")
    if not isinstance(locked_omods, list) or len(locked_omods) != legacy.get("active_omod_owners"):
        failures.append("LegacyUI active OMOD count differs from the exact assembly lock")
    no_bundle = legacy.get("no_message_bundle_omod_owners", [])
    if not isinstance(no_bundle, list) or not set(no_bundle).issubset(set(locked_omods)):
        failures.append("LegacyUI no-message-bundle owners differ from the exact assembly lock")

    locked = assembly.get("assemblies", {}).get("o3Modules", {}) if isinstance(assembly, dict) else {}
    entries = contract.get("o3_mfes")
    indexed: dict[str, dict[str, object]] = {}
    if not isinstance(entries, list):
        failures.append("o3_mfes must be a list")
        entries = []
    for entry in entries:
        if not isinstance(entry, dict):
            failures.append("o3_mfes contains a non-object entry")
            continue
        package = entry.get("package")
        if not isinstance(package, str) or package in indexed:
            failures.append(f"duplicate or invalid O3 package entry: {package}")
            continue
        indexed[package] = entry
    if set(indexed) != set(locked):
        failures.append(
            "O3 coverage differs from the exact assembly lock: "
            f"missing={sorted(set(locked) - set(indexed))} extra={sorted(set(indexed) - set(locked))}"
        )

    missing_catalogs = 0
    equal_values = 0
    missing_keys = 0
    variant_catalogs = 0
    placeholder_mismatches: list[str] = []
    for package, version in sorted(locked.items()):
        entry = indexed.get(package)
        if not entry:
            continue
        if entry.get("version") != version:
            failures.append(f"{package}: indexed version {entry.get('version')} != locked {version}")
        catalog_value = entry.get("catalog")
        if not isinstance(catalog_value, str) or not catalog_value.endswith("/translations/ar.json"):
            failures.append(f"{package}: catalog is not its native translations/ar.json sibling")
            continue
        if catalog_value in referenced:
            failures.append(f"editable Arabic source is owned twice: {catalog_value}")
        referenced.add(catalog_value)
        catalog = ROOT / catalog_value
        package_json = catalog.parent.parent / "package.json"
        if not package_json.is_file():
            failures.append(f"{package}: package.json missing beside indexed native catalog")
            continue
        package_data = load_json(package_json)
        if not isinstance(package_data, dict) or package_data.get("name") != package:
            failures.append(f"{package}: indexed catalog belongs to a different package")
        variants = sorted(catalog.parent.glob("ar*.json"))
        variant_catalogs += sum(path.name != "ar.json" for path in variants)
        if not catalog.is_file():
            missing_catalogs += 1
            if entry.get("state") != "missing":
                failures.append(f"{package}: missing catalog is not recorded as missing")
            continue
        if entry.get("state") != "present":
            failures.append(f"{package}: present catalog is not recorded as present")
        ar_data = load_json(catalog)
        if not isinstance(ar_data, dict) or any(not isinstance(k, str) for k in ar_data):
            failures.append(f"{package}: Arabic catalog must be one flat JSON object")
            continue
        en_path = catalog.with_name("en.json")
        if en_path.is_file():
            en_data = load_json(en_path)
            if isinstance(en_data, dict):
                missing_keys += len(set(en_data) - set(ar_data))
                for key in set(en_data) & set(ar_data):
                    if ar_data[key] == en_data[key]:
                        equal_values += 1
                    if placeholders(ar_data[key]) != placeholders(en_data[key]):
                        placeholder_mismatches.append(f"{package}:{key}")

    if contract.get("status") == "complete":
        if missing_catalogs or missing_keys or variant_catalogs or placeholder_mismatches:
            failures.append(
                "completed coverage still has "
                f"missing_catalogs={missing_catalogs} missing_keys={missing_keys} "
                f"legacy_arabic_variants={variant_catalogs} "
                f"placeholder_mismatches={len(placeholder_mismatches)}"
            )
    else:
        if variant_catalogs:
            warnings.append(f"legacy_arabic_variants_to_consolidate={variant_catalogs}")
        if placeholder_mismatches:
            warnings.append(f"placeholder_mismatches_to_fix={len(placeholder_mismatches)}")

    consultation_names = contract.get("clinical_english_only", {}).get("consultation_service_names", {})
    consultation_path = ROOT / str(consultation_names.get("path", ""))
    check_consultation_service_names(consultation_names, consultation_path, failures)
    for pattern in contract.get("clinical_english_only", {}).get("path_globs", []):
        if not isinstance(pattern, str):
            failures.append("clinical English-only glob must be a string")
            continue
        for path in ROOT.glob(pattern):
            if path == consultation_path:
                continue
            if path.is_file():
                try:
                    content = path.read_text(encoding="utf-8", errors="strict")
                except UnicodeDecodeError:
                    failures.append(f"clinical English-only source is not UTF-8: {path.relative_to(ROOT)}")
                    continue
                if ARABIC.search(content):
                    failures.append(f"clinical English-only source contains Arabic: {path.relative_to(ROOT)}")

    check_openmrs_location_names(contract, failures)

    superset = domains.get("superset", {}) if isinstance(domains, dict) else {}
    if superset and superset.get("editable_sources") != [
        "analytics/apache-superset/superset/translations/ar/LC_MESSAGES/messages.po"
    ]:
        failures.append("Superset must have messages.po as its one editable Arabic source")
    check_superset_json_generator(failures)
    check_superset_native_language(failures)
    check_senaite_native_language(failures)

    if failures:
        for failure in failures:
            print(f"ARABIC_LOCALIZATION_ERROR: {failure}", file=sys.stderr)
        return 1
    detail = " ".join(warnings)
    print(
        "ARABIC_LOCALIZATION=PASS "
        f"status={contract.get('status')} domains={len(domains)} o3={len(indexed)} "
        f"missing_o3={missing_catalogs} missing_o3_keys={missing_keys} "
        f"equal_o3_values={equal_values} {detail}".rstrip()
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
