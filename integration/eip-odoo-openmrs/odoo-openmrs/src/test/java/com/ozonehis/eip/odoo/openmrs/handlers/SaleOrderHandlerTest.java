/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.handlers;

import static java.util.Arrays.asList;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.mockito.MockitoAnnotations.openMocks;

import com.ozonehis.eip.odoo.openmrs.Constants;
import com.ozonehis.eip.odoo.openmrs.client.OdooClient;
import com.ozonehis.eip.odoo.openmrs.client.OdooUtils;
import com.ozonehis.eip.odoo.openmrs.handlers.odoo.ProductHandler;
import com.ozonehis.eip.odoo.openmrs.handlers.odoo.SaleOrderHandler;
import com.ozonehis.eip.odoo.openmrs.handlers.odoo.SaleOrderLineHandler;
import com.ozonehis.eip.odoo.openmrs.mapper.odoo.SaleOrderMapper;
import com.ozonehis.eip.odoo.openmrs.model.Partner;
import com.ozonehis.eip.odoo.openmrs.model.Product;
import com.ozonehis.eip.odoo.openmrs.model.SaleOrder;
import com.ozonehis.eip.odoo.openmrs.model.SaleOrderLine;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.apache.camel.ProducerTemplate;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.MedicationRequest;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.Resource;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.Mockito;
import org.openmrs.eip.EIPException;
import org.springframework.core.env.Environment;

class SaleOrderHandlerTest {

    @Mock
    private OdooClient odooClient;

    @Mock
    private SaleOrderLineHandler saleOrderLineHandler;

    @Mock
    private SaleOrderMapper saleOrderMapper;

    @Mock
    private ProductHandler productHandler;

    private OdooUtils odooUtils;

    @InjectMocks
    private SaleOrderHandler saleOrderHandler;

    private static AutoCloseable mocksCloser;

    private static final String VISIT_ID_1 = "e5ca6578-fb37-4900-a054-c68db82a551c";

    private static final String PATIENT_ID = "patient-id-987";

    private static final int PARTNER_ID = 12;

    @AfterAll
    public static void close() throws Exception {
        mocksCloser.close();
    }

    @BeforeEach
    public void setup() {
        mocksCloser = openMocks(this);
        Environment mockEnvironment = Mockito.mock(Environment.class);
        odooUtils = new OdooUtils();
        odooUtils.setEnvironment(mockEnvironment);
        saleOrderHandler.setOdooUtils(odooUtils);
    }

    @Test
    public void shouldReturnSaleOrderWhenOnlyOneSaleOrderExistsWithVisitId() {
        // Setup
        Map<String, Object> saleOrderMap = getSaleOrderMap(1, VISIT_ID_1, "draft", 12);
        Object[] saleOrders = {saleOrderMap};

        // Mock behavior
        when(odooClient.searchAndRead(eq(Constants.SALE_ORDER_MODEL), eq(getSaleOrderCriteria()), any()))
                .thenReturn(saleOrders);

        // Act
        SaleOrder result = saleOrderHandler.getDraftSaleOrderIfExistsByVisitId(VISIT_ID_1, null);

        // Verify
        assertNotNull(result);
        assertEquals(VISIT_ID_1, result.getOpenmrsVisitUuid());
        assertEquals(1, result.getOrderId());
        assertEquals("draft", result.getOrderState());
        assertEquals(12, result.getOrderPartnerId());
    }

    @Test
    public void shouldThrowErrorWhenMultipleSaleOrderExistsWithSameVisitId() {
        // Setup
        Map<String, Object> saleOrderMap1 = getSaleOrderMap(1, VISIT_ID_1, "draft", 12);
        Map<String, Object> saleOrderMap2 = getSaleOrderMap(2, VISIT_ID_1, "draft", 15);

        Object[] saleOrders = {saleOrderMap1, saleOrderMap2};

        // Mock behavior
        when(odooClient.searchAndRead(eq(Constants.SALE_ORDER_MODEL), eq(getSaleOrderCriteria()), any()))
                .thenReturn(saleOrders);

        // Verify
        assertThrows(EIPException.class, () -> saleOrderHandler.getDraftSaleOrderIfExistsByVisitId(VISIT_ID_1, null));
    }

    @Test
    public void shouldReturnNullWhenNoSaleOrderExistsWithVisitId() {
        // Setup
        Object[] saleOrders = {};

        // Mock behavior
        when(odooClient.searchAndRead(eq(Constants.SALE_ORDER_MODEL), eq(getSaleOrderCriteria()), any()))
                .thenReturn(saleOrders);

        // Act
        SaleOrder result = saleOrderHandler.getDraftSaleOrderIfExistsByVisitId(VISIT_ID_1, null);

        // Verify
        assertNull(result);
    }

