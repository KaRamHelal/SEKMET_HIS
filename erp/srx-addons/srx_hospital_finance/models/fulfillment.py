import math
import re
import uuid
from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_compare, float_is_zero


FULFILLMENT_TYPES = {
    "MedicationDispense": "MedicationRequest",
    "MedicalSupplyDispense": "SupplyRequest",
}
PAYLOAD_FIELDS = {
    "resource_type",
    "resource_uuid",
    "source_version",
    "digest",
    "patient_uuid",
    "visit_uuid",
    "request_resource_type",
    "request_resource_uuid",
    "location_uuid",
    "quantity",
    "uom_external_id",
    "orderable_uuid",
}
DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
OPENMRS_UUID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{35}$")
FULFILLMENT_GROUP = "srx_hospital_finance.group_srx_clinical_fulfillment_integration"
FINANCE_GROUP = "srx_hospital_finance.group_srx_finance_officer"
CLINICAL_REPORT_GROUPS = (
    "srx_hospital_finance.group_srx_pharmacist",
    "srx_hospital_finance.group_srx_storekeeper",
)
CLINICAL_EFFECTS = ("issue", "return")


class _FulfillmentBlocked(Exception):
    """A correctable condition recorded on the version's event; the EIP retries it (D229)."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def _is_clinical_stock_report_only_user(env):
    if (
        env.su
        or env.user.has_group("base.group_system")
        or env.user.has_group(FULFILLMENT_GROUP)
    ):
        return False
    return any(env.user.has_group(group) for group in CLINICAL_REPORT_GROUPS)


def _raise_read_only_clinical_stock_report():
    raise AccessError(
        _(
            "Clinical stock reports are read-only for Pharmacist and Storekeeper operators."
        )
    )


def _values_target_clinical_picking(env, values):
    picking_id = values.get("picking_id")
    if not picking_id:
        return False
    picking = env["stock.picking"].sudo().browse(picking_id).exists()
    return bool(picking and picking.srx_clinical_effect in CLINICAL_EFFECTS)


def _require_uuid(value, label):
    try:
        parsed = uuid.UUID(str(value))
    except (AttributeError, TypeError, ValueError) as error:
        raise ValidationError(_("%(label)s must be a canonical UUID.", label=label)) from error
    if value != str(parsed):
        raise ValidationError(_("%(label)s must use canonical lowercase UUID form.", label=label))
    return value


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    srx_requested_quantity = fields.Float(
        string="Clinical Requested Quantity",
        copy=False,
        readonly=True,
        digits="Product Unit of Measure",
        help="Original requested quantity in the product base UOM, retained while the native charge quantity tracks fulfilled net.",
    )
    srx_clinical_picking_ids = fields.One2many(
        "stock.picking", "srx_parent_sale_order_line_id", string="Clinical Stock Effects", copy=False
    )
    srx_fulfilled_quantity = fields.Float(
        compute="_compute_srx_fulfillment",
        store=True,
        copy=False,
        digits="Product Unit of Measure",
    )
    srx_fulfillment_state = fields.Selection(
        [("none", "Not Fulfilled"), ("partial", "Partially Fulfilled"), ("full", "Fulfilled")],
        compute="_compute_srx_fulfillment",
        store=True,
        copy=False,
    )

    @api.depends(
        "product_uom_qty",
        "srx_requested_quantity",
        "product_uom",
        "product_id.uom_id",
        "srx_clinical_picking_ids.state",
        "srx_clinical_picking_ids.srx_clinical_effect",
        "srx_clinical_picking_ids.move_ids.quantity",
        "srx_clinical_picking_ids.move_ids.product_uom",
    )
    def _compute_srx_fulfillment(self):
        for line in self:
            fulfilled = line._srx_net_fulfilled_quantity()
            line.srx_fulfilled_quantity = fulfilled
            ordered = line.srx_requested_quantity
            if not ordered and line.product_id and line.product_uom:
                ordered = line.product_uom._compute_quantity(
                    line.product_uom_qty,
                    line.product_id.uom_id,
                    raise_if_failure=False,
                )
            rounding = line.product_id.uom_id.rounding if line.product_id else 0.01
            if float_compare(fulfilled, 0, precision_rounding=rounding) <= 0:
                line.srx_fulfillment_state = "none"
            elif float_compare(fulfilled, ordered, precision_rounding=rounding) < 0:
                line.srx_fulfillment_state = "partial"
            else:
                line.srx_fulfillment_state = "full"

    def _srx_net_fulfilled_quantity(self, resource_type=None, resource_uuid=None):
        self.ensure_one()
        if not self.product_id:
            return 0.0
        total = 0.0
        pickings = self.sudo().srx_clinical_picking_ids.filtered(
            lambda item: item.state == "done"
            and (not resource_type or item.srx_clinical_resource_type == resource_type)
            and (not resource_uuid or item.srx_clinical_resource_uuid == resource_uuid)
        )
        for picking in pickings:
            sign = 1 if picking.srx_clinical_effect == "issue" else -1
            for move in picking.move_ids.filtered(lambda item: item.state == "done"):
                total += sign * move.product_uom._compute_quantity(
                    move.quantity, self.product_id.uom_id, raise_if_failure=False
                )
        return max(total, 0.0)

    def _srx_posted_customer_invoices(self):
        self.ensure_one()
        return self.order_id.invoice_ids.filtered(
            lambda invoice: invoice.state == "posted"
            and invoice.move_type == "out_invoice"
            and self in invoice.invoice_line_ids.sale_line_ids
        )


class StockPicking(models.Model):
    _inherit = "stock.picking"

    srx_parent_sale_order_line_id = fields.Many2one(
        "sale.order.line", copy=False, index="btree_not_null", ondelete="restrict"
    )
    srx_clinical_product_id = fields.Many2one(
        "product.product",
        string="Clinical Product",
        related="srx_parent_sale_order_line_id.product_id",
        store=True,
        readonly=True,
    )
    srx_clinical_location_id = fields.Many2one(
        "stock.location",
        related="srx_parent_sale_order_line_id.srx_stock_location_id",
        store=True,
        readonly=True,
    )
    srx_clinical_effect = fields.Selection(
        [("issue", "Clinical Issue"), ("return", "Clinical Return")], copy=False, index=True
    )
    srx_clinical_resource_type = fields.Char(copy=False, index=True)
    srx_clinical_resource_uuid = fields.Char(copy=False, index="btree_not_null")
    srx_source_event_id = fields.Char(copy=False, index="btree_not_null")
    # OpenMRS FHIR versions are epoch-millisecond values and therefore exceed
    # PostgreSQL's four-byte integer range.  Keep the canonical decimal value
    # losslessly and compare it numerically at the application boundary.
    srx_source_version = fields.Char(copy=False, index=True)
    srx_payload_digest = fields.Char(copy=False)
    srx_request_resource_type = fields.Char(copy=False, index=True)
    srx_request_resource_uuid = fields.Char(copy=False, index="btree_not_null")
    srx_openmrs_patient_uuid = fields.Char(copy=False, index="btree_not_null")
    srx_openmrs_visit_uuid = fields.Char(copy=False, index="btree_not_null")
    srx_openmrs_location_uuid = fields.Char(copy=False, index="btree_not_null")
    srx_clinical_fulfillment_event_ids = fields.Many2many(
        "srx.clinical.fulfillment.event",
        "srx_clinical_event_picking_rel",
        "picking_id",
        "event_id",
        string="Clinical Fulfillment Events",
        copy=False,
    )

    @api.model_create_multi
    def create(self, values_list):
        protected = {
            "srx_parent_sale_order_line_id",
            "srx_clinical_effect",
            "srx_clinical_resource_type",
            "srx_clinical_resource_uuid",
            "srx_source_event_id",
            "srx_source_version",
            "srx_payload_digest",
            "srx_request_resource_type",
            "srx_request_resource_uuid",
            "srx_openmrs_patient_uuid",
            "srx_openmrs_visit_uuid",
            "srx_openmrs_location_uuid",
            "srx_clinical_fulfillment_event_ids",
        }
        if (
            not self.env.su
            and any(protected.intersection(values) for values in values_list)
            and not self.env.user.has_group(FULFILLMENT_GROUP)
        ):
            raise AccessError(_("Only the integration service may create clinical stock correlation."))
        return super().create(values_list)

    def write(self, values):
        if _is_clinical_stock_report_only_user(self.env) and any(
            picking.sudo().srx_clinical_effect in CLINICAL_EFFECTS
            for picking in self
        ):
            _raise_read_only_clinical_stock_report()
        protected = {
            "srx_parent_sale_order_line_id",
            "srx_clinical_effect",
            "srx_clinical_resource_type",
            "srx_clinical_resource_uuid",
            "srx_source_event_id",
            "srx_source_version",
            "srx_payload_digest",
            "srx_request_resource_type",
            "srx_request_resource_uuid",
            "srx_openmrs_patient_uuid",
            "srx_openmrs_visit_uuid",
            "srx_openmrs_location_uuid",
            "srx_clinical_fulfillment_event_ids",
        }
        if (
            protected.intersection(values)
            and not self.env.su
            and not self.env.user.has_group(FULFILLMENT_GROUP)
        ):
            raise AccessError(_("Only the integration service may alter clinical stock correlation."))
        return super().write(values)

    def unlink(self):
        if _is_clinical_stock_report_only_user(self.env) and any(
            picking.sudo().srx_clinical_effect in CLINICAL_EFFECTS
            for picking in self
        ):
            _raise_read_only_clinical_stock_report()
        return super().unlink()

    @api.model
    def srx_apply_clinical_fulfillment(self, payload):
        """Apply one committed clinical fact as an atomic native Odoo stock delta."""
        if not self.env.su and not self.env.user.has_group(FULFILLMENT_GROUP):
            raise AccessError(_("Clinical fulfillment is restricted to the integration service identity."))
        values = self._srx_validate_fulfillment_payload(payload)
        lock_key = f"{values['resource_type']}:{values['resource_uuid']}"
        self.env.cr.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [lock_key])

        Event = self.env["srx.clinical.fulfillment.event"].sudo()
        event_id = f"{lock_key}:{values['source_version']}"
        existing = Event.search([("event_id", "=", event_id)], limit=1)
        if existing:
            if existing.digest != values["digest"]:
                existing.write(
                    {
                        "poisoned": True,
                        "conflict_digest": values["digest"],
                        "poison_reason": "same-version-different-digest",
                        "state": "poisoned",
                    }
                )
                return {
                    "status": "poisoned",
                    "event_id": event_id,
                    "reason": "same-version-different-digest",
                }
            if existing.poisoned:
                return {"status": "poisoned", "event_id": event_id, "reason": existing.poison_reason}
            if existing.state != "blocked":
                return {
                    "status": "noop_older" if existing.state == "ignored_older" else "noop",
                    "event_id": event_id,
                    "resource_quantity": existing.desired_quantity,
                    "fulfilled_quantity": existing.aggregate_quantity,
                    "picking_ids": existing.picking_ids.ids,
                }

        poisoned_resource = Event.search(
            [
                ("resource_type", "=", values["resource_type"]),
                ("resource_uuid", "=", values["resource_uuid"]),
                ("poisoned", "=", True),
            ],
            limit=1,
        )
        if poisoned_resource:
            return {
                "status": "poisoned",
                "event_id": poisoned_resource.event_id,
                "reason": poisoned_resource.poison_reason,
            }

        resource_events = Event.search(
            [
                ("resource_type", "=", values["resource_type"]),
                ("resource_uuid", "=", values["resource_uuid"]),
            ]
        )
        latest = max(
            resource_events,
            key=lambda event: (self._srx_numeric_source_version(event), event.id),
            default=Event.browse(),
        )
        if latest and latest.poisoned:
            return {
                "status": "poisoned",
                "event_id": latest.event_id,
                "reason": latest.poison_reason,
            }
        if latest and values["source_version"] < self._srx_numeric_source_version(latest):
            ignored_values = self._srx_event_values(
                values, event_id, latest.sale_order_line_id, state="ignored_older"
            )
            ignored_values.update(
                {
                    "desired_quantity": latest.desired_quantity,
                    "aggregate_quantity": latest.sale_order_line_id._srx_net_fulfilled_quantity(),
                }
            )
            ignored = Event.create(ignored_values)
            return {
                "status": "noop_older",
                "event_id": ignored.event_id,
                "resource_quantity": latest.desired_quantity,
                "fulfilled_quantity": ignored.aggregate_quantity,
                "picking_ids": [],
            }
        if latest and self._srx_resource_correlation_changed(latest, values):
            poisoned_values = self._srx_event_values(
                values, event_id, latest.sale_order_line_id, state="poisoned"
            )
            poisoned_values.update(
                {
                    "poisoned": True,
                    "poison_reason": "resource-correlation-changed",
                    "aggregate_quantity": latest.sale_order_line_id._srx_net_fulfilled_quantity(),
                }
            )
            poisoned = Event.create(poisoned_values)
            return {
                "status": "poisoned",
                "event_id": poisoned.event_id,
                "reason": poisoned.poison_reason,
            }
        order, line = self._srx_resolve_fulfillment_line(values)
        self.env.cr.execute("SELECT id FROM sale_order_line WHERE id = %s FOR UPDATE", [line.id])
        line.invalidate_recordset()
        try:
            location, source_uom = self._srx_resolve_fulfillment_bindings(values, order, line)
        except ValidationError as error:
            poison_reason = {
                "SRX_FULFILLMENT_LOCATION_MISMATCH": "immutable-location-mismatch",
                "SRX_LOCATION_NOT_FOUND": "immutable-location-unmapped",
                "SRX_UOM_NOT_FOUND": "immutable-uom-unmapped",
            }.get(error.args[0] if error.args else None)
            if not poison_reason:
                raise
            poisoned_values = self._srx_event_values(
                values, event_id, line, state="poisoned"
            )
            poisoned_values.update(
                {
                    "poisoned": True,
                    "poison_reason": poison_reason,
                    "aggregate_quantity": line._srx_net_fulfilled_quantity(),
                    "blocked_reason": False,
                }
            )
            if existing:
                existing.write(poisoned_values)
                poisoned = existing
            else:
                poisoned = Event.create(poisoned_values)
            return {
                "status": "poisoned",
                "event_id": poisoned.event_id,
                "reason": poisoned.poison_reason,
            }
        nonclinical_moves = line.sudo().move_ids.filtered(
            lambda move: move.state != "cancel" and not move.picking_id.srx_clinical_effect
        )
        if nonclinical_moves:
            raise ValidationError(
                _(
                    "The request already owns a non-clinical native stock move and cannot enter clinical propagation."
                )
            )
        requested_quantity = line.srx_requested_quantity
        if (
            not requested_quantity
            and (line.srx_fulfillment_resource_type or line.srx_fulfillment_resource_uuid)
        ):
            raise ValidationError(
                _(
                    "A pre-cutover singular fulfillment requires bounded manual reconciliation; it cannot enter automatic stock propagation."
                )
            )
        lineage_values = {}
        if not line.srx_openmrs_location_uuid:
            lineage_values["srx_openmrs_location_uuid"] = values["location_uuid"]
        if float_is_zero(requested_quantity, precision_rounding=line.product_id.uom_id.rounding):
            requested_quantity = line.product_uom._compute_quantity(
                line.product_uom_qty,
                line.product_id.uom_id,
                raise_if_failure=True,
            )
            lineage_values["srx_requested_quantity"] = requested_quantity
        if lineage_values:
            line.sudo().write(lineage_values)

        try:
            with self.env.cr.savepoint():
                return self._srx_apply_dispensed_item(
                    values, event_id, existing, order, line, location, source_uom, requested_quantity
                )
        except _FulfillmentBlocked as blocked:
            return self._srx_record_blocked(values, event_id, existing, line, blocked.reason)

    @api.model
    def _srx_apply_dispensed_item(
        self, values, event_id, existing, order, line, location, source_uom, requested_quantity
    ):
        """Issue the dispensed item against the request's one charge line (D229)."""
        try:
            product = self.env["product.product"]._srx_mapped_orderable(values["orderable_uuid"])
        except ValidationError as error:
            if error.args and error.args[0] == "SRX_ORDERABLE_NOT_FOUND":
                raise _FulfillmentBlocked("item-not-mapped") from error
            raise
        if product.type != "product":
            raise ValidationError(_("The dispensed item must be a storable product."))
        if source_uom != product.uom_id:
            raise _FulfillmentBlocked("unit-not-product-unit")
        resource = (values["resource_type"], values["resource_uuid"])
        billing_locked = line.order_id.locked or bool(line._srx_posted_customer_invoices())
        picking_ids = []
        if product != line.product_id:
            # A substitution retargets the request's charge line only before
            # any stock move exists: native Odoo fixes a line's product once it
            # has moves, so a later different product is visibly blocked.
            if line.move_ids.filtered(lambda move: move.state != "cancel"):
                raise _FulfillmentBlocked("mixed-product-dispense")
            if billing_locked:
                raise ValidationError(_("A locked billed order cannot change its dispensed product."))
            line.sudo().write({"product_id": product.id})

        desired_quantity = values["quantity"]
        current_resource_quantity = line._srx_net_fulfilled_quantity(*resource)
        current_aggregate_quantity = line._srx_net_fulfilled_quantity()
        rounding = product.uom_id.rounding
        delta = desired_quantity - current_resource_quantity
        aggregate_quantity = current_aggregate_quantity + delta
        if float_compare(
            aggregate_quantity, requested_quantity, precision_rounding=rounding
        ) > 0:
            raise _FulfillmentBlocked("exceeds-prescribed-quantity")
        if float_compare(aggregate_quantity, 0, precision_rounding=rounding) < 0:
            raise ValidationError(_("Clinical fulfillment aggregate cannot become negative."))
        if billing_locked and float_compare(delta, 0, precision_rounding=rounding) > 0:
            raise ValidationError(
                _("A locked billed order cannot accept additional clinical fulfillment.")
            )
        if float_compare(delta, 0, precision_rounding=rounding) > 0:
            picking = self._srx_create_clinical_issue(line, location, delta, event_id, values)
            picking_ids.append(picking.id)
        elif float_compare(delta, 0, precision_rounding=rounding) < 0:
            returns = self._srx_create_clinical_returns(line, -delta, event_id, values)
            picking_ids.extend(returns.ids)
            self._srx_schedule_credit_note_review(line, event_id)

        line_quantity = line.product_id.uom_id._compute_quantity(
            aggregate_quantity, line.product_uom, raise_if_failure=True
        )
        charge_state = line.srx_charge_state
        if charge_state != "billed":
            charge_state = (
                "billable"
                if float_compare(aggregate_quantity, 0, precision_rounding=rounding) > 0
                else "provisional"
            )
        charge_values = {"srx_charge_state": charge_state}
        if not billing_locked:
            charge_values["product_uom_qty"] = line_quantity
        line.sudo().write(charge_values)

        event_values = self._srx_event_values(values, event_id, line, state="applied")
        event_values.update(
            {
                "patient_id": order.partner_id.id,
                "location_id": location.id,
                "uom_id": source_uom.id,
                "desired_quantity": desired_quantity,
                "effect_quantity": delta,
                "aggregate_quantity": aggregate_quantity,
                "picking_ids": [(6, 0, picking_ids)],
                "blocked_reason": False,
            }
        )
        Event = self.env["srx.clinical.fulfillment.event"].sudo()
        if existing:
            existing.write(event_values)
            event = existing
        else:
            event = Event.create(event_values)
        self._srx_supersede_blocked_versions(values, event_id)
        if picking_ids:
            self.browse(picking_ids).sudo().write(
                {"srx_clinical_fulfillment_event_ids": [(4, event.id)]}
            )
        line.invalidate_recordset(["srx_fulfilled_quantity", "srx_fulfillment_state"])
        return {
            "status": "applied",
            "event_id": event.event_id,
            "effect_quantity": delta,
            "resource_quantity": desired_quantity,
            "fulfilled_quantity": aggregate_quantity,
            "picking_ids": picking_ids,
        }

    @api.model
    def _srx_record_blocked(self, values, event_id, existing, line, reason):
        event_values = self._srx_event_values(values, event_id, line, state="blocked")
        event_values.update(
            {
                "blocked_reason": reason,
                "desired_quantity": values["quantity"],
                "effect_quantity": 0,
                "aggregate_quantity": line._srx_net_fulfilled_quantity(),
            }
        )
        if existing:
            existing.write(event_values)
        else:
            self.env["srx.clinical.fulfillment.event"].sudo().create(event_values)
        self._srx_supersede_blocked_versions(values, event_id)
        return {"status": "blocked", "event_id": event_id, "reason": reason}

    @api.model
    def _srx_supersede_blocked_versions(self, values, event_id):
        older = self.env["srx.clinical.fulfillment.event"].sudo().search(
            [
                ("resource_type", "=", values["resource_type"]),
                ("resource_uuid", "=", values["resource_uuid"]),
                ("state", "=", "blocked"),
                ("event_id", "!=", event_id),
            ]
        ).filtered(
            lambda event: self._srx_numeric_source_version(event) < values["source_version"]
        )
        older.write({"state": "ignored_older", "blocked_reason": False})

    @api.model
    def _srx_resource_correlation_changed(self, latest, values):
        return any(
            (
                latest.patient_uuid != values["patient_uuid"],
                latest.visit_uuid != values["visit_uuid"],
                latest.request_resource_type != values["request_resource_type"],
                latest.request_resource_uuid != values["request_resource_uuid"],
                latest.location_uuid != values["location_uuid"],
            )
        )

    @api.model
    def _srx_numeric_source_version(self, event):
        value = event.source_version
        if not isinstance(value, str) or not value.isdigit():
            raise ValidationError(_("A stored clinical fulfillment source version is invalid."))
        return int(value)

    @api.model
    def _srx_validate_fulfillment_payload(self, payload):
        if not isinstance(payload, dict) or set(payload) != PAYLOAD_FIELDS:
            raise ValidationError(_("Clinical fulfillment requires the exact canonical payload fields."))
        values = dict(payload)
        resource_type = values.get("resource_type")
        if resource_type not in FULFILLMENT_TYPES:
            raise ValidationError(_("Clinical fulfillment resource type is unsupported."))
        if values.get("request_resource_type") != FULFILLMENT_TYPES[resource_type]:
            raise ValidationError(_("Clinical fulfillment request type does not match its resource type."))
        for field_name, label in (
            ("resource_uuid", "Resource UUID"),
            ("patient_uuid", "Patient UUID"),
            ("visit_uuid", "Visit UUID"),
            ("request_resource_uuid", "Request UUID"),
            ("location_uuid", "Location UUID"),
        ):
            _require_uuid(values.get(field_name), label)
        version = values.get("source_version")
        if isinstance(version, bool) or not isinstance(version, int) or version < 0:
            raise ValidationError(_("Clinical fulfillment source_version must be a non-negative integer."))
        digest = values.get("digest")
        if not isinstance(digest, str) or not DIGEST_RE.fullmatch(digest):
            raise ValidationError(_("Clinical fulfillment digest must be a lowercase SHA-256 value."))
        quantity = values.get("quantity")
        if isinstance(quantity, bool) or not isinstance(quantity, (int, float)) or not math.isfinite(quantity) or quantity < 0:
            raise ValidationError(_("Clinical fulfillment quantity must be a finite non-negative number."))
        uom_external_id = values.get("uom_external_id")
        if not isinstance(uom_external_id, str) or uom_external_id.count(".") != 1:
            raise ValidationError(_("Clinical fulfillment requires one canonical UOM external ID."))
        orderable_uuid = values.get("orderable_uuid")
        if not isinstance(orderable_uuid, str) or not OPENMRS_UUID_RE.fullmatch(orderable_uuid):
            raise ValidationError(_("Clinical fulfillment requires the dispensed item's OpenMRS UUID."))
        return values

    @api.model
    def _srx_resolve_fulfillment_line(self, values):
        orders = self.env["sale.order"].sudo().search(
            [
                ("srx_openmrs_patient_uuid", "=", values["patient_uuid"]),
                ("srx_openmrs_visit_uuid", "=", values["visit_uuid"]),
            ]
        )
        if len(orders) != 1:
            raise ValidationError(_("Expected exactly one Odoo sale order for the patient and visit."))
        lines = self.env["sale.order.line"].sudo().search(
            [
                ("order_id", "=", orders.id),
                ("srx_source_resource_type", "=", values["request_resource_type"]),
                ("srx_source_resource_uuid", "=", values["request_resource_uuid"]),
            ]
        )
        if len(lines) != 1 or lines.product_id.type != "product":
            raise ValidationError(_("Expected exactly one storable Odoo charge line for the clinical request."))
        return orders, lines

    @api.model
    def _srx_resolve_fulfillment_bindings(self, values, orders, lines):
        if (
            lines.srx_openmrs_location_uuid
            and lines.srx_openmrs_location_uuid != values["location_uuid"]
        ):
            raise ValidationError("SRX_FULFILLMENT_LOCATION_MISMATCH")
        location = self.env["product.product"]._srx_resolve_location(values["location_uuid"])
        if location.company_id != orders.company_id:
            raise ValidationError(_("The clinical location and sale order belong to different companies."))

        module, name = values["uom_external_id"].split(".", 1)
        external_ids = self.env["ir.model.data"].sudo().search(
            [("module", "=", module), ("name", "=", name), ("model", "=", "uom.uom")]
        )
        if not external_ids:
            raise ValidationError("SRX_UOM_NOT_FOUND")
        if len(external_ids) != 1:
            raise ValidationError("SRX_UOM_MAPPING_INTEGRITY")
        source_uom = self.env["uom.uom"].sudo().browse(external_ids.res_id).exists()
        if len(source_uom) != 1:
            raise ValidationError("SRX_UOM_MAPPING_INTEGRITY")
        return location, source_uom

    @api.model
    def _srx_event_values(self, values, event_id, line, state):
        return {
            "event_id": event_id,
            "resource_type": values["resource_type"],
            "resource_uuid": values["resource_uuid"],
            "source_version": str(values["source_version"]),
            "digest": values["digest"],
            "request_resource_type": values["request_resource_type"],
            "request_resource_uuid": values["request_resource_uuid"],
            "patient_uuid": values["patient_uuid"],
            "visit_uuid": values["visit_uuid"],
            "location_uuid": values["location_uuid"],
            "source_quantity": values["quantity"],
            "uom_external_id": values["uom_external_id"],
            "sale_order_line_id": line.id,
            "state": state,
        }

    @api.model
    def _srx_create_clinical_issue(self, line, location, quantity, event_id, values):
        product = line.product_id
        warehouse = location.warehouse_id
        picking_type = warehouse.out_type_id
        if not warehouse or not warehouse.active or not picking_type or not picking_type.active:
            raise ValidationError(_("The mapped location has no active native outgoing operation."))
        destination = line.order_id.partner_id.with_company(line.order_id.company_id).property_stock_customer
        if not destination:
            raise ValidationError(_("The sale-order patient has no customer stock destination."))

        picking = self.sudo().create(
            {
                "origin": event_id,
                "partner_id": line.order_id.partner_id.id,
                "picking_type_id": picking_type.id,
                "location_id": location.id,
                "location_dest_id": destination.id,
                "srx_parent_sale_order_line_id": line.id,
                "srx_clinical_effect": "issue",
                **self._srx_picking_correlation_values(line, event_id, values),
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "name": product.display_name,
                            "product_id": product.id,
                            "product_uom_qty": quantity,
                            "product_uom": product.uom_id.id,
                            "sale_line_id": line.id,
                            "location_id": location.id,
                            "location_dest_id": destination.id,
                        },
                    )
                ],
            }
        )
        picking.action_confirm()
        move = picking.move_ids
        move._do_unreserve()
        quants = self.env["product.product"]._srx_eligible_quants(
            product, location, location.company_id, fields.Datetime.now()
        )
        remaining = quantity
        for quant in quants:
            if float_is_zero(remaining, precision_rounding=product.uom_id.rounding):
                break
            available = max(quant.quantity - quant.reserved_quantity, 0)
            take = min(available, remaining)
            reserved = move._update_reserved_quantity(
                take,
                quant.location_id,
                quant_ids=quant,
                lot_id=quant.lot_id,
                package_id=quant.package_id,
                owner_id=quant.owner_id,
                strict=True,
            )
            remaining -= reserved
        if not float_is_zero(remaining, precision_rounding=product.uom_id.rounding):
            raise _FulfillmentBlocked("insufficient-stock")
        move.move_line_ids.write({"picked": True})
        picking.with_context(skip_backorder=True).button_validate()
        if picking.state != "done":
            raise UserError(_("The native clinical issue did not validate to Done."))
        return picking

    @api.model
    def _srx_create_clinical_returns(self, line, quantity, event_id, values):
        product = line.product_id
        remaining = quantity
        issues = line.sudo().srx_clinical_picking_ids.filtered(
            lambda item: item.state == "done"
            and item.srx_clinical_effect == "issue"
            and item.srx_clinical_resource_type == values["resource_type"]
            and item.srx_clinical_resource_uuid == values["resource_uuid"]
        ).sorted(lambda item: (item.date_done or item.create_date, item.id), reverse=True)

        allocations = []
        contributing_issues = issues.browse()
        for issue in issues:
            for move in issue.move_ids.filtered(lambda item: item.state == "done"):
                returned_by_key = defaultdict(float)
                for returned_line in move.returned_move_ids.filtered(
                    lambda item: item.state == "done"
                ).move_line_ids:
                    key = (returned_line.lot_id.id, returned_line.location_dest_id.id)
                    returned_by_key[key] += returned_line.product_uom_id._compute_quantity(
                        returned_line.quantity, product.uom_id, raise_if_failure=False
                    )
                issued_by_key = {}
                for move_line in move.move_line_ids:
                    key = (move_line.lot_id.id, move_line.location_id.id)
                    issued = move_line.product_uom_id._compute_quantity(
                        move_line.quantity,
                        product.uom_id,
                        raise_if_failure=False,
                    )
                    if key not in issued_by_key:
                        issued_by_key[key] = [
                            move_line.location_id,
                            move_line.lot_id,
                            0.0,
                        ]
                    issued_by_key[key][2] += issued
                for key, (source, lot, issued) in issued_by_key.items():
                    available = issued - returned_by_key[key]
                    if float_compare(available, 0, precision_rounding=product.uom_id.rounding) <= 0:
                        continue
                    take = min(available, remaining)
                    allocations.append((move, source, lot, take))
                    contributing_issues |= issue
                    remaining -= take
                    if float_is_zero(remaining, precision_rounding=product.uom_id.rounding):
                        break
                if float_is_zero(remaining, precision_rounding=product.uom_id.rounding):
                    break
            if float_is_zero(remaining, precision_rounding=product.uom_id.rounding):
                break

        if not float_is_zero(remaining, precision_rounding=product.uom_id.rounding):
            raise ValidationError(_("The correction exceeds the linked native clinical issues."))
        return self._srx_create_return_picking(
            contributing_issues, allocations, event_id, values, line
        )

    @api.model
    def _srx_create_return_picking(
        self, issues, allocations, event_id, values, line
    ):
        if not issues or not allocations:
            return self.browse()
        issue = issues[0]
        picking_type = issue.picking_type_id.return_picking_type_id or issue.picking_type_id
        picking = self.sudo().create(
            {
                "origin": _("Return of %s", issue.name),
                "partner_id": issue.partner_id.id,
                "picking_type_id": picking_type.id,
                "location_id": issue.location_dest_id.id,
                "location_dest_id": issue.location_id.id,
                "return_id": issue.id if len(issues) == 1 else False,
                **self._srx_picking_correlation_values(line, event_id, values, effect="return"),
            }
        )
        grouped = defaultdict(list)
        for origin_move, destination, lot, quantity in allocations:
            grouped[(origin_move.id, destination.id)].append((lot, quantity))
        for (origin_move_id, destination_id), lot_quantities in grouped.items():
            origin_move = self.env["stock.move"].sudo().browse(origin_move_id)
            move = self.env["stock.move"].sudo().create(
                {
                    "name": origin_move.product_id.display_name,
                    "product_id": origin_move.product_id.id,
                    "product_uom_qty": sum(quantity for _lot, quantity in lot_quantities),
                    "product_uom": origin_move.product_id.uom_id.id,
                    "picking_id": picking.id,
                    "location_id": issue.location_dest_id.id,
                    "location_dest_id": destination_id,
                    "picking_type_id": picking_type.id,
                    "warehouse_id": issue.picking_type_id.warehouse_id.id,
                    "origin_returned_move_id": origin_move.id,
                    "sale_line_id": line.id,
                    "to_refund": True,
                    "procure_method": "make_to_stock",
                }
            )
            move._action_confirm(merge=False)
            move._do_unreserve()
            move.move_line_ids.unlink()
            for lot, quantity in lot_quantities:
                self.env["stock.move.line"].sudo().create(
                    {
                        "move_id": move.id,
                        "picking_id": picking.id,
                        "product_id": origin_move.product_id.id,
                        "product_uom_id": origin_move.product_id.uom_id.id,
                        "quantity": quantity,
                        "lot_id": lot.id,
                        "location_id": issue.location_dest_id.id,
                        "location_dest_id": destination_id,
                        "picked": True,
                    }
                )
        picking.with_context(skip_backorder=True).button_validate()
        if picking.state != "done":
            raise UserError(_("The linked native clinical return did not validate to Done."))
        return picking

    @api.model
    def _srx_picking_correlation_values(self, line, event_id, values, effect="issue"):
        return {
            "srx_parent_sale_order_line_id": line.id,
            "srx_clinical_effect": effect,
            "srx_clinical_resource_type": values["resource_type"],
            "srx_clinical_resource_uuid": values["resource_uuid"],
            "srx_source_event_id": event_id,
            "srx_source_version": str(values["source_version"]),
            "srx_payload_digest": values["digest"],
            "srx_request_resource_type": values["request_resource_type"],
            "srx_request_resource_uuid": values["request_resource_uuid"],
            "srx_openmrs_patient_uuid": values["patient_uuid"],
            "srx_openmrs_visit_uuid": values["visit_uuid"],
            "srx_openmrs_location_uuid": values["location_uuid"],
        }

    @api.model
    def _srx_schedule_credit_note_review(self, line, event_id):
        invoices = line._srx_posted_customer_invoices()
        if not invoices:
            return
        finance_users = self.env.ref(FINANCE_GROUP).sudo().users.filtered(
            lambda user: user.active and not user.share
        )
        for invoice in invoices:
            assignee = finance_users.filtered(
                lambda user: invoice.company_id in user.company_ids
            ).sorted("id")[:1]
            if not assignee:
                raise ValidationError(
                    _("A post-invoice clinical return requires an active Finance Officer assignee.")
                )
            invoice.sudo().activity_schedule(
                "mail.mail_activity_data_todo",
                summary=_("Review credit note after clinical stock return"),
                note=_("Clinical stock return %(event)s changed physical fulfillment only.", event=event_id),
                user_id=assignee.id,
            )


