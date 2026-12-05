/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.orthanc.processors;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;
import static org.openmrs.eip.fhir.Constants.HEADER_FHIR_EVENT_TYPE;
import static org.openmrs.eip.fhir.Constants.HEADER_ORDER_TYPE_UUID;
import static org.openmrs.eip.fhir.Constants.IMAGING_ORDER_TYPE_UUID;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.ozonehis.eip.openmrs.orthanc.handlers.openmrs.OpenmrsAttachmentHandler;
import com.ozonehis.eip.openmrs.orthanc.handlers.openmrs.OpenmrsObsHandler;
import com.ozonehis.eip.openmrs.orthanc.handlers.openmrs.OpenmrsOrderHandler;
import com.ozonehis.eip.openmrs.orthanc.handlers.openmrs.OpenmrsPatientHandler;
import com.ozonehis.eip.openmrs.orthanc.handlers.orthanc.OrthancImagingStudyHandler;
import com.ozonehis.eip.openmrs.orthanc.models.imagingStudy.ImagingStudyMainDicomTags;
import com.ozonehis.eip.openmrs.orthanc.models.imagingStudy.Study;
import com.ozonehis.eip.openmrs.orthanc.models.obs.Attachment;
import com.ozonehis.eip.openmrs.orthanc.models.patient.PatientMainDicomTags;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.Date;
import java.util.List;
import org.apache.camel.Exchange;
import org.apache.camel.ProducerTemplate;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.CodeType;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.Coding;
import org.hl7.fhir.r4.model.Extension;
import org.hl7.fhir.r4.model.HumanName;
import org.hl7.fhir.r4.model.Identifier;
import org.hl7.fhir.r4.model.Patient;
import org.hl7.fhir.r4.model.Period;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.mockito.ArgumentCaptor;
import org.mockito.InOrder;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.openmrs.eip.EIPException;
import org.springframework.test.util.ReflectionTestUtils;

class ImagingStudyProcessorTest extends BaseProcessorTest {

    private static final String ORDER_UUID = "866f25bf-d930-4886-9332-75443047e38e";
    private static final String SUPERSEDED_ORDER_UUID = "766f25bf-d930-4886-9332-75443047e38e";
    private static final String PATIENT_UUID = "966f25bf-d930-4886-9332-75443047e38e";
    private static final String PATIENT_IDENTIFIER = "10000Y";
    private static final String ACCESSION = "ORD-123";
    private static final String STUDY_UID = "1.2.840.113619.2.55.3.604688433.123";
    private static final String STUDY_ID = "orthanc-study-id";
    private static final String FULFILLMENT_EXTENSION =
            "https://sekmet-his.org/fhir/StructureDefinition/service-fulfillment";

    @TempDir
    private Path temporaryDirectory;

    @Mock
    private ProducerTemplate producerTemplate;

    @Mock
    private OpenmrsPatientHandler openmrsPatientHandler;

    @Mock
    private OpenmrsAttachmentHandler openmrsAttachmentHandler;

    @Mock
    private OrthancImagingStudyHandler orthancImagingStudyHandler;

    @Mock
    private OpenmrsObsHandler openmrsObsHandler;

    @Mock
    private OpenmrsOrderHandler openmrsOrderHandler;

    @InjectMocks
    private ServiceRequestProcessor serviceRequestProcessor;

    @InjectMocks
    private ImagingStudyProcessor imagingStudyProcessor;

    private static AutoCloseable mocksCloser;

    @BeforeEach
    void setup() {
        mocksCloser = openMocks(this);
        ReflectionTestUtils.setField(serviceRequestProcessor, "modality", "CT");
        ReflectionTestUtils.setField(serviceRequestProcessor, "stationAet", "SEKMET_CT");
        ReflectionTestUtils.setField(imagingStudyProcessor, "orthancBaseUrl", "http://orthanc:8042");
        when(openmrsAttachmentHandler.viewerCaption(STUDY_UID)).thenReturn(viewerCaption());
    }

