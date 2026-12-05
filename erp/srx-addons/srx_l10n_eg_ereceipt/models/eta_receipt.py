import base64
import hashlib
import json
import logging
import os
import uuid

import requests

from odoo import api, fields, models


_logger = logging.getLogger(__name__)


class SrxEtaReceipt(models.Model):
    _name = "srx.eta.receipt"
    _description = "Egypt ETA Electronic Receipt"
    _order = "create_date desc, id desc"

    receipt_uuid = fields.Char(required=True, copy=False, index="btree_not_null")
    pos_order_id = fields.Many2one("pos.order", required=True, ondelete="restrict", index=True)
    company_id = fields.Many2one(related="pos_order_id.company_id", store=True)
    payload = fields.Json(required=True, default=dict, copy=False)
    payload_hash = fields.Char(required=True, copy=False, index=True)
    state = fields.Selection(
        [
            ("prepared", "Prepared"),
            ("submitted", "Submitted"),
            ("valid", "Valid"),
            ("invalid", "Invalid"),
            ("cancelled", "Cancelled"),
            ("retry", "Retry"),
        ],
        default="prepared",
        required=True,
        index=True,
        copy=False,
    )
    submission_id = fields.Char(copy=False, index=True)
    eta_response = fields.Json(default=dict, copy=False)
    attempts = fields.Integer(default=0, copy=False)
    next_attempt_at = fields.Datetime(index=True, copy=False)
    last_error = fields.Text(copy=False)

    _sql_constraints = [
        ("srx_eta_receipt_uuid_unique", "unique(receipt_uuid)", "ETA receipt UUIDs must be unique."),
        ("srx_eta_pos_order_unique", "unique(pos_order_id)", "A POS order may produce only one ETA receipt."),
    ]

    @api.model
    def prepare_from_pos(self, order):
        existing = self.search([("pos_order_id", "=", order.id)], limit=1)
        if existing:
            return existing
        receipt_uuid = self._receipt_uuid(order)
        payload = self._build_payload(order, receipt_uuid)
        return self.create(
            {
                "receipt_uuid": receipt_uuid,
                "pos_order_id": order.id,
                "payload": payload,
                "payload_hash": self._payload_hash(payload),
                "state": "prepared",
            }
        )

    @api.model
    def _receipt_uuid(self, order):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, "srx:pos:%s:%s" % (order.company_id.id, order.id)))

    @api.model
    def _payload_hash(self, payload):
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def action_export_payload(self):
        self.ensure_one()
        content = json.dumps(self.payload, sort_keys=True, ensure_ascii=False, indent=2).encode("utf-8")
        attachment = self.env["ir.attachment"].create(
            {
                "name": "%s.json" % self.receipt_uuid,
                "type": "binary",
                "datas": base64.b64encode(content),
                "mimetype": "application/json",
                "res_model": self._name,
                "res_id": self.id,
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }

    @api.model
    def _build_payload(self, order, receipt_uuid):
        company = order.company_id
        return {
            "header": {
                "uuid": receipt_uuid,
                "dateTimeIssued": fields.Datetime.to_string(order.date_order),
                "receiptNumber": order.pos_reference or order.name,
                "currency": order.currency_id.name,
            },
            "seller": {
                "rin": company.vat or "",
                "companyTradeName": company.name,
                "branchCode": os.environ.get("ETA_BRANCH_CODE", "0"),
            },
            "buyer": {
                "type": "P" if order.partner_id else "F",
                "id": order.partner_id.vat if order.partner_id else "",
                "name": order.partner_id.name if order.partner_id else "Walk-in patient",
            },
            "itemData": [
                {
                    "internalCode": line.product_id.default_code or str(line.product_id.id),
                    "description": line.product_id.display_name,
                    "quantity": line.qty,
                    "unitPrice": line.price_unit,
                    "totalSale": line.price_subtotal_incl,
                    "netSale": line.price_subtotal,
                }
                for line in order.lines
            ],
            "totalSales": order.amount_total,
            "netAmount": order.amount_total - order.amount_tax,
            "totalAmount": order.amount_total,
            "taxTotals": [{"taxType": "T1", "amount": order.amount_tax}],
            "paymentMethod": "C",
        }

    @api.model
    def _cron_process_pending(self):
        if not self._transport_enabled():
            _logger.info("ETA eReceipt transport is disabled; no receipts were submitted")
            return
        due = self.search(
            [
                ("state", "=", "retry"),
                "|",
                ("next_attempt_at", "=", False),
                ("next_attempt_at", "<=", fields.Datetime.now()),
            ],
            limit=50,
        )
        for receipt in due:
            try:
                receipt._submit()
            except Exception as exc:
                attempts = receipt.attempts + 1
                delay_minutes = min(2 ** min(attempts, 8), 240)
                receipt.write(
                    {
                        "state": "retry",
                        "attempts": attempts,
                        "last_error": str(exc)[:2000],
                        "next_attempt_at": fields.Datetime.add(fields.Datetime.now(), minutes=delay_minutes),
                    }
                )
                _logger.warning("ETA eReceipt %s deferred: %s", receipt.receipt_uuid, exc)

    def _submit(self):
        self.ensure_one()
        if not self._transport_enabled():
            raise RuntimeError("ETA eReceipt transport is disabled")
        client_id = os.environ.get("ETA_CLIENT_ID")
        client_secret = os.environ.get("ETA_CLIENT_SECRET")
        base_url = os.environ.get("ETA_ERECEIPT_BASE_URL", "https://invoicing.eta.gov.eg")
        identity_url = os.environ.get("ETA_IDENTITY_URL", "https://id.eta.gov.eg/connect/token")
        if not client_id or not client_secret:
            raise RuntimeError("ETA_CLIENT_ID and ETA_CLIENT_SECRET are not configured")
        token_response = requests.post(
            identity_url,
            data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret, "scope": "InvoicingAPI"},
            timeout=30,
        )
        token_response.raise_for_status()
        token = token_response.json()["access_token"]
        response = requests.post(
            "%s/api/v1/receiptsubmissions" % base_url.rstrip("/"),
            json={"receipts": [self.payload]},
            headers={"Authorization": "Bearer %s" % token, "Content-Type": "application/json"},
            timeout=45,
        )
        response.raise_for_status()
        body = response.json()
        self.write(
            {
                "state": "submitted",
                "submission_id": body.get("submissionId"),
                "eta_response": body,
                "attempts": self.attempts + 1,
                "last_error": False,
                "next_attempt_at": False,
            }
        )

    @api.model
    def _transport_enabled(self):
        value = os.environ.get("SRX_ETA_TRANSPORT_ENABLED", "false")
        if value not in ("true", "false"):
            raise RuntimeError("SRX_ETA_TRANSPORT_ENABLED must be true or false")
        return value == "true"
