package org.openmrs.module.orderexpansion.api;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import java.util.Date;

import org.junit.Test;
import org.openmrs.Concept;
import org.openmrs.ConceptAttribute;
import org.openmrs.ConceptAttributeType;
import org.openmrs.Encounter;
import org.openmrs.Order;
import org.openmrs.OrderAttribute;
import org.openmrs.OrderAttributeType;
import org.openmrs.Patient;
import org.openmrs.TestOrder;
import org.openmrs.api.context.Context;
import org.openmrs.test.BaseModuleContextSensitiveTest;
import org.springframework.validation.BindException;
import org.springframework.validation.Errors;

public class ServiceFulfillmentValidationTest extends BaseModuleContextSensitiveTest {
	
	private static final String POLICY_UUID = "7c3a3235-1588-413b-90dc-ff31ea97c7c3";
	
	private static final String DESTINATION_UUID = "9e949566-a448-40c2-a7eb-e10378abb074";
	
	private static final String ORGANIZATION_UUID = "c8822d27-7482-49e6-8b64-a773886d08fa";
	
	private static final String SERVICE_LOCATION_UUID = "75734900-5d9e-4a29-90ec-b3752bc01bf5";
	
	private static final String BILLING_UUID = "9bfe1876-5abf-4d32-9f9e-3999ec777fbc";
	
	@Test
	public void shouldRequireOneCompleteSelectionForAnAvailableService() {
		TestOrder order = orderWithPolicy("internal,external");
		Errors errors = validate(order);
		
		assertTrue(errors.hasFieldErrors("attributes"));
	}
	
	@Test
	public void shouldAcceptOneCanonicalExternalHospitalSelection() {
		TestOrder order = orderWithPolicy("internal,external");
		addAttribute(order, DESTINATION_UUID, "fulfillmentDestination", "external");
		addAttribute(order, ORGANIZATION_UUID, "operatingOrganization", "42");
		addAttribute(order, SERVICE_LOCATION_UUID, "serviceLocation", "off-site:Cairo Reference Laboratory");
		addAttribute(order, BILLING_UUID, "billingResponsibility", "hospital");
		
		Errors errors = validate(order);
		
		assertFalse(errors.hasFieldErrors("attributes"));
	}
	
	@Test
	public void shouldRejectUnknownPolicyAndContradictoryDirectPaidSelection() {
		TestOrder invalidPolicy = orderWithPolicy("external,internal");
		addAttribute(invalidPolicy, DESTINATION_UUID, "fulfillmentDestination", "external");
		addAttribute(invalidPolicy, SERVICE_LOCATION_UUID, "serviceLocation", "off-site:Outside clinic");
		addAttribute(invalidPolicy, BILLING_UUID, "billingResponsibility", "patient-pays-provider");
		
		TestOrder contradictory = orderWithPolicy("external");
		addAttribute(contradictory, DESTINATION_UUID, "fulfillmentDestination", "external");
		addAttribute(contradictory, SERVICE_LOCATION_UUID, "serviceLocation",
		    "on-site:7f65e02f-8e35-4f62-84c4-1afacd3f00f1");
		addAttribute(contradictory, BILLING_UUID, "billingResponsibility", "patient-pays-provider");
		
		assertTrue(validate(invalidPolicy).hasFieldErrors("attributes"));
		assertTrue(validate(contradictory).hasFieldErrors("attributes"));
	}
	
	private static Errors validate(Order order) {
		Errors errors = new BindException(order, "order");
		Context.getAdministrationService().validate(order, errors);
		return errors;
	}
	
	private static TestOrder orderWithPolicy(String policyValue) {
		Concept concept = new Concept();
		concept.setUuid("cb687c25-1f36-4f4f-bb6d-b3c6530f0e5d");
		ConceptAttributeType policyType = new ConceptAttributeType();
		policyType.setUuid(POLICY_UUID);
		policyType.setName("allowedFulfillmentDestinations");
		policyType.setDatatypeClassname("org.openmrs.customdatatype.datatype.FreeTextDatatype");
		policyType.setMinOccurs(0);
		policyType.setMaxOccurs(1);
		ConceptAttribute policy = new ConceptAttribute();
		policy.setAttributeType(policyType);
		policy.setValueReferenceInternal(policyValue);
		concept.addAttribute(policy);
		
		Encounter encounter = Context.getEncounterService().getEncounter(6);
		Patient patient = encounter.getPatient();
		TestOrder order = new TestOrder();
		order.setPatient(patient);
		order.setEncounter(encounter);
		order.setConcept(concept);
		order.setOrderer(Context.getProviderService().getProvider(1));
		order.setUrgency(Order.Urgency.ROUTINE);
		order.setAction(Order.Action.NEW);
		order.setDateActivated(new Date());
		order.setVoided(false);
		return order;
	}
	
	private static void addAttribute(Order order, String typeUuid, String name, String value) {
		OrderAttributeType type = new OrderAttributeType();
		type.setUuid(typeUuid);
		type.setName(name);
		type.setDatatypeClassname("org.openmrs.customdatatype.datatype.FreeTextDatatype");
		type.setMinOccurs(0);
		type.setMaxOccurs(1);
		OrderAttribute attribute = new OrderAttribute();
		attribute.setAttributeType(type);
		attribute.setValueReferenceInternal(value);
		order.addAttribute(attribute);
	}
}
