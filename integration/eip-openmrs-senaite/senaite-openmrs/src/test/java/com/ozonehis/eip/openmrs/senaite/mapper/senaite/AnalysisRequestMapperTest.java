/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.senaite.mapper.senaite;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.mockito.MockitoAnnotations.openMocks;

import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.request.AnalysisRequest;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequestTemplate.AnalysisRequestTemplateDTO;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequestTemplate.response.Analyses;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequestTemplate.response.AnalysisProfile;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequestTemplate.response.SampleType;
import com.ozonehis.eip.openmrs.senaite.model.contact.ContactDTO;
import java.util.Arrays;
import java.util.Collections;
import java.util.Date;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.CodeType;
import org.hl7.fhir.r4.model.Coding;
import org.hl7.fhir.r4.model.Extension;
import org.hl7.fhir.r4.model.Identifier;
import org.hl7.fhir.r4.model.Period;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.hl7.fhir.r4.model.StringType;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.InjectMocks;

class AnalysisRequestMapperTest {

    @InjectMocks
    private AnalysisRequestMapper analysisRequestMapper;

    private static AutoCloseable mocksCloser;

    @BeforeEach
    void setUp() {
        mocksCloser = openMocks(this);
    }

    @AfterAll
    static void close() throws Exception {
        mocksCloser.close();
    }

    @Test
    void shouldReturnAnalysisRequestGivenContactAnalysisRequestTemplateAndServiceRequest() {
        // Setup
        ContactDTO contactDTO = getContactDTO();

        AnalysisRequestTemplateDTO analysisRequestTemplateDTO = getAnalysisRequestTemplate();

        ServiceRequest serviceRequest = getServiceRequest();

        // Act
        AnalysisRequest result =
                analysisRequestMapper.toSenaite(contactDTO, analysisRequestTemplateDTO, serviceRequest);

        // Verify
        assertEquals(contactDTO.getUid(), result.getContact());
        assertEquals("2024-10-09T10:11:12Z", result.getDateSampled());
        assertEquals(serviceRequest.getIdPart(), result.getClientSampleID());
        assertEquals("sample_due", result.getReviewState());
        assertEquals(analysisRequestTemplateDTO.getUid(), result.getTemplate());
        assertEquals(analysisRequestTemplateDTO.getSampleType().getUid(), result.getSampleType());
        assertEquals(analysisRequestTemplateDTO.getAnalysisProfile().getUid(), result.getProfiles());
        assertEquals(
                Arrays.stream(analysisRequestTemplateDTO.getAnalyses())
                        .map(Analyses::getServiceUid)
                        .toArray(String[]::new)[0],
                result.getAnalyses()[0]);
    }

    @Test
    void shouldSendHighestSenaitePriorityForStatServiceRequest() {
        ServiceRequest serviceRequest = getServiceRequest();
        serviceRequest.setPriority(ServiceRequest.ServiceRequestPriority.STAT);
        ContactDTO contact = getContactDTO();
        AnalysisRequestTemplateDTO template = getAnalysisRequestTemplate();

        AnalysisRequest result = analysisRequestMapper.toSenaite(contact, template, serviceRequest);

        assertEquals("1", result.getPriority());
    }

    @Test
    void shouldSendDefaultSenaitePriorityForRoutineOrUnsetServiceRequest() {
        ServiceRequest routine = getServiceRequest();
        routine.setPriority(ServiceRequest.ServiceRequestPriority.ROUTINE);
        ServiceRequest unset = getServiceRequest();
        ContactDTO contact = getContactDTO();
        AnalysisRequestTemplateDTO template = getAnalysisRequestTemplate();

        AnalysisRequest routineResult = analysisRequestMapper.toSenaite(contact, template, routine);
        AnalysisRequest unsetResult = analysisRequestMapper.toSenaite(contact, template, unset);

        assertEquals("3", routineResult.getPriority());
        assertEquals("3", unsetResult.getPriority());
    }

    @Test
    void shouldReturnAnalysisRequestGivenContactAndServiceRequestWhenAnalysisRequestTemplateIsNull() {
        // Setup
        ContactDTO contactDTO = getContactDTO();

        AnalysisRequestTemplateDTO analysisRequestTemplateDTO = getAnalysisRequestTemplate();

        ServiceRequest serviceRequest = getServiceRequest();

        // Act
        AnalysisRequest result =
                analysisRequestMapper.toSenaite(contactDTO, analysisRequestTemplateDTO, serviceRequest);

        // Verify
        assertEquals(contactDTO.getUid(), result.getContact());
        assertEquals("2024-10-09T10:11:12Z", result.getDateSampled());
        assertEquals(serviceRequest.getIdPart(), result.getClientSampleID());
        assertEquals("sample_due", result.getReviewState());
    }

