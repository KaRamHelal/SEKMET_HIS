package org.openmrs.module.erp.api.impl.odoo;

import static java.util.Arrays.asList;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.openmrs.api.APIException;
import org.openmrs.module.erp.api.ErpCashierDeskService;
import org.springframework.beans.factory.annotation.Autowired;

/** Conveys each cashier-desk command to its native Odoo owner as the signed-in person (HIS-0020 D218). */
public class OdooCashierDeskServiceImpl implements ErpCashierDeskService {
	
	@Autowired
	private OdooClient odooClient;
	
	public OdooCashierDeskServiceImpl() {
	}
	
	OdooCashierDeskServiceImpl(OdooClient odooClient) {
		this.odooClient = odooClient;
	}
	
	@Override
	public Map<String, Object> sessionStatus() {
		Integer actorId = OdooActor.findActorId(odooClient, currentActorUid());
		if (actorId == null) {
			// Odoo creates the account at the person's first Odoo sign-in; the desk activates it.
			return Collections.<String, Object> singletonMap("erpAccount", "missing");
		}
		Map<String, Object> payload = new LinkedHashMap<>();
		payload.put("actor_user_id", actorId);
		return one("pos.session", "srx_cashier_session_status", payload);
	}
	
	@Override
	public Map<String, Object> openSession(int deskId, double openingCash, String note) {
		Map<String, Object> payload = payload();
		payload.put("desk_id", positive(deskId, "deskId"));
		payload.put("opening_cash", nonNegative(openingCash, "openingCash"));
		payload.put("note", note == null ? "" : note);
		return one("pos.session", "srx_cashier_session_open", payload);
	}
	
	@Override
	public Map<String, Object> closeSession(double countedCash, String note) {
		Map<String, Object> payload = payload();
		payload.put("counted_cash", nonNegative(countedCash, "countedCash"));
		payload.put("note", note == null ? "" : note);
		return one("pos.session", "srx_cashier_session_close", payload);
	}
	
	@Override
	public Map<String, Object> receipt(String serviceRequestUuid) {
		Map<String, Object> payload = payload();
		payload.put("resource_uuid", uuid(serviceRequestUuid, "serviceRequestUuid"));
		return one("srx.outpatient.payment.attempt", "srx_payment_receipt", payload);
	}
	
	@Override
	public Map<String, Object> requestDiscount(String serviceRequestUuid, double percent, String reason) {
		Map<String, Object> payload = payload();
		payload.put("resource_uuid", uuid(serviceRequestUuid, "serviceRequestUuid"));
		payload.put("requested_discount", nonNegative(percent, "percent"));
		payload.put("reason", text(reason, "reason"));
		return one("srx.discount.request", "srx_cashier_request_discount", payload);
	}
	
	@Override
	public List<Map<String, Object>> discountRequests(String patientUuid, String state) {
		return many("srx.discount.request", "srx_cashier_discount_requests", filters(patientUuid, state));
	}
	
	@Override
	public Map<String, Object> decideDiscount(int requestId, String decision) {
		return one("srx.discount.request", "srx_cashier_decide_discount", decision(requestId, decision));
	}
	
	@Override
	public Map<String, Object> requestRefund(int invoiceId, String reason) {
		Map<String, Object> payload = payload();
		payload.put("invoice_id", positive(invoiceId, "invoiceId"));
		payload.put("reason", text(reason, "reason"));
		return one("srx.refund.request", "srx_cashier_request_refund", payload);
	}
	
	@Override
	public List<Map<String, Object>> refundRequests(String patientUuid, String state) {
		return many("srx.refund.request", "srx_cashier_refund_requests", filters(patientUuid, state));
	}
	
	@Override
	public Map<String, Object> decideRefund(int requestId, String decision) {
		return one("srx.refund.request", "srx_cashier_decide_refund", decision(requestId, decision));
	}
	
