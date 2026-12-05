package org.openmrs.module.appointments.validator.impl;

import org.openmrs.api.context.Context;
import org.openmrs.module.appointments.model.Appointment;
import org.openmrs.module.appointments.validator.AppointmentValidator;
import org.springframework.stereotype.Component;

import java.util.List;

public class DefaultAppointmentValidator implements AppointmentValidator {

	@Override
	public void validate(Appointment appointment, List<String> errors) {
		if (appointment.getPatient() == null)
			errors.add("Appointment cannot be created without Patient");
		if (appointment.getService() == null)
			errors.add("Appointment cannot be created without Service");
		else if (!Boolean.TRUE.equals(appointment.getVoided()) && appointment.getService().getLocation() != null
		        && !appointment.getService().getLocation().equals(appointment.getLocation()))
			// a void must always succeed, whatever location the appointment was booked at
			errors.add("Appointment location must match service location");
		if (appointment.getStartDateTime() != null && appointment.getEndDateTime() != null
		        && !appointment.getEndDateTime().after(appointment.getStartDateTime()))
			errors.add("Appointment end must be after its start");
	}
}
