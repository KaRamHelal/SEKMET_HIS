/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/.
 */
package org.openmrs.module.orderexpansion.api;

import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.BILLING_ATTRIBUTE_TYPE_UUID;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.BILLING_HOSPITAL;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.BILLING_PATIENT_PAYS_PROVIDER;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.DESTINATION_ATTRIBUTE_TYPE_UUID;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.DESTINATION_EXTERNAL;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.DESTINATION_INTERNAL;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.OFF_SITE_PREFIX;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.ON_SITE_PREFIX;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.ORGANIZATION_ATTRIBUTE_TYPE_UUID;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.POLICY_ATTRIBUTE_TYPE_UUID;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.SERVICE_LOCATION_ATTRIBUTE_TYPE_UUID;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.SPECIMEN_LOCATION_ATTRIBUTE_TYPE_UUID;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;

import org.openmrs.ConceptAttribute;
import org.openmrs.Location;
import org.openmrs.Order;
import org.openmrs.OrderAttribute;
import org.openmrs.annotation.Handler;
import org.openmrs.api.context.Context;
import org.springframework.stereotype.Component;
import org.springframework.validation.Errors;
import org.springframework.validation.Validator;

@Handler(supports = { Order.class }, order = 100)
@Component("serviceFulfillmentOrderValidator")
public class ServiceFulfillmentOrderValidator implements Validator {
	
	private static final Pattern POSITIVE_DECIMAL_ID = Pattern.compile("[1-9][0-9]*");
	
	private static final List<String> CANONICAL_ATTRIBUTE_UUIDS = Collections
	        .unmodifiableList(Arrays.asList(DESTINATION_ATTRIBUTE_TYPE_UUID, ORGANIZATION_ATTRIBUTE_TYPE_UUID,
	            SERVICE_LOCATION_ATTRIBUTE_TYPE_UUID, BILLING_ATTRIBUTE_TYPE_UUID, SPECIMEN_LOCATION_ATTRIBUTE_TYPE_UUID));
	
	@Override
	public boolean supports(Class<?> clazz) {
		return Order.class.isAssignableFrom(clazz);
	}
	
	@Override
	public void validate(Object target, Errors errors) {
		Order order = (Order) target;
		if (order == null || order.getConcept() == null) {
			return;
		}
		
		Map<String, List<OrderAttribute>> attributes = canonicalAttributes(order.getActiveAttributes());
		boolean hasSelection = attributes.values().stream().anyMatch(values -> !values.isEmpty());
		// Existing pre-R2 orders remain readable/stoppable. A revision is a new Order and is validated here.
		if (order.getId() != null && !hasSelection) {
			return;
		}
		
		String policy = conceptPolicy(order.getConcept().getActiveAttributes(), errors);
		if (policy == null) {
			reject(errors, "The orderable service is unavailable because it has no fulfillment policy");
			return;
		}
		
		for (Map.Entry<String, List<OrderAttribute>> entry : attributes.entrySet()) {
			if (entry.getValue().size() > 1) {
				reject(errors, "The signed fulfillment selection contains duplicate " + entry.getKey() + " values");
			}
		}
		if (errors.hasFieldErrors("attributes")) {
			return;
		}
		
		String destination = requiredValue(attributes, DESTINATION_ATTRIBUTE_TYPE_UUID, errors);
		String serviceLocation = requiredValue(attributes, SERVICE_LOCATION_ATTRIBUTE_TYPE_UUID, errors);
		String billing = requiredValue(attributes, BILLING_ATTRIBUTE_TYPE_UUID, errors);
		String organization = optionalValue(attributes, ORGANIZATION_ATTRIBUTE_TYPE_UUID);
		OrderAttribute specimen = optionalAttribute(attributes, SPECIMEN_LOCATION_ATTRIBUTE_TYPE_UUID);
		if (errors.hasFieldErrors("attributes")) {
			return;
		}
		
		if (!allowedDestinations(policy).contains(destination)) {
			reject(errors, "The selected fulfillment destination is not allowed by the orderable service");
		}
		if (organization != null && !POSITIVE_DECIMAL_ID.matcher(organization).matches()) {
			reject(errors, "The operating organization must be a positive Odoo partner identifier");
		}
		if (!validLocation(serviceLocation)) {
			reject(errors, "The service location must use the canonical on-site or off-site representation");
		}
		if (serviceLocation.startsWith(ON_SITE_PREFIX) && Context.getLocationService()
		        .getLocationByUuid(serviceLocation.substring(ON_SITE_PREFIX.length())) == null) {
			reject(errors, "The on-site service location does not identify an existing OpenMRS Location");
		}
		
		if (DESTINATION_INTERNAL.equals(destination)) {
			if (!serviceLocation.startsWith(ON_SITE_PREFIX) || !BILLING_HOSPITAL.equals(billing) || organization != null) {
				reject(errors, "Internal fulfillment must be on-site, hospital billed and have no external organization");
			}
		} else if (DESTINATION_EXTERNAL.equals(destination)) {
			if (BILLING_HOSPITAL.equals(billing)) {
				if (organization == null) {
					reject(errors, "Hospital-paid external fulfillment requires an operating organization");
				}
			} else if (BILLING_PATIENT_PAYS_PROVIDER.equals(billing)) {
				if (!serviceLocation.startsWith(OFF_SITE_PREFIX) || specimen != null) {
					reject(errors,
					    "Patient-paid external fulfillment must be off-site and cannot create local specimen custody");
				}
			} else {
				reject(errors, "External fulfillment has an unknown billing responsibility");
			}
		} else {
			reject(errors, "The fulfillment destination is not canonical");
		}
		
		if (specimen != null) {
			Object value = specimen.getValue();
			if (!(value instanceof Location) || ((Location) value).getUuid() == null
			        || Context.getLocationService().getLocationByUuid(((Location) value).getUuid()) == null) {
				reject(errors, "The specimen collection location must identify an existing OpenMRS Location");
			}
		}
	}
	
