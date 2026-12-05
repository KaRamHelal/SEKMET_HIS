/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 */
package org.openmrs.module.oauth2login.authscheme;

import static org.hamcrest.MatcherAssert.assertThat;
import static org.hamcrest.Matchers.equalTo;
import static org.hamcrest.Matchers.is;
import static org.hamcrest.Matchers.nullValue;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.mockStatic;
import static org.mockito.Mockito.when;
import static org.openmrs.module.oauth2login.OAuth2LoginConstants.OAUTH_PROP_BEAN_NAME;
import static org.openmrs.module.oauth2login.authscheme.KeycloakOAuth2WebAuthenticationScheme.AUTHORIZATION_HEADER;
import static org.openmrs.module.oauth2login.authscheme.KeycloakOAuth2WebAuthenticationScheme.JWT_ASSERTION_HEADER;

import java.util.Collections;
import java.util.Properties;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.openmrs.api.context.ContextAuthenticationException;
import org.openmrs.api.context.Context;
import org.openmrs.module.authentication.AuthenticationCredentials;
import org.openmrs.module.authentication.web.AuthenticationSession;
import org.openmrs.module.oauth2login.web.JwtUtils;
import org.mockito.MockedStatic;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.impl.DefaultClaims;

public class KeycloakOAuth2WebAuthenticationSchemeTest {
	
	private AuthenticationSession session;
	
	private MockedStatic<Context> context;
	
	private MockedStatic<JwtUtils> jwtUtils;
	
	private KeycloakOAuth2WebAuthenticationScheme scheme;
	
	@Before
	public void setUp() {
		session = mock(AuthenticationSession.class);
		context = mockStatic(Context.class);
		jwtUtils = mockStatic(JwtUtils.class);
		scheme = new KeycloakOAuth2WebAuthenticationScheme();
	}
	
	@After
	public void tearDown() {
		jwtUtils.close();
		context.close();
	}
	
	@Test
	public void getCredentials_shouldReturnVerifiedServiceAccountCredentialsForBearerJwt() {
		String token = "header.payload.signature";
		Properties properties = new Properties();
		properties.setProperty(UserInfo.PROP_USERNAME, "preferred_username");
		Claims claims = new DefaultClaims(Collections.singletonMap("preferred_username", "service-user"));
		when(session.getRequestHeader(AUTHORIZATION_HEADER)).thenReturn("Bearer " + token);
		context.when(() -> Context.getRegisteredComponent(OAUTH_PROP_BEAN_NAME, Properties.class))
		        .thenReturn(properties);
		jwtUtils.when(() -> JwtUtils.parseAndVerifyToken(token, properties)).thenReturn(claims);
	
		OAuth2TokenCredentials credentials = (OAuth2TokenCredentials) scheme.getCredentials(session);

		assertThat(credentials.isServiceAccount(), is(true));
		assertThat(credentials.getClientName(), equalTo("service-user"));
	}
	
	@Test
	public void getCredentials_shouldUseDedicatedServiceAccountMappingWithoutMutatingSharedProperties() {
		String token = "header.payload.signature";
		Properties properties = new Properties();
		properties.setProperty(UserInfo.PROP_USERNAME, "preferred_username");
		properties.setProperty(UserInfo.PROP_USERNAME_SERVICE_ACCOUNT, "client_id");
		Claims claims = new DefaultClaims(Collections.singletonMap("client_id", "service-user"));
		when(session.getRequestHeader(JWT_ASSERTION_HEADER)).thenReturn(token);
		context.when(() -> Context.getRegisteredComponent(OAUTH_PROP_BEAN_NAME, Properties.class))
		        .thenReturn(properties);
		jwtUtils.when(() -> JwtUtils.parseAndVerifyToken(eq(token),
		        org.mockito.ArgumentMatchers.argThat(candidate -> "client_id".equals(candidate.getProperty(UserInfo.PROP_USERNAME)))))
		        .thenReturn(claims);

		OAuth2TokenCredentials credentials = (OAuth2TokenCredentials) scheme.getCredentials(session);

		assertThat(credentials.getClientName(), equalTo("service-user"));
		assertThat(properties.getProperty(UserInfo.PROP_USERNAME), equalTo("preferred_username"));
	}
	
	@Test(expected = ContextAuthenticationException.class)
	public void getCredentials_shouldRejectJwtWhenVerificationFails() {
		String token = "header.payload.signature";
		Properties properties = new Properties();
		when(session.getRequestHeader(AUTHORIZATION_HEADER)).thenReturn("Bearer " + token);
		context.when(() -> Context.getRegisteredComponent(OAUTH_PROP_BEAN_NAME, Properties.class))
		        .thenReturn(properties);
		jwtUtils.when(() -> JwtUtils.parseAndVerifyToken(token, properties)).thenThrow(new Exception("invalid token"));
		
		scheme.getCredentials(session);
	}
	
	@Test
	public void getCredentials_shouldIgnoreNonBearerAndNonJwtHeaders() {
		when(session.getRequestHeader(AUTHORIZATION_HEADER)).thenReturn("Basic credential");
		when(session.getRequestHeader(JWT_ASSERTION_HEADER)).thenReturn("not-a-jwt");
		
		AuthenticationCredentials credentials = scheme.getCredentials(session);
		
		assertThat(credentials, nullValue());
		context.verifyNoInteractions();
		jwtUtils.verifyNoInteractions();
	}
}
