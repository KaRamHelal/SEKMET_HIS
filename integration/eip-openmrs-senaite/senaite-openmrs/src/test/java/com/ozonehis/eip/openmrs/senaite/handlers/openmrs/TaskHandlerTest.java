/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.senaite.handlers.openmrs;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;

import ca.uhn.fhir.rest.api.MethodOutcome;
import ca.uhn.fhir.rest.client.api.IGenericClient;
import ca.uhn.fhir.rest.gclient.ICreate;
import ca.uhn.fhir.rest.gclient.ICreateTyped;
import ca.uhn.fhir.rest.gclient.ICriterion;
import ca.uhn.fhir.rest.gclient.IQuery;
import ca.uhn.fhir.rest.gclient.IUntypedQuery;
import ca.uhn.fhir.rest.gclient.IUpdate;
import ca.uhn.fhir.rest.gclient.IUpdateTyped;
import java.util.Collections;
import java.util.List;
import java.util.UUID;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.Coding;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.ResourceType;
import org.hl7.fhir.r4.model.Task;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.openmrs.eip.EIPException;

class TaskHandlerTest {

    @Mock
    private IGenericClient openmrsFhirClient;

    @Mock
    private ICreate iCreate;

    @Mock
    private ICreateTyped iCreateTyped;

    @Mock
    private IUpdate iUpdate;

    @Mock
    private IUpdateTyped iUpdateTyped;

    @Mock
    private IUntypedQuery iUntypedQuery;

    @Mock
    private IQuery<Bundle> iQuery;

    @InjectMocks
    private TaskHandler taskHandler;

    private static AutoCloseable mocksCloser;

    @AfterAll
    public static void close() throws Exception {
        mocksCloser.close();
    }

    @BeforeEach
    public void setup() {
        mocksCloser = openMocks(this);
    }

    @Test
    void shouldSaveTask() {
        // Setup
        String taskID = UUID.randomUUID().toString();
        Task task = new Task();
        task.setId(taskID);

        MethodOutcome methodOutcome = new MethodOutcome();
        methodOutcome.setResource(task);
        methodOutcome.setCreated(true);

        // Mock behavior
        when(openmrsFhirClient.create()).thenReturn(iCreate);
        when(iCreate.resource(task)).thenReturn(iCreateTyped);
        when(iCreateTyped.encodedJson()).thenReturn(iCreateTyped);
        when(iCreateTyped.execute()).thenReturn(methodOutcome);

        // Act
        taskHandler.sendTask(task);

        // Verify
        verify(openmrsFhirClient, times(1)).create();
        verify(iCreate, times(1)).resource(task);
        verify(iCreateTyped, times(1)).encodedJson();
        verify(iCreateTyped, times(1)).execute();
    }

