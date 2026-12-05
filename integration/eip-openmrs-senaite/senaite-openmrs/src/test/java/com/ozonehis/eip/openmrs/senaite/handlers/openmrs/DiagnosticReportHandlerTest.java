/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.senaite.handlers.openmrs;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;

import ca.uhn.fhir.rest.api.MethodOutcome;
import ca.uhn.fhir.rest.client.api.IGenericClient;
import ca.uhn.fhir.rest.gclient.ICreate;
import ca.uhn.fhir.rest.gclient.ICreateTyped;
import ca.uhn.fhir.rest.gclient.ICriterion;
import ca.uhn.fhir.rest.gclient.IQuery;
import ca.uhn.fhir.rest.gclient.IUntypedQuery;
import ca.uhn.fhir.rest.gclient.IUpdate;
import ca.uhn.fhir.rest.gclient.IUpdateTyped;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.AnalysisRequestDTO;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.DiagnosticReport;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import static org.mockito.Mockito.mock;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.fhir.security.TokenCache;
import org.openmrs.eip.fhir.security.TokenInfo;

class DiagnosticReportHandlerTest {

    private static final String OBSERVATION_ID_1 = "obs-uuid-1";

    private static final String OBSERVATION_ID_2 = "obs-uuid-2";

    private static final String LAB_RESULT_ENCOUNTER_ID = "encounter-123";

    @Mock
    private IGenericClient openmrsFhirClient;

    @Mock
    private ICreate iCreate;

    @Mock
    private ICreateTyped iCreateTyped;

    @Mock
    private IUpdate iUpdate;

    @Mock
    private IUpdateTyped iUpdateTyped;

    @Mock
    private IUntypedQuery iUntypedQuery;

    @Mock
    private IQuery<Bundle> iQuery;

    @Mock
    private HttpClient openmrsRestClient;

    @Mock
    private HttpResponse<String> openmrsRestResponse;

    @InjectMocks
    private DiagnosticReportHandler diagnosticReportHandler;

    private static AutoCloseable mocksCloser;

    @BeforeEach
    void setup() {
        mocksCloser = openMocks(this);
        diagnosticReportHandler.setOpenmrsRestClient(openmrsRestClient);
    }

    @AfterAll
    static void close() throws Exception {
        mocksCloser.close();
    }

    @Test
    void shouldSaveDiagnosticReport() {
        // Setup
        String diagnosticReportID = UUID.randomUUID().toString();
        DiagnosticReport diagnosticReport = new DiagnosticReport();
        DiagnosticReport savedReport = diagnosticReport.copy();
        savedReport.setId(diagnosticReportID);

        MethodOutcome methodOutcome = new MethodOutcome();
        methodOutcome.setResource(savedReport);
        methodOutcome.setCreated(true);

        // Mock behavior
        when(openmrsFhirClient.create()).thenReturn(iCreate);
        when(iCreate.resource(diagnosticReport)).thenReturn(iCreateTyped);
        when(iCreateTyped.encodedJson()).thenReturn(iCreateTyped);
        when(iCreateTyped.execute()).thenReturn(methodOutcome);

        // Act
        diagnosticReportHandler.sendDiagnosticReport(diagnosticReport);

        // Verify
        verify(openmrsFhirClient, times(1)).create();
        verify(iCreate, times(1)).resource(diagnosticReport);
        verify(iCreateTyped, times(1)).encodedJson();
        verify(iCreateTyped, times(1)).execute();
    }

    @Test
    void shouldUpdateTheExistingDiagnosticReportUuid() {
        DiagnosticReport diagnosticReport = new DiagnosticReport();
        diagnosticReport.setId(UUID.randomUUID().toString());
        MethodOutcome outcome = new MethodOutcome();
        outcome.setResource(diagnosticReport);
        when(openmrsFhirClient.update()).thenReturn(iUpdate);
        when(iUpdate.resource(diagnosticReport)).thenReturn(iUpdateTyped);
        when(iUpdateTyped.execute()).thenReturn(outcome);

        diagnosticReportHandler.sendDiagnosticReport(diagnosticReport);

        verify(openmrsFhirClient).update();
        verify(openmrsFhirClient, times(0)).create();
    }

