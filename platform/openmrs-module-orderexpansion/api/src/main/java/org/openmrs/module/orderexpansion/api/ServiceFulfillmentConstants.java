/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/.
 */
package org.openmrs.module.orderexpansion.api;

public final class ServiceFulfillmentConstants {
	
	public static final String POLICY_ATTRIBUTE_TYPE_UUID = "7c3a3235-1588-413b-90dc-ff31ea97c7c3";
	
	public static final String DESTINATION_ATTRIBUTE_TYPE_UUID = "9e949566-a448-40c2-a7eb-e10378abb074";
	
	public static final String ORGANIZATION_ATTRIBUTE_TYPE_UUID = "c8822d27-7482-49e6-8b64-a773886d08fa";
	
	public static final String SERVICE_LOCATION_ATTRIBUTE_TYPE_UUID = "75734900-5d9e-4a29-90ec-b3752bc01bf5";
	
	public static final String BILLING_ATTRIBUTE_TYPE_UUID = "9bfe1876-5abf-4d32-9f9e-3999ec777fbc";
	
	public static final String SPECIMEN_LOCATION_ATTRIBUTE_TYPE_UUID = "64a4a9c3-88ec-4582-80d4-56729d05e6cd";
	
	public static final String FHIR_EXTENSION_URL = "https://sekmet-his.org/fhir/StructureDefinition/service-fulfillment";
	
	public static final String ODOO_PARTNER_IDENTIFIER_SYSTEM = "https://sekmet-his.org/fhir/NamingSystem/odoo-partner";
	
	public static final String DESTINATION_INTERNAL = "internal";
	
	public static final String DESTINATION_EXTERNAL = "external";
	
	public static final String BILLING_HOSPITAL = "hospital";
	
	public static final String BILLING_PATIENT_PAYS_PROVIDER = "patient-pays-provider";
	
	public static final String ON_SITE_PREFIX = "on-site:";
	
	public static final String OFF_SITE_PREFIX = "off-site:";
	
	private ServiceFulfillmentConstants() {
	}
}
