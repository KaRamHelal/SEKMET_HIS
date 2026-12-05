/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.orthanc.handlers.orthanc;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.ozonehis.eip.openmrs.orthanc.Constants;
import com.ozonehis.eip.openmrs.orthanc.Utils;
import com.ozonehis.eip.openmrs.orthanc.config.OrthancConfig;
import com.ozonehis.eip.openmrs.orthanc.models.series.Series;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.apache.camel.ProducerTemplate;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.openmrs.eip.fhir.security.TokenCache;
import org.openmrs.eip.fhir.security.TokenInfo;
import org.springframework.test.util.ReflectionTestUtils;

class OrthancImagingStudyHandlerTest {

    private static final String SERIES_ID = "17cc7e52-4f1a3e4d-9182f727-56e9cc71-c037892f";

    @Mock
    private ProducerTemplate producerTemplate;

    @Mock
    private OrthancConfig orthancConfig;

    @Mock
    private TokenCache tokenCache;

    @InjectMocks
    private OrthancImagingStudyHandler orthancImagingStudyHandler;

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
    void shouldReturnSeriesByID() throws JsonProcessingException {
        // Setup
        String responseBody = new Utils().readJSON("response/orthanc-single-series-response.json");
        Map<String, Object> headers = new HashMap<>();
        headers.put(Constants.HEADER_SERIES_ID, SERIES_ID);

        // Mock
        when(producerTemplate.requestBodyAndHeaders(
                        eq("direct:orthanc-get-series-route"), isNull(), eq(headers), eq(String.class)))
                .thenReturn(responseBody);

        // Act
        Series result = orthancImagingStudyHandler.getSeriesByID(producerTemplate, SERIES_ID);

        // Verify
        assertEquals(SERIES_ID, result.getId());
        assertFalse(result.getInstances().isEmpty());
    }

    @Test
    void shouldUseTheExistingEipOauthTokenForOrthancWhenSsoIsEnabled() {
        TokenInfo tokenInfo = new TokenInfo();
        tokenInfo.setAccessToken("eip-access-token");
        when(tokenCache.getTokenInfo()).thenReturn(tokenInfo);

        OrthancConfig config = new OrthancConfig();
        config.setOrthancUsername("orthanc");
        config.setOrthancPassword("not-used-with-sso");
        ReflectionTestUtils.setField(config, "isOauthEnabled", true);
        ReflectionTestUtils.setField(config, "tokenCache", tokenCache);

        assertEquals("Bearer eip-access-token", config.authHeader());
    }

    @Test
    void shouldPutWorklistTagsWithForceFalseInTheJsonBody() {
        ObjectNode tags = new ObjectMapper().createObjectNode();
        tags.put("AccessionNumber", "ORD-123");

        ObjectNode request = orthancImagingStudyHandler.buildWorklistRequest(tags);

        assertFalse(request.path("Force").asBoolean(true));
        assertSame(tags, request.get("Tags"));
    }

    @Test
    void shouldUseShortForIdsAndSimplifyForKeywordTagReadback() throws Exception {
        List<String> requests = new ArrayList<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/worklists", exchange -> {
            String request = exchange.getRequestURI().toString();
            requests.add(request);
            String json = request.startsWith("/worklists/")
                    ? request.endsWith("format=Simplify")
                            ? "{\"ID\":\"worklist-a\",\"Tags\":{\"AccessionNumber\":\"ORD-123\",\"StudyInstanceUID\":\"1.2.3\"}}"
                            : "{\"ID\":\"worklist-a\",\"Tags\":{\"0008,0050\":\"ORD-123\"}}"
                    : "[{\"ID\":\"worklist-a\",\"Tags\":{}}]";
            byte[] response = json.getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(200, response.length);
            exchange.getResponseBody().write(response);
            exchange.close();
        });
        server.start();
        when(orthancConfig.getOrthancBaseUrl())
                .thenReturn("http://127.0.0.1:" + server.getAddress().getPort());
        when(orthancConfig.authHeader()).thenReturn("Bearer test-token");

        try {
            assertEquals(List.of("worklist-a"), orthancImagingStudyHandler.getWorklistIds());
            JsonNode tags = orthancImagingStudyHandler.getWorklistTags("worklist-a");
            assertEquals("ORD-123", tags.path("AccessionNumber").asText());
        } finally {
            server.stop(0);
        }

        assertEquals(
                List.of("/worklists?format=Short", "/worklists/worklist-a?format=Simplify"), requests);
    }

    @Test
    void shouldReturnEveryCurrentStudyIdentifier() throws JsonProcessingException {
        assertEquals(
                List.of("study-a", "study-b"),
                orthancImagingStudyHandler.studyIds(new ObjectMapper().readTree("[\"study-a\",\"study-b\"]")));
    }
}
