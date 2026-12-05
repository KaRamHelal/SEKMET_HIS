package org.openmrs.module.oauth2login.web.controller;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertSame;
import static org.junit.Assert.assertTrue;

import java.util.HashMap;
import java.util.Map;
import java.util.Properties;

import org.junit.Test;
import org.springframework.security.oauth2.client.OAuth2ClientContext;
import org.springframework.security.oauth2.client.token.AccessTokenRequest;
import org.springframework.security.oauth2.client.token.grant.code.AuthorizationCodeResourceDetails;

public class OAuth2BeanFactoryTest {
	
	@Test
	public void usesConfiguredPublicRedirectUri() {
		Properties properties = requiredProperties();
		properties.setProperty("redirectUri", " https://sekmet.example.org/login ");
		
		AuthorizationCodeResourceDetails resource = new OAuth2BeanFactory().getResourceDetails(properties);
		
		assertEquals("https://sekmet.example.org/login", resource.getPreEstablishedRedirectUri());
		assertFalse(resource.isUseCurrentUri());
	}
	
	@Test
	public void retainsCurrentUriBehaviorWhenRedirectUriIsAbsent() {
		AuthorizationCodeResourceDetails resource = new OAuth2BeanFactory().getResourceDetails(requiredProperties());
		
		assertNull(resource.getPreEstablishedRedirectUri());
		assertTrue(resource.isUseCurrentUri());
	}
	
	@Test
	public void createsAccessTokenRequestFromTheCurrentServletRequest() {
		Map<String, String[]> parameters = new HashMap<>();
		parameters.put("code", new String[] { "authorization-code" });
		String currentUri = "https://sekmet.example.org/oauth2login";

		AccessTokenRequest request = new OAuth2BeanFactory().getAccessTokenRequest(parameters, currentUri);

		assertEquals("authorization-code", request.getFirst("code"));
		assertEquals(currentUri, request.getCurrentUri());
	}
	
	@Test
	public void createsSessionContextWithTheInjectedRequestProxy() {
		AccessTokenRequest request = new OAuth2BeanFactory().getAccessTokenRequest(new HashMap<String, String[]>(), null);
		
		OAuth2ClientContext context = new OAuth2BeanFactory().getOAuth2ClientContext(request);
		
		assertSame(request, context.getAccessTokenRequest());
	}
	
	private Properties requiredProperties() {
		Properties properties = new Properties();
		properties.setProperty("clientId", "openmrs");
		properties.setProperty("clientSecret", "secret");
		properties.setProperty("accessTokenUri", "http://keycloak/token");
		properties.setProperty("userAuthorizationUri", "https://auth.example/auth");
		properties.setProperty("scope", "openid,profile,email");
		return properties;
	}
}
