package org.openmrs.module.erp.web.controller;

import java.util.Collections;
import java.util.List;
import java.util.Map;

import org.openmrs.module.erp.ErpConstants;
import org.openmrs.module.erp.api.ErpCashierDeskService;
import org.openmrs.module.webservices.rest.web.RestConstants;
import org.openmrs.module.webservices.rest.web.v1_0.controller.BaseRestController;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseBody;

/** The O3 cashier desk over the Odoo finance owner (HIS-0020 D218). */
@Controller
@RequestMapping(value = "/rest/" + RestConstants.VERSION_1 + ErpConstants.ERP_URI + "/cashier")
public class ErpCashierDeskController extends BaseRestController {
	
	@Autowired
	@Qualifier(ErpConstants.COMPONENT_ODOO_CASHIER_DESK_SERVICE)
	private ErpCashierDeskService desk;
	
	@RequestMapping(value = "/session", method = RequestMethod.GET)
	@ResponseBody
	public Map<String, Object> session() {
		return desk.sessionStatus();
	}
	
	@RequestMapping(value = "/session/open", method = RequestMethod.POST)
	@ResponseBody
	public Map<String, Object> openSession(@RequestBody Map<String, Object> body) {
		return desk.openSession(integer(body, "deskId"), number(body, "openingCash", 0.0), string(body, "note"));
	}
	
	@RequestMapping(value = "/session/close", method = RequestMethod.POST)
	@ResponseBody
	public Map<String, Object> closeSession(@RequestBody Map<String, Object> body) {
		return desk.closeSession(number(body, "countedCash", null), string(body, "note"));
	}
	
	@RequestMapping(value = "/receipt", method = RequestMethod.GET)
	@ResponseBody
	public Map<String, Object> receipt(@RequestParam("serviceRequestUuid") String serviceRequestUuid) {
		return desk.receipt(serviceRequestUuid);
	}
	
	@RequestMapping(value = "/discount-requests", method = RequestMethod.POST)
	@ResponseBody
	public Map<String, Object> requestDiscount(@RequestBody Map<String, Object> body) {
		return desk.requestDiscount(string(body, "serviceRequestUuid"), number(body, "percent", null),
		    string(body, "reason"));
	}
	
	@RequestMapping(value = "/discount-requests", method = RequestMethod.GET)
	@ResponseBody
	public Map<String, Object> discountRequests(@RequestParam(value = "patientUuid", required = false) String patientUuid,
	                                            @RequestParam(value = "state", required = false) String state) {
		return results(desk.discountRequests(patientUuid, state));
	}
	
	@RequestMapping(value = "/discount-requests/{id}/decision", method = RequestMethod.POST)
	@ResponseBody
	public Map<String, Object> decideDiscount(@PathVariable("id") int id, @RequestBody Map<String, Object> body) {
		return desk.decideDiscount(id, string(body, "decision"));
	}
	
	@RequestMapping(value = "/refund-requests", method = RequestMethod.POST)
	@ResponseBody
	public Map<String, Object> requestRefund(@RequestBody Map<String, Object> body) {
		return desk.requestRefund(integer(body, "invoiceId"), string(body, "reason"));
	}
	
	@RequestMapping(value = "/refund-requests", method = RequestMethod.GET)
	@ResponseBody
	public Map<String, Object> refundRequests(@RequestParam(value = "patientUuid", required = false) String patientUuid,
	                                          @RequestParam(value = "state", required = false) String state) {
		return results(desk.refundRequests(patientUuid, state));
	}
	
	@RequestMapping(value = "/refund-requests/{id}/decision", method = RequestMethod.POST)
	@ResponseBody
	public Map<String, Object> decideRefund(@PathVariable("id") int id, @RequestBody Map<String, Object> body) {
		return desk.decideRefund(id, string(body, "decision"));
	}
	
	@RequestMapping(value = "/deposits", method = RequestMethod.POST)
	@ResponseBody
	public Map<String, Object> recordDeposit(@RequestBody Map<String, Object> body) {
		return desk.recordDeposit(string(body, "patientUuid"), number(body, "amount", null), string(body, "visitUuid"));
	}
	
	@RequestMapping(value = "/deposits", method = RequestMethod.GET)
	@ResponseBody
	public Map<String, Object> deposits(@RequestParam("patientUuid") String patientUuid) {
		return results(desk.deposits(patientUuid));
	}
	
	private static Map<String, Object> results(List<Map<String, Object>> rows) {
		return Collections.<String, Object> singletonMap("results", rows);
	}
	
	private static String string(Map<String, Object> body, String key) {
		Object value = body == null ? null : body.get(key);
		if (value != null && !(value instanceof String)) {
			throw new IllegalArgumentException(key + " must be a string");
		}
		return (String) value;
	}
	
	private static int integer(Map<String, Object> body, String key) {
		Object value = body == null ? null : body.get(key);
		if (!(value instanceof Integer)) {
			throw new IllegalArgumentException(key + " must be an integer");
		}
		return (Integer) value;
	}
	
	private static double number(Map<String, Object> body, String key, Double fallback) {
		Object value = body == null ? null : body.get(key);
		if (value == null && fallback != null) {
			return fallback;
		}
		if (!(value instanceof Number)) {
			throw new IllegalArgumentException(key + " must be a number");
		}
		return ((Number) value).doubleValue();
	}
}
