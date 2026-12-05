/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/.
 */
package org.openmrs.module.orderexpansion.api.fhir;

import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.BILLING_ATTRIBUTE_TYPE_UUID;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.DESTINATION_ATTRIBUTE_TYPE_UUID;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.FHIR_EXTENSION_URL;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.ODOO_PARTNER_IDENTIFIER_SYSTEM;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.OFF_SITE_PREFIX;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.ON_SITE_PREFIX;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.ORGANIZATION_ATTRIBUTE_TYPE_UUID;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.SERVICE_LOCATION_ATTRIBUTE_TYPE_UUID;
import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.SPECIMEN_LOCATION_ATTRIBUTE_TYPE_UUID;

import java.util.HashMap;
import java.util.Map;

import org.hl7.fhir.r4.model.CodeType;
import org.hl7.fhir.r4.model.DomainResource;
import org.hl7.fhir.r4.model.Extension;
import org.hl7.fhir.r4.model.Identifier;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.StringType;
import org.openmrs.Order;
import org.openmrs.OrderAttribute;

final class ServiceFulfillmentFhirExtensionTranslator {
	
	private ServiceFulfillmentFhirExtensionTranslator() {
	}
	
	static void translate(Order order, DomainResource resource) {
		Map<String, String> values = new HashMap<>();
		for (OrderAttribute attribute : order.getActiveAttributes()) {
			if (attribute.getAttributeType() != null) {
				values.put(attribute.getAttributeType().getUuid(), attribute.getValueReference());
			}
		}
		if (!values.containsKey(DESTINATION_ATTRIBUTE_TYPE_UUID)) {
			return;
		}
		
		Extension root = new Extension(FHIR_EXTENSION_URL);
		root.addExtension("fulfillmentDestination", new CodeType(values.get(DESTINATION_ATTRIBUTE_TYPE_UUID)));
		if (values.containsKey(ORGANIZATION_ATTRIBUTE_TYPE_UUID)) {
			root.addExtension("operatingOrganization", new Identifier().setSystem(ODOO_PARTNER_IDENTIFIER_SYSTEM)
			        .setValue(values.get(ORGANIZATION_ATTRIBUTE_TYPE_UUID)));
		}
		String serviceLocation = values.get(SERVICE_LOCATION_ATTRIBUTE_TYPE_UUID);
		if (serviceLocation != null && serviceLocation.startsWith(ON_SITE_PREFIX)) {
			root.addExtension("serviceLocation",
			    new Reference("Location/" + serviceLocation.substring(ON_SITE_PREFIX.length())));
		} else if (serviceLocation != null && serviceLocation.startsWith(OFF_SITE_PREFIX)) {
			root.addExtension("serviceLocation", new StringType(serviceLocation.substring(OFF_SITE_PREFIX.length())));
		}
		if (values.containsKey(BILLING_ATTRIBUTE_TYPE_UUID)) {
			root.addExtension("billingResponsibility", new CodeType(values.get(BILLING_ATTRIBUTE_TYPE_UUID)));
		}
		if (values.containsKey(SPECIMEN_LOCATION_ATTRIBUTE_TYPE_UUID)) {
			root.addExtension("specimenCollectionLocation",
			    new Reference("Location/" + values.get(SPECIMEN_LOCATION_ATTRIBUTE_TYPE_UUID)));
		}
		resource.addExtension(root);
	}
}
