import hashlib
import re
import uuid
from datetime import datetime, timezone

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


INTEGRATION_GROUP = "srx_hospital_finance.group_srx_clinical_fulfillment_integration"
FINANCE_GROUP = "srx_hospital_finance.group_srx_finance_officer"
CUTOVER_PARAMETER = "srx.bed.occupancy.cutover_at"
RESOURCE_TYPE = "BedPatientAssignment"
DIGEST_PATTERN = re.compile(r"^[0-9a-f]{64}$")
UPSERT_FIELDS = (
    "operation",
    "resource_type",
    "resource_uuid",
    "revision",
    "patient_uuid",
    "encounter_uuid",
    "visit_uuid",
    "bed_uuid",
    "bed_type_uuid",
    "ward_location_uuid",
    "room_location_uuid",
    "start_datetime",
    "end_datetime",
    "voided",
    "company_location_uuid",
    "company_id",
    "digest",
)
DELETE_FIELDS = ("operation", "resource_type", "resource_uuid", "digest")
IMMUTABLE_SOURCE_FIELDS = (
    "patient_uuid",
    "encounter_uuid",
    "visit_uuid",
    "bed_uuid",
    "bed_type_uuid",
    "ward_location_uuid",
    "room_location_uuid",
    "company_location_uuid",
    "company_id",
)
LINE_PROTECTED_FIELDS = {
    "order_id",
    "product_id",
    "product_uom_qty",
    "product_uom",
    "price_unit",
    "srx_source_resource_type",
    "srx_source_resource_uuid",
    "srx_source_resource_version",
    "srx_source_event_id",
    "srx_charge_state",
}
_LINE_WRITE_SENTINEL = object()


def _fail(message):
    raise ValidationError(message)


def _canonical_uuid(value, label):
    try:
        canonical = str(uuid.UUID(str(value)))
    except (AttributeError, TypeError, ValueError) as error:
        raise ValidationError(_("%(label)s must be a canonical UUID.", label=label)) from error
    if value != canonical:
        _fail(_("%(label)s must be a canonical UUID.", label=label))
    return value


def _typed_scalar(value):
    if value is False:
        return "false"
    if value is True:
        return "true"
    return str(value)


