package org.openmrs.module.erp.api.impl.odoo;

import static java.util.Arrays.asList;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.openmrs.api.APIException;
import org.openmrs.module.erp.api.ErpOutpatientPaymentService;
import org.openmrs.module.orderexpansion.api.ConsultationOrderService;
import org.openmrs.module.orderexpansion.api.model.ConsultationOrderContext;
import org.springframework.beans.factory.annotation.Autowired;

public class OdooOutpatientPaymentServiceImpl implements ErpOutpatientPaymentService {
	
	private static final String PAYMENT_MODEL = "srx.outpatient.payment.attempt";
	
	@Autowired
	private OdooClient odooClient;
	
	@Autowired
	private ConsultationOrderService consultationOrderService;
	
	public OdooOutpatientPaymentServiceImpl() {
	}
	
	OdooOutpatientPaymentServiceImpl(OdooClient odooClient, ConsultationOrderService consultationOrderService) {
		this.odooClient = odooClient;
		this.consultationOrderService = consultationOrderService;
	}
	
	@Override
	public Map<String, Object> collectCash(String commandId, String serviceRequestUuid) {
		requireUuid(commandId, "commandId");
		requireUuid(serviceRequestUuid, "serviceRequestUuid");
		ConsultationOrderContext consultation = consultationOrderService.getByOrderUuid(serviceRequestUuid);
		int actorId = resolveActorId();
		int companyId = resolveMainCompanyId();
		
		Map<String, Object> prepare = new LinkedHashMap<>();
		prepare.put("command_id", commandId);
		prepare.put("resource_uuid", serviceRequestUuid);
		prepare.put("patient_uuid", consultation.getPatientUuid());
		prepare.put("visit_uuid", consultation.getVisitUuid());
		prepare.put("orderable_uuid", consultation.getOrderableUuid());
		prepare.put("display", consultation.getDisplay());
		prepare.put("quantity", 1.0d);
		prepare.put("company_id", companyId);
		prepare.put("actor_user_id", actorId);
		Map<String, Object> result = invoke("srx_prepare_charge", prepare, commandId, serviceRequestUuid, true);
		if (terminalOrBlocked(result)) {
			return result;
		}
		
		Map<String, Object> action = actionPayload(commandId, serviceRequestUuid, consultation, actorId);
		result = invoke("srx_begin_payment", action, commandId, serviceRequestUuid, false);
		if (!"initiated".equals(result.get("status"))) {
			return result;
		}
		action.put("external_reference", Boolean.FALSE);
		action.put("outcome", "confirm");
		return invoke("srx_finalize_payment", action, commandId, serviceRequestUuid, false);
	}
	
	@Override
	@SuppressWarnings("unchecked")
	public List<Map<String, Object>> paymentStatus(String patientUuid) {
		requireUuid(patientUuid, "patientUuid");
		List<ConsultationOrderContext> consultations = consultationOrderService.getActiveForPatient(patientUuid);
		if (consultations.isEmpty()) {
			return Collections.emptyList();
		}
		List<Map<String, Object>> items = new ArrayList<>();
		for (ConsultationOrderContext consultation : consultations) {
			Map<String, Object> item = new LinkedHashMap<>();
			item.put("resource_uuid", consultation.getServiceRequestUuid());
			item.put("patient_uuid", consultation.getPatientUuid());
			item.put("orderable_uuid", consultation.getOrderableUuid());
			items.add(item);
		}
		Map<String, Object> payload = new LinkedHashMap<>();
		payload.put("items", items);
		payload.put("company_id", resolveMainCompanyId());
		Object raw;
		try {
			raw = odooClient.executeModelMethod(PAYMENT_MODEL, "srx_payment_status", payload);
		}
		catch (Exception exception) {
			throw new APIException("Outpatient payment status is unavailable", exception);
		}
		List<Object> rows = raw instanceof Object[] ? asList((Object[]) raw)
		        : raw instanceof List ? (List<Object>) raw : null;
		if (rows == null || rows.size() != items.size()) {
			throw new APIException("Odoo returned an invalid outpatient payment status response");
		}
		List<Map<String, Object>> result = new ArrayList<>();
		for (int index = 0; index < rows.size(); index++) {
			Object row = rows.get(index);
			if (!(row instanceof Map)) {
				throw new APIException("Odoo returned an invalid outpatient payment status response");
			}
			Map<String, Object> status = new LinkedHashMap<>((Map<String, Object>) row);
			if (!items.get(index).get("resource_uuid").equals(status.get("resource_uuid"))
			        || !(status.get("status") instanceof String)) {
				throw new APIException("Odoo returned an inconsistent outpatient payment status response");
			}
			result.add(status);
		}
		return result;
	}

