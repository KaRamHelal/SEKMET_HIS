/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.api;

import static com.ozonehis.fhir.odoo.util.OdooUtils.get;
import static com.ozonehis.fhir.odoo.util.OdooUtils.relationId;

import com.odoojava.api.Row;
import com.odoojava.api.Session;
import com.ozonehis.fhir.odoo.OdooConstants;
import com.ozonehis.fhir.odoo.SessionHolder;
import com.ozonehis.fhir.odoo.model.OrderHint;
import com.ozonehis.fhir.odoo.model.Product;
import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.Date;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import org.apache.xmlrpc.XmlRpcException;
import org.springframework.stereotype.Service;

@Service
public class ProductService extends BaseOdooService<Product> implements OdooService<Product> {

    @Override
    protected String modelName() {
        return OdooConstants.MODEL_PRODUCT;
    }

    @Override
    protected String[] modelFields() {
        return new Product().fields();
    }

    @Override
    protected Product mapRowToResource(Row row) {
        Product product = new Product();
        product.setId(get(row, "id"));
        product.setDisplayName((String) row.get("display_name"));
        product.setName((String) row.get("name"));
        product.setDescription((String) row.get("description"));
        product.setConceptSource((String) row.get("x_concept_source"));
        product.setConceptCode((String) row.get("x_concept_code"));
        product.setDrugStrength((String) row.get("x_drug_strength"));

        var type = row.get("type");
        if (type != null) {
            product.setType((String) row.get("type"));
        }

        var active = row.get("active");
        if (active != null) {
            product.setActive((boolean) row.get("active"));
        }
        product.setCode((String) row.get("code"));

        // Audit fields
        var createdOn = get(row, "create_date");
        if (createdOn != null) {
            product.setCreatedOn((Date) createdOn);
        }
        var createdBy = get(row, "create_uid");
        if (createdBy != null) {
            product.setCreatedBy(relationId(createdBy));
        }

        var lastUpdatedOn = get(row, "write_date");
        if (lastUpdatedOn != null) {
            product.setLastUpdatedOn((Date) lastUpdatedOn);
        }

        var lastUpdatedBy = get(row, "write_uid");
        if (lastUpdatedBy != null) {
            product.setLastUpdatedBy(relationId(lastUpdatedBy));
        }

        return product;
    }

    /** Calls the one Odoo-owned patient pricing method and accepts only its bounded DTO. */
    public OrderHint getPatientOrderPrice(String orderableUuid, String patientUuid, String locationUuid) {
        Map<?, ?> result = boundedResult(
                OdooConstants.METHOD_PATIENT_ORDER_PRICE,
                new Object[] {orderableUuid, patientUuid, locationUuid});
        requireKeys(
                result,
                Set.of(
                        "status",
                        "orderable",
                        "patient",
                        "location",
                        "productDisplay",
                        "productUom",
                        "productUomCode",
                        "amount",
                        "currency",
                        "quantityBasis",
                        "taxTreatment",
                        "computedAt",
                        "pricelistRuleId"));
        requireStatus(result, "ok");
        requireContext(result, orderableUuid, patientUuid, locationUuid);
        BigDecimal amount = requiredDecimal(result, "amount");
        BigDecimal quantityBasis = requiredDecimal(result, "quantityBasis");
        if (amount.signum() < 0 || quantityBasis.compareTo(BigDecimal.ONE) != 0) {
            throw integrity("SRX_PRICE_VALUE_INTEGRITY");
        }
        String taxTreatment = requiredString(result, "taxTreatment", 32);
        if (!"excluded-not-evaluated".equals(taxTreatment)) {
            throw integrity("SRX_PRICE_TAX_TREATMENT_INTEGRITY");
        }
        String currency = requiredString(result, "currency", 3);
        if (!currency.matches("[A-Z]{3}")) {
            throw integrity("SRX_PRICE_CURRENCY_INTEGRITY");
        }
        return OrderHint.builder()
                .applicable(true)
                .orderableUuid(orderableUuid)
                .patientUuid(patientUuid)
                .locationUuid(locationUuid)
                .productName(requiredString(result, "productDisplay", 256))
                .productUom(requiredString(result, "productUom", 128))
                .productUomCode(requiredPositiveInteger(result, "productUomCode").toString())
                .currency(currency)
                .value(amount)
                .computedAt(requiredDate(result, "computedAt"))
                .quantityBasis(quantityBasis)
                .taxTreatment(taxTreatment)
                .pricelistRuleId(optionalPositiveInteger(result, "pricelistRuleId"))
                .build();
    }

