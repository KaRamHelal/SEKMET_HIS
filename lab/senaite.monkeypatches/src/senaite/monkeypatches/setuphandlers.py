# -*- coding: utf-8 -*-
from bika.lims import api
from Products.CMFPlone.interfaces import INonInstallable
from senaite.core.exportimport.genericsetup.structure import create_or_get
from zope.interface import implementer


EXTERNAL_REPORT_ATTACHMENT_TYPE_UID = "30250c13fe4e58238252f212d6c216d9"
EXTERNAL_REPORT_ATTACHMENT_TYPE_TITLE = "External laboratory report"


@implementer(INonInstallable)
class HiddenProfiles(object):

    def getNonInstallableProfiles(self):
        """Hide uninstall profile from site-creation and quickinstaller."""
        return [
            'senaite.monkeypatches:uninstall',
        ]


def post_install(context):
    """Post install script"""
    ensure_external_report_attachment_type()
    hide_prices()


def upgrade_to_1001(context):
    """Converge the external-report type on retained sites."""
    ensure_external_report_attachment_type()


def upgrade_to_1002(context):
    """Stop presenting SENAITE prices on retained sites."""
    hide_prices()


def hide_prices():
    """SENAITE presents no prices: Odoo's hospital tariff is the only price
    owner (HIS-0020 D238 item 5)."""
    api.get_setup().setShowPrices(False)


def ensure_external_report_attachment_type():
    """Create or reconcile the one D94 native AttachmentType."""
    folder = api.get_setup().bika_attachmenttypes
    existing = api.get_object_by_uid(
        EXTERNAL_REPORT_ATTACHMENT_TYPE_UID, default=None)
    if existing is not None:
        if existing.portal_type != "AttachmentType":
            raise RuntimeError(
                "external report UID belongs to a non-AttachmentType")
        if api.get_parent_path(existing) != api.get_path(folder):
            raise RuntimeError(
                "external report AttachmentType belongs to the wrong folder")

    for candidate in folder.objectValues("AttachmentType"):
        if (api.get_title(candidate) == EXTERNAL_REPORT_ATTACHMENT_TYPE_TITLE and
                api.get_uid(candidate) != EXTERNAL_REPORT_ATTACHMENT_TYPE_UID):
            raise RuntimeError(
                "external report AttachmentType title has a conflicting UID")

    attachment_type = existing or create_or_get(
        folder,
        EXTERNAL_REPORT_ATTACHMENT_TYPE_UID,
        EXTERNAL_REPORT_ATTACHMENT_TYPE_UID,
        "AttachmentType",
    )
    if attachment_type is None:
        raise RuntimeError("cannot create external report AttachmentType")

    api.edit(
        attachment_type,
        check_permissions=False,
        title=EXTERNAL_REPORT_ATTACHMENT_TYPE_TITLE,
    )
    api.catalog_object(attachment_type)
    return attachment_type


def uninstall(context):
    """Uninstall script"""
    # Do something at the end of the uninstallation of this package.
