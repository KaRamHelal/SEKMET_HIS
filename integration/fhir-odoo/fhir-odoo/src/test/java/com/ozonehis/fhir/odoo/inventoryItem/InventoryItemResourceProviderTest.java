/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.inventoryItem;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.Mockito.when;

import ca.uhn.fhir.rest.api.RequestTypeEnum;
import ca.uhn.fhir.rest.api.server.RequestDetails;
import ca.uhn.fhir.rest.server.exceptions.InvalidRequestException;
import ca.uhn.fhir.rest.server.exceptions.MethodNotAllowedException;
import java.util.Map;
import org.hl7.fhir.r4.model.Bundle;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

@ExtendWith(MockitoExtension.class)
class InventoryItemResourceProviderTest {

    private static final String ORDERABLE = "58a70644-dfcc-4aba-b2e3-c341cc5ebd3b";
    private static final String LOCATION = "7f65d926-57d6-4402-ae10-a5b3bcbf7986";

    @Mock
    private InventoryItemService service;

    @Mock
    private RequestDetails requestDetails;

    private InventoryItemResourceProvider provider;

    @BeforeEach
    void setUp() {
        provider = new InventoryItemResourceProvider(service);
    }

    @Test
    void search_shouldRequireAndDelegateTheExactPostContext() {
        Map<String, String[]> parameters = Map.of(
                "code", new String[] {ORDERABLE}, "location", new String[] {LOCATION});
        Bundle expected = new Bundle();
        when(requestDetails.getRequestType()).thenReturn(RequestTypeEnum.POST);
        when(requestDetails.getHeader("Content-Type")).thenReturn("application/x-www-form-urlencoded");
        when(requestDetails.getParameters()).thenReturn(parameters);
        when(service.searchForInventoryItems(ORDERABLE, LOCATION)).thenReturn(expected);

        Bundle actual = provider.searchForInventoryItems(requestDetails);

        assertEquals(expected, actual);
    }

    @Test
    void search_shouldRejectTheFormerCodeOnlyGetContract() {
        when(requestDetails.getRequestType()).thenReturn(RequestTypeEnum.GET);

        assertThrows(
                MethodNotAllowedException.class,
                () -> provider.searchForInventoryItems(requestDetails));
    }

    @Test
    void search_shouldRejectAnUnknownParameter() {
        when(requestDetails.getRequestType()).thenReturn(RequestTypeEnum.POST);
        when(requestDetails.getHeader("Content-Type")).thenReturn("application/x-www-form-urlencoded");
        when(requestDetails.getParameters())
                .thenReturn(Map.of(
                        "code", new String[] {ORDERABLE},
                        "location", new String[] {LOCATION},
                        "warehouse", new String[] {LOCATION}));

        assertThrows(
                InvalidRequestException.class,
                () -> provider.searchForInventoryItems(requestDetails));
    }
}
