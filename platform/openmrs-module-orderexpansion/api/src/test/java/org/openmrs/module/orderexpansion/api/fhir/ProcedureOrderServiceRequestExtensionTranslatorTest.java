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

import static org.hamcrest.MatcherAssert.assertThat;
import static org.hamcrest.Matchers.contains;
import static org.hamcrest.Matchers.sameInstance;

import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.Extension;
import org.hl7.fhir.r4.model.Identifier;
import org.hl7.fhir.r4.model.MedicationRequest;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.junit.Test;
import org.openmrs.Concept;
import org.openmrs.DrugOrder;
import org.openmrs.Order;
import org.openmrs.OrderAttribute;
import org.openmrs.OrderAttributeType;
import org.openmrs.module.fhir2.api.translators.ConceptTranslator;
import org.openmrs.module.orderexpansion.api.model.ProcedureOrder;

public class ProcedureOrderServiceRequestExtensionTranslatorTest {
	
	@Test
	public void translate_shouldAddProcedureCategoryAndBodySite() {
		Concept category = new Concept();
		Concept bodySite = new Concept();
		CodeableConcept fhirCategory = new CodeableConcept();
		CodeableConcept fhirBodySite = new CodeableConcept();
		ProcedureOrder order = new ProcedureOrder();
		order.setCategory(category);
		order.setBodySite(bodySite);
		ProcedureOrderServiceRequestExtensionTranslator translator = new ProcedureOrderServiceRequestExtensionTranslator();
		translator.setConceptTranslator(new ConceptTranslator() {
			
			@Override
			public CodeableConcept toFhirResource(Concept concept) {
				if (concept == category) {
					return fhirCategory;
				}
				if (concept == bodySite) {
					return fhirBodySite;
				}
				throw new AssertionError("Unexpected concept");
			}
			
			@Override
			public Concept toOpenmrsType(CodeableConcept concept) {
				throw new UnsupportedOperationException();
			}
		});
		ServiceRequest serviceRequest = new ServiceRequest();
		
		translator.translate(order, serviceRequest);
		
		assertThat(serviceRequest.getCategory(), contains(sameInstance(fhirCategory)));
		assertThat(serviceRequest.getBodySite(), contains(sameInstance(fhirBodySite)));
	}
	
	@Test
	public void translate_shouldAddTheCanonicalSignedFulfillmentExtension() {
		ProcedureOrder order = new ProcedureOrder();
		addAttribute(order, "9e949566-a448-40c2-a7eb-e10378abb074", "fulfillmentDestination", "external");
		addAttribute(order, "c8822d27-7482-49e6-8b64-a773886d08fa", "operatingOrganization", "42");
		addAttribute(order, "75734900-5d9e-4a29-90ec-b3752bc01bf5", "serviceLocation",
		    "off-site:Cairo Reference Laboratory");
		addAttribute(order, "9bfe1876-5abf-4d32-9f9e-3999ec777fbc", "billingResponsibility", "hospital");
		ServiceRequest serviceRequest = new ServiceRequest();
		
		new ProcedureOrderServiceRequestExtensionTranslator().translate(order, serviceRequest);
		
		Extension root = serviceRequest
		        .getExtensionByUrl("https://sekmet-his.org/fhir/StructureDefinition/service-fulfillment");
		assertThat(root.getExtensionByUrl("fulfillmentDestination").getValue().primitiveValue(),
		    org.hamcrest.Matchers.equalTo("external"));
		Identifier organization = (Identifier) root.getExtensionByUrl("operatingOrganization").getValue();
		assertThat(organization.getSystem(),
		    org.hamcrest.Matchers.equalTo("https://sekmet-his.org/fhir/NamingSystem/odoo-partner"));
		assertThat(organization.getValue(), org.hamcrest.Matchers.equalTo("42"));
		assertThat(root.getExtensionByUrl("serviceLocation").getValue().primitiveValue(),
		    org.hamcrest.Matchers.equalTo("Cairo Reference Laboratory"));
		assertThat(root.getExtensionByUrl("billingResponsibility").getValue().primitiveValue(),
		    org.hamcrest.Matchers.equalTo("hospital"));
	}
	
	@Test
	public void translate_shouldComposeTheSameFulfillmentExtensionForMedicationRequests() {
		DrugOrder order = new DrugOrder();
		addAttribute(order, "9e949566-a448-40c2-a7eb-e10378abb074", "fulfillmentDestination", "internal");
		addAttribute(order, "75734900-5d9e-4a29-90ec-b3752bc01bf5", "serviceLocation",
		    "on-site:7f65e02f-8e35-4f62-84c4-1afacd3f00f1");
		addAttribute(order, "9bfe1876-5abf-4d32-9f9e-3999ec777fbc", "billingResponsibility", "hospital");
		MedicationRequest medicationRequest = new MedicationRequest();
		ServiceFulfillmentMedicationRequestExtensionTranslator translator = new ServiceFulfillmentMedicationRequestExtensionTranslator();
		
		translator.translate(order, medicationRequest);
		
		Extension root = medicationRequest.getExtensionByUrl(translator.getExtensionUrl());
		assertThat(root.getExtensionByUrl("fulfillmentDestination").getValue().primitiveValue(),
		    org.hamcrest.Matchers.equalTo("internal"));
		assertThat(((Reference) root.getExtensionByUrl("serviceLocation").getValue()).getReference(),
		    org.hamcrest.Matchers.equalTo("Location/7f65e02f-8e35-4f62-84c4-1afacd3f00f1"));
	}
	
	private static void addAttribute(Order order, String typeUuid, String name, String value) {
		OrderAttributeType type = new OrderAttributeType();
		type.setUuid(typeUuid);
		type.setName(name);
		type.setDatatypeClassname("org.openmrs.customdatatype.datatype.FreeTextDatatype");
		OrderAttribute attribute = new OrderAttribute();
		attribute.setAttributeType(type);
		attribute.setValueReferenceInternal(value);
		order.addAttribute(attribute);
	}
}
