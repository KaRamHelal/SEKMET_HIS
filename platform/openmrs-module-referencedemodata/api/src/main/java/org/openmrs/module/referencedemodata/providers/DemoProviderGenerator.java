/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.referencedemodata.providers;

import org.openmrs.Provider;
import org.openmrs.api.APIException;
import org.openmrs.api.ProviderService;
import org.openmrs.api.context.Context;

public class DemoProviderGenerator {
	public Provider getDoctor() {
		return required("doctor");
	}

	public Provider getNurse() {
		return required("nurse");
	}

	private Provider required(String identifier) {
		Provider provider = getProviderService().getProviderByIdentifier(identifier);
		if (provider == null) {
			throw new APIException("Native demo provider is unavailable: " + identifier);
		}
		return provider;
	}

	private ProviderService providerService = null;

	protected ProviderService getProviderService() {
		if (providerService == null) {
			providerService = Context.getProviderService();
		}
		
		return providerService;
	}
}
