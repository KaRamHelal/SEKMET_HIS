package org.openmrs.module.appointments.service;

import org.openmrs.annotation.Authorized;
import org.openmrs.module.appointments.model.AppointmentUnavailability;
import org.openmrs.module.appointments.search.param.AppointmentUnavailabilitySearchParams;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

import static org.openmrs.module.appointments.constants.PrivilegeConstants.MANAGE_APPOINTMENTS_SERVICE;
import static org.openmrs.module.appointments.constants.PrivilegeConstants.VIEW_APPOINTMENTS_SERVICE;

public interface AppointmentUnavailabilityService {

    @Transactional
    @Authorized(MANAGE_APPOINTMENTS_SERVICE)
    List<AppointmentUnavailability> save(List<AppointmentUnavailability> unavailabilities);

    @Transactional(readOnly = true)
    @Authorized(VIEW_APPOINTMENTS_SERVICE)
    AppointmentUnavailability getByUuid(String uuid);

    @Transactional(readOnly = true)
    @Authorized(VIEW_APPOINTMENTS_SERVICE)
    List<AppointmentUnavailability> getAll(AppointmentUnavailabilitySearchParams searchParams);

    @Transactional
    @Authorized(MANAGE_APPOINTMENTS_SERVICE)
    void voidAppointmentUnavailability(AppointmentUnavailability unavailability, String voidReason);
}
