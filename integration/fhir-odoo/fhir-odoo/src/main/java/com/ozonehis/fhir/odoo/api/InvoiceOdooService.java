/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.api;

import static com.ozonehis.fhir.odoo.util.OdooUtils.decimal;
import static com.ozonehis.fhir.odoo.util.OdooUtils.nullableString;
import static com.ozonehis.fhir.odoo.util.OdooUtils.odooDate;
import static com.ozonehis.fhir.odoo.util.OdooUtils.relationId;
import static com.ozonehis.fhir.odoo.util.OdooUtils.relationIds;
import static com.ozonehis.fhir.odoo.util.OdooUtils.relationName;

import com.odoojava.api.FilterCollection;
import com.odoojava.api.ObjectAdapter;
import com.odoojava.api.Row;
import com.odoojava.api.RowCollection;
import com.odoojava.api.Session;
import com.ozonehis.fhir.odoo.OdooConstants;
import com.ozonehis.fhir.odoo.SessionHolder;
import com.ozonehis.fhir.odoo.invoice.InvoicePage;
import com.ozonehis.fhir.odoo.invoice.InvoiceSearchCriteria;
import com.ozonehis.fhir.odoo.model.OdooInvoice;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import org.springframework.stereotype.Service;

/** Read-only account.move access. No create, write or unlink operation is exposed. */
@Service
public class InvoiceOdooService {

    private static final String[] FIELDS = {
        "id",
        "name",
        "move_type",
        "state",
        "payment_state",
        "invoice_date",
        "currency_id",
        "srx_openmrs_patient_uuid",
        "srx_openmrs_visit_uuid",
        "invoice_line_ids",
        "amount_untaxed",
        "amount_tax",
        "amount_total",
        "amount_residual",
        "write_date"
    };

    public Optional<OdooInvoice> getById(int id) {
        try {
            FilterCollection filters = baseFilters();
            filters.add("id", "=", id);
            RowCollection rows = objectAdapter().searchAndReadObject(filters, FIELDS, 0, 1, "id asc");
            return rows.isEmpty() ? Optional.empty() : Optional.of(map(rows.get(0)));
        } catch (OdooReadFacadeException error) {
            throw error;
        } catch (IllegalArgumentException error) {
            throw new OdooReadFacadeException("SRX_INVOICE_RECORD_INTEGRITY", error);
        } catch (Exception error) {
            throw new OdooReadFacadeException("SRX_INVOICE_READ_FAILED", error);
        }
    }

    public InvoicePage search(InvoiceSearchCriteria criteria) {
        try {
            if (criteria == null
                    || criteria.getCount() < 1
                    || criteria.getCount() > 50
                    || criteria.getOffset() < 0
                    || (criteria.getId() == null
                            && criteria.getInvoiceNumber() == null
                            && criteria.getVisitUuid() == null
                            && criteria.getPatientUuid() == null
                            && criteria.getStatus() == null
                            && criteria.getDates().isEmpty())) {
                throw new OdooReadFacadeException("SRX_INVOICE_QUERY_INTEGRITY");
            }
            FilterCollection filters = filters(criteria);
            ObjectAdapter adapter = objectAdapter();
            int total = adapter.getObjectCount(filters);
            RowCollection rows = adapter.searchAndReadObject(
                    filters, FIELDS, criteria.getOffset(), criteria.getCount(), "invoice_date desc, id desc");
            List<OdooInvoice> invoices = new ArrayList<>();
            for (Row row : rows) {
                invoices.add(map(row));
            }
            return new InvoicePage(List.copyOf(invoices), total);
        } catch (OdooReadFacadeException error) {
            throw error;
        } catch (IllegalArgumentException error) {
            throw new OdooReadFacadeException("SRX_INVOICE_RECORD_INTEGRITY", error);
        } catch (Exception error) {
            throw new OdooReadFacadeException("SRX_INVOICE_SEARCH_FAILED", error);
        }
    }

