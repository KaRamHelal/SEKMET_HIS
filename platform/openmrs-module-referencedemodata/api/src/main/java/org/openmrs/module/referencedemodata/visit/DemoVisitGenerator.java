/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.referencedemodata.visit;

import java.time.LocalDateTime;
import java.util.Date;
import java.util.Comparator;
import java.util.List;
import org.openmrs.Encounter;
import org.openmrs.Concept;
import org.openmrs.EncounterRole;
import org.openmrs.EncounterType;
import org.openmrs.Form;
import org.openmrs.Location;
import org.openmrs.Patient;
import org.openmrs.Provider;
import org.openmrs.Visit;
import org.openmrs.VisitType;
import org.openmrs.api.EncounterService;
import org.openmrs.api.FormService;
import org.openmrs.api.VisitService;
import org.openmrs.api.context.Context;
import org.openmrs.module.referencedemodata.diagnosis.DemoDiagnosisGenerator;
import org.openmrs.module.referencedemodata.obs.DemoObsGenerator;
import org.openmrs.module.referencedemodata.orders.DemoOrderGenerator;
import org.openmrs.module.referencedemodata.providers.DemoProviderGenerator;

import org.openmrs.module.referencedemodata.SekmetHospitalLocations;
import org.openmrs.module.referencedemodata.patient.DemoPersonGenerator.Journey;
import org.openmrs.module.referencedemodata.patient.DemoPersonGenerator.Profile;
import org.openmrs.module.bedmanagement.constants.BedStatus;
import org.openmrs.module.bedmanagement.entity.Bed;
import org.openmrs.module.bedmanagement.service.BedManagementService;

import static org.openmrs.module.referencedemodata.ReferenceDemoDataUtils.toDate;

public class DemoVisitGenerator {
	
	private final DemoProviderGenerator providerGenerator;
	
	private final DemoObsGenerator obsGenerator;
	
	private final DemoOrderGenerator orderGenerator;
	
	private final DemoDiagnosisGenerator diagnosisGenerator;
	
	private FormService fs = null;
	
	private EncounterService es = null;
	
	private VisitService vs = null;
	
	private EncounterRole clinicianRole = null;
	
	private Form visitNoteForm = null;
	
	
	public DemoVisitGenerator(DemoProviderGenerator providerGenerator, DemoObsGenerator obsGenerator,
			DemoOrderGenerator orderGenerator, DemoDiagnosisGenerator diagnosisGenerator) {
		this.providerGenerator = providerGenerator;
		this.obsGenerator = obsGenerator;
		this.orderGenerator = orderGenerator;
		this.diagnosisGenerator = diagnosisGenerator;
	}

	public Visit createProfileVisit(Patient patient, Profile profile, int visitIndex, int totalVisits) {
		boolean inpatient = profile.journey == Journey.INPATIENT;
		Location location = inpatient || profile.journey == Journey.DIALYSIS
				? Context.getLocationService().getLocationByUuid(profile.wardUuid)
				: SekmetHospitalLocations.outpatientLocation();
		if (location == null || location.getRetired()) {
			throw new IllegalStateException("The selected native care location is unavailable");
		}
		String typeUuid = inpatient || profile.journey == Journey.DIALYSIS
				? "7b0f5697-27e3-40c4-8bae-f4049abfb4ed"
				: "287463d3-2233-4c69-9851-5841a1f5e109";
		VisitType visitType = getVisitService().getVisitTypeByUuid(typeUuid);
		if (visitType == null || visitType.getRetired()) {
			throw new IllegalStateException("The native visit type is unavailable");
		}

		LocalDateTime start = inpatient
				? LocalDateTime.now().minusHours("6ac0b415-8241-41e3-9c1e-bbd82f053174".equals(profile.wardUuid) ? 8 : 24)
				: LocalDateTime.now().minusDays(7L + 120L * (totalVisits - visitIndex - 1));
		Visit visit = new Visit(patient, visitType, toDate(start));
		visit.setLocation(location);
		Provider nurse = providerGenerator.getNurse();
		Provider doctor = providerGenerator.getDoctor();
		Encounter admission = null;
		if (inpatient) {
			admission = createEncounter("Admission", patient, toDate(start), location, doctor);
			getEncounterService().saveEncounter(admission);
			visit.addEncounter(admission);
		}
		Encounter vitals = createEncounter("Vitals", patient, toDate(start.plusMinutes(10)), location, nurse);
		getEncounterService().saveEncounter(vitals);
		obsGenerator.createProfileVitals(patient, vitals, location, profile);
		visit.addEncounter(vitals);
		visit.addEncounter(createProfileNote(patient, profile, visitIndex, totalVisits,
				toDate(start.plusMinutes(25)), location, doctor));
		boolean dialysis = profile.journey == Journey.DIALYSIS;
		if (dialysis || inpatient && !"6ac0b415-8241-41e3-9c1e-bbd82f053174".equals(profile.wardUuid)) {
			String conceptUuid = dialysis
					? "790AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
					: "1019AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";
			Concept test = Context.getConceptService().getConceptByUuid(conceptUuid);
			if (test == null) {
				throw new IllegalStateException("Native laboratory order concept is unavailable");
			}
			Encounter orderEncounter = createEncounter("Order", patient,
					toDate(start.plusMinutes(35)), location, doctor);
			getEncounterService().saveEncounter(orderEncounter);
			visit.addEncounter(orderEncounter);
			orderGenerator.createProfileTestOrder(orderEncounter, test, inpatient);
		}

		if (!inpatient) {
			visit.setStopDatetime(toDate(start.plusHours(2)));
		}
		Visit saved = getVisitService().saveVisit(visit);
		if (inpatient) {
			BedManagementService beds = Context.getService(BedManagementService.class);
			List<Bed> available = beds.getBeds(location.getUuid(), null, BedStatus.AVAILABLE, null, null);
			available.sort(Comparator.comparing(Bed::getBedNumber));
			if (available.isEmpty()) {
				throw new IllegalStateException("No native bed or cot is available in the selected ward");
			}
			beds.assignPatientToBed(patient, admission, available.get(0).getId().toString());
		}
		return saved;
	}

