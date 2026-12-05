/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.senaite.handlers.openmrs;

import static com.ozonehis.eip.openmrs.senaite.Constants.SERVICE_REQUEST_PREFIX;

import ca.uhn.fhir.rest.api.MethodOutcome;
import ca.uhn.fhir.rest.api.SummaryEnum;
import ca.uhn.fhir.rest.client.api.IGenericClient;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Collections;
import java.util.Date;
import java.util.List;
import java.util.UUID;
import lombok.Setter;
import lombok.extern.slf4j.Slf4j;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.Coding;
import org.hl7.fhir.r4.model.DateTimeType;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.Observation;
import org.hl7.fhir.r4.model.Quantity;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.hl7.fhir.r4.model.StringType;
import org.hl7.fhir.r4.model.Type;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.fhir.security.TokenCache;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Slf4j
@Setter
@Component
public class ObservationHandler {

    private static final ObjectMapper OBJECT_MAPPER = new ObjectMapper();

    @Autowired
    private IGenericClient openmrsFhirClient;

    @Value("${openmrs.baseUrl}")
    private String openmrsBaseUrl;

    @Value("${openmrs.username}")
    private String openmrsUsername;

    @Value("${openmrs.password}")
    private String openmrsPassword;

    @Value("${oauth.enabled:false}")
    private boolean isOauthEnabled;

    @Autowired(required = false)
    private TokenCache tokenCache;

    private HttpClient openmrsRestClient = HttpClient.newHttpClient();

    public Observation getObservationByCodeSubjectEncounterAndDate(
            String codeID, String subjectID, String encounterID, String observationDate) {
        Bundle bundle = openmrsFhirClient
                .search()
                .forResource(Observation.class)
                .where(Observation.CODE.exactly().code(codeID))
                .and(Observation.SUBJECT.hasId(subjectID))
                .and(Observation.ENCOUNTER.hasId(encounterID))
                .summaryMode(SummaryEnum.DATA)
                .returnBundle(Bundle.class)
                .execute();

        log.debug("ObservationHandler: Observation getObservationByCodeSubjectEncounterAndDate {}", bundle.getId());

        return bundle.getEntry().stream()
                .map(Bundle.BundleEntryComponent::getResource)
                .filter(Observation.class::isInstance)
                .map(Observation.class::cast)
                .filter(observation -> matchesObservationDate(observation, observationDate))
                .findFirst()
                .orElse(null);
    }

    public Observation getLegacyObservationByNativeFacts(
            String codeID, String subjectID, String encounterID, String observationDate, String observationValue) {
        List<Observation> observations = openmrsFhirClient
                .search()
                .forResource(Observation.class)
                .where(Observation.CODE.exactly().code(codeID))
                .and(Observation.SUBJECT.hasId(subjectID))
                .and(Observation.ENCOUNTER.hasId(encounterID))
                .summaryMode(SummaryEnum.DATA)
                .returnBundle(Bundle.class)
                .execute()
                .getEntry()
                .stream()
                .map(Bundle.BundleEntryComponent::getResource)
                .filter(Observation.class::isInstance)
                .map(Observation.class::cast)
                .toList();

        List<Observation> matching = observations.stream()
                .filter(observation -> matchesObservationDate(observation, observationDate))
                .filter(observation -> matchesObservationValue(observation, observationValue))
                .toList();
        if (matching.stream().anyMatch(Observation::hasBasedOn)) {
            throw new EIPException("Legacy result Observation has a conflicting ServiceRequest");
        }
        if (matching.size() > 1) {
            throw new EIPException("Multiple unowned legacy result Observations have the same native facts");
        }
        return matching.isEmpty() ? null : matching.get(0);
    }

    public Observation sendObservation(Observation observation) {
        MethodOutcome methodOutcome;
        if (observation.hasId()) {
            methodOutcome = openmrsFhirClient.update().resource(observation).execute();
        } else {
            methodOutcome = openmrsFhirClient
                    .create()
                    .resource(observation)
                    .encodedJson()
                    .execute();
        }

        log.debug("ObservationHandler: Observation created {}", methodOutcome.getCreated());
        return (Observation) methodOutcome.getResource();
    }

