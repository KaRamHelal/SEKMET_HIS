/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo;

import lombok.NoArgsConstructor;

@NoArgsConstructor
public class OdooConstants {

    public static final String FHIR_OPENMRS_SYSTEM_PREFIX = "http://fhir.openmrs.org/";

    public static final String FHIR_OPENMRS_EXT_PREFIX = FHIR_OPENMRS_SYSTEM_PREFIX + "ext/";

    public static final String FHIR_OPENMRS_CONCEPT_SYSTEM_PREFIX = FHIR_OPENMRS_SYSTEM_PREFIX + "concept-system/";

    public static final String FHIR_OPENMRS_INVENTORY_ITEM = FHIR_OPENMRS_CONCEPT_SYSTEM_PREFIX + "inventory-item";

    public static final String FHIR_SRX_SYSTEM_PREFIX = "https://sekmet-his.org/fhir/";

    public static final String FHIR_SRX_EXT_PREFIX = FHIR_SRX_SYSTEM_PREFIX + "StructureDefinition/";

    public static final String FHIR_SRX_ORDER_HINT_CONTEXT = FHIR_SRX_EXT_PREFIX + "order-hint-context";

    public static final String FHIR_SRX_INVOICE_LINE = FHIR_SRX_EXT_PREFIX + "odoo-invoice-line";

    public static final String FHIR_SRX_INVOICE_TOTALS = FHIR_SRX_EXT_PREFIX + "odoo-invoice-totals";

    public static final String FHIR_SRX_ODOO_INVOICE_NUMBER =
            FHIR_SRX_SYSTEM_PREFIX + "identifier/odoo-account-move-name";

    public static final String FHIR_SRX_OPENMRS_VISIT = FHIR_SRX_SYSTEM_PREFIX + "identifier/openmrs-visit";

    public static final String FHIR_SRX_OPENMRS_PATIENT = FHIR_SRX_SYSTEM_PREFIX + "identifier/openmrs-patient";

    public static final String FHIR_SRX_ODOO_PRODUCT = FHIR_SRX_SYSTEM_PREFIX + "CodeSystem/odoo-product";

    public static final String FHIR_SRX_ODOO_UOM = FHIR_SRX_SYSTEM_PREFIX + "CodeSystem/odoo-uom";

    public static final String FHIR_SRX_ODOO_MOVE_TYPE = FHIR_SRX_SYSTEM_PREFIX + "CodeSystem/odoo-move-type";

    public static final String FHIR_SRX_OPERATION_OUTCOME =
            FHIR_SRX_SYSTEM_PREFIX + "CodeSystem/operation-outcome";

    public static final String FHIR_OPENMRS_FHIR_EXT_MEDICINE = FHIR_OPENMRS_EXT_PREFIX + "medicine";

    public static final String FHIR_OPENMRS_EXT_DRUG_NAME = FHIR_OPENMRS_FHIR_EXT_MEDICINE + "#drugName";

    public static final String FHIR_OPENMRS_EXT_DRUG_STRENGTH = FHIR_OPENMRS_FHIR_EXT_MEDICINE + "#strength";

    public static final String MODEL_EXTERNAL_IDENTIFIER = "ir.model.data";

    public static final String MODEL_PRODUCT = "product.product";

    public static final String MODEL_ACCOUNT_MOVE = "account.move";

    public static final String MODEL_ACCOUNT_MOVE_LINE = "account.move.line";

    public static final String MODEL_PRODUCT_CATEGORY = "product.category";

    public static final String METHOD_PATIENT_ORDER_PRICE = "srx_get_patient_order_price";

    public static final String METHOD_AVAILABLE_TO_DISPENSE = "srx_get_available_to_dispense";
}
