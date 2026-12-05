/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.mappers;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;

import com.ozonehis.fhir.odoo.OdooConstants;
import com.ozonehis.fhir.odoo.model.OdooInvoice;
import com.ozonehis.fhir.odoo.model.OdooInvoiceLine;
import java.math.BigDecimal;
import java.util.Date;
import java.util.List;
import org.hl7.fhir.r4.model.Invoice;
import org.junit.jupiter.api.Test;

class InvoiceMapperTest {

    @Test
    void shouldMapAuthoritativeOdooInvoiceIdentityLinesAndTotals() {
        OdooInvoiceLine line = new OdooInvoiceLine();
        line.setId(22);
        line.setSequence(10);
        line.setProductId(9);
        line.setProductDisplay("Clinical service");
        line.setProductUomId(4);
        line.setProductUom("Unit");
        line.setQuantity(new BigDecimal("2"));
        line.setPriceUnit(new BigDecimal("25"));
        line.setDiscount(new BigDecimal("10"));
        line.setPriceSubtotal(new BigDecimal("45"));
        line.setPriceTotal(new BigDecimal("51.3"));
        line.setSourceResourceType("ServiceRequest");
        line.setSourceResourceUuid("d4e78087-9c8b-4a01-85fb-91b8dd383ff2");

        OdooInvoice source = new OdooInvoice();
        source.setId(12);
        source.setName("INV/2026/00012");
        source.setMoveType("out_invoice");
        source.setState("posted");
        source.setPaymentState("paid");
        source.setInvoiceDate(new Date(1756684800000L));
        source.setLastUpdatedOn(new Date(1756684900000L));
        source.setPatientUuid("0728e496-80f1-4f69-9b09-a6f9607b31fb");
        source.setVisitUuid("e11f39e7-c811-4fdd-8136-33a20f196b48");
        source.setCurrency("EGP");
        source.setAmountUntaxed(new BigDecimal("45"));
        source.setAmountTax(new BigDecimal("6.3"));
        source.setAmountTotal(new BigDecimal("51.3"));
        source.setAmountResidual(BigDecimal.ZERO);
        source.setLines(List.of(line));

        Invoice invoice = new InvoiceMapper().toFhir(source);

        assertEquals("12", invoice.getIdElement().getIdPart());
        assertEquals(Invoice.InvoiceStatus.BALANCED, invoice.getStatus());
        assertEquals(
                "0728e496-80f1-4f69-9b09-a6f9607b31fb",
                invoice.getSubject().getIdentifier().getValue());
        assertEquals(OdooConstants.FHIR_SRX_OPENMRS_PATIENT, invoice.getSubject().getIdentifier().getSystem());
        assertFalse(invoice.getSubject().hasReference());
        assertEquals(OdooConstants.FHIR_SRX_ODOO_INVOICE_NUMBER, invoice.getIdentifier().get(0).getSystem());
        assertEquals("INV/2026/00012", invoice.getIdentifier().get(0).getValue());
        assertEquals(OdooConstants.FHIR_SRX_OPENMRS_VISIT, invoice.getIdentifier().get(1).getSystem());
        assertEquals(new BigDecimal("51.3"), invoice.getTotalGross().getValue());
        assertEquals("EGP", invoice.getTotalGross().getCurrency());
        assertEquals(1, invoice.getLineItem().size());
        assertEquals(10, invoice.getLineItemFirstRep().getSequence());
        assertEquals(
                "9",
                invoice.getLineItemFirstRep()
                        .getChargeItemCodeableConcept()
                        .getCodingFirstRep()
                        .getCode());
        assertEquals(
                "22",
                invoice.getLineItemFirstRep()
                        .getExtensionByUrl(OdooConstants.FHIR_SRX_INVOICE_LINE)
                        .getExtensionByUrl("odooLineId")
                        .getValue()
                        .primitiveValue());
    }
}
