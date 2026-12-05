/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.orthanc.processors;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.ozonehis.eip.openmrs.orthanc.handlers.orthanc.OrthancImagingStudyHandler;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.List;
import lombok.Setter;
import lombok.extern.slf4j.Slf4j;
import org.apache.camel.Exchange;
import org.apache.camel.Processor;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.CodeType;
import org.hl7.fhir.r4.model.Extension;
import org.hl7.fhir.r4.model.HumanName;
import org.hl7.fhir.r4.model.Identifier;
import org.hl7.fhir.r4.model.Patient;
import org.hl7.fhir.r4.model.Period;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.Resource;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.fhir.Constants;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Slf4j
@Setter
@Component
public class ServiceRequestProcessor implements Processor {

    private static final String FULFILLMENT_EXTENSION =
            "https://sekmet-his.org/fhir/StructureDefinition/service-fulfillment";

    private static final DateTimeFormatter DICOM_DATE = DateTimeFormatter.ofPattern("yyyyMMdd");

    private static final DateTimeFormatter DICOM_TIME = DateTimeFormatter.ofPattern("HHmmss");

    private static final ZoneId HOSPITAL_ZONE = ZoneId.of("Africa/Cairo");

    private final ObjectMapper objectMapper = new ObjectMapper();

    @Value("${eip.imaging.modality:}")
    private String modality;

    @Value("${eip.imaging.stationAet:}")
    private String stationAet;

    @Autowired
    private OrthancImagingStudyHandler orthancImagingStudyHandler;

    @Override
    public void process(Exchange exchange) {
        String orderTypeUuid = exchange.getMessage().getHeader(Constants.HEADER_ORDER_TYPE_UUID, String.class);
        if (orderTypeUuid == null || orderTypeUuid.isBlank()) {
            throw new EIPException("ServiceRequest order type UUID is required");
        }
        Object body = exchange.getMessage().getBody();
        if (!(body instanceof Bundle bundle)) {
            throw new EIPException("Imaging ServiceRequest processor requires a Bundle");
        }
        if (!Constants.IMAGING_ORDER_TYPE_UUID.equals(orderTypeUuid)) {
            log.info("Imaging worklist no-effect reason=non_imaging_order");
            return;
        }

        String eventType = exchange.getMessage().getHeader(Constants.HEADER_FHIR_EVENT_TYPE, String.class);

        Patient patient = uniqueResource(bundle, Patient.class, "Patient");
        ServiceRequest request = uniqueResource(bundle, ServiceRequest.class, "ServiceRequest");
        String orderUuid = request.getIdElement().getIdPart();
        if (orderUuid == null || orderUuid.isBlank()) {
            throw new EIPException("Imaging ServiceRequest UUID is required");
        }
        String supersededOrderUuid = supersededOrderUuid(request, orderUuid);
        if ("d".equals(eventType)
                || request.getStatus() != ServiceRequest.ServiceRequestStatus.ACTIVE
                || request.getIntent() != ServiceRequest.ServiceRequestIntent.ORDER) {
            orthancImagingStudyHandler.deleteWorklistIfPresent(orderUuid);
            deleteSupersededWorklist(supersededOrderUuid);
            return;
        }

        Fulfillment fulfillment = fulfillment(request);
        if (fulfillment == Fulfillment.EXTERNAL) {
            orthancImagingStudyHandler.deleteWorklistIfPresent(orderUuid);
            deleteSupersededWorklist(supersededOrderUuid);
            return;
        }
        if (fulfillment != Fulfillment.INTERNAL) {
            throw new EIPException("Imaging ServiceRequest has invalid signed fulfillment");
        }
        if (modality == null || modality.isBlank()) {
            log.warn("Imaging worklist no-effect orderUuid={} reason=device_unconfigured", orderUuid);
            return;
        }

        ObjectNode tags = buildWorklistTags(request, patient);
        orthancImagingStudyHandler.createOrUpdateWorklist(orderUuid, tags);
        deleteSupersededWorklist(supersededOrderUuid);
        log.info("Imaging worklist converged orderUuid={} reason=internal_request", orderUuid);
    }

    private String supersededOrderUuid(ServiceRequest request, String orderUuid) {
        if (!request.hasReplaces()) {
            return null;
        }
        if (request.getReplaces().size() != 1) {
            throw new EIPException("Imaging ServiceRequest requires at most one replaced order");
        }
        Reference replaced = request.getReplacesFirstRep();
        if (!replaced.getReferenceElement().hasResourceType()
                || !"ServiceRequest".equals(replaced.getReferenceElement().getResourceType())
                || !replaced.getReferenceElement().hasIdPart()
                || orderUuid.equals(replaced.getReferenceElement().getIdPart())) {
            throw new EIPException("Imaging ServiceRequest replaced order is invalid");
        }
        return replaced.getReferenceElement().getIdPart();
    }

    private void deleteSupersededWorklist(String supersededOrderUuid) {
        if (supersededOrderUuid != null) {
            orthancImagingStudyHandler.deleteWorklistIfPresent(supersededOrderUuid);
        }
    }

