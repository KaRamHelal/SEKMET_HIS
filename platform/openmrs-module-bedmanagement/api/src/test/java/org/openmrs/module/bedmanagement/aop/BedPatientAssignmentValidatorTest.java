package org.openmrs.module.bedmanagement.aop;

import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertThrows;

import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.time.temporal.ChronoUnit;
import java.util.Date;

import org.junit.Before;
import org.junit.Test;
import org.openmrs.Patient;
import org.openmrs.Visit;
import org.openmrs.api.APIException;
import org.openmrs.api.ValidationException;
import org.openmrs.api.VisitService;
import org.openmrs.api.context.Context;
import org.openmrs.module.bedmanagement.entity.Bed;
import org.openmrs.module.bedmanagement.entity.BedPatientAssignment;
import org.openmrs.module.bedmanagement.service.BedManagementService;
import org.openmrs.test.BaseModuleContextSensitiveTest;
import org.springframework.beans.factory.annotation.Autowired;

public class BedPatientAssignmentValidatorTest extends BaseModuleContextSensitiveTest {
	
	@Autowired
	private BedManagementService bedManagementService;
	
	@Before
	public void beforeAllTests() throws Exception {
		executeDataSet("testPatientsDataset.xml");
		executeDataSet("bedManagementDAOComponentTestDataset.xml");
	}
	
	@Test
	public void testExceptionThrownWhenBedAssignmentEndtimeBeforeStarttime() {
		BedPatientAssignment bpa = bedManagementService
		        .getBedPatientAssignmentByUuid("10011001-1001-1001-1001-100000000001");
		
		assertThrows(ValidationException.class, () -> {
			Date startTime = bpa.getStartDatetime();
			Date oneSecondBeforeStartTime = Date.from(startTime.toInstant().minus(1, ChronoUnit.SECONDS));
			bpa.setEndDatetime(oneSecondBeforeStartTime);
			bedManagementService.saveBedPatientAssignment(bpa);
		});
	}
	
	@Test
	public void testExceptionThrownWhenBedAssignmentEndtimeAfterVisitStopTime() {
		VisitService visitService = Context.getVisitService();
		Visit visit = visitService.getVisit(1001);
		BedPatientAssignment bpa = bedManagementService
		        .getBedPatientAssignmentByUuid("10011001-1001-1001-1001-100000000001");
		
		assertThrows(ValidationException.class, () -> {
			Date now = new Date();
			visitService.endVisit(visit, now);
			Date oneSecondAfter = Date.from(now.toInstant().plus(1, ChronoUnit.SECONDS));
			bpa.setEndDatetime(oneSecondAfter);
			bedManagementService.saveBedPatientAssignment(bpa);
		});
	}
	
	@Test
	public void testExceptionThrownWhenMultipleActiveBedsAssignedToPatient() {
		BedPatientAssignment bpa = bedManagementService
		        .getBedPatientAssignmentByUuid("10011001-1001-1001-1001-100000000001");
		Patient patient = bpa.getPatient();
		Bed bed = bedManagementService.getBedById(13);
		assertNull(bpa.getEndDatetime());
		
		assertThrows(ValidationException.class, () -> {
			BedPatientAssignment bpa2 = new BedPatientAssignment();
			bpa2.setPatient(patient);
			bpa2.setStartDatetime(new Date());
			bpa2.setEncounter(bpa.getEncounter());
			bpa2.setBed(bed);
			bedManagementService.saveBedPatientAssignment(bpa2);
		});
	}
	
	@Test
	public void testExceptionNotThrownWhenSavingEndedBedsAssignment() {
		BedPatientAssignment bpa = bedManagementService
		        .getBedPatientAssignmentByUuid("10011001-1001-1001-1001-100000000001");
		Patient patient = bpa.getPatient();
		Bed bed = bedManagementService.getBedById(13);
		bedManagementService.saveBedPatientAssignment(bpa);
		
		// No exception should be thrown when saving another bed assignment with
		// endDatetime set
		// this usually happens when merging patients
		BedPatientAssignment bpa2 = new BedPatientAssignment();
		bpa2.setPatient(patient);
		bpa2.setStartDatetime(new Date());
		bpa2.setEncounter(bpa.getEncounter());
		bpa2.setBed(bed);
		bpa2.setEndDatetime(new Date());
		bedManagementService.saveBedPatientAssignment(bpa2);
	}

	@Test
	public void testCorrectionRejectsOverlapWithAdjacentVisitInterval() {
		BedPatientAssignment bpa = bedManagementService
		        .getBedPatientAssignmentByUuid("10011001-1001-1001-1001-100000000001");
		createHistoricalAssignment(bpa);
		Date overlappingStart = new Date(1406851200000L); // 2014-08-01T00:00:00Z

		assertThrows(APIException.class,
		    () -> correct(bpa.getUuid(), overlappingStart, bpa.getEndDatetime(), "Correct admission time"));
	}

	@Test
	public void testCorrectionRejectsNegativeDuration() {
		BedPatientAssignment bpa = bedManagementService
		        .getBedPatientAssignmentByUuid("10011001-1001-1001-1001-100000000001");
		Date end = bpa.getStartDatetime();
		Date start = Date.from(end.toInstant().plus(1, ChronoUnit.SECONDS));

		assertThrows(APIException.class, () -> correct(bpa.getUuid(), start, end, "Correct discharge time"));
	}

	@Test
	public void testCorrectionRejectsBlankReason() {
		BedPatientAssignment bpa = bedManagementService
		        .getBedPatientAssignmentByUuid("10011001-1001-1001-1001-100000000001");

		assertThrows(APIException.class,
		    () -> correct(bpa.getUuid(), bpa.getStartDatetime(), bpa.getEndDatetime(), "  "));
	}

	@Test
	public void testCorrectionCannotReopenClosedInterval() {
		BedPatientAssignment active = bedManagementService
		        .getBedPatientAssignmentByUuid("10011001-1001-1001-1001-100000000001");
		BedPatientAssignment bpa = createHistoricalAssignment(active);

		assertThrows(APIException.class,
		    () -> correct(bpa.getUuid(), bpa.getStartDatetime(), null, "Incorrect discharge"));
	}

	private BedPatientAssignment createHistoricalAssignment(BedPatientAssignment active) {
		BedPatientAssignment historical = new BedPatientAssignment();
		historical.setPatient(active.getPatient());
		historical.setEncounter(active.getEncounter());
		historical.setBed(bedManagementService.getBedById(13));
		historical.setStartDatetime(new Date(1388534400000L)); // 2014-01-01T00:00:00Z
		historical.setEndDatetime(new Date(1409529600000L)); // 2014-09-01T00:00:00Z
		return bedManagementService.saveBedPatientAssignment(historical);
	}

	private BedPatientAssignment correct(String uuid, Date start, Date end, String reason) {
		try {
			Method method = bedManagementService.getClass().getMethod("correctBedPatientAssignment", String.class,
			    Date.class, Date.class, String.class);
			return (BedPatientAssignment) method.invoke(bedManagementService, uuid, start, end, reason);
		}
		catch (InvocationTargetException exception) {
			Throwable cause = exception.getCause();
			if (cause instanceof RuntimeException) {
				throw (RuntimeException) cause;
			}
			throw new AssertionError(cause);
		}
		catch (ReflectiveOperationException exception) {
			throw new AssertionError("The reasoned correction operation is missing", exception);
		}
	}
}
