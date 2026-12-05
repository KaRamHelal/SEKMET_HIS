package org.openmrs.module.erp.api.impl.odoo;

import static java.util.Arrays.asList;

import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.openmrs.api.APIException;
import org.openmrs.module.erp.ErpConstants;
import org.openmrs.module.erp.api.ErpFinancialStatusService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Component(ErpConstants.COMPONENT_ODOO_FINANCIAL_STATUS_SERVICE)
public class OdooFinancialStatusServiceImpl implements ErpFinancialStatusService {
	
	private static final List<String> ORDER_FIELDS = asList("id", "name", "date_order", "state", "invoice_status",
	    "amount_total", "currency_id", "srx_openmrs_visit_uuid", "srx_charge_state");
	
	private static final List<String> ORDER_LINE_FIELDS = asList("id", "order_id", "name", "product_id", "product_uom_qty",
	    "qty_invoiced", "qty_to_invoice", "invoice_lines", "srx_source_resource_type", "srx_source_resource_uuid",
	    "srx_charge_state");
	
	private static final List<String> INVOICE_FIELDS = asList("id", "name", "date", "invoice_date_due", "state",
	    "payment_state", "amount_total", "amount_residual", "currency_id", "srx_openmrs_visit_uuid");
	
	private static final List<String> INVOICE_LINE_FIELDS = asList("id", "move_id", "name", "product_id", "quantity",
	    "price_unit", "price_subtotal", "price_total", "display_type");
	
	private static final List<String> CLAIM_FIELDS = asList("id", "claim_identifier", "openmrs_visit_uuid", "state",
	    "claimed_amount", "approved_amount", "paid_amount", "patient_responsibility", "currency_id");
	
	@Autowired
	private OdooClient odooClient;
	
	public OdooFinancialStatusServiceImpl() {
	}
	
	public OdooFinancialStatusServiceImpl(OdooClient odooClient) {
		this.odooClient = odooClient;
	}
	
	@Override
	public Map<String, Object> getPatientFinancialSummary(String patientUuid) {
		if (patientUuid == null || patientUuid.trim().isEmpty()) {
			throw new APIException("Patient UUID is required");
		}
		Map<String, Object> result = baseResponse("patientUuid", patientUuid);
		result.put("orders", enrichOrders(
		    searchRead("sale.order", asList(asList("srx_openmrs_patient_uuid", "=", patientUuid)), ORDER_FIELDS)));
		result.put("invoices",
		    enrichInvoices(searchRead("account.move",
		        asList(asList("srx_openmrs_patient_uuid", "=", patientUuid), asList("move_type", "=", "out_invoice")),
		        INVOICE_FIELDS)));
		result.put("claims",
		    searchRead("srx.hospital.claim", asList(asList("openmrs_patient_uuid", "=", patientUuid)), CLAIM_FIELDS));
		return result;
	}
	
	@Override
	public Map<String, Object> getVisitFinancialDetails(String visitUuid) {
		if (visitUuid == null || visitUuid.trim().isEmpty()) {
			throw new APIException("Visit UUID is required");
		}
		Map<String, Object> result = baseResponse("visitUuid", visitUuid);
		result.put("orders",
		    enrichOrders(searchRead("sale.order", asList(asList("srx_openmrs_visit_uuid", "=", visitUuid)), ORDER_FIELDS)));
		result.put("invoices",
		    enrichInvoices(searchRead("account.move",
		        asList(asList("srx_openmrs_visit_uuid", "=", visitUuid), asList("move_type", "=", "out_invoice")),
		        INVOICE_FIELDS)));
		result.put("claims",
		    searchRead("srx.hospital.claim", asList(asList("openmrs_visit_uuid", "=", visitUuid)), CLAIM_FIELDS));
		return result;
	}
	
	private Map<String, Object> baseResponse(String key, String value) {
		Map<String, Object> response = new LinkedHashMap<>();
		response.put(key, value);
		response.put("readOnly", true);
		return response;
	}
	
	private List<Map<String, Object>> enrichOrders(List<Map<String, Object>> orders) {
		for (Map<String, Object> order : orders) {
			order.put("order_lines",
			    searchRead("sale.order.line", asList(asList("order_id", "=", order.get("id"))), ORDER_LINE_FIELDS));
		}
		return orders;
	}
	
	private List<Map<String, Object>> enrichInvoices(List<Map<String, Object>> invoices) {
		for (Map<String, Object> invoice : invoices) {
			invoice.put("invoice_lines", searchRead("account.move.line",
			    asList(asList("move_id", "=", invoice.get("id")), asList("display_type", "in", asList(false, "product"))),
			    INVOICE_LINE_FIELDS));
		}
		return invoices;
	}
	
	@SuppressWarnings("unchecked")
	private List<Map<String, Object>> searchRead(String model, List<Object> domain, List<String> fields) {
		ensureAuthenticated();
		try {
			HashMap<String, Object> options = new HashMap<>();
			options.put("fields", fields);
			options.put("limit", 500);
			Object[] records = (Object[]) odooClient.execute("search_read", model, domain, options);
			List<Map<String, Object>> result = new ArrayList<>();
			if (records != null) {
				for (Object record : records) {
					result.add(new LinkedHashMap<>((Map<String, Object>) record));
				}
			}
			return result;
		}
		catch (Exception e) {
			throw new APIException("Unable to read the patient financial projection from Odoo", e);
		}
	}
	
	private void ensureAuthenticated() {
		if (odooClient.getUid().isEmpty()) {
			try {
				odooClient.authenticate();
			}
			catch (IOException e) {
				throw new APIException("Cannot authenticate to Odoo server", e);
			}
		}
	}
}
