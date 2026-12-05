/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.model;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.io.Serial;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import lombok.Data;
import lombok.EqualsAndHashCode;

/** The bounded account.move fields required by the FHIR Invoice projection. */
@Data
@EqualsAndHashCode(callSuper = true)
public class OdooInvoice extends BaseOdooModel {

    @Serial
    private static final long serialVersionUID = 1L;

    @JsonProperty("move_type")
    private String moveType;

    @JsonProperty("state")
    private String state;

    @JsonProperty("payment_state")
    private String paymentState;

    @JsonProperty("invoice_date")
    private Date invoiceDate;

    @JsonProperty("currency_id")
    private Integer currencyId;

    @JsonProperty("srx_openmrs_patient_uuid")
    private String patientUuid;

    @JsonProperty("srx_openmrs_visit_uuid")
    private String visitUuid;

    @JsonProperty("invoice_line_ids")
    private List<Integer> invoiceLineIds = new ArrayList<>();

    @JsonProperty("amount_untaxed")
    private BigDecimal amountUntaxed;

    @JsonProperty("amount_tax")
    private BigDecimal amountTax;

    @JsonProperty("amount_total")
    private BigDecimal amountTotal;

    @JsonProperty("amount_residual")
    private BigDecimal amountResidual;

    private String currency;

    private List<OdooInvoiceLine> lines = new ArrayList<>();
}
