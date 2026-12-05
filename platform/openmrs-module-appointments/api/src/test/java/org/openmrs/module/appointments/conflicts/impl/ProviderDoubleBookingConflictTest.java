package org.openmrs.module.appointments.conflicts.impl;

import org.junit.Test;
import org.openmrs.Provider;
import org.openmrs.module.appointments.dao.AppointmentDao;
import org.openmrs.module.appointments.helper.DateHelper;
import org.openmrs.module.appointments.model.Appointment;
import org.openmrs.module.appointments.model.AppointmentProvider;
import org.openmrs.module.appointments.model.AppointmentProviderResponse;

import java.util.Collections;
import java.util.HashSet;
import java.util.List;

import static org.junit.Assert.assertEquals;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

public class ProviderDoubleBookingConflictTest {

    @Test
    public void shouldReturnOverlappingAppointmentForSameActiveProvider() {
        AppointmentDao appointmentDao = mock(AppointmentDao.class);
        ProviderDoubleBookingConflict conflict = new ProviderDoubleBookingConflict();
        conflict.setAppointmentDao(appointmentDao);

        Provider provider = new Provider();
        provider.setProviderId(27);
        Appointment existing = appointment(provider, AppointmentProviderResponse.ACCEPTED, 11, 0, 12, 0);
        Appointment requested = appointment(provider, AppointmentProviderResponse.AWAITING, 11, 30, 12, 30);
        when(appointmentDao.getAppointmentsForProvider(27, requested.getStartDateTime(), requested.getEndDateTime()))
                .thenReturn(Collections.singletonList(existing));

        List<Appointment> conflicts = conflict.getConflicts(Collections.singletonList(requested));

        assertEquals(Collections.singletonList(existing), conflicts);
    }

    private Appointment appointment(Provider provider, AppointmentProviderResponse response,
            int startHour, int startMinute, int endHour, int endMinute) {
        Appointment appointment = new Appointment();
        appointment.setStartDateTime(DateHelper.getDate(2119, 8, 1, startHour, startMinute, 0));
        appointment.setEndDateTime(DateHelper.getDate(2119, 8, 1, endHour, endMinute, 0));
        AppointmentProvider appointmentProvider = new AppointmentProvider();
        appointmentProvider.setAppointment(appointment);
        appointmentProvider.setProvider(provider);
        appointmentProvider.setResponse(response);
        appointmentProvider.setVoided(false);
        appointment.setProviders(new HashSet<>(Collections.singletonList(appointmentProvider)));
        return appointment;
    }
}
