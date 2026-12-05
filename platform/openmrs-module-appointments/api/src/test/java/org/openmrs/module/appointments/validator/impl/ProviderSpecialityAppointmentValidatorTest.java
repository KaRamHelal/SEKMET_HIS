package org.openmrs.module.appointments.validator.impl;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;

import org.junit.Before;
import org.junit.Test;
import org.openmrs.Person;
import org.openmrs.Provider;
import org.openmrs.ProviderAttribute;
import org.openmrs.ProviderAttributeType;
import org.openmrs.User;
import org.openmrs.api.UserService;
import org.openmrs.module.appointments.model.Appointment;
import org.openmrs.module.appointments.model.AppointmentProvider;
import org.openmrs.module.appointments.model.AppointmentServiceDefinition;
import org.openmrs.module.appointments.model.Speciality;

public class ProviderSpecialityAppointmentValidatorTest {

    private final ProviderSpecialityAppointmentValidator validator = new ProviderSpecialityAppointmentValidator();
    private final UserService userService = mock(UserService.class);
    private final Person person = new Person();
    private final Provider provider = mock(Provider.class);
    private final User user = mock(User.class);

    @Before
    public void setUp() {
        validator.setUserService(userService);
        when(provider.getPerson()).thenReturn(person);
        when(userService.getUsersByPerson(person, false)).thenReturn(Collections.singletonList(user));
    }

    @Test
    public void physicianMayBookPrimaryOrAdditionalSpeciality() {
        when(user.hasRole("Organizational: Doctor")).thenReturn(true);
        List<ProviderAttribute> attributes = Arrays.asList(attribute("primary_speciality", "primary"),
                attribute("additional_specialities", "additional"));
        when(provider.getActiveAttributes()).thenReturn(attributes);
        assertTrue(errorsFor("primary").isEmpty());
        assertTrue(errorsFor("additional").isEmpty());
    }

    @Test
    public void physicianWithoutMatchingAssignmentCannotBeBooked() {
        when(user.hasRole("Organizational: Doctor")).thenReturn(true);
        List<ProviderAttribute> attributes = Collections.singletonList(attribute("primary_speciality", "other"));
        when(provider.getActiveAttributes()).thenReturn(attributes);
        assertEquals(Collections.singletonList("Selected provider is not assigned to the appointment service speciality"),
                errorsFor("required"));
    }

    @Test
    public void physicianWithoutAnyAssignedSpecialityMayBeBooked() {
        when(user.hasRole("Organizational: Doctor")).thenReturn(true);
        when(provider.getActiveAttributes()).thenReturn(Collections.emptyList());
        assertTrue(errorsFor("required").isEmpty());
    }

    @Test
    public void nonPhysicianProviderRetainsExistingDialysisBooking() {
        when(user.hasRole("Organizational: Doctor")).thenReturn(false);
        when(user.hasRole("Organizational: Radiologist")).thenReturn(false);
        assertTrue(errorsFor("general").isEmpty());
    }

    private List<String> errorsFor(String specialityUuid) {
        Speciality speciality = new Speciality();
        speciality.setUuid(specialityUuid);
        AppointmentServiceDefinition service = new AppointmentServiceDefinition();
        service.setSpeciality(speciality);
        AppointmentProvider assignment = new AppointmentProvider();
        assignment.setProvider(provider);
        Appointment appointment = new Appointment();
        appointment.setService(service);
        appointment.setProviders(new HashSet<>(Collections.singletonList(assignment)));
        List<String> errors = new ArrayList<>();
        validator.validate(appointment, errors);
        return errors;
    }

    private ProviderAttribute attribute(String typeName, String value) {
        ProviderAttribute attribute = mock(ProviderAttribute.class);
        ProviderAttributeType type = mock(ProviderAttributeType.class);
        when(attribute.getAttributeType()).thenReturn(type);
        when(type.getName()).thenReturn(typeName);
        when(attribute.getValue()).thenReturn(value);
        return attribute;
    }
}
