/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.client;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.ozonehis.eip.odoo.openmrs.model.SaleOrder;
import com.ozonehis.eip.odoo.openmrs.model.ServiceFulfillmentSelection;
import java.util.LinkedHashMap;
import java.util.Map;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.Mockito;
import org.springframework.core.env.Environment;

class OdooUtilsTest {

    private OdooUtils odooUtils;

    @BeforeEach
    void setup() {
        Environment mockEnvironment = Mockito.mock(Environment.class);
        odooUtils = new OdooUtils();
        odooUtils.setEnvironment(mockEnvironment);
    }

    @Test
    void shouldReturnDateInyyyy_MM_ddGivenDateInEEE_MMM_ddFormat() {
        // Setup
        String date = "Tue Dec 30 04:28:58 IST 1997";

        // Act
        String result = OdooUtils.convertEEEMMMddDateToOdooFormat(date);

        // Verify
        assertEquals("1997-12-30", result);
    }

    @Test
    void shouldReturnEmptyDateGivenDateInDifferentFormat() {
        // Setup
        String date = "Tue 30 04:28:58 IST 1997";

        // Act
        String result = OdooUtils.convertEEEMMMddDateToOdooFormat(date);

        // Verify
        assertEquals("", result);
    }

    @Test
    void shouldExcludeNullFieldsWhenConvertingObjectToMap() throws Exception {
        // Setup
        SaleOrder saleOrder = new SaleOrder();
        saleOrder.setOpenmrsVisitUuid("visit-123");
        saleOrder.setOrderState("draft");

        // Act
        Map<String, Object> result = odooUtils.convertObjectToMap(saleOrder);

        // Verify
        assertEquals("visit-123", result.get("srx_openmrs_visit_uuid"));
        assertEquals("draft", result.get("state"));
        assertFalse(result.containsKey("company_id"));
        assertFalse(result.containsKey("partner_id"));
    }

    @Test
    void shouldBuildTheCanonicalRequestPayloadFromNativeIdentities() {
        ServiceRequest request = new ServiceRequest();
        request.setId("68de0ce1-7f75-45a1-bab1-b2a1702cf233");
        request.getMeta().setVersionId("4");
        request.setSubject(new Reference("Patient/f6689bd7-44aa-4f26-9f59-3f70a49d91ef"));
        request.getCode().addCoding().setSystem("http://snomed.info/sct").setCode("123");
        request.getCode().addCoding().setCode("393b1fd0-b810-4349-bace-d98acbf1c184");
        request.getCode().setText("Complete blood count");
        Encounter encounter = new Encounter();
        encounter.setId("2742a5cc-a250-4d1a-b624-4f4d5ac70589");
        encounter.setPartOf(new Reference("Visit/6d230ac6-8f66-42ce-9188-835b05074bb4"));
        encounter.addLocation().setLocation(
                new Reference("Location/8d6c993e-c2cc-11de-8d13-0010c6dffd0f"));
        ServiceFulfillmentSelection selection = new ServiceFulfillmentSelection(
                "internal",
                null,
                "on-site:8d6c993e-c2cc-11de-8d13-0010c6dffd0f",
                "hospital",
                null);

        Map<String, Object> payload = OdooClient.clinicalRequestPayload(
                request,
                selection,
                "f6689bd7-44aa-4f26-9f59-3f70a49d91ef",
                encounter,
                3,
                "upsert",
                null,
                null);

        assertEquals("393b1fd0-b810-4349-bace-d98acbf1c184", payload.get("orderable_uuid"));
        assertEquals(false, payload.get("uom_external_id"));
        assertEquals(3, payload.get("company_id"));
        assertEquals(64, ((String) payload.get("digest")).length());
    }

    @Test
    void shouldKeepACielLaboratoryOrderableExactly() {
        // D237: CIEL concepts have OpenMRS UUIDs such as 785AAAA..., not RFC UUIDs
        ServiceRequest request = new ServiceRequest();
        request.setId("68de0ce1-7f75-45a1-bab1-b2a1702cf233");
        request.getMeta().setVersionId("4");
        request.setSubject(new Reference("Patient/f6689bd7-44aa-4f26-9f59-3f70a49d91ef"));
        request.getCode().addCoding().setCode("785AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA");
        request.getCode().setText("Alkaline phosphatase");
        Encounter encounter = new Encounter();
        encounter.setId("2742a5cc-a250-4d1a-b624-4f4d5ac70589");
        encounter.setPartOf(new Reference("Visit/6d230ac6-8f66-42ce-9188-835b05074bb4"));
        encounter.addLocation().setLocation(
                new Reference("Location/8d6c993e-c2cc-11de-8d13-0010c6dffd0f"));
        ServiceFulfillmentSelection selection = new ServiceFulfillmentSelection(
                "internal",
                null,
                "on-site:8d6c993e-c2cc-11de-8d13-0010c6dffd0f",
                "hospital",
                null);

        Map<String, Object> payload = OdooClient.clinicalRequestPayload(
                request,
                selection,
                "f6689bd7-44aa-4f26-9f59-3f70a49d91ef",
                encounter,
                3,
                "upsert",
                null,
                null);

        assertEquals("785AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", payload.get("orderable_uuid"));
    }

    @Test
    void shouldRejectAnAcknowledgementThatCannotBindTheSentRequest() {
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("resource_type", "ServiceRequest");
        payload.put("resource_uuid", "68de0ce1-7f75-45a1-bab1-b2a1702cf233");
        payload.put("source_version", 4L);
        payload.put("digest", "1".repeat(64));
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("status", "applied");
        response.put("resource_type", "ServiceRequest");
        response.put("resource_uuid", "wrong");
        response.put("source_version", "4");
        response.put("digest", "1".repeat(64));
        response.put("conflict_digest", false);
        response.put("state", "provisional");
        response.put("detail", false);

        assertThrows(
                RuntimeException.class,
                () -> OdooClient.validateClinicalRequestResponse(payload, response));
    }
}
