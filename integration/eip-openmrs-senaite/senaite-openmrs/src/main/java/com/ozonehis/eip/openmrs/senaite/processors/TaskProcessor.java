/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.senaite.processors;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.ozonehis.eip.openmrs.senaite.handlers.bahmni.BahmniResultsHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.openmrs.DiagnosticReportHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.openmrs.EncounterHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.openmrs.ObservationHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.openmrs.ServiceRequestHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.openmrs.TaskHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.senaite.AnalysesHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.senaite.AnalysisRequestHandler;
import com.ozonehis.eip.openmrs.senaite.model.analyses.AnalysesDTO;
import com.ozonehis.eip.openmrs.senaite.model.SenaiteResponseWrapper;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.AnalysisRequestDTO;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.response.Analyses;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.response.AnalysisRequestItem;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Comparator;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;
import lombok.extern.slf4j.Slf4j;
import org.apache.camel.Exchange;
import org.apache.camel.Processor;
import org.apache.camel.ProducerTemplate;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.Observation;
import org.hl7.fhir.r4.model.Resource;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.hl7.fhir.r4.model.Task;
import org.openmrs.eip.EIPException;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Slf4j
@Setter
@Getter
@NoArgsConstructor
@Component
public class TaskProcessor implements Processor {

    private static final String EXTERNAL_LABORATORY_REPORT_TYPE = "30250c13fe4e58238252f212d6c216d9";
    private static final ModifiedCursor EMPTY_CATALOG_CURSOR =
            new ModifiedCursor(Instant.EPOCH, "-");

    @Value("${results.encounterType.uuid}")
    private String resultEncounterTypeUUID;

    @Value("${run.with.bahmni.emr}")
    private String runWithBahmniEmr;

    @Value("${debezium.offsetFilename}")
    private String debeziumOffsetFilename;

    @Autowired
    private ServiceRequestHandler serviceRequestHandler;

    @Autowired
    private TaskHandler taskHandler;

    @Autowired
    private AnalysisRequestHandler analysisRequestHandler;

    @Autowired
    private EncounterHandler encounterHandler;

    @Autowired
    private AnalysesHandler analysesHandler;

    @Autowired
    private ObservationHandler observationHandler;

    @Autowired
    private DiagnosticReportHandler diagnosticReportHandler;

    @Autowired
    private BahmniResultsHandler bahmniResultsHandler;

    @Override
    public void process(Exchange exchange) {
        try (ProducerTemplate producerTemplate = exchange.getContext().createProducerTemplate()) {
            Bundle bundle = exchange.getMessage().getBody(Bundle.class);
            log.debug("TaskProcessor: bundle {}", bundle.getId());
            List<Bundle.BundleEntryComponent> entries = bundle.getEntry();
            Exception lastFailure = null;
            int attempted = 0;
            int succeeded = 0;
            for (Bundle.BundleEntryComponent entry : entries) {
                Resource resource = entry.getResource();
                if (!(resource instanceof Task)) {
                    continue;
                }
                Task task = (Task) resource;
                if (!taskHandler.doesTaskExists(task)) {
                    continue;
                }
                if (isTerminal(task)) {
                    log.debug(
                            "TaskProcessor: Skipping duplicate or terminal task {} with status {}",
                            task.getIdPart(),
                            task.getStatus());
                    continue;
                }
                if (task.getBasedOn() == null || task.getBasedOn().isEmpty()) {
                    continue;
                }
                attempted++;
                try {
                    processTask(producerTemplate, task);
                    succeeded++;
                } catch (Exception e) {
                    lastFailure = e;
                    log.error("TaskProcessor: Task {} failed and remains eligible for the next poll", task.getIdPart(), e);
                }
            }
            if (attempted > 0 && succeeded == 0 && lastFailure != null) {
                throw lastFailure;
            }
        } catch (Exception e) {
            throw new EIPException(String.format("Error processing Task %s", e.getMessage()), e);
        }
    }