    public Observation convergeReturnedDocument(
            byte[] sourceBytes,
            String sourceMimeType,
            String sourceFilename,
            ServiceRequest serviceRequest,
            Encounter resultEncounter) {
        requireDocumentInput(sourceBytes, sourceMimeType, sourceFilename, serviceRequest, resultEncounter);
        String patientID = serviceRequest.getSubject().getReferenceElement().getIdPart();
        String encounterID = resultEncounter.getIdPart();
        String orderID = serviceRequest.getIdPart();
        if (patientID == null
                || patientID.isBlank()
                || encounterID == null
                || encounterID.isBlank()
                || orderID == null
                || orderID.isBlank()) {
            throw new IllegalArgumentException("Returned document lineage is incomplete");
        }
        List<Observation> sameDigest = new ArrayList<>();
        byte[] sourceDigest = sha256(sourceBytes);

        JsonNode search = readJson(sendOpenmrs(HttpRequest.newBuilder()
                .uri(URI.create(openmrsBaseUrl
                        + "/ws/rest/v1/attachment?patient="
                        + encode(patientID)
                        + "&encounter="
                        + encode(encounterID)
                        + "&v=default&limit=100"))
                .header("Accept", "application/json")
                .header("Authorization", openmrsAuthorization())
                .GET()
                .build()));
        if (search.path("links").isArray()) {
            for (JsonNode link : search.path("links")) {
                if ("next".equals(link.path("rel").asText())) {
                    throw new EIPException("OpenMRS Attachment search is paginated beyond the requested limit");
                }
            }
        }
        JsonNode results = search.path("results");
        if (!results.isArray()) {
            throw new EIPException("OpenMRS Attachment search returned an invalid response");
        }
        for (JsonNode item : results) {
            String observationID = item.path("uuid").asText("");
            if (observationID.isBlank()) {
                throw new IllegalArgumentException("OpenMRS Attachment metadata lacks its Observation UUID");
            }
            Observation observation = readObservation(observationID);
            if (observation == null) {
                throw new EIPException("OpenMRS Attachment Observation is not yet readable");
            }
            if (!observationID.equals(observation.getIdPart())) {
                throw new IllegalArgumentException("OpenMRS Attachment Observation identity is contradictory");
            }
            HttpResponse<byte[]> bytesResponse = sendOpenmrs(
                    HttpRequest.newBuilder()
                            .uri(URI.create(openmrsBaseUrl
                                    + "/ws/rest/v1/attachment/"
                                    + encode(observationID)
                                    + "/bytes"))
                            .header("Accept", sourceMimeType)
                            .header("Authorization", openmrsAuthorization())
                            .GET()
                            .build(),
                    true);
            byte[] existingBytes = bytesResponse.body();
            if (existingBytes != null && MessageDigest.isEqual(sourceDigest, sha256(existingBytes))) {
                String existingMimeType = bytesResponse
                        .headers()
                        .firstValue("Content-Type")
                        .orElse("");
                if (!sameMimeType(sourceMimeType, existingMimeType) || sourceBytes.length != existingBytes.length) {
                    throw new IllegalStateException("Exact document digest has contradictory OpenMRS metadata");
                }
                String attachedOrder = getAttachedOrder(observation);
                if (attachedOrder != null && !attachedOrder.equals(orderID)) {
                    throw new IllegalStateException("Matching OpenMRS Attachment belongs to another order");
                }
                sameDigest.add(observation);
            }
        }
        if (sameDigest.size() > 1) {
            throw new IllegalStateException("Multiple exact-order OpenMRS Attachments have the same digest");
        }
        if (sameDigest.size() == 1) {
            Observation matched = sameDigest.get(0);
            if (!hasExactOrder(matched, orderID)) {
                matched.addBasedOn(new Reference(SERVICE_REQUEST_PREFIX + orderID).setType("ServiceRequest"));
                matched = sendObservation(matched);
                if (matched == null || !matched.hasId() || !hasExactOrder(matched, orderID)) {
                    throw new IllegalStateException("Legacy OpenMRS Attachment did not retain the exact order");
                }
                HttpResponse<byte[]> readback = sendOpenmrs(
                        HttpRequest.newBuilder()
                                .uri(URI.create(openmrsBaseUrl
                                        + "/ws/rest/v1/attachment/"
                                        + encode(matched.getIdPart())
                                        + "/bytes"))
                                .header("Accept", sourceMimeType)
                                .header("Authorization", openmrsAuthorization())
                                .GET()
                                .build(),
                        true);
                String readbackMimeType = readback.headers().firstValue("Content-Type").orElse("");
                if (readback.body() == null
                        || sourceBytes.length != readback.body().length
                        || !MessageDigest.isEqual(sourceDigest, sha256(readback.body()))
                        || !sameMimeType(sourceMimeType, readbackMimeType)) {
                    throw new IllegalStateException("Legacy OpenMRS Attachment changed during order adoption");
                }
            }
            return matched;
        }

        String boundary = "srx-lab-" + UUID.randomUUID();
        HttpResponse<byte[]> upload = sendOpenmrs(HttpRequest.newBuilder()
                .uri(URI.create(openmrsBaseUrl + "/ws/rest/v1/attachment"))
                .header("Accept", "application/json")
                .header("Authorization", openmrsAuthorization())
                .header("Content-Type", "multipart/form-data; boundary=" + boundary)
                .POST(HttpRequest.BodyPublishers.ofByteArray(multipartDocument(
                        sourceBytes,
                        sourceMimeType,
                        sourceFilename,
                        patientID,
                        encounterID,
                        orderID,
                        boundary)))
                .build());
        String savedID = readJson(upload).path("uuid").asText("");
        if (savedID.isBlank()) {
            throw new EIPException("OpenMRS Attachment upload returned no Observation UUID");
        }
        Observation saved = readObservation(savedID);
        if (saved == null) {
            throw new EIPException("OpenMRS Attachment Observation is not yet readable");
        }
        if (!savedID.equals(saved.getIdPart()) || !hasExactOrder(saved, orderID)) {
            throw new IllegalStateException("OpenMRS Attachment did not retain the exact order");
        }
        HttpResponse<byte[]> readback = sendOpenmrs(
                HttpRequest.newBuilder()
                        .uri(URI.create(openmrsBaseUrl + "/ws/rest/v1/attachment/" + encode(savedID) + "/bytes"))
                        .header("Accept", sourceMimeType)
                        .header("Authorization", openmrsAuthorization())
                        .GET()
                        .build(),
                true);
        String readbackMimeType = readback.headers().firstValue("Content-Type").orElse("");
        if (readback.body() == null
                || sourceBytes.length != readback.body().length
                || !MessageDigest.isEqual(sourceDigest, sha256(readback.body()))
                || !sameMimeType(sourceMimeType, readbackMimeType)) {
            throw new IllegalStateException("OpenMRS Attachment byte readback differs from the source document");
        }
        return saved;
    }

