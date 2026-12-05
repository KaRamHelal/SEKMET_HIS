import uuid

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResPartner(models.Model):
    _inherit = "res.partner"

    srx_openmrs_patient_uuid = fields.Char(
        string="OpenMRS Patient UUID",
        copy=False,
        index="btree_not_null",
        help="Immutable clinical identity. It must never be reused for another patient.",
    )
    srx_patient_identifier = fields.Char(string="Hospital Patient Identifier", index=True)
    srx_is_payer = fields.Boolean(string="Is a Payer")
    srx_openmrs_provider_uuid = fields.Char(
        string="OpenMRS Provider UUID",
        copy=False,
        index="btree_not_null",
        groups="srx_hospital_finance.group_srx_finance_officer",
    )
    srx_doctor_fee_mode = fields.Selection(
        [("none", "No Fee"), ("fixed", "Fixed"), ("percentage", "Percentage")],
        string="Doctor Fee Rule",
        copy=False,
        groups="srx_hospital_finance.group_srx_finance_officer",
    )
    srx_doctor_fee_value = fields.Float(
        string="Doctor Fee Value",
        copy=False,
        groups="srx_hospital_finance.group_srx_finance_officer",
    )

    _sql_constraints = [
        (
            "srx_openmrs_patient_uuid_unique",
            "unique(srx_openmrs_patient_uuid)",
            "An OpenMRS patient UUID may be linked to only one Odoo partner.",
        ),
        (
            "srx_openmrs_provider_uuid_unique",
            "unique(srx_openmrs_provider_uuid)",
            "An OpenMRS Provider UUID may be linked to only one Odoo partner.",
        ),
    ]

    @api.constrains(
        "srx_openmrs_provider_uuid", "srx_doctor_fee_mode", "srx_doctor_fee_value"
    )
    def _check_srx_doctor_fee_rule(self):
        for partner in self:
            if partner.srx_openmrs_provider_uuid:
                try:
                    canonical = str(uuid.UUID(partner.srx_openmrs_provider_uuid))
                except (ValueError, TypeError, AttributeError) as error:
                    raise ValidationError(_("Provider identity must be a canonical UUID.")) from error
                if canonical != partner.srx_openmrs_provider_uuid:
                    raise ValidationError(_("Provider identity must be a canonical UUID."))
            mode = partner.srx_doctor_fee_mode
            value = partner.srx_doctor_fee_value
            if not mode and value:
                raise ValidationError(_("A doctor fee value requires an explicit rule."))
            if mode == "none" and value:
                raise ValidationError(_("A no-fee doctor rule cannot carry a value."))
            if mode in ("fixed", "percentage") and value <= 0:
                raise ValidationError(_("A doctor fee value must be positive."))
            if mode == "percentage" and value > 100:
                raise ValidationError(_("A doctor fee percentage cannot exceed 100."))


class ResCompany(models.Model):
    _inherit = "res.company"

    srx_doctor_fee_expense_account_id = fields.Many2one(
        "account.account",
        string="Doctor Fee Expense Account",
        check_company=True,
        groups="srx_hospital_finance.group_srx_finance_officer",
        domain=(
            "[('account_type', 'in', "
            "('expense', 'expense_depreciation', 'expense_direct_cost')), "
            "('deprecated', '=', False), ('company_id', '=', id)]"
        ),
    )
    srx_doctor_fee_journal_id = fields.Many2one(
        "account.journal",
        string="Doctor Fee Journal",
        check_company=True,
        groups="srx_hospital_finance.group_srx_finance_officer",
        domain="[('type', '=', 'general'), ('active', '=', True), ('company_id', '=', id)]",
    )