    @AfterAll
    static void close() throws Exception {
        mocksCloser.close();
    }

    @Test
    void shouldConvergeOneNativeWorklistForExactInternalImagingOrder() {
        Exchange exchange = serviceRequestExchange(internalRequest(ServiceRequest.ServiceRequestStatus.ACTIVE), "c");
        ObjectNode readback = new ObjectMapper().createObjectNode();
        readback.put("StudyInstanceUID", STUDY_UID);
        when(orthancImagingStudyHandler.createOrUpdateWorklist(eq(ORDER_UUID), any(ObjectNode.class)))
                .thenReturn(readback);

        serviceRequestProcessor.process(exchange);

        ArgumentCaptor<ObjectNode> tags = ArgumentCaptor.forClass(ObjectNode.class);
        verify(orthancImagingStudyHandler).createOrUpdateWorklist(eq(ORDER_UUID), tags.capture());
        assertEquals(ACCESSION, tags.getValue().path("AccessionNumber").asText());
        assertEquals(PATIENT_IDENTIFIER, tags.getValue().path("PatientID").asText());
        assertEquals("Chest CT", tags.getValue().path("RequestedProcedureDescription").asText());
        assertEquals("ROUTINE", tags.getValue().path("RequestedProcedurePriority").asText());
        JsonNode scheduledStep = tags.getValue().path("ScheduledProcedureStepSequence").path(0);
        assertEquals("CT", scheduledStep.path("Modality").asText());
        assertEquals("SEKMET_CT", scheduledStep.path("ScheduledStationAETitle").asText());
        assertFalse(scheduledStep.path("ScheduledProcedureStepStartDate").asText().isBlank());
        assertFalse(scheduledStep.path("ScheduledProcedureStepStartTime").asText().isBlank());
    }

    @Test
    void shouldCarryStatOrderPriorityToTheNativeWorklist() {
        ServiceRequest request = internalRequest(ServiceRequest.ServiceRequestStatus.ACTIVE);
        request.setPriority(ServiceRequest.ServiceRequestPriority.STAT);
        when(orthancImagingStudyHandler.createOrUpdateWorklist(eq(ORDER_UUID), any(ObjectNode.class)))
                .thenReturn(new ObjectMapper().createObjectNode());

        serviceRequestProcessor.process(serviceRequestExchange(request, "c"));

        ArgumentCaptor<ObjectNode> tags = ArgumentCaptor.forClass(ObjectNode.class);
        verify(orthancImagingStudyHandler).createOrUpdateWorklist(eq(ORDER_UUID), tags.capture());
        assertEquals("STAT", tags.getValue().path("RequestedProcedurePriority").asText());
    }

    @Test
    void shouldConvergeAReplacementBeforeRetiringItsSupersededWorklist() {
        ServiceRequest request = internalRequest(ServiceRequest.ServiceRequestStatus.ACTIVE);
        request.addReplaces(new Reference("ServiceRequest/" + SUPERSEDED_ORDER_UUID));
        ObjectNode readback = new ObjectMapper().createObjectNode();
        readback.put("StudyInstanceUID", STUDY_UID);
        when(orthancImagingStudyHandler.createOrUpdateWorklist(eq(ORDER_UUID), any(ObjectNode.class)))
                .thenReturn(readback);

        serviceRequestProcessor.process(serviceRequestExchange(request, "c"));

        InOrder replacement = inOrder(orthancImagingStudyHandler);
        replacement
                .verify(orthancImagingStudyHandler)
                .createOrUpdateWorklist(eq(ORDER_UUID), any(ObjectNode.class));
        replacement.verify(orthancImagingStudyHandler).deleteWorklistIfPresent(SUPERSEDED_ORDER_UUID);
    }

