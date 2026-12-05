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

import static org.hamcrest.MatcherAssert.assertThat;
import static org.hamcrest.Matchers.contains;
import static org.hamcrest.Matchers.empty;

import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

import org.hl7.fhir.r4.model.CapabilityStatement;
import org.hl7.fhir.r4.model.CapabilityStatement.CapabilityStatementRestResourceComponent;
import org.junit.Test;

public class DeclaredRevIncludesInterceptorTest {
	
	@Test
	public void shouldRemoveSynthesizedRevIncludesAndKeepDeclaredOnes() {
		CapabilityStatement capabilityStatement = new CapabilityStatement();
		CapabilityStatementRestResourceComponent serviceRequest = capabilityStatement.addRest().addResource()
		        .setType("ServiceRequest");
		serviceRequest.addSearchRevInclude("Task:based-on");
		serviceRequest.addSearchRevInclude("Location:partof");
		CapabilityStatementRestResourceComponent encounter = capabilityStatement.getRestFirstRep().addResource()
		        .setType("Encounter");
		encounter.addSearchRevInclude("Observation:encounter");
		
		Map<String, Set<String>> declared = new HashMap<>();
		declared.put("ServiceRequest", Collections.emptySet());
		declared.put("Encounter", Collections.singleton("Observation:encounter"));
		
		DeclaredRevIncludesInterceptor.removeUndeclaredRevIncludes(capabilityStatement, declared);
		
		assertThat(serviceRequest.getSearchRevInclude(), empty());
		assertThat(encounter.getSearchRevInclude().stream().map(s -> s.getValue()).collect(Collectors.toList()),
		    contains("Observation:encounter"));
	}
}
