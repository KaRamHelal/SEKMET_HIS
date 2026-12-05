/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.routes;

import com.ozonehis.eip.odoo.openmrs.processors.BedOccupancyProcessor;
import com.ozonehis.eip.odoo.openmrs.processors.MedicalSupplyDispenseProcessor;
import com.ozonehis.eip.odoo.openmrs.processors.MedicationDispenseProcessor;
import org.apache.camel.LoggingLevel;
import org.apache.camel.builder.RouteBuilder;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.mysql.watcher.Event;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

/**
 * The one raw-CDC destination for committed clinical fulfillment facts owned by OpenMRS.
 *
 * <p>The upstream FHIR route library does not provide a MedicationDispense watcher. These
 * fulfillment and occupancy tables therefore remain inside the existing Debezium consumer, management database,
 * offsets, history and retry route, then hydrate through their canonical OpenMRS API before the
 * bounded Odoo write.
 */
@Component
public class ClinicalFulfillmentRouting extends RouteBuilder {

    static final String MEDICATION_DISPENSE_TABLE = "medication_dispense";

    static final String MEDICAL_SUPPLY_DISPENSE_TABLE = "medical_supply_dispense";

    static final String BED_PATIENT_ASSIGNMENT_TABLE = "bed_patient_assignment_map";

    @Autowired
    private MedicationDispenseProcessor medicationDispenseProcessor;

    @Autowired
    private MedicalSupplyDispenseProcessor medicalSupplyDispenseProcessor;

    @Autowired
    private BedOccupancyProcessor bedOccupancyProcessor;

    @Override
    public void configure() {
        // spotless:off
        from("direct:clinical-fulfillment-db-event")
                .routeId("clinical-fulfillment-to-odoo-stock-router")
                // The watcher owns durable failure handling. A child route error handler would
                // consume the exception boundary before watcherErrorHandler can persist the
                // original event in sender_retry_queue.
                .errorHandler(noErrorHandler())
                .process(exchange -> {
                    if (!(exchange.getMessage().getBody() instanceof Event)) {
                        throw new EIPException("Clinical fulfillment route requires a committed database event");
                    }
                })
                .choice()
                    .when(exchange -> MEDICATION_DISPENSE_TABLE.equals(tableName(exchange.getMessage().getBody(Event.class))))
                        .log(LoggingLevel.INFO, "Hydrating committed MedicationDispense for authoritative Odoo stock")
                        .process(medicationDispenseProcessor)
                    .when(exchange -> MEDICAL_SUPPLY_DISPENSE_TABLE.equals(tableName(exchange.getMessage().getBody(Event.class))))
                        .log(LoggingLevel.INFO, "Hydrating committed MedicalSupplyDispense for authoritative Odoo stock")
                        .process(medicalSupplyDispenseProcessor)
                    .when(exchange -> BED_PATIENT_ASSIGNMENT_TABLE.equals(tableName(exchange.getMessage().getBody(Event.class))))
                        .log(LoggingLevel.INFO, "Hydrating committed bed occupancy for authoritative Odoo billing")
                        .process(bedOccupancyProcessor)
                    .otherwise()
                        .log(LoggingLevel.DEBUG, "Clinical fulfillment destination ignored non-fulfillment table ${body.tableName}")
                .end();
        // spotless:on
    }

    private static String tableName(Event event) {
        return event == null ? null : event.getTableName();
    }
}
