/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.invoice.impl;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.when;

import com.ozonehis.fhir.odoo.api.InvoiceLineOdooService;
import com.ozonehis.fhir.odoo.api.InvoiceOdooService;
import com.ozonehis.fhir.odoo.invoice.InvoicePage;
import com.ozonehis.fhir.odoo.invoice.InvoiceSearchCriteria;
import com.ozonehis.fhir.odoo.mappers.InvoiceMapper;
import com.ozonehis.fhir.odoo.model.OdooInvoice;
import com.ozonehis.fhir.odoo.model.OdooInvoiceLine;
import java.math.BigDecimal;
import java.util.Date;
import java.util.List;
import java.util.Set;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.Invoice;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

@ExtendWith(MockitoExtension.class)
class InvoiceServiceImplTest {

    @Mock
    private InvoiceOdooService invoiceOdooService;

    @Mock
    private InvoiceLineOdooService invoiceLineOdooService;

    private InvoiceServiceImpl service;

    @BeforeEach
    void setUp() {
        service = new InvoiceServiceImpl(invoiceOdooService, invoiceLineOdooService, new InvoiceMapper());
    }

    @Test
    void search_shouldHydrateOnlySelectedInvoiceLinesAndPreserveOdooTotal() {
        InvoiceSearchCriteria criteria = InvoiceSearchCriteria.builder().id(7).build();
        OdooInvoice source = new OdooInvoice();
        source.setId(7);
        source.setMoveType("out_invoice");
        source.setState("posted");
        source.setPaymentState("not_paid");
        source.setCurrencyId(3);
        source.setCurrency("EGP");
        source.setInvoiceLineIds(List.of(21));
        source.setAmountUntaxed(new BigDecimal("100"));
        source.setAmountTax(BigDecimal.ZERO);
        source.setAmountTotal(new BigDecimal("100"));
        source.setAmountResidual(new BigDecimal("100"));
        source.setLastUpdatedOn(new Date(1788352496000L));
        OdooInvoiceLine line = new OdooInvoiceLine();
        line.setId(21);
        line.setSequence(1);
        line.setProductId(9);
        line.setProductDisplay("Line product");
        line.setProductUomId(4);
        line.setProductUom("Unit");
        line.setQuantity(BigDecimal.ONE);
        line.setPriceUnit(new BigDecimal("100"));
        line.setDiscount(BigDecimal.ZERO);
        line.setPriceSubtotal(new BigDecimal("100"));
        line.setPriceTotal(new BigDecimal("100"));
        when(invoiceOdooService.search(criteria)).thenReturn(new InvoicePage(List.of(source), 1));
        when(invoiceLineOdooService.getByIds(Set.of(21))).thenReturn(List.of(line));

        Bundle bundle = service.search(criteria);

        assertEquals(1, bundle.getTotal());
        Invoice invoice = (Invoice) bundle.getEntryFirstRep().getResource();
        assertEquals(Invoice.InvoiceStatus.ISSUED, invoice.getStatus());
        assertEquals(new BigDecimal("100"), invoice.getTotalGross().getValue());
        assertEquals("Unit", line.getProductUom());
    }
}
