/**
 * The contents of this file are subject to the OpenMRS Public License
 * Version 1.0 (the "License"); you may not use this file except in
 * compliance with the License. You may obtain a copy of the License at
 * http://license.openmrs.org
 *
 * Software distributed under the License is distributed on an "AS IS"
 * basis, WITHOUT WARRANTY OF ANY KIND, either express or implied. See the
 * License for the specific language governing rights and limitations
 * under the License.
 *
 * Copyright (C) OpenMRS, LLC.  All Rights Reserved.
 */
package org.openmrs.module.patientflags.evaluator;

import java.util.List;
import java.util.Map;

import org.openmrs.Cohort;
import org.openmrs.Patient;
import org.openmrs.api.APIException;
import org.openmrs.api.context.Context;
import org.openmrs.module.patientflags.Flag;
import org.openmrs.module.patientflags.FlagValidationResult;
import org.openmrs.module.reporting.cohort.definition.CohortDefinition;
import org.openmrs.module.reporting.cohort.definition.service.CohortDefinitionService;
import org.openmrs.module.reporting.dataset.definition.DataSetDefinition;
import org.openmrs.module.reporting.dataset.definition.PatientDataSetDefinition;
import org.openmrs.module.reporting.dataset.definition.service.DataSetDefinitionService;
import org.openmrs.module.reporting.evaluation.EvaluationContext;
import org.openmrs.module.reporting.evaluation.EvaluationException;
import org.openmrs.module.reporting.evaluation.parameter.Mapped;

/**
 * Flags the patients selected by a query saved in the O3 Cohort Builder. The flag's criteria is the
 * UUID of that saved query, a reporting {@link PatientDataSetDefinition}; a patient matches when
 * every one of its row filters selects them, which is how the reporting module applies row filters.
 * Hospital staff build the criteria by clicking in the Cohort Builder instead of writing SQL or
 * Groovy.
 */
public class SavedQueryFlagEvaluator implements FlagEvaluator {

	/**
	 * @see FlagEvaluator#eval(Flag, Patient, Map)
	 */
	public Boolean eval(Flag flag, Patient patient, Map<Object, Object> context) {
		if (patient.getVoided()) {
			throw new APIException("Unable to evaluate saved-query flag " + flag.getName() + " against voided patient");
		}
		Cohort patientOnly = new Cohort();
		patientOnly.addMember(patient.getPatientId());
		return !evalCohort(flag, patientOnly, context).isEmpty();
	}

	/**
	 * @see FlagEvaluator#evalCohort(Flag, Cohort, Map)
	 */
	public Cohort evalCohort(Flag flag, Cohort cohort, Map<Object, Object> context) {
		List<Mapped<? extends CohortDefinition>> rowFilters = getRowFilters(flag);
		if (rowFilters.isEmpty()) {
			// a query without filters selects every patient; never flag the whole population
			return new Cohort();
		}
		EvaluationContext evaluationContext = new EvaluationContext();
		if (cohort != null) {
			evaluationContext.setBaseCohort(cohort);
		}
		CohortDefinitionService service = Context.getService(CohortDefinitionService.class);
		Cohort result = null;
		try {
			for (Mapped<? extends CohortDefinition> rowFilter : rowFilters) {
				Cohort selected = service.evaluate(rowFilter, evaluationContext);
				result = result == null ? new Cohort(selected.getMemberIds()) : Cohort.intersect(result, selected);
			}
		}
		catch (EvaluationException e) {
			throw new APIException("Unable to evaluate saved-query flag " + flag.getName() + ", " + e.getMessage(), e);
		}
		return result;
	}

	/**
	 * @see FlagEvaluator#validate(Flag)
	 */
	public FlagValidationResult validate(Flag flag) {
		try {
			if (getRowFilters(flag).isEmpty()) {
				return new FlagValidationResult(false, "patientflags.errors.savedQueryHasNoFilters");
			}
		}
		catch (APIException e) {
			return new FlagValidationResult(false, e.getMessage());
		}
		return new FlagValidationResult(true);
	}

	/**
	 * @see FlagEvaluator#evalMessage(Flag, int)
	 */
	public String evalMessage(Flag flag, int patientId) {
		return flag.getLocalizedMessage();
	}

	private List<Mapped<? extends CohortDefinition>> getRowFilters(Flag flag) {
		String queryUuid = flag.getCriteria() == null ? null : flag.getCriteria().trim();
		DataSetDefinition query = queryUuid == null || queryUuid.isEmpty() ? null
		        : Context.getService(DataSetDefinitionService.class).getDefinitionByUuid(queryUuid);
		if (!(query instanceof PatientDataSetDefinition)) {
			throw new APIException("Flag " + flag.getName() + " does not name a saved Cohort Builder query: " + queryUuid);
		}
		return ((PatientDataSetDefinition) query).getRowFilters();
	}
}
