import uuid

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools.float_utils import float_compare, float_round

from .clinical_request import ORDERABLE_UUID_RE


READ_FACADE_GROUP = "srx_hospital_finance.group_srx_financial_read_facade"


def _fail(code):
    raise ValidationError(code)


def _require_orderable_uuid(value, error_code):
    if not isinstance(value, str) or not ORDERABLE_UUID_RE.fullmatch(value):
        _fail(error_code)
    return value


def _require_canonical_uuid(value, error_code):
    try:
        parsed = uuid.UUID(str(value))
    except (AttributeError, TypeError, ValueError) as error:
        raise ValidationError(error_code) from error
    canonical = str(parsed)
    if value != canonical:
        _fail(error_code)
    return canonical


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.model
    def _srx_check_internal_read(self):
        if not self.env.su and not self.env.user.has_group(READ_FACADE_GROUP):
            raise AccessError(_("Hospital order hints are restricted to the internal service identity."))

    @api.model
    def _srx_resolve_orderable(self, orderable_uuid):
        return self._srx_mapped_orderable(
            _require_orderable_uuid(orderable_uuid, "SRX_ORDERABLE_MAPPING_INTEGRITY")
        )

    @api.model
    def _srx_mapped_orderable(self, orderable_uuid):
        """Return the one active saleable product mapped as ``init.<orderable_uuid>``."""
        external_ids = self.env["ir.model.data"].sudo().search(
            [
                ("module", "=", "init"),
                ("name", "=", orderable_uuid),
                ("model", "=", "product.product"),
            ]
        )
        if not external_ids:
            _fail("SRX_ORDERABLE_NOT_FOUND")
        if len(external_ids) != 1:
            _fail("SRX_ORDERABLE_MAPPING_INTEGRITY")
        product = (
            self.sudo()
            .with_context(active_test=False)
            .browse(external_ids.res_id)
            .exists()
        )
        if (
            len(product) != 1
            or not product.active
            or not product.sale_ok
            or not product.uom_id
            or not product.uom_id.active
        ):
            _fail("SRX_ORDERABLE_MAPPING_INTEGRITY")
        return product

    @api.model
    def _srx_resolve_patient(self, patient_uuid):
        patient_uuid = _require_canonical_uuid(
            patient_uuid, "SRX_PATIENT_MAPPING_INTEGRITY"
        )
        patients = (
            self.env["res.partner"]
            .sudo()
            .with_context(active_test=False)
            .search([("srx_openmrs_patient_uuid", "=", patient_uuid)])
        )
        if not patients:
            _fail("SRX_PATIENT_NOT_FOUND")
        if (
            len(patients) != 1
            or not patients.active
            or patients.srx_is_payer
            or patients.srx_openmrs_patient_uuid != patient_uuid
        ):
            _fail("SRX_PATIENT_MAPPING_INTEGRITY")
        return patients

    @api.model
    def _srx_resolve_location(self, order_location_uuid):
        order_location_uuid = _require_canonical_uuid(
            order_location_uuid, "SRX_LOCATION_MAPPING_INTEGRITY"
        )
        mappings = (
            self.env["srx.stock.location.mapping"]
            .sudo()
            .with_context(active_test=False)
            .search([("openmrs_uuid", "=", order_location_uuid), ("kind", "=", "stock")])
        )
        if not mappings:
            _fail("SRX_LOCATION_NOT_FOUND")
        locations = mappings.location_id
        if (
            len(mappings) != 1
            or len(locations) != 1
            or locations.srx_openmrs_location_uuid != order_location_uuid
            or not locations.active
            or locations.usage != "internal"
            or not locations.company_id
            or not mappings.company_id
            or mappings.company_id.id != locations.company_id.id
        ):
            _fail("SRX_LOCATION_MAPPING_INTEGRITY")
        return locations

    @api.model
    def _srx_resolve_serving_location(self, order_location_uuid):
        """The stock location that answers an order placed at this location.

        A stock binding answers for itself. An ordering binding - a clinic or
        ward where prescribers order - is answered by the stock binding that
        serves it (HIS-0025-D-35). Dispense consumption keeps the strict
        stock-only resolution.
        """
        order_location_uuid = _require_canonical_uuid(
            order_location_uuid, "SRX_LOCATION_MAPPING_INTEGRITY"
        )
        ordering = (
            self.env["srx.stock.location.mapping"]
            .sudo()
            .with_context(active_test=False)
            .search([("openmrs_uuid", "=", order_location_uuid), ("kind", "=", "ordering")])
        )
        if not ordering:
            return self._srx_resolve_location(order_location_uuid)
        serving = ordering.serving_mapping_id
        if (
            len(ordering) != 1
            or len(serving) != 1
            or serving.kind != "stock"
            or ordering.company_id.id != serving.company_id.id
        ):
            _fail("SRX_LOCATION_MAPPING_INTEGRITY")
        return self._srx_resolve_location(serving.openmrs_uuid)

    @api.model
    def _srx_company_context(self, product, location, patient=None):
        company = location.company_id
        if not self.env.su and company.id not in self.env.user.company_ids.ids:
            _fail("SRX_COMPANY_CONTEXT_INTEGRITY")
        if product.company_id and product.company_id.id != company.id:
            _fail("SRX_COMPANY_CONTEXT_INTEGRITY")
        if patient and patient.company_id and patient.company_id.id != company.id:
            _fail("SRX_COMPANY_CONTEXT_INTEGRITY")
        return company

    @api.model
    def _srx_eligible_quants(
        self, product, location, company, as_of, include_nonpositive=False
    ):
        Location = self.env["stock.location"].sudo().with_context(active_test=False)
        excluded_roots = Location.search(
            [("id", "child_of", location.id), ("srx_dispense_excluded", "=", True)]
        )
        excluded_locations = (
            Location.search([("id", "child_of", excluded_roots.ids)])
            if excluded_roots
            else Location.browse()
        )
        quants = self.env["stock.quant"].sudo().search(
            [
                ("product_id", "=", product.id),
                ("location_id", "child_of", location.id),
                ("location_id.usage", "=", "internal"),
                ("location_id.active", "=", True),
                ("location_id.scrap_location", "=", False),
                ("location_id", "not in", excluded_locations.ids),
            ],
            order="removal_date, in_date, id",
        )
        eligible_ids = []
        for quant in quants:
            quantity_comparison = float_compare(
                quant.quantity, 0, precision_rounding=product.uom_id.rounding
            )
            reserved_comparison = float_compare(
                quant.reserved_quantity, 0, precision_rounding=product.uom_id.rounding
            )
            if (
                quant.company_id.id != company.id
                or quant.location_id.company_id.id != company.id
                or (quant.lot_id and quant.lot_id.product_id.id != product.id)
                or (quant.lot_id and quant.lot_id.company_id.id != company.id)
                or reserved_comparison < 0
            ):
                _fail("SRX_STOCK_CONTEXT_INTEGRITY")
            if (
                product.tracking != "none"
                and (quantity_comparison != 0 or reserved_comparison != 0)
                and not quant.lot_id
            ):
                _fail("SRX_STOCK_CONTEXT_INTEGRITY")
            if product.use_expiration_date and quantity_comparison > 0 and (
                not quant.lot_id
                or not quant.lot_id.expiration_date
                or not quant.lot_id.removal_date
            ):
                _fail("SRX_STOCK_CONTEXT_INTEGRITY")
            if quant.lot_id and (
                (quant.lot_id.expiration_date and quant.lot_id.expiration_date <= as_of)
                or (quant.lot_id.removal_date and quant.lot_id.removal_date <= as_of)
            ):
                continue
            if not include_nonpositive and float_compare(
                quant.quantity - quant.reserved_quantity,
                0,
                precision_rounding=product.uom_id.rounding,
            ) <= 0:
                continue
            eligible_ids.append(quant.id)
        return quants.browse(eligible_ids)

    @api.model
    def srx_get_patient_order_price(self, orderable_uuid, patient_uuid, order_location_uuid):
        """Return the exact bounded DTO for the native patient pricelist result."""
        self._srx_check_internal_read()
        product = self._srx_resolve_orderable(orderable_uuid)
        patient = self._srx_resolve_patient(patient_uuid)
        location = self._srx_resolve_serving_location(order_location_uuid)
        company = self._srx_company_context(product, location, patient=patient)
        product = product.with_company(company)
        patient = patient.with_company(company)
        pricelist = patient.property_product_pricelist
        if not pricelist or not pricelist.active:
            _fail("SRX_PRICE_CONTEXT_INTEGRITY")
        if (
            (pricelist.company_id and pricelist.company_id.id != company.id)
            or not pricelist.currency_id
            or not pricelist.currency_id.active
            or not pricelist.currency_id.name
            or len(pricelist.currency_id.name) != 3
            or not pricelist.currency_id.name.isupper()
        ):
            _fail("SRX_PRICE_CONTEXT_INTEGRITY")
        as_of = fields.Datetime.now()
        amount, rule_id = pricelist._get_product_price_rule(
            product,
            1.0,
            uom=product.uom_id,
            date=as_of,
        )
        amount = pricelist.currency_id.round(amount)
        if float_compare(
            amount, 0, precision_rounding=pricelist.currency_id.rounding
        ) < 0:
            _fail("SRX_PRICE_CONTEXT_INTEGRITY")
        return {
            "status": "ok",
            "orderable": orderable_uuid,
            "patient": patient_uuid,
            "location": order_location_uuid,
            "productDisplay": product.display_name,
            "productUom": product.uom_id.name,
            "productUomCode": product.uom_id.id,
            "amount": float(amount),
            "currency": pricelist.currency_id.name,
            "quantityBasis": 1.0,
            "taxTreatment": "excluded-not-evaluated",
            "computedAt": fields.Datetime.to_string(as_of),
            "pricelistRuleId": rule_id or False,
        }

    @api.model
    def srx_get_available_to_dispense(self, orderable_uuid, order_location_uuid):
        """Return signed usable stock as an exact bounded, non-mutating DTO."""
        self._srx_check_internal_read()
        product = self._srx_resolve_orderable(orderable_uuid)
        location = self._srx_resolve_serving_location(order_location_uuid)
        company = self._srx_company_context(product, location)
        if product.type != "product":
            return {
                "status": "not-applicable",
                "orderable": orderable_uuid,
                "location": order_location_uuid,
                "reason": "non-stockable",
            }
        product = product.with_company(company)
        as_of = fields.Datetime.now()
        quants = self._srx_eligible_quants(
            product, location, company, as_of, include_nonpositive=True
        )
        quantity = sum(quant.quantity - quant.reserved_quantity for quant in quants)
        if float_compare(quantity, 0, precision_rounding=product.uom_id.rounding) < 0:
            quantity = 0.0
        else:
            quantity = float_round(quantity, precision_rounding=product.uom_id.rounding)
        return {
            "status": "ok",
            "orderable": orderable_uuid,
            "location": order_location_uuid,
            "productDisplay": product.display_name,
            "productUom": product.uom_id.name,
            "productUomCode": product.uom_id.id,
            "quantity": float(quantity),
            "reservationsDeducted": True,
            "childLocationsIncluded": True,
            "expirationExcluded": True,
            "reservationMade": False,
            "computedAt": fields.Datetime.to_string(as_of),
        }
