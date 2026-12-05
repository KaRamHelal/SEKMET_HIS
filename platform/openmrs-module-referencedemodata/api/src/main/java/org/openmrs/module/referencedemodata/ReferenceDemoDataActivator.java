/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.referencedemodata;

import java.time.LocalDateTime;
import java.util.Collection;
import java.util.HashSet;
import java.util.List;
import java.util.stream.Collectors;

import lombok.extern.slf4j.Slf4j;
import org.openmrs.Encounter;
import org.openmrs.Allergen;
import org.openmrs.AllergenType;
import org.openmrs.Allergies;
import org.openmrs.Allergy;
import org.openmrs.Concept;
import org.openmrs.GlobalProperty;
import org.openmrs.Location;
import org.openmrs.Patient;
import org.openmrs.Person;
import org.openmrs.PersonName;
import org.openmrs.Provider;
import org.openmrs.Relationship;
import org.openmrs.RelationshipType;
import org.openmrs.Role;
import org.openmrs.User;
import org.openmrs.Visit;
import org.openmrs.VisitType;
import org.openmrs.api.AdministrationService;
import org.openmrs.api.PersonService;
import org.openmrs.api.ProviderService;
import org.openmrs.api.UserService;
import org.openmrs.api.context.Context;
import org.openmrs.module.BaseModuleActivator;
import org.openmrs.module.ModuleActivator;
import org.openmrs.module.ModuleFactory;
import org.openmrs.module.appointments.model.Appointment;
import org.openmrs.module.idgen.service.IdentifierSourceService;
import org.openmrs.module.referencedemodata.appointments.DemoAppointmentsGenerator;
import org.openmrs.module.referencedemodata.condition.DemoConditionGenerator;
import org.openmrs.module.referencedemodata.diagnosis.DemoDiagnosisGenerator;
import org.openmrs.module.referencedemodata.obs.DemoObsGenerator;
import org.openmrs.module.referencedemodata.orders.DemoOrderGenerator;
import org.openmrs.module.referencedemodata.patient.DemoPatientGenerator;
import org.openmrs.module.referencedemodata.patient.DemoPersonGenerator;
import org.openmrs.module.referencedemodata.patient.DemoPersonGenerator.Journey;
import org.openmrs.module.referencedemodata.patient.DemoPersonGenerator.Profile;
import org.openmrs.module.referencedemodata.program.DemoProgramGenerator;
import org.openmrs.module.referencedemodata.providers.DemoProviderGenerator;
import org.openmrs.module.referencedemodata.visit.DemoVisitGenerator;
import org.openmrs.util.OpenmrsConstants;
import org.openmrs.util.OpenmrsUtil;
import org.openmrs.util.PrivilegeConstants;

import static org.openmrs.api.context.Context.getVisitService;
import static org.openmrs.module.referencedemodata.Randomizer.randomBetween;
import static org.openmrs.module.referencedemodata.Randomizer.shouldRandomEventOccur;
import static org.openmrs.module.referencedemodata.ReferenceDemoDataUtils.toDate;
import static org.openmrs.module.referencedemodata.ReferenceDemoDataUtils.toLocalDateTime;
import static org.openmrs.util.OpenmrsConstants.GP_CASE_SENSITIVE_DATABASE_STRING_COMPARISON;

/**
 * This is the activator responsible for setting up the demo data, if required. Note that setup will only be done
 * if the `referencedemodata.createDemoPatientsOnNextStartup` setting has a non-zero value.
 */
@Slf4j
public class ReferenceDemoDataActivator extends BaseModuleActivator {
	
	public static final String MODULE_ID = "referencedemodata";
	
	// this property exists for testing and should only have a value during the started() function
	private static IdentifierSourceService iss = null;
	private Integer taskPatientCount = null;

	/** The native scheduler supplies the count without using a startup global property. */
	public synchronized void generateFromTask(int patientCount) {
		if (patientCount <= 0) {
			throw new IllegalArgumentException("Demo patient count must be positive");
		}
		taskPatientCount = patientCount;
		try {
			started();
		}
		finally {
			taskPatientCount = null;
		}
	}
	
