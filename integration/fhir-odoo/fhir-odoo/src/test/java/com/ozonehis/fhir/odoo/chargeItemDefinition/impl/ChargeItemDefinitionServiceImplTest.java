/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.chargeItemDefinition.impl;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.when;

import com.ozonehis.fhir.odoo.api.ProductService;
import com.ozonehis.fhir.odoo.mappers.ChargeItemDefinitionMapper;
import com.ozonehis.fhir.odoo.model.OrderHint;
import java.math.BigDecimal;
import java.util.Date;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.ChargeItemDefinition;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

@ExtendWith(MockitoExtension.class)
class ChargeItemDefinitionServiceImplTest {

    private static final String ORDERABLE = "58a70644-dfcc-4aba-b2e3-c341cc5ebd3b";
    private static final String PATIENT = "0728e496-80f1-4f69-9b09-a6f9607b31fb";
    private static final String LOCATION = "7f65d926-57d6-4402-ae10-a5b3bcbf7986";

    @Mock
    private ProductService productService;

    private ChargeItemDefinitionServiceImpl service;

    @BeforeEach
    void setUp() {
        service = new ChargeItemDefinitionServiceImpl(productService, new ChargeItemDefinitionMapper());
    }

    @Test
    void search_shouldMapTheBoundedPatientPriceAndPreserveZero() {
        when(productService.getPatientOrderPrice(ORDERABLE, PATIENT, LOCATION))
                .thenReturn(OrderHint.builder()
                        .applicable(true)
                        .orderableUuid(ORDERABLE)
                        .patientUuid(PATIENT)
                        .locationUuid(LOCATION)
                        .productName("Clinical product")
                        .productUom("Unit")
                        .productUomCode("4")
                        .currency("EGP")
                        .value(BigDecimal.ZERO)
                        .quantityBasis(BigDecimal.ONE)
                        .taxTreatment("excluded-not-evaluated")
                        .computedAt(new Date(1788352496000L))
                        .build());

        Bundle bundle = service.searchForChargeItemDefinitions(ORDERABLE, PATIENT, LOCATION);

        assertEquals(1, bundle.getTotal());
        ChargeItemDefinition resource = (ChargeItemDefinition) bundle.getEntryFirstRep().getResource();
        assertEquals(
                BigDecimal.ZERO,
                resource.getPropertyGroupFirstRep().getPriceComponentFirstRep().getAmount().getValue());
        assertEquals(
                "EGP",
                resource.getPropertyGroupFirstRep().getPriceComponentFirstRep().getAmount().getCurrency());
    }
}
