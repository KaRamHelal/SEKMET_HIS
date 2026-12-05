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
import static com.ozonehis.fhir.odoo.util.OdooUtils.relationId;
import static com.ozonehis.fhir.odoo.util.OdooUtils.relationName;

import com.odoojava.api.ObjectAdapter;
import com.odoojava.api.Row;
import com.odoojava.api.RowCollection;
import com.odoojava.api.Session;
import com.ozonehis.fhir.odoo.OdooConstants;
import com.ozonehis.fhir.odoo.SessionHolder;
import com.ozonehis.fhir.odoo.model.OdooInvoiceLine;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.List;
import org.springframework.stereotype.Service;

/** Read-only account.move.line access for lines already selected by an authorized invoice read. */
@Service
public class InvoiceLineOdooService {

    private static final int MAX_LINE_READ = 5000;

    private static final String[] FIELDS = {
        "id",
        "sequence",
        "display_type",
        "product_id",
        "product_uom_id",
        "quantity",
        "price_unit",
        "discount",
        "price_subtotal",
        "price_total",
        "srx_source_resource_type",
        "srx_source_resource_uuid"
    };

    public List<OdooInvoiceLine> getByIds(Collection<Integer> ids) {
        if (ids.isEmpty()) {
            return List.of();
        }
        if (ids.size() > MAX_LINE_READ || ids.stream().anyMatch(id -> id == null || id < 1)) {
            throw new OdooReadFacadeException("SRX_INVOICE_LINE_SET_INTEGRITY");
        }
        try {
            RowCollection rows = objectAdapter().readObject(ids.toArray(), FIELDS);
            if (rows.size() != ids.size()) {
                throw new OdooReadFacadeException("SRX_INVOICE_LINE_SET_INTEGRITY");
            }
            List<OdooInvoiceLine> lines = new ArrayList<>();
            for (Row row : rows) {
                String displayType = nullableString(row.get("display_type"));
                if (displayType != null && !"product".equals(displayType)) {
                    continue;
                }
                OdooInvoiceLine line = map(row);
                lines.add(line);
            }
            lines.sort(Comparator.comparing(
                            OdooInvoiceLine::getSequence, Comparator.nullsLast(Integer::compareTo))
                    .thenComparingInt(OdooInvoiceLine::getId));
            return List.copyOf(lines);
        } catch (OdooReadFacadeException error) {
            throw error;
        } catch (IllegalArgumentException error) {
            throw new OdooReadFacadeException("SRX_INVOICE_LINE_INTEGRITY", error);
        } catch (Exception error) {
            throw new OdooReadFacadeException("SRX_INVOICE_LINE_READ_FAILED", error);
        }
    }

    private ObjectAdapter objectAdapter() throws Exception {
        Session session = SessionHolder.getOdooSession();
        if (session == null || session.getUserID() == 0) {
            throw new IllegalStateException("SRX_ODOO_SESSION_REQUIRED");
        }
        return session.getObjectAdapter(OdooConstants.MODEL_ACCOUNT_MOVE_LINE);
    }

    private OdooInvoiceLine map(Row row) {
        OdooInvoiceLine line = new OdooInvoiceLine();
        Integer id = relationId(row.get("id"));
        if (id != null) {
            line.setId(id);
        }
        line.setSequence(relationId(row.get("sequence")));
        line.setDisplayType(nullableString(row.get("display_type")));
        Object product = row.get("product_id");
        line.setProductId(relationId(product));
        line.setProductDisplay(relationName(product));
        Object productUom = row.get("product_uom_id");
        line.setProductUomId(relationId(productUom));
        line.setProductUom(relationName(productUom));
        line.setQuantity(decimal(row.get("quantity")));
        line.setPriceUnit(decimal(row.get("price_unit")));
        line.setDiscount(decimal(row.get("discount")));
        line.setPriceSubtotal(decimal(row.get("price_subtotal")));
        line.setPriceTotal(decimal(row.get("price_total")));
        line.setSourceResourceType(nullableString(row.get("srx_source_resource_type")));
        line.setSourceResourceUuid(nullableString(row.get("srx_source_resource_uuid")));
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
        return line;
    }
}