    private FilterCollection filters(InvoiceSearchCriteria criteria) throws Exception {
        FilterCollection filters = baseFilters();
        if (criteria.getId() != null) {
            filters.add("id", "=", criteria.getId());
        }
        if (criteria.getInvoiceNumber() != null) {
            filters.add("name", "=", criteria.getInvoiceNumber());
        }
        if (criteria.getVisitUuid() != null) {
            filters.add("srx_openmrs_visit_uuid", "=", criteria.getVisitUuid());
        }
        if (criteria.getPatientUuid() != null) {
            filters.add("srx_openmrs_patient_uuid", "=", criteria.getPatientUuid());
        }
        addStatus(filters, criteria.getStatus());
        for (InvoiceSearchCriteria.DateFilter date : criteria.getDates()) {
            filters.add("invoice_date", date.operator(), date.value());
        }
        return filters;
    }

    private static FilterCollection baseFilters() throws Exception {
        FilterCollection filters = new FilterCollection();
        filters.add("move_type", "in", new String[] {"out_invoice", "out_refund"});
        return filters;
    }

    private static void addStatus(FilterCollection filters, String status) throws Exception {
        if (status == null) {
            return;
        }
        switch (status) {
            case "draft" -> filters.add("state", "=", "draft");
            case "cancelled" -> filters.add("state", "=", "cancel");
            case "balanced" -> {
                filters.add("state", "=", "posted");
                filters.add("payment_state", "=", "paid");
            }
            case "issued" -> {
                filters.add("state", "=", "posted");
                filters.add("payment_state", "!=", "paid");
            }
            default -> throw new IllegalArgumentException("SRX_INVOICE_STATUS_INVALID");
        }
    }

    private ObjectAdapter objectAdapter() throws Exception {
        Session session = SessionHolder.getOdooSession();
        if (session == null || session.getUserID() == 0) {
            throw new IllegalStateException("SRX_ODOO_SESSION_REQUIRED");
        }
        return session.getObjectAdapter(OdooConstants.MODEL_ACCOUNT_MOVE);
    }

    private OdooInvoice map(Row row) {
        OdooInvoice invoice = new OdooInvoice();
        Integer id = relationId(row.get("id"));
        if (id != null) {
            invoice.setId(id);
        }
        invoice.setName(nullableString(row.get("name")));
        invoice.setMoveType(nullableString(row.get("move_type")));
        invoice.setState(nullableString(row.get("state")));
        invoice.setPaymentState(nullableString(row.get("payment_state")));
        invoice.setInvoiceDate(odooDate(row.get("invoice_date")));
        Object currency = row.get("currency_id");
        invoice.setCurrencyId(relationId(currency));
        invoice.setCurrency(relationName(currency));
        invoice.setPatientUuid(nullableString(row.get("srx_openmrs_patient_uuid")));
        invoice.setVisitUuid(nullableString(row.get("srx_openmrs_visit_uuid")));
        invoice.setInvoiceLineIds(relationIds(row.get("invoice_line_ids")));
        invoice.setAmountUntaxed(decimal(row.get("amount_untaxed")));
        invoice.setAmountTax(decimal(row.get("amount_tax")));
        invoice.setAmountTotal(decimal(row.get("amount_total")));
        invoice.setAmountResidual(decimal(row.get("amount_residual")));
        invoice.setLastUpdatedOn(odooDate(row.get("write_date")));
        if (invoice.getId() < 1
                || !List.of("out_invoice", "out_refund").contains(invoice.getMoveType())
                || !List.of("draft", "posted", "cancel").contains(invoice.getState())
                || ("posted".equals(invoice.getState())
                        && (invoice.getPaymentState() == null
                                || invoice.getPaymentState().isBlank()))
                || invoice.getCurrencyId() == null
                || invoice.getCurrencyId() < 1
                || invoice.getCurrency() == null
                || invoice.getCurrency().isBlank()
                || invoice.getAmountUntaxed() == null
                || invoice.getAmountTax() == null
                || invoice.getAmountTotal() == null
                || invoice.getAmountResidual() == null
                || invoice.getLastUpdatedOn() == null) {
            throw new OdooReadFacadeException("SRX_INVOICE_RECORD_INTEGRITY");
        }
        return invoice;
    }
}
