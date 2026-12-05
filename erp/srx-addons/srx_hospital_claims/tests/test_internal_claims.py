import hashlib
from datetime import datetime, timedelta, timezone

from odoo import fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user, tagged


class TestInternalClaims(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.patient = cls.env["res.partner"].create(
            {
                "name": "Internal Claims Patient",
                "srx_openmrs_patient_uuid": "patient-claims-test",
            }
        )
        cls.payer = cls.env["res.partner"].create(
            {"name": "Internal Claims Payer", "srx_is_payer": True}
        )
        cls.plan = cls.env["srx.payer.plan"].create(
            {
                "name": "Test Plan",
                "payer_id": cls.payer.id,
                "payer_type": "commercial",
                "external_identifier": "plan-claims-test",
                "requires_eligibility": False,
            }
        )
        cls.coverage = cls.env["srx.patient.coverage"].create(
            {
                "patient_id": cls.patient.id,
                "plan_id": cls.plan.id,
                "member_identifier": "member-claims-test",
                "valid_from": fields.Date.today(),
            }
        )
        cls.product = cls.env["product.product"].create({"name": "Test Clinical Service"})

    def _claim(self, suffix, patient=None, coverage=None):
        claim = self.env["srx.hospital.claim"].create(
            {
                "claim_identifier": "claim-%s" % suffix,
                "patient_id": (patient or self.patient).id,
                "openmrs_visit_uuid": "visit-%s" % suffix,
                "coverage_id": (coverage or self.coverage).id,
                "service_date": fields.Date.today(),
            }
        )
        self.env["srx.hospital.claim.line"].create(
            {
                "claim_id": claim.id,
                "product_id": self.product.id,
                "quantity": 2,
                "unit_price": 50,
            }
        )
        return claim

    def _authorization(self, claim, suffix, **values):
        authorization_values = {
            "coverage_id": claim.coverage_id.id,
            "openmrs_visit_uuid": claim.openmrs_visit_uuid,
            "request_identifier": "authorization-request-%s" % suffix,
            "authorization_identifier": "authorization-%s" % suffix,
            "state": "approved",
            "approved_amount": claim.claimed_amount,
            "currency_id": claim.currency_id.id,
            "valid_to": fields.Date.today() + timedelta(days=1),
        }
        authorization_values.update(values)
        return self.env["srx.prior.authorization"].create(authorization_values)

    def test_plan_and_coverage_reject_invalid_configuration(self):
        invalid_plans = (
            {"coverage_percent": -1, "patient_percent": 101},
            {"coverage_percent": 80, "patient_percent": 30},
            {"annual_limit": -1},
        )
        for index, values in enumerate(invalid_plans):
            with self.assertRaises(ValidationError):
                with self.env.cr.savepoint():
                    self.env["srx.payer.plan"].create(
                        {
                            "name": "Invalid plan %s" % index,
                            "payer_id": self.payer.id,
                            "payer_type": "commercial",
                            **values,
                        }
                    )

        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                self.env["srx.patient.coverage"].create(
                    {
                        "patient_id": self.patient.id,
                        "plan_id": self.plan.id,
                        "member_identifier": "invalid-coverage-dates",
                        "valid_from": fields.Date.today(),
                        "valid_to": fields.Date.today() - timedelta(days=1),
                    }
                )

    def test_validate_requires_exact_active_coverage(self):
        other_patient = self.env["res.partner"].create({"name": "Other patient"})
        wrong_patient_claim = self._claim("wrong-patient", patient=other_patient)
        with self.assertRaises(ValidationError):
            wrong_patient_claim.action_validate_claim()

        self.coverage.active = False
        inactive_claim = self._claim("inactive-coverage")
        with self.assertRaises(ValidationError):
            inactive_claim.action_validate_claim()
        self.coverage.active = True

        expired_coverage = self.env["srx.patient.coverage"].create(
            {
                "patient_id": self.patient.id,
                "plan_id": self.plan.id,
                "member_identifier": "expired-coverage",
                "valid_from": fields.Date.today() - timedelta(days=2),
                "valid_to": fields.Date.today() - timedelta(days=1),
            }
        )
        expired_claim = self._claim("expired-coverage", coverage=expired_coverage)
        with self.assertRaises(ValidationError):
            expired_claim.action_validate_claim()

    def test_validate_requires_recorded_visit_eligibility(self):
        self.plan.requires_eligibility = True
        claim = self._claim("eligibility")
        with self.assertRaises(ValidationError):
            claim.action_validate_claim()

        self.env["srx.eligibility.check"].create(
            {
                "coverage_id": self.coverage.id,
                "openmrs_visit_uuid": "another-visit",
                "request_identifier": "eligibility-wrong-visit",
                "response_date": fields.Datetime.now(),
                "outcome": "eligible",
            }
        )
        with self.assertRaises(ValidationError):
            claim.action_validate_claim()

        eligibility = self.env["srx.eligibility.check"].create(
            {
                "coverage_id": self.coverage.id,
                "openmrs_visit_uuid": claim.openmrs_visit_uuid,
                "request_identifier": "eligibility-exact-visit",
                "outcome": "ineligible",
            }
        )
        with self.assertRaises(ValidationError):
            claim.action_validate_claim()

        eligibility.write(
            {"response_date": fields.Datetime.now(), "outcome": "partial"}
        )
        claim.action_validate_claim()
        self.assertEqual(claim.state, "validated")

    def test_validate_requires_matching_sufficient_authorization(self):
        self.plan.write(
            {
                "coverage_percent": 80,
                "patient_percent": 20,
                "requires_authorization": True,
            }
        )
        claim = self._claim("authorization")
        with self.assertRaises(ValidationError):
            claim.action_validate_claim()

        authorization = self._authorization(
            claim,
            "authorization",
            openmrs_visit_uuid="another-visit",
        )
        claim.authorization_id = authorization
        with self.assertRaises(ValidationError):
            claim.action_validate_claim()

        authorization.write(
            {
                "openmrs_visit_uuid": claim.openmrs_visit_uuid,
                "authorization_identifier": False,
            }
        )
        with self.assertRaises(ValidationError):
            claim.action_validate_claim()

        authorization.write(
            {
                "authorization_identifier": "authorization-authorization",
                "state": "denied",
            }
        )
        with self.assertRaises(ValidationError):
            claim.action_validate_claim()

        authorization.write(
            {
                "state": "approved",
                "valid_to": fields.Date.today() - timedelta(days=1),
            }
        )
        with self.assertRaises(ValidationError):
            claim.action_validate_claim()

        authorization.write(
            {
                "valid_to": fields.Date.today() + timedelta(days=1),
                "approved_amount": 79,
            }
        )
        with self.assertRaises(ValidationError):
            claim.action_validate_claim()

        authorization.approved_amount = 80
        claim.action_validate_claim()
        self.assertEqual(claim.state, "validated")

    def test_validate_sets_native_rounded_copay_and_fhir_pre_auth(self):
        self.plan.write(
            {
                "coverage_percent": 80,
                "patient_percent": 20,
                "requires_authorization": True,
            }
        )
        claim = self._claim("copay")
        claim.line_ids.write({"quantity": 1, "unit_price": 100.03})
        claim.authorization_id = self._authorization(
            claim, "copay", approved_amount=80.02
        )

        claim.action_validate_claim()
        self.assertEqual(claim.line_ids.patient_responsibility, 20.01)
        with self.assertRaises(ValidationError):
            claim.action_validate_claim()

        claim.action_finalize()
        self.assertEqual(
            claim.claim_fhir["insurance"][0]["preAuthRef"],
            ["authorization-copay"],
        )

    def test_claim_line_rejects_impossible_adjudication_amounts(self):
        claim = self._claim("adjudication-bounds")
        line = claim.line_ids
        for values in (
            {"approved_amount": -1},
            {"approved_amount": 101},
            {"approved_amount": 80, "paid_amount": 81},
            {"approved_amount": 90, "patient_responsibility": 20},
        ):
            with self.assertRaises(ValidationError):
                with self.env.cr.savepoint():
                    line.write(values)
            line.invalidate_recordset()

    def test_annual_limit_reserves_consumes_and_releases(self):
        self.plan.annual_limit = 100

        reserved = self._claim("annual-reserved")
        reserved.line_ids.write({"quantity": 1, "unit_price": 60})
        reserved.action_validate_claim()

        blocked = self._claim("annual-blocked")
        blocked.line_ids.write({"quantity": 1, "unit_price": 50})
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                blocked.action_validate_claim()
        blocked.invalidate_recordset()

        reserved.action_cancel()
        blocked.action_validate_claim()
        blocked.action_finalize()
        blocked.line_ids.approved_amount = 50
        blocked.action_mark_accepted()

        remaining = self._claim("annual-remaining")
        remaining.line_ids.write({"quantity": 1, "unit_price": 50})
        remaining.action_validate_claim()

        overflow = self._claim("annual-overflow")
        overflow.line_ids.write({"quantity": 1, "unit_price": 0.01})
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                overflow.action_validate_claim()

    def test_annual_limit_is_per_coverage_and_service_year(self):
        self.plan.annual_limit = 100
        current = self._claim("annual-current")
        current.action_validate_claim()

        other_coverage = self.env["srx.patient.coverage"].create(
            {
                "patient_id": self.patient.id,
                "plan_id": self.plan.id,
                "member_identifier": "member-claims-other-coverage",
                "valid_from": fields.Date.today(),
            }
        )
        other = self._claim("annual-other-coverage", coverage=other_coverage)
        other.action_validate_claim()

        next_year = self._claim("annual-next-year")
        today = fields.Date.today()
        next_year.service_date = today.replace(year=today.year + 1, day=1)
        next_year.action_validate_claim()

        self.plan.annual_limit = 0
        unlimited = self._claim("annual-unlimited")
        unlimited.action_validate_claim()

    def test_validated_claim_freezes_submitted_facts_and_lines(self):
        claim = self._claim("immutable-submission")
        claim.action_validate_claim()
        line = claim.line_ids

        with self.assertRaises(ValidationError):
            claim.service_date = fields.Date.today() + timedelta(days=1)
        with self.assertRaises(ValidationError):
            line.unit_price = 75
        with self.assertRaises(ValidationError):
            self.env["srx.hospital.claim.line"].create(
                {
                    "claim_id": claim.id,
                    "product_id": self.product.id,
                    "quantity": 1,
                    "unit_price": 25,
                }
            )
        with self.assertRaises(ValidationError):
            line.unlink()

        line.approved_amount = 50
        self.assertEqual(line.approved_amount, 50)

    def test_finalize_stores_fhir_without_transport_event(self):
        claim = self._claim("finalize")
        claim.action_validate_claim()
        claim.action_finalize()

        self.assertEqual(claim.state, "ready")
        self.assertTrue(claim.finalized_at)
        self.assertEqual(claim.claim_fhir["resourceType"], "Claim")
        self.assertEqual(claim.claim_fhir["total"]["value"], 100)
        self.assertFalse(
            self.env["srx.integration.outbox"].search(
                [("event_type", "=", "claim.submit"), ("aggregate_id", "=", str(claim.id))]
            )
        )

    def test_manual_adjudication_requires_recorded_amounts(self):
        claim = self._claim("adjudication")
        claim.action_validate_claim()
        claim.action_finalize()
        claim.line_ids.approved_amount = 100
        claim.action_mark_accepted()
        claim.line_ids.paid_amount = 100
        claim.action_mark_paid()

        self.assertEqual(claim.state, "paid")
        self.assertEqual(claim.approved_amount, 100)
        self.assertEqual(claim.paid_amount, 100)

    def test_finalize_appeal_stores_request_without_transport_event(self):
        claim = self._claim("appeal")
        claim.action_validate_claim()
        claim.action_finalize()
        claim.action_mark_denied()
        appeal = self.env["srx.claim.appeal"].create(
            {
                "claim_id": claim.id,
                "appeal_identifier": "appeal-claims-test",
                "reason": "Recorded internal review",
            }
        )

        appeal.action_finalize()

        self.assertEqual(appeal.state, "ready")
        self.assertEqual(claim.state, "appealed")
        self.assertEqual(appeal.request_fhir["resourceType"], "CommunicationRequest")
        self.assertFalse(
            self.env["srx.integration.outbox"].search(
                [("event_type", "=", "claim.appeal"), ("aggregate_id", "=", str(claim.id))]
            )
        )


@tagged("post_install", "-at_install")
class TestBedOccupancyCommerce(AccountTestInvoicingCommon):
    PATIENT_UUID = "33d74b0c-d377-4a9a-b87b-5c60eb7c8a40"
    VISIT_UUID = "40b087f5-e438-459f-9da3-f2ba626dc389"
    ENCOUNTER_UUID = "9ce9f5ea-f607-409a-868e-8ed3db9392fa"
    BED_UUID = "5c1a10d3-05c1-4396-b857-46496504bf77"
    BED_TYPE_UUID = "cf46d106-28df-45aa-a26d-8fa62dd00b75"
    WARD_UUID = "b49f24fe-bda4-4592-a4cf-a6001e85111f"
    ROOM_UUID = "7a110f6f-e1a3-43bd-b031-2024f00cfbea"
    COMPANY_LOCATION_UUID = "f0d5b77b-04dc-4f72-bc14-3f8e36f7b47d"
    ASSIGNMENT_UUID = "eab5963d-cc51-4c51-bba8-85d759f6b982"
    START = datetime(2026, 9, 12, 8, 0, tzinfo=timezone.utc)
    RESPONSE_FIELDS = {
        "disposition",
        "resource_uuid",
        "received_revision",
        "received_digest",
        "stored_revision",
        "stored_digest",
        "occupancy_id",
        "sale_line_id",
        "adjustment_id",
    }

    @classmethod
    def setUpClass(cls, chart_template_ref=None):
        super().setUpClass(chart_template_ref=chart_template_ref)
        cls.day_uom = cls.env.ref("uom.product_uom_day")
        cls.product_a.write(
            {
                "name": "Inpatient Bed Day",
                "type": "service",
                "sale_ok": True,
                "invoice_policy": "order",
                "uom_id": cls.day_uom.id,
                "uom_po_id": cls.day_uom.id,
            }
        )
        cls.pricelist = cls.env["product.pricelist"].create(
            {
                "name": "Bed Tariff",
                "currency_id": cls.env.company.currency_id.id,
            }
        )
        cls.price_rule = cls.env["product.pricelist.item"].create(
            {
                "pricelist_id": cls.pricelist.id,
                "applied_on": "0_product_variant",
                "product_id": cls.product_a.id,
                "compute_price": "fixed",
                "fixed_price": 120.0,
                "date_start": cls.START.replace(tzinfo=None) - timedelta(days=1),
                "date_end": cls.START.replace(tzinfo=None) + timedelta(days=10),
            }
        )
        cls.env["ir.model.data"].create(
            {
                "module": "init",
                "name": cls.BED_TYPE_UUID,
                "model": "product.product",
                "res_id": cls.product_a.id,
                "noupdate": True,
            }
        )
        cls.partner_a.write(
            {
                "srx_openmrs_patient_uuid": cls.PATIENT_UUID,
                "property_product_pricelist": cls.pricelist.id,
            }
        )
        cls.integration = new_test_user(
            cls.env,
            login="srx-occupancy-integration",
            groups=(
                "base.group_user,"
                "srx_hospital_finance.group_srx_clinical_fulfillment_integration"
            ),
        )
        cls.cashier = new_test_user(
            cls.env,
            login="srx-occupancy-cashier",
            groups="base.group_user,srx_hospital_finance.group_srx_billing_cashier",
        )
        cls.finance = new_test_user(
            cls.env,
            login="srx-occupancy-finance",
            groups="base.group_user,srx_hospital_finance.group_srx_finance_officer",
        )

    def setUp(self):
        super().setUp()
        self.env["ir.config_parameter"].sudo().set_param(
            "srx.bed.occupancy.cutover_at",
            fields.Datetime.to_string((self.START - timedelta(days=1)).replace(tzinfo=None)),
        )

    @staticmethod
    def _instant(value):
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    @staticmethod
    def _digest(payload):
        def scalar(value):
            if value is False:
                return "false"
            if value is True:
                return "true"
            return str(value)

        canonical = "".join(
            "%s=%s\n" % (key, scalar(value)) for key, value in payload.items()
        )
        return hashlib.sha256(canonical.encode()).hexdigest()

    def _payload(
        self,
        *,
        assignment_uuid=None,
        bed_type_uuid=None,
        revision=0,
        start=None,
        end=None,
        voided=False,
    ):
        payload = {
            "operation": "upsert",
            "resource_type": "BedPatientAssignment",
            "resource_uuid": assignment_uuid or self.ASSIGNMENT_UUID,
            "revision": revision,
            "patient_uuid": self.PATIENT_UUID,
            "encounter_uuid": self.ENCOUNTER_UUID,
            "visit_uuid": self.VISIT_UUID,
            "bed_uuid": self.BED_UUID,
            "bed_type_uuid": bed_type_uuid or self.BED_TYPE_UUID,
            "ward_location_uuid": self.WARD_UUID,
            "room_location_uuid": self.ROOM_UUID,
            "start_datetime": self._instant(start or self.START),
            "end_datetime": self._instant(end) if end else False,
            "voided": voided,
            "company_location_uuid": self.COMPANY_LOCATION_UUID,
            "company_id": self.env.company.id,
        }
        payload["digest"] = self._digest(payload)
        return payload

    def _tombstone(self, assignment_uuid):
        payload = {
            "operation": "delete",
            "resource_type": "BedPatientAssignment",
            "resource_uuid": assignment_uuid,
        }
        payload["digest"] = self._digest(payload)
        return payload

    def _order(self, responsibility=None, coverage=None):
        self.env["srx.bed.occupancy"]
        return self.env["sale.order"].create(
            {
                "partner_id": self.partner_a.id,
                "company_id": self.env.company.id,
                "srx_openmrs_patient_uuid": self.PATIENT_UUID,
                "srx_openmrs_visit_uuid": self.VISIT_UUID,
                "srx_openmrs_encounter_uuid": self.ENCOUNTER_UUID,
                "srx_billing_responsibility": responsibility,
                "srx_coverage_id": coverage and coverage.id,
            }
        )

    def _apply(self, payload):
        response = (
            self.env["srx.bed.occupancy"]
            .with_user(self.integration)
            .srx_apply_bed_occupancy(payload)
        )
        self.assertEqual(set(response), self.RESPONSE_FIELDS)
        self.assertEqual(response["resource_uuid"], payload["resource_uuid"])
        self.assertEqual(response["received_digest"], payload["digest"])
        return response

    def _post_invoice(self, order):
        if order.state in ("draft", "sent"):
            order.with_user(self.finance).action_confirm()
        invoice = order.with_user(self.finance)._create_invoices()
        invoice.with_user(self.finance).action_post()
        return invoice

    def _refund(self, invoice, quantity):
        invoice_line = invoice.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
            and line.product_id == self.product_a
        )
        request = self.env["srx.refund.request"].with_user(self.cashier).create(
            {
                "invoice_id": invoice.id,
                "reason": "Corrected bed occupancy duration",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "invoice_line_id": invoice_line.id,
                            "quantity": quantity,
                        },
                    )
                ],
            }
        )
        request.action_submit()
        request.with_user(self.finance).action_approve()
        request.credit_note_id.with_user(self.finance).action_post()
        return request.credit_note_id

    def test_occupancy_freezes_native_context_and_prorates_one_line(self):
        self._order("self_pay")
        open_payload = self._payload()
        opened = self._apply(open_payload)
        self.assertEqual(opened["disposition"], "open")
        self.assertFalse(opened["sale_line_id"])

        occupancy = self.env["srx.bed.occupancy"].browse(opened["occupancy_id"])
        self.assertEqual(occupancy.product_id, self.product_a)
        self.assertEqual(occupancy.pricelist_id, self.pricelist)
        self.assertEqual(occupancy.pricelist_item_id, self.price_rule)
        self.assertEqual(occupancy.daily_rate, 120.0)
        self.assertEqual(occupancy.billing_responsibility, "self_pay")
        self.assertEqual(occupancy.patient_percent, 100.0)
        self.assertEqual(occupancy.coverage_percent, 0.0)

        self.price_rule.fixed_price = 999.0
        closed_payload = self._payload(
            revision=1,
            end=self.START + timedelta(hours=36),
        )
        applied = self._apply(closed_payload)
        self.assertEqual(applied["disposition"], "applied")
        self.assertEqual(applied["occupancy_id"], occupancy.id)
        line = occupancy.sale_line_id
        self.assertEqual(applied["sale_line_id"], line.id)
        self.assertEqual(line.product_uom, self.day_uom)
        self.assertEqual(line.product_uom_qty, 1.5)
        self.assertEqual(line.price_unit, 120.0)
        self.assertEqual(line.srx_source_resource_type, "BedPatientAssignment")

        replay = self._apply(closed_payload)
        self.assertEqual(replay["disposition"], "noop")
        self.assertEqual(replay["sale_line_id"], line.id)
        older = self._apply(open_payload)
        self.assertEqual(older["disposition"], "noop_older")

        conflict = dict(closed_payload, end_datetime=self._instant(self.START + timedelta(days=2)))
        conflict["digest"] = self._digest({k: v for k, v in conflict.items() if k != "digest"})
        poisoned = self._apply(conflict)
        self.assertEqual(poisoned["disposition"], "poisoned")
        self.assertEqual(occupancy.state, "poisoned")
        self.assertEqual(occupancy.conflict_digest, conflict["digest"])

    def test_pending_coverage_recovers_without_inference_and_then_freezes(self):
        order = self._order()
        payload = self._payload(end=self.START + timedelta(days=1))
        pending = self._apply(payload)
        self.assertEqual(pending["disposition"], "coverage_pending")
        self.assertFalse(pending["sale_line_id"])

        payer = self.env["res.partner"].create(
            {"name": "Occupancy Payer", "srx_is_payer": True}
        )
        plan = self.env["srx.payer.plan"].create(
            {
                "name": "Occupancy Plan",
                "payer_id": payer.id,
                "payer_type": "commercial",
                "coverage_percent": 80,
                "patient_percent": 20,
                "currency_id": self.pricelist.currency_id.id,
                "requires_eligibility": False,
            }
        )
        coverage = self.env["srx.patient.coverage"].create(
            {
                "patient_id": self.partner_a.id,
                "plan_id": plan.id,
                "member_identifier": "occupancy-member",
                "valid_from": self.START.date(),
            }
        )
        order.write(
            {
                "srx_billing_responsibility": "coverage",
                "srx_coverage_id": coverage.id,
            }
        )
        applied = self._apply(payload)
        self.assertEqual(applied["disposition"], "applied")
        occupancy = self.env["srx.bed.occupancy"].browse(applied["occupancy_id"])
        self.assertEqual(occupancy.coverage_id, coverage)
        self.assertEqual(occupancy.payer_plan_id, plan)
        self.assertEqual(occupancy.payer_id, payer)
        self.assertEqual(occupancy.coverage_percent, 80)
        self.assertEqual(occupancy.patient_percent, 20)
        with self.assertRaises(ValidationError):
            order.write(
                {
                    "srx_billing_responsibility": "self_pay",
                    "srx_coverage_id": False,
                }
            )

        missing_product = self._payload(
            assignment_uuid="597f0305-ed92-483f-b5e6-b4b79d71c5ac",
            bed_type_uuid="54b0991f-77f2-4aa6-92e2-9366cb55bdac",
        )
        unresolved = self._apply(missing_product)
        self.assertEqual(unresolved["disposition"], "mapping_pending")
        self.assertFalse(unresolved["sale_line_id"])

    def test_tombstone_and_unbilled_void_never_invent_a_clinical_delete(self):
        sparse_uuid = "76a3f2cf-03ef-40c9-b607-79f806bc7ae2"
        tombstone = self._apply(self._tombstone(sparse_uuid))
        self.assertEqual(tombstone["disposition"], "poisoned")
        self.assertFalse(tombstone["received_revision"])
        self.assertFalse(tombstone["stored_revision"])
        self.assertFalse(tombstone["stored_digest"])
        self.assertFalse(tombstone["sale_line_id"])

        self._order("self_pay")
        closed = self._payload(end=self.START + timedelta(days=1))
        applied = self._apply(closed)
        line_id = applied["sale_line_id"]
        voided = self._payload(
            revision=1,
            end=self.START + timedelta(days=1),
            voided=True,
        )
        cancelled = self._apply(voided)
        self.assertEqual(cancelled["disposition"], "cancelled")
        self.assertFalse(cancelled["sale_line_id"])
        self.assertFalse(self.env["sale.order.line"].browse(line_id).exists())

    def test_posted_corrections_use_native_invoice_and_approved_credit_lineage(self):
        order = self._order("self_pay")
        two_days = self._payload(end=self.START + timedelta(days=2))
        applied = self._apply(two_days)
        occupancy = self.env["srx.bed.occupancy"].browse(applied["occupancy_id"])
        first_invoice = self._post_invoice(order)

        three_days = self._payload(
            revision=1,
            end=self.START + timedelta(days=3),
        )
        required = self._apply(three_days)
        self.assertEqual(required["disposition"], "reconciliation_required")
        self.assertEqual(occupancy.sale_line_id.product_uom_qty, 2)
        with self.assertRaises(AccessError):
            occupancy.with_user(self.cashier).action_reconcile()

        occupancy.with_user(self.finance).action_reconcile()
        self.assertEqual(occupancy.sale_line_id.product_uom_qty, 3)
        self.assertEqual(occupancy.state, "reconciliation_required")
        supplemental = self._post_invoice(order)
        occupancy.with_user(self.finance).action_reconcile()
        self.assertEqual(occupancy.state, "applied")
        self.assertEqual(occupancy.adjustment_id, supplemental)
        replay = self._apply(three_days)
        self.assertEqual(replay["disposition"], "noop")
        self.assertEqual(replay["adjustment_id"], supplemental.id)

        one_day = self._payload(
            revision=2,
            end=self.START + timedelta(days=1),
        )
        reduced = self._apply(one_day)
        self.assertEqual(reduced["disposition"], "reconciliation_required")
        credit = self._refund(first_invoice, 2)
        occupancy.with_user(self.finance).action_reconcile()
        self.assertEqual(occupancy.state, "applied")
        self.assertEqual(occupancy.sale_line_id.product_uom_qty, 1)
        self.assertEqual(occupancy.adjustment_id, credit)

        voided = self._payload(
            revision=3,
            end=self.START + timedelta(days=1),
            voided=True,
        )
        self.assertEqual(
            self._apply(voided)["disposition"],
            "reconciliation_required",
        )
        final_credit = self._refund(supplemental, 1)
        occupancy.with_user(self.finance).action_reconcile()
        self.assertEqual(occupancy.state, "reversed")
        self.assertEqual(occupancy.adjustment_id, final_credit)
        reversed_response = self._apply(voided)
        self.assertEqual(reversed_response["disposition"], "reversed")
        self.assertEqual(reversed_response["adjustment_id"], final_credit.id)

    def test_cutover_is_set_once_and_clamps_only_billable_duration(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "srx.bed.occupancy.cutover_at",
            fields.Datetime.to_string((self.START + timedelta(hours=12)).replace(tzinfo=None)),
        )
        from odoo.addons.srx_hospital_claims.hooks import ensure_bed_occupancy_cutover

        retained = self.env["ir.config_parameter"].sudo().get_param(
            "srx.bed.occupancy.cutover_at"
        )
        ensure_bed_occupancy_cutover(self.env)
        self.assertEqual(
            self.env["ir.config_parameter"].sudo().get_param(
                "srx.bed.occupancy.cutover_at"
            ),
            retained,
        )

        self._order("self_pay")
        response = self._apply(
            self._payload(end=self.START + timedelta(hours=36))
        )
        occupancy = self.env["srx.bed.occupancy"].browse(response["occupancy_id"])
        self.assertEqual(occupancy.quantity, 1.0)
        self.assertEqual(
            occupancy.effective_start_datetime,
            (self.START + timedelta(hours=12)).replace(tzinfo=None),
        )
