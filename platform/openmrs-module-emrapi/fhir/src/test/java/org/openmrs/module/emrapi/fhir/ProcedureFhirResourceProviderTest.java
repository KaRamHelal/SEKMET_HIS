/**
 * This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under the terms
 * of the Healthcare Disclaimer located at http://openmrs.org/license. Copyright (C) OpenMRS Inc. OpenMRS is a registered
 * trademark and the OpenMRS graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.emrapi.fhir;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.util.Collections;
import java.util.Date;
import java.util.List;
import java.util.Locale;

import ca.uhn.fhir.rest.param.ReferenceParam;
import ca.uhn.fhir.rest.server.exceptions.ResourceNotFoundException;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.IdType;
import org.hl7.fhir.r4.model.Reference;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.openmrs.Concept;
import org.openmrs.ConceptName;
import org.openmrs.Encounter;
import org.openmrs.Patient;
import org.openmrs.Provider;
import org.openmrs.TestOrder;
import org.openmrs.api.PatientService;
import org.openmrs.module.emrapi.procedure.ProcedureService;
import org.openmrs.module.emrapi.procedure.ProcedureType;
import org.openmrs.module.fhir2.api.translators.ConceptTranslator;
import org.openmrs.module.fhir2.api.translators.EncounterReferenceTranslator;
import org.openmrs.module.fhir2.api.translators.OrderReferenceTranslator;
import org.openmrs.module.fhir2.api.translators.PatientReferenceTranslator;
import org.openmrs.module.fhir2.api.translators.PractitionerReferenceTranslator;

class ProcedureFhirResourceProviderTest {

	private static final String PROCEDURE_UUID = "procedure-uuid";

	private static final String PATIENT_UUID = "patient-uuid";

	private ProcedureService procedureService;

	private PatientService patientService;

	private ConceptTranslator conceptTranslator;

	private PatientReferenceTranslator patientReferenceTranslator;

	private EncounterReferenceTranslator<Encounter> encounterReferenceTranslator;

	private OrderReferenceTranslator orderReferenceTranslator;

	private PractitionerReferenceTranslator<Provider> practitionerReferenceTranslator;

	private ProcedureFhirResourceProvider provider;

	private org.openmrs.module.emrapi.procedure.Procedure source;

	@BeforeEach
	@SuppressWarnings("unchecked")
	void setUp() {
		procedureService = mock(ProcedureService.class);
		patientService = mock(PatientService.class);
		conceptTranslator = mock(ConceptTranslator.class);
		patientReferenceTranslator = mock(PatientReferenceTranslator.class);
		encounterReferenceTranslator = mock(EncounterReferenceTranslator.class);
		orderReferenceTranslator = mock(OrderReferenceTranslator.class);
		practitionerReferenceTranslator = mock(PractitionerReferenceTranslator.class);
		provider = new ProcedureFhirResourceProvider(procedureService, patientService, conceptTranslator,
		        patientReferenceTranslator, encounterReferenceTranslator, orderReferenceTranslator,
		        practitionerReferenceTranslator);

		source = buildProcedure();
		when(patientReferenceTranslator.toFhirResource(source.getPatient())).thenReturn(new Reference("Patient/" + PATIENT_UUID));
		when(encounterReferenceTranslator.toFhirResource(source.getEncounter()))
		        .thenReturn(new Reference("Encounter/encounter-uuid"));
		when(orderReferenceTranslator.toFhirResource(source.getRequestedOrder()))
		        .thenReturn(new Reference("ServiceRequest/order-uuid"));
		when(practitionerReferenceTranslator.toFhirResource(source.getPerformer()))
		        .thenReturn(new Reference("Practitioner/provider-uuid"));
		when(conceptTranslator.toFhirResource(source.getProcedureCoded()))
		        .thenReturn(new CodeableConcept().setText("Procedure code"));
		when(conceptTranslator.toFhirResource(source.getBodySite()))
		        .thenReturn(new CodeableConcept().setText("Body site"));
		when(conceptTranslator.toFhirResource(source.getOutcomeCoded()))
		        .thenReturn(new CodeableConcept().setText("Outcome"));
	}

	@Test
	void shouldExposeTheNativeProcedureWithRequestAndPerformerLineage() {
		org.hl7.fhir.r4.model.Procedure result = provider.toFhirResource(source);

		assertEquals(PROCEDURE_UUID, result.getIdElement().getIdPart());
		assertEquals(org.hl7.fhir.r4.model.Procedure.ProcedureStatus.COMPLETED, result.getStatus());
		assertEquals("Patient/" + PATIENT_UUID, result.getSubject().getReference());
		assertEquals("Encounter/encounter-uuid", result.getEncounter().getReference());
		assertEquals("ServiceRequest/order-uuid", result.getBasedOnFirstRep().getReference());
		assertEquals("Practitioner/provider-uuid", result.getPerformerFirstRep().getActor().getReference());
		assertEquals("Procedure code", result.getCode().getText());
		assertEquals("Current", result.getCategory().getText());
		assertEquals("Body site", result.getBodySiteFirstRep().getText());
		assertEquals(source.getStartDateTime(), result.getPerformedPeriod().getStart());
		assertEquals(source.getEndDateTime(), result.getPerformedPeriod().getEnd());
		assertEquals("Outcome", result.getOutcome().getText());
		assertEquals("Procedure note", result.getNoteFirstRep().getText());
	}

	@Test
	void shouldReadTheNativeProcedureByUuid() {
		when(procedureService.getProcedureByUuid(PROCEDURE_UUID)).thenReturn(source);

		org.hl7.fhir.r4.model.Procedure result = provider.getProcedureById(new IdType(PROCEDURE_UUID));

		assertEquals(PROCEDURE_UUID, result.getIdElement().getIdPart());
	}

	@Test
	void shouldNotExposeMissingOrVoidedProcedures() {
		when(procedureService.getProcedureByUuid("missing")).thenReturn(null);

		assertThrows(ResourceNotFoundException.class, () -> provider.getProcedureById(new IdType("missing")));

		source.setVoided(true);
		when(procedureService.getProcedureByUuid(PROCEDURE_UUID)).thenReturn(source);
		assertThrows(ResourceNotFoundException.class,
		        () -> provider.getProcedureById(new IdType(PROCEDURE_UUID)));
	}

	@Test
	void shouldSearchTheSameNativePatientProcedures() {
		Patient patient = source.getPatient();
		when(patientService.getPatientByUuid(PATIENT_UUID)).thenReturn(patient);
		when(procedureService.getProceduresByPatient(patient, false, null, null))
		        .thenReturn(Collections.singletonList(source));
		ReferenceParam patientReference = new ReferenceParam();
		patientReference.setValue("Patient/" + PATIENT_UUID);

		List<org.hl7.fhir.r4.model.Procedure> result = provider.searchProcedures(patientReference);

		assertEquals(1, result.size());
		assertEquals(PROCEDURE_UUID, result.get(0).getIdElement().getIdPart());
	}

	private org.openmrs.module.emrapi.procedure.Procedure buildProcedure() {
		Patient patient = new Patient();
		patient.setUuid(PATIENT_UUID);
		Encounter encounter = new Encounter();
		encounter.setUuid("encounter-uuid");
		TestOrder requestedOrder = new TestOrder();
		requestedOrder.setUuid("order-uuid");
		Provider performer = new Provider();
		performer.setUuid("provider-uuid");

		Concept procedureCode = new Concept();
		Concept bodySite = new Concept();
		Concept outcome = new Concept();
		Concept status = new Concept();
		status.addName(new ConceptName("Completed", Locale.ENGLISH));
		ProcedureType procedureType = new ProcedureType();
		procedureType.setName("Current");

		org.openmrs.module.emrapi.procedure.Procedure procedure = new org.openmrs.module.emrapi.procedure.Procedure();
		procedure.setUuid(PROCEDURE_UUID);
		procedure.setPatient(patient);
		procedure.setEncounter(encounter);
		procedure.setRequestedOrder(requestedOrder);
		procedure.setPerformer(performer);
		procedure.setProcedureCoded(procedureCode);
		procedure.setBodySite(bodySite);
		procedure.setOutcomeCoded(outcome);
		procedure.setStatus(status);
		procedure.setProcedureType(procedureType);
		procedure.setStartDateTime(new Date(1_700_000_000_000L));
		procedure.setEndDateTime(new Date(1_700_000_900_000L));
		procedure.setNotes("Procedure note");
		procedure.setDateCreated(new Date(1_700_000_000_000L));
		procedure.setVoided(false);
		return procedure;
	}
}
