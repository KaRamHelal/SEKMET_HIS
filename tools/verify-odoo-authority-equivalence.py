#!/usr/bin/env python3
"""Stateful Odoo half of the optional HIS-0018 authority equivalence verifier.

This file is streamed into ``odoo-bin shell`` by
``verify-odoo-authority-equivalence.sh``.  Every named outcome runs in its own
savepoint and the complete matrix is reported before a non-zero exit.
"""

import hashlib
import json
import os
import traceback
import uuid
from datetime import timedelta

from odoo import fields
from odoo.tools.safe_eval import safe_eval


RELEASE = os.environ.get("SRX_EXPECTED_RELEASE", "unbound-release")
results = []


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def compact(value):
    if value is None:
        return {}
    if isinstance(value, dict):
        return {str(key): compact(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [compact(item) for item in value]
    if hasattr(value, "ids"):
        return value.ids
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def run(outcome, function):
    try:
        with env.cr.savepoint():
            detail = compact(function())
        env.cr.commit()
        results.append(
            {
                "id": outcome,
                "status": "PASS",
                "release": RELEASE,
                "detail": detail,
            }
        )
    except BaseException as error:
        env.cr.rollback()
        results.append(
            {
                "id": outcome,
                "status": "FAIL",
                "release": RELEASE,
                "error": "%s: %s" % (type(error).__name__, error),
                "trace": traceback.format_exc(limit=5),
            }
        )


def patient():
    invoice = env["account.move"].search(
        [("name", "=", "C5BL/2026/00001")], limit=1
    )
    if invoice and invoice.partner_id.srx_openmrs_patient_uuid:
        return invoice.partner_id
    return env["res.partner"].search(
        [
            ("srx_openmrs_patient_uuid", "!=", False),
            ("srx_is_payer", "=", False),
        ],
        limit=1,
    )


def finance_user():
    user = (
        env["res.users"]
        .with_context(active_test=False)
        .search([("login", "ilike", "sekmet-50")], limit=1)
    )
    check(user and user.active, "active sekmet-50 Odoo identity missing")
    return user


def proof_user(login, group_xmlid):
    """Return a non-login audit actor for a live workflow separation proof."""
    Users = env["res.users"].sudo()
    user = Users.with_context(active_test=False).search(
        [("login", "=", login)], limit=1
    )
    group = env.ref(group_xmlid)
    name = login.replace(".", " ").title()
    values = {
        "name": name,
        "login": login,
        "email": "%s@example.invalid" % login,
        "company_id": env.company.id,
        "company_ids": [(6, 0, env.company.ids)],
        "groups_id": [(6, 0, [group.id])],
    }
    if user:
        user.with_context(active_test=True).write(values)
    else:
        user = Users.create({**values, "active": True})
        user.with_context(active_test=True).action_archive()
    check(not user.active, "%s must remain a non-login proof identity" % login)
    return user


def proof_journal():
    Journal = env["account.journal"].with_context(active_test=False)
    journal = Journal.search(
        [("code", "=", "C6BL"), ("company_id", "=", env.company.id)], limit=1
    )
    if not journal:
        values = {
            "name": "HIS-0018 C6 Billing Proof",
            "code": "C6BL",
            "type": "sale",
            "company_id": env.company.id,
            "active": True,
        }
        if "edi_format_ids" in Journal._fields:
            values["edi_format_ids"] = [(5, 0, 0)]
        journal = Journal.create(values)
    if not journal.active:
        journal.active = True
    if "edi_format_ids" in journal._fields and journal.edi_format_ids:
        journal.edi_format_ids = [(5, 0, 0)]
    return journal


def service_product():
    Product = env["product.product"].with_context(active_test=False)
    product = Product.search([("default_code", "=", "C6-RC3-SERVICE")], limit=1)
    if not product:
        product = Product.create(
            {
                "name": "C6 RC3 Hospital Service",
                "default_code": "C6-RC3-SERVICE",
                "type": "service",
                "sale_ok": True,
                "purchase_ok": False,
                "list_price": 100.0,
                "taxes_id": [(5, 0, 0)],
            }
        )
    product.write(
        {"active": True, "sale_ok": True, "taxes_id": [(5, 0, 0)]}
    )
    return product


def ensure_invoice(
    tag,
    amount=100.0,
    state="posted",
    visit_suffix="0003",
    payer=None,
    responsibility="self",
    fiscal_position=None,
):
    Move = env["account.move"].with_context(active_test=False)
    move = Move.search(
        [("ref", "=", tag), ("move_type", "=", "out_invoice")], limit=1
    )
    if not move:
        partner = patient()
        check(partner, "patient partner missing")
        move = Move.create(
            {
                "move_type": "out_invoice",
                "partner_id": partner.id,
                "journal_id": proof_journal().id,
                "invoice_date": fields.Date.today(),
                "ref": tag,
                "srx_openmrs_patient_uuid": partner.srx_openmrs_patient_uuid,
                "srx_openmrs_visit_uuid": "c6000000-0000-4000-8000-%012d"
                % int(visit_suffix),
                "srx_payer_responsibility": responsibility,
                "srx_payer_id": payer.id if payer else False,
                "fiscal_position_id": fiscal_position.id
                if fiscal_position
                else False,
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": service_product().id,
                            "name": tag,
                            "quantity": 1.0,
                            "price_unit": amount,
                            "tax_ids": [(5, 0, 0)],
                        },
                    )
                ],
            }
        )
    if state == "posted" and move.state == "draft":
        move.action_post()
    elif state == "cancel" and move.state == "draft":
        move.button_cancel()
    return move


def mapped_locations():
    Mapping = env["srx.stock.location.mapping"]
    mappings = Mapping.search([("kind", "=", "stock")], order="id")
    check(
        len(mappings) == 6,
        "expected six authoritative location mappings, got %d" % len(mappings),
    )
    ordering = Mapping.search([("kind", "=", "ordering")], order="id")
    check(
        len(ordering) == 10
        and not ordering.location_id
        and set(ordering.serving_mapping_id.mapped("openmrs_uuid"))
        == {"7f65d926-57d6-4402-ae10-a5b3bcbf7986"},
        "expected ten ordering locations served by Main Pharmacy, got %d" % len(ordering),
    )
    return mappings