    @Test
    void shouldReturnTaskGivenServiceRequestID() {
        // Setup
        String serviceRequestID = UUID.randomUUID().toString();
        String taskID = UUID.randomUUID().toString();
        Task task = new Task();
        task.setId(taskID);
        task.setBasedOn(Collections.singletonList(new Reference().setReference("ServiceRequest/" + serviceRequestID)));

        Bundle bundle = new Bundle();
        Bundle.BundleEntryComponent bundleEntryComponent = new Bundle.BundleEntryComponent();
        bundleEntryComponent.setResource(task);
        bundle.setEntry(java.util.List.of(bundleEntryComponent));

        // Mock behavior
        when(openmrsFhirClient.search()).thenReturn(iUntypedQuery);
        when(iUntypedQuery.forResource(Task.class)).thenReturn(iQuery);
        when(iQuery.where(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.returnBundle(Bundle.class)).thenReturn(iQuery);
        when(iQuery.execute()).thenReturn(bundle);

        // Act
        Task result = taskHandler.getTaskByServiceRequestID(serviceRequestID);

        // Verify
        assertNotNull(result);
        assertEquals(ResourceType.Task, result.getResourceType());
        assertEquals(result.getId(), taskID);
    }

    @Test
    void shouldRejectAmbiguousTasksForOneServiceRequest() {
        String serviceRequestID = UUID.randomUUID().toString();
        Task first = new Task().setStatus(Task.TaskStatus.REQUESTED);
        first.setId(UUID.randomUUID().toString());
        first.addBasedOn(new Reference("ServiceRequest/" + serviceRequestID));
        Task second = first.copy();
        second.setId(UUID.randomUUID().toString());
        Bundle bundle = new Bundle().setEntry(java.util.List.of(
                new Bundle.BundleEntryComponent().setResource(first),
                new Bundle.BundleEntryComponent().setResource(second)));

        when(openmrsFhirClient.search()).thenReturn(iUntypedQuery);
        when(iUntypedQuery.forResource(Task.class)).thenReturn(iQuery);
        when(iQuery.where(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.returnBundle(Bundle.class)).thenReturn(iQuery);
        when(iQuery.execute()).thenReturn(bundle);

        assertThrows(EIPException.class, () -> taskHandler.getTaskByServiceRequestID(serviceRequestID));
    }

    @Test
    void shouldReturnEveryTaskSoAmbiguousLineageCanBeDurablyFailed() {
        String serviceRequestID = UUID.randomUUID().toString();
        Task first = new Task().setStatus(Task.TaskStatus.REQUESTED);
        first.setId(UUID.randomUUID().toString());
        first.addBasedOn(new Reference("ServiceRequest/" + serviceRequestID));
        Task second = first.copy();
        second.setId(UUID.randomUUID().toString());
        Bundle bundle = new Bundle().setEntry(java.util.List.of(
                new Bundle.BundleEntryComponent().setResource(first),
                new Bundle.BundleEntryComponent().setResource(second)));

        when(openmrsFhirClient.search()).thenReturn(iUntypedQuery);
        when(iUntypedQuery.forResource(Task.class)).thenReturn(iQuery);
        when(iQuery.where(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.returnBundle(Bundle.class)).thenReturn(iQuery);
        when(iQuery.execute()).thenReturn(bundle);

        List<Task> tasks = taskHandler.getTasksByServiceRequestID(serviceRequestID);

        assertEquals(2, tasks.size());
    }

    @Test
    void shouldReturnUpdatedTask() {
        // Setup
        String taskID = UUID.randomUUID().toString();
        Task task = new Task();
        task.setId(taskID);

        MethodOutcome methodOutcome = new MethodOutcome();
        methodOutcome.setResource(task);
        methodOutcome.setCreated(true);

        // Mock behavior
        when(openmrsFhirClient.update()).thenReturn(iUpdate);
        when(iUpdate.resource(task)).thenReturn(iUpdateTyped);
        when(iUpdateTyped.execute()).thenReturn(methodOutcome);

        // Act
        Task result = taskHandler.updateTask(task, taskID);

        // Verify
        assertNotNull(result);
        assertEquals(result.getResourceType(), ResourceType.Task);
        assertEquals(result.getId(), taskID);
    }

    @Test
    void shouldReturnRejectedTask() {
        // Setup
        String taskID = UUID.randomUUID().toString();
        Task task = new Task();
        task.setStatus(Task.TaskStatus.ACCEPTED);
        task.setId(taskID);

        // Act
        Task result = taskHandler.markTaskRejected(task);

        // Verify
        assertNotNull(result);
        assertEquals(result.getStatus(), Task.TaskStatus.REJECTED);
        assertEquals(result.getId(), taskID);
    }

    @Test
    void shouldReturnUpdatedTaskGivenTaskAndStatus() {
        // Setup
        String taskID = UUID.randomUUID().toString();
        Task task = new Task();
        task.setStatus(Task.TaskStatus.RECEIVED);
        task.setId(taskID);
        task.addBasedOn(new Reference("ServiceRequest/order-1"));
        task.addNote().setText("performer_pending");
        task.addOutput()
                .setType(new CodeableConcept().addCoding(new Coding().setCode("test-concept")))
                .setValue(new Reference("DiagnosticReport/report-1"));

        // Act
        Task result = taskHandler.updateTaskStatus(task, "completed");

        // Verify
        assertNotNull(result);
        assertEquals(result.getStatus(), Task.TaskStatus.COMPLETED);
        assertEquals(result.getId(), taskID);
        assertEquals("ServiceRequest/order-1", result.getBasedOnFirstRep().getReference());
        assertEquals("performer_pending", result.getNoteFirstRep().getText());
        assertEquals(
                "DiagnosticReport/report-1",
                ((Reference) result.getOutputFirstRep().getValue()).getReference());
    }

    @Test
    void shouldBuildFailedTaskWithBoundedReasonWithoutLosingLineage() {
        Task task = new Task();
        task.setId(UUID.randomUUID().toString());
        task.setStatus(Task.TaskStatus.INPROGRESS);
        task.addBasedOn(new Reference("ServiceRequest/order-1"));
        task.addOutput()
                .setType(new CodeableConcept().addCoding(new Coding().setCode("test-concept")))
                .setValue(new Reference("DiagnosticReport/report-1"));

        Task failed = taskHandler.markTaskFailed(task, "ambiguous_report");

        assertEquals(Task.TaskStatus.FAILED, failed.getStatus());
        assertEquals("ServiceRequest/order-1", failed.getBasedOnFirstRep().getReference());
        assertEquals("ambiguous_report", failed.getNoteFirstRep().getText());
        assertEquals(
                "DiagnosticReport/report-1",
                ((Reference) failed.getOutputFirstRep().getValue()).getReference());
    }

    @Test
    void shouldAddOneExactDiagnosticReportOutputWithoutLosingOtherOutputs() {
        Task task = new Task();
        task.setId(UUID.randomUUID().toString());
        task.setStatus(Task.TaskStatus.INPROGRESS);
        task.addBasedOn(new Reference("ServiceRequest/order-1"));
        task.addOutput()
                .setType(new CodeableConcept().setText("custody"))
                .setValue(new Reference("Specimen/specimen-1"));
        CodeableConcept reportType = new CodeableConcept().addCoding(new Coding().setCode("test-concept"));

        Task updated = taskHandler.withDiagnosticReportOutput(task, reportType, "report-1");
        updated = taskHandler.withDiagnosticReportOutput(updated, reportType, "report-1");

        assertEquals(2, updated.getOutput().size());
        assertEquals("Specimen/specimen-1", ((Reference) updated.getOutput().get(0).getValue()).getReference());
        assertEquals(
                "DiagnosticReport/report-1",
                ((Reference) updated.getOutput().get(1).getValue()).getReference());
        assertEquals("test-concept", updated.getOutput().get(1).getType().getCodingFirstRep().getCode());
    }

    @Test
    void shouldSetAndClearOnePerformerPendingNoteWithoutChangingTaskState() {
        Task task = new Task();
        task.setId(UUID.randomUUID().toString());
        task.setStatus(Task.TaskStatus.COMPLETED);
        task.addBasedOn(new Reference("ServiceRequest/order-1"));

        Task pending = taskHandler.withPerformerPending(task, true);
        pending = taskHandler.withPerformerPending(pending, true);
        Task resolved = taskHandler.withPerformerPending(pending, false);

        assertEquals(1, pending.getNote().size());
        assertEquals("performer_pending", pending.getNoteFirstRep().getText());
        assertEquals(Task.TaskStatus.COMPLETED, pending.getStatus());
        assertEquals(0, resolved.getNote().size());
        assertEquals("ServiceRequest/order-1", resolved.getBasedOnFirstRep().getReference());
    }
}
