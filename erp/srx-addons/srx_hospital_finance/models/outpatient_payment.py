from datetime import timedelta

import psycopg2

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_compare

from .clinical_request import FINANCE_GROUP, INTEGRATION_GROUP, _fail, _orderable_uuid, _uuid


CASHIER_GROUP = "srx_hospital_finance.group_srx_billing_cashier"
READ_FACADE_GROUP = "srx_hospital_finance.group_srx_financial_read_facade"
CLAIM_SECONDS = 120
_PAYMENT_WORKFLOW_SENTINEL = object()
PREPARE_FIELDS = {
    "command_id",
    "resource_uuid",
    "patient_uuid",
    "visit_uuid",
    "orderable_uuid",
    "display",
    "quantity",
    "company_id",
    "actor_user_id",
}
BEGIN_FIELDS = {
    "command_id",
    "resource_uuid",
    "patient_uuid",
    "visit_uuid",
    "tender_type",
    "actor_user_id",
}
FINALIZE_FIELDS = BEGIN_FIELDS | {"external_reference", "outcome"}
STATUS_FIELDS = {"items", "company_id"}
STATUS_ITEM_FIELDS = {"resource_uuid", "patient_uuid", "orderable_uuid"}
MAX_STATUS_ITEMS = 50
DURABLE_BLOCKING_STATES = (
    "succeeded",
    "outcome_unknown",
    "reconciled_succeeded",
)
LIVE_CLAIM_STATES = ("claimed", "initiated")


def _command_id(value):
    return _uuid(value, "command_id")


def _optional_uuid(value, label):
    if value is False:
        return False
    return _uuid(value, label)