def stock_foundation():
    Category = env["product.category"]
    category = Category.search(
        [("name", "=", "C6 RC3 FIFO Clinical Stock")], limit=1
    )
    if not category:
        category = Category.create(
            {
                "name": "C6 RC3 FIFO Clinical Stock",
                "property_cost_method": "fifo",
                "property_valuation": "manual_periodic",
            }
        )
    Vendor = env["res.partner"]
    vendor = Vendor.search([("ref", "=", "C6-RC3-VENDOR")], limit=1)
    if not vendor:
        vendor = Vendor.create(
            {
                "name": "C6 RC3 Medical Supplier",
                "ref": "C6-RC3-VENDOR",
                "supplier_rank": 1,
            }
        )
    Product = env["product.product"].with_context(active_test=False)
    product = Product.search([("default_code", "=", "C6-RC3-STOCK")], limit=1)
    if not product:
        product = Product.create(
            {
                "name": "C6 RC3 Tracked Clinical Stock",
                "default_code": "C6-RC3-STOCK",
                "barcode": "2610000000006",
                "type": "product",
                "tracking": "lot",
                "use_expiration_date": True,
                "expiration_time": 365,
                "use_time": 60,
                "removal_time": 30,
                "alert_time": 365,
                "categ_id": category.id,
                "standard_price": 5.0,
                "purchase_ok": True,
                "sale_ok": True,
                "available_in_pos": True,
                "taxes_id": [(5, 0, 0)],
            }
        )
    product.write(
        {
            "active": True,
            "purchase_ok": True,
            "sale_ok": True,
            "tracking": "lot",
            "use_expiration_date": True,
            "categ_id": category.id,
        }
    )
    Supplier = env["product.supplierinfo"]
    supplier = Supplier.search(
        [
            ("partner_id", "=", vendor.id),
            ("product_tmpl_id", "=", product.product_tmpl_id.id),
        ],
        limit=1,
    )
    if not supplier:
        supplier = Supplier.create(
            {
                "partner_id": vendor.id,
                "product_tmpl_id": product.product_tmpl_id.id,
                "product_code": "C6-SUP-STOCK",
                "min_qty": 1.0,
                "price": 5.0,
            }
        )
    Packaging = env["product.packaging"]
    packaging = Packaging.search(
        [
            ("name", "=", "C6 RC3 Box of 10"),
            ("product_id", "=", product.id),
        ],
        limit=1,
    )
    if not packaging:
        values = {
            "name": "C6 RC3 Box of 10",
            "product_id": product.id,
            "qty": 10.0,
        }
        if "purchase" in Packaging._fields:
            values["purchase"] = True
        if "sales" in Packaging._fields:
            values["sales"] = True
        packaging = Packaging.create(values)
    mappings = mapped_locations()
    source = mappings.filtered(lambda item: item.warehouse_code == "WAREH")[
        :1
    ].location_id
    destination = mappings.filtered(
        lambda item: item.openmrs_uuid
        == "184ac7d9-225a-41f8-bac7-c87b1327e1b0"
    )[:1].location_id
    if not destination:
        destination = (mappings.location_id - source)[:1]
    check(
        source and destination and source != destination,
        "proof source/destination mapping missing",
    )
    return product, vendor, supplier, packaging, source, destination


def ensure_purchase_receipt():
    product, vendor, _, _, source, _ = stock_foundation()
    Purchase = env["purchase.order"]
    purchase = Purchase.search(
        [("partner_ref", "=", "C6-RC3-PO-WAREH")], limit=1
    )
    if not purchase:
        purchase = Purchase.create(
            {
                "partner_id": vendor.id,
                "partner_ref": "C6-RC3-PO-WAREH",
                "picking_type_id": source.warehouse_id.in_type_id.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "name": product.display_name,
                            "product_id": product.id,
                            "product_qty": 5.0,
                            "product_uom": product.uom_po_id.id,
                            "price_unit": 5.0,
                            "date_planned": fields.Datetime.now(),
                        },
                    )
                ],
            }
        )
        purchase.button_confirm()
    picking = purchase.picking_ids.sorted("id")[:1]
    check(picking, "purchase order did not create a receipt")
    if picking.state != "done":
        picking.action_confirm()
        picking.action_assign()
        lot = env["stock.lot"].search(
            [
                ("name", "=", "C6-RC3-PO-LOT-001"),
                ("product_id", "=", product.id),
            ],
            limit=1,
        )
        if not lot:
            lot = env["stock.lot"].create(
                {
                    "name": "C6-RC3-PO-LOT-001",
                    "product_id": product.id,
                    "company_id": env.company.id,
                    "expiration_date": fields.Datetime.now()
                    + timedelta(days=180),
                }
            )
        move = picking.move_ids.filtered(lambda item: item.product_id == product)
        lines = move.move_line_ids
        if not lines:
            lines = env["stock.move.line"].create(
                {
                    "move_id": move.id,
                    "picking_id": picking.id,
                    "product_id": product.id,
                    "product_uom_id": product.uom_id.id,
                    "location_id": move.location_id.id,
                    "location_dest_id": move.location_dest_id.id,
                    "lot_id": lot.id,
                    "quantity": 5.0,
                }
            )
        else:
            values = {"lot_id": lot.id, "quantity": 5.0}
            if "picked" in lines._fields:
                values["picked"] = True
            lines.write(values)
        if "picked" in move._fields:
            move.write({"picked": True})
        result = picking.with_context(skip_backorder=True).button_validate()
        if (
            isinstance(result, dict)
            and result.get("res_model") == "stock.immediate.transfer"
        ):
            env["stock.immediate.transfer"].browse(result["res_id"]).process()
    check(picking.state == "done", "purchase receipt is not done")
    return purchase, picking, product, source


def inventory_product():
    Product = env["product.product"].with_context(active_test=False)
    product = Product.search(
        [("default_code", "=", "C6-RC3-INVENTORY")], limit=1
    )
    if not product:
        product = Product.create(
            {
                "name": "C6 RC3 Inventory Count Product",
                "default_code": "C6-RC3-INVENTORY",
                "type": "product",
                "tracking": "none",
                "standard_price": 2.0,
                "purchase_ok": True,
                "sale_ok": True,
            }
        )
    return product


def b01():
    lines = env["sale.order.line"].search(
        [
            (
                "srx_source_resource_type",
                "in",
                ["MedicationRequest", "SupplyRequest"],
            ),
            ("srx_openmrs_location_uuid", "!=", False),
            ("order_id.partner_id.srx_openmrs_patient_uuid", "!=", False),
        ],
        order="id desc",
    )
    line = env["sale.order.line"]
    external_id = env["ir.model.data"]
    mappings_by_product = {}
    for mapping in env["ir.model.data"].search(
        [
            ("module", "=", "init"),
            ("model", "=", "product.product"),
            ("res_id", "in", lines.mapped("product_id").ids),
        ]
    ):
        try:
            if str(uuid.UUID(mapping.name)) == mapping.name:
                mappings_by_product.setdefault(mapping.res_id, mapping)
        except ValueError:
            continue
    for candidate in lines:
        mapping = mappings_by_product.get(candidate.product_id.id)
        if mapping:
            line = candidate
            external_id = mapping
        if external_id:
            break
    check(line, "no retained clinical charge line with a canonical orderable UUID")
    check(external_id, "clinical product has no canonical init orderable UUID")
    price = env["product.product"].srx_get_patient_order_price(
        external_id.name,
        line.order_id.partner_id.srx_openmrs_patient_uuid,
        line.srx_openmrs_location_uuid,
    )
    availability = env["product.product"].srx_get_available_to_dispense(
        external_id.name, line.srx_openmrs_location_uuid
    )
    check(
        price["status"] == "ok"
        and availability["status"] in ("ok", "not-applicable"),
        "bounded hint read failed",
    )
    return {
        "line": line.id,
        "orderable": external_id.name,
        "price": price,
        "availability": availability,
    }


