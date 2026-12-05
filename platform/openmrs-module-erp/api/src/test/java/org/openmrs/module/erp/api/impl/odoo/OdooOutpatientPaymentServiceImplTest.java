package org.openmrs.module.erp.api.impl.odoo;

import static java.util.Arrays.asList;
import static java.util.Collections.singletonList;
import static org.junit.Assert.assertEquals;
import static org.mockito.Matchers.any;
import static org.mockito.Matchers.anyList;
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
import org.openmrs.module.orderexpansion.api.ConsultationOrderService;
import org.openmrs.module.orderexpansion.api.model.ConsultationOrderContext;

public class OdooOutpatientPaymentServiceImplTest {
	
	@Mock
	private OdooClient odooClient;
	
	@Mock
	private ConsultationOrderService consultationOrderService;
	
	private OdooOutpatientPaymentServiceImpl service;
	
	@Before
	public void setup() throws Exception {
		MockitoAnnotations.initMocks(this);
		service = new OdooOutpatientPaymentServiceImpl(odooClient, consultationOrderService) {
			
			@Override
			protected String currentActorUid() {
				return "sekmet-50@example.org";
			}
		};
		when(consultationOrderService.getByOrderUuid("11111111-1111-4111-8111-111111111111")).thenReturn(
		    new ConsultationOrderContext("11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222",
		            "33333333-3333-4333-8333-333333333333", "44444444-4444-4444-8444-444444444444",
		            "e96e2ce6-e326-46f2-8015-17572689c401", "Outpatient Consultation"));
		when(odooClient.searchAndReadDomain(eq("auth.oauth.provider"), anyList(), anyList()))
		        .thenReturn(new Object[] { record("id", 7) });
		when(odooClient.searchAndReadDomain(eq("res.users"), anyList(), anyList()))
		        .thenReturn(new Object[] { record("id", 9) });
		when(odooClient.searchAndReadDomain(eq("ir.model.data"), anyList(), anyList()))
		        .thenReturn(new Object[] { record("res_id", 1) });
		when(odooClient.executeModelMethod(any(String.class), eq("srx_prepare_charge"), any(Map.class)))
		        .thenReturn(result("prepared"));
		when(odooClient.executeModelMethod(any(String.class), eq("srx_begin_payment"), any(Map.class)))
		        .thenReturn(result("initiated"));
		when(odooClient.executeModelMethod(any(String.class), eq("srx_finalize_payment"), any(Map.class)))
		        .thenReturn(result("succeeded"));
	}
	
	@Test
	public void collectCash_shouldDeriveAuthoritativeFactsAndInvokeTheThreeD172Commands() throws Exception {
		Map<String, Object> result = service.collectCash("55555555-5555-4555-8555-555555555555",
		    "11111111-1111-4111-8111-111111111111");
		
		assertEquals("succeeded", result.get("status"));
		ArgumentCaptor<Map> payload = ArgumentCaptor.forClass(Map.class);
		verify(odooClient).executeModelMethod(eq("srx.outpatient.payment.attempt"), eq("srx_prepare_charge"),
		    payload.capture());
		assertEquals(9, payload.getValue().get("actor_user_id"));
		assertEquals(1, payload.getValue().get("company_id"));
		assertEquals(1.0d, payload.getValue().get("quantity"));
		assertEquals("e96e2ce6-e326-46f2-8015-17572689c401", payload.getValue().get("orderable_uuid"));
		verify(odooClient).searchAndReadDomain(eq("auth.oauth.provider"),
		    eq(asList(asList("client_id", "=", "sekmet-erp"), asList("enabled", "=", true))), eq(singletonList("id")));
		verify(odooClient)
		        .searchAndReadDomain(
		            eq("res.users"), eq(asList(asList("oauth_provider_id", "=", 7),
		                asList("oauth_uid", "=", "sekmet-50@example.org"), asList("active", "=", true))),
		            eq(singletonList("id")));
	}
	
