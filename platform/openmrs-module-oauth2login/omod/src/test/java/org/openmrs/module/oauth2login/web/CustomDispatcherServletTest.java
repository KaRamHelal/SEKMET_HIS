/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.oauth2login.web;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import javax.servlet.Servlet;
import javax.servlet.ServletContext;

import org.junit.Assert;
import org.junit.Test;

public class CustomDispatcherServletTest {
	
	@Test
	public void shouldDeferRegistrationWhenTheServletContextIsAlreadyInitialised() {
		// OpenMRS's first start on an empty database runs after Tomcat initialised the
		// servlet context, which then refuses registrations; the next start registers.
		ServletContext servletContext = mock(ServletContext.class);
		when(servletContext.addServlet(anyString(), any(Servlet.class))).thenThrow(new IllegalStateException(
		        "Servlets cannot be added to context [/openmrs] as the context has been initialised"));
		
		new CustomDispatcherServlet().setServletContext(servletContext);
		
		verify(servletContext, never()).addFilter(anyString(), any(javax.servlet.Filter.class));
	}
	
	@Test
	public void shouldFailWhenTheServletCannotBeRegisteredForAnyOtherReason() {
		ServletContext servletContext = mock(ServletContext.class);
		when(servletContext.addServlet(anyString(), any(Servlet.class))).thenReturn(null);
		
		try {
			new CustomDispatcherServlet().setServletContext(servletContext);
			Assert.fail("a missing servlet registration must stop the module");
		}
		catch (IllegalStateException expected) {
			Assert.assertTrue(expected.getMessage().contains("Could not register"));
		}
	}
}
