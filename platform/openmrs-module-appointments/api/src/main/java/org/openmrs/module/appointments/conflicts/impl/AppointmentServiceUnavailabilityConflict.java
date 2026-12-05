package org.openmrs.module.appointments.conflicts.impl;

import org.openmrs.Location;
import org.openmrs.Provider;
import org.openmrs.module.appointments.conflicts.AppointmentConflict;
import org.openmrs.module.appointments.dao.AppointmentUnavailabilityDao;
import org.openmrs.module.appointments.model.Appointment;
import org.openmrs.module.appointments.model.AppointmentConflictType;
import org.openmrs.module.appointments.model.AppointmentProvider;
import org.openmrs.module.appointments.model.AppointmentServiceDefinition;
import org.openmrs.module.appointments.model.AppointmentUnavailability;
import org.openmrs.module.appointments.model.ServiceWeeklyAvailability;
import org.openmrs.module.appointments.search.param.AppointmentUnavailabilitySearchParams;

import java.time.DayOfWeek;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.Date;
import java.util.List;
import java.util.Objects;
import java.util.Set;
import java.util.stream.Collectors;

import static org.openmrs.module.appointments.model.AppointmentConflictType.SERVICE_UNAVAILABLE;

public class AppointmentServiceUnavailabilityConflict implements AppointmentConflict {

    private static final ZoneId HOSPITAL_ZONE = ZoneId.of("Africa/Cairo");
    private AppointmentUnavailabilityDao appointmentUnavailabilityDao;

    public void setAppointmentUnavailabilityDao(AppointmentUnavailabilityDao appointmentUnavailabilityDao) {
        this.appointmentUnavailabilityDao = appointmentUnavailabilityDao;
    }

    @Override
    public AppointmentConflictType getType() {
        return SERVICE_UNAVAILABLE;
    }

    @Override
    public List<Appointment> getConflicts(List<Appointment> appointments) {
        return appointments.stream()
                .filter(appointment -> isOutsideRecurringAvailability(appointment)
                        || hasDatedUnavailability(appointment))
                .collect(Collectors.toList());
    }

    private boolean isOutsideRecurringAvailability(Appointment appointment) {
        // An appointment without a time range (a waitlist entry) or service cannot fall outside service
        // hours; an end before its start is a validation error, not a conflict to override
        if (!hasValidInterval(appointment) || appointment.getService() == null) {
            return false;
        }
        AppointmentServiceDefinition service = appointment.getService();
        Set<ServiceWeeklyAvailability> rows = service.getWeeklyAvailability();
        if (rows == null || rows.isEmpty()) {
            return isOutsideLegacyServiceHours(appointment, service);
        }

        List<ServiceWeeklyAvailability> serviceRows = rows.stream()
                .filter(row -> !Boolean.TRUE.equals(row.getVoided()) && row.getProvider() == null)
                .collect(Collectors.toList());
        if (!serviceRows.isEmpty() && serviceRows.stream().noneMatch(row -> containsAppointment(row, appointment))) {
            return true;
        }
        if (serviceRows.isEmpty() && isOutsideLegacyServiceHours(appointment, service)) {
            return true;
        }

        Set<AppointmentProvider> providers = appointment.getProviders();
        if (providers == null || providers.isEmpty()) {
            return false;
        }
        // A provider without a schedule of their own works within the service hours; only a configured
        // provider schedule can refuse the booking (HIS-0020 D228: missing metadata never blocks care).
        return providers.stream()
                .filter(value -> !Boolean.TRUE.equals(value.getVoided()))
                .map(AppointmentProvider::getProvider)
                .filter(Objects::nonNull)
                .anyMatch(provider -> {
                    List<ServiceWeeklyAvailability> providerRows = rows.stream()
                            .filter(row -> !Boolean.TRUE.equals(row.getVoided()))
                            .filter(row -> provider.equals(row.getProvider()))
                            .collect(Collectors.toList());
                    return !providerRows.isEmpty()
                            && providerRows.stream().noneMatch(row -> containsAppointment(row, appointment));
                });
    }

