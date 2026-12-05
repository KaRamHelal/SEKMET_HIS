/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.senaite.processors;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.ozonehis.eip.openmrs.senaite.handlers.openmrs.DiagnosticReportHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.openmrs.EncounterHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.openmrs.ObservationHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.openmrs.ServiceRequestHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.openmrs.TaskHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.senaite.AnalysesHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.senaite.AnalysisRequestHandler;
import com.ozonehis.eip.openmrs.senaite.model.SenaiteResponseWrapper;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.AnalysisRequestDTO;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.response.AnalysisRequestItem;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import org.apache.camel.Exchange;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.Coding;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.hl7.fhir.r4.model.Task;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.openmrs.eip.EIPException;

class TaskProcessorTest extends BaseProcessorTest {

    @TempDir
    Path tempDirectory;

    private static final String TASK_ID = "zzaea498-e046-43c6-bf9c-dbbc7d39f40c";
    private static final String SERVICE_REQUEST_ID = "bbaea498-e046-43c6-bf9c-dbbc7d39f38c";
    private static final String PATIENT_ID = "iiaea498-e046-09c6-bf9c-dbbc7d39f54c";

    @Mock
    private ServiceRequestHandler serviceRequestHandler;

    @Mock
    private TaskHandler taskHandler;

    @Mock
    private AnalysisRequestHandler analysisRequestHandler;

    @Mock
    private EncounterHandler encounterHandler;

    @Mock
    private AnalysesHandler analysesHandler;

    @Mock
    private ObservationHandler observationHandler;

    @Mock
    private DiagnosticReportHandler diagnosticReportHandler;

    @InjectMocks
    private TaskProcessor taskProcessor;

    private static AutoCloseable mocksCloser;

    @BeforeEach
    void setup() {
        mocksCloser = openMocks(this);
    }

    @AfterAll
    static void close() throws Exception {
        mocksCloser.close();
    }

    @Test
    void shouldMarkTaskAsRejectedWhenServiceRequestIsRevoked() {
        // Setup
        Task task = getTask();

        Bundle bundle = new Bundle();
        List<Bundle.BundleEntryComponent> entries = new ArrayList<>();
        entries.add(new Bundle.BundleEntryComponent().setResource(task));
        bundle.setEntry(entries);

        ServiceRequest serviceRequest = buildServiceRequest();
        serviceRequest.setStatus(ServiceRequest.ServiceRequestStatus.REVOKED);

        Task rejectTask = task.copy();
        rejectTask.setId(task.getId());
        rejectTask.setStatus(Task.TaskStatus.REJECTED);
        rejectTask.setIntent(Task.TaskIntent.ORDER);

        when(taskHandler.doesTaskExists(task)).thenReturn(true);
        when(serviceRequestHandler.getServiceRequestByID(SERVICE_REQUEST_ID)).thenReturn(serviceRequest);
        when(taskHandler.markTaskRejected(task)).thenReturn(rejectTask);
        when(taskHandler.updateTask(rejectTask, task.getIdPart())).thenReturn(rejectTask);

        Exchange exchange = createExchange(bundle, "c"); // NOTE: EventType is not required

        // Act
        taskProcessor.process(exchange);

        // Verify
        verify(taskHandler, times(1)).doesTaskExists(any());
        verify(serviceRequestHandler, times(1)).getServiceRequestByID(SERVICE_REQUEST_ID);
        verify(taskHandler, times(1)).updateTask(any(), any());
        verify(taskHandler, times(1)).markTaskRejected(any());
    }

