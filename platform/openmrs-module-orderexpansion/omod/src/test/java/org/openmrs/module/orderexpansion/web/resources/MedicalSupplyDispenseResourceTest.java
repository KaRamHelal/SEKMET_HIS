package org.openmrs.module.orderexpansion.web.resources;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertSame;
import static org.junit.Assert.assertThrows;
import static org.junit.Assert.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.util.Collections;
import java.util.List;
import java.util.Optional;
import java.util.Set;

import org.junit.Test;
import org.openmrs.module.orderexpansion.api.MedicalSupplyDispenseService;
import org.openmrs.module.orderexpansion.api.model.MedicalSupplyDispense;
import org.openmrs.module.webservices.rest.web.RequestContext;
import org.openmrs.module.webservices.rest.web.representation.DefaultRepresentation;
import org.openmrs.module.webservices.rest.web.resource.impl.DelegatingResourceDescription;
import org.openmrs.module.webservices.rest.web.resource.impl.NeedsPaging;
import org.openmrs.module.webservices.rest.web.response.ResourceDoesNotSupportOperationException;
import org.openmrs.util.PrivilegeConstants;

public class MedicalSupplyDispenseResourceTest {
	
	@Test
	public void shouldExposeRevisionWithoutAllowingClientsToWriteIt() throws Exception {
		MedicalSupplyDispenseResource resource = new MedicalSupplyDispenseResource(null);
		
		DelegatingResourceDescription representation = resource.getRepresentationDescription(new DefaultRepresentation());
		
		assertTrue(representation.getProperties().containsKey("revision"));
		assertFalse(resource.getCreatableProperties().getProperties().containsKey("revision"));
		assertFalse(resource.getUpdatableProperties().getProperties().containsKey("revision"));
	}
	
	@Test
	public void shouldRequireTheNativeMedicationDispenseReadPrivilege() {
		assertEquals(PrivilegeConstants.GET_MEDICATION_DISPENSE,
		    new MedicalSupplyDispenseResource(null).getRequiredGetPrivilege());
	}
	
	@Test
	@SuppressWarnings("unchecked")
	public void shouldSearchByTheExactMedicalSupplyOrderParameter() {
		RecordingService service = new RecordingService();
		MedicalSupplyDispense dispense = new MedicalSupplyDispense();
		service.results = Collections.singletonList(dispense);
		MedicalSupplyDispenseResource resource = new MedicalSupplyDispenseResource(service);
		RequestContext context = contextWithMedicalSupplyOrder("medical-supply-order-uuid");
		
		NeedsPaging<MedicalSupplyDispense> result = (NeedsPaging<MedicalSupplyDispense>) resource.doSearch(context);
		
		assertEquals("medical-supply-order-uuid", service.requestedMedicalSupplyOrderUuid);
		assertSame(dispense, result.getPageOfResults().get(0));
	}
	
	@Test
	public void shouldRejectAnUnscopedFulfillmentSearch() {
		MedicalSupplyDispenseResource resource = new MedicalSupplyDispenseResource(new RecordingService());
		
		assertThrows(ResourceDoesNotSupportOperationException.class,
		    () -> resource.doSearch(contextWithMedicalSupplyOrder(null)));
		assertThrows(ResourceDoesNotSupportOperationException.class,
		    () -> resource.doSearch(contextWithMedicalSupplyOrder("   ")));
	}
	
	@Test
	public void shouldMakeClinicalLineageImmutableDuringCorrection() {
		Set<String> updatable = new MedicalSupplyDispenseResource(null).getUpdatableProperties().getProperties().keySet();
		
		assertEquals(4, updatable.size());
		assertTrue(updatable.contains("quantity"));
		assertTrue(updatable.contains("dateDispensed"));
		assertTrue(updatable.contains("status"));
		assertTrue(updatable.contains("statusReason"));
		assertFalse(updatable.contains("patient"));
		assertFalse(updatable.contains("encounter"));
		assertFalse(updatable.contains("medicalSupplyOrder"));
		assertFalse(updatable.contains("concept"));
		assertFalse(updatable.contains("quantityUnits"));
		assertFalse(updatable.contains("location"));
		assertFalse(updatable.contains("dispenser"));
	}
	
	private static RequestContext contextWithMedicalSupplyOrder(final String uuid) {
		RequestContext context = mock(RequestContext.class);
		when(context.getParameter("medicalSupplyOrder")).thenReturn(uuid);
		when(context.getStartIndex()).thenReturn(0);
		when(context.getLimit()).thenReturn(100);
		return context;
	}
	
	private static class RecordingService implements MedicalSupplyDispenseService {
		
		private String requestedMedicalSupplyOrderUuid;
		
		private List<MedicalSupplyDispense> results = Collections.emptyList();
		
		@Override
		public Optional<MedicalSupplyDispense> getMedicalSupplyDispenseByUuid(String uuid) {
			return Optional.empty();
		}
		
		@Override
		public List<MedicalSupplyDispense> getMedicalSupplyDispensesByMedicalSupplyOrderUuid(String uuid) {
			requestedMedicalSupplyOrderUuid = uuid;
			return results;
		}
		
		@Override
		public MedicalSupplyDispense saveOrUpdate(MedicalSupplyDispense medicalSupplyDispense) {
			return medicalSupplyDispense;
		}
	}
}
