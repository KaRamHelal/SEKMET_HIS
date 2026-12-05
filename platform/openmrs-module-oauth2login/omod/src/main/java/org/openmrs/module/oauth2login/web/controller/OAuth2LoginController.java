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

import static org.springframework.web.bind.annotation.RequestMethod.GET;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.Collection;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Properties;
import java.util.Set;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpSession;

import org.apache.commons.lang3.StringUtils;
import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;
import org.openmrs.Provider;
import org.openmrs.ProviderAttribute;
import org.openmrs.ProviderAttributeType;
import org.openmrs.ProviderRole;
import org.openmrs.User;
import org.openmrs.api.PersonService;
import org.openmrs.api.ProviderService;
import org.openmrs.api.UserService;
import org.openmrs.api.context.Context;
import org.openmrs.api.context.ContextAuthenticationException;
import org.openmrs.api.context.AuthenticationScheme;
import org.openmrs.module.authentication.AuthenticationConfig;
import org.openmrs.module.authentication.web.AuthenticationSession;
import org.openmrs.module.authentication.web.WebAuthenticationScheme;
import org.openmrs.module.oauth2login.OAuth2LoginConstants;
import org.openmrs.module.oauth2login.authscheme.OAuth2TokenCredentials;
import org.openmrs.module.oauth2login.authscheme.UserInfo;
import org.openmrs.util.OpenmrsConstants;
import org.openmrs.util.PrivilegeConstants;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.oauth2.client.OAuth2RestOperations;
import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.client.RestOperations;
import org.springframework.web.servlet.ModelAndView;

@Controller
public class OAuth2LoginController {
	
	private static final String PRESCRIBING_CLINICIAN_ROLE = "Prescribing Clinician";

	private static final String PRIMARY_SPECIALITY = "primary_speciality";

	private static final String ADDITIONAL_SPECIALITIES = "additional_specialities";
	
	private static final String RETURN_TO_URL_PARAMETER = "returnToUrl";
	
	private static final String RETURN_TO_URL_SESSION_ATTRIBUTE = "oauth2login.returnToUrl";
	
	private static final String RETURN_URI_BASE_PROPERTY = "oauth2login.returnUriBase";
	
	protected final Log log = LogFactory.getLog(getClass());
	
	private String userInfoUri;
	
	private Properties oauth2Props;
	
	private RestOperations restTemplate; // to fetch user infos from OAuth2 provider
	
	@Autowired
	private UserService userService;
	
	@Autowired
	private PersonService personService;
	
	@Autowired
	@Qualifier("providerService")
	private ProviderService ps;
	
	@Autowired
	public void setRestTemplate(@Qualifier("oauth2.restTemplate") RestOperations restTemplate) {
		this.restTemplate = restTemplate;
	}
	
	@Autowired
	public void setOAuth2Properties(@Qualifier("oauth2.properties") Properties oauth2Props) {
		this.oauth2Props = oauth2Props;
	}
	
	@Autowired
	public void setUserInfoUri(@Qualifier("oauth2.userInfoUri") String userInfoUri) {
		this.userInfoUri = userInfoUri;
	}
	
