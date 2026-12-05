/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.fhir2.api.impl;

import ca.uhn.fhir.rest.api.server.IBundleProvider;
import ca.uhn.fhir.rest.server.exceptions.InvalidRequestException;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.Setter;
import org.hl7.fhir.r4.model.DiagnosticReport;
import org.openmrs.Order;
import org.openmrs.module.fhir2.FhirConstants;
import org.openmrs.module.fhir2.api.FhirDiagnosticReportService;
import org.openmrs.module.fhir2.api.dao.FhirDiagnosticReportDao;
import org.openmrs.module.fhir2.api.search.SearchQuery;
import org.openmrs.module.fhir2.api.search.SearchQueryInclude;
import org.openmrs.module.fhir2.api.search.param.DiagnosticReportSearchParams;
import org.openmrs.module.fhir2.api.translators.DiagnosticReportTranslator;
import org.openmrs.module.fhir2.model.FhirDiagnosticReport;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Component
public class FhirDiagnosticReportServiceImpl extends BaseFhirService<DiagnosticReport, FhirDiagnosticReport> implements FhirDiagnosticReportService {
	
	@Getter(value = AccessLevel.PROTECTED)
	@Setter(value = AccessLevel.PACKAGE, onMethod_ = @Autowired)
	private FhirDiagnosticReportDao dao;
	
	@Getter(value = AccessLevel.PROTECTED)
	@Setter(value = AccessLevel.PACKAGE, onMethod_ = @Autowired)
	private DiagnosticReportTranslator translator;
	
	@Getter(value = AccessLevel.PROTECTED)
	@Setter(value = AccessLevel.PACKAGE, onMethod_ = @Autowired)
	private SearchQueryInclude<DiagnosticReport> searchQueryInclude;
	
	@Getter(value = AccessLevel.PROTECTED)
	@Setter(value = AccessLevel.PACKAGE, onMethod_ = @Autowired)
	private SearchQuery<FhirDiagnosticReport, DiagnosticReport, FhirDiagnosticReportDao, DiagnosticReportTranslator, SearchQueryInclude<DiagnosticReport>> searchQuery;
	
	@Override
	public IBundleProvider searchForDiagnosticReports(DiagnosticReportSearchParams diagnosticReportSearchParams) {
		return searchQuery.getQueryResults(diagnosticReportSearchParams.toSearchParameterMap(), dao, translator,
		    searchQueryInclude);
	}
	
	@Override
	protected DiagnosticReport applyUpdate(FhirDiagnosticReport existingReport, DiagnosticReport updatedResource) {
		boolean existingImagingReport = isImagingReport(existingReport);
		FhirDiagnosticReport.DiagnosticReportStatus existingStatus = existingReport == null ? null
		        : existingReport.getStatus();
		if (existingImagingReport && existingStatus == FhirDiagnosticReport.DiagnosticReportStatus.FINAL) {
			throw new InvalidRequestException("A final imaging DiagnosticReport cannot be changed");
		}
		FhirDiagnosticReport updatedReport = getTranslator().toOpenmrsType(existingReport, updatedResource);
		if (existingImagingReport && !isImagingReport(updatedReport)) {
			throw new InvalidRequestException("An imaging DiagnosticReport cannot change its requested order");
		}
		validateObject(updatedReport);
		return getTranslator().toFhirResource(getDao().createOrUpdate(updatedReport));
	}
	
	@Override
	public void delete(String uuid) {
		FhirDiagnosticReport existingReport = uuid == null ? null : getDao().get(uuid);
		if (isImagingReport(existingReport)
		        && existingReport.getStatus() == FhirDiagnosticReport.DiagnosticReportStatus.FINAL) {
			throw new InvalidRequestException("A final imaging DiagnosticReport cannot be deleted");
		}
		super.delete(uuid);
	}
	
	private boolean isImagingReport(FhirDiagnosticReport report) {
		return report != null && report.getOrders() != null && report.getOrders().stream().anyMatch(this::isImagingOrder);
	}
	
	private boolean isImagingOrder(Order order) {
		return order != null && order.getOrderType() != null
		        && FhirConstants.IMAGING_ORDER_TYPE_UUID.equals(order.getOrderType().getUuid());
	}
}
