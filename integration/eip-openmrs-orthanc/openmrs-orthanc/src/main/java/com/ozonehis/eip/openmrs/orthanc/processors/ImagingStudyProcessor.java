/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.orthanc.processors;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.ozonehis.eip.openmrs.orthanc.Constants;
import com.ozonehis.eip.openmrs.orthanc.handlers.openmrs.OpenmrsAttachmentHandler;
import com.ozonehis.eip.openmrs.orthanc.handlers.openmrs.OpenmrsObsHandler;
import com.ozonehis.eip.openmrs.orthanc.handlers.openmrs.OpenmrsOrderHandler;
import com.ozonehis.eip.openmrs.orthanc.handlers.openmrs.OpenmrsPatientHandler;
import com.ozonehis.eip.openmrs.orthanc.handlers.orthanc.OrthancImagingStudyHandler;
import com.ozonehis.eip.openmrs.orthanc.models.imagingStudy.Study;
import com.ozonehis.eip.openmrs.orthanc.models.obs.Attachment;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.List;
import lombok.Getter;
import lombok.Setter;
import lombok.extern.slf4j.Slf4j;
import org.apache.camel.Exchange;
import org.apache.camel.Processor;
import org.apache.camel.ProducerTemplate;
import org.apache.camel.support.DefaultExchange;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.Coding;
import org.hl7.fhir.r4.model.Identifier;
import org.hl7.fhir.r4.model.Patient;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.openmrs.eip.EIPException;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Slf4j
@Setter
@Getter
@Component
public class ImagingStudyProcessor implements Processor {

    private static final String ORTHANC_RENDERED_IMAGE_ENDPOINT = "%s/instances/%s/rendered";

    private static final int CURSOR_FORMAT_VERSION = 1;

    private static final String CURSOR_FILE_NAME = ".orthanc-changes-cursor";

    private final ObjectMapper objectMapper = new ObjectMapper();

    @Value("${orthanc.baseUrl}")
    private String orthancBaseUrl;

    @Value("${debezium.offsetFilename}")
    private String debeziumOffsetFilename;

    @Autowired
    private OpenmrsPatientHandler openmrsPatientHandler;

    @Autowired
    private OpenmrsAttachmentHandler openmrsAttachmentHandler;

    @Autowired
    private OrthancImagingStudyHandler orthancImagingStudyHandler;

    @Autowired
    private OpenmrsObsHandler openmrsObsHandler;

    @Autowired
    private OpenmrsOrderHandler openmrsOrderHandler;

    @Autowired
    private ServiceRequestProcessor serviceRequestProcessor;

    private boolean initialized;

    private String serverId;

    private long committedSequence;

    public synchronized void preparePoll(Exchange exchange) {
        try (ProducerTemplate producerTemplate = exchange.getContext().createProducerTemplate()) {
            if (!initialized) {
                initialize(exchange, producerTemplate);
            }
            exchange.getMessage().setHeader(Constants.HEADER_CHANGES_SINCE, committedSequence);
        } catch (Exception e) {
            throw asEipException("Orthanc changes initialization failed", e);
        }
    }

    @Override
    public synchronized void process(Exchange exchange) {
        try (ProducerTemplate producerTemplate = exchange.getContext().createProducerTemplate()) {
            JsonNode page = objectMapper.readTree(exchange.getMessage().getBody(String.class));
            JsonNode changes = page.path("Changes");
            if (!changes.isArray() || !page.path("Last").canConvertToLong()) {
                throw new EIPException("Orthanc changes response is invalid");
            }

            long expected = committedSequence + 1;
            for (JsonNode change : changes) {
                if (!change.path("Seq").canConvertToLong()) {
                    throw new EIPException("Orthanc change sequence is invalid");
                }
                long sequence = change.path("Seq").asLong();
                if (sequence <= committedSequence) {
                    continue;
                }
                if (sequence != expected) {
                    reconcileAndSeed(exchange, producerTemplate, "history_gap");
                    return;
                }
                processChange(producerTemplate, change, sequence);
                commitCursor(sequence);
                expected = sequence + 1;
            }

            long pageLast = page.path("Last").asLong();
            if (changes.isEmpty() && pageLast > committedSequence) {
                reconcileAndSeed(exchange, producerTemplate, "history_gap");
            }
        } catch (Exception e) {
            throw asEipException("Orthanc changes processing failed", e);
        }
    }

