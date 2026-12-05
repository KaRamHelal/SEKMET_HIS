/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.processors;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;

import ca.uhn.fhir.rest.client.api.IGenericClient;
import com.ozonehis.eip.odoo.openmrs.client.OdooClient;
import com.ozonehis.eip.odoo.openmrs.client.OpenmrsRestClient;
import java.nio.charset.StandardCharsets;
import com.ozonehis.eip.odoo.openmrs.handlers.openmrs.EncounterHandler;
import java.util.Map;
import org.apache.camel.CamelExecutionException;
import org.apache.camel.Exchange;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.MedicationDispense;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.SimpleQuantity;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.Answers;
import org.mockito.ArgumentCaptor;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.openmrs.eip.mysql.watcher.Event;

class MedicationDispenseProcessorTest extends BaseProcessorTest {

    private static final String RESOURCE_UUID = "08f34e6a-2dd7-4eb7-a617-3416b2f6c003";

    private static final String PATIENT_UUID = "9a936e42-904d-4d9d-a92e-e910245c0435";

    private static final String ENCOUNTER_UUID = "68f6b0f0-50d6-43a8-b542-4337a61c65ea";

    private static final String VISIT_UUID = "fe773f13-aead-44f2-9801-84f20d051d5f";

    private static final String REQUEST_UUID = "1e90f3e1-c551-4d20-88fb-6b93a30f7250";

    private static final String LOCATION_UUID = "7f65d926-57d6-4402-ae10-a5b3bcbf7986";

    private static final String UOM_UUID = "1513AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";

    private static final String DRUG_UUID = "d8d79a46-b69d-542a-a198-c310941d94ba";

    private static final long SOURCE_VERSION = 1735689600123L;

    @Mock(answer = Answers.RETURNS_DEEP_STUBS)
    private IGenericClient openmrsFhirClient;

    @Mock
    private OpenmrsRestClient openmrsRestClient;

    @Mock
    private OdooClient odooClient;

    @Mock
    private EncounterHandler encounterHandler;

    @InjectMocks
    private MedicationDispenseProcessor processor;

    private static AutoCloseable mocksCloser;

    @BeforeEach
    void setup() throws Exception {
        mocksCloser = openMocks(this);
        // FHIR2 codes the mapped unit as SNOMED; the native dispense carries its concept UUID.
        when(openmrsRestClient.get("medicationdispense", RESOURCE_UUID))
                .thenReturn(("{\"uuid\":\"" + RESOURCE_UUID + "\",\"quantityUnits\":{\"uuid\":\"" + UOM_UUID
                                + "\"}}")
                        .getBytes(StandardCharsets.UTF_8));
        Encounter encounter = new Encounter();
        encounter.setPartOf(new Reference("Encounter/" + VISIT_UUID));
        when(encounterHandler.getEncounterByEncounterID(ENCOUNTER_UUID)).thenReturn(encounter);
        when(openmrsFhirClient
                        .read()
                        .resource(MedicationDispense.class)
                        .withId(RESOURCE_UUID)
                        .execute())
                .thenReturn(dispense(MedicationDispense.MedicationDispenseStatus.COMPLETED, SOURCE_VERSION));
    }

    @AfterAll
    static void close() throws Exception {
        mocksCloser.close();
    }

    @Test
    void shouldRehydrateAndApplyTheNewestCommittedFhirVersionWithoutTransientRowState() {
        processor.process(exchange(event("u")));

        @SuppressWarnings("unchecked")
        ArgumentCaptor<Map<String, Object>> payload = ArgumentCaptor.forClass(Map.class);
        verify(odooClient).applyClinicalFulfillment(payload.capture());
        assertEquals("MedicationDispense", payload.getValue().get("resource_type"));
        assertEquals(SOURCE_VERSION, payload.getValue().get("source_version"));
        assertEquals(2.0, payload.getValue().get("quantity"));
        assertEquals("init." + UOM_UUID, payload.getValue().get("uom_external_id"));
        assertEquals(DRUG_UUID, payload.getValue().get("orderable_uuid"));
    }

    @Test
    void shouldMapEnteredInErrorToTheDesiredZeroState() {
        when(openmrsFhirClient
                        .read()
                        .resource(MedicationDispense.class)
                        .withId(RESOURCE_UUID)
                        .execute())
                .thenReturn(dispense(MedicationDispense.MedicationDispenseStatus.ENTEREDINERROR, SOURCE_VERSION));

        processor.process(exchange(event("u")));

        @SuppressWarnings("unchecked")
        ArgumentCaptor<Map<String, Object>> payload = ArgumentCaptor.forClass(Map.class);
        verify(odooClient).applyClinicalFulfillment(payload.capture());
        assertEquals(0.0, payload.getValue().get("quantity"));
    }

    @Test
    void shouldRejectPhysicalDeletionWithoutInventingAReversal() {
        assertThrows(CamelExecutionException.class, () -> processor.process(exchange(event("d"))));
        verifyNoInteractions(odooClient);
    }

    @Test
    void shouldRejectAResourceWithoutItsMonotonicVersion() {
        MedicationDispense dispense = dispense(MedicationDispense.MedicationDispenseStatus.COMPLETED, SOURCE_VERSION);
        dispense.getMeta().setVersionId(null);
        when(openmrsFhirClient
                        .read()
                        .resource(MedicationDispense.class)
                        .withId(RESOURCE_UUID)
                        .execute())
                .thenReturn(dispense);

        assertThrows(
                CamelExecutionException.class,
                () -> processor.process(exchange(event("u"))));
    }

    private Exchange exchange(Event event) {
        Exchange exchange = createExchange(null, "u");
        exchange.getMessage().setBody(event);
        return exchange;
    }

    private Event event(String operation) {
        Event event = new Event();
        event.setIdentifier(RESOURCE_UUID);
        event.setTableName("medication_dispense");
        event.setOperation(operation);
        return event;
    }

    private MedicationDispense dispense(MedicationDispense.MedicationDispenseStatus status, long version) {
        MedicationDispense dispense = new MedicationDispense();
        dispense.setId(RESOURCE_UUID);
        dispense.getMeta().setVersionId(Long.toString(version));
        dispense.setStatus(status);
        dispense.setSubject(new Reference("Patient/" + PATIENT_UUID));
        dispense.setContext(new Reference("Encounter/" + ENCOUNTER_UUID));
        dispense.addAuthorizingPrescription(new Reference("MedicationRequest/" + REQUEST_UUID));
        dispense.setLocation(new Reference("Location/" + LOCATION_UUID));
        dispense.setMedication(new Reference("Medication/" + DRUG_UUID));
        SimpleQuantity quantity = new SimpleQuantity();
        quantity.setValue(2);
        quantity.setSystem("http://snomed.info/sct");
        quantity.setCode("428673006");
        dispense.setQuantity(quantity);
        return dispense;
    }
}
