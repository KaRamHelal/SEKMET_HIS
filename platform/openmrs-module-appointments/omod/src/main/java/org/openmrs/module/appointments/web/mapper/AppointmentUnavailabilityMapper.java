package org.openmrs.module.appointments.web.mapper;

import org.apache.commons.lang.StringUtils;
import org.openmrs.Location;
import org.openmrs.Provider;
import org.openmrs.api.APIException;
import org.openmrs.api.LocationService;
import org.openmrs.api.ProviderService;
import org.openmrs.module.appointments.model.AppointmentServiceDefinition;
import org.openmrs.module.appointments.model.AppointmentUnavailability;
import org.openmrs.module.appointments.search.param.AppointmentUnavailabilitySearchParams;
import org.openmrs.module.appointments.service.AppointmentServiceDefinitionService;
import org.openmrs.module.appointments.web.contract.AppointmentUnavailabilityRequest;
import org.openmrs.module.appointments.web.contract.AppointmentUnavailabilityResponse;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

import java.time.OffsetDateTime;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;

@Component
public class AppointmentUnavailabilityMapper {

    @Autowired
    private LocationService locationService;

    @Autowired
    private ProviderService providerService;

    @Autowired
    private AppointmentServiceDefinitionService appointmentServiceDefinitionService;

    public List<AppointmentUnavailability> fromRequests(List<AppointmentUnavailabilityRequest> requests) {
        if (requests == null || requests.isEmpty()) {
            throw new APIException("Request must contain at least one unavailability block");
        }
        List<AppointmentUnavailability> unavailabilities = new ArrayList<>();
        for (int index = 0; index < requests.size(); index++) {
            unavailabilities.add(fromRequest(requests.get(index), "[" + index + "] "));
        }
        return unavailabilities;
    }

    public AppointmentUnavailabilitySearchParams toSearchParams(String locationUuid, String serviceUuid,
            String providerUuid, String startDateTime, String endDateTime, boolean includeVoided, Integer limit) {
        AppointmentUnavailabilitySearchParams params = new AppointmentUnavailabilitySearchParams();
        params.setLocationUuid(locationUuid);
        params.setServiceUuid(serviceUuid);
        params.setProviderUuid(providerUuid);
        params.setStartDateTime(parseOptionalInstant(startDateTime, "startDateTime"));
        params.setEndDateTime(parseOptionalInstant(endDateTime, "endDateTime"));
        if (params.getStartDateTime() != null && params.getEndDateTime() != null
                && !params.getEndDateTime().after(params.getStartDateTime())) {
            throw new APIException("endDateTime must be after startDateTime");
        }
        params.setIncludeVoided(includeVoided);
        params.setLimit(limit);
        return params;
    }

    public List<AppointmentUnavailabilityResponse> toResponses(List<AppointmentUnavailability> values) {
        List<AppointmentUnavailabilityResponse> responses = new ArrayList<>();
        for (AppointmentUnavailability value : values) {
            responses.add(toResponse(value));
        }
        return responses;
    }

    public AppointmentUnavailabilityResponse toResponse(AppointmentUnavailability value) {
        AppointmentUnavailabilityResponse response = new AppointmentUnavailabilityResponse();
        response.setUuid(value.getUuid());
        if (value.getLocation() != null) {
            response.setLocationUuid(value.getLocation().getUuid());
            response.setLocationName(value.getLocation().getName());
        }
        if (value.getService() != null) {
            response.setServiceUuid(value.getService().getUuid());
            response.setServiceName(value.getService().getName());
        }
        if (value.getProvider() != null) {
            response.setProviderUuid(value.getProvider().getUuid());
            response.setProviderName(value.getProvider().getName());
        }
        response.setStartDateTime(formatInstant(value.getStartDateTime()));
        response.setEndDateTime(formatInstant(value.getEndDateTime()));
        response.setVoided(value.getVoided());
        response.setDateCreated(formatInstant(value.getDateCreated()));
        if (value.getCreator() != null) {
            response.setCreatorName(value.getCreator().getDisplayString());
        }
        return response;
    }

    private AppointmentUnavailability fromRequest(AppointmentUnavailabilityRequest request, String prefix) {
        if (request == null) {
            throw new APIException(prefix + "unavailability block is required");
        }
        AppointmentUnavailability unavailability = new AppointmentUnavailability();
        unavailability.setLocation(resolveLocation(request.getLocationUuid(), prefix));
        unavailability.setService(resolveService(request.getServiceUuid(), prefix));
        unavailability.setProvider(resolveProvider(request.getProviderUuid(), prefix));
        unavailability.setStartDateTime(parseRequiredInstant(request.getStartDateTime(), prefix + "startDateTime"));
        unavailability.setEndDateTime(parseRequiredInstant(request.getEndDateTime(), prefix + "endDateTime"));
        return unavailability;
    }

    private Location resolveLocation(String uuid, String prefix) {
        if (StringUtils.isBlank(uuid)) {
            return null;
        }
        Location location = locationService.getLocationByUuid(uuid);
        if (location == null || location.getRetired()) {
            throw new APIException(prefix + "location is invalid or retired");
        }
        return location;
    }

    private AppointmentServiceDefinition resolveService(String uuid, String prefix) {
        if (StringUtils.isBlank(uuid)) {
            return null;
        }
        AppointmentServiceDefinition service = appointmentServiceDefinitionService.getAppointmentServiceByUuid(uuid);
        if (service == null || service.getVoided()) {
            throw new APIException(prefix + "service is invalid or voided");
        }
        return service;
    }

    private Provider resolveProvider(String uuid, String prefix) {
        if (StringUtils.isBlank(uuid)) {
            return null;
        }
        Provider provider = providerService.getProviderByUuid(uuid);
        if (provider == null || provider.getRetired()) {
            throw new APIException(prefix + "provider is invalid or retired");
        }
        return provider;
    }

    private Date parseRequiredInstant(String value, String fieldName) {
        if (StringUtils.isBlank(value)) {
            throw new APIException(fieldName + " is required");
        }
        return parseInstant(value, fieldName);
    }

    private Date parseOptionalInstant(String value, String fieldName) {
        return StringUtils.isBlank(value) ? null : parseInstant(value, fieldName);
    }

    private Date parseInstant(String value, String fieldName) {
        try {
            return Date.from(OffsetDateTime.parse(value).toInstant());
        } catch (DateTimeParseException exception) {
            throw new APIException(fieldName + " must be an ISO-8601 timestamp with an explicit offset", exception);
        }
    }

    private String formatInstant(Date value) {
        return value == null ? null : value.toInstant().toString();
    }
}
