#!/usr/bin/env python3
"""Fail when a supported browser shell is not wired to the SEKMET brand."""

from __future__ import annotations

import base64
import csv
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]


REQUIRED_FILES = [
    "deploy/branding/i18n.js",
    "deploy/branding/about/index.html",
    "deploy/branding/about/styles.css",
    "deploy/branding/login/index.html",
    "deploy/branding/apps/index.html",
    "deploy/branding/legal_sources/index.html",
    "deploy/branding/errors/403.html",
    "deploy/branding/errors/404.html",
    "deploy/branding/errors/50x.html",
    "erp/odoo-core/addons/web/static/img/logo2.png",
    "lab/senaite.monkeypatches/src/senaite/monkeypatches/static/senaite.svg",
    "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/theme.properties",
    "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/resources/js/sekmet-demo-login.js",
    "ozone/ozone/distro/configs/orthanc/initializer_config/branding/sekmet-branding.css",
    "ozone/ozone/distro/configs/keycloak/themes/carbon/login/messages/messages_ar.properties",
    "ozone/ozone/distro/configs/openmrs/initializer_config/globalproperties/sekmet-locales.xml",
    "erp/odoo-sso-user-roles/views/res_users_views.xml",
]


TEXT_EXPECTATIONS = {
    "deploy/branding/i18n.js": [
        'a[href="/login/start"], a[href^="/login/start?"]',
        'url.searchParams.set("kc_locale", selected)',
        'title.dataset.titleAr',
    ],
    "deploy/branding/login/index.html": [
        'href="/about"',
        # About SEKMET is a prominent container at the top of both public
        # pages, not a footer line under the fold.
        'class="about-banner"',
        "Welcome to SEKMET",
        "مرحباً بك في سيكمت",
        'href="/login/start"',
        "Sign in securely",
        'data-title-ar="تسجيل الدخول — سيكمت"',
    ],
    # The launcher is a template: its cards are rendered per person by the IAM
    # middleware from the application registry. Pinning card titles or hrefs
    # here would reinstate the hardcoded list this page stopped being.
    "deploy/branding/apps/index.html": [
        'href="/about"',
        "Choose your workspace",
        "اختر مساحة العمل",
        "<!-- sekmet-app-cards -->",
        # The workplaces section is rendered from the same projection: one card
        # per role the person holds, opening where that role works.
        "<!-- sekmet-workplace-cards -->",
        'data-section="workplaces"',
        'class="about-banner"',
        'data-title-ar="التطبيقات — سيكمت"',
    ],
    "deploy/branding/about/index.html": [
        'data-title-ar="عن سيكمت — منظومة معلومات المستشفى"',
        'data-lang="en"',
        'data-lang="ar" hidden',
        'data-select-language="en"',
        'data-select-language="ar"',
        'src="/__sekmet_branding/i18n.js"',
        'href="/__sekmet_branding/about/styles.css"',
        'src="/__sekmet_branding/assets/sekmet_logo.svg"',
        'href="/legal_sources"',
        'href="/login"',
    ],
    "deploy/branding/legal_sources/index.html": [
        'id="radiology-components"',
        "Radiology components, versions, licences and sources",
        "مكونات الأشعة والإصدارات والتراخيص والمصادر",
        "Orthanc Auth Service",
        "Stone Web Viewer",
        "Online3DViewer",
        "OHIF Viewer is for investigational use only",
        "VolView is for investigational use only",
        "عارض OHIF مخصص للاستخدام الاستقصائي فقط",
        "عارض VolView مخصص للاستخدام الاستقصائي فقط",
    ],
    "imaging/orthanc-stone-web-viewer/Applications/StoneWebViewer/WebApplication/index.html": [
        "SEKMET Radiology — DICOM Viewer (Stone)",
        'href="/favicon.ico"',
        "orthanc-server.com",
        "Intended use",
        "User preferences",
    ],
    "imaging/ohif-viewers/platform/app/public/html-templates/index.html": [
        "SEKMET Radiology — DICOM Viewer (OHIF)",
    ],
    "imaging/orthanc-ohif/Sources/app-config-user.js": [
        "whiteLabeling:",
        "createLogoComponentFn",
        "assets/favicon-32x32.png",
        "investigationalUseDialog:",
        "option: 'configure'",
    ],
    "imaging/ohif-viewers/extensions/default/src/customizations/aboutModalCustomization.tsx": [
        "SEKMET Radiology",
        "/legal_sources#radiology-components",
    ],
    "imaging/volview/index.html": [
        "SEKMET Radiology — Volume Viewer",
        'href="/favicon.ico"',
    ],
    "imaging/volview/src/components/AboutBox.vue": [
        "About VolView",
        "kitware.com",
        "/legal_sources#radiology-components",
    ],
    "imaging/orthanc-wsi/ViewerPlugin/WebApplication/viewer.html": [
        "SEKMET Radiology — Whole Slide Viewer",
        'href="/favicon.ico"',
    ],
    "imaging/orthanc-stl/WebApplications/o3dv.html": [
        "SEKMET Radiology — STL Viewer",
        'href="/favicon.ico"',
    ],
    "imaging/orthanc-explorer-2/WebApplication/src/locales/en.json": [
        '"view_in_stone": "DICOM Viewer (Stone)"',
        '"view_in_ohif": "DICOM Viewer (OHIF)"',
        '"view_in_ohif_vr": "3D Viewer (OHIF)"',
        '"view_in_ohif_tmtv": "TMTV Viewer (OHIF)"',
        '"view_in_ohif_seg": "Segmentation Viewer (OHIF)"',
        '"view_in_volview": "Volume Viewer (VolView)"',
        '"view_in_wsi_viewer": "Whole Slide Viewer"',
        '"view_in_stl_viewer": "STL Viewer"',
    ],
    "imaging/orthanc-explorer-2/WebApplication/src/locales/ar.json": [
        '"view_in_stone": "عارض DICOM ‏(Stone)"',
        '"view_in_ohif": "عارض DICOM ‏(OHIF)"',
        '"view_in_ohif_vr": "عارض ثلاثي الأبعاد ‏(OHIF)"',
        '"view_in_ohif_tmtv": "عارض TMTV ‏(OHIF)"',
        '"view_in_ohif_seg": "عارض التجزئة ‏(OHIF)"',
        '"view_in_volview": "عارض حجمي ‏(VolView)"',
        '"view_in_wsi_viewer": "عارض الشرائح الكاملة"',
        '"view_in_stl_viewer": "عارض STL"',
    ],
    "ozone/ozone-docker-compose/proxy/default.conf.template": [
        "server_name ${SEKMET_PORTAL_HOSTNAME};",
        "server_name ${O3_HOSTNAME};",
        "location = /about {",
        "try_files /about/index.html =404;",
        "location = /login {",
        "try_files /login/index.html =404;",
        "location = /apps {",
        "proxy_pass http://$sekmet_authority;",
        'proxy_cookie_path /openmrs "/; Domain=${SEKMET_COOKIE_DOMAIN}";',
        "legacy_openmrs_cookie_expiry",
        "location ~ ^/openmrs/spa/(.*)$ { return 308 /$1; }",
        "proxy_pass http://$frontend;",
        "realms/sekmet/",
        "map $http_cookie $sekmet_cookie_language {",
        r'  "~*(?:^|;\s*)sekmet-language=(?<sekmet_cookie_value>en|ar)(?:;|$)" $sekmet_cookie_value;',
        "map $sekmet_cookie_language $sekmet_accept_language {",
    ],
    "deploy/compose/docker-compose-build.yml": [
        "SPA_PATH: /",
        "API_URL: /openmrs",
        "SPA_CONFIG_URLS: ${SRX_SPA_CONFIG_URLS}",
    ],
    "deploy/compose/docker-compose-proxy.yml": [
        "env-substitution:",
        "SERVER_SCHEME: ${SERVER_SCHEME}",
        "O3_HOSTNAME: ${O3_HOSTNAME}",
        "ODOO_HOSTNAME: ${ODOO_HOSTNAME}",
        "SENAITE_HOSTNAME: ${SENAITE_HOSTNAME}",
        "SUPERSET_HOSTNAME: ${SUPERSET_HOSTNAME}",
    ],
    "deploy/compose/docker-compose-orthanc-proxy.yml": [
        "env-substitution:",
        "ORTHANC_HOSTNAME: ${ORTHANC_HOSTNAME}",
        "ORTHANC_ACCEPTED_HOSTNAME: ${ORTHANC_ACCEPTED_HOSTNAME}",
    ],
    "deploy/compose/zz-orthanc.conf.template": [
        "server_name ${ORTHANC_HOSTNAME} ${ORTHANC_ACCEPTED_HOSTNAME};",
    ],
    "ozone/ozone-docker-compose/docker-compose-orthanc.yml": [
        "ORTHANC_AUTH_SERVICE_PASSWORD=${ORTHANC_AUTH_SERVICE_PASSWORD}",
    ],
    "ozone/ozone-docker-compose/docker-compose-keycloak.yml": [
        "ORTHANC_ACCEPTED_PUBLIC_URL=${SERVER_SCHEME}://${ORTHANC_ACCEPTED_HOSTNAME}",
    ],
    "erp/odoo-sso-user-roles/views/res_users_views.xml": [
        'inherit_id="web.webclient_bootstrap"',
        't-set="html_data"',
        "request.env.user.lang.replace('_', '-')",
        "request.env['res.lang']._lang_get(request.env.user.lang).direction",
    ],
    "platform/openmrs-distro-referenceapplication/frontend/spa-build-config.json": [
        '"spaPath": "$SPA_PATH"',
        '"importmap": "/importmap.json"',
        '"routes": "/routes.registry.json"',
    ],
    "testing/ozone-e2e/e2e/tests/sekmet-branded-milestone.spec.ts": [
        "Welcome to SEKMET",
        "SEKMET Clinical",
        "SEKMET ERP",
        "SEKMET Laboratory",
        "SEKMET Analytics",
        "SEKMET Radiology",
        "process.env.KEYCLOAK_URL_DEV",
        "process.env.O3_URL_DEV",
        "process.env.ODOO_URL_DEV",
        "process.env.SENAITE_URL_DEV",
        "process.env.SUPERSET_URL_DEV",
        "process.env.ORTHANC_URL_DEV",
        "sekmet-demo-login",
    ],
    "testing/ozone-e2e/e2e/tests/openmrs-orthanc-flows.spec.ts": [
        "new OpenMRS(page)",
        "new Orthanc(page)",
        "await openmrs.login()",
        "expect.poll",
    ],
    "tools/verify-sekmet-milestone.sh": [
        "SEKMET_TEST_USERNAME=sekmettest",
        "sekmet-branded-milestone.spec.ts",
        "SEKMET_BRANDED_MILESTONE=PASS",
        "ORTHANC_URL_DEV",
    ],
    "tools/verify-d20-transactions.sh": [
        "SEKMET_TEST_USERNAME",
        "SEKMET_TEST_PASSWORD",
        'OZONE_USERNAME="${OZONE_USERNAME:-$SEKMET_TEST_USERNAME}"',
    ],
    "tools/run-ozone-e2e.sh": [
        "playwright:v1.59.1-noble@sha256:b0ab6f3cb99aa7803adbc14d9027ec1785fc6e433b97e134e0f8fe61683b6b53",
        "yarn install --frozen-lockfile",
        "srx-his-ozone-e2e-node-modules",
        "org.srx-his.data-role=dependency-cache",
    ],
    "ozone/ozone/distro/configs/openmrs/frontend_config/ozone-frontend-config.json": [
        "SEKMET Financials",
        "SEKMET Laboratory",
    ],
    "ozone/ozone/distro/configs/openmrs/frontend_config/ozone-frontend-config-sso.json": [
        "SEKMET Account",
        "SEKMET Analytics",
    ],
    "ozone/ozone/distro/configs/openmrs/frontend_config/ozone-frontend-config-orthanc.json": [
        "SEKMET Radiology",
        "${ORTHANC_PUBLIC_URL}",
    ],
    "ozone/ozone/distro/configs/openmrs/frontend_config/ozone-frontend-config-sso-orthanc.json": [
        "SEKMET Radiology",
        "SEKMET Account",
        "${ORTHANC_PUBLIC_URL}",
    ],
    "ozone/ozone/distro/configs/openmrs/initializer_config/globalproperties/oauth2-login-props.xml": [
        "${SEKMET_PORTAL_URL}/apps",
        "oauth2login.returnUriBase",
        "${OPENMRS_PUBLIC_URL}",
        "oauth2login.started",
        "true",
    ],
    "ozone/ozone/distro/configs/keycloak/realms/sekmet-realm.json": [
        '"displayName": "SEKMET"',
        '"loginTheme": "sekmet"',
        '"realm": "sekmet"',
        '"claim.name": "resource_access.${client_id}.roles"',
        '"clientId": "sekmet-clinical"',
        '"clientId": "sekmet-erp"',
        '"clientId": "sekmet-laboratory"',
        '"clientId": "sekmet-analytics"',
    ],
    "ozone/ozone/distro/configs/odoo/initializer_config/company/res.company.csv": [
        "SEKMET Demo Hospital",
        # The invoice and PO header renders these two directly; empty values
        # leave visible gaps in the printed company block.
        "admin@example.org",
        "https://sekmet.example.org",
        # web.styles_company_report resolves these to 'black' when unset, so the
        # printed layouts carry the palette that the screen chrome already uses.
        "#071F45",
        "#303740",
    ],
    "ozone/ozone/distro/configs/orthanc/initializer_config/orthanc.json": [
        '"Name" : "SEKMET Radiology"',
        '"CustomTitle": "SEKMET Radiology"',
        '"CustomLogoPath"',
        '"CustomFavIconPath"',
    ],
    "erp/odoo-core/addons/web/views/webclient_templates.xml": [
        "SEKMET Financials",
        "/legal_sources",
        "Powered by",
        "https://www.odoo.com",
    ],
    "lab/senaite.monkeypatches/src/senaite/monkeypatches/browser/overrides/senaite.core.browser.viewlets.templates.footer.pt": [
        "/legal_sources",
        "label_powered_by_senaite",
        "https://www.senaite.com",
        "https://plone.org",
    ],
    "lab/senaite.monkeypatches/src/senaite/monkeypatches/profiles/default/registry.xml": [
        "/++plone++senaite.monkeypatches/senaite.svg",
    ],
    "lab/senaite-docker/senaite-sso/Dockerfile": [
        "COPY --from=senaitemonkeypatches . /home/senaite/senaitelims/src/senaite.monkeypatches",
    ],
    "lab/senaite-docker/senaite-sso/buildout.cfg": [
        "senaite.monkeypatches:default",
    ],
    "ozone/ozone/distro/configs/keycloak/themes/carbon/login/login.ftl": [
        'alt="SEKMET"',
        'href="/legal_sources"',
        'msg("poweredBy")',
        'class="need-help"',
        'class="powered-by-logos"',
    ],
    "ozone/ozone/distro/configs/keycloak/themes/carbon/login/theme.properties": [
        "locales=km,en,ar",
    ],
    "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/theme.properties": [
        "css/branding.bef3a089.css",
        "contentHashPattern=^css/branding[.][0-9a-f]{8}[.]css$",
        "js/sekmet-demo-login.js",
        "demoLoginHost=${env.SEKMET_DEMO_LOGIN_HOST:disabled.invalid}",
        "demoLoginUsername=${env.SEKMET_DEMO_LOGIN_USERNAME:}",
        "demoLoginPassword=${env.SEKMET_DEMO_LOGIN_PASSWORD:}",
        "poweredByLogos=openmrs-logo.svg:OpenMRS,odoo-logo.svg:Odoo,senaite-small.png:SENAITE,superset-logo-small.png:Apache Superset",
    ],
    "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/footer.ftl": [
        'id="sekmet-demo-login-config"',
        'data-host="${properties.demoLoginHost!}"',
        'data-username="${properties.demoLoginUsername!}"',
        'data-password="${properties.demoLoginPassword!}"',
    ],
    "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/resources/js/sekmet-demo-login.js": [
        "window.location.hostname !== config.dataset.host",
        'document.body.classList.add("sekmet-demo-login")',
        'document.querySelector(".sekmet-powered-by-text")?.remove()',
        'input[name="username"]',
        'input[name="password"]',
    ],
    "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/resources/css/branding.bef3a089.css": [
        "body.sekmet-demo-login",
        ".pf-v5-c-login__main-header-utilities",
        "#faf6ed",
        "#f3efe6",
        "#e6d8bf",
    ],
    "ozone/ozone/distro/configs/keycloak/themes/sekmet/account/resources/css/branding.css": [
        'html[lang^="ar"]',
        'label[for="attributes.locale"]',
        'content: url("/__sekmet_branding/assets/sekmet_logo.svg")',
    ],
    "erp/odoo-core/addons/web/static/src/webclient/user_menu/user_menu_items.js": [
        '.add("documentation", documentationItem)',
        '.add("profile", preferencesItem)',
    ],
    "frontend-o3/openmrs-esm-core/packages/apps/esm-help-menu-app/src/help-menu/components/docs.component.tsx": [
        "https://om.rs/o3docs",
    ],
    "frontend-o3/openmrs-esm-core/packages/apps/esm-help-menu-app/src/help-menu/components/release-notes.component.tsx": [
        "https://openmrs.atlassian.net/wiki/x/DgAaD",
    ],
    "frontend-o3/openmrs-esm-core/packages/apps/esm-help-menu-app/src/help-menu/components/contact-us.component.tsx": [
        "https://talk.openmrs.org",
    ],
    "imaging/orthanc-explorer-2/WebApplication/src/components/SideBar.vue": [
        "powered-by-orthanc",
    ],
    "imaging/orthanc-explorer-2/WebApplication/src/components/Inbox.vue": [
        "powered-by-orthanc",
    ],
    "imaging/orthanc-explorer-2/WebApplication/src/components/TokenLanding.vue": [
        "powered-by-orthanc",
    ],
    "analytics/superset-sso/srx/superset_config.py": [
        'APP_NAME = "SEKMET Analytics"',
        'APP_ICON = "/__sekmet_branding/assets/sekmet_logo.svg"',
        'FAVICONS = [{"href": "/__sekmet_branding/assets/favicon.ico"}]',
        'LOGO_TOOLTIP = "SEKMET Analytics"',
        'LOGO_TARGET_PATH = "/"',
        'EMAIL_REPORTS_SUBJECT_PREFIX = "[SEKMET Analytics] "',
    ],
    "ozone/ozone/distro/configs/openmrs/initializer_config/globalproperties/sekmet-locales.xml": [
        "locale.allowed.list",
        "<value>en,ar</value>",
        "default_locale",
    ],
    "erp/odoo-core/addons/web/controllers/webmanifest.py": [
        "get_param('web.web_app_name', 'SEKMET Financials')",
    ],
    # The ERP chrome carries the SPECS section 4 palette, not just SEKMET
    # artwork: navy seeds the navbar/buttons/links, charcoal the neutrals,
    # limestone the canvas and gold the one accent slot.
    "erp/odoo-core/addons/web/static/src/scss/primary_variables.scss": [
        "$o-community-color: #071F45 !default;",
        "$o-enterprise-color: #071F45 !default;",
        "$o-enterprise-action-color: #071F45 !default;",
        "$o-brand-secondary: #303740 !default;",
        "$o-main-bg-color: #F3EFE6 !default;",
        "$o-main-favorite-color: #C99018 !default;",
    ],
    "erp/odoo-core/addons/web/static/src/scss/bootstrap_overridden_frontend.scss": [
        "$primary: $o-brand-primary !default;",
    ],
}


