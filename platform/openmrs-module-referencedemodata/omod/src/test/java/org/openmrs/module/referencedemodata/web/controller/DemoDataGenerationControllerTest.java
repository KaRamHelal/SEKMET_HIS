package org.openmrs.module.referencedemodata.web.controller;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.mockito.Mockito.doNothing;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.ArgumentMatchers.anyInt;

import java.util.concurrent.TimeUnit;

import org.junit.Before;
import org.junit.Test;
import org.openmrs.Patient;
import org.openmrs.PersonAttribute;
import org.openmrs.PersonAttributeType;
import org.openmrs.api.context.Context;
import org.openmrs.module.referencedemodata.ReferenceDemoDataActivator;
import org.openmrs.module.referencedemodata.ReferenceDemoDataConstants;
import org.openmrs.module.referencedemodata.web.controller.DemoDataGenerationController;
import org.openmrs.module.webservices.rest.SimpleObject;
import org.openmrs.module.webservices.rest.web.v1_0.controller.MainResourceControllerTest;

public class DemoDataGenerationControllerTest extends MainResourceControllerTest {
	
	private ReferenceDemoDataActivator referenceDemoDataActivatorMock;

	@Override
	public String getURI() {
		return ReferenceDemoDataConstants.REFERENCE_DEMO_DATA_URI;
	}

	@Override
	public String getUuid() {
		return "";
	}
	
	@Override
	public long getAllCount() {
		return 0;
	}
	
	@Before
	public void setup() throws Exception {
		referenceDemoDataActivatorMock = mock(ReferenceDemoDataActivator.class);
		doNothing().when(referenceDemoDataActivatorMock).generateFromTask(anyInt());
		DemoDataGenerationController.setReferenceDemoDataActivator(referenceDemoDataActivatorMock);
	}
	
	@Override
	@Test
	public void shouldGetAll() {
	}
	
	@Override
	@Test
	public void shouldGetDefaultByUuid() {
	}
	
	@Override
	@Test
	public void shouldGetRefByUuid() {
	}
	
	@Override
	@Test
	public void shouldGetFullByUuid() {
	}
	
	@Test
	public void generateDemoData_shouldCreate25DemoPatientsDespiteExistingNonDemoPatients() throws Exception {
		// Replay
		SimpleObject result = deserialize(handle(newPostRequest(getURI() + "/" + ReferenceDemoDataConstants.GENERATE_DEMO_DATA_URI, "{\"" + DemoDataGenerationController.NUMBER_OF_DEMO_PATIENTS_PARAMETER + "\" : 25, \"" + DemoDataGenerationController.CREATE_IF_NOT_EXISTS + "\" : true }")));
		
		// Verify
		TimeUnit.SECONDS.sleep(5);
		verify(referenceDemoDataActivatorMock).generateFromTask(25);
		assertEquals("Generating Demo Data for 25 more Demo Patients", result.get("outcome"));
	}
	
	@Test
	public void generateDemoData_shouldRefusePartialDemoCohort() throws Exception {
		PersonAttributeType type = Context.getPersonService()
				.getPersonAttributeTypeByName(ReferenceDemoDataConstants.DEMO_PATIENT_ATTR);
		if (type == null) {
			type = new PersonAttributeType();
			type.setName(ReferenceDemoDataConstants.DEMO_PATIENT_ATTR);
			type.setFormat("java.lang.Boolean");
			type = Context.getPersonService().savePersonAttributeType(type);
		}
		Patient existing = Context.getPatientService().getAllPatients().get(0);
		PersonAttribute marker = new PersonAttribute();
		marker.setAttributeType(type);
		marker.setValue("true");
		existing.addAttribute(marker);
		Context.getPatientService().savePatient(existing);
		
		// Replay
		SimpleObject result = deserialize(handle(newPostRequest(getURI() + "/" + ReferenceDemoDataConstants.GENERATE_DEMO_DATA_URI, "{\"" + DemoDataGenerationController.NUMBER_OF_DEMO_PATIENTS_PARAMETER + "\" : 25, \"" + DemoDataGenerationController.CREATE_IF_NOT_EXISTS + "\" : true }")));
		
		// Verify
		verify(referenceDemoDataActivatorMock, never()).generateFromTask(anyInt());
		assertEquals("Partial Egyptian V2 demo cohort must be diagnosed before another seed", result.get("error"));
	}
	
	@Test
	public void generateDemoData_shouldNotRespondWithErrorGivenNumberOfDemoPatientsAttributeIsNonNumeric() throws Exception {
		// Setup
		assertFalse(false);
		
		// Replay
		SimpleObject result = deserialize(handle(newPostRequest(getURI() + "/" + ReferenceDemoDataConstants.GENERATE_DEMO_DATA_URI, "{\"" + DemoDataGenerationController.NUMBER_OF_DEMO_PATIENTS_PARAMETER + "\" : \"4e\", \"" + DemoDataGenerationController.CREATE_IF_NOT_EXISTS + "\" : true }")));
		
		// Verify
		TimeUnit.SECONDS.sleep(5);
		verify(referenceDemoDataActivatorMock, never()).started();
		assertEquals("Could not parse '4e' as an integer", result.get("error"));
	}
	
	@Test
	public void generateDemoData_shouldCreateExactNumberOfPatientsFromProvidedNumberOfDemoPatientsAttribute() throws Exception {
		// Setup
		assertFalse(false);
		// Replay
		SimpleObject result = deserialize(handle(newPostRequest(getURI() + "/" + ReferenceDemoDataConstants.GENERATE_DEMO_DATA_URI, "{\"" + DemoDataGenerationController.NUMBER_OF_DEMO_PATIENTS_PARAMETER + "\" : 25, \"" + DemoDataGenerationController.CREATE_IF_NOT_EXISTS + "\" : false }")));
		
		// Verify
		TimeUnit.SECONDS.sleep(5);
		verify(referenceDemoDataActivatorMock).generateFromTask(25);
		assertEquals("Generating Demo Data for 25 more Demo Patients", result.get("outcome"));
	}
	
}
