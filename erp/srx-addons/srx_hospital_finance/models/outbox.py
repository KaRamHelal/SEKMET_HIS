import json

from odoo import api, fields, models


class SrxIntegrationOutbox(models.Model):
    _name = "srx.integration.outbox"
    _description = "SRX Transactional Integration Outbox"
    _order = "create_date, id"

    event_type = fields.Char(required=True, index=True)
    aggregate_type = fields.Char(required=True, index=True)
    aggregate_id = fields.Char(required=True, index=True)
    idempotency_key = fields.Char(required=True, copy=False, index="btree_not_null")
    payload = fields.Json(required=True, default=dict)
    state = fields.Selection(
        [
            ("pending", "Pending"),
            ("processing", "Processing"),
            ("sent", "Sent"),
            ("retry", "Retry"),
            ("dead", "Dead Letter"),
            ("disabled", "Transport Disabled"),
        ],
        default="pending",
        required=True,
        index=True,
        copy=False,
    )
    attempts = fields.Integer(default=0, copy=False)
    next_attempt_at = fields.Datetime(index=True, copy=False)
    last_error = fields.Text(copy=False)
    sent_at = fields.Datetime(copy=False)

    _sql_constraints = [
        (
            "srx_outbox_idempotency_unique",
            "unique(idempotency_key)",
            "An integration event idempotency key may be queued only once.",
        )
    ]

    @api.model
    def enqueue(self, event_type, aggregate_type, aggregate_id, idempotency_key, payload):
        """Queue in the caller's transaction; duplicate delivery is a no-op."""
        existing = self.search([("idempotency_key", "=", idempotency_key)], limit=1)
        if existing:
            return existing
        return self.create(
            {
                "event_type": event_type,
                "aggregate_type": aggregate_type,
                "aggregate_id": str(aggregate_id),
                "idempotency_key": idempotency_key,
                "payload": json.loads(json.dumps(payload, default=str)),
            }
        )
