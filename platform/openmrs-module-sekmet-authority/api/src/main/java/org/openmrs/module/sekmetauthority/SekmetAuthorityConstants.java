/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 */
package org.openmrs.module.sekmetauthority;

import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Set;

public final class SekmetAuthorityConstants {

	public static final String MODULE_ID = "sekmet-authority";
	public static final String CATALOGUE_RESOURCE = "roles.csv";

	public static final Set<String> SUPPLIED_ROLES = Collections.unmodifiableSet(new LinkedHashSet<>(Arrays.asList(
	    "Organizational: Doctor", "Organizational: Nurse", "Organizational: Registration Clerk",
	    "Organizational: Pharmacist")));

	public static final Set<String> FORBIDDEN_EFFECTIVE_ROLES = Collections.unmodifiableSet(new LinkedHashSet<>(Arrays.asList(
	    "Privilege Level: High", "Privilege Level: Full", "System Developer")));

	public static final Set<String> FORBIDDEN_CUSTOM_PRIVILEGES = Collections.unmodifiableSet(new LinkedHashSet<>(Arrays.asList(
	    "SEKMET: Place Medication Orders", "SEKMET: Place Laboratory Orders", "SEKMET: Place Procedure Orders",
	    "SEKMET: Place Radiology Orders", "SEKMET: Place Medical Supply Orders", "SEKMET: Place Referral Orders")));

	private SekmetAuthorityConstants() {
	}
}
