/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/.
 */
package org.openmrs.module.orderexpansion.api.fhir;

import org.hl7.fhir.r4.model.ServiceRequest;
import org.openmrs.ServiceOrder;
import org.openmrs.module.fhir2.api.translators.ServiceRequestExtensionTranslator;
import org.openmrs.module.orderexpansion.api.model.ProcedureOrder;
import org.springframework.stereotype.Component;

@Component
public class ServiceFulfillmentServiceRequestExtensionTranslator implements ServiceRequestExtensionTranslator {
	
	@Override
	public boolean supports(ServiceOrder order) {
		return !(order instanceof ProcedureOrder);
	}
	
	@Override
	public void translate(ServiceOrder order, ServiceRequest serviceRequest) {
		ServiceFulfillmentFhirExtensionTranslator.translate(order, serviceRequest);
	}
}