	@RequestMapping(value = "/oauth2login", method = GET)
	public ModelAndView login(HttpServletRequest request) {
		captureReturnToUrl(request);
		
		authenticateWithSpringSecurity();
		
		String userInfoJson = "{}";
		try {
			userInfoJson = restTemplate.getForObject(new URI(userInfoUri), String.class);
		}
		catch (URISyntaxException e) {
			throw new RuntimeException(e);
		}
		
		final UserInfo userInfo = new UserInfo(oauth2Props, userInfoJson);
		AuthenticationSession authenticationSession = new AuthenticationSession(request, null);
		try {
			AuthenticationScheme configuredScheme = AuthenticationConfig.getAuthenticationScheme();
			if (!(configuredScheme instanceof WebAuthenticationScheme)) {
				throw new ContextAuthenticationException(
				        "Configured authentication scheme is not a web authentication scheme");
			}
			authenticationSession.authenticate((WebAuthenticationScheme) configuredScheme, new OAuth2TokenCredentials(
			        userInfo));
			if (Context.isAuthenticated()) {
				User user = Context.getAuthenticatedUser();
				applyRequestedLocale(request, user);
				final String idToken = ((OAuth2RestOperations) restTemplate).getAccessToken().getAdditionalInformation()
				        .get("id_token").toString();
				user.setUserProperty(OAuth2LoginConstants.USER_PROP_ID_TOKEN, idToken);
				if ("true".equalsIgnoreCase(userInfo.getString(UserInfo.PROP_PROVIDER, "true"))) {
					activateProviderAccount(Context.getAuthenticatedUser(), userInfo);
				} else {
					if (userInfo.getPrimarySpeciality() != null || !userInfo.getAdditionalSpecialities().isEmpty()) {
						throw new ContextAuthenticationException("Speciality claim is present for a non-provider account");
					}
					deactivateProviderAccount(Context.getAuthenticatedUser());
				}
				authenticationSession.regenerateHttpSession();
				authenticationSession.refreshDefaultLocale();
			} else {
				throw new ContextAuthenticationException("OpenMRS authentication did not establish a user context");
			}
		}
		catch (RuntimeException e) {
			if (Context.isAuthenticated()) {
				Context.logout();
			}
			log.warn("OpenMRS OAuth projection failed for user '" + userInfo + "': " + e.getMessage(), e);
			throw e;
		}
		log.info("The user '" + userInfo + "' was successfully authenticated with the identity provider.");
		
		return new ModelAndView("redirect:" + getRedirectUri(request));
	}
	
	private void captureReturnToUrl(HttpServletRequest request) {
		if (request == null) {
			return;
		}
		
		String returnToUrl = StringUtils.trimToNull(request.getParameter(RETURN_TO_URL_PARAMETER));
		if (returnToUrl == null) {
			return;
		}
		
		HttpSession session = request.getSession();
		if (isSafeReturnToUrl(returnToUrl)) {
			session.setAttribute(RETURN_TO_URL_SESSION_ATTRIBUTE, returnToUrl);
		} else {
			session.removeAttribute(RETURN_TO_URL_SESSION_ATTRIBUTE);
			log.warn("Ignoring an invalid OAuth returnToUrl");
		}
	}
	
	private boolean isSafeReturnToUrl(String returnToUrl) {
		if (StringUtils.isBlank(returnToUrl) || !returnToUrl.startsWith("/") || returnToUrl.startsWith("//")
		        || returnToUrl.indexOf('\\') >= 0) {
			return false;
		}
		
		for (int i = 0; i < returnToUrl.length(); i++) {
			if (Character.isISOControl(returnToUrl.charAt(i))) {
				return false;
			}
		}
		
		try {
			URI uri = new URI(returnToUrl);
			String rawPath = uri.getRawPath();
			if (uri.isAbsolute() || uri.getRawAuthority() != null || rawPath == null || !rawPath.startsWith("/")
			        || rawPath.startsWith("//") || !rawPath.equals(uri.normalize().getRawPath())) {
				return false;
			}
			
			String lowerPath = rawPath.toLowerCase(Locale.ROOT);
			return !lowerPath.contains("%2e") && !lowerPath.contains("%2f") && !lowerPath.contains("%5c");
		}
		catch (URISyntaxException e) {
			return false;
		}
	}
	
