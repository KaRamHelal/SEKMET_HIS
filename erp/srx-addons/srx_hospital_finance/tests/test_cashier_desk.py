from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import new_test_user, tagged


@tagged("post_install", "-at_install")
class TestCashierDesk(AccountTestInvoicingCommon):
    """HIS-0020 D218: O3 cashier commands run native Odoo actions as the conveyed actor."""

    @classmethod
    def setUpClass(cls, chart_template_ref=None):
        super().setUpClass(chart_template_ref=chart_template_ref)
        cls.cashier = new_test_user(
            cls.env,
            login="srx-desk-cashier",
            groups="base.group_user,srx_hospital_finance.group_srx_billing_cashier",
        )
        cls.other_cashier = new_test_user(
            cls.env,
            login="srx-desk-cashier-2",
            groups="base.group_user,srx_hospital_finance.group_srx_billing_cashier",
        )
        cls.finance = new_test_user(
            cls.env,
            login="srx-desk-finance",
            groups="base.group_user,srx_hospital_finance.group_srx_finance_officer",
        )
        cls.clerk = new_test_user(cls.env, login="srx-desk-clerk", groups="base.group_user")
        cls.integration = new_test_user(
            cls.env,
            login="srx-desk-integration",
            groups="base.group_user,srx_hospital_finance.group_srx_clinical_fulfillment_integration",
        )
        cls.patient_uuid = "5d3c6b2e-7f41-4a55-9c3a-0e8f1b2c4d6e"
        cls.partner_a.write({"srx_openmrs_patient_uuid": cls.patient_uuid})
        # One cash payment method per cash journal: replace the company's own.
        cls.company_data["default_journal_cash"].pos_payment_method_ids.unlink()
        cls.cash_method = cls.env["pos.payment.method"].create(
            {
                "name": "Desk Cash",
                "receivable_account_id": cls.company_data["default_account_receivable"].id,
                "journal_id": cls.company_data["default_journal_cash"].id,
                "company_id": cls.env.company.id,
            }
        )
        cls.desk = cls.env["pos.config"].create(
            {
                "name": "Cashier Desk Test",
                "journal_id": cls.env["account.journal"].create(
                    {"type": "general", "name": "Desk POS", "code": "DPOS", "company_id": cls.env.company.id}
                ).id,
                "invoice_journal_id": cls.company_data["default_journal_sale"].id,
                "payment_method_ids": [(4, cls.cash_method.id)],
            }
        )
        cls.service = cls.env["product.product"].create(
            {"name": "Desk consultation", "type": "service", "sale_ok": True, "list_price": 200.0, "taxes_id": False}
        )

    def _as(self, actor, **payload):
        return dict(payload, actor_user_id=actor.id)

    def test_actor_must_be_conveyed_and_cannot_be_impersonated(self):
        Session = self.env["pos.session"]
        with self.assertRaises(AccessError):
            Session.with_user(self.integration).srx_cashier_session_status({"actor_user_id": False})
        with self.assertRaises(AccessError):
            Session.with_user(self.clerk).srx_cashier_session_status({"actor_user_id": self.cashier.id})

    def test_cashier_opens_and_closes_own_session_on_a_free_desk(self):
        Session = self.env["pos.session"].with_user(self.integration)
        status = Session.srx_cashier_session_status(self._as(self.cashier))
        self.assertFalse(status["session"])
        self.assertIn(self.desk.id, [desk["id"] for desk in status["desks"]])
        opened = Session.srx_cashier_session_open(self._as(self.cashier, desk_id=self.desk.id, opening_cash=100.0))
        self.assertEqual((opened["state"], opened["mine"], opened["opening_cash"]), ("opened", True, 100.0))
        with self.assertRaisesRegex(UserError, "already in use"):
            Session.srx_cashier_session_open(self._as(self.other_cashier, desk_id=self.desk.id))
        closed = Session.srx_cashier_session_close(self._as(self.cashier, counted_cash=100.0))
        self.assertEqual(closed["state"], "closed")

    def test_additional_desks_let_two_cashiers_hold_sessions_at_once(self):
        """HIS-0020 D222: each additional desk owns its cash method, idempotently."""
        Config = self.env["pos.config"].sudo()
        desks = Config._srx_ensure_cash_desks(self.desk)
        self.assertEqual(desks.mapped("name"), ["Outpatient Cash Desk 2", "Outpatient Cash Desk 3"])
        methods = desks.payment_method_ids.filtered("is_cash_count")
        self.assertEqual(len(methods), 2)
        self.assertFalse(methods & self.desk.payment_method_ids)
        self.assertEqual(Config._srx_ensure_cash_desks(self.desk), desks)
        self.assertEqual(Config._srx_extra_cash_payment_methods(), methods)
        # Deposits still find the one company cash journal no desk owns.
        deposit = self.env["srx.patient.deposit"].with_user(self.integration).srx_cashier_record_deposit(
            self._as(self.cashier, patient_uuid=self.patient_uuid, amount=50.0)
        )
        self.assertEqual(deposit["state"], "posted")
        Session = self.env["pos.session"].with_user(self.integration)
        first = Session.srx_cashier_session_open(self._as(self.cashier, desk_id=self.desk.id, opening_cash=0.0))
        second = Session.srx_cashier_session_open(self._as(self.other_cashier, desk_id=desks[0].id, opening_cash=0.0))
        self.assertEqual((first["state"], second["state"]), ("opened", "opened"))
        self.assertNotEqual(first["desk_id"], second["desk_id"])

    def test_discount_request_is_submitted_by_cashier_and_decided_only_by_finance(self):
        resource_uuid = "8e2f5a1b-3c4d-4e5f-8a9b-0c1d2e3f4a5b"
        order = self.env["sale.order"].create(
            {
                "partner_id": self.partner_a.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.service.id,
                            "product_uom_qty": 1,
                            "srx_source_resource_type": "ServiceRequest",
                            "srx_source_resource_uuid": resource_uuid,
                        },
                    )
                ],
            }
        )
        Request = self.env["srx.discount.request"].with_user(self.integration)
        row = Request.srx_cashier_request_discount(
            self._as(self.cashier, resource_uuid=resource_uuid, requested_discount=10.0, reason="Hardship")
        )
        self.assertEqual(row["state"], "submitted")
        with self.assertRaises(AccessError):
            Request.srx_cashier_decide_discount(self._as(self.cashier, request_id=row["id"], decision="approve"))
        decided = Request.srx_cashier_decide_discount(self._as(self.finance, request_id=row["id"], decision="approve"))
        self.assertEqual(decided["state"], "approved")
        self.assertEqual(order.order_line.discount, 10.0)
        listed = Request.srx_cashier_discount_requests(self._as(self.finance, patient_uuid=self.patient_uuid))
        self.assertIn(row["id"], [item["id"] for item in listed])

    def test_refund_request_covers_the_whole_posted_invoice(self):
        invoice = self.init_invoice("out_invoice", partner=self.partner_a, amounts=[300.0], post=True)
        Request = self.env["srx.refund.request"].with_user(self.integration)
        row = Request.srx_cashier_request_refund(self._as(self.cashier, invoice_id=invoice.id, reason="Service not given"))
        self.assertEqual((row["state"], row["invoice_id"]), ("submitted", invoice.id))
        self.assertAlmostEqual(row["amount"], 300.0)

    def test_deposit_is_received_through_a_posted_customer_payment(self):
        Deposit = self.env["srx.patient.deposit"].with_user(self.integration)
        row = Deposit.srx_cashier_record_deposit(self._as(self.cashier, patient_uuid=self.patient_uuid, amount=500.0))
        self.assertEqual((row["state"], row["amount"], row["available_amount"]), ("posted", 500.0, 500.0))
        listed = Deposit.srx_cashier_deposits(self._as(self.cashier, patient_uuid=self.patient_uuid))
        self.assertEqual([item["id"] for item in listed], [row["id"]])

    def test_receipt_requires_a_collected_payment(self):
        with self.assertRaisesRegex(UserError, "no collected payment"):
            self.env["srx.outpatient.payment.attempt"].with_user(self.integration).srx_payment_receipt(
                self._as(self.cashier, resource_uuid="1b2c3d4e-5f6a-4b7c-8d9e-0f1a2b3c4d5e")
            )