	/**
	 * @see ModuleActivator#started()
	 */
	@Override
	public void started() {
		// basic idea: on start-up work out how many patients, if any we should generate
		// if there aren't any, we exit. Otherwise, we ensure some users and providers are set up and then start generating data
		try {
			AdministrationService as = Context.getAdministrationService();

			if (taskPatientCount == null && "false".equalsIgnoreCase(Context.getRuntimeProperties()
					.getProperty(ReferenceDemoDataConstants.CREATE_DEMO_PATIENTS, "true"))) {
				return;
			}

			GlobalProperty gp = taskPatientCount == null
					? as.getGlobalPropertyObject(ReferenceDemoDataConstants.CREATE_DEMO_PATIENTS_ON_NEXT_STARTUP)
					: null;
			if (taskPatientCount == null && (gp == null || gp.getPropertyValue().equals("0"))) {
				return;
			}
			
			int patientCount = taskPatientCount == null ? 0 : taskPatientCount;
			try {
				if (taskPatientCount == null) {
					patientCount = Integer.parseInt(gp.getPropertyValue());
				}
			}
			catch (NumberFormatException e) {
				log.error("Could not parse [{}] as an integer", gp == null ? null : gp.getPropertyValue(), e);
				return;
			}
			
			if (patientCount <= 0) {
				return;
			}
			
			try {
				linkAdminAccountToAProviderIfNecessary();
				setupUsersAndProvidersIfNecessary();
				
				// we temporarily set the database to be case-insensitive
				boolean valueBefore = Context.getAdministrationService().isDatabaseStringComparisonCaseSensitive();
				try {
					Context.getAdministrationService()
							.setGlobalProperty(GP_CASE_SENSITIVE_DATABASE_STRING_COMPARISON, "true");
					
					// attempt to set the log level so that details about the created patients are logged
					OpenmrsUtil.applyLogLevel(ReferenceDemoDataActivator.class.getPackage().toString(),
							OpenmrsConstants.LOG_LEVEL_INFO);
					
					DemoDataConceptCache conceptCache = new DemoDataConceptCache();
					
					List<Integer> createdPatientIds = new DemoPatientGenerator(
							getIdentifierSourceService()).createDemoPatients(patientCount);
					Context.flushSession();
					
					log.info("Created {} patients", createdPatientIds.size());
					
					PersonService personService = Context.getPersonService();
					RelationshipType parentType = personService.getRelationshipTypeByName("Parent/Child");
					if (parentType == null) {
						throw new IllegalStateException("Native Parent/Child relationship type is unavailable");
					}
					for (int index = 0; index < createdPatientIds.size(); index++) {
						Profile profile = DemoPersonGenerator.profile(index);
						if (profile.parentIndex >= 0) {
							Person parent = Context.getPatientService().getPatient(createdPatientIds.get(profile.parentIndex));
							Person child = Context.getPatientService().getPatient(createdPatientIds.get(index));
							personService.saveRelationship(new Relationship(parent, child, parentType));
						}
					}

					DemoProviderGenerator providerGenerator = new DemoProviderGenerator();
					DemoObsGenerator obsGenerator = new DemoObsGenerator(conceptCache);
					DemoOrderGenerator orderGenerator = new DemoOrderGenerator();
					DemoConditionGenerator conditionGenerator = new DemoConditionGenerator();
					DemoDiagnosisGenerator diagnosisGenerator = new DemoDiagnosisGenerator(conceptCache, conditionGenerator);
					DemoVisitGenerator visitGenerator = new DemoVisitGenerator(providerGenerator, obsGenerator,
							orderGenerator, diagnosisGenerator);
					DemoAppointmentsGenerator appointmentsGenerator = new DemoAppointmentsGenerator(providerGenerator);
					for (int index = 0; index < createdPatientIds.size(); index++) {
						Profile profile = DemoPersonGenerator.profile(index);
						Patient patient = Context.getPatientService().getPatient(createdPatientIds.get(index));
						seedProfileAllergies(patient, index);
						int visits = profile.journey == Journey.INPATIENT ? 1
								: profile.journey == Journey.LONGITUDINAL ? 3 : 2;
						for (int visitIndex = 0; visitIndex < visits; visitIndex++) {
							visitGenerator.createProfileVisit(patient, profile, visitIndex, visits);
						}
						if (profile.journey != Journey.INPATIENT) {
							appointmentsGenerator.createProfileAppointment(patient, profile, index);
						}
						Context.flushSession();
						log.info("Created native Egyptian V2 chart profile={} patient_uuid={}", index, patient.getUuid());
					}
					Context.flushSession();
				}
				finally {
					Context.clearSession();
					
					try {
						// Restore the value of Global Property
						Context.getAdministrationService()
								.setGlobalProperty(GP_CASE_SENSITIVE_DATABASE_STRING_COMPARISON,
										String.valueOf(valueBefore));
					}
					catch (Exception ignored) {
					}
				}
			}
			catch (Exception e) {
				log.error("Exception caught while creating demo data", e);
				if (taskPatientCount != null) {
					throw new IllegalStateException("Native demo data generation failed", e);
				}
			}
			finally {
				// don't hold a reference to the IdentifierSourceService
				iss = null;
				
				// Set the global property to zero so that we won't create demo patients next time.
				if (gp != null) {
					gp.setPropertyValue("0");
					as.saveGlobalProperty(gp);
				}
			}
		}
		catch (Exception e) {
			if (taskPatientCount != null) {
				throw new IllegalStateException("Native demo data generation failed", e);
			}
			log.error("Failed to load ReferenceDemoData module due to exception", e);
			ModuleFactory.stopModule(ModuleFactory.getModuleById(MODULE_ID));
		}
	}
	
