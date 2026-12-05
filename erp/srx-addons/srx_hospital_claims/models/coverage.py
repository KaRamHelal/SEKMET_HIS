from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare


PAYER_TYPES = [
    ("uhia", "UHIA"),
    ("commercial", "Commercial / Private"),
    ("employer", "Employer / Corporate"),
]


class SrxPayerPlan(models.Model):
    _name = "srx.payer.plan"
    _description = "Hospital Payer Plan"

    name = fields.Char(required=True)
    payer_id = fields.Many2one("res.partner", required=True, domain=[("srx_is_payer", "=", True)])
    payer_type = fields.Selection(PAYER_TYPES, required=True)
    external_identifier = fields.Char(copy=False, index=True)
    active = fields.Boolean(default=True)
    coverage_percent = fields.Float(default=100.0)
    patient_percent = fields.Float(default=0.0)
    annual_limit = fields.Monetary()
    currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id)
    requires_eligibility = fields.Boolean(default=True)
    requires_authorization = fields.Boolean()

    _sql_constraints = [
        ("srx_plan_external_unique", "unique(payer_id, external_identifier)", "A payer plan identifier must be unique.")
    ]

    def _validate_financial_configuration(self):
        for plan in self:
            if (
                float_compare(plan.coverage_percent, 0, precision_digits=2) < 0
                or float_compare(plan.coverage_percent, 100, precision_digits=2) > 0
                or float_compare(plan.patient_percent, 0, precision_digits=2) < 0
                or float_compare(plan.patient_percent, 100, precision_digits=2) > 0
            ):
                raise ValidationError(
                    _("Coverage percentages must be between 0 and 100.")
                )
            if float_compare(
                plan.coverage_percent + plan.patient_percent,
                100,
                precision_digits=2,
            ) != 0:
                raise ValidationError(
                    _("Payer and patient percentages must total 100.")
                )
            if plan.annual_limit < 0:
                raise ValidationError(
                    _("The annual coverage limit cannot be negative.")
                )

    @api.constrains("coverage_percent", "patient_percent", "annual_limit")
    def _check_financial_configuration(self):
        self._validate_financial_configuration()


class SrxPatientCoverage(models.Model):
    _name = "srx.patient.coverage"
    _description = "Patient Coverage"
    _order = "valid_from desc, id desc"

    patient_id = fields.Many2one("res.partner", required=True, index=True)
    openmrs_patient_uuid = fields.Char(related="patient_id.srx_openmrs_patient_uuid", store=True, index=True)
    plan_id = fields.Many2one("srx.payer.plan", required=True)
    member_identifier = fields.Char(required=True, copy=False, index=True)
    subscriber_name = fields.Char()
    relationship = fields.Selection(
        [("self", "Self"), ("spouse", "Spouse"), ("child", "Child"), ("other", "Other")],
        default="self",
    )
    valid_from = fields.Date(required=True)
    valid_to = fields.Date()
    active = fields.Boolean(default=True)
    fhir_coverage = fields.Json(default=dict, copy=False)

    _sql_constraints = [
        (
            "srx_coverage_member_unique",
            "unique(plan_id, member_identifier)",
            "A member identifier may occur only once in a payer plan.",
        )
    ]

    def _validate_date_range(self):
        for coverage in self:
            if coverage.valid_to and coverage.valid_to < coverage.valid_from:
                raise ValidationError(_("Coverage cannot end before it starts."))

    @api.constrains("valid_from", "valid_to")
    def _check_date_range(self):
        self._validate_date_range()

    def _lock_annual_benefit_aggregate(self):
        self.ensure_one()
        plan = self.plan_id
        self.env.cr.execute(
            "SELECT id FROM srx_payer_plan WHERE id = %s FOR UPDATE NOWAIT",
            [plan.id],
        )
        self.env.cr.execute(
            "SELECT plan_id FROM srx_patient_coverage WHERE id = %s FOR UPDATE NOWAIT",
            [self.id],
        )
        row = self.env.cr.fetchone()
        if not row or row[0] != plan.id:
            raise ValidationError(
                _("The coverage payer plan changed; retry the claim action.")
            )
        plan.invalidate_recordset(["annual_limit", "currency_id"])
        return plan


class SrxEligibilityCheck(models.Model):
    _name = "srx.eligibility.check"
    _description = "Coverage Eligibility Check"
    _order = "request_date desc, id desc"

    coverage_id = fields.Many2one("srx.patient.coverage", required=True, index=True)
    openmrs_visit_uuid = fields.Char(index="btree_not_null", copy=False)
    request_identifier = fields.Char(required=True, copy=False, index="btree_not_null")
    request_date = fields.Datetime(default=fields.Datetime.now, required=True)
    response_date = fields.Datetime(copy=False)
    outcome = fields.Selection(
        [("pending", "Pending"), ("eligible", "Eligible"), ("ineligible", "Ineligible"), ("partial", "Partial"), ("error", "Error")],
        default="pending",
        required=True,
        copy=False,
    )
    request_fhir = fields.Json(default=dict, copy=False)
    response_fhir = fields.Json(default=dict, copy=False)
    error_message = fields.Text(copy=False)

    _sql_constraints = [
        ("srx_eligibility_request_unique", "unique(request_identifier)", "Eligibility request identifiers must be unique.")
    ]


class SrxPriorAuthorization(models.Model):
    _name = "srx.prior.authorization"
    _description = "Prior Authorization"
    _order = "request_date desc, id desc"

    coverage_id = fields.Many2one("srx.patient.coverage", required=True, index=True)
    openmrs_visit_uuid = fields.Char(required=True, index="btree_not_null", copy=False)
    authorization_identifier = fields.Char(copy=False, index=True)
    request_identifier = fields.Char(required=True, copy=False, index="btree_not_null")
    request_date = fields.Datetime(default=fields.Datetime.now, required=True)
    valid_to = fields.Date()
    state = fields.Selection(
        [("draft", "Draft"), ("submitted", "Submitted"), ("approved", "Approved"), ("partial", "Partially Approved"), ("denied", "Denied"), ("expired", "Expired")],
        default="draft",
        required=True,
        copy=False,
    )
    approved_amount = fields.Monetary()
    currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id)
    request_fhir = fields.Json(default=dict, copy=False)
    response_fhir = fields.Json(default=dict, copy=False)

    _sql_constraints = [
        ("srx_authorization_request_unique", "unique(request_identifier)", "Authorization request identifiers must be unique.")
    ]
