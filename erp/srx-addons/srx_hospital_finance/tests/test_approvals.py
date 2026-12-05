from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import new_test_user, tagged


@tagged("post_install", "-at_install")
class TestHospitalFinanceApprovals(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls, chart_template_ref=None):
        super().setUpClass(chart_template_ref=chart_template_ref)
        cls.cashier = new_test_user(
            cls.env,
            login="srx-approval-cashier",
            groups="base.group_user,srx_hospital_finance.group_srx_billing_cashier",
        )
        cls.finance = new_test_user(
            cls.env,
            login="srx-approval-finance",
            groups="base.group_user,srx_hospital_finance.group_srx_finance_officer",
        )
        cls.general_manager = new_test_user(
            cls.env,
            login="srx-approval-general-manager",
            groups="base.group_user,srx_hospital_finance.group_srx_general_manager_approver",
        )
        cls.read_facade_user = new_test_user(
            cls.env,
            login="srx-invoice-read-facade",
            groups=(
                "base.group_user,"
                "srx_hospital_finance.group_srx_financial_read_facade"
            ),
        )
        cls.integration_user = new_test_user(
            cls.env,
            login="srx-approval-clinical-fulfillment-service",
            groups=(
                "base.group_user,"
                "srx_hospital_finance.group_srx_clinical_fulfillment_integration"
            ),
        )
        cls.partner_a.write(
            {
                "srx_openmrs_patient_uuid": "b1915f94-fec2-4574-b5e7-542fd564c52f",
            }
        )
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.partner_a.id,
                "srx_openmrs_patient_uuid": cls.partner_a.srx_openmrs_patient_uuid,
                "srx_openmrs_visit_uuid": "90d3f6eb-9219-479e-8f62-70ea1b16a005",
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.product_a.id,
                            "product_uom_qty": 2,
                            "product_uom": cls.product_a.uom_id.id,
                        },
                    )
                ],
            }
        )

    def _care_package_order(self, amounts, identity, include_package_line=False):
        package = self.env["product.product"].create(
            {
                "name": "Care package %s" % identity,
                "type": "service",
                "invoice_policy": "order",
                "list_price": 100,
            }
        )
        lines = []
        for offset, amount in enumerate(amounts, start=1):
            service = self.env["product.product"].create(
                {
                    "name": "Package service %s-%s" % (identity, offset),
                    "type": "service",
                    "invoice_policy": "order",
                }
            )
            lines.append(
                (
                    0,
                    0,
                    {
                        "product_id": service.id,
                        "product_uom_qty": 1,
                        "product_uom": service.uom_id.id,
                        "price_unit": amount,
                        "srx_source_resource_type": "ServiceRequest",
                        "srx_source_resource_uuid": (
                            "20000000-0000-4000-8000-%012d"
                            % (identity * 10 + offset)
                        ),
                        "srx_package_product_id": package.id,
                    },
                )
            )
        if include_package_line:
            lines.append(
                (
                    0,
                    0,
                    {
                        "product_id": package.id,
                        "product_uom_qty": 1,
                        "product_uom": package.uom_id.id,
                        "price_unit": 100,
                    },
                )
            )
        # Care packages are allocated by a package operator (Finance Officer).
        order = self.env["sale.order"].with_user(self.finance).create(
            {
                "partner_id": self.partner_a.id,
                "srx_openmrs_patient_uuid": self.partner_a.srx_openmrs_patient_uuid,
                "srx_openmrs_visit_uuid": (
                    "10000000-0000-4000-8000-%012d" % identity
                ),
                "order_line": lines,
            }
        )
        return order, package

    def test_care_package_uses_explicit_native_line_amounts_and_snapshot(self):
        order, package = self._care_package_order((60, 40), 1)
        package_lines = order.order_line.filtered("srx_package_product_id")

        self.assertEqual(package_lines.mapped("srx_package_product_id"), package)
        self.assertEqual(package_lines.mapped("srx_package_total"), [100, 100])
        self.assertEqual(sum(package_lines.mapped("price_subtotal")), 100)
        package.lst_price = 150
        self.assertEqual(package_lines.mapped("srx_package_total"), [100, 100])
        with self.assertRaises(AccessError):
            package_lines[:1].with_user(self.finance).write(
                {"srx_package_total": 80}
            )

        order._srx_validate_package_allocations()
        order.with_user(self.finance).action_confirm()
        invoice = order.with_user(self.finance)._create_invoices()
        invoice_lines = invoice.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        )

        self.assertEqual(invoice.amount_untaxed, 100)
        self.assertEqual(invoice_lines.sale_line_ids, package_lines)
        self.assertEqual(
            invoice_lines.sale_line_ids.mapped("srx_package_product_id"), package
        )

    def test_care_package_rejects_incomplete_zero_and_double_charge(self):
        mismatched, _package = self._care_package_order((60, 30), 2)
        with self.assertRaisesRegex(ValidationError, "package total"):
            mismatched.action_confirm()

        zero, _package = self._care_package_order((100, 0), 3)
        with self.assertRaisesRegex(ValidationError, "positive"):
            zero.action_confirm()

        double_charge, _package = self._care_package_order(
            (60, 40), 4, include_package_line=True
        )
        with self.assertRaisesRegex(ValidationError, "cannot also be billed"):
            double_charge.action_confirm()

    def _doctor_fee_line(self, suffix):
        orderable_uuid = "30000000-0000-4000-8000-%012d" % suffix
        request_uuid = "31000000-0000-4000-8000-%012d" % suffix
        visit_uuid = "32000000-0000-4000-8000-%012d" % suffix
        product = self.env["product.product"].create(
            {
                "name": "Doctor fee service %s" % suffix,
                "type": "service",
                "invoice_policy": "order",
                "list_price": 100,
            }
        )
        self._map_request_product(orderable_uuid, product)
        payload = self._clinical_request_payload(
            resource_uuid=request_uuid,
            visit_uuid=visit_uuid,
            orderable_uuid=orderable_uuid,
            source_version=1,
            digest=("%x" % (suffix % 16)) * 64,
            service_location="36000000-0000-4000-8000-000000000001",
        )
        request_model = self.env["srx.clinical.request"].with_user(
            self.integration_user
        )
        self.assertEqual(request_model.srx_apply_clinical_request(payload)["status"], "applied")
        request = self.env["srx.clinical.request"].search(
            [("resource_uuid", "=", request_uuid)]
        )
        return request.sale_order_line_id, request_uuid, visit_uuid

    def _doctor_fee_payload(
        self,
        request_uuid,
        *,
        visit_uuid="32000000-0000-4000-8000-000000000001",
        resource_uuid="33000000-0000-4000-8000-000000000001",
        source_version=3,
        digest="a" * 64,
        operation="complete",
        performer_uuid="34000000-0000-4000-8000-000000000001",
    ):
        payload = {
            "operation": operation,
            "resource_type": "Procedure",
            "resource_uuid": resource_uuid,
        }
        if operation != "delete":
            payload["source_version"] = source_version
        if operation == "complete":
            payload.update(
                {
                    "patient_uuid": self.partner_a.srx_openmrs_patient_uuid,
                    "visit_uuid": visit_uuid,
                    # The encounter of the clinical request that made the line.
                    "encounter_uuid": "5d50f9df-1d9f-4166-bd20-58fb73df5210",
                    "based_on_resource_type": "ServiceRequest",
                    "based_on_resource_uuid": request_uuid,
                    "performer_provider_uuid": performer_uuid,
                    "completed_at": "2026-09-12T01:02:03Z",
                    "company_location_uuid": "36000000-0000-4000-8000-000000000001",
                    "company_id": self.env.company.id,
                }
            )
        payload["digest"] = digest
        return payload

    def _configure_doctor_fee(self, *, mode="fixed", value=20, provider_suffix=1):
        provider_uuid = "34000000-0000-4000-8000-%012d" % provider_suffix
        doctor = self.env["res.partner"].create(
            {
                "name": "Doctor %s" % provider_suffix,
                "srx_openmrs_provider_uuid": provider_uuid,
                "srx_doctor_fee_mode": mode,
                "srx_doctor_fee_value": value,
            }
        )
        journal = self.env["account.journal"].search(
            [("company_id", "=", self.env.company.id), ("type", "=", "general")],
            limit=1,
        )
        # Company doctor-fee configuration is fixture setup, not the subject.
        self.env.company.sudo().write(
            {
                "srx_doctor_fee_expense_account_id": self.company_data[
                    "default_account_expense"
                ].id,
                "srx_doctor_fee_journal_id": journal.id,
            }
        )
        self.env.company.partner_id.tz = "Africa/Cairo"
        return doctor, provider_uuid

    def test_doctor_fee_posts_native_expense_payable_and_reverses_once(self):
        line, request_uuid, visit_uuid = self._doctor_fee_line(1)
        doctor, provider_uuid = self._configure_doctor_fee()
        payload = self._doctor_fee_payload(
            request_uuid, visit_uuid=visit_uuid, performer_uuid=provider_uuid
        )
        Line = line.with_user(self.integration_user)

        accrued = Line.srx_apply_doctor_fee(payload)
        replayed = Line.srx_apply_doctor_fee(payload)
        line.invalidate_recordset()

        self.assertEqual(accrued["disposition"], "accrued")
        self.assertEqual(replayed["disposition"], "noop")
        self.assertEqual(line.sudo().srx_doctor_fee_state, "accrued")
        self.assertEqual(line.sudo().srx_charge_state, "billable")
        move = self.env["account.move"].browse(accrued["accrual_move_id"])
        self.assertEqual(move.state, "posted")
        self.assertEqual(move.partner_id, doctor)
        self.assertEqual(sum(move.line_ids.mapped("debit")), 20)
        self.assertEqual(sum(move.line_ids.mapped("credit")), 20)

        older = dict(payload, source_version=2, digest="d" * 64)
        self.assertEqual(Line.srx_apply_doctor_fee(older)["disposition"], "noop_older")

        second_doctor, second_provider = self._configure_doctor_fee(provider_suffix=3)
        corrected = dict(
            payload,
            source_version=4,
            digest="e" * 64,
            performer_provider_uuid=second_provider,
        )
        corrected_result = Line.srx_apply_doctor_fee(corrected)
        replacement = self.env["account.move"].browse(
            corrected_result["accrual_move_id"]
        )
        self.assertEqual(corrected_result["disposition"], "accrued")
        self.assertEqual(replacement.partner_id, second_doctor)
        self.assertTrue(move.reversal_move_id)

        conflicting = dict(corrected, digest="f" * 64)
        self.assertEqual(
            Line.srx_apply_doctor_fee(conflicting)["disposition"], "poisoned"
        )
        recovered = dict(corrected, source_version=5, digest="0" * 64)
        self.assertEqual(Line.srx_apply_doctor_fee(recovered)["disposition"], "noop")
        self.assertEqual(line.sudo().srx_doctor_fee_state, "accrued")
        self.assertEqual(
            len(line.sudo().srx_doctor_fee_move_ids.filtered(lambda item: not item.reversed_entry_id)),
            2,
        )

        line.order_id.action_confirm()
        invoice = line.order_id._create_invoices()
        invoice.action_post()
        credit_note = invoice._reverse_moves(cancel=False)
        credit_note.action_post()
        replacement.invalidate_recordset()
        self.assertFalse(replacement.reversal_move_id)

        voided = self._doctor_fee_payload(
            request_uuid,
            operation="void",
            source_version=6,
            digest="b" * 64,
        )
        reversed_result = Line.srx_apply_doctor_fee(voided)
        repeated = Line.srx_apply_doctor_fee(voided)
        self.assertEqual(reversed_result["disposition"], "reversed")
        self.assertEqual(repeated["disposition"], "noop")
        self.assertTrue(reversed_result["reversal_move_id"])

    def test_doctor_fee_pending_configuration_retries_only_for_finance(self):
        line, request_uuid, visit_uuid = self._doctor_fee_line(4)
        payload = self._doctor_fee_payload(
            request_uuid,
            visit_uuid=visit_uuid,
            resource_uuid="33000000-0000-4000-8000-000000000004",
            performer_uuid="34000000-0000-4000-8000-000000000004",
        )
        pending = line.with_user(self.integration_user).srx_apply_doctor_fee(payload)
        self.assertEqual(pending["disposition"], "pending")
        self.assertFalse(pending["accrual_move_id"])
        with self.assertRaises(AccessError):
            line.with_user(self.cashier).action_retry_doctor_fee()

        self._configure_doctor_fee(provider_suffix=4)
        self.assertTrue(line.with_user(self.finance).action_retry_doctor_fee())
        self.assertEqual(line.srx_doctor_fee_state, "accrued")
        self.assertEqual(len(line.srx_doctor_fee_move_ids), 1)

    def test_doctor_fee_uses_package_member_subtotal_and_keeps_delete_as_poison(self):
        line, request_uuid, visit_uuid = self._doctor_fee_line(2)
        doctor, provider_uuid = self._configure_doctor_fee(
            mode="percentage", value=10, provider_suffix=2
        )
        package = self.env["product.product"].create(
            {"name": "Doctor fee package", "type": "service", "list_price": 100}
        )
        line.with_user(self.finance).write(
            {"price_unit": 60, "srx_package_product_id": package.id}
        )
        self.env["sale.order.line"].with_user(self.finance).create(
            {
                "order_id": line.order_id.id,
                "product_id": self.product_b.id,
                "product_uom_qty": 1,
                "product_uom": self.product_b.uom_id.id,
                "price_unit": 40,
                "srx_source_resource_type": "ServiceRequest",
                "srx_source_resource_uuid": "37000000-0000-4000-8000-000000000001",
                "srx_package_product_id": package.id,
            }
        )
        payload = self._doctor_fee_payload(
            request_uuid,
            visit_uuid=visit_uuid,
            resource_uuid="33000000-0000-4000-8000-000000000002",
            performer_uuid=provider_uuid,
        )
        result = line.with_user(self.integration_user).srx_apply_doctor_fee(payload)
        move = self.env["account.move"].browse(result["accrual_move_id"])
        self.assertEqual(move.partner_id, doctor)
        self.assertEqual(sum(move.line_ids.mapped("debit")), 6)

        deleted = self._doctor_fee_payload(
            request_uuid,
            visit_uuid=visit_uuid,
            resource_uuid=payload["resource_uuid"],
            operation="delete",
            digest="c" * 64,
        )
        poisoned = line.with_user(self.integration_user).srx_apply_doctor_fee(deleted)
        self.assertEqual(poisoned["disposition"], "poisoned")
        self.assertFalse(poisoned["reversal_move_id"])

    def _map_request_product(self, orderable_uuid, product=None):
        product = product or self.product_a
        return self.env["ir.model.data"].create(
            {
                "module": "init",
                "name": orderable_uuid,
                "model": "product.product",
                "res_id": product.id,
                "noupdate": True,
            }
        )

    def _clinical_request_payload(
        self,
        *,
        resource_uuid="2a125c1d-c916-4b39-a5fd-cf8b1e83a021",
        visit_uuid="e51678e5-31f7-45b2-9201-53366235bde9",
        orderable_uuid="f627f41a-1d8c-44c7-a540-760b684f9a86",
        source_version=1,
        digest="1" * 64,
        action="upsert",
        resource_type="ServiceRequest",
        destination="internal",
        operating_organization_id=False,
        service_location_kind="on-site",
        service_location="5ca1bd5b-0d4c-44d3-8f02-03b151fb10aa",
        replaces_resource_type=False,
        replaces_resource_uuid=False,
    ):
        return {
            "action": action,
            "resource_type": resource_type,
            "resource_uuid": resource_uuid,
            "source_version": source_version,
            "digest": digest,
            "patient_uuid": self.partner_a.srx_openmrs_patient_uuid,
            "visit_uuid": visit_uuid,
            "encounter_uuid": "5d50f9df-1d9f-4166-bd20-58fb73df5210",
            "orderable_uuid": orderable_uuid,
            "display": "Clinical service request",
            "quantity": 1.0,
            "uom_external_id": (
                "uom.product_uom_unit"
                if resource_type == "MedicationRequest"
                else False
            ),
            "fulfillment_destination": destination,
            "operating_organization_id": operating_organization_id,
            "service_location_kind": service_location_kind,
            "service_location": service_location,
            "billing_responsibility": "hospital",
            "specimen_collection_location": False,
            "replaces_resource_type": replaces_resource_type,
            "replaces_resource_uuid": replaces_resource_uuid,
            "company_id": self.env.company.id,
        }

    def test_clinical_request_rpc_rejects_untrusted_or_incomplete_calls(self):
        payload = self._clinical_request_payload()
        Request = self.env["srx.clinical.request"]
        with self.assertRaises(AccessError):
            Request.with_user(self.cashier).srx_apply_clinical_request(payload)
        invalid = dict(payload)
        invalid.pop("digest")
        with self.assertRaisesRegex(ValidationError, "exact canonical payload"):
            Request.with_user(self.integration_user).srx_apply_clinical_request(
                invalid
            )
        self.assertFalse(Request.search([]))

    def test_laboratory_request_with_ciel_orderable_applies(self):
        # D237: CIEL laboratory concepts have OpenMRS UUIDs such as
        # 785AAAA... that are not RFC UUIDs; they are kept exactly.
        ciel = "785AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        payload = self._clinical_request_payload(orderable_uuid=ciel)
        self._map_request_product(ciel)
        Request = self.env["srx.clinical.request"].with_user(
            self.integration_user
        )
        self.assertEqual(
            Request.srx_apply_clinical_request(payload)["status"], "applied"
        )
        request = self.env["srx.clinical.request"].search(
            [("resource_uuid", "=", payload["resource_uuid"])]
        )
        self.assertEqual(request.orderable_uuid, ciel)
        for malformed in ("785AAAA", "785AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAZ"):
            with self.assertRaises(ValidationError):
                Request.srx_apply_clinical_request(
                    self._clinical_request_payload(
                        resource_uuid="7c1d2e3f-4a5b-4c6d-8e7f-901a2b3c4d5e",
                        orderable_uuid=malformed,
                    )
                )

    def test_clinical_request_replay_is_atomic_and_poisoned_on_conflict(self):
        payload = self._clinical_request_payload()
        self._map_request_product(payload["orderable_uuid"])
        Request = self.env["srx.clinical.request"].with_user(
            self.integration_user
        )

        applied = Request.srx_apply_clinical_request(payload)
        replayed = Request.srx_apply_clinical_request(payload)
        older = dict(payload, source_version=0, digest="0" * 64)
        ignored = Request.srx_apply_clinical_request(older)
        conflicting = dict(payload, digest="2" * 64)
        poisoned = Request.srx_apply_clinical_request(conflicting)

        request = self.env["srx.clinical.request"].search(
            [("resource_uuid", "=", payload["resource_uuid"])]
        )
        self.assertEqual(
            set(applied),
            {
                "status",
                "resource_type",
                "resource_uuid",
                "source_version",
                "digest",
                "conflict_digest",
                "state",
                "detail",
            },
        )
        self.assertEqual(applied["status"], "applied")
        self.assertEqual(replayed["status"], "noop")
        self.assertEqual(ignored["status"], "noop_older")
        self.assertEqual(poisoned["status"], "poisoned")
        self.assertEqual(poisoned["conflict_digest"], conflicting["digest"])
        self.assertEqual(request.state, "poisoned")
        self.assertEqual(len(request.sale_order_line_id), 1)
        self.assertEqual(
            request.sale_order_line_id.srx_source_resource_uuid,
            payload["resource_uuid"],
        )
        self.assertFalse(request.purchase_order_line_ids)

        cleared = request.with_user(self.finance).action_reconcile()
        self.assertEqual(cleared["state"], "mapping_pending")
        self.assertEqual(request.conflict_digest, conflicting["digest"])
        self.assertEqual(
            Request.srx_apply_clinical_request(conflicting)["status"], "poisoned"
        )

    def test_pending_mapping_and_unpriced_request_reconcile_without_zero_sale(self):
        payload = self._clinical_request_payload(
            resource_uuid="d91700a2-46bc-4b4f-bf4c-76848d05e522",
            visit_uuid="0cb3283b-72fc-46c7-abff-70ec68027841",
            orderable_uuid="3a83b719-e378-4768-984b-5eb27988a6ce",
        )
        Request = self.env["srx.clinical.request"].with_user(
            self.integration_user
        )

        pending = Request.srx_apply_clinical_request(payload)
        request = self.env["srx.clinical.request"].search(
            [("resource_uuid", "=", payload["resource_uuid"])]
        )
        self.assertEqual(pending["status"], "mapping_pending")
        self.assertFalse(request.sale_order_line_id)

        self.product_a.lst_price = 0
        self._map_request_product(payload["orderable_uuid"])
        unpriced = request.with_user(self.finance).action_reconcile()
        self.assertEqual(unpriced["status"], "unpriced")
        self.assertFalse(request.sale_order_line_id)
        self.assertFalse(
            self.env["sale.order.line"].search(
                [("srx_source_resource_uuid", "=", payload["resource_uuid"])]
            )
        )

        self.product_a.lst_price = 75
        applied = request.with_user(self.finance).action_reconcile()
        self.assertEqual(applied["status"], "applied")
        self.assertEqual(request.state, "provisional")
        self.assertGreater(request.sale_order_line_id.price_unit, 0)

    def test_medication_request_unit_must_be_the_product_unit(self):
        # D229: a dose unit such as milligram never prices 1:1 as packs.
        milligram = self.env["uom.uom"].create(
            {
                "name": "SRX Test Milligram",
                "category_id": self.product_a.uom_id.category_id.id,
                "uom_type": "bigger",
                "factor_inv": 1,
            }
        )
        milligram_uuid = "4c8e6f1a-2b9d-4e3a-8f7c-1d2e3f4a5b6c"
        self.env["ir.model.data"].create(
            {"module": "init", "name": milligram_uuid, "model": "uom.uom", "res_id": milligram.id}
        )
        payload = dict(
            self._clinical_request_payload(
                resource_uuid="6f0e2d4c-8b1a-4c3e-9d5f-7a8b9c0d1e2f",
                visit_uuid="1b2c3d4e-5f6a-4b7c-8d9e-0f1a2b3c4d5e",
                orderable_uuid="7d8e9f0a-1b2c-4d3e-8f4a-5b6c7d8e9f0a",
                resource_type="MedicationRequest",
            ),
            quantity=500.0,
            uom_external_id=f"init.{milligram_uuid}",
        )
        self._map_request_product(payload["orderable_uuid"])
        Request = self.env["srx.clinical.request"].with_user(self.integration_user)

        pending = Request.srx_apply_clinical_request(payload)

        self.assertEqual(pending["status"], "mapping_pending")
        self.assertEqual(pending["detail"], "unit_not_product_unit")
        self.assertFalse(
            self.env["sale.order.line"].search(
                [("srx_source_resource_uuid", "=", payload["resource_uuid"])]
            )
        )

    def test_discontinue_cancel_at_the_same_source_version_cancels(self):
        # A discontinued OpenMRS order leaves the original's FHIR version
        # unchanged; its cancel must cancel the charge, not poison it (D229).
        payload = self._clinical_request_payload(
            resource_uuid="5e8f1a2b-3c4d-4e5f-8a6b-7c8d9e0f1a2b",
            visit_uuid="6f9a2b3c-4d5e-4f6a-9b7c-8d9e0f1a2b3c",
            orderable_uuid="7a0b3c4d-5e6f-4a7b-8c8d-9e0f1a2b3c4d",
            resource_type="MedicationRequest",
        )
        self._map_request_product(payload["orderable_uuid"])
        Request = self.env["srx.clinical.request"].with_user(self.integration_user)
        self.assertEqual(Request.srx_apply_clinical_request(payload)["status"], "applied")

        cancelled = Request.srx_apply_clinical_request(
            dict(payload, action="cancel", digest="9" * 64)
        )

        self.assertEqual(cancelled["status"], "cancelled")
        self.assertFalse(
            self.env["sale.order.line"].search(
                [("srx_source_resource_uuid", "=", payload["resource_uuid"])]
            )
        )

    def test_pharmacist_implies_the_point_of_sale_user(self):
        # D227: each implied group needs its own link command.
        self.assertIn(
            self.env.ref("point_of_sale.group_pos_user"),
            self.env.ref("srx_hospital_finance.group_srx_pharmacist").implied_ids,
        )

    def test_finance_officer_edits_advanced_pricelists(self):
        # D238 amendment 1: finance staff, financial managers and the hospital
        # administrator edit tariff and derived pricelist rules.
        self.assertIn(
            self.env.ref("product.group_sale_pricelist"),
            self.env.ref("srx_hospital_finance.group_srx_finance_officer").implied_ids,
        )

    def test_contracted_service_uses_selected_supplier_and_draft_cancellation(self):
        supplier = self.env["res.partner"].create(
            {"name": "External laboratory", "supplier_rank": 1}
        )
        self.env["product.supplierinfo"].create(
            {
                "partner_id": supplier.id,
                "product_tmpl_id": self.product_a.product_tmpl_id.id,
                "price": 25,
            }
        )
        # Odoo requires the vendor before a service may be purchased automatically.
        self.product_a.write({"type": "service", "service_to_purchase": True})
        payload = self._clinical_request_payload(
            resource_uuid="22420aaf-a612-43b7-8651-aa29e0c39779",
            visit_uuid="283210f3-4e6c-4b97-957b-16ce6d5c47f8",
            orderable_uuid="f297ed25-3980-40d4-94ab-80a45c0d84c5",
            destination="external",
            operating_organization_id=supplier.id,
            service_location_kind="off-site",
            service_location="External laboratory branch",
        )
        self._map_request_product(payload["orderable_uuid"])
        Request = self.env["srx.clinical.request"].with_user(
            self.integration_user
        )

        applied = Request.srx_apply_clinical_request(payload)
        request = self.env["srx.clinical.request"].search(
            [("resource_uuid", "=", payload["resource_uuid"])]
        )
        purchase_line = request.purchase_order_line_ids
        self.assertEqual(purchase_line.order_id.partner_id, supplier)
        self.assertEqual(purchase_line.order_id.state, "draft")
        self.assertEqual(purchase_line.sale_line_id, request.sale_order_line_id)
        self.assertFalse(purchase_line.move_ids)

        cancelled = Request.srx_apply_clinical_request(
            dict(payload, action="cancel", source_version=2, digest="2" * 64)
        )
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertFalse(request.sale_order_line_id)
        self.assertFalse(purchase_line.exists())

    def test_external_goods_use_native_dropship_and_preserve_committed_effects(self):
        supplier = self.env["res.partner"].create(
            {"name": "Medication delivery vendor", "supplier_rank": 1}
        )
        self.product_a.write({"type": "product"})
        self.env["product.supplierinfo"].create(
            {
                "partner_id": supplier.id,
                "product_tmpl_id": self.product_a.product_tmpl_id.id,
                "price": 10,
            }
        )
        payload = self._clinical_request_payload(
            resource_uuid="834f405e-f0ca-43d8-b767-7d00a6388344",
            visit_uuid="881fef52-d66e-4c7d-87c7-7a12477d1151",
            orderable_uuid="9ea0bbfb-1777-455d-a31e-a2f1931b4da8",
            resource_type="MedicationRequest",
            destination="external",
            operating_organization_id=supplier.id,
            service_location_kind="off-site",
            service_location="Patient-selected delivery address",
        )
        self._map_request_product(payload["orderable_uuid"])
        Request = self.env["srx.clinical.request"].with_user(
            self.integration_user
        )

        applied = Request.srx_apply_clinical_request(payload)
        request = self.env["srx.clinical.request"].search(
            [("resource_uuid", "=", payload["resource_uuid"])]
        )
        purchase = request.purchase_order_line_ids.order_id
        self.assertEqual(
            request.sale_order_line_id.route_id,
            self.env.ref("stock_dropshipping.route_drop_shipping"),
        )
        self.assertEqual(purchase.partner_id, supplier)
        self.assertEqual(purchase.dest_address_id, self.partner_a)
        self.assertFalse(purchase.picking_ids)

        purchase.button_confirm()
        blocked = Request.srx_apply_clinical_request(
            dict(payload, action="cancel", source_version=2, digest="2" * 64)
        )
        self.assertEqual(blocked["status"], "reconciliation_required")
        self.assertTrue(request.sale_order_line_id)
        self.assertEqual(purchase.state, "purchase")

    def test_replacement_is_all_or_nothing_when_prior_effect_is_committed(self):
        old_payload = self._clinical_request_payload(
            resource_uuid="b5bd35eb-cb55-49b3-a401-426750990bc4",
            visit_uuid="6968e219-2ac4-4100-a0d8-1b3c97bd61c2",
            orderable_uuid="7eec328d-87af-401f-8abc-48191169d7b5",
        )
        self._map_request_product(old_payload["orderable_uuid"])
        Request = self.env["srx.clinical.request"].with_user(
            self.integration_user
        )
        old = Request.srx_apply_clinical_request(old_payload)
        old_request = self.env["srx.clinical.request"].search(
            [("resource_uuid", "=", old_payload["resource_uuid"])]
        )
        old_request.sale_order_line_id.srx_charge_state = "billable"

        new_payload = self._clinical_request_payload(
            resource_uuid="67b7c048-17fb-4ab9-a8ec-98ec96453489",
            visit_uuid=old_payload["visit_uuid"],
            orderable_uuid=old_payload["orderable_uuid"],
            replaces_resource_type="ServiceRequest",
            replaces_resource_uuid=old_payload["resource_uuid"],
            digest="3" * 64,
        )
        blocked = Request.srx_apply_clinical_request(new_payload)

        self.assertEqual(blocked["status"], "reconciliation_required")
        self.assertEqual(old_request.state, "reconciliation_required")
        self.assertTrue(old_request.sale_order_line_id)
        new_request = self.env["srx.clinical.request"].search(
            [("resource_uuid", "=", new_payload["resource_uuid"])]
        )
        self.assertEqual(new_request.state, "reconciliation_required")
        self.assertEqual(
            new_request.replaces_resource_uuid, old_payload["resource_uuid"]
        )
        self.assertFalse(
            self.env["sale.order.line"].search(
                [("srx_source_resource_uuid", "=", new_payload["resource_uuid"])]
            )
        )

        old_request.sale_order_line_id.srx_charge_state = "provisional"
        recovered = new_request.with_user(self.finance).action_reconcile()
        self.assertEqual(recovered["status"], "applied")
        self.assertEqual(old_request.state, "cancelled")
        self.assertEqual(new_request.state, "provisional")
        self.assertTrue(new_request.sale_order_line_id)

    def test_discount_requires_separate_approval(self):
        line = self.order.order_line
        unrelated_order = self.env["sale.order"].create(
            {
                "partner_id": self.partner_b.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product_a.id,
                            "product_uom_qty": 1,
                            "product_uom": self.product_a.uom_id.id,
                        },
                    )
                ],
            }
        )
        self.assertTrue(self.order.with_user(self.cashier).read(["name"]))
        self.assertTrue(line.with_user(self.cashier).read(["name"]))
        with self.assertRaises(AccessError):
            unrelated_order.with_user(self.cashier).read(["name"])
        with self.assertRaises(AccessError):
            unrelated_order.order_line.with_user(self.cashier).read(["name"])

        manual_order = self.env["sale.order"].with_user(self.cashier).create(
            {
                "partner_id": self.partner_a.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product_a.id,
                            "product_uom_qty": 1,
                            "product_uom": self.product_a.uom_id.id,
                        },
                    )
                ],
            }
        )
        with self.assertRaises(AccessError):
            manual_order.order_line.write({"discount": 5})
        with self.assertRaises(AccessError):
            line.with_user(self.cashier).write({"discount": 10})

        request = self.env["srx.discount.request"].with_user(self.cashier).create(
            {
                "line_id": line.id,
                "requested_discount": 10,
                "reason": "Documented patient policy",
            }
        )
        request.action_submit()
        duplicate_pending = self.env["srx.discount.request"].with_user(
            self.cashier
        ).create(
            {
                "line_id": line.id,
                "requested_discount": 5,
                "reason": "Must wait for the existing submitted request",
            }
        )
        with self.assertRaises(ValidationError):
            duplicate_pending.action_submit()
        request.with_user(self.finance).action_approve()

        self.assertEqual(request.state, "approved")
        self.assertEqual(request.approver_id, self.finance)
        self.assertEqual(line.discount, 10)
        self.assertEqual(line.srx_discount_request_id, request)
        self.order.with_user(self.finance).action_confirm()
        invoice = self.order.with_user(self.finance)._create_invoices()
        invoice_line = invoice.invoice_line_ids.filtered(
            lambda item: item.display_type == "product"
        )
        self.assertEqual(invoice_line.discount, 10)
        self.assertEqual(invoice_line.srx_discount_request_id, request)
        with self.assertRaises(AccessError):
            line.with_user(self.cashier).with_context(
                srx_discount_approval_id=request.id,
                srx_discount_approval_token="client-controlled-value",
            ).write({"discount": 5})
        with self.assertRaises(AccessError):
            request.with_user(self.cashier).with_context(
                srx_discount_transition=True
            ).write({"state": "cancelled"})

    def test_discount_requester_cannot_self_approve(self):
        request = self.env["srx.discount.request"].with_user(self.finance).create(
            {
                "line_id": self.order.order_line.id,
                "requested_discount": 5,
                "reason": "Needs another Finance Officer",
            }
        )
        request.action_submit()
        with self.assertRaises(ValidationError):
            request.action_approve()

    def test_general_manager_approves_discount_without_sales_write_role(self):
        request = self.env["srx.discount.request"].with_user(self.cashier).create(
            {
                "line_id": self.order.order_line.id,
                "requested_discount": 7,
                "reason": "Executive discount decision",
            }
        )
        request.action_submit()
        self.assertFalse(
            self.env["sale.order.line"].with_user(self.general_manager).check_access_rights(
                "write", raise_exception=False
            )
        )
        request.with_user(self.general_manager).action_approve()
        self.assertEqual(request.state, "approved")
        self.assertEqual(request.approver_id, self.general_manager)
        self.assertEqual(self.order.order_line.discount, 7)
        self.assertEqual(self.order.order_line.write_uid, self.general_manager)
        with self.assertRaises(AccessError):
            self.order.order_line.with_user(self.general_manager).write({"price_unit": 1})

    def test_general_manager_cannot_approve_own_discount_request(self):
        both = new_test_user(
            self.env,
            login="srx-approval-executive-requester",
            groups=(
                "base.group_user,srx_hospital_finance.group_srx_billing_cashier,"
                "srx_hospital_finance.group_srx_general_manager_approver"
            ),
        )
        request = self.env["srx.discount.request"].with_user(both).create(
            {
                "line_id": self.order.order_line.id,
                "requested_discount": 5,
                "reason": "A requester cannot decide",
            }
        )
        request.action_submit()
        with self.assertRaises(ValidationError):
            request.action_approve()

    def test_draft_invoice_discount_requires_separate_approval(self):
        invoice = self.init_invoice(
            "out_invoice", partner=self.partner_a, products=self.product_a, post=False
        )
        invoice.srx_openmrs_patient_uuid = self.partner_a.srx_openmrs_patient_uuid
        invoice_line = invoice.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        )
        with self.assertRaises(AccessError):
            invoice_line.with_user(self.cashier).write({"discount": 12})

        request = self.env["srx.discount.request"].with_user(self.cashier).create(
            {
                "invoice_line_id": invoice_line.id,
                "requested_discount": 12,
                "reason": "Approved invoice adjustment",
            }
        )
        request.action_submit()
        request.with_user(self.finance).action_approve()

        self.assertEqual(request.invoice_id, invoice)
        self.assertEqual(invoice_line.discount, 12)

    def test_financial_read_facade_reads_only_customer_invoices_and_lines(self):
        customer_invoice = self.init_invoice(
            "out_invoice", partner=self.partner_a, products=self.product_a, post=False
        )
        vendor_bill = self.init_invoice(
            "in_invoice", partner=self.partner_b, products=self.product_a, post=False
        )
        Move = self.env["account.move"].with_user(self.read_facade_user)
        MoveLine = self.env["account.move.line"].with_user(self.read_facade_user)

        visible_moves = Move.search(
            [("id", "in", [customer_invoice.id, vendor_bill.id])]
        )
        self.assertEqual(visible_moves.ids, customer_invoice.ids)
        self.assertTrue(customer_invoice.with_user(self.read_facade_user).read(["name"]))
        with self.assertRaises(AccessError):
            vendor_bill.with_user(self.read_facade_user).read(["name"])

        customer_line = customer_invoice.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        )
        vendor_line = vendor_bill.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        )
        visible_lines = MoveLine.search(
            [("id", "in", [customer_line.id, vendor_line.id])]
        )
        self.assertEqual(visible_lines.ids, customer_line.ids)
        self.assertTrue(customer_line.with_user(self.read_facade_user).read(["quantity"]))
        with self.assertRaises(AccessError):
            vendor_line.with_user(self.read_facade_user).read(["quantity"])

        with self.assertRaises(AccessError):
            Move.create({"move_type": "out_invoice"})
        with self.assertRaises(AccessError):
            customer_invoice.with_user(self.read_facade_user).write({"ref": "forbidden"})
        with self.assertRaises(AccessError):
            customer_invoice.with_user(self.read_facade_user).unlink()

    def test_partial_refund_approval_creates_linked_native_credit_note(self):
        invoice = self.init_invoice(
            "out_invoice", partner=self.partner_a, products=self.product_a, post=False
        )
        invoice.write(
            {
                "srx_openmrs_patient_uuid": self.partner_a.srx_openmrs_patient_uuid,
                "srx_openmrs_visit_uuid": "2aaf5288-bcc8-4f32-8b8e-27d7601c553f",
            }
        )
        invoice.action_post()
        invoice_line = invoice.invoice_line_ids.filtered(lambda line: line.display_type == "product")
        request = self.env["srx.refund.request"].with_user(self.cashier).create(
            {
                "invoice_id": invoice.id,
                "reason": "Documented partial return",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "invoice_line_id": invoice_line.id,
                            "quantity": invoice_line.quantity / 2,
                        },
                    )
                ],
            }
        )
        request.action_submit()
        request.with_user(self.finance).action_approve()

        self.assertEqual(request.state, "approved")
        self.assertEqual(request.credit_note_id.move_type, "out_refund")
        self.assertEqual(request.credit_note_id.state, "draft")
        self.assertEqual(request.credit_note_id.reversed_entry_id, invoice)
        self.assertEqual(request.credit_note_id.invoice_line_ids.quantity, invoice_line.quantity / 2)
        request.credit_note_id.with_user(self.finance).action_post()
        self.assertEqual(request.credit_note_id.state, "posted")

        with self.assertRaises(AccessError):
            self.env["account.move"].with_user(self.cashier).create(
                {"move_type": "out_refund", "reversed_entry_id": invoice.id}
            )
        unrelated_refund = self.env["account.move"].with_user(self.cashier).create(
            {
                "move_type": "out_refund",
                "partner_id": self.partner_b.id,
                "journal_id": invoice.journal_id.id,
            }
        )
        with self.assertRaises(AccessError):
            unrelated_refund.write({"partner_id": self.partner_a.id})

    def test_general_manager_approves_refund_without_accounting_create_or_post(self):
        invoice = self.init_invoice(
            "out_invoice", partner=self.partner_a, products=self.product_a, post=False
        )
        invoice.srx_openmrs_patient_uuid = self.partner_a.srx_openmrs_patient_uuid
        invoice.action_post()
        invoice_line = invoice.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        )
        request = self.env["srx.refund.request"].with_user(self.cashier).create(
            {
                "invoice_id": invoice.id,
                "reason": "Executive refund decision",
                "line_ids": [(0, 0, {"invoice_line_id": invoice_line.id, "quantity": 1})],
            }
        )
        request.action_submit()
        self.assertFalse(
            self.env["account.move"].with_user(self.general_manager).check_access_rights(
                "create", raise_exception=False
            )
        )
        request.with_user(self.general_manager).action_approve()
        self.assertEqual(request.state, "approved")
        self.assertEqual(request.approver_id, self.general_manager)
        self.assertEqual(request.credit_note_id.state, "draft")
        self.assertEqual(request.credit_note_id.create_uid, self.general_manager)
        with self.assertRaises(AccessError):
            request.with_user(self.general_manager).action_complete()
        with self.assertRaises(AccessError):
            request.credit_note_id.with_user(self.general_manager).action_post()

    def test_posted_invoice_stock_return_schedules_credit_note_review(self):
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.env.company.id)], limit=1
        )
        source_uuid = "4391486e-38b4-46f5-8d31-a23aa5848ef8"
        request_uuid = "3b4542cf-5cd4-4ace-bdab-b8413608f8de"
        dispense_uuid = "81ae09db-d3a4-48d3-9a44-9e0f4cfc32b0"
        source = self.env["stock.location"].srx_configure_openmrs_location(
            source_uuid,
            warehouse.code,
            "Stock/Clinical Return Test",
            "Clinical Return Test",
        )
        source = self.env["stock.location"].browse(source)
        self.product_a.write({"type": "product", "tracking": "none"})
        self.env["stock.quant"]._update_available_quantity(
            self.product_a, source, 10
        )
        line = self.order.order_line
        line.write(
            {
                "srx_source_resource_type": "MedicationRequest",
                "srx_source_resource_uuid": request_uuid,
                "srx_source_resource_version": "1",
                "srx_source_event_id": f"MedicationRequest:{request_uuid}:1",
            }
        )

        dispensed_uuid = "0e7d6c5b-4a39-4827-9615-a4b3c2d1e0f9"
        self._map_request_product(dispensed_uuid)
        Fulfillment = self.env["stock.picking"].with_user(self.integration_user)

        def payload(version, quantity, digest):
            return {
                "resource_type": "MedicationDispense",
                "resource_uuid": dispense_uuid,
                "source_version": version,
                "digest": digest,
                "patient_uuid": self.partner_a.srx_openmrs_patient_uuid,
                "visit_uuid": self.order.srx_openmrs_visit_uuid,
                "request_resource_type": "MedicationRequest",
                "request_resource_uuid": request_uuid,
                "location_uuid": source_uuid,
                "quantity": quantity,
                "uom_external_id": "uom.product_uom_unit",
                "orderable_uuid": dispensed_uuid,
            }

        issue = Fulfillment.srx_apply_clinical_fulfillment(
            payload(1, 1, "6" * 64)
        )
        self.assertEqual(issue["effect_quantity"], 1)
        self.order.action_confirm()
        invoice = self.order._create_invoices()
        invoice.action_post()
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(line.product_uom_qty, 1)

        with self.assertRaisesRegex(
            ValidationError,
            "locked billed order cannot accept additional clinical fulfillment",
        ):
            Fulfillment.srx_apply_clinical_fulfillment(
                payload(2, 2, "7" * 64)
            )
        self.assertFalse(
            self.env["srx.clinical.fulfillment.event"].search(
                [("event_id", "=", f"MedicationDispense:{dispense_uuid}:2")]
            )
        )
        self.assertEqual(
            len(
                line.srx_clinical_picking_ids.filtered(
                    lambda picking: picking.state == "done"
                )
            ),
            1,
        )
        self.assertEqual(line.srx_fulfilled_quantity, 1)
        self.assertEqual(line.product_uom_qty, 1)

        correction = Fulfillment.srx_apply_clinical_fulfillment(
            payload(3, 0, "8" * 64)
        )

        self.assertEqual(correction["effect_quantity"], -1)
        self.assertEqual(correction["fulfilled_quantity"], 0)
        self.assertEqual(line.srx_fulfilled_quantity, 0)
        self.assertEqual(line.product_uom_qty, 1)
        self.assertEqual(invoice.state, "posted")
        self.assertFalse(
            self.env["account.move"].search(
                [("reversed_entry_id", "=", invoice.id)]
            )
        )
        self.assertEqual(
            self.env["stock.quant"]._get_available_quantity(
                self.product_a, source
            ),
            10,
        )

        activity = self.env["mail.activity"].search(
            [
                ("res_model_id", "=", self.env["ir.model"]._get_id("account.move")),
                ("res_id", "=", invoice.id),
                (
                    "activity_type_id",
                    "=",
                    self.env.ref("mail.mail_activity_data_todo").id,
                ),
            ]
        )
        self.assertEqual(len(activity), 1)
        self.assertEqual(
            activity.summary, "Review credit note after clinical stock return"
        )
        self.assertIn(
            activity.user_id,
            self.env.ref("srx_hospital_finance.group_srx_finance_officer").users,
        )
        self.assertIn(correction["event_id"], activity.note)

    def test_refund_requester_cannot_self_approve(self):
        invoice = self.init_invoice(
            "out_invoice", partner=self.partner_a, products=self.product_a, post=False
        )
        invoice.srx_openmrs_patient_uuid = self.partner_a.srx_openmrs_patient_uuid
        invoice.action_post()
        invoice_line = invoice.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        )
        request = self.env["srx.refund.request"].with_user(self.finance).create(
            {
                "invoice_id": invoice.id,
                "reason": "Requires independent Finance Officer approval",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "invoice_line_id": invoice_line.id,
                            "quantity": invoice_line.quantity,
                        },
                    )
                ],
            }
        )
        request.action_submit()
        with self.assertRaises(AccessError):
            request.with_context(srx_refund_transition=True).write(
                {"state": "approved"}
            )
        with self.assertRaises(ValidationError):
            request.action_approve()
