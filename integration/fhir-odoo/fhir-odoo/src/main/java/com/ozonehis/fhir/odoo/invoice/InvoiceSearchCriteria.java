/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.invoice;

import java.util.List;
import lombok.Builder;
import lombok.Value;

/** Validated, bounded search values for the internal Invoice facade. */
@Value
@Builder
public class InvoiceSearchCriteria {

    Integer id;

    String invoiceNumber;

    String visitUuid;

    String patientUuid;

    String status;

    @Builder.Default
    List<DateFilter> dates = List.of();

    @Builder.Default
    int count = 20;

    int offset;

    public record DateFilter(String operator, String value) {}
}
