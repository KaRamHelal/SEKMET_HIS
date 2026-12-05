package org.openmrs.module.erp.web.controller;

import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.Map;

import org.openmrs.module.erp.ErpConstants;
import org.openmrs.module.erp.api.ErpOutpatientPaymentService;
import org.openmrs.module.webservices.rest.web.RestConstants;
import org.openmrs.module.webservices.rest.web.v1_0.controller.BaseRestController;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseBody;

@Controller
@RequestMapping(value = "/rest/" + RestConstants.VERSION_1 + ErpConstants.ERP_URI + "/outpatient-payments")
public class ErpOutpatientPaymentController extends BaseRestController {
	
	@Autowired
	@Qualifier(ErpConstants.COMPONENT_ODOO_OUTPATIENT_PAYMENT_SERVICE)
	private ErpOutpatientPaymentService paymentService;
	
	@RequestMapping(value = "/collect-cash", method = RequestMethod.POST)
	@ResponseBody
	public Map<String, Object> collectCash(@RequestBody Map<String, Object> payload) {
		if (payload == null || !payload.keySet().equals(new HashSet<>(Arrays.asList("commandId", "serviceRequestUuid")))
		        || !(payload.get("commandId") instanceof String)
		        || !(payload.get("serviceRequestUuid") instanceof String)) {
			throw new IllegalArgumentException("Cash collection requires exactly commandId and serviceRequestUuid");
		}
		return paymentService.collectCash((String) payload.get("commandId"),
		    (String) payload.get("serviceRequestUuid"));
	}

	@RequestMapping(value = "/status", method = RequestMethod.GET)
	@ResponseBody
	public Map<String, Object> status(@RequestParam("patientUuid") String patientUuid) {
		return Collections.<String, Object> singletonMap("statuses", paymentService.paymentStatus(patientUuid));
	}
}