	private void linkAdminAccountToAProviderIfNecessary() {
		try {
			// If unknown provider isn't yet linked to admin, then do it
			Context.addProxyPrivilege(PrivilegeConstants.GET_PROVIDERS);
			Context.addProxyPrivilege(PrivilegeConstants.GET_PERSONS);
			Context.addProxyPrivilege(PrivilegeConstants.MANAGE_PROVIDERS);
			
			ProviderService ps = Context.getProviderService();
			Person adminPerson = Context.getPersonService().getPerson(1);
			
			Collection<Provider> providersAssociatedWithAdmin = ps.getProvidersByPerson(adminPerson);
			if (providersAssociatedWithAdmin.size() == 0) {
				Provider provider;
				provider = new Provider();
				provider.setIdentifier("admin");
				provider.setPerson(adminPerson);
				ps.saveProvider(provider);
			}
		}
		finally {
			Context.removeProxyPrivilege(PrivilegeConstants.GET_PROVIDERS);
			Context.removeProxyPrivilege(PrivilegeConstants.GET_PERSONS);
			Context.removeProxyPrivilege(PrivilegeConstants.MANAGE_PROVIDERS);
		}
	}
	
	private void setupUsersAndProvidersIfNecessary() {
		UserService userService = Context.getUserService();
		Person clerkPerson = setupPerson(ReferenceDemoDataConstants.CLERK_PERSON_UUID, "M", "محمد", "أحمد", "حسين");
		Role clerkRole = userService.getRole(ReferenceDemoDataConstants.CLERK_ROLE);
		setupUser(ReferenceDemoDataConstants.CLERK_USER_UUID, "clerk", clerkPerson, "Clerk123", clerkRole);
		setupProvider(ReferenceDemoDataConstants.CLERK_PROVIDER_UUID, clerkPerson, "clerk");
		
		Person labPerson = setupPerson(ReferenceDemoDataConstants.LAB_PERSON_UUID, "F", "سارة", "محمود", "علي");
		Role labRole = userService.getRole(ReferenceDemoDataConstants.NURSE_ROLE);
		setupUser(ReferenceDemoDataConstants.LAB_USER_UUID, "technician", labPerson, "Technician123", labRole);
		setupProvider(ReferenceDemoDataConstants.LAB_PROVIDER_UUID, labPerson, "technician");
		
		Person nursePerson = setupPerson(ReferenceDemoDataConstants.NURSE_PERSON_UUID, "F", "منى", "إبراهيم", "حسن");
		Role nurseRole = userService.getRole(ReferenceDemoDataConstants.NURSE_ROLE);
		setupUser(ReferenceDemoDataConstants.NURSE_USER_UUID, "nurse", nursePerson, "Nurse123", nurseRole);
		setupProvider(ReferenceDemoDataConstants.NURSE_PROVIDER_UUID, nursePerson, "nurse");
		
		Person doctorPerson = setupPerson(ReferenceDemoDataConstants.DOCTOR_PERSON_UUID, "M", "خالد", "عبد الرحمن", "منصور");
		Role doctorRole = userService.getRole(ReferenceDemoDataConstants.DOCTOR_ROLE);
		setupUser(ReferenceDemoDataConstants.DOCTOR_USER_UUID, "doctor", doctorPerson, "Doctor123", doctorRole);
		setupProvider(ReferenceDemoDataConstants.DOCTOR_PROVIDER_UUID, doctorPerson, "doctor");
	}
	
