/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 */
package org.openmrs.module.sekmetauthority;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertThrows;

import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;

import org.junit.Before;
import org.junit.Test;
import org.openmrs.Privilege;
import org.openmrs.Role;
import org.openmrs.module.ModuleException;

public class RoleCatalogueValidatorTest {

	private static final String CSV = "Uuid,Role name,Description,Inherited roles,Privileges,_order:2000\n"
	        + "doctor-uuid,Organizational: Doctor,Supplied,,Add Orders;View Patients,\n"
	        + "nurse-uuid,Organizational: Nurse,Supplied,,View Patients,\n"
	        + "clerk-uuid,Organizational: Registration Clerk,Supplied,,Add Patients;View Patients,\n"
	        + "pharmacist-uuid,Organizational: Pharmacist,Supplied,,Edit Medication Dispense;Get Medication Dispense;Task: dispensing.create.dispense;Task: dispensing.create.dispense.allowSubstitutions;Task: dispensing.edit.dispense,\n";

	private Map<String, Role> roles;

	@Before
	public void setUp() {
		roles = new LinkedHashMap<>();
		roles.put("Organizational: Doctor", role("Organizational: Doctor", "doctor-uuid", "Add Orders", "View Patients"));
		roles.put("Organizational: Nurse", role("Organizational: Nurse", "nurse-uuid", "View Patients"));
		roles.put("Organizational: Registration Clerk",
		    role("Organizational: Registration Clerk", "clerk-uuid", "Add Patients", "View Patients"));
		Role pharmacist = role("Organizational: Pharmacist", "pharmacist-uuid", "Edit Medication Dispense",
		    "Get Medication Dispense", "Task: dispensing.create.dispense",
		    "Task: dispensing.create.dispense.allowSubstitutions", "Task: dispensing.edit.dispense");
		roles.put(pharmacist.getRole(), pharmacist);
	}

	@Test
	public void acceptsExactNativeCatalogueWithoutMutationBehavior() throws Exception {
		RoleCatalogueValidator.Result result = validate(name -> null);
		assertEquals(4, result.getRoles());
		assertEquals(64, result.getDigest().length());
	}

	@Test
	public void rejectsInventedOrderPrivilege() {
		assertThrows(ModuleException.class, () -> validate(name -> name.equals("SEKMET: Place Medication Orders")
		        ? privilege(name) : null));
	}

	@Test
	public void rejectsProtectedEffectiveInheritance() {
		roles.get("Organizational: Nurse").getInheritedRoles().add(role("Privilege Level: High", "high-uuid"));
		assertThrows(ModuleException.class, () -> validate(name -> null));
	}

	@Test
	public void rejectsNurseOrderOrigination() {
		roles.get("Organizational: Nurse").addPrivilege(privilege("Add Orders"));
		assertThrows(ModuleException.class, () -> validate(name -> null));
	}

	private RoleCatalogueValidator.Result validate(java.util.function.Function<String, Privilege> lookup) throws Exception {
		return new RoleCatalogueValidator().validate(
		    new ByteArrayInputStream(CSV.getBytes(StandardCharsets.UTF_8)), roles, lookup);
	}

	private Role role(String name, String uuid, String... privileges) {
		Role role = new Role();
		role.setRole(name);
		role.setUuid(uuid);
		for (String value : privileges) {
			role.addPrivilege(privilege(value));
		}
		return role;
	}

	private Privilege privilege(String name) {
		Privilege privilege = new Privilege();
		privilege.setPrivilege(name);
		return privilege;
	}
}
