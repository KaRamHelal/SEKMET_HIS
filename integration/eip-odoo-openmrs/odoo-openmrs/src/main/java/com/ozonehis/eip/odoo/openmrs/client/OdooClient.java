/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.client;

import static java.util.Arrays.asList;
import static java.util.Collections.emptyMap;
import static java.util.Collections.singletonList;
import static java.util.Collections.singletonMap;

import com.fasterxml.jackson.databind.JsonNode;
import com.ozonehis.eip.odoo.openmrs.Constants;
import com.ozonehis.eip.odoo.openmrs.model.ServiceFulfillmentSelection;
import java.math.BigDecimal;
import java.net.MalformedURLException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeFormatterBuilder;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Pattern;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.apache.xmlrpc.XmlRpcException;
import org.apache.xmlrpc.client.XmlRpcClient;
import org.apache.xmlrpc.client.XmlRpcClientConfigImpl;
import org.hl7.fhir.r4.model.Coding;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.MedicationRequest;
import org.hl7.fhir.r4.model.Period;
import org.hl7.fhir.r4.model.Procedure;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.Resource;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.mysql.watcher.Event;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Slf4j
@Getter
@NoArgsConstructor
@Component
public class OdooClient {

    private static final Pattern ORDERABLE_UUID = Pattern.compile("[0-9A-Fa-f-]{36}");

    private static final Set<String> CLINICAL_REQUEST_RESPONSE_FIELDS = Set.of(
            "status", "resource_type", "resource_uuid", "source_version", "digest",
            "conflict_digest", "state", "detail");

    private static final Set<String> CLINICAL_REQUEST_STATUSES = Set.of(
            "applied", "noop", "noop_older", "mapping_pending", "unpriced",
            "cancelled", "poisoned", "reconciliation_required");

    private static final Set<String> CLINICAL_REQUEST_STATES = Set.of(
            "mapping_pending", "unpriced", "provisional", "cancelled", "poisoned",
            "reconciliation_required");

    private static final Set<String> CLINICAL_REQUEST_DETAILS = Set.of(
            "product_mapping_absent", "patient_mapping_absent", "tariff_not_positive",
            "same_version_digest_conflict", "immutable_correlation_changed",
            "committed_commercial_effect", "cancel_committed_commercial_effect",
            "visit_quotation_committed", "unit_not_product_unit");

    private static final Set<String> BED_OCCUPANCY_RESPONSE_FIELDS = Set.of(
            "disposition", "resource_uuid", "received_revision", "received_digest",
            "stored_revision", "stored_digest", "occupancy_id", "sale_line_id", "adjustment_id");

    private static final Set<String> BED_OCCUPANCY_DISPOSITIONS = Set.of(
            "open", "applied", "noop", "noop_older", "mapping_pending", "coverage_pending",
            "unpriced", "poisoned", "reconciliation_required", "cancelled", "reversed");

    private static final Set<String> DOCTOR_FEE_RESPONSE_FIELDS = Set.of(
            "disposition", "resource_type", "resource_uuid", "received_source_version",
            "received_digest", "stored_source_version", "stored_digest", "sale_line_id",
            "doctor_partner_id", "accrual_move_id", "reversal_move_id", "reason");

    private static final Set<String> DOCTOR_FEE_DISPOSITIONS = Set.of(
            "pending", "not_applicable", "accrued", "reversed", "poisoned", "noop", "noop_older");

    private static final DateTimeFormatter OPENMRS_REST_DATE_TIME = new DateTimeFormatterBuilder()
            .append(DateTimeFormatter.ISO_LOCAL_DATE_TIME)
            .appendOffset("+HHMM", "Z")
            .toFormatter(Locale.ROOT);

    @Value("${odoo.baseUrl}")
    private String url;

    @Value("${odoo.database}")
    private String database;

    @Value("${odoo.username}")
    private String username;

    @Value("${odoo.password}")
    private String password;

    @Value("${eip.crossApplication.connectTimeoutMillis:10000}")
    private int connectTimeoutMillis = 10000;

    @Value("${eip.crossApplication.requestTimeoutMillis:30000}")
    private int requestTimeoutMillis = 30000;

    private Integer uid;

    private XmlRpcClientConfigImpl xmlRpcClientConfig;

    private XmlRpcClient client;

    private static final String SERVER_OBJECT_URL = "%s/xmlrpc/2/object";

    private static final String SERVER_COMMON_URL = "%s/xmlrpc/2/common";

    public OdooClient(String url, String database, String username, String password) {
        this.url = url;
        this.database = database;
        this.username = username;
        this.password = password;
    }

    public void init() {
        if (xmlRpcClientConfig == null) {
            try {
                xmlRpcClientConfig = new XmlRpcClientConfigImpl();
                xmlRpcClientConfig.setEnabledForExtensions(true);
                xmlRpcClientConfig.setServerURL(new URL(String.format(SERVER_OBJECT_URL, getUrl())));
                applyTimeouts(xmlRpcClientConfig);
            } catch (MalformedURLException e) {
                throw new RuntimeException(
                        String.format(
                                "Error occurred while building odoo server url %s error %s", getUrl(), e.getMessage()),
                        e);
            }
        }
        if (client == null) {
            client = new XmlRpcClient();
            client.setConfig(xmlRpcClientConfig);
        }
        // authenticate
        if (uid == null) {
            try {
                XmlRpcClientConfigImpl xmlRpcClientCommonConfig = new XmlRpcClientConfigImpl();
                xmlRpcClientCommonConfig.setServerURL(new URL(String.format(SERVER_COMMON_URL, getUrl())));
                applyTimeouts(xmlRpcClientCommonConfig);
                uid = (Integer) client.execute(
                        xmlRpcClientCommonConfig,
                        "authenticate",
                        asList(getDatabase(), getUsername(), getPassword(), emptyMap()));
            } catch (XmlRpcException | MalformedURLException e) {
                throw new RuntimeException("Cannot authenticate to Odoo server", e);
            }
        }
    }