class StockMove(models.Model):
    _inherit = "stock.move"

    @api.model_create_multi
    def create(self, values_list):
        if _is_clinical_stock_report_only_user(self.env) and any(
            _values_target_clinical_picking(self.env, values)
            for values in values_list
        ):
            _raise_read_only_clinical_stock_report()
        return super().create(values_list)

    def write(self, values):
        if _is_clinical_stock_report_only_user(self.env) and (
            any(
                move.sudo().picking_id.srx_clinical_effect in CLINICAL_EFFECTS
                for move in self
            )
            or _values_target_clinical_picking(self.env, values)
        ):
            _raise_read_only_clinical_stock_report()
        return super().write(values)

    def unlink(self):
        if _is_clinical_stock_report_only_user(self.env) and any(
            move.sudo().picking_id.srx_clinical_effect in CLINICAL_EFFECTS
            for move in self
        ):
            _raise_read_only_clinical_stock_report()
        return super().unlink()


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    @api.model_create_multi
    def create(self, values_list):
        if _is_clinical_stock_report_only_user(self.env) and any(
            _values_target_clinical_picking(self.env, values)
            for values in values_list
        ):
            _raise_read_only_clinical_stock_report()
        return super().create(values_list)

    def write(self, values):
        if _is_clinical_stock_report_only_user(self.env) and (
            any(
                line.sudo().picking_id.srx_clinical_effect in CLINICAL_EFFECTS
                for line in self
            )
            or _values_target_clinical_picking(self.env, values)
        ):
            _raise_read_only_clinical_stock_report()
        return super().write(values)

    def unlink(self):
        if _is_clinical_stock_report_only_user(self.env) and any(
            line.sudo().picking_id.srx_clinical_effect in CLINICAL_EFFECTS
            for line in self
        ):
            _raise_read_only_clinical_stock_report()
        return super().unlink()