    @Test
    void shouldConvergeWorklistAbsenceForExternalOrCancelledRequest() {
        serviceRequestProcessor.process(serviceRequestExchange(externalRequest(), "u"));
        serviceRequestProcessor.process(
                serviceRequestExchange(internalRequest(ServiceRequest.ServiceRequestStatus.REVOKED), "u"));

        verify(orthancImagingStudyHandler, times(2)).deleteWorklistIfPresent(ORDER_UUID);
        verify(orthancImagingStudyHandler, never()).createOrUpdateWorklist(any(), any());
    }

    @Test
    void shouldIgnoreOtherServiceRequestClassesBeforeAnyOrthancEffect() {
        Exchange exchange = serviceRequestExchange(internalRequest(ServiceRequest.ServiceRequestStatus.ACTIVE), "c");
        exchange.getMessage().setHeader(HEADER_ORDER_TYPE_UUID, "52a447d3-a64a-11e3-9aeb-50e549534c5e");

        serviceRequestProcessor.process(exchange);

        verifyNoInteractions(orthancImagingStudyHandler);
    }

    @Test
    void shouldRejectIdentityOnlyDeleteBeforeAnyOrthancEffect() {
        Exchange exchange = createExchange(ORDER_UUID, "d");
        exchange.getMessage().setHeader(HEADER_ORDER_TYPE_UUID, IMAGING_ORDER_TYPE_UUID);

        assertThrows(EIPException.class, () -> serviceRequestProcessor.process(exchange));

        verifyNoInteractions(orthancImagingStudyHandler);
    }

    @Test
    void shouldAttachOnlyAfterExactOrderPatientAndStudyCorrelation() throws IOException {
        Study study = stableStudy();
        ServiceRequest order = internalRequest(ServiceRequest.ServiceRequestStatus.ACTIVE);
        Patient patient = patient(PATIENT_UUID);
        Attachment linked = linkedAttachment(ORDER_UUID, STUDY_UID);
        when(orthancImagingStudyHandler.getStudy(STUDY_ID)).thenReturn(study);
        when(openmrsOrderHandler.getActiveImagingOrderByOrderNumber(ACCESSION))
                .thenReturn(order);
        when(openmrsPatientHandler.getPatientByOfficialIdentifier(PATIENT_IDENTIFIER)).thenReturn(patient);
        when(orthancImagingStudyHandler.getWorklistTags(ORDER_UUID)).thenReturn(worklistTags());
        when(openmrsObsHandler.getAttachments(PATIENT_UUID)).thenReturn(List.of(), List.of(linked));
        when(orthancImagingStudyHandler.getPreviewInstanceId(study)).thenReturn("instance-id");
        when(orthancImagingStudyHandler.fetchStudyBinaryData("http://orthanc:8042/instances/instance-id/rendered"))
                .thenReturn(new byte[] {1, 2, 3});

        imagingStudyProcessor.processStudy(producerTemplate, STUDY_ID, 42L);

        verify(openmrsAttachmentHandler)
                .saveAttachment(any(byte[].class), eq(PATIENT_UUID), eq(ORDER_UUID), eq(STUDY_UID));
        verify(orthancImagingStudyHandler).deleteWorklistAndVerifyAbsent(ORDER_UUID);
    }

    @Test
    void shouldMakeNoClinicalMutationWhenStudyPatientConflictsWithOrderSubject() throws IOException {
        when(orthancImagingStudyHandler.getStudy(STUDY_ID)).thenReturn(stableStudy());
        when(openmrsOrderHandler.getActiveImagingOrderByOrderNumber(ACCESSION))
                .thenReturn(internalRequest(ServiceRequest.ServiceRequestStatus.ACTIVE));
        when(openmrsPatientHandler.getPatientByOfficialIdentifier(PATIENT_IDENTIFIER))
                .thenReturn(patient("different-patient"));

        imagingStudyProcessor.processStudy(producerTemplate, STUDY_ID, 43L);

        verifyNoInteractions(openmrsAttachmentHandler);
        verify(orthancImagingStudyHandler, never()).deleteWorklistAndVerifyAbsent(any(String.class));
    }

