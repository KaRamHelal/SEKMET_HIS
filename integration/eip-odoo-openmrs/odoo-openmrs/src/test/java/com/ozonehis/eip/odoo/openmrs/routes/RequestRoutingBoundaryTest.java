/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.routes;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.ozonehis.eip.odoo.openmrs.client.OdooClient;
import com.ozonehis.eip.odoo.openmrs.processors.MedicalSupplyDispenseProcessor;
import com.ozonehis.eip.odoo.openmrs.processors.MedicationDispenseProcessor;
import com.ozonehis.eip.odoo.openmrs.processors.MedicationRequestProcessor;
import com.ozonehis.eip.odoo.openmrs.processors.ServiceRequestProcessor;
import java.io.InputStream;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.time.Instant;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.concurrent.atomic.AtomicBoolean;
import org.apache.camel.CamelExecutionException;
import org.apache.camel.impl.DefaultCamelContext;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.Period;
import org.hl7.fhir.r4.model.Procedure;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.junit.jupiter.api.Test;
import org.mockito.Mockito;
import org.openmrs.eip.mysql.watcher.Event;
import org.springframework.test.util.ReflectionTestUtils;

class RequestRoutingBoundaryTest {

    private static final String ASSIGNMENT_UUID = "08f34e6a-2dd7-4eb7-a617-3416b2f6c003";

    private static final String PATIENT_UUID = "9a936e42-904d-4d9d-a92e-e910245c0435";

    private static final String ENCOUNTER_UUID = "68f6b0f0-50d6-43a8-b542-4337a61c65ea";

    private static final String VISIT_UUID = "fe773f13-aead-44f2-9801-84f20d051d5f";

    private static final String BED_UUID = "fa36557d-f9c0-4f8b-aaac-86af950af035";

    private static final String BED_TYPE_UUID = "b6f993bc-7f63-4d43-a867-651b34caa14c";

    private static final String WARD_UUID = "9f7c7955-1000-47c7-ae20-a78dcd3883a3";

    private static final String ROOM_UUID = "b32451ac-6ea2-47a1-9433-a6dd1599a214";

    private static final String COMPANY_LOCATION_UUID = "7f65d926-57d6-4402-ae10-a5b3bcbf7986";

    private static final ObjectMapper MAPPER = new ObjectMapper();

    @Test
    void shouldRejectWrongBodyTypeAtBothRequestRoutes() throws Exception {
        ServiceRequestRouting serviceRequestRouting = new ServiceRequestRouting();
        serviceRequestRouting.setServiceRequestProcessor(Mockito.mock(ServiceRequestProcessor.class));
        MedicationRequestRouting medicationRequestRouting = new MedicationRequestRouting();
        medicationRequestRouting.setMedicationRequestProcessor(Mockito.mock(MedicationRequestProcessor.class));

        try (DefaultCamelContext context = new DefaultCamelContext()) {
            context.addRoutes(serviceRequestRouting);
            context.addRoutes(medicationRequestRouting);
            context.start();

            assertThrows(
                    CamelExecutionException.class,
                    () -> context.createProducerTemplate().requestBody("direct:fhir-servicerequest", "wrong"));
            assertThrows(
                    CamelExecutionException.class,
                    () -> context.createProducerTemplate().requestBody("direct:fhir-medicationrequest", "wrong"));
        }
    }

