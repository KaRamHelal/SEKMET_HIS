/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.orthanc.routes;

import com.ozonehis.eip.openmrs.orthanc.converters.ResourceConverter;
import com.ozonehis.eip.openmrs.orthanc.processors.ImagingStudyProcessor;
import com.ozonehis.eip.openmrs.orthanc.processors.ServiceRequestProcessor;
import lombok.Setter;
import org.apache.camel.LoggingLevel;
import org.apache.camel.builder.RouteBuilder;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.openmrs.eip.EIPException;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Setter
@Component
public class ImagingStudyRouting extends RouteBuilder {

    private static final String SERVICE_REQUEST_ID = "service.request.id";

    private static final String FHIR_RESOURCE_TYPE = "fhir.resource.type";

    private static final String SERVICE_REQUEST_SEARCH = "id=${exchangeProperty."
            + SERVICE_REQUEST_ID
            + "}&resource=${exchangeProperty."
            + FHIR_RESOURCE_TYPE
            + "}&include=ServiceRequest:patient";

    @Autowired
    private ImagingStudyProcessor imagingStudyProcessor;

    @Autowired
    private ServiceRequestProcessor serviceRequestProcessor;

    @Autowired
    private ResourceConverter resourceConverter;

    @Override
    public void configure() {
        getContext().getTypeConverterRegistry().addTypeConverters(resourceConverter);
        // spotless:off
        from("direct:fhir-servicerequest")
            .routeId("imaging-service-request-to-worklist")
            .filter(body().isNotNull())
            .choice()
                .when(exchange -> exchange.getMessage().getBody() instanceof String)
                    .process(serviceRequestProcessor)
                .when(exchange -> exchange.getMessage().getBody() instanceof ServiceRequest)
                    .process(exchange -> {
                        ServiceRequest request = exchange.getMessage().getBody(ServiceRequest.class);
                        exchange.setProperty(FHIR_RESOURCE_TYPE, request.fhirType());
                        exchange.setProperty(SERVICE_REQUEST_ID, request.getIdElement().getIdPart());
                    })
                    .toD("openmrs-fhir://?" + SERVICE_REQUEST_SEARCH)
                    .process(serviceRequestProcessor)
                .otherwise()
                    .process(exchange -> {
                        throw new EIPException("Imaging ServiceRequest route received an unsupported body");
                    })
            .end();

        from("scheduler:studyUpdate?initialDelay={{eip.imaging.poll.initialDelayMillis}}"
                + "&delay={{eip.imaging.poll.intervalMillis}}&useFixedDelay=true")
            .routeId("poll-orthanc")
            .log(LoggingLevel.DEBUG, "Orthanc changes poll started")
            .process(imagingStudyProcessor::preparePoll)
            .to("direct:orthanc-get-studies-route")
            .process(imagingStudyProcessor)
            .log(LoggingLevel.INFO, "Orthanc changes poll completed")
                .end();
        // spotless:on
    }
}