    @Test
    void shouldContinueWithLaterTaskWhenOneTaskFails() {
        Task failedTask = getTask();
        Task laterTask = getTask();
        String laterTaskId = "0daea498-e046-43c6-bf9c-dbbc7d39f40c";
        String laterServiceRequestId = "1baea498-e046-43c6-bf9c-dbbc7d39f38c";
        laterTask.setId(laterTaskId);
        laterTask.getBasedOnFirstRep().setReference("ServiceRequest/" + laterServiceRequestId);

        Bundle bundle = new Bundle();
        bundle.addEntry().setResource(failedTask);
        bundle.addEntry().setResource(laterTask);

        ServiceRequest revoked = buildServiceRequest();
        revoked.setStatus(ServiceRequest.ServiceRequestStatus.REVOKED);
        Task rejected = laterTask.copy();
        rejected.setStatus(Task.TaskStatus.REJECTED);

        when(taskHandler.doesTaskExists(any())).thenReturn(true);
        when(serviceRequestHandler.getServiceRequestByID(SERVICE_REQUEST_ID))
                .thenThrow(new IllegalStateException("transient failure"));
        when(serviceRequestHandler.getServiceRequestByID(laterServiceRequestId)).thenReturn(revoked);
        when(taskHandler.markTaskRejected(laterTask)).thenReturn(rejected);
        when(taskHandler.updateTask(rejected, laterTaskId)).thenReturn(rejected);

        taskProcessor.process(createExchange(bundle, "c"));

        verify(serviceRequestHandler).getServiceRequestByID(laterServiceRequestId);
        verify(taskHandler).updateTask(rejected, laterTaskId);
    }

    @Test
    void shouldSkipCompletedTaskWithoutReprocessingResults() throws JsonProcessingException {
        Task task = getTask();
        task.setStatus(Task.TaskStatus.COMPLETED);

        Bundle bundle = new Bundle();
        List<Bundle.BundleEntryComponent> entries = new ArrayList<>();
        entries.add(new Bundle.BundleEntryComponent().setResource(task));
        bundle.setEntry(entries);

        when(taskHandler.doesTaskExists(task)).thenReturn(true);

        Exchange exchange = createExchange(bundle, "c");

        taskProcessor.process(exchange);

        verify(taskHandler, times(1)).doesTaskExists(any());
        verify(serviceRequestHandler, times(0)).getServiceRequestByID(any());
    }

    @Test
    void shouldNotDoAnythingWhenAnalysisRequestDoesNotExists() throws JsonProcessingException {
        // Setup
        Task task = getTask();

        Bundle bundle = new Bundle();
        List<Bundle.BundleEntryComponent> entries = new ArrayList<>();
        entries.add(new Bundle.BundleEntryComponent().setResource(task));
        bundle.setEntry(entries);

        ServiceRequest serviceRequest = buildServiceRequest();

        when(taskHandler.doesTaskExists(task)).thenReturn(true);
        when(serviceRequestHandler.getServiceRequestByID(SERVICE_REQUEST_ID)).thenReturn(serviceRequest);
        when(analysisRequestHandler.getAnalysisRequestByClientIDAndClientSampleID(any(), any(), any()))
                .thenReturn(null);

        Exchange exchange = createExchange(bundle, "c"); // NOTE: EventType is not required

        // Act
        taskProcessor.process(exchange);

        // Verify
        verify(taskHandler, times(1)).doesTaskExists(any());
        verify(serviceRequestHandler, times(1)).getServiceRequestByID(SERVICE_REQUEST_ID);
        verify(analysisRequestHandler, times(1))
                .getAnalysisRequestByClientIDAndClientSampleID(any(), eq(PATIENT_ID), eq(SERVICE_REQUEST_ID));
    }

    @Test
    void shouldNotUpdateAnalysisRequestWhenAnalysisRequestStatusIsNotCompleted() throws JsonProcessingException {
        // Setup
        Task task = getTask();

        Bundle bundle = new Bundle();
        List<Bundle.BundleEntryComponent> entries = new ArrayList<>();
        entries.add(new Bundle.BundleEntryComponent().setResource(task));
        bundle.setEntry(entries);

        ServiceRequest serviceRequest = buildServiceRequest();
        AnalysisRequestDTO analysisRequestDTO = getAnalysisRequestDTO();
        analysisRequestDTO.setReviewState("sample_due");

        when(taskHandler.doesTaskExists(task)).thenReturn(true);
        when(serviceRequestHandler.getServiceRequestByID(SERVICE_REQUEST_ID)).thenReturn(serviceRequest);
        when(analysisRequestHandler.getAnalysisRequestByClientIDAndClientSampleID(any(), any(), any()))
                .thenReturn(getAnalysisRequestDTO());

        Exchange exchange = createExchange(bundle, "c"); // NOTE: EventType is not required

        // Act
        taskProcessor.process(exchange);

        // Verify
        verify(taskHandler, times(1)).doesTaskExists(any());
        verify(serviceRequestHandler, times(1)).getServiceRequestByID(SERVICE_REQUEST_ID);
        verify(analysisRequestHandler, times(1))
                .getAnalysisRequestByClientIDAndClientSampleID(any(), eq(PATIENT_ID), eq(SERVICE_REQUEST_ID));
    }