	private Encounter createProfileNote(Patient patient, Profile profile, int visitIndex, int totalVisits,
			Date when, Location location, Provider doctor) {
		Encounter note = createEncounter("Visit Note", patient, when, location, doctor);
		note.setForm(getVisitNoteForm());
		getEncounterService().saveEncounter(note);
		String phase = visitIndex == totalVisits - 1 ? "الزيارة الأحدث" : "زيارة متابعة سابقة";
		String narrative = "سبب الزيارة: " + profile.reason + ". " + phase
				+ ". التاريخ المرضي والدوائي المبلغ عنه: " + profile.clinicalHistory
				+ " الحساسية والعلامات الحيوية موثقة في السجل المنظم."
				+ " الخطة: متابعة الحالة في القسم المختص وتوثيق أي تغير سريري في الملف.";
		obsGenerator.createTextObs("CIEL:162169", narrative, patient, note, when, location);
		if (profile.diagnosisUuid != null) {
			diagnosisGenerator.createDiagnosis(patient, note, profile.diagnosisUuid);
		}
		return note;
	}
	
	protected Encounter createEncounter(String encounterType, Patient patient, Date encounterTime, Location location,
			Provider provider) {
		Encounter encounter = new Encounter();
		encounter.setEncounterDatetime(encounterTime);
		encounter.setEncounterType(getEncounterType(encounterType));
		encounter.setPatient(patient);
		encounter.setLocation(location);
		encounter.addProvider(getClinicianRole(), provider);
		return encounter;
	}
	
	private EncounterType getEncounterType(String name) {
		EncounterType encounterType = getEncounterService().getEncounterType(name);
		if (encounterType == null) {
			encounterType = new EncounterType(name, "");
			encounterType.setCreator(Context.getAuthenticatedUser());
			encounterType.setDateCreated(new Date());
			getEncounterService().saveEncounterType(encounterType);
		}
		return encounterType;
	}
	
	protected EncounterRole getClinicianRole() {
		if (clinicianRole == null) {
			clinicianRole = getEncounterService().getEncounterRoleByName("Clinician");
		}
		
		return clinicianRole;
	}
	
	protected Form getVisitNoteForm() {
		if (visitNoteForm == null) {
			visitNoteForm = getFormService().getForm("Visit Note");
		}
		
		return visitNoteForm;
	}
	
	protected FormService getFormService() {
		if (fs == null) {
			fs = Context.getFormService();
		}
		
		return fs;
	}
	
	protected EncounterService getEncounterService() {
		if (es == null) {
			es = Context.getEncounterService();
		}
		
		return es;
	}
	
	protected VisitService getVisitService() {
		if (vs == null) {
			vs = Context.getVisitService();
		}
		return vs;
	}
}