    public void reconcileModified(Exchange exchange) {
        Path cursor = Path.of(debeziumOffsetFilename)
                .toAbsolutePath()
                .normalize()
                .resolveSibling(".senaite-analysis-request.cursor");
        boolean initialMigration = !Files.isRegularFile(cursor);
        ModifiedCursor current = initialMigration ? EMPTY_CATALOG_CURSOR : readCursor(cursor);
        try (ProducerTemplate producerTemplate = exchange.getContext().createProducerTemplate()) {
            List<AnalysisRequestItem> candidates =
                    collectModifiedCatalog(producerTemplate, current.modified(), initialMigration);
            TreeMap<Instant, List<AnalysisRequestItem>> groups = new TreeMap<>();
            for (AnalysisRequestItem item : candidates) {
                Instant modified = modifiedInstant(item);
                if (!modified.isBefore(current.modified())) {
                    groups.computeIfAbsent(modified, ignored -> new ArrayList<>()).add(item);
                }
            }
            ModifiedCursor completed = current;
            for (Map.Entry<Instant, List<AnalysisRequestItem>> group : groups.entrySet()) {
                List<AnalysisRequestItem> items = group.getValue().stream()
                        .sorted(Comparator.comparing(AnalysisRequestItem::getUid))
                        .toList();
                for (AnalysisRequestItem item : items) {
                    try {
                        convergeModified(producerTemplate, item);
                    } catch (TerminalPoison poison) {
                        durablyFailPoison(poison.serviceRequestID(), poison.reason());
                    }
                }
                completed = new ModifiedCursor(group.getKey(), items.get(items.size() - 1).getUid());
                if (!initialMigration && group.getKey().isAfter(current.modified())) {
                    writeCursor(cursor, completed);
                }
            }
            if (initialMigration) {
                writeCursor(cursor, completed);
            }
            log.info(
                    "SENAITE_CURRENT_STATE_CONVERGENCE=PASS mode={} requests={} cursor={} uid={}",
                    initialMigration ? "initial" : "incremental",
                    candidates.size(),
                    completed.modified(),
                    completed.uid());
        } catch (JsonProcessingException e) {
            throw new EIPException("Unable to read SENAITE modified state", e);
        } catch (IOException e) {
            throw new EIPException("Unable to close SENAITE modified-state producer", e);
        }
    }

    private List<AnalysisRequestItem> collectModifiedCatalog(
            ProducerTemplate producerTemplate, Instant boundary, boolean initialMigration)
            throws JsonProcessingException {
        Map<String, AnalysisRequestItem> collected = new LinkedHashMap<>();
        int batchStart = 0;
        while (true) {
            SenaiteResponseWrapper<AnalysisRequestItem> page =
                    analysisRequestHandler.getModifiedAnalysisRequests(producerTemplate, batchStart);
            if (page == null) {
                throw new EIPException("SENAITE modified catalog response is absent");
            }
            List<AnalysisRequestItem> items = page.getItems() == null ? List.of() : page.getItems();
            boolean containsOlder = false;
            for (AnalysisRequestItem item : items) {
                Instant modified = modifiedInstant(item);
                collected.putIfAbsent(modified + "\t" + item.getUid(), item);
                containsOlder |= modified.isBefore(boundary);
            }
            if (items.isEmpty()
                    || (!initialMigration && containsOlder)
                    || (page.getPage() != null
                            && page.getPages() != null
                            && page.getPage() >= page.getPages())) {
                break;
            }
            if (page.getPageSize() == null || page.getPageSize() <= 0) {
                throw new EIPException("SENAITE modified catalog pagesize is absent or invalid");
            }
            batchStart += page.getPageSize();
        }
        return new ArrayList<>(collected.values());
    }

