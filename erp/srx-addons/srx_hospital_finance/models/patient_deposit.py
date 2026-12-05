from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SrxPatientDeposit(models.Model):
    _name = "srx.patient.deposit"
    _description = "Patient Deposit / Prepayment"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(default="New", copy=False, readonly=True)
    patient_id = fields.Many2one("res.partner", required=True, index=True)
    openmrs_patient_uuid = fields.Char(related="patient_id.srx_openmrs_patient_uuid", store=True, index=True)
    openmrs_visit_uuid = fields.Char(index="btree_not_null", copy=False)
    date = fields.Date(default=fields.Date.context_today, required=True)
    currency_id = fields.Many2one(
        "res.currency", default=lambda self: self.env.company.currency_id, required=True
    )
    amount = fields.Monetary(required=True)
    allocated_amount = fields.Monetary(compute="_compute_allocated", store=True)
    available_amount = fields.Monetary(compute="_compute_allocated", store=True)
    payment_id = fields.Many2one("account.payment", required=True, copy=False)
    allocation_ids = fields.One2many("srx.patient.deposit.allocation", "deposit_id")
    state = fields.Selection(
        [("draft", "Draft"), ("posted", "Posted"), ("closed", "Closed"), ("cancelled", "Cancelled")],
        default="draft",
        required=True,
        tracking=True,
    )

    @api.depends("allocation_ids.amount", "allocation_ids.state", "amount")
    def _compute_allocated(self):
        for deposit in self:
            allocated = sum(deposit.allocation_ids.filtered(lambda item: item.state == "posted").mapped("amount"))
            deposit.allocated_amount = allocated
            deposit.available_amount = deposit.amount - allocated

    @api.constrains("amount")
    def _check_amount(self):
        if any(record.amount <= 0 for record in self):
            raise ValidationError("A patient deposit must be positive.")

    def action_post(self):
        for deposit in self:
            if deposit.payment_id.state != "posted":
                raise ValidationError("Post the linked payment before posting its deposit.")
            deposit.state = "posted"


class SrxPatientDepositAllocation(models.Model):
    _name = "srx.patient.deposit.allocation"
    _description = "Patient Deposit Allocation"

    deposit_id = fields.Many2one("srx.patient.deposit", required=True, ondelete="cascade")
    move_id = fields.Many2one("account.move", required=True, domain=[("move_type", "=", "out_invoice")])
    currency_id = fields.Many2one(related="deposit_id.currency_id")
    amount = fields.Monetary(required=True)
    state = fields.Selection([("draft", "Draft"), ("posted", "Posted"), ("cancelled", "Cancelled")], default="draft")

    @api.constrains("amount", "deposit_id", "state")
    def _check_available(self):
        for allocation in self:
            if allocation.amount <= 0:
                raise ValidationError("A deposit allocation must be positive.")
            other = allocation.deposit_id.allocation_ids.filtered(
                lambda item: item.id != allocation.id and item.state == "posted"
            )
            if allocation.state == "posted" and allocation.amount + sum(other.mapped("amount")) > allocation.deposit_id.amount:
                raise ValidationError("Deposit allocations cannot exceed the deposited amount.")