    public Integer create(String model, List<Map<String, Object>> dataParams) {
        init();

        try {
            return (Integer) client.execute(
                    "execute_kw",
                    asList(getDatabase(), uid, getPassword(), model, Constants.CREATE_METHOD, dataParams));
        } catch (XmlRpcException e) {
            throw new RuntimeException("Error occurred while creating in odoo server error", e);
        }
    }

    public Boolean write(String model, List<Object> dataParams) {
        init();

        try {
            return (Boolean) client.execute(
                    "execute_kw", asList(getDatabase(), uid, getPassword(), model, Constants.WRITE_METHOD, dataParams));
        } catch (XmlRpcException e) {
            throw new RuntimeException("Error occurred while writing to odoo server error", e);
        }
    }

    public Boolean delete(String model, List<Object> dataParams) {
        init();

        try {
            return (Boolean) client.execute(
                    "execute_kw",
                    asList(getDatabase(), uid, getPassword(), model, Constants.UNLINK_METHOD, dataParams));
        } catch (XmlRpcException e) {
            throw new RuntimeException("Error occurred while deleting from odoo server error", e);
        }
    }

    public Object executeAction(String model, String action, List<Integer> ids) {
        init();

        try {
            return client.execute(
                    "execute_kw",
                    asList(getDatabase(), uid, getPassword(), model, action, singletonList(ids)));
        } catch (XmlRpcException e) {
            throw new RuntimeException(
                    String.format("Error occurred while executing Odoo action %s on %s", action, model), e);
        }
    }

    @SuppressWarnings("unchecked")
    public Map<String, Object> applyClinicalFulfillment(Map<String, Object> payload) {
        init();

        try {
            Object result = client.execute(
                    "execute_kw",
                    asList(
                            getDatabase(),
                            uid,
                            getPassword(),
                            Constants.STOCK_PICKING_MODEL,
                            Constants.APPLY_CLINICAL_FULFILLMENT_METHOD,
                            singletonList(payload)));
            if (!(result instanceof Map)) {
                throw new RuntimeException("Odoo clinical fulfillment returned an invalid response");
            }
            Map<String, Object> response = (Map<String, Object>) result;
            Object status = response.get("status");
            if (!List.of("applied", "noop", "noop_older", "poisoned", "blocked").contains(status)) {
                throw new RuntimeException("Odoo clinical fulfillment returned an unknown status");
            }
            if ("blocked".equals(status)) {
                // D229: Odoo retains the visible blocked event; the existing retry
                // rehydrates the current dispense until stock or the unit is corrected.
                log.warn(
                        "Odoo retained blocked clinical fulfillment event={} reason={}",
                        response.get("event_id"),
                        response.get("reason"));
                throw new RuntimeException("Odoo clinical fulfillment is blocked: " + response.get("reason"));
            }
            if ("poisoned".equals(status)) {
                log.error(
                        "Odoo retained terminal clinical fulfillment poison event={} reason={}",
                        response.get("event_id"),
                        response.get("reason"));
            }
            return response;
        } catch (XmlRpcException e) {
            throw new RuntimeException("Error applying clinical fulfillment in Odoo", e);
        }
    }

    @SuppressWarnings("unchecked")
    public Map<String, Object> applyClinicalRequest(
            Resource resource,
            ServiceFulfillmentSelection selection,
            String patientUuid,
            Encounter encounter,
            Integer companyId,
            String action,
            String replacesResourceUuid,
            String medicationUomUuid) {
        Map<String, Object> payload = clinicalRequestPayload(
                resource,
                selection,
                patientUuid,
                encounter,
                companyId,
                action,
                replacesResourceUuid,
                medicationUomUuid);
        init();
        try {
            Object result = client.execute(
                    "execute_kw",
                    asList(
                            getDatabase(), uid, getPassword(),
                            Constants.CLINICAL_REQUEST_MODEL,
                            Constants.APPLY_CLINICAL_REQUEST_METHOD,
                            singletonList(payload)));
            if (!(result instanceof Map)) {
                throw new RuntimeException("Odoo clinical request returned an invalid response");
            }
            Map<String, Object> response = (Map<String, Object>) result;
            return validateClinicalRequestResponse(payload, response);
        } catch (XmlRpcException e) {
            throw new RuntimeException("Error applying clinical request in Odoo", e);
        }
    }

    public Map<String, Object> applyDoctorFee(
            Procedure procedure, ServiceRequest request, Encounter encounter, Integer companyId) {
        return applyDoctorFeePayload(doctorFeePayload(procedure, request, encounter, companyId));
    }

