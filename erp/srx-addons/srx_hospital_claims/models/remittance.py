from odoo import fields, models


class SrxRemittance(models.Model):
    _name = "srx.remittance"
    _description = "Payer Remittance"
    _order = "received_at desc, id desc"

    name = fields.Char(required=True)
    payer_id = fields.Many2one("res.partner", required=True, domain=[("srx_is_payer", "=", True)])
    external_identifier = fields.Char(required=True, copy=False, index="btree_not_null")
    received_at = fields.Datetime(default=fields.Datetime.now, required=True)
    currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id, required=True)
    total_amount = fields.Monetary()
    state = fields.Selection([("received", "Received"), ("posted", "Posted"), ("reconciled", "Reconciled")], default="received")
    fhir_explanation_of_benefit = fields.Json(default=dict, copy=False)
    line_ids = fields.One2many("srx.remittance.line", "remittance_id")

    _sql_constraints = [
        ("srx_remittance_external_unique", "unique(payer_id, external_identifier)", "A payer remittance identifier must be unique.")
    ]


class SrxRemittanceLine(models.Model):
    _name = "srx.remittance.line"
    _description = "Payer Remittance Line"

    remittance_id = fields.Many2one("srx.remittance", required=True, ondelete="cascade")
    claim_id = fields.Many2one("srx.hospital.claim", required=True)
    claim_line_id = fields.Many2one("srx.hospital.claim.line")
    currency_id = fields.Many2one(related="remittance_id.currency_id")
    approved_amount = fields.Monetary()
    paid_amount = fields.Monetary()
    patient_responsibility = fields.Monetary()
    adjustment_code = fields.Char()
    denial_code = fields.Char()
    denial_reason = fields.Text()

