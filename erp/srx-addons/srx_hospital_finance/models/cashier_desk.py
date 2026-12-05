"""O3 cashier-desk commands (HIS-0020 D218).

The OpenMRS ERP facade calls these methods as the integration identity and
conveys the signed-in human actor. Every method then runs the existing native
Odoo action as that actor, so Odoo's own groups, record rules and workflow
checks (for example no self-approval) remain the only authorization. Nothing
here adds a model, field, ledger or price: prices, charges and payments stay
with their existing owners.
"""

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .clinical_request import INTEGRATION_GROUP, _uuid

OPEN_SESSION_STATES = ("opening_control", "opened")
MAX_LIST = 100
# The outpatient cash desks beside the native main POS (HIS-0020 D222). Odoo
# allows one open session per desk and one desk per cash payment method, so each
# desk owns its cash drawer journal and payment method.
EXTRA_CASH_DESKS = (
    ("outpatient_cash_desk_2", "Outpatient Cash Desk 2", "CSD2"),
    ("outpatient_cash_desk_3", "Outpatient Cash Desk 3", "CSD3"),
)


def _conveyed_actor(env, payload):
    """Return the human actor of a cashier-desk command.

    Called by the integration identity, the payload must convey an active
    internal user. Called by a person directly, that person is the actor.
    """
    if not isinstance(payload, dict):
        raise AccessError(_("A cashier-desk command requires a payload."))
    requested = payload.get("actor_user_id")
    user = env.user
    if user.has_group(INTEGRATION_GROUP):
        if isinstance(requested, bool) or not isinstance(requested, int) or requested <= 0:
            raise AccessError(_("The integration identity must convey the human actor."))
        actor = env["res.users"].sudo().browse(requested).exists()
        if len(actor) != 1 or not actor.active or actor.share:
            raise AccessError(_("The conveyed actor is not an active internal user."))
        return actor
    if requested not in (None, False, user.id):
        raise AccessError(_("A user cannot act as another user."))
    return user


def _number(value, label, minimum=0.0):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < minimum:
        raise ValidationError(_("%s must be a number of at least %s.") % (label, minimum))
    return float(value)


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(_("%s is required.") % label)
    return value.strip()


def _record_id(value, label):
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValidationError(_("%s must be a record id.") % label)
    return value


def _patient(env, patient_uuid):
    partner = env["res.partner"].sudo().search(
        [("srx_openmrs_patient_uuid", "=", _uuid(patient_uuid, "patient_uuid"))], limit=2
    )
    if len(partner) != 1:
        raise UserError(_("The patient is not known to Odoo."))
    return partner


def _datetime(value):
    return fields.Datetime.to_string(value) if value else False


class PosConfig(models.Model):
    _inherit = "pos.config"

    def _srx_owned(self, model, name, values):
        """The record this addon owns under ``name``, created once from ``values``."""
        record = self.env.ref("srx_hospital_finance.%s" % name, raise_if_not_found=False)
        if record:
            return record
        record = self.env[model].sudo().create(values)
        self.env["ir.model.data"].sudo().create(
            {
                "module": "srx_hospital_finance",
                "name": name,
                "model": model,
                "res_id": record.id,
                "noupdate": True,
            }
        )
        return record

    @api.model
    def _srx_extra_cash_payment_methods(self):
        """The cash payment methods the additional desks own."""
        methods = self.env["pos.payment.method"]
        for key, _name, _code in EXTRA_CASH_DESKS:
            methods |= self.env.ref(
                "srx_hospital_finance.pos_payment_method_%s" % key, raise_if_not_found=False
            ) or methods.browse()
        return methods

    @api.model
    def _srx_ensure_cash_desks(self, main):
        """Ensure the additional outpatient cash desks beside ``main``.

        Each copies the main desk's accounting setup with its own native cash
        journal and cash payment method, so cashiers hold sessions at once.
        """
        main.ensure_one()
        cash = main.payment_method_ids.filtered("is_cash_count")
        if len(cash) != 1:
            raise UserError(_("The main cash desk must have exactly one cash payment method."))
        desks = self.browse()
        for key, name, code in EXTRA_CASH_DESKS:
            journal = self._srx_owned(
                "account.journal",
                "account_journal_%s" % key,
                {
                    "name": name,
                    "type": "cash",
                    "code": code,
                    "company_id": main.company_id.id,
                    "profit_account_id": cash.journal_id.profit_account_id.id,
                    "loss_account_id": cash.journal_id.loss_account_id.id,
                },
            )
            method = self._srx_owned(
                "pos.payment.method",
                "pos_payment_method_%s" % key,
                {
                    "name": name,
                    "journal_id": journal.id,
                    "receivable_account_id": cash.receivable_account_id.id,
                    "company_id": main.company_id.id,
                },
            )
            desk = self.env.ref("srx_hospital_finance.pos_config_%s" % key, raise_if_not_found=False)
            if not desk:
                desk = main.sudo().copy({"name": name, "payment_method_ids": [(6, 0, method.ids)]})
                self.env["ir.model.data"].sudo().create(
                    {
                        "module": "srx_hospital_finance",
                        "name": "pos_config_%s" % key,
                        "model": "pos.config",
                        "res_id": desk.id,
                        "noupdate": True,
                    }
                )
            desks |= desk
        return desks


