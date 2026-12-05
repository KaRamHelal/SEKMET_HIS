/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.mappers;

import static com.ozonehis.fhir.odoo.OdooConstants.FHIR_OPENMRS_INVENTORY_ITEM;

import com.ozonehis.fhir.odoo.OdooConstants;
import com.ozonehis.fhir.odoo.model.OrderHint;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.Coding;
import org.hl7.fhir.r4.model.Extension;
import org.hl7.fhir.r4.model.Quantity;
import org.hl7.fhir.r4.model.StringType;
import org.openmrs.fhir.InventoryItem;
import org.springframework.stereotype.Component;

@Component
public class InventoryItemMapper {

    /** Maps location-aware usable stock returned by the bounded Odoo method. */
    public InventoryItem toFhir(OrderHint hint) {
        InventoryItem resource = new InventoryItem();
        resource.setId(hint.getOrderableUuid());
        resource.setStatus(InventoryItem.InventoryItemStatusCodes.ACTIVE);
        resource.getMeta().setLastUpdated(hint.getComputedAt());

        CodeableConcept code = new CodeableConcept();
        code.addCoding(new Coding()
                .setSystem(FHIR_OPENMRS_INVENTORY_ITEM)
                .setCode(hint.getOrderableUuid())
                .setDisplay(hint.getProductName()));
        code.setText(hint.getProductName());
        resource.addCode(code);
        resource.setNetContent(new Quantity()
                .setValue(hint.getValue())
                .setUnit(hint.getProductUom())
                .setSystem(OdooConstants.FHIR_SRX_ODOO_UOM)
                .setCode(hint.getProductUomCode()));

        Extension context = new Extension(OdooConstants.FHIR_SRX_ORDER_HINT_CONTEXT);
        context.addExtension("orderable", new StringType(hint.getOrderableUuid()));
        context.addExtension("location", new StringType(hint.getLocationUuid()));
        context.addExtension("reservationsDeducted", new org.hl7.fhir.r4.model.BooleanType(true));
        context.addExtension("childLocationsIncluded", new org.hl7.fhir.r4.model.BooleanType(true));
        context.addExtension("expirationExcluded", new org.hl7.fhir.r4.model.BooleanType(true));
        context.addExtension("reservationMade", new org.hl7.fhir.r4.model.BooleanType(false));
        context.addExtension("computedAt", new org.hl7.fhir.r4.model.InstantType(hint.getComputedAt()));
        context.addExtension("contextDigest", new StringType(hint.getContextDigest()));
        resource.addExtension(context);
        return resource;
    }
}
