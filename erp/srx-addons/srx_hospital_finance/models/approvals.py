from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


FINANCE_GROUP = "srx_hospital_finance.group_srx_finance_officer"
EXECUTIVE_APPROVER_GROUP = "srx_hospital_finance.group_srx_general_manager_approver"
_DISCOUNT_APPROVAL_SENTINEL = object()
_DISCOUNT_INVOICE_SENTINEL = object()
_REFUND_APPROVAL_SENTINEL = object()
_DISCOUNT_WORKFLOW_SENTINEL = object()
_REFUND_WORKFLOW_SENTINEL = object()


class SrxDiscountRequest(models.Model):
    _name = "srx.discount.request"
    _description = "Hospital Discount Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(default="New", readonly=True, copy=False, index=True)
    line_id = fields.Many2one(
        "sale.order.line",
        string="Quotation Charge Line",
        ondelete="restrict",
        domain="[('order_id.state', 'in', ('draft', 'sent'))]",
    )
    order_id = fields.Many2one(
        "sale.order", related="line_id.order_id", store=True, readonly=True, index=True
    )
    invoice_line_id = fields.Many2one(
        "account.move.line",
        string="Draft Invoice Line",
        ondelete="restrict",
        domain="[('move_id.move_type', '=', 'out_invoice'), ('move_id.state', '=', 'draft'), ('display_type', '=', 'product')]",
    )
    invoice_id = fields.Many2one(
        "account.move",
        related="invoice_line_id.move_id",
        store=True,
        readonly=True,
        index=True,
    )
    current_discount = fields.Float(compute="_compute_current_discount", readonly=True)
    requested_discount = fields.Float(string="Requested Discount (%)", required=True)
    reason = fields.Text(required=True)
    requester_id = fields.Many2one(
        "res.users", required=True, default=lambda self: self.env.user, readonly=True, index=True
    )
    requested_at = fields.Datetime(readonly=True, copy=False)
    approver_id = fields.Many2one("res.users", readonly=True, copy=False, index=True)
    decided_at = fields.Datetime(readonly=True, copy=False)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
            ("cancelled", "Cancelled"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
        copy=False,
    )

    def _srx_lock_workflow(self):
        if self:
            self.flush_recordset()
            self.env.cr.execute(
                "SELECT id FROM srx_discount_request WHERE id = ANY(%s) ORDER BY id FOR UPDATE",
                [self.ids],
            )
            self.invalidate_recordset()
        return self

    def _srx_lock_target(self):
        self.ensure_one()
        target = self.line_id or self.invoice_line_id
        target.flush_recordset()
        self.env.cr.execute(
            f"SELECT id FROM {target._table} WHERE id = %s FOR UPDATE",
            [target.id],
        )
        target.invalidate_recordset()
        return target

    def _srx_check_no_other_submitted_request(self):
        self.ensure_one()
        domain = [("id", "!=", self.id), ("state", "=", "submitted")]
        if self.line_id:
            domain.append(("line_id", "=", self.line_id.id))
        else:
            domain.append(("invoice_line_id", "=", self.invoice_line_id.id))
        if self.sudo().search_count(domain):
            raise ValidationError(
                _("This charge line already has a submitted discount request.")
            )

    @api.model_create_multi
    def create(self, values_list):
        for values in values_list:
            values["requester_id"] = self.env.user.id
            values["state"] = "draft"
            if values.get("name", "New") == "New":
                values["name"] = self.env["ir.sequence"].next_by_code("srx.discount.request") or "New"
        return super().create(values_list)

    def write(self, values):
        transition = (
            self.env.context.get("srx_discount_transition")
            is _DISCOUNT_WORKFLOW_SENTINEL
        )
        protected = {"state", "requested_at", "approver_id", "decided_at"}
        if protected.intersection(values) and not transition:
            raise AccessError(_("Discount request decisions must use the recorded workflow actions."))
        business_fields = {
            "line_id",
            "invoice_line_id",
            "requested_discount",
            "reason",
            "requester_id",
        }
        if business_fields.intersection(values) and any(
            request.state != "draft" or request.requester_id != self.env.user
            for request in self
        ):
            raise AccessError(_("Only the requester may edit their draft discount request."))
        if "requester_id" in values and any(request.id for request in self):
            raise AccessError(_("The discount requester is immutable."))
        return super().write(values)

    @api.constrains("requested_discount")
    def _check_requested_discount(self):
        if any(request.requested_discount < 0 or request.requested_discount > 100 for request in self):
            raise ValidationError(_("The requested discount must be between 0 and 100 percent."))

    @api.constrains("line_id", "invoice_line_id")
    def _check_single_discount_target(self):
        for request in self:
            if bool(request.line_id) == bool(request.invoice_line_id):
                raise ValidationError(
                    _("Select exactly one quotation line or draft invoice line.")
                )
            if request.line_id and request.line_id.display_type:
                raise ValidationError(_("A discount request requires a product quotation line."))
            if request.invoice_line_id and (
                request.invoice_line_id.move_id.move_type != "out_invoice"
                or request.invoice_line_id.move_id.state != "draft"
                or request.invoice_line_id.display_type != "product"
            ):
                raise ValidationError(
                    _("A discount request requires a product line on a draft customer invoice.")
                )

    @api.depends("line_id.discount", "invoice_line_id.discount")
    def _compute_current_discount(self):
        for request in self:
            request.current_discount = (
                request.line_id.discount
                if request.line_id
                else request.invoice_line_id.discount
            )

    def action_submit(self):
        self._srx_lock_workflow()
        for request in self:
            if request.state != "draft":
                raise UserError(_("Only a draft discount request may be submitted."))
            request._srx_lock_target()
            request._srx_check_no_other_submitted_request()
            if request.line_id and request.line_id.order_id.state not in ("draft", "sent"):
                raise UserError(_("The quotation line is no longer discountable."))
            if request.invoice_line_id and request.invoice_line_id.move_id.state != "draft":
                raise UserError(_("The invoice line is no longer discountable."))
            request.with_context(
                srx_discount_transition=_DISCOUNT_WORKFLOW_SENTINEL
            ).write(
                {"state": "submitted", "requested_at": fields.Datetime.now()}
            )

    def _check_finance_approver(self):
        if not (
            self.env.user.has_group(FINANCE_GROUP)
            or self.env.user.has_group(EXECUTIVE_APPROVER_GROUP)
        ):
            raise AccessError(_("Only a Finance Officer or General Manager may decide discount requests."))

    def action_approve(self):
        self._check_finance_approver()
        self._srx_lock_workflow()
        for request in self:
            if request.state != "submitted":
                raise UserError(_("Only a submitted discount request may be approved."))
            request._srx_lock_target()
            request._srx_check_no_other_submitted_request()
            if request.requester_id == self.env.user:
                raise ValidationError(_("A requester cannot approve their own discount request."))
            if request.line_id and request.line_id.order_id.state not in ("draft", "sent"):
                raise UserError(_("The linked quotation is no longer discountable."))
            if request.invoice_line_id and request.invoice_line_id.move_id.state != "draft":
                raise UserError(_("The linked invoice is no longer discountable."))
            request.with_context(
                srx_discount_transition=_DISCOUNT_WORKFLOW_SENTINEL
            ).write(
                {
                    "state": "approved",
                    "approver_id": self.env.user.id,
                    "decided_at": fields.Datetime.now(),
                }
            )
            target = request.line_id or request.invoice_line_id
            # Keep the existing Finance Officer path under its native ACL.
            # Executive approval may write only this recorded target line.
            writable_target = (
                target if self.env.user.has_group(FINANCE_GROUP) else target.sudo()
            )
            writable_target.with_context(
                srx_discount_approval_id=request.id,
                srx_discount_approval_token=_DISCOUNT_APPROVAL_SENTINEL,
            ).write(
                {
                    "discount": request.requested_discount,
                    "srx_discount_request_id": request.id,
                }
            )

    def action_reject(self):
        self._check_finance_approver()
        self._srx_lock_workflow()
        for request in self:
            if request.state != "submitted":
                raise UserError(_("Only a submitted discount request may be rejected."))
            if request.requester_id == self.env.user:
                raise ValidationError(_("A requester cannot reject their own discount request."))
            request.with_context(
                srx_discount_transition=_DISCOUNT_WORKFLOW_SENTINEL
            ).write(
                {
                    "state": "rejected",
                    "approver_id": self.env.user.id,
                    "decided_at": fields.Datetime.now(),
                }
            )

    def action_cancel(self):
        self._srx_lock_workflow()
        for request in self:
            if request.state not in ("draft", "submitted") or request.requester_id != self.env.user:
                raise UserError(_("Only the requester may cancel a draft or submitted request."))
            request.with_context(
                srx_discount_transition=_DISCOUNT_WORKFLOW_SENTINEL
            ).write({"state": "cancelled"})

    def unlink(self):
        if any(request.state != "draft" for request in self):
            raise UserError(_("Only draft discount requests may be deleted."))
        return super().unlink()


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _srx_check_discount_lineage(self, force=False):
        for order in self:
            for line in order.order_line.filtered(
                lambda item: not item.display_type
                and item.discount
                and (force or item._srx_is_hospital_charge())
            ):
                line._srx_require_valid_discount_lineage()

    def _create_invoices(self, grouped=False, final=False, date=None):
        self._srx_validate_package_allocations()
        self._srx_check_discount_lineage()
        return super(
            SaleOrder,
            self.with_context(srx_discount_invoice_token=_DISCOUNT_INVOICE_SENTINEL),
        )._create_invoices(grouped=grouped, final=final, date=date)

    def write(self, values):
        hospital_fields = {"partner_id", "srx_openmrs_patient_uuid"}
        if hospital_fields.intersection(values) and not self.env.su:
            partner = self.env["res.partner"].browse(values.get("partner_id"))
            for order in self:
                target_partner = partner or order.partner_id
                patient_uuid = values.get(
                    "srx_openmrs_patient_uuid", order.srx_openmrs_patient_uuid
                )
                if patient_uuid or target_partner.srx_openmrs_patient_uuid:
                    order._srx_check_discount_lineage(force=True)
        return super().write(values)


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    srx_discount_request_id = fields.Many2one(
        "srx.discount.request",
        readonly=True,
        copy=False,
        ondelete="restrict",
        index="btree_not_null",
    )

    def _srx_is_hospital_charge(self):
        self.ensure_one()
        return bool(
            self.order_id.srx_openmrs_patient_uuid
            or self.order_id.partner_id.srx_openmrs_patient_uuid
            or self.srx_source_resource_uuid
        )

    def _srx_require_valid_discount_lineage(self):
        for line in self:
            approval = line.srx_discount_request_id
            if (
                not approval
                or approval.state != "approved"
                or approval.line_id != line
                or approval.invoice_line_id
                or approval.requested_discount != line.discount
            ):
                raise AccessError(
                    _("A hospital quotation discount requires its approved request lineage.")
                )

    def _srx_check_discount_approval(self, discount):
        if self.env.su:
            return
        hospital_lines = self.filtered(lambda line: line._srx_is_hospital_charge())
        if not hospital_lines:
            return
        if self.env.context.get("srx_discount_approval_token") is not _DISCOUNT_APPROVAL_SENTINEL:
            raise AccessError(_("Hospital discounts require the recorded approval workflow."))
        approval_id = self.env.context.get("srx_discount_approval_id")
        approval = self.env["srx.discount.request"].sudo().browse(approval_id).exists()
        for line in hospital_lines:
            if (
                not approval
                or approval.state != "approved"
                or approval.line_id != line
                or approval.invoice_line_id
            ):
                raise AccessError(_("Hospital discounts require a separately approved discount request."))
            if approval.requested_discount != discount:
                raise AccessError(_("The approved discount does not match the requested value."))

    @api.model_create_multi
    def create(self, values_list):
        if not self.env.su:
            for values in values_list:
                if values.get("srx_discount_request_id"):
                    raise AccessError(
                        _("Discount approval lineage may be set only by the recorded workflow.")
                    )
                order = self.env["sale.order"].browse(values.get("order_id")).exists()
                if values.get("discount") and (
                    (order and order.srx_openmrs_patient_uuid)
                    or (order and order.partner_id.srx_openmrs_patient_uuid)
                    or values.get("srx_source_resource_uuid")
                ):
                    raise AccessError(_("Create the charge line first, then use a discount request."))
        return super().create(values_list)

    def write(self, values):
        approval_context = (
            self.env.context.get("srx_discount_approval_token")
            is _DISCOUNT_APPROVAL_SENTINEL
        )
        if "srx_discount_request_id" in values and not approval_context:
            raise AccessError(
                _("Discount approval lineage may be set only by the recorded workflow.")
            )
        if "discount" in values and any(line.discount != values["discount"] for line in self):
            self._srx_check_discount_approval(values["discount"])
        if (
            not self.env.su
            and not approval_context
            and {"order_id", "srx_source_resource_uuid"}.intersection(values)
        ):
            order = self.env["sale.order"].browse(values.get("order_id"))
            for line in self.filtered(lambda item: item.discount):
                target_order = order or line.order_id
                source_uuid = values.get(
                    "srx_source_resource_uuid", line.srx_source_resource_uuid
                )
                if (
                    target_order.srx_openmrs_patient_uuid
                    or target_order.partner_id.srx_openmrs_patient_uuid
                    or source_uuid
                ):
                    line._srx_require_valid_discount_lineage()
        return super().write(values)


