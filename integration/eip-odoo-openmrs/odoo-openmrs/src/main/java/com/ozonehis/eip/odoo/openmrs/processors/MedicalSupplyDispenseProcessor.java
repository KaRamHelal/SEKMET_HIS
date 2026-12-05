/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.processors;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.ozonehis.eip.odoo.openmrs.client.OdooClient;
import com.ozonehis.eip.odoo.openmrs.client.OpenmrsRestClient;
import com.ozonehis.eip.odoo.openmrs.handlers.openmrs.EncounterHandler;
import com.ozonehis.eip.odoo.openmrs.model.ClinicalFulfillment;
import com.ozonehis.eip.odoo.openmrs.model.MedicalSupplyDispenseRest;
import com.ozonehis.eip.odoo.openmrs.model.MedicalSupplyDispenseRest.RestReference;
import java.math.BigDecimal;
import org.apache.camel.CamelExecutionException;
import org.apache.camel.Exchange;
import org.apache.camel.Processor;
import org.hl7.fhir.r4.model.Encounter;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.mysql.watcher.Event;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Component
public class MedicalSupplyDispenseProcessor implements Processor {

    private static final String TABLE = "medical_supply_dispense";

    private static final String REST_RESOURCE = "medicalsupplydispense";

    private static final ObjectMapper MAPPER = new ObjectMapper();

    @Autowired
    private OpenmrsRestClient openmrsRestClient;

    @Autowired
    private EncounterHandler encounterHandler;

    @Autowired
    private OdooClient odooClient;

    @Override
    public void process(Exchange exchange) {
        try {
            Event event = exchange.getMessage().getBody(Event.class);
            if (event == null || !TABLE.equals(event.getTableName())) {
                throw new EIPException("MedicalSupplyDispense route requires its canonical table event");
            }
            if ("d".equals(event.getOperation())) {
                throw new EIPException("Physical MedicalSupplyDispense deletion is unsupported");
            }
            if (!"c".equals(event.getOperation()) && !"u".equals(event.getOperation())) {
                throw new EIPException("MedicalSupplyDispense CDC operation is unsupported");
            }

            String eventUuid = ClinicalFulfillment.requireCanonicalUuid(event.getIdentifier(), "resource");
            byte[] body = openmrsRestClient.get(REST_RESOURCE, eventUuid);
            if (body == null) {
                throw new EIPException("Committed MedicalSupplyDispense is missing during hydration");
            }
            MedicalSupplyDispenseRest dispense = MAPPER.readValue(body, MedicalSupplyDispenseRest.class);
            String resourceUuid = ClinicalFulfillment.requireCanonicalUuid(dispense.getUuid(), "resource");
            if (!eventUuid.equals(resourceUuid)) {
                throw new EIPException("MedicalSupplyDispense hydration returned a different resource");
            }
            if (dispense.getRevision() == null || dispense.getRevision() < 0) {
                throw new EIPException("MedicalSupplyDispense requires a non-negative persisted revision");
            }

            String patientUuid = requireReference(dispense.getPatient(), "patient");
            String encounterUuid = requireReference(dispense.getEncounter(), "encounter");
            Encounter encounter = encounterHandler.getEncounterByEncounterID(encounterUuid);
            String visitUuid = ClinicalFulfillment.requireCanonicalUuid(
                    encounter != null && encounter.hasPartOf()
                            ? encounter.getPartOf().getReferenceElement().getIdPart()
                            : null,
                    "visit");
            String requestUuid = requireReference(dispense.getMedicalSupplyOrder(), "SupplyRequest");
            String orderableUuid = requireOpenmrsReference(dispense.getConcept(), "supply concept");
            String locationUuid = requireReference(dispense.getLocation(), "location");
            String uomUuid = requireOpenmrsReference(dispense.getQuantityUnits(), "quantity unit concept");
            BigDecimal sourceQuantity = dispense.getQuantity() == null
                    ? null
                    : BigDecimal.valueOf(dispense.getQuantity());
            BigDecimal desiredQuantity = desiredQuantity(dispense.getStatus(), sourceQuantity);

            ClinicalFulfillment fulfillment = new ClinicalFulfillment(
                    "MedicalSupplyDispense",
                    resourceUuid,
                    dispense.getRevision(),
                    dispense.getStatus(),
                    patientUuid,
                    visitUuid,
                    "SupplyRequest",
                    requestUuid,
                    locationUuid,
                    desiredQuantity,
                    ClinicalFulfillment.uomExternalId(uomUuid),
                    orderableUuid);
            odooClient.applyClinicalFulfillment(fulfillment.toOdooPayload());
        } catch (CamelExecutionException e) {
            throw e;
        } catch (Exception e) {
            throw new CamelExecutionException(
                    "Error applying committed MedicalSupplyDispense to authoritative Odoo stock", exchange, e);
        }
    }

    private static String requireReference(RestReference reference, String label) {
        return ClinicalFulfillment.requireCanonicalUuid(reference == null ? null : reference.getUuid(), label);
    }

    private static String requireOpenmrsReference(RestReference reference, String label) {
        return ClinicalFulfillment.requireOpenmrsUuid(reference == null ? null : reference.getUuid(), label);
    }

    private static BigDecimal desiredQuantity(String status, BigDecimal sourceQuantity) {
        if (status == null || sourceQuantity == null || sourceQuantity.signum() < 0) {
            throw new EIPException("MedicalSupplyDispense status and non-negative quantity are required");
        }
        return switch (status) {
            case "COMPLETED", "STOPPED" -> sourceQuantity;
            case "PREPARATION", "IN_PROGRESS", "DECLINED", "ON_HOLD" -> BigDecimal.ZERO;
            default -> throw new EIPException("MedicalSupplyDispense status is unsupported for stock propagation");
        };
    }
}