    private void convergeModified(ProducerTemplate producerTemplate, AnalysisRequestItem item)
            throws JsonProcessingException {
        if (item.getClientSampleID() == null || item.getClientSampleID().isBlank()) {
            throw new EIPException("SENAITE catalog item lacks the order identity required for durable isolation");
        }
        AnalysisRequestDTO analysisRequest =
                analysisRequestHandler.getAnalysisRequestByUID(producerTemplate, item.getUid());
        if (analysisRequest == null
                || !item.getUid().equals(analysisRequest.getUid())
                || analysisRequest.getClientSampleID() == null
                || !item.getClientSampleID().equals(analysisRequest.getClientSampleID())) {
            throw new TerminalPoison(item.getClientSampleID(), "missing_source_identity");
        }
        ServiceRequest serviceRequest = serviceRequestHandler.getServiceRequestByID(analysisRequest.getClientSampleID());
        if (serviceRequest == null || !analysisRequest.getClientSampleID().equals(serviceRequest.getIdPart())) {
            throw new TerminalPoison(item.getClientSampleID(), "missing_openmrs_request");
        }
        List<Task> tasks = taskHandler.getTasksByServiceRequestID(analysisRequest.getClientSampleID());
        if (tasks.isEmpty()) {
            throw new EIPException("OpenMRS Task is not yet available for SENAITE AnalysisRequest " + item.getUid());
        }
        if (tasks.size() > 1) {
            throw new TerminalPoison(item.getClientSampleID(), "ambiguous_task");
        }
        if (diagnosticReportHandler
                        .getDiagnosticReportsByServiceRequestID(analysisRequest.getClientSampleID())
                        .size()
                > 1) {
            throw new TerminalPoison(item.getClientSampleID(), "ambiguous_report");
        }
        processAnalysisRequest(producerTemplate, tasks.get(0), serviceRequest, analysisRequest);
    }

    private void durablyFailPoison(String serviceRequestID, String reason) {
        List<Task> tasks = taskHandler.getTasksByServiceRequestID(serviceRequestID);
        if (tasks.isEmpty()) {
            throw new EIPException("OpenMRS Task is not yet available for poison isolation");
        }
        for (Task task : tasks) {
            taskHandler.updateTask(taskHandler.markTaskFailed(task, reason), task.getIdPart());
        }
        log.error("SENAITE AnalysisRequest for ServiceRequest {} isolated as {}", serviceRequestID, reason);
    }

    private Instant modifiedInstant(AnalysisRequestItem item) {
        if (item == null || item.getUid() == null || item.getUid().isBlank() || item.getModified() == null) {
            throw new EIPException("SENAITE modified item identity is incomplete");
        }
        try {
            return Instant.parse(item.getModified());
        } catch (Exception e) {
            throw new EIPException("SENAITE modified timestamp is not an offset instant", e);
        }
    }

    private ModifiedCursor readCursor(Path cursor) {
        try {
            String[] values = Files.readString(cursor, StandardCharsets.UTF_8).trim().split("\\t", -1);
            if (values.length != 2 || values[1].isBlank()) {
                throw new IllegalArgumentException("invalid cursor shape");
            }
            return new ModifiedCursor(Instant.parse(values[0]), values[1]);
        } catch (Exception e) {
            throw new EIPException("SENAITE modified cursor is invalid", e);
        }
    }

