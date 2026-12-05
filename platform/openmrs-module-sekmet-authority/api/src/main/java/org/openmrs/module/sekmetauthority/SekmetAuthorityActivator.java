/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 */
package org.openmrs.module.sekmetauthority;

import java.io.IOException;
import java.io.InputStream;
import java.util.LinkedHashMap;
import java.util.Map;

import org.openmrs.Role;
import org.openmrs.api.UserService;
import org.openmrs.api.context.Context;
import org.openmrs.module.BaseModuleActivator;
import org.openmrs.module.ModuleException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class SekmetAuthorityActivator extends BaseModuleActivator {

	private static final Logger LOG = LoggerFactory.getLogger(SekmetAuthorityActivator.class);

	@Override
	public void started() {
		UserService users = Context.getUserService();
		Map<String, Role> roles = new LinkedHashMap<>();
		for (String name : SekmetAuthorityConstants.SUPPLIED_ROLES) {
			roles.put(name, users.getRole(name));
		}
		try (InputStream catalogue = getClass().getClassLoader()
		        .getResourceAsStream(SekmetAuthorityConstants.CATALOGUE_RESOURCE)) {
			if (catalogue == null) {
				throw new ModuleException("SEKMET Authority native role catalogue resource is absent");
			}
			RoleCatalogueValidator.Result result = new RoleCatalogueValidator().validate(catalogue, roles,
			    users::getPrivilege);
			LOG.info("SEKMET_AUTHORITY_CATALOGUE=PASS digest={} roles={} behavior=read-only", result.getDigest(),
			    result.getRoles());
		}
		catch (IOException | RuntimeException exc) {
			if (exc instanceof ModuleException) {
				throw (ModuleException) exc;
			}
			throw new ModuleException("SEKMET Authority native role catalogue validation failed", exc);
		}
	}
}
