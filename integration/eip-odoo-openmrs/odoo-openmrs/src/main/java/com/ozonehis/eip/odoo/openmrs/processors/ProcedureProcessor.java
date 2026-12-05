/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.processors;

import ca.uhn.fhir.rest.client.api.IGenericClient;
import com.ozonehis.eip.odoo.openmrs.client.OdooClient;
import com.ozonehis.eip.odoo.openmrs.handlers.odoo.CompanyHandler;
import com.ozonehis.eip.odoo.openmrs.handlers.openmrs.EncounterHandler;
import java.util.UUID;
import lombok.Setter;
import org.apache.camel.CamelExecutionException;
import org.apache.camel.Exchange;
import org.apache.camel.Processor;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.Procedure;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.fhir.Constants;
import org.openmrs.eip.mysql.watcher.Event;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Setter
@Component
public class ProcedureProcessor implements Processor {

    @Value("${enable.encounter.location.to.company.mapping:false}")
    private boolean enableEncounterLocationCompanyMapping;

    @Autowired
    private IGenericClient openmrsFhirClient;

    @Autowired
    private EncounterHandler encounterHandler;

    @Autowired
    private CompanyHandler companyHandler;

    @Autowired
    private OdooClient odooClient;

    @Override
    public void process(Exchange exchange) {
        try {
            String eventType = exchange.getMessage().getHeader(Constants.HEADER_FHIR_EVENT_TYPE, String.class);
            if (eventType == null) {
                throw new EIPException("Procedure event type is required");
            }
            if ("d".equals(eventType) || "v".equals(eventType)) {
                Event event = exchange.getMessage().getBody(Event.class);
                if (event == null) {
                    throw new EIPException("Procedure tombstone requires its CDC event");
                }
                requireCanonicalId(event.getIdentifier(), "Procedure");
                odooClient.applyDoctorFeeTombstone(event, "v".equals(eventType) ? "void" : "delete");
                return;
            }
            if (!"c".equals(eventType) && !"u".equals(eventType)) {
                throw new EIPException("Unsupported Procedure event type: " + eventType);
            }

            Procedure procedure = exchange.getMessage().getBody(Procedure.class);
            if (procedure == null) {
                throw new EIPException("Procedure event requires an R4 Procedure");
            }
            String procedureUuid = requireCanonicalId(procedure.getIdElement().getIdPart(), "Procedure");
            if (!procedure.hasMeta()
                    || !procedure.getMeta().hasVersionId()
                    || procedure.getMeta().getVersionId().isBlank()) {
                throw new EIPException("Procedure requires a source version");
            }
            if (procedure.getStatus() != Procedure.ProcedureStatus.COMPLETED) {
                return;
            }

            String requestUuid = requireReferenceId(
                    procedure.hasBasedOn() ? procedure.getBasedOnFirstRep() : null, "Procedure request");
            String patientUuid = requireReferenceId(procedure.hasSubject() ? procedure.getSubject() : null, "patient");
            String encounterUuid =
                    requireReferenceId(procedure.hasEncounter() ? procedure.getEncounter() : null, "encounter");

            ServiceRequest serviceRequest = openmrsFhirClient
                    .read()
                    .resource(ServiceRequest.class)
                    .withId(requestUuid)
                    .execute();
            if (serviceRequest == null
                    || !requestUuid.equals(serviceRequest.getIdElement().getIdPart())) {
                throw new EIPException("Procedure request hydration returned a different ServiceRequest");
            }
            String requestPatientUuid = requireReferenceId(
                    serviceRequest.hasSubject() ? serviceRequest.getSubject() : null, "request patient");
            String requestEncounterUuid = requireReferenceId(
                    serviceRequest.hasEncounter() ? serviceRequest.getEncounter() : null, "request encounter");
            if (!patientUuid.equals(requestPatientUuid) || !encounterUuid.equals(requestEncounterUuid)) {
                throw new EIPException("Procedure patient and encounter must match its ServiceRequest");
            }

            Encounter encounter = encounterHandler.getEncounterByEncounterID(encounterUuid);
            if (encounter == null
                    || !encounterUuid.equals(encounter.getIdElement().getIdPart())) {
                throw new EIPException("Procedure encounter hydration returned a different Encounter");
            }

            Integer companyId = enableEncounterLocationCompanyMapping
                    ? companyHandler.getCompanyIdByEncounterLocation(encounter)
                    : companyHandler.getDefaultCompanyId();
            if (companyId == null || companyId <= 0) {
                throw new EIPException("Procedure encounter location has no Odoo company mapping");
            }
            odooClient.applyDoctorFee(procedure, serviceRequest, encounter, companyId);
        } catch (CamelExecutionException e) {
            throw e;
        } catch (Exception e) {
            throw new CamelExecutionException("Error processing Procedure", exchange, e);
        }
    }

    private static String requireReferenceId(Reference reference, String label) {
        return requireCanonicalId(
                reference == null ? null : reference.getReferenceElement().getIdPart(), label);
    }

    private static String requireCanonicalId(String value, String label) {
        try {
            UUID parsed = UUID.fromString(value);
            if (!parsed.toString().equals(value)) {
                throw new IllegalArgumentException("non-canonical UUID");
            }
        } catch (IllegalArgumentException | NullPointerException e) {
            throw new EIPException(label + " must use canonical lowercase UUID form", e);
        }
        return value;
    }
}