def b02():
    lines = env["sale.order.line"].search(
        [
            (
                "srx_source_resource_type",
                "in",
                ["MedicationRequest", "SupplyRequest"],
            ),
            ("srx_source_resource_uuid", "!=", False),
            ("srx_source_event_id", "!=", False),
        ]
    )
    types = set(lines.mapped("srx_source_resource_type"))
    check(
        {"MedicationRequest", "SupplyRequest"}.issubset(types),
        "both clinical charge sources are not retained",
    )
    medication_versions = lines.filtered(
        lambda line: line.srx_source_resource_type == "MedicationRequest"
        and line.srx_source_resource_version
        and line.srx_source_event_id.endswith(
            ":%s" % line.srx_source_resource_version
        )
    )
    supply_events = lines.filtered(
        lambda line: line.srx_source_resource_type == "SupplyRequest"
        and line.srx_source_event_id
        == "SupplyRequest:%s:0" % line.srx_source_resource_uuid
    )
    check(medication_versions, "no versioned MedicationRequest update retained")
    check(
        supply_events,
        "no canonical SupplyRequest identity retained; OpenMRS orders are immutable",
    )
    aggregate = env["sale.order.line"].read_group(
        [("id", "in", lines.ids)],
        ["product_uom_qty:sum", "srx_source_resource_type"],
        ["srx_source_resource_type"],
    )
    return {
        "count": len(lines),
        "types": sorted(types),
        "versioned_medication_requests": medication_versions.ids,
        "immutable_supply_requests": supply_events.ids,
        "aggregate": aggregate,
    }


def b03():
    draft = ensure_invoice("C6-RC3-B03-DRAFT", 101.0, "draft", "3")
    posted = ensure_invoice("C6-RC3-B03-POSTED", 102.0, "posted", "33")
    cancelled = ensure_invoice("C6-RC3-B03-CANCELLED", 103.0, "cancel", "333")
    check(draft.state == "draft", "draft invoice state incorrect")
    check(posted.state == "posted", "posted invoice state incorrect")
    check(cancelled.state == "cancel", "cancelled invoice state incorrect")
    return {
        "draft": [draft.id, draft.state],
        "posted": [posted.id, posted.name, posted.state],
        "cancelled": [cancelled.id, cancelled.state],
    }


def b04():
    invoice = ensure_invoice("C6-RC3-B04-PAYMENTS", 100.0, "posted", "4")
    journal = env["account.journal"].search(
        [
            ("type", "in", ["cash", "bank"]),
            ("company_id", "=", env.company.id),
        ],
        limit=1,
    )
    check(journal, "cash/bank payment journal missing")
    invoice.invalidate_recordset()
    if invoice.payment_state != "paid":
        residual = invoice.amount_residual
        amount = residual / 2.0 if invoice.payment_state == "not_paid" else residual
        context = {
            "active_model": "account.move",
            "active_ids": invoice.ids,
            "active_id": invoice.id,
        }
        env["account.payment.register"].with_context(**context).create(
            {
                "amount": amount,
                "payment_date": fields.Date.today(),
                "journal_id": journal.id,
            }
        ).action_create_payments()
        invoice.invalidate_recordset()
    if invoice.payment_state != "paid":
        context = {
            "active_model": "account.move",
            "active_ids": invoice.ids,
            "active_id": invoice.id,
        }
        env["account.payment.register"].with_context(**context).create(
            {
                "amount": invoice.amount_residual,
                "payment_date": fields.Date.today(),
                "journal_id": journal.id,
            }
        ).action_create_payments()
        invoice.invalidate_recordset()
    payments = invoice._get_reconciled_payments()
    payments.write(
        {
            "srx_openmrs_patient_uuid": invoice.srx_openmrs_patient_uuid,
            "srx_openmrs_visit_uuid": invoice.srx_openmrs_visit_uuid,
            "srx_tender_type": "cash" if journal.type == "cash" else "bank",
        }
    )
    check(invoice.payment_state == "paid", "invoice did not reach paid")
    check(len(payments) >= 2, "partial then final payment history not retained")
    return {
        "invoice": invoice.id,
        "payment_state": invoice.payment_state,
        "payments": payments.ids,
        "amounts": payments.mapped("amount"),
    }


def b05():
    user = finance_user()
    config = env["pos.config"].search([("active", "=", True)], limit=1)
    check(config and config.payment_method_ids, "active cash point/payment methods missing")
    session = env["pos.session"].search(
        [("name", "ilike", "C6-RC3-B05")], order="id desc", limit=1
    )
    if not session:
        session = env["pos.session"].with_user(user).create(
            {"config_id": config.id, "user_id": user.id, "name": "C6-RC3-B05"}
        )
    if session.state == "opening_control":
        session.with_user(user).set_cashbox_pos(0, "C6 proof opening")
    if session.state != "closed":
        session.with_user(user).action_pos_session_closing_control()
    check(
        session.state == "closed" and session.start_at and session.stop_at,
        "POS session did not open and close",
    )
    return {
        "config": config.id,
        "methods": config.payment_method_ids.ids,
        "session": session.id,
        "state": session.state,
    }


def b06():
    first = ensure_invoice("C6-RC3-B06-SEQ-1", 61.0, "posted", "61")
    second = ensure_invoice("C6-RC3-B06-SEQ-2", 62.0, "posted", "62")
    check(
        first.name != second.name and first.id < second.id,
        "sequential invoice identities not distinct/ordered",
    )
    Report = env["ir.actions.report"].with_context(force_report_rendering=True)
    first_pdf = Report._render_qweb_pdf(
        "account.account_invoices", res_ids=first.id
    )[0]
    second_pdf = Report._render_qweb_pdf(
        "account.account_invoices", res_ids=first.id
    )[0]
    first_html = Report._render_qweb_html(
        "account.account_invoices", first.id
    )[0]
    second_html = Report._render_qweb_html(
        "account.account_invoices", first.id
    )[0]
    first_hash = hashlib.sha256(first_html).hexdigest()
    second_hash = hashlib.sha256(second_html).hexdigest()
    check(
        first_hash == second_hash and len(first_pdf) > 1000,
        "invoice reprint is not semantically stable",
    )
    return {
        "names": [first.name, second.name],
        "stable_html_sha256": first_hash,
        "pdf_bytes": [len(first_pdf), len(second_pdf)],
    }