    @Test
    public void shouldThrowErrorWhenNullResponseFromClient() {
        // Mock behavior
        when(odooClient.searchAndRead(eq(Constants.SALE_ORDER_MODEL), eq(getSaleOrderCriteria()), any()))
                .thenReturn(null);

        // Verify
        assertThrows(EIPException.class, () -> saleOrderHandler.getDraftSaleOrderIfExistsByVisitId(VISIT_ID_1, null));
    }

    @Test
    public void shouldUpdateSaleOrderWithSaleOrderLine() {
        // Setup
        SaleOrderLine saleOrderLine = new SaleOrderLine();
        SaleOrder saleOrder = new SaleOrder();
        Resource resource = new MedicationRequest();

        // Mock behaviour
        when(saleOrderLineHandler.buildSaleOrderLineIfProductExists(resource, saleOrder))
                .thenReturn(saleOrderLine);
        ProducerTemplate producerTemplate = Mockito.mock(ProducerTemplate.class);

        // Act
        saleOrderHandler.updateSaleOrderIfExistsWithSaleOrderLine(
                resource, saleOrder, VISIT_ID_1, PARTNER_ID, PATIENT_ID, null, producerTemplate);

        // Verify
        verify(saleOrderLineHandler, times(1))
                .sendSaleOrderLine(producerTemplate, "direct:odoo-create-sale-order-line-route", saleOrderLine);
    }

    @Test
    public void shouldCreateSaleOrderWithSaleOrderLine() {
        // Setup
        int partnerId = 12;
        SaleOrderLine saleOrderLine = new SaleOrderLine();
        Encounter encounter = new Encounter();
        SaleOrder saleOrder = getSaleOrder();
        Resource resource = new MedicationRequest();
        Map<String, Object> saleOrderMap = getSaleOrderMap(1, VISIT_ID_1, "draft", 12);

        // Mock behaviour
        when(saleOrderMapper.toOdoo(encounter)).thenReturn(saleOrder);
        when(odooClient.searchAndRead(eq(Constants.SALE_ORDER_MODEL), eq(getAnyStateSaleOrderCriteria()), any()))
                .thenReturn(new Object[] {});
        when(odooClient.searchAndRead(eq(Constants.SALE_ORDER_MODEL), eq(getSaleOrderCriteria()), any()))
                .thenReturn(new Object[] {saleOrderMap});
        when(saleOrderLineHandler.buildSaleOrderLineIfProductExists(any(), any()))
                .thenReturn(saleOrderLine);
        ProducerTemplate producerTemplate = Mockito.mock(ProducerTemplate.class);

        Partner partner = new Partner();
        partner.setPartnerId(PARTNER_ID);

        // Act
        saleOrderHandler.createSaleOrderWithSaleOrderLine(
                resource, encounter, partner, VISIT_ID_1, PATIENT_ID, null, producerTemplate);

        // Verify
        verify(producerTemplate, times(1))
                .sendBodyAndHeaders("direct:odoo-create-sale-order-route", saleOrder, new HashMap<>());
        verify(saleOrderLineHandler, times(1))
                .sendSaleOrderLine(producerTemplate, "direct:odoo-create-sale-order-line-route", saleOrderLine);
    }

    @Test
    public void shouldReopenCancelledVisitSaleOrderAndAddNewLineWithoutCreatingAnotherOrder() {
        SaleOrderLine saleOrderLine = new SaleOrderLine();
        Encounter encounter = new Encounter();
        Resource resource = new MedicationRequest();
        Map<String, Object> cancelledOrder = getSaleOrderMap(1, VISIT_ID_1, "cancel", PARTNER_ID);

        when(odooClient.searchAndRead(eq(Constants.SALE_ORDER_MODEL), eq(getAnyStateSaleOrderCriteria()), any()))
                .thenReturn(new Object[] {cancelledOrder});
        when(saleOrderLineHandler.buildSaleOrderLineIfProductExists(eq(resource), any()))
                .thenReturn(saleOrderLine);
        ProducerTemplate producerTemplate = Mockito.mock(ProducerTemplate.class);
        Partner partner = new Partner();
        partner.setPartnerId(PARTNER_ID);

        saleOrderHandler.createSaleOrderWithSaleOrderLine(
                resource, encounter, partner, VISIT_ID_1, PATIENT_ID, null, producerTemplate);

        verify(odooClient, times(1))
                .executeAction(Constants.SALE_ORDER_MODEL, Constants.SALE_ORDER_ACTION_DRAFT_METHOD, List.of(1));
        verify(producerTemplate, never()).sendBodyAndHeaders(eq("direct:odoo-create-sale-order-route"), any(), any());
        verify(saleOrderLineHandler, times(1))
                .sendSaleOrderLine(producerTemplate, "direct:odoo-create-sale-order-line-route", saleOrderLine);
    }

