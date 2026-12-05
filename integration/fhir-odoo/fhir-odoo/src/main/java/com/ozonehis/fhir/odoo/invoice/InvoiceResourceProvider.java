/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.invoice;

import static com.ozonehis.fhir.odoo.util.FhirRequestValidator.boundedInteger;
import static com.ozonehis.fhir.odoo.util.FhirRequestValidator.canonicalUuid;
import static com.ozonehis.fhir.odoo.util.FhirRequestValidator.optionalSingle;
import static com.ozonehis.fhir.odoo.util.FhirRequestValidator.requireExactParameters;
import static com.ozonehis.fhir.odoo.util.FhirRequestValidator.values;

import ca.uhn.fhir.rest.annotation.IdParam;
import ca.uhn.fhir.rest.annotation.Read;
import ca.uhn.fhir.rest.annotation.Search;
import ca.uhn.fhir.rest.api.server.RequestDetails;
import ca.uhn.fhir.rest.server.IResourceProvider;
import com.ozonehis.fhir.annotations.FhirOdooProvider;
import com.ozonehis.fhir.odoo.OdooConstants;
import com.ozonehis.fhir.odoo.api.OdooReadFacadeException;
import com.ozonehis.fhir.odoo.util.FhirReadErrors;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.hl7.fhir.instance.model.api.IBaseResource;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.IdType;
import org.hl7.fhir.r4.model.Invoice;
import org.springframework.beans.factory.annotation.Autowired;

@FhirOdooProvider
@SuppressWarnings("unused")
public class InvoiceResourceProvider implements IResourceProvider {

    private static final Set<String> FILTERS = Set.of("_id", "identifier", "patient", "subject", "status", "date");
    private static final Set<String> PARAMETERS = Set.of(
            "_id", "identifier", "patient", "subject", "status", "date", "_count", "_offset");
    private static final int MAX_PAGE_SIZE = 50;

    private final InvoiceService invoiceService;

    @Autowired
    public InvoiceResourceProvider(InvoiceService invoiceService) {
        this.invoiceService = invoiceService;
    }

    @Override
    public Class<? extends IBaseResource> getResourceType() {
        return Invoice.class;
    }

    @Read
    public Invoice read(@IdParam IdType id) {
        int numericId = boundedInteger(id.getIdPart(), "ID", 1, Integer.MAX_VALUE);
        try {
            return invoiceService
                    .getById(String.valueOf(numericId))
                    .orElseThrow(() -> FhirReadErrors.notFound("SRX_INVOICE_NOT_FOUND"));
        } catch (OdooReadFacadeException error) {
            throw FhirReadErrors.publicError(error, "SRX_ODOO_INVOICE_UNAVAILABLE");
        }
    }

    @Search(allowUnknownParams = true)
    public Bundle search(RequestDetails requestDetails) {
        Map<String, String[]> parameters = requestDetails.getParameters();
        requireExactParameters(parameters, PARAMETERS, Set.of());
        if (parameters.keySet().stream().noneMatch(FILTERS::contains)) {
            throw FhirReadErrors.invalid("SRX_INVOICE_BOUNDED_FILTER_REQUIRED");
        }

        InvoiceSearchCriteria criteria = criteria(parameters);
        try {
            return invoiceService.search(criteria);
        } catch (OdooReadFacadeException error) {
            throw FhirReadErrors.publicError(error, "SRX_ODOO_INVOICE_UNAVAILABLE");
        }
    }

    private static InvoiceSearchCriteria criteria(Map<String, String[]> parameters) {
        InvoiceSearchCriteria.InvoiceSearchCriteriaBuilder builder = InvoiceSearchCriteria.builder();
        String id = optionalSingle(parameters, "_id", 10);
        if (id != null) {
            builder.id(boundedInteger(id, "ID", 1, Integer.MAX_VALUE));
        }

        String identifier = optionalSingle(parameters, "identifier", 128);
        if (identifier != null) {
            int separator = identifier.indexOf('|');
            if (separator < 1 || separator != identifier.lastIndexOf('|')) {
                throw FhirReadErrors.invalid("SRX_INVOICE_IDENTIFIER_INVALID");
            }
            String system = identifier.substring(0, separator);
            String value = identifier.substring(separator + 1);
            if (value.isBlank() || value.length() > 64) {
                throw FhirReadErrors.invalid("SRX_INVOICE_IDENTIFIER_INVALID");
            }
            if (OdooConstants.FHIR_SRX_ODOO_INVOICE_NUMBER.equals(system)) {
                builder.invoiceNumber(value);
            } else if (OdooConstants.FHIR_SRX_OPENMRS_VISIT.equals(system)) {
                builder.visitUuid(canonicalUuid(value, "VISIT"));
            } else {
                throw FhirReadErrors.invalid("SRX_INVOICE_IDENTIFIER_SYSTEM_UNSUPPORTED");
            }
        }

        String patient = optionalSingle(parameters, "patient", 36);
        String subject = optionalSingle(parameters, "subject", 36);
        if (patient != null && subject != null && !patient.equals(subject)) {
            throw FhirReadErrors.invalid("SRX_INVOICE_PATIENT_SUBJECT_CONFLICT");
        }
        if (patient != null || subject != null) {
            builder.patientUuid(canonicalUuid(patient == null ? subject : patient, "PATIENT"));
        }

        String status = optionalSingle(parameters, "status", 16);
        if (status != null && !Set.of("draft", "issued", "balanced", "cancelled").contains(status)) {
            throw FhirReadErrors.invalid("SRX_INVOICE_STATUS_UNSUPPORTED");
        }
        builder.status(status);
        builder.dates(parseDates(values(parameters, "date", 2)));

        String count = optionalSingle(parameters, "_count", 2);
        builder.count(count == null ? 20 : boundedInteger(count, "COUNT", 1, MAX_PAGE_SIZE));
        String offset = optionalSingle(parameters, "_offset", 5);
        builder.offset(offset == null ? 0 : boundedInteger(offset, "OFFSET", 0, 10000));
        return builder.build();
    }

    private static List<InvoiceSearchCriteria.DateFilter> parseDates(String[] values) {
        List<InvoiceSearchCriteria.DateFilter> result = new ArrayList<>();
        for (String raw : values) {
            if (raw == null || (raw.length() != 10 && raw.length() != 12)) {
                throw FhirReadErrors.invalid("SRX_INVOICE_DATE_INVALID");
            }
            String operator = "=";
            String date = raw;
            if (raw.length() > 10) {
                String prefix = raw.substring(0, 2);
                operator = switch (prefix) {
                    case "ge" -> ">=";
                    case "gt" -> ">";
                    case "le" -> "<=";
                    case "lt" -> "<";
                    case "eq" -> "=";
                    default -> throw FhirReadErrors.invalid("SRX_INVOICE_DATE_PREFIX_UNSUPPORTED");
                };
                date = raw.substring(2);
            }
            try {
                LocalDate.parse(date);
            } catch (DateTimeParseException error) {
                throw FhirReadErrors.invalid("SRX_INVOICE_DATE_INVALID");
            }
            result.add(new InvoiceSearchCriteria.DateFilter(operator, date));
        }
        return List.copyOf(result);
    }

}
