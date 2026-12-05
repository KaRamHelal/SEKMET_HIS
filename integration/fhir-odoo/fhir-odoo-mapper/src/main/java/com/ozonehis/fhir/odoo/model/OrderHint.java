/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.model;

import java.math.BigDecimal;
import java.util.Date;
import lombok.Builder;
import lombok.Data;

/** One computed, read-only Odoo order hint and its exact clinical context. */
@Data
@Builder
public class OrderHint {

    private boolean applicable;

    private String orderableUuid;

    private String patientUuid;

    private String locationUuid;

    private String productName;

    private String productUom;

    private String productUomCode;

    private String currency;

    private BigDecimal value;

    private Date computedAt;

    private String contextDigest;

    private BigDecimal quantityBasis;

    private String taxTreatment;

    private Integer pricelistRuleId;
}
