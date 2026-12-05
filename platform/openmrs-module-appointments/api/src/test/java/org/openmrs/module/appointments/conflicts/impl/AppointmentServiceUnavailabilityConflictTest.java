package org.openmrs.module.appointments.conflicts.impl;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.runners.MockitoJUnitRunner;
import org.openmrs.Location;
import org.openmrs.Provider;
import org.openmrs.module.appointments.dao.AppointmentUnavailabilityDao;
import org.openmrs.module.appointments.model.Appointment;
import org.openmrs.module.appointments.model.AppointmentProvider;
import org.openmrs.module.appointments.model.AppointmentServiceDefinition;
import org.openmrs.module.appointments.model.AppointmentUnavailability;
import org.openmrs.module.appointments.model.ServiceWeeklyAvailability;

import java.sql.Time;
import java.time.DayOfWeek;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.Date;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;
import static org.mockito.Matchers.any;
import static org.mockito.Mockito.when;

@RunWith(MockitoJUnitRunner.class)
public class AppointmentServiceUnavailabilityConflictTest {

    @InjectMocks
    private AppointmentServiceUnavailabilityConflict appointmentServiceUnavailabilityConflict;

    @Mock
    private AppointmentUnavailabilityDao appointmentUnavailabilityDao;

    @Test
    public void shouldNotReportAWaitlistAppointmentWithoutTimesAsServiceUnavailable() {
        AppointmentServiceDefinition service = new AppointmentServiceDefinition();
        service.setUuid("service-uuid");
        service.setWeeklyAvailability(new HashSet<>(Collections.singletonList(
                availability(DayOfWeek.THURSDAY, "09:00:00", "14:00:00", null))));
        Appointment appointment = new Appointment();
        appointment.setService(service);

        List<Appointment> conflicts = appointmentServiceUnavailabilityConflict.getConflicts(
                Collections.singletonList(appointment));

        assertEquals(Collections.emptyList(), conflicts);
    }

    @Test
    public void shouldReturnConflictForOverlappingProviderUnavailability() {
        AppointmentServiceDefinition service = new AppointmentServiceDefinition();
        service.setUuid("service-uuid");
        service.setWeeklyAvailability(new HashSet<>());
        Location location = new Location();
        location.setUuid("location-uuid");
        Provider provider = new Provider();
        provider.setUuid("provider-uuid");

        Appointment appointment = new Appointment();
        appointment.setService(service);
        appointment.setLocation(location);
        appointment.setStartDateTime(Date.from(Instant.parse("2026-09-10T08:00:00Z")));
        appointment.setEndDateTime(Date.from(Instant.parse("2026-09-10T09:00:00Z")));
        AppointmentProvider appointmentProvider = new AppointmentProvider();
        appointmentProvider.setProvider(provider);
        appointment.setProviders(new HashSet<>(Collections.singletonList(appointmentProvider)));
        ServiceWeeklyAvailability serviceHours = availability(DayOfWeek.THURSDAY, "09:00:00", "14:00:00", null);
        ServiceWeeklyAvailability providerHours = availability(DayOfWeek.THURSDAY, "09:00:00", "14:00:00", provider);
        service.setWeeklyAvailability(new HashSet<>(Arrays.asList(serviceHours, providerHours)));

        AppointmentUnavailability unavailability = new AppointmentUnavailability();
        unavailability.setService(service);
        unavailability.setLocation(location);
        unavailability.setProvider(provider);
        unavailability.setStartDateTime(Date.from(Instant.parse("2026-09-10T08:30:00Z")));
        unavailability.setEndDateTime(Date.from(Instant.parse("2026-09-10T09:30:00Z")));
        when(appointmentUnavailabilityDao.getAll(any())).thenReturn(Collections.singletonList(unavailability));

        List<Appointment> conflicts = appointmentServiceUnavailabilityConflict.getConflicts(
                Collections.singletonList(appointment));

        assertEquals(Collections.singletonList(appointment), conflicts);
    }

