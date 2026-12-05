package org.openmrs.module.erp.api;

import java.util.List;
import java.util.Map;

import org.openmrs.annotation.Authorized;
import org.openmrs.module.erp.ErpConstants;

/**
 * The O3 cashier desk (HIS-0020 D218). Every call runs the corresponding native Odoo action as the
 * signed-in person's Odoo user, so Odoo's own groups and workflow rules decide; OpenMRS only gates
 * which people may reach the desk at all. Odoo remains the only financial writer.
 */
public interface ErpCashierDeskService {
	
	/** The caller's own cash session and every cash desk it could open. */
	@Authorized(ErpConstants.COLLECT_OUTPATIENT_CASH_PRIVILEGE)
	Map<String, Object> sessionStatus();
	
	@Authorized(ErpConstants.COLLECT_OUTPATIENT_CASH_PRIVILEGE)
	Map<String, Object> openSession(int deskId, double openingCash, String note);
	
	@Authorized(ErpConstants.COLLECT_OUTPATIENT_CASH_PRIVILEGE)
	Map<String, Object> closeSession(double countedCash, String note);
	
	/** The printable receipt of a collected consultation, read from its Odoo POS order. */
	@Authorized(ErpConstants.COLLECT_OUTPATIENT_CASH_PRIVILEGE)
	Map<String, Object> receipt(String serviceRequestUuid);
	
	@Authorized(ErpConstants.COLLECT_OUTPATIENT_CASH_PRIVILEGE)
	Map<String, Object> requestDiscount(String serviceRequestUuid, double percent, String reason);
	
	@Authorized(ErpConstants.FINANCIAL_STATUS_PRIVILEGE)
	List<Map<String, Object>> discountRequests(String patientUuid, String state);
	
	@Authorized(ErpConstants.FINANCIAL_STATUS_PRIVILEGE)
	Map<String, Object> decideDiscount(int requestId, String decision);
	
	@Authorized(ErpConstants.COLLECT_OUTPATIENT_CASH_PRIVILEGE)
	Map<String, Object> requestRefund(int invoiceId, String reason);
	
	@Authorized(ErpConstants.FINANCIAL_STATUS_PRIVILEGE)
	List<Map<String, Object>> refundRequests(String patientUuid, String state);
	
	@Authorized(ErpConstants.FINANCIAL_STATUS_PRIVILEGE)
	Map<String, Object> decideRefund(int requestId, String decision);
	
	@Authorized(ErpConstants.COLLECT_OUTPATIENT_CASH_PRIVILEGE)
	Map<String, Object> recordDeposit(String patientUuid, double amount, String visitUuid);
	
	@Authorized(ErpConstants.FINANCIAL_STATUS_PRIVILEGE)
	List<Map<String, Object>> deposits(String patientUuid);
}
