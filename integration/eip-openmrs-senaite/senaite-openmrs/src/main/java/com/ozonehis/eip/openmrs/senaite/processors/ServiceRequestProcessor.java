/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.senaite.processors;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.ozonehis.eip.openmrs.senaite.handlers.openmrs.TaskHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.senaite.AnalysisRequestHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.senaite.AnalysisRequestTemplateHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.senaite.ClientHandler;
import com.ozonehis.eip.openmrs.senaite.handlers.senaite.ContactHandler;
import com.ozonehis.eip.openmrs.senaite.mapper.fhir.TaskMapper;
import com.ozonehis.eip.openmrs.senaite.mapper.senaite.AnalysisRequestMapper;
import com.ozonehis.eip.openmrs.senaite.mapper.senaite.ClientMapper;
import com.ozonehis.eip.openmrs.senaite.mapper.senaite.ContactMapper;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.AnalysisRequestDTO;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.request.AnalysisRequest;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.request.CancelAnalysisRequest;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequestTemplate.AnalysisRequestTemplateDTO;
import com.ozonehis.eip.openmrs.senaite.model.client.ClientDTO;
import com.ozonehis.eip.openmrs.senaite.model.client.request.Client;
import com.ozonehis.eip.openmrs.senaite.model.contact.ContactDTO;
import com.ozonehis.eip.openmrs.senaite.model.contact.request.Contact;
import java.util.List;
import lombok.Setter;
import lombok.extern.slf4j.Slf4j;
import org.apache.camel.Exchange;
import org.apache.camel.Processor;
import org.apache.camel.ProducerTemplate;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.Patient;
import org.hl7.fhir.r4.model.Resource;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.hl7.fhir.r4.model.Task;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.fhir.Constants;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Slf4j
@Setter
@Component
public class ServiceRequestProcessor implements Processor {

    private static final String FULFILLMENT_EXTENSION =
            "https://sekmet-his.org/fhir/StructureDefinition/service-fulfillment";

    private static final List<Object> SERVICE_REQUEST_LOCKS = java.util.stream.IntStream.range(0, 64)
            .mapToObj(ignored -> new Object())
            .toList();

    @Autowired
    private ClientMapper clientMapper;

    @Autowired
    private ContactMapper contactMapper;

    @Autowired
    private AnalysisRequestMapper analysisRequestMapper;

    @Autowired
    private ClientHandler clientHandler;

    @Autowired
    private AnalysisRequestHandler analysisRequestHandler;

    @Autowired
    private ContactHandler contactHandler;

    @Autowired
    private AnalysisRequestTemplateHandler analysisRequestTemplateHandler;

    @Autowired
    private TaskHandler taskHandler;

    @Autowired
    private TaskMapper taskMapper;

    @Override
    public void process(Exchange exchange) {
        String orderTypeUuid = exchange.getMessage().getHeader(Constants.HEADER_ORDER_TYPE_UUID, String.class);
        if (orderTypeUuid == null || orderTypeUuid.isBlank()) {
            throw new EIPException("ServiceRequest order type UUID is required");
        }
        Object body = exchange.getMessage().getBody();
        if (!(body instanceof Bundle bundle)) {
            throw new EIPException("SENAITE ServiceRequest processor requires a Bundle");
        }
        if (!Constants.TEST_ORDER_TYPE_UUID.equals(orderTypeUuid)) {
            log.info("ServiceRequest has no SENAITE effect for order type {}", orderTypeUuid);
            return;
        }
        try (ProducerTemplate producerTemplate = exchange.getContext().createProducerTemplate()) {
            List<Bundle.BundleEntryComponent> entries = bundle.getEntry();

            Patient patient = null;
            Encounter encounter = null;
            ServiceRequest serviceRequest = null;
            for (Bundle.BundleEntryComponent entry : entries) {
                Resource resource = entry.getResource();
                if (resource instanceof Patient) {
                    patient = (Patient) resource;
                } else if (resource instanceof Encounter) {
                    encounter = (Encounter) resource;
                } else if (resource instanceof ServiceRequest) {
                    serviceRequest = (ServiceRequest) resource;
                }
            }

            if (patient == null || encounter == null || serviceRequest == null) {
                throw new EIPException("Invalid Bundle. Bundle must contain Patient, Encounter and ServiceRequest");
            } else {
                log.debug("Processing ServiceRequest for Patient with UUID {}", patient.getIdPart());
                String eventType = exchange.getMessage()
                        .getHeader(org.openmrs.eip.fhir.Constants.HEADER_FHIR_EVENT_TYPE, String.class);
                if (eventType == null) {
                    throw new IllegalArgumentException("Event type not found in the exchange headers.");
                }
                String serviceRequestUuid = serviceRequest.getIdPart();
                Object serviceRequestLock = SERVICE_REQUEST_LOCKS.get(
                        Math.floorMod(serviceRequestUuid.hashCode(), SERVICE_REQUEST_LOCKS.size()));
                synchronized (serviceRequestLock) {
                    processServiceRequest(producerTemplate, patient, serviceRequest, eventType);
                }
            }
        } catch (Exception e) {
            throw new EIPException(String.format("Error processing ServiceRequest %s", e.getMessage()));
        }
    }