    private void writeCursor(Path cursor, ModifiedCursor value) {
        Path temporary = cursor.resolveSibling(cursor.getFileName() + ".tmp");
        byte[] bytes = (value.modified() + "\t" + value.uid() + "\n").getBytes(StandardCharsets.UTF_8);
        try (FileChannel channel = FileChannel.open(
                temporary,
                StandardOpenOption.CREATE,
                StandardOpenOption.TRUNCATE_EXISTING,
                StandardOpenOption.WRITE)) {
            channel.write(ByteBuffer.wrap(bytes));
            channel.force(true);
        } catch (IOException e) {
            throw new EIPException("Unable to persist SENAITE modified cursor", e);
        }
        try {
            Files.move(temporary, cursor, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            try (FileChannel directory = FileChannel.open(cursor.getParent(), StandardOpenOption.READ)) {
                directory.force(true);
            }
        } catch (IOException e) {
            throw new EIPException("Unable to persist SENAITE modified cursor", e);
        }
    }

    private record ModifiedCursor(Instant modified, String uid) {}

    private static final class TerminalPoison extends EIPException {

        private final String serviceRequestID;

        private final String reason;

        private TerminalPoison(String serviceRequestID, String reason) {
            super(reason);
            this.serviceRequestID = serviceRequestID;
            this.reason = reason;
        }

        private String serviceRequestID() {
            return serviceRequestID;
        }

        private String reason() {
            return reason;
        }
    }

    private boolean isTerminal(Task task) {
        return task.getStatus() == Task.TaskStatus.COMPLETED
                || task.getStatus() == Task.TaskStatus.CANCELLED
                || task.getStatus() == Task.TaskStatus.REJECTED
                || task.getStatus() == Task.TaskStatus.FAILED;
    }

    private void processTask(ProducerTemplate producerTemplate, Task task) throws JsonProcessingException {
        String serviceRequestUuid = task.getBasedOn().get(0).getReferenceElement().getIdPart();
        ServiceRequest serviceRequest = serviceRequestHandler.getServiceRequestByID(serviceRequestUuid);
        if (serviceRequest.getStatus() == ServiceRequest.ServiceRequestStatus.REVOKED) {
            taskHandler.updateTask(taskHandler.markTaskRejected(task), task.getIdPart());
            return;
        }

        String serviceRequestSubjectID = serviceRequest.getSubject().getReferenceElement().getIdPart();
        AnalysisRequestDTO analysisRequestDTO = analysisRequestHandler.getAnalysisRequestByClientIDAndClientSampleID(
                producerTemplate, serviceRequestSubjectID, serviceRequestUuid);
        if (!analysisRequestHandler.doesAnalysisRequestExists(analysisRequestDTO)) {
            return;
        }

        processAnalysisRequest(producerTemplate, task, serviceRequest, analysisRequestDTO);
    }

    private void processAnalysisRequest(
            ProducerTemplate producerTemplate,
            Task task,
            ServiceRequest serviceRequest,
            AnalysisRequestDTO analysisRequestDTO)
            throws JsonProcessingException {
        Analyses[] analyses = analysisRequestDTO.getAnalyses();
        String analysisRequestTaskStatus = getTaskStatusCorrespondingToAnalysisRequestStatus(analysisRequestDTO);
        org.hl7.fhir.r4.model.DiagnosticReport report = null;
        boolean published = analysisRequestTaskStatus != null
                && analysisRequestTaskStatus.equalsIgnoreCase("completed");
        boolean postPublicationCancellation;
        try {
            postPublicationCancellation = diagnosticReportHandler.isPostPublicationCancellation(analysisRequestDTO);
        } catch (EIPException e) {
            postPublicationCancellation = false;
            if (published || "invalid".equals(analysisRequestDTO.getReviewState())) {
                throw new TerminalPoison(serviceRequest.getIdPart(), "contradictory_workflow");
            }
        }
        if (published || postPublicationCancellation) {
            Map<String, Object> returnedDocument =
                    selectReturnedDocument(producerTemplate, serviceRequest, analysisRequestDTO);
            report = createResultsInOpenMRS(
                    producerTemplate, serviceRequest, analyses, analysisRequestDTO, returnedDocument);
        } else {
            log.debug("TaskProcessor: Nothing to update for task {} with status {}", task.getIdPart(), task.getStatus());
        }
        Task taskUpdate = task;
        boolean taskChanged = false;
        if (report != null) {
            taskUpdate = taskHandler.withDiagnosticReportOutput(taskUpdate, serviceRequest.getCode(), report.getIdPart());
            if (report.getStatus() != org.hl7.fhir.r4.model.DiagnosticReport.DiagnosticReportStatus.CANCELLED) {
                taskUpdate = taskHandler.withPerformerPending(taskUpdate, !report.hasPerformer());
            }
            taskChanged = true;
        }
        if (analysisRequestTaskStatus != null
                && !analysisRequestTaskStatus.equalsIgnoreCase(taskUpdate.getStatus().toString())) {
            taskUpdate = taskHandler.updateTaskStatus(taskUpdate, analysisRequestTaskStatus);
            taskChanged = true;
        }
        if (taskChanged) {
            Task updatedTask = taskHandler.updateTask(taskUpdate, task.getIdPart());
            log.debug("TaskProcessor: Updated Task {} with status {}", updatedTask.getIdPart(), updatedTask.getStatus());
        }
    }

    private String getTaskStatusCorrespondingToAnalysisRequestStatus(AnalysisRequestDTO analysisRequestDTO) {
        String analysisRequestStatus = analysisRequestDTO.getReviewState();
        if (analysisRequestStatus.equalsIgnoreCase("sample_due")) {
            return "requested";
        } else if (analysisRequestStatus.equalsIgnoreCase("sample_received")) {
            return "accepted";
        } else if (analysisRequestStatus.equalsIgnoreCase("dispatched")) {
            return "in-progress";
        } else if (analysisRequestStatus.equalsIgnoreCase("published")) {
            return "completed";
        } else if (analysisRequestStatus.equalsIgnoreCase("cancelled")) {
            return "cancelled";
        } else if (analysisRequestStatus.equalsIgnoreCase("rejected")) {
            return "rejected";
        }
        return null;
    }

    private org.hl7.fhir.r4.model.DiagnosticReport createResultsInOpenMRS(
            ProducerTemplate producerTemplate,
            ServiceRequest serviceRequest,
            Analyses[] analyses,
            AnalysisRequestDTO analysisRequest,
            Map<String, Object> returnedDocument)
            throws JsonProcessingException {
        String subjectID = serviceRequest.getSubject().getReferenceElement().getIdPart();
        Date orderStartDate = serviceRequest != null && serviceRequest.hasOccurrencePeriod() && serviceRequest.getOccurrencePeriod().hasStart()
                ? serviceRequest.getOccurrencePeriod().getStart()
                : (serviceRequest != null && serviceRequest.hasOccurrenceDateTimeType() && serviceRequest.getOccurrenceDateTimeType().hasValue()
                        ? serviceRequest.getOccurrenceDateTimeType().getValue()
                        : null);
        Encounter resultEncounter = encounterHandler.getEncounterByTypeAndSubjectAndStartDate(
                resultEncounterTypeUUID,
                subjectID,
                orderStartDate);
        if (hasSameStartDate(resultEncounter, serviceRequest)) {
            // Result Encounter exists
            log.debug("TaskProcessor: LabResults Encounter exists with ID {}", resultEncounter.getIdPart());
            return saveObservationAndDiagnosticReport(
                    producerTemplate, serviceRequest, analyses, resultEncounter, analysisRequest, returnedDocument);
        } else {
            // Result Encounter does not exist, create a new one
            log.debug("TaskProcessor: LabResults Encounter does not exist, creating a new one");
            String encounterID = serviceRequest.getEncounter().getReferenceElement().getIdPart();
            // Fetch the order encounter using the encounter ID from the service request
            log.debug("TaskProcessor: Fetching order encounter with ID {}", encounterID);
            Encounter orderEncounter = encounterHandler.getEncounterByEncounterID(encounterID);
            Encounter savedResultEncounter =
                    encounterHandler.sendEncounter(encounterHandler.buildLabResultEncounter(orderEncounter, serviceRequest));
            return saveObservationAndDiagnosticReport(
                    producerTemplate,
                    serviceRequest,
                    analyses,
                    savedResultEncounter,
                    analysisRequest,
                    returnedDocument);
        }
    }

    /**
     * Checks if the start date of the encounter matches the start date of the service request.
     *
     * @param encounter      The encounter to check.
     * @param serviceRequest The service request to check against.
     * @return true if both dates match, false otherwise.
     */
    private boolean hasSameStartDate(Encounter encounter, ServiceRequest serviceRequest) {
        if (encounter == null || !encounter.hasPeriod() || !encounter.getPeriod().hasStart() || serviceRequest == null) {
            return false;
        }
        Date encounterStart = encounter.getPeriod().getStart();
        if (serviceRequest.hasOccurrencePeriod() && serviceRequest.getOccurrencePeriod().hasStart()) {
            return encounterStart.getTime() == serviceRequest.getOccurrencePeriod().getStart().getTime();
        }
        if (serviceRequest.hasOccurrenceDateTimeType() && serviceRequest.getOccurrenceDateTimeType().hasValue()) {
            return encounterStart.getTime() == serviceRequest.getOccurrenceDateTimeType().getValue().getTime();
        }
        return false;
    }

    private org.hl7.fhir.r4.model.DiagnosticReport saveObservationAndDiagnosticReport(
            ProducerTemplate producerTemplate,
            ServiceRequest serviceRequest,
            Analyses[] analyses,
            Encounter savedResultEncounter,
            AnalysisRequestDTO analysisRequest,
            Map<String, Object> returnedDocument)
            throws JsonProcessingException {
        String datePublished = analysisRequest.getDatePublished();
        String subjectID = serviceRequest.getSubject().getReferenceElement().getIdPart();
        ArrayList<String> observationUuids = new ArrayList<>();

        ArrayList<AnalysesDTO> analysesDTOs = new ArrayList<>();
        for (Analyses analysis : analyses) {
            AnalysesDTO resultAnalysesDTO =
                    analysesHandler.getAnalysesByAnalysesApiUrl(producerTemplate, analysis.getAnalysesApiUrl());
            analysesDTOs.add(resultAnalysesDTO);
        }

        if (Boolean.parseBoolean(runWithBahmniEmr)) {
            Observation savedObservation = observationHandler.getObservationByCodeSubjectEncounterAndDate(
                    bahmniResultsHandler.getServiceRequestCodingIdentifier(serviceRequest),
                    subjectID,
                    savedResultEncounter.getIdPart(),
                    datePublished);
            if (!observationHandler.doesObservationExists(savedObservation)) {
                // Create Bahmni result Observation
                savedObservation = bahmniResultsHandler.buildAndSendBahmniResultObservation(
                        producerTemplate, savedResultEncounter, serviceRequest, analysesDTOs, datePublished);
            }
            observationUuids.add(savedObservation.getIdPart());
            return null;
        } else {
            for (AnalysesDTO resultAnalysesDTO : analysesDTOs) {

                String analysesDescription = resultAnalysesDTO.getDescription();
                String conceptUuid = analysesDescription.substring(
                        analysesDescription.lastIndexOf("(") + 1, analysesDescription.lastIndexOf(")"));

                Observation savedObservation = observationHandler.getObservationByCodeSubjectEncounterAndOrder(
                        conceptUuid,
                        subjectID,
                        savedResultEncounter.getIdPart(),
                        serviceRequest.getIdPart());
                Observation currentObservation = observationHandler.buildResultObservation(
                        savedResultEncounter,
                        serviceRequest,
                        conceptUuid,
                        resultAnalysesDTO.getResult(),
                        resultAnalysesDTO.getResultCaptureDate());
                if (!observationHandler.doesObservationExists(savedObservation)) {
                    try {
                        savedObservation = observationHandler.getLegacyObservationByNativeFacts(
                                conceptUuid,
                                subjectID,
                                savedResultEncounter.getIdPart(),
                                resultAnalysesDTO.getResultCaptureDate(),
                                resultAnalysesDTO.getResult());
                    } catch (EIPException e) {
                        throw new TerminalPoison(serviceRequest.getIdPart(), "ambiguous_result");
                    }
                }
                if (observationHandler.doesObservationExists(savedObservation)) {
                    currentObservation.setId(savedObservation.getIdElement());
                }
                savedObservation = observationHandler.sendObservation(currentObservation);
                observationUuids.add(savedObservation.getIdPart());
            }

            if (returnedDocument != null) {
                Observation documentObservation;
                try {
                    documentObservation = observationHandler.convergeReturnedDocument(
                            (byte[]) returnedDocument.get("bytes"),
                            (String) returnedDocument.get("contentType"),
                            (String) returnedDocument.get("filename"),
                            serviceRequest,
                            savedResultEncounter);
                } catch (IllegalStateException e) {
                    throw new TerminalPoison(serviceRequest.getIdPart(), "ambiguous_document");
                } catch (IllegalArgumentException e) {
                    throw new TerminalPoison(serviceRequest.getIdPart(), "missing_document");
                }
                observationUuids.add(documentObservation.getIdPart());
            }

            org.hl7.fhir.r4.model.DiagnosticReport existingReport =
                    diagnosticReportHandler.getDiagnosticReportByServiceRequestID(serviceRequest.getIdPart());
            org.hl7.fhir.r4.model.DiagnosticReport currentReport = diagnosticReportHandler.buildDiagnosticReport(
                    observationUuids, serviceRequest, savedResultEncounter.getIdPart());
            if (existingReport == null) {
                try {
                    existingReport = diagnosticReportHandler.getLegacyDiagnosticReport(currentReport);
                } catch (EIPException e) {
                    throw new TerminalPoison(serviceRequest.getIdPart(), "ambiguous_report");
                }
            }
            if (existingReport != null) {
                currentReport.setId(existingReport.getIdElement());
            }
            try {
                currentReport = diagnosticReportHandler.applySenaiteLifecycle(
                        currentReport, existingReport, analysisRequest);
            } catch (EIPException e) {
                throw new TerminalPoison(serviceRequest.getIdPart(), "contradictory_workflow");
            }
            if (currentReport.getStatus()
                    != org.hl7.fhir.r4.model.DiagnosticReport.DiagnosticReportStatus.CANCELLED) {
                org.hl7.fhir.r4.model.Reference performer =
                        diagnosticReportHandler.resolveVerifierPerformer(analysisRequest);
                currentReport.setPerformer(performer == null ? List.of() : List.of(performer));
            }
            return diagnosticReportHandler.sendDiagnosticReport(currentReport);
        }
    }

    private Map<String, Object> selectReturnedDocument(
            ProducerTemplate producerTemplate,
            ServiceRequest serviceRequest,
            AnalysisRequestDTO analysisRequest)
            throws JsonProcessingException {
        if (analysisRequest.getOperatingOrganization() == null
                || analysisRequest.getOperatingOrganization().isBlank()) {
            return null;
        }
        List<Map<String, Object>> typed = new ArrayList<>();
        List<Map<String, Object>> references =
                analysisRequest.getAttachments() == null ? List.of() : analysisRequest.getAttachments();
        for (Map<String, Object> reference : references) {
            String attachmentUID = stringValue(reference == null ? null : reference.get("uid"));
            if (attachmentUID == null) {
                throw new TerminalPoison(serviceRequest.getIdPart(), "missing_document");
            }
            Map<String, Object> attachment;
            try {
                attachment = analysisRequestHandler.getAttachmentByUID(producerTemplate, attachmentUID);
            } catch (IllegalStateException e) {
                throw new TerminalPoison(serviceRequest.getIdPart(), "ambiguous_document");
            }
            if (attachment == null) {
                throw new TerminalPoison(serviceRequest.getIdPart(), "missing_document");
            }
            if (EXTERNAL_LABORATORY_REPORT_TYPE.equals(referenceUid(attachment.get("AttachmentType")))) {
                typed.add(attachment);
            }
        }
        if (typed.isEmpty()) {
            throw new TerminalPoison(serviceRequest.getIdPart(), "missing_document");
        }
        if (typed.size() > 1) {
            throw new TerminalPoison(serviceRequest.getIdPart(), "ambiguous_document");
        }
        Object fileValue = typed.get(0).get("AttachmentFile");
        if (!(fileValue instanceof Map<?, ?>)) {
            throw new TerminalPoison(serviceRequest.getIdPart(), "missing_document");
        }
        Map<?, ?> file = (Map<?, ?>) fileValue;
        String contentType = stringValue(file.get("content_type"));
        String filename = stringValue(file.get("filename"));
        String data = stringValue(file.get("data"));
        if (contentType == null
                || filename == null
                || data == null
                || contentType.contains("\r")
                || contentType.contains("\n")
                || filename.contains("\r")
                || filename.contains("\n")
                || filename.contains("\"")) {
            throw new TerminalPoison(serviceRequest.getIdPart(), "missing_document");
        }
        byte[] bytes;
        try {
            bytes = Base64.getMimeDecoder().decode(data);
        } catch (IllegalArgumentException e) {
            throw new TerminalPoison(serviceRequest.getIdPart(), "missing_document");
        }
        if (bytes.length == 0) {
            throw new TerminalPoison(serviceRequest.getIdPart(), "missing_document");
        }
        return Map.of("bytes", bytes, "contentType", contentType, "filename", filename);
    }

    private String referenceUid(Object reference) {
        if (reference instanceof Map<?, ?>) {
            return stringValue(((Map<?, ?>) reference).get("uid"));
        }
        return stringValue(reference);
    }

    private String stringValue(Object value) {
        if (!(value instanceof String) || ((String) value).isBlank()) {
            return null;
        }
        return (String) value;
    }
}