    @Test
    void shouldHoldAnUnstableStudyForAReplayableChangeRetry() {
        Study study = stableStudy();
        study.setStable(false);
        when(orthancImagingStudyHandler.getStudy(STUDY_ID)).thenReturn(study);

        assertThrows(
                EIPException.class,
                () -> imagingStudyProcessor.processStudy(producerTemplate, STUDY_ID, 44L));

        verifyNoInteractions(openmrsAttachmentHandler);
        verify(orthancImagingStudyHandler, never()).deleteWorklistAndVerifyAbsent(any(String.class));
    }

    @Test
    void shouldTreatOneExactOrderLinkedAttachmentAsConvergedReplay() throws IOException {
        Attachment linked = linkedAttachment(ORDER_UUID, STUDY_UID);
        when(orthancImagingStudyHandler.getStudy(STUDY_ID)).thenReturn(stableStudy());
        when(openmrsOrderHandler.getActiveImagingOrderByOrderNumber(ACCESSION))
                .thenReturn(internalRequest(ServiceRequest.ServiceRequestStatus.ACTIVE));
        when(openmrsPatientHandler.getPatientByOfficialIdentifier(PATIENT_IDENTIFIER))
                .thenReturn(patient(PATIENT_UUID));
        when(openmrsObsHandler.getAttachments(PATIENT_UUID)).thenReturn(List.of(linked));

        imagingStudyProcessor.processStudy(producerTemplate, STUDY_ID, 45L);

        verify(openmrsAttachmentHandler, never()).saveAttachment(any(), any(), any(), any());
        verify(orthancImagingStudyHandler).deleteWorklistIfPresent(ORDER_UUID);
        verify(orthancImagingStudyHandler, never()).getPreviewInstanceId(any());
    }

    @Test
    void shouldNotDuplicateOrBackfillOneLegacyExactStudyAttachment() throws IOException {
        Attachment legacy = linkedAttachment(null, STUDY_UID);
        when(orthancImagingStudyHandler.getStudy(STUDY_ID)).thenReturn(stableStudy());
        when(openmrsOrderHandler.getActiveImagingOrderByOrderNumber(ACCESSION))
                .thenReturn(internalRequest(ServiceRequest.ServiceRequestStatus.ACTIVE));
        when(openmrsPatientHandler.getPatientByOfficialIdentifier(PATIENT_IDENTIFIER))
                .thenReturn(patient(PATIENT_UUID));
        when(openmrsObsHandler.getAttachments(PATIENT_UUID)).thenReturn(List.of(legacy));

        imagingStudyProcessor.processStudy(producerTemplate, STUDY_ID, 46L);

        verify(openmrsAttachmentHandler, never()).saveAttachment(any(), any(), any(), any());
        verify(orthancImagingStudyHandler, never()).deleteWorklistAndVerifyAbsent(any(String.class));
    }

    @Test
    void shouldReconcileMissingCorruptMismatchedOrAheadCursor() {
        assertTrue(imagingStudyProcessor.requiresReconciliation(null, "server-a", 20L));
        assertTrue(imagingStudyProcessor.requiresReconciliation("not-json", "server-a", 20L));
        assertTrue(imagingStudyProcessor.requiresReconciliation(
                "{\"version\":1,\"serverId\":\"server-b\",\"sequence\":10}", "server-a", 20L));
        assertTrue(imagingStudyProcessor.requiresReconciliation(
                "{\"version\":1,\"serverId\":\"server-a\",\"sequence\":21}", "server-a", 20L));
        assertFalse(imagingStudyProcessor.requiresReconciliation(
                "{\"version\":1,\"serverId\":\"server-a\",\"sequence\":20}", "server-a", 20L));
    }