    @Test
    void shouldKeepBedOccupancyInsideTheExistingRawDestination() throws Exception {
        Properties main = resourceProperties("config/application.properties");
        Properties test = resourceProperties("application-test.properties");
        assertEquals(
                "${EIP_WATCHED_TABLES:medication_dispense,medical_supply_dispense,bed_patient_assignment_map}",
                main.getProperty("eip.watchedTables"));
        assertEquals(
                "medication_dispense,medical_supply_dispense,bed_patient_assignment_map",
                test.getProperty("eip.watchedTables"));
        assertEquals(
                "direct:clinical-fulfillment-db-event",
                test.getProperty("db-event.destinations"));
        assertEquals(
                "52a447d3-a64a-11e3-9aeb-50e549534c5e",
                main.getProperty("eip.test.order.type.uuid"));
        assertEquals(
                "80a9242f-bf45-4f7d-9654-8b7fd7412532",
                main.getProperty("eip.imaging.order.type.uuid"));
        assertEquals(
                "4237a01f-29c5-4167-9d8e-96d6e590aa33",
                main.getProperty("eip.procedure.order.type.uuid"));
        assertEquals(
                "f1b63696-2b6c-11ec-8d3d-0242ac130003",
                main.getProperty("eip.referral.order.type.uuid"));

        ClinicalFulfillmentRouting routing = new ClinicalFulfillmentRouting();
        ReflectionTestUtils.setField(
                routing, "medicationDispenseProcessor", Mockito.mock(MedicationDispenseProcessor.class));
        ReflectionTestUtils.setField(
                routing, "medicalSupplyDispenseProcessor", Mockito.mock(MedicalSupplyDispenseProcessor.class));
        AtomicBoolean invoked = new AtomicBoolean();
        Class<?> processorClass = Class.forName(
                "com.ozonehis.eip.odoo.openmrs.processors.BedOccupancyProcessor");
        Object processor = Mockito.mock(
                processorClass,
                invocation -> {
                    if ("process".equals(invocation.getMethod().getName())) {
                        invoked.set(true);
                    }
                    return null;
                });
        ReflectionTestUtils.setField(routing, "bedOccupancyProcessor", processor);

        Event event = new Event();
        event.setTableName("bed_patient_assignment_map");
        event.setIdentifier(ASSIGNMENT_UUID);
        event.setOperation("u");
        try (DefaultCamelContext context = new DefaultCamelContext()) {
            context.addRoutes(routing);
            context.start();
            context.createProducerTemplate().requestBody("direct:clinical-fulfillment-db-event", event);
        }
        assertTrue(invoked.get());
    }

    @Test
    void shouldBindTheExactOccupancyPayloadTombstoneAndAcknowledgement() throws Exception {
        Method payloadMethod = OdooClient.class.getDeclaredMethod(
                "bedOccupancyPayload", JsonNode.class, JsonNode.class, Integer.class);
        Method tombstoneMethod = OdooClient.class.getDeclaredMethod(
                "bedOccupancyTombstone", String.class);
        Method responseMethod = OdooClient.class.getDeclaredMethod(
                "validateBedOccupancyResponse", Map.class, Map.class);
        payloadMethod.setAccessible(true);
        tombstoneMethod.setAccessible(true);
        responseMethod.setAccessible(true);

        @SuppressWarnings("unchecked")
        Map<String, Object> payload = (Map<String, Object>) payloadMethod.invoke(
                null, MAPPER.readTree(assignmentJson()), MAPPER.readTree(encounterJson()), 7);
        assertEquals(
                List.of(
                        "operation", "resource_type", "resource_uuid", "revision",
                        "patient_uuid", "encounter_uuid", "visit_uuid", "bed_uuid",
                        "bed_type_uuid", "ward_location_uuid", "room_location_uuid",
                        "start_datetime", "end_datetime", "voided",
                        "company_location_uuid", "company_id", "digest"),
                List.copyOf(payload.keySet()));
        assertEquals("upsert", payload.get("operation"));
        assertEquals("BedPatientAssignment", payload.get("resource_type"));
        assertEquals(11, payload.get("revision"));
        assertEquals("2026-09-12T01:02:03Z", payload.get("start_datetime"));
        assertEquals(Boolean.FALSE, payload.get("end_datetime"));
        assertEquals(64, ((String) payload.get("digest")).length());

        Map<String, Object> response = new LinkedHashMap<>();
        response.put("disposition", "open");
        response.put("resource_uuid", ASSIGNMENT_UUID);
        response.put("received_revision", 11);
        response.put("received_digest", payload.get("digest"));
        response.put("stored_revision", 11);
        response.put("stored_digest", payload.get("digest"));
        response.put("occupancy_id", 41);
        response.put("sale_line_id", false);
        response.put("adjustment_id", false);
        assertEquals(response, responseMethod.invoke(null, payload, response));

        Map<String, Object> invalid = new LinkedHashMap<>(response);
        invalid.put("unapproved_field", false);
        InvocationTargetException error = assertThrows(
                InvocationTargetException.class,
                () -> responseMethod.invoke(null, payload, invalid));
        assertTrue(error.getCause() instanceof RuntimeException);

        @SuppressWarnings("unchecked")
        Map<String, Object> tombstone =
                (Map<String, Object>) tombstoneMethod.invoke(null, ASSIGNMENT_UUID);
        assertEquals(
                List.of("operation", "resource_type", "resource_uuid", "digest"),
                List.copyOf(tombstone.keySet()));
        assertEquals("delete", tombstone.get("operation"));
        assertEquals(64, ((String) tombstone.get("digest")).length());

        Map<String, Object> poison = new LinkedHashMap<>();
        poison.put("disposition", "poisoned");
        poison.put("resource_uuid", ASSIGNMENT_UUID);
        poison.put("received_revision", false);
        poison.put("received_digest", tombstone.get("digest"));
        poison.put("stored_revision", false);
        poison.put("stored_digest", false);
        poison.put("occupancy_id", 42);
        poison.put("sale_line_id", false);
        poison.put("adjustment_id", false);
        assertEquals(poison, responseMethod.invoke(null, tombstone, poison));
    }