class PosSession(models.Model):
    _inherit = "pos.session"

    def _srx_cashier_session_row(self, actor):
        self.ensure_one()
        return {
            "id": self.id,
            "name": self.name,
            "desk_id": self.config_id.id,
            "desk": self.config_id.name,
            "state": self.state,
            "user": self.user_id.name,
            "mine": self.user_id == actor,
            "opened_at": _datetime(self.start_at),
            "opening_cash": self.cash_register_balance_start,
            "expected_cash": self.cash_register_balance_end,
            "currency": self.currency_id.name,
        }

    @api.model
    def srx_cashier_session_status(self, payload):
        """The actor's own open session and every cash desk it could open."""
        actor = _conveyed_actor(self.env, payload)
        Session = self.with_user(actor)
        mine = Session.search(
            [("user_id", "=", actor.id), ("state", "in", OPEN_SESSION_STATES + ("closing_control",))],
            limit=1,
        )
        desks = []
        for config in self.env["pos.config"].with_user(actor).search(
            [("active", "=", True), ("company_id", "=", actor.company_id.id)]
        ):
            current = self.sudo().search(
                [("config_id", "=", config.id), ("state", "!=", "closed")], limit=1
            )
            desks.append(
                {
                    "id": config.id,
                    "name": config.name,
                    "session_state": current.state or False,
                    "session_user": current.user_id.name or False,
                    "mine": bool(current) and current.user_id == actor,
                }
            )
        return {
            "session": mine._srx_cashier_session_row(actor) if mine else False,
            "desks": desks,
        }

    @api.model
    def srx_cashier_session_open(self, payload):
        """Open the actor's own session on a free cash desk through native POS."""
        actor = _conveyed_actor(self.env, payload)
        config = self.env["pos.config"].with_user(actor).browse(
            _record_id(payload.get("desk_id"), "desk_id")
        ).exists()
        if not config:
            raise UserError(_("The cash desk does not exist or is not available to you."))
        opening_cash = _number(payload.get("opening_cash", 0.0), "opening_cash")
        Session = self.with_user(actor)
        mine = Session.search([("user_id", "=", actor.id), ("state", "in", OPEN_SESSION_STATES)], limit=1)
        if mine and mine.config_id != config:
            raise UserError(_("You already have an open session on %s.") % mine.config_id.name)
        session = mine
        if not session:
            busy = self.sudo().search([("config_id", "=", config.id), ("state", "!=", "closed")], limit=1)
            if busy:
                raise UserError(_("%s is already in use by %s.") % (config.name, busy.user_id.name))
            session = Session.create({"config_id": config.id, "user_id": actor.id})
        if session.state == "opening_control":
            session.set_cashbox_pos(opening_cash, payload.get("note") or "")
        return session._srx_cashier_session_row(actor)

    @api.model
    def srx_cashier_session_close(self, payload):
        """Count and close the actor's own session through native POS closing."""
        actor = _conveyed_actor(self.env, payload)
        counted = _number(payload.get("counted_cash"), "counted_cash")
        session = self.with_user(actor).search(
            [("user_id", "=", actor.id), ("state", "in", OPEN_SESSION_STATES + ("closing_control",))],
            limit=1,
        )
        if not session:
            raise UserError(_("You have no open cash session."))
        counted_result = session.post_closing_cash_details(counted)
        if isinstance(counted_result, dict) and counted_result.get("successful") is False:
            raise UserError(counted_result.get("message") or _("The counted cash was not accepted."))
        session.update_closing_control_state_session(payload.get("note") or "")
        result = session.close_session_from_ui()
        if isinstance(result, dict) and result.get("successful") is False:
            raise UserError(result.get("message") or _("The session could not be closed."))
        return session._srx_cashier_session_row(actor)


