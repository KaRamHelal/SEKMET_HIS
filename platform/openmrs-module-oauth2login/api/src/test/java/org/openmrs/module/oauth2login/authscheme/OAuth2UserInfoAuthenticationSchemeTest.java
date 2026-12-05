/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.oauth2login.authscheme;

import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;
import static org.mockito.Mockito.any;
import static org.mockito.Mockito.anyList;
import static org.mockito.Mockito.anyString;
import static org.mockito.Mockito.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.mockStatic;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.Arrays;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.atomic.AtomicBoolean;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.MockedStatic;
import org.mockito.junit.MockitoJUnitRunner;
import org.openmrs.Role;
import org.openmrs.User;
import org.openmrs.api.UserService;
import org.openmrs.api.context.Authenticated;
import org.openmrs.api.context.ContextAuthenticationException;
import org.openmrs.api.context.Daemon;
import org.openmrs.api.db.ContextDAO;
import org.openmrs.module.DaemonToken;

@RunWith(MockitoJUnitRunner.class)
public class OAuth2UserInfoAuthenticationSchemeTest {
	
	@InjectMocks
	private OAuth2UserInfoAuthenticator authenticator;
	
	@Mock
	private ContextDAO contextDAO;
	
	@Mock
	private UserService userService;
	
	@Mock
	private UserInfo userInfo;
	
	@Mock
	private DaemonToken daemonToken;
	
	private OAuth2TokenCredentials credentials;
	
	@Before
	public void setup() {
		authenticator.setDaemonToken(daemonToken);
		credentials = mock(OAuth2TokenCredentials.class);
		when(credentials.getClientName()).thenReturn("tester");
		when(credentials.getUserInfo()).thenReturn(userInfo);
		when(credentials.getAuthenticationScheme()).thenReturn("oauth2");
	}
	
	@Test
	public void authenticate_shouldSynchronouslyUpdateExistingUserAsDaemon() throws Exception {
		User existingUser = new User();
		AtomicBoolean projectionCompleted = new AtomicBoolean(false);
		when(contextDAO.getUserByUsername("tester")).thenAnswer(invocation -> {
			assertTrue("The request must load the user only after daemon projection", projectionCompleted.get());
			return existingUser;
		});
		when(userInfo.getUsername()).thenReturn("tester");
		when(userInfo.getOpenmrsUser()).thenReturn(existingUser);
		when(userInfo.getRoleNames()).thenReturn(Arrays.asList("Provider"));
		when(userService.getUserByUsername("tester")).thenReturn(existingUser);
		when(userService.getRole("Provider")).thenReturn(new Role("Provider"));

		try (MockedStatic<Daemon> daemon = mockStatic(Daemon.class)) {
			daemon.when(() -> Daemon.runInDaemonThreadWithoutResult(any(Runnable.class), eq(daemonToken)))
			        .thenAnswer(invocation -> {
				        invocation.<Runnable>getArgument(0).run();
				        projectionCompleted.set(true);
				        return CompletableFuture.completedFuture(null);
			        });

			Authenticated result = authenticator.authenticate(credentials);

			assertNotNull(result);
			verify(userService).saveUser(existingUser);
			daemon.verify(() -> Daemon.runInDaemonThreadWithoutResult(any(Runnable.class), eq(daemonToken)));
		}
	}
	
	@Test
	public void authenticate_shouldCreateNewUserWhenUserDoesNotExist() throws Exception {
		User newUser = new User();
		AtomicBoolean projectionCompleted = new AtomicBoolean(false);
		when(contextDAO.getUserByUsername("tester")).thenAnswer(invocation -> {
			assertTrue("The request must load the user only after daemon projection", projectionCompleted.get());
			return newUser;
		});
		when(userInfo.getOpenmrsUser(anyString())).thenReturn(newUser);
		when(userInfo.getRoleNames()).thenReturn(Arrays.asList("Provider", "Nurse"));
		when(userService.getRole("Provider")).thenReturn(new Role("Provider"));
		when(userService.getRole("Nurse")).thenReturn(new Role("Nurse"));
		
		try (MockedStatic<Daemon> daemon = mockStatic(Daemon.class)) {
			daemon.when(() -> Daemon.runInDaemonThreadWithoutResult(any(Runnable.class), eq(daemonToken)))
			        .thenAnswer(invocation -> {
				        invocation.<Runnable>getArgument(0).run();
				        projectionCompleted.set(true);
				        return CompletableFuture.completedFuture(null);
			        });

			Authenticated result = authenticator.authenticate(credentials);

			verify(contextDAO).createUser(eq(newUser), anyString(), eq(Arrays.asList("Provider", "Nurse")));
			assertNotNull(result);
		}
	}
	
	@Test(expected = ContextAuthenticationException.class)
	public void authenticate_shouldThrowExceptionForInvalidCredentials() {
		authenticator.authenticate(null);
	}
	
	@Test
	@SuppressWarnings("unchecked")
	public void authenticate_shouldSkipUserCreationForServiceAccount() throws Exception {
		when(credentials.isServiceAccount()).thenReturn(true);
		when(contextDAO.getUserByUsername("tester")).thenReturn(new User());
		
		Authenticated result = authenticator.authenticate(credentials);
		
		assertNotNull(result);
		verify(userInfo, never()).getOpenmrsUser(anyString());
		verify(contextDAO, never()).createUser(any(User.class), anyString(), anyList());
	}
}