    @Test
    void shouldMapDispatchedAnalysisRequestToInProgressWithoutCreatingResults() throws JsonProcessingException {
        Task task = getTask();
        task.setStatus(Task.TaskStatus.ACCEPTED);
        Bundle bundle = new Bundle().setEntry(List.of(new Bundle.BundleEntryComponent().setResource(task)));
        ServiceRequest serviceRequest = buildServiceRequest();
        AnalysisRequestDTO analysisRequestDTO = getAnalysisRequestDTO();
        analysisRequestDTO.setReviewState("dispatched");
        Task inProgress = task.copy().setStatus(Task.TaskStatus.INPROGRESS);

        when(taskHandler.doesTaskExists(task)).thenReturn(true);
        when(serviceRequestHandler.getServiceRequestByID(SERVICE_REQUEST_ID)).thenReturn(serviceRequest);
        when(analysisRequestHandler.getAnalysisRequestByClientIDAndClientSampleID(any(), any(), any()))
                .thenReturn(analysisRequestDTO);
        when(analysisRequestHandler.doesAnalysisRequestExists(analysisRequestDTO)).thenReturn(true);
        when(taskHandler.updateTaskStatus(task, "in-progress")).thenReturn(inProgress);
        when(taskHandler.updateTask(inProgress, task.getIdPart())).thenReturn(inProgress);

        taskProcessor.process(createExchange(bundle, "c"));

        verify(taskHandler).updateTaskStatus(task, "in-progress");
        verify(taskHandler).updateTask(inProgress, task.getIdPart());
        verify(diagnosticReportHandler, times(0)).sendDiagnosticReport(any());
    }