    @Test
    public void shouldDeleteSaleOrderLine() {
        // Setup
        SaleOrderLine saleOrderLine = new SaleOrderLine();
        Product product = new Product();
        product.setProductResId(123);
        SaleOrder saleOrder = getSaleOrder();
        Resource resource = new MedicationRequest();
        Map<String, Object> saleOrderMap = getSaleOrderMap(1, VISIT_ID_1, "draft", 12);

        // Mock behaviour
        when(odooClient.searchAndRead(eq(Constants.SALE_ORDER_MODEL), eq(getSaleOrderCriteria()), any()))
                .thenReturn(new Object[] {saleOrderMap});
        when(productHandler.getProduct(resource)).thenReturn(product);
        when(saleOrderLineHandler.getSaleOrderLineIfExists(saleOrder.getOrderId(), resource))
                .thenReturn(saleOrderLine);
        ProducerTemplate producerTemplate = Mockito.mock(ProducerTemplate.class);

        // Act
        saleOrderHandler.deleteSaleOrderLine(resource, VISIT_ID_1, null, producerTemplate);

        // Verify
        verify(saleOrderLineHandler, times(1))
                .sendSaleOrderLine(producerTemplate, "direct:odoo-delete-sale-order-line-route", saleOrderLine);
    }

    @Test
    public void shouldDeleteSaleOrderLineByCanonicalSourceIdentityWithoutVisitLookup() {
        SaleOrderLine saleOrderLine = new SaleOrderLine();
        saleOrderLine.setChargeState("provisional");
        when(saleOrderLineHandler.getSaleOrderLineIfExists("ServiceRequest", "service-request-uuid"))
                .thenReturn(saleOrderLine);
        ProducerTemplate producerTemplate = Mockito.mock(ProducerTemplate.class);

        saleOrderHandler.deleteSaleOrderLineBySourceIdentity(
                "ServiceRequest", "service-request-uuid", producerTemplate);

        verify(saleOrderLineHandler, times(1))
                .sendSaleOrderLine(producerTemplate, "direct:odoo-delete-sale-order-line-route", saleOrderLine);
    }

    @Test
    public void shouldPreserveBillableSaleOrderLineWhenItsRequestIsCancelled() {
        SaleOrderLine saleOrderLine = new SaleOrderLine();
        saleOrderLine.setChargeState("billable");
        when(saleOrderLineHandler.getSaleOrderLineIfExists("ServiceRequest", "service-request-uuid"))
                .thenReturn(saleOrderLine);
        ProducerTemplate producerTemplate = Mockito.mock(ProducerTemplate.class);

        saleOrderHandler.deleteSaleOrderLineBySourceIdentity(
                "ServiceRequest", "service-request-uuid", producerTemplate);

        verify(saleOrderLineHandler, never())
                .sendSaleOrderLine(eq(producerTemplate), eq("direct:odoo-delete-sale-order-line-route"), any());
    }

    @Test
    public void shouldFailClosedWhenRequestChargeStateIsUnknown() {
        SaleOrderLine saleOrderLine = new SaleOrderLine();
        when(saleOrderLineHandler.getSaleOrderLineIfExists("ServiceRequest", "service-request-uuid"))
                .thenReturn(saleOrderLine);
        ProducerTemplate producerTemplate = Mockito.mock(ProducerTemplate.class);

        assertThrows(
                EIPException.class,
                () -> saleOrderHandler.deleteSaleOrderLineBySourceIdentity(
                        "ServiceRequest", "service-request-uuid", producerTemplate));

        verify(saleOrderLineHandler, never())
                .sendSaleOrderLine(eq(producerTemplate), eq("direct:odoo-delete-sale-order-line-route"), any());
    }