class SrxClinicalFulfillmentEvent(models.Model):
    _name = "srx.clinical.fulfillment.event"
    _description = "Clinical Fulfillment Idempotency and Correlation"
    _order = "resource_type, resource_uuid, id desc"

    event_id = fields.Char(required=True, readonly=True, index="btree_not_null")
    resource_type = fields.Selection(
        [(name, name) for name in FULFILLMENT_TYPES], required=True, readonly=True, index=True
    )
    resource_uuid = fields.Char(required=True, readonly=True, index="btree_not_null")
    source_version = fields.Char(required=True, readonly=True, index=True)
    digest = fields.Char(required=True, readonly=True)
    poisoned = fields.Boolean(readonly=True)
    conflict_digest = fields.Char(readonly=True)
    poison_reason = fields.Char(readonly=True)
    blocked_reason = fields.Char(
        readonly=True,
        help="Why this version is not yet applied; the integration retries it (D229).",
    )
    request_resource_type = fields.Selection(
        [("MedicationRequest", "Medication Request"), ("SupplyRequest", "Supply Request")],
        required=True,
        readonly=True,
    )
    request_resource_uuid = fields.Char(required=True, readonly=True, index="btree_not_null")
    patient_uuid = fields.Char(required=True, readonly=True, index="btree_not_null")
    visit_uuid = fields.Char(required=True, readonly=True, index="btree_not_null")
    location_uuid = fields.Char(required=True, readonly=True, index="btree_not_null")
    source_quantity = fields.Float(required=True, readonly=True)
    uom_external_id = fields.Char(required=True, readonly=True)
    patient_id = fields.Many2one("res.partner", readonly=True, ondelete="restrict")
    location_id = fields.Many2one("stock.location", readonly=True, ondelete="restrict")
    uom_id = fields.Many2one("uom.uom", readonly=True, ondelete="restrict")
    sale_order_line_id = fields.Many2one(
        "sale.order.line", required=True, readonly=True, ondelete="restrict", index=True
    )
    desired_quantity = fields.Float(readonly=True, digits="Product Unit of Measure")
    effect_quantity = fields.Float(readonly=True, digits="Product Unit of Measure")
    aggregate_quantity = fields.Float(readonly=True, digits="Product Unit of Measure")
    picking_ids = fields.Many2many(
        "stock.picking",
        "srx_clinical_event_picking_rel",
        "event_id",
        "picking_id",
        readonly=True,
    )
    state = fields.Selection(
        [
            ("applied", "Applied"),
            ("blocked", "Blocked"),
            ("ignored_older", "Ignored Older Version"),
            ("poisoned", "Poisoned"),
        ],
        required=True,
        readonly=True,
    )

    _sql_constraints = [
        (
            "srx_clinical_event_id_unique",
            "unique(event_id)",
            "A clinical fulfillment event ID may be recorded only once.",
        ),
        (
            "srx_clinical_resource_version_unique",
            "unique(resource_type, resource_uuid, source_version)",
            "A clinical fulfillment resource version may be recorded only once.",
        ),
    ]