	@Override
	public Map<String, Object> recordDeposit(String patientUuid, double amount, String visitUuid) {
		Map<String, Object> payload = payload();
		payload.put("patient_uuid", uuid(patientUuid, "patientUuid"));
		if (!(amount > 0)) {
			throw new APIException("amount must be positive");
		}
		payload.put("amount", amount);
		if (visitUuid != null && !visitUuid.isEmpty()) {
			payload.put("visit_uuid", uuid(visitUuid, "visitUuid"));
		}
		return one("srx.patient.deposit", "srx_cashier_record_deposit", payload);
	}
	
	@Override
	public List<Map<String, Object>> deposits(String patientUuid) {
		Map<String, Object> payload = payload();
		payload.put("patient_uuid", uuid(patientUuid, "patientUuid"));
		return many("srx.patient.deposit", "srx_cashier_deposits", payload);
	}
	
	protected String currentActorUid() {
		return OdooActor.currentActorUid();
	}
	
	private Map<String, Object> payload() {
		Map<String, Object> payload = new LinkedHashMap<>();
		payload.put("actor_user_id", OdooActor.resolveActorId(odooClient, currentActorUid()));
		return payload;
	}
	
	private Map<String, Object> filters(String patientUuid, String state) {
		Map<String, Object> payload = payload();
		if (patientUuid != null && !patientUuid.isEmpty()) {
			payload.put("patient_uuid", uuid(patientUuid, "patientUuid"));
		}
		if (state != null && !state.isEmpty()) {
			payload.put("state", state);
		}
		return payload;
	}
	
	private Map<String, Object> decision(int requestId, String decision) {
		if (!asList("approve", "reject", "cancel").contains(decision)) {
			throw new APIException("decision must be approve, reject or cancel");
		}
		Map<String, Object> payload = payload();
		payload.put("request_id", positive(requestId, "requestId"));
		payload.put("decision", decision);
		return payload;
	}
	
	@SuppressWarnings("unchecked")
	private Map<String, Object> one(String model, String method, Map<String, Object> payload) {
		Object raw = invoke(model, method, payload);
		if (!(raw instanceof Map)) {
			throw new APIException("Odoo returned an invalid cashier-desk response");
		}
		return new LinkedHashMap<>((Map<String, Object>) raw);
	}
	
	@SuppressWarnings("unchecked")
	private List<Map<String, Object>> many(String model, String method, Map<String, Object> payload) {
		Object raw = invoke(model, method, payload);
		List<Object> rows = raw instanceof Object[] ? asList((Object[]) raw) : raw instanceof List ? (List<Object>) raw : null;
		if (rows == null) {
			throw new APIException("Odoo returned an invalid cashier-desk response");
		}
		List<Map<String, Object>> result = new ArrayList<>();
		for (Object row : rows) {
			if (!(row instanceof Map)) {
				throw new APIException("Odoo returned an invalid cashier-desk response");
			}
			result.add(new LinkedHashMap<>((Map<String, Object>) row));
		}
		return result;
	}
	
	private Object invoke(String model, String method, Map<String, Object> payload) {
		try {
			return odooClient.executeModelMethod(model, method, payload);
		}
		catch (Exception exception) {
			// Odoo's own refusal (for example "already in use" or a forbidden approval) is the answer.
			throw new APIException(exception.getMessage(), exception);
		}
	}
	
	private static int positive(int value, String label) {
		if (value <= 0) {
			throw new APIException(label + " must be a record id");
		}
		return value;
	}
	
	private static double nonNegative(double value, String label) {
		if (!(value >= 0)) {
			throw new APIException(label + " must not be negative");
		}
		return value;
	}
	
	private static String text(String value, String label) {
		if (value == null || value.trim().isEmpty()) {
			throw new APIException(label + " is required");
		}
		return value.trim();
	}
	
	private static String uuid(String value, String label) {
		try {
			if (value != null && value.equals(UUID.fromString(value).toString())) {
				return value;
			}
		}
		catch (IllegalArgumentException ignored) {
			// fall through
		}
		throw new APIException(label + " must be a canonical UUID");
	}
}