    private ObjectNode buildWorklistTags(ServiceRequest request, Patient patient) {
        String accession = solePlacIdentifier(request);
        String patientIdentifier = soleOfficialIdentifier(patient);
        if (!(request.getOccurrence() instanceof Period period) || !period.hasStart()) {
            throw new EIPException("Imaging ServiceRequest requires one occurrence Period start");
        }
        String procedure = procedureDisplay(request);
        ZonedDateTime start = Instant.ofEpochMilli(period.getStart().getTime()).atZone(HOSPITAL_ZONE);

        ObjectNode tags = objectMapper.createObjectNode();
        tags.put("AccessionNumber", accession);
        tags.put("PatientID", patientIdentifier);
        tags.put("RequestedProcedureDescription", procedure);
        boolean stat = request.getPriority() == ServiceRequest.ServiceRequestPriority.STAT;
        tags.put("RequestedProcedurePriority", stat ? "STAT" : "ROUTINE");
        addPatientDisplay(tags, patient);
        ObjectNode step = tags.putArray("ScheduledProcedureStepSequence").addObject();
        step.put("Modality", modality.trim());
        if (stationAet != null && !stationAet.isBlank()) {
            step.put("ScheduledStationAETitle", stationAet.trim());
        }
        step.put("ScheduledProcedureStepStartDate", DICOM_DATE.format(start));
        step.put("ScheduledProcedureStepStartTime", DICOM_TIME.format(start));
        return tags;
    }

    private Fulfillment fulfillment(ServiceRequest request) {
        List<Extension> roots = request.getExtension().stream()
                .filter(extension -> FULFILLMENT_EXTENSION.equals(extension.getUrl()))
                .toList();
        if (roots.size() != 1) {
            return Fulfillment.INVALID;
        }
        Extension root = roots.get(0);
        Extension destination = soleChild(root, "fulfillmentDestination");
        Extension billing = soleChild(root, "billingResponsibility");
        Extension location = soleChild(root, "serviceLocation");
        if (destination == null || billing == null || location == null) {
            return Fulfillment.INVALID;
        }
        if (soleChild(root, "operatingOrganization") != null) {
            return isCode(destination, "external") ? Fulfillment.EXTERNAL : Fulfillment.INVALID;
        }
        if (isCode(destination, "internal")
                && isCode(billing, "hospital")
                && location.getValue() instanceof Reference reference
                && reference.getReferenceElement().hasResourceType()
                && "Location".equals(reference.getReferenceElement().getResourceType())
                && reference.getReferenceElement().hasIdPart()) {
            return Fulfillment.INTERNAL;
        }
        if (isCode(destination, "external")) {
            return Fulfillment.EXTERNAL;
        }
        return Fulfillment.INVALID;
    }

    private Extension soleChild(Extension root, String url) {
        List<Extension> values = root.getExtension().stream()
                .filter(extension -> url.equals(extension.getUrl()) && extension.getValue() != null)
                .toList();
        return values.size() == 1 ? values.get(0) : null;
    }

    private boolean isCode(Extension extension, String expected) {
        return extension.getValue() instanceof CodeType && expected.equals(extension.getValue().primitiveValue());
    }

    private String solePlacIdentifier(ServiceRequest request) {
        List<String> values = request.getIdentifier().stream()
                .filter(identifier -> identifier.getType().getCoding().stream()
                        .anyMatch(coding -> "PLAC".equals(coding.getCode())))
                .filter(Identifier::hasValue)
                .map(Identifier::getValue)
                .filter(value -> !value.isBlank())
                .toList();
        if (values.size() != 1) {
            throw new EIPException("Imaging ServiceRequest requires exactly one PLAC identifier");
        }
        return values.get(0);
    }

    private String soleOfficialIdentifier(Patient patient) {
        List<String> values = patient.getIdentifier().stream()
                .filter(identifier -> identifier.getUse() == Identifier.IdentifierUse.OFFICIAL)
                .filter(Identifier::hasValue)
                .map(Identifier::getValue)
                .filter(value -> !value.isBlank())
                .toList();
        if (values.size() != 1) {
            throw new EIPException("Imaging Patient requires exactly one official identifier");
        }
        return values.get(0);
    }

    private String procedureDisplay(ServiceRequest request) {
        if (request.hasCode() && request.getCode().hasText() && !request.getCode().getText().isBlank()) {
            return request.getCode().getText();
        }
        List<String> displays = request.getCode().getCoding().stream()
                .filter(coding -> coding.hasDisplay() && !coding.getDisplay().isBlank())
                .map(coding -> coding.getDisplay())
                .distinct()
                .toList();
        if (displays.size() != 1) {
            throw new EIPException("Imaging ServiceRequest requires one requested procedure display");
        }
        return displays.get(0);
    }

    private void addPatientDisplay(ObjectNode tags, Patient patient) {
        if (patient.hasName()) {
            HumanName name = patient.getNameFirstRep();
            String family = name.hasFamily() ? name.getFamily() : "";
            String given = name.getGiven().stream()
                    .map(value -> value.getValue())
                    .filter(value -> value != null && !value.isBlank())
                    .reduce((left, right) -> left + " " + right)
                    .orElse("");
            String dicomName = family + (given.isBlank() ? "" : "^" + given);
            if (!dicomName.isBlank()) {
                tags.put("PatientName", dicomName);
            }
        }
        if (patient.hasBirthDate()) {
            tags.put(
                    "PatientBirthDate",
                    DICOM_DATE.format(patient.getBirthDate().toInstant().atZone(HOSPITAL_ZONE)));
        }
        if (patient.hasGender()) {
            switch (patient.getGender()) {
                case MALE -> tags.put("PatientSex", "M");
                case FEMALE -> tags.put("PatientSex", "F");
                case OTHER -> tags.put("PatientSex", "O");
                default -> {
                    // Unknown is intentionally omitted from the display-only DICOM tag.
                }
            }
        }
    }

    private <T extends Resource> T uniqueResource(Bundle bundle, Class<T> type, String label) {
        List<T> values = bundle.getEntry().stream()
                .map(Bundle.BundleEntryComponent::getResource)
                .filter(type::isInstance)
                .map(type::cast)
                .toList();
        if (values.size() != 1) {
            throw new EIPException("Imaging ServiceRequest Bundle requires exactly one " + label);
        }
        return values.get(0);
    }

    private enum Fulfillment {
        INTERNAL,
        EXTERNAL,
        INVALID
    }
}
