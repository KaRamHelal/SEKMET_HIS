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
import org.hl7.fhir.r4.model.ChargeItemDefinition;
import org.hl7.fhir.r4.model.Extension;
import org.junit.jupiter.api.Test;

class ChargeItemDefinitionMapperTest {

    @Test
    void shouldMapOnlyTheContextBoundPatientPrice() {
        Date computedAt = new Date(1788352496000L);
        OrderHint hint = OrderHint.builder()
                .applicable(true)
                .orderableUuid("58a70644-dfcc-4aba-b2e3-c341cc5ebd3b")
                .patientUuid("0728e496-80f1-4f69-9b09-a6f9607b31fb")
                .locationUuid("7f65d926-57d6-4402-ae10-a5b3bcbf7986")
                .productName("Clinical product")
                .productUom("Unit")
                .productUomCode("4")
                .currency("EGP")
                .value(BigDecimal.ZERO)
                .quantityBasis(BigDecimal.ONE)
                .taxTreatment("excluded-not-evaluated")
                .pricelistRuleId(31)
                .computedAt(computedAt)
                .contextDigest("digest")
                .build();

        ChargeItemDefinition resource = new ChargeItemDefinitionMapper().toFhir(hint);

        assertEquals(hint.getOrderableUuid(), resource.getIdElement().getIdPart());
        assertEquals(computedAt, resource.getMeta().getLastUpdated());
        assertEquals(
                BigDecimal.ZERO,
                resource.getPropertyGroupFirstRep().getPriceComponentFirstRep().getAmount().getValue());
        assertEquals(
                "EGP",
                resource.getPropertyGroupFirstRep().getPriceComponentFirstRep().getAmount().getCurrency());
        Extension context = resource.getExtensionByUrl(OdooConstants.FHIR_SRX_ORDER_HINT_CONTEXT);
        assertEquals(
                "0728e496-80f1-4f69-9b09-a6f9607b31fb",
                context.getExtensionByUrl("patient").getValue().primitiveValue());
        assertEquals("digest", context.getExtensionByUrl("contextDigest").getValue().primitiveValue());
        assertEquals(
                "excluded-not-evaluated",
                context.getExtensionByUrl("taxTreatment").getValue().primitiveValue());
    }
}
