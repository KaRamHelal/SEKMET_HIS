/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.invoice.impl;

import com.ozonehis.fhir.odoo.api.InvoiceLineOdooService;
import com.ozonehis.fhir.odoo.api.InvoiceOdooService;
import com.ozonehis.fhir.odoo.api.OdooReadFacadeException;
import com.ozonehis.fhir.odoo.invoice.InvoicePage;
import com.ozonehis.fhir.odoo.invoice.InvoiceSearchCriteria;
import com.ozonehis.fhir.odoo.invoice.InvoiceService;
import com.ozonehis.fhir.odoo.mappers.InvoiceMapper;
import com.ozonehis.fhir.odoo.model.OdooInvoice;
import com.ozonehis.fhir.odoo.model.OdooInvoiceLine;
import jakarta.annotation.Nonnull;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.Invoice;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

@Service
public class InvoiceServiceImpl implements InvoiceService {

    private static final int MAX_LINES_PER_INVOICE = 500;

    private static final int MAX_LINES_PER_PAGE = 5000;

    private final InvoiceOdooService invoiceOdooService;
    private final InvoiceLineOdooService invoiceLineOdooService;
    private final InvoiceMapper invoiceMapper;

    @Autowired
    public InvoiceServiceImpl(
            InvoiceOdooService invoiceOdooService,
            InvoiceLineOdooService invoiceLineOdooService,
            InvoiceMapper invoiceMapper) {
        this.invoiceOdooService = invoiceOdooService;
        this.invoiceLineOdooService = invoiceLineOdooService;
        this.invoiceMapper = invoiceMapper;
    }

    @Override
    public Optional<Invoice> getById(@Nonnull String id) {
        int numericId;
        try {
            numericId = Integer.parseInt(id);
        } catch (NumberFormatException error) {
            return Optional.empty();
        }
        try {
            Optional<OdooInvoice> source = invoiceOdooService.getById(numericId);
            if (source.isEmpty()) {
                return Optional.empty();
            }
            return Optional.of(invoiceMapper.toFhir(hydrate(List.of(source.get())).get(0)));
        } catch (OdooReadFacadeException error) {
            throw error;
        } catch (RuntimeException error) {
            throw new OdooReadFacadeException("SRX_INVOICE_READ_FAILED", error);
        }
    }

    @Override
    public Bundle search(InvoiceSearchCriteria criteria) {
        try {
            InvoicePage page = invoiceOdooService.search(criteria);
            if (page.total() < 0 || page.invoices() == null || page.invoices().size() > page.total()) {
                throw new OdooReadFacadeException("SRX_INVOICE_PAGE_INTEGRITY");
            }
            List<OdooInvoice> invoices = hydrate(page.invoices());
            Bundle bundle = new Bundle().setType(Bundle.BundleType.SEARCHSET).setTotal(page.total());
            for (OdooInvoice invoice : invoices) {
                bundle.addEntry()
                        .setResource(invoiceMapper.toFhir(invoice))
                        .getSearch()
                        .setMode(Bundle.SearchEntryMode.MATCH);
            }
            return bundle;
        } catch (OdooReadFacadeException error) {
            throw error;
        } catch (RuntimeException error) {
            throw new OdooReadFacadeException("SRX_INVOICE_SEARCH_FAILED", error);
        }
    }

