import os
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from odoo.tests.common import TransactionCase


class TestEtaReceipt(TransactionCase):
    def _order(self):
        product = SimpleNamespace(id=17, default_code="SERVICE-17", display_name="Clinical service")
        line = SimpleNamespace(
            product_id=product,
            qty=2,
            price_unit=50,
            price_subtotal_incl=100,
            price_subtotal=90,
        )
        company = SimpleNamespace(id=3, vat="123456789", name="SEKMET Hospital")
        currency = SimpleNamespace(name="EGP")
        return SimpleNamespace(
            id=41,
            company_id=company,
            date_order=datetime(2026, 8, 26, 12, 0, 0),
            pos_reference="POS/41",
            name="Order 41",
            currency_id=currency,
            partner_id=False,
            lines=[line],
            amount_total=100,
            amount_tax=10,
        )

    def test_prepared_identity_and_payload_are_deterministic(self):
        model = self.env["srx.eta.receipt"]
        order = self._order()
        receipt_uuid = model._receipt_uuid(order)
        first = model._build_payload(order, receipt_uuid)
        second = model._build_payload(order, receipt_uuid)

        self.assertEqual(receipt_uuid, model._receipt_uuid(order))
        self.assertEqual(first, second)
        self.assertEqual(model._payload_hash(first), model._payload_hash(second))
        self.assertEqual(first["header"]["uuid"], receipt_uuid)

    def test_transport_is_fail_closed_without_network_activity(self):
        receipt = self.env["srx.eta.receipt"].new(
            {
                "receipt_uuid": "receipt-transport-disabled",
                "payload": {"header": {"uuid": "receipt-transport-disabled"}},
                "payload_hash": "digest",
            }
        )
        with patch.dict(os.environ, {"SRX_ETA_TRANSPORT_ENABLED": "false"}, clear=False):
            with patch("odoo.addons.srx_l10n_eg_ereceipt.models.eta_receipt.requests.post") as post:
                with self.assertRaisesRegex(RuntimeError, "transport is disabled"):
                    receipt._submit()
                post.assert_not_called()

    def test_transport_switch_rejects_ambiguous_values(self):
        model = self.env["srx.eta.receipt"]
        with patch.dict(os.environ, {"SRX_ETA_TRANSPORT_ENABLED": "yes"}, clear=False):
            with self.assertRaisesRegex(RuntimeError, "must be true or false"):
                model._transport_enabled()