	private void applyRequestedLocale(HttpServletRequest request, User user) {
		if (request == null || user == null) {
			return;
		}
		
		final Locale requestedLocale = request.getLocale();
		Set<Locale> allowedLocales;
		try {
			Context.addProxyPrivilege(PrivilegeConstants.GET_GLOBAL_PROPERTIES);
			allowedLocales = new HashSet<Locale>(Context.getAdministrationService().getAllowedLocales());
		}
		finally {
			Context.removeProxyPrivilege(PrivilegeConstants.GET_GLOBAL_PROPERTIES);
		}
		
		if (allowedLocales.contains(requestedLocale)) {
			String locale = requestedLocale.toString();
			if (!locale.equals(user.getUserProperty(OpenmrsConstants.USER_PROPERTY_DEFAULT_LOCALE))) {
				userService.saveUserProperty(OpenmrsConstants.USER_PROPERTY_DEFAULT_LOCALE, locale);
			}
			Context.setLocale(requestedLocale);
		}
	}
	
	private void activateProviderAccount(User user, UserInfo userInfo) {
		try {
			Context.addProxyPrivilege(PrivilegeConstants.GET_PROVIDERS);
			Context.addProxyPrivilege(PrivilegeConstants.GET_PERSONS);
			Context.addProxyPrivilege(PrivilegeConstants.GET_USERS);
			Context.addProxyPrivilege(PrivilegeConstants.GET_PROVIDER_ATTRIBUTE_TYPES);
			Context.addProxyPrivilege(PrivilegeConstants.MANAGE_PROVIDERS);
			
			ProviderRole requestedRole = resolveProviderRole(userInfo);
			String primarySpeciality = userInfo.getPrimarySpeciality();
			List<String> additionalSpecialities = userInfo.getAdditionalSpecialities();
			Collection<String> roleNames = userInfo.getRoleNames();
			boolean physician = roleNames != null && (roleNames.contains("Organizational: Doctor")
			        || roleNames.contains("Organizational: Radiologist"));
			if (!physician && (primarySpeciality != null || !additionalSpecialities.isEmpty())) {
				throw new ContextAuthenticationException("Speciality claim is present without a physician role");
			}
			if ((primarySpeciality == null && !additionalSpecialities.isEmpty())
			        || (primarySpeciality != null && additionalSpecialities.contains(primarySpeciality))) {
				throw new ContextAuthenticationException("Invalid physician speciality assignment");
			}
			ProviderAttributeType primaryType = ps.getProviderAttributeTypeByName(PRIMARY_SPECIALITY);
			ProviderAttributeType additionalType = ps.getProviderAttributeTypeByName(ADDITIONAL_SPECIALITIES);
			// Missing speciality metadata never refuses a sign-in (HIS-0020 D228): the account still signs in and
			// only the speciality projection waits until the attribute types exist
			boolean specialityMetadata = primaryType != null && !primaryType.getRetired() && additionalType != null
			        && !additionalType.getRetired();
			if (!specialityMetadata) {
				log.warn("Provider speciality attribute types are missing or retired; specialities of '" + userInfo
				        + "' are not projected");
			}
			Collection<Provider> possibleProvider = ps.getProvidersByPerson(user.getPerson());
			if (possibleProvider.size() == 0) {
				Provider provider = new Provider();
				provider.setIdentifier(user.getSystemId());
				provider.setPerson(personService.getPerson(user.getPerson().getId()));
				provider.setCreator(userService.getUserByUsername("daemon"));
				provider.setProviderRole(requestedRole);
				if (specialityMetadata) {
					reconcileSpecialityAttributes(provider, primaryType, additionalType, primarySpeciality,
					    additionalSpecialities);
				}
				ps.saveProvider(provider);
			} else {
				if ((requestedRole != null || primarySpeciality != null || !additionalSpecialities.isEmpty())
				        && possibleProvider.size() != 1) {
					throw new ContextAuthenticationException("Cannot assign physician metadata to an ambiguous provider account");
				}
				possibleProvider.stream().forEach(provider -> {
					if (provider.getRetired())
						ps.unretireProvider(provider);
					boolean specialityChanged = specialityMetadata && reconcileSpecialityAttributes(provider, primaryType,
					    additionalType, primarySpeciality, additionalSpecialities);
					if (requestedRole != null || isManagedPrescribingRole(provider.getProviderRole())) {
						provider.setProviderRole(requestedRole);
						ps.saveProvider(provider);
					} else if (specialityChanged) {
						ps.saveProvider(provider);
					}
				});
			}
		}
		catch (ContextAuthenticationException e) {
			throw e;
		}
		catch (Exception e) {
			throw new ContextAuthenticationException(
			        "Could not create provider account associated with user '" + user.getDisplayString(), e);
		}
		finally {
			Context.removeProxyPrivilege(PrivilegeConstants.GET_PROVIDERS);
			Context.removeProxyPrivilege(PrivilegeConstants.GET_PERSONS);
			Context.removeProxyPrivilege(PrivilegeConstants.GET_USERS);
			Context.removeProxyPrivilege(PrivilegeConstants.GET_PROVIDER_ATTRIBUTE_TYPES);
			Context.removeProxyPrivilege(PrivilegeConstants.MANAGE_PROVIDERS);
		}
	}

