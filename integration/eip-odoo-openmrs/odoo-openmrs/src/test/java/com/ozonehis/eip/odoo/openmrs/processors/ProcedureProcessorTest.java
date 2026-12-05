/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.processors;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mockingDetails;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;

import ca.uhn.fhir.rest.client.api.IGenericClient;
import com.ozonehis.eip.odoo.openmrs.client.OdooClient;
import com.ozonehis.eip.odoo.openmrs.handlers.odoo.CompanyHandler;
import com.ozonehis.eip.odoo.openmrs.handlers.odoo.SaleOrderHandler;
import com.ozonehis.eip.odoo.openmrs.handlers.openmrs.EncounterHandler;
import com.ozonehis.eip.odoo.openmrs.handlers.openmrs.PatientHandler;
import com.ozonehis.eip.odoo.openmrs.model.SaleOrder;
import java.time.Instant;
import java.util.Date;
import java.util.Map;
import org.apache.camel.CamelExecutionException;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.Patient;
import org.hl7.fhir.r4.model.Period;
import org.hl7.fhir.r4.model.Procedure;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.Answers;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.openmrs.eip.EIPException;

class ProcedureProcessorTest extends BaseProcessorTest {

    private static final String PROCEDURE_UUID = "8bc9f5e2-1d4e-47a7-9e4f-0ecb74397b65";

    private static final String REQUEST_UUID = "4237a01f-29c5-4167-9d8e-96d6e590aa33";

    private static final String PATIENT_UUID = "9a936e42-904d-4d9d-a92e-e910245c0435";

    private static final String ENCOUNTER_UUID = "68f6b0f0-50d6-43a8-b542-4337a61c65ea";

    private static final String VISIT_UUID = "fe773f13-aead-44f2-9801-84f20d051d5f";

    @Mock(answer = Answers.RETURNS_DEEP_STUBS)
    private IGenericClient openmrsFhirClient;

    @Mock
    private PatientHandler patientHandler;

    @Mock
    private EncounterHandler encounterHandler;

    @Mock
    private CompanyHandler companyHandler;

    @Mock
    private SaleOrderHandler saleOrderHandler;

    @Mock
    private OdooClient odooClient;

    @InjectMocks
    private ProcedureProcessor processor;

    private static AutoCloseable mocksCloser;

    @BeforeEach
    void setup() {
        mocksCloser = openMocks(this);
        when(openmrsFhirClient
                        .read()
                        .resource(ServiceRequest.class)
                        .withId(REQUEST_UUID)
                        .execute())
                .thenReturn(request(PATIENT_UUID));
        Patient patient = new Patient();
        patient.setId(PATIENT_UUID);
        when(patientHandler.getPatientByPatientID(PATIENT_UUID)).thenReturn(patient);
        Encounter encounter = new Encounter();
        encounter.setId(ENCOUNTER_UUID);
        encounter.setPartOf(new Reference("Encounter/" + VISIT_UUID));
        encounter.addLocation().setLocation(
                new Reference("Location/7f65d926-57d6-4402-ae10-a5b3bcbf7986"));
        when(encounterHandler.getEncounterByEncounterID(ENCOUNTER_UUID)).thenReturn(encounter);
        when(companyHandler.getDefaultCompanyId()).thenReturn(7);
        when(saleOrderHandler.getDraftSaleOrderIfExistsByVisitId(VISIT_UUID, null))
                .thenReturn(new SaleOrder());
    }

    @AfterAll
    static void close() throws Exception {
        mocksCloser.close();
    }

    @Test
    void shouldNotReplaceTheRequestWithASecondProcedureCharge() {
        Procedure procedure = procedure(Procedure.ProcedureStatus.COMPLETED);
        // The real client refuses a completed Procedure without its performer and completion time,
        // before any Odoo call.
        when(odooClient.applyDoctorFee(any(), any(), any(), any())).thenCallRealMethod();

        CamelExecutionException refused = assertThrows(
                CamelExecutionException.class, () -> processor.process(createExchange(procedure, "u")));
        assertTrue(refused.getCause() instanceof EIPException);

        verifyNoInteractions(saleOrderHandler);
    }