def b07():
    partner = patient()
    product = service_product()
    approver = finance_user()
    order = env["sale.order"].search(
        [("client_order_ref", "=", "C6-RC3-B07")], limit=1
    )
    if not order:
        order = env["sale.order"].with_user(1).create(
            {
                "partner_id": partner.id,
                "client_order_ref": "C6-RC3-B07",
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_uom_qty": 1.0,
                            "price_unit": 100.0,
                        },
                    )
                ],
            }
        )
    line = order.order_line.filtered(lambda item: not item.display_type)[:1]
    request = env["srx.discount.request"].search(
        [
            ("line_id", "=", line.id),
            ("reason", "=", "C6 retained separate approval"),
        ],
        limit=1,
    )
    if not request:
        request = env["srx.discount.request"].with_user(1).create(
            {
                "line_id": line.id,
                "requested_discount": 7.0,
                "reason": "C6 retained separate approval",
            }
        )
        request.action_submit()
    if request.state == "submitted":
        request.with_user(approver).action_approve()
    check(
        request.state == "approved"
        and request.requester_id != request.approver_id,
        "discount separation failed",
    )
    check(
        line.discount == 7.0 and line.srx_discount_request_id == request,
        "approved discount not applied",
    )
    return {
        "request": request.id,
        "requester": request.requester_id.login,
        "approver": request.approver_id.login,
        "discount": line.discount,
    }


def b08():
    invoice = ensure_invoice("C6-RC3-B08-REFUND", 80.0, "posted", "8")
    approver = finance_user()
    line = invoice.invoice_line_ids.filtered(
        lambda item: item.display_type == "product"
    )[:1]
    request = env["srx.refund.request"].search(
        [
            ("invoice_id", "=", invoice.id),
            ("reason", "=", "C6 retained separate refund approval"),
        ],
        limit=1,
    )
    if not request:
        request = env["srx.refund.request"].with_user(1).create(
            {
                "invoice_id": invoice.id,
                "reason": "C6 retained separate refund approval",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "invoice_line_id": line.id,
                            "quantity": line.quantity / 2.0,
                        },
                    )
                ],
            }
        )
        request.action_submit()
    if request.state == "submitted":
        request.with_user(approver).action_approve()
    if request.credit_note_id.state == "draft":
        request.credit_note_id.with_user(approver).action_post()
    check(
        request.state == "approved"
        and request.requester_id != request.approver_id,
        "refund separation failed",
    )
    check(
        request.credit_note_id.state == "posted"
        and request.credit_note_id.reversed_entry_id == invoice,
        "linked credit note failed",
    )
    return {
        "request": request.id,
        "requester": request.requester_id.login,
        "approver": request.approver_id.login,
        "credit_note": [request.credit_note_id.id, request.credit_note_id.name],
    }


def b09():
    Payer = env["res.partner"]
    payer = Payer.search([("ref", "=", "C6-RC3-PAYER")], limit=1)
    if not payer:
        payer = Payer.create(
            {
                "name": "C6 RC3 Payer",
                "ref": "C6-RC3-PAYER",
                "srx_is_payer": True,
            }
        )
    fiscal = env["account.fiscal.position"].search(
        [("name", "=", "C6 RC3 Exempt")], limit=1
    )
    if not fiscal:
        fiscal = env["account.fiscal.position"].create(
            {"name": "C6 RC3 Exempt", "auto_apply": False}
        )
    invoice = ensure_invoice(
        "C6-RC3-B09-PAYER-EXEMPT",
        90.0,
        "posted",
        "9",
        payer,
        "commercial",
        fiscal,
    )
    check(
        invoice.srx_payer_id == payer
        and invoice.srx_payer_responsibility == "commercial",
        "payer policy not retained",
    )
    check(
        invoice.fiscal_position_id == fiscal and invoice.amount_tax == 0,
        "exemption fiscal position not applied",
    )
    return {
        "payer": payer.id,
        "fiscal_position": fiscal.id,
        "invoice": invoice.id,
        "tax": invoice.amount_tax,
    }


def b10():
    partner = patient()
    orders = env["sale.order"].search_read(
        [("srx_openmrs_patient_uuid", "=", partner.srx_openmrs_patient_uuid)],
        ["name", "srx_openmrs_visit_uuid", "srx_charge_state"],
    )
    invoices = env["account.move"].search_read(
        [
            (
                "srx_openmrs_patient_uuid",
                "=",
                partner.srx_openmrs_patient_uuid,
            ),
            ("move_type", "in", ["out_invoice", "out_refund"]),
        ],
        [
            "name",
            "srx_openmrs_visit_uuid",
            "state",
            "payment_state",
            "amount_total",
        ],
    )
    check(orders and invoices, "patient/visit financial status has no retained Odoo data")
    return {
        "patient": partner.srx_openmrs_patient_uuid,
        "orders": len(orders),
        "invoices": len(invoices),
        "external_gate": "B10 REST/O3 follows without source change",
    }


def b10b():
    partner = patient()
    domain = [
        ("srx_openmrs_patient_uuid", "=", partner.srx_openmrs_patient_uuid),
        ("move_type", "in", ["out_invoice", "out_refund"]),
    ]
    history = env["account.move"].search_read(
        domain,
        [
            "name",
            "invoice_date",
            "srx_openmrs_visit_uuid",
            "state",
            "payment_state",
            "amount_total",
        ],
        order="invoice_date desc,id desc",
    )
    metrics = env["account.move"].read_group(
        domain,
        ["amount_total:sum", "id:count"],
        ["state", "payment_state"],
        lazy=False,
    )
    visits = sorted(
        set(
            value
            for value in [row["srx_openmrs_visit_uuid"] for row in history]
            if value
        )
    )
    check(history and metrics and visits, "invoice history/search/visit analysis empty")
    return {
        "history_count": len(history),
        "visit_count": len(visits),
        "metrics": metrics,
    }


