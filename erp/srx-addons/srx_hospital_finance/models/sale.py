import re
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


CLINICAL_REPORT_GROUPS = (
    "srx_hospital_finance.group_srx_pharmacist",
    "srx_hospital_finance.group_srx_storekeeper",
)
CLINICAL_SALE_MUTATION_GROUPS = (
    "srx_hospital_finance.group_srx_billing_cashier",
    "srx_hospital_finance.group_srx_finance_officer",
)
CLINICAL_ORDER_IDENTITY_FIELDS = (
    "srx_openmrs_patient_uuid",
    "srx_openmrs_visit_uuid",
    "srx_openmrs_encounter_uuid",
)
CLINICAL_LINE_IDENTITY_FIELDS = (
    "srx_source_resource_type",
    "srx_source_resource_uuid",
    "srx_source_resource_version",
    "srx_source_event_id",
    "srx_openmrs_location_uuid",
    "srx_fulfillment_resource_type",
    "srx_fulfillment_resource_uuid",
)
PACKAGE_OPERATOR_GROUPS = (
    "srx_hospital_finance.group_srx_billing_cashier",
    "srx_hospital_finance.group_srx_finance_officer",
)
_PACKAGE_TOTAL_WRITE_SENTINEL = object()
DOCTOR_FEE_INTEGRATION_GROUP = (
    "srx_hospital_finance.group_srx_clinical_fulfillment_integration"
)
DOCTOR_FEE_COMPLETE_FIELDS = {
    "operation", "resource_type", "resource_uuid", "source_version",
    "patient_uuid", "visit_uuid", "encounter_uuid", "based_on_resource_type",
    "based_on_resource_uuid", "performer_provider_uuid", "completed_at",
    "company_location_uuid", "company_id", "digest",
}
DOCTOR_FEE_VOID_FIELDS = {
    "operation", "resource_type", "resource_uuid", "source_version", "digest",
}
DOCTOR_FEE_DELETE_FIELDS = {
    "operation", "resource_type", "resource_uuid", "digest",
}
DOCTOR_FEE_DIGEST = re.compile(r"^[0-9a-f]{64}$")


def _is_clinical_report_only_user(env):
    if env.su or env.user.has_group("base.group_system"):
        return False
    if any(env.user.has_group(group) for group in CLINICAL_SALE_MUTATION_GROUPS):
        return False
    return any(env.user.has_group(group) for group in CLINICAL_REPORT_GROUPS)


def _values_introduce_identity(values, fields_to_check):
    return any(values.get(field_name) for field_name in fields_to_check)


def _raise_read_only_clinical_report():
    raise AccessError(
        _(
            "Clinical sale reports are read-only for Pharmacist and Storekeeper operators."
        )
    )


RESOURCE_TYPES = [
    ("ServiceRequest", "Service Request"),
    ("MedicationRequest", "Medication Request"),
    ("SupplyRequest", "Supply Request"),
    ("MedicationDispense", "Medication Dispense"),
    ("Procedure", "Procedure"),
    ("manual", "Odoo Manual Charge"),
]


