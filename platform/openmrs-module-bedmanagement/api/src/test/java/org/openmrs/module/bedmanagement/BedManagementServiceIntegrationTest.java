package org.openmrs.module.bedmanagement;

import org.junit.Assert;
import org.junit.Before;
import org.junit.Test;
import org.openmrs.Encounter;
import org.openmrs.Location;
import org.openmrs.Patient;
import org.openmrs.api.EncounterService;
import org.openmrs.api.LocationService;
import org.openmrs.api.PatientService;
import org.openmrs.api.context.Context;
import org.openmrs.module.bedmanagement.service.BedManagementService;
import org.openmrs.test.BaseModuleContextSensitiveTest;
import org.springframework.beans.factory.annotation.Autowired;

import java.lang.reflect.Method;
import java.util.Date;
import java.util.List;

import static org.hamcrest.CoreMatchers.is;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertThat;

public class BedManagementServiceIntegrationTest extends BaseModuleContextSensitiveTest {
	
	@Autowired
	private BedManagementService bedManagementService;
	
	private int bedIdFromDataSetup = 11;
	
	@Before
	public void beforeAllTests() throws Exception {
		executeDataSet("testPatientsDataset.xml");
		executeDataSet("bedManagementDAOComponentTestDataset.xml");
	}
	
	@Test
	public void getAllLocationsBy_gets_locations_for_a_tag() {
		List<AdmissionLocation> admissionLocationList = bedManagementService.getAdmissionLocations();
		assertThat(admissionLocationList.size(), is(3));
		
		AdmissionLocation cardioWard = getWard(admissionLocationList, "Cardio ward on first floor");
		Assert.assertEquals(10, cardioWard.getTotalBeds());
		Assert.assertEquals(1, cardioWard.getOccupiedBeds());
		
		AdmissionLocation orthoWard = getWard(admissionLocationList, "Orthopaedic ward");
		Assert.assertEquals(6, orthoWard.getTotalBeds());
		Assert.assertEquals(2, orthoWard.getOccupiedBeds());
	}
	
	@Test
	public void getBedsForWard_gets_all_bed_layouts_for_ward() {
		LocationService locationService = Context.getLocationService();
		
		Location ward = locationService.getLocationByUuid("19e023e8-20ee-4237-ade6-9e68f897b7a9");
		AdmissionLocation admissionLocation = bedManagementService.getAdmissionLocationByLocation(ward);
		
		assertEquals(6, admissionLocation.getBedLayouts().size());
		assertEquals("Physical Location for Orthopaedic ward", admissionLocation.getBedLayouts().get(0).getLocation());
	}
	
	private AdmissionLocation getWard(List<AdmissionLocation> admissionLocationList, String wardName) {
		for (AdmissionLocation admissionLocation : admissionLocationList) {
			if (admissionLocation.getWard().getName().equals(wardName))
				return admissionLocation;
		}
		return null;
	}
	
	@Test
	public void shouldReturnBedAssignmentDetailsByPatient() {
		PatientService patientService = Context.getPatientService();
		Patient patient = patientService.getPatient(3);
		
		LocationService locationService = Context.getLocationService();
		Location ward = locationService.getLocation(123452);
		String bedNumFromDataSetup = "307-a";
		
		BedDetails bedDetails = bedManagementService.getBedAssignmentDetailsByPatient(patient);
		assertEquals(ward.getId(), bedDetails.getPhysicalLocation().getId());
		assertEquals(bedIdFromDataSetup, bedDetails.getBedId());
		assertEquals(bedNumFromDataSetup, bedDetails.getBedNumber());
		assertNotNull("The assigned bed must retain its complete BedType", bedDetails.getBedType());
		
	}
	
	@Test
	public void shouldReturnEmptyBedAssignmentDetailsForNewPatient() {
		PatientService patientService = Context.getPatientService();
		Patient patient = patientService.getPatient(5);
		BedDetails bedDetails = bedManagementService.getBedAssignmentDetailsByPatient(patient);
		assertEquals(null, bedDetails);
	}
	
	@Test
	public void shouldGetBedDetailsById() {
		int deluxeBedId = 1;
		BedDetails details = bedManagementService.getBedDetailsById(String.valueOf(deluxeBedId));
		assertNotNull(details);
		assertNotNull(details.getPatients());
		assertNotNull(details.getCurrentAssignments());
		assertEquals("deluxe", details.getBedType().getName());
	}
	
