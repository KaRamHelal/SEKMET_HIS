package org.openmrs.module.cohort.api.impl;

import java.util.Date;

import static org.hamcrest.MatcherAssert.assertThat;
import static org.hamcrest.Matchers.equalTo;
import static org.hamcrest.Matchers.notNullValue;

import org.hibernate.SessionFactory;
import org.junit.Test;
import org.openmrs.Patient;
import org.openmrs.api.context.Context;
import org.openmrs.module.cohort.CohortM;
import org.openmrs.module.cohort.CohortMember;
import org.openmrs.module.cohort.CohortType;
import org.openmrs.module.cohort.api.CohortService;
import org.openmrs.test.BaseModuleContextSensitiveTest;

public class CohortServiceImplContextSensitiveTest extends BaseModuleContextSensitiveTest {
	
	@Test
	public void shouldBeRegisteredAsService() {
		assertThat(Context.getService(CohortService.class), notNullValue());
	}
	
	@Test
	public void saveCohortM_shouldSaveCohort() {
		CohortM cohortM = new CohortM();
		cohortM.setName("Test Cohort");
		cohortM.setDescription("Test Cohort");
		cohortM.setCohortType(new CohortType());
		
		CohortM result = Context.getService(CohortService.class).saveCohortM(cohortM);
		
		assertThat(result, notNullValue());
		assertThat(result.getId(), notNullValue());
	}
	
	@Test
	public void saveCohortM_shouldUpdateCohort() {
		CohortM cohortM = new CohortM();
		cohortM.setName("Test Cohort");
		cohortM.setDescription("Test Cohort");
		cohortM.setCohortType(new CohortType());
		
		CohortM savedCohort = Context.getService(CohortService.class).saveCohortM(cohortM);
		savedCohort.setName("Updated Test Cohort");
		
		CohortM result = Context.getService(CohortService.class).saveCohortM(savedCohort);
		
		assertThat(result, notNullValue());
		assertThat(result.getName(), equalTo("Updated Test Cohort"));
	}
	
	@Test
	public void saveCohortM_shouldSaveCohortMembers() {
		CohortM cohortM = new CohortM();
		cohortM.setName("Test Cohort");
		cohortM.setDescription("Test Cohort");
		cohortM.setCohortType(new CohortType());
		
		Patient patient = Context.getPatientService().getPatient(7);
		CohortMember cm = new CohortMember(patient);
		// no start date: the service defaults it to now, as core does
		
		cohortM.addMemberships(cm);
		
		CohortM result = Context.getService(CohortService.class).saveCohortM(cohortM);
		
		assertThat(result, notNullValue());
		assertThat(result.size(), equalTo(1));
		assertThat(result.getCohortMembers().iterator().next(), notNullValue());
		assertThat(result.getCohortMembers().iterator().next().getPatient(), equalTo(patient));
	}
	
	@Test
	public void saveCohortM_shouldSaveCohortMembersForExistingCohort() {
		CohortM cohortM = new CohortM();
		cohortM.setName("Test Cohort");
		cohortM.setDescription("Test Cohort");
		cohortM.setCohortType(new CohortType());
		
		CohortM savedCohort = Context.getService(CohortService.class).saveCohortM(cohortM);
		
		Patient patient = Context.getPatientService().getPatient(7);
		CohortMember cm = new CohortMember(patient);
		cm.setStartDate(new Date(System.currentTimeMillis() - 60000)); // NOT NULL in the 2.x schema; active from before now
		savedCohort.addMemberships(cm);
		
		Context.getService(CohortService.class).saveCohortM(savedCohort);
		Context.getRegisteredComponent("sessionFactory", SessionFactory.class).getCurrentSession().flush();
		Context.clearSession(); // reload so the @Where active-member collection is read from the database
		
		CohortM result = Context.getService(CohortService.class).getCohortM(savedCohort.getCohortId());
		
		assertThat(result, notNullValue());
		assertThat(result.size(), equalTo(1));
		assertThat(result.getCohortMembers().iterator().next(), notNullValue());
		assertThat(result.getCohortMembers().iterator().next().getPatient(), equalTo(patient));
	}
	
	@Test
	public void saveCohortM_shouldRemoveMembersForExistingCohort() {
		CohortM cohortM = new CohortM();
		cohortM.setName("Test Cohort");
		cohortM.setDescription("Test Cohort");
		cohortM.setCohortType(new CohortType());
		
		Patient patient = Context.getPatientService().getPatient(7);
		CohortMember cm = new CohortMember(patient);
		cm.setStartDate(new Date(System.currentTimeMillis() - 60000)); // NOT NULL in the 2.x schema; active from before now
		
		cohortM.addMemberships(cm);
		
		CohortM existingCohort = Context.getService(CohortService.class).saveCohortM(cohortM);
		
		existingCohort.removeMemberships(existingCohort.getActiveCohortMembers().iterator().next());
		
		CohortM result = Context.getService(CohortService.class).saveCohortM(existingCohort);
		
		assertThat(result, notNullValue());
		assertThat(result.size(), equalTo(0));
	}
	
}
