/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.fhir2.api.validators;

import java.util.Set;

import org.openmrs.Obs;
import org.openmrs.Order;
import org.openmrs.Provider;
import org.openmrs.annotation.Handler;
import org.openmrs.module.fhir2.FhirConstants;
import org.openmrs.module.fhir2.model.FhirDiagnosticReport;
import org.springframework.lang.NonNull;
import org.springframework.validation.Errors;
import org.springframework.validation.Validator;

@Handler(supports = FhirDiagnosticReport.class, order = 50)
public class DiagnosticReportValidator implements Validator {
	
	@Override
	public boolean supports(@NonNull Class<?> clazz) {
		return FhirDiagnosticReport.class.isAssignableFrom(clazz);
	}
	
	@Override
	public void validate(@NonNull Object target, @NonNull Errors errors) {
		if (!(target instanceof FhirDiagnosticReport)) {
			return;
		}
		
		FhirDiagnosticReport diagnosticReport = (FhirDiagnosticReport) target;
		
		if (diagnosticReport.getStatus() == null) {
			errors.rejectValue("status", "diagnosticReport.error.statusRequired");
		}
		
		if (diagnosticReport.getCode() == null) {
			errors.rejectValue("code", "diagnosticReport.error.codeRequired");
		}
		
		validateImagingReport(diagnosticReport, errors);
	}
	
	private void validateImagingReport(FhirDiagnosticReport report, Errors errors) {
		Set<Order> orders = report.getOrders();
		if (orders == null || orders.stream().noneMatch(this::isImagingOrder)) {
			return;
		}
		if (orders.size() != 1) {
			errors.rejectValue("orders", "diagnosticReport.error.imagingOrderCardinality");
			return;
		}
		Order order = orders.iterator().next();
		if (!sameUuid(report.getUuid(), order)) {
			errors.rejectValue("uuid", "diagnosticReport.error.imagingUuidMismatch");
		}
		if (!sameUuid(report.getSubject(), order.getPatient())) {
			errors.rejectValue("subject", "diagnosticReport.error.imagingPatientMismatch");
		}
		if (!sameUuid(report.getEncounter(), order.getEncounter())) {
			errors.rejectValue("encounter", "diagnosticReport.error.imagingEncounterMismatch");
		}
		if (!sameUuid(report.getCode(), order.getConcept())) {
			errors.rejectValue("code", "diagnosticReport.error.imagingCodeMismatch");
		}
		if (report.getIssued() == null) {
			errors.rejectValue("issued", "diagnosticReport.error.imagingIssuedRequired");
		}
		if (report.getStatus() != FhirDiagnosticReport.DiagnosticReportStatus.PRELIMINARY
		        && report.getStatus() != FhirDiagnosticReport.DiagnosticReportStatus.FINAL) {
			errors.rejectValue("status", "diagnosticReport.error.imagingStatusInvalid");
		}
		if (report.getId() == null && report.getStatus() != FhirDiagnosticReport.DiagnosticReportStatus.PRELIMINARY) {
			errors.rejectValue("status", "diagnosticReport.error.imagingInitialStatusInvalid");
		}
		if (!hasOneActivePerformer(report.getPerformers())) {
			errors.rejectValue("performers", "diagnosticReport.error.imagingPerformerCardinality");
		}
		if (!hasExactImagingResults(report, order)) {
			errors.rejectValue("results", "diagnosticReport.error.imagingResultsInvalid");
		}
	}
	
	private boolean hasOneActivePerformer(Set<Provider> performers) {
		if (performers == null || performers.size() != 1) {
			return false;
		}
		Provider performer = performers.iterator().next();
		return performer != null && !performer.getRetired() && !isBlank(performer.getUuid());
	}
	
	private boolean hasExactImagingResults(FhirDiagnosticReport report, Order order) {
		Set<Obs> results = report.getResults();
		if (results == null || results.size() != 2) {
			return false;
		}
		int narratives = 0;
		int attachments = 0;
		for (Obs result : results) {
			if (result == null || result.getVoided() || !sameUuid(result.getPerson(), report.getSubject())
			        || !sameUuid(result.getEncounter(), order.getEncounter()) || !sameUuid(result.getOrder(), order)) {
				return false;
			}
			if (sameUuid(report.getUuid(), result)
			        && sameUuid(FhirConstants.RADIOLOGY_RESULTS_CONCEPT_UUID, result.getConcept())) {
				Obs.Status expectedStatus = report.getStatus() == FhirDiagnosticReport.DiagnosticReportStatus.FINAL
				        ? Obs.Status.FINAL
				        : Obs.Status.PRELIMINARY;
				if (result.getStatus() != expectedStatus
				        || (expectedStatus == Obs.Status.FINAL && isBlank(result.getValueText()))) {
					return false;
				}
				narratives++;
			} else if (sameUuid(FhirConstants.ATTACHMENT_CONCEPT_UUID, result.getConcept())
			        && hasStudyViewerReference(result.getComment())) {
				attachments++;
			} else {
				return false;
			}
		}
		return narratives == 1 && attachments == 1;
	}
	
	private boolean hasStudyViewerReference(String comment) {
		if (isBlank(comment)) {
			return false;
		}
		int marker = comment.indexOf(FhirConstants.ORTHANC_STUDY_VIEWER_PATH);
		return marker >= 0 && !isBlank(comment.substring(marker + FhirConstants.ORTHANC_STUDY_VIEWER_PATH.length()));
	}
	
	private boolean isImagingOrder(Order order) {
		return order != null && order.getOrderType() != null
		        && FhirConstants.IMAGING_ORDER_TYPE_UUID.equals(order.getOrderType().getUuid());
	}
	
	private boolean sameUuid(org.openmrs.OpenmrsObject left, org.openmrs.OpenmrsObject right) {
		return left != null && right != null && !isBlank(left.getUuid()) && left.getUuid().equals(right.getUuid());
	}
	
	private boolean sameUuid(String uuid, org.openmrs.OpenmrsObject object) {
		return !isBlank(uuid) && object != null && uuid.equals(object.getUuid());
	}
	
	private boolean isBlank(String value) {
		return value == null || value.trim().isEmpty();
	}
}
