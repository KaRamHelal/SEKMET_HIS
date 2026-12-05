/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.orthanc.handlers.openmrs;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;

import com.ozonehis.eip.openmrs.orthanc.Utils;
import com.ozonehis.eip.openmrs.orthanc.config.OpenmrsConfig;
import com.ozonehis.eip.openmrs.orthanc.models.obs.Attachment;
import com.sun.net.httpserver.HttpServer;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.InjectMocks;
import org.mockito.Mock;

class OpenmrsObsHandlerTest {

    private static final String PATIENT_UUID = "7a43f897-4aad-4578-8680-e433acaa615d";

    private static final String OBS_UUID = "c16da8bf-a2ea-4dd7-b1d4-bae2f6bd663b";

    @Mock
    private OpenmrsConfig openmrsConfig;

    @InjectMocks
    private OpenmrsObsHandler openmrsObsHandler;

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
    void shouldReturnAttachmentsFromTheAuthenticatedPatientSearch() throws Exception {
        String basicAuthHeader = "Basic dXNlcjpwYXNzd29yZA=="; // Mocked auth header
        String responseBody = new Utils().readJSON("response/openmrs-obs-response.json");
        AtomicReference<String> requestMethod = new AtomicReference<>();
        AtomicReference<String> requestPath = new AtomicReference<>();
        AtomicReference<String> requestQuery = new AtomicReference<>();
        AtomicReference<String> authorization = new AtomicReference<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/openmrs/ws/rest/v1/attachment", exchange -> {
            requestMethod.set(exchange.getRequestMethod());
            requestPath.set(exchange.getRequestURI().getPath());
            requestQuery.set(exchange.getRequestURI().getRawQuery());
            authorization.set(exchange.getRequestHeaders().getFirst("Authorization"));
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
            when(openmrsConfig.authHeader()).thenReturn(basicAuthHeader);

            List<Attachment> result = openmrsObsHandler.getAttachments(PATIENT_UUID);

            assertEquals(1, result.size());
            assertEquals(OBS_UUID, result.get(0).getUuid());
            assertEquals("GET", requestMethod.get());
            assertEquals("/openmrs/ws/rest/v1/attachment", requestPath.get());
            assertEquals("patient=" + PATIENT_UUID + "&v=full&limit=100", requestQuery.get());
            assertEquals(basicAuthHeader, authorization.get());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void shouldReturnEmptyListWhenAttachmentEndpointReturns404() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/openmrs/ws/rest/v1/attachment", exchange -> {
            byte[] body = "{\"error\": \"Not found\"}".getBytes(StandardCharsets.UTF_8);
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

            List<Attachment> result = openmrsObsHandler.getAttachments(PATIENT_UUID);

            assertEquals(0, result.size());
        } finally {
            server.stop(0);
        }
    }
}
