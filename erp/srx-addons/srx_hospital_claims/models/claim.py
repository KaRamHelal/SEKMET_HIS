from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


ANNUAL_RESERVATION_STATES = ("validated", "ready")
ANNUAL_CONSUMPTION_STATES = ("accepted", "partial", "paid")
SUBMITTED_CLAIM_FIELDS = frozenset(
    {
        "claim_identifier",
        "patient_id",
        "openmrs_visit_uuid",
        "coverage_id",
        "authorization_id",
        "service_date",
        "currency_id",
        "line_ids",
    }
)
SUBMITTED_LINE_FIELDS = frozenset(
    {
        "claim_id",
        "product_id",
        "quantity",
        "unit_price",
        "source_resource_type",
        "source_resource_uuid",
    }
)


class AccountMove(models.Model):
    _inherit = "account.move"

    srx_claim_id = fields.Many2one("srx.hospital.claim", copy=False)


class SrxHospitalClaim(models.Model):
    _name = "srx.hospital.claim"
    _description = "Hospital Claim"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "service_date desc, id desc"

    name = fields.Char(default="New", copy=False, readonly=True)
    claim_identifier = fields.Char(required=True, copy=False, index="btree_not_null")
    patient_id = fields.Many2one("res.partner", required=True, index=True)
    openmrs_patient_uuid = fields.Char(related="patient_id.srx_openmrs_patient_uuid", store=True, index=True)
    openmrs_visit_uuid = fields.Char(required=True, index="btree_not_null", copy=False)
    coverage_id = fields.Many2one("srx.patient.coverage", required=True)
    authorization_id = fields.Many2one("srx.prior.authorization")
    invoice_ids = fields.One2many("account.move", "srx_claim_id")
    line_ids = fields.One2many("srx.hospital.claim.line", "claim_id", copy=True)
    service_date = fields.Date(required=True)
    finalized_at = fields.Datetime(copy=False)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("validated", "Validated"),
            ("ready", "Ready"),
            ("accepted", "Accepted"),
            ("partial", "Partially Approved"),
            ("paid", "Paid"),
            ("denied", "Denied"),
            ("appealed", "Appealed"),
            ("cancelled", "Cancelled"),
        ],
        default="draft",
        required=True,
        tracking=True,
        copy=False,
    )
    currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id, required=True)
    claimed_amount = fields.Monetary(compute="_compute_amounts", store=True)
    approved_amount = fields.Monetary(compute="_compute_amounts", store=True)
    paid_amount = fields.Monetary(compute="_compute_amounts", store=True)
    patient_responsibility = fields.Monetary(compute="_compute_amounts", store=True)
    claim_fhir = fields.Json(default=dict, copy=False)
    response_fhir = fields.Json(default=dict, copy=False)
    appeal_ids = fields.One2many("srx.claim.appeal", "claim_id")

    _sql_constraints = [
        ("srx_claim_identifier_unique", "unique(claim_identifier)", "Claim identifiers must be unique.")
    ]

    @api.depends("line_ids.claimed_amount", "line_ids.approved_amount", "line_ids.paid_amount", "line_ids.patient_responsibility")
    def _compute_amounts(self):
        for claim in self:
            claim.claimed_amount = sum(claim.line_ids.mapped("claimed_amount"))
            claim.approved_amount = sum(claim.line_ids.mapped("approved_amount"))
            claim.paid_amount = sum(claim.line_ids.mapped("paid_amount"))
            claim.patient_responsibility = sum(claim.line_ids.mapped("patient_responsibility"))

    def write(self, values):
        if SUBMITTED_CLAIM_FIELDS.intersection(values) and any(
            claim.state != "draft" for claim in self
        ):
            raise ValidationError(
                _("Submitted claim facts cannot be changed after validation.")
            )
        return super().write(values)

    def _annual_benefit_amount(self):
        self.ensure_one()
        if self.state in ANNUAL_RESERVATION_STATES:
            return self.currency_id.round(
                self.claimed_amount - self.patient_responsibility
            )
        if self.state in ANNUAL_CONSUMPTION_STATES:
            return self.currency_id.round(self.approved_amount)
        return 0.0

    def _validate_annual_limit(self):
        Claim = self.env["srx.hospital.claim"]
        ClaimLine = self.env["srx.hospital.claim.line"]
        counted_states = ANNUAL_RESERVATION_STATES + ANNUAL_CONSUMPTION_STATES
        claims_to_check = self.filtered(
            lambda item: item.state in counted_states
        ).sorted(
            key=lambda item: (
                item.coverage_id.plan_id.id,
                item.coverage_id.id,
                item.id,
            )
        )
        for claim in claims_to_check:
            coverage = claim.coverage_id
            plan = coverage._lock_annual_benefit_aggregate()
            if not plan.currency_id:
                raise ValidationError(_("The claim must use the payer plan currency."))
            if plan.currency_id.compare_amounts(plan.annual_limit, 0) == 0:
                continue

            ClaimLine.flush_model(
                [
                    "claim_id",
                    "claimed_amount",
                    "approved_amount",
                    "patient_responsibility",
                ]
            )
            Claim.flush_model(
                [
                    "coverage_id",
                    "service_date",
                    "state",
                    "currency_id",
                    "claimed_amount",
                    "approved_amount",
                    "patient_responsibility",
                ]
            )
            year_start = date(claim.service_date.year, 1, 1)
            year_end = date(claim.service_date.year, 12, 31)
            claims = Claim.search(
                [
                    ("coverage_id", "=", coverage.id),
                    ("service_date", ">=", year_start),
                    ("service_date", "<=", year_end),
                    ("state", "in", counted_states),
                ]
            )
            if any(item.currency_id != plan.currency_id for item in claims):
                raise ValidationError(
                    _(
                        "Claims in an annual benefit aggregate must use the payer plan currency."
                    )
                )
            used = plan.currency_id.round(
                sum(item._annual_benefit_amount() for item in claims)
            )
            if plan.currency_id.compare_amounts(used, plan.annual_limit) > 0:
                raise ValidationError(
                    _(
                        "The annual coverage limit is exceeded for this coverage and service year."
                    )
                )

    @api.constrains("state", "service_date", "coverage_id")
    def _check_annual_limit(self):
        self._validate_annual_limit()

    def action_validate_claim(self):
        for claim in self:
            if claim.state != "draft":
                raise ValidationError(_("Only a draft claim can be validated."))
            if not claim.line_ids:
                raise ValidationError("A claim requires at least one line.")

            coverage = claim.coverage_id
            plan = coverage.plan_id
            plan._validate_financial_configuration()
            coverage._validate_date_range()
            if not plan.active or not coverage.active:
                raise ValidationError(_("The selected coverage is not active."))
            if coverage.patient_id != claim.patient_id:
                raise ValidationError(
                    _("The selected coverage belongs to another patient.")
                )
            if claim.service_date < coverage.valid_from or (
                coverage.valid_to and claim.service_date > coverage.valid_to
            ):
                raise ValidationError(
                    _("The selected coverage is not valid on the service date.")
                )
            if not plan.currency_id or plan.currency_id != claim.currency_id:
                raise ValidationError(_("The claim must use the payer plan currency."))

            if plan.requires_eligibility:
                eligibility = self.env["srx.eligibility.check"].search(
                    [
                        ("coverage_id", "=", coverage.id),
                        ("openmrs_visit_uuid", "=", claim.openmrs_visit_uuid),
                    ],
                    order="request_date desc, id desc",
                    limit=1,
                )
                if (
                    not eligibility
                    or not eligibility.response_date
                    or eligibility.outcome not in ("eligible", "partial")
                ):
                    raise ValidationError(
                        _("This claim requires recorded eligibility for the same visit.")
                    )

            shares = []
            for line in claim.line_ids:
                patient_share = claim.currency_id.round(
                    line.claimed_amount * plan.patient_percent / 100
                )
                shares.append(
                    (
                        line,
                        patient_share,
                        claim.currency_id.round(line.claimed_amount - patient_share),
                    )
                )
            expected_payer_share = claim.currency_id.round(
                sum(payer_share for _line, _patient_share, payer_share in shares)
            )

            if plan.requires_authorization:
                authorization = claim.authorization_id
                if not authorization:
                    raise ValidationError("This payer plan requires prior authorization.")
                if (
                    authorization.coverage_id != coverage
                    or authorization.openmrs_visit_uuid != claim.openmrs_visit_uuid
                ):
                    raise ValidationError(
                        _("Prior authorization must match the claim coverage and visit.")
                    )
                if (
                    authorization.state not in ("approved", "partial")
                    or not (authorization.authorization_identifier or "").strip()
                ):
                    raise ValidationError(_("Prior authorization is not approved."))
                if authorization.currency_id != claim.currency_id:
                    raise ValidationError(
                        _("Prior authorization must use the claim currency.")
                    )
                if authorization.valid_to and authorization.valid_to < claim.service_date:
                    raise ValidationError(
                        _("Prior authorization expired before the service date.")
                    )
                if (
                    claim.currency_id.compare_amounts(authorization.approved_amount, 0) <= 0
                    or claim.currency_id.compare_amounts(
                        authorization.approved_amount, expected_payer_share
                    ) < 0
                ):
                    raise ValidationError(
                        _("Prior authorization does not cover the expected payer share.")
                    )

            for line, patient_share, _payer_share in shares:
                line.patient_responsibility = patient_share
            claim.state = "validated"

    def action_finalize(self):
        for claim in self:
            if claim.state != "validated":
                raise ValidationError("Validate the claim before finalizing it.")
            claim.write(
                {
                    "claim_fhir": claim._build_fhir_claim(),
                    "state": "ready",
                    "finalized_at": fields.Datetime.now(),
                }
            )

    def action_mark_accepted(self):
        for claim in self:
            if claim.state not in ("ready", "partial"):
                raise ValidationError("Only a ready or partially adjudicated claim can be accepted.")
            if claim.approved_amount <= 0:
                raise ValidationError("Record an approved amount before accepting the claim.")
            claim.state = "accepted"

    def action_mark_partial(self):
        for claim in self:
            if claim.state not in ("ready", "accepted"):
                raise ValidationError("Only a ready or accepted claim can be marked partially approved.")
            if claim.approved_amount <= 0 or claim.approved_amount >= claim.claimed_amount:
                raise ValidationError("A partial approval must be greater than zero and below the claimed amount.")
            claim.state = "partial"

    def action_mark_paid(self):
        for claim in self:
            if claim.state not in ("accepted", "partial"):
                raise ValidationError("Accept or partially approve the claim before recording payment.")
            if claim.paid_amount <= 0:
                raise ValidationError("Record a paid amount before marking the claim paid.")
            claim.state = "paid"

    def action_mark_denied(self):
        for claim in self:
            if claim.state not in ("ready", "accepted", "partial"):
                raise ValidationError("Only an adjudicable claim can be denied.")
            claim.state = "denied"

    def action_cancel(self):
        for claim in self:
            if claim.state == "paid":
                raise ValidationError("A paid claim cannot be cancelled.")
            claim.state = "cancelled"

    def _build_fhir_claim(self):
        self.ensure_one()
        insurance = {
            "sequence": 1,
            "focal": True,
            "coverage": {"reference": "Coverage/%s" % self.coverage_id.id},
        }
        if self.authorization_id.authorization_identifier:
            insurance["preAuthRef"] = [self.authorization_id.authorization_identifier]
        return {
            "resourceType": "Claim",
            "id": self.claim_identifier,
            "status": "active",
            "use": "claim",
            "patient": {"identifier": {"system": "urn:openmrs:patient", "value": self.openmrs_patient_uuid}},
            "billablePeriod": {"start": fields.Date.to_string(self.service_date), "end": fields.Date.to_string(self.service_date)},
            "insurance": [insurance],
            "item": [line._to_fhir_item(index + 1) for index, line in enumerate(self.line_ids)],
            "total": {"value": self.claimed_amount, "currency": self.currency_id.name},
        }


