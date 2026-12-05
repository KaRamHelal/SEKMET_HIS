/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 */
package org.openmrs.module.oauth2login.web.filter;

import java.io.IOException;

import javax.servlet.Filter;
import javax.servlet.FilterChain;
import javax.servlet.FilterConfig;
import javax.servlet.ServletException;
import javax.servlet.ServletRequest;
import javax.servlet.ServletResponse;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import javax.servlet.http.HttpSession;

import org.apache.commons.lang3.StringUtils;
import org.openmrs.module.oauth2login.web.Utils;

/**
 * Owns only OpenMRS-to-Keycloak logout handoff. Authentication challenges are exclusively owned by
 * the Authentication module's filter.
 */
public class OAuth2LogoutFilter implements Filter {
	
	@Override
	public void init(FilterConfig filterConfig) {
	}
	
	@Override
	public void destroy() {
	}
	
	@Override
	public void doFilter(ServletRequest servletRequest, ServletResponse servletResponse, FilterChain chain)
	        throws IOException, ServletException {
		HttpServletRequest request = (HttpServletRequest) servletRequest;
		HttpServletResponse response = (HttpServletResponse) servletResponse;
		String servletPath = StringUtils.defaultString(request.getServletPath());
		String requestUri = StringUtils.removeStart(StringUtils.defaultString(request.getRequestURI()),
		    request.getContextPath());
		
		if (isLogoutRequest(servletPath, requestUri, request)) {
			response.sendRedirect(request.getContextPath() + "/oauth2logout");
			return;
		}
		if ("/ws/rest/v1/session".equals(requestUri) && "DELETE".equals(request.getMethod())) {
			String redirectUrl = Utils.getPostLogoutRedirectUrl(request);
			chain.doFilter(request, response);
			response.setHeader("Location", redirectUrl);
			return;
		}
		chain.doFilter(request, response);
	}
	
	private boolean isLogoutRequest(String path, String uri, HttpServletRequest request) {
		HttpSession session = request.getSession(false);
		return path.equalsIgnoreCase("/logout") || uri.equalsIgnoreCase("/ms/logout")
		        || (session != null && "true".equals(session.getAttribute("manual-logout")));
	}
}
