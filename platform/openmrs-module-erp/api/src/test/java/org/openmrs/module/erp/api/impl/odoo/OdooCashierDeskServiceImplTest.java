package org.openmrs.module.erp.api.impl.odoo;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.mockito.Matchers.any;
import static org.mockito.Matchers.anyList;
import static org.mockito.Matchers.anyString;
import static org.mockito.Matchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.junit.Before;
import org.junit.Test;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.MockitoAnnotations;
import org.openmrs.api.APIException;

public class OdooCashierDeskServiceImplTest {
	
	private static final String PATIENT = "22222222-2222-4222-8222-222222222222";
	
	private static final String SERVICE_REQUEST = "11111111-1111-4111-8111-111111111111";
	
	@Mock
	private OdooClient odooClient;
	
	private OdooCashierDeskServiceImpl service;
	
	@Before
	public void setup() throws Exception {
		MockitoAnnotations.initMocks(this);
		service = new OdooCashierDeskServiceImpl(odooClient) {
			
			@Override
			protected String currentActorUid() {
				return "sekmet-50@example.org";
			}
		};
		when(odooClient.searchAndReadDomain(eq("auth.oauth.provider"), anyList(), anyList()))
		        .thenReturn(new Object[] { record("id", 7) });
		when(odooClient.searchAndReadDomain(eq("res.users"), anyList(), anyList()))
		        .thenReturn(new Object[] { record("id", 9) });
		when(odooClient.executeModelMethod(anyString(), anyString(), any(Map.class))).thenReturn(record("state", "ok"));
	}
	
	@Test
	public void everyCommand_shouldConveyTheSignedInPersonsOdooUser() throws Exception {
		service.openSession(3, 100.0, null);
		ArgumentCaptor<Map> payload = ArgumentCaptor.forClass(Map.class);
		verify(odooClient).executeModelMethod(eq("pos.session"), eq("srx_cashier_session_open"), payload.capture());
		assertEquals(9, payload.getValue().get("actor_user_id"));
		assertEquals(3, payload.getValue().get("desk_id"));
		assertEquals(100.0, payload.getValue().get("opening_cash"));
	}
	
	@Test
	public void sessionStatus_shouldReportAMissingErpAccountWithoutCallingOdoo() throws Exception {
		// HIS-0020 D222: Odoo creates the account at the person's first Odoo sign-in.
		when(odooClient.searchAndReadDomain(eq("res.users"), anyList(), anyList())).thenReturn(new Object[0]);
		Map<String, Object> status = service.sessionStatus();
		assertEquals("missing", status.get("erpAccount"));
		verify(odooClient, never()).executeModelMethod(eq("pos.session"), anyString(), any(Map.class));
	}
	
	@Test(expected = APIException.class)
	public void commands_shouldStillRequireTheErpAccount() throws Exception {
		when(odooClient.searchAndReadDomain(eq("res.users"), anyList(), anyList())).thenReturn(new Object[0]);
		service.openSession(3, 0.0, null);
	}
	
	@Test
	public void requestDiscount_shouldCarryOnlyTheConsultationPercentAndReason() throws Exception {
		service.requestDiscount(SERVICE_REQUEST, 10.0, " Hardship ");
		ArgumentCaptor<Map> payload = ArgumentCaptor.forClass(Map.class);
		verify(odooClient).executeModelMethod(eq("srx.discount.request"), eq("srx_cashier_request_discount"),
		    payload.capture());
		assertEquals(SERVICE_REQUEST, payload.getValue().get("resource_uuid"));
		assertEquals(10.0, payload.getValue().get("requested_discount"));
		assertEquals("Hardship", payload.getValue().get("reason"));
		assertFalse(payload.getValue().containsKey("line_id"));
	}
	
	@Test
	public void lists_shouldReturnOdooRows() throws Exception {
		when(odooClient.executeModelMethod(eq("srx.patient.deposit"), eq("srx_cashier_deposits"), any(Map.class)))
		        .thenReturn(new Object[] { record("id", 5) });
		List<Map<String, Object>> rows = service.deposits(PATIENT);
		assertEquals(1, rows.size());
		assertEquals(5, rows.get(0).get("id"));
	}
	
	@Test(expected = APIException.class)
	public void decisions_shouldRejectAnUnknownDecisionBeforeCallingOdoo() throws Exception {
		try {
			service.decideRefund(4, "complete");
		}
		finally {
			verify(odooClient, never()).executeModelMethod(eq("srx.refund.request"), anyString(), any(Map.class));
		}
	}
	
	@Test(expected = APIException.class)
	public void deposits_shouldRequireAPositiveAmount() {
		service.recordDeposit(PATIENT, 0.0, null);
	}
	
	private static Map<String, Object> record(String key, Object value) {
		Map<String, Object> record = new LinkedHashMap<>();
		record.put(key, value);
		return record;
	}
}