    public void processStudy(ProducerTemplate producerTemplate, String studyId, long sequence) throws IOException {
        Study study = orthancImagingStudyHandler.getStudy(studyId);
        if (study == null) {
            log.info("Orthanc change classified resourceId={} sequence={} reason=study_absent", studyId, sequence);
            return;
        }
        if (!study.isStable()) {
            throw new EIPException("Orthanc study is not stable resourceId=" + studyId + " sequence=" + sequence);
        }

        String accession = requiredStudyValue(
                study.getImagingStudyMainDicomTags() == null
                        ? null
                        : study.getImagingStudyMainDicomTags().getAccessionNumber(),
                studyId,
                sequence,
                "missing_accession");
        String patientIdentifier = requiredStudyValue(
                study.getPatientMainDicomTags() == null
                        ? null
                        : study.getPatientMainDicomTags().getPatientID(),
                studyId,
                sequence,
                "missing_patient_id");
        String studyUid = requiredStudyValue(
                study.getImagingStudyMainDicomTags() == null
                        ? null
                        : study.getImagingStudyMainDicomTags().getStudyInstanceUID(),
                studyId,
                sequence,
                "missing_study_uid");
        if (accession == null || patientIdentifier == null || studyUid == null) {
            return;
        }

        ServiceRequest order = openmrsOrderHandler.getActiveImagingOrderByOrderNumber(accession);
        if (order == null || !accession.equals(solePlac(order))) {
            log.info("Orthanc change classified resourceId={} sequence={} reason=order_mismatch", studyId, sequence);
            return;
        }
        String orderUuid = order.getIdElement().getIdPart();
        String orderPatientUuid = order.getSubject().getReferenceElement().getIdPart();
        if (orderUuid == null || orderUuid.isBlank() || orderPatientUuid == null || orderPatientUuid.isBlank()) {
            log.info(
                    "Orthanc change classified resourceId={} sequence={} reason=order_subject_missing",
                    studyId,
                    sequence);
            return;
        }

        Patient patient = openmrsPatientHandler.getPatientByOfficialIdentifier(patientIdentifier);
        if (patient == null || !orderPatientUuid.equals(patient.getIdElement().getIdPart())) {
            log.info("Orthanc change classified resourceId={} sequence={} reason=patient_mismatch", studyId, sequence);
            return;
        }

        List<Attachment> attachments = openmrsObsHandler.getAttachments(orderPatientUuid);
        AttachmentState attachmentState = classifyAttachments(attachments, orderUuid, studyUid);
        if (attachmentState == AttachmentState.CONFLICT) {
            throw new EIPException(
                    "OpenMRS imaging attachment conflict orderUuid=" + orderUuid + " sequence=" + sequence);
        }
        if (attachmentState == AttachmentState.LEGACY_EXACT) {
            log.info(
                    "Orthanc change classified orderUuid={} resourceId={} sequence={} reason=legacy_exact_match",
                    orderUuid,
                    studyId,
                    sequence);
            return;
        }
        if (attachmentState == AttachmentState.EXACT) {
            orthancImagingStudyHandler.deleteWorklistIfPresent(orderUuid);
            log.info(
                    "Orthanc change converged orderUuid={} resourceId={} sequence={} reason=attachment_present",
                    orderUuid,
                    studyId,
                    sequence);
            return;
        }

        JsonNode worklist = orthancImagingStudyHandler.getWorklistTags(orderUuid);
        if (!matchesWorklist(worklist, accession, patientIdentifier, studyUid)) {
            log.info(
                    "Orthanc change classified orderUuid={} resourceId={} sequence={} reason=worklist_mismatch",
                    orderUuid,
                    studyId,
                    sequence);
            return;
        }

        String instanceId = orthancImagingStudyHandler.getPreviewInstanceId(study);
        byte[] preview = orthancImagingStudyHandler.fetchStudyBinaryData(buildStudyImageUrl(instanceId));
        openmrsAttachmentHandler.saveAttachment(preview, orderPatientUuid, orderUuid, studyUid);

        AttachmentState readback = classifyAttachments(
                openmrsObsHandler.getAttachments(orderPatientUuid),
                orderUuid,
                studyUid);
        if (readback != AttachmentState.EXACT) {
            throw new EIPException(
                    "OpenMRS imaging attachment readback mismatch orderUuid=" + orderUuid + " sequence=" + sequence);
        }
        orthancImagingStudyHandler.deleteWorklistAndVerifyAbsent(orderUuid);
        log.info(
                "Orthanc change converged orderUuid={} resourceId={} sequence={} reason=attachment_created",
                orderUuid,
                studyId,
                sequence);
    }