class SaleOrder(models.Model):
    _inherit = "sale.order"

    srx_openmrs_patient_uuid = fields.Char(index="btree_not_null", copy=False)
    srx_openmrs_visit_uuid = fields.Char(index="btree_not_null", copy=False)
    srx_openmrs_encounter_uuid = fields.Char(index="btree_not_null", copy=False)
    srx_charge_state = fields.Selection(
        [
            ("open", "Open"),
            ("ready", "Ready for Billing"),
            ("billed", "Billed"),
            ("cancelled", "Cancelled"),
        ],
        default="open",
        required=True,
        copy=False,
        tracking=True,
    )

    _sql_constraints = [
        (
            "srx_openmrs_visit_uuid_unique",
            "unique(srx_openmrs_visit_uuid)",
            "An OpenMRS visit may have only one hospital sale order.",
        )
    ]

    def _srx_has_clinical_identity(self):
        self.ensure_one()
        return any(
            self[field_name] for field_name in CLINICAL_ORDER_IDENTITY_FIELDS
        ) or any(
            any(line[field_name] for field_name in CLINICAL_LINE_IDENTITY_FIELDS)
            for line in self.order_line
        )

    @api.model_create_multi
    def create(self, values_list):
        if _is_clinical_report_only_user(self.env) and any(
            _values_introduce_identity(values, CLINICAL_ORDER_IDENTITY_FIELDS)
            for values in values_list
        ):
            _raise_read_only_clinical_report()
        return super().create(values_list)

    def write(self, values):
        if _is_clinical_report_only_user(self.env) and (
            any(order._srx_has_clinical_identity() for order in self)
            or _values_introduce_identity(values, CLINICAL_ORDER_IDENTITY_FIELDS)
        ):
            _raise_read_only_clinical_report()
        return super().write(values)

    def unlink(self):
        if _is_clinical_report_only_user(self.env) and any(
            order._srx_has_clinical_identity() for order in self
        ):
            _raise_read_only_clinical_report()
        return super().unlink()

    def _prepare_invoice(self):
        values = super()._prepare_invoice()
        values.update(
            {
                "srx_openmrs_patient_uuid": self.srx_openmrs_patient_uuid,
                "srx_openmrs_visit_uuid": self.srx_openmrs_visit_uuid,
            }
        )
        return values

    def _srx_validate_package_allocations(self):
        for order in self:
            package_lines = order.order_line.filtered("srx_package_product_id")
            if not package_lines:
                continue
            billed_products = order.order_line.filtered(
                lambda line: not line.display_type
            ).mapped("product_id")
            for package in package_lines.mapped("srx_package_product_id"):
                lines = package_lines.filtered(
                    lambda line, selected=package: (
                        line.srx_package_product_id == selected
                    )
                )
                if package in billed_products:
                    raise ValidationError(
                        _("A care package price anchor cannot also be billed.")
                    )
                if (
                    not package.active
                    or not package.sale_ok
                    or package.detailed_type != "service"
                    or (package.company_id and package.company_id != order.company_id)
                ):
                    raise ValidationError(
                        _("A care package must be one active saleable service product.")
                    )
                if any(
                    line.display_type
                    or line.is_downpayment
                    or not line.srx_source_resource_uuid
                    or line.product_id == package
                    or line.srx_charge_state == "cancelled"
                    for line in lines
                ):
                    raise ValidationError(
                        _("A care package may contain only active clinical charge lines.")
                    )
                totals = lines.mapped("srx_package_total")
                if not totals or any(
                    order.currency_id.compare_amounts(total, 0) <= 0
                    for total in totals
                ):
                    raise ValidationError(_("The care package total must be positive."))
                package_total = totals[0]
                if any(
                    order.currency_id.compare_amounts(total, package_total) != 0
                    for total in totals[1:]
                ):
                    raise ValidationError(
                        _("Every allocation must retain the same care package total.")
                    )
                if any(
                    order.currency_id.compare_amounts(line.price_subtotal, 0) <= 0
                    for line in lines
                ):
                    raise ValidationError(
                        _("Every care package service allocation must be positive.")
                    )
                allocated = order.currency_id.round(
                    sum(lines.mapped("price_subtotal"))
                )
                if order.currency_id.compare_amounts(allocated, package_total) != 0:
                    raise ValidationError(
                        _("Care package allocations must equal the frozen package total.")
                    )
        return True

    def action_confirm(self):
        self._srx_validate_package_allocations()
        return super().action_confirm()


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    srx_source_resource_type = fields.Selection(RESOURCE_TYPES, copy=False, index=True)
    srx_source_resource_uuid = fields.Char(copy=False, index="btree_not_null")
    srx_source_resource_version = fields.Char(copy=False)
    srx_source_event_id = fields.Char(copy=False, index="btree_not_null")
    srx_openmrs_location_uuid = fields.Char(copy=False, index="btree_not_null")
    srx_stock_location_id = fields.Many2one(
        "stock.location",
        compute="_compute_srx_stock_location",
        store=True,
        readonly=True,
        help="Read projection of the exact OpenMRS request location binding.",
    )
    srx_fulfillment_resource_type = fields.Char(copy=False, index=True)
    srx_fulfillment_resource_uuid = fields.Char(copy=False, index="btree_not_null")
    srx_charge_state = fields.Selection(
        [
            ("provisional", "Provisional"),
            ("billable", "Billable"),
            ("billed", "Billed"),
            ("cancelled", "Cancelled"),
        ],
        default="provisional",
        required=True,
        copy=False,
    )
    srx_package_product_id = fields.Many2one(
        "product.product",
        string="Care Package",
        copy=False,
        index="btree_not_null",
        ondelete="restrict",
        help="Native service product whose selected price is allocated across these clinical lines.",
    )
    srx_package_total = fields.Monetary(
        string="Package Total",
        currency_field="currency_id",
        copy=False,
        readonly=True,
        help="Frozen one-unit native package price selected for this allocation.",
    )
    srx_completion_source_version = fields.Char(copy=False, readonly=True)
    srx_completion_digest = fields.Char(copy=False, readonly=True)
    srx_completion_conflict_digest = fields.Char(copy=False, readonly=True)
    srx_performer_provider_uuid = fields.Char(copy=False, readonly=True)
    srx_completion_datetime = fields.Datetime(copy=False, readonly=True)
    srx_doctor_fee_state = fields.Selection(
        [
            ("pending", "Pending"),
            ("not_applicable", "Not Applicable"),
            ("accrued", "Accrued"),
            ("reversed", "Reversed"),
            ("poisoned", "Poisoned"),
        ],
        copy=False,
        readonly=True,
        groups="srx_hospital_finance.group_srx_billing_cashier,srx_hospital_finance.group_srx_finance_officer",
    )
    srx_doctor_fee_reason = fields.Char(
        copy=False,
        readonly=True,
        groups="srx_hospital_finance.group_srx_billing_cashier,srx_hospital_finance.group_srx_finance_officer",
    )
    srx_doctor_fee_move_ids = fields.One2many(
        "account.move",
        "srx_doctor_fee_sale_line_id",
        readonly=True,
        groups="srx_hospital_finance.group_srx_finance_officer",
    )

    _sql_constraints = [
        (
            "srx_order_resource_unique",
            "unique(order_id, srx_source_resource_type, srx_source_resource_uuid)",
            "A clinical resource may produce only one charge line in a visit.",
        ),
        (
            "srx_source_event_unique",
            "unique(srx_source_event_id)",
            "A clinical event may be applied only once.",
        ),
        (
            "srx_fulfillment_resource_unique",
            "unique(srx_fulfillment_resource_type, srx_fulfillment_resource_uuid)",
            "A fulfillment resource may be applied to only one charge line.",
        ),
    ]

    def _srx_has_clinical_identity(self):
        self.ensure_one()
        return any(
            self[field_name] for field_name in CLINICAL_LINE_IDENTITY_FIELDS
        ) or any(
            self.order_id[field_name]
            for field_name in CLINICAL_ORDER_IDENTITY_FIELDS
        )

    def _srx_check_package_operator(self):
        if self.env.su or any(
            self.env.user.has_group(group) for group in PACKAGE_OPERATOR_GROUPS
        ):
            return
        raise AccessError(
            _("Only Billing Cashier or Finance Officer may allocate care packages.")
        )

    def _srx_selected_package_total(self):
        self.ensure_one()
        package = self.srx_package_product_id
        order = self.order_id
        if not package or not order or not order.pricelist_id or not order.currency_id:
            raise ValidationError(_("A care package requires a priced visit quotation."))
        total = order.pricelist_id._get_product_price(
            package,
            1.0,
            uom=package.uom_id,
            date=order.date_order,
        )
        total = order.currency_id.round(total)
        if order.currency_id.compare_amounts(total, 0) <= 0:
            raise ValidationError(_("The care package total must be positive."))
        return total

    def _srx_refresh_package_total(self):
        for line in self:
            total = (
                line._srx_selected_package_total()
                if line.srx_package_product_id
                else False
            )
            line.with_context(
                srx_package_total_write_token=_PACKAGE_TOTAL_WRITE_SENTINEL
            ).write({"srx_package_total": total})

    @api.onchange("srx_package_product_id")
    def _onchange_srx_package_product_id(self):
        for line in self:
            line.srx_package_total = (
                line._srx_selected_package_total()
                if line.srx_package_product_id and line.order_id
                else False
            )

    @api.constrains(
        "srx_package_product_id",
        "product_id",
        "display_type",
        "is_downpayment",
        "srx_source_resource_uuid",
    )
    def _check_srx_package_line(self):
        for line in self.filtered("srx_package_product_id"):
            package = line.srx_package_product_id
            if (
                line.display_type
                or line.is_downpayment
                or not line.srx_source_resource_uuid
                or line.product_id == package
            ):
                raise ValidationError(
                    _("A care package may contain only its clinical service lines.")
                )
            if (
                not package.active
                or not package.sale_ok
                or package.detailed_type != "service"
                or (
                    package.company_id
                    and line.order_id
                    and package.company_id != line.order_id.company_id
                )
            ):
                raise ValidationError(
                    _("A care package must be one active saleable service product.")
                )

    @api.model_create_multi
    def create(self, values_list):
        if any("srx_package_total" in values for values in values_list):
            raise AccessError(
                _("A care package total cannot be written independently.")
            )
        if _is_clinical_report_only_user(self.env):
            for values in values_list:
                order = self.env["sale.order"].browse(values.get("order_id"))
                if _values_introduce_identity(
                    values, CLINICAL_LINE_IDENTITY_FIELDS
                ) or (order and order._srx_has_clinical_identity()):
                    _raise_read_only_clinical_report()
        if not self.env.su and any(
            values.get("srx_package_product_id") for values in values_list
        ):
            self._srx_check_package_operator()
        lines = super().create(values_list)
        lines.filtered("srx_package_product_id")._srx_refresh_package_total()
        return lines

    def write(self, values):
        values = dict(values)
        package_changed = "srx_package_product_id" in values
        internal_total_write = (
            self.env.context.get("srx_package_total_write_token")
            is _PACKAGE_TOTAL_WRITE_SENTINEL
        )
        if "srx_package_total" in values and not internal_total_write:
            if not package_changed:
                raise AccessError(
                    _("A care package total cannot be written independently.")
                )
            values.pop("srx_package_total")
        if package_changed and not internal_total_write:
            self._srx_check_package_operator()
        target_order = self.env["sale.order"].browse(values.get("order_id"))
        if _is_clinical_report_only_user(self.env) and (
            any(line._srx_has_clinical_identity() for line in self)
            or _values_introduce_identity(values, CLINICAL_LINE_IDENTITY_FIELDS)
            or (target_order and target_order._srx_has_clinical_identity())
        ):
            _raise_read_only_clinical_report()
        result = super().write(values)
        if package_changed and not internal_total_write:
            self._srx_refresh_package_total()
        return result

    def unlink(self):
        if _is_clinical_report_only_user(self.env) and any(
            line._srx_has_clinical_identity() for line in self
        ):
            _raise_read_only_clinical_report()
        return super().unlink()

    @api.depends("srx_openmrs_location_uuid")
    def _compute_srx_stock_location(self):
        locations = self.env["stock.location"].sudo().search(
            [
                (
                    "srx_openmrs_location_uuid",
                    "in",
                    self.filtered("srx_openmrs_location_uuid").mapped(
                        "srx_openmrs_location_uuid"
                    ),
                )
            ]
        )
        by_uuid = {location.srx_openmrs_location_uuid: location for location in locations}
        for line in self:
            line.srx_stock_location_id = by_uuid.get(line.srx_openmrs_location_uuid) or False

    def _prepare_invoice_line(self, **optional_values):
        values = super()._prepare_invoice_line(**optional_values)
        values.update(
            {
                "srx_source_resource_type": self.srx_source_resource_type,
                "srx_source_resource_uuid": self.srx_source_resource_uuid,
                "srx_source_resource_version": self.srx_source_resource_version,
                "srx_source_event_id": self.srx_source_event_id,
                "srx_discount_request_id": self.srx_discount_request_id.id,
            }
        )
        return values

    @api.model
    def srx_apply_doctor_fee(self, payload):
        if not self.env.su and not self.env.user.has_group(
            DOCTOR_FEE_INTEGRATION_GROUP
        ):
            raise AccessError(
                _("Doctor fees are restricted to the integration service identity.")
            )
        values = self._srx_validate_doctor_fee_payload(payload)
        self.env.cr.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            ["Procedure:%s" % values["resource_uuid"]],
        )
        return self.sudo()._srx_apply_doctor_fee_values(values)

    @api.model
    def _srx_apply_doctor_fee_values(self, values):
        line = self.search(
            [
                ("srx_fulfillment_resource_type", "=", "Procedure"),
                ("srx_fulfillment_resource_uuid", "=", values["resource_uuid"]),
            ]
        )
        if len(line) > 1:
            raise ValidationError("SRX_DOCTOR_FEE_COMPLETION_INTEGRITY")
        if values["operation"] == "delete":
            if line:
                line.write(
                    {
                        "srx_completion_conflict_digest": values["digest"],
                        "srx_doctor_fee_state": "poisoned",
                        "srx_doctor_fee_reason": "physical_deletion",
                    }
                )
            return self._srx_doctor_fee_response(
                line, values, "poisoned", "physical_deletion"
            )
        if values["operation"] == "void":
            return self._srx_void_doctor_fee(line, values)

        request = self.env["srx.clinical.request"].search(
            [
                ("resource_type", "=", "ServiceRequest"),
                ("resource_uuid", "=", values["based_on_resource_uuid"]),
            ]
        )
        if len(request) != 1 or not request.sale_order_line_id:
            return self._srx_doctor_fee_response(
                self.browse(), values, "pending", "request_line_missing"
            )
        request_line = request.sale_order_line_id
        self.env.cr.execute(
            "SELECT id FROM sale_order_line WHERE id = %s FOR UPDATE",
            [request_line.id],
        )
        line = request_line
        stored_version = line._srx_numeric_completion_version()
        if stored_version is not None:
            if values["source_version"] < stored_version:
                return self._srx_doctor_fee_response(line, values, "noop_older")
            if values["source_version"] == stored_version:
                if values["digest"] != line.srx_completion_digest:
                    line.write(
                        {
                            "srx_completion_conflict_digest": values["digest"],
                            "srx_doctor_fee_state": "poisoned",
                            "srx_doctor_fee_reason": "same_version_digest_conflict",
                        }
                    )
                    return self._srx_doctor_fee_response(line, values, "poisoned")
                if line.srx_doctor_fee_state == "pending":
                    return line._srx_accrue_doctor_fee(values)
                return self._srx_doctor_fee_response(line, values, "noop")
            if line.srx_fulfillment_resource_uuid != values["resource_uuid"]:
                return line._srx_poison_doctor_fee(values, "completion_identity_changed")
            immutable_changed = any(
                (
                    line.order_id.srx_openmrs_patient_uuid != values["patient_uuid"],
                    line.order_id.srx_openmrs_visit_uuid != values["visit_uuid"],
                    line.order_id.srx_openmrs_encounter_uuid != values["encounter_uuid"],
                    request.resource_uuid != values["based_on_resource_uuid"],
                    line.order_id.company_id.id != values["company_id"],
                )
            )
            if immutable_changed:
                return line._srx_poison_doctor_fee(values, "immutable_correlation_changed")
            active_accrual = line._srx_active_doctor_fee_accrual()
            if active_accrual and line.srx_performer_provider_uuid == values["performer_provider_uuid"]:
                line.write(
                    {
                        "srx_completion_source_version": str(values["source_version"]),
                        "srx_completion_digest": values["digest"],
                        "srx_completion_datetime": values["completed_at"],
                        "srx_completion_conflict_digest": False,
                        "srx_doctor_fee_state": "accrued",
                        "srx_doctor_fee_reason": False,
                    }
                )
                return self._srx_doctor_fee_response(line, values, "noop")
            if active_accrual:
                line._srx_reverse_doctor_fee()

        correlation_reason = line._srx_doctor_fee_correlation_reason(request, values)
        if correlation_reason:
            return line._srx_poison_doctor_fee(values, correlation_reason)

        line.write(
            {
                "srx_fulfillment_resource_type": "Procedure",
                "srx_fulfillment_resource_uuid": values["resource_uuid"],
                "srx_completion_source_version": str(values["source_version"]),
                "srx_completion_digest": values["digest"],
                "srx_completion_conflict_digest": False,
                "srx_performer_provider_uuid": values["performer_provider_uuid"],
                "srx_completion_datetime": values["completed_at"],
                "srx_doctor_fee_state": "pending",
                "srx_doctor_fee_reason": False,
                "srx_charge_state": "billable",
            }
        )
        return line._srx_accrue_doctor_fee(values)

    def _srx_accrue_doctor_fee(self, values):
        self.ensure_one()
        doctors = self.env["res.partner"].with_context(active_test=False).search(
            [("srx_openmrs_provider_uuid", "=", values["performer_provider_uuid"])]
        )
        if len(doctors) != 1 or not doctors.active:
            return self._srx_pending_doctor_fee(values, "provider_mapping_missing")
        doctor = doctors.with_company(self.order_id.company_id)
        mode = doctor.srx_doctor_fee_mode
        if not mode:
            return self._srx_pending_doctor_fee(values, "rule_missing")
        if mode == "none":
            self.write({"srx_doctor_fee_state": "not_applicable", "srx_doctor_fee_reason": False})
            return self._srx_doctor_fee_response(self, values, "not_applicable")
        company = self.order_id.company_id
        expense = company.srx_doctor_fee_expense_account_id
        journal = company.srx_doctor_fee_journal_id
        payable = doctor.property_account_payable_id
        if not expense or expense.company_id != company or expense.deprecated:
            return self._srx_pending_doctor_fee(values, "expense_account_missing")
        if not journal or journal.company_id != company or journal.type != "general" or not journal.active:
            return self._srx_pending_doctor_fee(values, "journal_missing")
        if not payable or payable.company_id != company or payable.deprecated:
            return self._srx_pending_doctor_fee(values, "payable_account_missing")
        if self.order_id.currency_id != company.currency_id:
            return self._srx_pending_doctor_fee(values, "currency_mismatch")
        if not company.partner_id.tz:
            return self._srx_pending_doctor_fee(values, "company_timezone_missing")
        if self.currency_id.compare_amounts(self.price_subtotal, 0) <= 0:
            return self._srx_pending_doctor_fee(values, "service_unpriced")
        if self.srx_package_product_id:
            self.order_id._srx_validate_package_allocations()
        base = company.currency_id.round(self.price_subtotal)
        amount = (
            company.currency_id.round(doctor.srx_doctor_fee_value)
            if mode == "fixed"
            else company.currency_id.round(base * doctor.srx_doctor_fee_value / 100)
        )
        if company.currency_id.compare_amounts(amount, 0) <= 0:
            return self._srx_pending_doctor_fee(values, "fee_not_positive")
        try:
            accounting_date = values["completed_at"].replace(
                tzinfo=timezone.utc
            ).astimezone(ZoneInfo(company.partner_id.tz)).date()
        except ZoneInfoNotFoundError:
            return self._srx_pending_doctor_fee(values, "company_timezone_invalid")
        label = _("Doctor fee for Procedure %(procedure)s", procedure=values["resource_uuid"])
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": accounting_date,
                "journal_id": journal.id,
                "company_id": company.id,
                "currency_id": company.currency_id.id,
                "partner_id": doctor.id,
                "ref": label,
                "srx_doctor_fee_sale_line_id": self.id,
                "srx_doctor_fee_completion_type": "Procedure",
                "srx_doctor_fee_completion_uuid": values["resource_uuid"],
                "srx_doctor_fee_completion_version": str(values["source_version"]),
                "srx_doctor_fee_completion_digest": values["digest"],
                "srx_doctor_fee_mode": mode,
                "srx_doctor_fee_value": doctor.srx_doctor_fee_value,
                "srx_doctor_fee_base": base,
                "srx_doctor_fee_completed_at": values["completed_at"],
                "line_ids": [
                    (0, 0, {"name": label, "account_id": expense.id, "partner_id": doctor.id, "debit": amount}),
                    (0, 0, {"name": label, "account_id": payable.id, "partner_id": doctor.id, "credit": amount}),
                ],
            }
        )
        move.action_post()
        self.write({"srx_doctor_fee_state": "accrued", "srx_doctor_fee_reason": False})
        return self._srx_doctor_fee_response(self, values, "accrued")

    def _srx_pending_doctor_fee(self, values, reason):
        self.ensure_one()
        self.write({"srx_doctor_fee_state": "pending", "srx_doctor_fee_reason": reason})
        return self._srx_doctor_fee_response(self, values, "pending", reason)

    def _srx_poison_doctor_fee(self, values, reason):
        self.ensure_one()
        self.write(
            {
                "srx_completion_conflict_digest": values["digest"],
                "srx_doctor_fee_state": "poisoned",
                "srx_doctor_fee_reason": reason,
            }
        )
        return self._srx_doctor_fee_response(self, values, "poisoned", reason)

    @api.model
    def _srx_void_doctor_fee(self, line, values):
        if not line:
            return self._srx_doctor_fee_response(line, values, "reversed")
        stored_version = line._srx_numeric_completion_version()
        if stored_version is not None and values["source_version"] < stored_version:
            return self._srx_doctor_fee_response(line, values, "noop_older")
        if (
            stored_version == values["source_version"]
            and line.srx_completion_digest == values["digest"]
            and line.srx_doctor_fee_state == "reversed"
        ):
            return self._srx_doctor_fee_response(line, values, "noop")
        if stored_version == values["source_version"] and line.srx_completion_digest != values["digest"]:
            return line._srx_poison_doctor_fee(values, "same_version_digest_conflict")
        reversal = line._srx_reverse_doctor_fee()
        line.write(
            {
                "srx_completion_source_version": str(values["source_version"]),
                "srx_completion_digest": values["digest"],
                "srx_completion_conflict_digest": False,
                "srx_doctor_fee_state": "reversed",
                "srx_doctor_fee_reason": False,
            }
        )
        return self._srx_doctor_fee_response(line, values, "reversed", reversal=reversal)

    def _srx_reverse_doctor_fee(self):
        self.ensure_one()
        accrual = self._srx_active_doctor_fee_accrual()
        if not accrual:
            return self.env["account.move"]
        reversal = accrual._reverse_moves(
            default_values_list=[{"date": fields.Date.context_today(self)}], cancel=False
        )
        reversal.action_post()
        return reversal

    @api.model
    def _srx_doctor_fee_response(
        self, line, values, disposition, reason=False, reversal=None
    ):
        line = line.exists()
        accrual = line._srx_doctor_fee_response_accrual() if line else self.env["account.move"]
        reversal = reversal or (accrual.reversal_move_id if accrual else self.env["account.move"])
        doctor = self.env["res.partner"]
        if line and line.srx_performer_provider_uuid:
            doctor = self.env["res.partner"].with_context(active_test=False).search(
                [("srx_openmrs_provider_uuid", "=", line.srx_performer_provider_uuid)], limit=1
            )
        return {
            "disposition": disposition,
            "resource_type": "Procedure",
            "resource_uuid": values["resource_uuid"],
            "received_source_version": values.get("source_version", False),
            "received_digest": values["digest"],
            "stored_source_version": line._srx_numeric_completion_version() if line else False,
            "stored_digest": line.srx_completion_digest if line else False,
            "sale_line_id": line.id if line else False,
            "doctor_partner_id": doctor.id if doctor else False,
            "accrual_move_id": accrual.id if accrual else False,
            "reversal_move_id": reversal.id if reversal else False,
            "reason": reason or (line.srx_doctor_fee_reason if line else False) or False,
        }

    def _srx_numeric_completion_version(self):
        self.ensure_one()
        version = self.srx_completion_source_version
        if not version:
            return None
        if not version.isdigit():
            raise ValidationError("SRX_DOCTOR_FEE_COMPLETION_VERSION_INTEGRITY")
        return int(version)

    def _srx_active_doctor_fee_accrual(self):
        self.ensure_one()
        accrual = self.srx_doctor_fee_move_ids.filtered(
            lambda move: (
                not move.reversed_entry_id
                and move.state == "posted"
                and not move.reversal_move_id
            )
        )
        if len(accrual) > 1:
            raise ValidationError("SRX_DOCTOR_FEE_ACCRUAL_INTEGRITY")
        return accrual

    def _srx_doctor_fee_response_accrual(self):
        self.ensure_one()
        active = self._srx_active_doctor_fee_accrual()
        if active:
            return active
        return self.srx_doctor_fee_move_ids.filtered(
            lambda move: not move.reversed_entry_id and move.state == "posted"
        ).sorted("id", reverse=True)[:1]

    def _srx_doctor_fee_correlation_reason(self, request, values):
        self.ensure_one()
        order = self.order_id
        if (
            self.srx_source_resource_type != "ServiceRequest"
            or self.srx_source_resource_uuid != values["based_on_resource_uuid"]
            or request.sale_order_line_id != self
        ):
            return "request_line_correlation_changed"
        if (
            order.srx_openmrs_patient_uuid != values["patient_uuid"]
            or order.srx_openmrs_visit_uuid != values["visit_uuid"]
            or order.srx_openmrs_encounter_uuid != values["encounter_uuid"]
        ):
            return "clinical_correlation_changed"
        if (
            order.company_id.id != values["company_id"]
            or request.company_id != order.company_id
            or request.service_location_kind != "on-site"
            or request.service_location != values["company_location_uuid"]
        ):
            return "company_correlation_changed"
        return False

    def action_retry_doctor_fee(self):
        if not self.env.su and not self.env.user.has_group(
            "srx_hospital_finance.group_srx_finance_officer"
        ):
            raise AccessError(_("Only Finance Officer may retry a pending doctor fee."))
        for line in self:
            if line.srx_doctor_fee_state != "pending":
                raise ValidationError(_("Only a pending doctor fee may be retried."))
            line.sudo()._srx_accrue_doctor_fee(
                {
                    "resource_uuid": line.srx_fulfillment_resource_uuid,
                    "source_version": line._srx_numeric_completion_version(),
                    "digest": line.srx_completion_digest,
                    "performer_provider_uuid": line.srx_performer_provider_uuid,
                    "completed_at": line.srx_completion_datetime,
                }
            )
        return True

    @api.model
    def _srx_validate_doctor_fee_payload(self, payload):
        if not isinstance(payload, dict):
            raise ValidationError(_("Doctor fee requires one canonical payload."))
        operation = payload.get("operation")
        expected = {
            "complete": DOCTOR_FEE_COMPLETE_FIELDS,
            "void": DOCTOR_FEE_VOID_FIELDS,
            "delete": DOCTOR_FEE_DELETE_FIELDS,
        }.get(operation)
        if expected is None or set(payload) != expected or payload.get("resource_type") != "Procedure":
            raise ValidationError(_("Doctor fee requires the exact canonical payload fields."))
        values = dict(payload)
        self._srx_doctor_fee_uuid(values["resource_uuid"], "resource_uuid")
        if not isinstance(values["digest"], str) or not DOCTOR_FEE_DIGEST.fullmatch(values["digest"]):
            raise ValidationError(_("Doctor fee digest must be a lowercase SHA-256 value."))
        if operation != "delete":
            version = values["source_version"]
            if isinstance(version, bool) or not isinstance(version, int) or version < 0:
                raise ValidationError(_("Doctor fee source version must be a non-negative integer."))
        if operation == "complete":
            for key in (
                "patient_uuid", "visit_uuid", "encounter_uuid",
                "based_on_resource_uuid", "performer_provider_uuid",
                "company_location_uuid",
            ):
                self._srx_doctor_fee_uuid(values[key], key)
            if values["based_on_resource_type"] != "ServiceRequest":
                raise ValidationError(_("Doctor fee requires one ServiceRequest."))
            company_id = values["company_id"]
            if isinstance(company_id, bool) or not isinstance(company_id, int) or company_id <= 0:
                raise ValidationError(_("Doctor fee requires a positive company."))
            try:
                completed = datetime.fromisoformat(values["completed_at"].replace("Z", "+00:00"))
            except (AttributeError, TypeError, ValueError) as error:
                raise ValidationError(_("Doctor fee completion time must be UTC.")) from error
            if completed.tzinfo is None or completed.utcoffset().total_seconds() != 0:
                raise ValidationError(_("Doctor fee completion time must be UTC."))
            values["completed_at"] = completed.astimezone(timezone.utc).replace(tzinfo=None)
        return values

    @api.model
    def _srx_doctor_fee_uuid(self, value, label):
        try:
            canonical = str(uuid.UUID(str(value)))
        except (ValueError, TypeError, AttributeError) as error:
            raise ValidationError(_("%(label)s must be a canonical UUID.", label=label)) from error
        if value != canonical:
            raise ValidationError(_("%(label)s must be a canonical UUID.", label=label))
        return value
