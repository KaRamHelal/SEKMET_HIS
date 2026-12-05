package org.openmrs.module.appointments.service.impl;

import org.apache.commons.lang.StringUtils;
import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;
import org.openmrs.Location;
import org.openmrs.Provider;
import org.openmrs.api.APIException;
import org.openmrs.api.context.Context;
import org.openmrs.module.appointments.dao.AppointmentUnavailabilityDao;
import org.openmrs.module.appointments.model.AppointmentServiceDefinition;
import org.openmrs.module.appointments.model.AppointmentUnavailability;
import org.openmrs.module.appointments.search.param.AppointmentUnavailabilitySearchParams;
import org.openmrs.module.appointments.service.AppointmentServiceDefinitionService;
import org.openmrs.module.appointments.service.AppointmentUnavailabilityService;

import java.util.ArrayList;
import java.util.Date;
import java.util.List;

public class AppointmentUnavailabilityServiceImpl implements AppointmentUnavailabilityService {

    private final Log log = LogFactory.getLog(getClass());
    private AppointmentUnavailabilityDao appointmentUnavailabilityDao;
    private AppointmentServiceDefinitionService appointmentServiceDefinitionService;

    public void setAppointmentUnavailabilityDao(AppointmentUnavailabilityDao appointmentUnavailabilityDao) {
        this.appointmentUnavailabilityDao = appointmentUnavailabilityDao;
    }

    public void setAppointmentServiceDefinitionService(
            AppointmentServiceDefinitionService appointmentServiceDefinitionService) {
        this.appointmentServiceDefinitionService = appointmentServiceDefinitionService;
    }

    @Override
    public List<AppointmentUnavailability> save(List<AppointmentUnavailability> unavailabilities) {
        if (unavailabilities == null || unavailabilities.isEmpty()) {
            throw new APIException("Request must contain at least one unavailability block");
        }

        for (int index = 0; index < unavailabilities.size(); index++) {
            validate(unavailabilities.get(index), "[" + index + "] ");
        }

        List<AppointmentUnavailability> saved = new ArrayList<>();
        for (AppointmentUnavailability unavailability : unavailabilities) {
            saved.add(appointmentUnavailabilityDao.save(unavailability));
        }
        log.info("Saved " + saved.size() + " appointment unavailability block(s)");
        return saved;
    }

    private void validate(AppointmentUnavailability unavailability, String prefix) {
        if (unavailability == null) {
            throw new APIException(prefix + "unavailability block is required");
        }
        if (unavailability.getLocation() == null && unavailability.getService() == null
                && unavailability.getProvider() == null) {
            throw new APIException(prefix + "location, service or provider scope is required");
        }

        Location location = resolveLocation(unavailability.getLocation(), prefix);
        AppointmentServiceDefinition service = resolveService(unavailability.getService(), prefix);
        Provider provider = resolveProvider(unavailability.getProvider(), prefix);

        if (location != null && service != null && service.getLocation() != null
                && !service.getLocation().equals(location)) {
            throw new APIException(prefix + "service does not belong to the specified location");
        }

        unavailability.setLocation(location);
        unavailability.setService(service);
        unavailability.setProvider(provider);

        Date start = unavailability.getStartDateTime();
        Date end = unavailability.getEndDateTime();
        if (start == null || end == null) {
            throw new APIException(prefix + "startDateTime and endDateTime are required");
        }
        if (!end.after(start)) {
            throw new APIException(prefix + "endDateTime must be after startDateTime");
        }
        if (!end.after(new Date())) {
            throw new APIException(prefix + "cannot create an unavailability block that has already ended");
        }
    }

    private Location resolveLocation(Location requested, String prefix) {
        if (requested == null) {
            return null;
        }
        Location location = requested.getLocationId() == null ? null
                : Context.getLocationService().getLocation(requested.getLocationId());
        if (location == null || location.getRetired()) {
            throw new APIException(prefix + "location is invalid or retired");
        }
        return location;
    }

    private AppointmentServiceDefinition resolveService(AppointmentServiceDefinition requested, String prefix) {
        if (requested == null) {
            return null;
        }
        AppointmentServiceDefinition service = StringUtils.isBlank(requested.getUuid()) ? null
                : appointmentServiceDefinitionService.getAppointmentServiceByUuid(requested.getUuid());
        if (service == null || service.getVoided()) {
            throw new APIException(prefix + "service is invalid or voided");
        }
        return service;
    }

    private Provider resolveProvider(Provider requested, String prefix) {
        if (requested == null) {
            return null;
        }
        Provider provider = requested.getProviderId() == null ? null
                : Context.getProviderService().getProvider(requested.getProviderId());
        if (provider == null || provider.getRetired()) {
            throw new APIException(prefix + "provider is invalid or retired");
        }
        return provider;
    }

    @Override
    public AppointmentUnavailability getByUuid(String uuid) {
        return appointmentUnavailabilityDao.getByUuid(uuid);
    }

    @Override
    public List<AppointmentUnavailability> getAll(AppointmentUnavailabilitySearchParams searchParams) {
        return appointmentUnavailabilityDao.getAll(searchParams == null
                ? new AppointmentUnavailabilitySearchParams() : searchParams);
    }

    @Override
    public void voidAppointmentUnavailability(AppointmentUnavailability unavailability, String voidReason) {
        if (unavailability == null) {
            throw new APIException("Appointment unavailability not found");
        }
        if (StringUtils.isBlank(voidReason)) {
            throw new APIException("Void reason is required");
        }
        unavailability.setVoided(true);
        unavailability.setVoidReason(voidReason);
        unavailability.setVoidedBy(Context.getAuthenticatedUser());
        unavailability.setDateVoided(new Date());
        appointmentUnavailabilityDao.save(unavailability);
    }
}
