/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 * <p>
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.orderexpansion.api.fhir;

import org.hl7.fhir.r4.model.ServiceRequest;
import org.openmrs.ServiceOrder;
import org.openmrs.module.fhir2.api.translators.ConceptTranslator;
import org.openmrs.module.fhir2.api.translators.ServiceRequestExtensionTranslator;
import org.openmrs.module.orderexpansion.api.model.ProcedureOrder;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Component
public class ProcedureOrderServiceRequestExtensionTranslator implements ServiceRequestExtensionTranslator {
	
	private ConceptTranslator conceptTranslator;
	
	@Autowired
	void setConceptTranslator(ConceptTranslator conceptTranslator) {
		this.conceptTranslator = conceptTranslator;
	}
	
	@Override
	public boolean supports(ServiceOrder order) {
		return order instanceof ProcedureOrder;
	}
	
	@Override
	public void translate(ServiceOrder order, ServiceRequest serviceRequest) {
		ProcedureOrder procedureOrder = (ProcedureOrder) order;
		ServiceFulfillmentFhirExtensionTranslator.translate(procedureOrder, serviceRequest);
		if (procedureOrder.getCategory() != null) {
			serviceRequest.addCategory(conceptTranslator.toFhirResource(procedureOrder.getCategory()));
		}
		if (procedureOrder.getBodySite() != null) {
			serviceRequest.addBodySite(conceptTranslator.toFhirResource(procedureOrder.getBodySite()));
		}
	}
}
