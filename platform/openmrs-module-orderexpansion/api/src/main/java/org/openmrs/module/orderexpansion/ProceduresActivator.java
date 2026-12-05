/**
 * The contents of this file are subject to the OpenMRS Public License
 * Version 1.0 (the "License"); you may not use this file except in
 * compliance with the License. You may obtain a copy of the License at
 * http://license.openmrs.org
 *
 * Software distributed under the License is distributed on an "AS IS"
 * basis, WITHOUT WARRANTY OF ANY KIND, either express or implied. See the
 * License for the specific language governing rights and limitations
 * under the License.
 *
 * Copyright (C) OpenMRS, LLC.  All Rights Reserved.
 */
package org.openmrs.module.orderexpansion;

import static org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants.POLICY_ATTRIBUTE_TYPE_UUID;

import java.util.List;

import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;
import org.openmrs.api.AdministrationService;
import org.openmrs.api.context.Context;
import org.openmrs.module.BaseModuleActivator;
import org.openmrs.module.ModuleException;

/**
 * This class contains the logic that is run every time this module is either started or shutdown
 */
public class ProceduresActivator extends BaseModuleActivator {
	
	/** The canonical Outpatient Consultation queue service, fulfilled only by the hospital. */
	static final String CONSULTATION_SERVICE_UUID = "e96e2ce6-e326-46f2-8015-17572689c401";
	
	/** The upstream O3 Tests Orderability set whose direct members O3 exposes as orderable. */
	static final String TESTS_ORDERABILITY_SET_UUID = "1748a953-d12e-4be1-914c-f6b096c6cdef";
	
	private static final String ELIGIBLE_ORDERABLE = "c.retired = 0 AND ("
	        + " EXISTS (SELECT 1 FROM order_type_class_map otcm WHERE otcm.concept_class_id = c.class_id)"
	        + " OR EXISTS (SELECT 1 FROM concept_class cc WHERE cc.concept_class_id = c.class_id"
	        + " AND cc.name = 'Test' AND cc.retired = 0)"
	        + " OR EXISTS (SELECT 1 FROM drug d WHERE d.concept_id = c.concept_id AND d.retired = 0)"
	        + " OR EXISTS (SELECT 1 FROM concept_set membership"
	        + " JOIN concept container ON container.concept_id = membership.concept_set"
	        + " WHERE membership.concept_id = c.concept_id AND container.uuid = '" + TESTS_ORDERABILITY_SET_UUID + "'"
	        + " AND container.retired = 0))";
	
	private static final String POLICY_TYPE = "(SELECT concept_attribute_type_id FROM concept_attribute_type"
	        + " WHERE uuid = '" + POLICY_ATTRIBUTE_TYPE_UUID + "' AND retired = 0)";
	
	/** A concept that has ever had a policy row keeps it: administrator values and removals are preserved. */
	private static final String NEVER_HAD_POLICY = "NOT EXISTS (SELECT 1 FROM concept_attribute ca"
	        + " WHERE ca.concept_id = c.concept_id AND ca.attribute_type_id = " + POLICY_TYPE + ")";
	
	static final String CONSULTATION_POLICY_SQL = "INSERT INTO concept_attribute"
	        + " (concept_id, attribute_type_id, value_reference, uuid, creator, date_created, voided)"
	        + " SELECT c.concept_id, " + POLICY_TYPE + ", 'internal', UUID(), 1, CURRENT_TIMESTAMP, 0"
	        + " FROM concept c WHERE c.uuid = '" + CONSULTATION_SERVICE_UUID + "' AND c.retired = 0"
	        + " AND " + POLICY_TYPE + " IS NOT NULL AND " + NEVER_HAD_POLICY;
	
	static final String DEFAULT_POLICY_SQL = "INSERT INTO concept_attribute"
	        + " (concept_id, attribute_type_id, value_reference, uuid, creator, date_created, voided)"
	        + " SELECT c.concept_id, " + POLICY_TYPE + ", 'internal,external', UUID(), 1, CURRENT_TIMESTAMP, 0"
	        + " FROM concept c WHERE " + ELIGIBLE_ORDERABLE + " AND " + POLICY_TYPE + " IS NOT NULL AND "
	        + NEVER_HAD_POLICY;
	
	static final String UNRESOLVED_POLICY_SQL = "SELECT"
	        + " (SELECT COUNT(*) FROM concept c WHERE " + ELIGIBLE_ORDERABLE + " AND " + NEVER_HAD_POLICY + "),"
	        + " (SELECT COUNT(*) FROM concept c WHERE " + ELIGIBLE_ORDERABLE
	        + " AND (SELECT COUNT(*) FROM concept_attribute ca WHERE ca.concept_id = c.concept_id"
	        + " AND ca.attribute_type_id = " + POLICY_TYPE + " AND ca.voided = 0) > 1)";
	
	private Log log = LogFactory.getLog(this.getClass());
	
	/**
	 * @see org.openmrs.module.Activator#startup()
	 */
	public void startup() {
		log.info("Starting Procedure Module");
	}
	
	/**
	 * Initializer, a required module, has loaded its content by now; module Liquibase always runs before
	 * it and so cannot see cold-loaded orderables (HIS-0020-D-202).
	 */
	@Override
	public void started() {
		applyFulfillmentPolicyDefaults(Context.getAdministrationService());
	}
	
	void applyFulfillmentPolicyDefaults(AdministrationService administration) {
		long consultation = updated(administration.executeSQL(CONSULTATION_POLICY_SQL, false));
		long defaults = updated(administration.executeSQL(DEFAULT_POLICY_SQL, false));
		List<Object> unresolved = administration.executeSQL(UNRESOLVED_POLICY_SQL, true).get(0);
		long withoutPolicy = ((Number) unresolved.get(0)).longValue();
		long duplicated = ((Number) unresolved.get(1)).longValue();
		if (withoutPolicy != 0 || duplicated != 0) {
			throw new ModuleException("Orderable services are left without one fulfillment policy: without="
			        + withoutPolicy + " duplicated=" + duplicated);
		}
		log.info("ORDEREXPANSION_FULFILLMENT_POLICY=PASS consultation=" + consultation + " defaults=" + defaults);
	}
	
	private static long updated(List<List<Object>> result) {
		return ((Number) result.get(0).get(0)).longValue();
	}
	
	/**
	 * @see org.openmrs.module.Activator#shutdown()
	 */
	public void shutdown() {
		log.info("Shutting Procedure Module");
	}
	
}
