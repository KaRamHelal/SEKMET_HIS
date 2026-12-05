import uuid

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


ROLE_GROUPS = {
    "Billing Cashier": "srx_hospital_finance.group_srx_billing_cashier",
    "Finance Officer": "srx_hospital_finance.group_srx_finance_officer",
    "Pharmacist": "srx_hospital_finance.group_srx_pharmacist",
    "Storekeeper": "srx_hospital_finance.group_srx_storekeeper",
    "Inventory Manager": "srx_hospital_finance.group_srx_inventory_manager",
    "Procurement Officer": "srx_hospital_finance.group_srx_procurement_officer",
}
_LOCATION_MAPPING_SENTINEL = object()


def _canonical_uuid(value):
    try:
        parsed = uuid.UUID(str(value))
    except (AttributeError, TypeError, ValueError) as error:
        raise ValidationError(_("OpenMRS location identity must be a canonical UUID.")) from error
    canonical = str(parsed)
    if value != canonical:
        raise ValidationError(_("OpenMRS location identity must use canonical lowercase UUID form."))
    return canonical


class ResGroups(models.Model):
    _inherit = "res.groups"

    srx_stock_location_ids = fields.Many2many(
        "stock.location",
        "srx_group_stock_location_rel",
        "group_id",
        "location_id",
        string="SRX Stock Locations",
        help="Internal locations this hospital role may mutate. Read-only clinical reports remain hospital-wide.",
    )
    srx_stock_picking_type_ids = fields.Many2many(
        "stock.picking.type",
        "srx_group_stock_picking_type_rel",
        "group_id",
        "picking_type_id",
        string="SRX Stock Operation Types",
        help="Operation types this hospital role may use for stock mutations.",
    )


class StockLocation(models.Model):
    _inherit = "stock.location"

    srx_openmrs_location_uuid = fields.Char(
        string="OpenMRS Location UUID",
        copy=False,
        index="btree_not_null",
        help="Immutable clinical location identity. Names and tags are not fallback identities.",
    )
    srx_dispense_excluded = fields.Boolean(
        string="Exclude from Clinical Dispensing",
        help="Exclude this location and its descendants from availability hints and clinical fulfillment.",
    )

    _sql_constraints = [
        (
            "srx_openmrs_location_uuid_unique",
            "unique(srx_openmrs_location_uuid)",
            "An OpenMRS location UUID may be linked to only one Odoo stock location.",
        )
    ]

    @api.constrains("srx_openmrs_location_uuid", "usage", "active", "company_id")
    def _check_srx_openmrs_location(self):
        for location in self.filtered("srx_openmrs_location_uuid"):
            _canonical_uuid(location.srx_openmrs_location_uuid)
            if location.usage != "internal" or not location.active or not location.company_id:
                raise ValidationError(
                    _("A mapped OpenMRS location must be active, internal and company-owned.")
                )

    @api.model_create_multi
    def create(self, values_list):
        if (
            any(values.get("srx_openmrs_location_uuid") for values in values_list)
            and self.env.context.get("srx_location_mapping_token")
            is not _LOCATION_MAPPING_SENTINEL
        ):
            raise AccessError(
                _(
                    "Clinical location identity may be set only through the canonical location mapping."
                )
            )
        if (
            any(values.get("srx_dispense_excluded") for values in values_list)
            and not self.env.su
            and not self.env.user.has_group("base.group_system")
            and not self.env.user.has_group(
                "srx_hospital_finance.group_srx_inventory_manager"
            )
        ):
            raise AccessError(
                _(
                    "Only an Inventory Manager may create a clinical dispensing exclusion."
                )
            )
        return super().create(values_list)

    def write(self, values):
        protected_mapping_fields = {
            "srx_openmrs_location_uuid",
            "name",
            "location_id",
            "usage",
            "active",
            "company_id",
            "removal_strategy_id",
        }
        if (
            protected_mapping_fields.intersection(values)
            and (
                values.get("srx_openmrs_location_uuid")
                or any(location.srx_openmrs_location_uuid for location in self)
            )
            and self.env.context.get("srx_location_mapping_token")
            is not _LOCATION_MAPPING_SENTINEL
        ):
            raise AccessError(
                _(
                    "A mapped clinical location may change only through the canonical location mapping."
                )
            )
        if (
            "srx_dispense_excluded" in values
            and not self.env.su
            and not self.env.user.has_group("base.group_system")
            and not self.env.user.has_group("srx_hospital_finance.group_srx_inventory_manager")
        ):
            raise AccessError(_("Only an Inventory Manager may change clinical dispensing exclusion."))
        return super().write(values)

    def unlink(self):
        if any(location.srx_openmrs_location_uuid for location in self):
            raise AccessError(_("A mapped clinical location cannot be deleted."))
        return super().unlink()

    @api.model
    def srx_configure_openmrs_location(
        self, openmrs_uuid, warehouse_code, relative_path, openmrs_name=None
    ):
        """Create or update the one durable UUID-to-native-location binding."""
        if not self.env.su and not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only a system administrator may configure clinical locations."))
        canonical_uuid = _canonical_uuid(openmrs_uuid)
        Mapping = self.env["srx.stock.location.mapping"].sudo()
        mapping = Mapping.search([("openmrs_uuid", "=", canonical_uuid)], limit=1)
        values = {
            "openmrs_uuid": canonical_uuid,
            "openmrs_name": openmrs_name or canonical_uuid,
            "warehouse_code": warehouse_code,
            "relative_path": relative_path,
        }
        if mapping:
            mapping.write(values)
        else:
            mapping = Mapping.create(values)
        return mapping.location_id.id


