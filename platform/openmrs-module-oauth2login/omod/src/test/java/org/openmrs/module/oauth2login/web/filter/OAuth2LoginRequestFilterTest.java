/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.oauth2login.web.filter;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import javax.servlet.FilterChain;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import javax.servlet.http.HttpSession;

import org.junit.Before;
import org.junit.After;
import org.junit.Test;
import org.mockito.MockedStatic;
import org.mockito.Mockito;
import org.openmrs.User;
import org.openmrs.api.context.Context;
import org.openmrs.api.context.UserContext;
import org.openmrs.module.oauth2login.OAuth2LoginConstants;
import org.openmrs.module.oauth2login.web.controller.OAuth2IntegrationTest;
import org.springframework.mock.web.MockHttpServletRequest;

public class OAuth2LoginRequestFilterTest {
	
	private final OAuth2LogoutFilter filter = new OAuth2LogoutFilter();
	
	private MockedStatic<Context> context;
	
	@Before
	public void setup() {
		context = Mockito.mockStatic(Context.class);
		OAuth2IntegrationTest.initPathInSystemProperties("Keycloak");
	}
	
	@After
	public void tearDown() {
		context.close();
	}
	
	@Test
	public void defaultLogoutUri_shouldRedirectToLogoutUri() throws Exception {
		// setup
		MockHttpServletRequest request = new MockHttpServletRequest();
		HttpServletResponse response = mock(HttpServletResponse.class);
		FilterChain chain = mock(FilterChain.class);
		
		// replay
		request.setServletPath("/logout");
		filter.doFilter(request, response, chain);
		
		// verify
		verify(response, times(1)).sendRedirect("/oauth2logout");
		verifyNoInteractions(chain);
	}
	
	@Test
	public void logoutUri_shouldRedirectToLoginUri() throws Exception {
		// setup
		HttpServletRequest request = mock(HttpServletRequest.class);
		HttpSession session = mock(HttpSession.class);
		when(session.getAttribute("manual-logout")).thenReturn("true");
		when(request.getContextPath()).thenReturn("");
		
		when(request.getSession(false)).thenReturn(session);
		//		when(request.getServletPath()).thenReturn("/oauth2logout");
		HttpServletResponse response = mock(HttpServletResponse.class);
		FilterChain chain = mock(FilterChain.class);
		
		filter.doFilter(request, response, chain);
		
		verify(response, times(1)).sendRedirect("/oauth2logout");
		verifyNoInteractions(chain);
	}
	
	@Test
	public void secureUri_shouldBeLeftToAuthenticationModuleWhenNotAuthenticated() throws Exception {
		// setup
		MockHttpServletRequest request = new MockHttpServletRequest();
		HttpServletResponse response = mock(HttpServletResponse.class);
		FilterChain chain = mock(FilterChain.class);
		
		Context.setUserContext(new UserContext(null));
		context.when(Context::isAuthenticated).thenReturn(false);
		
		// replay
		request.setServletPath("/getPatient");
		filter.doFilter(request, response, chain);
		
		// verify
		verify(response, never()).sendRedirect(any(String.class));
		verify(chain).doFilter(request, response);
	}
	
	@Test
	public void servletHandledPath_shouldProceedWhenNotAuthenticated() throws Exception {
		// setup
		MockHttpServletRequest request = new MockHttpServletRequest();
		HttpServletResponse response = mock(HttpServletResponse.class);
		FilterChain chain = mock(FilterChain.class);
		
		Context.setUserContext(new UserContext(null));
		context.when(Context::isAuthenticated).thenReturn(false);
		
		// replay
		request.setServletPath("/oauth2login");
		filter.doFilter(request, response, chain);
		
		// verify
		verify(response, never()).sendRedirect(any(String.class));
		verify(chain, times(1)).doFilter(request, response);
	}
	
	@Test
	public void requestUriHandledUri_shouldProceedWhenNotAuthenticated() throws Exception {
		// setup
		MockHttpServletRequest request = new MockHttpServletRequest();
		HttpServletResponse response = mock(HttpServletResponse.class);
		FilterChain chain = mock(FilterChain.class);
		
		Context.setUserContext(new UserContext(null));
		context.when(Context::isAuthenticated).thenReturn(false);
		
		// replay
		request.setRequestURI("/openmrs/ws/rest/v1/session");
		request.setContextPath("/openmrs");
		filter.doFilter(request, response, chain);
		
		// verify
		verify(response, never()).sendRedirect(any(String.class));
		verify(chain, times(1)).doFilter(request, response);
	}
	
	@Test
	public void secureUri_shouldProceedWhenAuthenticated() throws Exception {
		// setup
		MockHttpServletRequest request = new MockHttpServletRequest();
		HttpServletResponse response = mock(HttpServletResponse.class);
		FilterChain chain = mock(FilterChain.class);
		
		Context.setUserContext(new UserContext(null));
		context.when(Context::isAuthenticated).thenReturn(true);
		
		// replay
		request.setServletPath("/getPatient");
		filter.doFilter(request, response, chain);
		
		// verify
		verify(response, never()).sendRedirect(any(String.class));
		verify(chain, times(1)).doFilter(request, response);
	}
	
	@Test
	public void doFilter_shouldRedirectToLogoutUriForLegacyUiRequests() throws Exception {
		MockHttpServletRequest request = new MockHttpServletRequest();
		HttpServletResponse response = mock(HttpServletResponse.class);
		FilterChain chain = mock(FilterChain.class);
		
		request.setServletPath("/ms");
		request.setRequestURI("/ms/logout");
		filter.doFilter(request, response, chain);
		
		verify(response).sendRedirect("/oauth2logout");
		verifyNoInteractions(chain);
	}
	
	@Test
	public void doFilter_shouldSetLocationHeaderToRedirectUrlRestLogoutRequest() throws Exception {
		final String idToken = "myToken";
		User user = new User();
		user.setUserProperty(OAuth2LoginConstants.USER_PROP_ID_TOKEN, idToken);
		context.when(Context::getAuthenticatedUser).thenReturn(user);
		MockHttpServletRequest request = new MockHttpServletRequest();
		HttpServletResponse response = mock(HttpServletResponse.class);
		FilterChain chain = mock(FilterChain.class);
		
		request.setServletPath("/ws");
		request.setRequestURI("/ws/rest/v1/session");
		request.setMethod("DELETE");
		filter.doFilter(request, response, chain);
		
		verify(chain).doFilter(request, response);
		verify(response).setHeader("Location",
		    "http://localhost:8081/auth/realms/demo/protocol/openid-connect/logout?id_token_hint=" + idToken);
	}
}