    private List<OdooInvoice> hydrate(List<OdooInvoice> invoices) {
        Set<Integer> allLineIds = new LinkedHashSet<>();
        Set<Integer> invoiceIds = new LinkedHashSet<>();
        for (OdooInvoice invoice : invoices) {
            if (invoice == null || !invoiceIds.add(invoice.getId())) {
                throw new OdooReadFacadeException("SRX_INVOICE_PAGE_INTEGRITY");
            }
            validateInvoice(invoice);
            if (invoice.getInvoiceLineIds().stream().anyMatch(id -> id == null || id < 1)
                    || invoice.getInvoiceLineIds().size() > MAX_LINES_PER_INVOICE
                    || new LinkedHashSet<>(invoice.getInvoiceLineIds()).size()
                            != invoice.getInvoiceLineIds().size()) {
                throw new OdooReadFacadeException("SRX_INVOICE_LINE_SET_INTEGRITY");
            }
            for (Integer lineId : invoice.getInvoiceLineIds()) {
                if (!allLineIds.add(lineId)) {
                    throw new OdooReadFacadeException("SRX_INVOICE_LINE_SET_INTEGRITY");
                }
                if (allLineIds.size() > MAX_LINES_PER_PAGE) {
                    throw new OdooReadFacadeException("SRX_INVOICE_LINE_SET_INTEGRITY");
                }
            }
        }

        Map<Integer, OdooInvoiceLine> linesById = new HashMap<>();
        for (OdooInvoiceLine line : invoiceLineOdooService.getByIds(allLineIds)) {
            validateLine(line);
            if (linesById.put(line.getId(), line) != null) {
                throw new OdooReadFacadeException("SRX_INVOICE_LINE_SET_INTEGRITY");
            }
        }

        List<OdooInvoice> result = new ArrayList<>();
        for (OdooInvoice invoice : invoices) {
            List<OdooInvoiceLine> lines = new ArrayList<>();
            for (Integer id : invoice.getInvoiceLineIds()) {
                OdooInvoiceLine line = linesById.get(id);
                if (line != null) {
                    lines.add(line);
                }
            }
            invoice.setLines(List.copyOf(lines));
            result.add(invoice);
        }
        return List.copyOf(result);
    }

    private static void validateInvoice(OdooInvoice invoice) {
        validateOptionalUuid(invoice.getPatientUuid(), "SRX_INVOICE_PATIENT_INTEGRITY");
        validateOptionalUuid(invoice.getVisitUuid(), "SRX_INVOICE_VISIT_INTEGRITY");
        if (invoice.getId() < 1
                || !Set.of("out_invoice", "out_refund").contains(invoice.getMoveType())
                || !Set.of("draft", "posted", "cancel").contains(invoice.getState())
                || ("posted".equals(invoice.getState())
                        && (invoice.getPaymentState() == null
                                || invoice.getPaymentState().isBlank()))
                || invoice.getCurrencyId() == null
                || invoice.getCurrencyId() < 1
                || invoice.getCurrency() == null
                || !invoice.getCurrency().matches("[A-Z]{3}")
                || (invoice.getName() != null
                        && (invoice.getName().length() > 64
                                || !invoice.getName().equals(invoice.getName().trim())))
                || invoice.getAmountUntaxed() == null
                || invoice.getAmountTax() == null
                || invoice.getAmountTotal() == null
                || invoice.getAmountResidual() == null
                || invoice.getInvoiceLineIds() == null
                || invoice.getLastUpdatedOn() == null) {
            throw new OdooReadFacadeException("SRX_INVOICE_RECORD_INTEGRITY");
        }
    }

    private static void validateLine(OdooInvoiceLine line) {
        validateOptionalUuid(line.getSourceResourceUuid(), "SRX_INVOICE_LINE_SOURCE_INTEGRITY");
        if (line.getId() < 1
                || line.getSequence() == null
                || line.getSequence() < 1
                || line.getProductId() == null
                || line.getProductId() < 1
                || line.getProductDisplay() == null
                || line.getProductDisplay().isBlank()
                || line.getProductDisplay().length() > 256
                || line.getProductUomId() == null
                || line.getProductUomId() < 1
                || line.getProductUom() == null
                || line.getProductUom().isBlank()
                || line.getProductUom().length() > 128
                || line.getQuantity() == null
                || line.getPriceUnit() == null
                || line.getDiscount() == null
                || line.getDiscount().signum() < 0
                || line.getDiscount().compareTo(BigDecimal.valueOf(100)) > 0
                || line.getPriceSubtotal() == null
                || line.getPriceTotal() == null
                || (line.getSourceResourceType() == null) != (line.getSourceResourceUuid() == null)
                || (line.getSourceResourceType() != null
                        && (line.getSourceResourceType().isBlank()
                                || line.getSourceResourceType().length() > 64))) {
            throw new OdooReadFacadeException("SRX_INVOICE_LINE_INTEGRITY");
        }
    }

    private static void validateOptionalUuid(String value, String code) {
        if (value == null) {
            return;
        }
        try {
            if (!UUID.fromString(value).toString().equals(value)) {
                throw new IllegalArgumentException(code);
            }
        } catch (IllegalArgumentException error) {
            throw new OdooReadFacadeException(code, error);
        }
    }
}