    @Test
    void shouldBindTheExactDoctorFeePayloadTombstoneAndAcknowledgement() throws Exception {
        Method payloadMethod = OdooClient.class.getDeclaredMethod(
                "doctorFeePayload", Procedure.class, ServiceRequest.class, Encounter.class, Integer.class);
        Method tombstoneMethod = OdooClient.class.getDeclaredMethod(
                "doctorFeeTombstone", Event.class, String.class);
        Method responseMethod = OdooClient.class.getDeclaredMethod(
                "validateDoctorFeeResponse", Map.class, Map.class);
        payloadMethod.setAccessible(true);
        tombstoneMethod.setAccessible(true);
        responseMethod.setAccessible(true);

        Procedure procedure = new Procedure();
        procedure.setId("8bc9f5e2-1d4e-47a7-9e4f-0ecb74397b65");
        procedure.getMeta().setVersionId("3");
        procedure.setStatus(Procedure.ProcedureStatus.COMPLETED);
        procedure.setSubject(new Reference("Patient/" + PATIENT_UUID));
        procedure.setEncounter(new Reference("Encounter/" + ENCOUNTER_UUID));
        procedure.addBasedOn(new Reference("ServiceRequest/4237a01f-29c5-4167-9d8e-96d6e590aa33"));
        procedure.addPerformer().setActor(new Reference("Practitioner/78fc767c-1b02-4fd9-8e6e-7889c28356a8"));
        procedure.setPerformed(new Period().setEnd(Date.from(Instant.parse("2026-09-12T01:02:03Z"))));
        ServiceRequest request = new ServiceRequest();
        request.setId("4237a01f-29c5-4167-9d8e-96d6e590aa33");
        request.setSubject(new Reference("Patient/" + PATIENT_UUID));
        request.setEncounter(new Reference("Encounter/" + ENCOUNTER_UUID));
        Encounter encounter = new Encounter();
        encounter.setId(ENCOUNTER_UUID);
        encounter.setPartOf(new Reference("Encounter/" + VISIT_UUID));
        encounter.addLocation().setLocation(new Reference("Location/" + COMPANY_LOCATION_UUID));
        @SuppressWarnings("unchecked")
        Map<String, Object> payload = (Map<String, Object>) payloadMethod.invoke(
                null, procedure, request, encounter, 7);
        assertEquals(
                List.of(
                        "operation", "resource_type", "resource_uuid", "source_version",
                        "patient_uuid", "visit_uuid", "encounter_uuid",
                        "based_on_resource_type", "based_on_resource_uuid",
                        "performer_provider_uuid", "completed_at",
                        "company_location_uuid", "company_id", "digest"),
                List.copyOf(payload.keySet()));
        assertEquals("complete", payload.get("operation"));
        assertEquals("Procedure", payload.get("resource_type"));
        assertEquals(3L, payload.get("source_version"));
        assertEquals("2026-09-12T01:02:03Z", payload.get("completed_at"));

        Map<String, Object> response = doctorFeeResponse(payload, "accrued");
        assertEquals(response, responseMethod.invoke(null, payload, response));
        Map<String, Object> invalid = new LinkedHashMap<>(response);
        invalid.put("unexpected", false);
        assertThrows(InvocationTargetException.class, () -> responseMethod.invoke(null, payload, invalid));

        Event physicalDelete = new Event();
        physicalDelete.setIdentifier("8bc9f5e2-1d4e-47a7-9e4f-0ecb74397b65");
        @SuppressWarnings("unchecked")
        Map<String, Object> deleted = (Map<String, Object>) tombstoneMethod.invoke(null, physicalDelete, "delete");
        assertEquals(List.of("operation", "resource_type", "resource_uuid", "digest"), List.copyOf(deleted.keySet()));

        Event softVoid = new Event();
        softVoid.setIdentifier("8bc9f5e2-1d4e-47a7-9e4f-0ecb74397b65");
        softVoid.setCurrentState(Map.of("voided", 1, "date_voided", 1789160400000L));
        @SuppressWarnings("unchecked")
        Map<String, Object> voided = (Map<String, Object>) tombstoneMethod.invoke(null, softVoid, "void");
        assertEquals(List.of("operation", "resource_type", "resource_uuid", "source_version", "digest"), List.copyOf(voided.keySet()));
        assertEquals(1789160400000L, voided.get("source_version"));

        Map<String, Object> noEffectReversal = doctorFeeResponse(voided, "reversed");
        noEffectReversal.put("sale_line_id", 41);
        noEffectReversal.put("doctor_partner_id", false);
        noEffectReversal.put("accrual_move_id", false);
        noEffectReversal.put("reversal_move_id", false);
        assertEquals(noEffectReversal, responseMethod.invoke(null, voided, noEffectReversal));
    }