    /** Calls the one Odoo-owned usable-stock method and accepts only its bounded DTO. */
    public OrderHint getAvailableToDispense(String orderableUuid, String locationUuid) {
        Map<?, ?> result = boundedResult(
                OdooConstants.METHOD_AVAILABLE_TO_DISPENSE,
                new Object[] {orderableUuid, locationUuid});
        String status = requiredString(result, "status", 32);
        if ("not-applicable".equals(status)) {
            requireKeys(result, Set.of("status", "orderable", "location", "reason"));
            requireContext(result, orderableUuid, null, locationUuid);
            if (!"non-stockable".equals(requiredString(result, "reason", 32))) {
                throw integrity("SRX_AVAILABILITY_APPLICABILITY_INTEGRITY");
            }
            return OrderHint.builder()
                    .applicable(false)
                    .orderableUuid(orderableUuid)
                    .locationUuid(locationUuid)
                    .build();
        }
        requireKeys(
                result,
                Set.of(
                        "status",
                        "orderable",
                        "location",
                        "productDisplay",
                        "productUom",
                        "productUomCode",
                        "quantity",
                        "reservationsDeducted",
                        "childLocationsIncluded",
                        "expirationExcluded",
                        "reservationMade",
                        "computedAt"));
        requireStatus(result, "ok");
        requireContext(result, orderableUuid, null, locationUuid);
        BigDecimal quantity = requiredDecimal(result, "quantity");
        if (quantity.signum() < 0
                || !requiredBoolean(result, "reservationsDeducted")
                || !requiredBoolean(result, "childLocationsIncluded")
                || !requiredBoolean(result, "expirationExcluded")
                || requiredBoolean(result, "reservationMade")) {
            throw integrity("SRX_AVAILABILITY_VALUE_INTEGRITY");
        }
        return OrderHint.builder()
                .applicable(true)
                .orderableUuid(orderableUuid)
                .locationUuid(locationUuid)
                .productName(requiredString(result, "productDisplay", 256))
                .productUom(requiredString(result, "productUom", 128))
                .productUomCode(requiredPositiveInteger(result, "productUomCode").toString())
                .value(quantity)
                .computedAt(requiredDate(result, "computedAt"))
                .build();
    }

    private Map<?, ?> boundedResult(String method, Object[] arguments) {
        Session session = SessionHolder.getOdooSession();
        if (session == null || session.getUserID() == 0) {
            throw new OdooReadFacadeException("SRX_ODOO_SESSION_UNAVAILABLE");
        }
        try {
            Object value = session.executeCommandKw(modelName(), method, arguments, session.getContext());
            if (!(value instanceof Map<?, ?> result)) {
                throw integrity("SRX_ODOO_BOUNDED_READ_INTEGRITY");
            }
            return result;
        } catch (XmlRpcException error) {
            throw mappedOdooFault(error);
        }
    }

    private static void requireKeys(Map<?, ?> result, Set<String> requiredKeys) {
        if (!result.keySet().equals(requiredKeys)) {
            throw integrity("SRX_ODOO_BOUNDED_READ_INTEGRITY");
        }
    }

    private static void requireStatus(Map<?, ?> result, String expected) {
        if (!expected.equals(requiredString(result, "status", 32))) {
            throw integrity("SRX_ODOO_BOUNDED_READ_INTEGRITY");
        }
    }