    private void processServiceRequest(
            ProducerTemplate producerTemplate, Patient patient, ServiceRequest serviceRequest, String eventType)
            throws JsonProcessingException {
        String serviceRequestUuid = serviceRequest.getIdPart();
        if ("c".equals(eventType) || "u".equals(eventType)) {
            if (serviceRequest.getStatus().equals(ServiceRequest.ServiceRequestStatus.ACTIVE)
                    && serviceRequest.getIntent().equals(ServiceRequest.ServiceRequestIntent.ORDER)) {
                if (!isAdmittedToSenaite(serviceRequest)) {
                    log.info("ServiceRequest {} has no SENAITE custody effect", serviceRequestUuid);
                    return;
                }
                Client client = clientMapper.toSenaite(patient);
                ClientDTO savedClientDTO =
                        clientHandler.getClientByPatientID(producerTemplate, patient.getIdPart());
                if (!clientHandler.doesClientExists(savedClientDTO)) {
                    savedClientDTO = clientHandler.sendClient(producerTemplate, client);
                }
                ContactDTO savedContactDTO =
                        contactHandler.getContactByClientPath(producerTemplate, savedClientDTO.getPath());
                if (!contactHandler.doesContactExists(savedContactDTO)) {
                    Contact contact = contactMapper.toSenaite(serviceRequest, savedClientDTO);
                    savedContactDTO = contactHandler.sendContact(producerTemplate, contact);
                }
                AnalysisRequestDTO savedAnalysisRequestDTO =
                        analysisRequestHandler.getAnalysisRequestByClientIDAndClientSampleID(
                                producerTemplate, savedClientDTO.getClientID(), serviceRequestUuid);
                if (!analysisRequestHandler.doesAnalysisRequestExists(savedAnalysisRequestDTO)) {
                    String serviceRequestCodeID =
                            serviceRequest.getCode().getCoding().get(0).getCode();
                    AnalysisRequestTemplateDTO analysisRequestTemplateDTO =
                            analysisRequestTemplateHandler.getAnalysisRequestTemplateByServiceRequestCode(
                                    producerTemplate, serviceRequestCodeID);
                    if (analysisRequestTemplateDTO == null) {
                        log.error("No ARTemplate found in SENAITE code {}", serviceRequestCodeID);
                        return;
                    }
                    AnalysisRequest analysisRequest =
                            analysisRequestMapper.toSenaite(savedContactDTO, analysisRequestTemplateDTO, serviceRequest);
                    savedAnalysisRequestDTO = analysisRequestHandler.sendAnalysisRequest(
                            producerTemplate, analysisRequest, savedClientDTO.getUid());
                }
                Task savedTask = taskHandler.getTaskByServiceRequestID(serviceRequestUuid);
                if (!taskHandler.doesTaskExists(savedTask)) {
                    log.info("Task does not exists for serviceRequest {}", serviceRequestUuid);
                    Task task = taskMapper.toFhir(savedAnalysisRequestDTO);
                    task.setStatus(Task.TaskStatus.REQUESTED);
                    taskHandler.sendTask(task);
                } else {
                    log.info(
                            "Task exists for serviceRequest {}, Task ID {}",
                            serviceRequestUuid,
                            savedTask.getIdPart());
                }
            } else {
                cancelAnalysisRequest(producerTemplate, serviceRequestUuid);
            }
        } else if ("d".equals(eventType)) {
            cancelAnalysisRequest(producerTemplate, serviceRequestUuid);
        } else {
            throw new IllegalArgumentException("Unsupported event type: " + eventType);
        }
    }