    @Test
    public void shouldAllowOvernightProviderAvailabilityAcrossCairoDstEnd() {
        AppointmentServiceDefinition service = new AppointmentServiceDefinition();
        ServiceWeeklyAvailability serviceHours = availability(DayOfWeek.THURSDAY, "22:00:00", "02:00:00", null);
        Provider provider = new Provider();
        ServiceWeeklyAvailability providerHours = availability(
                DayOfWeek.THURSDAY, "22:00:00", "02:00:00", provider);
        service.setWeeklyAvailability(new HashSet<>(Arrays.asList(serviceHours, providerHours)));


        Appointment appointment = new Appointment();
        appointment.setService(service);
        appointment.setStartDateTime(getDate(2026, 9, 29, 22, 30, 0));
        appointment.setEndDateTime(getDate(2026, 9, 30, 1, 30, 0));
        AppointmentProvider appointmentProvider = new AppointmentProvider();
        appointmentProvider.setProvider(provider);
        appointment.setProviders(new HashSet<>(Collections.singletonList(appointmentProvider)));


        List<Appointment> conflicts = appointmentConflicts(appointment);

        assertEquals(Collections.emptyList(), conflicts);
    }

    @Test
    public void shouldRejectProviderAvailabilityOutsideItsEffectiveBounds() {
        AppointmentServiceDefinition service = new AppointmentServiceDefinition();
        Provider provider = new Provider();
        ServiceWeeklyAvailability serviceHours = availability(DayOfWeek.THURSDAY, "09:00:00", "14:00:00", null);
        ServiceWeeklyAvailability providerHours = availability(
                DayOfWeek.THURSDAY, "09:00:00", "14:00:00", provider);
        providerHours.setEffectiveStart(Date.from(Instant.parse("2026-09-10T09:30:00Z")));
        service.setWeeklyAvailability(new HashSet<>(Arrays.asList(serviceHours, providerHours)));

        Appointment appointment = new Appointment();
        appointment.setService(service);
        appointment.setStartDateTime(Date.from(Instant.parse("2026-09-10T08:00:00Z")));
        appointment.setEndDateTime(Date.from(Instant.parse("2026-09-10T09:00:00Z")));
        AppointmentProvider appointmentProvider = new AppointmentProvider();
        appointmentProvider.setProvider(provider);
        appointment.setProviders(new HashSet<>(Collections.singletonList(appointmentProvider)));

        assertEquals(Collections.singletonList(appointment), appointmentConflicts(appointment));
    }

    @Test
    public void shouldNotRefuseProviderWithoutScheduleWhenServiceHasNoAvailability() {
        AppointmentServiceDefinition service = new AppointmentServiceDefinition();
        service.setWeeklyAvailability(new HashSet<>());
        Appointment appointment = providerAppointment(service, new Provider());

        assertEquals(Collections.emptyList(), appointmentConflicts(appointment));
    }

    @Test
    public void shouldCheckProviderWithoutScheduleAgainstServiceHoursOnly() {
        AppointmentServiceDefinition service = new AppointmentServiceDefinition();
        Provider scheduled = new Provider();
        service.setWeeklyAvailability(new HashSet<>(Arrays.asList(
                availability(DayOfWeek.THURSDAY, "09:00:00", "14:00:00", null),
                availability(DayOfWeek.THURSDAY, "12:00:00", "14:00:00", scheduled))));

        assertEquals(Collections.emptyList(), appointmentConflicts(providerAppointment(service, new Provider())));
        Appointment outsideScheduledProvider = providerAppointment(service, scheduled);
        assertEquals(Collections.singletonList(outsideScheduledProvider), appointmentConflicts(outsideScheduledProvider));
    }

    private Appointment providerAppointment(AppointmentServiceDefinition service, Provider provider) {
        Appointment appointment = new Appointment();
        appointment.setService(service);
        appointment.setStartDateTime(getDate(2026, 8, 10, 10, 0, 0));
        appointment.setEndDateTime(getDate(2026, 8, 10, 10, 30, 0));
        AppointmentProvider appointmentProvider = new AppointmentProvider();
        appointmentProvider.setProvider(provider);
        appointment.setProviders(new HashSet<>(Collections.singletonList(appointmentProvider)));
        return appointment;
    }

    private List<Appointment> appointmentConflicts(Appointment appointment) {
        return appointmentServiceUnavailabilityConflict.getConflicts(Collections.singletonList(appointment));
    }

