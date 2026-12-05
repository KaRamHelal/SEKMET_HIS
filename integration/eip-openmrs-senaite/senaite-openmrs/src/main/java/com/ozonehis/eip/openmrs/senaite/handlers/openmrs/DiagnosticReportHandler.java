/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.senaite.handlers.openmrs;

import ca.uhn.fhir.rest.api.MethodOutcome;
import ca.uhn.fhir.rest.client.api.IGenericClient;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.AnalysisRequestDTO;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Date;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import lombok.Setter;
import lombok.extern.slf4j.Slf4j;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.DiagnosticReport;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.fhir.security.TokenCache;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Slf4j
@Setter
@Component
public class DiagnosticReportHandler {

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

    public DiagnosticReport sendDiagnosticReport(DiagnosticReport diagnosticReport) {
        MethodOutcome methodOutcome;
        if (diagnosticReport.hasId()) {
            methodOutcome = openmrsFhirClient.update().resource(diagnosticReport).execute();
        } else {
            methodOutcome = openmrsFhirClient
                    .create()
                    .resource(diagnosticReport)
                    .encodedJson()
                    .execute();
        }

        log.debug("DiagnosticReportHandler: DiagnosticReport created {}", methodOutcome.getCreated());
        DiagnosticReport saved = methodOutcome.getResource() instanceof DiagnosticReport
                ? (DiagnosticReport) methodOutcome.getResource()
                : diagnosticReport;
        if (!saved.hasId() && methodOutcome.getId() != null) {
            saved.setId(methodOutcome.getId());
        }
        return saved;
    }

    public DiagnosticReport getDiagnosticReportByServiceRequestID(String serviceRequestID) {
        List<DiagnosticReport> reports = getDiagnosticReportsByServiceRequestID(serviceRequestID);
        if (reports.size() > 1) {
            throw new EIPException("Multiple DiagnosticReports found for one ServiceRequest");
        }
        return reports.isEmpty() ? null : reports.get(0);
    }

    public List<DiagnosticReport> getDiagnosticReportsByServiceRequestID(String serviceRequestID) {
        Bundle bundle = openmrsFhirClient
                .search()
                .forResource(DiagnosticReport.class)
                .where(DiagnosticReport.BASED_ON.hasId("ServiceRequest/" + serviceRequestID))
                .returnBundle(Bundle.class)
                .execute();
        return bundle.getEntry().stream()
                .map(Bundle.BundleEntryComponent::getResource)
                .filter(DiagnosticReport.class::isInstance)
                .map(DiagnosticReport.class::cast)
                .toList();
    }

    public DiagnosticReport getLegacyDiagnosticReport(DiagnosticReport expected) {
        if (expected == null || !expected.hasSubject() || !expected.hasEncounter() || !expected.hasCode()) {
            throw new IllegalArgumentException("Expected DiagnosticReport native facts are incomplete");
        }
        String subjectID = expected.getSubject().getReferenceElement().getIdPart();
        Bundle bundle = openmrsFhirClient
                .search()
                .forResource(DiagnosticReport.class)
                .where(DiagnosticReport.SUBJECT.hasId(subjectID))
                .returnBundle(Bundle.class)
                .execute();
        List<DiagnosticReport> matching = bundle.getEntry().stream()
                .map(Bundle.BundleEntryComponent::getResource)
                .filter(DiagnosticReport.class::isInstance)
                .map(DiagnosticReport.class::cast)
                .filter(report -> report.hasCode() && report.getCode().equalsDeep(expected.getCode()))
                .filter(report -> report.hasEncounter()
                        && expected.getEncounter().getReference().equals(report.getEncounter().getReference()))
                .filter(report -> resultReferences(report).equals(resultReferences(expected)))
                .toList();
        if (matching.stream().anyMatch(DiagnosticReport::hasBasedOn)) {
            throw new EIPException("Matching legacy DiagnosticReport has a conflicting ServiceRequest");
        }
        if (matching.size() > 1) {
            throw new EIPException("Multiple unowned legacy DiagnosticReports have the same native facts");
        }
        return matching.isEmpty() ? null : matching.get(0);
    }