def b11():
    partner = patient()
    Payer = env["res.partner"]
    payer = Payer.search([("ref", "=", "C6-RC3-CLAIMS-PAYER")], limit=1)
    if not payer:
        payer = Payer.create(
            {
                "name": "C6 RC3 Claims Payer",
                "ref": "C6-RC3-CLAIMS-PAYER",
                "srx_is_payer": True,
            }
        )
    plan = env["srx.payer.plan"].search(
        [("external_identifier", "=", "C6-RC3-PLAN")], limit=1
    )
    if not plan:
        plan = env["srx.payer.plan"].create(
            {
                "name": "C6 RC3 Commercial Plan",
                "payer_id": payer.id,
                "payer_type": "commercial",
                "external_identifier": "C6-RC3-PLAN",
                "coverage_percent": 80.0,
                "patient_percent": 20.0,
                "requires_eligibility": True,
                "requires_authorization": True,
            }
        )
    coverage = env["srx.patient.coverage"].search(
        [("member_identifier", "=", "C6-RC3-MEMBER")], limit=1
    )
    if not coverage:
        coverage = env["srx.patient.coverage"].create(
            {
                "patient_id": partner.id,
                "plan_id": plan.id,
                "member_identifier": "C6-RC3-MEMBER",
                "subscriber_name": partner.name,
                "valid_from": fields.Date.today() - timedelta(days=1),
                "valid_to": fields.Date.today() + timedelta(days=365),
                "fhir_coverage": {"resourceType": "Coverage", "status": "active"},
            }
        )
    eligibility = env["srx.eligibility.check"].search(
        [("request_identifier", "=", "C6-RC3-ELIGIBILITY")], limit=1
    )
    if not eligibility:
        eligibility = env["srx.eligibility.check"].create(
            {
                "coverage_id": coverage.id,
                "openmrs_visit_uuid": "c6000000-0000-4000-8000-000000000011",
                "request_identifier": "C6-RC3-ELIGIBILITY",
                "outcome": "eligible",
                "request_fhir": {"resourceType": "CoverageEligibilityRequest"},
                "response_fhir": {
                    "resourceType": "CoverageEligibilityResponse",
                    "outcome": "complete",
                },
                "response_date": fields.Datetime.now(),
            }
        )
    authorization = env["srx.prior.authorization"].search(
        [("request_identifier", "=", "C6-RC3-AUTH")], limit=1
    )
    if not authorization:
        authorization = env["srx.prior.authorization"].create(
            {
                "coverage_id": coverage.id,
                "openmrs_visit_uuid": "c6000000-0000-4000-8000-000000000011",
                "request_identifier": "C6-RC3-AUTH",
                "authorization_identifier": "C6-RC3-AUTHORIZED",
                "state": "approved",
                "approved_amount": 500.0,
                "valid_to": fields.Date.today() + timedelta(days=60),
                "request_fhir": {"resourceType": "Claim"},
                "response_fhir": {
                    "resourceType": "ClaimResponse",
                    "outcome": "complete",
                },
            }
        )
    check(
        eligibility.outcome == "eligible" and authorization.state == "approved",
        "coverage workflow not active",
    )
    return {
        "plan": plan.id,
        "coverage": coverage.id,
        "eligibility": eligibility.id,
        "authorization": authorization.id,
    }


def b12():
    invoice = ensure_invoice("C6-RC3-B12-FHIR", 120.0, "posted", "12")
    facade_group = env.ref(
        "srx_hospital_finance.group_srx_financial_read_facade"
    )
    application_user = env.ref("base.user_admin")
    check(
        facade_group in application_user.groups_id,
        "internal Invoice read identity lacks bounded group",
    )
    row = invoice.with_user(application_user).read(
        ["name", "state", "payment_state", "amount_total", "invoice_line_ids"]
    )[0]
    check(row["invoice_line_ids"], "FHIR source invoice has no projected lines")
    return {
        "invoice_id": invoice.id,
        "invoice_name": invoice.name,
        "source_fields": sorted(row),
        "external_gate": "B12 FHIR read/search follows without source change",
    }


def s01():
    product, vendor, supplier, packaging, _, _ = stock_foundation()
    check(
        product.default_code and product.barcode and product.uom_id and product.uom_po_id,
        "stock references/UOM incomplete",
    )
    check(
        supplier.partner_id == vendor and packaging.qty == 10,
        "vendor/packaging incomplete",
    )
    return {
        "product": product.id,
        "ref": product.default_code,
        "uom": product.uom_id.name,
        "packaging": packaging.id,
        "vendor": vendor.id,
    }


def s02():
    mappings = mapped_locations()
    warehouses = mappings.location_id.mapped("warehouse_id")
    operations = env["stock.picking.type"].search(
        [("warehouse_id", "in", warehouses.ids), ("active", "=", True)]
    )
    check(
        all(
            item.location_id.usage == "internal" and item.location_id.active
            for item in mappings
        ),
        "mapped location tree invalid",
    )
    check(
        {"incoming", "outgoing", "internal"}.issubset(set(operations.mapped("code"))),
        "native operation types incomplete",
    )
    return {
        "mappings": [
            {"uuid": item.openmrs_uuid, "location": item.location_id.complete_name}
            for item in mappings
        ],
        "operations": len(operations),
    }


def s03():
    names = [
        "Billing Cashier",
        "Finance Officer",
        "Pharmacist",
        "Storekeeper",
        "Inventory Manager",
        "Procurement Officer",
    ]
    groups = env["res.groups"].search([("name", "in", names)])
    check(set(groups.mapped("name")) == set(names), "six ordinary role groups incomplete")
    scoped = {}
    for group in groups:
        scoped[group.name] = {
            "locations": group.srx_stock_location_ids.ids,
            "operations": group.srx_stock_picking_type_ids.ids,
        }
    check(
        scoped["Storekeeper"]["locations"]
        and scoped["Inventory Manager"]["operations"],
        "stock scopes not configured",
    )
    return scoped


def s07():
    purchase, picking, product, _ = ensure_purchase_receipt()
    lines = picking.move_line_ids.filtered(lambda item: item.product_id == product)
    check(lines and all(lines.mapped("lot_id")), "purchase receipt lacks retained lot")
    check(
        product.standard_price >= 0
        and picking.state == "done"
        and purchase.state in ("purchase", "done"),
        "purchase/cost/receipt state invalid",
    )
    pdf = env["ir.actions.report"]._render_qweb_pdf(
        "stock.action_report_picking", res_ids=picking.id
    )[0]
    check(len(pdf) > 1000, "goods-received document did not render")
    return {
        "po": purchase.name,
        "receipt": picking.name,
        "lots": lines.lot_id.mapped("name"),
        "cost": product.standard_price,
        "grn_sha256": hashlib.sha256(pdf).hexdigest(),
    }


def s04():
    _, _, product, source = ensure_purchase_receipt()
    destination = stock_foundation()[5]
    reserve = env["stock.picking"].search(
        [
            ("origin", "=", "C6-RC3-S04-RESERVATION"),
            ("state", "not in", ("cancel", "done")),
        ],
        order="id desc",
        limit=1,
    )
    if not reserve:
        picking_type = source.warehouse_id.int_type_id
        reserve = env["stock.picking"].create(
            {
                "origin": "C6-RC3-S04-RESERVATION",
                "picking_type_id": picking_type.id,
                "location_id": source.id,
                "location_dest_id": destination.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "name": product.display_name,
                            "product_id": product.id,
                            "product_uom_qty": 1.0,
                            "product_uom": product.uom_id.id,
                            "location_id": source.id,
                            "location_dest_id": destination.id,
                        },
                    )
                ],
            }
        )
    if reserve.state == "draft":
        reserve.action_confirm()
    if reserve.state != "assigned":
        reserve.action_assign()
    quants = env["stock.quant"].search(
        [
            ("product_id", "=", product.id),
            ("location_id", "=", source.id),
            ("lot_id", "!=", False),
        ]
    )
    valuations = env["stock.valuation.layer"].search(
        [("product_id", "=", product.id)]
    )
    moves = env["stock.move"].search(
        [("product_id", "=", product.id), ("state", "=", "done")]
    )
    check(quants and sum(quants.mapped("quantity")) > 0, "lot/location on-hand missing")
    check(sum(quants.mapped("reserved_quantity")) > 0, "native reservation missing")
    check(moves and valuations, "native move/valuation history missing")
    return {
        "quants": quants.ids,
        "onhand": sum(quants.mapped("quantity")),
        "reserved": sum(quants.mapped("reserved_quantity")),
        "moves": len(moves),
        "valuation_layers": len(valuations),
    }