    private Map<String, Object> doctorFeeResponse(Map<String, Object> payload, String disposition) {
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("disposition", disposition);
        response.put("resource_type", payload.get("resource_type"));
        response.put("resource_uuid", payload.get("resource_uuid"));
        response.put("received_source_version", payload.get("source_version"));
        response.put("received_digest", payload.get("digest"));
        response.put("stored_source_version", payload.get("source_version"));
        response.put("stored_digest", payload.get("digest"));
        response.put("sale_line_id", 41);
        response.put("doctor_partner_id", 42);
        response.put("accrual_move_id", 43);
        response.put("reversal_move_id", false);
        response.put("reason", false);
        return response;
    }

    private Properties resourceProperties(String name) throws Exception {
        Properties properties = new Properties();
        try (InputStream input = getClass().getClassLoader().getResourceAsStream(name)) {
            if (input == null) {
                throw new IllegalStateException("Missing test resource " + name);
            }
            properties.load(input);
        }
        return properties;
    }

    private String assignmentJson() {
        return """
                {
                  "uuid": "%s",
                  "revision": 11,
                  "patient": {"uuid": "%s"},
                  "encounter": {"uuid": "%s"},
                  "bedUuidSnapshot": "%s",
                  "bedTypeUuidSnapshot": "%s",
                  "wardLocationUuidSnapshot": "%s",
                  "roomLocationUuidSnapshot": "%s",
                  "startDatetime": "2026-09-12T01:02:03Z",
                  "endDatetime": null,
                  "voided": false
                }
                """
                .formatted(
                        ASSIGNMENT_UUID,
                        PATIENT_UUID,
                        ENCOUNTER_UUID,
                        BED_UUID,
                        BED_TYPE_UUID,
                        WARD_UUID,
                        ROOM_UUID);
    }

    private String encounterJson() {
        return """
                {
                  "uuid": "%s",
                  "visit": {"uuid": "%s"},
                  "location": {"uuid": "%s"}
                }
                """
                .formatted(ENCOUNTER_UUID, VISIT_UUID, COMPANY_LOCATION_UUID);
    }
}