    private Set<String> resultReferences(DiagnosticReport report) {
        Set<String> references = new HashSet<>();
        for (Reference result : report.getResult()) {
            if (result.getReference() == null || !references.add(result.getReference())) {
                throw new EIPException("DiagnosticReport result references are incomplete or duplicated");
            }
        }
        return references;
    }

    public DiagnosticReport buildDiagnosticReport(
            ArrayList<String> observationUuids, ServiceRequest serviceRequest, String labResultsEncounterID) {
        DiagnosticReport diagnosticReport = new DiagnosticReport();
        diagnosticReport.setStatus(DiagnosticReport.DiagnosticReportStatus.FINAL);
        diagnosticReport.setCode(serviceRequest.getCode());
        diagnosticReport.setSubject(serviceRequest.getSubject());
        diagnosticReport.addBasedOn(new Reference("ServiceRequest/" + serviceRequest.getIdPart()).setType("ServiceRequest"));
        diagnosticReport.setEncounter(new Reference()
                .setReference("Encounter/" + labResultsEncounterID)
                .setType("Encounter"));
        List<Reference> referenceList = new ArrayList<>();
        for (String observationUuid : observationUuids) {
            referenceList.add(new Reference()
                    .setReference("Observation/" + observationUuid)
                    .setType("Observation"));
        }
        diagnosticReport.setResult(referenceList);
        return diagnosticReport;
    }

    public DiagnosticReport applySenaiteLifecycle(
            DiagnosticReport report, DiagnosticReport existingReport, AnalysisRequestDTO source) {
        List<Map<?, ?>> events = sampleHistory(source);
        String lastAction = text(events.get(events.size() - 1).get("action"));
        long publicationCount = events.stream()
                .map(event -> text(event.get("action")))
                .filter(action -> "publish".equals(action) || "republish".equals(action))
                .count();
        String reviewState = source.getReviewState();
        if ("published".equals(reviewState)) {
            if ("republish".equals(lastAction)) {
                report.setStatus(DiagnosticReport.DiagnosticReportStatus.AMENDED);
                report.setIssued(requiredZonedInstant(source.getModified(), "modified"));
                return report;
            }
            if (!"publish".equals(lastAction)) {
                throw new EIPException("SENAITE published state contradicts workflow history");
            }
            report.setStatus(existingReport == null && publicationCount == 1
                    ? DiagnosticReport.DiagnosticReportStatus.FINAL
                    : DiagnosticReport.DiagnosticReportStatus.AMENDED);
            report.setIssued(requiredZonedInstant(source.getDatePublished(), "getDatePublished"));
            return report;
        }
        if (("invalid".equals(reviewState) && "invalidate".equals(lastAction))
                || ("sample_received".equals(reviewState) && "retract".equals(lastAction))) {
            if (existingReport == null || publicationCount == 0 || existingReport.getIssued() == null) {
                throw newMissingPriorPublicationException();
            }
            report.setStatus(DiagnosticReport.DiagnosticReportStatus.CANCELLED);
            report.setIssued(existingReport.getIssued());
            return report;
        }
        throw new EIPException("SENAITE report lifecycle is not publishable");
    }

    public boolean isPostPublicationCancellation(AnalysisRequestDTO source) {
        List<Map<?, ?>> events = sampleHistory(source);
        String lastAction = text(events.get(events.size() - 1).get("action"));
        long publicationCount = events.stream()
                .map(event -> text(event.get("action")))
                .filter(action -> "publish".equals(action) || "republish".equals(action))
                .count();
        return publicationCount > 0
                && (("invalid".equals(source.getReviewState()) && "invalidate".equals(lastAction))
                        || ("sample_received".equals(source.getReviewState()) && "retract".equals(lastAction)));
    }

