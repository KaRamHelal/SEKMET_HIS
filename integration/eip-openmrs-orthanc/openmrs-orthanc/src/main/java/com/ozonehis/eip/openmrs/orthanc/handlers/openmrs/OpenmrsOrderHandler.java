/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.orthanc.handlers.openmrs;

import ca.uhn.fhir.rest.client.api.IGenericClient;
import ca.uhn.fhir.rest.server.exceptions.ResourceNotFoundException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.ozonehis.eip.openmrs.orthanc.config.OpenmrsConfig;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import okhttp3.HttpUrl;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import org.apache.camel.ProducerTemplate;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.Patient;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.fhir.Constants;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Component
public class OpenmrsOrderHandler {

    private static final String ACTIVE_IMAGING_ORDERS_SQL =
            "sql:SELECT o.uuid FROM orders o JOIN order_type ot ON ot.order_type_id = o.order_type_id "
                    + "WHERE ot.uuid = '" + Constants.IMAGING_ORDER_TYPE_UUID + "' "
                    + "AND o.voided = 0 AND o.order_action <> 'DISCONTINUE' "
                    + "AND o.date_activated <= CURRENT_TIMESTAMP "
                    + "AND ((o.date_stopped IS NULL AND o.auto_expire_date IS NULL) "
                    + "OR (o.date_stopped IS NULL AND o.auto_expire_date >= CURRENT_TIMESTAMP) "
                    + "OR o.date_stopped >= CURRENT_TIMESTAMP) ORDER BY o.order_id"
                    + "?dataSource=#openmrsDataSource";

    private final ObjectMapper objectMapper = new ObjectMapper();

    private final OkHttpClient httpClient = new OkHttpClient();

    @Autowired
    private IGenericClient openmrsFhirClient;

    @Autowired
    private OpenmrsConfig openmrsConfig;

    public List<Bundle> getActiveImagingOrders(ProducerTemplate producerTemplate) {
        List<?> rows = producerTemplate.requestBody(ACTIVE_IMAGING_ORDERS_SQL, null, List.class);
        List<Bundle> orders = new ArrayList<>();
        for (Object row : rows) {
            if (!(row instanceof Map<?, ?> values) || values.get("uuid") == null) {
                throw new EIPException("Active imaging order selector returned an invalid row");
            }
            orders.add(hydrateBundle(values.get("uuid").toString()));
        }
        return orders;
    }

    public ServiceRequest getActiveImagingOrderByOrderNumber(String orderNumber) {
        ServiceRequest request = getImagingOrderByOrderNumber(orderNumber);
        return request != null
                        && request.getStatus() == ServiceRequest.ServiceRequestStatus.ACTIVE
                        && request.getIntent() == ServiceRequest.ServiceRequestIntent.ORDER
                ? request
                : null;
    }

    public ServiceRequest getImagingOrderByOrderNumber(String orderNumber) {
        JsonNode order = getNativeOrder(orderNumber);
        if (order == null) {
            return null;
        }
        if (!orderNumber.equals(order.path("orderNumber").asText())
                || !Constants.IMAGING_ORDER_TYPE_UUID.equals(order.path("orderType").path("uuid").asText())) {
            return null;
        }
        String uuid = order.path("uuid").asText();
        if (uuid.isBlank()) {
            return null;
        }
        return readServiceRequest(uuid);
    }

    private Bundle hydrateBundle(String orderUuid) {
        ServiceRequest request = readServiceRequest(orderUuid);
        if (request == null) {
            throw new EIPException("Imaging order not found for UUID: " + orderUuid);
        }
        String patientUuid = request.getSubject().getReferenceElement().getIdPart();
        if (patientUuid == null || patientUuid.isBlank()) {
            throw new EIPException("Imaging order has no patient reference");
        }
        Patient patient = openmrsFhirClient
                .read()
                .resource(Patient.class)
                .withId(patientUuid)
                .execute();
        Bundle bundle = new Bundle();
        bundle.addEntry().setResource(patient);
        bundle.addEntry().setResource(request);
        return bundle;
    }

    private ServiceRequest readServiceRequest(String orderUuid) {
        try {
            return openmrsFhirClient
                    .read()
                    .resource(ServiceRequest.class)
                    .withId(orderUuid)
                    .execute();
        } catch (ResourceNotFoundException e) {
            return null;
        }
    }

    private JsonNode getNativeOrder(String orderNumber) {
        if (orderNumber == null || orderNumber.isBlank()) {
            return null;
        }
        HttpUrl base = HttpUrl.get(openmrsConfig.getOpenmrsBaseUrl());
        HttpUrl url = base.newBuilder()
                .addPathSegments("ws/rest/v1/order")
                .addQueryParameter("orderNumber", orderNumber)
                .addQueryParameter("v", "full")
                .addQueryParameter("limit", "2")
                .build();
        Request request = new Request.Builder()
                .url(url)
                .header("Accept", "application/json")
                .header("Authorization", openmrsConfig.authHeader())
                .build();
        try (Response response = httpClient.newCall(request).execute()) {
            if (response.code() == 404) {
                return null;
            }
            if (!response.isSuccessful()) {
                throw new EIPException("OpenMRS order lookup failed with HTTP " + response.code());
            }
            JsonNode results = objectMapper
                    .readTree(Objects.requireNonNull(response.body()).string())
                    .path("results");
            if (!results.isArray()) {
                throw new EIPException("OpenMRS order-number search response is invalid");
            }
            if (results.size() == 0) {
                return null;
            }
            if (results.size() != 1) {
                throw new EIPException("OpenMRS order number is not unique");
            }
            return results.get(0);
        } catch (IOException e) {
            throw new EIPException("OpenMRS order lookup failed: " + e.getMessage());
        }
    }
}
