"""Delete OpenMRS patient projections through the owning Odoo ORM."""

patients = env["res.partner"].search([("srx_openmrs_patient_uuid", "!=", False)])
moves = env["account.move"].search([("partner_id", "in", patients.ids)])
posted = moves.filtered(lambda move: move.state != "draft")
if posted:
    raise RuntimeError("posted patient accounting moves exist; reset refused")
moves.unlink()

pickings = env["stock.picking"].search([("partner_id", "in", patients.ids)])
done = pickings.filtered(lambda picking: picking.state == "done")
if done:
    raise RuntimeError("completed patient stock pickings exist; reset refused")
for picking in pickings.filtered(lambda item: item.state not in ("draft", "cancel")):
    picking.action_cancel()
pickings.unlink()

orders = env["sale.order"].search([("partner_id", "in", patients.ids)])
for order in orders.filtered(lambda item: item.state not in ("draft", "cancel")):
    order.action_cancel()
orders.unlink()
patients.unlink()
env.cr.commit()

remaining = env["res.partner"].search_count([("srx_openmrs_patient_uuid", "!=", False)])
if remaining:
    raise RuntimeError("patient partners remain after reset: %s" % remaining)
print("ODOO_RESET=PASS patient_projections=0")
