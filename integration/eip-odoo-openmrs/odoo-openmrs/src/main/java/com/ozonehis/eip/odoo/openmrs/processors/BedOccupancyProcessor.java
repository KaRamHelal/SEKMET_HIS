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
import com.ozonehis.eip.odoo.openmrs.model.ClinicalFulfillment;
import lombok.Setter;
import org.apache.camel.CamelExecutionException;
import org.apache.camel.Exchange;
import org.apache.camel.Processor;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.mysql.watcher.Event;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Setter
@Component
public class BedOccupancyProcessor implements Processor {

    private static final String TABLE = "bed_patient_assignment_map";

    private static final String ASSIGNMENT_RESOURCE = "bedPatientAssignment";

    private static final String ENCOUNTER_RESOURCE = "encounter";

    private static final ObjectMapper MAPPER = new ObjectMapper();

    @Autowired
    private OpenmrsRestClient openmrsRestClient;

    @Autowired
    private CompanyHandler companyHandler;

    @Autowired
    private OdooClient odooClient;

    @Value("${enable.encounter.location.to.company.mapping:false}")
    private boolean enableEncounterLocationCompanyMapping;

    @Override
    public void process(Exchange exchange) {
        try {
            Event event = exchange.getMessage().getBody(Event.class);
            if (event == null || !TABLE.equals(event.getTableName())) {
                throw new EIPException("Bed occupancy route requires its canonical table event");
            }
            String assignmentUuid =
                    ClinicalFulfillment.requireCanonicalUuid(event.getIdentifier(), "bed assignment");
            if ("d".equals(event.getOperation())) {
                odooClient.applyBedOccupancyTombstone(assignmentUuid);
                return;
            }
            if (!"c".equals(event.getOperation()) && !"u".equals(event.getOperation())) {
                throw new EIPException("Bed occupancy CDC operation is unsupported");
            }

            JsonNode assignment = read(ASSIGNMENT_RESOURCE, assignmentUuid, "Bed assignment");
            String hydratedUuid = ClinicalFulfillment.requireCanonicalUuid(
                    requiredText(assignment, "uuid", "Bed assignment"), "bed assignment");
            if (!assignmentUuid.equals(hydratedUuid)) {
                throw new EIPException("Bed assignment hydration returned a different resource");
            }
            String encounterUuid = ClinicalFulfillment.requireCanonicalUuid(
                    requiredReference(assignment, "encounter", "Bed assignment encounter"), "encounter");
            JsonNode encounter = read(ENCOUNTER_RESOURCE, encounterUuid, "Encounter");
            String hydratedEncounterUuid = ClinicalFulfillment.requireCanonicalUuid(
                    requiredText(encounter, "uuid", "Encounter"), "encounter");
            if (!encounterUuid.equals(hydratedEncounterUuid)) {
                throw new EIPException("Encounter hydration returned a different resource");
            }
            String locationUuid = ClinicalFulfillment.requireCanonicalUuid(
                    requiredReference(encounter, "location", "Encounter location"), "encounter location");
            Integer companyId = enableEncounterLocationCompanyMapping
                    ? companyHandler.getCompanyIdByExternalId(locationUuid)
                    : companyHandler.getDefaultCompanyId();
            if (companyId == null || companyId <= 0) {
                throw new EIPException("Bed occupancy requires one mapped Odoo company");
            }
            odooClient.applyBedOccupancy(assignment, encounter, companyId);
        } catch (CamelExecutionException error) {
            throw error;
        } catch (Exception error) {
            throw new CamelExecutionException(
                    "Error applying committed bed occupancy to authoritative Odoo billing", exchange, error);
        }
    }

    private JsonNode read(String resource, String uuid, String label) throws Exception {
        byte[] body = openmrsRestClient.get(resource, uuid);
        if (body == null) {
            throw new EIPException(label + " is missing during REST hydration");
        }
        return MAPPER.readTree(body);
    }

    private static String requiredReference(JsonNode resource, String field, String label) {
        JsonNode reference = resource.get(field);
        return requiredText(reference, "uuid", label);
    }

    private static String requiredText(JsonNode resource, String field, String label) {
        JsonNode value = resource == null ? null : resource.get(field);
        if (value == null || !value.isTextual() || value.textValue().isBlank()) {
            throw new EIPException(label + " requires " + field);
        }
        return value.textValue();
    }
}