class SrxOutpatientPaymentAttempt(models.Model):
    _name = "srx.outpatient.payment.attempt"
    _description = "Outpatient Payment Attempt"
    _order = "id desc"

    name = fields.Char(default="New", readonly=True, copy=False, index=True)
    command_id = fields.Char(required=True, readonly=True, copy=False, index=True)
    resource_type = fields.Selection(
        [("ServiceRequest", "Service Request")],
        required=True,
        readonly=True,
        index=True,
        default="ServiceRequest",
    )
    resource_uuid = fields.Char(required=True, readonly=True, index="btree_not_null")
    patient_uuid = fields.Char(required=True, readonly=True, index="btree_not_null")
    visit_uuid = fields.Char(readonly=True, copy=False, index="btree_not_null")
    orderable_uuid = fields.Char(required=True, readonly=True)
    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, index=True, default=lambda self: self.env.company
    )
    sale_line_id = fields.Many2one("sale.order.line", readonly=True, ondelete="restrict", check_company=True)
    actor_id = fields.Many2one("res.users", required=True, readonly=True, index=True)
    claim_user_id = fields.Many2one("res.users", readonly=True, copy=False, index=True)
    claim_until = fields.Datetime(readonly=True, copy=False)
    tender_type = fields.Selection(
        [("cash", "Cash"), ("card_wallet_reference", "Card / Wallet Reference")],
        readonly=True,
        copy=False,
    )
    currency_id = fields.Many2one("res.currency", readonly=True)
    frozen_price_unit = fields.Monetary(currency_field="currency_id", readonly=True)
    remaining = fields.Monetary(currency_field="currency_id", readonly=True)
    external_reference = fields.Char(readonly=True, copy=False)
    pos_order_id = fields.Many2one("pos.order", readonly=True, copy=False, ondelete="restrict")
    state = fields.Selection(
        [
            ("prepared", "Prepared"),
            ("claimed", "Claimed"),
            ("initiated", "Initiated"),
            ("succeeded", "Succeeded"),
            ("failed_safe_to_retry", "Failed, Safe to Retry"),
            ("outcome_unknown", "Outcome Unknown"),
            ("reconciled_succeeded", "Reconciled Succeeded"),
            ("reconciled_failed", "Reconciled Failed"),
            ("rejected", "Rejected"),
        ],
        default="prepared",
        required=True,
        readonly=True,
        copy=False,
        index=True,
    )
    retry_forbidden = fields.Boolean(readonly=True, copy=False)
    detail = fields.Char(readonly=True, copy=False)

    _sql_constraints = [
        (
            "srx_outpatient_command_unique",
            "unique(command_id)",
            "An outpatient payment command may be applied only once.",
        )
    ]

    @api.model_create_multi
    def create(self, values_list):
        if self.env.context.get("srx_payment_transition") is not _PAYMENT_WORKFLOW_SENTINEL:
            raise AccessError(_("Outpatient payment attempts are created only by the recorded command."))
        for values in values_list:
            if values.get("name", "New") == "New":
                values["name"] = (
                    self.env["ir.sequence"].next_by_code("srx.outpatient.payment.attempt")
                    or "New"
                )
        return super().create(values_list)

    def write(self, values):
        if self.env.context.get("srx_payment_transition") is not _PAYMENT_WORKFLOW_SENTINEL:
            raise AccessError(_("Outpatient payment decisions must use the recorded command actions."))
        return super().write(values)

    def _workflow(self):
        return self.with_context(srx_payment_transition=_PAYMENT_WORKFLOW_SENTINEL)

    @api.model
    def srx_prepare_charge(self, payload):
        actor = self._authorize_actor(payload)
        values = self._validate_prepare(payload, actor)
        self._lock_resource(values["resource_uuid"])
        return self.sudo()._prepare(values, actor)

    @api.model
    def srx_begin_payment(self, payload):
        actor = self._authorize_actor(payload)
        values = self._validate_begin(payload)
        self._lock_resource(values["resource_uuid"])
        return self.sudo()._begin(values, actor)

    @api.model
    def srx_finalize_payment(self, payload):
        actor = self._authorize_actor(payload)
        values = self._validate_finalize(payload)
        self._lock_resource(values["resource_uuid"])
        return self.sudo()._finalize(values, actor)

    @api.model
    def srx_payment_status(self, payload):
        """Read-only payment status and price of Consultation ServiceRequests.

        Creates and writes nothing. It is available to the integration and read-facade
        identities and to cashiers or finance officers; the OpenMRS caller has already
        enforced its own financial-status privilege for the human user.
        """
        self._authorize_status_reader(payload)
        values = self._validate_status(payload)
        return self.sudo()._status_items(values)

    @api.model
    def _authorize_status_reader(self, payload):
        if not isinstance(payload, dict):
            raise AccessError(_("Outpatient payment status requires an authenticated payload."))
        user = self.env.user
        if not any(
            user.has_group(group)
            for group in (READ_FACADE_GROUP, INTEGRATION_GROUP, CASHIER_GROUP, FINANCE_GROUP)
        ):
            raise AccessError(
                _("Outpatient payment status is restricted to the integration, read-facade, cashier or finance identities.")
            )
        return user

    @api.model
    def _validate_status(self, payload):
        if set(payload) != STATUS_FIELDS:
            _fail(_("Outpatient payment status requires the exact canonical payload fields."))
        company_id = payload["company_id"]
        if isinstance(company_id, bool) or not isinstance(company_id, int) or company_id <= 0:
            _fail("SRX_COMPANY_CONTEXT_INTEGRITY")
        company = self.env["res.company"].sudo().browse(company_id).exists()
        if len(company) != 1 or company not in self.env.user.company_ids:
            _fail("SRX_COMPANY_CONTEXT_INTEGRITY")
        items = payload["items"]
        if not isinstance(items, list) or not items or len(items) > MAX_STATUS_ITEMS:
            _fail(_("Outpatient payment status requires between one and %s items.") % MAX_STATUS_ITEMS)
        cleaned = []
        for item in items:
            if not isinstance(item, dict) or set(item) != STATUS_ITEM_FIELDS:
                _fail(_("Each status item requires the exact canonical fields."))
            cleaned.append(
                {
                    "resource_uuid": _uuid(item["resource_uuid"], "resource_uuid"),
                    "patient_uuid": _uuid(item["patient_uuid"], "patient_uuid"),
                    "orderable_uuid": _orderable_uuid(item["orderable_uuid"], "orderable_uuid"),
                }
            )
        return {"company_id": company.id, "items": cleaned}

    def _status_items(self, values):
        return [self._status_one(item, values["company_id"]) for item in values["items"]]

    def _status_result(self, item, status, amount=0.0, currency=False, charge_state=False, detail=False):
        return {
            "resource_uuid": item["resource_uuid"],
            "status": status,
            "amount": amount,
            "currency": currency,
            "charge_state": charge_state,
            "detail": detail,
        }

    def _status_one(self, item, company_id):
        resource_uuid = item["resource_uuid"]
        collected = self._collected_attempt(resource_uuid)
        if collected:
            line = collected.sale_line_id
            return self._status_result(
                item,
                "paid",
                line.price_total if line else 0.0,
                collected.currency_id.name or False,
                line.srx_charge_state if line else False,
            )
        unknown = self.search(
            [("resource_uuid", "=", resource_uuid), ("state", "=", "outcome_unknown")], limit=1
        )
        if unknown:
            return self._status_result(item, "outcome_unknown", detail="outcome_unknown")
        live = self.search(
            [
                ("resource_uuid", "=", resource_uuid),
                ("state", "in", LIVE_CLAIM_STATES),
                ("claim_user_id", "!=", False),
                ("claim_until", ">", fields.Datetime.now()),
            ],
            limit=1,
        )
        if live:
            return self._status_result(
                item, "in_progress", live.sale_line_id.price_total, live.currency_id.name or False
            )
        lines = self.env["sale.order.line"].search(
            [
                ("srx_source_resource_type", "=", "ServiceRequest"),
                ("srx_source_resource_uuid", "=", resource_uuid),
            ]
        )
        if len(lines) > 1:
            return self._status_result(item, "not_ready", detail="charge_line_integrity")
        if lines:
            if lines.srx_charge_state == "billed":
                # Charged but not through outpatient cash (for example invoice or claim routing).
                return self._status_result(
                    item, "billed", lines.price_total, lines.currency_id.name or False, "billed"
                )
            return self._status_result(
                item, "unpaid", lines.price_total, lines.currency_id.name or False, lines.srx_charge_state
            )
        return self._status_unprepared(item, company_id)

    def _status_unprepared(self, item, company_id):
        try:
            patient = self._resolve_patient(item["patient_uuid"])
            if not patient:
                return self._status_result(item, "not_ready", detail="patient_mapping_absent")
            product = self._resolve_product(item["orderable_uuid"], company_id)
            if not product:
                return self._status_result(item, "not_ready", detail="product_mapping_absent")
            price, currency = self._resolve_price(product, patient, 1.0, company_id)
        except (UserError, ValidationError):
            return self._status_result(item, "not_ready", detail="charge_context_integrity")
        if float_compare(price, 0, precision_rounding=currency.rounding) <= 0:
            return self._status_result(item, "not_ready", detail="tariff_not_positive")
        company = self.env["res.company"].browse(company_id)
        fiscal_position = self.env["account.fiscal.position"].with_company(company)._get_fiscal_position(patient)
        taxes = fiscal_position.map_tax(product.taxes_id.filtered(lambda tax: tax.company_id == company))
        total = taxes.compute_all(price, currency, 1.0, product=product, partner=patient)["total_included"]
        return self._status_result(item, "unpaid", currency.round(total), currency.name, "unprepared")

    @api.model
    def _authorize_actor(self, payload):
        if not isinstance(payload, dict):
            raise AccessError(_("Outpatient payment requires an authenticated command payload."))
        requested = payload.get("actor_user_id")
        user = self.env.user
        cashier = user.has_group(CASHIER_GROUP)
        finance = user.has_group(FINANCE_GROUP)
        integration = user.has_group(INTEGRATION_GROUP)
        if cashier or finance:
            if requested not in (False, user.id):
                raise AccessError(_("A cashier cannot collect as another user."))
            return user
        if integration:
            if isinstance(requested, bool) or not isinstance(requested, int) or requested <= 0:
                raise AccessError(_("The integration identity must convey the human cashier."))
            actor = self.env["res.users"].sudo().browse(requested).exists()
            if len(actor) != 1:
                raise AccessError(_("The integration identity cannot be the cashier of record."))
            if not actor.has_group(CASHIER_GROUP) and not actor.has_group(FINANCE_GROUP):
                raise AccessError(_("The conveyed actor is not a Billing Cashier or Finance Officer."))
            return actor
        raise AccessError(
            _("Outpatient payment is restricted to Billing Cashier, Finance Officer or the integration transport.")
        )

    @api.model
    def _lock_resource(self, resource_uuid):
        self._srx_serialize(f"ServiceRequest:{resource_uuid}")

    @api.model
    def _srx_serialize(self, key):
        """Hold ``key`` for this transaction, or retry the whole call.

        Odoo runs each RPC in one repeatable-read snapshot taken before this lock.
        Waiting for a concurrent holder would keep that stale snapshot and miss the
        charge it commits, so contention is reported as a serialization failure,
        which Odoo retries with a fresh snapshot (HIS-0020 D225).
        """
        self.env.cr.execute("SELECT pg_try_advisory_xact_lock(hashtext(%s))", [key])
        if not self.env.cr.fetchone()[0]:
            self._srx_retry_with_fresh_snapshot()

    @api.model
    def _srx_retry_with_fresh_snapshot(self):
        self.env.cr.execute(
            "DO $$ BEGIN RAISE EXCEPTION 'concurrent outpatient charge preparation' "
            "USING ERRCODE = 'serialization_failure'; END $$"
        )

    @api.model
    def _validate_prepare(self, payload, actor):
        if not isinstance(payload, dict) or set(payload) != PREPARE_FIELDS:
            _fail(_("Outpatient prepare requires the exact canonical payload fields."))
        company_id = payload["company_id"]
        if isinstance(company_id, bool) or not isinstance(company_id, int) or company_id <= 0:
            _fail("SRX_COMPANY_CONTEXT_INTEGRITY")
        company = self.env["res.company"].sudo().browse(company_id).exists()
        if len(company) != 1:
            _fail("SRX_COMPANY_CONTEXT_INTEGRITY")
        self._assert_actor_company(actor, company)
        display = payload["display"]
        quantity = payload["quantity"]
        if not isinstance(display, str) or not display.strip() or display != display.strip():
            _fail(_("Consultation display must be non-empty and trimmed."))
        if isinstance(quantity, bool) or not isinstance(quantity, (int, float)) or quantity <= 0:
            _fail(_("Consultation quantity must be finite and positive."))
        return {
            "command_id": _command_id(payload["command_id"]),
            "resource_uuid": _uuid(payload["resource_uuid"], "resource_uuid"),
            "patient_uuid": _uuid(payload["patient_uuid"], "patient_uuid"),
            "visit_uuid": _optional_uuid(payload["visit_uuid"], "visit_uuid"),
            "orderable_uuid": _orderable_uuid(payload["orderable_uuid"], "orderable_uuid"),
            "display": display,
            "quantity": float(quantity),
            "company_id": company.id,
            "actor_user_id": payload["actor_user_id"],
        }

    @api.model
    def _validate_begin(self, payload):
        if not isinstance(payload, dict) or set(payload) != BEGIN_FIELDS:
            _fail(_("Outpatient begin-payment requires the exact canonical payload fields."))
        return self._validate_action_identity(payload)

    @api.model
    def _validate_finalize(self, payload):
        if not isinstance(payload, dict) or set(payload) != FINALIZE_FIELDS:
            _fail(_("Outpatient finalize requires the exact canonical payload fields."))
        values = self._validate_action_identity(payload)
        outcome = payload["outcome"]
        if outcome not in ("confirm", "unknown"):
            _fail(_("Outpatient finalize outcome must be confirm or unknown."))
        reference = payload["external_reference"]
        if values["tender_type"] == "cash":
            if reference is not False:
                _fail(_("Cash collection stores no terminal reference."))
        elif not isinstance(reference, str) or not reference.strip() or reference != reference.strip():
            _fail(_("Card or wallet collection requires a terminal-neutral external reference."))
        if any(token in (reference or "").lower() for token in ("pan", "cvv", "cardholder")):
            _fail(_("Cardholder and card data must not be stored."))
        values["outcome"] = outcome
        values["external_reference"] = reference
        return values

    @api.model
    def _validate_action_identity(self, payload):
        if payload["tender_type"] not in ("cash", "card_wallet_reference"):
            _fail(_("Outpatient tender must be cash or a card/wallet reference."))
        return {
            "command_id": _command_id(payload["command_id"]),
            "resource_uuid": _uuid(payload["resource_uuid"], "resource_uuid"),
            "patient_uuid": _uuid(payload["patient_uuid"], "patient_uuid"),
            "visit_uuid": _optional_uuid(payload["visit_uuid"], "visit_uuid"),
            "tender_type": payload["tender_type"],
            "actor_user_id": payload["actor_user_id"],
        }

    def _prepare(self, values, actor):
        existing = self.search([("command_id", "=", values["command_id"])], limit=1)
        if existing:
            self._assert_same_charge(existing, values)
            return existing._result()
        patient = self._resolve_patient(values["patient_uuid"])
        if not patient:
            return self._not_ready_result(values, actor, "mapping_pending", "patient_mapping_absent")
        product = self._resolve_product(values["orderable_uuid"], values["company_id"])
        if not product:
            return self._not_ready_result(values, actor, "mapping_pending", "product_mapping_absent")
        price, currency = self._resolve_price(product, patient, values["quantity"], values["company_id"])
        if float_compare(price, 0, precision_rounding=currency.rounding) <= 0:
            return self._not_ready_result(values, actor, "unpriced", "tariff_not_positive")
        paid = self._collected_attempt(values["resource_uuid"])
        if paid:
            return paid._result()
        line = self._ensure_consult_line(values, patient, product, price)
        if line.srx_charge_state == "billed":
            _fail(_("This consultation has already been collected."))
        attempt = self._workflow().create(
            {
                "command_id": values["command_id"],
                "resource_type": "ServiceRequest",
                "resource_uuid": values["resource_uuid"],
                "patient_uuid": values["patient_uuid"],
                "visit_uuid": values["visit_uuid"] or False,
                "orderable_uuid": values["orderable_uuid"],
                "company_id": values["company_id"],
                "sale_line_id": line.id,
                "actor_id": actor.id,
                "currency_id": line.currency_id.id,
                "frozen_price_unit": line.price_unit,
                "remaining": line.price_total,
                "state": "prepared",
            }
        )
        return attempt._result()

    def _begin(self, values, actor):
        attempt = self._load_attempt(values)
        self._assert_same_charge(attempt, values)
        self._assert_actor_company(actor, attempt.company_id)
        collected = self._collected_attempt(values["resource_uuid"])
        if collected:
            return collected._result()
        if attempt.state == "outcome_unknown":
            return attempt._result()
        blocker = self._blocking_attempt(values, exclude=attempt)
        if blocker:
            result = attempt._result("in_progress")
            result["claim_user"] = blocker.claim_user_id.name or False
            result["claim_until"] = (
                fields.Datetime.to_string(blocker.claim_until) if blocker.claim_until else False
            )
            result["retry_forbidden"] = blocker.state in DURABLE_BLOCKING_STATES
            result["detail"] = "claimed_by_other_cashier"
            return result
        line = attempt.sale_line_id
        if not line or line.srx_charge_state == "billed":
            _fail(_("This consultation charge is not collectable."))
        if values["tender_type"] == "cash" and not actor.has_group(CASHIER_GROUP):
            _fail(_("Only a Billing Cashier can collect cash."))
        now = fields.Datetime.now()
        attempt._workflow().write(
            {
                "actor_id": actor.id,
                "claim_user_id": actor.id,
                "claim_until": now + timedelta(seconds=CLAIM_SECONDS),
                "tender_type": values["tender_type"],
                "remaining": line.price_total,
                "frozen_price_unit": line.price_unit,
                "state": "initiated" if values["tender_type"] == "cash" else "claimed",
                "retry_forbidden": False,
                "detail": False,
            }
        )
        if values["tender_type"] == "cash" and not attempt._open_pos_session(actor):
            attempt._workflow().write(
                {
                    "state": "failed_safe_to_retry",
                    "detail": "pos_session_required",
                    "retry_forbidden": False,
                }
            )
        return attempt._result()

    def _finalize(self, values, actor):
        attempt = self._load_attempt(values)
        self._assert_same_charge(attempt, values)
        self._assert_actor_company(actor, attempt.company_id)
        collected = self._collected_attempt(values["resource_uuid"])
        if collected:
            return collected._result()
        if attempt.state == "outcome_unknown":
            if (
                values["outcome"] == "unknown"
                and values["tender_type"] == attempt.tender_type
                and values["external_reference"] == attempt.external_reference
                and attempt.actor_id == actor
            ):
                # The recording cashier's identical replay reads back the
                # recorded outcome; only Finance may reconcile it (D227).
                return attempt._result()
            return attempt._reconcile_unknown(values, actor)
        if attempt.state not in LIVE_CLAIM_STATES:
            _fail(_("Begin collection before finalizing payment."))
        if not attempt._claim_is_live() or attempt.claim_user_id != actor:
            _fail(_("The cashier claim is not held by this actor."))
        if values["tender_type"] != attempt.tender_type:
            _fail(_("The finalize tender must match the claimed tender."))
        if values["tender_type"] == "card_wallet_reference":
            if values["outcome"] != "unknown":
                _fail(_("Card collection cannot post without a provider-backed outcome."))
            return attempt._record_unknown(values, actor)
        if values["outcome"] != "confirm":
            _fail(_("Cash collection requires a confirmed outcome."))
        if not actor.has_group(CASHIER_GROUP):
            _fail(_("Only a Billing Cashier can collect cash."))
        return attempt._post_cash(actor)

    def _load_attempt(self, values):
        attempt = self.search([("command_id", "=", values["command_id"])], limit=1)
        if not attempt:
            _fail(_("Prepare the consultation charge before collecting payment."))
        return attempt

    def _assert_same_charge(self, attempt, values):
        visit = values.get("visit_uuid", False)
        if (
            attempt.resource_uuid != values["resource_uuid"]
            or attempt.patient_uuid != values["patient_uuid"]
            or (visit and attempt.visit_uuid and attempt.visit_uuid != visit)
        ):
            _fail(_("The command does not match the prepared consultation charge."))

    def _claim_is_live(self):
        self.ensure_one()
        return bool(
            self.claim_user_id
            and self.claim_until
            and self.claim_until > fields.Datetime.now()
        )

    def _assert_actor_company(self, actor, company):
        if not actor.active or company not in actor.company_ids:
            _fail("SRX_COMPANY_CONTEXT_INTEGRITY")

    def _collected_attempt(self, resource_uuid):
        collected = self.search(
            [
                ("resource_uuid", "=", resource_uuid),
                ("state", "in", ("succeeded", "reconciled_succeeded")),
            ],
            limit=1,
        )
        if collected:
            return collected
        paid_pos = self.env["pos.order"].search(
            [
                ("srx_source_resource_uuid", "=", resource_uuid),
                ("state", "in", ("paid", "done", "invoiced")),
            ],
            limit=1,
        )
        if paid_pos:
            return self.search([("pos_order_id", "=", paid_pos.id)], limit=1)
        return self.browse()

    def _blocking_attempt(self, values, exclude):
        durable = self.search(
            [
                ("id", "!=", exclude.id),
                ("resource_uuid", "=", values["resource_uuid"]),
                ("state", "in", DURABLE_BLOCKING_STATES),
            ],
            limit=1,
        )
        if durable:
            return durable
        now = fields.Datetime.now()
        return self.search(
            [
                ("id", "!=", exclude.id),
                ("resource_uuid", "=", values["resource_uuid"]),
                ("state", "in", LIVE_CLAIM_STATES),
                ("claim_user_id", "!=", False),
                ("claim_until", ">", now),
            ],
            limit=1,
        )

    def _resolve_patient(self, patient_uuid):
        patients = self.env["res.partner"].sudo().with_context(active_test=False).search(
            [("srx_openmrs_patient_uuid", "=", patient_uuid)]
        )
        if not patients:
            return patients
        if len(patients) != 1 or not patients.active or patients.srx_is_payer:
            _fail("SRX_PATIENT_MAPPING_INTEGRITY")
        return patients

    def _resolve_product(self, orderable_uuid, company_id):
        refs = self.env["ir.model.data"].sudo().search(
            [
                ("module", "=", "init"),
                ("name", "=", orderable_uuid),
                ("model", "=", "product.product"),
            ]
        )
        if not refs:
            return self.env["product.product"]
        if len(refs) != 1:
            _fail("SRX_ORDERABLE_MAPPING_INTEGRITY")
        product = self.env["product.product"].sudo().with_context(active_test=False).browse(refs.res_id).exists()
        if len(product) != 1 or not product.active or not product.sale_ok:
            _fail("SRX_ORDERABLE_MAPPING_INTEGRITY")
        return product.with_company(company_id)

    def _resolve_price(self, product, patient, quantity, company_id):
        company = self.env["res.company"].browse(company_id)
        pricelist = patient.with_company(company).property_product_pricelist
        if not pricelist or not pricelist.active or (
            pricelist.company_id and pricelist.company_id != company
        ):
            _fail("SRX_PRICE_CONTEXT_INTEGRITY")
        amount, _rule = pricelist._get_product_price_rule(product, quantity, uom=product.uom_id)
        return pricelist.currency_id.round(amount), pricelist.currency_id

    def _ensure_consult_line(self, values, patient, product, price):
        lines = self.env["sale.order.line"].search(
            [
                ("srx_source_resource_type", "=", "ServiceRequest"),
                ("srx_source_resource_uuid", "=", values["resource_uuid"]),
            ]
        )
        if len(lines) > 1:
            _fail(_("This consultation already has more than one charge line."))
        if lines:
            order = lines.order_id
            if order.partner_id != patient or order.company_id.id != values["company_id"]:
                _fail(_("The consultation charge does not match this patient."))
            if values["visit_uuid"] and order.srx_openmrs_visit_uuid and order.srx_openmrs_visit_uuid != values["visit_uuid"]:
                _fail(_("The consultation charge does not match this visit."))
            if values["visit_uuid"] and not order.srx_openmrs_visit_uuid:
                order.srx_openmrs_visit_uuid = values["visit_uuid"]
            if lines.srx_charge_state == "billed":
                return lines
            lines.write(
                {
                    "product_id": product.id,
                    "name": values["display"],
                    "product_uom_qty": values["quantity"],
                    "product_uom": product.uom_id.id,
                    "price_unit": price,
                }
            )
            return lines
        order_values = {
            "partner_id": patient.id,
            "company_id": values["company_id"],
            "srx_openmrs_patient_uuid": values["patient_uuid"],
            "srx_charge_state": "open",
        }
        try:
            with self.env.cr.savepoint():
                if values["visit_uuid"]:
                    # One sale order per visit: services of the same visit hold different
                    # ServiceRequest locks, so they also serialize on the visit.
                    self._srx_serialize(f"Visit:{values['visit_uuid']}")
                    existing = self.env["sale.order"].search(
                        [
                            ("srx_openmrs_visit_uuid", "=", values["visit_uuid"]),
                            ("company_id", "=", values["company_id"]),
                        ]
                    )
                    if len(existing) > 1 or (existing and existing.partner_id != patient):
                        _fail(_("Clinical visit sale-order mapping is inconsistent."))
                    order = existing or self.env["sale.order"].create(
                        dict(order_values, srx_openmrs_visit_uuid=values["visit_uuid"])
                    )
                else:
                    order = self.env["sale.order"].create(order_values)
                return self.env["sale.order.line"].create(
                    {
                        "order_id": order.id,
                        "product_id": product.id,
                        "name": values["display"],
                        "product_uom_qty": values["quantity"],
                        "product_uom": product.uom_id.id,
                        "price_unit": price,
                        "company_id": values["company_id"],
                        "srx_source_resource_type": "ServiceRequest",
                        "srx_source_resource_uuid": values["resource_uuid"],
                        "srx_source_event_id": "ServiceRequest:%s:1" % values["resource_uuid"],
                        "srx_charge_state": "provisional",
                    }
                )
        except psycopg2.errors.UniqueViolation:
            # A concurrent transaction committed this visit's order or this charge
            # line after our snapshot; retry and find it (HIS-0020 D225).
            self._srx_retry_with_fresh_snapshot()

    def _open_pos_session(self, actor=None):
        actor = actor or self.claim_user_id or self.env.user
        company = self.company_id or (self.sale_line_id.company_id if self.sale_line_id else self.env.company)
        return self.env["pos.session"].search(
            [
                ("state", "in", ("opening_control", "opened")),
                ("user_id", "=", actor.id),
                ("config_id.company_id", "=", company.id),
            ],
            limit=1,
        )

    def _tender_method(self, session, tender_type):
        methods = session.payment_method_ids
        if tender_type == "cash":
            methods = methods.filtered("is_cash_count")
        else:
            methods = methods.filtered(lambda method: not method.is_cash_count)
        return methods[:1]

    def _post_cash(self, actor):
        self.ensure_one()
        if self._collected_attempt(self.resource_uuid) and self.state != "succeeded":
            return self._collected_attempt(self.resource_uuid)._result()
        session = self._open_pos_session(actor)
        if not session:
            self._workflow().write(
                {
                    "state": "failed_safe_to_retry",
                    "detail": "pos_session_required",
                    "retry_forbidden": False,
                    "claim_user_id": actor.id,
                }
            )
            return self._result()
        method = self._tender_method(session, self.tender_type or "cash")
        if not method:
            self._workflow().write(
                {
                    "state": "failed_safe_to_retry",
                    "detail": "pos_payment_method_required",
                    "retry_forbidden": False,
                }
            )
            return self._result()
        line = self.sale_line_id
        product = line.product_id
        if not product.available_in_pos:
            self._workflow().write(
                {
                    "state": "failed_safe_to_retry",
                    "detail": "product_not_pos",
                    "retry_forbidden": False,
                }
            )
            return self._result()
        taxes = product.taxes_id.filtered(lambda tax: tax.company_id == line.company_id)
        tax_values = taxes.compute_all(
            line.price_unit,
            line.currency_id,
            line.product_uom_qty,
            product=product,
            partner=line.order_id.partner_id,
        )
        untax = tax_values["total_excluded"]
        included = tax_values["total_included"]
        try:
            order = self.env["pos.order"].create(
                {
                    "company_id": line.company_id.id,
                    "session_id": session.id,
                    "partner_id": line.order_id.partner_id.id,
                    "pricelist_id": line.order_id.pricelist_id.id,
                    "user_id": actor.id,
                    "srx_openmrs_patient_uuid": self.patient_uuid,
                    "srx_openmrs_visit_uuid": self.visit_uuid or False,
                    "srx_source_resource_type": "ServiceRequest",
                    "srx_source_resource_uuid": self.resource_uuid,
                    "srx_command_id": self.command_id,
                    "lines": [
                        (
                            0,
                            0,
                            {
                                "name": line.name,
                                "full_product_name": line.name,
                                "product_id": product.id,
                                "qty": line.product_uom_qty,
                                "price_unit": line.price_unit,
                                "tax_ids": [(6, 0, taxes.ids)],
                                "price_subtotal": untax,
                                "price_subtotal_incl": included,
                            },
                        )
                    ],
                    "amount_tax": included - untax,
                    "amount_total": included,
                    "amount_paid": 0.0,
                    "amount_return": 0.0,
                    "last_order_preparation_change": "{}",
                }
            )
            self.env["pos.make.payment"].with_context(
                active_id=order.id, active_ids=order.ids
            ).create(
                {
                    "amount": included,
                    "payment_method_id": method.id,
                    "payment_name": self.external_reference or False,
                }
            ).check()
        except (UserError, ValidationError):
            self._workflow().write(
                {
                    "state": "failed_safe_to_retry",
                    "detail": "pos_post_failed",
                    "retry_forbidden": False,
                }
            )
            return self._result()
        order.invalidate_recordset()
        if order.state not in ("paid", "done", "invoiced"):
            self._workflow().write(
                {
                    "state": "failed_safe_to_retry",
                    "detail": "pos_post_failed",
                    "retry_forbidden": False,
                }
            )
            return self._result()
        line.srx_charge_state = "billed"
        self._workflow().write(
            {
                "state": "succeeded",
                "pos_order_id": order.id,
                "remaining": 0.0,
                "retry_forbidden": True,
                "detail": False,
                "claim_user_id": actor.id,
                "actor_id": actor.id,
            }
        )
        return self._result()

    def _record_unknown(self, values, actor):
        self.ensure_one()
        self._workflow().write(
            {
                "state": "outcome_unknown",
                "tender_type": "card_wallet_reference",
                "external_reference": values["external_reference"],
                "retry_forbidden": True,
                "detail": "terminal_outcome_unknown",
                "actor_id": actor.id,
                "claim_user_id": actor.id,
            }
        )
        return self._result()

    def _reconcile_unknown(self, values, actor):
        self.ensure_one()
        if not actor.has_group(FINANCE_GROUP):
            _fail(_("Only a Finance Officer can reconcile an unknown card outcome."))
        if values["tender_type"] != "card_wallet_reference":
            _fail(_("Only a card or wallet unknown outcome may be reconciled."))
        if values["outcome"] == "confirm":
            _fail(_("Card success cannot be posted without a provider-backed capture."))
        return self._result()

    def _not_ready_result(self, values, actor, charge_state, detail):
        return {
            "command_id": values["command_id"],
            "resource_uuid": values["resource_uuid"],
            "status": "charge_not_ready",
            "retry_forbidden": False,
            "charge_state": charge_state,
            "sale_line_id": False,
            "sale_order_id": False,
            "pos_order_id": False,
            "attempt_id": False,
            "amount": 0.0,
            "remaining": 0.0,
            "currency": False,
            "frozen_price_unit": 0.0,
            "claim_user": False,
            "claim_until": False,
            "actor_id": actor.id,
            "detail": detail,
        }

    def _result(self, status=None):
        self.ensure_one()
        return {
            "command_id": self.command_id,
            "resource_uuid": self.resource_uuid,
            "status": status or self.state,
            "retry_forbidden": bool(self.retry_forbidden or self.state == "outcome_unknown"),
            "charge_state": self.sale_line_id.srx_charge_state if self.sale_line_id else False,
            "sale_line_id": self.sale_line_id.id or False,
            "sale_order_id": self.sale_line_id.order_id.id if self.sale_line_id else False,
            "pos_order_id": self.pos_order_id.id or False,
            "attempt_id": self.id,
            "amount": self.sale_line_id.price_total if self.sale_line_id else 0.0,
            "remaining": self.remaining,
            "currency": self.currency_id.name or False,
            "frozen_price_unit": self.frozen_price_unit,
            "claim_user": self.claim_user_id.name or False,
            "claim_until": fields.Datetime.to_string(self.claim_until) if self.claim_until else False,
            "actor_id": self.actor_id.id,
            "detail": self.detail or False,
        }
