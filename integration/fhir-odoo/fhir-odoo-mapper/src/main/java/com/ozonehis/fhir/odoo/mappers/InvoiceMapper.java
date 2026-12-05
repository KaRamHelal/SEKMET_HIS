/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.mappers;

import com.ozonehis.fhir.odoo.OdooConstants;
import com.ozonehis.fhir.odoo.model.OdooInvoice;
import com.ozonehis.fhir.odoo.model.OdooInvoiceLine;
import java.math.BigDecimal;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.Coding;
import org.hl7.fhir.r4.model.DecimalType;
import org.hl7.fhir.r4.model.Extension;
import org.hl7.fhir.r4.model.Identifier;
import org.hl7.fhir.r4.model.IntegerType;
import org.hl7.fhir.r4.model.Invoice;
import org.hl7.fhir.r4.model.Money;
import org.hl7.fhir.r4.model.Quantity;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.StringType;
import org.springframework.stereotype.Component;

/** Maps only Odoo customer invoices and credit notes to the internal FHIR R4 facade. */
@Component
public class InvoiceMapper {

    public Invoice toFhir(OdooInvoice source) {
        Invoice invoice = new Invoice();
        invoice.setId(String.valueOf(source.getId()));
        invoice.setStatus(toFhirStatus(source.getState(), source.getPaymentState()));
        invoice.setType(new CodeableConcept().addCoding(new Coding()
                .setSystem(OdooConstants.FHIR_SRX_ODOO_MOVE_TYPE)
                .setCode(source.getMoveType())
                .setDisplay("out_refund".equals(source.getMoveType()) ? "Customer Credit Note" : "Customer Invoice")));
        invoice.setDate(source.getInvoiceDate());
        invoice.getMeta().setLastUpdated(source.getLastUpdatedOn());

        addIdentifier(
                invoice,
                OdooConstants.FHIR_SRX_ODOO_INVOICE_NUMBER,
                source.getName());
        addIdentifier(invoice, OdooConstants.FHIR_SRX_OPENMRS_VISIT, source.getVisitUuid());
        if (source.getPatientUuid() != null) {
            invoice.setSubject(new Reference().setIdentifier(new Identifier()
                    .setSystem(OdooConstants.FHIR_SRX_OPENMRS_PATIENT)
                    .setValue(source.getPatientUuid())));
        }

        for (OdooInvoiceLine sourceLine : source.getLines()) {
            invoice.addLineItem(toFhirLine(sourceLine, source.getCurrency()));
        }
        invoice.setTotalNet(money(source.getAmountUntaxed(), source.getCurrency()));
        invoice.setTotalGross(money(source.getAmountTotal(), source.getCurrency()));
        invoice.addTotalPriceComponent()
                .setType(Invoice.InvoicePriceComponentType.TAX)
                .setAmount(money(source.getAmountTax(), source.getCurrency()));
        Extension totals = new Extension(OdooConstants.FHIR_SRX_INVOICE_TOTALS);
        totals.addExtension("tax", money(source.getAmountTax(), source.getCurrency()));
        totals.addExtension("residual", money(source.getAmountResidual(), source.getCurrency()));
        invoice.addExtension(totals);
        return invoice;
    }

    private Invoice.InvoiceLineItemComponent toFhirLine(OdooInvoiceLine source, String currency) {
        Invoice.InvoiceLineItemComponent line = new Invoice.InvoiceLineItemComponent();
        line.setSequence(source.getSequence() == null || source.getSequence() < 1 ? 1 : source.getSequence());
        CodeableConcept charge = new CodeableConcept();
        if (source.getProductId() != null) {
            charge.addCoding(new Coding()
                    .setSystem(OdooConstants.FHIR_SRX_ODOO_PRODUCT)
                    .setCode(String.valueOf(source.getProductId()))
                    .setDisplay(source.getProductDisplay()));
        }
        charge.setText(source.getProductDisplay());
        line.setChargeItem(charge);
        line.addPriceComponent()
                .setType(Invoice.InvoicePriceComponentType.BASE)
                .setAmount(money(source.getPriceUnit(), currency));
        if (source.getDiscount() != null && source.getDiscount().compareTo(BigDecimal.ZERO) != 0) {
            line.addPriceComponent()
                    .setType(Invoice.InvoicePriceComponentType.DISCOUNT)
                    .setFactor(source.getDiscount().movePointLeft(2))
                    .setAmount(money(
                            source.getPriceUnit()
                                    .multiply(source.getQuantity())
                                    .subtract(source.getPriceSubtotal()),
                            currency));
        }

        Extension details = new Extension(OdooConstants.FHIR_SRX_INVOICE_LINE);
        details.addExtension("odooLineId", new IntegerType(source.getId()));
        details.addExtension(
                "quantity",
                new Quantity()
                        .setValue(source.getQuantity())
                        .setUnit(source.getProductUom())
                        .setSystem(OdooConstants.FHIR_SRX_ODOO_UOM)
                        .setCode(String.valueOf(source.getProductUomId())));
        details.addExtension("unitPrice", money(source.getPriceUnit(), currency));
        details.addExtension("discountPercent", new DecimalType(source.getDiscount()));
        details.addExtension("subtotal", money(source.getPriceSubtotal(), currency));
        details.addExtension("total", money(source.getPriceTotal(), currency));
        if (source.getSourceResourceType() != null) {
            details.addExtension("sourceResourceType", new StringType(source.getSourceResourceType()));
        }
        if (source.getSourceResourceUuid() != null) {
            details.addExtension("sourceResourceUuid", new StringType(source.getSourceResourceUuid()));
        }
        line.addExtension(details);
        return line;
    }

    private static Invoice.InvoiceStatus toFhirStatus(String state, String paymentState) {
        if ("draft".equals(state)) {
            return Invoice.InvoiceStatus.DRAFT;
        }
        if ("cancel".equals(state)) {
            return Invoice.InvoiceStatus.CANCELLED;
        }
        if ("posted".equals(state) && "paid".equals(paymentState)) {
            return Invoice.InvoiceStatus.BALANCED;
        }
        return Invoice.InvoiceStatus.ISSUED;
    }

    private static void addIdentifier(Invoice invoice, String system, String value) {
        if (value != null && !value.isBlank() && !"/".equals(value)) {
            invoice.addIdentifier(new Identifier().setSystem(system).setValue(value));
        }
    }

    private static Money money(BigDecimal value, String currency) {
        Money money = new Money().setValue(value);
        if (currency != null && !currency.isBlank()) {
            money.setCurrency(currency);
        }
        return money;
    }

}