    private void requireDocumentInput(
            byte[] bytes,
            String mimeType,
            String filename,
            ServiceRequest serviceRequest,
            Encounter resultEncounter) {
        if (bytes == null
                || bytes.length == 0
                || mimeType == null
                || mimeType.isBlank()
                || filename == null
                || filename.isBlank()
                || mimeType.contains("\r")
                || mimeType.contains("\n")
                || filename.contains("\r")
                || filename.contains("\n")
                || filename.contains("\"")
                || serviceRequest == null
                || !serviceRequest.hasId()
                || !serviceRequest.hasSubject()
                || resultEncounter == null
                || !resultEncounter.hasId()) {
            throw new IllegalArgumentException("Returned document input is incomplete");
        }
    }

    private byte[] multipartDocument(
            byte[] bytes,
            String mimeType,
            String filename,
            String patientID,
            String encounterID,
            String orderID,
            String boundary) {
        try {
            ByteArrayOutputStream body = new ByteArrayOutputStream();
            writeFormPart(body, boundary, "patient", patientID);
            writeFormPart(body, boundary, "encounter", encounterID);
            writeFormPart(body, boundary, "order", orderID);
            writeFormPart(body, boundary, "fileCaption", filename);
            body.write(("--" + boundary + "\r\n"
                            + "Content-Disposition: form-data; name=\"file\"; filename=\""
                            + filename
                            + "\"\r\nContent-Type: "
                            + mimeType
                            + "\r\n\r\n")
                    .getBytes(StandardCharsets.UTF_8));
            body.write(bytes);
            body.write(("\r\n--" + boundary + "--\r\n").getBytes(StandardCharsets.UTF_8));
            return body.toByteArray();
        } catch (IOException e) {
            throw new EIPException("Unable to encode the OpenMRS Attachment request", e);
        }
    }

