package org.openmrs.module.appointments.conflicts.impl;

import org.apache.commons.collections.CollectionUtils;
import org.openmrs.module.appointments.conflicts.AppointmentConflict;
import org.openmrs.module.appointments.dao.AppointmentDao;
import org.openmrs.module.appointments.model.Appointment;
import org.openmrs.module.appointments.model.AppointmentConflictType;
import org.openmrs.module.appointments.model.AppointmentProvider;
import org.openmrs.module.appointments.model.AppointmentProviderResponse;
import org.openmrs.module.appointments.model.AppointmentStatus;

import java.util.Collection;
import java.util.Collections;
import java.util.EnumSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.stream.Collectors;

import static org.openmrs.module.appointments.model.AppointmentConflictType.PROVIDER_DOUBLE_BOOKING;

public class ProviderDoubleBookingConflict implements AppointmentConflict {

    private static final Set<AppointmentProviderResponse> ACTIVE_RESPONSES = EnumSet.of(
            AppointmentProviderResponse.AWAITING,
            AppointmentProviderResponse.ACCEPTED,
            AppointmentProviderResponse.TENTATIVE);

    private AppointmentDao appointmentDao;

    public void setAppointmentDao(AppointmentDao appointmentDao) {
        this.appointmentDao = appointmentDao;
    }

    @Override
    public AppointmentConflictType getType() {
        return PROVIDER_DOUBLE_BOOKING;
    }

    @Override
    public List<Appointment> getConflicts(List<Appointment> appointments) {
        Set<Appointment> conflicts = new LinkedHashSet<>();
        if (CollectionUtils.isEmpty(appointments)) {
            return Collections.emptyList();
        }
        for (Appointment appointment : appointments) {
            if (appointment == null || appointment.getStartDateTime() == null
                    || appointment.getEndDateTime() == null || appointment.getProviders() == null) {
                continue;
            }
            activeProviderIds(appointment).stream()
                    .map(providerId -> appointmentDao.getAppointmentsForProvider(providerId,
                            appointment.getStartDateTime(), appointment.getEndDateTime()))
                    .filter(CollectionUtils::isNotEmpty)
                    .flatMap(Collection::stream)
                    .filter(existing -> isConflicting(appointment, existing))
                    .forEach(conflicts::add);
        }
        return conflicts.stream().collect(Collectors.toList());
    }

    private Set<Integer> activeProviderIds(Appointment appointment) {
        return appointment.getProviders().stream()
                .filter(this::isActive)
                .map(AppointmentProvider::getProvider)
                .filter(provider -> provider != null && provider.getProviderId() != null)
                .map(provider -> provider.getProviderId())
                .collect(Collectors.toCollection(LinkedHashSet::new));
    }

    private boolean isActive(AppointmentProvider appointmentProvider) {
        return appointmentProvider != null
                && !Boolean.TRUE.equals(appointmentProvider.getVoided())
                && ACTIVE_RESPONSES.contains(appointmentProvider.getResponse());
    }

    private boolean isConflicting(Appointment appointment, Appointment existing) {
        return existing != null
                && !existing.isSameAppointment(appointment)
                && !Boolean.TRUE.equals(existing.getVoided())
                && existing.getStatus() != AppointmentStatus.Cancelled
                && existing.getStartDateTime() != null
                && existing.getEndDateTime() != null
                && appointment.getStartDateTime().before(existing.getEndDateTime())
                && appointment.getEndDateTime().after(existing.getStartDateTime());
    }
}
