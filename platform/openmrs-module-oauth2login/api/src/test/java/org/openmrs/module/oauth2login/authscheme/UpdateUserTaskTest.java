package org.openmrs.module.oauth2login.authscheme;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertSame;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.Arrays;
import java.util.Set;

import org.junit.Test;
import org.openmrs.Role;
import org.openmrs.User;
import org.openmrs.api.UserService;

public class UpdateUserTaskTest {
	
	@Test
	public void resolveRoles_shouldResolveEveryRequiredNativeRole() {
		UserService userService = mock(UserService.class);
		Role doctor = new Role("Organizational: Doctor");
		Role prescriber = new Role("Prescribing Clinician");
		when(userService.getRole("Organizational: Doctor")).thenReturn(doctor);
		when(userService.getRole("Prescribing Clinician")).thenReturn(prescriber);
		
		Set<Role> result = UpdateUserTask.resolveRoles(userService,
		    Arrays.asList("Organizational: Doctor", "Prescribing Clinician"));
		
		assertEquals(2, result.size());
	}
	
	@Test(expected = IllegalArgumentException.class)
	public void resolveRoles_shouldRejectTheCompleteAssignmentWhenAnyRoleIsMissing() {
		UserService userService = mock(UserService.class);
		when(userService.getRole("Organizational: Doctor")).thenReturn(new Role("Organizational: Doctor"));
		when(userService.getRole("SEKMET omitted role")).thenReturn(null);
		
		UpdateUserTask.resolveRoles(userService, Arrays.asList("Organizational: Doctor", "SEKMET omitted role"));
	}
	
	@Test
	public void run_shouldReResolveRolesInsideTheDaemonContext() {
		UserService userService = mock(UserService.class);
		UserInfo userInfo = mock(UserInfo.class);
		User user = new User();
		Role requestRole = new Role("Organizational: Doctor");
		Role daemonRole = new Role("Organizational: Doctor");
		
		when(userInfo.getRoleNames()).thenReturn(Arrays.asList("Organizational: Doctor"));
		when(userInfo.getUsername()).thenReturn("sekmet-50");
		when(userInfo.getOpenmrsUser()).thenReturn(user);
		when(userService.getUserByUsername("sekmet-50")).thenReturn(user);
		when(userService.getRole("Organizational: Doctor")).thenReturn(requestRole, daemonRole);
		
		new UpdateUserTask(userService, userInfo).run();
		
		verify(userService, times(2)).getRole("Organizational: Doctor");
		assertSame(daemonRole, user.getRoles().iterator().next());
	}
}
