import logging

from odoo import models


_logger = logging.getLogger(__name__)


class PosOrder(models.Model):
    _inherit = "pos.order"

    def action_pos_order_paid(self):
        result = super().action_pos_order_paid()
        for order in self:
            try:
                with self.env.cr.savepoint():
                    self.env["srx.eta.receipt"].prepare_from_pos(order)
            except Exception:
                # Receipt preparation is secondary to a payment already
                # collected by Odoo. A preparation failure must not turn it
                # into a second charge attempt at the till.
                _logger.exception("Could not prepare ETA eReceipt for POS order %s", order.name)
        return result
