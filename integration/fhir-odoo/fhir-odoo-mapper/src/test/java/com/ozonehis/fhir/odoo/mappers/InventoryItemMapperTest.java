/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.mappers;

import static org.junit.jupiter.api.Assertions.assertEquals;

import com.ozonehis.fhir.odoo.OdooConstants;
import com.ozonehis.fhir.odoo.model.OrderHint;
import java.math.BigDecimal;
import java.util.Date;
import org.hl7.fhir.r4.model.Extension;
import org.junit.jupiter.api.Test;
import org.openmrs.fhir.InventoryItem;

class InventoryItemMapperTest {

    @Test
    void shouldMapOnlyTheContextBoundAvailableQuantity() {
        Date computedAt = new Date(1788352496000L);
        OrderHint hint = OrderHint.builder()
                .applicable(true)
                .orderableUuid("58a70644-dfcc-4aba-b2e3-c341cc5ebd3b")
                .locationUuid("7f65d926-57d6-4402-ae10-a5b3bcbf7986")
                .productName("Clinical product")
                .productUom("Unit")
                .productUomCode("4")
                .value(BigDecimal.ZERO)
                .computedAt(computedAt)
                .contextDigest("digest")
                .build();

        InventoryItem resource = new InventoryItemMapper().toFhir(hint);

        assertEquals(hint.getOrderableUuid(), resource.getIdElement().getIdPart());
        assertEquals(BigDecimal.ZERO, resource.getNetContent().getValue());
        assertEquals(OdooConstants.FHIR_SRX_ODOO_UOM, resource.getNetContent().getSystem());
        assertEquals("4", resource.getNetContent().getCode());
        Extension context = resource.getExtensionByUrl(OdooConstants.FHIR_SRX_ORDER_HINT_CONTEXT);
        assertEquals("true", context.getExtensionByUrl("reservationsDeducted").getValue().primitiveValue());
        assertEquals("true", context.getExtensionByUrl("expirationExcluded").getValue().primitiveValue());
        assertEquals("false", context.getExtensionByUrl("reservationMade").getValue().primitiveValue());
        assertEquals("digest", context.getExtensionByUrl("contextDigest").getValue().primitiveValue());
    }
}
