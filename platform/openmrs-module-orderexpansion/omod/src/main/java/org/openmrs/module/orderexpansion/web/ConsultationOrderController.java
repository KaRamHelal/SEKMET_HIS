package org.openmrs.module.orderexpansion.web;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

import org.openmrs.module.orderexpansion.api.ConsultationOrderService;
import org.openmrs.module.orderexpansion.api.model.ConsultationOrderContext;
import org.openmrs.module.webservices.rest.web.RestConstants;
import org.openmrs.module.webservices.rest.web.v1_0.controller.BaseRestController;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
import org.springframework.web.bind.annotation.ResponseBody;
import org.springframework.web.bind.annotation.ResponseStatus;

@Controller
@RequestMapping(value = "/rest/" + RestConstants.VERSION_1 + "/orderexpansion/consultations")
public class ConsultationOrderController extends BaseRestController {

	@Autowired
	private ConsultationOrderService consultationOrderService;

	@RequestMapping(value = "/ensure", method = RequestMethod.POST)
	@ResponseStatus(HttpStatus.OK)
	@ResponseBody
	public Map<String, Object> ensure(@RequestBody Map<String, Object> payload) {
		if (payload == null || !payload.keySet().equals(Collections.singleton("queueEntryUuid"))
		        || !(payload.get("queueEntryUuid") instanceof String)) {
			throw new IllegalArgumentException("Consultation ensure requires exactly queueEntryUuid");
		}
		// A queue whose service is not a billable consultation service creates nothing: empty body.
		return consultationOrderService.ensureIfBillable((String) payload.get("queueEntryUuid"))
		        .map(this::representation).orElseGet(LinkedHashMap::new);
	}

	@RequestMapping(value = "/active", method = RequestMethod.GET)
	@ResponseBody
	public Map<String, Object> active(@RequestParam("patientUuid") String patientUuid) {
		List<Map<String, Object>> consultations = consultationOrderService.getActiveForPatient(patientUuid).stream()
		        .map(this::representation).collect(Collectors.toList());
		Map<String, Object> result = new LinkedHashMap<>();
		result.put("consultations", consultations);
		// Backward-compatible singular field: the sole consultation, or null when there is none or several.
		result.put("consultation", consultations.size() == 1 ? consultations.get(0) : null);
		return result;
	}

	private Map<String, Object> representation(ConsultationOrderContext context) {
		Map<String, Object> result = new LinkedHashMap<>();
		result.put("serviceRequestUuid", context.getServiceRequestUuid());
		result.put("queueEntryUuid", context.getQueueEntryUuid());
		result.put("patientUuid", context.getPatientUuid());
		result.put("visitUuid", context.getVisitUuid());
		result.put("orderableUuid", context.getOrderableUuid());
		result.put("display", context.getDisplay());
		return result;
	}
}