class SaleOrder(models.Model):
    _inherit = "sale.order"

    srx_billing_responsibility = fields.Selection(
        [("self_pay", "Self Pay"), ("coverage", "Coverage")],
        copy=False,
        tracking=True,
    )
    srx_coverage_id = fields.Many2one(
        "srx.patient.coverage",
        copy=False,
        ondelete="restrict",
    )

    @api.constrains("srx_billing_responsibility", "srx_coverage_id", "partner_id")
    def _check_srx_occupancy_billing_binding(self):
        for order in self:
            if order.srx_billing_responsibility == "coverage":
                if not order.srx_coverage_id:
                    _fail(_("Coverage responsibility requires one patient coverage."))
                if order.srx_coverage_id.patient_id != order.partner_id:
                    _fail(_("The selected coverage belongs to another patient."))
            elif order.srx_coverage_id:
                _fail(_("Patient coverage is allowed only for coverage responsibility."))

    def write(self, values):
        binding_fields = {
            "partner_id",
            "srx_openmrs_patient_uuid",
            "srx_openmrs_visit_uuid",
            "srx_openmrs_encounter_uuid",
            "srx_billing_responsibility",
            "srx_coverage_id",
        }
        if binding_fields.intersection(values):
            Occupancy = self.env["srx.bed.occupancy"].sudo()
            for order in self:
                frozen = Occupancy.search(
                    [
                        ("sale_order_id", "=", order.id),
                        ("billing_responsibility", "!=", False),
                    ],
                    order="id",
                    limit=1,
                )
                if not frozen:
                    continue
                immutable_targets = {
                    "partner_id": frozen.patient_id.id,
                    "srx_openmrs_patient_uuid": frozen.patient_uuid,
                    "srx_openmrs_visit_uuid": frozen.visit_uuid,
                    "srx_openmrs_encounter_uuid": frozen.encounter_uuid,
                }
                if any(
                    field_name in values
                    and values[field_name] != expected
                    for field_name, expected in immutable_targets.items()
                ):
                    _fail(_("A visit with frozen occupancy cannot change patient identity."))
                target_responsibility = values.get(
                    "srx_billing_responsibility", order.srx_billing_responsibility
                )
                target_coverage = values.get("srx_coverage_id", order.srx_coverage_id.id)
                if target_coverage is False:
                    target_coverage = 0
                if (
                    target_responsibility != frozen.billing_responsibility
                    or target_coverage != frozen.coverage_id.id
                ):
                    _fail(_("A visit billing selection frozen by occupancy cannot be changed."))
        return super().write(values)

    def _prepare_invoice(self):
        values = super()._prepare_invoice()
        if self.srx_billing_responsibility == "self_pay":
            values.update({"srx_payer_responsibility": "self", "srx_payer_id": False})
        elif self.srx_billing_responsibility == "coverage" and self.srx_coverage_id:
            plan = self.srx_coverage_id.plan_id
            values.update(
                {
                    "srx_payer_responsibility": plan.payer_type,
                    "srx_payer_id": plan.payer_id.id,
                }
            )
        return values


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    srx_source_resource_type = fields.Selection(
        selection_add=[(RESOURCE_TYPE, "Bed Occupancy")],
        ondelete={RESOURCE_TYPE: "set null"},
    )

    @api.model_create_multi
    def create(self, values_list):
        if (
            self.env.context.get("srx_bed_occupancy_line_write")
            is not _LINE_WRITE_SENTINEL
            and any(
                values.get("srx_source_resource_type") == RESOURCE_TYPE
                for values in values_list
            )
        ):
            raise AccessError(_("Bed occupancy sale lines are managed by their occupancy record."))
        return super().create(values_list)

    def write(self, values):
        if (
            LINE_PROTECTED_FIELDS.intersection(values)
            and self.env.context.get("srx_bed_occupancy_line_write")
            is not _LINE_WRITE_SENTINEL
            and any(line.srx_source_resource_type == RESOURCE_TYPE for line in self)
        ):
            raise AccessError(_("Bed occupancy sale lines are managed by their occupancy record."))
        return super().write(values)

    def unlink(self):
        if (
            self.env.context.get("srx_bed_occupancy_line_write")
            is not _LINE_WRITE_SENTINEL
            and any(line.srx_source_resource_type == RESOURCE_TYPE for line in self)
        ):
            raise AccessError(_("Bed occupancy sale lines are managed by their occupancy record."))
        return super().unlink()