    @Test
    void shouldCreateResultsInOpenMRSWhenAnalysisRequestStatusIsCompleted() throws JsonProcessingException {
        // Setup
        Task task = getTask();

        Bundle bundle = new Bundle();
        List<Bundle.BundleEntryComponent> entries = new ArrayList<>();
        entries.add(new Bundle.BundleEntryComponent().setResource(task));
        bundle.setEntry(entries);

        ServiceRequest serviceRequest = buildServiceRequest();
        AnalysisRequestDTO analysisRequestDTO = getAnalysisRequestDTO();
        analysisRequestDTO.setReviewState("published");
        analysisRequestDTO.setDatePublished("2026-09-12T10:01:02Z");
        analysisRequestDTO.setModified("2026-09-12T10:01:03Z");
        analysisRequestDTO.setWorkflowInfo(List.of(java.util.Map.of(
                "workflow",
                "senaite_sample_workflow",
                "review_history",
                List.of(java.util.Map.of("action", "publish", "actor", "lab-user")))));

        Encounter savedEncounter = buildEncounter();
        Coding coding = new Coding();
        coding.setCode("3c6838e6-d91b-42ff-a77e-6c536a04524a");
        coding.setSystem("http://fhir.openmrs.org/code-system/encounter-type");
        coding.setDisplay("Lab Results");
        savedEncounter.setType(
                (Collections.singletonList(new CodeableConcept().setCoding(Collections.singletonList(coding)))));

        Task updatedTask = getTask();
        updatedTask.setStatus(Task.TaskStatus.COMPLETED);

        when(taskHandler.doesTaskExists(task)).thenReturn(true);
        when(serviceRequestHandler.getServiceRequestByID(SERVICE_REQUEST_ID)).thenReturn(serviceRequest);
        when(analysisRequestHandler.getAnalysisRequestByClientIDAndClientSampleID(any(), any(), any()))
                .thenReturn(analysisRequestDTO);
        when(analysisRequestHandler.doesAnalysisRequestExists(any())).thenReturn(true);
        when(encounterHandler.getEncounterByTypeAndSubjectAndStartDate(any(), any(), any()))
                .thenReturn(savedEncounter);
        when(encounterHandler.getEncounterByEncounterID(any())).thenReturn(null);
        // The result Encounter is built from the order Encounter and the ServiceRequest occurrence start.
        when(encounterHandler.buildLabResultEncounter(any(), eq(serviceRequest))).thenReturn(savedEncounter);
        when(encounterHandler.sendEncounter(any())).thenReturn(savedEncounter);
        when(analysesHandler.getAnalysesByAnalysesApiUrl(any(), any())).thenReturn(getAnalysesDTO());
        when(observationHandler.getObservationByCodeSubjectEncounterAndOrder(any(), any(), any(), any()))
                .thenReturn(buildObservation());
        when(observationHandler.buildResultObservation(any(), any(), any(), any(), any()))
                .thenReturn(buildObservation());
        when(observationHandler.sendObservation(any())).thenReturn(buildObservation());
        when(diagnosticReportHandler.buildDiagnosticReport(any(), any(), any())).thenReturn(buildDiagnosticReport());
        when(diagnosticReportHandler.applySenaiteLifecycle(any(), any(), any()))
                .thenAnswer(invocation -> invocation.getArgument(0));
        when(diagnosticReportHandler.sendDiagnosticReport(any())).thenReturn(buildDiagnosticReport());
        when(taskHandler.withDiagnosticReportOutput(any(), any(), any())).thenAnswer(invocation -> invocation.getArgument(0));
        when(taskHandler.withPerformerPending(any(), org.mockito.ArgumentMatchers.anyBoolean()))
                .thenAnswer(invocation -> invocation.getArgument(0));
        when(taskHandler.updateTaskStatus(any(), any())).thenReturn(updatedTask);
        when(taskHandler.updateTask(any(), any())).thenReturn(updatedTask);

        Exchange exchange = createExchange(bundle, "c"); // NOTE: EventType is not required

        // Act
        taskProcessor.process(exchange);

        // Verify
        verify(taskHandler, times(1)).doesTaskExists(any());
        verify(serviceRequestHandler, times(1)).getServiceRequestByID(SERVICE_REQUEST_ID);
        verify(analysisRequestHandler, times(1))
                .getAnalysisRequestByClientIDAndClientSampleID(any(), eq(PATIENT_ID), eq(SERVICE_REQUEST_ID));
        verify(analysisRequestHandler, times(1)).doesAnalysisRequestExists(any());
        verify(encounterHandler, times(1)).getEncounterByTypeAndSubjectAndStartDate(any(), any(), any());
        verify(encounterHandler, times(1)).getEncounterByEncounterID(any());
        verify(encounterHandler, times(1)).buildLabResultEncounter(any(), eq(serviceRequest));
        verify(encounterHandler, times(1)).sendEncounter(any());
        verify(analysesHandler, times(1)).getAnalysesByAnalysesApiUrl(any(), any());
        verify(observationHandler, times(1))
                .getObservationByCodeSubjectEncounterAndOrder(any(), any(), any(), any());
        verify(observationHandler, times(1)).buildResultObservation(any(), any(), any(), any(), any());
        verify(observationHandler, times(1)).sendObservation(any());
        verify(diagnosticReportHandler, times(1)).buildDiagnosticReport(any(), any(), any());
        verify(diagnosticReportHandler, times(1)).sendDiagnosticReport(any());
        verify(taskHandler, times(1)).updateTaskStatus(any(), any());
        verify(taskHandler, times(1)).updateTask(any(), any());
    }