	private static Map<String, List<OrderAttribute>> canonicalAttributes(Collection<OrderAttribute> orderAttributes) {
		Map<String, List<OrderAttribute>> result = new HashMap<>();
		for (String uuid : CANONICAL_ATTRIBUTE_UUIDS) {
			result.put(uuid, new ArrayList<>());
		}
		for (OrderAttribute attribute : orderAttributes) {
			if (attribute.getAttributeType() != null) {
				List<OrderAttribute> matching = result.get(attribute.getAttributeType().getUuid());
				if (matching != null) {
					matching.add(attribute);
				}
			}
		}
		return result;
	}
	
	private static String conceptPolicy(Collection<ConceptAttribute> conceptAttributes, Errors errors) {
		List<String> values = new ArrayList<>();
		for (ConceptAttribute attribute : conceptAttributes) {
			if (attribute.getAttributeType() != null
			        && POLICY_ATTRIBUTE_TYPE_UUID.equals(attribute.getAttributeType().getUuid())) {
				values.add(attribute.getValueReference());
			}
		}
		if (values.size() > 1) {
			reject(errors, "The orderable service has duplicate fulfillment policies");
			return null;
		}
		if (values.isEmpty()) {
			return null;
		}
		String value = values.get(0);
		if (!"internal".equals(value) && !"external".equals(value) && !"internal,external".equals(value)) {
			reject(errors, "The orderable service has a non-canonical fulfillment policy");
			return null;
		}
		return value;
	}
	
	private static List<String> allowedDestinations(String policy) {
		return Arrays.asList(policy.split(",", -1));
	}
	
	private static String requiredValue(Map<String, List<OrderAttribute>> attributes, String uuid, Errors errors) {
		String value = optionalValue(attributes, uuid);
		if (value == null) {
			reject(errors, "The signed fulfillment selection is incomplete");
		}
		return value;
	}
	
	private static String optionalValue(Map<String, List<OrderAttribute>> attributes, String uuid) {
		OrderAttribute attribute = optionalAttribute(attributes, uuid);
		return attribute == null ? null : attribute.getValueReference();
	}
	
	private static OrderAttribute optionalAttribute(Map<String, List<OrderAttribute>> attributes, String uuid) {
		List<OrderAttribute> values = attributes.get(uuid);
		return values == null || values.isEmpty() ? null : values.get(0);
	}
	
	private static boolean validLocation(String value) {
		if (value == null) {
			return false;
		}
		if (value.startsWith(ON_SITE_PREFIX)) {
			String uuid = value.substring(ON_SITE_PREFIX.length());
			return uuid.matches("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}");
		}
		return value.startsWith(OFF_SITE_PREFIX) && value.length() > OFF_SITE_PREFIX.length()
		        && value.substring(OFF_SITE_PREFIX.length()).trim().equals(value.substring(OFF_SITE_PREFIX.length()));
	}
	
	private static void reject(Errors errors, String message) {
		errors.rejectValue("attributes", "Order.fulfillment.invalid", message);
	}
}
