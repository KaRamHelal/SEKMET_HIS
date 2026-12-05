package org.openmrs.module.bedmanagement.aop;

import static org.hamcrest.CoreMatchers.equalTo;
import static org.hamcrest.CoreMatchers.is;
import static org.hamcrest.MatcherAssert.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.time.temporal.ChronoUnit;
import java.util.Collections;
import java.util.Date;

import org.junit.Before;
import org.junit.Test;
import org.openmrs.Encounter;
import org.openmrs.Patient;
import org.openmrs.User;
import org.openmrs.Visit;
import org.openmrs.api.EncounterService;
import org.openmrs.api.PatientService;
import org.openmrs.api.VisitService;
import org.openmrs.api.context.Context;
import org.openmrs.module.bedmanagement.BedDetails;
import org.openmrs.module.bedmanagement.constants.BedStatus;
import org.openmrs.module.bedmanagement.entity.Bed;
import org.openmrs.module.bedmanagement.entity.BedPatientAssignment;
import org.openmrs.module.bedmanagement.service.BedManagementService;
import org.openmrs.test.BaseModuleContextSensitiveTest;
import org.springframework.beans.factory.annotation.Autowired;

public class EncounterWithBedPatientAssignmentSaveHandlerTest extends BaseModuleContextSensitiveTest {
	
	@Autowired
	private BedManagementService bedManagementService;
	
	@Before
	public void beforeAllTests() throws Exception {
		executeDataSet("testPatientsDataset.xml");
		executeDataSet("bedManagementDAOComponentTestDataset.xml");
	}
	
	@Test
	public void testBedAssignmentVoidedWhenVisitIsVoided() {
		// voiding a visit should transitively void its encounters
		// which triggers EncounterWithBedPatientAssignmentSaveHandler
		// to void its bed assignments
		
		VisitService visitService = Context.getVisitService();
		Visit visit = visitService.getVisit(1001);
		BedPatientAssignment bpa = bedManagementService
		        .getBedPatientAssignmentByUuid("10011001-1001-1001-1001-100000000001");
		assertThat("bed patient assignment should initially not be void", bpa.getVoided(), is(false));
		
		visit = visitService.voidVisit(visit, "for testing");
		assertThat(visit.getVoided(), is(true));
		
		for (Encounter encounter : visit.getEncounters()) {
			assertThat(encounter.getVoided(), is(true));
		}
		
		BedPatientAssignment updatedBpa = bedManagementService.getBedPatientAssignmentByUuid(bpa.getUuid());
		assertThat("bed patient assignment should be void after voiding visit", updatedBpa.getVoided(), is(true));
		assertThat("a shared bed must remain occupied", bedManagementService.getBedById(12).getStatus(),
		    equalTo(BedStatus.OCCUPIED.toString()));
	}
	
	@Test
	public void testBedAssignmentStartDatetimeDoesNotChangeWhenEncounterTimeChanges() {
		EncounterService encounterService = Context.getEncounterService();
		Encounter encounter = encounterService.getEncounter(1001);
		Date encounterTime = encounter.getEncounterDatetime();
		BedPatientAssignment bpa = bedManagementService
		        .getBedPatientAssignmentByUuid("10011001-1001-1001-1001-100000000001");
		Date originalStart = new Date(bpa.getStartDatetime().getTime());
		
		Date oneSecondAfter = Date.from(encounterTime.toInstant().plus(1, ChronoUnit.SECONDS));
		encounter.setEncounterDatetime(oneSecondAfter);
		encounterService.saveEncounter(encounter);
		
		BedPatientAssignment updatedBpa = bedManagementService.getBedPatientAssignmentByUuid(bpa.getUuid());
		assertThat("encounter edits must not rewrite occupancy", updatedBpa.getStartDatetime().getTime(),
		    equalTo(originalStart.getTime()));
		
		Date oneSecondBefore = Date.from(encounterTime.toInstant().minus(1, ChronoUnit.SECONDS));
		encounter.setEncounterDatetime(oneSecondBefore);
		encounterService.saveEncounter(encounter);
		
		BedPatientAssignment updatedBpa2 = bedManagementService.getBedPatientAssignmentByUuid(bpa.getUuid());
		assertThat("encounter edits must not rewrite occupancy", updatedBpa2.getStartDatetime().getTime(),
		    equalTo(originalStart.getTime()));
	}

	@Test
	public void testVoidingEncounterMakesSoleOccupantBedAvailable() {
		PatientService patientService = Context.getPatientService();
		EncounterService encounterService = Context.getEncounterService();
		Patient patient = patientService.getPatient(5);
		Encounter encounter = encounterService.getEncounter(4);
		bedManagementService.assignPatientToBed(patient, encounter, "14");

		encounterService.voidEncounter(encounter, "entered in error");

		assertThat(bedManagementService.getBedById(14).getStatus(), equalTo(BedStatus.AVAILABLE.toString()));
	}

	@Test
	public void testHandlerVoidsAttachedAssignmentWithoutTransactionalServiceSave() {
		BedManagementService service = mock(BedManagementService.class);
		EncounterWithBedPatientAssignmentSaveHandler handler = new EncounterWithBedPatientAssignmentSaveHandler(service);
		Encounter encounter = new Encounter();
		encounter.setEncounterId(42);
		encounter.setUuid("voided-encounter");
		encounter.setVoided(true);
		Bed bed = new Bed();
		bed.setId(42);
		bed.setStatus(BedStatus.OCCUPIED.toString());
		BedPatientAssignment assignment = new BedPatientAssignment();
		assignment.setBed(bed);
		BedDetails details = new BedDetails();
		details.setBed(bed);
		details.setCurrentAssignments(Collections.singletonList(assignment));
		when(service.getBedPatientAssignmentByEncounter("voided-encounter", true))
		        .thenReturn(Collections.singletonList(assignment));
		when(service.getBedDetailsById("42")).thenReturn(details);
		User user = new User();
		Date voidDate = new Date();

		handler.handle(encounter, user, voidDate, null);

		assertThat(assignment.getVoided(), is(true));
		assertThat(assignment.getDateVoided(), equalTo(voidDate));
		assertThat(assignment.getVoidedBy(), equalTo(user));
		assertThat(assignment.getVoidReason(), equalTo("encounter voided"));
		assertThat(bed.getStatus(), equalTo(BedStatus.AVAILABLE.toString()));
		verify(service, never()).deleteBedPatientAssignment(any(), anyString());
		verify(service, never()).saveBedPatientAssignment(any());
	}
}
