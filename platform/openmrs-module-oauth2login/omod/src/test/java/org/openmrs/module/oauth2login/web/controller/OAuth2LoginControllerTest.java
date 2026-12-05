/*
 * Copyright (C) Amiyul LLC - All Rights Reserved
 *
 * This source code is protected under international copyright law. All rights
 * reserved and protected by the copyright holder.
 *
 * This file is confidential and only available to authorized individuals with the
 * permission of the copyright holder. If you encounter this file and do not have
 * permission, please contact the copyright holder and delete this file.
 */
package org.openmrs.module.oauth2login.web.controller;

import java.util.HashMap;
import java.util.Map;
import java.util.Properties;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpSession;

import org.junit.Assert;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.mockito.Mock;
import org.mockito.MockedConstruction;
import org.mockito.MockedStatic;
import org.mockito.Mockito;
import org.mockito.junit.MockitoJUnitRunner;
import org.openmrs.Person;
import org.openmrs.ProviderRole;
import org.openmrs.User;
import org.openmrs.api.AdministrationService;
import org.openmrs.api.PersonService;
import org.openmrs.api.ProviderService;
import org.openmrs.api.UserService;
import org.openmrs.api.context.Context;
import org.openmrs.api.context.ContextAuthenticationException;
import org.openmrs.module.oauth2login.OAuth2LoginConstants;
import org.openmrs.module.oauth2login.authscheme.UserInfo;
import org.openmrs.module.authentication.AuthenticationConfig;
import org.openmrs.module.authentication.web.AuthenticationSession;
import org.openmrs.module.authentication.web.WebAuthenticationScheme;
import org.openmrs.util.PrivilegeConstants;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.security.oauth2.client.OAuth2RestOperations;
import org.springframework.security.oauth2.common.OAuth2AccessToken;

@RunWith(MockitoJUnitRunner.class)
public class OAuth2LoginControllerTest {
	
	@Mock
	private OAuth2RestOperations mockTemplate;
	
	@Mock
	private OAuth2AccessToken mockAccessToken;
	
	@Mock
	private ProviderService mockProviderService;
	
	@Mock
	private PersonService mockPersonService;
	
	@Mock
	private UserService mockUserService;
	
	@Mock
	private AdministrationService mockAdminService;
	
	private OAuth2LoginController controller;
	
	@Test
	public void login_shouldStoreTheIdTokenAsAUserProperty() {
		final String idToken = "myToken";
		final String userInfUri = "http://test/userinfo";
		Map<String, Object> additionalInfo = new HashMap();
		additionalInfo.put("id_token", idToken);
		Mockito.when(mockAccessToken.getAdditionalInformation()).thenReturn(additionalInfo);
		Mockito.when(mockTemplate.getAccessToken()).thenReturn(mockAccessToken);
		User user = new User();
		user.setPerson(new Person());
		controller = new OAuth2LoginController();
		Properties oauth2Props = new Properties();
		ReflectionTestUtils.setField(controller, "oauth2Props", oauth2Props);
		ReflectionTestUtils.setField(controller, "userInfoUri", userInfUri);
		ReflectionTestUtils.setField(controller, "restTemplate", mockTemplate);
		ReflectionTestUtils.setField(controller, "ps", mockProviderService);
		ReflectionTestUtils.setField(controller, "personService", mockPersonService);
		ReflectionTestUtils.setField(controller, "userService", mockUserService);
		// no provider speciality attribute types exist: the sign-in must still succeed (HIS-0020 D228)
		HttpServletRequest request = Mockito.mock(HttpServletRequest.class);
		WebAuthenticationScheme scheme = Mockito.mock(WebAuthenticationScheme.class);
		try (MockedStatic<Context> context = Mockito.mockStatic(Context.class);
		        MockedStatic<AuthenticationConfig> authenticationConfig = Mockito.mockStatic(AuthenticationConfig.class);
		        MockedConstruction<AuthenticationSession> sessions = Mockito.mockConstruction(AuthenticationSession.class)) {
			context.when(Context::isAuthenticated).thenReturn(true);
			context.when(Context::getAuthenticatedUser).thenReturn(user);
			context.when(Context::getAdministrationService).thenReturn(mockAdminService);
			authenticationConfig.when(AuthenticationConfig::getAuthenticationScheme).thenReturn(scheme);

			controller.login(request);

			Assert.assertEquals(idToken, user.getUserProperty(OAuth2LoginConstants.USER_PROP_ID_TOKEN));
			Mockito.verify(sessions.constructed().get(0)).regenerateHttpSession();
			context.verify(() -> Context.addProxyPrivilege(PrivilegeConstants.GET_GLOBAL_PROPERTIES), Mockito.times(2));
			context.verify(() -> Context.removeProxyPrivilege(PrivilegeConstants.GET_GLOBAL_PROPERTIES), Mockito.times(2));
		}
	}
	