    private void writeFormPart(ByteArrayOutputStream body, String boundary, String name, String value)
            throws IOException {
        body.write(("--" + boundary + "\r\n"
                        + "Content-Disposition: form-data; name=\""
                        + name
                        + "\"\r\n\r\n"
                        + value
                        + "\r\n")
                .getBytes(StandardCharsets.UTF_8));
    }

    private Observation readObservation(String observationID) {
        return openmrsFhirClient
                .read()
                .resource(Observation.class)
                .withId(observationID)
                .execute();
    }

    private String getAttachedOrder(Observation observation) {
        if (observation == null) {
            return null;
        }
        for (Reference reference : observation.getBasedOn()) {
            String ref = reference.getReference();
            if (ref != null && ref.startsWith(SERVICE_REQUEST_PREFIX)) {
                return ref.substring(SERVICE_REQUEST_PREFIX.length());
            }
        }
        if (observation.hasId() && observation.getIdPart() != null && !observation.getIdPart().isBlank()) {
            try {
                HttpResponse<byte[]> response = sendOpenmrs(HttpRequest.newBuilder()
                        .uri(URI.create(openmrsBaseUrl + "/ws/rest/v1/attachment/" + encode(observation.getIdPart()) + "?v=full"))
                        .header("Accept", "application/json")
                        .header("Authorization", openmrsAuthorization())
                        .GET()
                        .build());
                JsonNode json = readJson(response);
                String orderUuid = json.path("order").path("uuid").asText("");
                if (!orderUuid.isBlank()) {
                    return orderUuid;
                }
            } catch (Exception ignored) {
            }
        }
        return null;
    }

    private boolean hasExactOrder(Observation observation, String orderID) {
        return orderID != null && orderID.equals(getAttachedOrder(observation));
    }

    private HttpResponse<byte[]> sendOpenmrs(HttpRequest request) {
        return sendOpenmrs(request, false);
    }

    private HttpResponse<byte[]> sendOpenmrs(HttpRequest request, boolean missingIsDocumentFailure) {
        try {
            HttpResponse<byte[]> response =
                    openmrsRestClient.send(request, HttpResponse.BodyHandlers.ofByteArray());
            if (response.statusCode() < 200 || response.statusCode() >= 300) {
                if (response.statusCode() == 400
                        || response.statusCode() == 409
                        || response.statusCode() == 413
                        || response.statusCode() == 415
                        || response.statusCode() == 422
                        || (missingIsDocumentFailure && response.statusCode() == 404)) {
                    throw new IllegalArgumentException(
                            "OpenMRS rejected the returned document with status " + response.statusCode());
                }
                throw new EIPException("OpenMRS Attachment REST request failed with status " + response.statusCode());
            }
            return response;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new EIPException("OpenMRS Attachment REST request was interrupted", e);
        } catch (IOException e) {
            throw new EIPException("OpenMRS Attachment REST request failed", e);
        }
    }

    private JsonNode readJson(HttpResponse<byte[]> response) {
        try {
            return OBJECT_MAPPER.readTree(response.body());
        } catch (IOException e) {
            throw new EIPException("OpenMRS Attachment REST response is not valid JSON", e);
        }
    }

    private String openmrsAuthorization() {
        if (isOauthEnabled && tokenCache != null) {
            return "Bearer " + tokenCache.getTokenInfo().getAccessToken();
        }
        String credentials = openmrsUsername + ":" + openmrsPassword;
        return "Basic " + Base64.getEncoder().encodeToString(credentials.getBytes(StandardCharsets.UTF_8));
    }

    private String encode(String value) {
        return URLEncoder.encode(value, StandardCharsets.UTF_8);
    }

    private byte[] sha256(byte[] value) {
        try {
            return MessageDigest.getInstance("SHA-256").digest(value);
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 is unavailable", e);
        }
    }

    private boolean sameMimeType(String expected, String actual) {
        return expected.split(";", 2)[0].trim().equalsIgnoreCase(actual.split(";", 2)[0].trim());
    }