	private void seedProfileAllergies(Patient patient, int profileIndex) {
		String conceptUuid = profileIndex == 1 ? "162297AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
				: profileIndex == 7 ? "162172AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
				: profileIndex == 14 ? "71617AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" : null;
		Allergies allergies = new Allergies();
		if (conceptUuid == null) {
			allergies.confirmNoKnownAllergies();
		} else {
			Concept concept = Context.getConceptService().getConceptByUuid(conceptUuid);
			if (concept == null) {
				throw new IllegalStateException("Native synthetic allergy concept is unavailable");
			}
			AllergenType type = profileIndex == 7 ? AllergenType.FOOD : AllergenType.DRUG;
			allergies.add(new Allergy(patient, new Allergen(type, concept, null), null,
					"حساسية موثقة في السجل التجريبي", null));
		}
		Context.getPatientService().setAllergies(patient, allergies);
	}

	private void setupProvider(String uuid, Person person, String identifier) {
		ProviderService providerService = Context.getProviderService();
		Provider provider = providerService.getProviderByIdentifier(identifier);
		if (provider == null) {
			provider = new Provider();
			provider.setUuid(uuid);
		}
		
		provider.setPerson(person);
		provider.setName(person.getPersonName().toString());
		provider.setIdentifier(identifier);
		
		providerService.saveProvider(provider);
	}
	
	private void setupUser(String uuid, String username, Person person, String password, Role... roles) {
		UserService userService = Context.getUserService();
		
		User user = userService.getUserByUuid(uuid);
		if (user == null) {
			user = new User();
			user.setUuid(uuid);
			user.setRoles(new HashSet<>());
		}
		
		user.setUsername(username);
		user.setPerson(person);
		
		user.getRoles().clear();
		for (Role role : roles) {
			// we try to grant some module-defined roles without first verifying those modules/roles exist.
			if (role != null) {
				user.addRole(role);
			}
		}
		
		if (user.getId() == null) {
			userService.createUser(user, password);
		} else {
			userService.saveUser(user);
			userService.changePassword(user, null, password);
		}
	}
	
	private Person setupPerson(String uuid, String gender, String givenName, String middleName, String familyName) {
		PersonService personService = Context.getPersonService();
		
		Person person = personService.getPersonByUuid(uuid);
		if (person == null) {
			person = new Person();
			person.setUuid(uuid);
		}
		
		person.setGender(gender);
		
		PersonName name = person.getPersonName();
		if (name == null) {
			name = new PersonName();
			person.addName(name);
		}
		name.setGivenName(givenName);
		name.setMiddleName(middleName);
		name.setFamilyName(familyName);
		
		return person;
	}
	
	private IdentifierSourceService getIdentifierSourceService() {
		if (iss == null) {
			iss = Context.getService(IdentifierSourceService.class);
		}
		
		return iss;
	}
	
	protected static void setIdentifierSourceService(IdentifierSourceService iss) {
		ReferenceDemoDataActivator.iss = iss;
	}
}