    private boolean isOutsideLegacyServiceHours(Appointment appointment, AppointmentServiceDefinition service) {
        if (service.getStartTime() == null && service.getEndTime() == null) {
            return false;
        }
        LocalTime start = service.getStartTime() == null
                ? LocalTime.MIN : service.getStartTime().toLocalTime();
        LocalTime end = service.getEndTime() == null
                ? LocalTime.MAX : service.getEndTime().toLocalTime();
        ZonedDateTime appointmentStart = toHospitalTime(appointment.getStartDateTime());
        ZonedDateTime appointmentEnd = toHospitalTime(appointment.getEndDateTime());
        LocalDate intervalDate = appointmentStart.toLocalDate();
        ZonedDateTime intervalStart = atHospitalTime(intervalDate, start);
        ZonedDateTime intervalEnd = atHospitalTime(intervalDate, end);
        if (!end.isAfter(start)) {
            intervalEnd = atHospitalTime(intervalDate.plusDays(1), end);
            if (appointmentStart.isBefore(intervalStart)) {
                intervalStart = atHospitalTime(intervalDate.minusDays(1), start);
                intervalEnd = atHospitalTime(intervalDate, end);
            }
        }
        return appointmentStart.isBefore(intervalStart) || appointmentEnd.isAfter(intervalEnd);
    }

    private boolean containsAppointment(ServiceWeeklyAvailability row, Appointment appointment) {
        if (row.getDayOfWeek() == null || row.getStartTime() == null || row.getEndTime() == null) {
            return false;
        }
        Date appointmentStartInstant = appointment.getStartDateTime();
        Date appointmentEndInstant = appointment.getEndDateTime();
        if (row.getEffectiveStart() != null && appointmentStartInstant.before(row.getEffectiveStart())) {
            return false;
        }
        if (row.getEffectiveEnd() != null && appointmentEndInstant.after(row.getEffectiveEnd())) {
            return false;
        }

        ZonedDateTime appointmentStart = toHospitalTime(appointmentStartInstant);
        ZonedDateTime appointmentEnd = toHospitalTime(appointmentEndInstant);
        LocalDate startDate = appointmentStart.toLocalDate();
        return containsAppointmentOnDate(row, appointmentStart, appointmentEnd, startDate)
                || containsAppointmentOnDate(row, appointmentStart, appointmentEnd, startDate.minusDays(1));
    }

    private boolean containsAppointmentOnDate(ServiceWeeklyAvailability row, ZonedDateTime appointmentStart,
            ZonedDateTime appointmentEnd, LocalDate intervalDate) {
        DayOfWeek dayOfWeek = intervalDate.getDayOfWeek();
        if (dayOfWeek != row.getDayOfWeek()) {
            return false;
        }
        LocalTime start = row.getStartTime().toLocalTime();
        LocalTime end = row.getEndTime().toLocalTime();
        ZonedDateTime intervalStart = atHospitalTime(intervalDate, start);
        LocalDate endDate = end.isAfter(start) ? intervalDate : intervalDate.plusDays(1);
        ZonedDateTime intervalEnd = atHospitalTime(endDate, end);
        return !appointmentStart.isBefore(intervalStart) && !appointmentEnd.isAfter(intervalEnd);
    }

    private boolean hasDatedUnavailability(Appointment appointment) {
        if (appointmentUnavailabilityDao == null || !hasValidInterval(appointment)) {
            return false;
        }
        AppointmentUnavailabilitySearchParams params = new AppointmentUnavailabilitySearchParams();
        params.setStartDateTime(appointment.getStartDateTime());
        params.setEndDateTime(appointment.getEndDateTime());
        List<AppointmentUnavailability> values = appointmentUnavailabilityDao.getAll(params);
        return values != null && values.stream().anyMatch(value -> matchesScope(value, appointment));
    }

    private boolean matchesScope(AppointmentUnavailability value, Appointment appointment) {
        Location appointmentLocation = appointment.getLocation() != null
                ? appointment.getLocation() : appointment.getService().getLocation();
        if (value.getLocation() != null && !value.getLocation().equals(appointmentLocation)) {
            return false;
        }
        if (value.getService() != null && !value.getService().equals(appointment.getService())) {
            return false;
        }
        return value.getProvider() == null || hasProvider(appointment, value.getProvider());
    }

    private boolean hasProvider(Appointment appointment, Provider provider) {
        return appointment.getProviders() != null && appointment.getProviders().stream()
                .filter(value -> !Boolean.TRUE.equals(value.getVoided()))
                .anyMatch(value -> provider.equals(value.getProvider()));
    }

    private boolean hasValidInterval(Appointment appointment) {
        return appointment != null && appointment.getStartDateTime() != null
                && appointment.getEndDateTime() != null
                && appointment.getEndDateTime().after(appointment.getStartDateTime());
    }

    private ZonedDateTime toHospitalTime(Date value) {
        return value.toInstant().atZone(HOSPITAL_ZONE);
    }

    private ZonedDateTime atHospitalTime(LocalDate date, LocalTime time) {
        return LocalDateTime.of(date, time).atZone(HOSPITAL_ZONE);
    }
}
