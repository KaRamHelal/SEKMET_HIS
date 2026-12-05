/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.api;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.AdditionalMatchers.aryEq;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;

import com.odoojava.api.Context;
import com.odoojava.api.Row;
import com.odoojava.api.Session;
import com.ozonehis.fhir.odoo.OdooConstants;
import com.ozonehis.fhir.odoo.SessionHolder;
import com.ozonehis.fhir.odoo.model.OrderHint;
import com.ozonehis.fhir.odoo.model.Product;
import java.math.BigDecimal;
import java.util.Date;
import java.util.Map;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.mockito.InjectMocks;

class ProductServiceTest {

    @InjectMocks
    private ProductService productService;

    private AutoCloseable mockCloser;

    @BeforeEach
    void setUp() {
        mockCloser = openMocks(this);
    }

    @AfterEach
    void tearDown() throws Exception {
        mockCloser.close();
    }

    @Test
    @DisplayName("should map row to Product")
    void shouldMapRowToProduct() {
        Row row = mock(Row.class);
        when(row.get("id")).thenReturn(1);
        when(row.get("display_name")).thenReturn("Product A");
        when(row.get("name")).thenReturn("PA");
        when(row.get("description")).thenReturn("Patient orderable");
        when(row.get("active")).thenReturn(true);
        when(row.get("code")).thenReturn("P001");
        when(row.get("create_date")).thenReturn(new Date());
        when(row.get("create_uid")).thenReturn(new Object[] {1, "Administrator"});
        when(row.get("write_date")).thenReturn(new Date());
        when(row.get("write_uid")).thenReturn(new Object[] {2, "Administrator"});
        when(row.get("x_concept_source")).thenReturn("http://localhost");
        when(row.get("x_concept_code")).thenReturn("12345");
        when(row.get("x_drug_strength")).thenReturn("300mg");

        Product product = productService.mapRowToResource(row);

        assertNotNull(product);
        assertEquals(1, product.getId());
        assertEquals("Product A", product.getDisplayName());
        assertEquals("PA", product.getName());
        assertEquals("Patient orderable", product.getDescription());
        assertTrue(product.isActive());
        assertEquals("P001", product.getCode());
        assertNotNull(product.getCreatedOn());
        assertEquals(1, product.getCreatedBy());
        assertNotNull(product.getLastUpdatedOn());
        assertEquals(2, product.getLastUpdatedBy());
        assertEquals("http://localhost", product.getConceptSource());
        assertEquals("12345", product.getConceptCode());
        assertEquals("300mg", product.getDrugStrength());
    }

    @Test
    @DisplayName("should handle null values")
    void shouldHandleNullValues() {
        Row row = mock(Row.class);
        when(row.get("id")).thenReturn(1);
        when(row.get("display_name")).thenReturn(null);
        when(row.get("name")).thenReturn(null);
        when(row.get("description")).thenReturn(null);
        when(row.get("active")).thenReturn(null);
        when(row.get("code")).thenReturn(null);
        when(row.get("create_date")).thenReturn(null);
        when(row.get("create_uid")).thenReturn(null);
        when(row.get("write_date")).thenReturn(null);
        when(row.get("write_uid")).thenReturn(null);

        Product product = productService.mapRowToResource(row);

        assertNotNull(product);
        assertNull(product.getDisplayName());
        assertNull(product.getName());
        assertNull(product.getDescription());
        assertFalse(product.isActive());
        assertNull(product.getCode());
        assertNull(product.getCreatedOn());
        assertEquals(0, product.getCreatedBy());
        assertNull(product.getLastUpdatedOn());
        assertEquals(0, product.getLastUpdatedBy());
    }