	private boolean reconcileSpecialityAttributes(Provider provider, ProviderAttributeType primaryType,
	        ProviderAttributeType additionalType, String primary, List<String> additional) {
		return replaceSpecialityAttributes(provider, primaryType,
		    primary == null ? Collections.emptySet() : Collections.singleton(primary))
		        | replaceSpecialityAttributes(provider, additionalType, new LinkedHashSet<>(additional));
	}

	private boolean replaceSpecialityAttributes(Provider provider, ProviderAttributeType type, Set<String> desired) {
		Set<String> missing = new LinkedHashSet<>(desired);
		boolean changed = false;
		for (ProviderAttribute attribute : provider.getActiveAttributes(type)) {
			if (!missing.remove(String.valueOf(attribute.getValue()))) {
				attribute.setVoided(true);
				attribute.setVoidReason("Account speciality assignment changed");
				changed = true;
			}
		}
		for (String uuid : missing) {
			ProviderAttribute attribute = new ProviderAttribute();
			attribute.setAttributeType(type);
			attribute.setValue(uuid);
			provider.addAttribute(attribute);
			changed = true;
		}
		return changed;
	}
	
	private ProviderRole resolveProviderRole(UserInfo userInfo) {
		Collection<String> roles = userInfo.getRoleNames();
		boolean prescribingClinician = roles != null && roles.contains(PRESCRIBING_CLINICIAN_ROLE);
		String roleUuid = StringUtils.trimToNull(userInfo.getProviderRoleUuid());
		
		if (!prescribingClinician) {
			if (roleUuid != null) {
				throw new ContextAuthenticationException(
				        "Provider-role claim is present without the prescribing-clinician role");
			}
			return null;
		}
		if (roleUuid == null) {
			throw new ContextAuthenticationException("Prescribing-clinician role is missing its provider-role UUID claim");
		}
		
		ProviderRole providerRole = ps.getProviderRoleByUuid(roleUuid);
		if (providerRole == null || providerRole.getRetired() || !PRESCRIBING_CLINICIAN_ROLE.equals(providerRole.getName())) {
			throw new ContextAuthenticationException(
			        "Provider-role claim does not resolve to the canonical prescribing role");
		}
		return providerRole;
	}
	
	private boolean isManagedPrescribingRole(ProviderRole providerRole) {
		return providerRole != null && PRESCRIBING_CLINICIAN_ROLE.equals(providerRole.getName());
	}
	
	private void deactivateProviderAccount(User user) {
		try {
			Context.addProxyPrivilege(PrivilegeConstants.GET_PROVIDERS);
			Context.addProxyPrivilege(PrivilegeConstants.MANAGE_PROVIDERS);
			
			Collection<Provider> possibleProvider = ps.getProvidersByPerson(user.getPerson());
			possibleProvider.stream().forEach(provider -> ps.retireProvider(provider,
			    "Disabling provider account by " + OAuth2LoginConstants.MODULE_ARTIFACT_ID));
		}
		catch (Exception e) {
			throw new ContextAuthenticationException(
			        "Could not retire provider account associated with user '" + user.getDisplayString(), e);
		}
		finally {
			Context.removeProxyPrivilege(PrivilegeConstants.GET_PROVIDERS);
			Context.removeProxyPrivilege(PrivilegeConstants.MANAGE_PROVIDERS);
		}
	}
	