class SrxBedOccupancy(models.Model):
    _name = "srx.bed.occupancy"
    _description = "Hospital Bed Occupancy Commercial State"
    _rec_name = "resource_uuid"
    _order = "start_datetime desc, id desc"

    resource_uuid = fields.Char(required=True, index="btree_not_null", readonly=True)
    revision = fields.Integer(readonly=True)
    digest = fields.Char(readonly=True)
    conflict_digest = fields.Char(readonly=True)
    patient_uuid = fields.Char(index="btree_not_null", readonly=True)
    encounter_uuid = fields.Char(index="btree_not_null", readonly=True)
    visit_uuid = fields.Char(index="btree_not_null", readonly=True)
    bed_uuid = fields.Char(readonly=True)
    bed_type_uuid = fields.Char(readonly=True)
    ward_location_uuid = fields.Char(readonly=True)
    room_location_uuid = fields.Char(readonly=True)
    start_datetime = fields.Datetime(readonly=True)
    end_datetime = fields.Datetime(readonly=True)
    voided = fields.Boolean(readonly=True)
    company_location_uuid = fields.Char(readonly=True)
    company_id = fields.Many2one("res.company", readonly=True, ondelete="restrict")
    effective_start_datetime = fields.Datetime(readonly=True)
    quantity = fields.Float(readonly=True, digits="Product Unit of Measure")
    product_id = fields.Many2one("product.product", readonly=True, ondelete="restrict")
    pricelist_id = fields.Many2one("product.pricelist", readonly=True, ondelete="restrict")
    pricelist_item_id = fields.Many2one(
        "product.pricelist.item", readonly=True, ondelete="restrict"
    )
    currency_id = fields.Many2one("res.currency", readonly=True, ondelete="restrict")
    daily_rate = fields.Float(readonly=True, digits="Product Price")
    billing_responsibility = fields.Selection(
        [("self_pay", "Self Pay"), ("coverage", "Coverage")], readonly=True
    )
    coverage_id = fields.Many2one(
        "srx.patient.coverage", readonly=True, ondelete="restrict"
    )
    payer_plan_id = fields.Many2one("srx.payer.plan", readonly=True, ondelete="restrict")
    payer_id = fields.Many2one("res.partner", readonly=True, ondelete="restrict")
    coverage_percent = fields.Float(readonly=True)
    patient_percent = fields.Float(readonly=True)
    patient_id = fields.Many2one("res.partner", readonly=True, ondelete="restrict")
    sale_order_id = fields.Many2one("sale.order", readonly=True, ondelete="restrict")
    sale_line_id = fields.Many2one("sale.order.line", readonly=True, ondelete="set null")
    reconciliation_move_id = fields.Many2one(
        "account.move", readonly=True, ondelete="restrict"
    )
    adjustment_id = fields.Many2one("account.move", readonly=True, ondelete="restrict")
    state = fields.Selection(
        [
            ("open", "Open"),
            ("applied", "Applied"),
            ("mapping_pending", "Mapping Pending"),
            ("coverage_pending", "Coverage Pending"),
            ("unpriced", "Unpriced"),
            ("poisoned", "Poisoned"),
            ("reconciliation_required", "Reconciliation Required"),
            ("cancelled", "Cancelled"),
            ("reversed", "Reversed"),
        ],
        required=True,
        default="mapping_pending",
        readonly=True,
        index=True,
    )
    status_detail = fields.Char(readonly=True)

    _sql_constraints = [
        (
            "srx_bed_occupancy_resource_unique",
            "unique(resource_uuid)",
            "A bed assignment has only one Odoo occupancy state.",
        )
    ]

    @api.model
    def srx_apply_bed_occupancy(self, payload):
        if not self.env.su and not self.env.user.has_group(INTEGRATION_GROUP):
            raise AccessError(_("Bed occupancy is restricted to the integration service identity."))
        values = self._validate_payload(payload)
        self.env.cr.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))", [values["resource_uuid"]]
        )
        model = self.sudo()
        if values["operation"] == "delete":
            return model._apply_delete(values)
        return model._apply_upsert(values)

    @api.model
    def _validate_payload(self, payload):
        if not isinstance(payload, dict):
            _fail(_("Bed occupancy payload must be an exact object."))
        operation = payload.get("operation")
        expected = DELETE_FIELDS if operation == "delete" else UPSERT_FIELDS
        if tuple(payload) != expected or set(payload) != set(expected):
            _fail(_("Bed occupancy payload fields or order are not canonical."))
        if operation not in ("upsert", "delete") or payload["resource_type"] != RESOURCE_TYPE:
            _fail(_("Bed occupancy operation or resource type is not canonical."))
        _canonical_uuid(payload["resource_uuid"], "Bed assignment")
        if not isinstance(payload["digest"], str) or not DIGEST_PATTERN.fullmatch(
            payload["digest"]
        ):
            _fail(_("Bed occupancy digest is invalid."))
        expected_digest = self._payload_digest(payload, expected[:-1])
        if payload["digest"] != expected_digest:
            _fail(_("Bed occupancy digest does not match its payload."))
        if operation == "delete":
            return dict(payload)

        if (
            not isinstance(payload["revision"], int)
            or isinstance(payload["revision"], bool)
            or payload["revision"] < 0
        ):
            _fail(_("Bed occupancy revision must be a non-negative integer."))
        for field_name, label in (
            ("patient_uuid", "Patient"),
            ("encounter_uuid", "Encounter"),
            ("visit_uuid", "Visit"),
            ("bed_uuid", "Bed"),
            ("bed_type_uuid", "Bed type"),
            ("ward_location_uuid", "Ward location"),
            ("company_location_uuid", "Company location"),
        ):
            _canonical_uuid(payload[field_name], label)
        if payload["room_location_uuid"] is not False:
            _canonical_uuid(payload["room_location_uuid"], "Room location")
        if not isinstance(payload["voided"], bool):
            _fail(_("Bed occupancy void state must be boolean."))
        if (
            not isinstance(payload["company_id"], int)
            or isinstance(payload["company_id"], bool)
            or payload["company_id"] <= 0
        ):
            _fail(_("Bed occupancy company must be a positive integer."))
        company = self.env["res.company"].browse(payload["company_id"]).exists()
        if len(company) != 1:
            _fail(_("Bed occupancy company does not exist."))
        start = self._parse_instant(payload["start_datetime"], "start_datetime")
        end = (
            self._parse_instant(payload["end_datetime"], "end_datetime")
            if payload["end_datetime"] is not False
            else False
        )
        if end and end < start:
            _fail(_("Bed occupancy cannot end before it starts."))
        values = dict(payload)
        values.update(
            {
                "company_id": company.id,
                "start_datetime": start,
                "end_datetime": end,
            }
        )
        return values

    @api.model
    def _payload_digest(self, payload, field_names):
        canonical = "".join(
            "%s=%s\n" % (name, _typed_scalar(payload[name])) for name in field_names
        )
        return hashlib.sha256(canonical.encode()).hexdigest()

    @api.model
    def _parse_instant(self, value, field_name):
        if not isinstance(value, str) or not value.endswith("Z"):
            _fail(_("%(field)s must be a UTC instant.", field=field_name))
        try:
            parsed = datetime.fromisoformat(value[:-1] + "+00:00")
        except ValueError as error:
            raise ValidationError(
                _("%(field)s must be a UTC instant.", field=field_name)
            ) from error
        if parsed.utcoffset() != timezone.utc.utcoffset(parsed):
            _fail(_("%(field)s must be a UTC instant.", field=field_name))
        return parsed.astimezone(timezone.utc).replace(tzinfo=None)

    @api.model
    def _cutover_at(self):
        value = self.env["ir.config_parameter"].sudo().get_param(CUTOVER_PARAMETER)
        if not value:
            _fail(_("Bed occupancy cutover is not initialized."))
        cutover = fields.Datetime.to_datetime(value)
        if not cutover:
            _fail(_("Bed occupancy cutover is invalid."))
        return cutover

    @api.model
    def _apply_delete(self, values):
        occupancy = self.search([("resource_uuid", "=", values["resource_uuid"])], limit=1)
        if occupancy and occupancy.state != "poisoned":
            occupancy.write(
                {
                    "state": "poisoned",
                    "conflict_digest": values["digest"],
                    "status_detail": "physical_delete_tombstone",
                }
            )
        elif not occupancy:
            occupancy = self.create(
                {
                    "resource_uuid": values["resource_uuid"],
                    "conflict_digest": values["digest"],
                    "state": "poisoned",
                    "status_detail": "physical_delete_tombstone",
                }
            )
        return occupancy._response("poisoned", False, values["digest"])

    @api.model
    def _apply_upsert(self, values):
        occupancy = self.search([("resource_uuid", "=", values["resource_uuid"])], limit=1)
        if occupancy and not occupancy.digest:
            return occupancy._response(
                "poisoned", values["revision"], values["digest"]
            )
        if occupancy and occupancy.digest:
            if occupancy.state == "poisoned":
                return occupancy._response(
                    "poisoned", values["revision"], values["digest"]
                )
            if values["revision"] < occupancy.revision:
                return occupancy._response(
                    "noop_older", values["revision"], values["digest"]
                )
            if values["revision"] == occupancy.revision:
                if values["digest"] != occupancy.digest:
                    occupancy.write(
                        {
                            "state": "poisoned",
                            "conflict_digest": values["digest"],
                            "status_detail": "same_revision_digest_conflict",
                        }
                    )
                    return occupancy._response(
                        "poisoned", values["revision"], values["digest"]
                    )
                return occupancy._replay(values)
            if occupancy._immutable_changed(values):
                occupancy.write(
                    {
                        "state": "poisoned",
                        "conflict_digest": values["digest"],
                        "status_detail": "immutable_correlation_changed",
                    }
                )
                return occupancy._response(
                    "poisoned", values["revision"], values["digest"]
                )

        source_values = self._source_values(values)
        if occupancy:
            accounting = occupancy._accounting_moves()
            if accounting:
                source_values.update(
                    {
                        "state": "reconciliation_required",
                        "status_detail": "posted_effect_changed",
                        "reconciliation_move_id": max(accounting.ids),
                        "adjustment_id": False,
                    }
                )
                occupancy.write(source_values)
                return occupancy._response(
                    "reconciliation_required", values["revision"], values["digest"]
                )
            occupancy.write(source_values)
        else:
            occupancy = self.create(source_values)
        return occupancy._converge(values["revision"], values["digest"])

    def _replay(self, values):
        self.ensure_one()
        if self.state == "poisoned":
            return self._response("poisoned", values["revision"], values["digest"])
        if self.state in ("mapping_pending", "coverage_pending", "unpriced", "open"):
            return self._converge(values["revision"], values["digest"])
        if self.state == "reconciliation_required":
            self._reconcile_accounting(False)
            if self.state == "reversed":
                return self._response("reversed", values["revision"], values["digest"])
            if self.state == "applied":
                return self._response("noop", values["revision"], values["digest"])
            return self._response(
                "reconciliation_required", values["revision"], values["digest"]
            )
        if self.state == "reversed":
            return self._response("reversed", values["revision"], values["digest"])
        if self.state == "cancelled":
            return self._response("cancelled", values["revision"], values["digest"])
        return self._response("noop", values["revision"], values["digest"])

    @api.model
    def _source_values(self, values):
        effective_start = max(values["start_datetime"], self._cutover_at())
        quantity = 0.0
        if not values["voided"] and values["end_datetime"]:
            quantity = max(
                (values["end_datetime"] - effective_start).total_seconds(), 0.0
            ) / 86400.0
        return {
            "resource_uuid": values["resource_uuid"],
            "revision": values["revision"],
            "digest": values["digest"],
            "conflict_digest": False,
            "patient_uuid": values["patient_uuid"],
            "encounter_uuid": values["encounter_uuid"],
            "visit_uuid": values["visit_uuid"],
            "bed_uuid": values["bed_uuid"],
            "bed_type_uuid": values["bed_type_uuid"],
            "ward_location_uuid": values["ward_location_uuid"],
            "room_location_uuid": values["room_location_uuid"],
            "start_datetime": values["start_datetime"],
            "end_datetime": values["end_datetime"],
            "voided": values["voided"],
            "company_location_uuid": values["company_location_uuid"],
            "company_id": values["company_id"],
            "effective_start_datetime": effective_start,
            "quantity": quantity,
            "state": "mapping_pending",
            "status_detail": False,
            "reconciliation_move_id": False,
            "adjustment_id": False,
        }

    def _immutable_changed(self, values):
        self.ensure_one()
        return any(
            (self[field_name].id if field_name == "company_id" else self[field_name])
            != values[field_name]
            for field_name in IMMUTABLE_SOURCE_FIELDS
        )

    def _converge(self, received_revision, received_digest):
        self.ensure_one()
        if self.state == "poisoned":
            return self._response("poisoned", received_revision, received_digest)
        patient = self._resolve_patient()
        if not patient:
            return self._response("mapping_pending", received_revision, received_digest)
        if not self._resolve_pricing(patient):
            return self._response(self.state, received_revision, received_digest)
        order = self._resolve_order(patient)
        if not self._resolve_coverage(order):
            return self._response("coverage_pending", received_revision, received_digest)
        if not self.end_datetime and not self.voided:
            self.write({"state": "open", "status_detail": False})
            return self._response("open", received_revision, received_digest)
        if self.voided:
            return self._cancel_or_reconcile(received_revision, received_digest)
        if self.quantity <= 0:
            self.write({"state": "cancelled", "status_detail": "no_post_cutover_duration"})
            return self._response("cancelled", received_revision, received_digest)
        return self._apply_sale_line(received_revision, received_digest)

    def _resolve_patient(self):
        self.ensure_one()
        if self.patient_id:
            return self.patient_id
        patients = self.env["res.partner"].with_context(active_test=False).search(
            [("srx_openmrs_patient_uuid", "=", self.patient_uuid)]
        )
        if not patients:
            self.write({"state": "mapping_pending", "status_detail": "patient_mapping_absent"})
            return patients
        if len(patients) != 1 or not patients.active or patients.srx_is_payer:
            _fail(_("OpenMRS patient mapping is inconsistent."))
        self.write({"patient_id": patients.id})
        return patients

    def _resolve_pricing(self, patient):
        self.ensure_one()
        if self.product_id:
            return True
        references = self.env["ir.model.data"].search(
            [
                ("module", "=", "init"),
                ("name", "=", self.bed_type_uuid),
                ("model", "=", "product.product"),
            ]
        )
        if not references:
            self.write({"state": "mapping_pending", "status_detail": "bed_type_mapping_absent"})
            return False
        product = self.env["product.product"].with_context(active_test=False).browse(
            references.res_id
        ).exists()
        day_uom = self.env.ref("uom.product_uom_day")
        if (
            len(references) != 1
            or len(product) != 1
            or not product.active
            or not product.sale_ok
            or product.type != "service"
            or product.uom_id != day_uom
            or product.invoice_policy != "order"
        ):
            _fail(_("Bed type product mapping must be one active Day service product."))
        product = product.with_company(self.company_id)
        pricelist = patient.with_company(self.company_id).property_product_pricelist
        if (
            not pricelist
            or not pricelist.active
            or (pricelist.company_id and pricelist.company_id != self.company_id)
            or not pricelist.currency_id
        ):
            _fail(_("Bed occupancy pricelist context is inconsistent."))
        amount, rule_id = pricelist._get_product_price_rule(
            product,
            1.0,
            uom=day_uom,
            date=self.start_datetime,
        )
        amount = pricelist.currency_id.round(amount)
        if amount <= 0:
            self.write({"state": "unpriced", "status_detail": "daily_rate_not_positive"})
            return False
        self.write(
            {
                "product_id": product.id,
                "pricelist_id": pricelist.id,
                "pricelist_item_id": rule_id or False,
                "currency_id": pricelist.currency_id.id,
                "daily_rate": amount,
            }
        )
        return True

    def _resolve_order(self, patient):
        self.ensure_one()
        if self.sale_order_id:
            return self.sale_order_id
        orders = self.env["sale.order"].search(
            [("srx_openmrs_visit_uuid", "=", self.visit_uuid)]
        )
        if len(orders) > 1:
            _fail(_("OpenMRS visit sale-order mapping is inconsistent."))
        if orders:
            order = orders
            if order.company_id != self.company_id or order.partner_id != patient:
                _fail(_("OpenMRS visit sale-order mapping is inconsistent."))
            if order.state == "cancel":
                _fail(_("The OpenMRS visit sale order is cancelled."))
            identity_values = {}
            if not order.srx_openmrs_patient_uuid:
                identity_values["srx_openmrs_patient_uuid"] = self.patient_uuid
            elif order.srx_openmrs_patient_uuid != self.patient_uuid:
                _fail(_("OpenMRS visit sale-order patient is inconsistent."))
            if not order.srx_openmrs_encounter_uuid:
                identity_values["srx_openmrs_encounter_uuid"] = self.encounter_uuid
            if identity_values:
                order.write(identity_values)
        else:
            order = self.env["sale.order"].create(
                {
                    "partner_id": patient.id,
                    "company_id": self.company_id.id,
                    "srx_openmrs_patient_uuid": self.patient_uuid,
                    "srx_openmrs_visit_uuid": self.visit_uuid,
                    "srx_openmrs_encounter_uuid": self.encounter_uuid,
                    "srx_charge_state": "open",
                }
            )
        self.write({"sale_order_id": order.id})
        return order

    def _resolve_coverage(self, order):
        self.ensure_one()
        if self.billing_responsibility:
            return True
        responsibility = order.srx_billing_responsibility
        coverage = order.srx_coverage_id
        if not responsibility:
            self.write({"state": "coverage_pending", "status_detail": "visit_selection_absent"})
            return False
        if responsibility == "self_pay":
            if coverage:
                _fail(_("Self-pay visit cannot select patient coverage."))
            self.write(
                {
                    "billing_responsibility": "self_pay",
                    "coverage_percent": 0.0,
                    "patient_percent": 100.0,
                }
            )
            return True
        if responsibility != "coverage" or not coverage:
            self.write({"state": "coverage_pending", "status_detail": "coverage_selection_absent"})
            return False
        plan = coverage.plan_id
        service_date = self.effective_start_datetime.date()
        plan._validate_financial_configuration()
        if (
            coverage.patient_id != self.patient_id
            or not coverage.active
            or not plan.active
            or service_date < coverage.valid_from
            or (coverage.valid_to and service_date > coverage.valid_to)
            or plan.currency_id != self.currency_id
        ):
            self.write({"state": "coverage_pending", "status_detail": "coverage_not_valid"})
            return False
        self.write(
            {
                "billing_responsibility": "coverage",
                "coverage_id": coverage.id,
                "payer_plan_id": plan.id,
                "payer_id": plan.payer_id.id,
                "coverage_percent": plan.coverage_percent,
                "patient_percent": plan.patient_percent,
            }
        )
        return True

    def _apply_sale_line(self, received_revision, received_digest):
        self.ensure_one()
        line = self.sale_line_id
        if line and self._accounting_moves():
            self._enter_reconciliation()
            return self._response(
                "reconciliation_required", received_revision, received_digest
            )
        values = {
            "order_id": self.sale_order_id.id,
            "product_id": self.product_id.id,
            "name": self.product_id.get_product_multiline_description_sale(),
            "product_uom_qty": self.quantity,
            "product_uom": self.env.ref("uom.product_uom_day").id,
            "price_unit": self.daily_rate,
            "srx_source_resource_type": RESOURCE_TYPE,
            "srx_source_resource_uuid": self.resource_uuid,
            "srx_source_resource_version": str(self.revision),
            "srx_source_event_id": "%s:%s:%s"
            % (RESOURCE_TYPE, self.resource_uuid, self.revision),
            "srx_charge_state": "provisional",
        }
        Line = self.env["sale.order.line"].with_context(
            srx_bed_occupancy_line_write=_LINE_WRITE_SENTINEL
        )
        if line:
            self._write_sale_line(
                line,
                {
                    "product_uom_qty": self.quantity,
                    "price_unit": self.daily_rate,
                    "srx_source_resource_version": str(self.revision),
                    "srx_source_event_id": "%s:%s:%s"
                    % (RESOURCE_TYPE, self.resource_uuid, self.revision),
                    "srx_charge_state": "provisional",
                },
            )
        else:
            line = Line.create(values)
        self.write(
            {
                "sale_line_id": line.id,
                "state": "applied",
                "status_detail": False,
                "adjustment_id": False,
            }
        )
        return self._response("applied", received_revision, received_digest)

    def _cancel_or_reconcile(self, received_revision, received_digest):
        self.ensure_one()
        if self.sale_line_id and self._accounting_moves():
            self._enter_reconciliation()
            return self._response(
                "reconciliation_required", received_revision, received_digest
            )
        retained_line_id = False
        if self.sale_line_id:
            if self.sale_order_id.state == "sale":
                self._write_sale_line(
                    self.sale_line_id,
                    {
                        "product_uom_qty": 0.0,
                        "srx_source_resource_version": str(self.revision),
                        "srx_source_event_id": "%s:%s:%s"
                        % (RESOURCE_TYPE, self.resource_uuid, self.revision),
                        "srx_charge_state": "cancelled",
                    },
                )
                retained_line_id = self.sale_line_id.id
            else:
                self.sale_line_id.with_context(
                    srx_bed_occupancy_line_write=_LINE_WRITE_SENTINEL
                ).unlink()
        self.write(
            {
                "sale_line_id": retained_line_id,
                "state": "cancelled",
                "status_detail": False,
                "adjustment_id": False,
            }
        )
        return self._response("cancelled", received_revision, received_digest)

    def _enter_reconciliation(self):
        self.ensure_one()
        moves = self._accounting_moves()
        self.write(
            {
                "state": "reconciliation_required",
                "status_detail": "posted_effect_changed",
                "reconciliation_move_id": max(moves.ids) if moves else False,
                "adjustment_id": False,
            }
        )

    def _accounting_moves(self):
        self.ensure_one()
        if not self.sale_line_id:
            return self.env["account.move"]
        return self.sale_line_id.invoice_lines.mapped("move_id").filtered(
            lambda move: move.state != "cancel"
        )

    def _posted_quantity(self, moves):
        self.ensure_one()
        quantity = 0.0
        day_uom = self.env.ref("uom.product_uom_day")
        for invoice_line in moves.filtered(lambda move: move.state == "posted").invoice_line_ids:
            if self.sale_line_id not in invoice_line.sale_line_ids:
                continue
            line_quantity = invoice_line.product_uom_id._compute_quantity(
                invoice_line.quantity, day_uom, round=False
            )
            quantity += -line_quantity if invoice_line.move_id.move_type == "out_refund" else line_quantity
        return quantity

    def action_reconcile(self):
        self.ensure_one()
        if not self.env.su and not self.env.user.has_group(FINANCE_GROUP):
            raise AccessError(_("Only a Finance Officer may reconcile bed occupancy."))
        self.env.cr.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))", [self.resource_uuid]
        )
        occupancy = self.sudo()
        if occupancy.state != "reconciliation_required":
            _fail(_("Only unresolved bed occupancy may be reconciled."))
        occupancy._reconcile_accounting(True)
        return True

    def _reconcile_accounting(self, allow_target_write):
        self.ensure_one()
        line = self.sale_line_id
        if not line:
            _fail(_("Bed occupancy reconciliation has no sale line."))
        moves = self._accounting_moves()
        if moves.filtered(lambda move: move.state != "posted"):
            self.write({"status_detail": "post_or_cancel_native_invoice"})
            return False
        posted_quantity = self._posted_quantity(moves)
        tolerance = 1.0 / 86400000.0
        if posted_quantity > self.quantity + tolerance:
            self.write({"status_detail": "approved_credit_note_required"})
            return False
        if abs(line.product_uom_qty - self.quantity) > tolerance:
            if not allow_target_write:
                self.write({"status_detail": "finance_reconciliation_required"})
                return False
            self._write_sale_line(
                line,
                {
                    "product_uom_qty": self.quantity,
                    "price_unit": self.daily_rate,
                    "srx_source_resource_version": str(self.revision),
                    "srx_source_event_id": "%s:%s:%s"
                    % (RESOURCE_TYPE, self.resource_uuid, self.revision),
                },
            )
        if posted_quantity < self.quantity - tolerance:
            self.write({"status_detail": "supplemental_invoice_required"})
            return False
        watermark_id = self.reconciliation_move_id.id
        new_moves = moves.filtered(lambda move: move.id > watermark_id)
        self._validate_adjustment_moves(new_moves)
        adjustment = new_moves.sorted("id")[-1:] if new_moves else self.env["account.move"]
        self._write_sale_line(
            line,
            {"srx_charge_state": "cancelled" if self.voided else "billed"}
        )
        self.write(
            {
                "state": "reversed" if self.voided else "applied",
                "status_detail": False,
                "adjustment_id": adjustment.id,
            }
        )
        return True

    def _write_sale_line(self, line, values):
        self.ensure_one()
        was_locked = line.order_id.locked
        if was_locked:
            line.order_id.action_unlock()
        try:
            line.with_context(
                srx_bed_occupancy_line_write=_LINE_WRITE_SENTINEL
            ).write(values)
        finally:
            if was_locked and not line.order_id.locked:
                line.order_id.action_lock()

    def _validate_adjustment_moves(self, moves):
        self.ensure_one()
        for move in moves:
            if (
                move.move_type not in ("out_invoice", "out_refund")
                or move.company_id != self.company_id
                or move.currency_id != self.currency_id
                or move.partner_id != self.patient_id
                or move.srx_openmrs_patient_uuid != self.patient_uuid
                or move.srx_openmrs_visit_uuid != self.visit_uuid
            ):
                _fail(_("Bed occupancy adjustment is outside its native invoice lineage."))
            related_lines = move.invoice_line_ids.filtered(
                lambda item: self.sale_line_id in item.sale_line_ids
            )
            if not related_lines or any(
                item.product_id != self.product_id
                or item.product_uom_id != self.env.ref("uom.product_uom_day")
                for item in related_lines
            ):
                _fail(_("Bed occupancy adjustment does not preserve the native sale line."))
            if move.move_type == "out_refund" and (
                not move.srx_refund_request_id or not move.reversed_entry_id
            ):
                _fail(_("Bed occupancy credits require the approved refund workflow."))

    def _response(self, disposition, received_revision, received_digest):
        self.ensure_one()
        sale_line = self.sale_line_id.id or False
        adjustment = self.adjustment_id.id or False
        if disposition in (
            "open",
            "mapping_pending",
            "coverage_pending",
            "unpriced",
            "cancelled",
        ):
            sale_line = False
            adjustment = False
        if disposition == "applied":
            adjustment = False
        return {
            "disposition": disposition,
            "resource_uuid": self.resource_uuid,
            "received_revision": received_revision,
            "received_digest": received_digest,
            "stored_revision": self.revision if self.digest else False,
            "stored_digest": self.digest or False,
            "occupancy_id": self.id,
            "sale_line_id": sale_line,
            "adjustment_id": adjustment,
        }