    @Test
    void shouldSeedAnEmptyInitialModifiedCatalogWithoutManualCursorState() throws Exception {
        taskProcessor.setDebeziumOffsetFilename(
                tempDirectory.resolve(".offsets.txt").toString());
        SenaiteResponseWrapper<AnalysisRequestItem> page = new SenaiteResponseWrapper<>();
        page.setPage(1);
        page.setPages(1);
        page.setPageSize(100);
        page.setItems(List.of());
        when(analysisRequestHandler.getModifiedAnalysisRequests(any(), eq(0))).thenReturn(page);
        Exchange exchange = createExchange(new Bundle(), "c");

        taskProcessor.reconcileModified(exchange);

        verify(analysisRequestHandler).getModifiedAnalysisRequests(any(), eq(0));
        assertEquals(
                "1970-01-01T00:00:00Z\t-",
                Files.readString(tempDirectory.resolve(".senaite-analysis-request.cursor")).trim());
    }

    @Test
    void shouldReplayCursorGroupAndCatchUpEveryNewTimestampGroup() throws Exception {
        Path offset = tempDirectory.resolve(".offsets.txt");
        Path cursor = tempDirectory.resolve(".senaite-analysis-request.cursor");
        Files.writeString(cursor, "2026-09-12T12:00:00Z\tboundary-a\n");
        taskProcessor.setDebeziumOffsetFilename(offset.toString());

        AnalysisRequestItem boundary = modifiedItem("boundary-b", "2026-09-12T12:00:00Z");
        AnalysisRequestItem next = modifiedItem("next-a", "2026-09-12T12:00:01Z");
        AnalysisRequestItem later = modifiedItem("later-a", "2026-09-12T12:00:02Z");
        boundary.setClientSampleID(SERVICE_REQUEST_ID);
        next.setClientSampleID(SERVICE_REQUEST_ID);
        later.setClientSampleID(SERVICE_REQUEST_ID);
        SenaiteResponseWrapper<AnalysisRequestItem> page = new SenaiteResponseWrapper<>();
        page.setPage(1);
        page.setPages(1);
        page.setPageSize(100);
        page.setItems(List.of(later, next, boundary));
        when(analysisRequestHandler.getModifiedAnalysisRequests(any(), eq(0))).thenReturn(page);
        when(analysisRequestHandler.getAnalysisRequestByUID(any(), any()))
                .thenAnswer(invocation -> fullAnalysisRequest(invocation.getArgument(1)));
        when(serviceRequestHandler.getServiceRequestByID(SERVICE_REQUEST_ID)).thenReturn(buildServiceRequest());
        when(taskHandler.getTasksByServiceRequestID(SERVICE_REQUEST_ID)).thenReturn(List.of(getTask()));
        when(diagnosticReportHandler.getDiagnosticReportsByServiceRequestID(SERVICE_REQUEST_ID))
                .thenReturn(List.of());
        stubSampleDueTaskConvergence();

        taskProcessor.reconcileModified(createExchange(new Bundle(), "c"));

        verify(analysisRequestHandler).getAnalysisRequestByUID(any(), eq("boundary-b"));
        verify(analysisRequestHandler).getAnalysisRequestByUID(any(), eq("next-a"));
        verify(analysisRequestHandler).getAnalysisRequestByUID(any(), eq("later-a"));
        verify(taskHandler, times(3)).updateTaskStatus(any(), eq("requested"));
        org.junit.jupiter.api.Assertions.assertEquals(
                "2026-09-12T12:00:02Z\tlater-a", Files.readString(cursor).trim());
    }