FORBIDDEN_TEXT = {
    # Keep one entry per file: a repeated key silently discards the earlier list.
    # A card the launcher declares itself is a card nobody can filter: the set is
    # rendered per person by the IAM middleware from the application registry.
    "deploy/branding/apps/index.html": [
        'class="app-card"',
        "${O3_HOSTNAME}",
        "${ODOO_HOSTNAME}",
        "${SENAITE_HOSTNAME}",
        "${SUPERSET_HOSTNAME}",
        "${ORTHANC_HOSTNAME}",
    ],
    "ozone/ozone-docker-compose/proxy/default.conf.template": [
        "$cookie_sekmet_language",
    ],
    "ozone/ozone/distro/configs/openmrs/frontend_config/ozone-frontend-config.json": [
        "Pharmacy, Billing & Inventory",
        "Reporting & Analytics",
        "SEKMET Clinical",
        "SEKMET Radiology",
        "${ORTHANC_PUBLIC_URL}",
    ],
    "ozone/ozone/distro/configs/openmrs/frontend_config/ozone-frontend-config-sso.json": [
        "Pharmacy, Billing & Inventory",
        "Reporting & Analytics",
        '"title": "Account Management"',
        "SEKMET Clinical",
        "SEKMET Radiology",
        "${ORTHANC_PUBLIC_URL}",
    ],
    "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/theme.properties": ["Ozone HIS"],
    "ozone/ozone/distro/configs/odoo/initializer_config/company/res.company.csv": [
        "Ozone Demo",
        "ozone-his.com",
    ],
    "erp/odoo-core/addons/web/static/src/scss/primary_variables.scss": [
        "#71639e",
        "#714B67",
        "#017e84",
        "#f3cc00",
    ],
    "erp/odoo-core/addons/web/static/src/scss/bootstrap_overridden_frontend.scss": [
        "$primary: $blue !default;",
    ],
    "erp/odoo-core/addons/auth_oauth/static/src/scss/auth_oauth.scss": [
        "#714B67",
    ],
    "platform/openmrs-distro-referenceapplication/frontend/spa-build-config.json": [
        "SEKMET Clinical",
    ],
    "frontend-o3/openmrs-esm-core/packages/shell/esm-app-shell/rspack.config.js": [
        "SEKMET Clinical",
    ],
    "tools/verify-sekmet-milestone.sh": [
        "reconcile-sekmet-identity.sh",
        "seed-sekmet-user.sh",
        "SRX_E2E_RECONCILE_IDENTITY",
    ],
}