class SrxOutpatientPaymentAttempt(models.Model):
    _inherit = "srx.outpatient.payment.attempt"

    @api.model
    def srx_payment_receipt(self, payload):
        """The printable receipt of a collected consultation, read from its POS order."""
        actor = _conveyed_actor(self.env, payload)
        resource_uuid = _uuid(payload.get("resource_uuid"), "resource_uuid")
        attempt = self.sudo().search(
            [
                ("resource_uuid", "=", resource_uuid),
                ("state", "in", ("succeeded", "reconciled_succeeded")),
                ("pos_order_id", "!=", False),
            ],
            limit=1,
        )
        if not attempt:
            raise UserError(_("This consultation has no collected payment."))
        order = attempt.pos_order_id.with_user(actor)
        order.check_access_rights("read")
        order.check_access_rule("read")
        company = order.company_id
        return {
            "resource_uuid": resource_uuid,
            "receipt": order.pos_reference or order.name,
            "order": order.name,
            "date": _datetime(order.date_order),
            "cashier": order.user_id.name,
            "session": order.session_id.name,
            "patient": order.partner_id.name,
            "company": company.name,
            "company_address": company.partner_id.contact_address or "",
            "company_vat": company.vat or "",
            "currency": order.currency_id.name,
            "lines": [
                {
                    "product": line.full_product_name or line.product_id.display_name,
                    "quantity": line.qty,
                    "unit_price": line.price_unit,
                    "discount": line.discount,
                    "total": line.price_subtotal_incl,
                }
                for line in order.lines
            ],
            "payments": [
                {"method": payment.payment_method_id.name, "amount": payment.amount}
                for payment in order.payment_ids
            ],
            "amount_total": order.amount_total,
            "amount_tax": order.amount_tax,
            "amount_paid": order.amount_paid,
        }


def _request_row(request, extra):
    row = {
        "id": request.id,
        "name": request.name,
        "state": request.state,
        "reason": request.reason,
        "requester": request.requester_id.name,
        "requested_at": _datetime(request.requested_at),
        "approver": request.approver_id.name or False,
        "decided_at": _datetime(request.decided_at),
    }
    row.update(extra)
    return row


class SrxDiscountRequest(models.Model):
    _inherit = "srx.discount.request"

    def _srx_cashier_row(self):
        self.ensure_one()
        target = self.line_id or self.invoice_line_id
        return _request_row(
            self,
            {
                "target": target.name or target.product_id.display_name,
                "document": (self.order_id or self.invoice_id).name,
                "current_discount": self.current_discount,
                "requested_discount": self.requested_discount,
                "patient": (self.order_id.partner_id or self.invoice_id.partner_id).name,
            },
        )

    @api.model
    def srx_cashier_request_discount(self, payload):
        """Request a discount on a consultation's unpaid charge line and submit it."""
        actor = _conveyed_actor(self.env, payload)
        resource_uuid = _uuid(payload.get("resource_uuid"), "resource_uuid")
        percent = _number(payload.get("requested_discount"), "requested_discount")
        if percent > 100:
            raise ValidationError(_("A discount cannot exceed 100%."))
        line = self.env["sale.order.line"].sudo().search(
            [
                ("srx_source_resource_type", "=", "ServiceRequest"),
                ("srx_source_resource_uuid", "=", resource_uuid),
            ],
            limit=2,
        )
        if len(line) != 1:
            raise UserError(_("This consultation has no single charge line to discount yet."))
        request = self.with_user(actor).create(
            {
                "line_id": line.id,
                "requested_discount": percent,
                "reason": _text(payload.get("reason"), "reason"),
            }
        )
        request.action_submit()
        return request._srx_cashier_row()

    @api.model
    def srx_cashier_discount_requests(self, payload):
        actor = _conveyed_actor(self.env, payload)
        domain = []
        if payload.get("patient_uuid"):
            domain.append(("order_id.partner_id", "=", _patient(self.env, payload["patient_uuid"]).id))
        if payload.get("state"):
            domain.append(("state", "=", _text(payload["state"], "state")))
        return [request._srx_cashier_row() for request in self.with_user(actor).search(domain, limit=MAX_LIST)]

    @api.model
    def srx_cashier_decide_discount(self, payload):
        actor = _conveyed_actor(self.env, payload)
        request = self.with_user(actor).browse(_record_id(payload.get("request_id"), "request_id")).exists()
        if not request:
            raise UserError(_("The discount request does not exist."))
        decision = payload.get("decision")
        if decision == "approve":
            request.action_approve()
        elif decision == "reject":
            request.action_reject()
        elif decision == "cancel":
            request.action_cancel()
        else:
            raise ValidationError(_("The decision must be approve, reject or cancel."))
        return request._srx_cashier_row()


