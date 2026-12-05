package org.openmrs.module.erp.api;

import java.util.List;
import java.util.Map;

import org.openmrs.annotation.Authorized;
import org.openmrs.module.erp.ErpConstants;

public interface ErpOutpatientPaymentService {
	
	@Authorized(ErpConstants.COLLECT_OUTPATIENT_CASH_PRIVILEGE)
	Map<String, Object> collectCash(String commandId, String serviceRequestUuid);

	/**
	 * Read-only payment status and price of every open Consultation ServiceRequest of the patient, as
	 * answered by Odoo. It never creates or changes a charge.
	 */
	@Authorized(ErpConstants.FINANCIAL_STATUS_PRIVILEGE)
	List<Map<String, Object>> paymentStatus(String patientUuid);
}
