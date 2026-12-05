package org.openmrs.module.orderexpansion.api.model;

import static org.junit.Assert.assertEquals;

import org.junit.Test;
import org.openmrs.Concept;

public class ProcedureOrderTest {
	
	@Test(expected = ClassNotFoundException.class)
	public void competingPerformedProcedureModelShouldBeRetired() throws Exception {
		Class.forName("org.openmrs.module.orderexpansion.api.model.Procedure");
	}
	
	@Test(expected = NoSuchMethodException.class)
	public void procedureOrderShouldNotExposeACompetingPerformedResultCollection() throws Exception {
		ProcedureOrder.class.getMethod("getProcedures");
	}
	
	@Test
	public void copyShouldPreserveRequestFields() {
		ProcedureOrder original = procedureOrder();
		
		ProcedureOrder copy = original.copy();
		
		assertRequestFields(original, copy);
	}
	
	@Test
	public void cloneForRevisionShouldPreserveRequestFields() {
		ProcedureOrder original = procedureOrder();
		
		ProcedureOrder revision = original.cloneForRevision();
		
		assertRequestFields(original, revision);
	}
	
	private static ProcedureOrder procedureOrder() {
		ProcedureOrder order = new ProcedureOrder();
		order.setSpecimenType(new Concept());
		order.setBodySite(new Concept());
		order.setCategory(new Concept());
		order.setRelatedProcedure(new ProcedureOrder());
		return order;
	}
	
	private static void assertRequestFields(ProcedureOrder original, ProcedureOrder target) {
		assertEquals(original.getSpecimenType(), target.getSpecimenType());
		assertEquals(original.getBodySite(), target.getBodySite());
		assertEquals(original.getCategory(), target.getCategory());
		assertEquals(original.getRelatedProcedure(), target.getRelatedProcedure());
	}
}