class SrxRefundRequest(models.Model):
    _inherit = "srx.refund.request"

    def _srx_cashier_row(self):
        self.ensure_one()
        return _request_row(
            self,
            {
                "invoice": self.invoice_id.name,
                "invoice_id": self.invoice_id.id,
                "patient": self.partner_id.name,
                "amount": sum(self.line_ids.mapped("amount")),
                "currency": self.invoice_id.currency_id.name,
                "credit_note": self.credit_note_id.name or False,
            },
        )

    @api.model
    def srx_cashier_request_refund(self, payload):
        """Request a full refund of a posted customer invoice and submit it."""
        actor = _conveyed_actor(self.env, payload)
        invoice = self.env["account.move"].with_user(actor).browse(
            _record_id(payload.get("invoice_id"), "invoice_id")
        ).exists()
        if not invoice or invoice.move_type != "out_invoice" or invoice.state != "posted":
            raise UserError(_("Refunds require a posted customer invoice."))
        lines = invoice.invoice_line_ids.filtered(lambda line: line.display_type == "product")
        request = self.with_user(actor).create(
            {
                "invoice_id": invoice.id,
                "reason": _text(payload.get("reason"), "reason"),
                "line_ids": [(0, 0, {"invoice_line_id": line.id, "quantity": line.quantity}) for line in lines],
            }
        )
        request.action_submit()
        return request._srx_cashier_row()

    @api.model
    def srx_cashier_refund_requests(self, payload):
        actor = _conveyed_actor(self.env, payload)
        domain = []
        if payload.get("patient_uuid"):
            domain.append(("invoice_id.partner_id", "=", _patient(self.env, payload["patient_uuid"]).id))
        if payload.get("state"):
            domain.append(("state", "=", _text(payload["state"], "state")))
        return [request._srx_cashier_row() for request in self.with_user(actor).search(domain, limit=MAX_LIST)]

    @api.model
    def srx_cashier_decide_refund(self, payload):
        actor = _conveyed_actor(self.env, payload)
        request = self.with_user(actor).browse(_record_id(payload.get("request_id"), "request_id")).exists()
        if not request:
            raise UserError(_("The refund request does not exist."))
        decision = payload.get("decision")
        if decision == "approve":
            request.action_approve()
        elif decision == "reject":
            request.action_reject()
        elif decision == "cancel":
            request.action_cancel()
        else:
            raise ValidationError(_("The decision must be approve, reject or cancel."))
        return request._srx_cashier_row()


class SrxPatientDeposit(models.Model):
    _inherit = "srx.patient.deposit"

    def _srx_cashier_row(self):
        self.ensure_one()
        return {
            "id": self.id,
            "name": self.name,
            "date": fields.Date.to_string(self.date),
            "state": self.state,
            "amount": self.amount,
            "allocated_amount": self.allocated_amount,
            "available_amount": self.available_amount,
            "currency": self.currency_id.name,
            "payment": self.payment_id.name,
        }

    @api.model
    def srx_cashier_record_deposit(self, payload):
        """Receive a patient deposit in cash through a native customer payment."""
        actor = _conveyed_actor(self.env, payload)
        patient = _patient(self.env, payload.get("patient_uuid"))
        amount = _number(payload.get("amount"), "amount", minimum=0.01)
        # The additional desks own their cash drawer journals (D222); deposits
        # use the company cash journal none of them owns (D227).
        desk_journals = self.env["pos.config"]._srx_extra_cash_payment_methods().journal_id
        journal = self.env["account.journal"].sudo().search(
            [
                ("type", "=", "cash"),
                ("company_id", "=", actor.company_id.id),
                ("id", "not in", desk_journals.ids),
            ],
            limit=2,
        )
        if len(journal) != 1:
            raise UserError(_("The company must have exactly one cash journal for deposits."))
        payment = self.env["account.payment"].with_user(actor).create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": patient.id,
                "amount": amount,
                "journal_id": journal.id,
                "ref": _("Patient deposit"),
            }
        )
        payment.action_post()
        values = {"patient_id": patient.id, "amount": amount, "payment_id": payment.id}
        if payload.get("visit_uuid"):
            values["openmrs_visit_uuid"] = _uuid(payload["visit_uuid"], "visit_uuid")
        deposit = self.with_user(actor).create(values)
        deposit.action_post()
        return deposit._srx_cashier_row()

    @api.model
    def srx_cashier_deposits(self, payload):
        actor = _conveyed_actor(self.env, payload)
        patient = _patient(self.env, payload.get("patient_uuid"))
        deposits = self.with_user(actor).search([("patient_id", "=", patient.id)], limit=MAX_LIST)
        return [deposit._srx_cashier_row() for deposit in deposits]
