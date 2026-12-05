from datetime import timedelta
from uuid import uuid4

from lxml import etree

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user
from odoo.tools.safe_eval import safe_eval


class TestHospitalInventoryOwner(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id), ("code", "=", "WH")], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "Test Hospital", "code": "WH", "company_id": cls.env.company.id}
            )
        cls.warehouse.active = True
        cls.source_uuid = str(uuid4())
        cls.destination_uuid = str(uuid4())
        cls.source = cls.env["stock.location"].srx_configure_openmrs_location(
            cls.source_uuid, "WH", "Stock/Test Source", "Test Source"
        )
        cls.destination = cls.env["stock.location"].srx_configure_openmrs_location(
            cls.destination_uuid, "WH", "Stock/Test Destination", "Test Destination"
        )
        cls.source = cls.env["stock.location"].browse(cls.source)
        cls.destination = cls.env["stock.location"].browse(cls.destination)
        cls.integration_user = new_test_user(
            cls.env,
            login="srx-clinical-fulfillment-service",
            groups=(
                "base.group_user,"
                "srx_hospital_finance.group_srx_clinical_fulfillment_integration"
            ),
        )
        cls.read_facade_user = new_test_user(
            cls.env,
            login="srx-financial-read-facade",
            groups=(
                "base.group_user,"
                "srx_hospital_finance.group_srx_financial_read_facade"
            ),
        )
        cls.ordinary_user = new_test_user(
            cls.env,
            login="srx-no-finance-or-stock-service-role",
            groups="base.group_user",
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "SRX FEFO Test Medicine",
                "type": "product",
                "tracking": "lot",
                "use_expiration_date": True,
                "list_price": 37.5,
            }
        )
        cls.orderable_uuid = str(uuid4())
        cls.env["ir.model.data"].create(
            {
                "module": "init",
                "name": cls.orderable_uuid,
                "model": "product.product",
                "res_id": cls.product.id,
                "noupdate": True,
            }
        )
        cls.patient_uuid = str(uuid4())
        cls.patient = cls.env["res.partner"].create(
            {"name": "SRX Inventory Patient", "srx_openmrs_patient_uuid": cls.patient_uuid}
        )
        cls.pricelist = cls.env["product.pricelist"].create(
            {
                "name": "SRX Exact Patient Price",
                "currency_id": cls.env.company.currency_id.id,
                "company_id": cls.env.company.id,
            }
        )
        cls.price_rule = cls.env["product.pricelist.item"].create(
            {
                "name": "SRX exact quantity-one medicine price",
                "pricelist_id": cls.pricelist.id,
                "applied_on": "0_product_variant",
                "product_id": cls.product.id,
                "compute_price": "fixed",
                "fixed_price": 37.5,
            }
        )
        cls.patient.with_company(cls.env.company).property_product_pricelist = cls.pricelist
        cls.lot = cls.env["stock.lot"].create(
            {
                "name": "SRX-FEFO-001",
                "product_id": cls.product.id,
                "company_id": cls.env.company.id,
                "expiration_date": fields.Datetime.now() + timedelta(days=60),
            }
        )
        cls.later_lot = cls.env["stock.lot"].create(
            {
                "name": "SRX-FEFO-002",
                "product_id": cls.product.id,
                "company_id": cls.env.company.id,
                "expiration_date": fields.Datetime.now() + timedelta(days=120),
            }
        )
        cls.expired_lot = cls.env["stock.lot"].create(
            {
                "name": "SRX-EXPIRED",
                "product_id": cls.product.id,
                "company_id": cls.env.company.id,
                "expiration_date": fields.Datetime.now() - timedelta(days=1),
            }
        )
        cls.excluded_location = cls.env["stock.location"].create(
            {
                "name": "Quarantine",
                "usage": "internal",
                "location_id": cls.source.id,
                "company_id": cls.env.company.id,
                "srx_dispense_excluded": True,
            }
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.source, 3, lot_id=cls.lot
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.source, 12, lot_id=cls.later_lot
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.source, 4, lot_id=cls.expired_lot
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.excluded_location, 6, lot_id=cls.later_lot
        )
        cls.requisition_product = cls.env["product.product"].create(
            {"name": "SRX Requisition Test Supply", "type": "product"}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.requisition_product, cls.source, 10
        )
        cls.visit_uuid = str(uuid4())
        cls.request_uuid = str(uuid4())
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.patient.id,
                "srx_openmrs_patient_uuid": cls.patient_uuid,
                "srx_openmrs_visit_uuid": cls.visit_uuid,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.product.id,
                            "product_uom_qty": 5,
                            "product_uom": cls.product.uom_id.id,
                            "srx_source_resource_type": "MedicationRequest",
                            "srx_source_resource_uuid": cls.request_uuid,
                            "srx_source_resource_version": "1",
                            "srx_source_event_id": f"MedicationRequest:{cls.request_uuid}:1",
                        },
                    )
                ],
            }
        )

    def _create_orderable(self, **values):
        product = self.env["product.product"].create(
            {"name": "SRX bounded read product", "type": "product", **values}
        )
        orderable_uuid = str(uuid4())
        self.env["ir.model.data"].create(
            {
                "module": "init",
                "name": orderable_uuid,
                "model": "product.product",
                "res_id": product.id,
                "noupdate": True,
            }
        )
        return product, orderable_uuid

    def _payload(
        self,
        version,
        quantity,
        resource_uuid=None,
        digest=None,
        orderable_uuid=None,
        uom_external_id="uom.product_uom_unit",
    ):
        return {
            "resource_type": "MedicationDispense",
            "resource_uuid": resource_uuid or str(uuid4()),
            "source_version": version,
            "digest": digest or ("a" * 64),
            "patient_uuid": self.patient_uuid,
            "visit_uuid": self.visit_uuid,
            "request_resource_type": "MedicationRequest",
            "request_resource_uuid": self.request_uuid,
            "location_uuid": self.source_uuid,
            "quantity": quantity,
            "uom_external_id": uom_external_id,
            "orderable_uuid": orderable_uuid or self.orderable_uuid,
        }

    def _mapped_storable(self, name, quantity=0, price=20.0):
        product = self.env["product.product"].create(
            {"name": name, "type": "product", "list_price": price}
        )
        orderable_uuid = str(uuid4())
        self.env["ir.model.data"].create(
            {
                "module": "init",
                "name": orderable_uuid,
                "model": "product.product",
                "res_id": product.id,
                "noupdate": True,
            }
        )
        if quantity:
            self.env["stock.quant"]._update_available_quantity(product, self.source, quantity)
        return product, orderable_uuid

    def _request_lines(self):
        return self.order.order_line.filtered(
            lambda line: line.srx_source_resource_uuid == self.request_uuid
        )

    def test_substitution_issues_and_charges_the_dispensed_product(self):
        substitute, substitute_uuid = self._mapped_storable("SRX Substitute Medicine", 10)
        resource_uuid = str(uuid4())
        Fulfillment = self.env["stock.picking"].with_user(self.integration_user)

        applied = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(1, 2, resource_uuid=resource_uuid, orderable_uuid=substitute_uuid)
        )

        self.assertEqual(applied["status"], "applied")
        issue = self.env["stock.picking"].browse(applied["picking_ids"])
        self.assertEqual(issue.move_ids.product_id, substitute)
        line = self._request_lines()
        self.assertEqual(len(line), 1)
        self.assertEqual(line.product_id, substitute)
        self.assertEqual(line.qty_delivered, 2)
        self.assertEqual(line.price_unit, 20.0)
        self.assertEqual(line.srx_charge_state, "billable")
        self.assertEqual(line.srx_fulfillment_state, "partial")
        self.assertEqual(self.env["stock.quant"]._get_available_quantity(substitute, self.source), 8)

        # Once the line carries stock moves its product is fixed (native Odoo):
        # a later version or another dispense of a different product is blocked.
        switched = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(2, 2, resource_uuid=resource_uuid, digest="b" * 64)
        )
        self.assertEqual((switched["status"], switched["reason"]), ("blocked", "mixed-product-dispense"))
        mixed = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(1, 1, digest="c" * 64)
        )
        self.assertEqual((mixed["status"], mixed["reason"]), ("blocked", "mixed-product-dispense"))
        self.assertEqual(line.product_id, substitute)
        self.assertEqual(line.qty_delivered, 2)
        self.assertEqual(self.env["stock.quant"]._get_available_quantity(substitute, self.source), 8)

    def test_stock_shortage_is_a_visible_blocked_event_applied_after_receipt(self):
        scarce, scarce_uuid = self._mapped_storable("SRX Scarce Medicine")
        scarce_request_uuid = str(uuid4())
        self.env["sale.order.line"].create(
            {
                "order_id": self.order.id,
                "product_id": scarce.id,
                "product_uom_qty": 4,
                "product_uom": scarce.uom_id.id,
                "srx_source_resource_type": "MedicationRequest",
                "srx_source_resource_uuid": scarce_request_uuid,
                "srx_source_resource_version": "1",
                "srx_source_event_id": f"MedicationRequest:{scarce_request_uuid}:1",
            }
        )
        resource_uuid = str(uuid4())
        payload = dict(
            self._payload(1, 2, resource_uuid=resource_uuid, orderable_uuid=scarce_uuid),
            request_resource_uuid=scarce_request_uuid,
        )
        Fulfillment = self.env["stock.picking"].with_user(self.integration_user)

        blocked = Fulfillment.srx_apply_clinical_fulfillment(payload)

        event = self.env["srx.clinical.fulfillment.event"].search(
            [("resource_uuid", "=", resource_uuid)]
        )
        self.assertEqual(blocked["status"], "blocked")
        self.assertEqual(blocked["reason"], "insufficient-stock")
        self.assertEqual((event.state, event.blocked_reason), ("blocked", "insufficient-stock"))
        self.assertFalse(event.picking_ids)

        self.env["stock.quant"]._update_available_quantity(scarce, self.source, 5)
        applied = Fulfillment.srx_apply_clinical_fulfillment(payload)

        self.assertEqual(applied["status"], "applied")
        self.assertEqual(event.state, "applied")
        self.assertFalse(event.blocked_reason)
        self.assertEqual(len(event.picking_ids), 1)
        self.assertEqual(self.env["stock.quant"]._get_available_quantity(scarce, self.source), 3)

    def test_dispense_unit_other_than_the_product_unit_is_blocked(self):
        tablet = self.env["uom.uom"].create(
            {
                "name": "SRX Test Tablet",
                "category_id": self.product.uom_id.category_id.id,
                "uom_type": "bigger",
                "factor_inv": 1,
            }
        )
        tablet_uuid = str(uuid4())
        self.env["ir.model.data"].create(
            {"module": "init", "name": tablet_uuid, "model": "uom.uom", "res_id": tablet.id}
        )
        resource_uuid = str(uuid4())
        Fulfillment = self.env["stock.picking"].with_user(self.integration_user)

        blocked = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(1, 2, resource_uuid=resource_uuid, uom_external_id=f"init.{tablet_uuid}")
        )

        self.assertEqual(blocked["status"], "blocked")
        self.assertEqual(blocked["reason"], "unit-not-product-unit")
        self.assertFalse(self._request_lines().qty_delivered)

        corrected = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(2, 2, resource_uuid=resource_uuid, digest="b" * 64)
        )
        self.assertEqual(corrected["status"], "applied")
        self.assertEqual(self._request_lines().qty_delivered, 2)

    def test_stock_roles_read_clinical_fulfillment_events(self):
        for group in ("pharmacist", "storekeeper", "inventory_manager"):
            user = new_test_user(
                self.env,
                login=f"srx-fulfillment-event-reader-{group}",
                groups=f"base.group_user,srx_hospital_finance.group_srx_{group}",
            )
            events = self.env["srx.clinical.fulfillment.event"].with_user(user)
            self.assertTrue(events.check_access_rights("read", raise_exception=False), group)
            self.assertFalse(events.check_access_rights("write", raise_exception=False), group)

    def test_exact_roles_and_uuid_location_binding(self):
        names = {
            "Billing Cashier",
            "Finance Officer",
            "Pharmacist",
            "Storekeeper",
            "Inventory Manager",
            "Procurement Officer",
        }
        groups = self.env["res.groups"].search([("name", "in", list(names))])
        self.assertEqual(len(groups), 6)
        self.assertEqual(set(groups.mapped("name")), names)
        self.assertEqual(set(groups.mapped("full_name")), names)
        self.assertEqual(self.source.srx_openmrs_location_uuid, self.source_uuid)
        self.assertEqual(self.source.removal_strategy_id.method, "fefo")
        with self.assertRaises(ValidationError):
            self.env["stock.location"].srx_configure_openmrs_location(
                str(uuid4()), "WH", "Stock/Test Source", "Conflicting Test Source"
            )

    def test_canonical_application_identity_has_bounded_service_grants(self):
        application_user = self.env.ref("base.user_admin")
        self.assertTrue(
            application_user.has_group(
                "srx_hospital_finance.group_srx_clinical_fulfillment_integration"
            )
        )
        self.assertTrue(
            application_user.has_group(
                "srx_hospital_finance.group_srx_financial_read_facade"
            )
        )
        self.assertFalse(
            self.ordinary_user.has_group(
                "srx_hospital_finance.group_srx_clinical_fulfillment_integration"
            )
        )
        self.assertFalse(
            self.ordinary_user.has_group(
                "srx_hospital_finance.group_srx_financial_read_facade"
            )
        )

    def test_price_read_accepts_a_ciel_orderable(self):
        # D237: laboratory orderables are CIEL concepts (785AAAA...).
        ciel = "1019AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        self.env["ir.model.data"].create(
            {
                "module": "init",
                "name": ciel,
                "model": "product.product",
                "res_id": self.product.id,
                "noupdate": True,
            }
        )
        price = self.env["product.product"].with_user(
            self.read_facade_user
        ).srx_get_patient_order_price(ciel, self.patient_uuid, self.source_uuid)
        self.assertEqual(price["status"], "ok")
        self.assertEqual(price["orderable"], ciel)
        self.assertEqual(price["amount"], 37.5)

    def test_bounded_price_and_availability_reads(self):
        Product = self.env["product.product"].with_user(self.read_facade_user)
        self.env["stock.quant"]._update_reserved_quantity(
            self.product, self.source, 2, lot_id=self.later_lot
        )
        price = Product.srx_get_patient_order_price(
            self.orderable_uuid, self.patient_uuid, self.source_uuid
        )
        self.assertEqual(
            set(price),
            {
                "status",
                "orderable",
                "patient",
                "location",
                "productDisplay",
                "productUom",
                "productUomCode",
                "amount",
                "currency",
                "quantityBasis",
                "taxTreatment",
                "computedAt",
                "pricelistRuleId",
            },
        )
        self.assertEqual(price["status"], "ok")
        self.assertEqual(price["orderable"], self.orderable_uuid)
        self.assertEqual(price["patient"], self.patient_uuid)
        self.assertEqual(price["location"], self.source_uuid)
        self.assertEqual(price["productDisplay"], self.product.display_name)
        self.assertEqual(price["productUom"], self.product.uom_id.name)
        self.assertEqual(price["productUomCode"], self.product.uom_id.id)
        self.assertEqual(price["amount"], 37.5)
        self.assertEqual(price["currency"], self.env.company.currency_id.name)
        self.assertEqual(price["quantityBasis"], 1.0)
        self.assertEqual(price["taxTreatment"], "excluded-not-evaluated")
        self.assertEqual(price["pricelistRuleId"], self.price_rule.id)
        self.assertTrue(fields.Datetime.from_string(price["computedAt"]))

        availability = Product.srx_get_available_to_dispense(
            self.orderable_uuid, self.source_uuid
        )
        self.assertEqual(
            set(availability),
            {
                "status",
                "orderable",
                "location",
                "productDisplay",
                "productUom",
                "productUomCode",
                "quantity",
                "reservationsDeducted",
                "childLocationsIncluded",
                "expirationExcluded",
                "reservationMade",
                "computedAt",
            },
        )
        self.assertEqual(availability["status"], "ok")
        self.assertEqual(availability["orderable"], self.orderable_uuid)
        self.assertEqual(availability["location"], self.source_uuid)
        self.assertEqual(availability["productDisplay"], self.product.display_name)
        self.assertEqual(availability["productUom"], self.product.uom_id.name)
        self.assertEqual(availability["productUomCode"], self.product.uom_id.id)
        self.assertEqual(availability["quantity"], 13)
        self.assertIs(availability["reservationsDeducted"], True)
        self.assertIs(availability["childLocationsIncluded"], True)
        self.assertIs(availability["expirationExcluded"], True)
        self.assertIs(availability["reservationMade"], False)
        self.assertTrue(fields.Datetime.from_string(availability["computedAt"]))
        with self.assertRaises(AccessError):
            self.env["product.product"].with_user(
                self.ordinary_user
            ).srx_get_available_to_dispense(self.orderable_uuid, self.source_uuid)
        with self.assertRaises(ValidationError):
            Product.srx_get_available_to_dispense(
                self.orderable_uuid.upper(), self.source_uuid
            )

    def test_bounded_availability_preserves_zero_and_non_stockable(self):
        Product = self.env["product.product"].with_user(self.read_facade_user)
        _, empty_uuid = self._create_orderable(name="SRX zero-stock product")
        empty = Product.srx_get_available_to_dispense(empty_uuid, self.source_uuid)
        self.assertEqual(empty["status"], "ok")
        self.assertEqual(empty["quantity"], 0)

        service, service_uuid = self._create_orderable(
            name="SRX non-stockable service", type="service"
        )
        self.assertEqual(service.type, "service")
        self.assertEqual(
            Product.srx_get_available_to_dispense(service_uuid, self.source_uuid),
            {
                "status": "not-applicable",
                "orderable": service_uuid,
                "location": self.source_uuid,
                "reason": "non-stockable",
            },
        )

    def test_bounded_availability_floors_only_the_signed_aggregate(self):
        Product = self.env["product.product"].with_user(self.read_facade_user)
        negative_product, negative_uuid = self._create_orderable(
            name="SRX signed negative stock"
        )
        self.env["stock.quant"]._update_available_quantity(
            negative_product, self.source, -3
        )
        availability = Product.srx_get_available_to_dispense(
            negative_uuid, self.source_uuid
        )
        self.assertEqual(availability["quantity"], 0)

    def test_bounded_availability_rejects_malformed_tracked_stock(self):
        Product = self.env["product.product"].with_user(self.read_facade_user)
        malformed_product, malformed_uuid = self._create_orderable(
            name="SRX tracked stock without a lot", tracking="lot"
        )
        self.env["stock.quant"]._update_available_quantity(
            malformed_product, self.source, 1
        )
        with self.assertRaisesRegex(ValidationError, "SRX_STOCK_CONTEXT_INTEGRITY"):
            Product.srx_get_available_to_dispense(malformed_uuid, self.source_uuid)

    def test_bounded_availability_rejects_missing_expiration_context(self):
        Product = self.env["product.product"].with_user(self.read_facade_user)
        expiring_product, expiring_uuid = self._create_orderable(
            name="SRX expiration context failure",
            tracking="lot",
            use_expiration_date=True,
        )
        incomplete_lot = self.env["stock.lot"].create(
            {
                "name": "SRX-MISSING-REMOVAL",
                "product_id": expiring_product.id,
                "company_id": self.env.company.id,
                "expiration_date": fields.Datetime.now() + timedelta(days=30),
            }
        )
        incomplete_lot.removal_date = False
        self.env["stock.quant"]._update_available_quantity(
            expiring_product, self.source, 1, lot_id=incomplete_lot
        )
        with self.assertRaisesRegex(ValidationError, "SRX_STOCK_CONTEXT_INTEGRITY"):
            Product.srx_get_available_to_dispense(expiring_uuid, self.source_uuid)

    def test_bounded_reads_return_stable_mapping_and_company_errors(self):
        Product = self.env["product.product"].with_user(self.read_facade_user)
        with self.assertRaisesRegex(ValidationError, "SRX_ORDERABLE_NOT_FOUND"):
            Product.srx_get_available_to_dispense(str(uuid4()), self.source_uuid)

        self.product.sale_ok = False
        with self.assertRaisesRegex(
            ValidationError, "SRX_ORDERABLE_MAPPING_INTEGRITY"
        ):
            Product.srx_get_available_to_dispense(self.orderable_uuid, self.source_uuid)
        self.product.sale_ok = True

        self.patient.srx_is_payer = True
        with self.assertRaisesRegex(ValidationError, "SRX_PATIENT_MAPPING_INTEGRITY"):
            Product.srx_get_patient_order_price(
                self.orderable_uuid, self.patient_uuid, self.source_uuid
            )
        self.patient.srx_is_payer = False

        other_company = self.env["res.company"].create({"name": "SRX other company"})
        _, mismatched_uuid = self._create_orderable(
            name="SRX company mismatch", company_id=other_company.id
        )
        with self.assertRaisesRegex(ValidationError, "SRX_COMPANY_CONTEXT_INTEGRITY"):
            Product.srx_get_available_to_dispense(mismatched_uuid, self.source_uuid)

    def test_reimported_ordering_locations_keep_their_empty_paths(self):
        """An Initializer re-import restates ordering rows unchanged (HIS-0020-D-230)."""
        Mapping = self.env["srx.stock.location.mapping"]
        source_mapping = Mapping.search([("openmrs_uuid", "=", self.source_uuid)])
        clinics = Mapping.create(
            [
                {
                    "kind": "ordering",
                    "openmrs_uuid": str(uuid4()),
                    "openmrs_name": name,
                    "serving_mapping_id": source_mapping.id,
                }
                for name in ("Re-import Clinic A", "Re-import Clinic B")
            ]
        )
        for clinic in clinics:
            clinic.write(
                {
                    "openmrs_name": clinic.openmrs_name + " renamed",
                    "warehouse_code": "",
                    "relative_path": "",
                    "kind": "ordering",
                    "serving_mapping_id": source_mapping.id,
                }
            )
        for clinic in clinics:
            self.assertFalse(clinic.warehouse_code)
            self.assertFalse(clinic.relative_path)
            self.assertTrue(clinic.openmrs_name.endswith(" renamed"))

    def test_ordering_location_reads_from_its_serving_stock_location(self):
        """A prescriber orders at a clinic; the stock that serves it answers (HIS-0025-D-35)."""
        Mapping = self.env["srx.stock.location.mapping"]
        source_mapping = Mapping.search([("openmrs_uuid", "=", self.source_uuid)])
        clinic_uuid = str(uuid4())
        clinic = Mapping.create(
            {
                "kind": "ordering",
                "openmrs_uuid": clinic_uuid,
                "openmrs_name": "Test Clinic",
                "serving_mapping_id": source_mapping.id,
            }
        )
        self.assertFalse(clinic.location_id)

        Product = self.env["product.product"].with_user(self.read_facade_user)
        at_clinic = Product.srx_get_available_to_dispense(self.orderable_uuid, clinic_uuid)
        at_stock = Product.srx_get_available_to_dispense(self.orderable_uuid, self.source_uuid)
        self.assertEqual(at_clinic["status"], "ok")
        self.assertEqual(at_clinic["location"], clinic_uuid)
        self.assertEqual(at_clinic["quantity"], at_stock["quantity"])
        price = Product.srx_get_patient_order_price(
            self.orderable_uuid, self.patient_uuid, clinic_uuid
        )
        self.assertEqual(price["location"], clinic_uuid)
        self.assertEqual(price["amount"], 37.5)

        with self.assertRaises(ValidationError):
            Mapping.create(
                {
                    "kind": "ordering",
                    "openmrs_uuid": str(uuid4()),
                    "openmrs_name": "Clinic served by a clinic",
                    "serving_mapping_id": clinic.id,
                }
            )
        with self.assertRaises(ValidationError):
            Mapping.create(
                {
                    "kind": "ordering",
                    "openmrs_uuid": str(uuid4()),
                    "openmrs_name": "Clinic with its own stock path",
                    "warehouse_code": "WH",
                    "relative_path": "Stock/Test Source",
                    "serving_mapping_id": source_mapping.id,
                }
            )

        # Dispense consumption still happens only at a stock location.
        payload = self._payload(1, 1)
        payload["location_uuid"] = clinic_uuid
        dispense = self.env["stock.picking"].with_user(
            self.integration_user
        ).srx_apply_clinical_fulfillment(payload)
        self.assertEqual(dispense["status"], "poisoned")
        self.assertEqual(dispense["reason"], "immutable-location-unmapped")

    def test_clinical_fulfillment_replay_correction_and_poison(self):
        first_resource_uuid = str(uuid4())
        second_resource_uuid = str(uuid4())
        Fulfillment = self.env["stock.picking"].with_user(self.integration_user)
        first = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(1, 2, resource_uuid=first_resource_uuid)
        )
        event = self.env["srx.clinical.fulfillment.event"].search(
            [("event_id", "=", first["event_id"])]
        )
        with self.assertRaises(AccessError):
            event.with_user(self.integration_user).write({"state": "poisoned"})
        replay = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(1, 2, resource_uuid=first_resource_uuid)
        )
        second = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(
                1,
                2,
                resource_uuid=second_resource_uuid,
                digest="b" * 64,
            )
        )
        correction = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(
                2,
                1,
                resource_uuid=first_resource_uuid,
                digest="c" * 64,
            )
        )
        older = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(
                0,
                2,
                resource_uuid=first_resource_uuid,
                digest="d" * 64,
            )
        )
        poison = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(
                2,
                1,
                resource_uuid=first_resource_uuid,
                digest="e" * 64,
            )
        )

        self.assertEqual(first["status"], "applied")
        self.assertEqual(replay["status"], "noop")
        self.assertEqual(second["fulfilled_quantity"], 4)
        self.assertEqual(correction["effect_quantity"], -1)
        self.assertEqual(older["status"], "noop_older")
        self.assertEqual(poison["status"], "poisoned")

        mismatched_location_resource = str(uuid4())
        mismatched_location = self._payload(
            1,
            1,
            resource_uuid=mismatched_location_resource,
            digest="6" * 64,
        )
        mismatched_location["location_uuid"] = str(uuid4())
        location_poison = Fulfillment.srx_apply_clinical_fulfillment(
            mismatched_location
        )
        self.assertEqual(location_poison["status"], "poisoned")
        self.assertEqual(
            location_poison["reason"], "immutable-location-mismatch"
        )
        self.assertEqual(
            Fulfillment.srx_apply_clinical_fulfillment(
                {
                    **mismatched_location,
                    "source_version": 2,
                    "digest": "7" * 64,
                }
            ),
            {
                "status": "poisoned",
                "event_id": location_poison["event_id"],
                "reason": "immutable-location-mismatch",
            },
        )

        unmapped_location_resource = str(uuid4())
        self.order.order_line.sudo().write({"srx_openmrs_location_uuid": False})
        unmapped_location = self._payload(
            1,
            1,
            resource_uuid=unmapped_location_resource,
            digest="8" * 64,
        )
        unmapped_location.update(
            {
                "location_uuid": str(uuid4()),
            }
        )
        unmapped_location_poison = Fulfillment.srx_apply_clinical_fulfillment(
            unmapped_location
        )
        self.assertEqual(unmapped_location_poison["status"], "poisoned")
        self.assertEqual(
            unmapped_location_poison["reason"], "immutable-location-unmapped"
        )
        self.assertEqual(
            Fulfillment.srx_apply_clinical_fulfillment(
                {
                    **unmapped_location,
                    "source_version": 2,
                    "digest": "9" * 64,
                }
            ),
            {
                "status": "poisoned",
                "event_id": unmapped_location_poison["event_id"],
                "reason": "immutable-location-unmapped",
            },
        )
        self.assertFalse(self.order.order_line.srx_openmrs_location_uuid)
        self.assertEqual(self.order.order_line.srx_requested_quantity, 5)
        self.order.order_line.sudo().write(
            {"srx_openmrs_location_uuid": self.source_uuid}
        )

        unmapped_uom = self._payload(
            1,
            1,
            resource_uuid=str(uuid4()),
            digest="a" * 64,
        )
        unmapped_uom["uom_external_id"] = f"init.{uuid4()}"
        uom_poison = Fulfillment.srx_apply_clinical_fulfillment(unmapped_uom)
        self.assertEqual(uom_poison["status"], "poisoned")
        self.assertEqual(uom_poison["reason"], "immutable-uom-unmapped")

        invalid_uom = self._payload(
            1,
            1,
            resource_uuid=str(uuid4()),
            digest="b" * 64,
        )
        invalid_uom["uom_external_id"] = "uom.product_uom_meter"
        # D229: a mapped unit that is not the product's own unit is visible.
        invalid_uom_blocked = Fulfillment.srx_apply_clinical_fulfillment(invalid_uom)
        self.assertEqual(
            (invalid_uom_blocked["status"], invalid_uom_blocked["reason"]),
            ("blocked", "unit-not-product-unit"),
        )
        self.assertFalse(
            self.env["srx.clinical.fulfillment.event"]
            .search([("resource_uuid", "=", invalid_uom["resource_uuid"])])
            .picking_ids
        )
        self.assertFalse(
            self.env["srx.clinical.fulfillment.event"]
            .search(
                [
                    (
                        "resource_uuid",
                        "in",
                        [
                            mismatched_location_resource,
                            unmapped_location_resource,
                            unmapped_uom["resource_uuid"],
                        ],
                    )
                ]
            )
            .picking_ids
        )
        self.assertEqual(self.order.order_line.srx_requested_quantity, 5)
        self.assertEqual(self.order.order_line.srx_fulfilled_quantity, 3)
        self.assertEqual(self.order.order_line.product_uom_qty, 3)
        issues = self.order.order_line.srx_clinical_picking_ids.filtered(
            lambda picking: picking.srx_clinical_effect == "issue"
        )
        returns = self.order.order_line.srx_clinical_picking_ids.filtered(
            lambda picking: picking.srx_clinical_effect == "return"
        )
        self.assertEqual(set(issues.mapped("state")), {"done"})
        self.assertEqual(set(returns.mapped("state")), {"done"})
        self.assertEqual(len(issues), 2)
        first_issue = issues.filtered(
            lambda picking: picking.srx_clinical_resource_uuid
            == first_resource_uuid
        )
        self.assertEqual(len(first_issue), 1)
        self.assertEqual(first_issue.move_line_ids.lot_id, self.lot)
        self.assertEqual(issues.srx_clinical_location_id, self.source)
        self.assertEqual(issues.srx_clinical_product_id, self.product)
        self.assertEqual(issues.move_ids.sale_line_id, self.order.order_line)
        self.assertIn(returns.move_ids.origin_returned_move_id, issues.move_ids)

        # D229: dispensing beyond the prescription is visible and issues nothing.
        overfill_resource_uuid = str(uuid4())
        overfill = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(
                1,
                3,
                resource_uuid=overfill_resource_uuid,
                digest="f" * 64,
            )
        )
        self.assertEqual(
            (overfill["status"], overfill["reason"]),
            ("blocked", "exceeds-prescribed-quantity"),
        )
        overfill_event = self.env["srx.clinical.fulfillment.event"].search(
            [("resource_uuid", "=", overfill_resource_uuid)]
        )
        self.assertEqual(overfill_event.state, "blocked")
        self.assertFalse(overfill_event.picking_ids)
        self.assertFalse(
            self.env["stock.picking"].search(
                [("srx_clinical_resource_uuid", "=", overfill_resource_uuid)]
            )
        )

        insufficient_stock_resource_uuid = str(uuid4())
        insufficient_stock = self._payload(
            1,
            1,
            resource_uuid=insufficient_stock_resource_uuid,
            digest="1" * 64,
        )
        early_expiration = self.lot.expiration_date
        later_expiration = self.later_lot.expiration_date
        expired_at = fields.Datetime.now() - timedelta(days=1)
        self.lot.expiration_date = expired_at
        self.later_lot.expiration_date = expired_at
        try:
            # D229: expired-only stock is a visible blocked event, not a rollback.
            insufficient = Fulfillment.srx_apply_clinical_fulfillment(insufficient_stock)
            self.assertEqual(
                (insufficient["status"], insufficient["reason"]),
                ("blocked", "insufficient-stock"),
            )
        finally:
            self.lot.expiration_date = early_expiration
            self.later_lot.expiration_date = later_expiration
        self.order.order_line.invalidate_recordset()
        self.assertEqual(
            self.order.order_line.srx_openmrs_location_uuid, self.source_uuid
        )
        self.assertEqual(self.order.order_line.srx_requested_quantity, 5)
        self.assertEqual(self.order.order_line.product_uom_qty, 3)
        self.assertFalse(
            self.env["srx.clinical.fulfillment.event"]
            .search([("resource_uuid", "=", insufficient_stock_resource_uuid)])
            .picking_ids
        )
        self.assertFalse(
            self.env["stock.picking"].search(
                [
                    (
                        "srx_clinical_resource_uuid",
                        "=",
                        insufficient_stock_resource_uuid,
                    )
                ]
            )
        )
        with self.assertRaises(AccessError):
            self.env["stock.picking"].with_user(
                self.ordinary_user
            ).srx_apply_clinical_fulfillment(
                self._payload(1, 1, resource_uuid=str(uuid4()), digest="1" * 64)
            )

        self.order.action_confirm()
        self.assertFalse(
            self.order.order_line.move_ids.filtered(
                lambda move: not move.picking_id.srx_clinical_effect
            )
        )

    def test_medical_supply_fulfillment_is_partial_cumulative_native_stock(self):
        request_uuid = str(uuid4())
        first_resource_uuid = str(uuid4())
        second_resource_uuid = str(uuid4())
        supply_line = self.env["sale.order.line"].create(
            {
                "order_id": self.order.id,
                "product_id": self.requisition_product.id,
                "product_uom_qty": 4,
                "product_uom": self.requisition_product.uom_id.id,
                "srx_source_resource_type": "SupplyRequest",
                "srx_source_resource_uuid": request_uuid,
                "srx_source_resource_version": "1",
                "srx_source_event_id": f"SupplyRequest:{request_uuid}:1",
            }
        )
        supply_concept_uuid = "166451AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        self.env["ir.model.data"].create(
            {
                "module": "init",
                "name": supply_concept_uuid,
                "model": "product.product",
                "res_id": self.requisition_product.id,
                "noupdate": True,
            }
        )
        Fulfillment = self.env["stock.picking"].with_user(self.integration_user)

        def supply_payload(version, quantity, resource_uuid, digest):
            payload = self._payload(
                version,
                quantity,
                resource_uuid=resource_uuid,
                digest=digest,
                orderable_uuid=supply_concept_uuid,
            )
            payload.update(
                {
                    "resource_type": "MedicalSupplyDispense",
                    "request_resource_type": "SupplyRequest",
                    "request_resource_uuid": request_uuid,
                }
            )
            return payload

        first = Fulfillment.srx_apply_clinical_fulfillment(
            supply_payload(1, 2, first_resource_uuid, "2" * 64)
        )
        second = Fulfillment.srx_apply_clinical_fulfillment(
            supply_payload(1, 1, second_resource_uuid, "3" * 64)
        )
        correction = Fulfillment.srx_apply_clinical_fulfillment(
            supply_payload(2, 1, first_resource_uuid, "4" * 64)
        )

        self.assertEqual(first["status"], "applied")
        self.assertEqual(second["fulfilled_quantity"], 3)
        self.assertEqual(correction["effect_quantity"], -1)
        self.assertEqual(correction["fulfilled_quantity"], 2)
        self.assertEqual(supply_line.srx_requested_quantity, 4)
        self.assertEqual(supply_line.srx_fulfilled_quantity, 2)
        self.assertEqual(supply_line.product_uom_qty, 2)

        events = self.env["srx.clinical.fulfillment.event"].search(
            [("request_resource_uuid", "=", request_uuid)]
        )
        self.assertEqual(len(events), 3)
        self.assertEqual(set(events.mapped("resource_type")), {"MedicalSupplyDispense"})
        self.assertEqual(set(events.mapped("request_resource_type")), {"SupplyRequest"})
        self.assertEqual(
            set(events.mapped("resource_uuid")),
            {first_resource_uuid, second_resource_uuid},
        )

        issues = supply_line.srx_clinical_picking_ids.filtered(
            lambda picking: picking.srx_clinical_effect == "issue"
        )
        returns = supply_line.srx_clinical_picking_ids.filtered(
            lambda picking: picking.srx_clinical_effect == "return"
        )
        self.assertEqual(len(issues), 2)
        self.assertEqual(len(returns), 1)
        self.assertEqual(set((issues | returns).mapped("state")), {"done"})
        self.assertIn(returns.move_ids.origin_returned_move_id, issues.move_ids)
        self.assertEqual(
            self.env["stock.quant"]._get_available_quantity(
                self.requisition_product, self.source
            ),
            8,
        )

        wrong_pair = supply_payload(1, 1, str(uuid4()), "5" * 64)
        wrong_pair["request_resource_type"] = "MedicationRequest"
        with self.assertRaisesRegex(
            ValidationError,
            "Clinical fulfillment request type does not match its resource type",
        ):
            Fulfillment.srx_apply_clinical_fulfillment(wrong_pair)

    def test_clinical_fulfillment_preserves_epoch_millisecond_versions(self):
        resource_uuid = str(uuid4())
        Fulfillment = self.env["stock.picking"].with_user(self.integration_user)
        version = 1735689600123

        applied = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(version, 1, resource_uuid=resource_uuid)
        )
        event = self.env["srx.clinical.fulfillment.event"].search(
            [("event_id", "=", applied["event_id"])]
        )
        picking = self.env["stock.picking"].browse(applied["picking_ids"])
        older = Fulfillment.srx_apply_clinical_fulfillment(
            self._payload(
                999999999999,
                0,
                resource_uuid=resource_uuid,
                digest="2" * 64,
            )
        )

        self.assertEqual(event.source_version, str(version))
        self.assertEqual(picking.srx_source_version, str(version))
        self.assertEqual(older["status"], "noop_older")

    def test_requisition_is_approved_then_fulfilled_by_native_transfer(self):
        storekeeper = new_test_user(
            self.env,
            login="srx-requisition-storekeeper",
            groups="base.group_user,srx_hospital_finance.group_srx_storekeeper",
        )
        manager = new_test_user(
            self.env,
            login="srx-requisition-manager",
            groups="base.group_user,srx_hospital_finance.group_srx_inventory_manager",
        )
        internal_type = self.warehouse.int_type_id
        requisition = self.env["srx.stock.requisition"].with_user(storekeeper).create(
            {
                "source_location_id": self.source.id,
                "destination_location_id": self.destination.id,
                "picking_type_id": internal_type.id,
                "reason": "Ward replenishment",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.requisition_product.id,
                            "requested_quantity": 4,
                        },
                    )
                ],
            }
        )
        requisition.action_submit()
        requisition.with_user(manager).write(
            {"decision_note": "Clarify the ward replenishment reason"}
        )
        requisition.with_user(manager).action_return()
        self.assertEqual(requisition.state, "returned")
        with self.assertRaises(AccessError):
            requisition.with_user(storekeeper).with_context(
                srx_requisition_transition=True
            ).write({"state": "approved"})
        requisition.with_user(storekeeper).write(
            {"reason": "Ward replenishment after reviewed count"}
        )
        requisition.with_user(storekeeper).action_submit()
        requisition.line_ids.with_user(manager).write({"approved_quantity": 3})
        requisition.with_user(manager).action_approve()
        requisition.with_user(storekeeper).action_create_transfer()

        self.assertEqual(requisition.state, "approved")
        self.assertTrue(requisition.picking_id)
        self.assertEqual(requisition.picking_id.move_ids.product_uom_qty, 3)
        requisition.picking_id.move_line_ids.write({"picked": True})
        requisition.picking_id.with_context(skip_backorder=True).button_validate()
        requisition.with_user(storekeeper).action_mark_fulfilled()
        self.assertEqual(requisition.state, "fulfilled")

    def test_ten_warehouse_report_outcomes_are_fixed_native_read_only_views(self):
        expected = {
            "action_srx_stock_status_report": (
                "Stock Status",
                "stock.quant",
                [("location_id.usage", "=", "internal")],
            ),
            "action_srx_stock_consumption_report": (
                "Stock Consumption",
                "stock.move.line",
                [
                    ("state", "=", "done"),
                    ("location_id.usage", "=", "internal"),
                    ("location_dest_id.usage", "!=", "internal"),
                ],
            ),
            "action_srx_stock_receipt_report": (
                "Stock Receipt",
                "stock.move.line",
                [
                    ("state", "=", "done"),
                    ("location_id.usage", "!=", "internal"),
                    ("location_dest_id.usage", "=", "internal"),
                ],
            ),
            "action_srx_stock_issue_report": (
                "Stock Issue",
                "stock.move.line",
                [
                    ("state", "=", "done"),
                    ("picking_id.picking_type_id.code", "=", "outgoing"),
                ],
            ),
            "action_srx_stock_forecast_report": (
                "Stock Forecast",
                "product.product",
                [("detailed_type", "=", "product")],
            ),
            "action_srx_stock_expiry_report": (
                "Stock Expiry and Expiry Forecast",
                "stock.quant",
                [
                    ("location_id.usage", "=", "internal"),
                    ("quantity", ">", 0),
                    ("lot_id", "!=", False),
                    ("expiration_date", "!=", False),
                ],
            ),
            "action_srx_stock_out_report": (
                "Stock-Out",
                "stock.warehouse.orderpoint",
                [("qty_to_order", ">", 0.0)],
            ),
            "action_srx_stock_transfer_out_report": (
                "Stock Transfer Out",
                "stock.move.line",
                [
                    ("state", "=", "done"),
                    ("location_id.usage", "=", "internal"),
                    ("location_dest_id.usage", "=", "internal"),
                ],
            ),
            "action_srx_stock_transfer_in_report": (
                "Stock Transfer In",
                "stock.move.line",
                [
                    ("state", "=", "done"),
                    ("location_id.usage", "=", "internal"),
                    ("location_dest_id.usage", "=", "internal"),
                ],
            ),
            "action_srx_most_least_moving_report": (
                "Most/Least Moving Items",
                "stock.move.line",
                [
                    ("state", "=", "done"),
                    ("location_id.usage", "=", "internal"),
                    ("location_dest_id.usage", "!=", "internal"),
                ],
            ),
        }
        actions = []
        for xml_id, (name, model, domain) in expected.items():
            action = self.env.ref(f"srx_hospital_finance.{xml_id}")
            actions.append(action)
            self.assertEqual(action.name, name)
            self.assertEqual(action.res_model, model)
            self.assertEqual(safe_eval(action.domain), domain)
            context = safe_eval(action.context)
            self.assertIs(context["create"], False)
            self.assertIs(context["edit"], False)
            self.assertIs(context["delete"], False)
            # This executes the exact action domain through the owning native
            # ORM model and rejects stale or invented field names.
            self.env[model].search(domain, limit=1)

        report_menu = self.env.ref(
            "srx_hospital_finance.menu_srx_warehouse_reports"
        )
        report_group = self.env.ref(
            "srx_hospital_finance.group_srx_inventory_manager"
        )
        self.assertEqual(report_menu.groups_id, report_group)
        children = report_menu.child_id.sorted("sequence")
        self.assertEqual(
            children.mapped("name"), [value[0] for value in expected.values()]
        )
        self.assertEqual(
            {menu.action.id for menu in children}, {action.id for action in actions}
        )

        readonly_tree_views = (
            "view_srx_stock_move_line_report_tree",
            "view_srx_stock_quant_report_tree",
            "view_srx_stock_forecast_report_tree",
            "view_srx_stock_out_report_tree",
        )
        for xml_id in readonly_tree_views:
            view = self.env.ref(f"srx_hospital_finance.{xml_id}")
            tree = etree.fromstring(view.arch_db.encode())
            self.assertEqual(tree.tag, "tree")
            self.assertEqual(tree.get("create"), "false")
            self.assertEqual(tree.get("edit"), "false")
            self.assertEqual(tree.get("delete"), "false")

        saved_filter_ids = (
            "filter_srx_stock_status_report",
            "filter_srx_stock_consumption_report",
            "filter_srx_stock_receipt_report",
            "filter_srx_stock_issue_report",
            "filter_srx_stock_forecast_report",
            "filter_srx_stock_expiry_report",
            "filter_srx_stock_out_report",
            "filter_srx_stock_transfer_out_report",
            "filter_srx_stock_transfer_in_report",
            "filter_srx_most_moving_report",
            "filter_srx_least_moving_report",
        )
        saved_filters = self.env["ir.filters"].browse(
            [
                self.env.ref(f"srx_hospital_finance.{xml_id}").id
                for xml_id in saved_filter_ids
            ]
        )
        self.assertEqual(len(saved_filters), 11)
        moving_action = self.env.ref(
            "srx_hospital_finance.action_srx_most_least_moving_report"
        )
        self.assertEqual(
            saved_filters.filtered(
                lambda item: item.action_id.id == moving_action.id
            ).mapped("name"),
            ["Most Moving", "Least Moving"],
        )
        action_models = {action.id: action.res_model for action in actions}
        for saved_filter in saved_filters:
            self.assertTrue(saved_filter.action_id)
            self.assertEqual(
                saved_filter.model_id, action_models[saved_filter.action_id.id]
            )
            self.env[saved_filter.model_id].search(
                safe_eval(saved_filter.domain), limit=1
            )
            safe_eval(saved_filter.context)
            safe_eval(saved_filter.sort)

    def test_clinical_reports_are_hospital_wide_but_remain_read_only(self):
        result = self.env["stock.picking"].with_user(
            self.integration_user
        ).srx_apply_clinical_fulfillment(
            self._payload(1, 1, resource_uuid=str(uuid4()))
        )
        picking = self.env["stock.picking"].browse(result["picking_ids"])
        move = picking.move_ids
        move_line = picking.move_line_ids
        clinical_line = self.order.order_line

        for role, group in (
            ("pharmacist", "srx_hospital_finance.group_srx_pharmacist"),
            ("storekeeper", "srx_hospital_finance.group_srx_storekeeper"),
        ):
            operator = new_test_user(
                self.env,
                login=f"srx-hospital-clinical-report-{role}",
                groups=f"base.group_user,{group}",
            )
            assigned_locations = operator.groups_id.srx_stock_location_ids
            assigned_picking_types = operator.groups_id.srx_stock_picking_type_ids
            if role == "pharmacist":
                self.assertNotIn(self.source, assigned_locations)
                self.assertNotIn(picking.picking_type_id, assigned_picking_types)
            else:
                self.assertIn(self.source, assigned_locations)
                self.assertIn(self.destination, assigned_locations)
                self.assertIn(picking.picking_type_id, assigned_picking_types)

            self.assertEqual(
                picking.with_user(operator).read(["srx_clinical_effect"])[0][
                    "srx_clinical_effect"
                ],
                "issue",
            )
            self.assertEqual(
                move.with_user(operator).read(["picking_id"])[0]["picking_id"][0],
                picking.id,
            )
            self.assertEqual(
                move_line.with_user(operator).read(["picking_id"])[0]["picking_id"][0],
                picking.id,
            )
            self.assertEqual(
                self.order.with_user(operator).read(["name"])[0]["name"],
                self.order.name,
            )
            self.assertEqual(
                clinical_line.with_user(operator).read(
                    ["srx_source_resource_type"]
                )[0]["srx_source_resource_type"],
                "MedicationRequest",
            )

            with self.assertRaises(AccessError):
                picking.with_user(operator).write({"origin": "unauthorized"})
            with self.assertRaises(AccessError):
                move.with_user(operator).write({"name": "unauthorized"})
            with self.assertRaises(AccessError):
                move_line.with_user(operator).write({"lot_name": "unauthorized"})
            with self.assertRaises(AccessError):
                self.order.with_user(operator).write(
                    {"client_order_ref": "unauthorized"}
                )
            with self.assertRaises(AccessError):
                clinical_line.with_user(operator).write({"name": "unauthorized"})
            with self.assertRaises(AccessError):
                clinical_line.with_user(operator).unlink()

    def test_pharmacist_cannot_mutate_an_unassigned_location(self):
        pharmacist = new_test_user(
            self.env,
            login="srx-location-scoped-pharmacist",
            groups="base.group_user,srx_hospital_finance.group_srx_pharmacist",
        )
        with self.assertRaises(AccessError):
            self.destination.with_user(pharmacist).write({"name": "Unauthorized Rename"})
        with self.assertRaises(AccessError):
            self.env["stock.picking"].with_user(pharmacist).create(
                {
                    "picking_type_id": self.warehouse.int_type_id.id,
                    "location_id": self.source.id,
                    "location_dest_id": self.destination.id,
                }
            )
        with self.assertRaises(AccessError):
            self.env["stock.location"].with_user(pharmacist).create(
                {
                    "name": "Unauthorized Clinical Mapping",
                    "usage": "internal",
                    "location_id": self.source.id,
                    "company_id": self.env.company.id,
                    "srx_openmrs_location_uuid": str(uuid4()),
                }
            )

    def test_fulfillment_rejects_noncanonical_payload(self):
        payload = self._payload(1, 1)
        payload["resourceType"] = payload.pop("resource_type")
        with self.assertRaises(ValidationError):
            self.env["stock.picking"].with_user(
                self.integration_user
            ).srx_apply_clinical_fulfillment(payload)
