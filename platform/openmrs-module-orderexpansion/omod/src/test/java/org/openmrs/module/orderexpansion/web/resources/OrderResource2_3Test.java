package org.openmrs.module.orderexpansion.web.resources;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertThrows;
import static org.junit.Assert.assertTrue;

import java.util.Arrays;

import org.junit.Before;
import org.junit.BeforeClass;
import org.junit.Test;
import org.openmrs.Order;
import org.openmrs.OrderAttribute;
import org.openmrs.OrderAttributeType;
import org.openmrs.module.webservices.rest.web.RequestContext;
import org.openmrs.module.webservices.rest.web.RestUtil;
import org.openmrs.module.webservices.rest.web.representation.DefaultRepresentation;
import org.openmrs.module.webservices.rest.web.representation.FullRepresentation;
import org.openmrs.module.webservices.rest.web.resource.impl.DelegatingResourceDescription;
import org.openmrs.module.webservices.rest.web.response.ResourceDoesNotSupportOperationException;

public class OrderResource2_3Test {

	private OrderAttributeType destinationType;
	private OrderAttributeType locationType;

	@BeforeClass
	public static void disableRestContext() {
		// RestConstants reads its URI prefix global property on first use; this unit test has no OpenMRS context
		RestUtil.disableContext();
	}

	@Before
	public void setupAttributeTypes() {
		destinationType = new OrderAttributeType();
		destinationType.setUuid("9e949566-a448-40c2-a7eb-e10378abb074");
		locationType = new OrderAttributeType();
		locationType.setUuid("75734900-5d9e-4a29-90ec-b3752bc01bf5");
	}

	@Test
	public void shouldCreateAndReadAttributesWithoutMakingSignedOrdersMutable() {
		OrderResource2_3 resource = new OrderResource2_3();
		DelegatingResourceDescription defaultRepresentation = resource
		        .getRepresentationDescription(new DefaultRepresentation());
		DelegatingResourceDescription fullRepresentation = resource
		        .getRepresentationDescription(new FullRepresentation());

		assertTrue(defaultRepresentation.getProperties().containsKey("attributes"));
		assertTrue(fullRepresentation.getProperties().containsKey("attributes"));
		assertTrue(resource.getCreatableProperties().getProperties().containsKey("attributes"));
		assertTrue(resource.getPropertiesToExposeAsSubResources().contains("attributes"));
		assertThrows(ResourceDoesNotSupportOperationException.class, resource::getUpdatableProperties);
	}

	@Test
	public void shouldKeepTheSignedAttributeSubresourceReadOnly() {
		OrderAttributeResource2_5 resource = new OrderAttributeResource2_5();
		OrderAttribute attribute = new OrderAttribute();
		RequestContext context = null; // refused before any request context is read (a new one reads global properties)

		assertThrows(ResourceDoesNotSupportOperationException.class, () -> resource.save(attribute));
		assertThrows(ResourceDoesNotSupportOperationException.class, () -> resource.delete(attribute, "change", context));
		assertThrows(ResourceDoesNotSupportOperationException.class, () -> resource.purge(attribute, context));
	}

	@Test
	public void shouldReplaceTransientCreateAttributesWhenTheRestPropertyIsAppliedAgain() {
		Order order = new Order();
		OrderResource2_3.setAttributes(order,
		        Arrays.asList(attribute(destinationType), attribute(locationType)));
		OrderResource2_3.setAttributes(order,
		        Arrays.asList(attribute(destinationType), attribute(locationType)));

		assertEquals(2, order.getActiveAttributes().size());
		assertEquals(1, order.getActiveAttributes(destinationType).size());
		assertEquals(1, order.getActiveAttributes(locationType).size());
	}

	private OrderAttribute attribute(OrderAttributeType type) {
		OrderAttribute attribute = new OrderAttribute();
		attribute.setAttributeType(type);
		return attribute;
	}
}
