package org.openmrs.module.bedmanagement.rest.resource;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertThrows;
import static org.junit.Assert.assertTrue;

import org.junit.Before;
import org.junit.Test;
import org.openmrs.api.context.Context;
import org.openmrs.module.bedmanagement.BedDetails;
import org.openmrs.module.bedmanagement.service.BedManagementService;
import org.openmrs.module.webservices.rest.SimpleObject;
import org.openmrs.module.webservices.rest.web.response.IllegalRequestException;
import org.openmrs.module.webservices.rest.web.response.ResourceDoesNotSupportOperationException;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.web.bind.annotation.RequestMethod;

public class BedPatientAssignmentResourceTest extends MainResourceControllerTest {

	@Autowired
	private BedManagementService bedManagementService;

	private String assignmentUuid;

	@Before
	public void init() throws Exception {
		executeDataSet("bedManagementDAOComponentTestDataset.xml");
		bedManagementService.assignPatientToBed(Context.getPatientService().getPatient(5),
		    Context.getEncounterService().getEncounter(4), "14");
		BedDetails assigned = bedManagementService.getBedAssignmentDetailsByPatient(Context.getPatientService().getPatient(5));
		assignmentUuid = assigned.getCurrentAssignments().get(0).getUuid();
	}

	@Override
	public String getURI() {
		return "bedPatientAssignment";
	}

	@Override
	public String getUuid() {
		return assignmentUuid;
	}

	@Override
	public long getAllCount() {
		return 0;
	}

	@Test
	public void shouldExposeCanonicalOccupancyState() throws Exception {
		MockHttpServletRequest request = request(RequestMethod.GET, getURI() + "/" + getUuid());
		request.addParameter("v", "full");

		SimpleObject assignment = deserialize(handle(request));

		assertEquals(Integer.valueOf(0), assignment.get("revision"));
		assertEquals("bb136b45-d225-11e4-9c67-080027b662ec", assignment.get("bedUuidSnapshot"));
		assertEquals("6f9fb341-0fd5-11e8-adb7-080027b38972", assignment.get("bedTypeUuidSnapshot"));
		assertEquals("98bc9b32-9d1a-11e2-8137-0800271c1b56", assignment.get("wardLocationUuidSnapshot"));
		assertNull(assignment.get("roomLocationUuidSnapshot"));
		assertEquals(Boolean.FALSE, assignment.get("voided"));
		assertTrue(assignment.containsKey("changedBy"));
		assertTrue(assignment.containsKey("dateChanged"));
	}

	@Test
	public void shouldCorrectIntervalThroughNativePostUpdate() throws Exception {
		SimpleObject correction = correction("2008-08-19T14:09:05.000+0000", null, "Correct admission time");

		SimpleObject assignment = deserialize(handle(newPostRequest(getURI() + "/" + getUuid(), correction)));

		assertTrue(((String) assignment.get("startDatetime")).startsWith("2008-08-19T14:09:05.000"));
		assertNull(assignment.get("endDatetime"));
		assertEquals("bb136b45-d225-11e4-9c67-080027b662ec", assignment.get("bedUuidSnapshot"));
		// The optimistic revision advances when the correction is flushed; the test transaction never commits
		Context.flushSession();
		assertEquals(Integer.valueOf(1), bedManagementService.getBedPatientAssignmentByUuid(getUuid()).getRevision());
	}

	@Test
	public void shouldRequireCompleteCorrectionPayload() {
		SimpleObject missingStart = correction(null, null, "Correct admission time");
		missingStart.remove("startDatetime");
		SimpleObject missingEnd = correction("2008-08-19T14:09:05.000+0000", null, "Correct admission time");
		missingEnd.remove("endDatetime");
		SimpleObject missingReason = correction("2008-08-19T14:09:05.000+0000", null, "Correct admission time");
		missingReason.remove("correctionReason");

		assertThrows(IllegalRequestException.class,
		    () -> handle(newPostRequest(getURI() + "/" + getUuid(), missingStart)));
		assertThrows(IllegalRequestException.class,
		    () -> handle(newPostRequest(getURI() + "/" + getUuid(), missingEnd)));
		assertThrows(IllegalRequestException.class,
		    () -> handle(newPostRequest(getURI() + "/" + getUuid(), missingReason)));
	}

	@Test
	public void shouldRejectBlankCorrectionReason() {
		SimpleObject correction = correction("2008-08-19T14:09:05.000+0000", null, "  ");

		assertThrows(IllegalRequestException.class,
		    () -> handle(newPostRequest(getURI() + "/" + getUuid(), correction)));
	}

	@Test
	public void shouldKeepCreateAndDeleteUnsupported() {
		assertThrows(ResourceDoesNotSupportOperationException.class,
		    () -> handle(newPostRequest(getURI(), new SimpleObject())));
		assertThrows(ResourceDoesNotSupportOperationException.class,
		    () -> handle(request(RequestMethod.DELETE, getURI() + "/" + getUuid())));
	}

	private SimpleObject correction(String startDatetime, String endDatetime, String reason) {
		SimpleObject correction = new SimpleObject();
		correction.put("startDatetime", startDatetime);
		correction.put("endDatetime", endDatetime);
		correction.put("correctionReason", reason);
		return correction;
	}
}
