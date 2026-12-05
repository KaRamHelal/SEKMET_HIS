/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.inventoryItem.impl;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.when;

import com.ozonehis.fhir.odoo.api.ProductService;
import com.ozonehis.fhir.odoo.mappers.InventoryItemMapper;
import com.ozonehis.fhir.odoo.model.OrderHint;
import java.math.BigDecimal;
import java.util.Date;
import org.hl7.fhir.r4.model.Bundle;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.openmrs.fhir.InventoryItem;

@ExtendWith(MockitoExtension.class)
class InventoryItemServiceImplTest {

    private static final String ORDERABLE = "58a70644-dfcc-4aba-b2e3-c341cc5ebd3b";
    private static final String LOCATION = "7f65d926-57d6-4402-ae10-a5b3bcbf7986";

    @Mock
    private ProductService productService;

    private InventoryItemServiceImpl service;

    @BeforeEach
    void setUp() {
        service = new InventoryItemServiceImpl(productService, new InventoryItemMapper());
    }

    @Test
    void search_shouldMapLocationAwareAvailabilityAndPreserveZero() {
        when(productService.getAvailableToDispense(ORDERABLE, LOCATION)).thenReturn(available(BigDecimal.ZERO));

        Bundle bundle = service.searchForInventoryItems(ORDERABLE, LOCATION);

        assertEquals(1, bundle.getTotal());
        InventoryItem item = (InventoryItem) bundle.getEntryFirstRep().getResource();
        assertEquals(BigDecimal.ZERO, item.getNetContent().getValue());
    }

    @Test
    void search_shouldReturnNotApplicableForAService() {
        when(productService.getAvailableToDispense(ORDERABLE, LOCATION))
                .thenReturn(OrderHint.builder()
                        .applicable(false)
                        .orderableUuid(ORDERABLE)
                        .locationUuid(LOCATION)
                        .build());

        Bundle bundle = service.searchForInventoryItems(ORDERABLE, LOCATION);

        assertEquals(0, bundle.getTotal());
        assertEquals(Bundle.SearchEntryMode.OUTCOME, bundle.getEntryFirstRep().getSearch().getMode());
    }

    private static OrderHint available(BigDecimal value) {
        return OrderHint.builder()
                .applicable(true)
                .orderableUuid(ORDERABLE)
                .locationUuid(LOCATION)
                .productName("Clinical product")
                .productUom("Unit")
                .productUomCode("4")
                .value(value)
                .computedAt(new Date(1788352496000L))
                .build();
    }
}
