/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.invoice;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import ca.uhn.fhir.rest.api.server.RequestDetails;
import ca.uhn.fhir.rest.server.exceptions.InvalidRequestException;
import java.util.Map;
import java.util.Optional;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.IdType;
import org.hl7.fhir.r4.model.Invoice;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

@ExtendWith(MockitoExtension.class)
class InvoiceResourceProviderTest {

    private static final String PATIENT = "0728e496-80f1-4f69-9b09-a6f9607b31fb";

    @Mock
    private InvoiceService service;

    @Mock
    private RequestDetails requestDetails;

    private InvoiceResourceProvider provider;

    @BeforeEach
    void setUp() {
        provider = new InvoiceResourceProvider(service);
    }

    @Test
    void read_shouldAcceptOnlyTheIntegerOdooLogicalId() {
        Invoice expected = new Invoice();
        when(service.getById("17")).thenReturn(Optional.of(expected));

        assertEquals(expected, provider.read(new IdType("17")));
        assertThrows(InvalidRequestException.class, () -> provider.read(new IdType(PATIENT)));
    }

    @Test
    void search_shouldEnforceBoundedPatientSearchAndMaximumPageSize() {
        when(requestDetails.getParameters())
                .thenReturn(Map.of("patient", new String[] {PATIENT}, "_count", new String[] {"50"}));
        when(service.search(any())).thenReturn(new Bundle());

        provider.search(requestDetails);

        ArgumentCaptor<InvoiceSearchCriteria> criteria = ArgumentCaptor.forClass(InvoiceSearchCriteria.class);
        verify(service).search(criteria.capture());
        assertEquals(PATIENT, criteria.getValue().getPatientUuid());
        assertEquals(50, criteria.getValue().getCount());
    }

    @Test
    void search_shouldRejectAnUnboundedRequest() {
        when(requestDetails.getParameters()).thenReturn(Map.of("_count", new String[] {"10"}));

        assertThrows(
                InvalidRequestException.class,
                () -> provider.search(requestDetails));
    }

    @Test
    void search_shouldRejectACompatibilityIdentifierSystem() {
        when(requestDetails.getParameters())
                .thenReturn(Map.of("identifier", new String[] {"urn:legacy-bill|" + PATIENT}));

        assertThrows(
                InvalidRequestException.class,
                () -> provider.search(requestDetails));
    }

    @Test
    void search_shouldRejectAnUntypedIdentifier() {
        when(requestDetails.getParameters()).thenReturn(Map.of("identifier", new String[] {"INV/2026/0001"}));

        assertThrows(
                InvalidRequestException.class,
                () -> provider.search(requestDetails));
    }
}
