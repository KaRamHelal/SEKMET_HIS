/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.processors;

import ca.uhn.fhir.rest.client.api.IGenericClient;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.ozonehis.eip.odoo.openmrs.client.OdooClient;
import com.ozonehis.eip.odoo.openmrs.client.OpenmrsRestClient;
import com.ozonehis.eip.odoo.openmrs.handlers.openmrs.EncounterHandler;
import com.ozonehis.eip.odoo.openmrs.model.ClinicalFulfillment;
import java.math.BigDecimal;
import org.apache.camel.CamelExecutionException;
import org.apache.camel.Exchange;
import org.apache.camel.Processor;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.MedicationDispense;
import org.hl7.fhir.r4.model.Quantity;
import org.hl7.fhir.r4.model.Reference;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.mysql.watcher.Event;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Component
public class MedicationDispenseProcessor implements Processor {

    private static final String TABLE = "medication_dispense";

    private static final ObjectMapper MAPPER = new ObjectMapper();

    @Autowired
    private IGenericClient openmrsFhirClient;

    @Autowired
    private OpenmrsRestClient openmrsRestClient;

    @Autowired
    private OdooClient odooClient;

    @Autowired
    private EncounterHandler encounterHandler;

    @Override
    public void process(Exchange exchange) {
        try {
            Event event = exchange.getMessage().getBody(Event.class);
            if (event == null || !TABLE.equals(event.getTableName())) {
                throw new EIPException("MedicationDispense route requires its canonical table event");
            }
            if ("d".equals(event.getOperation())) {
                throw new EIPException("Physical MedicationDispense deletion is unsupported");
            }
            if (!"c".equals(event.getOperation()) && !"u".equals(event.getOperation())) {
                throw new EIPException("MedicationDispense CDC operation is unsupported");
            }

            String eventUuid = requireReferenceId(event.getIdentifier(), "resource");
            MedicationDispense dispense = openmrsFhirClient
                    .read()
                    .resource(MedicationDispense.class)
                    .withId(eventUuid)
                    .execute();
            if (dispense == null) {
                throw new EIPException("Committed MedicationDispense is missing during FHIR hydration");
            }
            String resourceUuid = requireReferenceId(dispense.getIdElement().getIdPart(), "resource");
            if (!eventUuid.equals(resourceUuid)) {
                throw new EIPException("MedicationDispense hydration returned a different resource");
            }
            long sourceVersion = requireSourceVersion(
                    dispense.hasMeta() ? dispense.getMeta().getVersionId() : null);
            String patientUuid = requireReferenceId(
                    dispense.hasSubject() ? dispense.getSubject() : null, "patient");
            String encounterUuid = requireReferenceId(
                    dispense.hasContext() ? dispense.getContext() : null, "encounter");
            Encounter encounter = encounterHandler.getEncounterByEncounterID(encounterUuid);
            String visitUuid = requireReferenceId(
                    encounter != null && encounter.hasPartOf() ? encounter.getPartOf() : null, "visit");
            String requestUuid = requireReferenceId(
                    dispense.hasAuthorizingPrescription()
                            ? dispense.getAuthorizingPrescriptionFirstRep()
                            : null,
                    "MedicationRequest");
            String locationUuid = requireReferenceId(
                    dispense.hasLocation() ? dispense.getLocation() : null, "location");
            Quantity sourceQuantity = dispense.hasQuantity() ? dispense.getQuantity() : null;
            if (sourceQuantity == null || !sourceQuantity.hasValue()) {
                throw new EIPException("MedicationDispense quantity is required");
            }
            // FHIR2 codes a mapped unit as its SNOMED/RxNorm code, so the unit's
            // concept UUID comes from the native dispense, as for MedicationRequest.
            String uomUuid = nativeQuantityUnitUuid(resourceUuid);
            // D229: the dispensed drug, which differs from the prescribed one on substitution.
            String orderableUuid = ClinicalFulfillment.requireOpenmrsUuid(
                    dispense.hasMedicationReference()
                            ? dispense.getMedicationReference().getReferenceElement().getIdPart()
                            : null,
                    "dispensed medication");
            String sourceState = dispense.hasStatus() ? dispense.getStatusElement().getValueAsString() : null;
            BigDecimal desiredQuantity = desiredQuantity(sourceState, sourceQuantity.getValue());

            ClinicalFulfillment fulfillment = new ClinicalFulfillment(
                    "MedicationDispense",
                    resourceUuid,
                    sourceVersion,
                    sourceState,
                    patientUuid,
                    visitUuid,
                    "MedicationRequest",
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
                    "Error applying committed MedicationDispense to authoritative Odoo stock", exchange, e);
        }
    }

    private String nativeQuantityUnitUuid(String dispenseUuid) throws Exception {
        byte[] body = openmrsRestClient.get("medicationdispense", dispenseUuid);
        if (body == null) {
            throw new EIPException("MedicationDispense native record is absent during hydration");
        }
        JsonNode dispense = MAPPER.readTree(body);
        if (!dispenseUuid.equals(dispense.path("uuid").asText())) {
            throw new EIPException("MedicationDispense native hydration returned a different dispense");
        }
        return dispense.path("quantityUnits").path("uuid").asText();
    }

    private static long requireSourceVersion(String value) {
        try {
            long version = Long.parseLong(value);
            if (version < 0) {
                throw new NumberFormatException("negative version");
            }
            return version;
        } catch (NumberFormatException | NullPointerException e) {
            throw new EIPException("MedicationDispense requires a numeric source version", e);
        }
    }

    private static String requireReferenceId(Reference reference, String label) {
        return requireReferenceId(
                reference == null ? null : reference.getReferenceElement().getIdPart(), label);
    }

    private static String requireReferenceId(String value, String label) {
        return ClinicalFulfillment.requireCanonicalUuid(value, label);
    }

    private static BigDecimal desiredQuantity(String status, BigDecimal sourceQuantity) {
        if (status == null || sourceQuantity == null || sourceQuantity.signum() < 0) {
            throw new EIPException("MedicationDispense status and non-negative quantity are required");
        }
        return switch (status) {
            case "completed", "stopped" -> sourceQuantity;
            case "preparation", "in-progress", "on-hold", "declined", "cancelled", "entered-in-error" ->
                BigDecimal.ZERO;
            default -> throw new EIPException("MedicationDispense status is unsupported for stock propagation");
        };
    }
}
