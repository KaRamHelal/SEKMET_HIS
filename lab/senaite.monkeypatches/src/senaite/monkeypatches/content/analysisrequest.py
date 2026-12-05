# -*- coding: utf-8 -*-

from bika.lims import api
from bika.lims.interfaces import IGuardAdapter
from Products.Archetypes.atapi import StringField
from Products.Archetypes.atapi import StringWidget
from Products.Archetypes.ClassGen import generateMethods
from senaite.jsonapi import api as jsonapi_api
from senaite.jsonapi.interfaces import ICreate
from zope.interface import implementer

import bika.lims.content.analysisrequest as analysisrequest_to_patch

from senaite.monkeypatches.setuphandlers import (
    EXTERNAL_REPORT_ATTACHMENT_TYPE_UID,
)


def _add_snapshot_field(name, label):
    field = analysisrequest_to_patch.schema.get(name)
    if field is None:
        field = StringField(
            name,
            mode="rw",
            required=False,
            widget=StringWidget(
                label=label,
                visible={
                    "add": "invisible",
                    "edit": "invisible",
                    "view": "invisible",
                    "header_table": "invisible",
                    "secondary": "invisible",
                },
            ),
        )
        analysisrequest_to_patch.schema.addField(field)
    mutator_name = field.mutator or ("set" + name[0].upper() + name[1:])
    if not hasattr(analysisrequest_to_patch.AnalysisRequest, mutator_name):
        generateMethods(analysisrequest_to_patch.AnalysisRequest, [field])


_add_snapshot_field("operatingOrganization", "Operating organization")
_add_snapshot_field("serviceLocation", "Service location")

SNAPSHOT_FIELDS = ("operatingOrganization", "serviceLocation")


@implementer(ICreate)
class AnalysisRequestCreateAdapter(object):
    """Persist the complete JSON API record in the native create request."""

    def __init__(self, context):
        self.context = context

    def is_creation_allowed(self):
        return True

    def is_creation_delegated(self):
        return True

    def create_object(self, **data):
        analysis_request = jsonapi_api.create_analysisrequest(
            self.context, **data)
        # Native create applies every schema field; a second pass over fields
        # such as Template fails once the sample exists. Only the send-out
        # snapshots need it (D184, D237).
        snapshots = dict(
            (key, value)
            for key, value in data.items()
            if key in SNAPSHOT_FIELDS
        )
        jsonapi_api.update_object_with_data(analysis_request, snapshots)
        return analysis_request


def _field_value(context, name):
    field = context.getField(name)
    return field.get(context) if field is not None else None


@implementer(IGuardAdapter)
class ExternalReportRestoreGuard(object):
    """Require returned evidence before restoring a dispatched send-out."""

    def __init__(self, context):
        self.context = context

    def guard(self, transition):
        if transition != "restore":
            return True

        is_sendout = any((
            _field_value(self.context, "operatingOrganization"),
            _field_value(self.context, "serviceLocation"),
        ))
        if not is_sendout:
            return True

        dispatch_times = [
            event.get("time")
            for event in api.get_review_history(self.context)
            if event.get("action") == "dispatch" and event.get("time")
        ]
        if not dispatch_times:
            return False
        latest_dispatch = max(dispatch_times)

        for reference in self.context.getAttachment() or ():
            attachment = reference
            if not hasattr(attachment, "getAttachmentTypeUID"):
                attachment = api.get_object(reference, default=None)
            if attachment is None:
                continue
            loaded = attachment.getDateLoaded()
            if (attachment.getAttachmentTypeUID() ==
                    EXTERNAL_REPORT_ATTACHMENT_TYPE_UID and loaded and
                    loaded > latest_dispatch):
                return True
        return False
