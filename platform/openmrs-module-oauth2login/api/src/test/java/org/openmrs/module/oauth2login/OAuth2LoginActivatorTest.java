/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.oauth2login;

import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.mockStatic;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.io.IOException;
import java.util.Properties;

import org.junit.Test;
import org.mockito.MockedStatic;
import org.openmrs.api.context.Context;
import org.openmrs.module.DaemonToken;
import org.openmrs.module.Module;
import org.openmrs.module.ModuleException;
import org.openmrs.module.ModuleFactory;
import org.openmrs.module.authentication.AuthenticationConfig;
import org.openmrs.module.oauth2login.authscheme.OAuth2UserInfoAuthenticator;

public class OAuth2LoginActivatorTest {
	
	@Test
	public void started_shouldPassTheModuleDaemonTokenToTheUserInfoAuthenticator() {
		DaemonToken daemonToken = mock(DaemonToken.class);
		OAuth2UserInfoAuthenticator authenticator = mock(OAuth2UserInfoAuthenticator.class);
		OAuth2LoginActivator activator = new OAuth2LoginActivator();
		activator.setDaemonToken(daemonToken);

		try (MockedStatic<Context> context = mockStatic(Context.class);
		        MockedStatic<ModuleFactory> moduleFactory = mockStatic(ModuleFactory.class);
		        MockedStatic<AuthenticationConfig> authenticationConfig = mockStatic(AuthenticationConfig.class)) {
			context.when(() -> Context.getRegisteredComponent(OAuth2LoginConstants.USER_INFO_AUTHENTICATOR_COMPONENT,
			    OAuth2UserInfoAuthenticator.class)).thenReturn(authenticator);

			activator.started();

			verify(authenticator).setDaemonToken(daemonToken);
		}
	}
	
	@Test
	public void willStart_shouldUnloadModuleIfOAuth2IsDisabled() throws IOException {
		Properties properties = mock(Properties.class);
		Module module = mock(Module.class);
		when(properties.getProperty(OAuth2LoginConstants.OAUTH2_ENABLED_PROPERTY, "true")).thenReturn("false");

		try (MockedStatic<PropertyUtils> propertyUtils = mockStatic(PropertyUtils.class);
		        MockedStatic<ModuleFactory> moduleFactory = mockStatic(ModuleFactory.class)) {
			propertyUtils.when(PropertyUtils::getOAuth2Properties).thenReturn(properties);
			moduleFactory.when(() -> ModuleFactory.getModuleById(OAuth2LoginConstants.MODULE_ARTIFACT_ID))
			        .thenReturn(module);

			new OAuth2LoginActivator().willStart();

			moduleFactory.verify(() -> ModuleFactory.unloadModule(module));
			moduleFactory.verify(() -> ModuleFactory.stopModule(module), org.mockito.Mockito.never());
		}
	}
	
	@Test
	public void willStart_shouldNotChangeModuleLifecycleIfOAuth2IsEnabled() throws IOException {
		Properties properties = mock(Properties.class);
		when(properties.getProperty(OAuth2LoginConstants.OAUTH2_ENABLED_PROPERTY, "true")).thenReturn("true");

		try (MockedStatic<PropertyUtils> propertyUtils = mockStatic(PropertyUtils.class);
		        MockedStatic<ModuleFactory> moduleFactory = mockStatic(ModuleFactory.class)) {
			propertyUtils.when(PropertyUtils::getOAuth2Properties).thenReturn(properties);

			new OAuth2LoginActivator().willStart();

			moduleFactory.verifyNoInteractions();
		}
	}
	
	@Test
	public void willStart_shouldStopAndUnloadModuleIfModuleIsAlreadyStarted() throws IOException {
		Properties properties = mock(Properties.class);
		Module module = mock(Module.class);
		when(properties.getProperty(OAuth2LoginConstants.OAUTH2_ENABLED_PROPERTY, "true")).thenReturn("false");

		try (MockedStatic<PropertyUtils> propertyUtils = mockStatic(PropertyUtils.class);
		        MockedStatic<ModuleFactory> moduleFactory = mockStatic(ModuleFactory.class)) {
			propertyUtils.when(PropertyUtils::getOAuth2Properties).thenReturn(properties);
			moduleFactory.when(() -> ModuleFactory.isModuleStarted(OAuth2LoginConstants.MODULE_ARTIFACT_ID))
			        .thenReturn(true);
			moduleFactory.when(() -> ModuleFactory.getModuleById(OAuth2LoginConstants.MODULE_ARTIFACT_ID))
			        .thenReturn(module);

			new OAuth2LoginActivator().willStart();

			moduleFactory.verify(() -> ModuleFactory.isModuleStarted(OAuth2LoginConstants.MODULE_ARTIFACT_ID));
			moduleFactory.verify(() -> ModuleFactory.stopModule(module));
			moduleFactory.verify(() -> ModuleFactory.unloadModule(module));
		}
	}
	
	@Test(expected = ModuleException.class)
	public void willStart_shouldThrowModuleExceptionIfPropertiesFileCannotBeLoaded() throws IOException {
		try (MockedStatic<PropertyUtils> propertyUtils = mockStatic(PropertyUtils.class)) {
			propertyUtils.when(PropertyUtils::getOAuth2Properties).thenThrow(new IOException());

			new OAuth2LoginActivator().willStart();
		}
	}
}
