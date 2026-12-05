/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.fhir2.web.util;

import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

import ca.uhn.fhir.interceptor.api.Hook;
import ca.uhn.fhir.interceptor.api.Interceptor;
import ca.uhn.fhir.interceptor.api.Pointcut;
import ca.uhn.fhir.rest.api.server.RequestDetails;
import ca.uhn.fhir.rest.server.ResourceBinding;
import ca.uhn.fhir.rest.server.RestfulServer;
import ca.uhn.fhir.rest.server.method.BaseMethodBinding;
import org.hl7.fhir.instance.model.api.IBaseConformance;

/**
 * SEKMET: advertise only the reverse includes a resource provider declares. When a provider declares none,
 * HAPI FHIR 5.7.9's ServerCapabilityStatementProvider synthesizes searchRevInclude from every reference search
 * parameter on the server that could target the resource, and the server then rejects every one of those
 * _revinclude requests with HTTP 400. Removing the synthesized list makes the CapabilityStatement describe what
 * the server serves; declared lists are left exactly as HAPI generated them.
 */
@Interceptor
public class DeclaredRevIncludesInterceptor {
	
	@Hook(Pointcut.SERVER_CAPABILITY_STATEMENT_GENERATED)
	public void removeUndeclaredRevIncludes(IBaseConformance capabilityStatement, RequestDetails requestDetails) {
		if (requestDetails == null || !(requestDetails.getServer() instanceof RestfulServer)) {
			return;
		}
		removeUndeclaredRevIncludes(capabilityStatement,
		    declaredRevIncludes((RestfulServer) requestDetails.getServer()));
	}
	
	static Map<String, Set<String>> declaredRevIncludes(RestfulServer server) {
		Map<String, Set<String>> declared = new HashMap<>();
		for (ResourceBinding binding : server.getResourceBindings()) {
			Set<String> revIncludes = declared.computeIfAbsent(binding.getResourceName(), name -> new HashSet<>());
			for (BaseMethodBinding<?> method : binding.getMethodBindings()) {
				revIncludes.addAll(method.getRevIncludes());
			}
		}
		return declared;
	}
	
	static void removeUndeclaredRevIncludes(IBaseConformance capabilityStatement, Map<String, Set<String>> declared) {
		if (capabilityStatement instanceof org.hl7.fhir.r4.model.CapabilityStatement) {
			for (org.hl7.fhir.r4.model.CapabilityStatement.CapabilityStatementRestComponent rest : ((org.hl7.fhir.r4.model.CapabilityStatement) capabilityStatement)
			        .getRest()) {
				for (org.hl7.fhir.r4.model.CapabilityStatement.CapabilityStatementRestResourceComponent resource : rest
				        .getResource()) {
					if (declared.getOrDefault(resource.getType(), Collections.emptySet()).isEmpty()) {
						resource.getSearchRevInclude().clear();
					}
				}
			}
		} else if (capabilityStatement instanceof org.hl7.fhir.dstu3.model.CapabilityStatement) {
			for (org.hl7.fhir.dstu3.model.CapabilityStatement.CapabilityStatementRestComponent rest : ((org.hl7.fhir.dstu3.model.CapabilityStatement) capabilityStatement)
			        .getRest()) {
				for (org.hl7.fhir.dstu3.model.CapabilityStatement.CapabilityStatementRestResourceComponent resource : rest
				        .getResource()) {
					if (declared.getOrDefault(resource.getType(), Collections.emptySet()).isEmpty()) {
						resource.getSearchRevInclude().clear();
					}
				}
			}
		}
	}
}
