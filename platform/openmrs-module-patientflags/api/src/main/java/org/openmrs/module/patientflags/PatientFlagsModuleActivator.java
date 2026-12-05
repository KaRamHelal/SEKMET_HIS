/**
 * The contents of this file are subject to the OpenMRS Public License
 * Version 1.0 (the "License"); you may not use this file except in
 * compliance with the License. You may obtain a copy of the License at
 * http://license.openmrs.org
 *
 * Software distributed under the License is distributed on an "AS IS"
 * basis, WITHOUT WARRANTY OF ANY KIND, either express or implied. See the
 * License for the specific language governing rights and limitations
 * under the License.
 *
 * Copyright (C) OpenMRS, LLC.  All Rights Reserved.
 */
package org.openmrs.module.patientflags;

import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;
import org.openmrs.GlobalProperty;
import org.openmrs.api.context.Context;
import org.openmrs.module.BaseModuleActivator;
import org.openmrs.module.DaemonToken;
import org.openmrs.module.DaemonTokenAware;
import org.openmrs.module.patientflags.task.PatientFlagTask;

/**
 * This class contains the logic that is run every time this module is either started or shutdown
 */
public class PatientFlagsModuleActivator extends BaseModuleActivator implements DaemonTokenAware {

	private Log log = LogFactory.getLog(this.getClass());

	public void started() {
		
		// if no username has been defined, as a default use the username used by the scheduler
		if ((Context.getAdministrationService().getGlobalProperty("patientflags.username")) == null) {
			Context
			        .getAdministrationService()
			        .saveGlobalProperty(
			            new GlobalProperty("patientflags.username", Context.getAdministrationService().getGlobalProperty(
			                "scheduler.username"),
			                    "Username for the OpenMRS user that will evaluate Groovy flags"));
		}
		
		log.info("Starting Patient Flags Module");
	}
	
	public void shutdown() {
		
		log.info("Shutting down Patient Flags Module");
	}

	@Override
	public void setDaemonToken(DaemonToken token) {
		PatientFlagTask.setDaemonToken(token);
	}
}