    boolean requiresReconciliation(String cursorJson, String currentServerId, long currentTail) {
        if (cursorJson == null || cursorJson.isBlank()) {
            return true;
        }
        try {
            JsonNode cursor = objectMapper.readTree(cursorJson);
            return cursor.path("version").asInt(-1) != CURSOR_FORMAT_VERSION
                    || !currentServerId.equals(cursor.path("serverId").asText())
                    || !cursor.path("sequence").canConvertToLong()
                    || cursor.path("sequence").asLong() < 0
                    || cursor.path("sequence").asLong() > currentTail;
        } catch (IOException e) {
            return true;
        }
    }

    private void initialize(Exchange exchange, ProducerTemplate producerTemplate) throws IOException {
        String capturedServerId = orthancImagingStudyHandler.getDatabaseServerIdentifier();
        long capturedTail = orthancImagingStudyHandler.getLastChangeSequence();
        String cursorJson = readCursor();
        boolean invalid = requiresReconciliation(cursorJson, capturedServerId, capturedTail);
        serverId = capturedServerId;
        reconcileCurrentState(exchange, producerTemplate, capturedTail);
        verifyCapture(capturedServerId, capturedTail);
        commitCursor(capturedTail);
        log.info(
                "Orthanc cursor seeded sequence={} reason={}",
                capturedTail,
                invalid ? "current_state_reconciliation" : "startup_current_state");
        initialized = true;
    }

    private void reconcileAndSeed(Exchange exchange, ProducerTemplate producerTemplate, String reason)
            throws IOException {
        String capturedServerId = orthancImagingStudyHandler.getDatabaseServerIdentifier();
        if (!serverId.equals(capturedServerId)) {
            throw new EIPException("Orthanc database identity changed during recovery");
        }
        long capturedTail = orthancImagingStudyHandler.getLastChangeSequence();
        reconcileCurrentState(exchange, producerTemplate, capturedTail);
        verifyCapture(capturedServerId, capturedTail);
        commitCursor(capturedTail);
        log.info("Orthanc cursor seeded sequence={} reason={}", capturedTail, reason);
    }

