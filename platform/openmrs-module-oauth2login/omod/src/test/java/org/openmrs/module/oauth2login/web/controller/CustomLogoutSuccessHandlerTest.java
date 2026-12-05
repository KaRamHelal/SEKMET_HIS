package org.openmrs.module.oauth2login.web.controller;

import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.mockStatic;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;

import java.io.IOException;
import java.util.concurrent.atomic.AtomicBoolean;

import javax.servlet.ServletException;
import javax.servlet.http.HttpServletResponse;

import org.junit.Test;
import org.mockito.MockedStatic;
import org.openmrs.User;
import org.openmrs.api.context.Context;
import org.openmrs.module.oauth2login.OAuth2LoginConstants;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.security.web.RedirectStrategy;

public class CustomLogoutSuccessHandlerTest {
	
	public CustomLogoutSuccessHandlerTest() {
		OAuth2IntegrationTest.initPathInSystemProperties("Keycloak");
	}
	
	@Test
	public void onLogoutSuccess_redirectToLogoutURL() throws IOException, ServletException {
		final String idToken = "myToken";
		//setup
		User user = new User();
		user.setUserProperty(OAuth2LoginConstants.USER_PROP_ID_TOKEN, idToken);
		try (MockedStatic<Context> context = mockStatic(Context.class)) {
			AtomicBoolean loggedOut = new AtomicBoolean(false);
			context.when(Context::getAuthenticatedUser).thenAnswer(invocation -> loggedOut.get() ? null : user);
			context.when(Context::logout).thenAnswer(invocation -> {
				loggedOut.set(true);
				return null;
			});

			CustomLogoutSuccessHandler customLogoutSuccessHandler = new CustomLogoutSuccessHandler();
			RedirectStrategy redirectStrategy = mock(RedirectStrategy.class);
			customLogoutSuccessHandler.setRedirectStrategy(redirectStrategy);
			MockHttpServletRequest request = new MockHttpServletRequest();
			HttpServletResponse response = mock(HttpServletResponse.class);

			customLogoutSuccessHandler.onLogoutSuccess(request, response, null);

			context.verify(Context::logout);
			verify(redirectStrategy).sendRedirect(request, response,
			    "http://localhost:8081/auth/realms/demo/protocol/openid-connect/logout?id_token_hint=" + idToken);
		}
	}
	
	@Test
	public void onLogoutSuccess_clearsLocalSessionWithoutRedirectForFrontChannelLogout() throws Exception {
		try (MockedStatic<Context> context = mockStatic(Context.class)) {
			CustomLogoutSuccessHandler handler = new CustomLogoutSuccessHandler();
			RedirectStrategy redirectStrategy = mock(RedirectStrategy.class);
			handler.setRedirectStrategy(redirectStrategy);
			MockHttpServletRequest request = new MockHttpServletRequest();
			request.addParameter("iss", "https://id.example.org/realms/sekmet");
			request.addParameter("sid", "keycloak-session-id");
			HttpServletResponse response = mock(HttpServletResponse.class);

			handler.onLogoutSuccess(request, response, null);

			context.verify(Context::logout);
			verify(response).setStatus(HttpServletResponse.SC_NO_CONTENT);
			verifyNoInteractions(redirectStrategy);
		}
	}
}