    @Test
    void shouldAdvanceSenaitePagesByReturnedPageSize() throws Exception {
        Path cursor = tempDirectory.resolve(".senaite-analysis-request.cursor");
        Files.writeString(cursor, "2026-09-12T12:00:00Z\tboundary-a\n");
        taskProcessor.setDebeziumOffsetFilename(tempDirectory.resolve(".offsets.txt").toString());
        AnalysisRequestItem first = modifiedItem("next-a", "2026-09-12T12:00:01Z");
        AnalysisRequestItem second = modifiedItem("later-a", "2026-09-12T12:00:02Z");
        first.setClientSampleID(SERVICE_REQUEST_ID);
        second.setClientSampleID(SERVICE_REQUEST_ID);
        SenaiteResponseWrapper<AnalysisRequestItem> firstPage = new SenaiteResponseWrapper<>();
        firstPage.setPage(1);
        firstPage.setPages(2);
        firstPage.setPageSize(2);
        firstPage.setItems(List.of(first));
        SenaiteResponseWrapper<AnalysisRequestItem> secondPage = new SenaiteResponseWrapper<>();
        secondPage.setPage(2);
        secondPage.setPages(2);
        secondPage.setPageSize(2);
        secondPage.setItems(List.of(second));
        when(analysisRequestHandler.getModifiedAnalysisRequests(any(), eq(0))).thenReturn(firstPage);
        when(analysisRequestHandler.getModifiedAnalysisRequests(any(), eq(2))).thenReturn(secondPage);
        when(analysisRequestHandler.getAnalysisRequestByUID(any(), any()))
                .thenAnswer(invocation -> fullAnalysisRequest(invocation.getArgument(1)));
        when(serviceRequestHandler.getServiceRequestByID(SERVICE_REQUEST_ID)).thenReturn(buildServiceRequest());
        when(taskHandler.getTasksByServiceRequestID(SERVICE_REQUEST_ID)).thenReturn(List.of(getTask()));
        when(diagnosticReportHandler.getDiagnosticReportsByServiceRequestID(SERVICE_REQUEST_ID))
                .thenReturn(List.of());
        stubSampleDueTaskConvergence();

        taskProcessor.reconcileModified(createExchange(new Bundle(), "c"));

        verify(analysisRequestHandler).getModifiedAnalysisRequests(any(), eq(0));
        verify(analysisRequestHandler).getModifiedAnalysisRequests(any(), eq(2));
        assertEquals("2026-09-12T12:00:02Z\tlater-a", Files.readString(cursor).trim());
    }

    @Test
    void shouldStopAfterCompleteOlderPageAndDeduplicateBoundaryTuple() throws Exception {
        Path cursor = tempDirectory.resolve(".senaite-analysis-request.cursor");
        Files.writeString(cursor, "2026-09-12T12:00:00Z\tboundary-a\n");
        taskProcessor.setDebeziumOffsetFilename(tempDirectory.resolve(".offsets.txt").toString());

        AnalysisRequestItem next = modifiedItem("next-a", "2026-09-12T12:00:01Z");
        AnalysisRequestItem boundary = modifiedItem("boundary-b", "2026-09-12T12:00:00Z");
        AnalysisRequestItem duplicateBoundary = modifiedItem("boundary-b", "2026-09-12T12:00:00Z");
        AnalysisRequestItem older = modifiedItem("older-a", "2026-09-12T11:59:59Z");
        for (AnalysisRequestItem item : List.of(next, boundary, duplicateBoundary, older)) {
            item.setClientSampleID(SERVICE_REQUEST_ID);
        }

        SenaiteResponseWrapper<AnalysisRequestItem> firstPage = new SenaiteResponseWrapper<>();
        firstPage.setPage(1);
        firstPage.setPages(3);
        firstPage.setPageSize(2);
        firstPage.setItems(List.of(next, boundary));
        SenaiteResponseWrapper<AnalysisRequestItem> secondPage = new SenaiteResponseWrapper<>();
        secondPage.setPage(2);
        secondPage.setPages(3);
        secondPage.setPageSize(2);
        secondPage.setItems(List.of(duplicateBoundary, older));
        when(analysisRequestHandler.getModifiedAnalysisRequests(any(), eq(0))).thenReturn(firstPage);
        when(analysisRequestHandler.getModifiedAnalysisRequests(any(), eq(2))).thenReturn(secondPage);
        when(analysisRequestHandler.getModifiedAnalysisRequests(any(), eq(4)))
                .thenThrow(new AssertionError("older catalogue pages must not be fetched"));
        when(analysisRequestHandler.getAnalysisRequestByUID(any(), any()))
                .thenAnswer(invocation -> fullAnalysisRequest(invocation.getArgument(1)));
        when(serviceRequestHandler.getServiceRequestByID(SERVICE_REQUEST_ID)).thenReturn(buildServiceRequest());
        when(taskHandler.getTasksByServiceRequestID(SERVICE_REQUEST_ID)).thenReturn(List.of(getTask()));
        when(diagnosticReportHandler.getDiagnosticReportsByServiceRequestID(SERVICE_REQUEST_ID))
                .thenReturn(List.of());
        stubSampleDueTaskConvergence();

        taskProcessor.reconcileModified(createExchange(new Bundle(), "c"));

        verify(analysisRequestHandler).getModifiedAnalysisRequests(any(), eq(0));
        verify(analysisRequestHandler).getModifiedAnalysisRequests(any(), eq(2));
        verify(analysisRequestHandler, times(0)).getModifiedAnalysisRequests(any(), eq(4));
        verify(analysisRequestHandler).getAnalysisRequestByUID(any(), eq("boundary-b"));
        verify(analysisRequestHandler).getAnalysisRequestByUID(any(), eq("next-a"));
        verify(analysisRequestHandler, times(0)).getAnalysisRequestByUID(any(), eq("older-a"));
        assertEquals("2026-09-12T12:00:01Z\tnext-a", Files.readString(cursor).trim());
    }