	private Map<String, Object> actionPayload(String commandId, String serviceRequestUuid,
	                                          ConsultationOrderContext consultation, int actorId) {
		Map<String, Object> payload = new LinkedHashMap<>();
		payload.put("command_id", commandId);
		payload.put("resource_uuid", serviceRequestUuid);
		payload.put("patient_uuid", consultation.getPatientUuid());
		payload.put("visit_uuid", consultation.getVisitUuid());
		payload.put("tender_type", "cash");
		payload.put("actor_user_id", actorId);
		return payload;
	}
	
	private boolean terminalOrBlocked(Map<String, Object> result) {
		String status = String.valueOf(result.get("status"));
		return "charge_not_ready".equals(status) || "succeeded".equals(status) || "reconciled_succeeded".equals(status)
		        || "outcome_unknown".equals(status) || "in_progress".equals(status);
	}
	
	@SuppressWarnings("unchecked")
	private Map<String, Object> invoke(String method, Map<String, Object> payload, String commandId,
	                                   String serviceRequestUuid, boolean allowCollectedReplay) {
		try {
			Object raw = odooClient.executeModelMethod(PAYMENT_MODEL, method, payload);
			if (!(raw instanceof Map)) {
				throw new APIException("Odoo returned an invalid outpatient payment response");
			}
			Map<String, Object> result = new LinkedHashMap<>((Map<String, Object>) raw);
			// A new command for an already-collected consultation is answered with the original
			// collecting attempt (and its command id). That is a safe "already paid" result.
			boolean alreadyCollected = allowCollectedReplay && ("succeeded".equals(result.get("status"))
			        || "reconciled_succeeded".equals(result.get("status")));
			if (!(alreadyCollected || commandId.equals(result.get("command_id")))
			        || !serviceRequestUuid.equals(result.get("resource_uuid")) || !(result.get("status") instanceof String)
			        || !(result.get("retry_forbidden") instanceof Boolean)) {
				throw new APIException("Odoo returned an inconsistent outpatient payment response");
			}
			return result;
		}
		catch (APIException exception) {
			throw exception;
		}
		catch (Exception exception) {
			throw new APIException("Outpatient cash collection is unavailable", exception);
		}
	}
	
	private int resolveActorId() {
		return OdooActor.resolveActorId(odooClient, currentActorUid());
	}
	
	protected String currentActorUid() {
		return OdooActor.currentActorUid();
	}
	
	private int resolveMainCompanyId() {
		List<Map<String, Object>> records = search("ir.model.data",
		    asList(asList("module", "=", "base"), asList("name", "=", "main_company"), asList("model", "=", "res.company")),
		    asList("res_id"));
		if (records.size() != 1) {
			throw new APIException("The canonical Odoo main company is ambiguous or absent");
		}
		return positiveId(records.get(0).get("res_id"), "Odoo main company");
	}
	
	private List<Map<String, Object>> search(String model, List<List<Object>> domain, List<String> fields) {
		return OdooActor.search(odooClient, model, domain, fields);
	}
	
	private int positiveId(Object value, String label) {
		return OdooActor.positiveId(value, label);
	}
	
	private void requireUuid(String value, String label) {
		try {
			if (value == null || !value.equals(UUID.fromString(value).toString())) {
				throw new APIException(label + " must be a canonical UUID");
			}
		}
		catch (IllegalArgumentException exception) {
			throw new APIException(label + " must be a canonical UUID");
		}
	}
}
