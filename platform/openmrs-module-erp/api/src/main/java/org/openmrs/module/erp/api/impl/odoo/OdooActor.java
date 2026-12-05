package org.openmrs.module.erp.api.impl.odoo;

import static java.util.Arrays.asList;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

import org.openmrs.User;
import org.openmrs.api.APIException;
import org.openmrs.api.context.Context;

/**
 * The one mapping from the signed-in OpenMRS user to the Odoo user of record. Odoo creates that user
 * at the person's first SSO sign-in with the email as its sekmet-erp OAuth uid, so every Odoo
 * command the facade runs on a person's behalf conveys exactly this id (HIS-0020 D172, D218).
 */
final class OdooActor {
	
	private OdooActor() {
	}
	
	/** The Odoo OAuth uid of the signed-in OpenMRS user: its email, or null when there is none. */
	static String currentActorUid() {
		User user = Context.getAuthenticatedUser();
		return user == null || user.getRetired() ? null : user.getEmail();
	}
	
	static int resolveActorId(OdooClient odooClient, String actorUid) {
		Integer actorId = findActorId(odooClient, actorUid);
		if (actorId == null) {
			throw new APIException("The authenticated user does not map to exactly one active Odoo user");
		}
		return actorId;
	}
	
	/**
	 * The Odoo user of record, or null when Odoo has not created it yet because the person has never
	 * signed into Odoo (HIS-0020 D222).
	 */
	static Integer findActorId(OdooClient odooClient, String actorUid) {
		if (actorUid == null || actorUid.trim().isEmpty()) {
			throw new APIException("An authenticated OpenMRS user email is required");
		}
		List<Map<String, Object>> providers = search(odooClient, "auth.oauth.provider",
		    asList(asList("client_id", "=", "sekmet-erp"), asList("enabled", "=", true)), asList("id"));
		if (providers.size() != 1) {
			throw new APIException("The active sekmet-erp Odoo OAuth provider is ambiguous or absent");
		}
		int providerId = positiveId(providers.get(0).get("id"), "Odoo OAuth provider");
		List<Map<String, Object>> users = search(odooClient, "res.users", asList(
		    asList("oauth_provider_id", "=", providerId), asList("oauth_uid", "=", actorUid.trim()),
		    asList("active", "=", true)), asList("id"));
		if (users.isEmpty()) {
			return null;
		}
		if (users.size() != 1) {
			throw new APIException("The authenticated user does not map to exactly one active Odoo user");
		}
		return positiveId(users.get(0).get("id"), "Odoo actor");
	}
	
	@SuppressWarnings("unchecked")
	static List<Map<String, Object>> search(OdooClient odooClient, String model, List<List<Object>> domain,
	                                        List<String> fields) {
		try {
			return asList(odooClient.searchAndReadDomain(model, domain, fields)).stream()
			        .map(record -> new LinkedHashMap<>((Map<String, Object>) record)).collect(Collectors.toList());
		}
		catch (Exception exception) {
			throw new APIException("Unable to resolve the authoritative Odoo context", exception);
		}
	}
	
	static int positiveId(Object value, String label) {
		if (!(value instanceof Number) || ((Number) value).intValue() <= 0) {
			throw new APIException(label + " has an invalid identifier");
		}
		return ((Number) value).intValue();
	}
}