    @Test
    void shouldAdvanceACompleteTimestampGroupAfterDurablyFailingAPoisonItem() throws Exception {
        Path cursor = tempDirectory.resolve(".senaite-analysis-request.cursor");
        Files.writeString(cursor, "2026-09-12T12:00:00Z\tboundary-a\n");
        taskProcessor.setDebeziumOffsetFilename(tempDirectory.resolve(".offsets.txt").toString());
        AnalysisRequestItem poison = modifiedItem("poison-a", "2026-09-12T12:00:01Z");
        poison.setClientSampleID(SERVICE_REQUEST_ID);
        SenaiteResponseWrapper<AnalysisRequestItem> page = new SenaiteResponseWrapper<>();
        page.setPage(1);
        page.setPages(1);
        page.setPageSize(100);
        page.setItems(List.of(poison));
        Task task = getTask();
        Task failed = task.copy().setStatus(Task.TaskStatus.FAILED);
        failed.addNote().setText("missing_source_identity");

        when(analysisRequestHandler.getModifiedAnalysisRequests(any(), eq(0))).thenReturn(page);
        when(analysisRequestHandler.getAnalysisRequestByUID(any(), eq("poison-a"))).thenReturn(null);
        when(taskHandler.getTasksByServiceRequestID(SERVICE_REQUEST_ID)).thenReturn(List.of(task));
        when(taskHandler.markTaskFailed(task, "missing_source_identity")).thenReturn(failed);
        when(taskHandler.updateTask(failed, task.getIdPart())).thenReturn(failed);

        taskProcessor.reconcileModified(createExchange(new Bundle(), "c"));

        verify(taskHandler).updateTask(failed, task.getIdPart());
        assertEquals("2026-09-12T12:00:01Z\tpoison-a", Files.readString(cursor).trim());
    }

    @Test
    void shouldRetainCursorWhenAnOwnerFailureIsTransient() throws Exception {
        Path cursor = tempDirectory.resolve(".senaite-analysis-request.cursor");
        String original = "2026-09-12T12:00:00Z\tboundary-a\n";
        Files.writeString(cursor, original);
        taskProcessor.setDebeziumOffsetFilename(tempDirectory.resolve(".offsets.txt").toString());
        AnalysisRequestItem item = modifiedItem("next-a", "2026-09-12T12:00:01Z");
        item.setClientSampleID(SERVICE_REQUEST_ID);
        SenaiteResponseWrapper<AnalysisRequestItem> page = new SenaiteResponseWrapper<>();
        page.setPage(1);
        page.setPages(1);
        page.setPageSize(100);
        page.setItems(List.of(item));

        when(analysisRequestHandler.getModifiedAnalysisRequests(any(), eq(0))).thenReturn(page);
        when(analysisRequestHandler.getAnalysisRequestByUID(any(), eq("next-a")))
                .thenThrow(new EIPException("SENAITE unavailable"));

        assertThrows(EIPException.class, () -> taskProcessor.reconcileModified(createExchange(new Bundle(), "c")));

        assertEquals(original, Files.readString(cursor));
        verify(taskHandler, times(0)).markTaskFailed(any(), any());
    }