def s05():
    _, _, product, source = ensure_purchase_receipt()
    lot = env["stock.lot"].search(
        [
            ("name", "=", "C6-RC3-PO-LOT-001"),
            ("product_id", "=", product.id),
        ],
        limit=1,
    )
    check(lot and lot.expiration_date and lot.removal_date, "expiry/removal lineage missing")
    lot.write(
        {
            "alert_date": fields.Datetime.now() - timedelta(days=1),
            "product_expiry_reminded": False,
        }
    )
    env["stock.lot"]._alert_date_exceeded()
    activity_type = env.ref("product_expiry.mail_activity_type_alert_date_reached")
    activities = env["mail.activity"].search(
        [
            ("res_model_id", "=", env["ir.model"]._get_id("stock.lot")),
            ("res_id", "=", lot.id),
            ("activity_type_id", "=", activity_type.id),
        ]
    )
    check(activities and lot.product_expiry_reminded, "expiry activity was not scheduled")
    check(source.removal_strategy_id.method == "fefo", "FEFO removal strategy missing")
    return {
        "lot": lot.id,
        "expiration": lot.expiration_date,
        "removal": lot.removal_date,
        "activities": activities.ids,
        "strategy": source.removal_strategy_id.method,
    }


def s06():
    product = inventory_product()
    source = stock_foundation()[4]
    quant = env["stock.quant"].search(
        [
            ("product_id", "=", product.id),
            ("location_id", "=", source.id),
            ("lot_id", "=", False),
        ],
        limit=1,
    )
    if not quant:
        quant = env["stock.quant"].with_context(inventory_mode=True).create(
            {
                "product_id": product.id,
                "location_id": source.id,
                "inventory_quantity": 5.0,
            }
        )
        quant.action_apply_inventory()
    quant = env["stock.quant"].browse(quant.id)
    if quant.quantity != 7.0:
        quant.with_context(inventory_mode=True).write({"inventory_quantity": 7.0})
        quant.action_apply_inventory()
    moves = env["stock.move"].search(
        [
            ("product_id", "=", product.id),
            ("is_inventory", "=", True),
            ("state", "=", "done"),
        ]
    )
    check(quant.quantity == 7.0 and moves, "opening stock/stocktake adjustment not audited")
    return {
        "product": product.id,
        "quant": quant.id,
        "quantity": quant.quantity,
        "audit_moves": moves.ids,
    }


def s08():
    product = inventory_product()
    _, _, _, _, source, _ = stock_foundation()
    destination = mapped_locations().filtered(
        lambda item: item.openmrs_uuid
        == "7f65d926-57d6-4402-ae10-a5b3bcbf7986"
    )[:1].location_id
    check(destination, "Main Pharmacy destination mapping missing")
    requisition = env["srx.stock.requisition"].search(
        [("reason", "=", "C6-RC3 ward replenishment")], limit=1
    )
    requester = proof_user(
        "c6.proof.pharmacist", "srx_hospital_finance.group_srx_pharmacist"
    )
    approver = proof_user(
        "c6.proof.inventory.manager",
        "srx_hospital_finance.group_srx_inventory_manager",
    )
    storekeeper = proof_user(
        "c6.proof.storekeeper", "srx_hospital_finance.group_srx_storekeeper"
    )
    if not requisition:
        requisition = env["srx.stock.requisition"].with_user(requester).create(
            {
                "source_location_id": source.id,
                "destination_location_id": destination.id,
                "picking_type_id": source.warehouse_id.int_type_id.id,
                "reason": "C6-RC3 ward replenishment",
                "line_ids": [
                    (
                        0,
                        0,
                        {"product_id": product.id, "requested_quantity": 2.0},
                    )
                ],
            }
        )
        requisition.with_user(requester).action_submit()
    if requisition.state == "submitted":
        requisition.line_ids.with_user(approver).write({"approved_quantity": 1.0})
        requisition.with_user(approver).action_approve()
    if not requisition.picking_id:
        requisition.with_user(storekeeper).action_create_transfer()
    picking = requisition.with_user(storekeeper).picking_id
    if picking.state != "done":
        if "picked" in picking.move_line_ids._fields:
            picking.move_line_ids.write({"picked": True})
        picking.with_context(skip_backorder=True).button_validate()
    if requisition.state != "fulfilled":
        requisition.with_user(storekeeper).action_mark_fulfilled()
    check(
        requisition.state == "fulfilled"
        and requisition.requester_id != requisition.approver_id,
        "requisition separation/fulfillment failed",
    )
    return {
        "requisition": requisition.id,
        "requester": requisition.requester_id.login,
        "approver": requisition.approver_id.login,
        "storekeeper": storekeeper.login,
        "picking": picking.id,
    }


def s09():
    reserve = env["stock.picking"].search(
        [("origin", "=", "C6-RC3-S04-RESERVATION")],
        order="id desc",
        limit=1,
    )
    check(reserve, "reservation picking missing")
    if reserve.state not in ("cancel", "done"):
        reserve.action_cancel()
    requisition = env["srx.stock.requisition"].search(
        [
            ("reason", "=", "C6-RC3 ward replenishment"),
            ("state", "=", "fulfilled"),
        ],
        limit=1,
    )
    check(
        requisition and requisition.picking_id.state == "done",
        "fulfilled transfer missing",
    )
    original = requisition.picking_id
    returned = env["stock.picking"].search(
        [("return_id", "=", original.id)], limit=1
    )
    if not returned:
        context = {
            "active_model": "stock.picking",
            "active_id": original.id,
            "active_ids": original.ids,
        }
        wizard = env["stock.return.picking"].with_context(**context).create({})
        action = wizard.create_returns()
        returned = env["stock.picking"].browse(action["res_id"])
    if returned.state != "done":
        if "picked" in returned.move_line_ids._fields:
            returned.move_line_ids.write({"picked": True})
        returned.with_context(skip_backorder=True).button_validate()
    check(
        reserve.state == "cancel" and returned.state == "done",
        "cancel/return state invalid",
    )
    check(returned.return_id == original, "return lineage missing")
    return {
        "cancelled": reserve.id,
        "transfer": original.id,
        "return": returned.id,
        "states": [reserve.state, original.state, returned.state],
    }


