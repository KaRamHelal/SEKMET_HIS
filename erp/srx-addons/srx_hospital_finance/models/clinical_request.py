import math
import re
import uuid

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools.float_utils import float_compare


INTEGRATION_GROUP = "srx_hospital_finance.group_srx_clinical_fulfillment_integration"
FINANCE_GROUP = "srx_hospital_finance.group_srx_finance_officer"
DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
# An orderable is an OpenMRS concept or drug UUID: CIEL concepts use the
# 36-character form 785AAAA..., not RFC 4122, and are kept exactly (D237).
ORDERABLE_UUID_RE = re.compile(r"[0-9A-Fa-f-]{36}")
PAYLOAD_FIELDS = {
    "action", "resource_type", "resource_uuid", "source_version", "digest",
    "patient_uuid", "visit_uuid", "encounter_uuid", "orderable_uuid", "display",
    "quantity", "uom_external_id", "fulfillment_destination",
    "operating_organization_id", "service_location_kind", "service_location",
    "billing_responsibility", "specimen_collection_location",
    "replaces_resource_type", "replaces_resource_uuid", "company_id",
}


def _fail(message):
    raise ValidationError(message)


def _orderable_uuid(value, label):
    if not isinstance(value, str) or not ORDERABLE_UUID_RE.fullmatch(value):
        _fail(_("%(label)s must be an OpenMRS UUID.", label=label))
    return value


def _uuid(value, label):
    try:
        canonical = str(uuid.UUID(str(value)))
    except (TypeError, ValueError, AttributeError) as error:
        raise ValidationError(_("%(label)s must be a canonical UUID.", label=label)) from error
    if value != canonical:
        _fail(_("%(label)s must be a canonical UUID.", label=label))
    return value


