from datetime import timedelta

import psycopg2

from odoo import fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import new_test_user, tagged


@tagged("post_install", "-at_install")
class TestOutpatientPaymentCommand(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls, chart_template_ref=None):
        super().setUpClass(chart_template_ref=chart_template_ref)
        cls.cashier = new_test_user(
            cls.env,
            login="srx-opay-cashier",
            groups="base.group_user,srx_hospital_finance.group_srx_billing_cashier",
        )
        cls.other_cashier = new_test_user(
            cls.env,
            login="srx-opay-cashier-2",
            groups="base.group_user,srx_hospital_finance.group_srx_billing_cashier",
        )
        cls.integration_user = new_test_user(
            cls.env,
            login="srx-opay-integration",
            groups=(
                "base.group_user,"
                "srx_hospital_finance.group_srx_clinical_fulfillment_integration"
            ),
        )
        cls.clerk = new_test_user(
            cls.env,
            login="srx-opay-clerk",
            groups="base.group_user",
        )
        cls.finance = new_test_user(
            cls.env,
            login="srx-opay-finance",
            groups="base.group_user,srx_hospital_finance.group_srx_finance_officer",
        )
        cls.partner_a.write(
            {"srx_openmrs_patient_uuid": "b1915f94-fec2-4574-b5e7-542fd564c52f"}
        )
        cls.consultation = cls.env["product.product"].create(
            {
                "name": "Orthopedic consultation",
                "type": "service",
                "sale_ok": True,
                "available_in_pos": True,
                "list_price": 150.0,
                "taxes_id": False,
                "invoice_policy": "order",
            }
        )
        cls.env["ir.model.data"].create(
            {
                "module": "init",
                "name": "f627f41a-1d8c-44c7-a540-760b684f9a86",
                "model": "product.product",
                "res_id": cls.consultation.id,
                "noupdate": True,
            }
        )
        cls.company_data["default_journal_cash"].pos_payment_method_ids.unlink()
        cls.cash_method = cls.env["pos.payment.method"].create(
            {
                "name": "Outpatient Cash",
                "receivable_account_id": cls.company_data["default_account_receivable"].id,
                "journal_id": cls.company_data["default_journal_cash"].id,
                "company_id": cls.env.company.id,
            }
        )
        cls.card_method = cls.env["pos.payment.method"].create(
            {
                "name": "Outpatient Card",
                "journal_id": cls.company_data["default_journal_bank"].id,
                "receivable_account_id": cls.company_data["default_account_receivable"].id,
                "company_id": cls.env.company.id,
            }
        )
        cls.pos_config = cls.env["pos.config"].create(
            {
                "name": "Outpatient Desk",
                "journal_id": cls.env["account.journal"].create(
                    {
                        "type": "general",
                        "name": "Outpatient POS",
                        "code": "OPOS",
                        "company_id": cls.env.company.id,
                    }
                ).id,
                "invoice_journal_id": cls.company_data["default_journal_sale"].id,
                "payment_method_ids": [
                    (4, cls.cash_method.id),
                    (4, cls.card_method.id),
                ],
            }
        )

    def _payload(self, command_id, actor_user_id=False, **overrides):
        payload = {
            "command_id": command_id,
            "resource_uuid": "2a125c1d-c916-4b39-a5fd-cf8b1e83a021",
            "patient_uuid": self.partner_a.srx_openmrs_patient_uuid,
            "visit_uuid": False,
            "orderable_uuid": "f627f41a-1d8c-44c7-a540-760b684f9a86",
            "display": "Orthopedic consultation",
            "quantity": 1.0,
            "company_id": self.env.company.id,
            "actor_user_id": actor_user_id,
        }
        payload.update(overrides)
        return payload

    def _begin_payload(self, command_id, tender="cash", actor_user_id=False, **overrides):
        payload = {
            "command_id": command_id,
            "resource_uuid": "2a125c1d-c916-4b39-a5fd-cf8b1e83a021",
            "patient_uuid": self.partner_a.srx_openmrs_patient_uuid,
            "visit_uuid": False,
            "tender_type": tender,
            "actor_user_id": actor_user_id,
        }
        payload.update(overrides)
        return payload

    def _finalize_payload(
        self,
        command_id,
        tender="cash",
        outcome="confirm",
        reference=False,
        actor_user_id=False,
    ):
        return {
            "command_id": command_id,
            "resource_uuid": "2a125c1d-c916-4b39-a5fd-cf8b1e83a021",
            "patient_uuid": self.partner_a.srx_openmrs_patient_uuid,
            "visit_uuid": False,
            "tender_type": tender,
            "actor_user_id": actor_user_id,
            "external_reference": reference,
            "outcome": outcome,
        }

    def test_contended_charge_locks_retry_with_a_fresh_snapshot(self):
        """HIS-0020 D225: a busy charge lock asks Odoo to retry instead of waiting.

        Waiting kept the repeatable-read snapshot taken before the lock, so the
        waiter missed the charge the holder committed and failed on the visit or
        line uniqueness constraint.
        """
        Attempt = self.env["srx.outpatient.payment.attempt"]
        resource = "7c1f2d4e-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
        for key, lock in (
            ("ServiceRequest:%s" % resource, lambda: Attempt._lock_resource(resource)),
            ("Visit:%s" % resource, lambda: Attempt._srx_serialize("Visit:%s" % resource)),
        ):
            with self.env.registry.cursor() as holder:
                holder.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [key])
                self.env.cr.execute("SET LOCAL statement_timeout = '3s'")
                with self.assertRaises(psycopg2.errors.SerializationFailure):
                    with self.env.cr.savepoint():
                        lock()
                holder.rollback()
        # An uncontended lock is taken without retrying.
        Attempt._lock_resource(resource)

    def test_prepare_rejects_untrusted_users_and_price_tampering(self):
        Payment = self.env["srx.outpatient.payment.attempt"]
        payload = self._payload("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
        with self.assertRaises(AccessError):
            Payment.with_user(self.clerk).srx_prepare_charge(payload)
        with self.assertRaisesRegex(ValidationError, "exact canonical payload"):
            Payment.with_user(self.cashier).srx_prepare_charge(dict(payload, amount=1))
        with self.assertRaises(AccessError):
            Payment.with_user(self.integration_user).srx_prepare_charge(payload)

    def test_unpriced_consultation_is_not_collectable(self):
        self.consultation.list_price = 0.0
        Payment = self.env["srx.outpatient.payment.attempt"].with_user(self.cashier)
        result = Payment.srx_prepare_charge(
            self._payload("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
        )
        self.assertEqual(result["status"], "charge_not_ready")
        self.assertEqual(result["charge_state"], "unpriced")
        self.assertFalse(result["retry_forbidden"])
        self.assertFalse(result["attempt_id"])

    def test_cash_collection_happens_before_any_visit(self):
        self.pos_config.with_user(self.cashier).open_ui()
        command = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
        Payment = self.env["srx.outpatient.payment.attempt"].with_user(self.cashier)
        prepared = Payment.srx_prepare_charge(self._payload(command))
        self.assertEqual(prepared["status"], "prepared")
        self.assertGreater(prepared["remaining"], 0.0)
        order = self.env["sale.order"].browse(prepared["sale_order_id"])
        self.assertFalse(order.srx_openmrs_visit_uuid)
        begun = Payment.srx_begin_payment(self._begin_payload(command))
        self.assertEqual(begun["status"], "initiated")
        paid = Payment.srx_finalize_payment(self._finalize_payload(command))
        self.assertEqual(paid["status"], "succeeded")
        self.assertTrue(paid["retry_forbidden"])
        self.assertTrue(paid["pos_order_id"])
        replayed = Payment.srx_finalize_payment(self._finalize_payload(command))
        self.assertEqual(replayed["pos_order_id"], paid["pos_order_id"])
        self.assertEqual(
            self.env["srx.outpatient.payment.attempt"].search_count(
                [("command_id", "=", command)]
            ),
            1,
        )
        self.assertEqual(order.order_line.srx_charge_state, "billed")
        pos_order = self.env["pos.order"].browse(paid["pos_order_id"])
        self.assertEqual(pos_order.user_id, self.cashier)
        self.assertFalse(pos_order.srx_openmrs_visit_uuid)

    def test_second_cashier_cannot_collect_an_in_progress_charge(self):
        self.pos_config.with_user(self.cashier).open_ui()
        first = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
        second = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"
        First = self.env["srx.outpatient.payment.attempt"].with_user(self.cashier)
        Second = self.env["srx.outpatient.payment.attempt"].with_user(self.other_cashier)
        First.srx_prepare_charge(self._payload(first))
        First.srx_begin_payment(self._begin_payload(first))
        Second.srx_prepare_charge(self._payload(second))
        blocked = Second.srx_begin_payment(self._begin_payload(second))
        self.assertEqual(blocked["status"], "in_progress")
        self.assertEqual(blocked["detail"], "claimed_by_other_cashier")
        self.assertEqual(blocked["command_id"], second)

    def test_missing_pos_session_fails_closed(self):
        command = "ffffffff-ffff-4fff-8fff-ffffffffffff"
        Payment = self.env["srx.outpatient.payment.attempt"].with_user(self.cashier)
        Payment.srx_prepare_charge(self._payload(command))
        begun = Payment.srx_begin_payment(self._begin_payload(command))
        self.assertEqual(begun["status"], "failed_safe_to_retry")
        self.assertEqual(begun["detail"], "pos_session_required")
        self.assertFalse(begun["retry_forbidden"])

    def test_card_timeout_blocks_blind_retry(self):
        command = "11111111-1111-4111-8111-111111111111"
        Payment = self.env["srx.outpatient.payment.attempt"].with_user(self.cashier)
        Payment.srx_prepare_charge(self._payload(command))
        Payment.srx_begin_payment(
            self._begin_payload(command, tender="card_wallet_reference")
        )
        unknown = Payment.srx_finalize_payment(
            self._finalize_payload(
                command,
                tender="card_wallet_reference",
                outcome="unknown",
                reference="TERM-9",
            )
        )
        self.assertEqual(unknown["status"], "outcome_unknown")
        self.assertTrue(unknown["retry_forbidden"])
        replayed = Payment.srx_finalize_payment(
            self._finalize_payload(
                command,
                tender="card_wallet_reference",
                outcome="unknown",
                reference="TERM-9",
            )
        )
        self.assertEqual(replayed["status"], "outcome_unknown")
        self.assertFalse(replayed["pos_order_id"])
        other = "33333333-3333-4333-8333-333333333333"
        Payment.srx_prepare_charge(self._payload(other))
        blocked = Payment.srx_begin_payment(
            self._begin_payload(other, tender="card_wallet_reference")
        )
        self.assertEqual(blocked["status"], "in_progress")
        self.assertTrue(blocked["retry_forbidden"])

    def test_integration_transport_records_the_human_cashier(self):
        self.pos_config.with_user(self.cashier).open_ui()
        command = "22222222-2222-4222-8222-222222222222"
        Payment = self.env["srx.outpatient.payment.attempt"].with_user(
            self.integration_user
        )
        prepared = Payment.srx_prepare_charge(
            self._payload(command, actor_user_id=self.cashier.id)
        )
        self.assertEqual(prepared["actor_id"], self.cashier.id)
        Payment.srx_begin_payment(
            self._begin_payload(command, actor_user_id=self.cashier.id)
        )
        paid = Payment.srx_finalize_payment(
            self._finalize_payload(command, actor_user_id=self.cashier.id)
        )
        self.assertEqual(paid["status"], "succeeded")
        self.assertEqual(
            self.env["pos.order"].browse(paid["pos_order_id"]).user_id, self.cashier
        )

    def test_finalize_without_begin_is_rejected(self):
        Payment = self.env["srx.outpatient.payment.attempt"].with_user(self.cashier)
        Payment.srx_prepare_charge(
            self._payload("44444444-4444-4444-8444-444444444444")
        )
        with self.assertRaisesRegex(ValidationError, "Begin collection"):
            Payment.srx_finalize_payment(
                self._finalize_payload("44444444-4444-4444-8444-444444444444")
            )

    def test_second_command_cannot_collect_after_paid(self):
        self.pos_config.with_user(self.cashier).open_ui()
        first = "55555555-5555-4555-8555-555555555555"
        second = "66666666-6666-4666-8666-666666666666"
        Payment = self.env["srx.outpatient.payment.attempt"].with_user(self.cashier)
        Payment.srx_prepare_charge(self._payload(first))
        Payment.srx_begin_payment(self._begin_payload(first))
        paid = Payment.srx_finalize_payment(self._finalize_payload(first))
        replay = Payment.srx_prepare_charge(self._payload(second))
        self.assertEqual(replay["status"], "succeeded")
        self.assertEqual(replay["pos_order_id"], paid["pos_order_id"])
        self.assertEqual(
            self.env["pos.order"].search_count(
                [("srx_source_resource_uuid", "=", "2a125c1d-c916-4b39-a5fd-cf8b1e83a021")]
            ),
            1,
        )

    def test_expired_claim_releases_for_another_cashier(self):
        self.pos_config.with_user(self.cashier).open_ui()
        first = "77777777-7777-4777-8777-777777777777"
        second = "88888888-8888-4888-8888-888888888888"
        First = self.env["srx.outpatient.payment.attempt"].with_user(self.cashier)
        Second = self.env["srx.outpatient.payment.attempt"].with_user(self.other_cashier)
        First.srx_prepare_charge(self._payload(first))
        First.srx_begin_payment(self._begin_payload(first))
        attempt = self.env["srx.outpatient.payment.attempt"].search(
            [("command_id", "=", first)]
        )
        attempt._workflow().write(
            {"claim_until": fields.Datetime.now() - timedelta(seconds=1)}
        )
        # The second cashier holds its own session on another desk (D172, D222).
        other_desk = self.env["pos.config"].sudo()._srx_ensure_cash_desks(self.pos_config)[0]
        other_desk.with_user(self.other_cashier).open_ui()
        Second.srx_prepare_charge(self._payload(second))
        begun = Second.srx_begin_payment(self._begin_payload(second))
        self.assertEqual(begun["status"], "initiated")
        self.assertEqual(begun["command_id"], second)

    def test_card_confirm_does_not_post_without_provider(self):
        command = "99999999-9999-4999-8999-999999999999"
        Cashier = self.env["srx.outpatient.payment.attempt"].with_user(self.cashier)
        Cashier.srx_prepare_charge(self._payload(command))
        Cashier.srx_begin_payment(
            self._begin_payload(command, tender="card_wallet_reference")
        )
        with self.assertRaisesRegex(ValidationError, "provider-backed"):
            Cashier.srx_finalize_payment(
                self._finalize_payload(
                    command,
                    tender="card_wallet_reference",
                    outcome="confirm",
                    reference="TERM-1",
                )
            )
        unknown = Cashier.srx_finalize_payment(
            self._finalize_payload(
                command,
                tender="card_wallet_reference",
                outcome="unknown",
                reference="TERM-1",
            )
        )
        self.assertEqual(unknown["status"], "outcome_unknown")
        Finance = self.env["srx.outpatient.payment.attempt"].with_user(self.finance)
        with self.assertRaisesRegex(ValidationError, "provider-backed"):
            Finance.srx_finalize_payment(
                self._finalize_payload(
                    command,
                    tender="card_wallet_reference",
                    outcome="confirm",
                    reference="TERM-1",
                    actor_user_id=self.finance.id,
                )
            )

    def test_attempt_rows_are_not_directly_writable(self):
        Payment = self.env["srx.outpatient.payment.attempt"].with_user(self.cashier)
        Payment.srx_prepare_charge(
            self._payload("abababab-abab-4aba-8aba-abababababab")
        )
        attempt = self.env["srx.outpatient.payment.attempt"].search(
            [("command_id", "=", "abababab-abab-4aba-8aba-abababababab")]
        )
        with self.assertRaises(AccessError):
            attempt.with_user(self.cashier).write({"state": "succeeded"})
        with self.assertRaises(AccessError):
            self.env["srx.outpatient.payment.attempt"].with_user(self.cashier).create(
                {
                    "command_id": "cdcdcdcd-cdcd-4cdc-8cdc-cdcdcdcdcdcd",
                    "resource_uuid": "2a125c1d-c916-4b39-a5fd-cf8b1e83a021",
                    "patient_uuid": self.partner_a.srx_openmrs_patient_uuid,
                    "orderable_uuid": "f627f41a-1d8c-44c7-a540-760b684f9a86",
                    "actor_id": self.cashier.id,
                    "company_id": self.env.company.id,
                }
            )

    def test_company_context_and_attempt_visibility_fail_closed(self):
        other_company = self.env["res.company"].create({"name": "Other hospital"})
        Payment = self.env["srx.outpatient.payment.attempt"].with_user(self.cashier)
        command = "dededede-dede-4ded-8ded-dededededede"
        with self.assertRaisesRegex(ValidationError, "SRX_COMPANY_CONTEXT_INTEGRITY"):
            Payment.srx_prepare_charge(
                self._payload(command, company_id=other_company.id)
            )

        hidden = (
            self.env["srx.outpatient.payment.attempt"]
            .sudo()
            ._workflow()
            .create(
                {
                    "command_id": "efefefef-efef-4efe-8efe-efefefefefef",
                    "resource_uuid": "f0f0f0f0-f0f0-4f0f-8f0f-f0f0f0f0f0f0",
                    "patient_uuid": self.partner_a.srx_openmrs_patient_uuid,
                    "orderable_uuid": "f627f41a-1d8c-44c7-a540-760b684f9a86",
                    "company_id": other_company.id,
                    "actor_id": self.cashier.id,
                }
            )
        )
        self.assertFalse(Payment.search([("id", "=", hidden.id)]))

    def _status_payload(self, **item_overrides):
        item = {
            "resource_uuid": "2a125c1d-c916-4b39-a5fd-cf8b1e83a021",
            "patient_uuid": self.partner_a.srx_openmrs_patient_uuid,
            "orderable_uuid": "f627f41a-1d8c-44c7-a540-760b684f9a86",
        }
        item.update(item_overrides)
        return {"items": [item], "company_id": self.env.company.id}

    def test_status_reports_price_then_paid_without_writing(self):
        attempts = self.env["srx.outpatient.payment.attempt"]
        model = attempts.with_user(self.cashier)
        before = attempts.sudo().search_count([])

        unpaid = model.srx_payment_status(self._status_payload())[0]

        self.assertEqual(unpaid["status"], "unpaid")
        self.assertEqual(unpaid["amount"], 150.0)
        self.assertEqual(attempts.sudo().search_count([]), before)
        self.assertFalse(
            self.env["sale.order.line"].search(
                [("srx_source_resource_uuid", "=", "2a125c1d-c916-4b39-a5fd-cf8b1e83a021")]
            )
        )

    def test_status_is_paid_after_collection_and_lists_batches(self):
        self.pos_config.with_user(self.cashier).open_ui()
        model = self.env["srx.outpatient.payment.attempt"].with_user(self.cashier)
        command = "0f9bd1b1-83a5-4f70-8f1c-7d1e0f7c4a11"
        model.srx_prepare_charge(self._payload(command))
        model.srx_begin_payment(self._begin_payload(command))
        model.srx_finalize_payment(self._finalize_payload(command))

        paid = model.srx_payment_status(self._status_payload())[0]

        self.assertEqual(paid["status"], "paid")
        self.assertEqual(paid["amount"], 150.0)

    def test_status_reports_not_ready_for_an_unmapped_orderable(self):
        model = self.env["srx.outpatient.payment.attempt"].with_user(self.cashier)

        result = model.srx_payment_status(
            self._status_payload(orderable_uuid="e0f4f7a4-1f3a-4b0b-9f52-6d7e2c2b9b33")
        )[0]

        self.assertEqual(result["status"], "not_ready")
        self.assertEqual(result["detail"], "product_mapping_absent")

    def test_status_rejects_untrusted_users_and_bad_payloads(self):
        model = self.env["srx.outpatient.payment.attempt"]
        with self.assertRaises(AccessError):
            model.with_user(self.clerk).srx_payment_status(self._status_payload())
        with self.assertRaises(ValidationError):
            model.with_user(self.cashier).srx_payment_status(
                dict(self._status_payload(), extra=1)
            )
        with self.assertRaises(ValidationError):
            model.with_user(self.cashier).srx_payment_status(
                {"items": [], "company_id": self.env.company.id}
            )
