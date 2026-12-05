/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 */
package org.openmrs.module.oauth2login.authscheme;

import static org.openmrs.module.oauth2login.OAuth2LoginConstants.USER_INFO_AUTHENTICATOR_COMPONENT;

import java.util.concurrent.ExecutionException;
import java.util.concurrent.Future;

import org.apache.commons.lang.RandomStringUtils;
import org.openmrs.User;
import org.openmrs.api.UserService;
import org.openmrs.api.context.Authenticated;
import org.openmrs.api.context.BasicAuthenticated;
import org.openmrs.api.context.ContextAuthenticationException;
import org.openmrs.api.context.Daemon;
import org.openmrs.api.db.ContextDAO;
import org.openmrs.module.DaemonToken;
import org.openmrs.module.DaemonTokenAware;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.stereotype.Component;

/**
 * Validates already verified OAuth user information and synchronously projects
 * it into the native OpenMRS user and role model. This is deliberately not an
 * OpenMRS {@code AuthenticationScheme}; the Authentication module owns the one
 * Core scheme and invokes this component through the named Keycloak adapter.
 */
@Component(USER_INFO_AUTHENTICATOR_COMPONENT)
public class OAuth2UserInfoAuthenticator implements DaemonTokenAware {

	private volatile DaemonToken daemonToken;

	@Autowired
	@Qualifier("contextDAO")
	private ContextDAO contextDAO;

	@Autowired
	private UserService userService;

	private AuthenticationPostProcessor postProcessor = userInfo -> { };

	public void setPostProcessor(AuthenticationPostProcessor postProcessor) {
		this.postProcessor = postProcessor;
	}

	@Override
	public void setDaemonToken(DaemonToken daemonToken) {
		this.daemonToken = daemonToken;
	}

	public Authenticated authenticate(OAuth2TokenCredentials credentials) {
		if (credentials == null) {
			throw new ContextAuthenticationException("OAuth credentials are required");
		}

		if (!credentials.isServiceAccount()) {
			projectUser(credentials.getUserInfo());
			postProcessor.process(credentials.getUserInfo());
		}
		User user = contextDAO.getUserByUsername(credentials.getClientName());

		if (user == null) {
			throw new ContextAuthenticationException("OAuth identity does not resolve to an OpenMRS user");
		}
		return new BasicAuthenticated(user, credentials.getAuthenticationScheme());
	}

	private void projectUser(UserInfo userInfo) {
		runAsDaemon(() -> {
			User user = userService.getUserByUsername(userInfo.getUsername());
			if (user == null) {
				createUser(userInfo);
			} else {
				new UpdateUserTask(userService, userInfo).run();
			}
		}, "projecting the OAuth identity");
	}

	private void runAsDaemon(Runnable task, String action) {
		try {
			Future<?> result = Daemon.runInDaemonThreadWithoutResult(task, daemonToken);
			result.get();
		}
		catch (InterruptedException e) {
			Thread.currentThread().interrupt();
			throw new ContextAuthenticationException("Interrupted while " + action, e);
		}
		catch (ExecutionException e) {
			Throwable cause = e.getCause() == null ? e : e.getCause();
			throw new ContextAuthenticationException(cause.getMessage(), cause);
		}
		catch (Exception e) {
			throw new ContextAuthenticationException(e.getMessage(), e);
		}
	}

	private void createUser(UserInfo userInfo) {
		try {
			UpdateUserTask.resolveRoles(userService, userInfo.getRoleNames());
			User user = userInfo.getOpenmrsUser("n/a");
			String password = RandomStringUtils.random(100, true, true);
			contextDAO.createUser(user, password, userInfo.getRoleNames());
		}
		catch (Exception e) {
			throw new ContextAuthenticationException(e.getMessage(), e);
		}
	}
}
