/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 */
package org.openmrs.module.sekmetauthority;

import java.io.BufferedReader;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayDeque;
import java.util.Collection;
import java.util.Collections;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;
import java.util.function.Function;

import org.openmrs.Privilege;
import org.openmrs.Role;
import org.openmrs.module.ModuleException;

final class RoleCatalogueValidator {

	Result validate(InputStream input, Map<String, Role> runtimeRoles, Function<String, Privilege> privilegeLookup)
	        throws IOException {
		byte[] bytes = readAll(input);
		Map<String, ExpectedRole> expected = readExpected(new ByteArrayInputStream(bytes));
		if (!expected.keySet().containsAll(SekmetAuthorityConstants.SUPPLIED_ROLES)) {
			throw new ModuleException("native role catalogue omits one or more supplied roles");
		}
		for (String forbidden : SekmetAuthorityConstants.FORBIDDEN_CUSTOM_PRIVILEGES) {
			if (privilegeLookup.apply(forbidden) != null) {
				throw new ModuleException("prohibited invented privilege exists: " + forbidden);
			}
		}
		for (String name : SekmetAuthorityConstants.SUPPLIED_ROLES) {
			Role role = runtimeRoles.get(name);
			ExpectedRole row = expected.get(name);
			if (role == null) {
				throw new ModuleException("required native role is absent: " + name);
			}
			if (!row.uuid.isEmpty() && !row.uuid.equals(role.getUuid())) {
				throw new ModuleException("native role UUID drift: " + name);
			}
			assertExact(name, "direct inherited roles", row.parents, names(role.getInheritedRoles()));
			assertExact(name, "direct privileges", row.privileges, privilegeNames(role.getPrivileges()));
			Set<String> forbidden = effectiveRoles(role);
			forbidden.retainAll(SekmetAuthorityConstants.FORBIDDEN_EFFECTIVE_ROLES);
			if (!forbidden.isEmpty()) {
				throw new ModuleException("ordinary native role inherits protected authority: " + name + " -> " + forbidden);
			}
		}
		if (!effectivePrivileges(runtimeRoles.get("Organizational: Doctor")).contains("Add Orders")) {
			throw new ModuleException("Doctor must receive the native Add Orders privilege");
		}
		if (effectivePrivileges(runtimeRoles.get("Organizational: Nurse")).contains("Add Orders")) {
			throw new ModuleException("Nurse must not receive native order origination authority");
		}
		return new Result(sha256(bytes), SekmetAuthorityConstants.SUPPLIED_ROLES.size());
	}

	private Map<String, ExpectedRole> readExpected(InputStream input) throws IOException {
		Map<String, ExpectedRole> result = new LinkedHashMap<>();
		try (BufferedReader reader = new BufferedReader(new InputStreamReader(input, StandardCharsets.UTF_8))) {
			String header = reader.readLine();
			if (header == null || !header.startsWith("Uuid,Role name,Description,Inherited roles,Privileges,_order:")) {
				throw new ModuleException("native role catalogue header or late _order column is invalid");
			}
			String line;
			while ((line = reader.readLine()) != null) {
				String[] values = line.split(",", -1);
				if (values.length != 6) {
					throw new ModuleException("native role catalogue must remain rectangular");
				}
				ExpectedRole row = new ExpectedRole(values[0], split(values[3]), split(values[4]));
				if (result.put(values[1], row) != null) {
					throw new ModuleException("duplicate native role catalogue row: " + values[1]);
				}
			}
		}
		return result;
	}

	private Set<String> split(String value) {
		if (value.trim().isEmpty()) {
			return Collections.emptySet();
		}
		Set<String> result = new LinkedHashSet<>();
		for (String item : value.split(";")) {
			if (!result.add(item.trim())) {
				throw new ModuleException("native role catalogue repeats an entry: " + item.trim());
			}
		}
		return result;
	}

	private Set<String> names(Collection<Role> roles) {
		Set<String> result = new LinkedHashSet<>();
		for (Role role : roles) {
			result.add(role.getRole());
		}
		return result;
	}

	private Set<String> privilegeNames(Collection<Privilege> privileges) {
		Set<String> result = new LinkedHashSet<>();
		for (Privilege privilege : privileges) {
			result.add(privilege.getPrivilege());
		}
		return result;
	}

	private Set<String> effectiveRoles(Role root) {
		Set<String> result = new LinkedHashSet<>();
		Deque<Role> pending = new ArrayDeque<>();
		pending.add(root);
		while (!pending.isEmpty()) {
			Role role = pending.removeFirst();
			if (result.add(role.getRole())) {
				pending.addAll(role.getInheritedRoles());
			}
		}
		return result;
	}

	private Set<String> effectivePrivileges(Role root) {
		Set<String> result = new LinkedHashSet<>();
		Deque<Role> pending = new ArrayDeque<>();
		Set<String> seen = new LinkedHashSet<>();
		pending.add(root);
		while (!pending.isEmpty()) {
			Role role = pending.removeFirst();
			if (seen.add(role.getRole())) {
				result.addAll(privilegeNames(role.getPrivileges()));
				pending.addAll(role.getInheritedRoles());
			}
		}
		return result;
	}

	private void assertExact(String role, String field, Set<String> expected, Set<String> actual) {
		if (!expected.equals(actual)) {
			throw new ModuleException(role + " " + field + " drift: expected=" + expected + " actual=" + actual);
		}
	}

	private byte[] readAll(InputStream input) throws IOException {
		ByteArrayOutputStream output = new ByteArrayOutputStream();
		byte[] buffer = new byte[8192];
		int count;
		while ((count = input.read(buffer)) >= 0) {
			output.write(buffer, 0, count);
		}
		return output.toByteArray();
	}

	private String sha256(byte[] value) {
		try {
			StringBuilder result = new StringBuilder();
			for (byte item : MessageDigest.getInstance("SHA-256").digest(value)) {
				result.append(String.format("%02x", item));
			}
			return result.toString();
		}
		catch (NoSuchAlgorithmException exc) {
			throw new IllegalStateException(exc);
		}
	}

	private static final class ExpectedRole {
		private final String uuid;
		private final Set<String> parents;
		private final Set<String> privileges;

		private ExpectedRole(String uuid, Set<String> parents, Set<String> privileges) {
			this.uuid = uuid;
			this.parents = parents;
			this.privileges = privileges;
		}
	}

	static final class Result {
		private final String digest;
		private final int roles;

		private Result(String digest, int roles) {
			this.digest = digest;
			this.roles = roles;
		}

		String getDigest() {
			return digest;
		}

		int getRoles() {
			return roles;
		}
	}
}