	@Test
	public void collectCash_shouldReportAlreadyPaidWhenANewCommandHitsACollectedConsultation() throws Exception {
		Map<String, Object> original = result("succeeded");
		original.put("command_id", "66666666-6666-4666-8666-666666666666");
		when(odooClient.executeModelMethod(any(String.class), eq("srx_prepare_charge"), any(Map.class)))
		        .thenReturn(original);
		
		Map<String, Object> result = service.collectCash("55555555-5555-4555-8555-555555555555",
		    "11111111-1111-4111-8111-111111111111");
		
		assertEquals("succeeded", result.get("status"));
		verify(odooClient, never()).executeModelMethod(any(String.class), eq("srx_begin_payment"), any(Map.class));
	}
	
	@Test(expected = APIException.class)
	public void collectCash_shouldStillRejectAMismatchedCommandThatIsNotACollectedReplay() throws Exception {
		Map<String, Object> other = result("prepared");
		other.put("command_id", "66666666-6666-4666-8666-666666666666");
		when(odooClient.executeModelMethod(any(String.class), eq("srx_prepare_charge"), any(Map.class))).thenReturn(other);
		
		service.collectCash("55555555-5555-4555-8555-555555555555", "11111111-1111-4111-8111-111111111111");
	}
	
	@Test
	public void paymentStatus_shouldAskOdooReadOnlyForEveryOpenConsultation() throws Exception {
		when(consultationOrderService.getActiveForPatient("33333333-3333-4333-8333-333333333333"))
		        .thenReturn(singletonList(new ConsultationOrderContext("11111111-1111-4111-8111-111111111111",
		                "22222222-2222-4222-8222-222222222222", "33333333-3333-4333-8333-333333333333",
		                "44444444-4444-4444-8444-444444444444", "e96e2ce6-e326-46f2-8015-17572689c401",
		                "Outpatient Consultation")));
		Map<String, Object> row = new LinkedHashMap<>();
		row.put("resource_uuid", "11111111-1111-4111-8111-111111111111");
		row.put("status", "unpaid");
		row.put("amount", 171.0d);
		row.put("currency", "EGP");
		when(odooClient.executeModelMethod(any(String.class), eq("srx_payment_status"), any(Map.class)))
		        .thenReturn(new Object[] { row });

		List<Map<String, Object>> statuses = service.paymentStatus("33333333-3333-4333-8333-333333333333");

		assertEquals(1, statuses.size());
		assertEquals("unpaid", statuses.get(0).get("status"));
		assertEquals(171.0d, statuses.get(0).get("amount"));
		ArgumentCaptor<Map> payload = ArgumentCaptor.forClass(Map.class);
		verify(odooClient).executeModelMethod(eq("srx.outpatient.payment.attempt"), eq("srx_payment_status"),
		    payload.capture());
		assertEquals(1, payload.getValue().get("company_id"));
		assertEquals(1, ((List) payload.getValue().get("items")).size());
		verify(odooClient, never()).executeModelMethod(any(String.class), eq("srx_prepare_charge"), any(Map.class));
	}

	@Test(expected = APIException.class)
	public void paymentStatus_shouldRejectAnOdooRowForAnotherServiceRequest() throws Exception {
		when(consultationOrderService.getActiveForPatient("33333333-3333-4333-8333-333333333333"))
		        .thenReturn(singletonList(new ConsultationOrderContext("11111111-1111-4111-8111-111111111111",
		                "22222222-2222-4222-8222-222222222222", "33333333-3333-4333-8333-333333333333",
		                "44444444-4444-4444-8444-444444444444", "e96e2ce6-e326-46f2-8015-17572689c401",
		                "Outpatient Consultation")));
		Map<String, Object> row = new LinkedHashMap<>();
		row.put("resource_uuid", "99999999-9999-4999-8999-999999999999");
		row.put("status", "paid");
		when(odooClient.executeModelMethod(any(String.class), eq("srx_payment_status"), any(Map.class)))
		        .thenReturn(new Object[] { row });

		service.paymentStatus("33333333-3333-4333-8333-333333333333");
	}

	private static Map<String, Object> record(String key, Object value) {
		Map<String, Object> record = new LinkedHashMap<>();
		record.put(key, value);
		return record;
	}
	
	private static Map<String, Object> result(String status) {
		Map<String, Object> result = new LinkedHashMap<>();
		result.put("command_id", "55555555-5555-4555-8555-555555555555");
		result.put("resource_uuid", "11111111-1111-4111-8111-111111111111");
		result.put("status", status);
		result.put("retry_forbidden", "succeeded".equals(status));
		return result;
	}
}