    public Reference resolveVerifierPerformer(AnalysisRequestDTO source) {
        List<Map<?, ?>> events = sampleHistory(source);
        String verifier = "";
        for (int index = events.size() - 1; index >= 0; index--) {
            Map<?, ?> event = events.get(index);
            if ("verify".equals(text(event.get("action")))) {
                verifier = text(event.get("actor"));
                break;
            }
        }
        if (verifier.isBlank()) {
            return null;
        }
        String verifierUsername = verifier;
        JsonNode users = restGet(
                "/ws/rest/v1/user?q=" + URLEncoder.encode(verifierUsername, StandardCharsets.UTF_8));
        List<JsonNode> exactUsers = new ArrayList<>();
        users.path("results").forEach(user -> {
            if (verifierUsername.equals(user.path("username").asText())
                    && !user.path("retired").asBoolean(true)
                    && !user.path("uuid").asText().isBlank()
                    && !user.path("person").path("uuid").asText().isBlank()) {
                exactUsers.add(user);
            }
        });
        if (exactUsers.size() != 1) {
            return null;
        }
        JsonNode user = exactUsers.get(0);
        JsonNode providers = restGet("/ws/rest/v1/provider?user="
                + URLEncoder.encode(user.path("uuid").asText(), StandardCharsets.UTF_8));
        List<JsonNode> exactProviders = new ArrayList<>();
        providers.path("results").forEach(provider -> {
            if (!provider.path("retired").asBoolean(true)
                    && !provider.path("uuid").asText().isBlank()
                    && user.path("person")
                            .path("uuid")
                            .asText()
                            .equals(provider.path("person").path("uuid").asText())) {
                exactProviders.add(provider);
            }
        });
        return exactProviders.size() == 1
                ? new Reference("Practitioner/" + exactProviders.get(0).path("uuid").asText())
                : null;
    }

    private List<Map<?, ?>> sampleHistory(AnalysisRequestDTO source) {
        List<Map<String, Object>> sampleWorkflows = source.getWorkflowInfo() == null
                ? List.of()
                : source.getWorkflowInfo().stream()
                        .filter(workflow -> "senaite_sample_workflow".equals(workflow.get("workflow")))
                        .toList();
        if (sampleWorkflows.size() != 1) {
            throw new EIPException("SENAITE sample workflow is missing or ambiguous");
        }
        Object rawHistory = sampleWorkflows.get(0).get("review_history");
        if (!(rawHistory instanceof List) || ((List<?>) rawHistory).isEmpty()) {
            throw new EIPException("SENAITE sample workflow history is missing");
        }
        List<?> history = (List<?>) rawHistory;
        List<Map<?, ?>> events = new ArrayList<>();
        for (Object event : history) {
            if (event instanceof Map) {
                events.add((Map<?, ?>) event);
            }
        }
        if (events.size() != history.size()) {
            throw new EIPException("SENAITE sample workflow history is contradictory");
        }
        return events;
    }

    private JsonNode restGet(String path) {
        HttpRequest request = HttpRequest.newBuilder(URI.create(trimTrailingSlash(openmrsBaseUrl) + path))
                .header("Accept", "application/json")
                .header("Authorization", basicAuthorization())
                .GET()
                .build();
        try {
            HttpResponse<String> response =
                    openmrsRestClient.send(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
            if (response.statusCode() < 200 || response.statusCode() >= 300) {
                throw new EIPException("OpenMRS identity read failed with status " + response.statusCode());
            }
            return OBJECT_MAPPER.readTree(response.body());
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new EIPException("OpenMRS identity read was interrupted", e);
        } catch (java.io.IOException | IllegalArgumentException e) {
            throw new EIPException("OpenMRS identity read failed", e);
        }
    }

    private String basicAuthorization() {
        if (isOauthEnabled && tokenCache != null) {
            return "Bearer " + tokenCache.getTokenInfo().getAccessToken();
        }
        String credentials = openmrsUsername + ":" + openmrsPassword;
        return "Basic " + Base64.getEncoder().encodeToString(credentials.getBytes(StandardCharsets.UTF_8));
    }

    private String trimTrailingSlash(String value) {
        return value != null && value.endsWith("/") ? value.substring(0, value.length() - 1) : value;
    }

    private EIPException newMissingPriorPublicationException() {
        return new EIPException("SENAITE cancellation has no prior published report");
    }

    private Date requiredZonedInstant(String value, String field) {
        if (value == null || value.isBlank()) {
            throw new EIPException("SENAITE " + field + " is missing");
        }
        try {
            return Date.from(OffsetDateTime.parse(value).toInstant());
        } catch (Exception e) {
            throw new EIPException("SENAITE " + field + " is not a zoned instant", e);
        }
    }

    private String text(Object value) {
        return value == null ? "" : String.valueOf(value);
    }
}