    @Test
    void shouldReconcileCurrentStateAndSeedTheCapturedTailBeforeFirstPoll() throws IOException {
        ReflectionTestUtils.setField(
                imagingStudyProcessor,
                "debeziumOffsetFilename",
                temporaryDirectory.resolve(".offsets.txt").toString());
        when(orthancImagingStudyHandler.getDatabaseServerIdentifier()).thenReturn("server-a", "server-a");
        when(orthancImagingStudyHandler.getLastChangeSequence()).thenReturn(20L, 20L);
        when(openmrsOrderHandler.getActiveImagingOrders(any(ProducerTemplate.class))).thenReturn(List.of());
        when(orthancImagingStudyHandler.getWorklistIds()).thenReturn(List.of());
        when(orthancImagingStudyHandler.getStudyIds()).thenReturn(List.of(STUDY_ID));
        when(orthancImagingStudyHandler.getStudy(STUDY_ID)).thenReturn(stableStudy());
        when(openmrsOrderHandler.getActiveImagingOrderByOrderNumber(ACCESSION))
                .thenReturn(internalRequest(ServiceRequest.ServiceRequestStatus.ACTIVE));
        when(openmrsPatientHandler.getPatientByOfficialIdentifier(PATIENT_IDENTIFIER))
                .thenReturn(patient(PATIENT_UUID));
        when(openmrsObsHandler.getAttachments(PATIENT_UUID))
                .thenReturn(List.of(linkedAttachment(ORDER_UUID, STUDY_UID)));
        Exchange exchange = createExchange(null, "");

        imagingStudyProcessor.preparePoll(exchange);

        assertEquals(20L, exchange.getMessage().getHeader("orthanc.changes.since", Long.class));
        assertEquals(
                20L,
                new ObjectMapper()
                        .readTree(Files.readString(temporaryDirectory.resolve(".orthanc-changes-cursor")))
                        .path("sequence")
                        .asLong());
        verify(openmrsOrderHandler).getActiveImagingOrders(any(ProducerTemplate.class));
        verify(orthancImagingStudyHandler).getStudy(STUDY_ID);
    }

    @Test
    void shouldNotSeedWhenOrthancIdentityChangesDuringCurrentReconciliation() {
        Path cursor = temporaryDirectory.resolve(".orthanc-changes-cursor");
        ReflectionTestUtils.setField(
                imagingStudyProcessor,
                "debeziumOffsetFilename",
                temporaryDirectory.resolve(".offsets.txt").toString());
        when(orthancImagingStudyHandler.getDatabaseServerIdentifier()).thenReturn("server-a", "server-b");
        when(orthancImagingStudyHandler.getLastChangeSequence()).thenReturn(20L, 20L);
        when(openmrsOrderHandler.getActiveImagingOrders(any(ProducerTemplate.class))).thenReturn(List.of());
        when(orthancImagingStudyHandler.getWorklistIds()).thenReturn(List.of());
        when(orthancImagingStudyHandler.getStudyIds()).thenReturn(List.of());

        assertThrows(EIPException.class, () -> imagingStudyProcessor.preparePoll(createExchange(null, "")));

        assertFalse(Files.exists(cursor));
    }

