package org.openmrs.module.erp.api;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;
import static org.mockito.Matchers.any;
import static org.mockito.Matchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

import org.apache.xmlrpc.XmlRpcException;
import org.junit.Before;
import org.junit.Test;
import org.openmrs.api.APIException;
import org.openmrs.module.erp.api.impl.odoo.OdooClient;
import org.openmrs.module.erp.api.impl.odoo.OdooFinancialStatusServiceImpl;

public class OdooFinancialStatusServiceImplTest {
	
	private OdooClient odooClient;
	
	private ErpFinancialStatusService service;
	
	@Before
	public void setup() {
		odooClient = mock(OdooClient.class);
		when(odooClient.getUid()).thenReturn("1");
		service = new OdooFinancialStatusServiceImpl(odooClient);
	}
	
	@Test
	public void shouldReturnAReadOnlyPatientProjection() throws XmlRpcException {
		when(odooClient.execute(eq("search_read"), any(String.class), any(List.class), any(HashMap.class)))
		        .thenReturn(records("id", 10), records("id", 11), records("id", 20), records("id", 21), records("id", 30));
		
		Map<String, Object> result = service.getPatientFinancialSummary("patient-uuid");
		
		assertEquals("patient-uuid", result.get("patientUuid"));
		assertEquals(Boolean.TRUE, result.get("readOnly"));
		assertEquals(1, ((List<?>) result.get("orders")).size());
		assertEquals(1, ((List<?>) result.get("invoices")).size());
		assertEquals(1, ((List<?>) result.get("claims")).size());
		verify(odooClient).execute(eq("search_read"), eq("srx.hospital.claim"), any(List.class), any(HashMap.class));
	}
	
	@Test(expected = APIException.class)
	public void shouldRejectBlankPatientIdentity() {
		service.getPatientFinancialSummary(" ");
	}
	
	@Test
	public void shouldUseTheFixedVisitProjection() throws XmlRpcException {
		when(odooClient.execute(eq("search_read"), any(String.class), any(List.class), any(HashMap.class)))
		        .thenReturn(new Object[0], new Object[0], new Object[0]);
		
		Map<String, Object> result = service.getVisitFinancialDetails("visit-uuid");
		
		assertEquals("visit-uuid", result.get("visitUuid"));
		assertTrue(((List<?>) result.get("orders")).isEmpty());
		assertTrue(((List<?>) result.get("invoices")).isEmpty());
		assertTrue(((List<?>) result.get("claims")).isEmpty());
	}
	
	private Object[] records(String key, Object value) {
		Map<String, Object> record = new HashMap<>();
		record.put(key, value);
		return new Object[] { record };
	}
}