    private ServiceWeeklyAvailability availability(DayOfWeek day, String start, String end, Provider provider) {
        ServiceWeeklyAvailability value = new ServiceWeeklyAvailability();
        value.setDayOfWeek(day);
        value.setStartTime(Time.valueOf(start));
        value.setEndTime(Time.valueOf(end));
        value.setProvider(provider);
        return value;
    }

    private Date getDate(int year, int zeroBasedMonth, int day, int hour, int minute, int second) {
        LocalDateTime localDateTime = LocalDateTime.of(year, zeroBasedMonth + 1, day, hour, minute, second);
        return Date.from(localDateTime.atZone(ZoneId.of("Africa/Cairo")).toInstant());
    }

    @Test
    public void shouldReturnServiceUnavailableDayConflicts() {
        AppointmentServiceDefinition appointmentServiceDefinition = new AppointmentServiceDefinition();
        Appointment appointment = new Appointment();
        appointment.setService(appointmentServiceDefinition);
        appointment.setStartDateTime(getDate(2019, 8, 24, 11, 0, 0));
        appointment.setEndDateTime(getDate(2019, 8, 24, 12, 0, 0));
        appointment.setAppointmentId(1);
        ServiceWeeklyAvailability day1 = new ServiceWeeklyAvailability();
        day1.setDayOfWeek(DayOfWeek.MONDAY);
        ServiceWeeklyAvailability day2 = new ServiceWeeklyAvailability();
        day2.setDayOfWeek(DayOfWeek.WEDNESDAY);
        Set<ServiceWeeklyAvailability> availabilities = new HashSet<>(Arrays.asList(day1, day2));
        appointmentServiceDefinition.setWeeklyAvailability(availabilities);
        List<Appointment> conflictingAppointments = appointmentServiceUnavailabilityConflict.getConflicts(Collections.singletonList(appointment));
        assertNotNull(conflictingAppointments);
        assertEquals(appointment, conflictingAppointments.get(0));
    }

    @Test
    public void shouldNotHaveAnyServiceUnavailableConflicts() {
        AppointmentServiceDefinition appointmentServiceDefinition = new AppointmentServiceDefinition();
        Appointment appointment = new Appointment();
        appointment.setService(appointmentServiceDefinition);
        //Tuesday Appointment
        appointment.setStartDateTime(getDate(2019, 8, 24, 11, 30, 0));
        appointment.setEndDateTime(getDate(2019, 8, 24, 12, 0, 0));
        appointment.setAppointmentId(2);
        ServiceWeeklyAvailability day1 = new ServiceWeeklyAvailability();
        day1.setStartTime(new Time(8, 30, 0));
        day1.setEndTime(new Time(17, 30, 0));
        day1.setDayOfWeek(DayOfWeek.MONDAY);
        ServiceWeeklyAvailability day2 = new ServiceWeeklyAvailability();
        day2.setStartTime(new Time(8, 30, 0));
        day2.setEndTime(new Time(17, 30, 0));
        day2.setDayOfWeek(DayOfWeek.TUESDAY);
        Set<ServiceWeeklyAvailability> availabilities = new HashSet<>(Arrays.asList(day1, day2));
        appointmentServiceDefinition.setWeeklyAvailability(availabilities);

        List<Appointment> conflicts = appointmentServiceUnavailabilityConflict.getConflicts(Collections.singletonList(appointment));

        assertNotNull(conflicts);
        assertEquals(0, conflicts.size());
    }

