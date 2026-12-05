/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.referencedemodata.patient;

import java.util.ArrayList;
import java.util.Date;
import java.util.List;

import lombok.extern.slf4j.Slf4j;
import org.openmrs.Location;
import org.openmrs.Patient;
import org.openmrs.PatientIdentifier;
import org.openmrs.PatientIdentifierType;
import org.openmrs.PersonAttribute;
import org.openmrs.PersonAttributeType;
import org.openmrs.api.APIException;
import org.openmrs.api.PatientService;
import org.openmrs.api.PersonService;
import org.openmrs.api.context.Context;
import org.openmrs.module.idgen.service.IdentifierSourceService;
import org.openmrs.module.referencedemodata.SekmetHospitalLocations;
import org.openmrs.module.referencedemodata.patient.DemoPersonGenerator.Profile;

import static org.openmrs.module.referencedemodata.ReferenceDemoDataConstants.OPENMRS_ID_NAME;
import static org.openmrs.module.referencedemodata.ReferenceDemoDataConstants.DEMO_PATIENT_ATTR;
import static org.openmrs.module.referencedemodata.patient.DemoPersonGenerator.populatePerson;

@Slf4j
public class DemoPatientGenerator {
	
	private final IdentifierSourceService iss;
	
	public DemoPatientGenerator(IdentifierSourceService iss) {
		this.iss = iss;
	}
	
	/**
	 * Main entry point to create patients. Creates the specified number of patients and returns a list of database IDs for
	 * those patients.
	 *
	 * @param patientCount number of patients to create
	 * @return a list of the primary keys for each patient created
	 */
	public List<Integer> createDemoPatients(int patientCount) {
		if (patientCount != DemoPersonGenerator.profileCount()) {
			throw new APIException("Egyptian V2 requires exactly " + DemoPersonGenerator.profileCount() + " patients");
		}
		List<Integer> patientIds = new ArrayList<>(patientCount);
		
		PatientService ps = Context.getPatientService();
		PersonService personService = Context.getPersonService();
		// Root locations are the wrong question. This hospital's wards are nested
		// under Inpatient Services and were never candidates, while fifty imported
		// Site rows were, so every demo patient landed outside the hospital.
		Location registrationLocation = SekmetHospitalLocations.outpatientLocation();
		if (!"44c3efb0-2583-4c80-a79e-1f756a03c0a1".equals(registrationLocation.getUuid())) {
			throw new APIException("The native general Outpatient Clinic is not the active queue location");
		}
		PatientIdentifierType patientIdentifierType = ps.getPatientIdentifierTypeByName(OPENMRS_ID_NAME);
		
		PersonAttributeType personAttributeType = personService.getPersonAttributeTypeByName(DEMO_PATIENT_ATTR);
		if (personAttributeType == null) {
			personAttributeType = new PersonAttributeType();
			personAttributeType.setName(DEMO_PATIENT_ATTR);
			personAttributeType.setFormat("java.lang.Boolean");
			personAttributeType.setSearchable(true);
			personAttributeType = personService.savePersonAttributeType(personAttributeType);
		}
		if (patientIdentifierType == null) {
			throw new APIException("Could not find identifier type " + OPENMRS_ID_NAME);
		}
		
		for (int i = 0; i < patientCount; i++) {
			Patient patient = createDemoPatient(ps, patientIdentifierType, registrationLocation, personAttributeType,
					DemoPersonGenerator.profile(i));
			log.info("created demo patient: {} {} {} age: {}",
					new Object[] { patient.getPatientIdentifier(), patient.getGivenName(), patient.getFamilyName(),
							patient.getAge() });
			patientIds.add(patient.getId());
		}
		
		return patientIds;
	}
	
	private Patient createDemoPatient(PatientService ps, PatientIdentifierType patientIdentifierType, Location location,
			PersonAttributeType personAttributeType, Profile profile) {
		Patient patient = new Patient();
		
		populatePerson(patient, profile);

		PatientIdentifier patientIdentifier = new PatientIdentifier();
		patientIdentifier.setIdentifier(iss.generateIdentifier(patientIdentifierType, "DemoData"));
		patientIdentifier.setIdentifierType(patientIdentifierType);
		patientIdentifier.setDateCreated(new Date());
		patientIdentifier.setLocation(location);
		patient.addIdentifier(patientIdentifier);

		PersonAttribute personAttribute = new PersonAttribute();
		personAttribute.setAttributeType(personAttributeType);
		personAttribute.setValue("true");
		patient.addAttribute(personAttribute);

		patient = ps.savePatient(patient);
		return patient;
	}
}
