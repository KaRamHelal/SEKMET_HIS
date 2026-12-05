from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_compare


REQUESTER_GROUPS = (
    "srx_hospital_finance.group_srx_pharmacist",
    "srx_hospital_finance.group_srx_storekeeper",
    "srx_hospital_finance.group_srx_inventory_manager",
    "srx_hospital_finance.group_srx_procurement_officer",
)
INVENTORY_MANAGER_GROUP = "srx_hospital_finance.group_srx_inventory_manager"
STOREKEEPER_GROUP = "srx_hospital_finance.group_srx_storekeeper"
_REQUISITION_WORKFLOW_SENTINEL = object()


class SrxStockRequisition(models.Model):
    _name = "srx.stock.requisition"
    _description = "Hospital Stock Requisition"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(default="New", readonly=True, copy=False, index=True)
    requester_id = fields.Many2one(
        "res.users", required=True, default=lambda self: self.env.user, readonly=True, index=True
    )
    requested_at = fields.Datetime(readonly=True, copy=False)
    approver_id = fields.Many2one("res.users", readonly=True, copy=False, index=True)
    decided_at = fields.Datetime(readonly=True, copy=False)
    source_location_id = fields.Many2one(
        "stock.location",
        required=True,
        ondelete="restrict",
        domain="[('usage', '=', 'internal'), ('srx_openmrs_location_uuid', '!=', False)]",
    )
    destination_location_id = fields.Many2one(
        "stock.location",
        required=True,
        ondelete="restrict",
        domain="[('usage', '=', 'internal'), ('srx_openmrs_location_uuid', '!=', False)]",
    )
    picking_type_id = fields.Many2one(
        "stock.picking.type",
        string="Internal Operation Type",
        required=True,
        ondelete="restrict",
        domain="[('code', '=', 'internal')]",
    )
    line_ids = fields.One2many("srx.stock.requisition.line", "requisition_id", string="Products")
    reason = fields.Text(required=True)
    decision_note = fields.Text(copy=False)
    picking_id = fields.Many2one("stock.picking", readonly=True, copy=False, ondelete="restrict")
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("returned", "Returned for Revision"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
            ("fulfilled", "Fulfilled"),
            ("cancelled", "Cancelled"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
        copy=False,
    )

    def _srx_lock_workflow(self):
        if self:
            self.flush_recordset()
            self.env.cr.execute(
                "SELECT id FROM srx_stock_requisition WHERE id = ANY(%s) ORDER BY id FOR UPDATE",
                [self.ids],
            )
            self.invalidate_recordset()
        return self

    @api.model_create_multi
    def create(self, values_list):
        if not any(self.env.user.has_group(group) for group in REQUESTER_GROUPS):
            raise AccessError(_("Only a hospital inventory role may create a requisition."))
        for values in values_list:
            values["requester_id"] = self.env.user.id
            values["state"] = "draft"
            if values.get("name", "New") == "New":
                values["name"] = self.env["ir.sequence"].next_by_code("srx.stock.requisition") or "New"
        return super().create(values_list)

    def write(self, values):
        transition = (
            self.env.context.get("srx_requisition_transition")
            is _REQUISITION_WORKFLOW_SENTINEL
        )
        protected = {"state", "requested_at", "approver_id", "decided_at", "picking_id"}
        if protected.intersection(values) and not transition:
            raise AccessError(_("Requisition decisions must use the recorded workflow actions."))
        business_fields = {
            "source_location_id",
            "destination_location_id",
            "picking_type_id",
            "reason",
            "requester_id",
        }
        if business_fields.intersection(values) and any(
            requisition.state not in ("draft", "returned")
            or requisition.requester_id != self.env.user
            for requisition in self
        ):
            raise AccessError(_("Only the requester may revise a draft or returned requisition."))
        if "decision_note" in values and not transition and any(
            requisition.state != "submitted"
            or not self.env.user.has_group(INVENTORY_MANAGER_GROUP)
            for requisition in self
        ):
            raise AccessError(
                _("Only an Inventory Manager may record a submitted requisition decision note.")
            )
        if "requester_id" in values and any(requisition.id for requisition in self):
            raise AccessError(_("The requisition requester is immutable."))
        return super().write(values)

    @api.constrains("source_location_id", "destination_location_id", "picking_type_id")
    def _check_route(self):
        for requisition in self:
            if requisition.source_location_id == requisition.destination_location_id:
                raise ValidationError(_("Requisition source and destination must differ."))
            if requisition.source_location_id.usage != "internal" or requisition.destination_location_id.usage != "internal":
                raise ValidationError(_("A requisition must transfer between internal locations."))
            if requisition.picking_type_id.code != "internal":
                raise ValidationError(_("A requisition requires an internal operation type."))

    def _location_is_within(self, location, roots):
        return bool(
            roots
            and self.env["stock.location"].sudo().search_count(
                [("id", "=", location.id), ("id", "child_of", roots.ids)]
            )
        )

    def _check_requester_scope(self):
        allowed_destinations = self.env.user.groups_id.srx_stock_location_ids
        configured_locations = self.env["srx.stock.location.mapping"].sudo().search([]).location_id
        for requisition in self:
            source_warehouse = requisition.source_location_id.warehouse_id
            if (
                not self._location_is_within(
                    requisition.destination_location_id, allowed_destinations
                )
                or not self._location_is_within(
                    requisition.source_location_id, configured_locations
                )
                or not source_warehouse
                or requisition.picking_type_id != source_warehouse.int_type_id
            ):
                raise AccessError(
                    _(
                        "A requisition must replenish your assigned destination from a configured hospital source using its native internal operation."
                    )
                )

    def _check_operator_scope(self):
        allowed_locations = self.env.user.groups_id.srx_stock_location_ids
        allowed_types = self.env.user.groups_id.srx_stock_picking_type_ids
        for requisition in self:
            if (
                not self._location_is_within(requisition.source_location_id, allowed_locations)
                or not self._location_is_within(
                    requisition.destination_location_id, allowed_locations
                )
                or requisition.picking_type_id not in allowed_types
            ):
                raise AccessError(
                    _(
                        "The requisition route is outside your assigned location or operation scope."
                    )
                )

    def action_submit(self):
        self._srx_lock_workflow()
        for requisition in self:
            if (
                requisition.state not in ("draft", "returned")
                or requisition.requester_id != self.env.user
            ):
                raise UserError(_("Only the requester may submit their draft or returned requisition."))
            if not requisition.line_ids:
                raise ValidationError(_("A requisition requires at least one product."))
            requisition._check_requester_scope()
            requisition.line_ids.with_context(
                srx_requisition_transition=_REQUISITION_WORKFLOW_SENTINEL
            ).write(
                {"approved_quantity": 0}
            )
            requisition.with_context(
                srx_requisition_transition=_REQUISITION_WORKFLOW_SENTINEL
            ).write(
                {
                    "state": "submitted",
                    "requested_at": fields.Datetime.now(),
                    "approver_id": False,
                    "decided_at": False,
                    "decision_note": False,
                }
            )

    def _check_inventory_manager(self):
        if not self.env.user.has_group(INVENTORY_MANAGER_GROUP):
            raise AccessError(_("Only an Inventory Manager may decide requisitions."))

    def action_approve(self):
        self._check_inventory_manager()
        self._srx_lock_workflow()
        for requisition in self:
            if requisition.state != "submitted":
                raise UserError(_("Only a submitted requisition may be approved."))
            if requisition.requester_id == self.env.user:
                raise ValidationError(_("A requester cannot approve their own requisition."))
            requisition._check_operator_scope()
            if not any(line.approved_quantity > 0 for line in requisition.line_ids):
                raise ValidationError(_("Approve a positive quantity on at least one requisition line."))
            requisition.with_context(
                srx_requisition_transition=_REQUISITION_WORKFLOW_SENTINEL
            ).write(
                {
                    "state": "approved",
                    "approver_id": self.env.user.id,
                    "decided_at": fields.Datetime.now(),
                }
            )

    def action_reject(self):
        self._check_inventory_manager()
        self._srx_lock_workflow()
        for requisition in self:
            if requisition.state != "submitted":
                raise UserError(_("Only a submitted requisition may be rejected."))
            if requisition.requester_id == self.env.user:
                raise ValidationError(_("A requester cannot reject their own requisition."))
            if not requisition.decision_note:
                raise ValidationError(_("Record a decision note before rejecting a requisition."))
            requisition.with_context(
                srx_requisition_transition=_REQUISITION_WORKFLOW_SENTINEL
            ).write(
                {
                    "state": "rejected",
                    "approver_id": self.env.user.id,
                    "decided_at": fields.Datetime.now(),
                }
            )
            requisition.message_post(
                body=_("Requisition rejected: %s", requisition.decision_note)
            )

    def action_return(self):
        self._check_inventory_manager()
        self._srx_lock_workflow()
        for requisition in self:
            if requisition.state != "submitted":
                raise UserError(_("Only a submitted requisition may be returned for revision."))
            if requisition.requester_id == self.env.user:
                raise ValidationError(_("A requester cannot return their own requisition."))
            if not requisition.decision_note:
                raise ValidationError(
                    _("Record a decision note before returning a requisition for revision.")
                )
            requisition.line_ids.with_context(
                srx_requisition_transition=_REQUISITION_WORKFLOW_SENTINEL
            ).write(
                {"approved_quantity": 0}
            )
            requisition.with_context(
                srx_requisition_transition=_REQUISITION_WORKFLOW_SENTINEL
            ).write(
                {
                    "state": "returned",
                    "approver_id": self.env.user.id,
                    "decided_at": fields.Datetime.now(),
                }
            )
            requisition.message_post(
                body=_("Requisition returned for revision: %s", requisition.decision_note)
            )

    def action_create_transfer(self):
        if not self.env.user.has_group(STOREKEEPER_GROUP):
            raise AccessError(_("Only a Storekeeper may fulfill an approved requisition."))
        self._srx_lock_workflow()
        for requisition in self:
            if requisition.state != "approved" or requisition.picking_id:
                raise UserError(_("The requisition is not awaiting its first transfer."))
            requisition._check_operator_scope()
            moves = [
                (
                    0,
                    0,
                    {
                        "name": line.product_id.display_name,
                        "product_id": line.product_id.id,
                        "product_uom_qty": line.approved_quantity,
                        "product_uom": line.product_uom_id.id,
                        "location_id": requisition.source_location_id.id,
                        "location_dest_id": requisition.destination_location_id.id,
                    },
                )
                for line in requisition.line_ids
                if line.approved_quantity > 0
            ]
            picking = self.env["stock.picking"].create(
                {
                    "origin": requisition.name,
                    "picking_type_id": requisition.picking_type_id.id,
                    "location_id": requisition.source_location_id.id,
                    "location_dest_id": requisition.destination_location_id.id,
                    "move_ids": moves,
                }
            )
            picking.action_confirm()
            picking.action_assign()
            requisition.with_context(
                srx_requisition_transition=_REQUISITION_WORKFLOW_SENTINEL
            ).write({"picking_id": picking.id})
            requisition.message_post(body=_("Native internal transfer %s was created.", picking.display_name))

    def action_mark_fulfilled(self):
        if not self.env.user.has_group(STOREKEEPER_GROUP):
            raise AccessError(_("Only a Storekeeper may complete a requisition."))
        self._srx_lock_workflow()
        for requisition in self:
            if requisition.state != "approved" or not requisition.picking_id:
                raise UserError(_("The requisition has no approved transfer to complete."))
            if requisition.picking_id.state != "done":
                raise UserError(_("Validate the native internal transfer before completing the requisition."))
            requisition._check_completed_transfer()
            requisition.with_context(
                srx_requisition_transition=_REQUISITION_WORKFLOW_SENTINEL
            ).write({"state": "fulfilled"})

    def _check_completed_transfer(self):
        for requisition in self:
            picking = requisition.picking_id
            if picking.backorder_ids.filtered(lambda item: item.state != "cancel"):
                raise ValidationError(
                    _("Complete or cancel every native transfer backorder before completing the requisition.")
                )
            expected_by_product = {}
            for line in requisition.line_ids.filtered(
                lambda item: item.approved_quantity > 0
            ):
                expected_by_product[line.product_id] = (
                    expected_by_product.get(line.product_id, 0.0)
                    + line.product_uom_id._compute_quantity(
                        line.approved_quantity,
                        line.product_id.uom_id,
                        raise_if_failure=True,
                    )
                )
            actual_by_product = {}
            moves = picking.move_ids.filtered(lambda item: item.state != "cancel")
            if any(
                move.state != "done"
                or move.location_id != requisition.source_location_id
                or move.location_dest_id != requisition.destination_location_id
                or move.picking_type_id != requisition.picking_type_id
                for move in moves
            ):
                raise ValidationError(
                    _("The native transfer route or completion state no longer matches the approved requisition.")
                )
            for move in moves:
                actual_by_product[move.product_id] = (
                    actual_by_product.get(move.product_id, 0.0)
                    + move.product_uom._compute_quantity(
                        move.quantity,
                        move.product_id.uom_id,
                        raise_if_failure=True,
                    )
                )
            if set(expected_by_product) != set(actual_by_product) or any(
                float_compare(
                    actual_by_product[product],
                    expected,
                    precision_rounding=product.uom_id.rounding,
                )
                != 0
                for product, expected in expected_by_product.items()
            ):
                raise ValidationError(
                    _("The completed native transfer quantities do not match the approved requisition.")
                )

    def action_cancel(self):
        self._srx_lock_workflow()
        for requisition in self:
            if (
                requisition.state not in ("draft", "returned", "submitted")
                or requisition.requester_id != self.env.user
            ):
                raise UserError(
                    _("Only the requester may cancel a draft, returned or submitted requisition.")
                )
            requisition.with_context(
                srx_requisition_transition=_REQUISITION_WORKFLOW_SENTINEL
            ).write({"state": "cancelled"})

    def unlink(self):
        if any(requisition.state not in ("draft", "returned") for requisition in self):
            raise UserError(_("Only draft or returned requisitions may be deleted."))
        return super().unlink()


class SrxStockRequisitionLine(models.Model):
    _name = "srx.stock.requisition.line"
    _description = "Hospital Stock Requisition Line"
    _order = "id"

    requisition_id = fields.Many2one("srx.stock.requisition", required=True, ondelete="cascade")
    product_id = fields.Many2one(
        "product.product", required=True, ondelete="restrict", domain="[('type', '=', 'product')]"
    )
    requested_quantity = fields.Float(required=True)
    approved_quantity = fields.Float(default=0)
    product_uom_id = fields.Many2one(related="product_id.uom_id", readonly=True)

    @api.constrains("requested_quantity", "approved_quantity")
    def _check_quantities(self):
        for line in self:
            if line.requested_quantity <= 0:
                raise ValidationError(_("Requested quantity must be positive."))
            if line.approved_quantity < 0 or line.approved_quantity > line.requested_quantity:
                raise ValidationError(_("Approved quantity must be between zero and requested quantity."))

    @api.model_create_multi
    def create(self, values_list):
        requisitions = self.env["srx.stock.requisition"].browse(
            [values.get("requisition_id") for values in values_list if values.get("requisition_id")]
        )
        if any(requisition.state not in ("draft", "returned") for requisition in requisitions):
            raise AccessError(_("Products may be added only to draft or returned requisitions."))
        if not self.env.su and any(
            requisition.requester_id != self.env.user for requisition in requisitions
        ):
            raise AccessError(_("Only the requester may add requisition products."))
        for values in values_list:
            values["approved_quantity"] = 0
        return super().create(values_list)

    def write(self, values):
        if (
            self.env.context.get("srx_requisition_transition")
            is _REQUISITION_WORKFLOW_SENTINEL
        ):
            return super().write(values)
        for line in self:
            if line.requisition_id.state in ("draft", "returned"):
                if line.requisition_id.requester_id != self.env.user:
                    raise AccessError(_("Only the requester may edit draft requisition lines."))
                if "approved_quantity" in values:
                    raise AccessError(_("Approved quantity is set only during inventory approval."))
            elif line.requisition_id.state == "submitted":
                if not self.env.user.has_group(INVENTORY_MANAGER_GROUP) or set(values) != {"approved_quantity"}:
                    raise AccessError(_("Only an Inventory Manager may set submitted approval quantities."))
            else:
                raise AccessError(_("Approved or completed requisition lines are immutable."))
        return super().write(values)

    def unlink(self):
        if any(
                line.requisition_id.state not in ("draft", "returned")
                or line.requisition_id.requester_id != self.env.user
            for line in self
        ):
            raise AccessError(_("Only the requester may delete draft requisition lines."))
        return super().unlink()
