# -*- coding: utf-8 -*-
"""Setup tests for this package."""
from DateTime import DateTime
from bika.lims import api as senaite_api
from bika.lims.interfaces import IAnalysisRequest
from bika.lims.workflow import guard_handler
from plone import api
from plone.app.testing import setRoles
from plone.app.testing import TEST_USER_ID
from senaite.monkeypatches.testing import SENAITE_MONKEYPATCHES_INTEGRATION_TESTING  # noqa: E501
from zope.interface import implementer

import unittest


try:
    from Products.CMFPlone.utils import get_installer
except ImportError:
    get_installer = None


EXTERNAL_REPORT_ATTACHMENT_TYPE_UID = "30250c13fe4e58238252f212d6c216d9"
MONKEYPATCHES_PROFILE = "senaite.monkeypatches:default"


class _Attachment(object):

    def __init__(self, attachment_type_uid, loaded):
        self.attachment_type_uid = attachment_type_uid
        self.loaded = loaded

    def getAttachmentTypeUID(self):
        return self.attachment_type_uid

    def getDateLoaded(self):
        return self.loaded


class _Field(object):

    def __init__(self, attribute):
        self.attribute = attribute

    def get(self, context):
        return getattr(context, self.attribute)


@implementer(IAnalysisRequest)
class _AnalysisRequest(object):

    portal_type = "AnalysisRequest"

    def __init__(self, operating_organization="", service_location="",
                 attachments=None, history=None):
        self.operating_organization = operating_organization
        self.service_location = service_location
        self.attachments = attachments or []
        self.history = history or []

    def getOperatingOrganization(self):
        return self.operating_organization

    def getServiceLocation(self):
        return self.service_location

    def getAttachment(self):
        return self.attachments

    def getField(self, name):
        fields = {
            "operatingOrganization": _Field("operating_organization"),
            "serviceLocation": _Field("service_location"),
        }
        return fields[name]