class SrxHospitalClaimLine(models.Model):
    _name = "srx.hospital.claim.line"
    _description = "Hospital Claim Line"

    claim_id = fields.Many2one("srx.hospital.claim", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    invoice_line_id = fields.Many2one("account.move.line")
    source_resource_type = fields.Char(copy=False)
    source_resource_uuid = fields.Char(copy=False, index="btree_not_null")
    product_id = fields.Many2one("product.product", required=True)
    quantity = fields.Float(default=1.0, required=True)
    unit_price = fields.Monetary(required=True)
    currency_id = fields.Many2one(related="claim_id.currency_id")
    claimed_amount = fields.Monetary(compute="_compute_claimed", store=True)
    approved_amount = fields.Monetary(copy=False)
    paid_amount = fields.Monetary(copy=False)
    patient_responsibility = fields.Monetary(copy=False)
    adjudication_fhir = fields.Json(default=dict, copy=False)
    denial_code = fields.Char(copy=False)
    denial_reason = fields.Text(copy=False)

    _sql_constraints = [
        (
            "srx_claim_resource_unique",
            "unique(claim_id, source_resource_type, source_resource_uuid)",
            "A clinical resource may occur only once in a claim.",
        )
    ]

    @api.model_create_multi
    def create(self, values_list):
        claim_ids = [
            values.get("claim_id")
            for values in values_list
            if values.get("claim_id")
        ]
        claims = self.env["srx.hospital.claim"].browse(claim_ids)
        if any(claim.state != "draft" for claim in claims):
            raise ValidationError(
                _(
                    "Submitted claim lines cannot be added, moved, changed, or removed after validation."
                )
            )
        return super().create(values_list)

    def write(self, values):
        if SUBMITTED_LINE_FIELDS.intersection(values):
            target_claim = self.env["srx.hospital.claim"].browse(
                values.get("claim_id")
            )
            if any(line.claim_id.state != "draft" for line in self) or (
                target_claim and target_claim.state != "draft"
            ):
                raise ValidationError(
                    _(
                        "Submitted claim lines cannot be added, moved, changed, or removed after validation."
                    )
                )
        return super().write(values)

    def unlink(self):
        if any(line.claim_id.state != "draft" for line in self):
            raise ValidationError(
                _(
                    "Submitted claim lines cannot be added, moved, changed, or removed after validation."
                )
            )
        return super().unlink()

    @api.depends("quantity", "unit_price")
    def _compute_claimed(self):
        for line in self:
            line.claimed_amount = line.quantity * line.unit_price

    @api.constrains(
        "quantity",
        "unit_price",
        "approved_amount",
        "paid_amount",
        "patient_responsibility",
    )
    def _check_adjudication_amounts(self):
        for line in self:
            currency = line.currency_id
            if any(
                currency.compare_amounts(amount, 0) < 0
                for amount in (
                    line.claimed_amount,
                    line.approved_amount,
                    line.paid_amount,
                    line.patient_responsibility,
                )
            ):
                raise ValidationError(_("Claim amounts cannot be negative."))
            if currency.compare_amounts(line.approved_amount, line.claimed_amount) > 0:
                raise ValidationError(
                    _("Approved amount cannot exceed the claimed amount.")
                )
            if currency.compare_amounts(line.paid_amount, line.approved_amount) > 0:
                raise ValidationError(
                    _("Paid amount cannot exceed the approved amount.")
                )
            if currency.compare_amounts(
                line.approved_amount + line.patient_responsibility,
                line.claimed_amount,
            ) > 0:
                raise ValidationError(
                    _("Approved and patient amounts cannot exceed the claimed amount.")
                )
        self.mapped("claim_id")._validate_annual_limit()

    def _to_fhir_item(self, sequence):
        self.ensure_one()
        return {
            "sequence": sequence,
            "productOrService": {"coding": [{"system": "urn:srx:odoo:product", "code": str(self.product_id.id)}], "text": self.product_id.display_name},
            "quantity": {"value": self.quantity},
            "unitPrice": {"value": self.unit_price, "currency": self.currency_id.name},
            "net": {"value": self.claimed_amount, "currency": self.currency_id.name},
            "extension": [{"url": "urn:srx:source-resource", "valueString": "%s/%s" % (self.source_resource_type, self.source_resource_uuid)}],
        }


class SrxClaimAppeal(models.Model):
    _name = "srx.claim.appeal"
    _description = "Claim Appeal"
    _order = "create_date desc, id desc"

    claim_id = fields.Many2one("srx.hospital.claim", required=True, ondelete="cascade", index=True)
    appeal_identifier = fields.Char(required=True, copy=False, index="btree_not_null")
    reason = fields.Text(required=True)
    supporting_information = fields.Json(default=dict, copy=False)
    request_fhir = fields.Json(default=dict, copy=False)
    state = fields.Selection(
        [("draft", "Draft"), ("ready", "Ready"), ("accepted", "Accepted"), ("denied", "Denied")],
        default="draft",
        required=True,
    )
    response_fhir = fields.Json(default=dict, copy=False)

    _sql_constraints = [
        ("srx_appeal_identifier_unique", "unique(appeal_identifier)", "Appeal identifiers must be unique.")
    ]

    def action_finalize(self):
        for appeal in self:
            payload = {
                "resourceType": "CommunicationRequest",
                "id": appeal.appeal_identifier,
                "status": "active",
                "about": [{"reference": "Claim/%s" % appeal.claim_id.claim_identifier}],
                "payload": [{"contentString": appeal.reason}],
            }
            appeal.write({"request_fhir": payload, "state": "ready"})
            appeal.claim_id.state = "appealed"
