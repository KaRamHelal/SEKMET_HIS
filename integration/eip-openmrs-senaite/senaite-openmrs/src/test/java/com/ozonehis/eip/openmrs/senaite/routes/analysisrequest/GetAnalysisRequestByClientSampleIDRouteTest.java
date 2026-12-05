/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.senaite.routes.analysisrequest;

import static org.apache.camel.builder.AdviceWith.adviceWith;

import com.ozonehis.eip.openmrs.senaite.Constants;
import com.ozonehis.eip.openmrs.senaite.config.SenaiteConfig;
import java.util.HashMap;
import java.util.Map;
import org.apache.camel.Endpoint;
import org.apache.camel.RoutesBuilder;
import org.apache.camel.builder.AdviceWithRouteBuilder;
import org.apache.camel.component.mock.MockEndpoint;
import org.apache.camel.test.spring.junit5.CamelSpringTestSupport;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.context.support.AbstractApplicationContext;
import org.springframework.context.support.StaticApplicationContext;

class GetAnalysisRequestByClientSampleIDRouteTest extends CamelSpringTestSupport {
    private static final String GET_ANALYSIS_REQUEST_ROUTE =
            "direct:senaite-get-analysis-request-by-client-sample-id-route";

    @Override
    protected RoutesBuilder createRouteBuilder() {
        SenaiteConfig senaiteConfig = new SenaiteConfig();
        senaiteConfig.setSenaiteBaseUrl("http://localhost:8080/senaite");
        senaiteConfig.setSenaiteUsername("admin");
        senaiteConfig.setSenaitePassword("password");
        return new GetAnalysisRequestByClientSampleIDRoute(senaiteConfig);
    }

    @Override
    protected AbstractApplicationContext createApplicationContext() {
        return new StaticApplicationContext();
    }

    @BeforeEach
    public void setup() throws Exception {
        SenaiteConfig senaiteConfig = new SenaiteConfig();
        senaiteConfig.setSenaiteBaseUrl("http://localhost:8080/senaite");
        senaiteConfig.setSenaiteUsername("admin");
        senaiteConfig.setSenaitePassword("password");
        context.addRoutes(new GetAnalysisRequestRoute(senaiteConfig));
        adviceWith("senaite-get-analysis-request-by-client-sample-id-route", context, new AdviceWithRouteBuilder() {

            @Override
            public void configure() {
                weaveByToUri("http://localhost:8080/senaite/@@API/senaite/v1/AnalysisRequest*")
                        .replace()
                        .to("mock:get-analyses-route");
            }
        });
        adviceWith("senaite-get-modified-analysis-requests-route", context, new AdviceWithRouteBuilder() {

            @Override
            public void configure() {
                // Camel's toUri wildcard is a trailing '*' only; a mid-pattern match must be a (case-insensitive)
                // regex over the normalized dynamic URI, whose query parameters Camel may reorder
                weaveByToUri("http.*/AnalysisRequest.*sort_on=modified.*")
                        .replace()
                        .to("mock:get-modified-analysis-requests-route");
            }
        });
        adviceWith("senaite-get-attachment-by-uid-route", context, new AdviceWithRouteBuilder() {

            @Override
            public void configure() {
                weaveByToUri("http://localhost:8080/senaite/@@API/senaite/v1/attachment/*")
                        .replace()
                        .to("mock:get-attachment-by-uid-route");
            }
        });

        Endpoint defaultEndpoint = context.getEndpoint(GET_ANALYSIS_REQUEST_ROUTE);
        template.setDefaultEndpoint(defaultEndpoint);
    }

    @Test
    public void shouldGetAnalysisRequest() throws Exception {
        Map<String, Object> headers = new HashMap<>();
        headers.put(
                Constants.HEADER_CLIENT_SAMPLE_ID,
                "http://localhost:8081/senaite/@@API/senaite/v1/AnalysisRequest?getClientSampleID=client_sample_id&catalog=senaite_catalog_sample&complete=true");

        // Expectations
        MockEndpoint mockEndpoint = getMockEndpoint("mock:get-analyses-route");
        mockEndpoint.expectedMessageCount(1);
        mockEndpoint.expectedHeaderReceived(
                Constants.HEADER_CLIENT_SAMPLE_ID,
                "http://localhost:8081/senaite/@@API/senaite/v1/AnalysisRequest?getClientSampleID=client_sample_id&catalog=senaite_catalog_sample&complete=true");
        mockEndpoint.setResultWaitTime(100);

        // Act
        template.send(GET_ANALYSIS_REQUEST_ROUTE, exchange -> {
            exchange.getMessage().setHeaders(headers);
        });

        // Verify
        mockEndpoint.assertIsSatisfied();
    }

    @Test
    void shouldGetOneDescendingModifiedCatalogPage() throws Exception {
        MockEndpoint mockEndpoint = getMockEndpoint("mock:get-modified-analysis-requests-route");
        mockEndpoint.expectedMessageCount(1);
        mockEndpoint.expectedHeaderReceived(Constants.HEADER_BATCH_START, 200);

        template.send("direct:senaite-get-modified-analysis-requests-route", exchange ->
                exchange.getMessage().setHeader(Constants.HEADER_BATCH_START, 200));

        mockEndpoint.assertIsSatisfied();
    }

    @Test
    void shouldGetOneCompleteAttachmentWithOriginalFileData() throws Exception {
        MockEndpoint mockEndpoint = getMockEndpoint("mock:get-attachment-by-uid-route");
        mockEndpoint.expectedMessageCount(1);
        mockEndpoint.expectedHeaderReceived(Constants.HEADER_ATTACHMENT_UID, "attachment-1");
        mockEndpoint.expectedHeaderReceived(Constants.CAMEL_HTTP_METHOD, Constants.GET);
        mockEndpoint.expectedHeaderReceived(Constants.CONTENT_TYPE, Constants.APPLICATION_JSON);

        template.send("direct:senaite-get-attachment-by-uid-route", exchange ->
                exchange.getMessage().setHeader(Constants.HEADER_ATTACHMENT_UID, "attachment-1"));

        mockEndpoint.assertIsSatisfied();
    }
}