	@Test
	public void shouldAssignUnassignExistingPatientFromBed() throws Exception {
		int bedId = 9;
		PatientService patientService = Context.getPatientService();
		Patient patient = patientService.getPatient(3);
		
		EncounterService encounterService = Context.getEncounterService();
		List<Encounter> encountersByPatient = encounterService.getEncountersByPatient(patient);
		
		BedDetails bedDetails = bedManagementService.getBedAssignmentDetailsByPatient(patient);
		assertNotNull(bedDetails);
		Assert.assertEquals(11, bedDetails.getBedId());
		
		Date beforeTransfer = new Date();
		BedDetails assigned = bedManagementService.assignPatientToBed(patient, encountersByPatient.get(0),
		    String.valueOf(bedId));
		Date afterTransfer = new Date();
		
		bedDetails = bedManagementService.getBedAssignmentDetailsByPatient(patient);
		assertEquals(bedId, bedDetails.getBedId());
		assertNotNull(assigned.getLastAssignment());
		assertEquals("Transfer must close and open at one server instant", assigned.getLastAssignment().getEndDatetime(),
		    assigned.getCurrentAssignments().get(0).getStartDatetime());
		// The database keeps whole seconds, so the lower bound is the second the call began in.
		assertThat(assigned.getCurrentAssignments().get(0).getStartDatetime().before(wholeSecond(beforeTransfer)), is(false));
		assertThat(assigned.getCurrentAssignments().get(0).getStartDatetime().after(afterTransfer), is(false));
	}
	
	@Test
	public void shouldUnAssingPatientFromBed() throws Exception {
		PatientService patientService = Context.getPatientService();
		Patient patient = patientService.getPatient(4);
		BedDetails bedDetails = bedManagementService.getBedAssignmentDetailsByPatient(patient);
		assertEquals(Integer.valueOf(12), bedDetails.getBed().getId());
		String bedTypeUuid = bedManagementService.getBedById(12).getBedType().getUuid();
		BedDetails unAssignedBed = bedManagementService.unAssignPatientFromBed(patient);
		assertEquals(Integer.valueOf(12), unAssignedBed.getBed().getId());
		assertEquals("Unassignment must not erase the bed type", bedTypeUuid,
		    bedManagementService.getBedById(12).getBedType().getUuid());
		bedDetails = bedManagementService.getBedAssignmentDetailsByPatient(patient);
		assertNull(bedDetails);
	}
	
	@Test
	public void shouldAssignPatientToBed() throws Exception {
		PatientService patientService = Context.getPatientService();
		Patient patient = patientService.getPatient(5);
		BedDetails bedDetails = bedManagementService.getBedAssignmentDetailsByPatient(patient);
		assertNull(bedDetails);
		EncounterService encounterService = Context.getEncounterService();
		List<Encounter> encountersByPatient = encounterService.getEncountersByPatient(patient);
		Date beforeAssignment = new Date();
		bedManagementService.assignPatientToBed(patient, encountersByPatient.get(0), "10");
		Date afterAssignment = new Date();
		BedDetails assigned = bedManagementService.getBedAssignmentDetailsByPatient(patient);
		assertNotNull(assigned);
		assertNotNull(assigned.getCurrentAssignments());
		assertNull(assigned.getLastAssignment());
		assertThat(assigned.getCurrentAssignments().get(0).getStartDatetime().before(wholeSecond(beforeAssignment)),
		    is(false));
		assertThat(assigned.getCurrentAssignments().get(0).getStartDatetime().after(afterAssignment), is(false));
		assertEquals(Integer.valueOf(0), property(assigned.getCurrentAssignments().get(0), "getRevision"));
		assertEquals(assigned.getBed().getUuid(),
		    property(assigned.getCurrentAssignments().get(0), "getBedUuidSnapshot"));
		assertEquals(assigned.getBedType().getUuid(),
		    property(assigned.getCurrentAssignments().get(0), "getBedTypeUuidSnapshot"));
		assertEquals(assigned.getPhysicalLocation().getUuid(),
		    property(assigned.getCurrentAssignments().get(0), "getWardLocationUuidSnapshot"));
		assertNull(property(assigned.getCurrentAssignments().get(0), "getRoomLocationUuidSnapshot"));
	}

	private Object property(Object target, String getter) throws Exception {
		Method method = target.getClass().getMethod(getter);
		return method.invoke(target);
	}

	private static Date wholeSecond(Date value) {
		return new Date(value.getTime() / 1000 * 1000);
	}
}
