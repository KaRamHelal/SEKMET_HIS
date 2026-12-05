/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.routes;

import com.ozonehis.eip.odoo.openmrs.processors.ProcedureProcessor;
import lombok.Setter;
import org.apache.camel.LoggingLevel;
import org.apache.camel.builder.RouteBuilder;
import org.hl7.fhir.r4.model.Procedure;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Setter
@Component
public class ProcedureRouting extends RouteBuilder {

    @Autowired
    private ProcedureProcessor procedureProcessor;

    @Override
    public void configure() {
        // spotless:off
        from("direct:fhir-procedure")
                .routeId("procedure-to-sale-order-router")
                .filter(body().isNotNull())
                .filter(exchange -> exchange.getMessage().getBody() instanceof Procedure
                        || exchange.getMessage().getBody() instanceof String)
                .process(procedureProcessor)
                .log(LoggingLevel.INFO, "Processing Procedure")
                .end();
        // spotless:on
    }
}
