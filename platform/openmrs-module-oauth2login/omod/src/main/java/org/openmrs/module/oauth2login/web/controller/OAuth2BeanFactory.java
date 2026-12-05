/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.oauth2login.web.controller;

import java.io.IOException;
import java.util.Arrays;
import java.util.Map;
import java.util.Properties;

import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;
import org.openmrs.module.oauth2login.PropertyUtils;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Scope;
import org.springframework.context.annotation.ScopedProxyMode;
import org.springframework.security.oauth2.client.DefaultOAuth2ClientContext;
import org.springframework.security.oauth2.client.OAuth2ClientContext;
import org.springframework.security.oauth2.client.OAuth2RestTemplate;
import org.springframework.security.oauth2.client.filter.OAuth2ClientContextFilter;
import org.springframework.security.oauth2.client.token.AccessTokenRequest;
import org.springframework.security.oauth2.client.token.DefaultAccessTokenRequest;
import org.springframework.security.oauth2.client.token.grant.code.AuthorizationCodeResourceDetails;
import org.springframework.web.client.RestTemplate;

/**
 * @see <a href="https://projects.spring.io/spring-security-oauth/docs/oauth2.html">Spring
 *      Documentation</a>
 * @see <a href="https://stackoverflow.com/a/27882337/321797">stackoverflow related question</a>
 */
@Configuration
public class OAuth2BeanFactory {
	
	protected static final Log LOG = LogFactory.getLog(OAuth2BeanFactory.class);
	
	/**
	 * Accessor to the properties files that contains the OAuth 2 client configuration: - client ID
	 * - client secret - user authorization URI - access token URI and - user info URI
	 */
	@Bean(name = "oauth2.properties")
	public Properties getOAuth2Properties() throws IOException {
		return PropertyUtils.getOAuth2Properties();
	}
	
	@Bean(name = "oauth2.userInfoUri")
	public String getOAuth2UserInfoUri() throws IOException {
		Properties props = getOAuth2Properties();
		return props.getProperty("userInfoUri");
	}
	
	@Bean(name = "oauth2ClientContextFilter")
	public OAuth2ClientContextFilter getOAuth2ClientContextFilter() {
		return new OAuth2ClientContextFilter();
	}
	
	@Bean(name = "accessTokenRequest")
	@Scope(value = "request", proxyMode = ScopedProxyMode.INTERFACES)
	public AccessTokenRequest getAccessTokenRequest(@Value("#{request.parameterMap}") Map<String, String[]> parameters,
	        @Value("#{request.getAttribute('currentUri')}") String currentUri) {
		DefaultAccessTokenRequest request = new DefaultAccessTokenRequest(parameters);
		request.setCurrentUri(currentUri);
		return request;
	}
	
	@Bean(name = "oauth2ClientContext")
	@Scope(value = "session", proxyMode = ScopedProxyMode.INTERFACES)
	public OAuth2ClientContext getOAuth2ClientContext(@Qualifier("accessTokenRequest") AccessTokenRequest accessTokenRequest) {
		return new DefaultOAuth2ClientContext(accessTokenRequest);
	}
	
	/**
	 * The Spring REST template to transact with the OAuth 2 Resource Provider over HTTP.
	 * 
	 * @param props The OAuth 2 properties (client ID, client secret... etc).
	 * @param oauth2Context Spring Security's session-scoped client context
	 */
	@Bean(name = "oauth2.restTemplate")
	public RestTemplate getOAuth2RestTemplate(@Qualifier("oauth2.properties") Properties props,
	        OAuth2ClientContext oauth2Context) {
		AuthorizationCodeResourceDetails resource = getResourceDetails(props);
		return new OAuth2RestTemplate(resource, oauth2Context);
	}
	
	AuthorizationCodeResourceDetails getResourceDetails(Properties props) {
		AuthorizationCodeResourceDetails resource = new AuthorizationCodeResourceDetails();
		resource.setClientId(props.getProperty("clientId"));
		resource.setClientSecret(props.getProperty("clientSecret"));
		resource.setAccessTokenUri(props.getProperty("accessTokenUri"));
		resource.setUserAuthorizationUri(props.getProperty("userAuthorizationUri"));
		resource.setScope(Arrays.asList(props.getProperty("scope").trim().split(",")));
		
		String redirectUri = props.getProperty("redirectUri");
		if (redirectUri != null && !redirectUri.trim().isEmpty()) {
			resource.setPreEstablishedRedirectUri(redirectUri.trim());
			resource.setUseCurrentUri(false);
		}
		
		return resource;
	}
}
