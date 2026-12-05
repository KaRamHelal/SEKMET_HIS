/**
 * This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under the terms
 * of the Healthcare Disclaimer located at http://openmrs.org/license. Copyright (C) OpenMRS Inc. OpenMRS is a registered
 * trademark and the OpenMRS graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.emrapi.fhir;

import static org.openmrs.module.fhir2.api.translators.impl.FhirTranslatorUtils.getLastUpdated;
import static org.openmrs.module.fhir2.api.translators.impl.FhirTranslatorUtils.getVersionId;

import javax.annotation.Nonnull;

import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.stream.Collectors;

import ca.uhn.fhir.rest.annotation.IdParam;
import ca.uhn.fhir.rest.annotation.Read;
import ca.uhn.fhir.rest.annotation.RequiredParam;
import ca.uhn.fhir.rest.annotation.Search;
import ca.uhn.fhir.rest.param.ReferenceParam;
import ca.uhn.fhir.rest.server.IResourceProvider;
import ca.uhn.fhir.rest.server.exceptions.ResourceNotFoundException;
import org.hl7.fhir.instance.model.api.IBaseResource;
import org.hl7.fhir.r4.model.Annotation;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.IdType;
import org.hl7.fhir.r4.model.Period;
import org.openmrs.Concept;
import org.openmrs.Encounter;
import org.openmrs.Patient;
import org.openmrs.Provider;
import org.openmrs.api.PatientService;
import org.openmrs.module.emrapi.procedure.ProcedureService;
import org.openmrs.module.fhir2.api.annotations.R4Provider;
import org.openmrs.module.fhir2.api.translators.ConceptTranslator;
import org.openmrs.module.fhir2.api.translators.EncounterReferenceTranslator;
import org.openmrs.module.fhir2.api.translators.OrderReferenceTranslator;
import org.openmrs.module.fhir2.api.translators.PatientReferenceTranslator;
import org.openmrs.module.fhir2.api.translators.PractitionerReferenceTranslator;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Component("emrapiProcedureFhirR4ResourceProvider")
@R4Provider
public class ProcedureFhirResourceProvider implements IResourceProvider {

	private final ProcedureService procedureService;

	private final PatientService patientService;

	private final ConceptTranslator conceptTranslator;

	private final PatientReferenceTranslator patientReferenceTranslator;

	private final EncounterReferenceTranslator<Encounter> encounterReferenceTranslator;

	private final OrderReferenceTranslator orderReferenceTranslator;

	private final PractitionerReferenceTranslator<Provider> practitionerReferenceTranslator;

	@Autowired
	public ProcedureFhirResourceProvider(ProcedureService procedureService, PatientService patientService,
	        ConceptTranslator conceptTranslator, PatientReferenceTranslator patientReferenceTranslator,
	        EncounterReferenceTranslator<Encounter> encounterReferenceTranslator,
	        OrderReferenceTranslator orderReferenceTranslator,
	        PractitionerReferenceTranslator<Provider> practitionerReferenceTranslator) {
		this.procedureService = procedureService;
		this.patientService = patientService;
		this.conceptTranslator = conceptTranslator;
		this.patientReferenceTranslator = patientReferenceTranslator;
		this.encounterReferenceTranslator = encounterReferenceTranslator;
		this.orderReferenceTranslator = orderReferenceTranslator;
		this.practitionerReferenceTranslator = practitionerReferenceTranslator;
	}

	@Override
	public Class<? extends IBaseResource> getResourceType() {
		return org.hl7.fhir.r4.model.Procedure.class;
	}

	@Read
	public org.hl7.fhir.r4.model.Procedure getProcedureById(@IdParam @Nonnull IdType id) {
		org.openmrs.module.emrapi.procedure.Procedure procedure = procedureService.getProcedureByUuid(id.getIdPart());
		if (procedure == null || procedure.getVoided()) {
			throw new ResourceNotFoundException("Could not find Procedure with Id " + id.getIdPart());
		}
		return toFhirResource(procedure);
	}

	@Search
	public List<org.hl7.fhir.r4.model.Procedure> searchProcedures(
	        @RequiredParam(name = org.hl7.fhir.r4.model.Procedure.SP_PATIENT) ReferenceParam patientReference) {
		Patient patient = patientService.getPatientByUuid(patientReference.getIdPart());
		if (patient == null) {
			return Collections.emptyList();
		}
		return procedureService.getProceduresByPatient(patient, false, null, null).stream().map(this::toFhirResource)
		        .collect(Collectors.toList());
	}

	org.hl7.fhir.r4.model.Procedure toFhirResource(org.openmrs.module.emrapi.procedure.Procedure source) {
		org.hl7.fhir.r4.model.Procedure target = new org.hl7.fhir.r4.model.Procedure();
		target.setId(source.getUuid());
		target.setStatus(toFhirStatus(source));
		target.setSubject(patientReferenceTranslator.toFhirResource(source.getPatient()));

		if (source.getEncounter() != null) {
			target.setEncounter(encounterReferenceTranslator.toFhirResource(source.getEncounter()));
		}
		if (source.getRequestedOrder() != null) {
			target.addBasedOn(orderReferenceTranslator.toFhirResource(source.getRequestedOrder()));
		}
		if (source.getPerformer() != null) {
			target.addPerformer().setActor(practitionerReferenceTranslator.toFhirResource(source.getPerformer()));
		}

		if (source.getProcedureCoded() != null) {
			target.setCode(conceptTranslator.toFhirResource(source.getProcedureCoded()));
		} else if (source.getProcedureNonCoded() != null) {
			target.setCode(new CodeableConcept().setText(source.getProcedureNonCoded()));
		}
		if (source.getProcedureType() != null) {
			target.setCategory(new CodeableConcept().setText(source.getProcedureType().getName()));
		}
		if (source.getBodySite() != null) {
			target.addBodySite(conceptTranslator.toFhirResource(source.getBodySite()));
		}
		if (source.getStartDateTime() != null || source.getEndDateTime() != null) {
			target.setPerformed(new Period().setStart(source.getStartDateTime()).setEnd(source.getEndDateTime()));
		}
		if (source.getOutcomeCoded() != null) {
			target.setOutcome(conceptTranslator.toFhirResource(source.getOutcomeCoded()));
		} else if (source.getOutcomeNonCoded() != null) {
			target.setOutcome(new CodeableConcept().setText(source.getOutcomeNonCoded()));
		}
		if (source.getNotes() != null) {
			target.addNote(new Annotation().setText(source.getNotes()));
		}

		target.getMeta().setLastUpdated(getLastUpdated(source));
		target.getMeta().setVersionId(getVersionId(source));
		return target;
	}

	private org.hl7.fhir.r4.model.Procedure.ProcedureStatus toFhirStatus(
	        org.openmrs.module.emrapi.procedure.Procedure source) {
		if (source.getVoided()) {
			return org.hl7.fhir.r4.model.Procedure.ProcedureStatus.ENTEREDINERROR;
		}

		Concept status = source.getStatus();
		if (status == null || status.getName(Locale.ENGLISH) == null) {
			return org.hl7.fhir.r4.model.Procedure.ProcedureStatus.UNKNOWN;
		}

		switch (status.getName(Locale.ENGLISH).getName().trim().toLowerCase(Locale.ENGLISH)) {
			case "preparation":
				return org.hl7.fhir.r4.model.Procedure.ProcedureStatus.PREPARATION;
			case "in-progress":
				return org.hl7.fhir.r4.model.Procedure.ProcedureStatus.INPROGRESS;
			case "completed":
				return org.hl7.fhir.r4.model.Procedure.ProcedureStatus.COMPLETED;
			default:
				return org.hl7.fhir.r4.model.Procedure.ProcedureStatus.UNKNOWN;
		}
	}
}
