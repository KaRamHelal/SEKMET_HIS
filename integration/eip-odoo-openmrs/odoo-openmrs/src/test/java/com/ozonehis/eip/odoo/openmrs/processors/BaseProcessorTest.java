/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.processors;

import static org.openmrs.eip.fhir.Constants.HEADER_FHIR_EVENT_TYPE;

import java.util.HashMap;
import java.util.Map;
import org.apache.camel.Exchange;
import org.apache.camel.Message;
import org.apache.camel.impl.DefaultCamelContext;
import org.apache.camel.support.DefaultExchange;
import org.apache.camel.support.DefaultMessage;
import org.apache.camel.test.spring.junit5.CamelSpringTestSupport;
import org.hl7.fhir.r4.model.CodeType;
import org.hl7.fhir.r4.model.DomainResource;
import org.hl7.fhir.r4.model.Extension;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.Resource;
import org.hl7.fhir.r4.model.StringType;
import org.springframework.context.support.AbstractApplicationContext;
import org.springframework.context.support.StaticApplicationContext;

public abstract class BaseProcessorTest extends CamelSpringTestSupport {

    protected static final String FULFILLMENT_EXTENSION_URL =
            "https://sekmet-his.org/fhir/StructureDefinition/service-fulfillment";

    protected Exchange createExchange(Resource resource, String eventType) {
        Message message = new DefaultMessage(new DefaultCamelContext());
        message.setBody(resource);
        Map<String, Object> headers = new HashMap<>();
        headers.put(HEADER_FHIR_EVENT_TYPE, eventType);
        message.setHeaders(headers);
        Exchange exchange = new DefaultExchange(new DefaultCamelContext());
        exchange.setMessage(message);
        return exchange;
    }

    protected <T extends DomainResource> T addInternalHospitalFulfillment(T resource) {
        Extension fulfillment = new Extension(FULFILLMENT_EXTENSION_URL);
        fulfillment.addExtension("fulfillmentDestination", new CodeType("internal"));
        fulfillment.addExtension(
                "serviceLocation", new Reference("Location/8d6c993e-c2cc-11de-8d13-0010c6dffd0f"));
        fulfillment.addExtension("billingResponsibility", new CodeType("hospital"));
        resource.addExtension(fulfillment);
        return resource;
    }

    protected <T extends DomainResource> T addDirectPaidFulfillment(T resource) {
        Extension fulfillment = new Extension(FULFILLMENT_EXTENSION_URL);
        fulfillment.addExtension("fulfillmentDestination", new CodeType("external"));
        fulfillment.addExtension("serviceLocation", new StringType("External provider"));
        fulfillment.addExtension("billingResponsibility", new CodeType("patient-pays-provider"));
        resource.addExtension(fulfillment);
        return resource;
    }

    @Override
    protected AbstractApplicationContext createApplicationContext() {
        return new StaticApplicationContext();
    }
}