    public Map<String, Object> applyDoctorFeeTombstone(Event event, String operation) {
        return applyDoctorFeePayload(doctorFeeTombstone(event, operation));
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> applyDoctorFeePayload(Map<String, Object> payload) {
        init();
        try {
            Object result = client.execute(
                    "execute_kw",
                    asList(
                            getDatabase(), uid, getPassword(),
                            Constants.SALE_ORDER_LINE_MODEL,
                            Constants.APPLY_DOCTOR_FEE_METHOD,
                            singletonList(payload)));
            if (!(result instanceof Map)) {
                throw new RuntimeException("Odoo doctor fee returned an invalid response");
            }
            return validateDoctorFeeResponse(payload, (Map<String, Object>) result);
        } catch (XmlRpcException error) {
            throw new RuntimeException("Error applying doctor fee in Odoo", error);
        }
    }

    static Map<String, Object> doctorFeePayload(
            Procedure procedure, ServiceRequest request, Encounter encounter, Integer companyId) {
        if (procedure == null || procedure.getStatus() != Procedure.ProcedureStatus.COMPLETED) {
            throw new EIPException("Doctor fee requires one completed Procedure");
        }
        String resourceUuid = requireCanonicalUuid(procedure.getIdElement().getIdPart(), "Procedure");
        long version = sourceVersion(procedure);
        if (procedure.getBasedOn().size() != 1) {
            throw new EIPException("Doctor fee Procedure requires exactly one ServiceRequest");
        }
        String requestUuid = typedReferenceId(
                procedure.getBasedOnFirstRep(), "ServiceRequest", "Procedure request");
        if (request == null || !requestUuid.equals(request.getIdElement().getIdPart())) {
            throw new EIPException("Doctor fee request hydration returned a different ServiceRequest");
        }
        String patientUuid = typedReferenceId(procedure.getSubject(), "Patient", "Procedure patient");
        String encounterUuid = typedReferenceId(procedure.getEncounter(), "Encounter", "Procedure encounter");
        if (!patientUuid.equals(typedReferenceId(request.getSubject(), "Patient", "request patient"))
                || !encounterUuid.equals(typedReferenceId(request.getEncounter(), "Encounter", "request encounter"))) {
            throw new EIPException("Doctor fee Procedure and ServiceRequest correlation differs");
        }
        if (encounter == null || !encounterUuid.equals(encounter.getIdElement().getIdPart())) {
            throw new EIPException("Doctor fee encounter hydration returned a different Encounter");
        }
        String visitUuid = typedReferenceId(encounter.getPartOf(), "Encounter", "encounter visit");
        if (encounter.getLocation().size() != 1) {
            throw new EIPException("Doctor fee requires exactly one encounter location");
        }
        String locationUuid = typedReferenceId(
                encounter.getLocationFirstRep().getLocation(), "Location", "encounter location");
        if (procedure.getPerformer().size() != 1) {
            throw new EIPException("Doctor fee requires exactly one Procedure performer");
        }
        String performerUuid = typedReferenceId(
                procedure.getPerformerFirstRep().getActor(), "Practitioner", "Procedure performer");
        if (!(procedure.getPerformed() instanceof Period performed) || !performed.hasEnd()) {
            throw new EIPException("Doctor fee requires the Procedure completion time");
        }
        if (companyId == null || companyId <= 0) {
            throw new EIPException("Doctor fee requires a positive Odoo company");
        }

        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("operation", "complete");
        payload.put("resource_type", "Procedure");
        payload.put("resource_uuid", resourceUuid);
        payload.put("source_version", version);
        payload.put("patient_uuid", patientUuid);
        payload.put("visit_uuid", visitUuid);
        payload.put("encounter_uuid", encounterUuid);
        payload.put("based_on_resource_type", "ServiceRequest");
        payload.put("based_on_resource_uuid", requestUuid);
        payload.put("performer_provider_uuid", performerUuid);
        payload.put("completed_at", performed.getEnd().toInstant().toString());
        payload.put("company_location_uuid", locationUuid);
        payload.put("company_id", companyId);
        payload.put("digest", digest(payload));
        return payload;
    }

    static Map<String, Object> doctorFeeTombstone(Event event, String operation) {
        if (event == null || (!"void".equals(operation) && !"delete".equals(operation))) {
            throw new EIPException("Doctor fee tombstone operation is unsupported");
        }
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("operation", operation);
        payload.put("resource_type", "Procedure");
        payload.put("resource_uuid", requireCanonicalUuid(event.getIdentifier(), "Procedure"));
        if ("void".equals(operation)) {
            Map<String, Object> state = event.getCurrentState();
            Object voided = state == null ? null : state.get("voided");
            Object dateVoided = state == null ? null : state.get("date_voided");
            if (!(Boolean.TRUE.equals(voided) || (voided instanceof Number && ((Number) voided).intValue() == 1))
                    || !(dateVoided instanceof Number)
                    || ((Number) dateVoided).longValue() < 0) {
                throw new EIPException("Doctor fee void requires its non-negative date_voided version");
            }
            payload.put("source_version", ((Number) dateVoided).longValue());
        }
        payload.put("digest", digest(payload));
        return payload;
    }

    static Map<String, Object> validateDoctorFeeResponse(
            Map<String, Object> payload, Map<String, Object> response) {
        if (!response.keySet().equals(DOCTOR_FEE_RESPONSE_FIELDS)) {
            throw new RuntimeException("Odoo doctor fee returned non-canonical fields");
        }
        String disposition = requiredString(response.get("disposition"), "disposition");
        if (!DOCTOR_FEE_DISPOSITIONS.contains(disposition)
                || !"Procedure".equals(response.get("resource_type"))
                || !payload.get("resource_uuid").equals(response.get("resource_uuid"))
                || !payload.get("digest").equals(response.get("received_digest"))) {
            throw new RuntimeException("Odoo doctor fee returned an invalid acknowledgement");
        }
        Object receivedVersion = response.get("received_source_version");
        if ("delete".equals(payload.get("operation"))) {
            if (!Boolean.FALSE.equals(receivedVersion) || !"poisoned".equals(disposition)) {
                throw new RuntimeException("Odoo doctor fee delete was not retained as poison");
            }
        } else if (!(receivedVersion instanceof Number)
                || ((Number) receivedVersion).longValue() != ((Number) payload.get("source_version")).longValue()) {
            throw new RuntimeException("Odoo doctor fee acknowledged a different source version");
        }
        requirePositiveIdentity(response.get("sale_line_id"), "sale_line_id", true);
        requirePositiveIdentity(response.get("doctor_partner_id"), "doctor_partner_id", true);
        requirePositiveIdentity(response.get("accrual_move_id"), "accrual_move_id", true);
        requirePositiveIdentity(response.get("reversal_move_id"), "reversal_move_id", true);
        Object storedVersion = response.get("stored_source_version");
        Object storedDigest = response.get("stored_digest");
        if (!(Boolean.FALSE.equals(storedVersion) && Boolean.FALSE.equals(storedDigest))) {
            if (!(storedVersion instanceof Number) || ((Number) storedVersion).longValue() < 0) {
                throw new RuntimeException("Odoo doctor fee returned an invalid stored version");
            }
            requiredDigest(storedDigest, "stored_digest");
        }
        Object reason = response.get("reason");
        if (!Boolean.FALSE.equals(reason)
                && (!(reason instanceof String) || ((String) reason).isBlank() || ((String) reason).length() > 80)) {
            throw new RuntimeException("Odoo doctor fee returned an invalid reason");
        }
        if ("accrued".equals(disposition)) {
            requirePositiveIdentity(response.get("sale_line_id"), "sale_line_id", false);
            requirePositiveIdentity(response.get("doctor_partner_id"), "doctor_partner_id", false);
            requirePositiveIdentity(response.get("accrual_move_id"), "accrual_move_id", false);
            if (!Boolean.FALSE.equals(response.get("reversal_move_id"))) {
                throw new RuntimeException("Odoo doctor fee accrual returned a reversal");
            }
        }
        if ("reversed".equals(disposition)) {
            Object accrualMoveId = response.get("accrual_move_id");
            Object reversalMoveId = response.get("reversal_move_id");
            if (Boolean.FALSE.equals(accrualMoveId)) {
                if (!Boolean.FALSE.equals(reversalMoveId)) {
                    throw new RuntimeException("Odoo doctor fee no-effect reversal returned a reversal move");
                }
            } else {
                requirePositiveIdentity(accrualMoveId, "accrual_move_id", false);
                requirePositiveIdentity(reversalMoveId, "reversal_move_id", false);
            }
        }
        return response;
    }

    public Map<String, Object> applyBedOccupancy(JsonNode assignment, JsonNode encounter, Integer companyId) {
        Map<String, Object> payload = bedOccupancyPayload(assignment, encounter, companyId);
        return applyBedOccupancyPayload(payload);
    }

    public Map<String, Object> applyBedOccupancyTombstone(String resourceUuid) {
        return applyBedOccupancyPayload(bedOccupancyTombstone(resourceUuid));
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> applyBedOccupancyPayload(Map<String, Object> payload) {
        init();
        try {
            Object result = client.execute(
                    "execute_kw",
                    asList(
                            getDatabase(), uid, getPassword(),
                            Constants.BED_OCCUPANCY_MODEL,
                            Constants.APPLY_BED_OCCUPANCY_METHOD,
                            singletonList(payload)));
            if (!(result instanceof Map)) {
                throw new RuntimeException("Odoo bed occupancy returned an invalid response");
            }
            return validateBedOccupancyResponse(payload, (Map<String, Object>) result);
        } catch (XmlRpcException error) {
            throw new RuntimeException("Error applying bed occupancy in Odoo", error);
        }
    }

    static Map<String, Object> bedOccupancyPayload(
            JsonNode assignment, JsonNode encounter, Integer companyId) {
        String resourceUuid = requireJsonUuid(assignment, "uuid", "bed assignment");
        int revision = requireNonNegativeInteger(assignment, "revision");
        String patientUuid = requireJsonReference(assignment, "patient", "patient");
        String encounterUuid = requireJsonReference(assignment, "encounter", "encounter");
        if (!encounterUuid.equals(requireJsonUuid(encounter, "uuid", "encounter"))) {
            throw new EIPException("Bed occupancy encounter hydration returned a different resource");
        }
        String visitUuid = requireJsonReference(encounter, "visit", "visit");
        String companyLocationUuid = requireJsonReference(encounter, "location", "encounter location");
        if (companyId == null || companyId <= 0) {
            throw new EIPException("Bed occupancy requires a positive Odoo company");
        }

        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("operation", "upsert");
        payload.put("resource_type", "BedPatientAssignment");
        payload.put("resource_uuid", resourceUuid);
        payload.put("revision", revision);
        payload.put("patient_uuid", patientUuid);
        payload.put("encounter_uuid", encounterUuid);
        payload.put("visit_uuid", visitUuid);
        payload.put("bed_uuid", requireJsonUuid(assignment, "bedUuidSnapshot", "bed"));
        payload.put("bed_type_uuid", requireJsonUuid(assignment, "bedTypeUuidSnapshot", "bed type"));
        payload.put("ward_location_uuid", requireJsonUuid(assignment, "wardLocationUuidSnapshot", "ward location"));
        payload.put("room_location_uuid", optionalJsonUuid(assignment, "roomLocationUuidSnapshot", "room location"));
        payload.put("start_datetime", requireUtcInstant(assignment, "startDatetime"));
        payload.put("end_datetime", optionalUtcInstant(assignment, "endDatetime"));
        payload.put("voided", requireBoolean(assignment, "voided"));
        payload.put("company_location_uuid", companyLocationUuid);
        payload.put("company_id", companyId);
        payload.put("digest", digest(payload));
        return payload;
    }

    static Map<String, Object> bedOccupancyTombstone(String resourceUuid) {
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("operation", "delete");
        payload.put("resource_type", "BedPatientAssignment");
        payload.put("resource_uuid", requireCanonicalUuid(resourceUuid, "bed assignment"));
        payload.put("digest", digest(payload));
        return payload;
    }

    static Map<String, Object> validateBedOccupancyResponse(
            Map<String, Object> payload, Map<String, Object> response) {
        if (!response.keySet().equals(BED_OCCUPANCY_RESPONSE_FIELDS)) {
            throw new RuntimeException("Odoo bed occupancy returned non-canonical fields");
        }
        String disposition = requiredString(response.get("disposition"), "disposition");
        String resourceUuid = requiredString(response.get("resource_uuid"), "resource_uuid");
        String receivedDigest = requiredDigest(response.get("received_digest"), "received_digest");
        if (!BED_OCCUPANCY_DISPOSITIONS.contains(disposition)
                || !resourceUuid.equals(payload.get("resource_uuid"))
                || !receivedDigest.equals(payload.get("digest"))) {
            throw new RuntimeException("Odoo bed occupancy returned an invalid acknowledgement");
        }
        requirePositiveIdentity(response.get("occupancy_id"), "occupancy_id", false);
        requirePositiveIdentity(response.get("sale_line_id"), "sale_line_id", true);
        requirePositiveIdentity(response.get("adjustment_id"), "adjustment_id", true);

        if ("delete".equals(payload.get("operation"))) {
            if (!"poisoned".equals(disposition)
                    || !Boolean.FALSE.equals(response.get("received_revision"))) {
                throw new RuntimeException("Odoo bed occupancy tombstone was not retained as poison");
            }
            validateOptionalStoredVersion(response);
            return response;
        }

        int receivedRevision = requireNonNegativeInteger(response.get("received_revision"), "received_revision");
        int sentRevision = ((Number) payload.get("revision")).intValue();
        int storedRevision = requireNonNegativeInteger(response.get("stored_revision"), "stored_revision");
        String storedDigest = requiredDigest(response.get("stored_digest"), "stored_digest");
        if (receivedRevision != sentRevision) {
            throw new RuntimeException("Odoo bed occupancy acknowledged a different received revision");
        }
        String sentDigest = (String) payload.get("digest");
        if (("noop_older".equals(disposition) && storedRevision <= sentRevision)
                || ("poisoned".equals(disposition)
                        && (storedRevision > sentRevision || storedDigest.equals(sentDigest)))
                || (!Set.of("noop_older", "poisoned").contains(disposition)
                        && (storedRevision != sentRevision || !storedDigest.equals(sentDigest)))) {
            throw new RuntimeException("Odoo bed occupancy returned stale revision or digest lineage");
        }
        validateEffectIdentities(disposition, response);
        return response;
    }

    static Map<String, Object> clinicalRequestPayload(
            Resource resource,
            ServiceFulfillmentSelection selection,
            String patientUuid,
            Encounter encounter,
            Integer companyId,
            String action,
            String replacesResourceUuid,
            String medicationUomUuid) {
        if (!(resource instanceof ServiceRequest) && !(resource instanceof MedicationRequest)) {
            throw new EIPException("Unsupported clinical request resource");
        }
        String resourceType = resource.fhirType();
        String resourceUuid = requireCanonicalUuid(resource.getIdElement().getIdPart(), "request");
        String encounterUuid = requireCanonicalUuid(
                encounter == null ? null : encounter.getIdElement().getIdPart(), "encounter");
        String visitUuid = requireCanonicalUuid(
                referenceId(encounter == null ? null : encounter.getPartOf(), "Encounter visit"), "visit");
        requireCanonicalUuid(
                referenceId(
                        encounter == null || !encounter.hasLocation()
                                ? null
                                : encounter.getLocationFirstRep().getLocation(),
                        "Encounter location"),
                "encounter location");
        String canonicalPatientUuid = requireCanonicalUuid(patientUuid, "patient");
        if (companyId == null || companyId <= 0) {
            throw new EIPException("Clinical request requires a positive Odoo company");
        }
        if (!"upsert".equals(action) && !"cancel".equals(action)) {
            throw new EIPException("Clinical request action is unsupported");
        }

        long sourceVersion = sourceVersion(resource);
        String orderableUuid;
        String display;
        BigDecimal quantity;
        Object uomExternalId;
        if (resource instanceof ServiceRequest request) {
            orderableUuid = request.getCode().getCoding().stream()
                    .filter(coding -> !coding.hasSystem() && coding.hasCode())
                    .map(Coding::getCode)
                    .findFirst()
                    .map(value -> requireOrderableUuid(value, "ServiceRequest orderable"))
                    .orElseThrow(() -> new EIPException("ServiceRequest requires its native OpenMRS UUID coding"));
            display = request.getCode().hasText()
                    ? request.getCode().getText()
                    : request.getCode().getCoding().stream()
                            .filter(coding -> orderableUuid.equals(coding.getCode()))
                            .map(Coding::getDisplay)
                            .findFirst()
                            .orElse(null);
            quantity = BigDecimal.ONE;
            uomExternalId = Boolean.FALSE;
            if (medicationUomUuid != null) {
                throw new EIPException("ServiceRequest uses its mapped product UOM");
            }
        } else {
            MedicationRequest request = (MedicationRequest) resource;
            orderableUuid = requireOrderableUuid(
                    referenceId(request.getMedicationReference(), "MedicationRequest medication"), "drug");
            display = request.getMedicationReference().getDisplay();
            if (!request.hasDispenseRequest()
                    || !request.getDispenseRequest().hasQuantity()
                    || request.getDispenseRequest().getQuantity().getValue() == null) {
                throw new EIPException("MedicationRequest requires a dispense quantity");
            }
            quantity = request.getDispenseRequest().getQuantity().getValue();
            if (medicationUomUuid == null
                    || !medicationUomUuid.matches("[0-9A-Za-z-]{36}")) {
                throw new EIPException("MedicationRequest requires its native OpenMRS quantity unit UUID");
            }
            uomExternalId = "init." + medicationUomUuid;
        }
        if (display == null || display.isBlank() || !display.equals(display.trim())) {
            throw new EIPException("Clinical request display must be non-empty and trimmed");
        }
        if (quantity.signum() <= 0) {
            throw new EIPException("Clinical request quantity must be positive");
        }

        String location = selection.serviceLocation();
        int separator = location.indexOf(':');
        if (separator < 1 || separator == location.length() - 1) {
            throw new EIPException("Clinical request service location is invalid");
        }
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("action", action);
        payload.put("resource_type", resourceType);
        payload.put("resource_uuid", resourceUuid);
        payload.put("source_version", sourceVersion);
        payload.put("patient_uuid", canonicalPatientUuid);
        payload.put("visit_uuid", visitUuid);
        payload.put("encounter_uuid", encounterUuid);
        payload.put("orderable_uuid", orderableUuid);
        payload.put("display", display);
        payload.put("quantity", quantity.doubleValue());
        payload.put("uom_external_id", uomExternalId);
        payload.put("fulfillment_destination", selection.fulfillmentDestination());
        payload.put(
                "operating_organization_id",
                selection.operatingOrganization() == null
                        ? Boolean.FALSE
                        : Integer.valueOf(selection.operatingOrganization()));
        payload.put("service_location_kind", location.substring(0, separator));
        payload.put("service_location", location.substring(separator + 1));
        payload.put("billing_responsibility", selection.billingResponsibility());
        payload.put(
                "specimen_collection_location",
                selection.specimenCollectionLocation() == null
                        ? Boolean.FALSE
                        : selection.specimenCollectionLocation());
        payload.put("replaces_resource_type", replacesResourceUuid == null ? Boolean.FALSE : resourceType);
        payload.put(
                "replaces_resource_uuid",
                replacesResourceUuid == null
                        ? Boolean.FALSE
                        : requireCanonicalUuid(replacesResourceUuid, "replaced request"));
        payload.put("company_id", companyId);
        payload.put("digest", digest(payload));
        return payload;
    }

    static Map<String, Object> validateClinicalRequestResponse(
            Map<String, Object> payload, Map<String, Object> response) {
        if (!response.keySet().equals(CLINICAL_REQUEST_RESPONSE_FIELDS)) {
            throw new RuntimeException("Odoo clinical request returned non-canonical fields");
        }
        String status = requiredString(response.get("status"), "status");
        String state = requiredString(response.get("state"), "state");
        String resourceType = requiredString(response.get("resource_type"), "resource_type");
        String resourceUuid = requiredString(response.get("resource_uuid"), "resource_uuid");
        String storedVersionText = requiredString(response.get("source_version"), "source_version");
        String storedDigest = requiredString(response.get("digest"), "digest");
        if (!CLINICAL_REQUEST_STATUSES.contains(status)
                || !CLINICAL_REQUEST_STATES.contains(state)
                || !resourceType.equals(payload.get("resource_type"))
                || !resourceUuid.equals(payload.get("resource_uuid"))
                || !storedVersionText.matches("[0-9]+")
                || !storedDigest.matches("[0-9a-f]{64}")) {
            throw new RuntimeException("Odoo clinical request returned an invalid acknowledgement");
        }
        long sentVersion = ((Number) payload.get("source_version")).longValue();
        long storedVersion;
        try {
            storedVersion = Long.parseLong(storedVersionText);
        } catch (NumberFormatException error) {
            throw new RuntimeException("Odoo clinical request source version is outside the supported range", error);
        }
        String sentDigest = (String) payload.get("digest");
        Object conflictDigest = response.get("conflict_digest");
        Object detail = response.get("detail");
        if (!(detail instanceof Boolean && Boolean.FALSE.equals(detail))
                && (!(detail instanceof String) || !CLINICAL_REQUEST_DETAILS.contains(detail))) {
            throw new RuntimeException("Odoo clinical request returned an invalid detail");
        }
        if ("poisoned".equals(status)) {
            if (!"poisoned".equals(state)
                    || !sentDigest.equals(conflictDigest)
                    || storedVersion > sentVersion
                    || storedDigest.equals(sentDigest)) {
                throw new RuntimeException("Odoo clinical request poison is not bound to the sent payload");
            }
        } else {
            if (!Boolean.FALSE.equals(conflictDigest)) {
                throw new RuntimeException("Odoo clinical request returned an unexpected conflict digest");
            }
            boolean older = "noop_older".equals(status);
            if ((older && storedVersion <= sentVersion)
                    || (!older && storedVersion != sentVersion)
                    || (!older && !storedDigest.equals(sentDigest))) {
                throw new RuntimeException("Odoo clinical request version or digest acknowledgement is stale");
            }
        }
        if (("applied".equals(status) && !"provisional".equals(state))
                || (Set.of("mapping_pending", "unpriced", "cancelled", "reconciliation_required")
                        .contains(status)
                        && !status.equals(state))) {
            throw new RuntimeException("Odoo clinical request status and state are inconsistent");
        }
        return response;
    }

    private static String requireJsonReference(JsonNode resource, String field, String label) {
        JsonNode reference = resource == null ? null : resource.get(field);
        return requireJsonUuid(reference, "uuid", label);
    }

    private static String requireJsonUuid(JsonNode resource, String field, String label) {
        JsonNode value = resource == null ? null : resource.get(field);
        return requireCanonicalUuid(
                value != null && value.isTextual() ? value.textValue() : null, label);
    }

    private static Object optionalJsonUuid(JsonNode resource, String field, String label) {
        JsonNode value = resource == null ? null : resource.get(field);
        if (value == null || value.isNull()) {
            return Boolean.FALSE;
        }
        return requireCanonicalUuid(value.isTextual() ? value.textValue() : null, label);
    }

    private static int requireNonNegativeInteger(JsonNode resource, String field) {
        JsonNode value = resource == null ? null : resource.get(field);
        if (value == null || !value.isIntegralNumber() || !value.canConvertToInt() || value.intValue() < 0) {
            throw new EIPException("Bed occupancy requires a non-negative integer " + field);
        }
        return value.intValue();
    }

    private static int requireNonNegativeInteger(Object value, String field) {
        if (!(value instanceof Number number)
                || number.doubleValue() != number.intValue()
                || number.intValue() < 0) {
            throw new RuntimeException("Odoo bed occupancy returned an invalid " + field);
        }
        return number.intValue();
    }

    private static boolean requireBoolean(JsonNode resource, String field) {
        JsonNode value = resource == null ? null : resource.get(field);
        if (value == null || !value.isBoolean()) {
            throw new EIPException("Bed occupancy requires boolean " + field);
        }
        return value.booleanValue();
    }

    private static String requireUtcInstant(JsonNode resource, String field) {
        JsonNode value = resource == null ? null : resource.get(field);
        if (value == null || !value.isTextual()) {
            throw new EIPException("Bed occupancy requires " + field);
        }
        return normalizeInstant(value.textValue(), field);
    }

    private static Object optionalUtcInstant(JsonNode resource, String field) {
        JsonNode value = resource == null ? null : resource.get(field);
        if (value == null || value.isNull()) {
            return Boolean.FALSE;
        }
        if (!value.isTextual()) {
            throw new EIPException("Bed occupancy requires an offset timestamp for " + field);
        }
        return normalizeInstant(value.textValue(), field);
    }

    private static String normalizeInstant(String value, String field) {
        try {
            try {
                return Instant.parse(value).toString();
            } catch (DateTimeParseException ignored) {
                return OffsetDateTime.parse(value, OPENMRS_REST_DATE_TIME)
                        .toInstant()
                        .toString();
            }
        } catch (DateTimeParseException | NullPointerException error) {
            throw new EIPException("Bed occupancy requires an offset timestamp for " + field, error);
        }
    }

    private static String requiredDigest(Object value, String field) {
        if (!(value instanceof String digest) || !digest.matches("[0-9a-f]{64}")) {
            throw new RuntimeException("Odoo bed occupancy returned an invalid " + field);
        }
        return digest;
    }

    private static void requirePositiveIdentity(Object value, String field, boolean allowFalse) {
        if (allowFalse && Boolean.FALSE.equals(value)) {
            return;
        }
        if (!(value instanceof Number number)
                || number.doubleValue() != number.intValue()
                || number.intValue() <= 0) {
            throw new RuntimeException("Odoo bed occupancy returned an invalid " + field);
        }
    }

    private static void validateOptionalStoredVersion(Map<String, Object> response) {
        Object storedRevision = response.get("stored_revision");
        Object storedDigest = response.get("stored_digest");
        if (Boolean.FALSE.equals(storedRevision) && Boolean.FALSE.equals(storedDigest)) {
            return;
        }
        requireNonNegativeInteger(storedRevision, "stored_revision");
        requiredDigest(storedDigest, "stored_digest");
    }

    private static void validateEffectIdentities(String disposition, Map<String, Object> response) {
        Object saleLine = response.get("sale_line_id");
        Object adjustment = response.get("adjustment_id");
        if (Set.of("open", "mapping_pending", "coverage_pending", "unpriced", "cancelled")
                        .contains(disposition)
                && (!Boolean.FALSE.equals(saleLine) || !Boolean.FALSE.equals(adjustment))) {
            throw new RuntimeException("Odoo bed occupancy no-effect state returned commercial identities");
        }
        if (Set.of("applied", "reconciliation_required", "reversed").contains(disposition)) {
            requirePositiveIdentity(saleLine, "sale_line_id", false);
        }
        if ("applied".equals(disposition) && !Boolean.FALSE.equals(adjustment)) {
            throw new RuntimeException("Odoo bed occupancy applied state returned an adjustment identity");
        }
        if ("reversed".equals(disposition)) {
            requirePositiveIdentity(adjustment, "adjustment_id", false);
        }
    }

    private static long sourceVersion(Resource resource) {
        String version = resource.hasMeta() ? resource.getMeta().getVersionId() : null;
        if (version == null || !version.matches("[0-9]+")) {
            throw new EIPException("Clinical request requires a numeric FHIR source version");
        }
        try {
            return Long.parseLong(version);
        } catch (NumberFormatException error) {
            throw new EIPException("Clinical request FHIR source version is outside the supported range", error);
        }
    }

    private static String referenceId(Reference reference, String label) {
        if (reference == null || !reference.hasReference()) {
            throw new EIPException(label + " requires a relative reference");
        }
        String value = reference.getReference();
        int separator = value.indexOf('/');
        if (separator < 1 || separator != value.lastIndexOf('/') || separator == value.length() - 1) {
            throw new EIPException(label + " requires a relative reference");
        }
        return value.substring(separator + 1);
    }

    private static String typedReferenceId(Reference reference, String resourceType, String label) {
        if (reference == null || !reference.hasReference()) {
            throw new EIPException(label + " requires a relative " + resourceType + " reference");
        }
        String value = reference.getReference();
        String prefix = resourceType + "/";
        if (!value.startsWith(prefix) || value.indexOf('/', prefix.length()) >= 0) {
            throw new EIPException(label + " requires a relative " + resourceType + " reference");
        }
        return requireCanonicalUuid(value.substring(prefix.length()), label);
    }

    /** An orderable is an OpenMRS concept or drug UUID; CIEL concepts use the 36-character form 785AAAA... (D237). */
    private static String requireOrderableUuid(String value, String label) {
        if (value == null || !ORDERABLE_UUID.matcher(value).matches()) {
            throw new EIPException("Clinical request " + label + " must be an OpenMRS UUID");
        }
        return value;
    }

    private static String requireCanonicalUuid(String value, String label) {
        try {
            String canonical = UUID.fromString(value).toString();
            if (!canonical.equals(value)) {
                throw new IllegalArgumentException();
            }
            return value;
        } catch (NullPointerException | IllegalArgumentException error) {
            throw new EIPException("Clinical request " + label + " must be a canonical lowercase UUID", error);
        }
    }

    private static String requiredString(Object value, String field) {
        if (!(value instanceof String text) || text.isBlank()) {
            throw new RuntimeException("Odoo clinical request returned an invalid " + field);
        }
        return text;
    }

    private static String digest(Map<String, Object> payload) {
        StringBuilder canonical = new StringBuilder();
        payload.forEach((key, value) -> canonical.append(key).append('=').append(value).append('\n'));
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(canonical.toString().getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException error) {
            throw new IllegalStateException("JVM does not provide SHA-256", error);
        }
    }

    public Object[] searchAndRead(String model, List<Object> criteria, List<String> fields) {
        init();

        try {
            List<Object> params = new ArrayList<>();
            params.add(getDatabase());
            params.add(uid);
            params.add(getPassword());
            params.add(model);
            params.add(Constants.SEARCH_READ_METHOD);
            params.add(singletonList(criteria));
            if (fields != null) {
                params.add(singletonMap("fields", fields));
            }

            return (Object[]) client.execute("execute_kw", params);
        } catch (XmlRpcException e) {
            throw new RuntimeException("Error occurred while searchAndRead from odoo server error", e);
        }
    }

    public Object[] search(String model, List<Object> criteria) {
        init();

        try {
            return (Object[]) client.execute(
                    "execute_kw",
                    asList(
                            getDatabase(),
                            uid,
                            getPassword(),
                            model,
                            Constants.SEARCH_METHOD,
                            singletonList(singletonList(criteria))));
        } catch (XmlRpcException e) {
            throw new RuntimeException("Error occurred while searching from odoo server error", e);
        }
    }

    public Object[] searchEgyptianState(String code, Integer countryId) {
        init();
        try {
            return (Object[]) client.execute(
                    "execute_kw",
                    asList(getDatabase(), uid, getPassword(), Constants.COUNTRY_STATE_MODEL,
                            Constants.SEARCH_METHOD,
                            singletonList(asList(asList("code", "=", code), asList("country_id", "=", countryId)))));
        } catch (XmlRpcException e) {
            throw new RuntimeException("Error occurred while resolving an Egyptian state in Odoo", e);
        }
    }

    private void applyTimeouts(XmlRpcClientConfigImpl config) {
        if (connectTimeoutMillis != 10000 || requestTimeoutMillis != 30000) {
            throw new IllegalStateException("Cross-application calls require the canonical 10000/30000 ms policy");
        }
        config.setConnectionTimeout(connectTimeoutMillis);
        config.setReplyTimeout(requestTimeoutMillis);
    }
}