    private void reconcileCurrentState(Exchange exchange, ProducerTemplate producerTemplate, long capturedTail) {
        List<Bundle> activeOrders = openmrsOrderHandler.getActiveImagingOrders(producerTemplate);
        for (Bundle bundle : activeOrders) {
            Exchange request = new DefaultExchange(exchange.getContext());
            request.getMessage().setHeader(
                    org.openmrs.eip.fhir.Constants.HEADER_ORDER_TYPE_UUID,
                    org.openmrs.eip.fhir.Constants.IMAGING_ORDER_TYPE_UUID);
            request.getMessage().setHeader(org.openmrs.eip.fhir.Constants.HEADER_FHIR_EVENT_TYPE, "u");
            request.getMessage().setBody(bundle);
            serviceRequestProcessor.process(request);
        }

        for (String worklistId : orthancImagingStudyHandler.getWorklistIds()) {
            JsonNode tags = orthancImagingStudyHandler.getWorklistTags(worklistId);
            String accession = tags == null ? "" : tags.path("AccessionNumber").asText();
            if (accession.isBlank()) {
                log.info("Orthanc worklist retained resourceId={} reason=unresolved_owner", worklistId);
                continue;
            }
            ServiceRequest request = openmrsOrderHandler.getImagingOrderByOrderNumber(accession);
            if (request != null
                    && (request.getStatus() != ServiceRequest.ServiceRequestStatus.ACTIVE
                            || request.getIntent() != ServiceRequest.ServiceRequestIntent.ORDER)) {
                orthancImagingStudyHandler.deleteWorklistAndVerifyAbsent(worklistId);
                log.info("Orthanc worklist reconciled resourceId={} reason=inactive_imaging_order", worklistId);
            }
        }

        List<String> studyIds = orthancImagingStudyHandler.getStudyIds();
        for (String studyId : studyIds) {
            try {
                processStudy(producerTemplate, studyId, capturedTail);
            } catch (IOException e) {
                throw new EIPException("Unable to reconcile current Orthanc study " + studyId + ": " + e.getMessage());
            }
        }
        log.info(
                "ORTHANC_CURRENT_STATE_CONVERGENCE=PASS activeOrders={} studies={}",
                activeOrders.size(),
                studyIds.size());
    }

    private void verifyCapture(String capturedServerId, long capturedTail) {
        String currentServerId = orthancImagingStudyHandler.getDatabaseServerIdentifier();
        long currentTail = orthancImagingStudyHandler.getLastChangeSequence();
        if (!capturedServerId.equals(currentServerId)) {
            throw new EIPException("Orthanc database identity changed during current-state reconciliation");
        }
        if (currentTail < capturedTail) {
            throw new EIPException("Orthanc change tail regressed during current-state reconciliation");
        }
    }

    private void processChange(ProducerTemplate producerTemplate, JsonNode change, long sequence) throws IOException {
        String changeType = change.path("ChangeType").asText();
        String resourceType = change.path("ResourceType").asText();
        String resourceId = change.path("ID").asText();
        if (resourceId.isBlank()) {
            log.info("Orthanc change classified sequence={} reason=non_resource_event", sequence);
            return;
        }
        if (("NewStudy".equals(changeType)
                        || "StableStudy".equals(changeType)
                        || "ModifiedStudy".equals(changeType))
                && "Study".equals(resourceType)) {
            processStudy(producerTemplate, resourceId, sequence);
            return;
        }
        if ("NewInstance".equals(changeType) && "Instance".equals(resourceType)) {
            String studyId = orthancImagingStudyHandler.getParentStudyId(resourceId);
            if (studyId == null) {
                log.info(
                        "Orthanc change classified resourceId={} sequence={} reason=instance_absent",
                        resourceId,
                        sequence);
                return;
            }
            processStudy(producerTemplate, studyId, sequence);
            return;
        }
        log.info(
                "Orthanc change classified resourceId={} sequence={} reason=irrelevant_change",
                resourceId,
                sequence);
    }

    private String requiredStudyValue(String value, String studyId, long sequence, String reason) {
        if (value == null || value.isBlank()) {
            log.info("Orthanc change classified resourceId={} sequence={} reason={}", studyId, sequence, reason);
            return null;
        }
        return value;
    }

    private String solePlac(ServiceRequest order) {
        List<String> values = order.getIdentifier().stream()
                .filter(this::isPlac)
                .filter(Identifier::hasValue)
                .map(Identifier::getValue)
                .filter(value -> !value.isBlank())
                .toList();
        return values.size() == 1 ? values.get(0) : null;
    }

    private boolean isPlac(Identifier identifier) {
        return identifier.getType().getCoding().stream().map(Coding::getCode).anyMatch("PLAC"::equals);
    }

