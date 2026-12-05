package org.openmrs.module.erp.api.impl.odoo;

import org.openmrs.api.APIException;
import org.openmrs.api.impl.BaseOpenmrsService;
import org.openmrs.module.erp.Filter;
import org.openmrs.module.erp.api.ErpPartnerService;
import org.springframework.beans.factory.annotation.Autowired;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import static java.util.Arrays.asList;

public class OdooPartnerServiceImpl extends BaseOpenmrsService implements ErpPartnerService {
	
	private static final String PARTNER_MODEL = "res.partner";
	
	private static final int MAX_SUPPLIER_RESULTS = 50;
	
	private static final List<String> SUPPLIER_ATTRIBUTES = Arrays.asList("id", "name", "ref");
	
	private List<String> partnerDefaultAttributes = Arrays.asList("id", "name", "ref", "create_date");
	
	@Autowired
	private OdooClient odooClient;
	
	public OdooPartnerServiceImpl() {
	}
	
	public OdooPartnerServiceImpl(OdooClient odooSession) {
		this.odooClient = odooSession;
	}
	
	@Override
	public List<String> defaultModelAttributes() {
		return partnerDefaultAttributes;
	}
	
	@Override
	public Map<String, Object> getErpPartnerById(String erpPartnerId) {
		
		Map<String, Object> response = new HashMap<String, Object>();
		
		if (odooClient.getUid().isEmpty()) {
			try {
				odooClient.authenticate();
			}
			catch (IOException e) {
				throw new APIException("Cannot authenticate to Odoo server", e);
			}
		}
		
		try {
			
			Object[] records = (Object[]) odooClient.execute("read", PARTNER_MODEL,
			    Collections.singletonList(Integer.parseInt(erpPartnerId)), null);
			
			if ((records != null) && (records.length > 0)) {
				Map record = (Map) records[0];
				for (String field : partnerDefaultAttributes) {
					Object value = record.get(field);
					response.put(field, value);
				}
			}
		}
		catch (Exception e) {
			throw new APIException("Error while reading data from ERP server", e);
		}
		return response;
	}
	
	@Override
	public List<Map<String, Object>> getErpPartnersByFilters(List<Filter> filters) {
		ArrayList<Map<String, Object>> response = new ArrayList<Map<String, Object>>();
		
		if (odooClient.getUid().isEmpty()) {
			try {
				odooClient.authenticate();
			}
			catch (IOException e) {
				throw new APIException("Cannot authenticate to Odoo server", e);
			}
		}
		
		try {
			List<List<Object>> filterCollection = new ArrayList<List<Object>>();
			
			for (Filter filter : filters) {
				
				filterCollection.add(asList(filter.getFieldName(), filter.getComparison(), filter.getValue()));
			}
			ArrayList<String> fields = odooClient.getDomainFields(PARTNER_MODEL);
			Object[] records = (Object[]) odooClient.execute("search_read", PARTNER_MODEL, filterCollection, new HashMap() {
				
				{
					put("fields", fields);
				}
			});
			
			if ((records != null) && (records.length > 0)) {
				
				asList(records).forEach(record -> {
					Map<String, Object> rec = (Map<String, Object>) record;
					Map<String, Object> result = new HashMap<String, Object>();
					for (String field : fields) {
						Object value = rec.get(field);
						result.put(field, value);
					}
					response.add(result);
				});
				
			}
		}
		catch (Exception e) {
			throw new APIException("Error while reading data from ERP server", e);
		}
		return response;
	}
	
	@Override
	public List<Map<String, Object>> getSuppliers(String query, int limit) {
		if (limit < 1 || limit > MAX_SUPPLIER_RESULTS) {
			throw new IllegalArgumentException("Supplier result limit must be between 1 and " + MAX_SUPPLIER_RESULTS);
		}
		
		if (odooClient.getUid().isEmpty()) {
			try {
				odooClient.authenticate();
			}
			catch (IOException e) {
				throw new APIException("Cannot authenticate to Odoo server", e);
			}
		}
		
		try {
			List<List<Object>> domain = new ArrayList<>();
			domain.add(asList("supplier_rank", ">", 0));
			domain.add(asList("active", "=", true));
			domain.add(asList("is_company", "=", true));
			if (query != null && !query.trim().isEmpty()) {
				domain.add(asList("name", "ilike", query.trim()));
			}
			
			HashMap<String, Object> options = new HashMap<>();
			options.put("fields", SUPPLIER_ATTRIBUTES);
			options.put("limit", limit);
			options.put("order", "name,id");
			Object[] records = (Object[]) odooClient.execute("search_read", PARTNER_MODEL, domain, options);
			List<Map<String, Object>> response = new ArrayList<>();
			if (records != null) {
				for (Object record : records) {
					Map<String, Object> source = (Map<String, Object>) record;
					Map<String, Object> supplier = new HashMap<>();
					for (String field : SUPPLIER_ATTRIBUTES) {
						supplier.put(field, source.get(field));
					}
					response.add(supplier);
				}
			}
			return response;
		}
		catch (Exception e) {
			throw new APIException("Error while reading suppliers from ERP server", e);
		}
	}
}
