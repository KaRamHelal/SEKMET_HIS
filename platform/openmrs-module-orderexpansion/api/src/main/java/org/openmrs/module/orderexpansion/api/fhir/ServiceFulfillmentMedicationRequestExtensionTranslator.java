/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/.
 */
package org.openmrs.module.orderexpansion.api.fhir;

import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.FHIR_EXTENSION_URL;

import org.hl7.fhir.r4.model.MedicationRequest;
import org.openmrs.DrugOrder;
import org.openmrs.module.fhir2.api.translators.MedicationRequestExtensionTranslator;
import org.springframework.stereotype.Component;

@Component
public class ServiceFulfillmentMedicationRequestExtensionTranslator implements MedicationRequestExtensionTranslator {
	
	@Override
	public boolean supports(DrugOrder order) {
		return true;
	}
	
	@Override
	public String getExtensionUrl() {
		return FHIR_EXTENSION_URL;
	}
	
	@Override
	public void translate(DrugOrder order, MedicationRequest medicationRequest) {
		ServiceFulfillmentFhirExtensionTranslator.translate(order, medicationRequest);
	}
}
