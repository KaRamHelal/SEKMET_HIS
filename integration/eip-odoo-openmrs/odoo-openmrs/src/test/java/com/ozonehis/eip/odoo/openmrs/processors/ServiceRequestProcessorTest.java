/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.processors;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;

import com.ozonehis.eip.odoo.openmrs.client.OdooClient;
import com.ozonehis.eip.odoo.openmrs.handlers.odoo.CompanyHandler;
import com.ozonehis.eip.odoo.openmrs.model.ServiceFulfillmentSelection;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.InjectMocks;
import org.mockito.Mock;

class ServiceRequestProcessorTest extends BaseProcessorTest {

    private static final String REQUEST_UUID = "68de0ce1-7f75-45a1-bab1-b2a1702cf233";
    private static final String PATIENT_UUID = "f6689bd7-44aa-4f26-9f59-3f70a49d91ef";
    private static final String ENCOUNTER_UUID = "2742a5cc-a250-4d1a-b624-4f4d5ac70589";
    private static final String VISIT_UUID = "6d230ac6-8f66-42ce-9188-835b05074bb4";
    private static final String ORDERABLE_UUID = "393b1fd0-b810-4349-bace-d98acbf1c184";
    private static final int COMPANY_ID = 3;

    @Mock
    private OdooClient odooClient;

    @Mock
    private CompanyHandler companyHandler;

    @InjectMocks
    private ServiceRequestProcessor processor;

    private AutoCloseable mocks;

    @BeforeEach
    void setup() {
        mocks = openMocks(this);
        when(companyHandler.getDefaultCompanyId()).thenReturn(COMPANY_ID);
    }

    @AfterEach
    void close() throws Exception {
        mocks.close();
    }

    @Test
    void shouldApplyCreateAndUpdateAsUpsertsWithoutWritingPartner() {
        Bundle bundle = bundle(ServiceRequest.ServiceRequestStatus.REVOKED);

        processor.process(createExchange(bundle, "u"));

        verify(odooClient).applyClinicalRequest(
                any(ServiceRequest.class),
                any(ServiceFulfillmentSelection.class),
                eq(PATIENT_UUID),
                any(Encounter.class),
                eq(COMPANY_ID),
                eq("upsert"),
                isNull(),
                isNull());
    }

    @Test
    void shouldCancelOnlyTheExplicitDeleteOrDiscontinueEvent() {
        Bundle bundle = bundle(ServiceRequest.ServiceRequestStatus.COMPLETED);

        processor.process(createExchange(bundle, "d"));

        verify(odooClient).applyClinicalRequest(
                any(ServiceRequest.class),
                any(ServiceFulfillmentSelection.class),
                eq(PATIENT_UUID),
                any(Encounter.class),
                eq(COMPANY_ID),
                eq("cancel"),
                isNull(),
                isNull());
    }

    @Test
    void shouldCarryTheNativeReplacementIdentityOnUpsert() {
        Bundle bundle = bundle(ServiceRequest.ServiceRequestStatus.ACTIVE);
        bundle.getEntry().stream()
                .map(Bundle.BundleEntryComponent::getResource)
                .filter(ServiceRequest.class::isInstance)
                .map(ServiceRequest.class::cast)
                .findFirst()
                .orElseThrow()
                .addReplaces(new Reference("ServiceRequest/94ea82a8-8e0d-4119-a055-b91eb5e2cc49"));

        processor.process(createExchange(bundle, "c"));

        verify(odooClient).applyClinicalRequest(
                any(ServiceRequest.class),
                any(ServiceFulfillmentSelection.class),
                eq(PATIENT_UUID),
                any(Encounter.class),
                eq(COMPANY_ID),
                eq("upsert"),
                eq("94ea82a8-8e0d-4119-a055-b91eb5e2cc49"),
                isNull());
    }

    @Test
    void shouldApplyNoOdooEffectForDirectPaidWork() {
        ServiceRequest request = request(ServiceRequest.ServiceRequestStatus.ACTIVE);
        request.getExtension().clear();
        addDirectPaidFulfillment(request);
        Bundle bundle = new Bundle();
        bundle.addEntry().setResource(encounter());
        bundle.addEntry().setResource(request);

        processor.process(createExchange(bundle, "c"));

        verifyNoInteractions(companyHandler, odooClient);
    }

    private Bundle bundle(ServiceRequest.ServiceRequestStatus status) {
        Bundle bundle = new Bundle();
        bundle.addEntry().setResource(encounter());
        bundle.addEntry().setResource(request(status));
        return bundle;
    }

    private ServiceRequest request(ServiceRequest.ServiceRequestStatus status) {
        ServiceRequest request = new ServiceRequest();
        request.setId(REQUEST_UUID);
        request.getMeta().setVersionId("4");
        request.setStatus(status);
        request.setIntent(ServiceRequest.ServiceRequestIntent.ORDER);
        request.setSubject(new Reference("Patient/" + PATIENT_UUID));
        request.setEncounter(new Reference("Encounter/" + ENCOUNTER_UUID));
        request.getCode().addCoding().setCode(ORDERABLE_UUID).setDisplay("Complete blood count");
        request.getCode().setText("Complete blood count");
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