    public Observation getObservationByCodeSubjectEncounterAndOrder(
            String codeID, String subjectID, String encounterID, String serviceRequestID) {
        List<Observation> observations = openmrsFhirClient
                .search()
                .forResource(Observation.class)
                .where(Observation.CODE.exactly().code(codeID))
                .and(Observation.SUBJECT.hasId(subjectID))
                .and(Observation.ENCOUNTER.hasId(encounterID))
                .summaryMode(SummaryEnum.DATA)
                .returnBundle(Bundle.class)
                .execute()
                .getEntry()
                .stream()
                .map(Bundle.BundleEntryComponent::getResource)
                .filter(Observation.class::isInstance)
                .map(Observation.class::cast)
                .filter(observation -> observation.getBasedOn().stream()
                        .anyMatch(reference -> (SERVICE_REQUEST_PREFIX + serviceRequestID)
                                .equals(reference.getReference())))
                .toList();
        if (observations.size() > 1) {
            throw new EIPException("Multiple Observations found for one ServiceRequest and concept");
        }
        return observations.isEmpty() ? null : observations.get(0);
    }

    public Observation buildResultObservation(
            Encounter savedResultEncounter,
            ServiceRequest serviceRequest,
            String conceptUuid,
            String analysesResult,
            String analysesResultCaptureDate) {
        Observation observation = new Observation();
        observation.setStatus(Observation.ObservationStatus.FINAL);
        observation.setCode(new CodeableConcept(new Coding().setCode(conceptUuid)));
        observation.setSubject(savedResultEncounter.getSubject());
        observation.setEffective(new DateTimeType().setValue(Date.from(Instant.parse(analysesResultCaptureDate))));
        observation.setValue(getObservationValueBySenaiteResult(analysesResult));
        observation.setEncounter(new Reference("Encounter/" + savedResultEncounter.getIdPart()));
        observation.addBasedOn(new Reference("ServiceRequest/" + serviceRequest.getIdPart()).setType("ServiceRequest"));
        return observation;
    }

    private Type getObservationValueBySenaiteResult(String senaiteResult) {
        if (senaiteResult.matches("-?\\d+(\\.\\d+)?")) {
            // If result is a number
            return new Quantity().setValue(Double.parseDouble(senaiteResult));
        } else if (senaiteResult.matches(
                        "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
                || senaiteResult.matches("^[A-F0-9]{36,38}$")) {
            // If result is a UUID
            return new CodeableConcept().setCoding(Collections.singletonList(new Coding().setCode(senaiteResult)));
        } else {
            // Handle ordinary string values
            return new StringType(senaiteResult);
        }
    }

    public boolean doesObservationExists(Observation observation) {
        return observation != null && observation.hasId();
    }

    private boolean matchesObservationDate(Observation observation, String observationDate) {
        if (observationDate == null || !observation.hasEffective()) {
            return true;
        }
        if (observation.getEffective() instanceof DateTimeType) {
            DateTimeType effectiveDate = (DateTimeType) observation.getEffective();
            try {
                return Instant.parse(observationDate)
                        .equals(effectiveDate.getValue().toInstant());
            } catch (Exception e) {
                return observationDate.equalsIgnoreCase(effectiveDate.asStringValue());
            }
        }
        return false;
    }

    private boolean matchesObservationValue(Observation observation, String observationValue) {
        if (observationValue == null || !observation.hasValue()) {
            return true;
        }
        String normalizedObservationValue = normalizeValueToComparableString(observation.getValue());
        return normalizeValueToComparableString(observationValue).equals(normalizedObservationValue);
    }

    private String normalizeValueToComparableString(Object value) {
        if (value == null) {
            return "";
        }
        if (value instanceof Quantity) {
            Quantity quantity = (Quantity) value;
            if (quantity.getValue() == null) {
                return "";
            }
            return quantity.getValue().stripTrailingZeros().toPlainString();
        }
        if (value instanceof Type) {
            Type type = (Type) value;
            String primitiveValue = type.primitiveValue();
            if (primitiveValue != null && !primitiveValue.isBlank()) {
                try {
                    return new java.math.BigDecimal(primitiveValue)
                            .stripTrailingZeros()
                            .toPlainString();
                } catch (NumberFormatException ignored) {
                    return primitiveValue.trim();
                }
            }
        }
        return String.valueOf(value).trim();
    }
}