OLD_BROWSER_BRANDS = re.compile(r"\b(?:Ozone Demo|ozone-his\.com)\b", re.IGNORECASE)


def iter_json_strings(value: object, key: str = ""):
    if isinstance(value, dict):
        for child_key, child_value in value.items():
            nested_key = f"{key}.{child_key}" if key else child_key
            yield from iter_json_strings(child_value, nested_key)
    elif isinstance(value, list):
        for index, child_value in enumerate(value):
            yield from iter_json_strings(child_value, f"{key}[{index}]")
    elif isinstance(value, str):
        yield key, value


def load_text(relative: str, failures: list[str]) -> str | None:
    path = ROOT / relative
    if not path.is_file():
        failures.append(f"missing {relative}")
        return None
    return path.read_text(encoding="utf-8")


def read_json_string_array(
    relative: str, text: str, key: str, failures: list[str]
) -> list[str] | None:
    match = re.search(
        rf'"{re.escape(key)}"\s*:\s*(\[[^\]]*\])',
        text,
        re.DOTALL,
    )
    if match is None:
        failures.append(f"{relative} does not contain {key!r}")
        return None
    try:
        value = json.loads(match.group(1))
    except json.JSONDecodeError as error:
        failures.append(f"invalid {key!r} array in {relative}: {error}")
        return None
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        failures.append(f"{relative} {key!r} must be a string array")
        return None
    return value