    private boolean isAdmittedToSenaite(ServiceRequest serviceRequest) {
        List<org.hl7.fhir.r4.model.Extension> fulfillmentExtensions = serviceRequest.getExtension().stream()
                .filter(extension -> FULFILLMENT_EXTENSION.equals(extension.getUrl()))
                .toList();
        if (fulfillmentExtensions.size() != 1) {
            return false;
        }
        org.hl7.fhir.r4.model.Extension fulfillment = fulfillmentExtensions.get(0);
        if (childCount(fulfillment, "operatingOrganization") > 1
                || childCount(fulfillment, "specimenCollectionLocation") > 1) {
            return false;
        }
        org.hl7.fhir.r4.model.Extension destination = singleChild(fulfillment, "fulfillmentDestination");
        org.hl7.fhir.r4.model.Extension billing = singleChild(fulfillment, "billingResponsibility");
        org.hl7.fhir.r4.model.Extension serviceLocation = singleChild(fulfillment, "serviceLocation");
        org.hl7.fhir.r4.model.Extension organization = singleChild(fulfillment, "operatingOrganization");
        org.hl7.fhir.r4.model.Extension specimen = singleChild(fulfillment, "specimenCollectionLocation");
        if (destination == null
                || !(destination.getValue() instanceof org.hl7.fhir.r4.model.CodeType)
                || billing == null
                || !(billing.getValue() instanceof org.hl7.fhir.r4.model.CodeType)
                || serviceLocation == null) {
            return false;
        }
        String destinationCode = destination.getValue().primitiveValue();
        String billingCode = billing.getValue().primitiveValue();
        if ("internal".equals(destinationCode)) {
            return "hospital".equals(billingCode)
                    && organization == null
                    && validLocationReference(serviceLocation)
                    && (specimen == null || validLocationReference(specimen));
        }
        if (!"external".equals(destinationCode) || !validServiceLocation(serviceLocation)) {
            return false;
        }
        if ("patient-pays-provider".equals(billingCode)) {
            return false;
        }
        if (!"hospital".equals(billingCode)
                || organization == null
                || !(organization.getValue() instanceof org.hl7.fhir.r4.model.Identifier)
                || !"https://sekmet-his.org/fhir/NamingSystem/odoo-partner"
                        .equals(((org.hl7.fhir.r4.model.Identifier) organization.getValue()).getSystem())) {
            return false;
        }
        String partner = ((org.hl7.fhir.r4.model.Identifier) organization.getValue()).getValue();
        return partner != null
                && partner.matches("[1-9][0-9]*")
                && specimen != null
                && validLocationReference(specimen);
    }

    private long childCount(org.hl7.fhir.r4.model.Extension parent, String childUrl) {
        return parent.getExtension().stream()
                .filter(extension -> childUrl.equals(extension.getUrl()))
                .count();
    }

    private org.hl7.fhir.r4.model.Extension singleChild(
            org.hl7.fhir.r4.model.Extension parent, String childUrl) {
        List<org.hl7.fhir.r4.model.Extension> children = parent.getExtension().stream()
                .filter(extension -> childUrl.equals(extension.getUrl()))
                .toList();
        return children.size() == 1 && children.get(0).getValue() != null ? children.get(0) : null;
    }

    private boolean validLocationReference(org.hl7.fhir.r4.model.Extension extension) {
        return extension.getValue() instanceof org.hl7.fhir.r4.model.Reference
                && ((org.hl7.fhir.r4.model.Reference) extension.getValue()).hasReference();
    }

    private boolean validServiceLocation(org.hl7.fhir.r4.model.Extension extension) {
        if (validLocationReference(extension)) {
            return true;
        }
        return extension.getValue() instanceof org.hl7.fhir.r4.model.StringType
                && extension.getValue().primitiveValue() != null
                && !extension.getValue().primitiveValue().isBlank();
    }

    private AnalysisRequestDTO cancelAnalysisRequest(ProducerTemplate producerTemplate, String serviceRequestUuid)
            throws JsonProcessingException {
        AnalysisRequestDTO analysisRequestDTO =
                analysisRequestHandler.getAnalysisRequestByClientSampleID(producerTemplate, serviceRequestUuid);
        if (analysisRequestDTO == null) {
            log.debug(
                    "ServiceRequestProcessor: No AnalysisRequest found in SENAITE to cancel for ServiceRequest id {}",
                    serviceRequestUuid);
            return null;
        }
        if ("sample_due".equalsIgnoreCase(analysisRequestDTO.getReviewState())) {
            CancelAnalysisRequest cancelAnalysisRequest = new CancelAnalysisRequest();
            cancelAnalysisRequest.setTransition("cancel");
            cancelAnalysisRequest.setClient(analysisRequestDTO.getClient());
            return analysisRequestHandler.cancelAnalysisRequest(
                    producerTemplate, cancelAnalysisRequest, analysisRequestDTO.getUid());
        } else {
            log.debug(
                    "ServiceRequestProcessor: AnalysisRequest {} cannot be cancelled for ServiceRequest id {}",
                    analysisRequestDTO,
                    serviceRequestUuid);
        }
        return null;
    }
}