    private boolean matchesWorklist(JsonNode tags, String accession, String patientId, String studyUid) {
        return tags != null
                && accession.equals(tags.path("AccessionNumber").asText())
                && patientId.equals(tags.path("PatientID").asText())
                && studyUid.equals(tags.path("StudyInstanceUID").asText());
    }

    private AttachmentState classifyAttachments(List<Attachment> attachments, String orderUuid, String studyUid) {
        String viewerCaption = openmrsAttachmentHandler.viewerCaption(studyUid);
        int exact = 0;
        int legacy = 0;
        boolean conflict = false;
        for (Attachment attachment : attachments) {
            String caption = attachment.getComment();
            String linkedOrder = attachment.getOrder() == null
                    ? null
                    : attachment.getOrder().path("uuid").asText(null);
            boolean exactStudy = viewerCaption.equals(caption);
            if (exactStudy && orderUuid.equals(linkedOrder)) {
                exact++;
            } else if (exactStudy && (linkedOrder == null || linkedOrder.isBlank())) {
                legacy++;
            } else if (exactStudy || orderUuid.equals(linkedOrder)) {
                conflict = true;
            }
        }
        if (conflict || exact > 1 || legacy > 1 || (exact == 1 && legacy == 1)) {
            return AttachmentState.CONFLICT;
        }
        if (exact == 1) {
            return AttachmentState.EXACT;
        }
        return legacy == 1 ? AttachmentState.LEGACY_EXACT : AttachmentState.NONE;
    }

    private String buildStudyImageUrl(String instanceId) {
        String base = orthancBaseUrl.endsWith("/")
                ? orthancBaseUrl.substring(0, orthancBaseUrl.length() - 1)
                : orthancBaseUrl;
        return String.format(ORTHANC_RENDERED_IMAGE_ENDPOINT, base, instanceId);
    }

    private String readCursor() throws IOException {
        Path path = cursorPath();
        return Files.exists(path) ? Files.readString(path, StandardCharsets.UTF_8) : null;
    }

    private void commitCursor(long sequence) throws IOException {
        ObjectNode cursor = objectMapper.createObjectNode();
        cursor.put("version", CURSOR_FORMAT_VERSION);
        cursor.put("serverId", serverId);
        cursor.put("sequence", sequence);
        byte[] bytes = objectMapper.writeValueAsBytes(cursor);

        Path target = cursorPath();
        Path parent = target.getParent();
        Files.createDirectories(parent);
        Path temporary = Files.createTempFile(parent, CURSOR_FILE_NAME + ".", ".tmp");
        try {
            try (FileChannel channel = FileChannel.open(
                    temporary, StandardOpenOption.WRITE, StandardOpenOption.TRUNCATE_EXISTING)) {
                ByteBuffer buffer = ByteBuffer.wrap(bytes);
                while (buffer.hasRemaining()) {
                    channel.write(buffer);
                }
                channel.force(true);
            }
            Files.move(
                    temporary,
                    target,
                    StandardCopyOption.ATOMIC_MOVE,
                    StandardCopyOption.REPLACE_EXISTING);
            try (FileChannel directory = FileChannel.open(parent, StandardOpenOption.READ)) {
                directory.force(true);
            }
        } finally {
            Files.deleteIfExists(temporary);
        }
        committedSequence = sequence;
    }

    private Path cursorPath() {
        Path offset = Path.of(debeziumOffsetFilename).toAbsolutePath();
        Path parent = offset.getParent();
        if (parent == null) {
            throw new EIPException("Debezium offset path has no persistent parent");
        }
        return parent.resolve(CURSOR_FILE_NAME);
    }

    private EIPException asEipException(String message, Exception cause) {
        if (cause instanceof EIPException eipException) {
            return eipException;
        }
        return new EIPException(message + ": " + cause.getMessage());
    }

    private enum AttachmentState {
        NONE,
        EXACT,
        LEGACY_EXACT,
        CONFLICT
    }
}