    @Test
    @DisplayName("should call only the bounded Odoo price method")
    void shouldCallOnlyTheBoundedOdooPriceMethod() throws Exception {
        Session session = mock(Session.class);
        Context context = mock(Context.class);
        when(session.getUserID()).thenReturn(7);
        when(session.getContext()).thenReturn(context);
        when(session.executeCommandKw(
                        eq(OdooConstants.MODEL_PRODUCT),
                        eq(OdooConstants.METHOD_PATIENT_ORDER_PRICE),
                        aryEq(new Object[] {"orderable", "patient", "location"}),
                        eq(context)))
                .thenReturn(priceResult("orderable", "patient", "location"));
        SessionHolder.setOdooSession(session);

        try {
            OrderHint hint = productService.getPatientOrderPrice("orderable", "patient", "location");
            assertEquals(new BigDecimal("37.5"), hint.getValue());
            assertEquals("EGP", hint.getCurrency());
            assertEquals("4", hint.getProductUomCode());
            verify(session)
                    .executeCommandKw(
                            eq(OdooConstants.MODEL_PRODUCT),
                            eq(OdooConstants.METHOD_PATIENT_ORDER_PRICE),
                            aryEq(new Object[] {"orderable", "patient", "location"}),
                            eq(context));
        } finally {
            SessionHolder.clear();
        }
    }

    @Test
    void shouldRejectAContextMismatchedBoundedResult() throws Exception {
        Session session = mock(Session.class);
        Context context = mock(Context.class);
        when(session.getUserID()).thenReturn(7);
        when(session.getContext()).thenReturn(context);
        when(session.executeCommandKw(
                        eq(OdooConstants.MODEL_PRODUCT),
                        eq(OdooConstants.METHOD_PATIENT_ORDER_PRICE),
                        aryEq(new Object[] {"orderable", "patient", "location"}),
                        eq(context)))
                .thenReturn(priceResult("another-orderable", "patient", "location"));
        SessionHolder.setOdooSession(session);

        try {
            OdooReadFacadeException error = assertThrows(
                    OdooReadFacadeException.class,
                    () -> productService.getPatientOrderPrice("orderable", "patient", "location"));
            assertEquals(OdooReadFacadeException.Kind.INTEGRITY, error.getKind());
        } finally {
            SessionHolder.clear();
        }
    }

    @Test
    void shouldPreserveZeroAvailabilityAndExplicitNotApplicable() throws Exception {
        Session session = mock(Session.class);
        Context context = mock(Context.class);
        when(session.getUserID()).thenReturn(7);
        when(session.getContext()).thenReturn(context);
        when(session.executeCommandKw(
                        eq(OdooConstants.MODEL_PRODUCT),
                        eq(OdooConstants.METHOD_AVAILABLE_TO_DISPENSE),
                        aryEq(new Object[] {"orderable", "location"}),
                        eq(context)))
                .thenReturn(Map.ofEntries(
                        Map.entry("status", "ok"),
                        Map.entry("orderable", "orderable"),
                        Map.entry("location", "location"),
                        Map.entry("productDisplay", "Clinical product"),
                        Map.entry("productUom", "Unit"),
                        Map.entry("productUomCode", 4),
                        Map.entry("quantity", 0.0d),
                        Map.entry("reservationsDeducted", true),
                        Map.entry("childLocationsIncluded", true),
                        Map.entry("expirationExcluded", true),
                        Map.entry("reservationMade", false),
                        Map.entry("computedAt", "2026-09-02 12:34:56")))
                .thenReturn(Map.of(
                        "status", "not-applicable",
                        "orderable", "orderable",
                        "location", "location",
                        "reason", "non-stockable"));
        SessionHolder.setOdooSession(session);

        try {
            OrderHint available = productService.getAvailableToDispense("orderable", "location");
            OrderHint notApplicable = productService.getAvailableToDispense("orderable", "location");
            assertEquals(0, BigDecimal.ZERO.compareTo(available.getValue()));
            assertTrue(available.isApplicable());
            assertFalse(notApplicable.isApplicable());
        } finally {
            SessionHolder.clear();
        }
    }

    private static Map<String, Object> priceResult(String orderable, String patient, String location) {
        return Map.ofEntries(
                Map.entry("status", "ok"),
                Map.entry("orderable", orderable),
                Map.entry("patient", patient),
                Map.entry("location", location),
                Map.entry("productDisplay", "Clinical product"),
                Map.entry("productUom", "Unit"),
                Map.entry("productUomCode", 4),
                Map.entry("amount", 37.5d),
                Map.entry("currency", "EGP"),
                Map.entry("quantityBasis", 1.0d),
                Map.entry("taxTreatment", "excluded-not-evaluated"),
                Map.entry("computedAt", "2026-09-02 12:34:56"),
                Map.entry("pricelistRuleId", false));
    }
}
