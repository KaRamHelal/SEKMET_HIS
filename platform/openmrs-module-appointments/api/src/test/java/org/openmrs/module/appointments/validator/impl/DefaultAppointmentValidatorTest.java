package org.openmrs.module.appointments.validator.impl;

import org.junit.Test;
import org.openmrs.Location;
import org.openmrs.Patient;
import org.openmrs.module.appointments.model.Appointment;
import org.openmrs.module.appointments.model.AppointmentServiceDefinition;

import java.util.ArrayList;
import java.util.List;

import static org.junit.Assert.assertEquals;

public class DefaultAppointmentValidatorTest {

    private final DefaultAppointmentValidator defaultAppointmentValidator = new DefaultAppointmentValidator();

    @Test
    public void shouldAddErrorIfThereIsNoPatientForAnAppointment() throws Exception {
        Appointment appointment = new Appointment();
        appointment.setService(new AppointmentServiceDefinition());
        List<String> errors = new ArrayList<>();
        defaultAppointmentValidator.validate(appointment, errors);
        assertEquals(1,errors.size());
        assertEquals("Appointment cannot be created without Patient", errors.get(0));
    }

    @Test
    public void shouldAddErrorIfThereIsNoServiceForAnAppointment() throws Exception {
        Appointment appointment = new Appointment();
        appointment.setPatient(new Patient());
        List<String> errors = new ArrayList<>();
        defaultAppointmentValidator.validate(appointment, errors);
        assertEquals(1,errors.size());
        assertEquals("Appointment cannot be created without Service", errors.get(0));
    }

    @Test
    public void shouldAddErrorIfAppointmentLocationDiffersFromConfiguredServiceLocation() {
        AppointmentServiceDefinition service = new AppointmentServiceDefinition();
        service.setLocation(new Location(1));
        Appointment appointment = new Appointment();
        appointment.setPatient(new Patient());
        appointment.setService(service);
        appointment.setLocation(new Location(2));

        List<String> errors = new ArrayList<>();
        defaultAppointmentValidator.validate(appointment, errors);

        assertEquals(1, errors.size());
        assertEquals("Appointment location must match service location", errors.get(0));
    }
}