	@Test
	public void oauthReturnToUrl_shouldSurviveTheAuthorizationRoundTripAndRemainOnTheClinicalOrigin() {
		controller = new OAuth2LoginController();
		HttpServletRequest initialRequest = Mockito.mock(HttpServletRequest.class);
		HttpServletRequest callbackRequest = Mockito.mock(HttpServletRequest.class);
		HttpSession session = Mockito.mock(HttpSession.class);
		String returnToUrl = "/home/service-queues?queue=triage";
		Mockito.when(initialRequest.getParameter("returnToUrl")).thenReturn(returnToUrl);
		Mockito.when(initialRequest.getSession()).thenReturn(session);
		Mockito.when(callbackRequest.getSession(false)).thenReturn(session);
		Mockito.when(session.getAttribute("oauth2login.returnToUrl")).thenReturn(returnToUrl);
		Mockito.when(mockAdminService.getGlobalProperty("oauth2login.returnUriBase"))
		        .thenReturn("https://sekmet-clinical.example.org");

		try (MockedStatic<Context> context = Mockito.mockStatic(Context.class)) {
			context.when(Context::getAdministrationService).thenReturn(mockAdminService);

			ReflectionTestUtils.invokeMethod(controller, "captureReturnToUrl", initialRequest);
			String redirectUri = ReflectionTestUtils.invokeMethod(controller, "getRedirectUri", callbackRequest);

			Mockito.verify(session).setAttribute("oauth2login.returnToUrl", returnToUrl);
			Mockito.verify(session).removeAttribute("oauth2login.returnToUrl");
			Assert.assertEquals("https://sekmet-clinical.example.org/home/service-queues?queue=triage", redirectUri);
		}
	}
	
	@Test
	public void oauthReturnToUrl_shouldRejectExternalAndAmbiguousPaths() {
		controller = new OAuth2LoginController();
		
		Assert.assertFalse(ReflectionTestUtils.invokeMethod(controller, "isSafeReturnToUrl", "https://evil.example"));
		Assert.assertFalse(ReflectionTestUtils.invokeMethod(controller, "isSafeReturnToUrl", "//evil.example/path"));
		Assert.assertFalse(ReflectionTestUtils.invokeMethod(controller, "isSafeReturnToUrl", "/home/../admin"));
		Assert.assertFalse(ReflectionTestUtils.invokeMethod(controller, "isSafeReturnToUrl", "/home\\admin"));
		Assert.assertFalse(ReflectionTestUtils.invokeMethod(controller, "isSafeReturnToUrl", "/home%2f%2fevil.example"));
		Assert.assertTrue(ReflectionTestUtils.invokeMethod(controller, "isSafeReturnToUrl", "/patient/123/chart"));
	}
	
	@Test
	public void resolveProviderRole_shouldRequireBothTheDedicatedRoleAndCanonicalUuid() {
		controller = new OAuth2LoginController();
		ReflectionTestUtils.setField(controller, "ps", mockProviderService);
		Properties properties = new Properties();
		properties.setProperty(UserInfo.PROP_ROLES, "roles");
		properties.setProperty(UserInfo.PROP_PROVIDER_ROLE_UUID, "provider_role_uuid");
		UserInfo userInfo = new UserInfo(properties, "{\"roles\":[\"Hospital Administrator\",\"Prescribing Clinician\"],"
		        + "\"provider_role_uuid\":\"7d68b81d-aa2f-5fd6-a24b-d1dca6a64ac9\"}");
		ProviderRole providerRole = new ProviderRole();
		providerRole.setName("Prescribing Clinician");
		providerRole.setUuid("7d68b81d-aa2f-5fd6-a24b-d1dca6a64ac9");
		Mockito.when(mockProviderService.getProviderRoleByUuid(providerRole.getUuid())).thenReturn(providerRole);
		
		ProviderRole resolved = ReflectionTestUtils.invokeMethod(controller, "resolveProviderRole", userInfo);
		
		Assert.assertSame(providerRole, resolved);
	}
	
	@Test(expected = ContextAuthenticationException.class)
	public void resolveProviderRole_shouldRejectAUuidWithoutTheDedicatedRole() {
		controller = new OAuth2LoginController();
		ReflectionTestUtils.setField(controller, "ps", mockProviderService);
		Properties properties = new Properties();
		properties.setProperty(UserInfo.PROP_ROLES, "roles");
		properties.setProperty(UserInfo.PROP_PROVIDER_ROLE_UUID, "provider_role_uuid");
		UserInfo userInfo = new UserInfo(properties, "{\"roles\":[\"Hospital Administrator\"],"
		        + "\"provider_role_uuid\":\"7d68b81d-aa2f-5fd6-a24b-d1dca6a64ac9\"}");
		
		ReflectionTestUtils.invokeMethod(controller, "resolveProviderRole", userInfo);
	}
}
