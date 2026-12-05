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

import java.util.EnumSet;
import java.util.Set;

import javax.servlet.DispatcherType;
import javax.servlet.FilterRegistration.Dynamic;
import javax.servlet.ServletContext;
import javax.servlet.ServletRegistration;

import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;
import org.openmrs.module.oauth2login.OAuth2LoginConstants;
import org.springframework.stereotype.Component;
import org.springframework.web.context.ServletContextAware;
import org.springframework.web.context.support.XmlWebApplicationContext;
import org.springframework.web.filter.DelegatingFilterProxy;
import org.springframework.web.servlet.DispatcherServlet;
import org.springframework.web.servlet.FrameworkServlet;

/**
 * See 'Limitations' and 'Alternatives' at the below wiki page.
 * 
 * @see <a href="https://wiki.openmrs.org/display/docs/Module+Servlets">OpenMRS documentation
 *      related to Module and Servlets</a>
 */
@Component
public class CustomDispatcherServlet implements ServletContextAware {
	
	private final Log log = LogFactory.getLog(getClass());
	
	@Override
	public void setServletContext(ServletContext servletContext) {
		
		try {
			XmlWebApplicationContext appContext = new XmlWebApplicationContext();
			appContext.setConfigLocation("classpath*:/" + OAuth2LoginConstants.MODULE_ARTIFACT_ID
			        + "/webApplicationContext.xml");
			final String servletName = OAuth2LoginConstants.MODULE_ARTIFACT_ID;
			
			ServletRegistration.Dynamic servletReg;
			try {
				servletReg = servletContext.addServlet(servletName, new DispatcherServlet(appContext));
			}
			catch (IllegalStateException initialised) {
				// OpenMRS's first start on an empty database runs after the container has
				// initialised the servlet context, which then refuses registrations (the
				// case LegacyUI's registrar also defers). The next start registers through
				// Listener.contextInitialized(); the release lifecycle performs that one
				// restart and requires the endpoint (HIS-0020 D209).
				log.warn("OAUTH2LOGIN_REGISTRATION=DEFERRED reason=servlet-context-initialised: "
				        + initialised.getMessage());
				return;
			}
			if (servletReg == null) {
				throw new IllegalStateException("Servlet registration already exists: " + servletName);
			}
			Set<String> mappingConflicts = servletReg.addMapping("/oauth2login");
			if (!mappingConflicts.isEmpty()) {
				throw new IllegalStateException("Servlet mapping is already owned: " + mappingConflicts);
			}
			servletReg.setLoadOnStartup(1);
			
			log.info("Servlet '" + servletName + "' with webModuleApplicationContext config added successfully.");
			
			DelegatingFilterProxy securityFilter = new DelegatingFilterProxy("springSecurityFilterChain");
			securityFilter.setContextAttribute(FrameworkServlet.SERVLET_CONTEXT_PREFIX + servletName);
			Dynamic filter = servletContext.addFilter("oauth2loginSpringSecurityFilterChain", securityFilter);
			if (filter == null) {
				throw new IllegalStateException("OAuth2 login security filter registration already exists");
			}
			filter.addMappingForUrlPatterns(EnumSet.of(DispatcherType.REQUEST), true, "/oauth2login", "/oauth2logout");
			
			log.info("Filter 'oauth2loginSpringSecurityFilterChain' added successfully.");
		}
		catch (Exception ex) {
			throw new IllegalStateException("Could not register the OAuth2 login servlet and security filter", ex);
		}
	}
}