    @Test
    void shouldSendOneValidatedCompletedProcedureToTheExistingOdooClient() {
        Procedure procedure = completedProcedure();

        processor.process(createExchange(procedure, "u"));

        assertTrue(mockingDetails(odooClient).getInvocations().stream()
                .anyMatch(invocation -> "applyDoctorFee".equals(invocation.getMethod().getName())));
        verifyNoInteractions(saleOrderHandler);
    }

    @Test
    void shouldRejectMismatchedRequestPatientBeforeAnyOdooEffect() {
        when(openmrsFhirClient
                        .read()
                        .resource(ServiceRequest.class)
                        .withId(REQUEST_UUID)
                        .execute())
                .thenReturn(request("f39869c3-6262-4ca4-b16d-bf4778742657"));

        assertThrows(
                CamelExecutionException.class,
                () -> processor.process(createExchange(procedure(Procedure.ProcedureStatus.COMPLETED), "u")));

        verifyNoInteractions(saleOrderHandler);
    }

    @Test
    void shouldKeepTheProvisionalRequestWhileProcedureIsNotCompleted() {
        processor.process(createExchange(procedure(Procedure.ProcedureStatus.INPROGRESS), "u"));

        verifyNoInteractions(saleOrderHandler);
        verifyNoInteractions(odooClient);
    }

    @Test
    void shouldNotDeleteAChargeWhenCompletionIsCorrected() {
        processor.process(createExchange(procedure(Procedure.ProcedureStatus.ENTEREDINERROR), "u"));

        verifyNoInteractions(saleOrderHandler);
        verifyNoInteractions(odooClient);
    }

    @Test
    void shouldNotTranslatePhysicalDeletionIntoCommercialCancellation() {
        var exchange = createExchange(null, "d");
        org.openmrs.eip.mysql.watcher.Event event = new org.openmrs.eip.mysql.watcher.Event();
        event.setTableName("emrapi_procedure");
        event.setOperation("d");
        event.setIdentifier(PROCEDURE_UUID);
        exchange.getMessage().setBody(event);

        processor.process(exchange);

        verifyNoInteractions(saleOrderHandler);
        assertTrue(mockingDetails(odooClient).getInvocations().stream()
                .anyMatch(invocation -> "applyDoctorFeeTombstone".equals(invocation.getMethod().getName())));
    }

    @Test
    void shouldSendSoftVoidAsAReversalFactWithoutHydratingFhir() {
        var exchange = createExchange(null, "v");
        org.openmrs.eip.mysql.watcher.Event event = new org.openmrs.eip.mysql.watcher.Event();
        event.setTableName("emrapi_procedure");
        event.setOperation("u");
        event.setIdentifier(PROCEDURE_UUID);
        event.setCurrentState(Map.of("voided", 1, "date_voided", 1789160400000L));
        exchange.getMessage().setBody(event);

        processor.process(exchange);

        assertTrue(mockingDetails(odooClient).getInvocations().stream()
                .anyMatch(invocation -> "applyDoctorFeeTombstone".equals(invocation.getMethod().getName())));
        verifyNoInteractions(saleOrderHandler);
    }

    private Procedure procedure(Procedure.ProcedureStatus status) {
        Procedure procedure = new Procedure();
        procedure.setId(PROCEDURE_UUID);
        procedure.getMeta().setVersionId("3");
        procedure.setStatus(status);
        procedure.addBasedOn(new Reference("ServiceRequest/" + REQUEST_UUID));
        procedure.setSubject(new Reference("Patient/" + PATIENT_UUID));
        procedure.setEncounter(new Reference("Encounter/" + ENCOUNTER_UUID));
        return procedure;
    }

    private Procedure completedProcedure() {
        Procedure procedure = procedure(Procedure.ProcedureStatus.COMPLETED);
        procedure.addPerformer().setActor(
                new Reference("Practitioner/78fc767c-1b02-4fd9-8e6e-7889c28356a8"));
        procedure.setPerformed(
                new Period().setEnd(Date.from(Instant.parse("2026-09-12T01:02:03Z"))));
        return procedure;
    }

    private ServiceRequest request(String patientUuid) {
        ServiceRequest request = new ServiceRequest();
        request.setId(REQUEST_UUID);
        request.setSubject(new Reference("Patient/" + patientUuid));
        request.setEncounter(new Reference("Encounter/" + ENCOUNTER_UUID));
        return request;
    }
}
