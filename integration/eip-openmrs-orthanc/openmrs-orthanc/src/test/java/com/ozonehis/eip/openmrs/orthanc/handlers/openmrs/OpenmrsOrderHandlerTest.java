/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.orthanc.handlers.openmrs;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;

import ca.uhn.fhir.rest.client.api.IGenericClient;
import ca.uhn.fhir.rest.gclient.IRead;
import ca.uhn.fhir.rest.gclient.IReadExecutable;
import ca.uhn.fhir.rest.gclient.IReadTyped;
import ca.uhn.fhir.rest.server.exceptions.ResourceNotFoundException;
import com.ozonehis.eip.openmrs.orthanc.config.OpenmrsConfig;
import com.sun.net.httpserver.HttpServer;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import org.hl7.fhir.r4.model.IdType;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.openmrs.eip.fhir.Constants;

class OpenmrsOrderHandlerTest {

    private static final String ORDER_NUMBER = "ORD-TEST-1";
    private static final String ORDER_UUID = "866f25bf-d930-4886-9332-75443047e38e";

    @Mock
    private OpenmrsConfig openmrsConfig;

    @Mock
    private IGenericClient openmrsFhirClient;

    @Mock
    private IRead read;

    @Mock
    private IReadTyped<ServiceRequest> readTyped;

    @Mock
    private IReadExecutable<ServiceRequest> readExecutable;

    @InjectMocks
    private OpenmrsOrderHandler openmrsOrderHandler;

    private static AutoCloseable mocksCloser;

    @BeforeEach
    void setup() {
        mocksCloser = openMocks(this);
    }

    @AfterAll
    static void close() throws Exception {
        mocksCloser.close();
    }

    @Test
    void shouldReturnNullWhenOrderLookupReturns404() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/openmrs/ws/rest/v1/order", exchange -> {
            byte[] body = "{\"error\": {\"message\": \"Order not found\"}}".getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(404, body.length);
            try (OutputStream output = exchange.getResponseBody()) {
                output.write(body);
            }
        });
        server.start();

        try {
            when(openmrsConfig.getOpenmrsBaseUrl())
                    .thenReturn("http://127.0.0.1:" + server.getAddress().getPort() + "/openmrs/");
            when(openmrsConfig.authHeader()).thenReturn("Basic dXNlcjpwYXNzd29yZA==");

            ServiceRequest result = openmrsOrderHandler.getActiveImagingOrderByOrderNumber(ORDER_NUMBER);
            assertNull(result);
        } finally {
            server.stop(0);
        }
    }

    @Test
    void shouldReturnNullWhenOrderSearchResultsEmpty() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/openmrs/ws/rest/v1/order", exchange -> {
            byte[] body = "{\"results\": []}".getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, body.length);
            try (OutputStream output = exchange.getResponseBody()) {
                output.write(body);
            }
        });
        server.start();

        try {
            when(openmrsConfig.getOpenmrsBaseUrl())
                    .thenReturn("http://127.0.0.1:" + server.getAddress().getPort() + "/openmrs/");
            when(openmrsConfig.authHeader()).thenReturn("Basic dXNlcjpwYXNzd29yZA==");

            ServiceRequest result = openmrsOrderHandler.getActiveImagingOrderByOrderNumber(ORDER_NUMBER);
            assertNull(result);
        } finally {
            server.stop(0);
        }
    }

    @Test
    void shouldReturnNullWhenFhirServiceRequestNotFound() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        String responseBody = "{\"results\": [{\"orderNumber\": \"" + ORDER_NUMBER + "\", \"uuid\": \"" + ORDER_UUID
                + "\", \"orderType\": {\"uuid\": \"" + Constants.IMAGING_ORDER_TYPE_UUID + "\"}}]}";
        server.createContext("/openmrs/ws/rest/v1/order", exchange -> {
            byte[] body = responseBody.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, body.length);
            try (OutputStream output = exchange.getResponseBody()) {
                output.write(body);
            }
        });
        server.start();

        try {
            when(openmrsConfig.getOpenmrsBaseUrl())
                    .thenReturn("http://127.0.0.1:" + server.getAddress().getPort() + "/openmrs/");
            when(openmrsConfig.authHeader()).thenReturn("Basic dXNlcjpwYXNzd29yZA==");

            when(openmrsFhirClient.read()).thenReturn(read);
            when(read.resource(ServiceRequest.class)).thenReturn(readTyped);
            when(readTyped.withId(ORDER_UUID)).thenReturn(readExecutable);
            when(readExecutable.execute()).thenThrow(new ResourceNotFoundException("Not found"));

            ServiceRequest result = openmrsOrderHandler.getActiveImagingOrderByOrderNumber(ORDER_NUMBER);
            assertNull(result);
        } finally {
            server.stop(0);
        }
    }

    @Test
    void shouldReturnActiveImagingOrderWhenFound() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        String responseBody = "{\"results\": [{\"orderNumber\": \"" + ORDER_NUMBER + "\", \"uuid\": \"" + ORDER_UUID
                + "\", \"orderType\": {\"uuid\": \"" + Constants.IMAGING_ORDER_TYPE_UUID + "\"}}]}";
        server.createContext("/openmrs/ws/rest/v1/order", exchange -> {
            byte[] body = responseBody.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, body.length);
            try (OutputStream output = exchange.getResponseBody()) {
                output.write(body);
            }
        });
        server.start();

        try {
            when(openmrsConfig.getOpenmrsBaseUrl())
                    .thenReturn("http://127.0.0.1:" + server.getAddress().getPort() + "/openmrs/");
            when(openmrsConfig.authHeader()).thenReturn("Basic dXNlcjpwYXNzd29yZA==");

            ServiceRequest sr = new ServiceRequest();
            sr.setId(new IdType("ServiceRequest", ORDER_UUID));
            sr.setStatus(ServiceRequest.ServiceRequestStatus.ACTIVE);
            sr.setIntent(ServiceRequest.ServiceRequestIntent.ORDER);

            when(openmrsFhirClient.read()).thenReturn(read);
            when(read.resource(ServiceRequest.class)).thenReturn(readTyped);
            when(readTyped.withId(ORDER_UUID)).thenReturn(readExecutable);
            when(readExecutable.execute()).thenReturn(sr);

            ServiceRequest result = openmrsOrderHandler.getActiveImagingOrderByOrderNumber(ORDER_NUMBER);
            assertNotNull(result);
            assertEquals(ORDER_UUID, result.getIdPart());
        } finally {
            server.stop(0);
        }
    }
}