	private String getRedirectUri(HttpServletRequest request) {
		String returnToUrl = consumeReturnToUrl(request);
		if (returnToUrl != null) {
			String returnUriBase = getGlobalProperty(RETURN_URI_BASE_PROPERTY);
			if (isSafeReturnUriBase(returnUriBase)) {
				return StringUtils.removeEnd(returnUriBase, "/") + returnToUrl;
			}
		}
		
		final String gpRedirectUri = "oauth2login.redirectUriAfterLogin";
		String redirectUri = getGlobalProperty(gpRedirectUri);
		final String defaultRedirectUri = "/";
		if (StringUtils.isEmpty(redirectUri)) {
			log.info("Redirecting user to the default URI '" + defaultRedirectUri
			        + "'. This can be changed through the global property '" + gpRedirectUri + "'.");
		} else {
			log.info("Redirecting user to '" + redirectUri + "' as defined by the global property '" + gpRedirectUri + "'.");
		}
		
		return StringUtils.defaultIfBlank(redirectUri, defaultRedirectUri);
	}
	
	private String consumeReturnToUrl(HttpServletRequest request) {
		if (request == null) {
			return null;
		}
		
		HttpSession session = request.getSession(false);
		if (session == null) {
			return null;
		}
		
		Object returnToUrl = session.getAttribute(RETURN_TO_URL_SESSION_ATTRIBUTE);
		session.removeAttribute(RETURN_TO_URL_SESSION_ATTRIBUTE);
		return returnToUrl instanceof String && isSafeReturnToUrl((String) returnToUrl) ? (String) returnToUrl : null;
	}
	
	private boolean isSafeReturnUriBase(String returnUriBase) {
		if (StringUtils.isBlank(returnUriBase)) {
			return false;
		}
		
		try {
			URI uri = new URI(returnUriBase);
			return "https".equalsIgnoreCase(uri.getScheme()) && StringUtils.isNotBlank(uri.getHost())
			        && StringUtils.defaultIfBlank(uri.getPath(), "/").equals("/") && uri.getQuery() == null
			        && uri.getFragment() == null;
		}
		catch (URISyntaxException e) {
			return false;
		}
	}
	
	private String getGlobalProperty(String propertyName) {
		try {
			Context.addProxyPrivilege(PrivilegeConstants.GET_GLOBAL_PROPERTIES);
			return Context.getAdministrationService().getGlobalProperty(propertyName);
		}
		finally {
			Context.removeProxyPrivilege(PrivilegeConstants.GET_GLOBAL_PROPERTIES);
		}
	}
	
	private void authenticateWithSpringSecurity() {
		SecurityContextHolder.getContext().setAuthentication(new CustomAuthentication());
	}
	
	/**
	 * Custom authentication used to have the token used by {@link CustomLogoutSuccessHandler} if
	 * needed
	 */
	public static class CustomAuthentication implements Authentication {
		
		@Override
		public String getName() {
			// TODO Check what should be appropriate here
			return "internal";
		}
		
		@Override
		public void setAuthenticated(boolean isAuthenticated) throws IllegalArgumentException {
		}
		
		@Override
		public boolean isAuthenticated() {
			return true;
		}
		
		@Override
		public Object getPrincipal() {
			// TODO Check what should be appropriate here
			return "internal";
		}
		
		/**
		 * @return the token if present
		 */
		@Override
		public Object getDetails() {
			return null;
		}
		
		@Override
		public Object getCredentials() {
			return null;
		}
		
		@Override
		public Collection<? extends GrantedAuthority> getAuthorities() {
			return null;
		}
	}
}