def check_json(relative: str, failures: list[str]) -> None:
    path = ROOT / relative
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    if relative == "ozone/ozone/distro/configs/keycloak/realms/sekmet-realm.json":
        for superset_enabled in (False, True):
            for orthanc_enabled in (False, True):
                rendered = text.replace(
                    "${SUPERSET_CLIENT_ENABLED}", str(superset_enabled).lower()
                ).replace("${ENABLE_ORTHANC}", str(orthanc_enabled).lower())
                try:
                    json.loads(rendered)
                except json.JSONDecodeError as error:
                    failures.append(
                        f"invalid rendered JSON in {relative} "
                        f"(superset={str(superset_enabled).lower()}, "
                        f"orthanc={str(orthanc_enabled).lower()}): {error}"
                    )
        return
    try:
        json.loads(text)
    except json.JSONDecodeError as error:
        failures.append(f"invalid JSON in {relative}: {error}")


def main() -> int:
    failures: list[str] = []

    for relative in REQUIRED_FILES:
        if not (ROOT / relative).is_file():
            failures.append(f"missing {relative}")

    for relative, expected in TEXT_EXPECTATIONS.items():
        text = load_text(relative, failures)
        if text is None:
            continue
        for value in expected:
            if value not in text:
                failures.append(f"{relative} does not contain {value!r}")

    for relative, forbidden in FORBIDDEN_TEXT.items():
        text = load_text(relative, failures)
        if text is None:
            continue
        for value in forbidden:
            if value in text:
                failures.append(f"{relative} still contains {value!r}")

    proxy_relative = "ozone/ozone-docker-compose/proxy/default.conf.template"
    proxy_text = load_text(proxy_relative, failures)
    if proxy_text is not None:
        # Every application inherits compression, so no operator downloads a
        # multi-megabyte bundle that gzips to a fifth of its size.
        http_level = proxy_text.split("server {", 1)[0]
        for directive in (
            "gzip on;",
            "gzip_vary on;",
            "gzip_min_length 1024;",
            "gzip_comp_level 6;",
            "gzip_proxied any;",
            "gzip_types text/css text/javascript text/plain application/importmap+json application/javascript application/json application/manifest+json image/svg+xml;",
        ):
            if directive not in http_level:
                failures.append(
                    f"{proxy_relative} does not enable {directive!r} at http level, "
                    f"so applications other than O3 serve uncompressed"
                )
        o3_marker = "server {\n  listen 443 ssl;\n  server_name ${O3_HOSTNAME};"
        if o3_marker not in proxy_text:
            failures.append(f"{proxy_relative} does not contain the canonical O3 server block")
        else:
            o3_server = o3_marker + proxy_text.split(o3_marker, 1)[1].split("\nserver {", 1)[0]
            frontend_location = re.search(
                r"location / \{(?P<body>.*?)proxy_pass http://\$frontend;\s*\}",
                o3_server,
                re.DOTALL,
            )
            if frontend_location is None:
                failures.append(f"{proxy_relative} does not contain the canonical O3 frontend location")
            else:
                # Compression is asserted at http level below, not here. Pinning
                # it to this one location is what let every other application
                # serve uncompressed: Odoo shipped a 4.69 MB JavaScript bundle
                # on each cold sign-in, 1.03 MB gzipped, and SENAITE, Superset,
                # Keycloak and the portal were the same. One default, inherited.
                if "gzip on;" in frontend_location.group("body"):
                    failures.append(
                        f"{proxy_relative} O3 frontend location re-declares gzip; "
                        f"compression is an http-level default every application inherits"
                    )
            if 'add_header Cache-Control "no-transform"' in o3_server:
                failures.append(
                    f"{proxy_relative} O3 server must not suppress its origin gzip with Cache-Control no-transform"
                )

    for relative in TEXT_EXPECTATIONS:
        # Orthanc's supported configuration format is JSON with comments.
        if relative.endswith(".json") and not relative.endswith("orthanc.json"):
            check_json(relative, failures)

    orthanc_relative = (
        "ozone/ozone/distro/configs/orthanc/initializer_config/orthanc.json"
    )
    orthanc_text = load_text(orthanc_relative, failures)
    if orthanc_text is not None:
        standard_viewers = read_json_string_array(
            orthanc_relative,
            orthanc_text,
            "StandardConfigurations",
            failures,
        )
        expected_standard_viewers = [
            "orthanc-explorer-2",
            "stone-webviewer",
            "ohif",
            "volview",
            "stl",
        ]
        if standard_viewers is not None and standard_viewers != expected_standard_viewers:
            failures.append(
                f"{orthanc_relative} must use the exact Authorization plugin "
                "standard viewer configurations"
            )

        unchecked_viewer_assets = read_json_string_array(
            orthanc_relative,
            orthanc_text,
            "UncheckedFolders",
            failures,
        )
        if unchecked_viewer_assets is not None and unchecked_viewer_assets != [
            "/wsi/app/",
            "/wsi/libs/",
        ]:
            failures.append(
                f"{orthanc_relative} must expose only the pinned viewers' "
                "static asset folders without resource authorization"
            )

    route_contracts = {
        "ozone/ozone/distro/configs/openmrs/frontend_config/ozone-frontend-config.json": [
            "${ODOO_PUBLIC_URL}",
            "${SENAITE_PUBLIC_URL}",
            "${SUPERSET_PUBLIC_URL}",
        ],
        "ozone/ozone/distro/configs/openmrs/frontend_config/ozone-frontend-config-sso.json": [
            "${ODOO_PUBLIC_URL}",
            "${SENAITE_PUBLIC_URL}",
            "${SUPERSET_PUBLIC_URL}",
            "${KEYCLOAK_URL}/realms/sekmet/account/#/",
        ],
        "ozone/ozone/distro/configs/openmrs/frontend_config/ozone-frontend-config-orthanc.json": [
            "${ODOO_PUBLIC_URL}",
            "${SENAITE_PUBLIC_URL}",
            "${ORTHANC_PUBLIC_URL}",
            "${SUPERSET_PUBLIC_URL}",
        ],
        "ozone/ozone/distro/configs/openmrs/frontend_config/ozone-frontend-config-sso-orthanc.json": [
            "${ODOO_PUBLIC_URL}",
            "${SENAITE_PUBLIC_URL}",
            "${ORTHANC_PUBLIC_URL}",
            "${SUPERSET_PUBLIC_URL}",
            "${KEYCLOAK_URL}/realms/sekmet/account/#/",
        ],
    }
    for relative, expected_routes in route_contracts.items():
        payload = json.loads((ROOT / relative).read_text(encoding="utf-8"))
        actual_routes = [
            item["redirect"]
            for item in payload["@openmrs/esm-primary-navigation-app"]["externalRefLinks"]
        ]
        if actual_routes != expected_routes:
            failures.append(f"{relative} changed the existing external-navigation routes")

    help_routes = json.loads(
        (
            ROOT
            / "frontend-o3/openmrs-esm-core/packages/apps/esm-help-menu-app/src/routes.json"
        ).read_text(encoding="utf-8")
    )
    expected_help_extensions = ["release-notes", "docs", "contact-us"]
    if [item["name"] for item in help_routes["extensions"]] != expected_help_extensions:
        failures.append("O3 help-menu extensions must be preserved during rebranding")

    login_footer = (
        ROOT / "frontend-o3/openmrs-esm-core/packages/apps/esm-login-app/src/footer.component.tsx"
    ).read_text(encoding="utf-8")
    if "className={styles.logosContainer}" not in login_footer:
        failures.append("O3 login footer must preserve its additional-logo container")
    if "config.footer.attributionText" in login_footer or "config.footer.legalSourcesUrl" in login_footer:
        failures.append("O3 branding must not add replacement-only footer configuration fields")

    keycloak_footer = (
        ROOT / "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/footer.ftl"
    ).read_text(encoding="utf-8")
    if "properties.poweredByLogos" not in keycloak_footer:
        failures.append("Keycloak login footer must preserve the poweredByLogos contract")

    keycloak_theme_root = (
        ROOT / "ozone/ozone/distro/configs/keycloak/themes/sekmet/login"
    )
    keycloak_theme = (keycloak_theme_root / "theme.properties").read_text(
        encoding="utf-8"
    )
    branding_reference = re.search(
        r"\bcss/(branding\.([0-9a-f]{8})\.css)\b", keycloak_theme
    )
    branding_assets = sorted(
        (keycloak_theme_root / "resources/css").glob("branding*.css")
    )
    if branding_reference is None:
        failures.append("Keycloak theme must reference a content-addressed branding stylesheet")
    elif len(branding_assets) != 1:
        failures.append("Keycloak theme must own exactly one branding stylesheet")
    else:
        branding_asset = keycloak_theme_root / "resources/css" / branding_reference.group(1)
        if branding_asset != branding_assets[0]:
            failures.append("Keycloak theme references a non-canonical branding stylesheet")
        elif (
            hashlib.sha256(branding_asset.read_bytes()).hexdigest()[:8]
            != branding_reference.group(2)
        ):
            failures.append("Keycloak branding filename does not match its SHA-256 content prefix")

    carbon_login = (
        ROOT / "ozone/ozone/distro/configs/keycloak/themes/carbon/login/login.ftl"
    ).read_text(encoding="utf-8")
    active_carbon_login = re.sub(r"<#--.*?-->", "", carbon_login, flags=re.DOTALL)
    if re.search(r'href=["\']https?://', active_carbon_login):
        failures.append("Carbon login retains an active external-vendor redirect")

    # Upstream open-source documentation and community links are intentionally preserved.

    upgrade_dialog = (
        ROOT
        / "erp/odoo-core/addons/web/static/src/webclient/settings_form_view/fields/upgrade_dialog.xml"
    ).read_text(encoding="utf-8")
    active_upgrade_dialog = re.sub(r"<!--.*?-->", "", upgrade_dialog, flags=re.DOTALL)
    if re.search(r'href=["\']https?://', active_upgrade_dialog):
        failures.append("Odoo upgrade dialog retains an active external-vendor redirect")

    company_csv = ROOT / "ozone/ozone/distro/configs/odoo/initializer_config/company/res.company.csv"
    company_logo = ROOT / "visual_assets/odoo/sekmet_company_logo_web.png"
    if company_csv.is_file() and company_logo.is_file():
        with company_csv.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        if len(rows) != 1 or not rows[0].get("logo"):
            failures.append("Odoo main company must seed its repository-managed logo")
        else:
            try:
                seeded_logo = base64.b64decode(rows[0]["logo"], validate=True)
            except ValueError:
                failures.append("Odoo main company logo is not valid base64")
            else:
                if seeded_logo != company_logo.read_bytes():
                    failures.append("Odoo main company logo does not match the approved 180x50 web asset")

    login_translations = (
        ROOT / "frontend-o3/openmrs-esm-core/packages/apps/esm-login-app/translations"
    )
    english_login = json.loads((login_translations / "en.json").read_text(encoding="utf-8"))
    arabic_login = json.loads((login_translations / "ar.json").read_text(encoding="utf-8"))
    if english_login.get("openmrsLogo") != "OpenMRS logo":
        failures.append("English login must preserve OpenMRS logo attribution label")
    if english_login.get("poweredBySubtext") != "Hospital information system":
        failures.append("English login has an incorrect shared-shell descriptor")
    if arabic_login.get("openmrsLogo") != "شعار OpenMRS":
        failures.append("Arabic login must preserve OpenMRS logo attribution label")
    if arabic_login.get("poweredBySubtext") != "نظام معلومات المستشفى":
        failures.append("Arabic login has an incorrect shared-shell descriptor")
    if set(english_login) != set(arabic_login):
        failures.append("English and Arabic login catalogs must contain identical keys")
    if arabic_login.get("aboutSekmet") != "المصادر القانونية":
        failures.append("Arabic login legal-sources label must remain Arabic")

    # A browser that asks for en-US or ar-SY resolves to the region catalog, not
    # to the base one, so O3's active-locale variants are public surfaces too.
    O3_LOCALE_CATALOG = re.compile(r"^(?:en|ar)(?:[_-][A-Za-z]+)?\.json$")

    active_catalogs = []
    for catalog_root, catalog_name in ((ROOT / "frontend-o3", O3_LOCALE_CATALOG.match),):
        for path in catalog_root.rglob("*.json"):
            if catalog_name(path.name) and (
                "translations" in path.parts or "languages" in path.parts
            ):
                active_catalogs.append(path)

    technical_value_allowlist = set()
    for path in active_catalogs:
        relative = str(path.relative_to(ROOT))
        payload = json.loads(path.read_text(encoding="utf-8"))
        for key, value in iter_json_strings(payload):
            if (relative, key) not in technical_value_allowlist and OLD_BROWSER_BRANDS.search(value):
                failures.append(f"{relative}:{key} retains old browser branding")
            if path.name.startswith("ar") and "SEKMET" in value:
                failures.append(f"{relative}:{key} uses the Latin brand inside Arabic prose")

    arabic_odoo = (ROOT / "erp/odoo-core/addons/web/i18n/ar.po").read_text(encoding="utf-8")
    for line_number, line in enumerate(arabic_odoo.splitlines(), start=1):
        if line.startswith("msgstr ") and "SEKMET" in line:
            failures.append(f"Odoo Arabic translation line {line_number} uses the Latin brand")

    for relative in (
        "frontend-o3/openmrs-esm-core/packages/apps/esm-login-app/src/footer.component.tsx",
        "frontend-o3/openmrs-esm-user-onboarding/src/tutorial/modal.component.tsx",
        "frontend-o3/openmrs-esm-user-onboarding/src/config-schema.ts",
    ):
        if "SEKMET Clinical" in (ROOT / relative).read_text(encoding="utf-8"):
            failures.append(f"{relative} mislabels the shared shell as clinical")

    raster_contracts = {
        "frontend-o3/openmrs-esm-core/packages/shell/esm-app-shell/src/assets/logo-512.png": (512, 512),
        "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/resources/img/logo.png": (613, 142),
        "erp/odoo-core/addons/web/static/img/logo.png": (180, 79),
        "erp/odoo-core/addons/web/static/img/nologo.png": (180, 79),
        "erp/odoo-core/addons/web/static/img/logo2.png": (300, 131),
        "erp/odoo-core/addons/web/static/img/odoo_logo_tiny.png": (62, 20),
        "erp/odoo-core/addons/web/static/img/logo_inverse_white_206px.png": (627, 206),
        "frontend-o3/openmrs-esm-core/packages/framework/esm-styleguide/logo/openmrs_logo.png": (502, 125),
        "ozone/ozone/distro/configs/keycloak/themes/carbon/login/resources/img/ozone-logo.png": (613, 142),
        "ozone/ozone/distro/configs/keycloak/themes/carbon/login/resources/img/faviconV2.png": (32, 32),
        "ozone/ozone/distro/configs/keycloak/themes/carbon/login/resources/img/senaite-small.png": (300, 81),
        "ozone/ozone/distro/configs/keycloak/themes/carbon/login/resources/img/superset-logo-small.png": (320, 83),
        "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/resources/img/senaite-small.png": (300, 81),
        "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/resources/img/superset-logo-small.png": (320, 83),
        "imaging/ohif-viewers/platform/app/public/assets/favicon-16x16.png": (16, 16),
        "imaging/ohif-viewers/platform/app/public/assets/favicon-32x32.png": (32, 32),
    }
    for relative, expected in raster_contracts.items():
        path = ROOT / relative
        if not path.is_file():
            failures.append(f"missing {relative}")
            continue
        with Image.open(path) as image:
            if image.size != expected:
                failures.append(f"{relative} is {image.size}, expected {expected}")

    keycloak_favicon = ROOT / "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/resources/img/favicon.ico"
    if keycloak_favicon.is_file():
        with Image.open(keycloak_favicon) as icon:
            if set(icon.ico.sizes()) != {(32, 32)}:
                failures.append("Keycloak favicon must preserve its original 32x32 ICO contract")

    shell_logo = ROOT / "frontend-o3/openmrs-esm-core/packages/shell/esm-app-shell/src/assets/logo.svg"
    if shell_logo.is_file():
        root = ET.parse(shell_logo).getroot()
        if root.attrib.get("viewBox") != "0 0 3072 3072":
            failures.append("O3 shell logo must preserve its original 3072x3072 viewport")

    odoo_favicon = ROOT / "erp/odoo-core/addons/web/static/img/favicon.ico"
    if odoo_favicon.is_file():
        with Image.open(odoo_favicon) as icon:
            if set(icon.ico.sizes()) != {(16, 16), (32, 32), (48, 48)}:
                failures.append("Odoo favicon must preserve its original 16/32/48 ICO layers")

    for relative in (
        "ozone/ozone/distro/configs/orthanc/initializer_config/branding/favicon.ico",
        "imaging/orthanc-core/OrthancServer/OrthancExplorer/images/favicon.ico",
        "imaging/ohif-viewers/platform/app/public/assets/favicon.ico",
    ):
        path = ROOT / relative
        if not path.is_file():
            failures.append(f"missing {relative}")
            continue
        with Image.open(path) as icon:
            if set(icon.ico.sizes()) != {(16, 16), (32, 32), (48, 48)}:
                failures.append(f"{relative} must contain the shared 16/32/48 ICO layers")
        if path.read_bytes() != (ROOT / "visual_assets/favicons/favicon.ico").read_bytes():
            failures.append(f"{relative} is not synchronized from the shared favicon")

    svg_contracts = {
        "erp/odoo-core/addons/web/static/img/odoo_logo.svg": "0 0 621 196",
        "erp/odoo-core/addons/web/static/img/odoo_logo_dark.svg": "0 0 621 196",
        "lab/senaite.monkeypatches/src/senaite/monkeypatches/static/senaite.svg": "0 0 709 140",
        "frontend-o3/openmrs-esm-core/packages/framework/esm-styleguide/src/logo/openmrs-logo-full.svg": "0 0 380 119",
        "frontend-o3/openmrs-esm-core/packages/framework/esm-styleguide/src/logo/openmrs-logo-partial.svg": "0 0 380 119",
        "frontend-o3/openmrs-esm-core/packages/framework/esm-styleguide/src/logo/openmrs-logo-icon.svg": "0 0 121 118",
        "frontend-o3/openmrs-esm-core/packages/framework/esm-styleguide/src/logo/openmrs-logo-white.svg": "0 0 380 119",
        "ozone/ozone/distro/configs/keycloak/themes/carbon/login/resources/img/odoo-logo.svg": "0 0 919 495",
        "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/resources/img/odoo-logo.svg": "0 0 919 495",
    }
    for relative, viewport in svg_contracts.items():
        path = ROOT / relative
        if not path.is_file():
            failures.append(f"missing {relative}")
            continue
        root = ET.parse(path).getroot()
        if root.attrib.get("viewBox") != viewport:
            failures.append(f"{relative} must preserve viewport {viewport}")

    pharmacy_component = load_text(
        "frontend-o3/openmrs-esm-dispensing-app/src/pharmacy-header/pharmacy-illustration.component.tsx",
        failures,
    )
    if pharmacy_component and not ('width="72" height="72"' in pharmacy_component):
        failures.append("Pharmacy header replacement must preserve the original 72x72 render slot")
    # The O3 rspack config loads *.svg as asset/source: the import is SVG markup, not a
    # URL, so passing it straight to <img src> renders a broken image.
    svg_import = re.search(r"import\s+(\w+)\s+from\s+'[^']+\.svg'", pharmacy_component or "")
    if svg_import and re.search(r"src=\{\s*" + svg_import.group(1) + r"\s*\}", pharmacy_component):
        failures.append("Pharmacy header must not use asset/source SVG markup as an image URL")

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        print(f"Browser branding gate: {len(failures)} failure(s)")
        return 1

    print("Browser branding gate: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
