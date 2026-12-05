/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.processors;

import static java.nio.charset.StandardCharsets.UTF_8;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;

import com.ozonehis.eip.odoo.openmrs.client.OdooClient;
import com.ozonehis.eip.odoo.openmrs.client.OpenmrsRestClient;
import com.ozonehis.eip.odoo.openmrs.handlers.openmrs.EncounterHandler;
import java.util.Map;
import org.apache.camel.CamelExecutionException;
import org.apache.camel.Exchange;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.Reference;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.openmrs.eip.mysql.watcher.Event;

class MedicalSupplyDispenseProcessorTest extends BaseProcessorTest {

    private static final String RESOURCE_UUID = "08f34e6a-2dd7-4eb7-a617-3416b2f6c003";

    private static final String PATIENT_UUID = "9a936e42-904d-4d9d-a92e-e910245c0435";

    private static final String ENCOUNTER_UUID = "68f6b0f0-50d6-43a8-b542-4337a61c65ea";

    private static final String VISIT_UUID = "fe773f13-aead-44f2-9801-84f20d051d5f";

    private static final String REQUEST_UUID = "1e90f3e1-c551-4d20-88fb-6b93a30f7250";

    private static final String CONCEPT_UUID = "8f7b02e5-2d39-4284-8f46-fb1643dcab7c";

    private static final String LOCATION_UUID = "7f65d926-57d6-4402-ae10-a5b3bcbf7986";

    private static final String UOM_UUID = "162399AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";

    @Mock
    private OpenmrsRestClient openmrsRestClient;

    @Mock
    private EncounterHandler encounterHandler;

    @Mock
    private OdooClient odooClient;

    @InjectMocks
    private MedicalSupplyDispenseProcessor processor;

    private static AutoCloseable mocksCloser;

    @BeforeEach
    void setup() {
        mocksCloser = openMocks(this);
        Encounter encounter = new Encounter();
        encounter.setPartOf(new Reference("Encounter/" + VISIT_UUID));
        when(encounterHandler.getEncounterByEncounterID(ENCOUNTER_UUID)).thenReturn(encounter);
    }

    @AfterAll
    static void close() throws Exception {
        mocksCloser.close();
    }

    @Test
    void shouldRehydrateAndApplyTheNewestCommittedRevisionWithoutTransientRowState() throws Exception {
        when(openmrsRestClient.get("medicalsupplydispense", RESOURCE_UUID))
                .thenReturn(restResource(7, "COMPLETED").getBytes(UTF_8));

        processor.process(exchange(event("u")));

        @SuppressWarnings("unchecked")
        ArgumentCaptor<Map<String, Object>> payload = ArgumentCaptor.forClass(Map.class);
        verify(odooClient).applyClinicalFulfillment(payload.capture());
        assertEquals("MedicalSupplyDispense", payload.getValue().get("resource_type"));
        assertEquals(7L, payload.getValue().get("source_version"));
        assertEquals("SupplyRequest", payload.getValue().get("request_resource_type"));
        assertEquals(3.0, payload.getValue().get("quantity"));
        assertEquals("init." + UOM_UUID, payload.getValue().get("uom_external_id"));
        assertEquals(CONCEPT_UUID, payload.getValue().get("orderable_uuid"));
    }

    @Test
    void shouldRejectHydrationWithoutItsMonotonicRevision() throws Exception {
        when(openmrsRestClient.get("medicalsupplydispense", RESOURCE_UUID))
                .thenReturn(restResource(5, "COMPLETED")
                        .replace("\"revision\": 5", "\"revision\": null")
                        .getBytes(UTF_8));

        assertThrows(CamelExecutionException.class, () -> processor.process(exchange(event("u"))));
        verifyNoInteractions(odooClient);
    }

    @Test
    void shouldRejectPhysicalDeletionWithoutInventingAReversal() {
        assertThrows(CamelExecutionException.class, () -> processor.process(exchange(event("d"))));
        verifyNoInteractions(openmrsRestClient, odooClient);
    }

    private Exchange exchange(Event event) {
        Exchange exchange = createExchange(null, "u");
        exchange.getMessage().setBody(event);
        return exchange;
    }

    private Event event(String operation) {
        Event event = new Event();
        event.setIdentifier(RESOURCE_UUID);
        event.setTableName("medical_supply_dispense");
        event.setOperation(operation);
        return event;
    }

    private String restResource(long revision, String status) {
        return """
                {
                  "uuid": "%s",
                  "revision": %d,
                  "patient": {"uuid": "%s"},
                  "encounter": {"uuid": "%s"},
                  "medicalSupplyOrder": {"uuid": "%s"},
                  "concept": {"uuid": "%s"},
                  "quantity": 3,
                  "quantityUnits": {"uuid": "%s"},
                  "status": "%s",
                  "location": {"uuid": "%s"}
                }
                """
                .formatted(
                        RESOURCE_UUID,
                        revision,
                        PATIENT_UUID,
                        ENCOUNTER_UUID,
                        REQUEST_UUID,
                        CONCEPT_UUID,
                        UOM_UUID,
                        status,
                        LOCATION_UUID);
    }
}
