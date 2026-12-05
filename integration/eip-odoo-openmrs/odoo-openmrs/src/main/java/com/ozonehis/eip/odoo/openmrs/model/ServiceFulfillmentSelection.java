/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.model;

import java.util.HashMap;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import org.hl7.fhir.r4.model.CodeType;
import org.hl7.fhir.r4.model.DomainResource;
import org.hl7.fhir.r4.model.Extension;
import org.hl7.fhir.r4.model.Identifier;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.StringType;
import org.hl7.fhir.r4.model.Type;
import org.openmrs.eip.EIPException;

public record ServiceFulfillmentSelection(
        String fulfillmentDestination,
        String operatingOrganization,
        String serviceLocation,
        String billingResponsibility,
        String specimenCollectionLocation) {

    public static final String EXTENSION_URL =
            "https://sekmet-his.org/fhir/StructureDefinition/service-fulfillment";

    public static final String ODOO_PARTNER_IDENTIFIER_SYSTEM =
            "https://sekmet-his.org/fhir/NamingSystem/odoo-partner";

    private static final String DESTINATION = "fulfillmentDestination";

    private static final String ORGANIZATION = "operatingOrganization";

    private static final String LOCATION = "serviceLocation";

    private static final String BILLING = "billingResponsibility";

    private static final String SPECIMEN_LOCATION = "specimenCollectionLocation";

    private static final String INTERNAL = "internal";

    private static final String EXTERNAL = "external";

    private static final String HOSPITAL = "hospital";

    private static final String PATIENT_PAYS_PROVIDER = "patient-pays-provider";

    private static final Pattern LOWERCASE_UUID = Pattern.compile(
            "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}");

    private static final Pattern POSITIVE_DECIMAL_ID = Pattern.compile("[1-9][0-9]*");

    private static final Set<String> CHILD_URLS =
            Set.of(DESTINATION, ORGANIZATION, LOCATION, BILLING, SPECIMEN_LOCATION);

    public static ServiceFulfillmentSelection from(DomainResource resource) {
        if (resource == null) {
            throw invalid("request resource is required");
        }
        var roots = resource.getExtension().stream()
                .filter(extension -> EXTENSION_URL.equals(extension.getUrl()))
                .toList();
        if (roots.size() != 1) {
            throw invalid("exactly one canonical root extension is required");
        }
        Extension root = roots.get(0);
        if (root.hasValue() || !root.hasExtension()) {
            throw invalid("the root must contain child extensions and no value");
        }

        Map<String, Type> values = new HashMap<>();
        for (Extension child : root.getExtension()) {
            String url = child.getUrl();
            if (!CHILD_URLS.contains(url)) {
                throw invalid("unknown child extension " + url);
            }
            if (child.hasExtension() || !child.hasValue()) {
                throw invalid(url + " must contain one value and no child extensions");
            }
            if (values.putIfAbsent(url, child.getValue()) != null) {
                throw invalid("duplicate child extension " + url);
            }
        }

        String destination = requiredCode(values, DESTINATION);
        String billing = requiredCode(values, BILLING);
        Type locationValue = required(values, LOCATION);
        String serviceLocation = serviceLocation(locationValue);
        String organization = optionalOrganization(values.get(ORGANIZATION));
        String specimenLocation = optionalLocationReference(values.get(SPECIMEN_LOCATION), SPECIMEN_LOCATION);

        if (INTERNAL.equals(destination)) {
            if (!(locationValue instanceof Reference)
                    || !HOSPITAL.equals(billing)
                    || organization != null) {
                throw invalid("internal fulfillment must be on-site, hospital billed and have no organization");
            }
        } else if (EXTERNAL.equals(destination)) {
            if (HOSPITAL.equals(billing)) {
                if (organization == null) {
                    throw invalid("hospital-paid external fulfillment requires an operating organization");
                }
            } else if (PATIENT_PAYS_PROVIDER.equals(billing)) {
                if (!(locationValue instanceof StringType) || specimenLocation != null) {
                    throw invalid("patient-paid external fulfillment must be off-site with no specimen custody");
                }
            } else {
                throw invalid("external fulfillment has an unknown billing responsibility");
            }
        } else {
            throw invalid("fulfillment destination is not canonical");
        }

        return new ServiceFulfillmentSelection(
                destination, organization, serviceLocation, billing, specimenLocation);
    }

    public boolean hasHospitalCommercialEffect() {
        return HOSPITAL.equals(billingResponsibility);
    }

    private static Type required(Map<String, Type> values, String name) {
        Type value = values.get(name);
        if (value == null) {
            throw invalid("missing child extension " + name);
        }
        return value;
    }

    private static String requiredCode(Map<String, Type> values, String name) {
        Type value = required(values, name);
        if (!(value instanceof CodeType code) || code.getValue() == null || code.getValue().isBlank()) {
            throw invalid(name + " must be a non-empty code");
        }
        return code.getValue();
    }

    private static String optionalOrganization(Type value) {
        if (value == null) {
            return null;
        }
        if (!(value instanceof Identifier identifier)
                || !ODOO_PARTNER_IDENTIFIER_SYSTEM.equals(identifier.getSystem())
                || identifier.getValue() == null
                || !POSITIVE_DECIMAL_ID.matcher(identifier.getValue()).matches()) {
            throw invalid("operating organization must be a positive Odoo partner identifier");
        }
        return identifier.getValue();
    }

    private static String serviceLocation(Type value) {
        if (value instanceof Reference reference) {
            return "on-site:" + locationReference(reference, LOCATION);
        }
        if (value instanceof StringType text) {
            String location = text.getValue();
            if (location == null || location.isBlank() || !location.trim().equals(location)) {
                throw invalid("off-site service location must be non-empty and trimmed");
            }
            return "off-site:" + location;
        }
        throw invalid("service location must be a relative Location reference or off-site string");
    }

    private static String optionalLocationReference(Type value, String name) {
        if (value == null) {
            return null;
        }
        if (!(value instanceof Reference reference)) {
            throw invalid(name + " must be a relative Location reference");
        }
        return locationReference(reference, name);
    }

    private static String locationReference(Reference reference, String name) {
        String value = reference.getReference();
        if (value == null || !value.startsWith("Location/")) {
            throw invalid(name + " must be a relative Location reference");
        }
        String uuid = value.substring("Location/".length());
        if (!LOWERCASE_UUID.matcher(uuid).matches() || !value.equals("Location/" + uuid)) {
            throw invalid(name + " must contain a canonical lowercase Location UUID");
        }
        return uuid;
    }

    private static EIPException invalid(String message) {
        return new EIPException("Invalid service fulfillment selection: " + message);
    }
}
