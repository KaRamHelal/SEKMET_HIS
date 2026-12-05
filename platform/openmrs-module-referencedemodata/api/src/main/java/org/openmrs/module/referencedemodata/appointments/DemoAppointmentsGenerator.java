/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.referencedemodata.appointments;

import java.time.LocalDateTime;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

import org.openmrs.Patient;
import org.openmrs.Location;
import org.openmrs.api.APIException;
import org.openmrs.api.context.Context;
import org.openmrs.module.appointments.constants.PrivilegeConstants;
import org.openmrs.module.appointments.model.Appointment;
import org.openmrs.module.appointments.model.AppointmentKind;
import org.openmrs.module.appointments.model.AppointmentProvider;
import org.openmrs.module.appointments.model.AppointmentProviderResponse;
import org.openmrs.module.appointments.model.AppointmentServiceDefinition;
import org.openmrs.module.appointments.service.AppointmentServiceDefinitionService;
import org.openmrs.module.appointments.service.AppointmentsService;
import org.openmrs.module.referencedemodata.providers.DemoProviderGenerator;
import org.openmrs.module.referencedemodata.SekmetHospitalLocations;
import org.openmrs.module.referencedemodata.patient.DemoPersonGenerator.Journey;
import org.openmrs.module.referencedemodata.patient.DemoPersonGenerator.Profile;

import static org.openmrs.module.referencedemodata.ReferenceDemoDataUtils.toDate;

public class DemoAppointmentsGenerator {
	
	private final DemoProviderGenerator providerGenerator;
	
	private AppointmentsService appointmentsService = null;
	
	private AppointmentServiceDefinitionService appointmentServiceDefinitionService = null;
	
	private List<AppointmentServiceDefinition> appointmentsServices = null;
	
	public DemoAppointmentsGenerator(DemoProviderGenerator providerGenerator) {
		this.providerGenerator = providerGenerator;
	}

	public Appointment createProfileAppointment(Patient patient, Profile profile, int cohortIndex) {
		String serviceUuid = profile.journey == Journey.DIALYSIS
				? "9bc57ef2-7e04-4c8d-8a6a-d43615e45a01"
				: profile.reason.contains("تأهيل") || profile.reason.contains("علاج طبيعي")
				? "4ec5c4fe-cfe0-48ff-9e4d-2f201078feae"
				: profile.reason.contains("ضغط") || profile.reason.contains("سكري")
				? "7ba3aa21-cc56-47ca-bb4d-a60549f666c0"
				: "1ef43565-9c96-4f58-bfd2-c864c7cedac1";
		AppointmentServiceDefinition service = getAppointmentsServices().stream()
				.filter(candidate -> serviceUuid.equals(candidate.getUuid()))
				.findFirst().orElseThrow(() -> new APIException("Native appointment service is unavailable"));
		int durationMinutes = service.getDurationMins() == null ? 30 : service.getDurationMins();
		if (durationMinutes <= 0) {
			throw new APIException("Native appointment service duration is invalid");
		}
		Location location = profile.journey == Journey.DIALYSIS
				? Context.getLocationService().getLocationByUuid(profile.wardUuid)
				: SekmetHospitalLocations.outpatientLocation();
		if (location == null || location.getRetired()) {
			throw new APIException("Native appointment location is unavailable");
		}
		LocalDateTime start = LocalDateTime.now().plusDays(7L + cohortIndex)
				.withHour(10).withMinute(0).withSecond(0).withNano(0);
		Appointment appointment = new Appointment();
		appointment.setPatient(patient);
		appointment.setService(service);
		appointment.setLocation(location);
		appointment.setStartDateTime(toDate(start));
		appointment.setEndDateTime(toDate(start.plusMinutes(durationMinutes)));
		appointment.setAppointmentKind(AppointmentKind.Scheduled);
		appointment.setAppointmentAudits(new HashSet<>());
		AppointmentProvider appointmentProvider = new AppointmentProvider();
		appointmentProvider.setAppointment(appointment);
		appointmentProvider.setProvider(providerGenerator.getDoctor());
		appointmentProvider.setResponse(AppointmentProviderResponse.ACCEPTED);
		Set<AppointmentProvider> providers = new HashSet<>();
		providers.add(appointmentProvider);
		appointment.setProviders(providers);
		Context.addProxyPrivilege(PrivilegeConstants.MANAGE_APPOINTMENTS);
		try {
			return getAppointmentsService().validateAndSave(() -> appointment);
		} finally {
			Context.removeProxyPrivilege(PrivilegeConstants.MANAGE_APPOINTMENTS);
		}
	}
	
	protected AppointmentsService getAppointmentsService() {
		if (appointmentsService == null) {
			appointmentsService = Context.getService(AppointmentsService.class);
		}
		
		return appointmentsService;
	}
	
	protected AppointmentServiceDefinitionService getAppointmentServiceDefinitionService() {
		if (appointmentServiceDefinitionService == null) {
			appointmentServiceDefinitionService = Context.getService(AppointmentServiceDefinitionService.class);
		}
		
		return appointmentServiceDefinitionService;
	}
	
	protected List<AppointmentServiceDefinition> getAppointmentsServices() {
		if (appointmentsServices == null) {
			appointmentsServices = getAppointmentServiceDefinitionService().getAllAppointmentServices(false);
		}
		
		return appointmentsServices;
	}
}
