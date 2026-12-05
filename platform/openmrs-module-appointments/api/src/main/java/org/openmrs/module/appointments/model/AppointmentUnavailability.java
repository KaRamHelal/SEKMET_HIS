package org.openmrs.module.appointments.model;

import org.openmrs.BaseOpenmrsData;
import org.openmrs.Location;
import org.openmrs.Provider;

import java.io.Serializable;
import java.util.Date;

public class AppointmentUnavailability extends BaseOpenmrsData implements Serializable {

    private Integer appointmentUnavailabilityId;
    private Location location;
    private AppointmentServiceDefinition service;
    private Provider provider;
    private Date startDateTime;
    private Date endDateTime;

    public Integer getAppointmentUnavailabilityId() {
        return appointmentUnavailabilityId;
    }

    public void setAppointmentUnavailabilityId(Integer appointmentUnavailabilityId) {
        this.appointmentUnavailabilityId = appointmentUnavailabilityId;
    }

    @Override
    public Integer getId() {
        return getAppointmentUnavailabilityId();
    }

    @Override
    public void setId(Integer id) {
        setAppointmentUnavailabilityId(id);
    }

    public Location getLocation() {
        return location;
    }

    public void setLocation(Location location) {
        this.location = location;
    }

    public AppointmentServiceDefinition getService() {
        return service;
    }

    public void setService(AppointmentServiceDefinition service) {
        this.service = service;
    }

    public Provider getProvider() {
        return provider;
    }

    public void setProvider(Provider provider) {
        this.provider = provider;
    }

    public Date getStartDateTime() {
        return startDateTime;
    }

    public void setStartDateTime(Date startDateTime) {
        this.startDateTime = startDateTime;
    }

    public Date getEndDateTime() {
        return endDateTime;
    }

    public void setEndDateTime(Date endDateTime) {
        this.endDateTime = endDateTime;
    }
}
