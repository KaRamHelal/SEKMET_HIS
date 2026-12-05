/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.processors;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.ozonehis.eip.odoo.openmrs.client.OdooClient;
import com.ozonehis.eip.odoo.openmrs.client.OpenmrsRestClient;
import com.ozonehis.eip.odoo.openmrs.handlers.odoo.CompanyHandler;
import com.ozonehis.eip.odoo.openmrs.handlers.openmrs.EncounterHandler;
import com.ozonehis.eip.odoo.openmrs.model.ServiceFulfillmentSelection;
import java.util.List;
import lombok.Setter;
import lombok.extern.slf4j.Slf4j;
import org.apache.camel.CamelExecutionException;
import org.apache.camel.Exchange;
import org.apache.camel.Processor;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.MedicationRequest;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.Resource;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.fhir.Constants;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Slf4j
@Setter
@Component
public class MedicationRequestProcessor implements Processor {

    private static final ObjectMapper MAPPER = new ObjectMapper();

    @Value("${enable.encounter.location.to.company.mapping:false}")
    private boolean enableEncounterLocationCompanyMapping;

    @Autowired
    private OdooClient odooClient;

    @Autowired
    private OpenmrsRestClient openmrsRestClient;

    @Autowired
    private EncounterHandler encounterHandler;

    @Autowired
    private CompanyHandler companyHandler;

    @Override
    public void process(Exchange exchange) {
        try {
            Bundle bundle = exchange.getMessage().getBody(Bundle.class);
            if (bundle == null) {
                throw new EIPException("MedicationRequest route requires a Bundle");
            }
            List<Bundle.BundleEntryComponent> entries = bundle.getEntry();
            Encounter encounter = null;
            MedicationRequest request = null;
            for (Bundle.BundleEntryComponent entry : entries) {
                Resource resource = entry.getResource();
                if (resource instanceof Encounter value) {
                    encounter = value;
                } else if (resource instanceof MedicationRequest value) {
                    request = value;
                }
            }
            if (request == null) {
                throw new EIPException("MedicationRequest Bundle contains no request");
            }
            ServiceFulfillmentSelection selection = ServiceFulfillmentSelection.from(request);
            if (!selection.hasHospitalCommercialEffect()) {
                log.info("No hospital commercial effect for MedicationRequest {}", request.getIdPart());
                return;
            }
            String eventType = requireEventType(exchange);
            String encounterUuid = requireReferenceId(request.getEncounter(), "MedicationRequest encounter");
            if (encounter == null) {
                encounter = encounterHandler.getEncounterByEncounterID(encounterUuid);
            }
            if (encounter == null || !encounterUuid.equals(encounter.getIdElement().getIdPart())) {
                throw new EIPException("MedicationRequest encounter hydration returned a different Encounter");
            }
            String requestUuid = request.getIdElement().getIdPart();
            String patientUuid = requireReferenceId(request.getSubject(), "MedicationRequest patient");
            Integer companyId = resolveCompanyId(encounter, requestUuid);
            String priorUuid = request.hasPriorPrescription()
                    ? requireReferenceId(request.getPriorPrescription(), "prior MedicationRequest")
                    : null;
            String uomUuid = nativeQuantityUnitUuid(requestUuid);
            odooClient.applyClinicalRequest(
                    request,
                    selection,
                    patientUuid,
                    encounter,
                    companyId,
                    "d".equals(eventType) ? "cancel" : "upsert",
                    "d".equals(eventType) ? null : priorUuid,
                    uomUuid);
        } catch (CamelExecutionException error) {
            throw error;
        } catch (Exception error) {
            throw new CamelExecutionException("Error processing MedicationRequest", exchange, error);
        }
    }

    private String nativeQuantityUnitUuid(String requestUuid) throws Exception {
        byte[] body = openmrsRestClient.get("order", requestUuid);
        if (body == null) {
            throw new EIPException("MedicationRequest native order is absent during hydration");
        }
        JsonNode order = MAPPER.readTree(body);
        if (!requestUuid.equals(order.path("uuid").asText())) {
            throw new EIPException("MedicationRequest native order hydration returned a different order");
        }
        String uomUuid = order.path("quantityUnits").path("uuid").asText();
        if (!uomUuid.matches("[0-9A-Za-z-]{36}")) {
            throw new EIPException("MedicationRequest native order has no quantity unit UUID");
        }
        return uomUuid;
    }

    private String requireEventType(Exchange exchange) {
        String eventType = exchange.getMessage().getHeader(Constants.HEADER_FHIR_EVENT_TYPE, String.class);
        if (!"c".equals(eventType) && !"u".equals(eventType) && !"d".equals(eventType)) {
            throw new EIPException("Unsupported MedicationRequest event type: " + eventType);
        }
        return eventType;
    }

    private Integer resolveCompanyId(Encounter encounter, String requestUuid) {
        Integer companyId = enableEncounterLocationCompanyMapping
                ? companyHandler.getCompanyIdByEncounterLocation(encounter)
                : companyHandler.getDefaultCompanyId();
        if (companyId == null || companyId <= 0) {
            throw new EIPException("No company mapping for MedicationRequest " + requestUuid);
        }
        return companyId;
    }

    private String requireReferenceId(Reference reference, String name) {
        if (reference == null
                || !reference.hasReference()
                || reference.getReferenceElement().getIdPart() == null
                || reference.getReferenceElement().getIdPart().isBlank()) {
            throw new EIPException(name + " must contain a relative resource reference");
        }
        return reference.getReferenceElement().getIdPart();
    }
}
