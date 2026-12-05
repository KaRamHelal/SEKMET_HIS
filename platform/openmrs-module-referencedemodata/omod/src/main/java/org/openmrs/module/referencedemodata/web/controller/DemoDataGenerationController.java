package org.openmrs.module.referencedemodata.web.controller;

import java.util.Map;

import org.openmrs.PersonAttribute;
import org.openmrs.api.context.Context;
import org.openmrs.module.referencedemodata.ReferenceDemoDataActivator;
import org.openmrs.module.referencedemodata.ReferenceDemoDataConstants;
import org.openmrs.module.webservices.rest.web.RestConstants;
import org.openmrs.module.webservices.rest.web.v1_0.controller.BaseRestController;
import org.openmrs.scheduler.TaskDefinition;
import org.openmrs.scheduler.tasks.AbstractTask;
import org.openmrs.util.PrivilegeConstants;
import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
import org.springframework.web.bind.annotation.ResponseBody;

@Controller
@RequestMapping(value = "/rest/" + RestConstants.VERSION_1 + "/" + ReferenceDemoDataConstants.REFERENCE_DEMO_DATA_URI)
public class DemoDataGenerationController extends BaseRestController {
	
	private static ReferenceDemoDataActivator referenceDemoDataActivator;
	
	private static final String REFERENCE_DEMO_DATA_TASK_NAME = "Reference demo data generation task";
	
	public static final String NUMBER_OF_DEMO_PATIENTS_PARAMETER = "numberOfDemoPatients";
	
	public static final String CREATE_IF_NOT_EXISTS = "createIfNotExists";

	@RequestMapping(value = ReferenceDemoDataConstants.GENERATE_DEMO_DATA_URI, method = RequestMethod.POST, produces = "application/json")
	@ResponseBody()
	public String generateDemoData(@RequestBody Map<String, Object> body) throws Exception {
		
		String numberOfDemoPatients = body.get(NUMBER_OF_DEMO_PATIENTS_PARAMETER).toString();
		
		try {
			Integer.parseInt(numberOfDemoPatients);
		}
		catch (NumberFormatException e) {
			String errorMsg = String.format("Could not parse '%s' as an integer", numberOfDemoPatients);
			return String.format("{\"error\": \"%s\"}", errorMsg);
		}
		
		int requested = Integer.parseInt(numberOfDemoPatients);
		if (requested != 25) {
			return "{\"error\": \"Egyptian V2 requires exactly 25 Demo Patients\"}";
		}
		long existingDemoPatients = Context.getPatientService().getAllPatients().stream()
				.filter(patient -> {
					PersonAttribute marker = patient.getAttribute(ReferenceDemoDataConstants.DEMO_PATIENT_ATTR);
					return marker != null && Boolean.parseBoolean(marker.getValue());
				}).count();
		if (existingDemoPatients == requested) {
			return String.format("{\"outcome\": \"There already exists Demo Data for %s Demo Patients\"}", requested);
		}
		if (existingDemoPatients != 0) {
			return "{\"error\": \"Partial Egyptian V2 demo cohort must be diagnosed before another seed\"}";
		}
		TaskDefinition taskDef = Context.getSchedulerService().getTaskByName(REFERENCE_DEMO_DATA_TASK_NAME);
		if (taskDef == null) {
			taskDef = new TaskDefinition();
			taskDef.setTaskClass(GenerateDemoDataTask.class.getName());
			taskDef.setStartOnStartup(false);
			taskDef.setStartTime(null); // Executes immediately
			taskDef.setName(REFERENCE_DEMO_DATA_TASK_NAME);
			taskDef.setDescription(REFERENCE_DEMO_DATA_TASK_NAME);
			taskDef.setRepeatInterval(0L); // Executes once
		}
		// The scheduler task owns its count. A startup global property can be
		// cleared before this asynchronous task begins and must not be its input.
		taskDef.setProperty(NUMBER_OF_DEMO_PATIENTS_PARAMETER, Integer.toString(requested));
		Context.getSchedulerService().saveTaskDefinition(taskDef);
		synchronized (DemoDataGenerationController.class) {
			Context.getSchedulerService().scheduleTask(taskDef);
		}
		return String.format("{\"outcome\": \"Generating Demo Data for %s more Demo Patients\"}", requested);
	}
	
	public static class GenerateDemoDataTask extends AbstractTask {
		
		@Override
		public void initialize(TaskDefinition config) {
			super.initialize(config);
		}
		
		@Override
		public void execute() {
			String count = getTaskDefinition().getProperty(NUMBER_OF_DEMO_PATIENTS_PARAMETER);
			DemoDataGenerationController.getReferenceDemoDataActivator().generateFromTask(Integer.parseInt(count));
		}
	}
	
	protected static ReferenceDemoDataActivator getReferenceDemoDataActivator() {
		if (referenceDemoDataActivator == null) {
			referenceDemoDataActivator = new ReferenceDemoDataActivator();
		}
		return referenceDemoDataActivator;
	}

	protected static void setReferenceDemoDataActivator(ReferenceDemoDataActivator referenceDemoDataActivator) {
		DemoDataGenerationController.referenceDemoDataActivator = referenceDemoDataActivator;
	}
}
