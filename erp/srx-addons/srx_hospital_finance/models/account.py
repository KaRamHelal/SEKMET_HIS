from odoo import fields, models


RESPONSIBILITY = [
    ("self", "Self Pay"),
    ("uhia", "UHIA"),
    ("commercial", "Commercial / Private"),
    ("employer", "Employer / Corporate"),
    ("mixed", "Mixed Split"),
]


class AccountMove(models.Model):
    _inherit = "account.move"

    srx_openmrs_patient_uuid = fields.Char(index="btree_not_null", copy=False)
    srx_openmrs_visit_uuid = fields.Char(index="btree_not_null", copy=False)
    srx_payer_responsibility = fields.Selection(RESPONSIBILITY, default="self", tracking=True)
    srx_payer_id = fields.Many2one("res.partner", domain=[("srx_is_payer", "=", True)])
    srx_doctor_fee_sale_line_id = fields.Many2one(
        "sale.order.line", copy=False, readonly=True, index="btree_not_null", ondelete="restrict"
    )
    srx_doctor_fee_completion_type = fields.Char(copy=False, readonly=True)
    srx_doctor_fee_completion_uuid = fields.Char(copy=False, readonly=True, index="btree_not_null")
    srx_doctor_fee_completion_version = fields.Char(copy=False, readonly=True)
    srx_doctor_fee_completion_digest = fields.Char(copy=False, readonly=True)
    srx_doctor_fee_mode = fields.Selection(
        [("fixed", "Fixed"), ("percentage", "Percentage")], copy=False, readonly=True
    )
    srx_doctor_fee_value = fields.Float(copy=False, readonly=True)
    srx_doctor_fee_base = fields.Monetary(copy=False, readonly=True, currency_field="currency_id")
    srx_doctor_fee_completed_at = fields.Datetime(copy=False, readonly=True)

    _sql_constraints = [
        (
            "srx_doctor_fee_completion_unique",
            "unique(srx_doctor_fee_completion_type, srx_doctor_fee_completion_uuid, srx_doctor_fee_completion_version)",
            "A clinical completion version may create only one doctor fee accrual.",
        )
    ]


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    srx_source_resource_type = fields.Char(copy=False, index=True)
    srx_source_resource_uuid = fields.Char(copy=False, index="btree_not_null")
    srx_source_resource_version = fields.Char(copy=False)
    srx_source_event_id = fields.Char(copy=False, index="btree_not_null")


class AccountPayment(models.Model):
    _inherit = "account.payment"

    srx_openmrs_patient_uuid = fields.Char(index="btree_not_null", copy=False)
    srx_openmrs_visit_uuid = fields.Char(index="btree_not_null", copy=False)
    srx_tender_type = fields.Selection(
        [
            ("cash", "Cash"),
            ("card_wallet_reference", "Card / Wallet Reference"),
            ("bank", "Bank Transfer"),
            ("cheque", "Cheque"),
            ("credit", "Approved Credit"),
        ],
        copy=False,
    )
    srx_external_reference = fields.Char(
        copy=False,
        help="Terminal-neutral reference only. Never store cardholder or card data.",
    )
