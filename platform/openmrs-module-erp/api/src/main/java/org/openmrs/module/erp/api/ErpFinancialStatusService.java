package org.openmrs.module.erp.api;

import java.util.Map;

import org.openmrs.annotation.Authorized;
import org.openmrs.module.erp.ErpConstants;

/** A fixed, read-only patient finance projection for clinical UI consumers. */
public interface ErpFinancialStatusService {
	
	@Authorized(ErpConstants.FINANCIAL_STATUS_PRIVILEGE)
	Map<String, Object> getPatientFinancialSummary(String patientUuid);
	
	@Authorized(ErpConstants.FINANCIAL_STATUS_PRIVILEGE)
	Map<String, Object> getVisitFinancialDetails(String visitUuid);
}