def s10():
    product = inventory_product()
    source = stock_foundation()[4]
    scrap = env["stock.scrap"].search(
        [("origin", "=", "C6-RC3-DAMAGED-EXPIRED")], limit=1
    )
    if not scrap:
        scrap = env["stock.scrap"].create(
            {
                "origin": "C6-RC3-DAMAGED-EXPIRED",
                "product_id": product.id,
                "product_uom_id": product.uom_id.id,
                "location_id": source.id,
                "scrap_qty": 1.0,
            }
        )
    if scrap.state != "done":
        result = scrap.action_validate()
        check(result is True, "scrap returned insufficient-quantity wizard")
    check(
        scrap.state == "done"
        and scrap.move_ids.filtered(lambda item: item.scrapped and item.state == "done"),
        "native disposal move missing",
    )
    return {"scrap": scrap.id, "move": scrap.move_ids.ids, "state": scrap.state}


def clinical_outcome(resource_type):
    events = env["srx.clinical.fulfillment.event"].search(
        [
            ("resource_type", "=", resource_type),
            ("state", "=", "applied"),
            ("picking_ids", "!=", False),
        ]
    )
    check(events, "no applied retained %s effect" % resource_type)
    latest = events.sorted("id")[-1]
    done = latest.picking_ids.filtered(lambda item: item.state == "done")
    check(
        done and latest.sale_order_line_id,
        "retained clinical effect lacks native picking/correlation",
    )
    return {
        "event": latest.event_id,
        "effect": latest.effect_quantity,
        "aggregate": latest.aggregate_quantity,
        "pickings": done.ids,
        "line": latest.sale_order_line_id.id,
    }


def s11():
    return clinical_outcome("MedicationDispense")


def s12():
    return clinical_outcome("MedicalSupplyDispense")


def s13():
    product = inventory_product()
    source = stock_foundation()[4]
    Orderpoint = env["stock.warehouse.orderpoint"]
    point = Orderpoint.search([("name", "=", "C6-RC3-LOW-STOCK")], limit=1)
    if not point:
        values = {
            "name": "C6-RC3-LOW-STOCK",
            "product_id": product.id,
            "location_id": source.id,
            "product_min_qty": 10.0,
            "product_max_qty": 15.0,
        }
        if "trigger" in Orderpoint._fields:
            values["trigger"] = "manual"
        point = Orderpoint.create(values)
    point.invalidate_recordset()
    lots = env["stock.lot"].search([("product_expiry_reminded", "=", True)])
    activities = env["mail.activity"].search(
        [
            (
                "activity_type_id",
                "=",
                env.ref("product_expiry.mail_activity_type_alert_date_reached").id,
            )
        ]
    )
    check(point.qty_to_order > 0, "low-stock replenishment quantity not raised")
    check(lots and activities, "expiry notification evidence missing")
    return {
        "orderpoint": point.id,
        "qty_to_order": point.qty_to_order,
        "expiry_lots": lots.ids,
        "expiry_activities": activities.ids,
    }


def s14():
    purchase, picking, _, _ = ensure_purchase_receipt()
    Landed = env["stock.landed.cost"]
    cost = Landed.search([("description", "=", "C6-RC3 landed cost")], limit=1)
    if not cost:
        cost_product = env["product.product"].search(
            [("default_code", "=", "C6-RC3-FREIGHT")], limit=1
        )
        if not cost_product:
            cost_product = env["product.product"].create(
                {
                    "name": "C6 RC3 Freight",
                    "default_code": "C6-RC3-FREIGHT",
                    "type": "service",
                    "landed_cost_ok": True,
                    "purchase_ok": True,
                    "sale_ok": False,
                }
            )
        cost = Landed.create(
            {
                "description": "C6-RC3 landed cost",
                "picking_ids": [(6, 0, picking.ids)],
                "cost_lines": [
                    (
                        0,
                        0,
                        {
                            "name": "C6 freight",
                            "product_id": cost_product.id,
                            "price_unit": 5.0,
                            "split_method": "by_quantity",
                        },
                    )
                ],
            }
        )
    if cost.state == "draft":
        cost.compute_landed_cost()
        cost.button_validate()
    check(
        cost.state == "done" and cost.valuation_adjustment_lines,
        "landed cost not posted",
    )
    check(
        purchase.state in ("purchase", "done") and picking.state == "done",
        "procurement receipt not complete",
    )
    return {
        "po": purchase.id,
        "receipt": picking.id,
        "landed_cost": cost.id,
        "adjustments": cost.valuation_adjustment_lines.ids,
    }


def import_one(model, file_name, content, import_fields):
    Wizard = env["base_import.import"].with_context(inventory_mode=True)
    wizard = Wizard.create(
        {
            "res_model": model,
            "file": content.encode("utf-8"),
            "file_name": file_name,
            "file_type": "text/csv",
        }
    )
    options = {
        "date_format": "",
        "datetime_format": "",
        "quoting": '"',
        "separator": ",",
        "float_decimal_separator": ".",
        "float_thousand_separator": ",",
        "has_headers": True,
    }
    preview = wizard.parse_preview(dict(options))
    options.update(preview.get("options", {}))
    result = wizard.execute_import(import_fields, [], options)
    errors = [
        message
        for message in result.get("messages", [])
        if message.get("type") == "error"
    ]
    check(not errors, "%s import errors: %s" % (model, errors))
    return result.get("ids", [])


def ensure_xmlid(name, model, res_id):
    record = env["ir.model.data"].search(
        [("module", "=", "init"), ("name", "=", name)], limit=1
    )
    if not record:
        record = env["ir.model.data"].create(
            {
                "module": "init",
                "name": name,
                "model": model,
                "res_id": res_id,
                "noupdate": True,
            }
        )
    else:
        check(
            record.model == model and record.res_id == res_id,
            "conflicting import external id %s" % name,
        )
    return "init.%s" % name


def s15():
    template = env["product.template"].search(
        [("default_code", "=", "C6-RC3-IMPORTED")], limit=1
    )
    product_ids = []
    if not template:
        product_ids = import_one(
            "product.template",
            "c6-products.csv",
            "name,Internal Reference,Product Type\n"
            "C6 RC3 Imported Product,C6-RC3-IMPORTED,Storable Product\n",
            ["name", "default_code", "type"],
        )
        template = env["product.template"].search(
            [("default_code", "=", "C6-RC3-IMPORTED")], limit=1
        )
    check(template and template.product_variant_id, "native product import missing")
    product = template.product_variant_id
    product.write({"tracking": "lot", "use_expiration_date": True})
    product_external_id = ensure_xmlid(
        "c6_rc3_import_product", "product.product", product.id
    )
    source = stock_foundation()[4]
    location_external_id = ensure_xmlid(
        "c6_rc3_import_location", "stock.location", source.id
    )
    lot = env["stock.lot"].search(
        [
            ("name", "=", "C6-RC3-IMPORTED-LOT"),
            ("product_id", "=", product.id),
        ],
        limit=1,
    )
    lot_ids = []
    if not lot:
        lot_ids = import_one(
            "stock.lot",
            "c6-lots.csv",
            "Lot/Serial Number,Product\nC6-RC3-IMPORTED-LOT,%s\n"
            % product_external_id,
            ["name", "product_id/id"],
        )
        lot = env["stock.lot"].search(
            [
                ("name", "=", "C6-RC3-IMPORTED-LOT"),
                ("product_id", "=", product.id),
            ],
            limit=1,
        )
    check(lot, "native lot import missing")
    quant = env["stock.quant"].search(
        [
            ("product_id", "=", product.id),
            ("location_id", "=", source.id),
            ("lot_id", "=", lot.id),
        ],
        limit=1,
    )
    quant_ids = []
    if not quant:
        lot_external_id = ensure_xmlid("c6_rc3_import_lot", "stock.lot", lot.id)
        quant_ids = import_one(
            "stock.quant",
            "c6-opening-inventory.csv",
            "Product,Location,Lot/Serial Number,Counted Quantity\n%s,%s,%s,3\n"
            % (product_external_id, location_external_id, lot_external_id),
            [
                "product_id/id",
                "location_id/id",
                "lot_id/id",
                "inventory_quantity",
            ],
        )
        quant = env["stock.quant"].search(
            [
                ("product_id", "=", product.id),
                ("location_id", "=", source.id),
                ("lot_id", "=", lot.id),
            ],
            limit=1,
        )
        if quant and quant.inventory_quantity_set:
            quant.action_apply_inventory()
    check(quant and quant.quantity == 3.0, "native opening-inventory import not applied")
    return {
        "product_template": template.id,
        "lot": lot.id,
        "quant": quant.id,
        "created_ids": {
            "product": product_ids,
            "lot": lot_ids,
            "quant": quant_ids,
        },
    }