    @Test
    void shouldAdvanceOneNewInstanceOnlyAfterItsExactConvergedEffect() throws IOException {
        prepareInitializedCursor(41L);
        when(orthancImagingStudyHandler.getParentStudyId("orthanc-instance-id")).thenReturn(STUDY_ID);
        when(orthancImagingStudyHandler.getStudy(STUDY_ID)).thenReturn(stableStudy());
        when(openmrsOrderHandler.getActiveImagingOrderByOrderNumber(ACCESSION))
                .thenReturn(internalRequest(ServiceRequest.ServiceRequestStatus.ACTIVE));
        when(openmrsPatientHandler.getPatientByOfficialIdentifier(PATIENT_IDENTIFIER))
                .thenReturn(patient(PATIENT_UUID));
        when(openmrsObsHandler.getAttachments(PATIENT_UUID))
                .thenReturn(List.of(linkedAttachment(ORDER_UUID, STUDY_UID)));
        Exchange exchange = createExchange(
                "{\"Changes\":[{\"Seq\":42,\"ChangeType\":\"NewInstance\","
                        + "\"ResourceType\":\"Instance\",\"ID\":\"orthanc-instance-id\"}],\"Last\":42}",
                "");

        imagingStudyProcessor.process(exchange);

        assertEquals(42L, imagingStudyProcessor.getCommittedSequence());
        assertEquals(
                42L,
                new ObjectMapper()
                        .readTree(Files.readString(temporaryDirectory.resolve(".orthanc-changes-cursor")))
                        .path("sequence")
                        .asLong());
        verify(orthancImagingStudyHandler).deleteWorklistIfPresent(ORDER_UUID);
    }

    @Test
    void shouldReconcileAndSeedCurrentTailInsteadOfSkippingAnOrthancHistoryGap() {
        prepareInitializedCursor(41L);
        when(orthancImagingStudyHandler.getDatabaseServerIdentifier()).thenReturn("server-a", "server-a");
        when(orthancImagingStudyHandler.getLastChangeSequence()).thenReturn(50L, 50L);
        when(openmrsOrderHandler.getActiveImagingOrders(any(ProducerTemplate.class))).thenReturn(List.of());
        when(orthancImagingStudyHandler.getWorklistIds()).thenReturn(List.of());
        when(orthancImagingStudyHandler.getStudyIds()).thenReturn(List.of("skipped-study"));
        when(orthancImagingStudyHandler.getStudy("skipped-study")).thenReturn(stableStudy());
        when(openmrsOrderHandler.getActiveImagingOrderByOrderNumber(ACCESSION))
                .thenReturn(internalRequest(ServiceRequest.ServiceRequestStatus.ACTIVE));
        when(openmrsPatientHandler.getPatientByOfficialIdentifier(PATIENT_IDENTIFIER))
                .thenReturn(patient(PATIENT_UUID));
        when(openmrsObsHandler.getAttachments(PATIENT_UUID))
                .thenReturn(List.of(linkedAttachment(ORDER_UUID, STUDY_UID)));
        Exchange exchange = createExchange(
                "{\"Changes\":[{\"Seq\":45,\"ChangeType\":\"NewStudy\","
                        + "\"ResourceType\":\"Study\",\"ID\":\"skipped-study\"}],\"Last\":45}",
                "");

        imagingStudyProcessor.process(exchange);

        assertEquals(50L, imagingStudyProcessor.getCommittedSequence());
        verify(openmrsOrderHandler).getActiveImagingOrders(any(ProducerTemplate.class));
        verify(orthancImagingStudyHandler).getStudy("skipped-study");
    }

    private void prepareInitializedCursor(long sequence) {
        ReflectionTestUtils.setField(imagingStudyProcessor, "initialized", true);
        ReflectionTestUtils.setField(imagingStudyProcessor, "serverId", "server-a");
        ReflectionTestUtils.setField(imagingStudyProcessor, "committedSequence", sequence);
        ReflectionTestUtils.setField(
                imagingStudyProcessor,
                "debeziumOffsetFilename",
                temporaryDirectory.resolve(".offsets.txt").toString());
    }

    private Exchange serviceRequestExchange(ServiceRequest request, String eventType) {
        Bundle bundle = new Bundle();
        bundle.addEntry().setResource(patient(PATIENT_UUID));
        bundle.addEntry().setResource(request);
        Exchange exchange = createExchange(bundle, eventType);
        exchange.getMessage().setHeader(HEADER_ORDER_TYPE_UUID, IMAGING_ORDER_TYPE_UUID);
        exchange.getMessage().setHeader(HEADER_FHIR_EVENT_TYPE, eventType);
        return exchange;
    }

