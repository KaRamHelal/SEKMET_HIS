/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.referencedemodata.diagnosis;

import org.openmrs.Condition;
import org.openmrs.ConditionVerificationStatus;
import org.openmrs.Concept;
import org.openmrs.Diagnosis;
import org.openmrs.Encounter;
import org.openmrs.Patient;
import org.openmrs.api.DiagnosisService;
import org.openmrs.api.context.Context;
import org.openmrs.module.referencedemodata.DemoDataConceptCache;
import org.openmrs.module.referencedemodata.condition.DemoConditionGenerator;


public class DemoDiagnosisGenerator {
	
	private DiagnosisService diagnosisService;
	
	private final DemoConditionGenerator conditionGenerator;
	
	private final DemoDataConceptCache conceptCache;
	
	public DemoDiagnosisGenerator(DemoDataConceptCache conceptCache, DemoConditionGenerator conditionGenerator) {
		this.conceptCache = conceptCache;
		this.conditionGenerator = conditionGenerator;
	}
	
	public void createDiagnosis(Patient patient, Encounter encounter, String conceptUuid) {
		Concept concept = conceptCache.findConcept(conceptUuid);
		if (concept == null) {
			throw new IllegalStateException("A reviewed Egyptian V2 diagnosis concept is unavailable");
		}
		Condition condition = conditionGenerator.createCondition(patient, encounter, concept);
		
		Diagnosis diagnosis = new Diagnosis();
		diagnosis.setCondition(condition);
		diagnosis.setDiagnosis(condition.getCondition());
		diagnosis.setEncounter(encounter);
		diagnosis.setCertainty(ConditionVerificationStatus.CONFIRMED);
		diagnosis.setPatient(patient);
		diagnosis.setRank(1);
		diagnosis.setDateCreated(encounter.getEncounterDatetime());
		
		getDiagnosisService().save(diagnosis);
	}
	
	protected DiagnosisService getDiagnosisService() {
		if (diagnosisService == null) {
			diagnosisService = Context.getDiagnosisService();
		}
		
		return diagnosisService;
	}
}