class SrxStockLocationMapping(models.Model):
    _name = "srx.stock.location.mapping"
    _description = "OpenMRS to Odoo Stock Location Binding"
    _order = "warehouse_code, relative_path, id"

    openmrs_name = fields.Char(required=True)
    openmrs_uuid = fields.Char(required=True, index="btree_not_null")
    kind = fields.Selection(
        [("stock", "Stock location"), ("ordering", "Ordering location")],
        required=True,
        default="stock",
        help="A stock row is the identity binding of one Odoo stock location. An "
        "ordering row binds a clinical location where orders are placed to the "
        "stock row that serves it (HIS-0025-D-35).",
    )
    serving_mapping_id = fields.Many2one(
        "srx.stock.location.mapping",
        ondelete="restrict",
        index=True,
        help="For an ordering row, the stock row whose location serves it.",
    )
    warehouse_code = fields.Char()
    relative_path = fields.Char(
        help="Path below the warehouse view location, beginning with Stock.",
    )
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    location_id = fields.Many2one(
        "stock.location", readonly=True, ondelete="restrict", index=True
    )

    _sql_constraints = [
        (
            "srx_mapping_openmrs_uuid_unique",
            "unique(openmrs_uuid)",
            "An OpenMRS location UUID may have only one stock mapping.",
        ),
        (
            "srx_mapping_odoo_path_unique",
            "unique(company_id, warehouse_code, relative_path)",
            "An Odoo stock path may have only one OpenMRS mapping.",
        ),
        (
            "srx_mapping_location_unique",
            "unique(location_id)",
            "An Odoo stock location may have only one OpenMRS mapping.",
        ),
    ]

    @api.model_create_multi
    def create(self, values_list):
        records = self.browse()
        for values in values_list:
            values = dict(values)
            values["openmrs_uuid"] = _canonical_uuid(values.get("openmrs_uuid"))
            values["warehouse_code"] = str(values.get("warehouse_code") or "").strip()
            values["relative_path"] = str(values.get("relative_path") or "").strip().strip("/")
            if values.get("kind", "stock") == "ordering":
                self._check_ordering_values(values)
                values.update(warehouse_code=False, relative_path=False, location_id=False)
            else:
                if values.get("serving_mapping_id"):
                    raise ValidationError(_("A stock location binding is not served by another binding."))
                location = self._resolve_location(values)
                values["location_id"] = location.id
            records |= super().create(values)
        records._refresh_role_scopes()
        return records

    def write(self, values):
        values = dict(values)
        if "openmrs_uuid" in values:
            values["openmrs_uuid"] = _canonical_uuid(values["openmrs_uuid"])
        if "warehouse_code" in values:
            values["warehouse_code"] = str(values["warehouse_code"] or "").strip()
        if "relative_path" in values:
            values["relative_path"] = str(values["relative_path"] or "").strip().strip("/")
        immutable = {
            "openmrs_uuid",
            "kind",
            "serving_mapping_id",
            "warehouse_code",
            "relative_path",
            "company_id",
            "location_id",
        }
        for mapping in self:
            current = {
                "openmrs_uuid": mapping.openmrs_uuid,
                "kind": mapping.kind,
                "serving_mapping_id": mapping.serving_mapping_id.id,
                "warehouse_code": mapping.warehouse_code or "",
                "relative_path": mapping.relative_path or "",
                "company_id": mapping.company_id.id,
                "location_id": mapping.location_id.id,
            }
            if any(field in values and values[field] != current[field] for field in immutable):
                raise AccessError(
                    _(
                        "A clinical location binding is immutable; change it only through an explicit versioned configuration migration."
                    )
                )
        # An idempotent re-import restates the immutable fields unchanged; writing them back would
        # turn an ordering row's NULL path into '' and collide on the unique path (HIS-0020 D230).
        for field in immutable:
            values.pop(field, None)
        result = super().write(values)
        self._refresh_role_scopes()
        return result

    @api.model
    def _check_ordering_values(self, values):
        if values.get("warehouse_code") or values.get("relative_path") or values.get("location_id"):
            raise ValidationError(_("An ordering location has no stock path of its own."))
        serving = self.browse(values.get("serving_mapping_id")).exists()
        if len(serving) != 1 or serving.kind != "stock":
            raise ValidationError(_("An ordering location must be served by exactly one stock location binding."))
        company = self.env["res.company"].browse(values.get("company_id")) or self.env.company
        if serving.company_id != company:
            raise ValidationError(_("An ordering location and its serving stock location must share a company."))

    @api.model
    def _resolve_location(self, values):
        company = self.env["res.company"].browse(values.get("company_id")) or self.env.company
        if not values.get("warehouse_code") or not values.get("relative_path"):
            raise ValidationError(_("A clinical location binding requires a warehouse and path."))
        warehouse = self.env["stock.warehouse"].with_context(active_test=False).search(
            [("company_id", "=", company.id), ("code", "=", values["warehouse_code"])]
        )
        if len(warehouse) != 1 or not warehouse.active:
            raise ValidationError(
                _("Expected one active %(code)s warehouse for %(company)s.", code=values["warehouse_code"], company=company.display_name)
            )

        parts = [part.strip() for part in values["relative_path"].split("/") if part.strip()]
        if not parts or parts[0] != warehouse.lot_stock_id.name:
            raise ValidationError(
                _("The mapped path must begin with the native warehouse Stock location.")
            )

        fefo = self.env.ref("product_expiry.removal_fefo")
        location = warehouse.lot_stock_id.with_context(active_test=False)
        if location.usage != "internal" or location.company_id != company:
            raise ValidationError(_("The native warehouse Stock location is not an internal company location."))
        location.with_context(
            srx_location_mapping_token=_LOCATION_MAPPING_SENTINEL
        ).write({"active": True, "removal_strategy_id": fefo.id})

        for index, part in enumerate(parts[1:], start=1):
            usage = "internal" if index == len(parts) - 1 else "view"
            children = self.env["stock.location"].with_context(active_test=False).search(
                [("location_id", "=", location.id), ("name", "=", part)]
            )
            if len(children) > 1:
                raise ValidationError(_("The configured stock path is ambiguous: %s", values["relative_path"]))
            if children:
                child = children
                if child.usage != usage or child.company_id != company:
                    raise ValidationError(
                        _("The existing stock path has an incompatible location type or company: %s", child.complete_name)
                    )
                child.with_context(
                    srx_location_mapping_token=_LOCATION_MAPPING_SENTINEL
                ).active = True
            else:
                child = self.env["stock.location"].create(
                    {
                        "name": part,
                        "location_id": location.id,
                        "usage": usage,
                        "company_id": company.id,
                    }
                )
            location = child

        if location.usage != "internal":
            raise ValidationError(_("The mapped stock path must end at an internal location."))
        if (
            location.srx_openmrs_location_uuid
            and location.srx_openmrs_location_uuid != values["openmrs_uuid"]
        ):
            raise ValidationError(
                _(
                    "The resolved Odoo stock location is already bound to a different OpenMRS location."
                )
            )
        location.with_context(
            srx_location_mapping_token=_LOCATION_MAPPING_SENTINEL
        ).write(
            {
                "active": True,
                "srx_openmrs_location_uuid": values["openmrs_uuid"],
                "removal_strategy_id": fefo.id,
            }
        )
        return location

    def _refresh_role_scopes(self):
        mappings = self.sudo().search([("kind", "=", "stock")])
        groups = {name: self.env.ref(xmlid) for name, xmlid in ROLE_GROUPS.items()}

        configured_locations = mappings.location_id
        configured_warehouse_roots = configured_locations.mapped("warehouse_id").mapped(
            "lot_stock_id"
        )
        locations_by_role = {
            "Pharmacist": mappings.filtered(lambda item: item.warehouse_code == "PHARM").location_id,
            "Storekeeper": configured_locations,
            "Inventory Manager": configured_locations | configured_warehouse_roots,
            "Procurement Officer": mappings.filtered(lambda item: item.warehouse_code == "WAREH").location_id,
        }
        warehouses_by_role = {
            role: locations.mapped("warehouse_id") for role, locations in locations_by_role.items()
        }
        PickingType = self.env["stock.picking.type"].sudo()
        picking_types_by_role = {
            role: PickingType.search(
                [("warehouse_id", "in", warehouses.ids), ("active", "=", True)]
            )
            for role, warehouses in warehouses_by_role.items()
        }
        picking_types_by_role["Procurement Officer"] = picking_types_by_role[
            "Procurement Officer"
        ].filtered(lambda item: item.code == "incoming")
        for role in ("Pharmacist", "Storekeeper", "Inventory Manager", "Procurement Officer"):
            groups[role].sudo().write(
                {
                    "srx_stock_location_ids": [(6, 0, locations_by_role[role].ids)],
                    "srx_stock_picking_type_ids": [(6, 0, picking_types_by_role[role].ids)],
                }
            )
        clinical_lines = self.env["sale.order.line"].sudo().search(
            [("srx_openmrs_location_uuid", "in", mappings.mapped("openmrs_uuid"))]
        )
        clinical_lines._compute_srx_stock_location()
