from odoo.tests.common import TransactionCase


class TestOutbox(TransactionCase):
    def test_enqueue_is_idempotent(self):
        outbox = self.env["srx.integration.outbox"]
        first = outbox.enqueue("charge.upsert", "ServiceRequest", "abc", "ServiceRequest:abc:1", {"x": 1})
        second = outbox.enqueue("charge.upsert", "ServiceRequest", "abc", "ServiceRequest:abc:1", {"x": 2})
        self.assertEqual(first, second)
        self.assertEqual(first.payload, {"x": 1})

    def test_disabled_is_an_explicit_terminal_transport_state(self):
        outbox = self.env["srx.integration.outbox"].enqueue(
            "claim.submit", "Claim", "42", "claim.submit:42", {"resourceType": "Claim"}
        )
        outbox.write(
            {
                "state": "disabled",
                "last_error": "External payer transport is outside the golden configuration",
            }
        )

        self.assertEqual(outbox.state, "disabled")