class ClinicalRequest(models.Model):
    _name = "srx.clinical.request"
    _description = "SRX Clinical Request Commercial State"
    _order = "write_date desc, id desc"

    resource_type = fields.Selection(
        [("ServiceRequest", "Service Request"), ("MedicationRequest", "Medication Request")],
        required=True, index=True, readonly=True,
    )
    resource_uuid = fields.Char(required=True, index="btree_not_null", readonly=True)
    source_version = fields.Char(required=True, readonly=True)
    digest = fields.Char(required=True, readonly=True)
    conflict_digest = fields.Char(readonly=True)
    patient_uuid = fields.Char(required=True, index="btree_not_null", readonly=True)
    visit_uuid = fields.Char(required=True, index="btree_not_null", readonly=True)
    encounter_uuid = fields.Char(required=True, readonly=True)
    orderable_uuid = fields.Char(required=True, readonly=True)
    display = fields.Char(required=True, readonly=True)
    quantity = fields.Float(required=True, readonly=True)
    uom_external_id = fields.Char(readonly=True)
    fulfillment_destination = fields.Selection(
        [("internal", "Internal"), ("external", "External")], required=True, readonly=True
    )
    operating_organization_id = fields.Many2one("res.partner", readonly=True, ondelete="restrict")
    service_location_kind = fields.Selection(
        [("on-site", "On-site"), ("off-site", "Off-site")], required=True, readonly=True
    )
    service_location = fields.Char(required=True, readonly=True)
    billing_responsibility = fields.Selection(
        [("hospital", "Hospital"), ("patient-pays-provider", "Patient pays provider")],
        required=True, readonly=True,
    )
    specimen_collection_location = fields.Char(readonly=True)
    replaces_resource_type = fields.Selection(
        [("ServiceRequest", "Service Request"), ("MedicationRequest", "Medication Request")],
        readonly=True,
    )
    replaces_resource_uuid = fields.Char(readonly=True)
    company_id = fields.Many2one("res.company", required=True, readonly=True, ondelete="restrict")
    patient_id = fields.Many2one("res.partner", readonly=True, ondelete="restrict")
    sale_order_id = fields.Many2one("sale.order", readonly=True, ondelete="restrict")
    sale_order_line_id = fields.Many2one("sale.order.line", readonly=True, ondelete="set null")
    purchase_order_line_ids = fields.One2many(
        related="sale_order_line_id.purchase_line_ids", string="Purchase Lines", readonly=True
    )
    state = fields.Selection(
        [
            ("mapping_pending", "Mapping Pending"), ("unpriced", "Unpriced"),
            ("provisional", "Provisional"), ("cancelled", "Cancelled"),
            ("poisoned", "Poisoned"),
            ("reconciliation_required", "Reconciliation Required"),
        ], required=True, default="mapping_pending", index=True, readonly=True,
    )
    status_detail = fields.Char(readonly=True)

    _sql_constraints = [(
        "srx_clinical_request_identity_unique",
        "unique(resource_type, resource_uuid)",
        "A clinical request has only one Odoo commercial state.",
    )]

    @api.model
    def srx_apply_clinical_request(self, payload):
        if not self.env.su and not self.env.user.has_group(INTEGRATION_GROUP):
            raise AccessError(_("Clinical requests are restricted to the integration service identity."))
        values = self._validate_payload(payload)
        lock_keys = [f"{values['resource_type']}:{values['resource_uuid']}"]
        if values["replaces_resource_uuid"]:
            lock_keys.append(f"{values['replaces_resource_type']}:{values['replaces_resource_uuid']}")
        for lock_key in sorted(lock_keys):
            self.env.cr.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [lock_key])
        return self.sudo()._apply_values(values)

    def action_reconcile(self):
        self.ensure_one()
        if not self.env.su and not self.env.user.has_group(FINANCE_GROUP):
            raise AccessError(_("Only Finance may reconcile a clinical request."))
        if self.state not in (
            "mapping_pending", "unpriced", "poisoned", "reconciliation_required"
        ):
            _fail(_("Only unresolved clinical requests may be reconciled."))
        self.env.cr.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            [f"{self.resource_type}:{self.resource_uuid}"],
        )
        request = self.sudo()
        if request.state == "poisoned":
            request.write({"state": "mapping_pending"})
            return request._response("mapping_pending")
        if request.state == "reconciliation_required":
            successors = self.search([
                ("replaces_resource_type", "=", request.resource_type),
                ("replaces_resource_uuid", "=", request.resource_uuid),
                ("state", "=", "reconciliation_required"),
            ])
            if len(successors) > 1:
                _fail("SRX_REPLACEMENT_MAPPING_INTEGRITY")
            if successors:
                return successors.sudo()._reconcile_replacement()
            if request.replaces_resource_uuid:
                return request._reconcile_replacement()
            if request.status_detail == "cancel_committed_commercial_effect":
                return request._cancel_provisional()
        return request._apply_with_replacement()

    def _reconcile_replacement(self):
        self.ensure_one()
        prior = self.search([
            ("resource_type", "=", self.replaces_resource_type),
            ("resource_uuid", "=", self.replaces_resource_uuid),
        ], limit=1)
        if not prior or not prior._can_cancel():
            return self._response("reconciliation_required")
        return self._apply_with_replacement(prior)

    def _apply_with_replacement(self, prior=None):
        self.ensure_one()
        if prior is None and self.replaces_resource_uuid:
            prior = self.search([
                ("resource_type", "=", self.replaces_resource_type),
                ("resource_uuid", "=", self.replaces_resource_uuid),
            ], limit=1)
        response = self._apply_commercial()
        if response["status"] == "applied" and prior:
            prior._cancel_provisional(strict=True)
        return response

    @api.model
    def _apply_values(self, values):
        request = self.search([
            ("resource_type", "=", values["resource_type"]),
            ("resource_uuid", "=", values["resource_uuid"]),
        ], limit=1)
        if request:
            stored_version = request._numeric_version()
            if values["source_version"] < stored_version:
                return request._response("noop_older")
            if request.state == "poisoned":
                if (
                    values["source_version"] == stored_version
                    and values["digest"] == request.digest
                ):
                    return request._response("noop")
                if request.conflict_digest != values["digest"]:
                    request.write({"conflict_digest": values["digest"]})
                return request._response("poisoned")
            if values["source_version"] == stored_version:
                if values["action"] == "cancel" and values["digest"] != request.digest:
                    # D229: a discontinued OpenMRS order is sent as a cancel of
                    # the original request at its unchanged source version.
                    return request._cancel_provisional()
                if values["digest"] != request.digest:
                    request.write({"state": "poisoned", "conflict_digest": values["digest"],
                                   "status_detail": "same_version_digest_conflict"})
                    return request._response("poisoned")
                if request.state in ("mapping_pending", "unpriced") and values["action"] == "upsert":
                    return request._apply_with_replacement()
                return request._response("noop")
            if request._immutable_changed(values):
                request.write({"state": "poisoned", "conflict_digest": values["digest"],
                               "status_detail": "immutable_correlation_changed"})
                return request._response("poisoned")

        write_values = self._stored_values(values)
        if request:
            request.write(write_values)
        else:
            request = self.create(write_values)

        prior = self.browse()
        if values["replaces_resource_uuid"]:
            prior = self.search([
                ("resource_type", "=", values["replaces_resource_type"]),
                ("resource_uuid", "=", values["replaces_resource_uuid"]),
            ], limit=1)
            if prior and not prior._can_cancel():
                detail = "committed_commercial_effect"
                prior.write({"state": "reconciliation_required", "status_detail": detail})
                request.write({"state": "reconciliation_required", "status_detail": detail})
                return request._response("reconciliation_required")
        if values["action"] == "cancel":
            response = request._cancel_provisional()
            if prior and response["status"] == "cancelled":
                prior_response = prior._cancel_provisional()
                if prior_response["status"] != "cancelled":
                    return prior_response
            return response

        return request._apply_with_replacement(prior)

    def _apply_commercial(self):
        self.ensure_one()
        product = self._resolve_product()
        if not product:
            self.write({"state": "mapping_pending", "status_detail": "product_mapping_absent"})
            return self._response("mapping_pending")
        uom = self._resolve_uom(product)
        if uom != product.uom_id:
            # D229: quantities are in the product's own unit (whole packs);
            # another unit is never priced or issued 1:1.
            self.write({"state": "mapping_pending", "status_detail": "unit_not_product_unit"})
            return self._response("mapping_pending")
        patient = self._resolve_patient()
        if not patient:
            self.write({"state": "mapping_pending", "status_detail": "patient_mapping_absent"})
            return self._response("mapping_pending")
        if patient.company_id and patient.company_id != self.company_id:
            _fail("SRX_COMPANY_CONTEXT_INTEGRITY")
        price = self._resolve_price(product, patient)
        if float_compare(price, 0, precision_rounding=patient.property_product_pricelist.currency_id.rounding) <= 0:
            self.write({"patient_id": patient.id, "state": "unpriced",
                        "status_detail": "tariff_not_positive"})
            return self._response("unpriced")
        order = self._resolve_order(patient)
        if not order:
            return self._response("reconciliation_required")
        line = self.sale_order_line_id
        line_values = {
            "order_id": order.id, "product_id": product.id, "name": self.display,
            "product_uom_qty": self.quantity, "product_uom": uom.id, "price_unit": price,
            "company_id": self.company_id.id,
            "srx_source_resource_type": self.resource_type,
            "srx_source_resource_uuid": self.resource_uuid,
            "srx_source_resource_version": self.source_version,
            "srx_source_event_id": f"{self.resource_type}:{self.resource_uuid}:{self.source_version}",
            "srx_charge_state": "provisional", "srx_clinical_request_id": self.id,
        }
        if line:
            if line.srx_charge_state != "provisional":
                self.write({"state": "reconciliation_required", "status_detail": "committed_commercial_effect"})
                return self._response("reconciliation_required")
            line.write(line_values)
        else:
            line = self.env["sale.order.line"].create(line_values)
        self.write({"patient_id": patient.id, "sale_order_id": order.id,
                    "sale_order_line_id": line.id, "state": "provisional", "status_detail": False})
        self._apply_native_procurement(product, line)
        return self._response("applied")

    def _apply_native_procurement(self, product, line):
        if self.fulfillment_destination != "external":
            return
        supplier = self.operating_organization_id
        seller = product.with_company(self.company_id)._select_seller(
            partner_id=supplier, quantity=self.quantity, uom_id=line.product_uom
        )
        if not seller or seller.partner_id != supplier:
            _fail(_("The selected operating organization has no matching native vendor tariff."))
        if product.type == "service":
            if not product.with_company(self.company_id).service_to_purchase:
                _fail(_("The external service is not configured as a subcontract service."))
            line._purchase_service_generation()
            return
        if product.type not in ("product", "consu"):
            _fail(_("The external request product cannot use native dropshipping."))
        route = self.env.ref("stock_dropshipping.route_drop_shipping")
        line.route_id = route
        group = line.order_id.procurement_group_id
        if not group:
            group = self.env["procurement.group"].create(line._prepare_procurement_group_vals())
            line.order_id.procurement_group_id = group
        values = line._prepare_procurement_values(group_id=group)
        values.update({"route_ids": route, "supplierinfo_id": seller})
        quantity, uom = line.product_uom._adjust_uom_quantities(self.quantity, product.uom_id)
        self.env["procurement.group"].run([line._create_procurement(quantity, uom, values)])

    def _cancel_provisional(self, strict=False):
        self.ensure_one()
        if not self._can_cancel():
            self.write({
                "state": "reconciliation_required",
                "status_detail": "cancel_committed_commercial_effect",
            })
            if strict:
                _fail(_("A replaced clinical request has committed commercial effects."))
            return self._response("reconciliation_required")
        line = self.sale_order_line_id
        if line:
            purchases = line.purchase_line_ids
            orders = purchases.order_id
            purchases.unlink()
            # Odoo deletes only cancelled purchase orders (D227).
            emptied = orders.filtered(lambda order: order.state == "draft" and not order.order_line)
            emptied.button_cancel()
            emptied.unlink()
            line.unlink()
        self.write({"state": "cancelled", "sale_order_line_id": False, "status_detail": False})
        return self._response("cancelled")

    def _can_cancel(self):
        self.ensure_one()
        line = self.sale_order_line_id
        return not line or (
            line.srx_charge_state == "provisional"
            and not line.move_ids.filtered(lambda move: move.state != "cancel")
            and all(purchase.state == "draft" for purchase in line.purchase_line_ids.order_id)
        )

    def _resolve_product(self):
        refs = self.env["ir.model.data"].sudo().search([
            ("module", "=", "init"), ("name", "=", self.orderable_uuid),
            ("model", "=", "product.product"),
        ])
        if not refs:
            return self.env["product.product"]
        if len(refs) != 1:
            _fail("SRX_ORDERABLE_MAPPING_INTEGRITY")
        product = self.env["product.product"].sudo().with_context(active_test=False).browse(refs.res_id).exists()
        if len(product) != 1 or not product.active or not product.sale_ok:
            _fail("SRX_ORDERABLE_MAPPING_INTEGRITY")
        return product.with_company(self.company_id)

    def _resolve_patient(self):
        patients = self.env["res.partner"].sudo().with_context(active_test=False).search([
            ("srx_openmrs_patient_uuid", "=", self.patient_uuid),
        ])
        if not patients:
            return patients
        if len(patients) != 1 or not patients.active or patients.srx_is_payer:
            _fail("SRX_PATIENT_MAPPING_INTEGRITY")
        return patients

    def _resolve_price(self, product, patient):
        pricelist = patient.with_company(self.company_id).property_product_pricelist
        if not pricelist or not pricelist.active or (
            pricelist.company_id and pricelist.company_id != self.company_id
        ):
            _fail("SRX_PRICE_CONTEXT_INTEGRITY")
        amount, _rule = pricelist._get_product_price_rule(product, self.quantity, uom=product.uom_id)
        return pricelist.currency_id.round(amount)

    def _resolve_order(self, patient):
        orders = self.env["sale.order"].search([
            ("srx_openmrs_visit_uuid", "=", self.visit_uuid), ("company_id", "=", self.company_id.id)
        ])
        if len(orders) > 1 or (orders and orders.partner_id != patient):
            _fail(_("Clinical visit sale-order mapping is inconsistent."))
        if orders and orders.state != "draft":
            self.write({"state": "reconciliation_required", "status_detail": "visit_quotation_committed"})
            return self.env["sale.order"]
        return orders or self.env["sale.order"].create({
            "partner_id": patient.id, "company_id": self.company_id.id,
            "srx_openmrs_patient_uuid": self.patient_uuid,
            "srx_openmrs_visit_uuid": self.visit_uuid,
            "srx_openmrs_encounter_uuid": self.encounter_uuid,
            "srx_charge_state": "open",
        })

    def _resolve_uom(self, product):
        if self.resource_type == "ServiceRequest":
            if self.uom_external_id:
                _fail("SRX_UOM_MAPPING_INTEGRITY")
            return product.uom_id
        module, separator, name = self.uom_external_id.partition(".")
        if not separator:
            _fail("SRX_UOM_MAPPING_INTEGRITY")
        refs = self.env["ir.model.data"].sudo().search([
            ("module", "=", module), ("name", "=", name), ("model", "=", "uom.uom")
        ])
        uom = self.env["uom.uom"].sudo().browse(refs.res_id).exists() if len(refs) == 1 else self.env["uom.uom"]
        if len(uom) != 1 or uom.category_id != product.uom_id.category_id:
            _fail("SRX_UOM_MAPPING_INTEGRITY")
        return uom

    def _numeric_version(self):
        if not self.source_version.isdigit():
            _fail(_("Stored clinical request source version is invalid."))
        return int(self.source_version)

    def _immutable_changed(self, values):
        return any((
            self.patient_uuid != values["patient_uuid"], self.visit_uuid != values["visit_uuid"],
            self.encounter_uuid != values["encounter_uuid"], self.orderable_uuid != values["orderable_uuid"],
            self.quantity != values["quantity"], self.uom_external_id != values["uom_external_id"],
            self.fulfillment_destination != values["fulfillment_destination"],
            self.operating_organization_id.id != (values["operating_organization_id"] or False),
            self.service_location_kind != values["service_location_kind"],
            self.service_location != values["service_location"],
            self.billing_responsibility != values["billing_responsibility"],
            (self.specimen_collection_location or False) != values["specimen_collection_location"],
            self.company_id.id != values["company_id"],
            (self.replaces_resource_type or False) != values["replaces_resource_type"],
            (self.replaces_resource_uuid or False) != values["replaces_resource_uuid"],
        ))

    @api.model
    def _stored_values(self, values):
        return {key: value for key, value in values.items() if key not in ("action", "source_version")} | {
            "source_version": str(values["source_version"]), "state": "mapping_pending",
        }

    def _response(self, status):
        return {
            "status": status,
            "resource_type": self.resource_type,
            "resource_uuid": self.resource_uuid,
            "source_version": self.source_version,
            "digest": self.digest,
            "conflict_digest": self.conflict_digest if status == "poisoned" else False,
            "state": self.state,
            "detail": self.status_detail or False,
        }

    @api.model
    def _validate_payload(self, payload):
        if not isinstance(payload, dict) or set(payload) != PAYLOAD_FIELDS:
            _fail(_("Clinical request requires the exact canonical payload fields."))
        values = dict(payload)
        if values["action"] not in ("upsert", "cancel") or values["resource_type"] not in ("ServiceRequest", "MedicationRequest"):
            _fail(_("Clinical request action or resource type is unsupported."))
        for key in ("resource_uuid", "patient_uuid", "visit_uuid", "encounter_uuid"):
            _uuid(values[key], key)
        _orderable_uuid(values["orderable_uuid"], "orderable_uuid")
        if isinstance(values["source_version"], bool) or not isinstance(values["source_version"], int) or values["source_version"] < 0:
            _fail(_("Clinical request source version must be a non-negative integer."))
        if not isinstance(values["digest"], str) or not DIGEST_RE.fullmatch(values["digest"]):
            _fail(_("Clinical request digest must be a lowercase SHA-256 value."))
        if not isinstance(values["display"], str) or not values["display"].strip() or values["display"] != values["display"].strip():
            _fail(_("Clinical request display must be non-empty and trimmed."))
        if isinstance(values["quantity"], bool) or not isinstance(values["quantity"], (int, float)) or not math.isfinite(values["quantity"]) or values["quantity"] <= 0:
            _fail(_("Clinical request quantity must be finite and positive."))
        if values["billing_responsibility"] != "hospital":
            _fail(_("Direct-paid requests must not enter the hospital commercial boundary."))
        destination, kind, organization = values["fulfillment_destination"], values["service_location_kind"], values["operating_organization_id"]
        if destination not in ("internal", "external") or kind not in ("on-site", "off-site"):
            _fail(_("Clinical request fulfillment selection is invalid."))
        if destination == "internal" and (kind != "on-site" or organization):
            _fail(_("Internal fulfillment must be on-site without an external organization."))
        if destination == "external" and (not isinstance(organization, int) or isinstance(organization, bool) or organization <= 0):
            _fail(_("External hospital-paid fulfillment requires an Odoo organization identifier."))
        if kind == "on-site":
            _uuid(values["service_location"], "service_location")
        elif not isinstance(values["service_location"], str) or not values["service_location"].strip():
            _fail(_("Off-site service location is required."))
        if values["specimen_collection_location"]:
            _uuid(values["specimen_collection_location"], "specimen_collection_location")
        replaces_type, replaces_uuid = values["replaces_resource_type"], values["replaces_resource_uuid"]
        if bool(replaces_type) != bool(replaces_uuid) or (replaces_type and replaces_type != values["resource_type"]):
            _fail(_("Clinical request replacement identity is invalid."))
        if replaces_uuid:
            _uuid(replaces_uuid, "replaces_resource_uuid")
        uom_external_id = values["uom_external_id"]
        if values["resource_type"] == "ServiceRequest":
            if uom_external_id is not False:
                _fail("SRX_UOM_MAPPING_INTEGRITY")
        elif not isinstance(uom_external_id, str) or uom_external_id.count(".") != 1:
            _fail("SRX_UOM_MAPPING_INTEGRITY")
        company_id = values["company_id"]
        if isinstance(company_id, bool) or not isinstance(company_id, int) or company_id <= 0:
            _fail("SRX_COMPANY_CONTEXT_INTEGRITY")
        company = self.env["res.company"].sudo().browse(company_id).exists()
        if len(company) != 1:
            _fail("SRX_COMPANY_CONTEXT_INTEGRITY")
        organization_record = self.env["res.partner"].sudo().browse(organization).exists() if organization else self.env["res.partner"]
        if organization and (
            len(organization_record) != 1
            or not organization_record.active
            or organization_record.supplier_rank <= 0
        ):
            _fail(_("Operating organization must be one active configured supplier."))
        return values


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    srx_clinical_request_id = fields.Many2one(
        "srx.clinical.request", copy=False, readonly=True, index="btree_not_null", ondelete="set null"
    )

    def _retrieve_purchase_partner(self):
        self.ensure_one()
        if self.srx_clinical_request_id.operating_organization_id:
            return self.srx_clinical_request_id.operating_organization_id
        return super()._retrieve_purchase_partner()
