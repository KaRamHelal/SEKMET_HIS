/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 */
package org.openmrs.module.oauth2login.authscheme;

import static org.openmrs.module.oauth2login.OAuth2LoginConstants.USER_INFO_AUTHENTICATOR_COMPONENT;
import static org.openmrs.module.oauth2login.OAuth2LoginConstants.OAUTH_PROP_BEAN_NAME;

import java.util.Properties;

import org.apache.commons.lang3.StringUtils;
import org.jose4j.json.JsonUtil;
import org.openmrs.User;
import org.openmrs.api.context.Authenticated;
import org.openmrs.api.context.Context;
import org.openmrs.api.context.ContextAuthenticationException;
import org.openmrs.module.authentication.AuthenticationCredentials;
import org.openmrs.module.authentication.UserLogin;
import org.openmrs.module.authentication.web.AuthenticationSession;
import org.openmrs.module.authentication.web.WebAuthenticationScheme;
import org.openmrs.module.oauth2login.web.JwtUtils;

import io.jsonwebtoken.Claims;

/**
 * The one named Keycloak bridge consumed by the Authentication module. It is reflectively
 * constructed from runtime properties, so it resolves the Spring-owned OAuth authenticator only
 * when credentials are validated.
 */
public class KeycloakOAuth2WebAuthenticationScheme extends WebAuthenticationScheme {
	
	static final String AUTHORIZATION_HEADER = "Authorization";
	
	static final String JWT_ASSERTION_HEADER = "X-JWT-Assertion";
	
	private static final String BEARER_PREFIX = "Bearer ";
	
	@Override
	public boolean isUserConfigurationRequired(User user) {
		return false;
	}
	
	@Override
	public String getChallengeUrl(AuthenticationSession session) {
		return "/oauth2login";
	}
	
	@Override
	public AuthenticationCredentials getCredentials(AuthenticationSession session) {
		String authorization = StringUtils.trimToNull(session.getRequestHeader(AUTHORIZATION_HEADER));
		String token = null;
		if (authorization != null && StringUtils.startsWithIgnoreCase(authorization, BEARER_PREFIX)) {
			token = StringUtils.trimToNull(authorization.substring(BEARER_PREFIX.length()));
		}
		if (token == null) {
			token = StringUtils.trimToNull(session.getRequestHeader(JWT_ASSERTION_HEADER));
		}
		if (token == null || token.split("\\.").length != 3) {
			return null;
		}
		
		Properties properties = Context.getRegisteredComponent(OAUTH_PROP_BEAN_NAME, Properties.class);
		String serviceAccountProperty = properties.getProperty(UserInfo.PROP_USERNAME_SERVICE_ACCOUNT);
		if (serviceAccountProperty != null) {
			properties = (Properties) properties.clone();
			properties.setProperty(UserInfo.PROP_USERNAME, serviceAccountProperty);
		}
		try {
			Claims claims = JwtUtils.parseAndVerifyToken(token, properties);
			return new OAuth2TokenCredentials(new UserInfo(properties, JsonUtil.toJson(claims)), true);
		}
		catch (Exception e) {
			throw new ContextAuthenticationException("Unable to verify OAuth JWT credentials", e);
		}
	}
	
	@Override
	protected Authenticated authenticate(AuthenticationCredentials credentials, UserLogin userLogin) {
		if (!(credentials instanceof OAuth2TokenCredentials)) {
			throw new ContextAuthenticationException("OAuth credentials are required for the Keycloak scheme");
		}
		OAuth2UserInfoAuthenticator authenticator = Context.getRegisteredComponent(USER_INFO_AUTHENTICATOR_COMPONENT,
		    OAuth2UserInfoAuthenticator.class);
		return authenticator.authenticate((OAuth2TokenCredentials) credentials);
	}
}