    @Test
    void shouldDurablyIsolateAPublishedSendOutWithoutItsTypedReturnedDocument() throws Exception {
        Path cursor = tempDirectory.resolve(".senaite-analysis-request.cursor");
        Files.writeString(cursor, "2026-09-12T12:00:00Z\tboundary-a\n");
        taskProcessor.setDebeziumOffsetFilename(tempDirectory.resolve(".offsets.txt").toString());
        AnalysisRequestItem item = modifiedItem("sendout-a", "2026-09-12T12:00:01Z");
        item.setClientSampleID(SERVICE_REQUEST_ID);
        SenaiteResponseWrapper<AnalysisRequestItem> page = new SenaiteResponseWrapper<>();
        page.setPage(1);
        page.setPages(1);
        page.setPageSize(100);
        page.setItems(List.of(item));
        AnalysisRequestDTO source = fullAnalysisRequest("sendout-a");
        source.setReviewState("published");
        source.setOperatingOrganization("external-lab");
        source.setAttachments(List.of());
        source.setDatePublished("2026-09-12T12:00:01Z");
        source.setWorkflowInfo(List.of(Map.of(
                "workflow",
                "senaite_sample_workflow",
                "review_history",
                List.of(Map.of("action", "publish", "actor", "lab-user")))));
        Task task = getTask();
        Task failed = task.copy().setStatus(Task.TaskStatus.FAILED);
        failed.addNote().setText("missing_document");

        when(analysisRequestHandler.getModifiedAnalysisRequests(any(), eq(0))).thenReturn(page);
        when(analysisRequestHandler.getAnalysisRequestByUID(any(), eq("sendout-a"))).thenReturn(source);
        when(serviceRequestHandler.getServiceRequestByID(SERVICE_REQUEST_ID)).thenReturn(buildServiceRequest());
        when(taskHandler.getTasksByServiceRequestID(SERVICE_REQUEST_ID)).thenReturn(List.of(task));
        when(diagnosticReportHandler.getDiagnosticReportsByServiceRequestID(SERVICE_REQUEST_ID))
                .thenReturn(List.of());
        when(taskHandler.markTaskFailed(task, "missing_document")).thenReturn(failed);
        when(taskHandler.updateTask(failed, task.getIdPart())).thenReturn(failed);

        taskProcessor.reconcileModified(createExchange(new Bundle(), "c"));

        verify(taskHandler).updateTask(failed, task.getIdPart());
        assertEquals("2026-09-12T12:00:01Z\tsendout-a", Files.readString(cursor).trim());
        verify(encounterHandler, times(0)).sendEncounter(any());
    }

    private void stubSampleDueTaskConvergence() {
        // A sample_due AnalysisRequest converges the received OpenMRS Task to requested.
        when(taskHandler.updateTaskStatus(any(), eq("requested")))
                .thenAnswer(invocation -> ((Task) invocation.getArgument(0)).copy().setStatus(Task.TaskStatus.REQUESTED));
        when(taskHandler.updateTask(any(), any())).thenAnswer(invocation -> invocation.getArgument(0));
    }

    private AnalysisRequestItem modifiedItem(String uid, String modified) {
        AnalysisRequestItem item = new AnalysisRequestItem();
        item.setUid(uid);
        item.setModified(modified);
        return item;
    }

    private AnalysisRequestDTO fullAnalysisRequest(String uid) {
        AnalysisRequestDTO analysisRequest = new AnalysisRequestDTO();
        analysisRequest.setUid(uid);
        analysisRequest.setClientSampleID(SERVICE_REQUEST_ID);
        analysisRequest.setModified(uid.startsWith("next")
                ? "2026-09-12T12:00:01Z"
                : "2026-09-12T12:00:00Z");
        analysisRequest.setReviewState("sample_due");
        analysisRequest.setAnalyses(new com.ozonehis.eip.openmrs.senaite.model.analysisRequest.response.Analyses[0]);
        return analysisRequest;
    }
}
