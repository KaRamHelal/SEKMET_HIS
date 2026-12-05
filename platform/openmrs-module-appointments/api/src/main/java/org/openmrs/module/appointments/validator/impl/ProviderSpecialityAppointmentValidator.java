package org.openmrs.module.appointments.validator.impl;

import java.util.HashSet;
import java.util.List;
import java.util.Set;

import org.openmrs.Provider;
import org.openmrs.ProviderAttribute;
import org.openmrs.User;
import org.openmrs.api.UserService;
import org.openmrs.module.appointments.model.Appointment;
import org.openmrs.module.appointments.model.AppointmentProvider;
import org.openmrs.module.appointments.model.Speciality;
import org.openmrs.module.appointments.validator.AppointmentValidator;

/** Keeps physician booking within the specialties assigned to the native Provider, once any are assigned. */
public class ProviderSpecialityAppointmentValidator implements AppointmentValidator {

    private UserService userService;

    public void setUserService(UserService userService) {
        this.userService = userService;
    }

    @Override
    public void validate(Appointment appointment, List<String> errors) {
        if (appointment.getService() == null || appointment.getProviders() == null) {
            return;
        }
        Speciality speciality = appointment.getService().getSpeciality();
        if (speciality == null) {
            return;
        }
        if (Boolean.TRUE.equals(speciality.getVoided())) {
            errors.add("Appointment service speciality is inactive");
            return;
        }
        for (AppointmentProvider assignment : appointment.getProviders()) {
            Provider provider = assignment.getProvider();
            if (Boolean.TRUE.equals(assignment.getVoided()) || provider == null || !isPhysician(provider)) {
                continue;
            }
            // A physician with no specialty assigned yet may still be booked (HIS-0020 D228).
            Set<String> assigned = assignedSpecialities(provider);
            if (!assigned.isEmpty() && !assigned.contains(speciality.getUuid())) {
                errors.add("Selected provider is not assigned to the appointment service speciality");
            }
        }
    }

    private boolean isPhysician(Provider provider) {
        for (User user : userService.getUsersByPerson(provider.getPerson(), false)) {
            if (user.hasRole("Organizational: Doctor") || user.hasRole("Organizational: Radiologist")) {
                return true;
            }
        }
        return false;
    }

    private Set<String> assignedSpecialities(Provider provider) {
        Set<String> result = new HashSet<>();
        for (ProviderAttribute attribute : provider.getActiveAttributes()) {
            if (attribute.getAttributeType() != null &&
                    ("primary_speciality".equals(attribute.getAttributeType().getName())
                            || "additional_specialities".equals(attribute.getAttributeType().getName()))) {
                result.add(String.valueOf(attribute.getValue()));
            }
        }
        return result;
    }
}