    @Test
    public void shouldNotRetireAReplacedRequestWhenItsReplacementHasNoProductMapping() {
        ServiceRequest replacement = new ServiceRequest();
        replacement.setId("replacement-order-uuid");
        replacement.addReplaces(new Reference("ServiceRequest/original-order-uuid"));
        SaleOrder saleOrder = getSaleOrder();
        when(saleOrderLineHandler.buildSaleOrderLineIfProductExists(replacement, saleOrder))
                .thenReturn(null);
        ProducerTemplate producerTemplate = Mockito.mock(ProducerTemplate.class);

        assertThrows(
                EIPException.class,
                () -> saleOrderHandler.updateSaleOrderIfExistsWithSaleOrderLine(
                        replacement,
                        saleOrder,
                        VISIT_ID_1,
                        PARTNER_ID,
                        PATIENT_ID,
                        null,
                        producerTemplate));

        verify(saleOrderLineHandler, never())
                .sendSaleOrderLine(eq(producerTemplate), eq("direct:odoo-delete-sale-order-line-route"), any());
    }

    @Test
    public void shouldCancelSaleOrderWhenNoSaleOrderLine() {
        // Setup
        SaleOrder saleOrder = getSaleOrder();
        saleOrder.setOrderState("cancel");
        Map<String, Object> saleOrderMap = getSaleOrderMap(1, VISIT_ID_1, "draft", 12);
        Map<String, Object> saleOrderHeaders = new HashMap<>();
        saleOrderHeaders.put(Constants.HEADER_ODOO_ID_ATTRIBUTE_VALUE, List.of(saleOrder.getOrderId()));

        // Mock behaviour
        when(odooClient.searchAndRead(eq(Constants.SALE_ORDER_MODEL), eq(getSaleOrderCriteria()), any()))
                .thenReturn(new Object[] {saleOrderMap});
        ProducerTemplate producerTemplate = Mockito.mock(ProducerTemplate.class);

        // Act
        saleOrderHandler.cancelSaleOrderWhenNoSaleOrderLine(VISIT_ID_1, null, producerTemplate);

        // Verify: cancellation is an exact patch, not a search_read round-trip.
        ArgumentCaptor<SaleOrder> updateCaptor = ArgumentCaptor.forClass(SaleOrder.class);
        verify(producerTemplate, times(1))
                .sendBodyAndHeaders(
                        eq("direct:odoo-update-sale-order-route"), updateCaptor.capture(), eq(saleOrderHeaders));
        SaleOrder update = updateCaptor.getValue();
        assertEquals(saleOrder.getOrderId(), update.getOrderId());
        assertEquals("cancel", update.getOrderState());
        assertNull(update.getCompanyId());
        assertNull(update.getOrderPartnerId());
    }

    @Test
    public void shouldNormalizeXmlRpcMany2oneArraysBeforeSaleOrderUpdate() {
        SaleOrder saleOrder = getSaleOrder();
        saleOrder.setCompanyId(new Object[] {1, "SEKMET Demo Hospital"});
        saleOrder.setOrderPartnerId(new Object[] {12, "Demo Patient"});
        ProducerTemplate producerTemplate = Mockito.mock(ProducerTemplate.class);

        saleOrderHandler.sendSaleOrder(producerTemplate, "direct:odoo-update-sale-order-route", saleOrder);

        assertEquals(1, saleOrder.getCompanyId());
        assertEquals(12, saleOrder.getOrderPartnerId());
        verify(producerTemplate, times(1))
                .sendBodyAndHeaders(eq("direct:odoo-update-sale-order-route"), eq(saleOrder), any());
    }

    public Map<String, Object> getSaleOrderMap(int id, String visitUuid, String state, int partnerId) {
        Map<String, Object> saleOrderMap = new HashMap<>();
        saleOrderMap.put("id", id);
        saleOrderMap.put("srx_openmrs_visit_uuid", visitUuid);
        saleOrderMap.put("state", state);
        saleOrderMap.put("partner_id", partnerId);
        return saleOrderMap;
    }

    private List<Object> getSaleOrderCriteria() {
        return List.of(asList("srx_openmrs_visit_uuid", "=", VISIT_ID_1), asList("state", "=", "draft"));
    }

    private List<Object> getAnyStateSaleOrderCriteria() {
        return List.of(asList("srx_openmrs_visit_uuid", "=", VISIT_ID_1));
    }

    private SaleOrder getSaleOrder() {
        SaleOrder saleOrder = new SaleOrder();
        saleOrder.setOrderId(1);
        saleOrder.setOpenmrsVisitUuid(VISIT_ID_1);
        saleOrder.setOrderState("draft");
        saleOrder.setOrderPartnerId(12);
        return saleOrder;
    }
}
