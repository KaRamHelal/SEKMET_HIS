/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.model;

import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import java.util.regex.Pattern;
import org.openmrs.eip.EIPException;

/**
 * Canonical scalar contract accepted by the one authoritative Odoo clinical-fulfillment method.
 */
public record ClinicalFulfillment(
        String resourceType,
        String resourceUuid,
        long sourceVersion,
        String sourceState,
        String patientUuid,
        String visitUuid,
        String requestResourceType,
        String requestResourceUuid,
        String locationUuid,
        BigDecimal quantity,
        String uomExternalId,
        String orderableUuid) {

    private static final Pattern OPENMRS_UUID = Pattern.compile("^[A-Za-z0-9][A-Za-z0-9-]{35}$");

    public ClinicalFulfillment {
        resourceUuid = requireCanonicalUuid(resourceUuid, "fulfillment resource");
        patientUuid = requireCanonicalUuid(patientUuid, "patient");
        visitUuid = requireCanonicalUuid(visitUuid, "visit");
        requestResourceUuid = requireCanonicalUuid(requestResourceUuid, "request");
        locationUuid = requireCanonicalUuid(locationUuid, "location");
        if (sourceVersion < 0) {
            throw new EIPException("Clinical fulfillment source version must be non-negative");
        }
        if (quantity == null || quantity.signum() < 0) {
            throw new EIPException("Clinical fulfillment quantity must be non-negative");
        }
        if (sourceState == null || sourceState.isBlank()) {
            throw new EIPException("Clinical fulfillment source state is required");
        }
        if (uomExternalId == null || !uomExternalId.startsWith("init.")) {
            throw new EIPException("Clinical fulfillment requires a canonical Odoo UOM external ID");
        }
        requireOpenmrsUuid(uomExternalId.substring("init.".length()), "quantity unit concept");
        orderableUuid = requireOpenmrsUuid(orderableUuid, "dispensed item");
    }

    public Map<String, Object> toOdooPayload() {
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("resource_type", resourceType);
        payload.put("resource_uuid", resourceUuid);
        payload.put("source_version", sourceVersion);
        payload.put("digest", digest());
        payload.put("patient_uuid", patientUuid);
        payload.put("visit_uuid", visitUuid);
        payload.put("request_resource_type", requestResourceType);
        payload.put("request_resource_uuid", requestResourceUuid);
        payload.put("location_uuid", locationUuid);
        payload.put("quantity", quantity.doubleValue());
        payload.put("uom_external_id", uomExternalId);
        payload.put("orderable_uuid", orderableUuid);
        return payload;
    }

    public String digest() {
        String canonical = String.join(
                "\n",
                resourceType,
                resourceUuid,
                Long.toString(sourceVersion),
                sourceState,
                patientUuid,
                visitUuid,
                requestResourceType,
                requestResourceUuid,
                locationUuid,
                quantity.stripTrailingZeros().toPlainString(),
                uomExternalId,
                orderableUuid);
        try {
            return HexFormat.of()
                    .formatHex(MessageDigest.getInstance("SHA-256")
                            .digest(canonical.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("JVM does not provide SHA-256", e);
        }
    }

    public static String requireCanonicalUuid(String value, String label) {
        try {
            UUID uuid = UUID.fromString(value);
            if (!uuid.toString().equals(value)) {
                throw new IllegalArgumentException("non-canonical UUID");
            }
            return value;
        } catch (IllegalArgumentException | NullPointerException e) {
            throw new EIPException("Clinical fulfillment " + label + " UUID is invalid", e);
        }
    }

    public static String uomExternalId(String conceptUuid) {
        return "init." + requireOpenmrsUuid(conceptUuid, "quantity unit concept");
    }

    public static String requireOpenmrsUuid(String value, String label) {
        if (value == null || !OPENMRS_UUID.matcher(value).matches()) {
            throw new EIPException("Clinical fulfillment " + label + " UUID is invalid");
        }
        return value;
    }
}
