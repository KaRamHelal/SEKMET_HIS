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
import ca.uhn.fhir.rest.api.SummaryEnum;
import ca.uhn.fhir.rest.client.api.IGenericClient;
import ca.uhn.fhir.rest.gclient.ICreate;
import ca.uhn.fhir.rest.gclient.ICreateTyped;
import ca.uhn.fhir.rest.gclient.ICriterion;
import ca.uhn.fhir.rest.gclient.IQuery;
import ca.uhn.fhir.rest.gclient.IRead;
import ca.uhn.fhir.rest.gclient.IReadExecutable;
import ca.uhn.fhir.rest.gclient.IReadTyped;
import ca.uhn.fhir.rest.gclient.IUntypedQuery;
import ca.uhn.fhir.rest.gclient.IUpdate;
import ca.uhn.fhir.rest.gclient.IUpdateTyped;
import java.net.http.HttpClient;
import java.net.http.HttpHeaders;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Collections;
import java.util.Date;
import java.util.List;
import java.util.UUID;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.Coding;
import org.hl7.fhir.r4.model.DateTimeType;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.Observation;
import org.hl7.fhir.r4.model.Quantity;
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

class ObservationHandlerTest {

    private static final String CODE_ID = "code-id-1";

    private static final String SUBJECT_ID = "subject-id-1";

    private static final String ENCOUNTER_ID = "encounter-id-1";

    private static final String DATE = "2024-09-30T11:21:36+00:00";

    @Mock
    private IGenericClient openmrsFhirClient;

    @Mock
    private ICreate iCreate;

    @Mock
    private ICreateTyped iCreateTyped;

    @Mock
    private IUntypedQuery iUntypedQuery;

    @Mock
    private IQuery<Bundle> iQuery;

    @Mock
    private IUpdate iUpdate;

    @Mock
    private IUpdateTyped iUpdateTyped;

    @Mock
    private IRead iRead;

    @Mock
    private IReadTyped<Observation> iReadTyped;

    @Mock
    private IReadExecutable<Observation> iReadExecutable;

    @Mock
    private HttpClient openmrsRestClient;

    @Mock
    private HttpResponse<byte[]> openmrsRestResponse;

    @InjectMocks
    private ObservationHandler observationHandler;

    private static AutoCloseable mocksCloser;

    @AfterAll
    public static void close() throws Exception {
        mocksCloser.close();
    }

    @BeforeEach
    public void setup() {
        mocksCloser = openMocks(this);
        observationHandler.setOpenmrsBaseUrl("http://openmrs:8080/openmrs");
        observationHandler.setOpenmrsUsername("service-user");
        observationHandler.setOpenmrsPassword("service-password");
        observationHandler.setOpenmrsRestClient(openmrsRestClient);
    }

