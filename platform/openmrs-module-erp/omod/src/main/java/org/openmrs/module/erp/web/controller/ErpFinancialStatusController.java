package org.openmrs.module.erp.web.controller;

import java.util.Map;

import org.openmrs.module.erp.ErpConstants;
import org.openmrs.module.erp.api.ErpFinancialStatusService;
import org.openmrs.module.webservices.rest.web.RestConstants;
import org.openmrs.module.webservices.rest.web.v1_0.controller.BaseRestController;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
import org.springframework.web.bind.annotation.ResponseBody;

@Controller
@RequestMapping(value = "/rest/" + RestConstants.VERSION_1 + ErpConstants.ERP_URI)
public class ErpFinancialStatusController extends BaseRestController {
	
	@Autowired
	@Qualifier(ErpConstants.COMPONENT_ODOO_FINANCIAL_STATUS_SERVICE)
	private ErpFinancialStatusService financialStatusService;
	
	@RequestMapping(value = "/patients/{patientUuid}/financial-summary", method = RequestMethod.GET)
	@ResponseBody
	public Map<String, Object> getPatientFinancialSummary(@PathVariable("patientUuid") String patientUuid) {
		return financialStatusService.getPatientFinancialSummary(patientUuid);
	}
	
	@RequestMapping(value = "/visits/{visitUuid}/financial-details", method = RequestMethod.GET)
	@ResponseBody
	public Map<String, Object> getVisitFinancialDetails(@PathVariable("visitUuid") String visitUuid) {
		return financialStatusService.getVisitFinancialDetails(visitUuid);
	}
}