class TestSetup(unittest.TestCase):
    """Test that senaite.monkeypatches is properly installed."""

    layer = SENAITE_MONKEYPATCHES_INTEGRATION_TESTING

    def setUp(self):
        """Custom shared utility setup for tests."""
        self.portal = self.layer['portal']
        if get_installer:
            self.installer = get_installer(self.portal, self.layer['request'])
        else:
            self.installer = api.portal.get_tool('portal_quickinstaller')

    def test_product_installed(self):
        """Test if senaite.monkeypatches is installed."""
        self.assertTrue(self.installer.isProductInstalled(
            'senaite.monkeypatches'))

    def test_browserlayer(self):
        """Test that ISenaiteMonkeypatchesLayer is registered."""
        from senaite.monkeypatches.interfaces import (
            ISenaiteMonkeypatchesLayer)
        from plone.browserlayer import utils
        self.assertIn(
            ISenaiteMonkeypatchesLayer,
            utils.registered_layers())

    def test_lab_manager_cannot_administer_local_identity_or_ftp(self):
        for permission in ('Manage users', 'FTP access'):
            roles = {
                item['name']: item['selected']
                for item in self.portal.rolesOfPermission(permission)
            }
            self.assertTrue(roles.get('Manager'))
            self.assertFalse(roles.get('LabManager'))

    def test_external_laboratory_custody_schema_and_metadata(self):
        from bika.lims.content.analysisrequest import schema
        from senaite.monkeypatches.setuphandlers import (
            ensure_external_report_attachment_type,
        )

        for field_name in ("operatingOrganization", "serviceLocation"):
            field = schema.get(field_name)
            self.assertIsNotNone(field)
            self.assertFalse(field.required)

        attachment_type = senaite_api.get_object_by_uid(
            EXTERNAL_REPORT_ATTACHMENT_TYPE_UID, default=None)
        self.assertIsNotNone(attachment_type)
        attachment_type = ensure_external_report_attachment_type()
        self.assertEqual("AttachmentType", attachment_type.portal_type)
        self.assertEqual(
            "External laboratory report", senaite_api.get_title(attachment_type))
        self.assertEqual(
            senaite_api.get_path(
                senaite_api.get_setup().bika_attachmenttypes),
            senaite_api.get_parent_path(attachment_type))

    def test_analysisrequest_create_reapplies_only_snapshot_fields(self):
        from senaite.monkeypatches.content import analysisrequest

        container = object()
        created = object()
        updated = []
        original_create = analysisrequest.jsonapi_api.create_analysisrequest
        original_update = analysisrequest.jsonapi_api.update_object_with_data
        analysisrequest.jsonapi_api.create_analysisrequest = (
            lambda context, **data: created)
        analysisrequest.jsonapi_api.update_object_with_data = (
            lambda obj, data: updated.append((obj, data)))
        try:
            adapter = analysisrequest.AnalysisRequestCreateAdapter(container)
            result = adapter.create_object(
                Contact="contact-uid",
                Template="template-uid",
                SampleType="sample-type-uid",
                Analyses=["analysis-uid"],
                operatingOrganization="34",
                serviceLocation="off-site:Reference laboratory")
        finally:
            analysisrequest.jsonapi_api.create_analysisrequest = original_create
            analysisrequest.jsonapi_api.update_object_with_data = original_update

        self.assertIs(created, result)
        self.assertEqual(1, len(updated))
        self.assertIs(created, updated[0][0])
        # native create_ar applies every schema field; only the send-out
        # snapshots need the second pass (D184, D237). Template is not
        # writable once the sample exists.
        self.assertEqual(
            {"operatingOrganization": "34",
             "serviceLocation": "off-site:Reference laboratory"},
            updated[0][1])

    def test_analysisrequest_snapshot_fields_have_generated_mutators(self):
        from bika.lims.content.analysisrequest import AnalysisRequest

        self.assertTrue(hasattr(AnalysisRequest, "getOperatingOrganization"))
        self.assertTrue(hasattr(AnalysisRequest, "setOperatingOrganization"))
        self.assertTrue(hasattr(AnalysisRequest, "getServiceLocation"))
        self.assertTrue(hasattr(AnalysisRequest, "setServiceLocation"))

        op_field = AnalysisRequest.schema.get("operatingOrganization")
        srv_field = AnalysisRequest.schema.get("serviceLocation")
        self.assertIsNotNone(op_field)
        self.assertIsNotNone(srv_field)

        ar = AnalysisRequest("test-ar")
        self.assertIsNotNone(op_field.getMutator(ar))
        self.assertIsNotNone(srv_field.getMutator(ar))
        self.assertTrue(op_field.writeable(ar))
        self.assertTrue(srv_field.writeable(ar))

    def test_profile_upgrade_reconciles_external_report_attachment_type(self):
        portal_setup = self.portal.portal_setup
        attachment_type = senaite_api.get_object_by_uid(
            EXTERNAL_REPORT_ATTACHMENT_TYPE_UID, default=None)
        if attachment_type is not None:
            senaite_api.delete(attachment_type, check_permissions=False)

        portal_setup.setLastVersionForProfile(
            MONKEYPATCHES_PROFILE, ("1000",))
        portal_setup.upgradeProfile(MONKEYPATCHES_PROFILE, "1001")

        self.assertEqual(
            ("1001",),
            portal_setup.getLastVersionForProfile(MONKEYPATCHES_PROFILE))
        self.assertIsNotNone(senaite_api.get_object_by_uid(
            EXTERNAL_REPORT_ATTACHMENT_TYPE_UID, default=None))

    def test_external_sendout_restore_requires_post_dispatch_report(self):
        first_dispatch = DateTime("2026-09-12T08:00:00Z")
        latest_dispatch = DateTime("2026-09-12T10:00:00Z")
        history = [
            {"action": "dispatch", "time": latest_dispatch},
            {"action": "restore", "time": DateTime("2026-09-12T09:00:00Z")},
            {"action": "dispatch", "time": first_dispatch},
        ]
        original_get_review_history = senaite_api.get_review_history
        senaite_api.get_review_history = lambda sample: sample.history
        try:
            internal = _AnalysisRequest(history=history)
            self.assertTrue(guard_handler(internal, "restore"))

            sendout = _AnalysisRequest(
                operating_organization="42",
                service_location="off-site:Partner laboratory",
                history=history)
            self.assertFalse(guard_handler(sendout, "restore"))

            sendout.attachments = [_Attachment(
                EXTERNAL_REPORT_ATTACHMENT_TYPE_UID,
                DateTime("2026-09-12T09:30:00Z"))]
            self.assertFalse(guard_handler(sendout, "restore"))

            sendout.attachments = [_Attachment(
                "ffffffffffffffffffffffffffffffff",
                DateTime("2026-09-12T10:30:00Z"))]
            self.assertFalse(guard_handler(sendout, "restore"))

            sendout.attachments = [_Attachment(
                EXTERNAL_REPORT_ATTACHMENT_TYPE_UID,
                DateTime("2026-09-12T10:30:00Z"))]
            self.assertTrue(guard_handler(sendout, "restore"))
        finally:
            senaite_api.get_review_history = original_get_review_history


class TestUninstall(unittest.TestCase):

    layer = SENAITE_MONKEYPATCHES_INTEGRATION_TESTING

    def setUp(self):
        self.portal = self.layer['portal']
        if get_installer:
            self.installer = get_installer(self.portal, self.layer['request'])
        else:
            self.installer = api.portal.get_tool('portal_quickinstaller')
        roles_before = api.user.get_roles(TEST_USER_ID)
        setRoles(self.portal, TEST_USER_ID, ['Manager'])
        self.installer.uninstallProducts(['senaite.monkeypatches'])
        setRoles(self.portal, TEST_USER_ID, roles_before)

    def test_product_uninstalled(self):
        """Test if senaite.monkeypatches is cleanly uninstalled."""
        self.assertFalse(self.installer.isProductInstalled(
            'senaite.monkeypatches'))

    def test_browserlayer_removed(self):
        """Test that ISenaiteMonkeypatchesLayer is removed."""
        from senaite.monkeypatches.interfaces import \
            ISenaiteMonkeypatchesLayer
        from plone.browserlayer import utils
        self.assertNotIn(
            ISenaiteMonkeypatchesLayer,
            utils.registered_layers())
