/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.processors;

import static java.nio.charset.StandardCharsets.UTF_8;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;

import com.ozonehis.eip.odoo.openmrs.client.OdooClient;
import com.ozonehis.eip.odoo.openmrs.client.OpenmrsRestClient;
import com.ozonehis.eip.odoo.openmrs.handlers.odoo.CompanyHandler;
import com.ozonehis.eip.odoo.openmrs.model.ServiceFulfillmentSelection;
import org.apache.camel.CamelExecutionException;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.MedicationRequest;
import org.hl7.fhir.r4.model.Reference;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.InjectMocks;
import org.mockito.Mock;

class MedicationRequestProcessorTest extends BaseProcessorTest {

    private static final String REQUEST_UUID = "18e857b3-5c93-4642-9c39-244cfdd255af";
    private static final String PATIENT_UUID = "27250929-603f-4248-b8f1-4e4c3fd299ea";
    private static final String ENCOUNTER_UUID = "e731a6b8-a2f9-49d5-8af6-bc15e7b215b1";
    private static final String VISIT_UUID = "555e7cf2-0dc6-4488-bcf3-edfb0aac1d17";
    private static final String DRUG_UUID = "7c4db809-297f-4494-8326-74dd7764d642";
    private static final String UOM_UUID = "1622AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";
    private static final int COMPANY_ID = 3;

    @Mock
    private OdooClient odooClient;

    @Mock
    private OpenmrsRestClient openmrsRestClient;

    @Mock
    private CompanyHandler companyHandler;

    @InjectMocks
    private MedicationRequestProcessor processor;

    private AutoCloseable mocks;

    @BeforeEach
    void setup() throws Exception {
        mocks = openMocks(this);
        when(companyHandler.getDefaultCompanyId()).thenReturn(COMPANY_ID);
        when(openmrsRestClient.get("order", REQUEST_UUID))
                .thenReturn(("{\"uuid\":\"" + REQUEST_UUID + "\",\"quantityUnits\":{\"uuid\":\""
                                + UOM_UUID + "\"}}")
                        .getBytes(UTF_8));
    }

    @AfterEach
    void close() throws Exception {
        mocks.close();
    }

    @Test
    void shouldUseTheNativeOrderQuantityUnitAndNeverInferCancellationFromStatus() throws Exception {
        Bundle bundle = bundle(MedicationRequest.MedicationRequestStatus.CANCELLED);

        processor.process(createExchange(bundle, "u"));

        verify(openmrsRestClient).get("order", REQUEST_UUID);
        verify(odooClient).applyClinicalRequest(
                any(MedicationRequest.class),
                any(ServiceFulfillmentSelection.class),
                eq(PATIENT_UUID),
                any(Encounter.class),
                eq(COMPANY_ID),
                eq("upsert"),
                isNull(),
                eq(UOM_UUID));
    }

    @Test
    void shouldCancelOnlyTheExplicitDeleteOrDiscontinueEvent() {
        processor.process(createExchange(bundle(MedicationRequest.MedicationRequestStatus.COMPLETED), "d"));

        verify(odooClient).applyClinicalRequest(
                any(MedicationRequest.class),
                any(ServiceFulfillmentSelection.class),
                eq(PATIENT_UUID),
                any(Encounter.class),
                eq(COMPANY_ID),
                eq("cancel"),
                isNull(),
                eq(UOM_UUID));
    }

    @Test
    void shouldRejectMissingNativeQuantityUnitBeforeOdoo() throws Exception {
        when(openmrsRestClient.get("order", REQUEST_UUID))
                .thenReturn(("{\"uuid\":\"" + REQUEST_UUID + "\"}").getBytes(UTF_8));

        assertThrows(
                CamelExecutionException.class,
                () -> processor.process(createExchange(
                        bundle(MedicationRequest.MedicationRequestStatus.ACTIVE), "c")));

        verifyNoInteractions(odooClient);
    }

    @Test
    void shouldApplyNoOdooOrHydrationEffectForDirectPaidMedication() {
        MedicationRequest request = request(MedicationRequest.MedicationRequestStatus.ACTIVE);
        request.getExtension().clear();
        addDirectPaidFulfillment(request);
        Bundle bundle = new Bundle();
        bundle.addEntry().setResource(encounter());
        bundle.addEntry().setResource(request);

        processor.process(createExchange(bundle, "c"));

        verifyNoInteractions(companyHandler, openmrsRestClient, odooClient);
    }

    private Bundle bundle(MedicationRequest.MedicationRequestStatus status) {
        Bundle bundle = new Bundle();
        bundle.addEntry().setResource(encounter());
        bundle.addEntry().setResource(request(status));
        return bundle;
    }

    private MedicationRequest request(MedicationRequest.MedicationRequestStatus status) {
        MedicationRequest request = new MedicationRequest();
        request.setId(REQUEST_UUID);
        request.getMeta().setVersionId("5");
        request.setStatus(status);
        request.setSubject(new Reference("Patient/" + PATIENT_UUID));
        request.setEncounter(new Reference("Encounter/" + ENCOUNTER_UUID));
        request.setMedication(new Reference("Medication/" + DRUG_UUID).setDisplay("Amoxicillin"));
        request.getDispenseRequest().getQuantity().setValue(20);
        return addInternalHospitalFulfillment(request);
    }

    private Encounter encounter() {
        Encounter encounter = new Encounter();
        encounter.setId(ENCOUNTER_UUID);
        encounter.setPartOf(new Reference("Visit/" + VISIT_UUID));
        encounter.addLocation().setLocation(
                new Reference("Location/8d6c993e-c2cc-11de-8d13-0010c6dffd0f"));
        return encounter;
    }
}
