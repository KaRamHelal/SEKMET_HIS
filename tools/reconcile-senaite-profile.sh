#!/usr/bin/env bash
# Reconcile retained SENAITE language state through its native GenericSetup profile.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ -f "$ROOT/deploy/srx-compose.sh" ] || {
  echo "SENAITE_LANGUAGE_PROFILE=FAIL reason=invalid-repo-root root=$ROOT" >&2
  exit 2
}

case "${SRX_DEPLOYMENT_SCOPE:-live}" in
  live) ;;
  *)
    echo "SENAITE_LANGUAGE_PROFILE=FAIL reason=unsupported-scope scope=${SRX_DEPLOYMENT_SCOPE}" >&2
    exit 2
    ;;
esac

COMPOSE=(bash "$ROOT/deploy/srx-compose.sh")
"${COMPOSE[@]}" exec -T senaite bin/instance run /dev/stdin <<'PY'
import transaction
from bika.lims import api
from bika.lims.content.analysisrequest import schema
from bika.lims.interfaces import IAnalysisRequest
from bika.lims.interfaces import IGuardAdapter
from plone.i18n.interfaces import ILanguageSchema
from plone.registry.interfaces import IRegistry
from senaite.monkeypatches.content.analysisrequest import (
    ExternalReportRestoreGuard,
)
from senaite.monkeypatches.setuphandlers import (
    EXTERNAL_REPORT_ATTACHMENT_TYPE_TITLE,
    EXTERNAL_REPORT_ATTACHMENT_TYPE_UID,
    ensure_external_report_attachment_type,
)
from zope.component import getGlobalSiteManager
from zope.component import getUtility
from zope.site.hooks import setSite


site = app["senaite"]
setSite(site)


def language_settings():
    settings = getUtility(IRegistry).forInterface(
        ILanguageSchema, prefix="plone", check=False
    )
    return (
        list(settings.available_languages),
        settings.use_request_negotiation,
        settings.use_cookie_negotiation,
    )


desired = (["en", "ar"], True, False)
current = language_settings()
if current == desired:
    print(
        "SENAITE_LANGUAGE_PROFILE=SKIP reason=already-current "
        "languages=en,ar request=true cookie=false"
    )
else:
    site.portal_setup.runImportStepFromProfile(
        "profile-senaite.core:default", "plone.app.registry"
    )
    reconciled = language_settings()
    if reconciled != desired:
        transaction.abort()
        raise RuntimeError(
            "native SENAITE profile did not reconcile language settings: %r"
            % (reconciled,)
        )
    transaction.commit()
    print(
        "SENAITE_LANGUAGE_PROFILE=PASS action=imported "
        "languages=en,ar request=true cookie=false"
    )


profile_id = "senaite.monkeypatches:default"
expected_registered_version = "1002"
expected_installed_version = ("1002",)
portal_setup = site.portal_setup
registered_version = portal_setup.getVersionForProfile(profile_id)
if registered_version != expected_registered_version:
    transaction.abort()
    raise RuntimeError(
        "unexpected senaite.monkeypatches profile version: %r"
        % (registered_version,)
    )

installed_version = portal_setup.getLastVersionForProfile(profile_id)
if installed_version != expected_installed_version:
    portal_setup.upgradeProfile(profile_id, expected_registered_version)

attachment_type = ensure_external_report_attachment_type()
for field_name in ("operatingOrganization", "serviceLocation"):
    field = schema.get(field_name)
    if field is None or field.required:
        transaction.abort()
        raise RuntimeError(
            "missing nullable AnalysisRequest field: %s" % field_name)

if (api.get_uid(attachment_type) != EXTERNAL_REPORT_ATTACHMENT_TYPE_UID or
        attachment_type.portal_type != "AttachmentType" or
        api.get_title(attachment_type) != EXTERNAL_REPORT_ATTACHMENT_TYPE_TITLE):
    transaction.abort()
    raise RuntimeError("external report AttachmentType readback failed")

guard_factory = getGlobalSiteManager().adapters.lookup(
    (IAnalysisRequest,),
    IGuardAdapter,
    "srx-external-report-restore",
)
if guard_factory is not ExternalReportRestoreGuard:
    transaction.abort()
    raise RuntimeError("external report restore guard readback failed")

# Odoo's hospital tariff is the only price owner (HIS-0020 D238).
if api.get_setup().getShowPrices():
    transaction.abort()
    raise RuntimeError("SENAITE still presents prices")

installed_version = portal_setup.getLastVersionForProfile(profile_id)
if installed_version != expected_installed_version:
    transaction.abort()
    raise RuntimeError(
        "senaite.monkeypatches profile upgrade did not reach 1002: %r"
        % (installed_version,)
    )

transaction.commit()
print(
    "SENAITE_CUSTODY_PROFILE=PASS version=1002 fields=2 "
    "attachment_type=%s guard=registered prices=hidden"
    % EXTERNAL_REPORT_ATTACHMENT_TYPE_UID
)
PY
