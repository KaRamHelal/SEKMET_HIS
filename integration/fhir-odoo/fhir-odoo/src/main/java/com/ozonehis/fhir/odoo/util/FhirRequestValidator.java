/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.util;

import ca.uhn.fhir.rest.api.RequestTypeEnum;
import ca.uhn.fhir.rest.api.server.RequestDetails;
import java.util.Arrays;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/** Strict request-shape checks shared by the bounded FHIR read providers. */
public final class FhirRequestValidator {

    private FhirRequestValidator() {}

    public static void requirePostFormSearch(
            RequestDetails requestDetails, Set<String> allowed, Set<String> required) {
        if (requestDetails.getRequestType() != RequestTypeEnum.POST) {
            throw FhirReadErrors.postRequired("SRX_HINT_POST_REQUIRED");
        }
        String contentType = requestDetails.getHeader("Content-Type");
        if (contentType == null
                || !contentType.toLowerCase(java.util.Locale.ROOT)
                        .startsWith("application/x-www-form-urlencoded")) {
            throw FhirReadErrors.invalid("SRX_HINT_FORM_CONTENT_TYPE_REQUIRED");
        }
        requireExactParameters(requestDetails.getParameters(), allowed, required);
    }

    public static void requireExactParameters(
            Map<String, String[]> parameters, Set<String> allowed, Set<String> required) {
        if (parameters == null) {
            throw FhirReadErrors.invalid("SRX_READ_PARAMETER_REQUIRED");
        }
        if (!allowed.containsAll(parameters.keySet())) {
            throw FhirReadErrors.invalid("SRX_READ_PARAMETER_UNSUPPORTED");
        }
        if (!parameters.keySet().containsAll(required)) {
            throw FhirReadErrors.invalid("SRX_READ_PARAMETER_REQUIRED");
        }
        for (String name : required) {
            single(parameters, name, 128);
        }
    }

    public static String single(Map<String, String[]> parameters, String name, int maxLength) {
        String[] values = parameters.get(name);
        if (values == null || values.length != 1) {
            throw FhirReadErrors.invalid("SRX_READ_PARAMETER_CARDINALITY_" + name.toUpperCase());
        }
        String value = values[0];
        if (value == null
                || value.isBlank()
                || value.length() > maxLength
                || !value.equals(value.trim())
                || value.indexOf(',') >= 0
                || value.chars().anyMatch(character -> Character.isISOControl(character))) {
            throw FhirReadErrors.invalid("SRX_READ_PARAMETER_INVALID_" + name.toUpperCase());
        }
        return value;
    }

    public static String optionalSingle(
            Map<String, String[]> parameters, String name, int maxLength) {
        return parameters.containsKey(name) ? single(parameters, name, maxLength) : null;
    }

    /** An orderable is an OpenMRS concept or drug UUID; CIEL concepts use the 36-character form 785AAAA... (D237). */
    public static String orderableUuid(String value, String fieldCode) {
        if (value == null || !value.matches("[0-9A-Fa-f-]{36}")) {
            throw FhirReadErrors.invalid("SRX_READ_UUID_INVALID_" + fieldCode);
        }
        return value;
    }

    public static String canonicalUuid(String value, String fieldCode) {
        if (value == null || value.length() != 36) {
            throw FhirReadErrors.invalid("SRX_READ_UUID_INVALID_" + fieldCode);
        }
        try {
            UUID parsed = UUID.fromString(value);
            if (!parsed.toString().equals(value)) {
                throw FhirReadErrors.invalid("SRX_READ_UUID_INVALID_" + fieldCode);
            }
            return value;
        } catch (IllegalArgumentException error) {
            throw FhirReadErrors.invalid("SRX_READ_UUID_INVALID_" + fieldCode);
        }
    }

    public static int boundedInteger(String value, String fieldCode, int minimum, int maximum) {
        try {
            int parsed = Integer.parseInt(value);
            if (parsed < minimum || parsed > maximum || !Integer.toString(parsed).equals(value)) {
                throw FhirReadErrors.invalid("SRX_READ_INTEGER_INVALID_" + fieldCode);
            }
            return parsed;
        } catch (NumberFormatException error) {
            throw FhirReadErrors.invalid("SRX_READ_INTEGER_INVALID_" + fieldCode);
        }
    }

    public static String[] values(Map<String, String[]> parameters, String name, int maximum) {
        String[] values = parameters.get(name);
        if (values == null) {
            return new String[0];
        }
        if (values.length < 1 || values.length > maximum) {
            throw FhirReadErrors.invalid("SRX_READ_PARAMETER_CARDINALITY_" + name.toUpperCase());
        }
        return Arrays.copyOf(values, values.length);
    }
}