    @Test
    void shouldReturnNullWhenServiceRequestIsNull() {
        // Setup
        ContactDTO contactDTO = getContactDTO();

        AnalysisRequestTemplateDTO analysisRequestTemplateDTO = getAnalysisRequestTemplate();

        // Act
        AnalysisRequest result = analysisRequestMapper.toSenaite(contactDTO, analysisRequestTemplateDTO, null);

        // Verify
        assertNull(result);
    }

    @Test
    void shouldCopyExactExternalDestinationSnapshotsToAnalysisRequest() {
        ServiceRequest serviceRequest = getServiceRequest();
        Extension fulfillment = new Extension(
                "https://sekmet-his.org/fhir/StructureDefinition/service-fulfillment");
        fulfillment.addExtension("fulfillmentDestination", new CodeType("external"));
        fulfillment.addExtension(
                "operatingOrganization",
                new Identifier()
                        .setSystem("https://sekmet-his.org/fhir/NamingSystem/odoo-partner")
                        .setValue("42"));
        fulfillment.addExtension("serviceLocation", new StringType("External reference laboratory"));
        fulfillment.addExtension("billingResponsibility", new CodeType("hospital"));
        fulfillment.addExtension("specimenCollectionLocation", new Reference("Location/phlebotomy"));
        serviceRequest.addExtension(fulfillment);

        AnalysisRequest result = analysisRequestMapper.toSenaite(
                getContactDTO(), getAnalysisRequestTemplate(), serviceRequest);

        assertEquals("42", result.getOperatingOrganization());
        assertEquals("External reference laboratory", result.getServiceLocation());
    }

    private ServiceRequest getServiceRequest() {
        ServiceRequest serviceRequest = new ServiceRequest();
        serviceRequest.setStatus(ServiceRequest.ServiceRequestStatus.ACTIVE);
        serviceRequest.setIntent(ServiceRequest.ServiceRequestIntent.ORDER);
        serviceRequest.setSubject(new Reference("Patient/iiaea498-e046-09c6-bf9c-dbbc7d39f54c"));
        serviceRequest.setCode(
                new CodeableConcept().setCoding(Collections.singletonList(new Coding().setCode("123ABC"))));
        serviceRequest.setOccurrence(new Period().setStart(new Date(1728468672000L)));
        serviceRequest.setEncounter(new Reference("Encounter/1234"));
        return serviceRequest;
    }

    private ContactDTO getContactDTO() {
        ContactDTO contactDTO = new ContactDTO();
        contactDTO.setPortalType("Contact");
        contactDTO.setParentPath("/senaite/clients/client-1");
        contactDTO.setUid("1baac45668fc49cbbd5c4fd35d804b72");
        contactDTO.setTitle("Super User");
        contactDTO.setFirstName("Super");
        contactDTO.setSurname("User");
        return contactDTO;
    }

    private AnalysisRequestTemplateDTO getAnalysisRequestTemplate() {
        AnalysisRequestTemplateDTO analysisRequestTemplateDTO = new AnalysisRequestTemplateDTO();
        analysisRequestTemplateDTO.setUid("7a09878065314fe29f8fc994fd2c8447");
        analysisRequestTemplateDTO.setPath("/senaite/bika_setup/bika_artemplates/artemplate-8");
        analysisRequestTemplateDTO.setAnalysisProfile(null);
        analysisRequestTemplateDTO.setAnalyses(
                new com.ozonehis.eip.openmrs.senaite.model.analysisRequestTemplate.response.Analyses[] {
                    new com.ozonehis.eip.openmrs.senaite.model.analysisRequestTemplate.response.Analyses(
                            "8c057c866cf4439ca2c78e2bfc89f6a0", "part-1")
                });
        analysisRequestTemplateDTO.setSampleType(new SampleType(
                "http://senaite:8080/senaite/bika_setup/bika_sampletypes/sampletype-2",
                "db97756c89f143408a18e0d152d0d337",
                "http://senaite:8080/senaite/@@API/senaite/v1/sampletype/db97756c89f143408a18e0d152d0d337"));
        analysisRequestTemplateDTO.setAnalysisProfile(new AnalysisProfile(
                "http://senaite:8080/senaite/profile-1",
                "ac97756c89f143408a18e0d152d0d354",
                "http://senaite:8080/senaite/@@API/senaite/v1/profiles/ac97756c89f143408a18e0d152d0d354"));

        return analysisRequestTemplateDTO;
    }
}