class SrxRefundRequest(models.Model):
    _name = "srx.refund.request"
    _description = "Hospital Refund Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(default="New", readonly=True, copy=False, index=True)
    invoice_id = fields.Many2one(
        "account.move",
        required=True,
        ondelete="restrict",
        domain="[('move_type', '=', 'out_invoice'), ('state', '=', 'posted')]",
    )
    line_ids = fields.One2many("srx.refund.request.line", "request_id", string="Refund Lines")
    reason = fields.Text(required=True)
    requester_id = fields.Many2one(
        "res.users", required=True, default=lambda self: self.env.user, readonly=True, index=True
    )
    requested_at = fields.Datetime(readonly=True, copy=False)
    approver_id = fields.Many2one("res.users", readonly=True, copy=False, index=True)
    decided_at = fields.Datetime(readonly=True, copy=False)
    credit_note_id = fields.Many2one("account.move", readonly=True, copy=False, ondelete="restrict")
    partner_id = fields.Many2one(
        "res.partner", related="invoice_id.partner_id", readonly=True
    )
    payment_id = fields.Many2one(
        "account.payment",
        copy=False,
        domain="[('partner_id', '=', partner_id), ('state', '=', 'posted'), ('payment_type', '=', 'outbound'), ('partner_type', '=', 'customer')]",
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("approved", "Approved / Credit Note Drafted"),
            ("rejected", "Rejected"),
            ("completed", "Completed"),
            ("cancelled", "Cancelled"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
        copy=False,
    )

    def _srx_lock_workflow(self):
        if self:
            self.flush_recordset()
            self.env.cr.execute(
                "SELECT id FROM srx_refund_request WHERE id = ANY(%s) ORDER BY id FOR UPDATE",
                [self.ids],
            )
            self.invalidate_recordset()
        return self

    @api.model_create_multi
    def create(self, values_list):
        for values in values_list:
            values["requester_id"] = self.env.user.id
            values["state"] = "draft"
            if values.get("name", "New") == "New":
                values["name"] = self.env["ir.sequence"].next_by_code("srx.refund.request") or "New"
        return super().create(values_list)

    def write(self, values):
        transition = (
            self.env.context.get("srx_refund_transition")
            is _REFUND_WORKFLOW_SENTINEL
        )
        protected = {"state", "requested_at", "approver_id", "decided_at", "credit_note_id"}
        if protected.intersection(values) and not transition:
            raise AccessError(_("Refund request decisions must use the recorded workflow actions."))
        business_fields = {"invoice_id", "reason", "requester_id"}
        if business_fields.intersection(values) and any(
            request.state != "draft" or request.requester_id != self.env.user
            for request in self
        ):
            raise AccessError(_("Only the requester may edit their draft refund request."))
        if "requester_id" in values and any(request.id for request in self):
            raise AccessError(_("The refund requester is immutable."))
        if "payment_id" in values:
            if any(request.state != "approved" for request in self) or not self.env.user.has_group(
                FINANCE_GROUP
            ):
                raise AccessError(_("Only a Finance Officer may link payment to an approved refund."))
        return super().write(values)

    def action_submit(self):
        self._srx_lock_workflow()
        for request in self:
            if request.state != "draft":
                raise UserError(_("Only a draft refund request may be submitted."))
            if request.invoice_id.move_type != "out_invoice" or request.invoice_id.state != "posted":
                raise UserError(_("Refund requests require a posted customer invoice."))
            if not request.line_ids:
                raise ValidationError(_("A refund request requires at least one invoice line."))
            request._check_requested_quantities()
            request.with_context(
                srx_refund_transition=_REFUND_WORKFLOW_SENTINEL
            ).write(
                {"state": "submitted", "requested_at": fields.Datetime.now()}
            )

    def _check_requested_quantities(self):
        for request in self:
            invoice_lines = request.line_ids.mapped("invoice_line_id")
            invoice_lines.flush_recordset()
            self.env.cr.execute(
                "SELECT id FROM account_move_line WHERE id = ANY(%s) ORDER BY id FOR UPDATE",
                [invoice_lines.ids],
            )
            invoice_lines.invalidate_recordset()
            for invoice_line in invoice_lines:
                requested = sum(
                    request.line_ids.filtered(
                        lambda line: line.invoice_line_id == invoice_line
                    ).mapped("quantity")
                )
                other = self.env["srx.refund.request.line"].sudo().search(
                    [
                        ("request_id", "!=", request.id),
                        ("invoice_line_id", "=", invoice_line.id),
                        ("request_id.state", "in", ("submitted", "approved", "completed")),
                    ]
                )
                if requested + sum(other.mapped("quantity")) > invoice_line.quantity:
                    raise ValidationError(_("Refund requests cannot exceed the invoiced quantity."))

    def _check_finance_approver(self):
        if not (
            self.env.user.has_group(FINANCE_GROUP)
            or self.env.user.has_group(EXECUTIVE_APPROVER_GROUP)
        ):
            raise AccessError(_("Only a Finance Officer or General Manager may decide refund requests."))

    def action_approve(self):
        self._check_finance_approver()
        self._srx_lock_workflow()
        for request in self:
            if request.state != "submitted":
                raise UserError(_("Only a submitted refund request may be approved."))
            if request.requester_id == self.env.user:
                raise ValidationError(_("A requester cannot approve their own refund request."))
            request.with_context(
                srx_refund_transition=_REFUND_WORKFLOW_SENTINEL
            ).write(
                {
                    "state": "approved",
                    "approver_id": self.env.user.id,
                    "decided_at": fields.Datetime.now(),
                }
            )
            invoice = request.invoice_id
            # Keep the Finance Officer's native ACL path. The executive has
            # only this checked workflow, not general accounting creation.
            moves = self.env["account.move"]
            if not self.env.user.has_group(FINANCE_GROUP):
                moves = moves.sudo()
            credit_note = moves.with_context(
                srx_refund_approval_id=request.id,
                srx_refund_approval_token=_REFUND_APPROVAL_SENTINEL,
            ).create(
                {
                    "move_type": "out_refund",
                    "reversed_entry_id": invoice.id,
                    "partner_id": invoice.partner_id.id,
                    "journal_id": invoice.journal_id.id,
                    "company_id": invoice.company_id.id,
                    "currency_id": invoice.currency_id.id,
                    "invoice_date": fields.Date.context_today(request),
                    "invoice_origin": invoice.name,
                    "ref": _("Approved refund %(request)s for %(invoice)s", request=request.name, invoice=invoice.name),
                    "fiscal_position_id": invoice.fiscal_position_id.id,
                    "srx_openmrs_patient_uuid": invoice.srx_openmrs_patient_uuid,
                    "srx_openmrs_visit_uuid": invoice.srx_openmrs_visit_uuid,
                    "srx_payer_responsibility": invoice.srx_payer_responsibility,
                    "srx_payer_id": invoice.srx_payer_id.id,
                    "srx_refund_request_id": request.id,
                    "invoice_line_ids": [
                        (
                            0,
                            0,
                            request_line._credit_note_line_values(),
                        )
                        for request_line in request.line_ids
                    ],
                }
            )
            request.with_context(
                srx_refund_transition=_REFUND_WORKFLOW_SENTINEL
            ).write({"credit_note_id": credit_note.id})

    def action_reject(self):
        self._check_finance_approver()
        self._srx_lock_workflow()
        for request in self:
            if request.state != "submitted":
                raise UserError(_("Only a submitted refund request may be rejected."))
            if request.requester_id == self.env.user:
                raise ValidationError(_("A requester cannot reject their own refund request."))
            request.with_context(
                srx_refund_transition=_REFUND_WORKFLOW_SENTINEL
            ).write(
                {
                    "state": "rejected",
                    "approver_id": self.env.user.id,
                    "decided_at": fields.Datetime.now(),
                }
            )

    def action_complete(self):
        # Completion posts no approval: it closes accounting the Finance Officer
        # reconciled, so the General Manager approves but never completes (D227).
        if not self.env.user.has_group(FINANCE_GROUP):
            raise AccessError(_("Only a Finance Officer may complete a refund."))
        self._srx_lock_workflow()
        for request in self:
            if request.state != "approved" or not request.credit_note_id:
                raise UserError(_("Only an approved refund with a credit note may be completed."))
            if request.credit_note_id.state != "posted":
                raise UserError(_("Post the linked credit note before completing the refund."))
            if not request.payment_id or request.payment_id.state != "posted":
                raise UserError(_("Link a posted refund payment before completing the refund."))
            if request.credit_note_id.payment_state != "paid":
                raise UserError(
                    _("Fully reconcile the linked credit note before completing the refund.")
                )
            if request.payment_id not in request.credit_note_id._get_reconciled_payments():
                raise UserError(_("The linked payment is not reconciled with the credit note."))
            request.with_context(
                srx_refund_transition=_REFUND_WORKFLOW_SENTINEL
            ).write({"state": "completed"})

    def action_cancel(self):
        self._srx_lock_workflow()
        for request in self:
            if request.state not in ("draft", "submitted") or request.requester_id != self.env.user:
                raise UserError(_("Only the requester may cancel a draft or submitted request."))
            request.with_context(
                srx_refund_transition=_REFUND_WORKFLOW_SENTINEL
            ).write({"state": "cancelled"})

    def unlink(self):
        if any(request.state != "draft" for request in self):
            raise UserError(_("Only draft refund requests may be deleted."))
        return super().unlink()


class SrxRefundRequestLine(models.Model):
    _name = "srx.refund.request.line"
    _description = "Hospital Refund Request Line"
    _order = "id"

    request_id = fields.Many2one("srx.refund.request", required=True, ondelete="cascade")
    invoice_line_id = fields.Many2one("account.move.line", required=True, ondelete="restrict")
    product_id = fields.Many2one(related="invoice_line_id.product_id", readonly=True)
    invoiced_quantity = fields.Float(related="invoice_line_id.quantity", readonly=True)
    quantity = fields.Float(string="Refund Quantity", required=True)
    currency_id = fields.Many2one(related="request_id.invoice_id.currency_id", readonly=True)
    amount = fields.Monetary(compute="_compute_amount")

    @api.depends("quantity", "invoice_line_id.price_unit", "invoice_line_id.discount")
    def _compute_amount(self):
        for line in self:
            line.amount = line.quantity * line.invoice_line_id.price_unit * (
                1 - line.invoice_line_id.discount / 100
            )

    @api.constrains("invoice_line_id", "quantity", "request_id")
    def _check_refund_line(self):
        for line in self:
            if line.invoice_line_id.move_id != line.request_id.invoice_id:
                raise ValidationError(_("Every refund line must belong to the selected invoice."))
            if line.invoice_line_id.display_type != "product" or line.quantity <= 0:
                raise ValidationError(_("Refund quantity must be positive on a product invoice line."))
            line._check_available_to_request()

    def _check_available_to_request(self):
        for line in self:
            active_others = self.sudo().search(
                [
                    ("id", "!=", line.id),
                    ("invoice_line_id", "=", line.invoice_line_id.id),
                    ("request_id.state", "in", ("submitted", "approved", "completed")),
                ]
            )
            if line.quantity + sum(active_others.mapped("quantity")) > line.invoice_line_id.quantity:
                raise ValidationError(_("Refund requests cannot exceed the invoiced quantity."))

    @api.model_create_multi
    def create(self, values_list):
        requests = self.env["srx.refund.request"].browse(
            [values.get("request_id") for values in values_list if values.get("request_id")]
        )
        if any(request.state != "draft" for request in requests):
            raise AccessError(_("Refund lines may be added only to draft requests."))
        if not self.env.su and any(
            request.requester_id != self.env.user for request in requests
        ):
            raise AccessError(_("Only the requester may add refund lines."))
        return super().create(values_list)

    def write(self, values):
        if any(
            line.request_id.state != "draft"
            or line.request_id.requester_id != self.env.user
            for line in self
        ):
            raise AccessError(_("Only the requester may edit draft refund lines."))
        return super().write(values)

    def unlink(self):
        if any(
            line.request_id.state != "draft"
            or line.request_id.requester_id != self.env.user
            for line in self
        ):
            raise AccessError(_("Only the requester may delete draft refund lines."))
        return super().unlink()

    def _credit_note_line_values(self):
        self.ensure_one()
        line = self.invoice_line_id
        return {
            "name": line.name,
            "product_id": line.product_id.id,
            "product_uom_id": line.product_uom_id.id,
            "quantity": self.quantity,
            "price_unit": line.price_unit,
            "discount": line.discount,
            "account_id": line.account_id.id,
            "tax_ids": [(6, 0, line.tax_ids.ids)],
            "analytic_distribution": line.analytic_distribution,
            "sale_line_ids": [(6, 0, line.sale_line_ids.ids)],
            "srx_source_resource_type": line.srx_source_resource_type,
            "srx_source_resource_uuid": line.srx_source_resource_uuid,
            "srx_source_resource_version": line.srx_source_resource_version,
            "srx_source_event_id": line.srx_source_event_id,
        }


class AccountMove(models.Model):
    _inherit = "account.move"

    srx_refund_request_id = fields.Many2one(
        "srx.refund.request",
        readonly=True,
        copy=False,
        ondelete="restrict",
        index="btree_not_null",
    )

    _sql_constraints = [
        (
            "srx_refund_request_unique",
            "unique(srx_refund_request_id)",
            "A refund request may create only one native credit note.",
        )
    ]

    @api.model
    def _srx_hospital_refund_origin(self, values):
        original = self.browse(values.get("reversed_entry_id")).exists()
        partner = self.env["res.partner"].browse(values.get("partner_id")).exists()
        hospital = bool(
            values.get("srx_openmrs_patient_uuid")
            or (original and original.srx_openmrs_patient_uuid)
            or (partner and partner.srx_openmrs_patient_uuid)
        )
        return hospital, original

    @api.model_create_multi
    def create(self, values_list):
        if not self.env.su:
            approval_id = self.env.context.get("srx_refund_approval_id")
            approval = self.env["srx.refund.request"].sudo().browse(approval_id).exists()
            for values in values_list:
                if values.get("move_type") != "out_refund":
                    continue
                hospital, original = self._srx_hospital_refund_origin(values)
                if not hospital:
                    continue
                if (
                    self.env.context.get("srx_refund_approval_token")
                    is not _REFUND_APPROVAL_SENTINEL
                    or not approval
                    or approval.state != "approved"
                    or len(original) != 1
                    or approval.invoice_id != original
                    or approval.credit_note_id
                    or values.get("srx_refund_request_id") != approval.id
                ):
                    raise AccessError(
                        _("Hospital credit notes require a separately approved refund request.")
                    )
        return super().create(values_list)

    def write(self, values):
        protected = {
            "move_type",
            "reversed_entry_id",
            "partner_id",
            "srx_openmrs_patient_uuid",
            "srx_refund_request_id",
        }
        if not self.env.su:
            if {
                "move_type",
                "partner_id",
                "srx_openmrs_patient_uuid",
            }.intersection(values):
                partner = self.env["res.partner"].browse(values.get("partner_id"))
                for move in self:
                    target_partner = partner or move.partner_id
                    move_type = values.get("move_type", move.move_type)
                    patient_uuid = values.get(
                        "srx_openmrs_patient_uuid", move.srx_openmrs_patient_uuid
                    )
                    if move_type == "out_invoice" and (
                        patient_uuid or target_partner.srx_openmrs_patient_uuid
                    ):
                        move.invoice_line_ids.filtered(
                            lambda line: line.display_type == "product"
                            and line.discount
                        )._srx_require_valid_discount_lineage()
            approved_context = (
                self.env.context.get("srx_refund_approval_token")
                is _REFUND_APPROVAL_SENTINEL
            )
            if "srx_refund_request_id" in values and not approved_context:
                raise AccessError(
                    _(
                        "A credit note may be linked only by the approved refund workflow."
                    )
                )
            for move in self:
                move_type = values.get("move_type", move.move_type)
                original = self.browse(
                    values.get("reversed_entry_id", move.reversed_entry_id.id)
                ).exists()
                partner = self.env["res.partner"].browse(
                    values.get("partner_id", move.partner_id.id)
                ).exists()
                patient_uuid = values.get(
                    "srx_openmrs_patient_uuid", move.srx_openmrs_patient_uuid
                )
                hospital_refund = move_type == "out_refund" and bool(
                    patient_uuid
                    or (original and original.srx_openmrs_patient_uuid)
                    or (partner and partner.srx_openmrs_patient_uuid)
                )
                linked_request_id = values.get(
                    "srx_refund_request_id", move.srx_refund_request_id.id
                )
                if hospital_refund and not linked_request_id and not approved_context:
                    raise AccessError(
                        _(
                            "Hospital credit notes require a separately approved refund request."
                        )
                    )
                if (
                    protected.intersection(values)
                    and not approved_context
                    and (move.srx_refund_request_id or hospital_refund)
                ):
                    raise AccessError(
                        _("An approved hospital credit note's lineage is immutable.")
                    )
        return super().write(values)


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    srx_discount_request_id = fields.Many2one(
        "srx.discount.request",
        readonly=True,
        copy=False,
        ondelete="restrict",
        index="btree_not_null",
    )

    def _srx_is_hospital_invoice_charge(self):
        self.ensure_one()
        return bool(
            self.move_id.move_type == "out_invoice"
            and (
                self.move_id.srx_openmrs_patient_uuid
                or self.move_id.partner_id.srx_openmrs_patient_uuid
                or self.srx_source_resource_uuid
            )
        )

    def _srx_check_discount_approval(self, discount):
        if self.env.su:
            return
        hospital_lines = self.filtered(
            lambda line: line._srx_is_hospital_invoice_charge()
        )
        if not hospital_lines:
            return
        if self.env.context.get("srx_discount_approval_token") is not _DISCOUNT_APPROVAL_SENTINEL:
            raise AccessError(_("Hospital discounts require the recorded approval workflow."))
        approval = (
            self.env["srx.discount.request"]
            .sudo()
            .browse(self.env.context.get("srx_discount_approval_id"))
            .exists()
        )
        for line in hospital_lines:
            if (
                not approval
                or approval.state != "approved"
                or approval.invoice_line_id != line
                or approval.line_id
                or approval.requested_discount != discount
            ):
                raise AccessError(
                    _("Hospital invoice discounts require a separately approved discount request.")
                )

    def _srx_require_valid_discount_lineage(self):
        for line in self:
            approval = line.srx_discount_request_id
            direct = bool(
                approval
                and approval.invoice_line_id == line
                and not approval.line_id
            )
            sale_line = approval.line_id if approval else self.env["sale.order.line"]
            propagated = bool(
                sale_line
                and sale_line in line.sale_line_ids
                and sale_line.srx_discount_request_id == approval
                and sale_line.product_id == line.product_id
                and sale_line.order_id.partner_id == line.move_id.partner_id
            )
            if (
                not approval
                or approval.state != "approved"
                or approval.requested_discount != line.discount
                or not (direct or propagated)
            ):
                raise AccessError(
                    _("A hospital invoice discount requires its approved request lineage.")
                )

    def _srx_check_refund_line_mutation(self, values):
        protected = {
            "move_id",
            "product_id",
            "product_uom_id",
            "quantity",
            "price_unit",
            "discount",
            "account_id",
            "tax_ids",
            "analytic_distribution",
            "sale_line_ids",
            "srx_source_resource_type",
            "srx_source_resource_uuid",
            "srx_source_resource_version",
            "srx_source_event_id",
        }
        if (
            self.env.su
            or self.env.context.get("srx_refund_approval_token")
            is _REFUND_APPROVAL_SENTINEL
        ):
            return
        for line in self:
            move = self.env["account.move"].browse(
                values.get("move_id", line.move_id.id)
            ).exists()
            source_uuid = values.get(
                "srx_source_resource_uuid", line.srx_source_resource_uuid
            )
            if (
                move.move_type == "out_refund"
                and source_uuid
                and not move.srx_refund_request_id
            ):
                raise AccessError(
                    _(
                        "Clinical credit-note lines require a separately approved refund request."
                    )
                )
        if (
            protected.intersection(values)
            and any(
                line.move_id.srx_refund_request_id and line.display_type == "product"
                for line in self
            )
        ):
            raise AccessError(_("Approved hospital refund lines are immutable."))

    @api.model_create_multi
    def create(self, values_list):
        if (
            not self.env.su
            and any(values.get("srx_discount_request_id") for values in values_list)
            and self.env.context.get("srx_discount_invoice_token")
            is not _DISCOUNT_INVOICE_SENTINEL
        ):
            raise AccessError(
                _("Discount approval lineage may be set only by native invoice creation.")
            )
        if (
            not self.env.su
            and self.env.context.get("srx_refund_approval_token")
            is not _REFUND_APPROVAL_SENTINEL
        ):
            for values in values_list:
                move = self.env["account.move"].browse(
                    values.get("move_id")
                ).exists()
                if (
                    move.srx_refund_request_id
                    and (
                        values.get("display_type") == "product"
                        or values.get("product_id")
                    )
                ):
                    raise AccessError(_("Approved hospital refund lines are immutable."))
                if (
                    move.move_type == "out_refund"
                    and values.get("srx_source_resource_uuid")
                    and not move.srx_refund_request_id
                ):
                    raise AccessError(
                        _(
                            "Clinical credit-note lines require a separately approved refund request."
                        )
                    )
        lines = super().create(values_list)
        if not self.env.su:
            refund_context = (
                self.env.context.get("srx_refund_approval_token")
                is _REFUND_APPROVAL_SENTINEL
            )
            invoice_context = (
                self.env.context.get("srx_discount_invoice_token")
                is _DISCOUNT_INVOICE_SENTINEL
            )
            for line in lines.filtered(
                lambda item: item.display_type == "product"
                and item.discount
                and item._srx_is_hospital_invoice_charge()
            ):
                if refund_context and line.move_id.move_type == "out_refund":
                    continue
                if not invoice_context:
                    raise AccessError(
                        _("Create the hospital invoice line first, then use a discount request.")
                    )
                line._srx_require_valid_discount_lineage()
        return lines

    def write(self, values):
        approval_context = (
            self.env.context.get("srx_discount_approval_token")
            is _DISCOUNT_APPROVAL_SENTINEL
        )
        if "srx_discount_request_id" in values and not approval_context:
            raise AccessError(
                _("Discount approval lineage may be set only by the recorded workflow.")
            )
        if "discount" in values and any(line.discount != values["discount"] for line in self):
            self._srx_check_discount_approval(values["discount"])
        if (
            not self.env.su
            and not approval_context
            and {"move_id", "srx_source_resource_uuid"}.intersection(values)
        ):
            move = self.env["account.move"].browse(values.get("move_id"))
            for line in self.filtered(lambda item: item.discount):
                target_move = move or line.move_id
                source_uuid = values.get(
                    "srx_source_resource_uuid", line.srx_source_resource_uuid
                )
                if target_move.move_type == "out_invoice" and (
                    target_move.srx_openmrs_patient_uuid
                    or target_move.partner_id.srx_openmrs_patient_uuid
                    or source_uuid
                ):
                    line._srx_require_valid_discount_lineage()
        self._srx_check_refund_line_mutation(values)
        return super().write(values)

    def unlink(self):
        if (
            not self.env.su
            and self.env.context.get("srx_refund_approval_token")
            is not _REFUND_APPROVAL_SENTINEL
            and any(
                line.move_id.srx_refund_request_id and line.display_type == "product"
                for line in self
            )
        ):
            raise AccessError(_("Approved hospital refund lines are immutable."))
        return super().unlink()