    private static void requireContext(
            Map<?, ?> result, String orderableUuid, String patientUuid, String locationUuid) {
        if (!Objects.equals(orderableUuid, result.get("orderable"))
                || !Objects.equals(locationUuid, result.get("location"))
                || (patientUuid != null && !Objects.equals(patientUuid, result.get("patient")))) {
            throw integrity("SRX_ORDER_HINT_CONTEXT_INTEGRITY");
        }
    }

    private static String requiredString(Map<?, ?> result, String key, int maximumLength) {
        Object value = result.get(key);
        if (!(value instanceof String text)
                || text.isBlank()
                || text.length() > maximumLength
                || !text.equals(text.trim())) {
            throw integrity("SRX_ODOO_BOUNDED_READ_INTEGRITY");
        }
        return text;
    }

    private static BigDecimal requiredDecimal(Map<?, ?> result, String key) {
        Object value = result.get(key);
        try {
            if (value instanceof BigDecimal decimal) {
                return decimal;
            }
            if (value instanceof Number number) {
                return new BigDecimal(number.toString());
            }
        } catch (NumberFormatException ignored) {
            // Converted to one stable integrity error below.
        }
        throw integrity("SRX_ODOO_BOUNDED_READ_INTEGRITY");
    }

    private static boolean requiredBoolean(Map<?, ?> result, String key) {
        Object value = result.get(key);
        if (!(value instanceof Boolean resultValue)) {
            throw integrity("SRX_ODOO_BOUNDED_READ_INTEGRITY");
        }
        return resultValue;
    }

    private static Integer requiredPositiveInteger(Map<?, ?> result, String key) {
        Integer value = optionalPositiveInteger(result, key);
        if (value == null) {
            throw integrity("SRX_ODOO_BOUNDED_READ_INTEGRITY");
        }
        return value;
    }

    private static Integer optionalPositiveInteger(Map<?, ?> result, String key) {
        Object value = result.get(key);
        if (value == null || Boolean.FALSE.equals(value)) {
            return null;
        }
        if (value instanceof Number number) {
            int integer = number.intValue();
            if (integer > 0 && new BigDecimal(number.toString()).compareTo(BigDecimal.valueOf(integer)) == 0) {
                return integer;
            }
        }
        throw integrity("SRX_ODOO_BOUNDED_READ_INTEGRITY");
    }

    private static Date requiredDate(Map<?, ?> result, String key) {
        Object value = result.get(key);
        if (value instanceof Date date) {
            return new Date(date.getTime());
        }
        if (value instanceof String text) {
            try {
                return Date.from(LocalDateTime.parse(text, DateTimeFormatter.ofPattern("uuuu-MM-dd HH:mm:ss"))
                        .toInstant(ZoneOffset.UTC));
            } catch (java.time.DateTimeException ignored) {
                // Converted to one stable integrity error below.
            }
        }
        throw integrity("SRX_ODOO_BOUNDED_READ_INTEGRITY");
    }

    private static OdooReadFacadeException mappedOdooFault(XmlRpcException error) {
        String message = error.getMessage();
        if (message != null) {
            for (String code : Set.of(
                    "SRX_ORDERABLE_NOT_FOUND", "SRX_PATIENT_NOT_FOUND", "SRX_LOCATION_NOT_FOUND")) {
                if (message.contains(code)) {
                    return new OdooReadFacadeException(code, error);
                }
            }
            for (String code : Set.of(
                    "SRX_ORDERABLE_MAPPING_INTEGRITY",
                    "SRX_PATIENT_MAPPING_INTEGRITY",
                    "SRX_LOCATION_MAPPING_INTEGRITY",
                    "SRX_COMPANY_CONTEXT_INTEGRITY",
                    "SRX_PRICE_CONTEXT_INTEGRITY",
                    "SRX_STOCK_CONTEXT_INTEGRITY")) {
                if (message.contains(code)) {
                    return new OdooReadFacadeException(code, error);
                }
            }
        }
        return new OdooReadFacadeException("SRX_ODOO_BOUNDED_READ_UNAVAILABLE", error);
    }

    private static OdooReadFacadeException integrity(String code) {
        return new OdooReadFacadeException(code);
    }
}