    @Test
    void shouldRejectMultipleReportsForOneServiceRequest() {
        DiagnosticReport first = new DiagnosticReport();
        first.setId(UUID.randomUUID().toString());
        DiagnosticReport second = new DiagnosticReport();
        second.setId(UUID.randomUUID().toString());
        Bundle bundle = new Bundle().setEntry(List.of(
                new Bundle.BundleEntryComponent().setResource(first),
                new Bundle.BundleEntryComponent().setResource(second)));
        when(openmrsFhirClient.search()).thenReturn(iUntypedQuery);
        when(iUntypedQuery.forResource(DiagnosticReport.class)).thenReturn(iQuery);
        when(iQuery.where(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.returnBundle(Bundle.class)).thenReturn(iQuery);
        when(iQuery.execute()).thenReturn(bundle);

        assertThrows(
                EIPException.class,
                () -> diagnosticReportHandler.getDiagnosticReportByServiceRequestID("service-request-123"));
        assertEquals(2, diagnosticReportHandler
                .getDiagnosticReportsByServiceRequestID("service-request-123")
                .size());
    }

    @Test
    void shouldReturnOneUnownedLegacyReportWithExactNativeFacts() {
        DiagnosticReport expected = matchingLegacyReport("expected");
        expected.addBasedOn(new Reference("ServiceRequest/order-1"));
        DiagnosticReport legacy = matchingLegacyReport("legacy-report");
        Bundle bundle = new Bundle().setEntry(List.of(new Bundle.BundleEntryComponent().setResource(legacy)));
        when(openmrsFhirClient.search()).thenReturn(iUntypedQuery);
        when(iUntypedQuery.forResource(DiagnosticReport.class)).thenReturn(iQuery);
        when(iQuery.where(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.returnBundle(Bundle.class)).thenReturn(iQuery);
        when(iQuery.execute()).thenReturn(bundle);

        DiagnosticReport result = diagnosticReportHandler.getLegacyDiagnosticReport(expected);

        assertEquals("legacy-report", result.getIdPart());
    }

    @Test
    void shouldRejectMultipleUnownedLegacyReportsWithTheSameNativeFacts() {
        DiagnosticReport expected = matchingLegacyReport("expected");
        expected.addBasedOn(new Reference("ServiceRequest/order-1"));
        Bundle bundle = new Bundle().setEntry(List.of(
                new Bundle.BundleEntryComponent().setResource(matchingLegacyReport("legacy-a")),
                new Bundle.BundleEntryComponent().setResource(matchingLegacyReport("legacy-b"))));
        when(openmrsFhirClient.search()).thenReturn(iUntypedQuery);
        when(iUntypedQuery.forResource(DiagnosticReport.class)).thenReturn(iQuery);
        when(iQuery.where(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.returnBundle(Bundle.class)).thenReturn(iQuery);
        when(iQuery.execute()).thenReturn(bundle);

        assertThrows(EIPException.class, () -> diagnosticReportHandler.getLegacyDiagnosticReport(expected));
    }

    @Test
    void shouldReturnDiagnosticReportGivenObservationUidsServiceRequestAndLabResultEncounterID() {
        // Setup
        ArrayList<String> observationUuids = new ArrayList<>();
        observationUuids.add(OBSERVATION_ID_1);
        observationUuids.add(OBSERVATION_ID_2);

        ServiceRequest serviceRequest = new ServiceRequest();
        serviceRequest.setId("service-request-123");
        serviceRequest.setCode(new CodeableConcept().setText("Blood Test"));
        serviceRequest.setSubject(new Reference().setReference("Patient/123").setType("Patient"));

        // Act
        DiagnosticReport report = diagnosticReportHandler.buildDiagnosticReport(
                observationUuids, serviceRequest, LAB_RESULT_ENCOUNTER_ID);

        // Verify
        assertNotNull(report);
        assertEquals(DiagnosticReport.DiagnosticReportStatus.FINAL, report.getStatus());
        assertEquals("Blood Test", report.getCode().getText());
        assertEquals("Patient/123", report.getSubject().getReference());
        assertEquals("ServiceRequest/service-request-123", report.getBasedOnFirstRep().getReference());
        assertEquals("ServiceRequest", report.getBasedOnFirstRep().getType());
        assertEquals(
                "Encounter/" + LAB_RESULT_ENCOUNTER_ID, report.getEncounter().getReference());
        assertEquals("Encounter", report.getEncounter().getType());

        List<Reference> resultReferences = report.getResult();
        assertEquals(2, resultReferences.size());

        assertEquals("Observation/" + OBSERVATION_ID_1, resultReferences.get(0).getReference());
        assertEquals("Observation", resultReferences.get(0).getType());

        assertEquals("Observation/" + OBSERVATION_ID_2, resultReferences.get(1).getReference());
        assertEquals("Observation", resultReferences.get(1).getType());
    }

    private DiagnosticReport matchingLegacyReport(String id) {
        DiagnosticReport report = new DiagnosticReport();
        report.setId(id);
        report.setCode(new CodeableConcept().setText("Blood Test"));
        report.setSubject(new Reference("Patient/123"));
        report.setEncounter(new Reference("Encounter/" + LAB_RESULT_ENCOUNTER_ID));
        report.setResult(List.of(
                new Reference("Observation/" + OBSERVATION_ID_1),
                new Reference("Observation/" + OBSERVATION_ID_2)));
        return report;
    }

    @Test
    void shouldMapFirstPublishToFinalUsingTheZonedPublicationInstant() {
        AnalysisRequestDTO source = lifecycleSource(
                "published", "publish", "2026-09-12T12:01:02+02:00", "2026-09-12T10:01:03Z");

        DiagnosticReport report = diagnosticReportHandler.applySenaiteLifecycle(
                new DiagnosticReport(), null, source);

        assertEquals(DiagnosticReport.DiagnosticReportStatus.FINAL, report.getStatus());
        assertEquals(Date.from(Instant.parse("2026-09-12T10:01:02Z")), report.getIssued());
    }

    @Test
    void shouldMapRepublishToAmendedUsingTheZonedModifiedInstant() {
        AnalysisRequestDTO source = lifecycleSource(
                "published", "republish", "2026-09-12T12:01:02+02:00", "2026-09-12T10:05:00Z");
        DiagnosticReport existing = new DiagnosticReport();
        existing.setStatus(DiagnosticReport.DiagnosticReportStatus.FINAL);
        existing.setIssued(Date.from(Instant.parse("2026-09-12T10:01:02Z")));

        DiagnosticReport report = diagnosticReportHandler.applySenaiteLifecycle(
                existing.copy(), existing, source);

        assertEquals(DiagnosticReport.DiagnosticReportStatus.AMENDED, report.getStatus());
        assertEquals(Date.from(Instant.parse("2026-09-12T10:05:00Z")), report.getIssued());
    }

    @Test
    void shouldCancelAnInvalidatedPublishedReportWithoutReplacingItsIssuedInstant() {
        AnalysisRequestDTO source = lifecycleSource(
                "invalid", "invalidate", "2026-09-12T12:01:02+02:00", "2026-09-12T10:06:00Z");
        // Cancellation is post-publication only: the native history must carry the prior publish.
        source.getWorkflowInfo().get(0).put(
                "review_history",
                List.of(
                        Map.of("action", "publish", "actor", "lab-user"),
                        Map.of("action", "invalidate", "actor", "lab-user")));
        DiagnosticReport existing = new DiagnosticReport();
        existing.setStatus(DiagnosticReport.DiagnosticReportStatus.AMENDED);
        existing.setIssued(Date.from(Instant.parse("2026-09-12T10:05:00Z")));

        DiagnosticReport report = diagnosticReportHandler.applySenaiteLifecycle(
                existing.copy(), existing, source);

        assertEquals(true, diagnosticReportHandler.isPostPublicationCancellation(source));
        assertEquals(DiagnosticReport.DiagnosticReportStatus.CANCELLED, report.getStatus());
        assertEquals(Date.from(Instant.parse("2026-09-12T10:05:00Z")), report.getIssued());
    }

    @Test
    void shouldRejectAPublishedLifecycleWithoutARequiredZonedInstant() {
        AnalysisRequestDTO source = lifecycleSource("published", "publish", null, "2026-09-12T10:01:03Z");

        assertThrows(
                EIPException.class,
                () -> diagnosticReportHandler.applySenaiteLifecycle(new DiagnosticReport(), null, source));
    }

    @Test
    void shouldResolveTheFinalVerifierThroughExactActiveUserAndProvider() throws Exception {
        diagnosticReportHandler.setOpenmrsBaseUrl("http://openmrs:8080/openmrs");
        diagnosticReportHandler.setOpenmrsUsername("service-user");
        diagnosticReportHandler.setOpenmrsPassword("service-password");
        AnalysisRequestDTO source = lifecycleSource(
                "published", "publish", "2026-09-12T12:01:02+02:00", "2026-09-12T10:01:03Z");
        source.getWorkflowInfo().get(0).put(
                "review_history",
                List.of(
                        Map.of("action", "verify", "actor", "lab-user"),
                        Map.of("action", "publish", "actor", "publisher")));
        when(openmrsRestClient.send(
                        any(HttpRequest.class),
                        org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<String>>any()))
                .thenReturn(openmrsRestResponse);
        when(openmrsRestResponse.statusCode()).thenReturn(200);
        when(openmrsRestResponse.body())
                .thenReturn(
                        "{\"results\":[{\"uuid\":\"user-1\",\"username\":\"lab-user\",\"retired\":false,\"person\":{\"uuid\":\"person-1\"}}]}",
                        "{\"results\":[{\"uuid\":\"provider-1\",\"retired\":false,\"person\":{\"uuid\":\"person-1\"}}]}");

        Reference performer = diagnosticReportHandler.resolveVerifierPerformer(source);

        assertNotNull(performer);
        assertEquals("Practitioner/provider-1", performer.getReference());
        verify(openmrsRestClient, times(2)).send(
                any(HttpRequest.class),
                org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<String>>any());
    }

    @Test
    void shouldLeavePerformerUnresolvedWhenTheExactUserHasMultipleProviders() throws Exception {
        diagnosticReportHandler.setOpenmrsBaseUrl("http://openmrs:8080/openmrs");
        diagnosticReportHandler.setOpenmrsUsername("service-user");
        diagnosticReportHandler.setOpenmrsPassword("service-password");
        AnalysisRequestDTO source = lifecycleSource(
                "published", "publish", "2026-09-12T12:01:02+02:00", "2026-09-12T10:01:03Z");
        source.getWorkflowInfo().get(0).put(
                "review_history", List.of(Map.of("action", "verify", "actor", "lab-user")));
        when(openmrsRestClient.send(
                        any(HttpRequest.class),
                        org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<String>>any()))
                .thenReturn(openmrsRestResponse);
        when(openmrsRestResponse.statusCode()).thenReturn(200);
        when(openmrsRestResponse.body())
                .thenReturn(
                        "{\"results\":[{\"uuid\":\"user-1\",\"username\":\"lab-user\",\"retired\":false,\"person\":{\"uuid\":\"person-1\"}}]}",
                        "{\"results\":[{\"uuid\":\"provider-1\",\"retired\":false,\"person\":{\"uuid\":\"person-1\"}},{\"uuid\":\"provider-2\",\"retired\":false,\"person\":{\"uuid\":\"person-1\"}}]}");

        org.junit.jupiter.api.Assertions.assertNull(diagnosticReportHandler.resolveVerifierPerformer(source));
    }

    @Test
    void shouldUseOAuthBearerTokenWhenOAuthIsEnabled() throws Exception {
        diagnosticReportHandler.setOpenmrsBaseUrl("http://openmrs:8080/openmrs");
        diagnosticReportHandler.setOpenmrsUsername("service-user");
        diagnosticReportHandler.setOpenmrsPassword("service-password");

        TokenCache tokenCache = mock(TokenCache.class);
        TokenInfo tokenInfo = mock(TokenInfo.class);
        when(tokenInfo.getAccessToken()).thenReturn("test-oauth-token-diagnostic");
        when(tokenCache.getTokenInfo()).thenReturn(tokenInfo);

        diagnosticReportHandler.setOauthEnabled(true);
        diagnosticReportHandler.setTokenCache(tokenCache);

        AnalysisRequestDTO source = lifecycleSource(
                "published", "publish", "2026-09-12T12:01:02+02:00", "2026-09-12T10:01:03Z");
        source.getWorkflowInfo().get(0).put(
                "review_history", List.of(Map.of("action", "verify", "actor", "lab-user")));
        when(openmrsRestClient.send(
                        any(HttpRequest.class),
                        org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<String>>any()))
                .thenReturn(openmrsRestResponse);
        when(openmrsRestResponse.statusCode()).thenReturn(200);
        when(openmrsRestResponse.body())
                .thenReturn(
                        "{\"results\":[{\"uuid\":\"user-1\",\"username\":\"lab-user\",\"retired\":false,\"person\":{\"uuid\":\"person-1\"}}]}",
                        "{\"results\":[{\"uuid\":\"provider-1\",\"retired\":false,\"person\":{\"uuid\":\"person-1\"}}]}");

        Reference performer = diagnosticReportHandler.resolveVerifierPerformer(source);
        assertNotNull(performer);

        org.mockito.ArgumentCaptor<HttpRequest> requestCaptor = org.mockito.ArgumentCaptor.forClass(HttpRequest.class);
        verify(openmrsRestClient, times(2)).send(
                requestCaptor.capture(),
                org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<String>>any());

        List<HttpRequest> capturedRequests = requestCaptor.getAllValues();
        for (HttpRequest req : capturedRequests) {
            assertEquals(
                    "Bearer test-oauth-token-diagnostic",
                    req.headers().firstValue("Authorization").orElse(null));
        }
    }

    @Test
    void shouldUseBasicAuthWhenOAuthIsDisabled() throws Exception {
        diagnosticReportHandler.setOpenmrsBaseUrl("http://openmrs:8080/openmrs");
        diagnosticReportHandler.setOpenmrsUsername("service-user");
        diagnosticReportHandler.setOpenmrsPassword("service-password");
        diagnosticReportHandler.setOauthEnabled(false);
        diagnosticReportHandler.setTokenCache(null);

        AnalysisRequestDTO source = lifecycleSource(
                "published", "publish", "2026-09-12T12:01:02+02:00", "2026-09-12T10:01:03Z");
        source.getWorkflowInfo().get(0).put(
                "review_history", List.of(Map.of("action", "verify", "actor", "lab-user")));
        when(openmrsRestClient.send(
                        any(HttpRequest.class),
                        org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<String>>any()))
                .thenReturn(openmrsRestResponse);
        when(openmrsRestResponse.statusCode()).thenReturn(200);
        when(openmrsRestResponse.body())
                .thenReturn(
                        "{\"results\":[{\"uuid\":\"user-1\",\"username\":\"lab-user\",\"retired\":false,\"person\":{\"uuid\":\"person-1\"}}]}",
                        "{\"results\":[{\"uuid\":\"provider-1\",\"retired\":false,\"person\":{\"uuid\":\"person-1\"}}]}");

        Reference performer = diagnosticReportHandler.resolveVerifierPerformer(source);
        assertNotNull(performer);

        org.mockito.ArgumentCaptor<HttpRequest> requestCaptor = org.mockito.ArgumentCaptor.forClass(HttpRequest.class);
        verify(openmrsRestClient, times(2)).send(
                requestCaptor.capture(),
                org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<String>>any());

        List<HttpRequest> capturedRequests = requestCaptor.getAllValues();
        String expectedBasic = "Basic "
                + java.util.Base64.getEncoder()
                        .encodeToString("service-user:service-password".getBytes(StandardCharsets.UTF_8));
        for (HttpRequest req : capturedRequests) {
            assertEquals(
                    expectedBasic,
                    req.headers().firstValue("Authorization").orElse(null));
        }
    }

    private AnalysisRequestDTO lifecycleSource(
            String reviewState, String action, String datePublished, String modified) {
        AnalysisRequestDTO source = new AnalysisRequestDTO();
        source.setReviewState(reviewState);
        source.setDatePublished(datePublished);
        source.setModified(modified);
        Map<String, Object> workflow = new HashMap<>();
        workflow.put("workflow", "senaite_sample_workflow");
        workflow.put(
                "review_history",
                List.of(Map.of("action", action, "actor", "lab-user", "time", "2026-09-12 12:01:02")));
        source.setWorkflowInfo(List.of(workflow));
        return source;
    }
}
