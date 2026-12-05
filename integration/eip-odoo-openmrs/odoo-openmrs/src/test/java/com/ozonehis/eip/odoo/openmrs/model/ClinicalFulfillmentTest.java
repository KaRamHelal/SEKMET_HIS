/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.model;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;

import java.math.BigDecimal;
import java.util.Set;
import org.junit.jupiter.api.Test;

class ClinicalFulfillmentTest {

    private static final String RESOURCE_UUID = "08f34e6a-2dd7-4eb7-a617-3416b2f6c003";

    private static final String PATIENT_UUID = "9a936e42-904d-4d9d-a92e-e910245c0435";

    private static final String VISIT_UUID = "fe773f13-aead-44f2-9801-84f20d051d5f";

    private static final String REQUEST_UUID = "1e90f3e1-c551-4d20-88fb-6b93a30f7250";

    private static final String LOCATION_UUID = "7f65d926-57d6-4402-ae10-a5b3bcbf7986";

    private static final String UOM_UUID = "1513AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";

    private static final String DRUG_UUID = "d8d79a46-b69d-542a-a198-c310941d94ba";

    @Test
    void shouldProduceTheExactOdooPayloadAndLosslessLargeVersion() {
        ClinicalFulfillment fulfillment = fulfillment("completed", new BigDecimal("2.00"));

        assertEquals(
                Set.of(
                        "resource_type",
                        "resource_uuid",
                        "source_version",
                        "digest",
                        "patient_uuid",
                        "visit_uuid",
                        "request_resource_type",
                        "request_resource_uuid",
                        "location_uuid",
                        "quantity",
                        "uom_external_id",
                        "orderable_uuid"),
                fulfillment.toOdooPayload().keySet());
        assertEquals(1735689600123L, fulfillment.toOdooPayload().get("source_version"));
        assertEquals("init." + UOM_UUID, fulfillment.toOdooPayload().get("uom_external_id"));
        assertEquals(DRUG_UUID, fulfillment.toOdooPayload().get("orderable_uuid"));
        assertEquals(64, fulfillment.digest().length());
        assertEquals(
                fulfillment.digest(), fulfillment("completed", new BigDecimal("2")).digest());
        assertNotEquals(fulfillment.digest(), fulfillment("stopped", new BigDecimal("2")).digest());
    }

    private ClinicalFulfillment fulfillment(String state, BigDecimal quantity) {
        return new ClinicalFulfillment(
                "MedicationDispense",
                RESOURCE_UUID,
                1735689600123L,
                state,
                PATIENT_UUID,
                VISIT_UUID,
                "MedicationRequest",
                REQUEST_UUID,
                LOCATION_UUID,
                quantity,
                ClinicalFulfillment.uomExternalId(UOM_UUID),
                DRUG_UUID);
    }
}