    @Test
    public void shouldReturnServiceUnavailableTimeSlotConflict() {
        AppointmentServiceDefinition appointmentServiceDefinition = new AppointmentServiceDefinition();
        //All Appointments are on Tuesday
        Appointment appointmentOne = new Appointment();
        appointmentOne.setService(appointmentServiceDefinition);
        appointmentOne.setStartDateTime(getDate(2019, 8, 23, 6, 30, 0));
        appointmentOne.setEndDateTime(getDate(2019, 8, 23, 7, 0, 0));
        appointmentOne.setAppointmentId(2);
        Appointment appointmentTwo = new Appointment();
        appointmentTwo.setService(appointmentServiceDefinition);
        appointmentTwo.setStartDateTime(getDate(2019, 8, 23, 17, 30, 0));
        appointmentTwo.setEndDateTime(getDate(2019, 8, 23, 17, 0, 0));
        appointmentTwo.setAppointmentId(3);
        Appointment appointmentThree = new Appointment();
        appointmentThree.setService(appointmentServiceDefinition);
        appointmentThree.setStartDateTime(getDate(2019, 8, 23, 16, 30, 0));
        appointmentThree.setEndDateTime(getDate(2019, 8, 23, 17, 1, 0));
        appointmentThree.setAppointmentId(4);
        ServiceWeeklyAvailability day1 = new ServiceWeeklyAvailability();
        day1.setStartTime(new Time(8, 30, 0));
        day1.setEndTime(new Time(17, 0, 0));
        day1.setDayOfWeek(DayOfWeek.MONDAY);
        ServiceWeeklyAvailability day2 = new ServiceWeeklyAvailability();
        day2.setStartTime(new Time(8, 30, 0));
        day2.setEndTime(new Time(17, 0, 0));
        day2.setDayOfWeek(DayOfWeek.TUESDAY);
        Set<ServiceWeeklyAvailability> availabilities = new HashSet<>(Arrays.asList(day1, day2));
        appointmentServiceDefinition.setWeeklyAvailability(availabilities);

        List<Appointment> conflictingAppointments= new ArrayList<>();
        conflictingAppointments.addAll(appointmentServiceUnavailabilityConflict.getConflicts(Arrays.asList(appointmentOne, appointmentTwo, appointmentThree)));

        // appointmentTwo ends before it starts: a validation error (D236), not a conflict
        assertNotNull(conflictingAppointments);
        assertEquals(2, conflictingAppointments.size());
        assertEquals(appointmentOne, conflictingAppointments.get(0));
        assertEquals(appointmentThree, conflictingAppointments.get(1));
    }

    @Test
    public void shouldNotReturnServiceUnavailableConflictsForMoreSlotsInSingleDay() {
        AppointmentServiceDefinition appointmentServiceDefinition = new AppointmentServiceDefinition();
        // All Appointments are on Monday
        Appointment appointmentOne = new Appointment();
        appointmentOne.setService(appointmentServiceDefinition);
        appointmentOne.setStartDateTime(getDate(2019, 8, 23, 6, 30, 0));
        appointmentOne.setEndDateTime(getDate(2019, 8, 23, 7, 0, 0));
        appointmentOne.setAppointmentId(2);
        Appointment appointmentTwo = new Appointment();
        appointmentTwo.setService(appointmentServiceDefinition);
        appointmentTwo.setStartDateTime(getDate(2019, 8, 23, 16, 30, 0));
        appointmentTwo.setEndDateTime(getDate(2019, 8, 23, 17, 30, 0));
        appointmentTwo.setAppointmentId(3);
        Appointment appointmentThree = new Appointment();
        appointmentThree.setService(appointmentServiceDefinition);
        appointmentThree.setStartDateTime(getDate(2019, 8, 23, 16, 30, 0));
        appointmentThree.setEndDateTime(getDate(2019, 8, 23, 17, 0, 0));
        appointmentThree.setAppointmentId(4);
        ServiceWeeklyAvailability day1 = new ServiceWeeklyAvailability();
        day1.setStartTime(new Time(6, 30, 0));
        day1.setEndTime(new Time(14, 0, 0));
        day1.setDayOfWeek(DayOfWeek.MONDAY);
        ServiceWeeklyAvailability day2 = new ServiceWeeklyAvailability();
        day2.setStartTime(new Time(16, 30, 0));
        day2.setEndTime(new Time(19, 0, 0));
        day2.setDayOfWeek(DayOfWeek.MONDAY);
        Set<ServiceWeeklyAvailability> availabilities = new HashSet<>(Arrays.asList(day1, day2));
        appointmentServiceDefinition.setWeeklyAvailability(availabilities);

        List<Appointment> conflictingAppointments = new ArrayList<>();
        conflictingAppointments.addAll(appointmentServiceUnavailabilityConflict.getConflicts(Arrays.asList(appointmentOne, appointmentTwo, appointmentThree)));

        assertNotNull(conflictingAppointments);
        assertEquals(0, conflictingAppointments.size());
    }