    @Test
    void shouldReturnObservationGivenCodeSubjectEncounterIDAndDate() {
        // Setup
        String observationID = UUID.randomUUID().toString();
        Observation observation = new Observation();
        observation.setId(observationID);

        Bundle bundle = new Bundle();
        Bundle.BundleEntryComponent bundleEntryComponent = new Bundle.BundleEntryComponent();
        bundleEntryComponent.setResource(observation);
        bundle.setEntry(Collections.singletonList(bundleEntryComponent));

        // Mock behavior
        when(openmrsFhirClient.search()).thenReturn(iUntypedQuery);
        when(iUntypedQuery.forResource(Observation.class)).thenReturn(iQuery);
        when(iQuery.where(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.and(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.and(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.summaryMode(any(SummaryEnum.class))).thenReturn(iQuery);
        when(iQuery.returnBundle(Bundle.class)).thenReturn(iQuery);
        when(iQuery.execute()).thenReturn(bundle);

        // Act
        Observation result =
                observationHandler.getObservationByCodeSubjectEncounterAndDate(CODE_ID, SUBJECT_ID, ENCOUNTER_ID, DATE);

        // Verify
        assertNotNull(result);
        assertEquals(observationID, result.getId());
    }

    @Test
    void shouldFilterDuplicateObservationByDateAndValue() {
        // Setup
        String observationId = UUID.randomUUID().toString();
        Observation matchingObservation = new Observation();
        matchingObservation.setId(observationId);
        matchingObservation.setCode(new CodeableConcept().addCoding(new Coding().setCode(CODE_ID)));
        matchingObservation.setSubject(new Reference("Patient/" + SUBJECT_ID));
        matchingObservation.setEncounter(new Reference("Encounter/" + ENCOUNTER_ID));
        matchingObservation.setEffective(new DateTimeType().setValue(Date.from(Instant.parse(DATE))));
        matchingObservation.setValue(new Quantity().setValue(23));

        Observation differentObservation = new Observation();
        differentObservation.setId(UUID.randomUUID().toString());
        differentObservation.setCode(new CodeableConcept().addCoding(new Coding().setCode(CODE_ID)));
        differentObservation.setSubject(new Reference("Patient/" + SUBJECT_ID));
        differentObservation.setEncounter(new Reference("Encounter/" + ENCOUNTER_ID));
        differentObservation.setEffective(new DateTimeType().setValue(Date.from(Instant.parse(DATE))));
        differentObservation.setValue(new Quantity().setValue(99));

        Bundle bundle = new Bundle();
        bundle.setEntry(List.of(
                new Bundle.BundleEntryComponent().setResource(differentObservation),
                new Bundle.BundleEntryComponent().setResource(matchingObservation)));

        when(openmrsFhirClient.search()).thenReturn(iUntypedQuery);
        when(iUntypedQuery.forResource(Observation.class)).thenReturn(iQuery);
        when(iQuery.where(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.and(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.summaryMode(any(SummaryEnum.class))).thenReturn(iQuery);
        when(iQuery.returnBundle(Bundle.class)).thenReturn(iQuery);
        when(iQuery.execute()).thenReturn(bundle);

        // Act
        Observation result = observationHandler.getLegacyObservationByNativeFacts(
                CODE_ID, SUBJECT_ID, ENCOUNTER_ID, DATE, "23");

        // Verify
        assertNotNull(result);
        assertEquals(observationId, result.getId());
    }

    @Test
    void shouldReturnOneUnownedLegacyObservationWithExactNativeFacts() {
        Observation legacy = new Observation();
        legacy.setId("legacy-observation");
        legacy.setEffective(new DateTimeType().setValue(Date.from(Instant.parse(DATE))));
        legacy.setValue(new Quantity().setValue(23));
        Bundle bundle = new Bundle().setEntry(List.of(new Bundle.BundleEntryComponent().setResource(legacy)));
        when(openmrsFhirClient.search()).thenReturn(iUntypedQuery);
        when(iUntypedQuery.forResource(Observation.class)).thenReturn(iQuery);
        when(iQuery.where(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.and(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.summaryMode(any(SummaryEnum.class))).thenReturn(iQuery);
        when(iQuery.returnBundle(Bundle.class)).thenReturn(iQuery);
        when(iQuery.execute()).thenReturn(bundle);

        Observation result = observationHandler.getLegacyObservationByNativeFacts(
                CODE_ID, SUBJECT_ID, ENCOUNTER_ID, DATE, "23");

        assertEquals("legacy-observation", result.getIdPart());
    }

    @Test
    void shouldRejectAConflictingLegacyObservationOrder() {
        Observation conflicting = new Observation();
        conflicting.setId("conflicting-observation");
        conflicting.setEffective(new DateTimeType().setValue(Date.from(Instant.parse(DATE))));
        conflicting.setValue(new Quantity().setValue(23));
        conflicting.addBasedOn(new Reference("ServiceRequest/another-order"));
        Bundle bundle = new Bundle().setEntry(List.of(new Bundle.BundleEntryComponent().setResource(conflicting)));
        when(openmrsFhirClient.search()).thenReturn(iUntypedQuery);
        when(iUntypedQuery.forResource(Observation.class)).thenReturn(iQuery);
        when(iQuery.where(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.and(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.summaryMode(any(SummaryEnum.class))).thenReturn(iQuery);
        when(iQuery.returnBundle(Bundle.class)).thenReturn(iQuery);
        when(iQuery.execute()).thenReturn(bundle);

        assertThrows(
                EIPException.class,
                () -> observationHandler.getLegacyObservationByNativeFacts(
                        CODE_ID, SUBJECT_ID, ENCOUNTER_ID, DATE, "23"));
    }

    @Test
    void shouldSaveObservation() {
        // Setup
        // An Observation without an id is created; one with an id is updated (shouldUpdateTheExistingExactOrderObservationUuid).
        String observationID = UUID.randomUUID().toString();
        Observation observation = new Observation();
        Observation savedObservation = observation.copy();
        savedObservation.setId(observationID);

        MethodOutcome methodOutcome = new MethodOutcome();
        methodOutcome.setResource(savedObservation);
        methodOutcome.setCreated(true);

        // Mock behavior
        when(openmrsFhirClient.create()).thenReturn(iCreate);
        when(iCreate.resource(observation)).thenReturn(iCreateTyped);
        when(iCreateTyped.encodedJson()).thenReturn(iCreateTyped);
        when(iCreateTyped.execute()).thenReturn(methodOutcome);

        // Act
        Observation result = observationHandler.sendObservation(observation);

        // Verify
        assertEquals(observationID, result.getIdPart());
        verify(openmrsFhirClient, times(0)).update();
        verify(openmrsFhirClient, times(1)).create();
        verify(iCreate, times(1)).resource(observation);
        verify(iCreateTyped, times(1)).encodedJson();
        verify(iCreateTyped, times(1)).execute();
    }

    @Test
    void shouldReuseOneExactOrderAttachmentWithTheSameDigest() throws Exception {
        byte[] source = "source-report".getBytes(StandardCharsets.UTF_8);
        Observation existing = exactOrderObservation("document-observation", "order-1");
        when(openmrsFhirClient.read()).thenReturn(iRead);
        when(iRead.resource(Observation.class)).thenReturn(iReadTyped);
        when(iReadTyped.withId("document-observation")).thenReturn(iReadExecutable);
        when(iReadExecutable.execute()).thenReturn(existing);
        when(openmrsRestClient.send(
                        any(HttpRequest.class),
                        org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<byte[]>>any()))
                .thenReturn(openmrsRestResponse);
        when(openmrsRestResponse.statusCode()).thenReturn(200);
        when(openmrsRestResponse.body())
                .thenReturn(
                        ("{\"results\":[{\"uuid\":\"document-observation\",\"filename\":\"returned.pdf\","
                                        + "\"bytesMimeType\":\"application/pdf\"}]}")
                                .getBytes(StandardCharsets.UTF_8),
                        source);
        when(openmrsRestResponse.headers())
                .thenReturn(HttpHeaders.of(
                        java.util.Map.of("Content-Type", List.of("application/pdf")), (name, value) -> true));
        ServiceRequest serviceRequest = new ServiceRequest();
        serviceRequest.setId("order-1");
        serviceRequest.setSubject(new Reference("Patient/patient-1"));
        Encounter encounter = new Encounter();
        encounter.setId("encounter-1");

        Observation result = observationHandler.convergeReturnedDocument(
                source, "application/pdf", "returned.pdf", serviceRequest, encounter);

        assertEquals("document-observation", result.getIdPart());
        verify(openmrsRestClient, times(2)).send(
                any(HttpRequest.class),
                org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<byte[]>>any());
    }

    @Test
    void shouldAdoptOneUnownedLegacyAttachmentWithoutChangingItsBytes() throws Exception {
        byte[] source = "source-report".getBytes(StandardCharsets.UTF_8);
        Observation legacy = new Observation();
        legacy.setId("legacy-document");
        Observation adopted = exactOrderObservation("legacy-document", "order-1");
        MethodOutcome outcome = new MethodOutcome();
        outcome.setResource(adopted);
        when(openmrsFhirClient.read()).thenReturn(iRead);
        when(iRead.resource(Observation.class)).thenReturn(iReadTyped);
        when(iReadTyped.withId("legacy-document")).thenReturn(iReadExecutable);
        when(iReadExecutable.execute()).thenReturn(legacy);
        when(openmrsFhirClient.update()).thenReturn(iUpdate);
        when(iUpdate.resource(any(Observation.class))).thenReturn(iUpdateTyped);
        when(iUpdateTyped.execute()).thenReturn(outcome);
        when(openmrsRestClient.send(
                        any(HttpRequest.class),
                        org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<byte[]>>any()))
                .thenReturn(openmrsRestResponse);
        when(openmrsRestResponse.statusCode()).thenReturn(200);
        when(openmrsRestResponse.body())
                .thenReturn(
                        "{\"results\":[{\"uuid\":\"legacy-document\"}]}"
                                .getBytes(StandardCharsets.UTF_8),
                        source,
                        // The unowned legacy Observation has no basedOn, so the attachment REST metadata
                        // fallback is consulted (digest-match order check, then exact-order check): no order.
                        "{\"uuid\":\"legacy-document\"}".getBytes(StandardCharsets.UTF_8),
                        "{\"uuid\":\"legacy-document\"}".getBytes(StandardCharsets.UTF_8),
                        source);
        when(openmrsRestResponse.headers())
                .thenReturn(HttpHeaders.of(
                        java.util.Map.of("Content-Type", List.of("application/pdf")), (name, value) -> true));
        ServiceRequest serviceRequest = new ServiceRequest();
        serviceRequest.setId("order-1");
        serviceRequest.setSubject(new Reference("Patient/patient-1"));
        Encounter encounter = new Encounter();
        encounter.setId("encounter-1");

        Observation result = observationHandler.convergeReturnedDocument(
                source, "application/pdf", "returned.pdf", serviceRequest, encounter);

        assertEquals("legacy-document", result.getIdPart());
        assertEquals("ServiceRequest/order-1", result.getBasedOnFirstRep().getReference());
        verify(openmrsFhirClient).update();
        // search, digest bytes, two order-metadata lookups, adoption byte readback
        verify(openmrsRestClient, times(5)).send(
                any(HttpRequest.class),
                org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<byte[]>>any());
    }

    @Test
    void shouldCreateAndReadBackAnAbsentExactOrderAttachment() throws Exception {
        byte[] source = "source-report".getBytes(StandardCharsets.UTF_8);
        Observation created = exactOrderObservation("new-document", "order-1");
        when(openmrsFhirClient.read()).thenReturn(iRead);
        when(iRead.resource(Observation.class)).thenReturn(iReadTyped);
        when(iReadTyped.withId("new-document")).thenReturn(iReadExecutable);
        when(iReadExecutable.execute()).thenReturn(created);
        when(openmrsRestClient.send(
                        any(HttpRequest.class),
                        org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<byte[]>>any()))
                .thenReturn(openmrsRestResponse);
        when(openmrsRestResponse.statusCode()).thenReturn(200);
        when(openmrsRestResponse.body())
                .thenReturn(
                        "{\"results\":[]}".getBytes(StandardCharsets.UTF_8),
                        "{\"uuid\":\"new-document\"}".getBytes(StandardCharsets.UTF_8),
                        source);
        when(openmrsRestResponse.headers())
                .thenReturn(HttpHeaders.of(
                        java.util.Map.of("Content-Type", List.of("application/pdf")), (name, value) -> true));
        ServiceRequest serviceRequest = new ServiceRequest();
        serviceRequest.setId("order-1");
        serviceRequest.setSubject(new Reference("Patient/patient-1"));
        Encounter encounter = new Encounter();
        encounter.setId("encounter-1");

        Observation result = observationHandler.convergeReturnedDocument(
                source, "application/pdf", "returned.pdf", serviceRequest, encounter);

        assertEquals("new-document", result.getIdPart());
        verify(openmrsRestClient, times(3)).send(
                any(HttpRequest.class),
                org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<byte[]>>any());
    }

    @Test
    void shouldRejectMoreThanOneExactOrderAttachmentWithTheSameDigest() throws Exception {
        byte[] source = "source-report".getBytes(StandardCharsets.UTF_8);
        Observation first = exactOrderObservation("document-1", "order-1");
        Observation second = exactOrderObservation("document-2", "order-1");
        when(openmrsFhirClient.read()).thenReturn(iRead);
        when(iRead.resource(Observation.class)).thenReturn(iReadTyped);
        when(iReadTyped.withId(any(String.class))).thenReturn(iReadExecutable);
        when(iReadExecutable.execute()).thenReturn(first, second);
        when(openmrsRestClient.send(
                        any(HttpRequest.class),
                        org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<byte[]>>any()))
                .thenReturn(openmrsRestResponse);
        when(openmrsRestResponse.statusCode()).thenReturn(200);
        when(openmrsRestResponse.body())
                .thenReturn(
                        "{\"results\":[{\"uuid\":\"document-1\"},{\"uuid\":\"document-2\"}]}"
                                .getBytes(StandardCharsets.UTF_8),
                        source,
                        source);
        when(openmrsRestResponse.headers())
                .thenReturn(HttpHeaders.of(
                        java.util.Map.of("Content-Type", List.of("application/pdf")), (name, value) -> true));
        ServiceRequest serviceRequest = new ServiceRequest();
        serviceRequest.setId("order-1");
        serviceRequest.setSubject(new Reference("Patient/patient-1"));
        Encounter encounter = new Encounter();
        encounter.setId("encounter-1");

        assertThrows(
                IllegalStateException.class,
                () -> observationHandler.convergeReturnedDocument(
                        source, "application/pdf", "returned.pdf", serviceRequest, encounter));
    }

    @Test
    void shouldUpdateTheExistingExactOrderObservationUuid() {
        Observation observation = new Observation();
        observation.setId(UUID.randomUUID().toString());
        observation.addBasedOn(new Reference("ServiceRequest/order-1"));
        MethodOutcome outcome = new MethodOutcome();
        outcome.setResource(observation);
        when(openmrsFhirClient.update()).thenReturn(iUpdate);
        when(iUpdate.resource(observation)).thenReturn(iUpdateTyped);
        when(iUpdateTyped.execute()).thenReturn(outcome);

        observationHandler.sendObservation(observation);

        verify(openmrsFhirClient).update();
        verify(openmrsFhirClient, times(0)).create();
    }

    @Test
    void shouldRejectMultipleObservationsForTheSameOrderAndConcept() {
        Observation first = exactOrderObservation("first", "order-1");
        Observation second = exactOrderObservation("second", "order-1");
        Bundle bundle = new Bundle().setEntry(List.of(
                new Bundle.BundleEntryComponent().setResource(first),
                new Bundle.BundleEntryComponent().setResource(second)));
        when(openmrsFhirClient.search()).thenReturn(iUntypedQuery);
        when(iUntypedQuery.forResource(Observation.class)).thenReturn(iQuery);
        when(iQuery.where(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.and(any(ICriterion.class))).thenReturn(iQuery);
        when(iQuery.summaryMode(any(SummaryEnum.class))).thenReturn(iQuery);
        when(iQuery.returnBundle(Bundle.class)).thenReturn(iQuery);
        when(iQuery.execute()).thenReturn(bundle);

        assertThrows(
                EIPException.class,
                () -> observationHandler.getObservationByCodeSubjectEncounterAndOrder(
                        CODE_ID, SUBJECT_ID, ENCOUNTER_ID, "order-1"));
    }

    private Observation exactOrderObservation(String id, String orderId) {
        Observation observation = new Observation();
        observation.setId(id);
        observation.addBasedOn(new Reference("ServiceRequest/" + orderId).setType("ServiceRequest"));
        return observation;
    }

    @Test
    void shouldReturnObservationGivenEncounterConceptUidAnalysesResultAndCaptureDate() {
        // Setup
        Encounter savedResultEncounter = new Encounter();
        savedResultEncounter.setId(ENCOUNTER_ID);
        savedResultEncounter.setSubject(new Reference("Patient/456"));

        String analysesResult = "23";
        ServiceRequest serviceRequest = new ServiceRequest();
        serviceRequest.setId("service-request-123");

        // Act
        Observation observation = observationHandler.buildResultObservation(
                savedResultEncounter, serviceRequest, CODE_ID, analysesResult, DATE);

        // Verify
        assertNotNull(observation);
        assertEquals(Observation.ObservationStatus.FINAL, observation.getStatus());

        CodeableConcept code = observation.getCode();
        assertNotNull(code);
        Coding coding = code.getCodingFirstRep();
        assertEquals(CODE_ID, coding.getCode());
        assertEquals(savedResultEncounter.getSubject(), observation.getSubject());
        assertEquals(Date.from(Instant.parse(DATE)), ((DateTimeType) observation.getEffective()).getValue());
        assertEquals(Quantity.class, observation.getValue().getClass());
        assertEquals("Encounter/" + ENCOUNTER_ID, observation.getEncounter().getReference());
        assertEquals("ServiceRequest/service-request-123", observation.getBasedOnFirstRep().getReference());
        assertEquals("ServiceRequest", observation.getBasedOnFirstRep().getType());
    }

    @Test
    void shouldUseOAuthBearerTokenWhenOAuthIsEnabled() throws Exception {
        byte[] source = "source-report".getBytes(StandardCharsets.UTF_8);
        when(openmrsRestClient.send(
                        any(HttpRequest.class),
                        org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<byte[]>>any()))
                .thenReturn(openmrsRestResponse);
        when(openmrsRestResponse.statusCode()).thenReturn(200);
        when(openmrsRestResponse.body())
                .thenReturn(
                        ("{\"results\":[{\"uuid\":\"document-observation\",\"filename\":\"returned.pdf\","
                                        + "\"bytesMimeType\":\"application/pdf\"}]}")
                                .getBytes(StandardCharsets.UTF_8),
                        source);
        when(openmrsRestResponse.headers())
                .thenReturn(HttpHeaders.of(
                        java.util.Map.of("Content-Type", List.of("application/pdf")), (name, value) -> true));

        Observation existing = exactOrderObservation("document-observation", "order-1");
        when(openmrsFhirClient.read()).thenReturn(iRead);
        when(iRead.resource(Observation.class)).thenReturn(iReadTyped);
        when(iReadTyped.withId("document-observation")).thenReturn(iReadExecutable);
        when(iReadExecutable.execute()).thenReturn(existing);

        TokenCache tokenCache = mock(TokenCache.class);
        TokenInfo tokenInfo = mock(TokenInfo.class);
        when(tokenInfo.getAccessToken()).thenReturn("test-oauth-token-12345");
        when(tokenCache.getTokenInfo()).thenReturn(tokenInfo);

        observationHandler.setOauthEnabled(true);
        observationHandler.setTokenCache(tokenCache);

        ServiceRequest serviceRequest = new ServiceRequest();
        serviceRequest.setId("order-1");
        serviceRequest.setSubject(new Reference("Patient/patient-1"));
        Encounter encounter = new Encounter();
        encounter.setId("encounter-1");

        observationHandler.convergeReturnedDocument(
                source, "application/pdf", "returned.pdf", serviceRequest, encounter);

        org.mockito.ArgumentCaptor<HttpRequest> requestCaptor = org.mockito.ArgumentCaptor.forClass(HttpRequest.class);
        verify(openmrsRestClient, times(2)).send(
                requestCaptor.capture(),
                org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<byte[]>>any());

        List<HttpRequest> capturedRequests = requestCaptor.getAllValues();
        for (HttpRequest req : capturedRequests) {
            assertEquals(
                    "Bearer test-oauth-token-12345",
                    req.headers().firstValue("Authorization").orElse(null));
        }
    }

    @Test
    void shouldUseBasicAuthWhenOAuthIsDisabled() throws Exception {
        byte[] source = "source-report".getBytes(StandardCharsets.UTF_8);
        when(openmrsRestClient.send(
                        any(HttpRequest.class),
                        org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<byte[]>>any()))
                .thenReturn(openmrsRestResponse);
        when(openmrsRestResponse.statusCode()).thenReturn(200);
        when(openmrsRestResponse.body())
                .thenReturn(
                        ("{\"results\":[{\"uuid\":\"document-observation\",\"filename\":\"returned.pdf\","
                                        + "\"bytesMimeType\":\"application/pdf\"}]}")
                                .getBytes(StandardCharsets.UTF_8),
                        source);
        when(openmrsRestResponse.headers())
                .thenReturn(HttpHeaders.of(
                        java.util.Map.of("Content-Type", List.of("application/pdf")), (name, value) -> true));

        Observation existing = exactOrderObservation("document-observation", "order-1");
        when(openmrsFhirClient.read()).thenReturn(iRead);
        when(iRead.resource(Observation.class)).thenReturn(iReadTyped);
        when(iReadTyped.withId("document-observation")).thenReturn(iReadExecutable);
        when(iReadExecutable.execute()).thenReturn(existing);

        observationHandler.setOauthEnabled(false);
        observationHandler.setTokenCache(null);

        ServiceRequest serviceRequest = new ServiceRequest();
        serviceRequest.setId("order-1");
        serviceRequest.setSubject(new Reference("Patient/patient-1"));
        Encounter encounter = new Encounter();
        encounter.setId("encounter-1");

        observationHandler.convergeReturnedDocument(
                source, "application/pdf", "returned.pdf", serviceRequest, encounter);

        org.mockito.ArgumentCaptor<HttpRequest> requestCaptor = org.mockito.ArgumentCaptor.forClass(HttpRequest.class);
        verify(openmrsRestClient, times(2)).send(
                requestCaptor.capture(),
                org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<byte[]>>any());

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

    @Test
    void shouldVerifyOrderViaAttachmentRestMetadataWhenObservationBasedOnIsMissing() throws Exception {
        byte[] source = "source-report".getBytes(StandardCharsets.UTF_8);
        @SuppressWarnings("unchecked")
        HttpResponse<byte[]> searchResponse = mock(HttpResponse.class);
        when(searchResponse.statusCode()).thenReturn(200);
        when(searchResponse.body()).thenReturn("{\"results\":[]}".getBytes(StandardCharsets.UTF_8));

        @SuppressWarnings("unchecked")
        HttpResponse<byte[]> uploadResponse = mock(HttpResponse.class);
        when(uploadResponse.statusCode()).thenReturn(200);
        when(uploadResponse.body()).thenReturn("{\"uuid\":\"doc-uuid-1\"}".getBytes(StandardCharsets.UTF_8));

        @SuppressWarnings("unchecked")
        HttpResponse<byte[]> metadataResponse = mock(HttpResponse.class);
        when(metadataResponse.statusCode()).thenReturn(200);
        when(metadataResponse.body())
                .thenReturn("{\"order\":{\"uuid\":\"order-1\",\"type\":\"testorder\"}}".getBytes(StandardCharsets.UTF_8));

        @SuppressWarnings("unchecked")
        HttpResponse<byte[]> bytesResponse = mock(HttpResponse.class);
        when(bytesResponse.statusCode()).thenReturn(200);
        when(bytesResponse.body()).thenReturn(source);
        when(bytesResponse.headers())
                .thenReturn(HttpHeaders.of(
                        java.util.Map.of("Content-Type", List.of("application/pdf")), (name, value) -> true));

        when(openmrsRestClient.send(
                        any(HttpRequest.class),
                        org.mockito.ArgumentMatchers.<HttpResponse.BodyHandler<byte[]>>any()))
                .thenAnswer(invocation -> {
                    HttpRequest req = invocation.getArgument(0);
                    String uri = req.uri().toString();
                    if (uri.contains("/attachment?")) {
                        return searchResponse;
                    } else if (uri.endsWith("/attachment") && "POST".equals(req.method())) {
                        return uploadResponse;
                    } else if (uri.endsWith("/bytes")) {
                        return bytesResponse;
                    } else if (uri.contains("?v=full")) {
                        return metadataResponse;
                    }
                    return searchResponse;
                });

        Observation saved = new Observation();
        saved.setId("doc-uuid-1");
        // saved.getBasedOn() is intentionally empty
        when(openmrsFhirClient.read()).thenReturn(iRead);
        when(iRead.resource(Observation.class)).thenReturn(iReadTyped);
        when(iReadTyped.withId("doc-uuid-1")).thenReturn(iReadExecutable);
        when(iReadExecutable.execute()).thenReturn(saved);

        ServiceRequest serviceRequest = new ServiceRequest();
        serviceRequest.setId("order-1");
        serviceRequest.setSubject(new Reference("Patient/patient-1"));
        Encounter encounter = new Encounter();
        encounter.setId("encounter-1");

        Observation result = observationHandler.convergeReturnedDocument(
                source, "application/pdf", "returned.pdf", serviceRequest, encounter);

        assertNotNull(result);
        assertEquals("doc-uuid-1", result.getIdPart());
    }
}