WAREHOUSE_ACTIONS = [
    "action_srx_stock_status_report",
    "action_srx_stock_consumption_report",
    "action_srx_stock_receipt_report",
    "action_srx_stock_issue_report",
    "action_srx_stock_forecast_report",
    "action_srx_stock_expiry_report",
    "action_srx_stock_out_report",
    "action_srx_stock_transfer_out_report",
    "action_srx_stock_transfer_in_report",
    "action_srx_most_least_moving_report",
]
CLINICAL_ACTIONS = [
    "action_srx_dispensing_logs",
    "action_srx_prescribed_drugs",
    "action_srx_fulfilled_prescriptions",
    "action_srx_non_fulfilled_prescriptions",
]


def execute_actions(names, require_fixed_context=True):
    evidence = []
    for name in names:
        action = env.ref("srx_hospital_finance.%s" % name)
        domain = safe_eval(action.domain or "[]")
        context = safe_eval(action.context or "{}")
        count = env[action.res_model].search_count(domain)
        if require_fixed_context:
            check(
                context.get("create") is False
                and context.get("edit") is False
                and context.get("delete") is False,
                "%s is not fixed read-only" % name,
            )
        evidence.append(
            {"xmlid": name, "model": action.res_model, "count": count}
        )
    return evidence


def s16():
    rows = execute_actions(WAREHOUSE_ACTIONS)
    check(len(rows) == 10, "ten warehouse reports not executed")
    return rows


def s17():
    rows = execute_actions(CLINICAL_ACTIONS, require_fixed_context=False)
    check(
        len(rows) == 4 and sum(row["count"] for row in rows) > 0,
        "four clinical report actions did not execute against retained data",
    )
    return rows


def s18():
    _, picking, _, _ = ensure_purchase_receipt()
    reports = {
        "picking": env.ref("stock.action_report_picking").id,
        "delivery": env.ref("stock.action_report_delivery").id,
    }
    picking_pdf = env["ir.actions.report"]._render_qweb_pdf(
        "stock.action_report_picking", res_ids=picking.id
    )[0]
    move_history = env.ref("stock.stock_move_line_action")
    location_actions = env["ir.actions.act_window"].search(
        [("res_model", "=", "stock.location")]
    )
    overview = env["ir.actions.act_window"].search(
        [("res_model", "=", "stock.picking.type")], limit=1
    )
    check(
        len(picking_pdf) > 1000
        and move_history
        and overview
        and location_actions,
        "inventory overview/document/card surfaces incomplete",
    )
    return {
        "overview_action": overview.id,
        "picking_report_sha256": hashlib.sha256(picking_pdf).hexdigest(),
        "move_history_action": move_history.id,
        "location_actions": location_actions.ids,
        "reports": reports,
    }


def s19():
    modules = env["ir.module.module"].search(
        [
            (
                "name",
                "in",
                ["stock", "purchase_stock", "product_expiry", "srx_hospital_finance"],
            )
        ]
    )
    check(
        len(modules) == 4 and all(state == "installed" for state in modules.mapped("state")),
        "native stock modules not installed",
    )
    crons = env["ir.cron"].with_context(active_test=False).search(
        [
            "|",
            "|",
            ("name", "ilike", "scheduler"),
            ("name", "ilike", "procurement"),
            ("name", "ilike", "expiration"),
        ]
    )
    active = crons.filtered("active")
    sample = env["stock.picking"].search_read([], ["name", "state"], limit=5)
    settings = env["res.config.settings"].default_get(
        ["group_stock_multi_locations", "group_stock_adv_location"]
    )
    check(active and sample and isinstance(settings, dict), "native search/settings/scheduled health failed")
    return {
        "active_crons": [{"id": item.id, "name": item.name} for item in active],
        "search_rows": len(sample),
        "settings": settings,
    }


ordered = [
    ("B01", b01),
    ("B02", b02),
    ("B03", b03),
    ("B04", b04),
    ("B05", b05),
    ("B06", b06),
    ("B07", b07),
    ("B08", b08),
    ("B09", b09),
    ("B10", b10),
    ("B10B", b10b),
    ("B11", b11),
    ("B12", b12),
    ("S01", s01),
    ("S02", s02),
    ("S03", s03),
    ("S07", s07),
    ("S04", s04),
    ("S05", s05),
    ("S06", s06),
    ("S08", s08),
    ("S09", s09),
    ("S10", s10),
    ("S11", s11),
    ("S12", s12),
    ("S13", s13),
    ("S14", s14),
    ("S15", s15),
    ("S16", s16),
    ("S17", s17),
    ("S18", s18),
    ("S19", s19),
]

selected_outcomes = {
    item.strip()
    for item in os.environ.get("SRX_OUTCOMES", "").split(",")
    if item.strip()
}
unknown_outcomes = selected_outcomes - {outcome for outcome, _ in ordered}
if unknown_outcomes:
    raise SystemExit("unknown SRX_OUTCOMES: %s" % sorted(unknown_outcomes))
for outcome, function in ordered:
    if not selected_outcomes or outcome in selected_outcomes:
        run(outcome, function)

summary = {
    "matrix": "HIS-0018-C6-ODOO-NATIVE",
    "release": RELEASE,
    "total": len(results),
    "passed": sum(1 for row in results if row["status"] == "PASS"),
    "failed": sum(1 for row in results if row["status"] == "FAIL"),
    "results": results,
}
print("C6_MATRIX_JSON=" + json.dumps(summary, sort_keys=True, default=str))
if summary["failed"]:
    raise SystemExit(1)