    @Test
    public void shouldNotReturnServiceUnavailableConflictsForServicesWithNoAvailabilityInformation() {
        AppointmentServiceDefinition appointmentServiceDefinition = new AppointmentServiceDefinition();
        Appointment appointmentOne = new Appointment();
        appointmentOne.setService(appointmentServiceDefinition);
        appointmentOne.setStartDateTime(getDate(2019, 8, 23, 6, 30, 0));
        appointmentOne.setEndDateTime(getDate(2019, 8, 23, 7, 0, 0));
        appointmentOne.setAppointmentId(2);
        Appointment appointmentTwo = new Appointment();
        appointmentTwo.setService(appointmentServiceDefinition);
        appointmentTwo.setStartDateTime(getDate(2019, 8, 23, 16, 30, 0));
        appointmentTwo.setEndDateTime(getDate(2019, 8, 23, 17, 30, 0));
        appointmentTwo.setAppointmentId(3);
        Appointment appointmentThree = new Appointment();
        appointmentThree.setService(appointmentServiceDefinition);
        appointmentThree.setStartDateTime(getDate(2019, 8, 23, 16, 30, 0));
        appointmentThree.setEndDateTime(getDate(2019, 8, 23, 17, 0, 0));
        appointmentThree.setAppointmentId(4);
        Set<ServiceWeeklyAvailability> availabilities = new HashSet<>();
        appointmentServiceDefinition.setWeeklyAvailability(availabilities);

        List<Appointment> conflictingAppointments = new ArrayList<>();
        conflictingAppointments.addAll(appointmentServiceUnavailabilityConflict.getConflicts(Arrays.asList(appointmentOne, appointmentTwo, appointmentThree)));

        assertNotNull(conflictingAppointments);
        assertEquals(0, conflictingAppointments.size());
    }

    @Test
    public void shouldNotReportAnAppointmentEndingBeforeItStartsAsServiceUnavailable() {
        AppointmentServiceDefinition appointmentServiceDefinition = new AppointmentServiceDefinition();
        Appointment appointment = new Appointment();
        appointment.setStartDateTime(getDate(2019, 8, 23, 11, 30, 0));
        appointment.setEndDateTime(getDate(2019, 8, 23, 11, 0, 0));
        appointment.setService(appointmentServiceDefinition);
        appointment.setAppointmentId(1);
        ServiceWeeklyAvailability day1 = new ServiceWeeklyAvailability();
        day1.setStartTime(new Time(8, 30, 0));
        day1.setEndTime(new Time(17, 0, 0));
        day1.setDayOfWeek(DayOfWeek.MONDAY);
        ServiceWeeklyAvailability day2 = new ServiceWeeklyAvailability();
        day2.setStartTime(new Time(8, 30, 0));
        day2.setEndTime(new Time(17, 0, 0));
        day2.setDayOfWeek(DayOfWeek.TUESDAY);
        Set<ServiceWeeklyAvailability> availabilities = new HashSet<>(Arrays.asList(day1, day2));
        appointmentServiceDefinition.setWeeklyAvailability(availabilities);
        List<Appointment> appointments = appointmentServiceUnavailabilityConflict.getConflicts(Collections.singletonList(appointment));

        // DefaultAppointmentValidator rejects it instead (D236)
        assertNotNull(appointments);
        assertTrue(appointments.isEmpty());
    }

    @Test
    public void shouldReturnConflictWhenWeeklyAvailabilityIsNotAvailable() {
        AppointmentServiceDefinition appointmentServiceDefinition = new AppointmentServiceDefinition();
        Appointment appointment = new Appointment();
        appointment.setStartDateTime(getDate(2019, 8, 23, 11, 0, 0));
        appointment.setEndDateTime(getDate(2019, 8, 23, 11, 30, 0));
        appointment.setService(appointmentServiceDefinition);
        appointment.setAppointmentId(1);
        appointmentServiceDefinition.setStartTime(new Time(11, 30, 0));
        appointmentServiceDefinition.setEndTime(new Time(17, 0, 0));

        List<Appointment> appointments = appointmentServiceUnavailabilityConflict.getConflicts(Collections.singletonList(appointment));

        assertNotNull(appointments);
        assertEquals(appointment, appointments.get(0));
    }
}
