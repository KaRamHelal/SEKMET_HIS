package org.openmrs.module.orderexpansion;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;
import static org.mockito.ArgumentMatchers.anyBoolean;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

import org.junit.Test;
import org.mockito.InOrder;
import org.openmrs.api.AdministrationService;
import org.openmrs.module.ModuleException;

public class ProceduresActivatorTest {
	
	private static List<List<Object>> rows(Object... values) {
		return Collections.singletonList(Arrays.asList(values));
	}
	
	private static AdministrationService administration(long withoutPolicy, long duplicated) {
		AdministrationService administration = mock(AdministrationService.class);
		when(administration.executeSQL(anyString(), anyBoolean())).thenReturn(rows(0));
		when(administration.executeSQL(ProceduresActivator.CONSULTATION_POLICY_SQL, false)).thenReturn(rows(1));
		when(administration.executeSQL(ProceduresActivator.DEFAULT_POLICY_SQL, false)).thenReturn(rows(7));
		when(administration.executeSQL(ProceduresActivator.UNRESOLVED_POLICY_SQL, true))
		        .thenReturn(rows(withoutPolicy, duplicated));
		return administration;
	}
	
	@Test
	public void shouldGiveTheConsultationItsPolicyBeforeTheDefaultThenVerify() {
		AdministrationService administration = administration(0, 0);
		
		new ProceduresActivator().applyFulfillmentPolicyDefaults(administration);
		
		// The specific internal policy must land first, or the default would claim the consultation.
		InOrder order = inOrder(administration);
		order.verify(administration).executeSQL(ProceduresActivator.CONSULTATION_POLICY_SQL, false);
		order.verify(administration).executeSQL(ProceduresActivator.DEFAULT_POLICY_SQL, false);
		order.verify(administration).executeSQL(ProceduresActivator.UNRESOLVED_POLICY_SQL, true);
	}
	
	@Test
	public void shouldFailClosedWhenAnOrderableIsLeftWithoutAPolicyOrWithDuplicates() {
		for (long[] unresolved : new long[][] { { 3, 0 }, { 0, 2 } }) {
			try {
				new ProceduresActivator().applyFulfillmentPolicyDefaults(administration(unresolved[0], unresolved[1]));
				fail("an unresolved fulfillment policy must stop the module");
			}
			catch (ModuleException expected) {
				assertTrue(expected.getMessage().contains("without=" + unresolved[0]));
			}
		}
	}
	
	@Test
	public void shouldPreserveEveryConceptThatHasEverHadAPolicy() {
		// Only concepts with no policy row at all, active or voided, receive a default: an
		// administrator's value or deliberate removal survives every restart.
		for (String sql : Arrays.asList(ProceduresActivator.CONSULTATION_POLICY_SQL,
		    ProceduresActivator.DEFAULT_POLICY_SQL)) {
			String guard = sql.substring(sql.indexOf("NOT EXISTS (SELECT 1 FROM concept_attribute ca"));
			assertFalse(guard.contains("ca.voided"));
		}
		assertEquals(1, ProceduresActivator.CONSULTATION_POLICY_SQL.split("'internal'", -1).length - 1);
	}
}