    private ServiceRequest internalRequest(ServiceRequest.ServiceRequestStatus status) {
        ServiceRequest request = baseRequest(status);
        Extension fulfillment = new Extension(FULFILLMENT_EXTENSION);
        fulfillment.addExtension("fulfillmentDestination", new CodeType("internal"));
        fulfillment.addExtension("serviceLocation", new Reference("Location/imaging-location"));
        fulfillment.addExtension("billingResponsibility", new CodeType("hospital"));
        request.addExtension(fulfillment);
        return request;
    }

    private ServiceRequest externalRequest() {
        ServiceRequest request = baseRequest(ServiceRequest.ServiceRequestStatus.ACTIVE);
        Extension fulfillment = new Extension(FULFILLMENT_EXTENSION);
        fulfillment.addExtension("fulfillmentDestination", new CodeType("external"));
        fulfillment.addExtension("serviceLocation", new org.hl7.fhir.r4.model.StringType("Outside imaging"));
        fulfillment.addExtension("billingResponsibility", new CodeType("patient-pays-provider"));
        request.addExtension(fulfillment);
        return request;
    }

    private ServiceRequest baseRequest(ServiceRequest.ServiceRequestStatus status) {
        CodeableConcept plac = new CodeableConcept();
        plac.addCoding(new Coding().setSystem("http://terminology.hl7.org/CodeSystem/v2-0203").setCode("PLAC"));
        ServiceRequest request = new ServiceRequest();
        request.setId(ORDER_UUID);
        request.setStatus(status);
        request.setIntent(ServiceRequest.ServiceRequestIntent.ORDER);
        request.setSubject(new Reference("Patient/" + PATIENT_UUID));
        request.setCode(new CodeableConcept().setText("Chest CT"));
        request.setOccurrence(new Period().setStart(Date.from(Instant.parse("2026-09-13T09:30:00Z"))));
        request.setIdentifier(List.of(new Identifier().setType(plac).setValue(ACCESSION)));
        return request;
    }

    private Patient patient(String uuid) {
        Patient patient = new Patient();
        patient.setId(uuid);
        patient.setActive(true);
        patient.setName(List.of(new HumanName().setFamily("Doe").addGiven("Jane")));
        patient.setIdentifier(List.of(new Identifier()
                .setUse(Identifier.IdentifierUse.OFFICIAL)
                .setValue(PATIENT_IDENTIFIER)));
        return patient;
    }

    private Study stableStudy() {
        ImagingStudyMainDicomTags studyTags = new ImagingStudyMainDicomTags();
        studyTags.setAccessionNumber(ACCESSION);
        studyTags.setStudyInstanceUID(STUDY_UID);
        PatientMainDicomTags patientTags = new PatientMainDicomTags();
        patientTags.setPatientID(PATIENT_IDENTIFIER);
        Study study = new Study();
        study.setId(STUDY_ID);
        study.setStable(true);
        study.setImagingStudyMainDicomTags(studyTags);
        study.setPatientMainDicomTags(patientTags);
        study.setSeries(List.of("series-id"));
        return study;
    }

    private Attachment linkedAttachment(String orderUuid, String studyUid) {
        Attachment attachment = new Attachment();
        attachment.setComment("https://pacs.example/stone-webviewer/index.html?study=" + studyUid);
        if (orderUuid != null) {
            ObjectNode order = new ObjectMapper().createObjectNode();
            order.put("uuid", orderUuid);
            attachment.setOrder(order);
        }
        return attachment;
    }

    private ObjectNode worklistTags() {
        ObjectNode tags = new ObjectMapper().createObjectNode();
        tags.put("AccessionNumber", ACCESSION);
        tags.put("PatientID", PATIENT_IDENTIFIER);
        tags.put("StudyInstanceUID", STUDY_UID);
        return tags;
    }

    private String viewerCaption() {
        return "https://pacs.example/stone-webviewer/index.html?study=" + STUDY_UID;
    }
}
